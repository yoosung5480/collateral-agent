"""4단계. 감정평가 기계기구별 저당목록 포함 여부를 대조한다."""

from __future__ import annotations

import asyncio
import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from src import config

from .manifest import load_json, write_json
from .models import MachineryItemMatch, MortgageListMatchDecision
from .normalization import clean, normalize_list_no, short_list_no

MACHINERY_MATCH_SYSTEM_PROMPT = """
너는 감정평가서 기계기구 행과 공장저당법 기계기구목록 행의 동일성 대조자다.

목표:
감정평가 행과 저당목록 항목이 동일한 실제 기계기구를 의미하는지 판단하여
ID 관계만 반환한다. 금액을 생성하거나 수정하지 않는다.

핵심 식별정보:
1. 명칭(name)
2. 제작자(manufacturer)
3. 제작연월(manufactured_date)

위 3개가 핵심 식별정보다.
규격(specification), 수량(quantity), 문서 등장순서(source_order)는
핵심 3개가 여러 후보에서 비슷할 때만 보조 근거로 사용한다.

OCR 노이즈 처리:
- 대소문자, 띄어쓰기, 구두점 차이는 무시한다.
- 명백한 OCR 오탈자나 표기 변형은 의미적으로 동일한 것으로 허용한다.
  예:
  - "Over Head Crane" ≈ "Over head Crene"
  - "경남 HC" ≈ "경남H.C" ≈ "경남 호이스트"
  - "Atlas Copco" ≈ "ATLAS COPCO"
  - "2012.06/11" ≈ "2012.06.11"
- 단, 의미가 실제로 다른 명칭이나 제작자를 OCR 오타라고 임의로 가정하지 않는다.

판정 규칙:
- 핵심 3개가 의미적으로 일치하면 matched를 우선한다.
- 핵심 3개 중 일부에 OCR 노이즈가 있어도 나머지 핵심정보가 강하게 일치하면 matched할 수 있다.
- 핵심정보가 비슷한 후보가 둘 이상이면 specification, quantity, source_order로 구분한다.
- 보조정보가 다르다는 이유만으로 핵심 3개가 일치하는 항목을 unmatched로 만들지 않는다.
- 핵심정보 자체가 충돌하면 unresolved로 둔다.
- 목록 전체에 대응 가능한 항목이 없을 때만 unmatched로 둔다.

보수성:
OCR 오타라고 설명 가능한 작은 표기 차이는 허용하되,
서로 다른 장비를 억지로 동일하다고 추정하지 않는다.
""".strip()


def build_machinery_appraisal_items(appraisal: Mapping[str, Any]) -> list[dict[str, Any]]:
    items = []
    for index, item in enumerate(appraisal.get("machinery") or [], start=1):
        amount = item.get("amount")
        unit_price = item.get("unit_price")
        quantity = item.get("quantity")
        row = dict(item)
        if unit_price is not None and quantity is not None and amount is not None:
            try:
                if int(float(unit_price) * float(quantity)) != int(float(amount)):
                    row.setdefault("warnings", []).append(
                        "단가*수량과 금액이 일치하지 않아 원문 값을 그대로 사용했습니다."
                    )
            except TypeError, ValueError:
                row.setdefault("warnings", []).append(
                    "단가/수량/금액 형식을 검산할 수 없어 원문 값을 그대로 사용했습니다."
                )
        row["appraisal_item_id"] = f"machine_{index:03d}"
        row["appraisal_serial_no"] = str(index)
        row["manufactured_date"] = row.get("manufacture_date")
        row["appraised_value"] = amount
        items.append(row)
    return items


def build_mortgage_list_items(mortgage_list: Mapping[str, Any]) -> list[dict[str, Any]]:
    prefix = "list_" + short_list_no(mortgage_list.get("mortgage_list_no")).replace("-", "_")
    result = []
    for index, item in enumerate(mortgage_list.get("machinery_items") or [], start=1):
        row = dict(item)
        row["list_item_id"] = f"{prefix}:item_{index:03d}"
        row["source_order"] = index
        result.append(row)
    return result


def run_one_machinery_match(
    llm: Any,
    list_no: str,
    appraisal_items: Sequence[Mapping[str, Any]],
    list_items: Sequence[Mapping[str, Any]],
) -> MortgageListMatchDecision:
    parser = llm.with_structured_output(MortgageListMatchDecision, method="function_calling")
    payload = {
        "mortgage_list_no": list_no,
        "appraisal_items": appraisal_items,
        "mortgage_list_items": list_items,
    }
    return parser.invoke(
        [
            SystemMessage(
                content=(
                    "너는 기계기구 감정평가 행과 공장저당법 목록 항목의 동일성 대조자다. "
                    "감정평가 행 ID와 저당목록 항목 ID의 관계만 반환한다. 금액을 만들지 않는다. "
                    "명칭만으로 matched하지 말고 제작자, 제작연월, 규격/용량, 수량, 반복 등장 순서를 함께 본다. "
                    "목록 전체에서 같은 항목이 없음이 확인되면 unmatched, 후보가 복수이거나 OCR상 불명확하면 unresolved로 둔다."
                )
            ),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ]
    )


