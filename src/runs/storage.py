"""One in-memory job registry, backed by the existing SQLite snapshot format."""

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from copy import deepcopy
from dataclasses import asdict, fields
from pathlib import Path

from .models import JobNotFound, JobState, StepState


def decode_job(raw: str) -> JobState:
    # Older snapshots may omit newer fields or include retired ones.
    data = json.loads(raw)
    data["steps"] = [StepState(**step) for step in data.get("steps", [])]
    return JobState(**{f.name: data[f.name] for f in fields(JobState) if f.name in data})


class JobStore:
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self._jobs: dict[str, JobState] = {}
        self._lock = threading.Lock()

    def restore(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            rows = connection.execute("SELECT payload FROM jobs ORDER BY created_at").fetchall()
            for (raw,) in rows:
                job = decode_job(raw)
                if job.status in {"queued", "running"}:
                    job.fail("서버 재시작으로 중단된 작업입니다. 저장된 입력 파일로 다시 실행해 주세요.")
                    self._save(job)
                self._jobs[job.job_id] = job

    def _save(self, job: JobState) -> None:
        snapshot = json.dumps(asdict(job), ensure_ascii=False)
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute(
                """
                INSERT INTO jobs (job_id, created_at, updated_at, payload)
                VALUES (?, ?, CURRENT_TIMESTAMP, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    created_at = excluded.created_at,
                    updated_at = CURRENT_TIMESTAMP,
                    payload = excluded.payload
                """,
                (job.job_id, job.created_at, snapshot),
            )

    def add(self, job: JobState) -> None:
        with self._lock:
            self._save(job)
            self._jobs[job.job_id] = job

    def _lookup(self, job_id: str) -> JobState:
        if job_id not in self._jobs:
            raise JobNotFound("작업을 찾을 수 없습니다.")
        return self._jobs[job_id]

    def get(self, job_id: str) -> JobState:
        with self._lock:
            return deepcopy(self._lookup(job_id))

    def all(self) -> list[JobState]:
        with self._lock:
            return deepcopy(list(self._jobs.values()))

    @contextmanager
    def edit(self, job_id: str) -> Iterator[JobState]:
        """Commit a short state change. Keep file processing and model calls outside the lock."""
        with self._lock:
            job = deepcopy(self._lookup(job_id))
            yield job
            self._save(job)
            self._jobs[job_id] = job
