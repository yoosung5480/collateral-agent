"""Public job data and developer-only usage summaries."""

from datetime import UTC, datetime
from typing import Any

from src import config

from .models import JobState


def display_time(iso_value: str | None) -> str | None:
    if iso_value is None:
        return None
    return datetime.fromisoformat(iso_value).astimezone(config.DISPLAY_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")


def elapsed_seconds(job: JobState) -> float | None:
    if job.started_at is None:
        return None
    start = datetime.fromisoformat(job.started_at)
    end = datetime.fromisoformat(job.finished_at) if job.finished_at else datetime.now(UTC)
    return round((end - start).total_seconds(), 3)


def compact_cost_summary(summary: dict[str, Any] | None) -> dict[str, Any] | None:
    if not summary:
        return None
    totals = summary.get("totals") or {}
    return {
        "status": summary.get("status"),
        "estimatedTotalCostUsd": summary.get("estimated_total_cost_usd"),
        "llmCallCount": summary.get("llm_call_count"),
        "llmErrorCount": summary.get("llm_error_count"),
        "inputTokens": totals.get("input_tokens"),
        "outputTokens": totals.get("output_tokens"),
        "totalTokens": totals.get("total_tokens"),
        "elapsedSeconds": summary.get("elapsed_seconds"),
        "byStage": summary.get("by_stage") or {},
        "byModel": summary.get("by_model") or {},
    }


def serialize_job(job: JobState, *, include_cost: bool = True) -> dict[str, Any]:
    payload = {
        "jobId": job.job_id,
        "status": job.status,
        "progress": 100 if job.status == "completed" else job.progress,
        "currentStep": job.current_step,
        "createdAt": job.created_at,
        "requestTime": display_time(job.created_at),
        "startedAt": job.started_at,
        "finishedAt": job.finished_at,
        "elapsedSeconds": elapsed_seconds(job),
        "error": job.error,
        "inputFiles": job.input_files,
        "paths": job.paths,
        "ragReady": job.rag_ready,
        "ragChunkCount": job.rag_chunk_count,
        "initialReport": job.initial_report,
        "initialReportPath": job.paths.get("initialReportPath"),
        "chatHistory": job.chat_history,
        "downloadUrl": f"/api/jobs/{job.job_id}/download" if job.status == "completed" else None,
        "steps": [
            {
                "id": step.id,
                "label": step.client_label,
                "status": step.status,
                "detail": step.detail,
                "startedAt": step.started_at,
                "finishedAt": step.finished_at,
            }
            for step in job.steps
        ],
    }
    if include_cost:
        payload["costSummary"] = compact_cost_summary(job.cost_summary)
        payload["ragCostSummary"] = job.rag_cost_summary
    return payload


def dashboard(jobs: list[JobState], *, include_cost: bool) -> dict[str, Any]:
    completed = sum(job.status == "completed" for job in jobs)
    failed = sum(job.status == "failed" for job in jobs)
    ordered = sorted(jobs, key=lambda job: job.created_at, reverse=True)
    result = {
        "totalJobs": len(jobs),
        "completedJobs": completed,
        "failedJobs": failed,
        "runningJobs": len(jobs) - completed - failed,
        "jobs": [serialize_job(job, include_cost=include_cost) for job in ordered],
    }
    if include_cost:
        result.update(usage_totals(jobs))
    return result


def usage_totals(jobs: list[JobState]) -> dict[str, float | int]:
    total_cost = 0.0
    total_tokens = 0
    total_calls = 0
    for job in jobs:
        framework = compact_cost_summary(job.cost_summary) or {}
        rag = job.rag_cost_summary or {}
        total_cost += float(framework.get("estimatedTotalCostUsd") or 0) + float(
            rag.get("estimatedTotalCostUsd") or 0
        )
        total_tokens += int(framework.get("totalTokens") or 0) + int(rag.get("totalTokens") or 0)
        total_calls += int(framework.get("llmCallCount") or 0) + int(
            (rag.get("llm") or {}).get("llmCallCount") or 0
        )
    return {
        "estimatedTotalCostUsd": total_cost,
        "totalTokens": total_tokens,
        "totalLlmCalls": total_calls,
    }
