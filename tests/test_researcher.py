from pathlib import Path
from unittest.mock import MagicMock

import pytest

from blogagent.agents import researcher
from blogagent.agents.researcher import research, research_section
from blogagent.research.cache import ResearchCache
from blogagent.schemas import Outline, ResearchNotes, Section, Source


@pytest.fixture
def cache(tmp_path: Path) -> ResearchCache:
    return ResearchCache(tmp_path / "c.db")


def _section(queries: list[str] | None = None) -> Section:
    return Section(title="Intro", goal="Explain basics", search_queries=queries or ["q1"])


def _src(n: int) -> Source:
    return Source(url=f"https://example.com/{n}", title=f"T{n}", snippet=f"snippet {n}")


def _notes(title: str = "wrong title") -> ResearchNotes:
    return ResearchNotes(section_title=title, key_points=["a fact"])


def test_research_section_uses_llm_and_fixes_title(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    searcher = MagicMock()
    searcher.search.return_value = [_src(1)]
    monkeypatch.setattr(researcher, "extract_text", lambda url: "page text")
    llm = MagicMock()
    llm.complete_json.return_value = _notes()

    result = research_section(_section(), llm, searcher, cache)

    assert result.section_title == "Intro"  # overwritten
    assert result.sources == [_src(1)]  # filled in from search
    assert "page text" in llm.complete_json.call_args.args[1]


def test_research_section_caches_pages(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    searcher = MagicMock()
    searcher.search.return_value = [_src(1)]
    fake_extract = MagicMock(return_value="page text")
    monkeypatch.setattr(researcher, "extract_text", fake_extract)
    llm = MagicMock()
    llm.complete_json.return_value = _notes()

    research_section(_section(), llm, searcher, cache)
    research_section(_section(), llm, searcher, cache)

    assert fake_extract.call_count == 1  # second run hit the page cache


def test_research_section_falls_back_to_snippet(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    searcher = MagicMock()
    searcher.search.return_value = [_src(1)]
    monkeypatch.setattr(researcher, "extract_text", lambda url: "")
    llm = MagicMock()
    llm.complete_json.return_value = _notes()

    research_section(_section(), llm, searcher, cache)

    assert "snippet 1" in llm.complete_json.call_args.args[1]


def test_research_section_limits_pages_and_dedupes(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    searcher = MagicMock()
    searcher.search.return_value = [_src(1), _src(1), _src(2), _src(3)]
    fake_extract = MagicMock(side_effect=lambda url: f"text for {url}")
    monkeypatch.setattr(researcher, "extract_text", fake_extract)
    llm = MagicMock()
    llm.complete_json.return_value = _notes()

    research_section(_section(), llm, searcher, cache)

    assert fake_extract.call_count == 2  # MAX_PAGES_PER_SECTION


def test_research_section_without_web_data_skips_llm(cache: ResearchCache) -> None:
    searcher = MagicMock()
    searcher.search.return_value = []
    llm = MagicMock()

    result = research_section(_section(), llm, searcher, cache)

    llm.complete_json.assert_not_called()
    assert "No research found" in result.key_points[0]


def test_research_covers_every_section(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    outline = Outline(title="A Valid Title", audience="devs", sections=sections)
    searcher = MagicMock()
    searcher.search.return_value = []
    result = research({"outline": outline}, MagicMock(), searcher, cache)
    assert set(result["notes"]) == {"Section 0", "Section 1", "Section 2"}


def test_research_requires_outline(cache: ResearchCache) -> None:
    with pytest.raises(ValueError):
        research({}, MagicMock(), MagicMock(), cache)
