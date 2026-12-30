"""Excel 표에 쓰는 등기부 데이터와 기존 JSON 입력 방식의 변환 함수."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .normalization import MONEY_PATTERN, REGISTRY_PATTERN, clean, registry_sort_key


@dataclass(frozen=True)
class Mortgage:
    registration: str
    maximum_claim: str
    mortgagee: str
    shared_collateral: str
    mortgage_list_no: str


@dataclass(frozen=True)
class PropertyTitle:
    registry_key: str
    property_type: str
    location: str
    details: str


@dataclass(frozen=True)
class RegistryRecord:
    registry_key: str
    title: PropertyTitle
    mortgages: tuple[Mortgage, ...]


@dataclass
class CollateralGroup:
    mortgages: tuple[Mortgage, ...]
    properties: list[PropertyTitle]
    registry_keys: list[str]


def _registry_key(data: Mapping[str, Any], fallback: str) -> str:
    match = REGISTRY_PATTERN.search(str(data.get("registry_id", "")))
    if match:
        return f"registry_{int(match.group(1)):02d}"
    match = REGISTRY_PATTERN.search(fallback)
    if match:
        return f"registry_{int(match.group(1)):02d}"
    return fallback


def _registry_order(registry_key: str) -> tuple[int, str]:
    return registry_sort_key(registry_key)


def parse_date(value: str) -> datetime:
    normalized = clean(value)
    normalized = normalized.replace("년", ".").replace("월", ".").replace("일", "")
    normalized = normalized.replace("-", ".").replace("/", ".")
    normalized = re.sub(r"\.+", ".", normalized)
    match = re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", normalized)
    if not match:
        raise ValueError(f"설정일자를 해석할 수 없습니다: {value!r}")
    return datetime(*map(int, match.groups()))


def parse_money(value: Any) -> int | None:
    match = MONEY_PATTERN.search(str(value or ""))
    if not match:
        return None
    return int(match.group(0).replace(",", ""))


def short_shared_collateral(value: str) -> str:
    value = clean(value)
    if value in {"공용담보", "공동담보", "공담"}:
        return "공담"
    return value


def load_registry_records(registry_output_path: str | Path) -> list[RegistryRecord]:
    root = Path(registry_output_path)
    if not root.exists():
        raise FileNotFoundError(f"등기부 JSON 결과 경로가 없습니다: {root}")

    titles: dict[str, Mapping[str, Any]] = {}
    encumbrances: dict[str, Mapping[str, Any]] = {}
    for path in sorted(root.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        fallback = path.parent.name if path.parent != root else path.stem
        key = _registry_key(data, fallback)
        if {"property_type", "location", "details"} <= data.keys():
            if key in titles:
                raise ValueError(f"{key}의 title JSON이 중복되었습니다: {path}")
            titles[key] = data
        elif "mortgages" in data:
            if key in encumbrances:
                raise ValueError(f"{key}의 encumbrance JSON이 중복되었습니다: {path}")
            encumbrances[key] = data

    missing_title = sorted(set(encumbrances) - set(titles))
    missing_encumbrance = sorted(set(titles) - set(encumbrances))
    if missing_title or missing_encumbrance:
        raise ValueError(
            f"title/encumbrance 짝 불일치: title 없음={missing_title}, encumbrance 없음={missing_encumbrance}"
        )
    if not titles:
        raise ValueError(f"등기부 JSON을 찾지 못했습니다: {root}")

    records: list[RegistryRecord] = []
    for key in sorted(titles, key=_registry_order):
        raw_mortgages = encumbrances[key].get("mortgages") or []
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
        indexed_mortgages.sort(key=lambda pair: (parse_date(pair[1].registration), pair[0]))
        title_data = titles[key]
        records.append(
            RegistryRecord(
                registry_key=key,
                title=PropertyTitle(
                    registry_key=key,
                    property_type=clean(title_data.get("property_type")),
                    location=clean(title_data.get("location")),
                    details=str(title_data.get("details") or "").strip(),
                ),
                mortgages=tuple(mortgage for _, mortgage in indexed_mortgages),
            )
        )
    return records


def _mortgage_signature(mortgages: Sequence[Mortgage]) -> tuple[tuple[str, ...], ...]:
    return tuple(
        (m.registration, m.maximum_claim, m.mortgagee, m.shared_collateral, m.mortgage_list_no)
        for m in mortgages
    )


def merge_registry_records(records: Sequence[RegistryRecord]) -> list[CollateralGroup]:
    groups: dict[tuple[tuple[str, ...], ...], CollateralGroup] = {}
    order: list[tuple[tuple[str, ...], ...]] = []
    for record in sorted(records, key=lambda item: _registry_order(item.registry_key)):
        signature = _mortgage_signature(record.mortgages)
        if signature not in groups:
            groups[signature] = CollateralGroup(record.mortgages, [], [])
            order.append(signature)
        groups[signature].properties.append(record.title)
        groups[signature].registry_keys.append(record.registry_key)

    property_order = {"토지": 0, "건물": 1}
    result = [groups[sig] for sig in order]
    for group in result:
        group.properties.sort(
            key=lambda item: (property_order.get(item.property_type, 99), _registry_order(item.registry_key))
        )
    return result


def find_machinery_group(groups: Sequence[CollateralGroup]) -> CollateralGroup:
    count, _, group = max(
        ((sum(bool(m.mortgage_list_no) for m in g.mortgages), -i, g) for i, g in enumerate(groups)),
        key=lambda x: (x[0], x[1]),
    )
    if count == 0:
        raise ValueError("저당법 목록번호가 있는 담보설정현황을 찾지 못했습니다.")
    return group
