from pathlib import Path

import pytest

from blogagent.output import (
    APPROVED,
    NEEDS_APPROVAL,
    approve_draft,
    read_status,
    save_draft,
    slugify,
)
from blogagent.schemas import Outline, Section, SectionDraft


def _data() -> tuple[Outline, dict[str, SectionDraft]]:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    outline = Outline(title='My "Great" Post!', audience="devs", sections=sections)
    drafts = {s.title: SectionDraft(section_title=s.title, markdown="body " * 20) for s in sections}
    return outline, drafts


def test_slugify() -> None:
    assert slugify("Hello, World!") == "hello-world"
    assert slugify("!!!") == "post"
    assert len(slugify("a" * 200)) <= 60


def test_save_draft_writes_front_matter_and_body(tmp_path: Path) -> None:
    outline, drafts = _data()
    path = save_draft(outline, drafts, "my topic", tmp_path / "a" / "b", editor_approved=False)
    text = path.read_text(encoding="utf-8")
    assert path.name == "my-great-post.md"
    assert "title: \"My 'Great' Post!\"" in text
    assert f"status: {NEEDS_APPROVAL}" in text
    assert "editor_approved: false" in text
    assert "## Section 0" in text
    assert read_status(path) == NEEDS_APPROVAL


def test_save_draft_never_overwrites(tmp_path: Path) -> None:
    outline, drafts = _data()
    first = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    second = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    assert first != second
    assert second.name == "my-great-post-2.md"


def test_approve_flips_status_and_keeps_body(tmp_path: Path) -> None:
    outline, drafts = _data()
    path = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    approve_draft(path)
    text = path.read_text(encoding="utf-8")
    assert read_status(path) == APPROVED
    assert "approved_at:" in text
    assert "## Section 0" in text


def test_approve_twice_raises(tmp_path: Path) -> None:
    outline, drafts = _data()
    path = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    approve_draft(path)
    with pytest.raises(ValueError):
        approve_draft(path)


@pytest.mark.parametrize(
    "content",
    ["no front matter here", "---\nstatus: needs_approval", "---\ntitle: x\n---\nbody"],
)
def test_read_status_rejects_bad_front_matter(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.md"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError):
        read_status(path)
