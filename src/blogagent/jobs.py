import logging
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime

from groq import RateLimitError
from pydantic import ValidationError

from blogagent.config import BlogConfig

log = logging.getLogger("blogagent.jobs")

QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"


@dataclass
class Job:
    id: str
    topic: str
    config: BlogConfig
    status: str = QUEUED
    stage: str = ""
    error: str | None = None
    approved: bool = False
    editor_approved: bool | None = None
    title: str = ""
    markdown: str = ""
    words: int = 0
    pages: int = 0
    pdf: bytes = b""
    created: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


Runner = Callable[[Job], None]


class JobTimeout(Exception):
    """Raised between pipeline stages when a job has run past its time limit."""


def public_error(exc: Exception) -> str:
    """A message that is safe to show users. Full details go to the server log."""
    if isinstance(exc, JobTimeout):
        return "This post took too long and was stopped. Try fewer or shorter sections."
    if isinstance(exc, RateLimitError):
        return "The AI service is rate limited right now. Please try again in a minute."
    if isinstance(exc, ValidationError):
        return "The AI returned output in an unexpected format. Please try again."
    return "Something went wrong while writing the post. Please try again."


class JobManager:
    """Keeps jobs in memory and runs them one at a time on a single worker thread."""

    def __init__(self, runner: Runner, max_jobs: int = 50, run_inline: bool = False) -> None:
        self._runner = runner
        self._max_jobs = max_jobs
        self._inline = run_inline  # tests run jobs synchronously
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1)

    def submit(self, topic: str, config: BlogConfig) -> Job:
        job = Job(id=uuid.uuid4().hex, topic=topic, config=config)
        with self._lock:
            self._jobs[job.id] = job
            self._evict()
        if self._inline:
            self._execute(job)
        else:
            self._executor.submit(self._execute, job)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def ahead_of(self, job: Job) -> int:
        """Unfinished jobs submitted before this one. 0 if it is running or finished."""
        if job.status != QUEUED:
            return 0
        with self._lock:
            ahead = 0
            for other in self._jobs.values():
                if other.id == job.id:
                    break
                if other.status in (QUEUED, RUNNING):
                    ahead += 1
            return ahead

    def _evict(self) -> None:
        """Drop the oldest finished jobs once there are too many. Never drops active ones."""
        while len(self._jobs) > self._max_jobs:
            victim = next((j.id for j in self._jobs.values() if j.status in (DONE, FAILED)), None)
            if victim is None:
                break
            del self._jobs[victim]

    def _execute(self, job: Job) -> None:
        job.status = RUNNING
        try:
            self._runner(job)
        except Exception as exc:
            log.exception("job %s failed", job.id)
            job.error = public_error(exc)
            job.status = FAILED
        else:
            job.status = DONE
