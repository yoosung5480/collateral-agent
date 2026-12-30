"""등기부 JSON과 기존 Excel 양식만으로 표를 작성하는 별도 도구.

일반 3종 PDF 처리와 달리 제공된 양식의 열 너비와 틀 고정을 유지한다.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from copy import copy
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .normalization import REGISTRY_PATTERN, clean, registry_sort_key
from .records import (
    CollateralGroup,
    Mortgage,
    PropertyTitle,
    RegistryRecord,
    find_machinery_group,
    merge_registry_records,
)
from .styles import _set_row_height
from .template_tables import (
    _copy_style,
    _parse_date,
    _write_title_row,
    write_machinery_collateral_table,
    write_machinery_comparison_table,
    write_real_estate_collateral_table,
)


def _registry_key(data: Mapping[str, Any], fallback: str) -> str:
    match = REGISTRY_PATTERN.search(str(data.get("registry_id", "")))
    if match:
        return f"registry_{int(match.group(1)):02d}"
    return fallback


def load_registry_records(registry_output_path: str | Path) -> list[RegistryRecord]:
    """폴더 아래의 title/encumbrance JSON을 registry_id 기준으로 정확히 짝짓는다."""

    root = Path(registry_output_path)
    if not root.exists():
        raise FileNotFoundError(f"JSON 결과 경로가 없습니다: {root}")

    titles: dict[str, Mapping[str, Any]] = {}
    encumbrances: dict[str, Mapping[str, Any]] = {}

    for path in sorted(root.rglob("*.json")):
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, dict):
            continue

        fallback = path.parent.name if path.parent != root else path.stem
        key = _registry_key(data, fallback)
        if {"property_type", "location", "details"} <= data.keys():
            if key in titles:
                raise ValueError(f"{key}의 title JSON이 중복되었습니다.")
            titles[key] = data
        elif "mortgages" in data:
            if key in encumbrances:
                raise ValueError(f"{key}의 encumbrance JSON이 중복되었습니다.")
            encumbrances[key] = data

    missing_title = sorted(set(encumbrances) - set(titles))
    missing_encumbrance = sorted(set(titles) - set(encumbrances))
    if missing_title or missing_encumbrance:
        raise ValueError(
            "title/encumbrance 짝이 맞지 않습니다. "
            f"title 없음={missing_title}, encumbrance 없음={missing_encumbrance}"
        )
    if not titles:
        raise ValueError(f"등기부 JSON을 찾지 못했습니다: {root}")

    records: list[RegistryRecord] = []
    for key in sorted(titles, key=registry_sort_key):
        title_data = titles[key]
        raw_mortgages = encumbrances[key].get("mortgages", [])
        indexed_mortgages = []
        for index, item in enumerate(raw_mortgages):
            mortgage = Mortgage(
                registration=clean(item.get("registration")),
                maximum_claim=clean(item.get("maximum_claim")),
                mortgagee=clean(item.get("mortgagee")),
                shared_collateral=clean(item.get("shared_collateral")),
                mortgage_list_no=clean(item.get("mortgage_list_no")),
            )
            indexed_mortgages.append((index, mortgage))

        # 같은 날짜 안에서는 원본 배열 순서를 유지한다.
        indexed_mortgages.sort(key=lambda pair: (_parse_date(pair[1].registration), pair[0]))
        mortgages = tuple(mortgage for _, mortgage in indexed_mortgages)
        title = PropertyTitle(
            registry_key=key,
            property_type=clean(title_data.get("property_type")),
            location=clean(title_data.get("location")),
            details=str(title_data.get("details") or "").strip(),
        )
        records.append(RegistryRecord(key, title, mortgages))
    return records


def _prepare_output_sheet(workbook, prototype):
    sheet = workbook.create_sheet("담보물배분표_자동작성")
    for column in range(1, 17):
        letter = get_column_letter(column)
        sheet.column_dimensions[letter].width = prototype.column_dimensions[letter].width
        sheet.column_dimensions[letter].hidden = prototype.column_dimensions[letter].hidden
    sheet.sheet_view.zoomScale = prototype.sheet_view.zoomScale
    sheet.sheet_view.showGridLines = prototype.sheet_view.showGridLines
    sheet.page_margins = copy(prototype.page_margins)
    sheet.page_setup = copy(prototype.page_setup)
    sheet.sheet_properties = copy(prototype.sheet_properties)
    return sheet


def create_collateral_distribution_workbook(
    registry_output_path: str | Path,
    template_path: str | Path,
    output_path: str | Path,
    *,
    borrower_name: str = "",
    mortgagee_name: str | None = None,
    machinery_items: Sequence[Mapping[str, Any]] | None = None,
    comparison_blank_rows: int = 1,
) -> Path:
    """JSON 병합부터 세 종류의 표 작성까지 한 번에 실행한다."""

    records = load_registry_records(registry_output_path)
    groups = merge_registry_records(records)
    if mortgagee_name is None:
        mortgagee_name = next(
            (item.mortgagee for group in groups for item in group.mortgages if item.mortgagee),
            "",
        )

    workbook = load_workbook(Path(template_path))
    prototype = workbook.active
    sheet = _prepare_output_sheet(workbook, prototype)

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
        )
        row = last_row + 2
        if index + 1 < len(groups):
            _write_title_row(prototype, sheet, row, "<부동산 담보물 배분표>")
            row += 1

    machinery_group = find_machinery_group(groups)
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
        blank_rows=comparison_blank_rows,
    )

    sheet.print_area = f"A1:{get_column_letter(sheet.max_column)}{comparison_end}"
    sheet.freeze_panes = "A4"
    workbook.remove(prototype)
    workbook.active = workbook.sheetnames.index(sheet.title)
    try:
        workbook.calculation.fullCalcOnLoad = True
        workbook.calculation.forceFullCalc = True
        workbook.calculation.calcMode = "auto"
    except AttributeError:
        pass

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(destination)
    return destination


def create_collateral_excel_tool_call(
    registry_output_path: str,
    template_path: str,
    output_path: str,
    borrower_name: str = "",
    mortgagee_name: str = "",
    comparison_blank_rows: int = 1,
) -> str:
    """LangChain tool-call 등록에 적합한 문자열 인자 전용 래퍼."""

    result = create_collateral_distribution_workbook(
        registry_output_path=registry_output_path,
        template_path=template_path,
        output_path=output_path,
        borrower_name=borrower_name,
        mortgagee_name=mortgagee_name or None,
        comparison_blank_rows=comparison_blank_rows,
    )
    return str(result)


def get_collateral_excel_tool():
    """필요할 때만 LangChain 의존성을 불러와 StructuredTool로 등록한다."""

    from langchain_core.tools import StructuredTool

    return StructuredTool.from_function(
        func=create_collateral_excel_tool_call,
        name="create_collateral_distribution_excel",
        description=(
            "등기부 title/encumbrance JSON들을 담보설정현황별로 병합한 뒤, "
            "부동산 담보물 배분표·기계기구 담보물 배분표·기계기구 대조표를 "
            "기존 Excel 양식으로 생성한다."
        ),
    )


__all__ = [
    "CollateralGroup",
    "Mortgage",
    "PropertyTitle",
    "RegistryRecord",
    "create_collateral_distribution_workbook",
    "create_collateral_excel_tool_call",
    "get_collateral_excel_tool",
    "load_registry_records",
    "merge_registry_records",
    "write_machinery_collateral_table",
    "write_machinery_comparison_table",
    "write_real_estate_collateral_table",
]
