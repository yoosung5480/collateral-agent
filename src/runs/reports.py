"""작업별 초기 리포트, 검색 인덱스 및 대화 기록."""

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rag_chat import RagChatManager
from src import config
from src.cost_tracking import CostTracker
from src.excel_generation import load_json

from .clients import chat_model, embeddings
from .models import JobNotReady, JobState, iso_now
from .storage import JobStore
from .views import compact_cost_summary


@dataclass
class RagSession:
    manager: RagChatManager
    cost_tracker: CostTracker


def create_session(job: JobState) -> RagSession:
    tracker = CostTracker(
        run_id=f"{job.job_id}_rag",
        artifact_dir=Path(job.paths["ragDir"]) / "cost_tracking",
        ledger_dir=Path(job.paths["jobRoot"]) / "cost_tracking_data",
        pricing_path=config.PRICING_PATH,
    )
    manager = RagChatManager(
        pipeline_artifacts_dir=Path(job.paths["pipelineArtifactsDir"]),
        framework_output_dir=Path(job.paths["intermediateDir"]),
        rag_dir=Path(job.paths["ragDir"]),
        chat_model=chat_model(tracker),
        embeddings=embeddings(),
        cost_tracker=tracker,
        thread_id=config.RAG_THREAD_ID,
    )
    return RagSession(manager, tracker)


def usage_summary(session: RagSession) -> dict[str, Any]:
    cost_summary_path = session.cost_tracker.finalize(status="success")
    llm_summary = compact_cost_summary(load_json(cost_summary_path)) or {}
    embedding_summary = session.manager.usage_summary()
    embedding_tokens = int(embedding_summary.get("embeddingTokens") or 0)
    embedding_cost = float(embedding_summary.get("embeddingEstimatedCostUsd") or 0)
    return {
        "status": "success",
        "threadId": config.RAG_THREAD_ID,
        "llm": llm_summary,
        "embedding": embedding_summary,
        "totalTokens": int(llm_summary.get("totalTokens") or 0) + embedding_tokens,
        "estimatedTotalCostUsd": float(llm_summary.get("estimatedTotalCostUsd") or 0) + embedding_cost,
        "costSummaryPath": str(cost_summary_path),
        "usageSummaryPath": str(session.manager.usage_path),
    }


def record_usage(job: JobState, summary: dict[str, Any]) -> None:
    job.rag_cost_summary = summary
    job.paths["ragCostSummaryPath"] = summary["costSummaryPath"]
    job.paths["ragUsageSummaryPath"] = summary["usageSummaryPath"]


class Reports:
    def __init__(self, store: JobStore):
        self.store = store
        self._sessions: dict[str, RagSession] = {}
        self._lock = threading.Lock()

    def _session(self, job_id: str, *, require_completed: bool = True) -> RagSession:
        job = self.store.get(job_id)
        if require_completed and job.status != "completed":
            raise JobNotReady("작업 완료 후 채팅을 시작할 수 있습니다.")
        with self._lock:
            if job_id not in self._sessions:
                self._sessions[job_id] = create_session(job)
            return self._sessions[job_id]

    def initial_report(self, job_id: str) -> dict[str, Any]:
        session = self._session(job_id, require_completed=False)
        manager = session.manager
        report = manager.load_initial_report() if manager.report_path.exists() else manager.initial_report()
        usage = usage_summary(session)
        with self.store.edit(job_id) as job:
            record_usage(job, usage)
            job.initial_report = report["report"]
            job.paths["initialReportPath"] = report["reportPath"]
            if not any(item.get("type") == "initial_report" for item in job.chat_history):
                job.chat_history.append(
                    {
                        "role": "assistant",
                        "message": report["report"],
                        "createdAt": iso_now(),
                        "type": "initial_report",
                    }
                )
        return {**report, "ragCostSummary": usage}

    def build_index(self, job_id: str) -> dict[str, Any]:
        session = self._session(job_id)
        index = session.manager.build_index()
        report = self.initial_report(job_id)
        with self.store.edit(job_id) as job:
            job.rag_ready = True
            job.rag_chunk_count = int(index["chunkCount"])
            job.paths["ragIndexPath"] = index["ragIndexPath"]
        return {
            "jobId": job_id,
            **index,
            "report": report["report"],
            "reportPath": report["reportPath"],
            "ragCostSummary": report["ragCostSummary"],
        }

    def chat(self, job_id: str, message: str) -> dict[str, Any]:
        session = self._session(job_id)
        answer = session.manager.ask(message)
        usage = usage_summary(session)
        with self.store.edit(job_id) as job:
            record_usage(job, usage)
            job.chat_history.append({"role": "user", "message": message, "createdAt": iso_now()})
            job.chat_history.append(
                {
                    "role": "assistant",
                    "message": answer["answer"],
                    "sources": answer["sources"],
                    "createdAt": iso_now(),
                }
            )
        return {**answer, "ragCostSummary": usage}
