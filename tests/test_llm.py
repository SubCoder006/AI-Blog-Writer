from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from groq import RateLimitError
from pydantic import ValidationError
from tenacity import wait_none

from blogagent.llm import (
    FALLBACK,
    PRIMARY,
    LLMClient,
    _announce,
    _extract_json,
    _wait_for_rate_limit,
)
from blogagent.schemas import Outline, Section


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


# ---- _extract_json ----


def test_extract_json_plain() -> None:
    assert _extract_json('{"a": 1}') == '{"a": 1}'


def test_extract_json_fenced() -> None:
    assert _extract_json('Here:\n```json\n{"a": 1}\n```\nDone') == '{"a": 1}'


def test_extract_json_with_surrounding_prose() -> None:
    assert _extract_json('Sure! {"a": 1} hope that helps') == '{"a": 1}'


def test_extract_json_without_braces_returns_text() -> None:
    assert _extract_json("no json here") == "no json here"


# ---- complete_json ----


def _valid_outline_json() -> str:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    return Outline(title="A Valid Title", audience="devs", sections=sections).model_dump_json()


def test_complete_json_valid_first_try(client: LLMClient, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = MagicMock(side_effect=[_valid_outline_json()])
    monkeypatch.setattr(client, "complete", fake)
    result = client.complete_json("sys", "user", Outline)
    assert result.title == "A Valid Title"
    assert fake.call_count == 1


def test_complete_json_repairs_after_bad_reply(
    client: LLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = MagicMock(side_effect=["not json", _valid_outline_json()])
    monkeypatch.setattr(client, "complete", fake)
    result = client.complete_json("sys", "user", Outline)
    assert len(result.sections) == 3
    assert fake.call_count == 2
    repair_prompt = fake.call_args_list[1].args[1]
    assert "previous reply was invalid" in repair_prompt


def test_complete_json_raises_when_repair_fails(
    client: LLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = MagicMock(side_effect=["bad", "still bad"])
    monkeypatch.setattr(client, "complete", fake)
    with pytest.raises(ValidationError):
        client.complete_json("sys", "user", Outline)
    assert fake.call_count == 2  # one try + one repair, then it stops


# ---- rate-limit waiting ----


def _rate_limit_with(headers: dict[str, str]) -> RateLimitError:
    req = httpx.Request("POST", "https://api.groq.com")
    resp = httpx.Response(429, request=req, headers=headers)
    return RateLimitError("429", response=resp, body=None)


def _retry_state(exc: BaseException, attempt: int = 1) -> Any:
    return SimpleNamespace(outcome=SimpleNamespace(exception=lambda: exc), attempt_number=attempt)


def test_wait_honors_retry_after() -> None:
    state = _retry_state(_rate_limit_with({"retry-after": "7"}))
    assert _wait_for_rate_limit(state) == 7.0


def test_wait_caps_retry_after() -> None:
    state = _retry_state(_rate_limit_with({"retry-after": "600"}))
    assert _wait_for_rate_limit(state) == 60.0


def test_wait_uses_backoff_without_header() -> None:
    assert _wait_for_rate_limit(_retry_state(_rate_limit())) == 2.0


def test_wait_ignores_unparseable_header() -> None:
    state = _retry_state(_rate_limit_with({"retry-after": "soon"}))
    assert _wait_for_rate_limit(state) == 2.0


def test_announce_prints_wait(capsys: pytest.CaptureFixture[str]) -> None:
    state = SimpleNamespace(next_action=SimpleNamespace(sleep=3), attempt_number=1)
    _announce(state)  # type: ignore[arg-type]
    assert "Waiting 3s" in capsys.readouterr().err
