"""CLI와 웹 서비스가 공유하는 담보물배분표 작성 단계."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .format_plan import build_excel_format_plan
from .machinery_base import stage3_machinery_base
from .machinery_match import async_stage4_machinery_match
from .manifest import build_manifest, load_json, write_json
from .real_estate import stage2_real_estate
from .registry_merge import stage1_merge_registry
from .workbook_plan import build_workbook_plan
from .writer import write_collateral_workbook


@dataclass(frozen=True)
class WorkbookResult:
    """다운로드, 결과 리포트 및 후속 검증에 사용할 파일 경로."""

    manifest_path: Path
    workbook_plan_path: Path
    excel_format_plan_path: Path
    output_path: Path


class StageTracker(Protocol):
    def stage(self, name: str, /) -> AbstractContextManager: ...


ProgressCallback = Callable[[str, str], None]


def _ignore_progress(step_id: str, detail: str) -> None:
    pass


async def generate_workbook(
    *,
    run_id: str,
    borrower_name: str,
    registry_pairs: Sequence[Mapping[str, Any]],
    appraisal_json_path: str | Path,
    mortgage_json_path: str | Path,
    output_path: str | Path,
    artifacts_dir: str | Path,
    matching_llm: Any,
    format_llm: Any,
    cost_tracker: StageTracker | None = None,
    on_start: ProgressCallback = _ignore_progress,
    on_finish: ProgressCallback = _ignore_progress,
) -> WorkbookResult:
    """문서별 분석 JSON을 받아 각 단계의 검토 자료와 최종 Excel을 작성한다.

    단계가 실패하면 완료 알림을 보내지 않고 예외를 호출자에게 전달한다.
    모델 선택, 비용 집계 종료, 작업 상태 저장은 호출자가 담당한다.
    """
    root = Path(artifacts_dir)
    track = cost_tracker.stage if cost_tracker is not None else nullcontext

    on_start("manifest", "분석에 사용할 파일 연결 정보를 확정하고 있습니다.")
    manifest = build_manifest(
        run_id=run_id,
        borrower_name=borrower_name,
        registry_pairs=registry_pairs,
        appraisal_json_path=appraisal_json_path,
        mortgage_json_path=mortgage_json_path,
        output_path=output_path,
    )
    manifest_path = write_json(root / "run_manifest.json", manifest)
    on_finish("manifest", "작업 기준 정보가 확정되었습니다.")

    on_start("merge", "등기부의 담보설정 현황을 병합하고 있습니다.")
    merged = stage1_merge_registry(manifest, root / "01_registry_merge")
    on_finish("merge", "등기부 병합 결과가 생성되었습니다.")

    on_start("realEstate", "부동산 정보와 감정평가액을 대조하고 있습니다.")
    with track("02_pipeline.real_estate"):
        real_estate = stage2_real_estate(
            llm=matching_llm,
            manifest=manifest,
            merged_title_path=merged["merged_title"],
            merged_encumbrance_path=merged["merged_encumbrance"],
            stage_dir=root / "02_real_estate",
        )
    on_finish("realEstate", "부동산 가치평가 대조가 완료되었습니다.")

    on_start("machineryBase", "저당목록 번호를 기준으로 기계기구 담보 그룹을 구성하고 있습니다.")
    base = stage3_machinery_base(
        manifest=manifest,
        merged_title_path=merged["merged_title"],
        merged_encumbrance_path=merged["merged_encumbrance"],
        stage_dir=root / "03_machinery_base",
    )
    on_finish("machineryBase", "기계기구 담보 기준이 구성되었습니다.")

    on_start("machineryMatch", "기계기구 평가 행과 저당목록 항목을 대조하고 있습니다.")
    with track("02_pipeline.machinery_match"):
        machinery = await async_stage4_machinery_match(
            llm=matching_llm,
            manifest=manifest,
            machinery_base_path=base["machinery_distribution_base"],
            stage_dir=root / "04_machinery_match",
        )
    on_finish("machineryMatch", "기계기구 대조표 계획이 완성되었습니다.")

    on_start("workbookPlan", "엑셀 작성 계획과 검산 결과를 확인하고 있습니다.")
    plans = build_workbook_plan(
        manifest=manifest,
        real_estate_plan_path=real_estate["real_estate_table_plan"],
        machinery_plan_path=machinery["machinery_table_plan"],
        output_dir=root / "05_excel",
    )
    workbook_plan = load_json(plans["workbook_plan"])
    on_finish("workbookPlan", "엑셀 작성 계획 검증이 완료되었습니다.")

    on_start("format", "최종 문서의 표시 품질을 정리하고 있습니다.")
    with track("03_excel.format_plan"):
        formatting = build_excel_format_plan(
            llm=format_llm,
            workbook_plan_path=plans["workbook_plan"],
            output_dir=root / "06_excel_format",
        )
    format_plan = load_json(formatting["excel_format_plan"])
    on_finish("format", "엑셀 표시 계획이 준비되었습니다.")

    on_start("excel", "최종 Excel 파일을 생성하고 있습니다.")
    workbook_path = write_collateral_workbook(workbook_plan, output_path, format_plan=format_plan)
    on_finish("excel", "최종 Excel 파일이 생성되었습니다.")

    return WorkbookResult(
        manifest_path=manifest_path,
        workbook_plan_path=plans["workbook_plan"],
        excel_format_plan_path=formatting["excel_format_plan"],
        output_path=workbook_path,
    )
