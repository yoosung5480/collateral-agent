"""문서 간 비교에 사용하는 등기부 번호, 날짜, 금액, 저당목록 표기 정규화."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

REGISTRY_PATTERN = re.compile(r"registry_(\d+)", re.IGNORECASE)
MONEY_PATTERN = re.compile(r"-?\d[\d,]*")
LIST_NO_PATTERN = re.compile(r"(\d{4})\s*-\s*(\d+)")


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def registry_key(value: Any, fallback: str = "") -> str:
    match = REGISTRY_PATTERN.search(str(value or "")) or REGISTRY_PATTERN.search(fallback)
    if match:
        return f"registry_{int(match.group(1)):02d}"
    fallback_stem = Path(str(fallback or "registry_unknown")).stem
    safe = re.sub(r"[^0-9A-Za-z가-힣_.-]+", "_", fallback_stem).strip("_")
    return safe or "registry_unknown"


def registry_sort_key(value: str) -> tuple[int, str]:
    match = re.search(r"(\d+)", value)
    return (int(match.group(1)) if match else 10**9, value)


def parse_date_tuple(value: Any) -> tuple[int, int, int]:
    text = clean(value).replace("년", ".").replace("월", ".").replace("일", "")
    text = text.replace("-", ".").replace("/", ".")
    match = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", text)
    if match:
        return tuple(map(int, match.groups()))  # type: ignore[return-value]
    # 시연/범용 문서에서는 날짜 OCR이 깨져도 pipeline을 중단하지 않는다.
    return (9999, 12, 31)


def iso_date(value: Any) -> str:
    text = clean(value)
    match = re.search(
        r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", text.replace("년", ".").replace("월", ".").replace("일", "")
    )
    if not match:
        return text
    y, m, d = map(int, match.groups())
    return f"{y:04d}-{m:02d}-{d:02d}"


def parse_money(value: Any) -> int:
    match = MONEY_PATTERN.search(str(value or ""))
    if not match:
        return 0
    return int(match.group(0).replace(",", ""))


def normalize_shared(value: Any) -> str:
    text = clean(value)
    return "공담" if text in {"공용담보", "공동담보", "공담", "공동탐보"} else text


def normalize_mortgagee(value: Any) -> str:
    text = clean(value)
    text = re.sub(r"^주식회사\s*", "", text)
    text = re.sub(r"\s+", "", text)
    return text


def normalize_list_no(value: Any) -> str:
    text = clean(value)
    match = LIST_NO_PATTERN.search(text)
    if match:
        return f"공장 및 광업재단 저당법 제6조 목록 제{match.group(1)}-{int(match.group(2))}호"
    return text


def short_list_no(value: Any) -> str:
    match = LIST_NO_PATTERN.search(str(value or ""))
    return f"{match.group(1)}-{int(match.group(2))}" if match else clean(value)
