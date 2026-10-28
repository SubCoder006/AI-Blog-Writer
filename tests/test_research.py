from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import trafilatura

from blogagent.research.cache import ResearchCache
from blogagent.research.extract import extract_text
from blogagent.research.search import Searcher
from blogagent.schemas import Source


@pytest.fixture
def cache(tmp_path: Path) -> ResearchCache:
    return ResearchCache(tmp_path / "c.db")


def _src(n: int = 1) -> list[Source]:
    return [Source(url=f"https://example.com/{n}", title=f"T{n}", snippet=f"S{n}")]


# ---- cache ----


def test_cache_search_miss_returns_none(cache: ResearchCache) -> None:
    assert cache.get_search("nothing") is None


def test_cache_search_round_trip(cache: ResearchCache) -> None:
    cache.put_search("langgraph", _src())
    assert cache.get_search("langgraph") == _src()


def test_cache_search_normalizes_query(cache: ResearchCache) -> None:
    cache.put_search("  Foo ", _src())
    assert cache.get_search("foo") == _src()


def test_cache_page_round_trip(cache: ResearchCache) -> None:
    assert cache.get_page("https://x.com") is None
    cache.put_page("https://x.com", "hello")
    assert cache.get_page("https://x.com") == "hello"


def test_cache_close(tmp_path: Path) -> None:
    c = ResearchCache(tmp_path / "d.db")
    c.close()


# ---- extract ----


def test_extract_returns_empty_when_download_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(trafilatura, "fetch_url", lambda url: None)
    assert extract_text("https://x.com") == ""


def test_extract_truncates_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(trafilatura, "fetch_url", lambda url: "<html></html>")
    monkeypatch.setattr(trafilatura, "extract", lambda *a, **k: "a" * 100)
    assert extract_text("https://x.com", max_chars=10) == "a" * 10


def test_extract_handles_none_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(trafilatura, "fetch_url", lambda url: "<html></html>")
    monkeypatch.setattr(trafilatura, "extract", lambda *a, **k: None)
    assert extract_text("https://x.com") == ""


# ---- search ----


def test_search_uses_cache_on_repeat(cache: ResearchCache, monkeypatch: pytest.MonkeyPatch) -> None:
    s = Searcher(cache)
    fake = MagicMock(return_value=_src())
    monkeypatch.setattr(s, "_ddg_search", fake)
    s.search("topic")
    s.search("topic")
    assert fake.call_count == 1


def test_search_does_not_cache_empty_results(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Searcher(cache)
    fake = MagicMock(return_value=[])
    monkeypatch.setattr(s, "_ddg_search", fake)
    assert s.search("topic") == []
    s.search("topic")
    assert fake.call_count == 2


def test_tavily_budget_then_ddg_fallback(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Searcher(cache, max_tavily_queries=3)
    tavily = MagicMock()
    tavily.search.return_value = {
        "results": [{"url": "https://t.com", "title": "T", "content": "C"}]
    }
    s._tavily = tavily
    ddg = MagicMock(return_value=_src(9))
    monkeypatch.setattr(s, "_ddg_search", ddg)

    for q in ("q1", "q2", "q3"):
        assert s.search(q)[0].url == "https://t.com"
    assert tavily.search.call_count == 3
    assert ddg.call_count == 0

    assert s.search("q4")[0].url == "https://example.com/9"  # budget spent
    assert tavily.search.call_count == 3
    assert ddg.call_count == 1


def test_tavily_failure_falls_back_to_ddg(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = Searcher(cache)
    tavily = MagicMock()
    tavily.search.side_effect = RuntimeError("boom")
    s._tavily = tavily
    monkeypatch.setattr(s, "_ddg_search", MagicMock(return_value=_src()))
    assert s.search("q") == _src()
    assert s._tavily_budget == 2  # failed call still spent budget


def test_ddg_search_parses_results(cache: ResearchCache, monkeypatch: pytest.MonkeyPatch) -> None:
    raw: list[dict[str, Any]] = [{"href": "https://d.com", "title": "D", "body": "B"}]
    fake_ddgs = MagicMock()
    fake_ddgs.return_value.text.return_value = raw
    monkeypatch.setattr("blogagent.research.search.DDGS", fake_ddgs)
    assert Searcher(cache).search("q") == [Source(url="https://d.com", title="D", snippet="B")]


def test_ddg_search_failure_returns_empty(
    cache: ResearchCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_ddgs = MagicMock()
    fake_ddgs.return_value.text.side_effect = RuntimeError("rate limited")
    monkeypatch.setattr("blogagent.research.search.DDGS", fake_ddgs)
    assert Searcher(cache).search("q") == []
