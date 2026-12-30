"""Excel의 기본 셀 서식, 인쇄용 시트, 최종 서식 계획 적용."""

from __future__ import annotations

import re
from collections.abc import Mapping
from copy import copy
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from src.config import WORKBOOK_ZOOM

NO_BORDER = Border()
NO_FILL = PatternFill(fill_type=None)


def _copy_style(source, target) -> None:
    target.font = copy(source.font)
    target.fill = copy(source.fill)
    target.border = copy(source.border)
    if source.number_format:
        target.number_format = source.number_format
    target.alignment = copy(source.alignment)
    target.protection = copy(source.protection)


def _copy_style_range(
    source_sheet,
    target_sheet,
    source_min_row: int,
    source_max_row: int,
    source_min_col: int,
    source_max_col: int,
    target_min_row: int,
    target_min_col: int,
) -> None:
    for row_offset, source_row in enumerate(range(source_min_row, source_max_row + 1)):
        for col_offset, source_col in enumerate(range(source_min_col, source_max_col + 1)):
            _copy_style(
                source_sheet.cell(source_row, source_col),
                target_sheet.cell(target_min_row + row_offset, target_min_col + col_offset),
            )


def _set_row_height(sheet, row: int, height: float | None) -> None:
    if height is not None:
        sheet.row_dimensions[row].height = height


def _minimal_prototype():
    wb = Workbook()
    ws = wb.active
    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill("solid", fgColor="B7DEE8")
    for col in range(1, 17):
        ws.column_dimensions[get_column_letter(col)].width = [
            17.14,
            45,
            4.14,
            15.57,
            16.14,
            5.57,
            20.14,
            20.14,
            13,
            13,
            13,
            13,
            13,
            13,
            13,
            14.14,
        ][col - 1]
    for row in range(1, 61):
        for col in range(1, 17):
            cell = ws.cell(row, col)
            cell.font = Font(name="맑은 고딕", size=11)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            cell.border = border
    for row in (4, 5, 36, 37, 50):
        for col in range(1, 17):
            ws.cell(row, col).fill = header_fill
            ws.cell(row, col).font = Font(name="맑은 고딕", size=10, bold=True)
            ws.cell(row, col).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    comparison_fill = PatternFill("solid", fgColor="D9D9D9")
    for col in range(1, 17):
        ws.cell(50, col).fill = comparison_fill
    for row in (2, 33):
        ws.cell(row, 1).font = Font(name="맑은 고딕", size=16, bold=True)
        ws.cell(row, 1).alignment = Alignment(horizontal="center", vertical="center")
    ws.sheet_view.zoomScale = WORKBOOK_ZOOM
    return wb, ws


def _load_prototype(template_path: str | Path | None):
    if template_path and Path(template_path).exists():
        wb = load_workbook(template_path)
        if "담보물배분표" in wb.sheetnames:
            return wb, wb["담보물배분표"]
        return wb, wb.active
    return _minimal_prototype()


def _prepare_output_sheet(workbook, prototype, max_columns: int = 16):
    sheet = workbook.create_sheet("담보물배분표_자동작성")
    for column in range(1, max_columns + 1):
        letter = get_column_letter(column)
        source_letter = letter if column <= 16 else "J"
        sheet.column_dimensions[letter].width = prototype.column_dimensions[source_letter].width
    sheet.sheet_view.zoomScale = WORKBOOK_ZOOM
    sheet.sheet_view.showGridLines = prototype.sheet_view.showGridLines
    sheet.page_margins = copy(prototype.page_margins)
    sheet.page_setup = copy(prototype.page_setup)
    return sheet


def _clear_row_box(sheet, row: int, start_column: int, end_column: int) -> None:
    for column in range(start_column, end_column + 1):
        cell = sheet.cell(row, column)
        if isinstance(cell, MergedCell):
            continue
        cell.border = NO_BORDER
        cell.fill = copy(NO_FILL)


def _clear_empty_rows(sheet, *, max_row: int, max_column: int) -> None:
    for row in range(1, max_row + 1):
        if any(sheet.cell(row, column).value is not None for column in range(1, max_column + 1)):
            continue
        _clear_row_box(sheet, row, 1, max_column)


_HEADER_FORMAT_REPLACEMENT_ALLOWLIST = {
    "담보물\n소재지",
    "담보물 내역\n(담보물의 면적 및 수량)",
    "담보물 내역\n(담보물의 면적 및 수량)(주2)",
    "담보설정현황",
    "가치평가액\n(주1)",
    "배분내역",
    "비고",
    "순위",
    "설정일자",
    "채권자",
    "공담",
    "설정자",
    "설정금액",
    "배분액",
    "배분잔액",
    "일변번호",
    "명칭",
    "제작자",
    "제작일자",
    "수량",
    "단가",
    "금액",
    "계",
}


def _apply_excel_format_plan(sheet, format_plan: Mapping[str, Any] | None) -> None:
    if not format_plan:
        return
    if format_plan.get("status") != "ok":
        raise ValueError("status=ok인 excel_format_plan만 적용할 수 있습니다.")

    if format_plan.get("sheet_name"):
        sheet.title = str(format_plan["sheet_name"])[:31]

    for column, width in (format_plan.get("column_widths") or {}).items():
        column = str(column).upper()
        if re.fullmatch(r"[A-Z]{1,2}", column) and isinstance(width, (int, float)) and 0 < width <= 80:
            sheet.column_dimensions[column].width = float(width)

    date_number_format = str(format_plan.get("date_number_format") or "")
    amount_number_format = str(format_plan.get("amount_number_format") or "")
    header_replacements = {
        source: target
        for source, target in (format_plan.get("header_text_replacements") or {}).items()
        if source in _HEADER_FORMAT_REPLACEMENT_ALLOWLIST and isinstance(target, str)
    }

    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell, MergedCell):
                continue
            if isinstance(cell.value, str) and cell.value in header_replacements:
                cell.value = header_replacements[cell.value]
            if date_number_format and isinstance(cell.value, datetime):
                cell.number_format = date_number_format
            elif (
                amount_number_format
                and isinstance(cell.value, (int, float))
                and cell.column in {7, 8, 9, 11, 12, 13, 14, 15}
            ):
                cell.number_format = amount_number_format

    # LLM-produced row heights and broad column alignments are intentionally not
    # applied: GT is only an example, while this workbook is dynamically laid out.
    # Absolute row/column presentation is owned by the deterministic writer.
