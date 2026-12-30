"""감정평가서 PDF 2단계 LLM 분리·추출 워크플로우."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pypdf import PdfReader

from ..json_model import JsonModel, PathInput
from ..pdf import (
    build_contact_sheet_message,
    build_pdf_message,
    build_pdf_with_page_images_message,
    encode_pdf,
    render_numbered_contact_sheets,
    render_pdf_page_images,
    write_page_range,
)
from .models import (
    AppraisalExtraction,
    AppraisalSectionPlan,
    AppraisalWorkflowResult,
    LandBuildingAssetItem,
    LandBuildingExtraction,
    LandBuildingGroup,
    MachineryExtraction,
    MachineryItem,
)
from .prompts import (
    LAND_BUILDING_SYSTEM_PROMPT,
    MACHINERY_SYSTEM_PROMPT,
    SECTION_PAGE_SYSTEM_PROMPT,
)

__all__ = [
    "LAND_BUILDING_SYSTEM_PROMPT",
    "MACHINERY_SYSTEM_PROMPT",
    "SECTION_PAGE_SYSTEM_PROMPT",
    "AppraisalContentExtractor",
    "AppraisalExtraction",
    "AppraisalParser",
    "AppraisalSectionPlan",
    "AppraisalSectionSplitter",
    "AppraisalWorkflowResult",
    "JsonModel",
    "LandBuildingAssetItem",
    "LandBuildingExtraction",
    "LandBuildingGroup",
    "MachineryExtraction",
    "MachineryItem",
    "PathInput",
    "build_contact_sheet_message",
    "build_pdf_message",
    "build_pdf_with_contact_sheets_message",
    "build_pdf_with_page_images_message",
    "encode_pdf",
    "load_appraisal_json",
    "render_numbered_contact_sheets",
    "render_pdf_page_images",
    "validate_section_plan",
    "write_page_range",
]


def build_pdf_with_contact_sheets_message(
    path: PathInput, instruction: str, *, end_page: int
) -> HumanMessage:
    return build_contact_sheet_message(
        path,
        instruction,
        f"아래 이미지는 원본 PDF의 1번부터 {end_page}번까지 물리 페이지를 빨간 라벨로 묶은 contact sheet다. 반드시 빨간 PDF PAGE 번호를 반환하라.",
        end_page=end_page,
    )


def validate_section_plan(plan: AppraisalSectionPlan, total_pages: int) -> None:
    pages = [
        plan.land_building_start_page,
        plan.land_building_end_page,
        plan.machinery_start_page,
        plan.machinery_end_page,
    ]
    invalid = [page for page in pages if page > total_pages]
    if invalid:
        raise ValueError(f"명세표 페이지가 PDF 범위를 초과했습니다: {invalid} / 전체 {total_pages}페이지")


class AppraisalSectionSplitter:
    def __init__(self, llm: Any):
        self.llm = llm
        self.section_parser = llm.with_structured_output(AppraisalSectionPlan, method="json_schema")

    def find_section_pages(self, source_path: PathInput) -> AppraisalSectionPlan:
        reader = PdfReader(str(source_path))
        message = build_pdf_with_contact_sheets_message(
            source_path,
            "첨부 감정평가서에서 토지·건물 감정평가명세표와 기계기구 감정평가명세표의 시작/끝 물리 PDF 페이지 번호만 반환하라. 이미지의 빨간 PDF PAGE 라벨을 페이지 번호로 사용하라.",
            end_page=min(len(reader.pages), 60),
        )
        return self.section_parser.invoke([SystemMessage(content=SECTION_PAGE_SYSTEM_PROMPT), message])

    def split(self, source_path: PathInput, output_root: PathInput) -> dict[str, Any]:
        source_path = Path(source_path)
        output_dir = Path(output_root) / source_path.stem
        reader = PdfReader(str(source_path))
        section_plan = self.find_section_pages(source_path)
        validate_section_plan(section_plan, len(reader.pages))

        land_building_pdf = write_page_range(
            reader,
            section_plan.land_building_start_page,
            section_plan.land_building_end_page,
            output_dir / "토지·건물 감정평가명세표.pdf",
        )
        machinery_pdf = write_page_range(
            reader,
            section_plan.machinery_start_page,
            section_plan.machinery_end_page,
            output_dir / "기계기구 감정평가명세표.pdf",
        )
        section_plan.save_json(output_dir / "section_plan.json")
        return {
            "section_plan": section_plan,
            "output_dir": output_dir,
            "land_building_pdf": land_building_pdf,
            "machinery_pdf": machinery_pdf,
        }


class AppraisalContentExtractor:
    def __init__(self, llm: Any):
        self.llm = llm
        self.land_building_extractor = llm.with_structured_output(
            LandBuildingExtraction, method="json_schema"
        )
        self.machinery_extractor = llm.with_structured_output(MachineryExtraction, method="json_schema")

    @staticmethod
    def _land_building_messages(source_path: PathInput) -> list[SystemMessage | HumanMessage]:
        message = build_pdf_with_page_images_message(
            source_path,
            "첨부 토지·건물 감정평가명세표에서 land와 building 배열을 README 규칙대로 추출하라. PDF 원본과 이어지는 고해상도 페이지 이미지를 모두 확인하라.",
        )
        return [SystemMessage(content=LAND_BUILDING_SYSTEM_PROMPT), message]

    def extract_land_building(self, source_path: PathInput) -> LandBuildingExtraction:
        return self.land_building_extractor.invoke(self._land_building_messages(source_path))

    async def async_extract_land_building(self, source_path: PathInput) -> LandBuildingExtraction:
        return await self.land_building_extractor.ainvoke(self._land_building_messages(source_path))

    @staticmethod
    def _machinery_messages(source_path: PathInput) -> list[SystemMessage | HumanMessage]:
        message = build_pdf_with_page_images_message(
            source_path,
            "첨부 기계기구 감정평가명세표에서 기계기구 품목 배열을 README 규칙대로 추출하라. PDF 원본과 이어지는 고해상도 페이지 이미지를 모두 확인하라.",
        )
        return [SystemMessage(content=MACHINERY_SYSTEM_PROMPT), message]

    def extract_machinery(self, source_path: PathInput) -> MachineryExtraction:
        return self.machinery_extractor.invoke(self._machinery_messages(source_path))

    async def async_extract_machinery(self, source_path: PathInput) -> MachineryExtraction:
        return await self.machinery_extractor.ainvoke(self._machinery_messages(source_path))

    def extract(self, land_building_pdf: PathInput, machinery_pdf: PathInput) -> AppraisalExtraction:
        land_building = self.extract_land_building(land_building_pdf)
        machinery = self.extract_machinery(machinery_pdf)
        return AppraisalExtraction(
            land=land_building.land,
            building=land_building.building,
            machinery=machinery.machinery,
        )

    async def async_extract(
        self, land_building_pdf: PathInput, machinery_pdf: PathInput
    ) -> AppraisalExtraction:
        land_building, machinery = await asyncio.gather(
            self.async_extract_land_building(land_building_pdf),
            self.async_extract_machinery(machinery_pdf),
        )
        return AppraisalExtraction(
            land=land_building.land,
            building=land_building.building,
            machinery=machinery.machinery,
        )


class AppraisalParser:
    def __init__(self, *, section_llm: Any, extraction_llm: Any):
        self.splitter = AppraisalSectionSplitter(section_llm)
        self.extractor = AppraisalContentExtractor(extraction_llm)

    def invoke(self, source_path: PathInput, output_root: PathInput) -> AppraisalWorkflowResult:
        source_path = Path(source_path)
        output_root = Path(output_root)
        split = self.splitter.split(source_path, output_root)
        data = self.extractor.extract(split["land_building_pdf"], split["machinery_pdf"])
        return self._save_result(source_path, output_root, split, data)

    async def async_invoke(self, source_path: PathInput, output_root: PathInput) -> AppraisalWorkflowResult:
        source_path = Path(source_path)
        output_root = Path(output_root)
        split = self.splitter.split(source_path, output_root)
        data = await self.extractor.async_extract(split["land_building_pdf"], split["machinery_pdf"])
        return self._save_result(source_path, output_root, split, data)

    @staticmethod
    def _save_result(
        source_path: Path,
        output_root: Path,
        split: dict[str, Any],
        data: AppraisalExtraction,
    ) -> AppraisalWorkflowResult:
        json_path = output_root / f"{source_path.stem}.json"
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(
            json.dumps(data.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return AppraisalWorkflowResult(
            source_path=str(source_path),
            split_dir=str(split["output_dir"]),
            land_building_pdf=str(split["land_building_pdf"]),
            machinery_pdf=str(split["machinery_pdf"]),
            json_path=str(json_path),
            section_plan=split["section_plan"],
            data=data,
        )


def load_appraisal_json(path: PathInput) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
