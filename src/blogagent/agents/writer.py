from blogagent.llm import LLMClient
from blogagent.schemas import EditorFeedback, Issue, Outline, ResearchNotes, Section, SectionDraft
from blogagent.state import BlogState

SYSTEM = (
    "You are a technical blog writer. Write ONE section of a blog post in Markdown, "
    "150 to 300 words, for the stated audience. Use only the key points provided; "
    "do not invent statistics or quotes. Do not include the section heading or the post "
    "title. Return only the Markdown body."
)


def _issues_for(feedback: EditorFeedback, title: str) -> list[Issue]:
    return [i for i in feedback.issues if i.section_title == title]


def write_section(
    section: Section,
    notes: ResearchNotes,
    outline: Outline,
    llm: LLMClient,
    previous: SectionDraft | None = None,
    issues: list[Issue] | None = None,
) -> SectionDraft:
    points = "\n".join(f"- {p}" for p in notes.key_points)
    user = (
        f"Post title: {outline.title}\nAudience: {outline.audience}\n"
        f"Section: {section.title}\nGoal: {section.goal}\n\nKey points:\n{points}"
    )
    if previous is not None and issues:
        fixes = "\n".join(f"- ({i.severity}) {i.problem} Fix: {i.suggestion}" for i in issues)
        user += (
            f"\n\nCurrent draft:\n{previous.markdown}\n\n"
            f"Rewrite it, fixing these editor issues:\n{fixes}"
        )
    text = llm.complete(SYSTEM, user).strip()
    return SectionDraft(section_title=section.title, markdown=text)


def write(state: BlogState, llm: LLMClient) -> BlogState:
    """First pass: write every section. Revision pass: rewrite only flagged sections."""
    outline = state.get("outline")
    notes = state.get("notes")
    if outline is None or notes is None:
        raise ValueError("outline and notes missing: run planner and researcher first")

    drafts = dict(state.get("drafts", {}))
    feedback = state.get("feedback")
    sections = outline.sections
    revising: EditorFeedback | None = None

    if drafts and feedback is not None and not feedback.approved:
        revising = feedback
        flagged = {i.section_title for i in feedback.issues}
        # If the model misspelled every title, rewrite everything rather than nothing
        sections = [s for s in sections if s.title in flagged] or sections

    for section in sections:
        if section.title not in notes:
            raise ValueError(f"no research notes for section {section.title!r}")
        issues = None
        if revising is not None:
            issues = _issues_for(revising, section.title) or list(revising.issues)
        drafts[section.title] = write_section(
            section,
            notes[section.title],
            outline,
            llm,
            previous=drafts.get(section.title),
            issues=issues,
        )

    revision_count = state.get("revision_count", 0) + (1 if revising is not None else 0)
    return {"drafts": drafts, "revision_count": revision_count}
