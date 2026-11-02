from blogagent.schemas import Outline, SectionDraft


def assemble_markdown(outline: Outline, drafts: dict[str, SectionDraft]) -> str:
    """Join section drafts in outline order. Sections without a draft are skipped."""
    parts = [f"# {outline.title}"]
    for section in outline.sections:
        draft = drafts.get(section.title)
        if draft is not None:
            parts.append(f"## {section.title}\n\n{draft.markdown}")
    return "\n\n".join(parts) + "\n"
