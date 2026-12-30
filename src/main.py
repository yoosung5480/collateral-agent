"""담보물배분표 배치 실행. 기본 경로는 기존 python main.py 실행과 같다."""

import argparse
import asyncio
import re
from pathlib import Path

from src import config
from src.excel_generation import WorkbookResult, load_json
from src.pdf_validator import validate_inputs_async
from src.runs.clients import batch_models, new_tracker
from src.runs.pipeline import configure_pdf_renderer, process_documents


def print_progress(step: str, detail: str) -> None:
    print(f"[{step}] {detail}")


async def main_async(
    registry: Path = config.REGISTRY_PDF,
    appraisal: Path = config.APPRAISAL_PDF,
    mortgage_list: Path = config.MORTGAGE_LIST_PDF,
    output_root: Path = config.OUTPUT_ROOT,
) -> WorkbookResult:
    uploaded = {"registry": registry, "appraisal": appraisal, "mortgage_list": mortgage_list}
    run_id = re.sub(r"[^0-9A-Za-z가-힣]+", "_", appraisal.stem).strip("_")
    result_dir = output_root / appraisal.stem
    artifacts = result_dir / "pipeline_artifacts"
    ledger = output_root / "cost_tracking_data"
    tracker = new_tracker(run_id, artifacts, ledger)
    error = None

    print("담보물배분표 엑셀 자동 반환기 시작")
    try:
        configure_pdf_renderer()
        validation_model, models = batch_models(tracker)
        print("입력 PDF 문서별 형식 검증")
        await validate_inputs_async(
            uploaded=uploaded,
            gpt_validation=validation_model,
            validation_report_path=artifacts / "00_input_validation" / "pdf_validation_report.json",
            cost_tracker=tracker,
            parallel=False,
        )
        result = await process_documents(
            uploaded=uploaded,
            run_id=run_id,
            output_root=output_root / "output",
            artifacts_dir=artifacts,
            output_path=result_dir / config.WORKBOOK_NAME,
            models=models,
            tracker=tracker,
            on_start=print_progress,
            on_finish=print_progress,
        )
        print(f"완료: {result.output_path}")
        print(f"manifest: {result.manifest_path}")
        print(f"excel_format_plan: {result.excel_format_plan_path}")
        return result
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        path = tracker.finalize(status="failed" if error else "success", error=error)
        summary = load_json(path)
        print(f"cost_usd: {float(summary.get('estimated_total_cost_usd') or 0):.6f}")
        print(f"elapsed_seconds: {float(summary.get('elapsed_seconds') or 0):.3f}")
        print(f"cost_summary: {path}")
        print(f"cost_ledger: {ledger / 'run_summaries.jsonl'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="PDF 세 종류로 담보물배분표를 만듭니다.")
    parser.add_argument("--registry", type=Path, default=config.REGISTRY_PDF, help="등기부등본 PDF")
    parser.add_argument("--appraisal", type=Path, default=config.APPRAISAL_PDF, help="감정평가서 PDF")
    parser.add_argument("--mortgage-list", type=Path, default=config.MORTGAGE_LIST_PDF, help="저당목록 PDF")
    parser.add_argument(
        "--output-root", type=Path, default=config.OUTPUT_ROOT, help="분석 결과와 비용 기록 저장 위치"
    )
    args = parser.parse_args()
    asyncio.run(
        main_async(
            args.registry.resolve(),
            args.appraisal.resolve(),
            args.mortgage_list.resolve(),
            args.output_root.resolve(),
        )
    )


if __name__ == "__main__":
    main()
