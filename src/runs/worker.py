"""웹 작업 한 건의 실행과 단계별 진행 상태 기록."""

import asyncio
from pathlib import Path

from src.cost_tracking import CostTracker
from src.excel_generation import WorkbookResult, load_json

from .clients import new_tracker, web_models
from .models import iso_now
from .pipeline import configure_pdf_renderer, process_documents
from .reports import Reports
from .storage import JobStore
from .uploads import CreateJobRequest, save_uploads, windows_safe_text


class JobRunner:
    def __init__(self, job_id: str, store: JobStore, reports: Reports):
        self.job_id = job_id
        self.store = store
        self.reports = reports
        self.paths = store.get(job_id).paths
        self.artifacts_dir = Path(self.paths["pipelineArtifactsDir"])
        self.ledger_dir = Path(self.paths["jobRoot"]) / "cost_tracking_data"

    def start(self, step: str, detail: str) -> None:
        with self.store.edit(self.job_id) as job:
            job.start(step, detail)

    def finish(self, step: str, detail: str) -> None:
        with self.store.edit(self.job_id) as job:
            job.finish(step, detail)

    def run(self, request: CreateJobRequest) -> None:
        """실패한 작업도 비용을 남기고, 비용 기록 자체가 실패해도 종료 상태를 저장한다."""
        try:
            tracker = new_tracker(self.job_id, self.artifacts_dir, self.ledger_dir)
            self._run_tracked(request, tracker)
        except Exception as exc:  # noqa: BLE001
            # 백그라운드 스레드의 예외는 작업 조회 API로 전달한다.
            with self.store.edit(self.job_id) as job:
                job.fail(f"{type(exc).__name__}: {exc}")

    def _run_tracked(self, request: CreateJobRequest, tracker: CostTracker) -> None:
        try:
            result = asyncio.run(self._process(request, tracker))
        except Exception as exc:
            self._save_cost(tracker, error=f"{type(exc).__name__}: {exc}")
            raise

        self.start("cost", "작업 시간과 사용량 내역을 정리하고 있습니다.")
        self._save_cost(tracker)
        self._complete(result)

    async def _process(self, request: CreateJobRequest, tracker: CostTracker) -> WorkbookResult:
        configure_pdf_renderer()
        self.start("upload", "업로드 문서 3종을 안전하게 저장하고 있습니다.")
        uploaded = save_uploads(Path(self.paths["uploadDir"]), request)
        with self.store.edit(self.job_id) as job:
            job.input_files = {key: path.name for key, path in uploaded.items()}
            job.finish("upload", "문서 3종 업로드가 완료되었습니다.")

        # 웹은 저장 시 PDF 헤더만 검사한다. 문서별 LLM 검증은 CLI에서 실행한다.
        self.start("validation", "PDF 형식 확인 결과를 정리하고 있습니다.")
        models = web_models(tracker)
        self.finish("validation", "문서 3종의 PDF 헤더를 확인했습니다.")

        result = await process_documents(
            uploaded=uploaded,
            run_id=windows_safe_text(uploaded["appraisal"].stem, default=self.job_id),
            output_root=Path(self.paths["intermediateDir"]),
            artifacts_dir=self.artifacts_dir,
            output_path=Path(self.paths["finalOutputPath"]),
            models=models,
            tracker=tracker,
            on_start=self.start,
            on_finish=self.finish,
        )
        self.start("report", "최종 엑셀 작성 계획을 바탕으로 결과 리포트를 작성하고 있습니다.")
        self.reports.initial_report(self.job_id)
        self.finish("report", "유저용 결과 리포트가 작성되었습니다.")
        return result

    def _save_cost(self, tracker: CostTracker, error: str | None = None) -> None:
        path = tracker.finalize(status="failed" if error else "success", error=error)
        summary = load_json(path)
        with self.store.edit(self.job_id) as job:
            job.cost_summary = summary
            job.paths.update(costSummaryPath=str(path), costLedgerDir=str(self.ledger_dir))

    def _complete(self, result: WorkbookResult) -> None:
        with self.store.edit(self.job_id) as job:
            job.finish("cost", "작업 내역 정리가 완료되었습니다.")
            job.status = "completed"
            job.current_step = "completed"
            job.progress = 100
            job.finished_at = iso_now()
            job.paths.update(
                manifestPath=str(result.manifest_path),
                workbookPlanPath=str(result.workbook_plan_path),
                excelFormatPlanPath=str(result.excel_format_plan_path),
                finalOutputPath=str(result.output_path),
            )
