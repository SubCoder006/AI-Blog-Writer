import re
import textwrap
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    ListFlowable,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
)

from blogagent.fonts import FontSet, load_fonts
from blogagent.output import split_document
from blogagent.textutil import pdf_safe

# Sizes are in points (pt). Change these three to restyle the PDF.
TITLE_SIZE = 16.0  # post title: Georgia bold
HEADING_SIZE = 12.0  # section headings: Calibri bold
BODY_SIZE = 10.0  # body text: Calibri
MARGIN = 1 * cm
FOOTER_Y = 0.45 * cm  # sits inside the bottom margin

_HEADING = re.compile(r"^(#{1,4})\s+(.*)")
_BULLET = re.compile(r"^\s*[-*+]\s+(.*)")
_NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.*)")
_RULE = re.compile(r"[-*_]{3,}")


@dataclass(frozen=True)
class PdfResult:
    data: bytes
    pages: int
    fonts: str


class _Styles:
    def __init__(self, fonts: FontSet) -> None:
        base = getSampleStyleSheet()
        self.body = ParagraphStyle(
            "body",
            parent=base["BodyText"],
            fontName=fonts.body,
            fontSize=BODY_SIZE,
            leading=BODY_SIZE * 1.4,
            spaceAfter=BODY_SIZE * 0.6,
        )
        self.h1 = ParagraphStyle(
            "h1",
            parent=base["Heading1"],
            fontName=fonts.title,
            fontSize=TITLE_SIZE,
            leading=TITLE_SIZE * 1.25,
            spaceAfter=TITLE_SIZE * 0.5,
        )
        self.h2 = ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName=fonts.bold,
            fontSize=HEADING_SIZE,
            leading=HEADING_SIZE * 1.25,
            spaceBefore=HEADING_SIZE * 0.7,
            spaceAfter=HEADING_SIZE * 0.35,
        )
        self.h3 = ParagraphStyle(
            "h3",
            parent=base["Heading3"],
            fontName=fonts.bold,
            fontSize=BODY_SIZE * 1.1,
            leading=BODY_SIZE * 1.4,
            spaceBefore=BODY_SIZE * 0.5,
            spaceAfter=BODY_SIZE * 0.3,
        )
        self.code = ParagraphStyle(
            "code",
            parent=base["Code"],
            fontName="Courier",
            fontSize=BODY_SIZE * 0.85,
            leading=BODY_SIZE * 1.1,
            spaceAfter=BODY_SIZE * 0.6,
        )
        self.gap = BODY_SIZE * 0.6


def _inline(text: str) -> str:
    """Convert inline Markdown to ReportLab's tiny XML markup."""
    text = escape(pdf_safe(text))
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)  # links -> their text
    text = re.sub(r"`([^`]+)`", r"<font face='Courier'>\1</font>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(\S(?:.*?\S)?)\*(?!\*)", r"<i>\1</i>", text)
    return text


def _para(text: str, style: ParagraphStyle) -> Any:
    try:
        return Paragraph(_inline(text), style)
    except Exception:
        # Badly nested markup from the model: fall back to plain text instead of crashing
        return Paragraph(escape(pdf_safe(text)), style)


def _flowables(body: str, st: _Styles) -> list[Any]:
    out: list[Any] = []
    paragraph: list[str] = []
    items: list[str] = []
    code_lines: list[str] = []
    ordered = False
    in_code = False

    def code_block() -> Any:
        wrapped = [w for ln in code_lines for w in (textwrap.wrap(ln, 100) or [""])]
        return Preformatted(pdf_safe("\n".join(wrapped)), st.code)

    def flush() -> None:
        nonlocal paragraph, items
        if paragraph:
            out.append(_para(" ".join(paragraph), st.body))
            paragraph = []
        if items:
            listing = [_para(i, st.body) for i in items]
            kind = "1" if ordered else "bullet"
            out.append(ListFlowable(listing, bulletType=kind, leftIndent=16))
            out.append(Spacer(1, st.gap))
            items = []

    for raw in body.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            flush()
            if in_code:
                out.append(code_block())
                code_lines.clear()
            in_code = not in_code
            continue
        if in_code:
            code_lines.append(line)
            continue
        if not line.strip() or _RULE.fullmatch(line.strip()):
            flush()
            continue
        heading = _HEADING.match(line)
        if heading:
            flush()
            level = len(heading.group(1))
            style = st.h1 if level == 1 else st.h2 if level == 2 else st.h3
            out.append(_para(heading.group(2), style))
            continue
        bullet = _BULLET.match(line)
        numbered = _NUMBERED.match(line)
        match = bullet or numbered
        if match:
            is_ordered = bullet is None
            if paragraph or (items and is_ordered != ordered):
                flush()
            ordered = is_ordered
            items.append(match.group(1))
            continue
        if items:  # wrapped continuation of the previous list item
            items[-1] += " " + line.strip()
            continue
        paragraph.append(line.strip())

    flush()
    if in_code and code_lines:  # unclosed code fence
        out.append(code_block())
    return out


def _footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.drawCentredString(A4[0] / 2, FOOTER_Y, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(markdown_body: str, title: str) -> PdfResult:
    fonts = load_fonts()
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=pdf_safe(title),
        author="Blog Agent",
    )
    doc.build(_flowables(markdown_body, _Styles(fonts)), onFirstPage=_footer, onLaterPages=_footer)
    return PdfResult(buf.getvalue(), int(doc.page), fonts.description)


def pdf_from_markdown_file(path: Path, out_path: Path | None = None) -> tuple[Path, PdfResult]:
    meta, body = split_document(path.read_text(encoding="utf-8"))
    result = build_pdf(body, meta.get("title", path.stem))
    target = out_path or path.with_suffix(".pdf")
    target.write_bytes(result.data)
    return target, result
