import re
from datetime import UTC, datetime
from pathlib import Path

from blogagent.render import assemble_markdown
from blogagent.schemas import Outline, SectionDraft

NEEDS_APPROVAL = "needs_approval"
APPROVED = "approved"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60].strip("-") or "post"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _unique_path(directory: Path, slug: str) -> Path:
    path = directory / f"{slug}.md"
    n = 2
    while path.exists():
        path = directory / f"{slug}-{n}.md"
        n += 1
    return path


def save_draft(
    outline: Outline,
    drafts: dict[str, SectionDraft],
    topic: str,
    directory: Path,
    editor_approved: bool,
) -> Path:
    """Write the post with front matter. It always starts as needs_approval."""
    directory.mkdir(parents=True, exist_ok=True)
    path = _unique_path(directory, slugify(outline.title))
    front_matter = [
        "---",
        f'title: "{outline.title.replace(chr(34), chr(39))}"',
        f'topic: "{topic.replace(chr(34), chr(39))}"',
        f"status: {NEEDS_APPROVAL}",
        f"editor_approved: {str(editor_approved).lower()}",
        f"created: {_now()}",
        "---",
        "",
    ]
    body = assemble_markdown(outline, drafts)
    path.write_text("\n".join(front_matter) + body, encoding="utf-8", newline="\n")
    return path


def _front_matter(text: str) -> list[str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing front matter")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i]
    raise ValueError("unterminated front matter")


def _status_from(text: str) -> str:
    for line in _front_matter(text):
        if line.startswith("status:"):
            return line.split(":", 1)[1].strip()
    raise ValueError("no status field in front matter")


def read_status(path: Path) -> str:
    return _status_from(path.read_text(encoding="utf-8"))


def approve_draft(path: Path) -> None:
    """Flip needs_approval to approved. Refuses anything else."""
    text = path.read_text(encoding="utf-8")
    status = _status_from(text)
    if status != NEEDS_APPROVAL:
        raise ValueError(f"cannot approve: status is {status!r}")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("status:"):
            lines[i] = f"status: {APPROVED}"
            lines.insert(i + 1, f"approved_at: {_now()}")
            break
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def split_document(text: str) -> tuple[dict[str, str], str]:
    """Split a saved draft into (front-matter fields, Markdown body)."""
    lines = text.splitlines()
    fm = _front_matter(text)
    meta: dict[str, str] = {}
    for line in fm:
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip('"')
    body = "\n".join(lines[len(fm) + 2 :]).lstrip("\n")
    return meta, body
