import os
from pathlib import Path

import pytest

from blogagent.fonts import load_fonts
from blogagent.output import save_draft, split_document
from blogagent.pdf import build_pdf, pdf_from_markdown_file
from blogagent.schemas import Outline, Section, SectionDraft
from blogagent.textutil import normalize_text, pdf_safe

FENCE = "`" * 3
WINDOWS_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
HAS_WINDOWS_FONTS = (WINDOWS_FONTS / "calibri.ttf").is_file() and (
    WINDOWS_FONTS / "georgiab.ttf"
).is_file()
SAMPLE = "\n".join(
    [
        "# Title",
        "",
        "## Intro",
        "",
        "Text with **bold**, *italic*, `code`, a [link](https://x.com) & <angle> brackets.",
        "",
        "- first bullet",
        "- second bullet",
        "  continued",
        "",
        "1. one",
        "2. two",
        "",
        "---",
        "",
        f"{FENCE}python",
        "print('hi')",
        FENCE,
        "",
        "Closing paragraph.",
    ]
)


def _words(n: int) -> str:
    return " ".join(["word"] * n)


def test_normalize_text() -> None:
    assert normalize_text("a\u2011b\u202fc") == "a-b c"


def test_pdf_safe() -> None:
    assert pdf_safe("a\u2011b") == "a-b"
    assert pdf_safe("it\u2019s \u2013 ok") == "it\u2019s \u2013 ok"
    assert pdf_safe("x \u2192 y") == "x -> y"
    assert pdf_safe("\U0001f600") == "?"
    assert pdf_safe("caf\u0101") == "cafa"


def test_fonts_fall_back_to_builtin_when_none_found(tmp_path: Path) -> None:
    fonts = load_fonts((tmp_path,))
    assert fonts.body == "Helvetica"
    assert fonts.bold == "Helvetica-Bold"
    assert fonts.title == "Times-Bold"
    assert "built-in" in fonts.description


@pytest.mark.skipif(not HAS_WINDOWS_FONTS, reason="Calibri and Georgia not installed")
def test_fonts_load_calibri_and_georgia_from_windows() -> None:
    fonts = load_fonts((WINDOWS_FONTS,))
    assert fonts.body == "BA-Body"
    assert fonts.title == "BA-Title"
    assert "calibri.ttf" in fonts.description
    assert "georgiab.ttf" in fonts.description


def test_build_pdf_short_text_is_one_page() -> None:
    result = build_pdf("# T\n\nshort paragraph", "T")
    assert result.data.startswith(b"%PDF")
    assert result.pages == 1
    assert result.fonts


def test_build_pdf_handles_all_markdown_features() -> None:
    assert build_pdf(SAMPLE, "Title").data.startswith(b"%PDF")


def test_build_pdf_survives_unclosed_fence() -> None:
    assert build_pdf(f"# T\n\n{FENCE}\ncode line", "T").data.startswith(b"%PDF")


def test_build_pdf_survives_badly_nested_markup() -> None:
    assert build_pdf("# T\n\n**bold *italic***", "T").data.startswith(b"%PDF")


def test_build_pdf_long_text_spans_many_pages() -> None:
    body = "\n\n".join(_words(100) for _ in range(80))  # about 8000 words
    assert build_pdf(body, "T").pages > 3


def _saved_draft(tmp_path: Path) -> Path:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    outline = Outline(title="A Valid Title", audience="devs", sections=sections)
    drafts = {s.title: SectionDraft(section_title=s.title, markdown=_words(120)) for s in sections}
    return save_draft(outline, drafts, "t", tmp_path, editor_approved=True)


def test_split_document(tmp_path: Path) -> None:
    meta, body = split_document(_saved_draft(tmp_path).read_text(encoding="utf-8"))
    assert meta["status"] == "needs_approval"
    assert meta["title"] == "A Valid Title"
    assert body.startswith("# A Valid Title")


def test_pdf_from_markdown_file(tmp_path: Path) -> None:
    md = _saved_draft(tmp_path)
    target, result = pdf_from_markdown_file(md)
    assert target == md.with_suffix(".pdf")
    assert target.read_bytes().startswith(b"%PDF")
    assert result.pages == 1