async def async_run_one_machinery_match(
    llm: Any,
    list_no: str,
    appraisal_items: Sequence[Mapping[str, Any]],
    list_items: Sequence[Mapping[str, Any]],
) -> MortgageListMatchDecision:
    parser = llm.with_structured_output(MortgageListMatchDecision, method="function_calling")
    payload = {
        "mortgage_list_no": list_no,
        "appraisal_items": appraisal_items,
        "mortgage_list_items": list_items,
    }
    return await parser.ainvoke(
        [
            SystemMessage(content=MACHINERY_MATCH_SYSTEM_PROMPT),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ]
    )


def _appraisal_item_order(appraisal_item_id: str) -> int:
    match = re.search(r"(\d+)$", appraisal_item_id)
    return int(match.group(1)) if match else 10**9


def _resolved_machinery_cells(
    *,
    decision: MortgageListMatchDecision,
    list_items: Sequence[Mapping[str, Any]],
    appraisal_items: Sequence[Mapping[str, Any]],
) -> dict[str, tuple[str | None, dict[str, Any] | None]]:
    """Convert LLM candidate matches into O/X/null while enforcing item quantity.

    The LLM supplies semantic candidate IDs. Code consumes each list item only up
    to its source quantity and uses appraisal row order to break repeated-item
    ties, which is the deterministic rule required by the guide.
    """

    quantity_by_item_id = {item["list_item_id"]: int(item.get("quantity") or 1) for item in list_items}
    appraisal_name_by_id = {
        item["appraisal_item_id"]: clean(item.get("name")).casefold() for item in appraisal_items
    }
    candidates_by_list_item: dict[str, list[MachineryItemMatch]] = defaultdict(list)
    match_by_appraisal_id = {match.appraisal_item_id: match for match in decision.matches}
    for match in decision.matches:
        matched_list_item_ids = list(match.matched_list_item_ids)
        if match.decision == "unresolved" and not matched_list_item_ids:
            conflict_text = " ".join(match.conflicts + match.evidence)
            for token in re.findall(r"item[_\\s-]*(\\d+)", conflict_text, flags=re.IGNORECASE):
                suffix = f":item_{int(token):03d}"
                matched_list_item_ids.extend(
                    item["list_item_id"] for item in list_items if item["list_item_id"].endswith(suffix)
                )
            if not matched_list_item_ids:
                appraisal_name = appraisal_name_by_id.get(match.appraisal_item_id)
                same_name_items = [
                    item["list_item_id"]
                    for item in list_items
                    if appraisal_name and clean(item.get("name")).casefold() == appraisal_name
                ]
                if len(same_name_items) == 1:
                    matched_list_item_ids.extend(same_name_items)
        if match.decision in {"matched", "unresolved"}:
            for list_item_id in matched_list_item_ids:
                candidates_by_list_item[list_item_id].append(match)

    selected: dict[str, set[str]] = defaultdict(set)
    for list_item_id, candidates in candidates_by_list_item.items():
        candidates.sort(key=lambda item: _appraisal_item_order(item.appraisal_item_id))
        for candidate in candidates[: quantity_by_item_id.get(list_item_id, 1)]:
            selected[candidate.appraisal_item_id].add(list_item_id)

    resolved: dict[str, tuple[str | None, dict[str, Any] | None]] = {}
    for appraisal_id, match in match_by_appraisal_id.items():
        if match.decision == "unmatched":
            resolved[appraisal_id] = ("X", None)
        elif match.decision == "matched" and not match.matched_list_item_ids:
            resolved[appraisal_id] = ("O", {"matched_list_item_ids": [], "evidence": match.evidence})
        elif selected.get(appraisal_id):
            resolved[appraisal_id] = (
                "O",
                {"matched_list_item_ids": sorted(selected[appraisal_id]), "evidence": match.evidence},
            )
        elif match.matched_list_item_ids:
            resolved[appraisal_id] = ("X", None)
        else:
            resolved[appraisal_id] = (
                None,
                {
                    "code": "unresolved_machinery_match",
                    "list_no": decision.mortgage_list_no,
                    "match": match.model_dump(),
                },
            )
    return resolved


