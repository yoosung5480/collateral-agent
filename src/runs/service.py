"""FastAPI와 독립적으로 호출하는 작업 생성, 조회, 다운로드 및 보고서 API."""

import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from src import config

from .models import JobNotFound, JobNotReady, JobState, make_steps
from .reports import Reports
from .storage import JobStore
from .uploads import CreateJobRequest, paths_for_job
from .views import dashboard, display_time, serialize_job
from .worker import JobRunner


class JobService:
    def __init__(self, *, runtime_root: Path, database_path: Path):
        self.runtime_root = runtime_root
        self.store = JobStore(database_path)
        self.reports = Reports(self.store)

    def restore(self) -> None:
        self.store.restore()

    def health(self) -> dict[str, str]:
        return {
            "status": "ok",
            "frameworkRoot": str(config.SRC_ROOT),
            "runtimeRoot": str(self.runtime_root),
            "databasePath": str(self.store.database_path),
            "chatModel": config.MINI_MODEL_NAME,
            "embeddingModel": config.EMBEDDING_MODEL_NAME,
            "ragThreadId": config.RAG_THREAD_ID,
        }

    def submit(self, request: CreateJobRequest) -> dict[str, Any]:
        job_id = f"{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}"
        job = JobState(
            job_id=job_id,
            paths=paths_for_job(self.runtime_root, job_id),
            steps=make_steps(),
            input_files={
                "registry": request.registry.filename,
                "appraisal": request.appraisal.filename,
                "mortgage_list": request.mortgage_list.filename,
            },
        )
        self.store.add(job)
        runner = JobRunner(job_id, self.store, self.reports)
        threading.Thread(target=runner.run, args=(request,), daemon=True).start()
        url = f"/api/jobs/{job_id}"
        return {
            "jobId": job_id,
            "requestTime": display_time(job.created_at),
            "inputFiles": job.input_files,
            "statusUrl": url,
            "downloadUrl": f"{url}/download",
            "chatStartUrl": f"{url}/rag/build",
            "chatUrl": f"{url}/chat",
        }

    def get(self, job_id: str) -> dict[str, Any]:
        return serialize_job(self.store.get(job_id), include_cost=False)

    def download_path(self, job_id: str) -> Path:
        job = self.store.get(job_id)
        if job.status != "completed":
            raise JobNotReady("아직 완료되지 않은 작업입니다.")
        path = Path(job.paths["finalOutputPath"])
        if not path.is_file():
            raise JobNotFound("최종 Excel 파일을 찾을 수 없습니다.")
        return path

    def dashboard(self, *, include_cost: bool = False) -> dict[str, Any]:
        return dashboard(self.store.all(), include_cost=include_cost)
