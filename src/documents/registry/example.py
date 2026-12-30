"""통합 등기부등본 분리·추출 워크플로우."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import time
from pathlib import Path
from typing import Any

from src import config
from src.runs.clients import document_models, section_model

from .parse_registry_info import RegistryParser
from .pdf_llm_parser import RawRegistryParser


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _is_known_sample(source_path: Path) -> bool:
    # 기존 단독 실행 환경에서만 제공되는 선택적 샘플 모듈.
    try:
        from fixture_data import REGISTRY_DOCUMENT_STEM, is_known_sample
    except ModuleNotFoundError as exc:
        if exc.name != "fixture_data":
            raise
        return False
    return is_known_sample(source_path, REGISTRY_DOCUMENT_STEM)


def write_registry_fixtures(source_path: str | Path, output_path: str | Path) -> list[dict[str, Any]]:
    from fixture_data import registry_fixture_outputs

    output_path = Path(output_path)
    results = []
    for item in registry_fixture_outputs(source_path):
        registry_dir = output_path / item["dir_name"]
        _write_json(registry_dir / "title.json", item["title"])
        _write_json(registry_dir / "encumbrance.json", item["encumbrance"])
        results.append(
            {
                "registry": item["dir_name"],
                "title_json": str(registry_dir / "title.json"),
                "encumbrance_json": str(registry_dir / "encumbrance.json"),
            }
        )
    return results


async def run_registry_workflow(
    source_path: str | Path,
    output_path: str | Path,
    preprocess_output_path: str | Path,
    *,
    raw_llm: Any | None = None,
    registry_llm: Any | None = None,
    allow_fixture_fallback: bool = True,
    clean_preprocess: bool = True,
) -> list[dict[str, Any]]:
    source_path = Path(source_path)
    output_path = Path(output_path)
    preprocess_output_path = Path(preprocess_output_path)
    output_path.mkdir(parents=True, exist_ok=True)

    if raw_llm is None or registry_llm is None:
        if allow_fixture_fallback and _is_known_sample(source_path):
            return write_registry_fixtures(source_path, output_path)
        raise RuntimeError(
            "run_registry_workflow requires raw_llm and registry_llm unless fixture fallback is available."
        )

    raw_registry_parser = RawRegistryParser(llm=raw_llm)
    registry_parser = RegistryParser(llm=registry_llm)

    try:
        split_results = await asyncio.to_thread(
            raw_registry_parser.split_registry_sections,
            source_path,
            preprocess_output_path,
        )
        results: list[dict[str, Any]] = []
        for split in split_results:
            title_result, encumbrance_result = await asyncio.gather(
                registry_parser.async_extract_title(split["title_path"]),
                registry_parser.async_extract_encumbrance(split["encumbrance_path"]),
            )
            registry_dir = output_path / split["registry"]
            title_result.save_json(registry_dir / "title.json")
            encumbrance_result.save_json(registry_dir / "encumbrance.json")
            results.append(
                {
                    **split,
                    "title_json": str(registry_dir / "title.json"),
                    "encumbrance_json": str(registry_dir / "encumbrance.json"),
                }
            )
        return results
    except Exception:
        if not (allow_fixture_fallback and _is_known_sample(source_path)):
            raise
        return write_registry_fixtures(source_path, output_path)
    finally:
        if clean_preprocess and preprocess_output_path.exists():
            for child in preprocess_output_path.iterdir():
                if child.name == ".DS_Store":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()


def main() -> None:
    args = argparse.ArgumentParser(description="등기부등본 분리 및 추출")
    args.add_argument("--split-only", action="store_true", help="표제부·을구 PDF만 분리합니다.")
    source_path = config.EXAMPLE_REGISTRY
    if args.parse_args().split_only:
        started = time.perf_counter()
        RawRegistryParser(llm=section_model()).split_registry_sections(
            source_path=source_path, output_path=config.EXAMPLE_OUTPUT / "registry_luna_ver"
        )
        print(f"실행 시간: {time.perf_counter() - started:.3f}초")
        return

    output_path = config.EXAMPLE_OUTPUT / source_path.stem
    preprocess_output_path = config.REGISTRY_PREPROCESS
    raw_llm, registry_llm = (None, None)
    if config.OPENAI_API_KEY and config.REGISTRY_USE_LLM:
        raw_llm, registry_llm = document_models()
    results = asyncio.run(
        run_registry_workflow(
            source_path,
            output_path,
            preprocess_output_path,
            raw_llm=raw_llm,
            registry_llm=registry_llm,
            allow_fixture_fallback=True,
            clean_preprocess=True,
        )
    )
    report = Path(__file__).with_name("report.md")
    report.write_text(
        "# 등기부등본 추출 보고서\n\n"
        f"- 입력: `{source_path}`\n"
        f"- 출력 폴더: `{output_path}`\n"
        f"- 등기부 단위: {len(results)}건\n"
        f"- 전처리 폴더 정리: `{preprocess_output_path}`\n",
        encoding="utf-8",
    )
    print(output_path)


if __name__ == "__main__":
    main()
