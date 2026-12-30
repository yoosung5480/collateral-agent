"""FastAPI의 HTTP 경계. 작업 실행과 저장은 src.runs에 위임한다."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src import config
from src.runs import CreateJobRequest, JobNotFound, JobNotReady, JobService


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=config.MAX_CHAT_LENGTH)


def create_app(
    *, runtime_root: Path = config.RUNTIME_ROOT, database_path: Path = config.DATABASE_PATH
) -> FastAPI:
    jobs = JobService(runtime_root=runtime_root, database_path=database_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        jobs.restore()
        yield

    app = FastAPI(title="담보물배분표 클라이언트 웹서비스", version="3.0.0", lifespan=lifespan)

    @app.exception_handler(JobNotFound)
    @app.exception_handler(JobNotReady)
    async def job_error(request: Request, exc: Exception) -> JSONResponse:
        status = 404 if isinstance(exc, JobNotFound) else 409
        return JSONResponse(status_code=status, content={"detail": str(exc)})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return jobs.health()

    @app.post("/api/jobs")
    def create_job(request: CreateJobRequest) -> dict[str, Any]:
        return jobs.submit(request)

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        return jobs.get(job_id)

    @app.get("/api/jobs/{job_id}/download")
    def download_job(job_id: str) -> FileResponse:
        return FileResponse(
            jobs.download_path(job_id),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=config.WORKBOOK_NAME,
        )

    @app.post("/api/jobs/{job_id}/rag/build")
    def build_rag(job_id: str) -> dict[str, Any]:
        return jobs.reports.build_index(job_id)

    @app.post("/api/jobs/{job_id}/chat")
    def chat(job_id: str, request: ChatRequest) -> dict[str, Any]:
        return jobs.reports.chat(job_id, request.message)

    @app.get("/api/dashboard")
    def user_dashboard() -> dict[str, Any]:
        return jobs.dashboard()

    @app.get("/api/developer/dashboard")
    def developer_dashboard() -> dict[str, Any]:
        return jobs.dashboard(include_cost=True)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(config.STATIC_ROOT / "index.html")

    @app.get("/developer")
    def developer_index() -> FileResponse:
        return FileResponse(config.STATIC_ROOT / "developer.html")

    app.mount("/static", StaticFiles(directory=config.STATIC_ROOT), name="static")
    return app


app = create_app()


def main() -> None:
    import uvicorn

    uvicorn.run(app, host=config.HOST, port=config.PORT)


if __name__ == "__main__":
    main()
