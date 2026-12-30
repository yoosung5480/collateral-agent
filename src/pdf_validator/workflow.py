"""입력 PDF 세 종류의 단계별 검증과 보고서 저장."""

from __future__ import annotations

import asyncio
import json
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from .validator import (
    PdfValidationResult,
    is_appraisal,
    is_mortgage_list,
    is_registry,
    write_validation_report,
)

if TYPE_CHECKING:
    from langchain_openai import ChatOpenAI

    from ..cost_tracking import CostTracker


def _write_failure_report(path: Path, errors: list[str]) -> None:
    report = {
        "status": "failed",
        "llm_required": True,
        "validation_mode": "document_specific_low_cost_parallel",
        "errors": errors,
        "finished_at_utc": datetime.now(UTC).isoformat(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


async def validate_inputs_async(
    *,
    uploaded: dict[str, Path],
    gpt_validation: ChatOpenAI,
    validation_report_path: Path,
    cost_tracker: CostTracker | None = None,
    parallel: bool = True,
) -> dict[str, PdfValidationResult]:
    """병렬 검증은 모든 오류를 보고한다. CLI의 순차 검증은 첫 오류에서 중단한다."""
    validators = {
        "registry": is_registry,
        "appraisal": is_appraisal,
        "mortgage_list": is_mortgage_list,
    }

    def validate_one(key: str) -> PdfValidationResult:
        stage = cost_tracker.stage(f"00_input_validation.{key}") if cost_tracker else nullcontext()
        with stage:
            return validators[key](uploaded[key], gpt_validation)

    if parallel:
        outcomes = await asyncio.gather(
            *(asyncio.to_thread(validate_one, key) for key in validators),
            return_exceptions=True,
        )
        results = {}
        errors = []
        for key, outcome in zip(validators, outcomes, strict=True):
            if isinstance(outcome, asyncio.CancelledError):
                raise outcome
            if isinstance(outcome, Exception):
                errors.append(f"{type(outcome).__name__}: {outcome}")
            else:
                results[key] = outcome
        if errors:
            _write_failure_report(validation_report_path, errors)
            raise ValueError("; ".join(errors))
    else:
        results = {key: validate_one(key) for key in validators}

    write_validation_report(results, validation_report_path)
    return results
