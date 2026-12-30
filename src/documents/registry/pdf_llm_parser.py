"""통합 등기부 PDF의 경계를 찾고 등기부별 표제부와 을구 PDF를 저장한다."""

import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from pypdf import PdfReader, PdfWriter

from ..json_model import JsonModel
from ..pdf import encode_pdf
from ..pdf import write_page_range as _write_page_range
from .models import RegistrySectionPlan, RegistrySplitPlan
from .prompts import REGISTRY_BOUNDARY_SYSTEM_PROMPT, SECTION_PAGE_SYSTEM_PROMPT

__all__ = [
    "REGISTRY_BOUNDARY_SYSTEM_PROMPT",
    "SECTION_PAGE_SYSTEM_PROMPT",
    "JsonModel",
    "RawRegistryParser",
    "RegistrySectionPlan",
    "RegistrySplitPlan",
    "build_page_ranges",
    "build_pdf_message",
    "encode_pdf",
    "validate_section_plan",
    "write_page_range",
    "write_selected_pages",
]


def build_pdf_message(path: str | Path, instruction: str) -> HumanMessage:
    path = Path(path)
    return HumanMessage(
        content=[
            {
                "type": "text",
                "text": instruction,
            },
            {
                "type": "file",
                "base64": encode_pdf(path),
                "filename": path.name,
                "mime_type": "application/pdf",
            },
        ]
    )


def build_page_ranges(
    split_plan: RegistrySplitPlan,
    total_pages: int,
) -> list[tuple[int, int]]:
    starts = split_plan.start_pages
    if starts[-1] > total_pages:
        raise ValueError("시작 페이지가 PDF 전체 페이지 수를 초과합니다.")

    return [
        (
            start,
            starts[index + 1] - 1 if index + 1 < len(starts) else total_pages,
        )
        for index, start in enumerate(starts)
    ]


def write_page_range(
    reader: PdfReader,
    start_page: int,
    end_page: int,
    output_path: str | Path,
) -> str:
    return str(_write_page_range(reader, start_page, end_page, output_path))


def write_selected_pages(
    reader: PdfReader,
    pages: list[int],
    output_path: str | Path,
) -> str:
    writer = PdfWriter()
    for page in pages:
        writer.add_page(reader.pages[page - 1])

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as file:
        writer.write(file)
    return str(output_path)


def validate_section_plan(
    plan: RegistrySectionPlan,
    total_pages: int,
) -> None:
    for section_name, pages in (
        ("표제부", plan.title_pages),
        ("을구", plan.encumbrance_pages),
    ):
        invalid_pages = [page for page in pages if page > total_pages]
        if invalid_pages:
            raise ValueError(
                f"{section_name} 페이지가 PDF 범위를 초과했습니다: {invalid_pages} (전체 {total_pages}페이지)"
            )


@dataclass(frozen=True)
class _RegistryPdf:
    """한 부동산에 대응하는 임시 PDF와 원본 PDF에서의 위치."""

    path: Path
    start: int
    end: int

    @classmethod
    def split(cls, source: PdfReader, temp_dir: Path, index: int, start: int, end: int):
        path = temp_dir / f"registry_{index:02d}_p{start}-{end}.pdf"
        write_page_range(source, start, end, path)
        return cls(path, start, end)

    def save_sections(self, plan: RegistrySectionPlan, output: Path) -> dict:
        reader = PdfReader(str(self.path))
        validate_section_plan(plan, len(reader.pages))
        directory = output / self.path.stem
        return {
            "registry": self.path.stem,
            "original_pages": [self.start, self.end],
            "title_pages_in_registry": plan.title_pages,
            "encumbrance_pages_in_registry": plan.encumbrance_pages,
            "title_path": write_selected_pages(reader, plan.title_pages, directory / "title.pdf"),
            "encumbrance_path": write_selected_pages(
                reader, plan.encumbrance_pages, directory / "encumbrance.pdf"
            ),
        }


class RawRegistryParser:
    def __init__(self, llm):
        self.llm = llm
        self.registry_page_parser = llm.with_structured_output(
            RegistrySplitPlan,
            method="json_schema",
        )

        self.section_page_parser = llm.with_structured_output(
            RegistrySectionPlan,
            method="json_schema",
        )

    def find_registry_start_pages(self, path: str | Path) -> RegistrySplitPlan:
        message = build_pdf_message(
            path,
            "이 통합 PDF에서 각 독립 등기사항전부증명서의 시작 페이지 번호만 반환하라.",
        )
        return self.registry_page_parser.invoke(
            [SystemMessage(content=REGISTRY_BOUNDARY_SYSTEM_PROMPT), message]
        )

    async def async_find_registry_start_pages(self, path: str | Path) -> RegistrySplitPlan:
        message = build_pdf_message(
            path,
            "이 통합 PDF에서 각 독립 등기사항전부증명서의 시작 페이지 번호만 반환하라.",
        )
        return await self.registry_page_parser.ainvoke(
            [SystemMessage(content=REGISTRY_BOUNDARY_SYSTEM_PROMPT), message]
        )

    def find_section_pages(self, path: str | Path) -> RegistrySectionPlan:
        message = build_pdf_message(
            path,
            "이 단일 등기부등본에서 표제부 페이지 번호와 을구 페이지 번호만 반환하라.",
        )
        return self.section_page_parser.invoke([SystemMessage(content=SECTION_PAGE_SYSTEM_PROMPT), message])

    async def async_find_section_pages(self, path: str | Path) -> RegistrySectionPlan:
        message = build_pdf_message(
            path,
            "이 단일 등기부등본에서 표제부 페이지 번호와 을구 페이지 번호만 반환하라.",
        )
        return await self.section_page_parser.ainvoke(
            [SystemMessage(content=SECTION_PAGE_SYSTEM_PROMPT), message]
        )

    def split_registry_sections(
        self,
        source_path: str | Path,
        output_path: str | Path,
    ) -> list[dict]:
        """통합 등기부 PDF를 부동산별 표제부/을구 PDF로 분리한다."""

        source = PdfReader(str(source_path))
        plan = self.find_registry_start_pages(Path(source_path))
        ranges = build_page_ranges(plan, len(source.pages))
        results = []
        with tempfile.TemporaryDirectory(prefix="registry_split_") as temp_dir:
            for index, (start, end) in enumerate(ranges, start=1):
                registry = _RegistryPdf.split(source, Path(temp_dir), index, start, end)
                sections = self.find_section_pages(registry.path)
                results.append(registry.save_sections(sections, Path(output_path)))
        return results

    async def async_split_registry_sections(
        self,
        source_path: str | Path,
        output_path: str | Path,
    ) -> list[dict]:
        """전체 등기부 경계를 먼저 찾고 각 등기부의 페이지 판정만 병렬로 진행한다."""
        source = PdfReader(str(source_path))
        plan = await self.async_find_registry_start_pages(Path(source_path))
        ranges = build_page_ranges(plan, len(source.pages))
        with tempfile.TemporaryDirectory(prefix="registry_split_") as temp_dir:
            registries = [
                _RegistryPdf.split(source, Path(temp_dir), index, start, end)
                for index, (start, end) in enumerate(ranges, start=1)
            ]
            plans = await asyncio.gather(
                *(self.async_find_section_pages(registry.path) for registry in registries)
            )
            return [
                registry.save_sections(sections, Path(output_path))
                for registry, sections in zip(registries, plans, strict=True)
            ]
