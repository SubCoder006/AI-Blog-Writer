import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pydantic import ValidationError

from blogagent.config import PAGE_GOAL, BlogConfig, estimate_pages, word_count
from blogagent.graph import build_graph, run_pipeline
from blogagent.llm import FALLBACK, PRIMARY, LLMClient
from blogagent.output import approve_draft, save_draft
from blogagent.pdf import pdf_from_markdown_file
from blogagent.research.cache import ResearchCache
from blogagent.research.search import Searcher

DEFAULT_OUT_DIR = Path("drafts")
DEFAULT_CACHE = Path("research_cache.db")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blogagent", description="Multi-agent blog writer")
    sub = parser.add_subparsers(dest="command", required=True)

    write = sub.add_parser("write", help="research and write a draft for a topic")
    write.add_argument("topic")
    write.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    write.add_argument("--words-per-section", type=int, default=200, help="80 to 400")
    write.add_argument("--sections", type=int, default=5, help="3 to 7")

    approve = sub.add_parser("approve", help="mark a reviewed draft as approved")
    approve.add_argument("path", type=Path)
    pdf = sub.add_parser("pdf", help="render a draft as a PDF (2-3 pages)")
    pdf.add_argument("path", type=Path)
    pdf.add_argument("--out", type=Path, default=None)
    pdf.add_argument("--max-pages", type=int, default=3)
    return parser


def _cmd_write(topic: str, out_dir: Path, config: BlogConfig) -> int:
    if not topic.strip():
        print("error: topic must not be empty", file=sys.stderr)
        return 2
    load_dotenv()
    groq_key = os.environ.get("GROQ_API_KEY")
    if not groq_key:
        print("error: GROQ_API_KEY is not set (add it to .env)", file=sys.stderr)
        return 2

    print(f"Target: {config.target_words} words, about {config.estimated_pages} pages")
    if not config.within_page_goal:
        low, high = PAGE_GOAL
        print(f"Warning: outside the {low:g}-{high:g} page goal")

    cache = ResearchCache(DEFAULT_CACHE)
    try:
        searcher = Searcher(cache, tavily_key=os.environ.get("TAVILY_API_KEY"))
        llm = LLMClient(
            groq_key,
            primary=os.environ.get("GROQ_MODEL", PRIMARY),
            fallback=os.environ.get("GROQ_FALLBACK_MODEL", FALLBACK),
        )
        compiled = build_graph(llm, searcher, cache, config)
        state = run_pipeline(compiled, topic)
    finally:
        cache.close()

    outline = state.get("outline")
    drafts = state.get("drafts")
    if outline is None or not drafts:
        print("error: pipeline produced no draft", file=sys.stderr)
        return 1

    feedback = state.get("feedback")
    editor_approved = feedback is not None and feedback.approved
    path = save_draft(outline, drafts, topic, out_dir, editor_approved)
    words = sum(word_count(d.markdown) for d in drafts.values())
    print(f"Saved draft: {path}")
    print(f"Length: {words} words, about {estimate_pages(words)} pages")
    print(f"Editor approved: {editor_approved}")
    print("Status: needs_approval. Review it, then run: blogagent approve <file>")
    return 0


def _cmd_approve(path: Path) -> int:
    try:
        approve_draft(path)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Approved: {path}")
    return 0


def _cmd_pdf(path: Path, out: Path | None, max_pages: int) -> int:
    try:
        target, result = pdf_from_markdown_file(path, out)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Saved PDF: {target}")
    print(f"Pages: {result.pages}")
    print(f"Fonts: {result.fonts}")
    if result.pages > max_pages:
        print(f"Warning: longer than {max_pages} pages")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "write":
        try:
            config = BlogConfig(
                words_per_section=args.words_per_section, num_sections=args.sections
            )
        except ValidationError as exc:
            print(f"error: invalid length settings: {exc}", file=sys.stderr)
            return 2
        return _cmd_write(args.topic, args.out_dir, config)
    if args.command == "pdf":
        return _cmd_pdf(args.path, args.out, args.max_pages)
    return _cmd_approve(args.path)
