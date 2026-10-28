from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from groq import RateLimitError
from tenacity import wait_none

from blogagent.llm import FALLBACK, PRIMARY, LLMClient


def _ok(text: str) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def _rate_limit() -> RateLimitError:
    req = httpx.Request("POST", "https://api.groq.com")
    return RateLimitError("429", response=httpx.Response(429, request=req), body=None)


@pytest.fixture
def mock_groq() -> MagicMock:
    return MagicMock()


@pytest.fixture
def client(mock_groq: MagicMock, monkeypatch: pytest.MonkeyPatch) -> LLMClient:
    # Remove the real backoff sleeps so tests run instantly
    monkeypatch.setattr(LLMClient._call.retry, "wait", wait_none())
    c = LLMClient(api_key="test")
    c._client = mock_groq
    return c


def test_returns_primary_response(client: LLMClient, mock_groq: MagicMock) -> None:
    mock_groq.chat.completions.create.return_value = _ok("hello")
    assert client.complete("sys", "user") == "hello"
    assert mock_groq.chat.completions.create.call_count == 1


def test_falls_back_when_primary_stays_rate_limited(
    client: LLMClient, mock_groq: MagicMock
) -> None:
    def fake_create(**kwargs: Any) -> SimpleNamespace:
        if kwargs["model"] == PRIMARY:
            raise _rate_limit()
        return _ok("from fallback")

    mock_groq.chat.completions.create.side_effect = fake_create
    assert client.complete("sys", "user") == "from fallback"

    models = [c.kwargs["model"] for c in mock_groq.chat.completions.create.call_args_list]
    assert models == [PRIMARY] * 4 + [FALLBACK]  # 4 retries, then one fallback call