def _fallback_machinery_decision(
    list_no: str, appraisal_items: Sequence[Mapping[str, Any]], *, error: Any | None = None
) -> MortgageListMatchDecision:
    review = []
    if error is not None:
        review.append(
            {
                "code": "machinery_match_fallback",
                "list_no": list_no,
                "error": f"{type(error).__name__}: {error}",
            }
        )
    return MortgageListMatchDecision(
        mortgage_list_no=list_no,
        source_completeness="unknown",
        matches=[
            MachineryItemMatch(
                appraisal_item_id=str(item.get("appraisal_item_id")),
                decision="unmatched",
                evidence=["자동 대조 실패/자료 부족으로 미포함 처리 후 Excel 생성을 계속했습니다."],
            )
            for item in appraisal_items
        ],
        review_required=review,
    )


def _resolve_mortgage_list_for_matching(
    *,
    list_no: str,
    lists_by_no: Mapping[str, Mapping[str, Any]],
    appraisal_items: Sequence[Mapping[str, Any]],
) -> tuple[Mapping[str, Any] | None, MortgageListMatchDecision | None]:
    """Return source list data or a non-blocking fallback decision.

    Generic inputs can contain registry list numbers that are absent from the
    parsed mortgage-list JSON.  That mismatch is an audit warning, not a reason
    to stop Excel creation.
    """

    normalized = normalize_list_no(list_no)
    mortgage_list = lists_by_no.get(normalized)
    if mortgage_list is not None:
        return mortgage_list, None
    fallback = _fallback_machinery_decision(
        list_no,
        appraisal_items,
        error=KeyError(f"mortgage list not found for {list_no}"),
    )
    fallback.review_required.append(
        {
            "code": "missing_mortgage_list_source",
            "list_no": list_no,
            "message": "등기부 기준 저당목록 번호가 파싱된 목록 JSON에 없어 해당 목록은 X/fallback으로 처리하고 Excel 생성을 계속했습니다.",
        }
    )
    return None, fallback


def _run_one_machinery_match_or_fallback(
    llm: Any,
    list_no: str,
    appraisal_items: Sequence[Mapping[str, Any]],
    list_items: Sequence[Mapping[str, Any]],
) -> MortgageListMatchDecision:
    try:
        return run_one_machinery_match(llm, list_no, appraisal_items, list_items)
    except Exception as exc:  # noqa: BLE001 - generation must continue with audit trail
        return _fallback_machinery_decision(list_no, appraisal_items, error=exc)


async def _async_run_one_machinery_match_or_fallback(
    llm: Any,
    list_no: str,
    appraisal_items: Sequence[Mapping[str, Any]],
    list_items: Sequence[Mapping[str, Any]],
) -> MortgageListMatchDecision:
    try:
        return await async_run_one_machinery_match(llm, list_no, appraisal_items, list_items)
    except Exception as exc:  # noqa: BLE001 - generation must continue with audit trail
        return _fallback_machinery_decision(list_no, appraisal_items, error=exc)


@dataclass
class _MatchInputs:
    """없는 목록은 즉시 X 판정하고, 원문이 있는 목록만 모델에 보낸다."""

    base: Mapping[str, Any]
    appraisal_items: list[dict[str, Any]]
    list_items_by_no: dict[str, list[dict[str, Any]]]
    pending: list[tuple[str, list[dict[str, Any]]]]
    fallbacks: list[MortgageListMatchDecision]


def _prepare_matches(manifest: Mapping[str, Any], machinery_base_path: str | Path) -> _MatchInputs:
    base = load_json(machinery_base_path)
    appraisal_items = build_machinery_appraisal_items(load_json(manifest["machinery_appraisal_path"]))
    mortgage_data = load_json(manifest["mortgage_lists_path"])
    lists_by_no = {
        normalize_list_no(m.get("mortgage_list_no")): m
        for m in mortgage_data.get("mortgage_lists", [])
        if m.get("mortgage_list_no")
    }

    list_items_by_no: dict[str, list[dict[str, Any]]] = {}
    pending = []
    fallbacks: list[MortgageListMatchDecision] = []
    mortgage_list_numbers = list(base.get("mortgage_list_numbers") or [])
    for list_no in mortgage_list_numbers:
        mortgage_list, fallback = _resolve_mortgage_list_for_matching(
            list_no=list_no,
            lists_by_no=lists_by_no,
            appraisal_items=appraisal_items,
        )
        if fallback is not None:
            fallbacks.append(fallback)
            list_items_by_no[normalize_list_no(list_no)] = []
            continue
        list_items = build_mortgage_list_items(mortgage_list or {})
        list_items_by_no[normalize_list_no(list_no)] = list_items
        pending.append((list_no, list_items))
    return _MatchInputs(base, appraisal_items, list_items_by_no, pending, fallbacks)


