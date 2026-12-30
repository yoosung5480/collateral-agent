"""Decode the three PDF uploads and assign portable filenames."""

import base64
import re
import unicodedata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from src import config
from src.pdf_validator import validate_pdf_header


class UploadedPdf(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    filename: str = Field(min_length=1)
    content_base64: str = Field(min_length=1, alias="contentBase64")


class CreateJobRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    registry: UploadedPdf
    appraisal: UploadedPdf
    mortgage_list: UploadedPdf = Field(alias="mortgageList")


WINDOWS_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}


def windows_safe_text(value: str, *, default: str = "file") -> str:
    normalized = unicodedata.normalize("NFC", str(value or default))
    without_controls = re.sub(r"[\x00-\x1f]", "_", normalized)
    safe = re.sub(r'[<>:"/\\|?*]+', "_", without_controls).strip(" ._")
    safe = re.sub(r"_+", "_", safe) or default
    if safe.upper() in WINDOWS_RESERVED_NAMES:
        safe = f"_{safe}"
    return safe[:180]


def sanitize_filename(filename: str, default: str) -> str:
    normalized = unicodedata.normalize("NFC", str(filename or default))
    name = windows_safe_text(normalized, default=default)
    stem = windows_safe_text(Path(name).stem or Path(default).stem, default=Path(default).stem)
    suffix = Path(name).suffix.lower() or Path(default).suffix.lower() or ".pdf"
    suffix = "." + re.sub(r"[^0-9a-z]+", "", suffix.lstrip("."))[:12] if suffix else ".pdf"
    return stem + suffix


def decode_pdf(payload: UploadedPdf) -> bytes:
    raw = base64.b64decode(payload.content_base64, validate=True)
    validate_pdf_header(raw, payload.filename)
    return raw


def paths_for_job(runtime_root: Path, job_id: str) -> dict[str, str]:
    root = runtime_root / job_id
    return {
        "jobRoot": str(root),
        "uploadDir": str(root / "uploads"),
        "intermediateDir": str(root / "framework_output"),
        "pipelineArtifactsDir": str(root / "pipeline_artifacts"),
        "ragDir": str(root / "rag"),
        "finalOutputPath": str(root / "final" / config.WORKBOOK_NAME),
    }


def save_uploads(upload_dir: Path, request: CreateJobRequest) -> dict[str, Path]:
    upload_dir.mkdir(parents=True, exist_ok=True)
    mapping = {
        "registry": (request.registry, "등기부등본.pdf"),
        "appraisal": (request.appraisal, "감정평가서.pdf"),
        "mortgage_list": (request.mortgage_list, "저당목록.pdf"),
    }
    saved: dict[str, Path] = {}
    for key, (payload, default_name) in mapping.items():
        destination = upload_dir / sanitize_filename(payload.filename, default_name)
        # 이름을 정리한 후 경로가 같아져도 앞서 저장한 다른 문서를 덮어쓰지 않는다.
        if destination.exists():
            destination = upload_dir / key / destination.name
            destination.parent.mkdir(exist_ok=True)
        destination.write_bytes(decode_pdf(payload))
        saved[key] = destination
    return saved
