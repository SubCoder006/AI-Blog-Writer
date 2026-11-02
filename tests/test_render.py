from blogagent.render import assemble_markdown
from blogagent.schemas import Outline, Section, SectionDraft


def _outline() -> Outline:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    return Outline(title="A Valid Title", audience="devs", sections=sections)


def test_assemble_follows_outline_order_and_skips_missing() -> None:
    body = "x" * 60
    drafts = {
        "Section 2": SectionDraft(section_title="Section 2", markdown=body),
        "Section 0": SectionDraft(section_title="Section 0", markdown=body),
    }
    text = assemble_markdown(_outline(), drafts)
    assert text.startswith("# A Valid Title")
    assert text.index("## Section 0") < text.index("## Section 2")
    assert "## Section 1" not in text
