import json
import sqlite3
from pathlib import Path

from blogagent.schemas import Source


class ResearchCache:
    def __init__(self, path: str | Path = "research_cache.db") -> None:
        self._conn = sqlite3.connect(str(path))
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS searches (
                query TEXT PRIMARY KEY,
                results TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pages (
                url TEXT PRIMARY KEY,
                text TEXT NOT NULL
            );
            """
        )

    def get_search(self, query: str) -> list[Source] | None:
        row = self._conn.execute(
            "SELECT results FROM searches WHERE query = ?", (query.strip().lower(),)
        ).fetchone()
        if row is None:
            return None
        return [Source(**item) for item in json.loads(row[0])]

    def put_search(self, query: str, results: list[Source]) -> None:
        payload = json.dumps([s.model_dump() for s in results])
        self._conn.execute(
            "INSERT OR REPLACE INTO searches (query, results) VALUES (?, ?)",
            (query.strip().lower(), payload),
        )
        self._conn.commit()

    def get_page(self, url: str) -> str | None:
        row = self._conn.execute("SELECT text FROM pages WHERE url = ?", (url,)).fetchone()
        return None if row is None else str(row[0])

    def put_page(self, url: str, text: str) -> None:
        self._conn.execute("INSERT OR REPLACE INTO pages (url, text) VALUES (?, ?)", (url, text))
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
