"""웹과 CLI에서 같은 문서 해석 및 엑셀 작성 절차를 호출한다."""

import re
from collections.abc import Callable
from pathlib import Path

import pymupdf

from src.cost_tracking import CostTracker
from src.documents import parse_documents
from src.excel_generation import WorkbookResult, generate_workbook

from .clients import ProcessingModels


def configure_pdf_renderer() -> None:
    # 읽을 수 있는 PDF의 깨진 참조 경고가 페이지마다 반복되는 것을 막는다.
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)


def borrower_name(stem: str) -> str:
    name = re.sub(r"^\d+\.\s*", "", stem)
    return name.replace("감정평가서_", "").replace("감정평가서 ", "").strip()


async def process_documents(
    *,
    uploaded: dict[str, Path],
    run_id: str,
    output_root: Path,
    artifacts_dir: Path,
    output_path: Path,
    models: ProcessingModels,
    tracker: CostTracker,
    on_start: Callable[[str, str], None],
    on_finish: Callable[[str, str], None],
) -> WorkbookResult:
    """PDF 3종에서 중간 JSON과 최종 Excel을 생성한다. 검증 정책은 호출자가 선택한다."""
    on_start("parse", "등기부등본·감정평가서·저당목록을 동시에 인식하고 있습니다.")
    registry, appraisal, mortgage = await parse_documents(
        uploaded=uploaded,
        output_root=output_root,
        gpt_mini=models.sections,
        gpt_sol=models.extraction,
        appraisal_llm=models.appraisal,
        cost_tracker=tracker,
    )
    on_finish("parse", f"등기부 {len(registry)}건과 감정평가/저당목록 분석 결과를 생성했습니다.")
    return await generate_workbook(
        run_id=run_id,
        borrower_name=borrower_name(uploaded["appraisal"].stem),
        registry_pairs=registry,
        appraisal_json_path=appraisal,
        mortgage_json_path=mortgage,
        output_path=output_path,
        artifacts_dir=artifacts_dir,
        matching_llm=models.matching,
        format_llm=models.formatting,
        cost_tracker=tracker,
        on_start=on_start,
        on_finish=on_finish,
    )
