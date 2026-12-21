import logging
import os
import time
from dataclasses import dataclass
from typing import Self

from dotenv import load_dotenv

from blogagent.config import word_count
from blogagent.graph import build_graph, run_pipeline
from blogagent.jobs import Job, JobTimeout, Runner
from blogagent.llm import FALLBACK, PRIMARY, LLMClient
from blogagent.pdf import build_pdf
from blogagent.render import assemble_markdown
from blogagent.research.cache import ResearchCache
from blogagent.research.search import Searcher

log = logging.getLogger("blogagent.service")


@dataclass(frozen=True)
class Settings:
    groq_key: str | None
    tavily_key: str | None
    primary: str
    fallback: str
    cache_path: str
    api_key: str | None
    origins: tuple[str, ...]
    job_timeout: float = 600.0

    @classmethod
    def from_env(cls) -> Self:
        load_dotenv()
        env = os.environ
        origins = tuple(o.strip() for o in env.get("ALLOWED_ORIGINS", "").split(",") if o.strip())
        return cls(
            groq_key=env.get("GROQ_API_KEY") or None,
            tavily_key=env.get("TAVILY_API_KEY") or None,
            primary=env.get("GROQ_MODEL", PRIMARY),
            fallback=env.get("GROQ_FALLBACK_MODEL", FALLBACK),
            cache_path=env.get("CACHE_PATH", "research_cache.db"),
            api_key=env.get("APP_API_KEY") or None,
            origins=origins,
            job_timeout=float(env.get("JOB_TIMEOUT", "600")),
        )


def make_runner(settings: Settings) -> Runner:
    def run(job: Job) -> None:
        if not settings.groq_key:
            raise RuntimeError("GROQ_API_KEY is not set")
        # Created here, on the worker thread: SQLite connections can't cross threads
        cache = ResearchCache(settings.cache_path)
        deadline = time.monotonic() + settings.job_timeout
        try:
            searcher = Searcher(cache, tavily_key=settings.tavily_key)
            llm = LLMClient(settings.groq_key, primary=settings.primary, fallback=settings.fallback)

            def on_stage(stage: str) -> None:
                if time.monotonic() > deadline:
                    raise JobTimeout()
                job.stage = stage

            compiled = build_graph(llm, searcher, cache, job.config, on_stage)
            state = run_pipeline(compiled, job.topic)
        finally:
            cache.close()

        outline = state.get("outline")
        drafts = state.get("drafts")
        if outline is None or not drafts:
            raise RuntimeError("pipeline produced no draft")

        job.stage = "pdf"
        markdown = assemble_markdown(outline, drafts)
        pdf = build_pdf(markdown, outline.title)
        log.info("PDF fonts: %s", pdf.fonts)

        feedback = state.get("feedback")
        job.title = outline.title
        job.markdown = markdown
        job.words = sum(word_count(d.markdown) for d in drafts.values())
        job.pages = pdf.pages
        job.pdf = pdf.data
        job.editor_approved = feedback is not None and feedback.approved

    return run
