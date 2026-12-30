"""웹과 CLI에서 공통으로 사용하는 문서 분석 단계."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .appraisal import AppraisalParser
from .mortgage_list import MortgageParser
from .registry import RawRegistryParser, RegistryParser

if TYPE_CHECKING:
    from langchain_openai import ChatOpenAI

    from ..cost_tracking import CostTracker


def _stage(tracker: CostTracker | None, name: str):
    return tracker.stage(name) if tracker is not None else nullcontext()


async def run_registry_workflow(
    *,
    registry_pdf_path: Path,
    output_root: Path,
    gpt_mini: ChatOpenAI,
    gpt_sol: ChatOpenAI,
    cost_tracker: CostTracker | None = None,
) -> list[dict[str, Any]]:
    """등기부별로 먼저 분리한 뒤 표제부와 을구를 각자의 PDF에서 추출한다."""
    splitter = RawRegistryParser(llm=gpt_mini)
    parser = RegistryParser(llm=gpt_sol)
    with _stage(cost_tracker, "01_registry.split_sections"):
        splits = await splitter.async_split_registry_sections(registry_pdf_path, output_root)

    async def extract_one(split: dict[str, Any]) -> dict[str, Any]:
        registry_name = split["registry"]
        directory = output_root / registry_name
        with _stage(cost_tracker, f"01_registry.extract.{registry_name}"):
            title, encumbrance = await asyncio.gather(
                parser.async_extract_title(source_path=split["title_path"]),
                parser.async_extract_encumbrance(source_path=split["encumbrance_path"]),
            )
        return {
            **split,
            "title_json": str(title.save_json(directory / "title.json")),
            "encumbrance_json": str(encumbrance.save_json(directory / "encumbrance.json")),
        }

    return list(await asyncio.gather(*(extract_one(split) for split in splits)))


async def run_appraisal_workflow(
    *,
    appraisal_pdf_path: Path,
    output_root: Path,
    gpt_mini: ChatOpenAI,
    gpt_sol: ChatOpenAI,
    cost_tracker: CostTracker | None = None,
) -> Path:
    parser = AppraisalParser(section_llm=gpt_mini, extraction_llm=gpt_sol)
    with _stage(cost_tracker, "01_appraisal.workflow"):
        result = await parser.async_invoke(appraisal_pdf_path, output_root)
    return Path(result.json_path)


async def run_mortgage_workflow(
    *,
    mortgage_pdf_path: Path,
    output_root: Path,
    json_path: Path,
    gpt_mini: ChatOpenAI,
    gpt_sol: ChatOpenAI,
    cost_tracker: CostTracker | None = None,
) -> Path:
    parser = MortgageParser(section_llm=gpt_mini, extraction_llm=gpt_sol)
    with _stage(cost_tracker, "01_mortgage_list.workflow"):
        await parser.async_invoke(mortgage_pdf_path, output_root, json_path=json_path)
    return json_path


async def parse_documents(
    *,
    uploaded: dict[str, Path],
    output_root: Path,
    gpt_mini: ChatOpenAI,
    gpt_sol: ChatOpenAI,
    appraisal_llm: ChatOpenAI,
    cost_tracker: CostTracker | None = None,
) -> tuple[list[dict[str, Any]], Path, Path]:
    """세 PDF를 병렬 분석해 등기부별 결과와 감정평가서·저당목록 JSON 경로를 반환한다."""
    mortgage = uploaded["mortgage_list"]
    mortgage_root = output_root / "mortgage_list"
    registry, appraisal_json, mortgage_json = await asyncio.gather(
        run_registry_workflow(
            registry_pdf_path=uploaded["registry"],
            output_root=output_root / "registry",
            gpt_mini=gpt_mini,
            gpt_sol=gpt_sol,
            cost_tracker=cost_tracker,
        ),
        run_appraisal_workflow(
            appraisal_pdf_path=uploaded["appraisal"],
            output_root=output_root / "appraisal",
            gpt_mini=gpt_mini,
            gpt_sol=appraisal_llm,
            cost_tracker=cost_tracker,
        ),
        run_mortgage_workflow(
            mortgage_pdf_path=mortgage,
            output_root=mortgage_root,
            json_path=mortgage_root / f"{mortgage.stem}.json",
            gpt_mini=gpt_mini,
            gpt_sol=gpt_sol,
            cost_tracker=cost_tracker,
        ),
    )
    return registry, appraisal_json, mortgage_json
