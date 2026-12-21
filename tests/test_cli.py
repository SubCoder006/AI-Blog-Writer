from pathlib import Path
from unittest.mock import MagicMock

import pytest

from blogagent import cli
from blogagent.output import APPROVED, read_status, save_draft
from blogagent.schemas import EditorFeedback, Outline, Section, SectionDraft
from blogagent.state import BlogState


def _parts() -> tuple[Outline, dict[str, SectionDraft]]:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    outline = Outline(title="A Valid Title", audience="devs", sections=sections)
    drafts = {s.title: SectionDraft(section_title=s.title, markdown="body " * 20) for s in sections}
    return outline, drafts


def _state(approved: bool = True) -> BlogState:
    outline, drafts = _parts()
    return {
        "outline": outline,
        "drafts": drafts,
        "feedback": EditorFeedback(approved=approved),
    }


@pytest.fixture(autouse=True)
def isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("blogagent.cli.load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr("blogagent.cli.DEFAULT_CACHE", tmp_path / "cache.db")
    monkeypatch.setattr("blogagent.cli.LLMClient", MagicMock())
    monkeypatch.setattr("blogagent.cli.build_graph", MagicMock())
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)


def test_write_saves_draft(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("blogagent.cli.run_pipeline", MagicMock(return_value=_state()))
    out = tmp_path / "out"
    assert cli.main(["write", "my topic", "--out-dir", str(out)]) == 0
    files = list(out.glob("*.md"))
    assert len(files) == 1
    assert "needs_approval" in capsys.readouterr().out
    assert "editor_approved: true" in files[0].read_text(encoding="utf-8")


def test_write_records_editor_rejection(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "blogagent.cli.run_pipeline", MagicMock(return_value=_state(approved=False))
    )
    out = tmp_path / "out"
    assert cli.main(["write", "topic", "--out-dir", str(out)]) == 0
    assert "editor_approved: false" in next(out.glob("*.md")).read_text(encoding="utf-8")


def test_write_requires_api_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GROQ_API_KEY")
    assert cli.main(["write", "topic"]) == 2
    assert "GROQ_API_KEY" in capsys.readouterr().err


def test_write_rejects_empty_topic() -> None:
    assert cli.main(["write", "   "]) == 2


def test_write_fails_when_pipeline_has_no_draft(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("blogagent.cli.run_pipeline", MagicMock(return_value={}))
    assert cli.main(["write", "topic"]) == 1


def test_approve_success(tmp_path: Path) -> None:
    outline, drafts = _parts()
    path = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    assert cli.main(["approve", str(path)]) == 0
    assert read_status(path) == APPROVED


def test_approve_twice_fails(tmp_path: Path) -> None:
    outline, drafts = _parts()
    path = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    assert cli.main(["approve", str(path)]) == 0
    assert cli.main(["approve", str(path)]) == 1


def test_approve_missing_file_fails(tmp_path: Path) -> None:
    assert cli.main(["approve", str(tmp_path / "nope.md")]) == 1


def test_write_rejects_bad_word_count(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["write", "topic", "--words-per-section", "10"]) == 2
    assert "invalid length settings" in capsys.readouterr().err


def test_write_warns_outside_page_goal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("blogagent.cli.run_pipeline", MagicMock(return_value=_state()))
    args = [
        "write",
        "t",
        "--out-dir",
        str(tmp_path),
        "--words-per-section",
        "80",
        "--sections",
        "3",
    ]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "Warning: outside the 2-3 page goal" in out
    assert "Length:" in out


def test_pdf_command_creates_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    outline, drafts = _parts()
    path = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    assert cli.main(["pdf", str(path)]) == 0
    assert path.with_suffix(".pdf").read_bytes().startswith(b"%PDF")
    assert "Pages:" in capsys.readouterr().out


def test_pdf_command_custom_output(tmp_path: Path) -> None:
    outline, drafts = _parts()
    path = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    out = tmp_path / "custom.pdf"
    assert cli.main(["pdf", str(path), "--out", str(out)]) == 0
    assert out.exists()


def test_pdf_command_missing_file(tmp_path: Path) -> None:
    assert cli.main(["pdf", str(tmp_path / "nope.md")]) == 1


def test_pdf_command_warns_when_too_long(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    outline = Outline(title="A Valid Title", audience="devs", sections=sections)
    long_text = "\n\n".join(" ".join(["word"] * 100) for _ in range(15))
    drafts = {s.title: SectionDraft(section_title=s.title, markdown=long_text) for s in sections}
    path = save_draft(outline, drafts, "t", tmp_path, editor_approved=True)
    assert cli.main(["pdf", str(path)]) == 0
    assert "Warning: longer than 3 pages" in capsys.readouterr().out
