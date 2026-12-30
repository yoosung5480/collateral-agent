"""공장저당법목록 PDF 2단계 LLM 분리·추출 프레임워크."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pypdf import PdfReader

from ..json_model import JsonModel, PathInput
from ..pdf import (
    build_contact_sheet_message,
    build_pdf_message,
    encode_pdf,
    render_numbered_contact_sheets,
    write_page_range,
)
from .models import (
    MortgageAssetsReport,
    MortgageListExtractionSummary,
    MortgageListGroup,
    MortgageListSlice,
    MortgageListSplitPlan,
    MortgageMachineryItem,
    MortgageWorkflowResult,
)
from .prompts import (
    MORTGAGE_LIST_EXTRACT_SYSTEM_PROMPT,
    MORTGAGE_LIST_SPLIT_SYSTEM_PROMPT,
)

__all__ = [
    "MORTGAGE_LIST_EXTRACT_SYSTEM_PROMPT",
    "MORTGAGE_LIST_SPLIT_SYSTEM_PROMPT",
    "JsonModel",
    "MortgageAssetsReport",
    "MortgageListContentExtractor",
    "MortgageListExtractionSummary",
    "MortgageListGroup",
    "MortgageListSlice",
    "MortgageListSplitPlan",
    "MortgageListSplitter",
    "MortgageMachineryItem",
    "MortgageParser",
    "MortgageWorkflowResult",
    "PathInput",
    "build_assets_summary",
    "build_contact_sheet_message",
    "build_pdf_message",
    "build_split_plan_message",
    "close_split_gaps",
    "encode_pdf",
    "load_mortgage_assets_json",
    "normalize_mortgage_list_no",
    "render_numbered_contact_sheets",
    "run_mortgage_list_workflow",
    "safe_file_stem",
    "validate_split_plan",
    "write_page_range",
]

_NUMBER_TOKEN = re.compile(r"(\d{4})\s*-\s*(\d+)")
_SAFE_NAME = re.compile(r"[^0-9A-Za-z가-힣_.-]+")


def normalize_mortgage_list_no(value: str) -> str:
    match = _NUMBER_TOKEN.search(value)
    if not match:
        return value.strip()
    return f"공장 및 광업재단 저당법 제6조 목록 제{match.group(1)}-{match.group(2)}호"


def safe_file_stem(value: str) -> str:
    normalized = normalize_mortgage_list_no(value)
    token = _NUMBER_TOKEN.search(normalized)
    if token:
        return f"목록_{token.group(1)}-{token.group(2)}"
    return _SAFE_NAME.sub("_", normalized).strip("_")


def build_split_plan_message(path: PathInput, instruction: str) -> HumanMessage:
    return build_contact_sheet_message(
        path,
        instruction,
        "아래 이미지는 원본 PDF 전체 물리 페이지의 contact sheet다. 빨간 PDF PAGE 라벨을 start_page/end_page로 사용하라.",
    )


def close_split_gaps(plan: MortgageListSplitPlan, total_pages: int) -> MortgageListSplitPlan:
    closed_slices: list[MortgageListSlice] = []
    for index, item in enumerate(plan.slices):
        expected_end = plan.slices[index + 1].start_page - 1 if index + 1 < len(plan.slices) else total_pages
        end_page = max(item.end_page, expected_end)
        evidence = item.evidence
        if end_page != item.end_page:
            evidence = (
                evidence + " "
            ).strip() + f"다음 목록번호 시작 전까지 같은 묶음으로 보정: p{item.end_page}→p{end_page}."
        closed_slices.append(
            MortgageListSlice(
                mortgage_list_no=item.mortgage_list_no,
                start_page=item.start_page,
                end_page=end_page,
                evidence=evidence,
            )
        )
    return MortgageListSplitPlan(source_document=plan.source_document, slices=closed_slices)


def validate_split_plan(plan: MortgageListSplitPlan, total_pages: int) -> None:
    invalid = [item for item in plan.slices if item.end_page > total_pages]
    if invalid:
        labels = [f"{item.mortgage_list_no}: {item.start_page}-{item.end_page}" for item in invalid]
        raise ValueError(f"목록 묶음 페이지가 PDF 범위를 초과했습니다: {labels} / 전체 {total_pages}페이지")


class MortgageListSplitter:
    def __init__(self, llm: Any):
        self.llm = llm
        self.split_plan_parser = llm.with_structured_output(MortgageListSplitPlan, method="json_schema")

    def find_split_plan(self, source_path: PathInput) -> MortgageListSplitPlan:
        source_path = Path(source_path)
        message = build_split_plan_message(
            source_path,
            "첨부 공장저당법목록 PDF에서 목록번호별 묶음의 시작/끝 물리 PDF 페이지 번호와 목록번호만 반환하라.",
        )
        plan = self.split_plan_parser.invoke(
            [SystemMessage(content=MORTGAGE_LIST_SPLIT_SYSTEM_PROMPT), message]
        )
        plan.source_document = str(source_path)
        plan.slices = [
            MortgageListSlice(
                mortgage_list_no=normalize_mortgage_list_no(item.mortgage_list_no),
                start_page=item.start_page,
                end_page=item.end_page,
                evidence=item.evidence,
            )
            for item in plan.slices
        ]
        return MortgageListSplitPlan.model_validate(plan.model_dump())

    def split(self, source_path: PathInput, output_root: PathInput) -> dict[str, Any]:
        source_path = Path(source_path)
        output_dir = Path(output_root) / source_path.stem
        output_dir.mkdir(parents=True, exist_ok=True)
        for child in output_dir.iterdir():
            if child.is_file() and child.suffix.lower() in {".pdf", ".json"}:
                child.unlink()

        reader = PdfReader(str(source_path))
        plan = close_split_gaps(self.find_split_plan(source_path), len(reader.pages))
        validate_split_plan(plan, len(reader.pages))

        split_pdfs: list[Path] = []
        for index, item in enumerate(plan.slices, start=1):
            path = (
                output_dir
                / f"{index:02d}_{safe_file_stem(item.mortgage_list_no)}_p{item.start_page}-{item.end_page}.pdf"
            )
            split_pdfs.append(write_page_range(reader, item.start_page, item.end_page, path))

        split_plan_path = plan.save_json(output_dir / "split_plan.json")
        return {
            "output_dir": output_dir,
            "split_plan": plan,
            "split_plan_path": split_plan_path,
            "split_pdfs": split_pdfs,
        }


class MortgageListContentExtractor:
    def __init__(self, llm: Any):
        self.llm = llm
        self.extractor = llm.with_structured_output(MortgageListGroup, method="json_schema")

    @staticmethod
    def _messages(path: PathInput, expected_list_no: str) -> list[SystemMessage | HumanMessage]:
        message = build_pdf_message(
            path,
            f"첨부 단일 PDF 묶음에서 `{expected_list_no}`의 현재 유효 기계기구목록만 추출하라. PDF 원본을 detail=high로 확인하라.",
            detail="high",
        )
        return [SystemMessage(content=MORTGAGE_LIST_EXTRACT_SYSTEM_PROMPT), message]

    @staticmethod
    def _check_list_number(result: MortgageListGroup, expected_list_no: str) -> MortgageListGroup:
        result.mortgage_list_no = normalize_mortgage_list_no(result.mortgage_list_no or expected_list_no)
        if result.mortgage_list_no != expected_list_no:
            result.warnings.append(
                f"분할 계획 목록번호({expected_list_no})와 추출 목록번호({result.mortgage_list_no})가 다릅니다."
            )
        return result

    def extract_group(self, source_path: PathInput, expected_list_no: str) -> MortgageListGroup:
        result = self.extractor.invoke(self._messages(source_path, expected_list_no))
        return self._check_list_number(result, expected_list_no)

    async def async_extract_group(self, source_path: PathInput, expected_list_no: str) -> MortgageListGroup:
        result = await self.extractor.ainvoke(self._messages(source_path, expected_list_no))
        return self._check_list_number(result, expected_list_no)

    async def async_extract_all(
        self,
        split_pdfs: list[Path],
        split_plan: MortgageListSplitPlan,
    ) -> list[MortgageListGroup]:
        tasks = [
            self.async_extract_group(pdf_path, item.mortgage_list_no)
            for pdf_path, item in zip(split_pdfs, split_plan.slices, strict=True)
        ]
        return await asyncio.gather(*tasks)


def build_assets_summary(groups: list[MortgageListGroup]) -> dict[str, Any]:
    item_count_by_list = {group.mortgage_list_no: len(group.machinery_items) for group in groups}
    warning_count_by_list = {
        group.mortgage_list_no: len(group.warnings) for group in groups if group.warnings
    }
    return {
        "mortgage_list_count": len(groups),
        "machinery_item_count": sum(item_count_by_list.values()),
        "item_count_by_list": item_count_by_list,
        "warning_count_by_list": warning_count_by_list,
    }


class MortgageParser:
    def __init__(
        self, llm: Any | None = None, *, section_llm: Any | None = None, extraction_llm: Any | None = None
    ):
        section_llm = section_llm or llm
        extraction_llm = extraction_llm or llm
        if section_llm is None or extraction_llm is None:
            raise RuntimeError("MortgageParser에는 문서 분리 모델과 추출 모델이 모두 필요합니다.")
        self.splitter = MortgageListSplitter(section_llm)
        self.extractor = MortgageListContentExtractor(extraction_llm)
        self.last_result: MortgageWorkflowResult | None = None

    async def async_invoke(
        self, source_path: PathInput, output_root: PathInput, *, json_path: PathInput | None = None
    ) -> MortgageAssetsReport:
        source_path = Path(source_path)
        output_root = Path(output_root)
        split = self.splitter.split(source_path, output_root)
        groups = await self.extractor.async_extract_all(split["split_pdfs"], split["split_plan"])
        for group, pdf_path, slice_plan in zip(
            groups, split["split_pdfs"], split["split_plan"].slices, strict=True
        ):
            group.source_pdf = str(pdf_path)
            group.source_pages = [slice_plan.start_page, slice_plan.end_page]
            group.extraction_summary = MortgageListExtractionSummary(
                machinery_item_count=len(group.machinery_items),
                warning_count=len(group.warnings),
                source_pages=group.source_pages,
            )
        data = MortgageAssetsReport(
            source_document=str(source_path),
            mortgage_lists=groups,
            summary=build_assets_summary(groups),
            warnings=[warning for group in groups for warning in group.warnings],
        )

        final_json_path = Path(json_path) if json_path else output_root / f"{source_path.stem}.json"
        final_json_path.parent.mkdir(parents=True, exist_ok=True)
        final_json_path.write_text(
            json.dumps(data.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8"
        )

        compatibility_path = split["output_dir"] / "mortgage_assets.json"
        if compatibility_path != final_json_path:
            compatibility_path.write_text(
                json.dumps(data.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8"
            )

        self.last_result = MortgageWorkflowResult(
            source_path=str(source_path),
            split_dir=str(split["output_dir"]),
            split_plan_path=str(split["split_plan_path"]),
            json_path=str(final_json_path),
            split_pdfs=[str(path) for path in split["split_pdfs"]],
            data=data,
        )
        return data

    def invoke(
        self, source_path: PathInput, output_root: PathInput, *, json_path: PathInput | None = None
    ) -> MortgageAssetsReport:
        return asyncio.run(self.async_invoke(source_path, output_root, json_path=json_path))


async def run_mortgage_list_workflow(
    source_path: PathInput,
    output_root: PathInput,
    *,
    section_llm: Any,
    extraction_llm: Any,
    json_path: PathInput | None = None,
) -> MortgageWorkflowResult:
    parser = MortgageParser(section_llm=section_llm, extraction_llm=extraction_llm)
    await parser.async_invoke(source_path, output_root, json_path=json_path)
    if parser.last_result is None:
        raise RuntimeError("저당목록 워크플로우 결과가 생성되지 않았습니다.")
    return parser.last_result


def load_mortgage_assets_json(path: PathInput) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
