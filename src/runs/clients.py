"""모델 설정과 비용 추적. 웹과 배치의 추론 옵션 및 기본 재시도 횟수를 유지한다."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from src import config
from src.cost_tracking import CostTracker


def new_tracker(run_id: str, artifacts_dir: Path, ledger_dir: Path) -> CostTracker:
    session_id = f"{run_id}_{datetime.now():%Y%m%d_%H%M%S}"
    return CostTracker(
        run_id=session_id,
        artifact_dir=artifacts_dir / "99_cost_tracking" / session_id,
        ledger_dir=ledger_dir,
        pricing_path=config.PRICING_PATH,
    )


def connection_options(*, batch: bool = False) -> dict[str, Any]:
    if not config.OPENAI_API_KEY:
        raise RuntimeError("서비스 설정에 API 키가 없습니다.")
    return {
        "api_key": config.OPENAI_API_KEY,
        "max_retries": config.BATCH_MAX_RETRIES if batch else config.WEB_MAX_RETRIES,
        "timeout": config.REQUEST_TIMEOUT,
    }


@dataclass(frozen=True)
class ProcessingModels:
    sections: ChatOpenAI
    extraction: ChatOpenAI
    appraisal: ChatOpenAI
    matching: ChatOpenAI
    formatting: ChatOpenAI


def section_model(tracker: CostTracker | None = None) -> ChatOpenAI:
    return ChatOpenAI(
        model=config.MINI_MODEL_NAME,
        temperature=config.TEMPERATURE,
        reasoning_effort=config.REASONING_EFFORT,
        callbacks=[tracker] if tracker else None,
        **connection_options(),
    )


def web_models(tracker: CostTracker) -> ProcessingModels:
    options = dict(connection_options(), temperature=config.TEMPERATURE, callbacks=[tracker])
    mini = section_model(tracker)
    return ProcessingModels(
        sections=mini,
        extraction=ChatOpenAI(model=config.SOL_MODEL_NAME, **options),
        appraisal=mini,
        matching=mini,
        formatting=ChatOpenAI(
            model=config.FORMAT_MODEL_NAME, reasoning_effort=config.REASONING_EFFORT, **options
        ),
    )


def batch_models(tracker: CostTracker) -> tuple[ChatOpenAI, ProcessingModels]:
    options = dict(connection_options(batch=True), temperature=config.TEMPERATURE, callbacks=[tracker])
    extraction = ChatOpenAI(model=config.SOL_MODEL_NAME, **options)
    return ChatOpenAI(model=config.PDF_VALIDATION_MODEL_NAME, **options), ProcessingModels(
        sections=ChatOpenAI(model=config.MINI_MODEL_NAME, **options),
        extraction=extraction,
        appraisal=extraction,
        matching=ChatOpenAI(model=config.SOL_MODEL_NAME, reasoning_effort=config.REASONING_EFFORT, **options),
        formatting=ChatOpenAI(model=config.FORMAT_MODEL_NAME, **options),
    )


def chat_model(tracker: CostTracker) -> ChatOpenAI:
    return ChatOpenAI(
        model=config.MINI_MODEL_NAME,
        temperature=config.TEMPERATURE,
        callbacks=[tracker],
        **connection_options(),
    )


def embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(model=config.EMBEDDING_MODEL_NAME, **connection_options())


def document_models(*, use_responses_api: bool = False) -> tuple[ChatOpenAI, ChatOpenAI]:
    """문서 단독 실행에 사용할 분리 모델과 추출 모델을 만든다."""
    options = dict(connection_options(), temperature=config.TEMPERATURE)
    if use_responses_api:
        options["use_responses_api"] = True
    return ChatOpenAI(model=config.MINI_MODEL_NAME, **options), ChatOpenAI(
        model=config.SOL_MODEL_NAME, **options
    )
