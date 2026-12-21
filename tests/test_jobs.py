import time
from pathlib import Path

import httpx
import pytest
from groq import RateLimitError
from pydantic import ValidationError

from blogagent.config import BlogConfig
from blogagent.jobs import DONE, FAILED, Job, JobManager, public_error
from blogagent.schemas import Section


def _ok(job: Job) -> None:
    job.title = "T"


def _boom(job: Job) -> None:
    raise RuntimeError("secret internal detail")


def test_inline_job_succeeds() -> None:
    manager = JobManager(_ok, run_inline=True)
    job = manager.submit("topic", BlogConfig())
    assert job.status == DONE
    assert job.title == "T"
    assert manager.get(job.id) is job


def test_failed_job_hides_internal_details() -> None:
    job = JobManager(_boom, run_inline=True).submit("topic", BlogConfig())
    assert job.status == FAILED
    assert job.error is not None
    assert "secret" not in job.error


def test_unknown_job_is_none() -> None:
    assert JobManager(_ok, run_inline=True).get("nope") is None


def test_public_error_messages() -> None:
    req = httpx.Request("POST", "https://api.groq.com")
    rate = RateLimitError("429", response=httpx.Response(429, request=req), body=None)
    assert "rate limited" in public_error(rate)
    with pytest.raises(ValidationError) as info:
        Section.model_validate({})
    assert "unexpected format" in public_error(info.value)
    assert "Something went wrong" in public_error(RuntimeError("x"))


def test_old_finished_jobs_are_evicted() -> None:
    manager = JobManager(_ok, max_jobs=2, run_inline=True)
    first = manager.submit("a", BlogConfig())
    manager.submit("b", BlogConfig())
    manager.submit("c", BlogConfig())
    assert manager.get(first.id) is None


def test_background_worker_runs_job(tmp_path: Path) -> None:
    manager = JobManager(_ok)
    job = manager.submit("topic", BlogConfig())
    for _ in range(100):
        if job.status == DONE:
            break
        time.sleep(0.02)
    assert job.status == DONE
