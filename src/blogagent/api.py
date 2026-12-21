import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StringConstraints

from blogagent.config import BlogConfig
from blogagent.jobs import DONE, Job, JobManager
from blogagent.output import slugify
from blogagent.service import Settings


class JobRequest(BaseModel):
    topic: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    sections: int = Field(default=5, ge=3, le=7)
    words_per_section: int = Field(default=200, ge=80, le=400)


class JobView(BaseModel):
    id: str
    status: str
    stage: str
    error: str | None
    title: str
    words: int
    pages: int
    editor_approved: bool | None
    approved: bool
    created: str
    ahead: int


def _view(job: Job, ahead: int = 0) -> JobView:
    return JobView(
        id=job.id,
        status=job.status,
        stage=job.stage,
        error=job.error,
        title=job.title,
        words=job.words,
        pages=job.pages,
        editor_approved=job.editor_approved,
        approved=job.approved,
        created=job.created,
        ahead=ahead,
    )


def create_app(manager: JobManager, settings: Settings) -> FastAPI:
    app = FastAPI(title="Blog Agent API")
    if settings.origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.origins),
            allow_methods=["GET", "POST"],
            allow_headers=["*"],
        )

    def require_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
        if settings.api_key is None:
            return
        given = (x_api_key or "").encode()
        if not secrets.compare_digest(given, settings.api_key.encode()):
            raise HTTPException(status_code=401, detail="Invalid API key")

    router = APIRouter(dependencies=[Depends(require_key)])

    def find(job_id: str) -> Job:
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    def finished(job_id: str) -> Job:
        job = find(job_id)
        if job.status != DONE:
            raise HTTPException(status_code=409, detail="Job is not finished")
        return job

    @app.get("/health")
    def health() -> dict[str, object]:
        return {"status": "ok", "configured": settings.groq_key is not None}

    @router.post("/jobs", status_code=202)
    def create_job(req: JobRequest) -> JobView:
        if settings.groq_key is None:
            raise HTTPException(status_code=503, detail="Server is not configured")
        config = BlogConfig(words_per_section=req.words_per_section, num_sections=req.sections)
        job = manager.submit(req.topic, config)
        return _view(job, manager.ahead_of(job))

    @router.get("/jobs/{job_id}")
    def get_job(job_id: str) -> JobView:
        job = find(job_id)
        return _view(job, manager.ahead_of(job))

    @router.get("/jobs/{job_id}/markdown")
    def get_markdown(job_id: str) -> Response:
        job = finished(job_id)
        return Response(content=job.markdown, media_type="text/markdown; charset=utf-8")

    @router.get("/jobs/{job_id}/pdf")
    def get_pdf(job_id: str, download: bool = False) -> Response:
        job = finished(job_id)
        disposition = "attachment" if download else "inline"
        filename = f"{slugify(job.title)}.pdf"
        return Response(
            content=job.pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
        )

    @router.post("/jobs/{job_id}/approve")
    def approve(job_id: str) -> JobView:
        job = finished(job_id)
        job.approved = True
        return _view(job)

    app.include_router(router)
    return app
