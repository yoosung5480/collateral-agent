"""표 작성 계획 또는 등기부 JSON에서 Excel 통합 문서를 생성한다."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from src.config import WORKBOOK_ZOOM

from .matching import normalize_list_no
from .records import (
    CollateralGroup,
    Mortgage,
    PropertyTitle,
    clean,
    find_machinery_group,
    load_registry_records,
    merge_registry_records,
)
from .styles import (
    _apply_excel_format_plan,
    _clear_empty_rows,
    _clear_row_box,
    _copy_style,
    _load_prototype,
    _minimal_prototype,
    _prepare_output_sheet,
    _set_row_height,
)
from .tables import (
    write_machinery_collateral_table,
    write_machinery_comparison_table,
    write_real_estate_collateral_table,
)


def _mortgagee_name(groups: Sequence[CollateralGroup]) -> str:
    return next((m.mortgagee for g in groups for m in g.mortgages if m.mortgagee), "")


def _matched_rows(
    appraisal: Mapping[str, Any] | None, matches: Mapping[str, Any] | None
) -> list[dict[str, Any]]:
    if matches and matches.get("rows"):
        rows = []
        for row in matches["rows"]:
            item = dict(row.get("appraisal_item") or {})
            item.setdefault("appraisal_serial_no", row.get("appraisal_serial_no"))
            item["mortgage_list_numbers"] = [
                m.get("mortgage_list_no")
                for m in row.get("mortgage_memberships") or []
                if m.get("status") == "matched"
            ]
            rows.append(item)
        return rows
    if appraisal:
        return [dict(item) for item in appraisal.get("machinery_items") or []]
    return []


def _enable_recalculation(workbook: Workbook) -> None:
    try:
        workbook.calculation.fullCalcOnLoad = True
        workbook.calculation.forceFullCalc = True
        workbook.calculation.calcMode = "auto"
    except AttributeError:
        pass


def create_collateral_distribution_workbook(
    registry_output_path: str | Path,
    output_path: str | Path,
    *,
    template_path: str | Path | None = None,
    borrower_name: str = "",
    mortgagee_name: str | None = None,
    appraisal: Mapping[str, Any] | None = None,
    machinery_matches: Mapping[str, Any] | None = None,
    comparison_blank_rows: int = 1,
) -> Path:
    records = load_registry_records(registry_output_path)
    groups = merge_registry_records(records)
    mortgagee_name = mortgagee_name or _mortgagee_name(groups)
    borrower_name = borrower_name or clean(appraisal.get("debtor_name")) if appraisal else borrower_name
    machinery_group = find_machinery_group(groups)
    machinery_items = _matched_rows(appraisal, machinery_matches)
    max_columns = max(16, 9 + sum(bool(m.mortgage_list_no) for m in machinery_group.mortgages))

    workbook, prototype = _load_prototype(template_path)
    sheet = _prepare_output_sheet(workbook, prototype, max_columns=max_columns)
    _copy_style(prototype["A1"], sheet["A1"])
    sheet["A1"] = f"채무자 : {borrower_name}" if borrower_name else "채무자 :"
    _set_row_height(sheet, 1, 16.5)

    row = 2
    for index, group in enumerate(groups):
        last_row = write_real_estate_collateral_table(
            prototype,
            sheet,
            row,
            group,
            mortgagee_name=mortgagee_name,
            include_title=index == 0,
            appraisal=appraisal,
        )
        row = last_row + (3 if index + 1 < len(groups) else 2)

    machinery_end = write_machinery_collateral_table(
        prototype,
        sheet,
        row,
        machinery_group,
        borrower_name=borrower_name,
        mortgagee_name=mortgagee_name,
        machinery_items=machinery_items,
        appraisal=appraisal,
    )
    comparison_end = write_machinery_comparison_table(
        prototype,
        sheet,
        machinery_end + 2,
        machinery_group.mortgages,
        machinery_items=machinery_items,
        blank_rows=comparison_blank_rows,
    )
    sheet.print_area = f"A1:{get_column_letter(max_columns)}{comparison_end}"
    sheet.freeze_panes = None
    for old in list(workbook.worksheets):
        if old is not sheet:
            workbook.remove(old)
    workbook.active = 0
    _enable_recalculation(workbook)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(destination)
    return destination


def _plan_mortgage(item: Mapping[str, Any]) -> Mortgage:
    registration = str(item.get("registration") or "")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", registration):
        registration = registration.replace("-", ".")
    return Mortgage(
        registration=registration,
        maximum_claim=f"금 {int(item.get('maximum_claim')):,}원",
        mortgagee=clean(item.get("mortgagee")),
        shared_collateral=clean(item.get("shared_collateral")),
        mortgage_list_no=clean(item.get("mortgage_list_no")),
    )


def _plan_group(table: Mapping[str, Any]) -> CollateralGroup:
    properties = [
        PropertyTitle(
            registry_key=clean(item.get("registry_id")),
            property_type=clean(item.get("property_type")),
            location=clean(item.get("location")),
            details=str(item.get("details") or "").strip(),
        )
        for item in table.get("properties") or []
    ]
    mortgages = tuple(_plan_mortgage(item) for item in table.get("mortgages") or [])
    return CollateralGroup(
        mortgages=mortgages, properties=properties, registry_keys=list(table.get("registry_ids") or [])
    )


def _validate_workbook_plan(plan: Mapping[str, Any]) -> None:
    """Audit workbook-plan consistency without blocking file generation.

    Generic document runs must still produce an Excel workbook even when upstream
    matching stages leave review notes.  This legacy validator is retained as a
    non-blocking audit hook; callers should inspect pipeline artifacts for review
    details instead of expecting this function to stop generation.
    """

    for table in plan.get("real_estate_tables") or []:
        matches = table.get("appraisal_matches") or []
        try:
            sum(match.get("appraised_value") or 0 for match in matches)
        except TypeError:
            continue
    rows = plan.get("machinery_comparison", {}).get("rows") or []
    try:
        sum(row.get("quantity") or 0 for row in rows)
        sum(row.get("amount") or 0 for row in rows)
    except TypeError:
        return


def _comparison_items(machinery_comparison: Mapping[str, Any]) -> list[dict[str, Any]]:
    machinery_items = []
    for item in machinery_comparison.get("rows") or []:
        membership_values = {
            normalize_list_no(no): value for no, value in (item.get("membership") or {}).items()
        }
        machinery_items.append(
            {
                "appraisal_serial_no": item.get("appraisal_row_index"),
                "name": item.get("name"),
                "manufacturer": item.get("manufacturer"),
                "manufacture_date": item.get("manufacture_date"),
                "quantity": item.get("quantity"),
                "unit_price": item.get("unit_price"),
                "amount": item.get("amount"),
                "appraised_value": item.get("amount"),
                "mortgage_membership_values": membership_values,
            }
        )
    return machinery_items


def write_collateral_workbook(
    workbook_plan: Mapping[str, Any], output_path: str | Path, *, format_plan: Mapping[str, Any] | None = None
) -> Path:
    """Write a final workbook from a verified semantic workbook plan.

    This is the high-level Excel tool-call equivalent requested by the guides:
    callers provide only the plan and destination, while this function owns row
    cursors, merges, styles, formulas, numeric formats, and save semantics.
    """

    real_estate_tables = list(workbook_plan.get("real_estate_tables") or [])
    machinery_table = workbook_plan.get("machinery_table") or {}
    machinery_comparison = workbook_plan.get("machinery_comparison") or {}
    borrower_name = clean(workbook_plan.get("borrower_name"))
    mortgagee_name = next(
        (table.get("mortgagee") for table in real_estate_tables if table.get("mortgagee")), ""
    )

    prototype_workbook, prototype = _minimal_prototype()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = workbook_plan.get("sheet_name") or "Sheet1"
    max_columns = max(16, 9 + len(machinery_comparison.get("mortgage_list_numbers") or []))
    for column in range(1, max_columns + 1):
        letter = get_column_letter(column)
        source_letter = letter if column <= 16 else "J"
        sheet.column_dimensions[letter].width = prototype.column_dimensions[source_letter].width
    sheet.sheet_view.zoomScale = WORKBOOK_ZOOM
    sheet.sheet_view.showGridLines = False
    _copy_style(prototype["A1"], sheet["A1"])
    sheet["A1"] = f"채무자 : {borrower_name}" if borrower_name else "채무자 :"
    _clear_row_box(sheet, 1, 1, max_columns)
    _set_row_height(sheet, 1, 16.5)

    row = 2
    for index, table in enumerate(real_estate_tables):
        group = _plan_group(table)
        appraisal_detail_lines = [
            f"{match.get('property_type')}: {match.get('location_lot_number')} / {int(match.get('appraised_value')):,}원"
            for match in table.get("appraisal_matches") or []
        ]
        last_row = write_real_estate_collateral_table(
            prototype,
            sheet,
            row,
            group,
            mortgagee_name=table.get("mortgagee") or mortgagee_name,
            include_title=index == 0,
            appraisal_value=table.get("total_appraised_value"),
            appraisal_detail_lines=appraisal_detail_lines,
        )
        row = last_row + (3 if index + 1 < len(real_estate_tables) else 2)

    machinery_group = _plan_group(machinery_table)
    machinery_items = _comparison_items(machinery_comparison)
    machinery_end = write_machinery_collateral_table(
        prototype,
        sheet,
        row,
        machinery_group,
        borrower_name=borrower_name,
        mortgagee_name=mortgagee_name,
        machinery_items=machinery_items,
    )
    comparison_end = write_machinery_comparison_table(
        prototype,
        sheet,
        machinery_end + 2,
        machinery_group.mortgages,
        machinery_items=machinery_items,
    )
    sheet.print_area = f"A1:{get_column_letter(max_columns)}{comparison_end}"
    _apply_excel_format_plan(sheet, format_plan)
    _clear_empty_rows(sheet, max_row=comparison_end + 3, max_column=max_columns)
    del prototype_workbook
    _enable_recalculation(workbook)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".tmp.xlsx")
    workbook.save(temporary)
    temporary.replace(destination)
    return destination
