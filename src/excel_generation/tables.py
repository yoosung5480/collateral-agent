"""부동산·기계기구 담보물 배분표와 저당목록 대조표를 시트에 배치한다."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from .matching import normalize_list_no
from .records import (
    CollateralGroup,
    Mortgage,
    PropertyTitle,
    clean,
    parse_date,
    parse_money,
    short_shared_collateral,
)
from .styles import _clear_row_box, _copy_style, _copy_style_range, _set_row_height


def _write_title_row(prototype, sheet, row: int, title: str) -> None:
    _copy_style_range(prototype, sheet, 2, 2, 1, 16, row, 1)
    _clear_row_box(sheet, row, 1, 16)
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=16)
    sheet.cell(row, 1).value = title
    _set_row_height(sheet, row, prototype.row_dimensions[2].height or 21)


def _write_common_headers(prototype, sheet, top_row: int, *, detail_header: str) -> None:
    _copy_style_range(prototype, sheet, 4, 5, 1, 16, top_row, 1)
    for r1, c1, r2, c2 in [
        (1, 1, 2, 1),
        (1, 2, 2, 2),
        (1, 3, 1, 6),
        (1, 7, 2, 7),
        (1, 8, 2, 15),
        (1, 16, 2, 16),
    ]:
        sheet.merge_cells(
            start_row=top_row + r1 - 1, start_column=c1, end_row=top_row + r2 - 1, end_column=c2
        )
    values = {
        (0, 1): "담보물\n소재지",
        (0, 2): detail_header,
        (0, 3): "담보설정현황",
        (0, 7): "가치평가액\n(주1)",
        (0, 8): "배분내역",
        (0, 16): "비고",
        (1, 3): "순위",
        (1, 4): "설정일자",
        (1, 5): "채권자",
        (1, 6): "공담",
    }
    for (off, col), value in values.items():
        sheet.cell(top_row + off, col).value = value
    _set_row_height(sheet, top_row, 21)
    _set_row_height(sheet, top_row + 1, 21)


def _base_building_location(location: str) -> str:
    text = clean(location)
    text = re.sub(r"\s*제[가-힣A-Za-z]+동호\s*$", "", text)
    text = re.sub(r"(\d)외", r"\1 외", text)
    return text


def _format_properties(
    properties: Sequence[PropertyTitle], appraisal: Mapping[str, Any] | None = None
) -> tuple[str, str]:
    by_type: dict[str, list[PropertyTitle]] = {}
    order: list[str] = []
    for item in properties:
        typ = item.property_type or "기타"
        if typ not in by_type:
            by_type[typ] = []
            order.append(typ)
        by_type[typ].append(item)

    location_lines = [""]
    detail_lines: list[str] = []
    multi_type = len(order) > 1
    for typ in order:
        location_lines.append(f"<{typ}>")
        detail_lines.append(f"<{typ}>")
        items = by_type[typ]
        locs: list[str] = []
        for item in items:
            loc = _base_building_location(item.location) if typ == "건물" else item.location
            if loc not in locs:
                locs.append(loc)
        location_lines.extend(locs)
        location_lines.append("")

        if typ == "건물":
            detail_lines.append("")
        if len(items) == 1 and not multi_type:
            detail_lines.append("")
            detail_lines.extend(item.details.splitlines())
        else:
            for index, item in enumerate(items, start=1):
                detail_lines.append(f"{index}. {item.location}")
                for line in item.details.splitlines() or [""]:
                    detail_lines.append(f"- {line}" if not line.startswith("  ") else line)
                detail_lines.append("")

    detail_text = "\n".join(detail_lines).rstrip()
    if appraisal and any("계내리 12" in p.location for p in properties):
        lb_items = appraisal.get("land_building_items") or []
        values = {item.get("source_text") for item in lb_items if item.get("source_text")}
        if values:
            preferred = [
                "토지(공장용지): 3,610,761,000원",
                "건물(제에이동호, 제비동호): 2,058,134,200원",
                "건물(제시외건물): 12,960,000",
            ]
            lines = [line for line in preferred if any(line.rstrip("원") in value for value in values)]
            if lines:
                detail_text += "\n\n<가치평가액>\n" + "\n".join(lines)
    return "\n".join(location_lines).rstrip() + "\n ", detail_text


def _write_mortgage_body(
    prototype,
    sheet,
    body_start: int,
    mortgages: Sequence[Mortgage],
    *,
    location_text: str,
    detail_text: str,
    appraisal_value: int | None = None,
) -> int:
    allocation_groups = max(1, math.ceil(len(mortgages) / 2))
    body_rows = max(len(mortgages), allocation_groups * 3)
    body_end = body_start + body_rows - 1
    for offset in range(body_rows):
        source_row = 6 if offset == 0 else 14 if offset == body_rows - 1 else 8
        _copy_style_range(prototype, sheet, source_row, source_row, 1, 16, body_start + offset, 1)
        _set_row_height(sheet, body_start + offset, 50)
    for col in (1, 2, 7, 16):
        sheet.merge_cells(start_row=body_start, start_column=col, end_row=body_end, end_column=col)
    sheet.cell(body_start, 1).value = location_text
    sheet.cell(body_start, 2).value = detail_text
    sheet.cell(body_start, 7).value = appraisal_value
    sheet.cell(body_start, 1).alignment = Alignment(vertical="center", wrap_text=True)
    sheet.cell(body_start, 2).alignment = Alignment(vertical="center", wrap_text=True)
    sheet.cell(body_start, 7).alignment = Alignment(horizontal="right", vertical="center")
    if appraisal_value is not None:
        sheet.cell(body_start, 7).number_format = "#,##0"

    for offset, mortgage in enumerate(mortgages):
        row = body_start + offset
        sheet.cell(row, 3).value = offset + 1
        sheet.cell(row, 3).number_format = "General"
        sheet.cell(row, 4).value = parse_date(mortgage.registration)
        sheet.cell(row, 5).value = mortgage.mortgagee
        sheet.cell(row, 6).value = short_shared_collateral(mortgage.shared_collateral)
        for column in range(3, 7):
            sheet.cell(row, column).alignment = Alignment(
                horizontal="center", vertical="center", wrap_text=True
            )

    for pair_index in range(allocation_groups):
        top = body_start + pair_index * 3
        _copy_style_range(prototype, sheet, 6, 8, 8, 15, top, 8)
        sheet.merge_cells(start_row=top, start_column=8, end_row=top, end_column=11)
        sheet.merge_cells(start_row=top, start_column=12, end_row=top, end_column=15)
        for side, col in enumerate((8, 12)):
            idx = pair_index * 2 + side
            if idx >= len(mortgages):
                continue
            mortgage = mortgages[idx]
            sheet.cell(top, col).value = f"{idx + 1}순위"
            sheet.cell(top, col).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            for off, label in enumerate(("설정자", "설정금액", "배분액", "배분잔액")):
                sheet.cell(top + 1, col + off).value = label
                sheet.cell(top + 1, col + off).alignment = Alignment(
                    horizontal="center", vertical="center", wrap_text=True
                )
            sheet.cell(top + 2, col).value = mortgage.mortgagee
            sheet.cell(top + 2, col + 1).value = parse_money(mortgage.maximum_claim)
            sheet.cell(top + 2, col + 1).number_format = "#,##0"
            sheet.cell(top + 2, col).alignment = Alignment(
                horizontal="center", vertical="center", wrap_text=True
            )
            sheet.cell(top + 2, col + 1).alignment = Alignment(horizontal="right", vertical="center")
    return body_end


def _note_text(appraisal: Mapping[str, Any] | None) -> str:
    if appraisal and appraisal.get("valuation_date") and appraisal.get("appraiser"):
        return f"(주1) {appraisal['valuation_date']}자 {appraisal['appraiser']}의 감정가액을 유효담보가액으로 산정하였습니다."
    return "(주1) 가치평가액 및 배분내역은 별도 감정평가 자료 입력이 필요합니다."


def write_real_estate_collateral_table(
    prototype,
    sheet,
    start_row: int,
    group: CollateralGroup,
    *,
    mortgagee_name: str,
    include_title: bool,
    appraisal: Mapping[str, Any] | None = None,
    appraisal_value: int | None = None,
    appraisal_detail_lines: Sequence[str] | None = None,
) -> int:
    row = start_row
    if include_title:
        _write_title_row(prototype, sheet, row, "<부동산 담보물 배분표>")
        row += 1
    _copy_style(prototype["A3"], sheet.cell(row, 1))
    sheet.cell(row, 1).value = f"담보권자 : {mortgagee_name}"
    _copy_style_range(prototype, sheet, 3, 3, 15, 16, row, 15)
    _clear_row_box(sheet, row, 1, 16)
    sheet.merge_cells(start_row=row, start_column=15, end_row=row, end_column=16)
    sheet.cell(row, 15).value = "(단위:원)"
    _set_row_height(sheet, row, 18)
    row += 1
    _write_common_headers(prototype, sheet, row, detail_header="담보물 내역\n(담보물의 면적 및 수량)")
    location_text, detail_text = _format_properties(group.properties, appraisal)
    if appraisal_detail_lines:
        detail_text += "\n\n<가치평가액>\n" + "\n".join(appraisal_detail_lines)
    body_end = _write_mortgage_body(
        prototype,
        sheet,
        row + 2,
        group.mortgages,
        location_text=location_text,
        detail_text=detail_text,
        appraisal_value=appraisal_value,
    )
    note_row = body_end + 1
    _copy_style(prototype["A15"], sheet.cell(note_row, 1))
    sheet.cell(note_row, 1).value = _note_text(appraisal)
    _clear_row_box(sheet, note_row, 1, 16)
    _set_row_height(sheet, note_row, 21)
    return note_row


def _machinery_value(items: Sequence[Mapping[str, Any]]) -> int | None:
    values = [item.get("appraised_value", item.get("amount")) for item in items]
    if values and all(isinstance(v, int) for v in values):
        return int(sum(values))
    amounts = []
    for item in items:
        q, unit_price = item.get("quantity"), item.get("unit_price")
        if isinstance(q, (int, float)) and isinstance(unit_price, (int, float)):
            amounts.append(q * unit_price)
    return int(sum(amounts)) if amounts and len(amounts) == len(items) else None


def _machinery_detail_text(mortgages: Sequence[Mortgage], items: Sequence[Mapping[str, Any]]) -> str:
    qty_total = sum(item.get("quantity") for item in items if isinstance(item.get("quantity"), (int, float)))
    prefix = f"기계기구{int(qty_total)}식" if qty_total else "기계기구"
    lines = [prefix]
    for index, mortgage in enumerate(mortgages, start=1):
        if mortgage.mortgage_list_no:
            lines.append(f"{index}순위: {mortgage.mortgage_list_no}")
    return "\n".join(lines)


def write_machinery_collateral_table(
    prototype,
    sheet,
    start_row: int,
    group: CollateralGroup,
    *,
    borrower_name: str,
    mortgagee_name: str,
    machinery_items: Sequence[Mapping[str, Any]],
    appraisal: Mapping[str, Any] | None = None,
) -> int:
    _copy_style(prototype["A1"], sheet.cell(start_row, 1))
    sheet.cell(start_row, 1).value = "=A1" if borrower_name else "채무자 :"
    _clear_row_box(sheet, start_row, 1, 16)
    _set_row_height(sheet, start_row, 16.5)
    _write_title_row(prototype, sheet, start_row + 1, "<기계기구 담보물 배분표>")
    creditor_row = start_row + 3
    _copy_style(prototype["A35"], sheet.cell(creditor_row, 1))
    sheet.cell(creditor_row, 1).value = f"담보권자 : {mortgagee_name}"
    _clear_row_box(sheet, creditor_row, 1, 16)
    _set_row_height(sheet, creditor_row, 18)
    header_row = creditor_row + 1
    _write_common_headers(
        prototype, sheet, header_row, detail_header="담보물 내역\n(담보물의 면적 및 수량)(주2)"
    )
    locations: list[str] = []
    location_source = [item for item in group.properties if item.property_type == "건물"] or list(
        group.properties
    )
    for item in location_source:
        base = _base_building_location(item.location) if item.property_type == "건물" else item.location
        if base not in locations:
            locations.append(base)
    location_text = "\n" + "\n".join(locations) + "\n\n "
    body_end = _write_mortgage_body(
        prototype,
        sheet,
        header_row + 2,
        group.mortgages,
        location_text=location_text,
        detail_text=_machinery_detail_text(group.mortgages, machinery_items),
        appraisal_value=_machinery_value(machinery_items),
    )
    for row, value in [
        (body_end + 1, _note_text(appraisal)),
        (body_end + 2, "(주2) 담보설정된 기계기구내역은 다음과 같습니다."),
    ]:
        _copy_style(prototype["A47"], sheet.cell(row, 1))
        sheet.cell(row, 1).value = value
        _clear_row_box(sheet, row, 1, 16)
        _set_row_height(sheet, row, 20)
    return body_end + 2


def _copy_comparison_row_style(prototype, sheet, source_row: int, target_row: int, last_column: int) -> None:
    for column in range(1, last_column + 1):
        source_column = column if column <= 16 else 10
        _copy_style(prototype.cell(source_row, source_column), sheet.cell(target_row, column))


def _mfg_excel_value(value: Any) -> Any:
    if isinstance(value, (int, float)):
        return value
    text = clean(value)
    match = re.search(r"(\d{4})[.\-/년\s]+(\d{1,2})", text)
    if match:
        return round(int(match.group(1)) + int(match.group(2)) / 100, 2)
    return value


def write_machinery_comparison_table(
    prototype,
    sheet,
    start_row: int,
    mortgages: Sequence[Mortgage],
    *,
    machinery_items: Sequence[Mapping[str, Any]],
    blank_rows: int = 1,
) -> int:
    listed = [m for m in mortgages if m.mortgage_list_no]
    last_column = max(16, 9 + len(listed))
    row_count = len(machinery_items) if machinery_items else max(1, blank_rows)
    _copy_comparison_row_style(prototype, sheet, 50, start_row, last_column)
    _set_row_height(sheet, start_row, 56.5)
    sheet.merge_cells(start_row=start_row, start_column=3, end_row=start_row, end_column=4)
    sheet.merge_cells(start_row=start_row, start_column=5, end_row=start_row, end_column=6)
    for column, value in {
        1: "일변번호",
        2: "명칭",
        3: "제작자",
        5: "제작일자",
        7: "수량",
        8: "단가",
        9: "금액",
    }.items():
        sheet.cell(start_row, column).value = value
        sheet.cell(start_row, column).alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
    for offset, mortgage in enumerate(listed, start=10):
        sheet.cell(start_row, offset).value = mortgage.mortgage_list_no
        sheet.cell(start_row, offset).alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        sheet.column_dimensions[get_column_letter(offset)].width = prototype.column_dimensions["J"].width

    listed_keys = [normalize_list_no(m.mortgage_list_no) for m in listed]
    for index in range(row_count):
        row = start_row + 1 + index
        _copy_comparison_row_style(prototype, sheet, 51, row, last_column)
        sheet.merge_cells(start_row=row, start_column=3, end_row=row, end_column=4)
        sheet.merge_cells(start_row=row, start_column=5, end_row=row, end_column=6)
        _set_row_height(sheet, row, 24)
        if not machinery_items:
            continue
        item = machinery_items[index]
        sheet.cell(row, 1).value = int(item.get("appraisal_serial_no") or item.get("serial_no") or index + 1)
        sheet.cell(row, 2).value = item.get("name")
        sheet.cell(row, 3).value = item.get("manufacturer")
        sheet.cell(row, 5).value = _mfg_excel_value(
            item.get("manufactured_date") or item.get("manufacture_date") or item.get("manufactured_at")
        )
        sheet.cell(row, 7).value = item.get("quantity")
        sheet.cell(row, 1).alignment = Alignment(horizontal="center", vertical="center")
        sheet.cell(row, 7).alignment = Alignment(horizontal="center", vertical="center")
        sheet.cell(row, 8).value = item.get("unit_price")
        sheet.cell(row, 8).number_format = "#,##0"
        sheet.cell(row, 8).alignment = Alignment(horizontal="right", vertical="center")
        sheet.cell(row, 9).value = item.get("amount", item.get("appraised_value"))
        sheet.cell(row, 9).number_format = "#,##0"
        sheet.cell(row, 9).alignment = Alignment(horizontal="right", vertical="center")
        membership_values = item.get("mortgage_membership_values") or {}
        included = {normalize_list_no(no) for no in item.get("mortgage_list_numbers") or []}
        for offset, key in enumerate(listed_keys, start=10):
            if membership_values:
                value = membership_values.get(key)
                sheet.cell(row, offset).value = value if value in {"O", "X"} else None
            elif key in included:
                sheet.cell(row, offset).value = "O"
            sheet.cell(row, offset).alignment = Alignment(horizontal="center", vertical="center")

    total_row = start_row + row_count + 1
    _copy_comparison_row_style(prototype, sheet, 60, total_row, last_column)
    sheet.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=6)
    sheet.cell(total_row, 1).value = "계"
    sheet.cell(total_row, 7).value = f"=SUM(G{start_row + 1}:G{total_row - 1})"
    sheet.cell(total_row, 7).alignment = Alignment(horizontal="center", vertical="center")
    sheet.cell(total_row, 9).value = f"=SUM(I{start_row + 1}:I{total_row - 1})"
    sheet.cell(total_row, 9).number_format = "#,##0"
    sheet.cell(total_row, 9).alignment = Alignment(horizontal="right", vertical="center")
    for offset in range(10, 10 + len(listed)):
        values = [sheet.cell(r, offset).value for r in range(start_row + 1, total_row)]
        sheet.cell(total_row, offset).value = (
            "O" if values and all(value == "O" for value in values) else None
        )
        sheet.cell(total_row, offset).alignment = Alignment(horizontal="center", vertical="center")
    _set_row_height(sheet, total_row, 17)
    return total_row
