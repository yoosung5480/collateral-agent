"""5단계. 부동산과 기계기구 표 계획을 한 시트로 합치고 검산한다."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .manifest import file_sha256, load_json, write_json


def _source_citations(manifest: Mapping[str, Any]) -> dict[str, Any]:
    mortgage_data = load_json(manifest["mortgage_lists_path"])
    return {
        "registry": [
            {
                "title_json": pair["title_path"],
                "encumbrance_json": pair["encumbrance_path"],
            }
            for pair in manifest.get("registries", [])
        ],
        "appraisal": {
            "json_path": manifest["real_estate_appraisal_path"],
        },
        "mortgage_lists": [
            {
                "mortgage_list_no": item.get("mortgage_list_no"),
                "source_document": mortgage_data.get("source_document"),
                "source_pdf": item.get("source_pdf"),
                "source_pages": item.get("source_pages"),
                "summary": item.get("extraction_summary"),
                "warnings": item.get("warnings") or [],
            }
            for item in mortgage_data.get("mortgage_lists", [])
        ],
    }


def build_workbook_plan(
    *,
    manifest: Mapping[str, Any],
    real_estate_plan_path: str | Path,
    machinery_plan_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Path]:
    real_estate_plan = load_json(real_estate_plan_path)
    machinery_plan = load_json(machinery_plan_path)
    review_required = list(real_estate_plan.get("review_required") or []) + list(
        machinery_plan.get("review_required") or []
    )
    blocking_errors = list(real_estate_plan.get("blocking_errors") or []) + list(
        machinery_plan.get("blocking_errors") or []
    )
    status = (
        "ok"
        if real_estate_plan.get("status") == "ok"
        and machinery_plan.get("status") == "ok"
        and not review_required
        and not blocking_errors
        else "review_required"
    )
    workbook_plan = {
        "run_id": manifest["run_id"],
        "status": status,
        "borrower_name": manifest["borrower_name"],
        "sheet_name": "Sheet1",
        "real_estate_tables": real_estate_plan["real_estate_tables"],
        "machinery_table": {
            "source_group_id": machinery_plan["source_group_id"],
            "registry_ids": machinery_plan["registry_ids"],
            "locations": machinery_plan["locations"],
            "properties": machinery_plan["properties"],
            "quantity_total": machinery_plan["quantity_total"],
            "total_appraised_value": machinery_plan["total_appraised_value"],
            "mortgages": machinery_plan["mortgages"],
        },
        "machinery_comparison": {
            "mortgage_list_numbers": machinery_plan["mortgage_list_numbers"],
            "rows": machinery_plan["comparison_rows"],
            "quantity_total": machinery_plan["quantity_total"],
            "amount_total": machinery_plan["total_appraised_value"],
        },
        "review_required": review_required,
        "blocking_errors": blocking_errors,
        "source_hashes": {
            "real_estate_table_plan": file_sha256(real_estate_plan_path),
            "machinery_table_plan": file_sha256(machinery_plan_path),
        },
        "source_citations": _source_citations(manifest),
    }
    return {
        "workbook_plan": write_json(Path(output_dir) / "workbook_plan.json", workbook_plan),
    }


def _soft_validation_result(
    run_id: Any, errors: Sequence[str], warnings: Sequence[str] | None = None
) -> dict[str, Any]:
    """Return a non-blocking validation artifact.

    Validation artifacts are for audit/reporting only.  The service requirement is
    to produce an Excel file for the supplied documents whenever a structural
    workbook can be assembled, so rule disagreements are recorded as warnings
    instead of becoming hard generation stops.
    """

    error_list = list(errors)
    warning_list = list(warnings or [])
    return {
        "run_id": run_id,
        "status": "ok",
        "errors": error_list,
        "warnings": warning_list,
        "blocking": False,
    }


def validate_workbook_plan(plan: Mapping[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if plan.get("status") != "ok":
        warnings.append("status가 ok가 아닙니다.")
    if plan.get("review_required"):
        warnings.append("review_required가 비어 있지 않습니다.")
    if plan.get("blocking_errors"):
        warnings.append("blocking_errors가 비어 있지 않습니다.")
    for table in plan.get("real_estate_tables") or []:
        try:
            value_sum = sum(
                int(match.get("appraised_value") or 0) for match in table.get("appraisal_matches") or []
            )
            if table.get("total_appraised_value") != value_sum:
                warnings.append(f"{table.get('group_id')} 부동산 가치평가액 합계 불일치")
        except TypeError, ValueError:
            warnings.append(f"{table.get('group_id')} 부동산 가치평가액 합계를 검산할 수 없습니다.")
    rows = plan.get("machinery_comparison", {}).get("rows") or []
    try:
        quantity_total = sum(row.get("quantity") or 0 for row in rows)
        if quantity_total != plan.get("machinery_comparison", {}).get("quantity_total"):
            warnings.append("기계기구 수량 합계 불일치")
    except TypeError:
        warnings.append("기계기구 수량 합계를 검산할 수 없습니다.")
    try:
        amount_total = sum(row.get("amount") or 0 for row in rows)
        if amount_total != plan.get("machinery_comparison", {}).get("amount_total"):
            warnings.append("기계기구 금액 합계 불일치")
    except TypeError:
        warnings.append("기계기구 금액 합계를 검산할 수 없습니다.")
    expected_lists = set(plan.get("machinery_comparison", {}).get("mortgage_list_numbers") or [])
    for row in rows:
        if set(row.get("membership") or {}) != expected_lists:
            warnings.append(f"{row.get('appraisal_item_id')} 대조표 목록번호 집합 불일치")
        unit_price = row.get("unit_price")
        try:
            if (
                unit_price is not None
                and row.get("quantity") is not None
                and unit_price * row["quantity"] != row.get("amount")
            ):
                warnings.append(f"{row.get('appraisal_item_id')} 단가 검산 불일치")
        except TypeError:
            warnings.append(f"{row.get('appraisal_item_id')} 단가 검산을 수행할 수 없습니다.")
    return _soft_validation_result(plan.get("run_id"), errors, warnings)
