"""1단계. 같은 담보설정 내역을 가진 등기부를 묶어 표제부와 을구를 병합한다."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .manifest import load_manifest_sources, write_json
from .normalization import (
    clean,
    iso_date,
    normalize_list_no,
    normalize_mortgagee,
    normalize_shared,
    parse_date_tuple,
    parse_money,
    registry_sort_key,
)


def _mortgage_signature(raw_mortgages: Sequence[Mapping[str, Any]]) -> tuple[tuple[Any, ...], ...]:
    signature = []
    for source_order, mortgage in enumerate(raw_mortgages):
        signature.append(
            (
                iso_date(mortgage.get("registration")),
                parse_money(mortgage.get("maximum_claim")),
                normalize_mortgagee(mortgage.get("mortgagee")),
                normalize_shared(mortgage.get("shared_collateral")),
                normalize_list_no(mortgage.get("mortgage_list_no")),
                source_order,
            )
        )
    return tuple(signature)


def stage1_merge_registry(manifest: Mapping[str, Any], stage_dir: str | Path) -> dict[str, Path]:
    sources = load_manifest_sources(manifest)
    groups_by_signature: dict[tuple[tuple[Any, ...], ...], dict[str, Any]] = {}
    signature_order: list[tuple[tuple[Any, ...], ...]] = []

    for source in sources:
        mortgages_with_order = list(enumerate(source.encumbrance.get("mortgages") or []))
        mortgages_with_order.sort(key=lambda pair: (parse_date_tuple(pair[1].get("registration")), pair[0]))
        sorted_mortgages = [item for _, item in mortgages_with_order]
        signature = _mortgage_signature(sorted_mortgages)
        if signature not in groups_by_signature:
            group_id = f"group_{len(signature_order) + 1:02d}"
            groups_by_signature[signature] = {
                "group_id": group_id,
                "registry_ids": [],
                "properties": [],
                "mortgages": sorted_mortgages,
            }
            signature_order.append(signature)
        group = groups_by_signature[signature]
        group["registry_ids"].append(source.registry_id)
        group["properties"].append(
            {
                "property_id": f"{source.registry_id}:title",
                "registry_id": source.registry_id,
                "property_type": clean(source.title.get("property_type")),
                "location": clean(source.title.get("location")),
                "details": str(source.title.get("details") or "").strip(),
                "source_path": str(source.title_path),
            }
        )

    title_groups = []
    enc_groups = []
    for signature in signature_order:
        group = groups_by_signature[signature]
        group["properties"].sort(
            key=lambda p: (
                {"토지": 0, "건물": 1}.get(p["property_type"], 9),
                registry_sort_key(p["registry_id"]),
            )
        )
        title_groups.append({k: group[k] for k in ("group_id", "registry_ids", "properties")})
        enc_mortgages = []
        for rank, mortgage in enumerate(group["mortgages"], start=1):
            enc_mortgages.append(
                {
                    "mortgage_id": f"{group['group_id']}:mortgage_{rank:02d}",
                    "rank": rank,
                    "registration": iso_date(mortgage.get("registration")),
                    "maximum_claim": parse_money(mortgage.get("maximum_claim")),
                    "mortgagee": clean(mortgage.get("mortgagee")),
                    "shared_collateral": normalize_shared(mortgage.get("shared_collateral")),
                    "mortgage_list_no": normalize_list_no(mortgage.get("mortgage_list_no")),
                    "source_order": rank,
                }
            )
        enc_groups.append(
            {"group_id": group["group_id"], "registry_ids": group["registry_ids"], "mortgages": enc_mortgages}
        )

    stage_dir = Path(stage_dir)
    merged_title = {
        "run_id": manifest["run_id"],
        "status": "ok",
        "groups": title_groups,
        "review_required": [],
        "blocking_errors": [],
    }
    merged_encumbrance = {
        "run_id": manifest["run_id"],
        "status": "ok",
        "groups": enc_groups,
        "review_required": [],
        "blocking_errors": [],
    }
    validation = {
        "run_id": manifest["run_id"],
        "status": "ok",
        "registry_count": len(sources),
        "group_count": len(title_groups),
        "registry_ids": [s.registry_id for s in sources],
        "review_required": [],
        "blocking_errors": [],
    }
    return {
        "merged_title": write_json(stage_dir / "merged_title.json", merged_title),
        "merged_encumbrance": write_json(stage_dir / "merged_encumbrance.json", merged_encumbrance),
        "merge_validation": write_json(stage_dir / "merge_validation.json", validation),
    }
