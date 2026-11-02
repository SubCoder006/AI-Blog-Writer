from unittest.mock import MagicMock

import pytest

from blogagent.agents.editor import edit
from blogagent.schemas import EditorFeedback, Issue, Outline, Section, SectionDraft


def _state() -> dict[str, object]:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    outline = Outline(title="A Valid Title", audience="devs", sections=sections)
    drafts = {s.title: SectionDraft(section_title=s.title, markdown="body " * 20) for s in sections}
    return {"outline": outline, "drafts": drafts}


def test_edit_returns_feedback_and_sends_document() -> None:
    llm = MagicMock()
    llm.complete_json.return_value = EditorFeedback(approved=True)
    result = edit(_state(), llm)  # type: ignore[arg-type]
    assert result["feedback"].approved is True
    assert "## Section 0" in llm.complete_json.call_args.args[1]


def test_edit_overrides_approval_when_major_issue_present() -> None:
    issue = Issue(section_title="Section 0", severity="major", problem="p", suggestion="s")
    llm = MagicMock()
    llm.complete_json.return_value = EditorFeedback(approved=True, issues=[issue])
    result = edit(_state(), llm)  # type: ignore[arg-type]
    assert result["feedback"].approved is False


def test_edit_keeps_approval_with_only_minor_issues() -> None:
    issue = Issue(section_title="Section 0", severity="minor", problem="p", suggestion="s")
    llm = MagicMock()
    llm.complete_json.return_value = EditorFeedback(approved=True, issues=[issue])
    result = edit(_state(), llm)  # type: ignore[arg-type]
    assert result["feedback"].approved is True


def test_edit_requires_drafts() -> None:
    with pytest.raises(ValueError):
        edit({}, MagicMock())
