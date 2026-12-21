from unittest.mock import MagicMock

import pytest

from blogagent.agents.writer import write
from blogagent.config import BlogConfig
from blogagent.schemas import (
    EditorFeedback,
    Issue,
    Outline,
    ResearchNotes,
    Section,
    SectionDraft,
)
from blogagent.state import BlogState

OLD = "old text " * 10
NEW = ("new text " * 10).strip()


def _outline() -> Outline:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    return Outline(title="A Valid Title", audience="devs", sections=sections)


def _notes() -> dict[str, ResearchNotes]:
    return {
        f"Section {i}": ResearchNotes(section_title=f"Section {i}", key_points=["fact"])
        for i in range(3)
    }


def _drafts() -> dict[str, SectionDraft]:
    return {
        f"Section {i}": SectionDraft(section_title=f"Section {i}", markdown=OLD) for i in range(3)
    }


def _feedback(title: str) -> EditorFeedback:
    issue = Issue(
        section_title=title,
        severity="major",
        problem="too vague",
        suggestion="add detail",
    )
    return EditorFeedback(approved=False, issues=[issue])


def test_first_pass_writes_all_sections() -> None:
    llm = MagicMock()
    llm.complete.return_value = NEW
    result = write({"outline": _outline(), "notes": _notes()}, llm)
    assert set(result["drafts"]) == {"Section 0", "Section 1", "Section 2"}
    assert llm.complete.call_count == 3
    assert result["revision_count"] == 0


def test_revision_rewrites_only_flagged_section() -> None:
    llm = MagicMock()
    llm.complete.return_value = NEW
    state: BlogState = {
        "outline": _outline(),
        "notes": _notes(),
        "drafts": _drafts(),
        "feedback": _feedback("Section 1"),
        "revision_count": 0,
    }
    result = write(state, llm)
    assert llm.complete.call_count == 1
    assert result["drafts"]["Section 1"].markdown == NEW
    assert result["drafts"]["Section 0"].markdown == OLD  # untouched
    assert result["revision_count"] == 1
    assert "too vague" in llm.complete.call_args.args[1]


def test_revision_with_unmatched_titles_rewrites_everything() -> None:
    llm = MagicMock()
    llm.complete.return_value = NEW
    state: BlogState = {
        "outline": _outline(),
        "notes": _notes(),
        "drafts": _drafts(),
        "feedback": _feedback("Sektion 1"),  # misspelled by the model
    }
    write(state, llm)
    assert llm.complete.call_count == 3


def test_approved_feedback_does_not_trigger_rewrite() -> None:
    llm = MagicMock()
    llm.complete.return_value = NEW
    state: BlogState = {
        "outline": _outline(),
        "notes": _notes(),
        "drafts": _drafts(),
        "feedback": EditorFeedback(approved=True),
    }
    result = write(state, llm)
    assert result["revision_count"] == 0


def test_write_requires_outline_and_notes() -> None:
    with pytest.raises(ValueError):
        write({}, MagicMock())


def test_write_requires_notes_for_every_section() -> None:
    notes = _notes()
    del notes["Section 2"]
    with pytest.raises(ValueError):
        write({"outline": _outline(), "notes": notes}, MagicMock())


def test_writer_prompt_states_word_range() -> None:
    llm = MagicMock()
    llm.complete.return_value = NEW
    write({"outline": _outline(), "notes": _notes()}, llm, BlogConfig(words_per_section=150))
    assert "120 to 180 words" in llm.complete.call_args.args[0]


def test_writer_normalizes_unicode_hyphens() -> None:
    llm = MagicMock()
    llm.complete.return_value = "state\u2011of\u2011the\u2011art " * 10
    result = write({"outline": _outline(), "notes": _notes()}, llm)
    assert "\u2011" not in result["drafts"]["Section 0"].markdown
