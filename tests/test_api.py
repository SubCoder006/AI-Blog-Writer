from fastapi.testclient import TestClient

from blogagent.api import create_app
from blogagent.jobs import Job, JobManager
from blogagent.service import Settings


def _settings(
    api_key: str | None = None, groq_key: str | None = "k", origins: tuple[str, ...] = ()
) -> Settings:
    return Settings(
        groq_key=groq_key,
        tavily_key=None,
        primary="p",
        fallback="f",
        cache_path="unused.db",
        api_key=api_key,
        origins=origins,
    )


def _runner(job: Job) -> None:
    job.title = "A Valid Title"
    job.markdown = "# A Valid Title\n\nbody"
    job.words = 120
    job.pages = 1
    job.pdf = b"%PDF-fake"
    job.editor_approved = True
    job.stage = "done"


def _boom(job: Job) -> None:
    raise RuntimeError("internal detail")


def _client(runner=_runner, **kwargs) -> TestClient:  # type: ignore[no-untyped-def]
    manager = JobManager(runner, run_inline=True)
    return TestClient(create_app(manager, _settings(**kwargs)))


def _start(client: TestClient, headers: dict[str, str] | None = None) -> str:
    resp = client.post("/jobs", json={"topic": "RAG basics"}, headers=headers)
    assert resp.status_code == 202
    return str(resp.json()["id"])


def test_health_reports_configuration() -> None:
    assert _client().get("/health").json() == {"status": "ok", "configured": True}
    assert _client(groq_key=None).get("/health").json()["configured"] is False


def test_full_flow() -> None:
    client = _client()
    job_id = _start(client)
    view = client.get(f"/jobs/{job_id}").json()
    assert view["status"] == "done"
    assert view["pages"] == 1
    assert view["approved"] is False
    md = client.get(f"/jobs/{job_id}/markdown")
    assert md.text.startswith("# A Valid Title")
    approved = client.post(f"/jobs/{job_id}/approve").json()
    assert approved["approved"] is True


def test_pdf_inline_and_download() -> None:
    client = _client()
    job_id = _start(client)
    inline = client.get(f"/jobs/{job_id}/pdf")
    assert inline.content.startswith(b"%PDF")
    assert inline.headers["content-type"] == "application/pdf"
    assert inline.headers["content-disposition"].startswith("inline")
    download = client.get(f"/jobs/{job_id}/pdf", params={"download": "true"})
    assert download.headers["content-disposition"].startswith("attachment")
    assert "a-valid-title.pdf" in download.headers["content-disposition"]


def test_unknown_job_is_404() -> None:
    assert _client().get("/jobs/nope").status_code == 404


def test_failed_job_blocks_results() -> None:
    client = _client(runner=_boom)
    job_id = _start(client)
    view = client.get(f"/jobs/{job_id}").json()
    assert view["status"] == "failed"
    assert "internal detail" not in view["error"]
    assert client.get(f"/jobs/{job_id}/pdf").status_code == 409
    assert client.get(f"/jobs/{job_id}/markdown").status_code == 409
    assert client.post(f"/jobs/{job_id}/approve").status_code == 409


def test_validation_rejects_bad_input() -> None:
    client = _client()
    assert client.post("/jobs", json={"topic": "  "}).status_code == 422
    assert client.post("/jobs", json={"topic": "RAG", "sections": 2}).status_code == 422
    assert client.post("/jobs", json={"topic": "RAG", "words_per_section": 10}).status_code == 422


def test_unconfigured_server_returns_503() -> None:
    assert _client(groq_key=None).post("/jobs", json={"topic": "RAG basics"}).status_code == 503


def test_api_key_required_when_set() -> None:
    client = _client(api_key="secret")
    assert client.post("/jobs", json={"topic": "RAG basics"}).status_code == 401
    wrong = {"X-API-Key": "nope"}
    assert client.post("/jobs", json={"topic": "RAG basics"}, headers=wrong).status_code == 401
    right = {"X-API-Key": "secret"}
    job_id = _start(client, right)
    assert client.get(f"/jobs/{job_id}", headers=right).status_code == 200
    assert client.get("/health").status_code == 200  # health stays open


def test_cors_header_for_allowed_origin() -> None:
    origin = "https://my-app.vercel.app"
    client = _client(origins=(origin,))
    resp = client.get("/health", headers={"Origin": origin})
    assert resp.headers["access-control-allow-origin"] == origin
