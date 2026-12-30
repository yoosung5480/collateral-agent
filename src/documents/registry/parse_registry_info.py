"""단일 등기부의 표제부와 을구를 추출한다."""

import asyncio
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from ..json_model import JsonModel, PathInput
from ..pdf import build_pdf_message
from .models import EulSection, Mortgage, TitleSection
from .prompts import ENCUMBRANCE_SYSTEM_PROMPT, TITLE_SYSTEM_PROMPT

__all__ = [
    "ENCUMBRANCE_SYSTEM_PROMPT",
    "TITLE_SYSTEM_PROMPT",
    "EulSection",
    "JsonModel",
    "Mortgage",
    "PathInput",
    "RegistryParser",
    "TitleSection",
    "build_pdf_message",
]


def _title_messages(path: PathInput) -> list[SystemMessage | HumanMessage]:
    return [
        SystemMessage(content=TITLE_SYSTEM_PROMPT),
        build_pdf_message(path, "첨부한 등기부등본 전체를 확인하고 표제부의 현재 유효 정보만 추출하라."),
    ]


def _encumbrance_messages(path: PathInput) -> list[SystemMessage | HumanMessage]:
    return [
        SystemMessage(content=ENCUMBRANCE_SYSTEM_PROMPT),
        build_pdf_message(path, "첨부한 등기부등본 전체를 확인하고 을구의 현재 유효한 근저당권만 추출하라."),
    ]


class RegistryParser:
    def __init__(self, llm: ChatOpenAI):
        self.llm = llm
        self.title_extractor = llm.with_structured_output(
            TitleSection,
            method="json_schema",
        )
        self.encumbrance_extractor = llm.with_structured_output(
            EulSection,
            method="json_schema",
        )

    def extract_title(self, source_path: PathInput) -> TitleSection:
        result = self.title_extractor.invoke(_title_messages(source_path))
        result.registry_id = str(Path(source_path))
        return result

    def extract_encumbrance(self, source_path: PathInput) -> EulSection:
        result = self.encumbrance_extractor.invoke(_encumbrance_messages(source_path))
        result.registry_id = str(Path(source_path))
        return result

    async def async_extract_title(self, source_path: PathInput) -> TitleSection:
        result = await self.title_extractor.ainvoke(_title_messages(source_path))
        result.registry_id = str(Path(source_path))
        return result

    async def async_extract_encumbrance(self, source_path: PathInput) -> EulSection:
        result = await self.encumbrance_extractor.ainvoke(_encumbrance_messages(source_path))
        result.registry_id = str(Path(source_path))
        return result

    async def async_parse_registry(
        self,
        source_path: PathInput,
    ) -> tuple[TitleSection, EulSection]:
        title_result, eul_result = await asyncio.gather(
            self.async_extract_title(source_path),
            self.async_extract_encumbrance(source_path),
        )

        return title_result, eul_result
