from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from blogagent.config import BlogConfig
from blogagent.jobs import Job, JobTimeout
from blogagent.schemas import EditorFeedback, Outline, Section, SectionDraft
from blogagent.service import Settings, make_runner
from blogagent.state import BlogState


def _settings(tmp_path: Path, groq_key: str | None = "k") -> Settings:
    return Settings(
        groq_key=groq_key,
        tavily_key=None,
        primary="p",
        fallback="f",
        cache_path=str(tmp_path / "c.db"),
        api_key=None,
        origins=(),
    )


def _state() -> BlogState:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    outline = Outline(title="A Valid Title", audience="devs", sections=sections)
    drafts = {s.title: SectionDraft(section_title=s.title, markdown="word " * 60) for s in sections}
    return {"outline": outline, "drafts": drafts, "feedback": EditorFeedback(approved=True)}


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("blogagent.service.load_dotenv", lambda: None)
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.com, https://b.com,")
    monkeypatch.setenv("APP_API_KEY", "")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    s = Settings.from_env()
    assert s.groq_key == "g"
    assert s.tavily_key is None
    assert s.api_key is None
    assert s.origins == ("https://a.com", "https://b.com")


def test_runner_fills_job_result(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_build(
        llm: object, searcher: object, cache: object, config: object, on_stage: object
    ) -> str:
        assert callable(on_stage)
        on_stage("plan")
        return "compiled"

    monkeypatch.setattr("blogagent.service.build_graph", fake_build)
    monkeypatch.setattr("blogagent.service.run_pipeline", lambda compiled, topic: _state())
    monkeypatch.setattr("blogagent.service.LLMClient", MagicMock())
    job = Job(id="1", topic="t", config=BlogConfig())
    make_runner(_settings(tmp_path))(job)
    assert job.title == "A Valid Title"
    assert job.pdf.startswith(b"%PDF")
    assert job.pages >= 1
    assert job.words == 180
    assert job.editor_approved is True
    assert job.markdown.startswith("# A Valid Title")


def test_runner_requires_groq_key(tmp_path: Path) -> None:
    job = Job(id="1", topic="t", config=BlogConfig())
    with pytest.raises(RuntimeError):
        make_runner(_settings(tmp_path, groq_key=None))(job)


def test_runner_fails_when_no_draft(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("blogagent.service.build_graph", lambda *a, **k: "compiled")
    monkeypatch.setattr("blogagent.service.run_pipeline", lambda compiled, topic: {})
    monkeypatch.setattr("blogagent.service.LLMClient", MagicMock())
    job = Job(id="1", topic="t", config=BlogConfig())
    with pytest.raises(RuntimeError):
        make_runner(_settings(tmp_path))(job)


def test_runner_stops_when_deadline_passed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_build(
        llm: object,
        searcher: object,
        cache: object,
        config: object,
        on_stage: object,
    ) -> str:
        assert callable(on_stage)
        on_stage("plan")
        return "compiled"

    monkeypatch.setattr("blogagent.service.build_graph", fake_build)
    monkeypatch.setattr("blogagent.service.LLMClient", MagicMock())
    settings = replace(_settings(tmp_path), job_timeout=-1.0)
    with pytest.raises(JobTimeout):
        make_runner(settings)(Job(id="1", topic="t", config=BlogConfig()))
