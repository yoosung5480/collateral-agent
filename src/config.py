"""실행 설정. 프로세스 시작 시 셸 환경변수, src/.env, 기본값 순서로 읽는다."""

import os
from datetime import timedelta, timezone
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

SRC_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_ROOT.parent
ENV_PATH = SRC_ROOT / ".env"
_env = dotenv_values(ENV_PATH)


def _setting(key: str, default: str = "") -> str:
    value = os.getenv(key, _env.get(key))
    return (value or "").strip() or default


# 문서 분리·채팅, 상세 추출, 엑셀 서식 모델
DEFAULT_MODEL = "gpt-5.6-luna"
MINI_MODEL_NAME = _setting("MINI_MODEL_NAME", DEFAULT_MODEL)
SOL_MODEL_NAME = _setting("SOL_MODEL_NAME", DEFAULT_MODEL)
FORMAT_MODEL_NAME = _setting("FORMAT_MODEL_NAME", DEFAULT_MODEL)
PDF_VALIDATION_MODEL_NAME = _setting("PDF_VALIDATION_MODEL_NAME", MINI_MODEL_NAME)

OPENAI_API_KEY = _setting("OPENAI_API_KEY")
TEMPERATURE = 0
REASONING_EFFORT = "none"
WEB_MAX_RETRIES = int(_setting("OPENAI_MAX_RETRIES", "3"))
BATCH_MAX_RETRIES = int(_setting("OPENAI_MAX_RETRIES", "6"))
REQUEST_TIMEOUT = float(_setting("OPENAI_REQUEST_TIMEOUT_SECONDS", "300"))
MATCHING_WORKERS = 6

# PDF 렌더링과 엑셀 출력
PDF_PAGE_ZOOM = 2.5
CONTACT_SHEET_ZOOM = 0.9
CONTACT_SHEET_PAGES = 4
WORKBOOK_ZOOM = 61
CHECK_ROWS = range(1, 61)
CHECK_COLUMNS = range(1, 16)
IGNORED_COLUMNS = {10, 11, 14, 15}  # 배분액, 배분잔액

# CLI 기본 경로
DATA_DIR = SRC_ROOT / "datas"
OUTPUT_ROOT = SRC_ROOT
REGISTRY_PDF = DATA_DIR / "건물_동구 초량동 1149-3 제4호.pdf"
APPRAISAL_PDF = DATA_DIR / "1. 감정평가서_문화충전소_동구 초량동 1149-3.pdf"
MORTGAGE_LIST_PDF = DATA_DIR / "부산 동구 초량동 1149-3(목록포함).pdf"
WORKBOOK_NAME = "담보물배분표.xlsx"

# 웹 서비스
WEB_ROOT = PROJECT_ROOT / "web_service"
STATIC_ROOT = WEB_ROOT / "static"
RUNTIME_ROOT = WEB_ROOT / "runtime" / "jobs"
DATABASE_PATH = Path(_setting("LOCAL_DATABASE_PATH", str(WEB_ROOT / "runtime" / "app.db")))
HOST = "127.0.0.1"
PORT = 8000
DISPLAY_TIMEZONE = timezone(timedelta(hours=9))
MAX_CHAT_LENGTH = 4000

# 리포트, 검색 및 비용 집계
RAG_THREAD_ID = "collateral-report-session"
RAG_INDEX_FILENAME = "rag_index.json"
RAG_REPORT_FILENAME = "initial_report.md"
RAG_USAGE_FILENAME = "rag_usage_summary.json"
RAG_TOP_K = 8
EMBEDDING_MODEL_NAME = "text-embedding-3-small"
EMBEDDING_USD_PER_1M_TOKENS = 0.02
PRICING_PATH = SRC_ROOT / "cost_tracking" / "pricing.json"
USD_KRW_RATE = _setting("USD_KRW_RATE")

# 문서별 단독 실행 예제
EXAMPLE_OUTPUT = OUTPUT_ROOT / "output"
EXAMPLE_REGISTRY = DATA_DIR / "부동산등기부등본.pdf"
EXAMPLE_APPRAISAL = DATA_DIR / "감정평가서 휴먼중공업.pdf"
EXAMPLE_MORTGAGE = DATA_DIR / "공장저당법목록.pdf"
REGISTRY_PREPROCESS = OUTPUT_ROOT / "preprocess" / "registry_split"
REGISTRY_USE_LLM = _setting("FORCE_LLM") == "1" and _setting("USE_FIXTURE_ONLY") != "1"

# 별도 결과 평가기는 자체 인증 정보와 고정된 평가 모델을 사용한다.
EVALUATION_MODEL_NAME = "gpt-5.4"
EVALUATION_ROOT = PROJECT_ROOT / "validator"
EVALUATION_WEIGHTS = {
    "collateral_structure": 0.15,
    "lien_relations": 0.2,
    "financial_values": 0.2,
    "property_details": 0.15,
    "machine_details": 0.15,
    "list_memberships": 0.15,
}
GT_BLANK_MEMBERSHIP = "not_included"
EVALUATION_CACHE_PATH = ".omx/llm_judgement_cache.json"


def load_evaluation_env() -> None:
    load_dotenv(EVALUATION_ROOT / ".env")