def stage4_machinery_match(
    *,
    llm: Any,
    manifest: Mapping[str, Any],
    machinery_base_path: str | Path,
    stage_dir: str | Path,
) -> dict[str, Path]:
    inputs = _prepare_matches(manifest, machinery_base_path)
    decisions = inputs.fallbacks.copy()
    if inputs.pending:
        with ThreadPoolExecutor(max_workers=min(config.MATCHING_WORKERS, len(inputs.pending))) as pool:
            futures = [
                pool.submit(_run_one_machinery_match_or_fallback, llm, list_no, inputs.appraisal_items, items)
                for list_no, items in inputs.pending
            ]
            decisions.extend(future.result() for future in futures)
    return _write_match_results(manifest["run_id"], inputs, decisions, stage_dir)


async def async_stage4_machinery_match(
    *,
    llm: Any,
    manifest: Mapping[str, Any],
    machinery_base_path: str | Path,
    stage_dir: str | Path,
) -> dict[str, Path]:
    inputs = _prepare_matches(manifest, machinery_base_path)
    tasks = [
        _async_run_one_machinery_match_or_fallback(llm, list_no, inputs.appraisal_items, items)
        for list_no, items in inputs.pending
    ]
    decisions = inputs.fallbacks.copy()
    if tasks:
        decisions.extend(await asyncio.gather(*tasks))
    return _write_match_results(manifest["run_id"], inputs, decisions, stage_dir)


def _write_match_results(
    run_id: str,
    inputs: _MatchInputs,
    decisions: Sequence[MortgageListMatchDecision],
    stage_dir: str | Path,
) -> dict[str, Path]:
    base = inputs.base
    appraisal_items = inputs.appraisal_items
    mortgage_list_numbers = list(base.get("mortgage_list_numbers") or [])
    stage_dir = Path(stage_dir)
    for decision in decisions:
        token = short_list_no(decision.mortgage_list_no).replace("-", "_")
        write_json(stage_dir / f"list_match_{token}.json", decision.model_dump())

    resolved_by_no = {
        normalize_list_no(d.mortgage_list_no): _resolved_machinery_cells(
            decision=d,
            list_items=inputs.list_items_by_no[normalize_list_no(d.mortgage_list_no)],
            appraisal_items=appraisal_items,
        )
        for d in decisions
    }
    review_required: list[dict[str, Any]] = []
    for decision in decisions:
        review_required.extend(decision.review_required)
    rows = []
    for item in appraisal_items:
        membership: dict[str, str | None] = {}
        evidence: dict[str, Any] = {}
        for list_no in mortgage_list_numbers:
            resolved = resolved_by_no[normalize_list_no(list_no)].get(item["appraisal_item_id"])
            if resolved is None:
                membership[list_no] = None
                review_required.append(
                    {
                        "code": "missing_machinery_match",
                        "list_no": list_no,
                        "appraisal_item_id": item["appraisal_item_id"],
                    }
                )
            elif resolved[0] == "O":
                membership[list_no] = "O"
                evidence[list_no] = resolved[1]
            elif resolved[0] == "X":
                membership[list_no] = "X"
            else:
                membership[list_no] = None
                review_required.append(
                    resolved[1]
                    or {
                        "code": "unresolved_machinery_match",
                        "list_no": list_no,
                        "appraisal_item_id": item["appraisal_item_id"],
                    }
                )
        rows.append(
            {
                "appraisal_row_index": int(item["appraisal_serial_no"]),
                "appraisal_item_id": item["appraisal_item_id"],
                "name": item.get("name"),
                "manufacturer": item.get("manufacturer"),
                "manufacture_date": item.get("manufacture_date"),
                "quantity": item.get("quantity"),
                "unit_price": item.get("unit_price"),
                "amount": item.get("amount"),
                "membership": membership,
                "match_evidence": evidence,
            }
        )
    quantity_total = sum(item.get("quantity") or 0 for item in appraisal_items)
    amount_total = sum(item.get("amount") or 0 for item in appraisal_items)
    table_plan = {
        "run_id": run_id,
        "status": "ok" if not review_required else "review_required",
        "source_group_id": base["source_group_id"],
        "registry_ids": base["registry_ids"],
        "locations": base["locations"],
        "properties": base["properties"],
        "mortgages": base["mortgages"],
        "mortgage_list_numbers": mortgage_list_numbers,
        "quantity_total": quantity_total,
        "total_appraised_value": amount_total,
        "comparison_rows": rows,
        "review_required": review_required,
        "blocking_errors": [],
    }
    verification = {
        "run_id": run_id,
        "status": table_plan["status"],
        "review_required": table_plan["review_required"],
        "blocking_errors": [],
    }
    return {
        "machinery_match_verification": write_json(
            stage_dir / "machinery_match_verification.json", verification
        ),
        "machinery_table_plan": write_json(stage_dir / "machinery_table_plan.json", table_plan),
    }
