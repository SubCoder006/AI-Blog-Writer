import unicodedata

_REPLACEMENTS = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2212": "-",
    "\u00a0": " ",
    "\u202f": " ",
    "\u2009": " ",
    "\u200a": " ",
    "\u2002": " ",
    "\u2003": " ",
    "\u200b": "",
    "\u200c": "",
    "\u200d": "",
    "\ufeff": "",
    "\u2192": "->",
    "\u2190": "<-",
    "\u2248": "~",
    "\u2264": "<=",
    "\u2265": ">=",
}


def normalize_text(text: str) -> str:
    """Replace look-alike Unicode (non-breaking hyphens, odd spaces) with plain ASCII."""
    return "".join(_REPLACEMENTS.get(ch, ch) for ch in text)


def pdf_safe(text: str) -> str:
    """Keep only characters that ReportLab's built-in fonts (Windows-1252) can draw."""
    out: list[str] = []
    for ch in normalize_text(text):
        try:
            ch.encode("cp1252")
            out.append(ch)
        except UnicodeEncodeError:
            ascii_form = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
            out.append(ascii_form or "?")
    return "".join(out)
