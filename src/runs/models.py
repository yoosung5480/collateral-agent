"""Persisted job state. Field names match existing SQLite snapshots."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal


def iso_now() -> str:
    return datetime.now(UTC).isoformat()


STEP_DEFINITIONS = [
    ("upload", "업로드 파일 저장", "문서 업로드 확인"),
    ("validation", "입력 PDF 형식 검사", "문서 형식 확인"),
    ("parse", "3종 PDF 병렬 문서 인식", "문서 내용 인식"),
    ("manifest", "실행 manifest 생성", "분석 기준 확정"),
    ("merge", "등기부 담보설정 병합", "등기 정보 병합"),
    ("realEstate", "부동산 가치평가 대조", "부동산 평가 대조"),
    ("machineryBase", "기계기구 담보 그룹 구성", "기계기구 기준 구성"),
    ("machineryMatch", "기계기구 저당목록 대조", "기계기구 목록 대조"),
    ("workbookPlan", "Excel 작성 계획 검증", "엑셀 작성 계획"),
    ("format", "Excel 서식 계획 생성", "엑셀 서식 최적화"),
    ("excel", "최종 Excel 생성", "최종 파일 생성"),
    ("report", "결과 리포트 작성", "결과 리포트 작성"),
    ("cost", "비용/토큰 내역 저장", "작업 내역 정리"),
]

JobStatus = Literal["queued", "running", "completed", "failed"]
StepStatus = Literal["pending", "running", "completed", "failed"]


@dataclass
class StepState:
    id: str
    label: str
    client_label: str
    status: StepStatus = "pending"
    detail: str = "대기 중"
    started_at: str | None = None
    finished_at: str | None = None


@dataclass
class JobState:
    job_id: str
    status: JobStatus = "queued"
    current_step: str = "queued"
    created_at: str = field(default_factory=iso_now)
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    progress: int = 0
    input_files: dict[str, str] = field(default_factory=dict)
    paths: dict[str, str] = field(default_factory=dict)
    steps: list[StepState] = field(default_factory=list)
    cost_summary: dict[str, Any] | None = None
    rag_cost_summary: dict[str, Any] | None = None
    rag_ready: bool = False
    rag_chunk_count: int = 0
    initial_report: str | None = None
    chat_history: list[dict[str, Any]] = field(default_factory=list)

    def start(self, step_id: str, detail: str) -> None:
        self.status = "running"
        self.current_step = step_id
        self.started_at = self.started_at or iso_now()
        step = self._step(step_id)
        step.status = "running"
        step.detail = detail
        step.started_at = iso_now()
        step.finished_at = None

    def finish(self, step_id: str, detail: str) -> None:
        step = self._step(step_id)
        step.status = "completed"
        step.detail = detail
        step.finished_at = iso_now()
        completed = sum(item.status == "completed" for item in self.steps)
        self.progress = int(completed / len(self.steps) * 100)

    def fail(self, error: str) -> None:
        self.status = "failed"
        self.error = error
        self.finished_at = iso_now()
        for step in self.steps:
            if step.id == self.current_step:
                step.status = "failed"
                step.detail = "처리 중 오류가 발생했습니다. 담당자 확인이 필요합니다."
                step.finished_at = self.finished_at

    def _step(self, step_id: str) -> StepState:
        return next(step for step in self.steps if step.id == step_id)


def make_steps() -> list[StepState]:
    return [
        StepState(id=step_id, label=label, client_label=client_label)
        for step_id, label, client_label in STEP_DEFINITIONS
    ]


class JobNotFound(Exception):
    """The requested job or its saved result is missing."""


class JobNotReady(Exception):
    """The requested operation requires a completed job."""
