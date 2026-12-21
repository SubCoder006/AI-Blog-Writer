import json
import re
import sys
from typing import TypeVar

from groq import Groq, RateLimitError
from pydantic import BaseModel
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

PRIMARY = "llama-3.3-70b-versatile"
FALLBACK = "llama-3.1-8b-instant"

T = TypeVar("T", bound=BaseModel)
MAX_ATTEMPTS = 4
MAX_RETRY_AFTER = 60.0
_BACKOFF = wait_exponential(multiplier=2, min=2, max=30)


def _wait_for_rate_limit(retry_state: RetryCallState) -> float:
    """Wait as long as Groq's retry-after header says (capped), else back off exponentially."""
    outcome = retry_state.outcome
    exc = outcome.exception() if outcome is not None else None
    response = getattr(exc, "response", None)
    header = response.headers.get("retry-after") if response is not None else None
    if header:
        try:
            return min(float(header), MAX_RETRY_AFTER)
        except ValueError:
            pass
    return float(_BACKOFF(retry_state))


def _announce(retry_state: RetryCallState) -> None:
    action = retry_state.next_action
    seconds = action.sleep if action is not None else 0
    print(
        f"Rate limited by Groq. Waiting {seconds:.0f}s "
        f"(attempt {retry_state.attempt_number} of {MAX_ATTEMPTS})...",
        file=sys.stderr,
    )


class LLMClient:
    def __init__(self, api_key: str, primary: str = PRIMARY, fallback: str = FALLBACK) -> None:
        self._client = Groq(api_key=api_key, max_retries=0)
        self._primary = primary
        self._fallback = fallback

    @retry(
        retry=retry_if_exception_type(RateLimitError),
        wait=_wait_for_rate_limit,
        stop=stop_after_attempt(MAX_ATTEMPTS),
        before_sleep=_announce,
        reraise=True,
    )
    def _call(self, model: str, system: str, user: str) -> str:
        resp = self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.4,
        )
        return resp.choices[0].message.content or ""

    def complete(self, system: str, user: str) -> str:
        try:
            return self._call(self._primary, system, user)
        except RateLimitError:
            return self._call(self._fallback, system, user)

    def complete_json(self, system: str, user: str, schema: type[T], max_repairs: int = 1) -> T:
        schema_hint = json.dumps(schema.model_json_schema())
        sys_prompt = f"{system}\n\nReply with ONLY valid JSON matching this schema:\n{schema_hint}"
        prompt = user
        for attempt in range(max_repairs + 1):
            raw = self.complete(sys_prompt, prompt)
            try:
                return schema.model_validate_json(_extract_json(raw))
            except ValueError as exc:  # pydantic.ValidationError subclasses ValueError
                if attempt == max_repairs:
                    raise
                prompt = (
                    f"{user}\n\nYour previous reply was invalid: {exc}\nReturn corrected JSON only."
                )
        raise AssertionError("unreachable")


def _extract_json(text: str) -> str:
    """Strip code fences and surrounding prose, keeping the outermost JSON object."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text
