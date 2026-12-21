from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

import pytest

from blogagent.graph import build_graph, route_after_edit, run_pipeline
from blogagent.llm import LLMClient
from blogagent.research.cache import ResearchCache
from blogagent.research.search import Searcher
from blogagent.schemas import EditorFeedback, Issue, Outline, ResearchNotes, Section
from blogagent.state import BlogState


class FakeLLM:
    """Answers by schema type. Approves on the Nth review, or never if approve_on is None."""

    def __init__(self, approve_on: int | None) -> None:
        self.approve_on = approve_on
        self.editor_calls = 0
        self.writer_calls = 0

    def complete_json(self, system: str, user: str, schema: type, max_repairs: int = 1) -> Any:
        if schema is Outline:
            sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
            return Outline(title="A Valid Title", audience="devs", sections=sections)
        if schema is ResearchNotes:
            return ResearchNotes(section_title="x", key_points=["fact"])
        self.editor_calls += 1
        if self.approve_on is not None and self.editor_calls >= self.approve_on:
            return EditorFeedback(approved=True)
        issue = Issue(
            section_title="Section 0", severity="major", problem="vague", suggestion="detail"
        )
        return EditorFeedback(approved=False, issues=[issue])

    def complete(self, system: str, user: str) -> str:
        self.writer_calls += 1
        return ("body text " * 10).strip()


def _run(tmp_path: Path, approve_on: int | None) -> tuple[FakeLLM, BlogState]:
    fake = FakeLLM(approve_on)
    searcher = MagicMock()
    searcher.search.return_value = []  # no web data: Researcher uses its fallback notes
    compiled = build_graph(
        cast(LLMClient, fake),
        cast(Searcher, searcher),
        ResearchCache(tmp_path / "c.db"),
    )
    return fake, run_pipeline(compiled, "LangGraph basics")


# ---- router ----


def _feedback(approved: bool) -> EditorFeedback:
    return EditorFeedback(approved=approved)


def test_router_ends_when_approved() -> None:
    assert route_after_edit({"feedback": _feedback(True), "revision_count": 0}) == "end"


def test_router_ends_without_feedback() -> None:
    assert route_after_edit({}) == "end"


def test_router_loops_when_rejected_with_revisions_left() -> None:
    assert route_after_edit({"feedback": _feedback(False), "revision_count": 1}) == "write"


def test_router_stops_at_revision_limit() -> None:
    assert route_after_edit({"feedback": _feedback(False), "revision_count": 2}) == "end"


# ---- full pipeline ----


def test_pipeline_approved_first_review(tmp_path: Path) -> None:
    fake, result = _run(tmp_path, approve_on=1)
    assert fake.editor_calls == 1
    assert fake.writer_calls == 3  # one per section, no rewrites
    assert result["revision_count"] == 0
    assert len(result["drafts"]) == 3


def test_pipeline_one_revision(tmp_path: Path) -> None:
    fake, result = _run(tmp_path, approve_on=2)
    assert fake.editor_calls == 2
    assert fake.writer_calls == 4  # 3 first pass + 1 flagged section rewritten
    assert result["revision_count"] == 1


def test_pipeline_never_exceeds_two_revisions(tmp_path: Path) -> None:
    fake, result = _run(tmp_path, approve_on=None)  # editor never approves
    assert fake.editor_calls == 3
    assert fake.writer_calls == 5  # 3 first pass + 2 single-section rewrites
    assert result["revision_count"] == 2
    assert result["feedback"].approved is False


def test_pipeline_requires_nonempty_topic(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        fake = FakeLLM(approve_on=1)
        compiled = build_graph(
            cast(LLMClient, fake),
            cast(Searcher, MagicMock()),
            ResearchCache(tmp_path / "c.db"),
        )
        run_pipeline(compiled, "   ")


def test_pipeline_reports_stages(tmp_path: Path) -> None:
    stages: list[str] = []
    searcher = MagicMock()
    searcher.search.return_value = []
    compiled = build_graph(
        cast(LLMClient, FakeLLM(approve_on=1)),
        cast(Searcher, searcher),
        ResearchCache(tmp_path / "c.db"),
        on_stage=stages.append,
    )
    run_pipeline(compiled, "topic")
    assert stages == ["plan", "research", "write", "edit"]
