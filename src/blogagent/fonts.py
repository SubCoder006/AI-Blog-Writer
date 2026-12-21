import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont

# Georgia and Calibri ship with Windows. Carlito and Gelasio are free look-alikes with the
# same letter widths: put them in ./fonts for Linux hosts such as Render.
_BODY = ("calibri.ttf", "Carlito-Regular.ttf")
_BODY_BOLD = ("calibrib.ttf", "Carlito-Bold.ttf")
_BODY_ITALIC = ("calibrii.ttf", "Carlito-Italic.ttf")
_BODY_BOLD_ITALIC = ("calibriz.ttf", "Carlito-BoldItalic.ttf")
_TITLE = ("georgiab.ttf", "Gelasio-Bold.ttf")


@dataclass(frozen=True)
class FontSet:
    body: str
    bold: str
    title: str
    description: str


def default_dirs() -> tuple[Path, ...]:
    dirs: list[Path] = []
    windir = os.environ.get("WINDIR")
    if windir:
        dirs.append(Path(windir) / "Fonts")
    dirs.append(Path(os.environ.get("BLOGAGENT_FONT_DIR", "fonts")))
    return tuple(dirs)


def _find(names: tuple[str, ...], dirs: tuple[Path, ...]) -> Path | None:
    for name in names:
        for directory in dirs:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def _register(name: str, path: Path) -> bool:
    try:
        pdfmetrics.registerFont(TTFont(name, str(path)))
    except Exception:  # a corrupt or unsupported font file: fall back instead of crashing
        return False
    return True


@lru_cache(maxsize=8)
def load_fonts(dirs: tuple[Path, ...] | None = None) -> FontSet:
    """Find and register the body and title fonts, falling back to built-in fonts."""
    search = dirs if dirs is not None else default_dirs()

    body, bold, body_desc = "Helvetica", "Helvetica-Bold", "Helvetica (built-in)"
    regular = _find(_BODY, search)
    if regular is not None and _register("BA-Body", regular):
        family = {
            "normal": "BA-Body",
            "bold": "BA-Body",
            "italic": "BA-Body",
            "boldItalic": "BA-Body",
        }
        variants = (
            ("bold", "BA-Body-Bold", _BODY_BOLD),
            ("italic", "BA-Body-Italic", _BODY_ITALIC),
            ("boldItalic", "BA-Body-BoldItalic", _BODY_BOLD_ITALIC),
        )
        for key, name, names in variants:
            path = _find(names, search)
            if path is not None and _register(name, path):
                family[key] = name
        registerFontFamily("BA-Body", **family)
        body = "BA-Body"
        bold = family["bold"] if family["bold"] != "BA-Body" else "Helvetica-Bold"
        body_desc = regular.name

    title, title_desc = "Times-Bold", "Times-Bold (built-in)"
    title_path = _find(_TITLE, search)
    if title_path is not None and _register("BA-Title", title_path):
        title, title_desc = "BA-Title", title_path.name

    return FontSet(body, bold, title, f"body {body_desc}, title {title_desc}")
