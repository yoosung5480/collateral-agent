"""부동산·기계기구 대조 및 서식 계획에 쓰는 LLM 구조화 응답."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class RealEstateAssignment(BaseModel):
    appraisal_group_id: str
    target_group_id: str | None = None
    related_property_ids: list[str] = Field(default_factory=list)
    decision: Literal["matched", "unmatched", "unresolved"]
    evidence: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)


class RealEstateMatchDecision(BaseModel):
    status: Literal["ok", "review_required"]
    assignments: list[RealEstateAssignment] = Field(default_factory=list)
    unassigned_appraisal_group_ids: list[str] = Field(default_factory=list)
    review_required: list[dict[str, Any]] = Field(default_factory=list)


class RealEstateAssignmentVerification(BaseModel):
    appraisal_group_id: str
    target_group_id: str | None = None
    verdict: Literal["approved", "rejected", "unresolved"]
    reason: str


class RealEstateMatchVerification(BaseModel):
    status: Literal["ok", "review_required"]
    assignments: list[RealEstateAssignmentVerification] = Field(default_factory=list)
    review_required: list[dict[str, Any]] = Field(default_factory=list)


class MachineryItemMatch(BaseModel):
    appraisal_item_id: str
    matched_list_item_ids: list[str] = Field(default_factory=list)
    decision: Literal["matched", "unmatched", "unresolved"]
    covered_quantity: float | int | None = None
    evidence: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)


class MortgageListMatchDecision(BaseModel):
    mortgage_list_no: str
    source_completeness: Literal["complete", "partial", "unknown"]
    matches: list[MachineryItemMatch] = Field(default_factory=list)
    unconsumed_list_item_ids: list[str] = Field(default_factory=list)
    review_required: list[dict[str, Any]] = Field(default_factory=list)


class MortgageListMatchVerification(BaseModel):
    mortgage_list_no: str
    status: Literal["ok", "review_required"]
    item_verdicts: list[RealEstateAssignmentVerification] = Field(default_factory=list)
    review_required: list[dict[str, Any]] = Field(default_factory=list)


class ExcelFormatPlan(BaseModel):
    """LLM-produced Excel formatting plan.

    The plan is intentionally limited to labels and presentation controls.  It
    never carries business values, calculated amounts, dates, or O/X memberships.
    """

    status: Literal["ok", "review_required"]
    sheet_name: str = Field(default="Sheet1")
    date_number_format: str = Field(description="설정일자 표시 형식. 예: mm-dd-yy")
    amount_number_format: str = Field(description="원화 금액 표시 형식. 예: #,##0")
    header_text_replacements: dict[str, str] = Field(default_factory=dict)
    column_widths: dict[str, float] = Field(default_factory=dict)
    row_heights: dict[str, float] = Field(default_factory=dict)
    alignment_by_column: dict[str, dict[str, str]] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)
