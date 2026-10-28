import pytest
from pydantic import ValidationError

from blogagent.schemas import EditorFeedback, Issue, Outline, ResearchNotes, Section, SectionDraft


def make_section(n: int = 1) -> Section:
    return Section(title=f"Section {n}", goal="Explain something")


def make_outline(count: int) -> Outline:
    return Outline(
        title="A Valid Title",
        audience="developers",
        sections=[make_section(i) for i in range(count)],
    )


def test_outline_accepts_valid_section_count() -> None:
    assert len(make_outline(3).sections) == 3
    assert len(make_outline(7).sections) == 7


def test_outline_rejects_too_few_sections() -> None:
    with pytest.raises(ValidationError):
        make_outline(2)


def test_outline_rejects_too_many_sections() -> None:
    with pytest.raises(ValidationError):
        make_outline(8)


def test_section_rejects_three_search_queries() -> None:
    with pytest.raises(ValidationError):
        Section(title="Intro", goal="Hook", search_queries=["a", "b", "c"])


def test_issue_rejects_unknown_severity() -> None:
    with pytest.raises(ValidationError):
        Issue(
            section_title="Intro",
            severity="critical",  # type: ignore[arg-type]
            problem="p",
            suggestion="s",
        )


def test_section_draft_rejects_short_markdown() -> None:
    with pytest.raises(ValidationError):
        SectionDraft(section_title="Intro", markdown="too short")


def test_research_notes_requires_a_key_point() -> None:
    with pytest.raises(ValidationError):
        ResearchNotes(section_title="Intro", key_points=[])


def test_editor_feedback_defaults() -> None:
    fb = EditorFeedback(approved=True)
    assert fb.issues == []
    assert fb.summary == ""
