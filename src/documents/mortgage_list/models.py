from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from ..json_model import JsonModel


class MortgageListSlice(BaseModel):
    mortgage_list_no: str = Field(description="공장 및 광업재단 저당법 제6조 목록 제YYYY-N호 형식의 목록번호")
    start_page: int = Field(description="묶음 시작 물리 PDF 페이지 번호(1-based)")
    end_page: int = Field(description="묶음 끝 물리 PDF 페이지 번호(1-based, 포함)")
    evidence: str = Field(default="", description="경계를 판정한 핵심 근거")

    @field_validator("start_page", "end_page")
    @classmethod
    def positive_page(cls, page: int) -> int:
        if page < 1:
            raise ValueError("PDF 페이지 번호는 1 이상이어야 합니다.")
        return page

    @model_validator(mode="after")
    def validate_range(self):
        if self.start_page > self.end_page:
            raise ValueError("목록 묶음 시작 페이지가 끝 페이지보다 큽니다.")
        return self


class MortgageListSplitPlan(JsonModel):
    source_document: str = Field(default="", description="원본 PDF 경로")
    slices: list[MortgageListSlice] = Field(
        min_length=1,
        description="목록번호별 PDF 분할 계획. 원본 등장 순서대로 반환한다.",
    )

    @model_validator(mode="after")
    def validate_slices(self):
        numbers = [item.mortgage_list_no for item in self.slices]
        if len(numbers) != len(set(numbers)):
            raise ValueError("목록번호가 중복되었습니다.")
        starts = [item.start_page for item in self.slices]
        if starts != sorted(starts):
            raise ValueError("목록 묶음은 원본 등장 순서대로 오름차순이어야 합니다.")
        return self


class MortgageMachineryItem(BaseModel):
    list_serial_no: str | None = Field(default=None, description="저당목록 문서의 일련번호")
    appraisal_serial_no: str | None = Field(
        default=None, description="명확한 연결 단서가 있을 때만 기록하는 감정평가서 일련번호"
    )
    name: str | None = Field(default=None, description="기계기구 명칭")
    specification: str | None = Field(default=None, description="규격, 형식, 용량 등")
    manufacturer: str | None = Field(default=None, description="제작자")
    manufactured_date: str | None = Field(default=None, description="제작 또는 취득 일자")
    quantity: float | int | None = Field(default=None, description="수량 숫자")
    unit: str | None = Field(default=None, description="수량 단위")
    remarks: str | None = Field(default=None, description="비고")
    source_text: str | None = Field(default=None, description="근거 원문 핵심 행")


class MortgageListExtractionSummary(BaseModel):
    machinery_item_count: int = Field(default=0, description="추출된 기계기구 품목 수")
    warning_count: int = Field(default=0, description="warning 수")
    source_pages: list[int] = Field(
        default_factory=list, description="원본 PDF 기준 [시작, 끝] 물리 페이지 번호"
    )


class MortgageListGroup(JsonModel):
    mortgage_list_no: str = Field(description="공장 및 광업재단 저당법 제6조 목록번호")
    machinery_items: list[MortgageMachineryItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_pdf: str | None = Field(default=None, description="이 목록번호 추출에 사용한 분할 PDF 경로")
    source_pages: list[int] = Field(
        default_factory=list, description="원본 PDF 기준 [시작, 끝] 물리 페이지 번호"
    )
    extraction_summary: MortgageListExtractionSummary = Field(
        default_factory=MortgageListExtractionSummary, description="중간산출물 검토용 간단 보고"
    )


class MortgageAssetsReport(JsonModel):
    schema_version: int = 1
    source_document: str
    mortgage_lists: list[MortgageListGroup] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict, description="목록 전체 추출 결과 간단 보고")
    warnings: list[str] = Field(default_factory=list, description="목록 전체 수준 검토 필요 사항")


class MortgageWorkflowResult(BaseModel):
    source_path: str
    split_dir: str
    split_plan_path: str
    json_path: str
    split_pdfs: list[str]
    data: MortgageAssetsReport
