"""입력 문서의 JSON 경로와 실행 식별자를 묶고 단계별 산출물을 읽고 쓴다."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from .normalization import registry_key, registry_sort_key


@dataclass(frozen=True)
class RegistrySource:
    registry_id: str
    title_path: Path
    encumbrance_path: Path
    title: Mapping[str, Any]
    encumbrance: Mapping[str, Any]


def load_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, payload: Mapping[str, Any]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def file_sha256(path: str | Path) -> str:
    return sha256(Path(path).read_bytes()).hexdigest()


def build_manifest(
    *,
    run_id: str,
    borrower_name: str,
    registry_pairs: Sequence[Mapping[str, Any]],
    appraisal_json_path: str | Path,
    mortgage_json_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    mortgage_data = load_json(mortgage_json_path)
    return {
        "run_id": run_id,
        "borrower_name": borrower_name,
        "registries": [
            {"title_path": str(item["title_json"]), "encumbrance_path": str(item["encumbrance_json"])}
            for item in registry_pairs
        ],
        "real_estate_appraisal_path": str(appraisal_json_path),
        "machinery_appraisal_path": str(appraisal_json_path),
        "mortgage_lists_path": str(mortgage_json_path),
        "mortgage_lists": [
            {"mortgage_list_no": m["mortgage_list_no"], "path": str(mortgage_json_path)}
            for m in mortgage_data.get("mortgage_lists", [])
        ],
        "output_path": str(output_path),
    }


def load_manifest_sources(manifest: Mapping[str, Any]) -> list[RegistrySource]:
    records: list[RegistrySource] = []
    seen: set[str] = set()
    for pair in manifest["registries"]:
        title_path = Path(pair["title_path"])
        enc_path = Path(pair["encumbrance_path"])
        title = load_json(title_path)
        enc = load_json(enc_path)
        title_id = registry_key(title.get("registry_id"), str(title_path))
        enc_id = registry_key(enc.get("registry_id"), str(enc_path))
        if title_id != enc_id:
            title_id = title_id or enc_id
        if title_id in seen:
            title_id = f"{title_id}_{len(seen) + 1}"
        seen.add(title_id)
        records.append(RegistrySource(title_id, title_path, enc_path, title, enc))
    return sorted(records, key=lambda item: registry_sort_key(item.registry_id))
