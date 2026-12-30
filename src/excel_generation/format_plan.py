"""6단계. 내장 서식 규칙에 따라 표시 형식을 정하고 서식 오류를 기록한다."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src.config import WORKBOOK_ZOOM

from .manifest import load_json, write_json
from .models import ExcelFormatPlan

INTERNAL_EXCEL_FORMAT_CONTRACT: dict[str, Any] = {
    "contract_version": "internal-collateral-excel-format-v1",
    "runtime_dependency_policy": "Do not read GT/담보물배분표GT.xlsx or any external Excel template at runtime. The LLM format stage may use only this embedded contract plus the semantic workbook_plan shape.",
    "sheet": {
        "sheet_name": "Sheet1",
        "single_sheet": True,
        "zoom_scale": WORKBOOK_ZOOM,
        "show_grid_lines": False,
        "base_font": "맑은 고딕",
    },
    "layout": {
        "fixed_columns": "A:P for distribution tables; comparison table may extend right only for mortgage-list O/X columns.",
        "vertical_order": [
            "채무자 행",
            "<부동산 담보물 배분표> title once",
            "real estate collateral groups repeated with 2 blank rows between separate tables",
            "one blank spacer row",
            "채무자 행 for machinery section",
            "<기계기구 담보물 배분표>",
            "one blank spacer row",
            "machinery collateral distribution table",
            "two note rows and one blank spacer row",
            "machinery comparison table",
        ],
        "must_not_append": "Do not append intermediate JSON, evidence dumps, source summaries, comments, or byproduct tables below the final user-facing tables.",
        "border_scope": "Apply borders only to each explicit table rectangle. Do not draw borders across blank spacer rows or unused columns.",
        "merge_spacing": "Use merged title/unit/header/body cells within each table and keep visible blank rows between independent tables.",
    },
    "distribution_table": {
        "headers": {
            "A": "담보물 소재지",
            "B": "담보물 내역 (담보물의 면적 및 수량)",
            "C:F": "담보설정현황",
            "C_sub": "순위",
            "D_sub": "설정일자",
            "E_sub": "채권자",
            "F_sub": "공담",
            "G": "가치평가액 (주1)",
            "H:O": "배분내역",
            "P": "비고",
        },
        "header_style": "bold, centered, wrapped, light blue fill, thin border within table only",
        "body_merges": ["A body vertical", "B body vertical", "G body vertical", "P body vertical"],
        "allocation_block": "Two mortgage ranks per 3-row block: H:K for odd rank, L:O for even rank; rank title row merged; second row labels 설정자/설정금액/배분액/배분잔액; third row values 채권자/채권최고액/blank/blank.",
    },
    "number_formats": {
        "date_number_format": "mm-dd-yy",
        "amount_number_format": "#,##0",
        "money_columns": ["G", "I", "J", "K", "M", "N", "O"],
    },
    "column_widths": {
        "A": 17.14,
        "B": 45.0,
        "C": 4.14,
        "D": 15.57,
        "E": 16.14,
        "F": 5.57,
        "G": 20.14,
        "H": 20.14,
        "I": 13.0,
        "J": 13.0,
        "K": 13.0,
        "L": 13.0,
        "M": 13.0,
        "N": 13.0,
        "O": 13.0,
        "P": 14.14,
    },
    "format_plan_limits": {
        "allowed_to_change": [
            "sheet_name",
            "header_text_replacements",
            "column_widths",
            "row_heights",
            "date_number_format",
            "amount_number_format",
            "alignment_by_column",
            "notes",
        ],
        "forbidden_to_change": [
            "business values",
            "dates as values",
            "amounts",
            "O/X",
            "mortgagee",
            "borrower",
            "locations",
            "row/table counts",
            "source evidence",
        ],
    },
}


def internal_excel_format_contract() -> dict[str, Any]:
    """Return the embedded final-workbook style contract used at runtime.

    GT/담보물배분표GT.xlsx was used only as a design reference while deriving this
    contract.  Runtime formatting must not read the GT workbook or any external
    Excel template.
    """

    return json.loads(json.dumps(INTERNAL_EXCEL_FORMAT_CONTRACT, ensure_ascii=False))


def run_excel_format_llm(llm: Any, workbook_plan: Mapping[str, Any]) -> ExcelFormatPlan:
    parser = llm.with_structured_output(ExcelFormatPlan, method="function_calling")
    format_contract = internal_excel_format_contract()
    payload = {
        "workbook_plan_shape": {
            "sheet_name": workbook_plan.get("sheet_name"),
            "real_estate_table_count": len(workbook_plan.get("real_estate_tables") or []),
            "machinery_table_present": bool(workbook_plan.get("machinery_table") or {}),
            "machinery_row_count": len(workbook_plan.get("machinery_comparison", {}).get("rows") or []),
            "mortgage_list_count": len(
                workbook_plan.get("machinery_comparison", {}).get("mortgage_list_numbers") or []
            ),
        },
        "internal_excel_format_contract": format_contract,
    }
    return parser.invoke(
        [
            SystemMessage(
                content=(
                    "너는 담보물배분표 Excel 서식 감사자다. "
                    "외부 GT Excel 파일, 템플릿 파일, 과거 실행 산출물은 절대 참조하지 않는다. "
                    "오직 프레임워크 내부에 내장된 internal_excel_format_contract와 workbook_plan_shape만 근거로 "
                    "최종 자동작성 워크북에 적용할 형식 계획을 반환한다. "
                    "금액, 날짜 값, 수량, O/X, 담보권자, 채무자, 소재지, 담보물 내역 같은 업무 데이터 값은 "
                    "절대 반환하거나 변경 지시하지 않는다. "
                    "허용 범위는 시트명, 헤더 문구의 사소한 표기, 열 너비, 행 높이, 날짜/금액 number_format, 정렬, notes뿐이다. "
                    "테이블 구조는 내부 writer가 이미 결정한다. format_plan은 구조를 흔들지 말고 보기 좋은 표시 규칙만 제안하라. "
                    "반드시 담보물 배분표 본표와 기계기구 대조표 사이에 여백이 살아 있고, "
                    "테두리는 각 표 영역에만 적용된다는 내부 계약을 notes에 명시하라. "
                    "권장 기본값은 sheet_name='Sheet1', date_number_format='mm-dd-yy', amount_number_format='#,##0'이다. "
                    "A:P 열 너비는 internal_excel_format_contract.column_widths 값을 우선 그대로 사용하라."
                )
            ),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ]
    )


def default_excel_format_plan(*, error: Any | None = None) -> ExcelFormatPlan:
    """Return deterministic formatting defaults when the format LLM is unavailable."""

    contract = internal_excel_format_contract()
    notes = ["LLM 서식 계획 실패/불가 시 내부 기본 서식 계약으로 Excel 생성을 계속했습니다."]
    if error is not None:
        notes.append(f"fallback_reason={type(error).__name__}: {error}")
    return ExcelFormatPlan(
        status="ok",
        sheet_name=contract.get("sheet", {}).get("default_name") or "Sheet1",
        date_number_format=contract.get("number_formats", {}).get("date") or "mm-dd-yy",
        amount_number_format=contract.get("number_formats", {}).get("amount") or "#,##0",
        header_text_replacements={},
        column_widths=contract.get("column_widths") or {},
        row_heights={},
        alignment_by_column={},
        notes=notes,
    )


def build_excel_format_plan(
    *,
    llm: Any,
    workbook_plan_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Path]:
    workbook_plan = load_json(workbook_plan_path)
    format_contract = internal_excel_format_contract()
    try:
        format_plan = run_excel_format_llm(llm, workbook_plan)
    except Exception as exc:  # noqa: BLE001 - format audit must not block Excel generation
        format_plan = default_excel_format_plan(error=exc)
    validation = validate_excel_format_plan(format_plan.model_dump())
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for stale_name in ("gt_format_summary.json", "gt_workbook_summary.json"):
        stale_path = output_dir / stale_name
        if stale_path.exists():
            stale_path.unlink()
    return {
        "internal_format_contract": write_json(output_dir / "internal_format_contract.json", format_contract),
        "excel_format_plan": write_json(output_dir / "excel_format_plan.json", format_plan.model_dump()),
        "excel_format_validation": write_json(output_dir / "excel_format_validation.json", validation),
    }


def validate_excel_format_plan(plan: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    if plan.get("status") != "ok":
        errors.append("format plan status가 ok가 아닙니다.")
    for column, width in (plan.get("column_widths") or {}).items():
        if not re.fullmatch(r"[A-Z]{1,2}", str(column)):
            errors.append(f"잘못된 열 표기: {column}")
        if not isinstance(width, (int, float)) or width <= 0 or width > 80:
            errors.append(f"{column} 열 너비 범위 오류: {width}")
    for row, height in (plan.get("row_heights") or {}).items():
        if not str(row).isdigit():
            errors.append(f"잘못된 행 표기: {row}")
        if not isinstance(height, (int, float)) or height <= 0 or height > 160:
            errors.append(f"{row} 행 높이 범위 오류: {height}")
    for key in ("date_number_format", "amount_number_format"):
        value = str(plan.get(key) or "")
        if not value or len(value) > 80:
            errors.append(f"{key} 형식 문자열 오류")
    return {
        "status": "ok",
        "errors": [],
        "warnings": errors,
        "blocking": False,
    }
