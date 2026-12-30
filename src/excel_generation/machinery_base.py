"""3단계. 저당목록과 가장 많이 겹치는 담보 그룹을 선택한다."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .manifest import load_json, write_json
from .normalization import normalize_list_no


def select_machinery_group(
    merged_encumbrance: Mapping[str, Any], mortgage_data: Mapping[str, Any]
) -> dict[str, Any]:
    target_lists = {
        normalize_list_no(m.get("mortgage_list_no"))
        for m in mortgage_data.get("mortgage_lists", [])
        if m.get("mortgage_list_no")
    }
    groups = list(merged_encumbrance.get("groups") or [])
    if not groups:
        return {
            "group": {"group_id": "group_00", "registry_ids": [], "mortgages": []},
            "mortgage_list_numbers": list(target_lists),
            "selection_warning": "등기부 담보 그룹이 없어 저당목록 번호만으로 빈 기계기구 그룹을 생성했습니다.",
        }

    candidates = []
    for index, group in enumerate(groups):
        numbers = [
            normalize_list_no(m.get("mortgage_list_no"))
            for m in group.get("mortgages", [])
            if m.get("mortgage_list_no")
        ]
        unique_numbers = list(dict.fromkeys(numbers))
        number_set = set(unique_numbers)
        overlap = number_set & target_lists
        candidates.append((len(overlap), len(number_set), -index, overlap, unique_numbers, group))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    overlap_count, number_count, _, overlap, unique_numbers, group = candidates[0]
    selected_numbers = (
        [number for number in unique_numbers if number in overlap] or unique_numbers or list(target_lists)
    )
    warning = None
    if overlap_count == 0:
        warning = "등기부 목록번호와 저당목록 JSON 번호가 정확히 겹치지 않아 최선 후보로 진행했습니다."
    elif len([item for item in candidates if item[0] == overlap_count and item[1] == number_count]) > 1:
        warning = "기계기구 담보 그룹 후보가 복수였으나 Excel 생성을 위해 첫 번째 최선 후보로 진행했습니다."
    return {"group": group, "mortgage_list_numbers": selected_numbers, "selection_warning": warning}


def stage3_machinery_base(
    *,
    manifest: Mapping[str, Any],
    merged_title_path: str | Path,
    merged_encumbrance_path: str | Path,
    stage_dir: str | Path,
) -> dict[str, Path]:
    merged_title = load_json(merged_title_path)
    merged_enc = load_json(merged_encumbrance_path)
    mortgage_data = load_json(manifest["mortgage_lists_path"])
    selection = select_machinery_group(merged_enc, mortgage_data)
    source_group = selection["group"]
    title_group = next(
        (g for g in merged_title.get("groups", []) if g.get("group_id") == source_group.get("group_id")),
        {"properties": []},
    )
    review_required = []
    if selection.get("selection_warning"):
        review_required.append(
            {"code": "machinery_group_selection_warning", "message": selection["selection_warning"]}
        )
    base = {
        "run_id": manifest["run_id"],
        "status": "ok",
        "source_group_id": source_group.get("group_id", "group_00"),
        "registry_ids": source_group.get("registry_ids", []),
        "locations": [p.get("location") for p in title_group.get("properties", [])],
        "properties": title_group.get("properties", []),
        "mortgages": source_group.get("mortgages", []),
        "mortgage_list_numbers": selection["mortgage_list_numbers"],
        "review_required": review_required,
        "blocking_errors": [],
    }
    return {
        "machinery_distribution_base": write_json(Path(stage_dir) / "machinery_distribution_base.json", base)
    }
