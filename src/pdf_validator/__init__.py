"""웹 업로드용 PDF 헤더 확인과 문서별 LLM 검증."""

from .validator import (
    PdfValidationResult,
    is_appraisal,
    is_mortgage_list,
    is_registry,
    validate_required_inputs,
    write_validation_report,
)
from .workflow import validate_inputs_async

__all__ = [
    "PdfValidationResult",
    "is_appraisal",
    "is_mortgage_list",
    "is_registry",
    "validate_inputs_async",
    "validate_pdf_header",
    "validate_required_inputs",
    "write_validation_report",
]


def validate_pdf_header(content: bytes, filename: str) -> None:
    """업로드된 바이트의 PDF 시작 표식만 검사한다."""
    if not content.startswith(b"%PDF"):
        raise ValueError(f"{filename} 파일은 PDF 형식이 아닙니다.")
