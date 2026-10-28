from typing import TypedDict

from blogagent.schemas import EditorFeedback, Outline, ResearchNotes, SectionDraft


class BlogState(TypedDict, total=False):
    topic: str
    outline: Outline
    notes: dict[str, ResearchNotes]  # keyed by section title
    drafts: dict[str, SectionDraft]  # keyed by section title
    feedback: EditorFeedback
    revision_count: int
