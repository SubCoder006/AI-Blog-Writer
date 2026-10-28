import trafilatura

MAX_CHARS = 4000  # roughly 1,000 tokens per page


def extract_text(url: str, max_chars: int = MAX_CHARS) -> str:
    """Download a page and return clean main-content text, or '' on failure."""
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        return ""
    text = trafilatura.extract(downloaded, include_comments=False, include_tables=False)
    return (text or "")[:max_chars]
