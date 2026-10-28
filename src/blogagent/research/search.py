from typing import Any

from duckduckgo_search import DDGS
from tavily import TavilyClient

from blogagent.research.cache import ResearchCache
from blogagent.schemas import Source


class Searcher:
    def __init__(
        self,
        cache: ResearchCache,
        tavily_key: str | None = None,
        max_tavily_queries: int = 3,
    ) -> None:
        self._cache = cache
        self._tavily = TavilyClient(api_key=tavily_key) if tavily_key else None
        self._tavily_budget = max_tavily_queries

    def search(self, query: str, max_results: int = 3) -> list[Source]:
        cached = self._cache.get_search(query)
        if cached is not None:
            return cached

        results: list[Source] = []
        if self._tavily is not None and self._tavily_budget > 0:
            try:
                self._tavily_budget -= 1
                results = self._tavily_search(query, max_results)
            except Exception:  # noqa: BLE001 - any Tavily failure falls back to DuckDuckGo
                results = []
        if not results:
            results = self._ddg_search(query, max_results)

        if results:
            self._cache.put_search(query, results)
        return results

    def _tavily_search(self, query: str, max_results: int) -> list[Source]:
        assert self._tavily is not None
        resp: dict[str, Any] = self._tavily.search(query=query, max_results=max_results)
        return [
            Source(url=r["url"], title=r.get("title", ""), snippet=r.get("content", ""))
            for r in resp.get("results", [])
        ]

    def _ddg_search(self, query: str, max_results: int) -> list[Source]:
        try:
            raw = DDGS().text(query, max_results=max_results)
        except Exception:  # noqa: BLE001 - DDG rate limits are common; degrade to no results
            return []
        return [
            Source(url=r["href"], title=r.get("title", ""), snippet=r.get("body", "")) for r in raw
        ]
