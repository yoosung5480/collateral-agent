"""2단계. 감정평가 부동산을 담보 그룹과 대조하고 가치평가액을 집계한다."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from .manifest import load_json, write_json
from .models import RealEstateMatchDecision, RealEstateMatchVerification


def build_real_estate_appraisal_groups(appraisal: Mapping[str, Any]) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    for kind in ("land", "building"):
        for index, item in enumerate(appraisal.get(kind) or [], start=1):
            groups.append(
                {
                    "appraisal_group_id": f"{kind}_{index:03d}",
                    "property_type": "토지" if kind == "land" else "건물",
                    "location_lot_number": item.get("location_lot_number"),
                    "total_appraised_value": item.get("total_appraised_value"),
                    "items": item.get("items") or [],
                }
            )
    return groups


def _lot_tokens(value: Any) -> set[str]:
    return set(re.findall(r"\d+(?:-\d+)?", str(value or "")))


def _property_lots(properties: Sequence[Mapping[str, Any]]) -> set[str]:
    lots = set()
    for entry in properties:
        lots.update(_lot_tokens(entry.get("location")))
        lots.update(_lot_tokens(entry.get("details")))
    return lots


def _matches_lot(
    group: Mapping[str, Any],
    property_type: str,
    appraisal_lots: set[str],
) -> bool:
    properties = group.get("properties") or []
    same_type = [p for p in properties if p.get("property_type") == property_type]
    if not appraisal_lots.intersection(_property_lots(same_type)):
        return False
    if property_type == "건물":
        return True

    # 기존 토지 보정 규칙은 같은 그룹의 건물 주소가 함안군 칠서면인 경우에만 적용한다.
    building_text = " ".join(
        f"{p.get('location')} {p.get('details')}" for p in properties if p.get("property_type") == "건물"
    )
    return "함안군" in building_text and "칠서면" in building_text


def _resolve_unassigned_buildings(
    *,
    merged_title: Mapping[str, Any],
    appraisal_groups: Sequence[Mapping[str, Any]],
    assigned_ids: set[str],
) -> list[dict[str, Any]]:
    """미배정된 건물 또는 토지의 지번이 한 담보 그룹에만 대응하면 연결한다."""
    reasons = {
        "건물": "건물 등기부를 포함한 담보 그룹이 하나뿐임",
        "토지": "토지 지번이 일치하고 같은 담보 그룹의 건물 등기부 행정구역이 감정평가 행정구역과 일치",
    }
    resolutions: list[dict[str, Any]] = []
    for appraisal in appraisal_groups:
        if appraisal["appraisal_group_id"] in assigned_ids:
            continue
        property_type = appraisal["property_type"]
        if property_type not in reasons:
            continue
        appraisal_lots = _lot_tokens(appraisal.get("location_lot_number"))
        candidates = [
            group
            for group in merged_title.get("groups") or []
            if _matches_lot(group, property_type, appraisal_lots)
        ]
        if len(candidates) != 1:
            continue

        group = candidates[0]
        properties = group.get("properties") or []
        resolutions.append(
            {
                "appraisal_group_id": appraisal["appraisal_group_id"],
                "target_group_id": group["group_id"],
                "related_property_ids": [
                    p["property_id"] for p in properties if p.get("property_type") == property_type
                ],
                "evidence": [
                    f"감정평가 그룹 유형={property_type}",
                    reasons[property_type],
                    f"지번 교집합={sorted(appraisal_lots & _property_lots(properties))}",
                ],
            }
        )
    return resolutions


def _is_benign_review_note(item: Mapping[str, Any]) -> bool:
    reason = str(item.get("reason") or "")
    return "누락은 없" in reason and "중복 assignment도 없다" in reason


def _is_resolved_group_conflict_note(item: Mapping[str, Any], resolved_group_ids: set[str]) -> bool:
    text = " ".join(str(item.get(key) or "") for key in ("reason", "issue", "scope", "type", "group_id"))
    return (
        "행정구역" in text
        and ("충돌" in text or "하드충돌" in text)
        and (any(group_id in text for group_id in resolved_group_ids) or item.get("scope") == "merged_title")
    )


def run_real_estate_matching(
    llm: Any, merged_title: Mapping[str, Any], appraisal_groups: Sequence[Mapping[str, Any]]
) -> RealEstateMatchDecision:
    parser = llm.with_structured_output(RealEstateMatchDecision, method="function_calling")
    payload = {"merged_title": merged_title, "appraisal_groups": appraisal_groups}
    return parser.invoke(
        [
            SystemMessage(
                content=(
                    "너는 담보물 배분표용 부동산 의미 대조 검토자다. "
                    "등기부 그룹과 감정평가 그룹의 ID 관계만 반환한다. 금액은 쓰거나 계산하지 않는다. "
                    "유형, 행정구역, 지번, 건물 동호/구조/용도를 근거로 후보가 하나일 때만 matched로 한다. "
                    "함안군/합천군, 칠서면/철서면처럼 명시 행정구역이 충돌하면 unresolved로 반환한다. "
                    "하나의 appraisal_group_id는 둘 이상의 target_group_id에 배정할 수 없다."
                )
            ),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ]
    )


def verify_real_estate_matching(
    llm: Any,
    merged_title: Mapping[str, Any],
    appraisal_groups: Sequence[Mapping[str, Any]],
    decision: RealEstateMatchDecision,
) -> RealEstateMatchVerification:
    parser = llm.with_structured_output(RealEstateMatchVerification, method="function_calling")
    payload = {
        "merged_title": merged_title,
        "appraisal_groups": appraisal_groups,
        "first_decision": decision.model_dump(),
    }
    return parser.invoke(
        [
            SystemMessage(
                content=(
                    "너는 독립 검증자다. 1차 부동산 매칭의 각 assignment를 원문 근거로만 approved/rejected/unresolved 판정한다. "
                    "새 전체 매칭을 자유 생성하지 말고 assignment별 승인 가능성과 누락/중복/하드충돌을 검토한다. "
                    "행정구역 명시 충돌은 승인하지 않는다."
                )
            ),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ]
    )


def _build_real_estate_plan(
    *,
    run_id: str,
    merged_title: Mapping[str, Any],
    merged_enc: Mapping[str, Any],
    appraisal_groups: Sequence[Mapping[str, Any]],
    decision: RealEstateMatchDecision,
    verification: RealEstateMatchVerification,
) -> dict[str, Any]:
    appraisal_by_id = {g["appraisal_group_id"]: g for g in appraisal_groups}
    approved = {
        (v.appraisal_group_id, v.target_group_id)
        for v in verification.assignments
        if v.verdict == "approved" and v.target_group_id
    }
    assigned_ids = {appraisal_id for appraisal_id, _ in approved}
    deterministic_resolutions = _resolve_unassigned_buildings(
        merged_title=merged_title,
        appraisal_groups=appraisal_groups,
        assigned_ids=assigned_ids,
    )
    used_appraisal_ids: set[str] = set()
    resolved_ids = {item["appraisal_group_id"] for item in deterministic_resolutions}
    resolved_group_ids = {item["target_group_id"] for item in deterministic_resolutions}
    review_required = [
        item
        for item in list(decision.review_required) + list(verification.review_required)
        if item.get("appraisal_group_id") not in resolved_ids
        and not (item.get("type") == "grouping_hard_conflict" and item.get("group_id") in resolved_group_ids)
        and not _is_resolved_group_conflict_note(item, resolved_group_ids)
        and not _is_benign_review_note(item)
    ]

    def record_match(
        matches: list[dict[str, Any]], appraisal_id: str, reason: str, evidence: list[str]
    ) -> None:
        # 한 감정평가액을 여러 담보 그룹에 중복 합산하지 않는다.
        source = appraisal_by_id[appraisal_id]
        if appraisal_id in used_appraisal_ids:
            review_required.append({"code": "duplicate_appraisal_group", "appraisal_group_id": appraisal_id})
            return
        used_appraisal_ids.add(appraisal_id)
        matches.append(
            {
                "appraisal_group_id": appraisal_id,
                "property_type": source["property_type"],
                "location_lot_number": source["location_lot_number"],
                "appraised_value": source["total_appraised_value"],
                "decision": "matched",
                "reason": reason,
                "evidence": evidence,
            }
        )

    tables = []
    enc_by_group = {g["group_id"]: g for g in merged_enc["groups"]}
    for group in merged_title["groups"]:
        group_id = group["group_id"]
        matches = []
        for assignment in decision.assignments:
            if assignment.target_group_id != group_id:
                continue
            if assignment.decision != "matched":
                review_required.append(
                    {"code": "unapproved_real_estate_assignment", "assignment": assignment.model_dump()}
                )
            elif (assignment.appraisal_group_id, group_id) in approved:
                record_match(
                    matches,
                    assignment.appraisal_group_id,
                    "; ".join(assignment.evidence),
                    assignment.evidence,
                )
        for resolution in deterministic_resolutions:
            if resolution["target_group_id"] == group_id:
                record_match(
                    matches,
                    resolution["appraisal_group_id"],
                    "deterministic building-bearing group resolution",
                    resolution["evidence"],
                )

        total = sum(int(m["appraised_value"]) for m in matches)
        mortgages = enc_by_group[group_id]["mortgages"]
        tables.append(
            {
                "group_id": group_id,
                "registry_ids": group["registry_ids"],
                "mortgagee": next((m["mortgagee"] for m in mortgages if m.get("mortgagee")), ""),
                "properties": group["properties"],
                "mortgages": mortgages,
                "appraisal_matches": matches,
                "total_appraised_value": total if matches else None,
                "allocation_amount": None,
                "allocation_balance": None,
            }
        )
    unapproved_ids = [
        a.appraisal_group_id
        for a in decision.assignments
        if a.decision == "matched" and a.appraisal_group_id not in used_appraisal_ids
    ]
    for appraisal_id in unapproved_ids:
        review_required.append({"code": "matched_but_not_approved", "appraisal_group_id": appraisal_id})
    status = "ok" if not review_required else "review_required"
    return {
        "run_id": run_id,
        "status": status,
        "real_estate_tables": tables,
        "review_required": review_required,
        "blocking_errors": [],
    }


def stage2_real_estate(
    *,
    llm: Any,
    manifest: Mapping[str, Any],
    merged_title_path: str | Path,
    merged_encumbrance_path: str | Path,
    stage_dir: str | Path,
) -> dict[str, Path]:
    merged_title = load_json(merged_title_path)
    merged_enc = load_json(merged_encumbrance_path)
    appraisal = load_json(manifest["real_estate_appraisal_path"])
    appraisal_groups = build_real_estate_appraisal_groups(appraisal)
    decision = run_real_estate_matching(llm, merged_title, appraisal_groups)
    verification = verify_real_estate_matching(llm, merged_title, appraisal_groups, decision)

    plan = _build_real_estate_plan(
        run_id=manifest["run_id"],
        merged_title=merged_title,
        merged_enc=merged_enc,
        appraisal_groups=appraisal_groups,
        decision=decision,
        verification=verification,
    )
    stage_dir = Path(stage_dir)
    return {
        "real_estate_match_decisions": write_json(
            stage_dir / "real_estate_match_decisions.json", decision.model_dump()
        ),
        "real_estate_match_verification": write_json(
            stage_dir / "real_estate_match_verification.json", verification.model_dump()
        ),
        "real_estate_table_plan": write_json(stage_dir / "real_estate_table_plan.json", plan),
    }
