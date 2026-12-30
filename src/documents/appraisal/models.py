from __future__ import annotations

from pydantic import BaseModel, Field, field_validator, model_validator

from ..json_model import JsonModel


class AppraisalSectionPlan(JsonModel):
    land_building_start_page: int = Field(
        description="상단 제목이 정확히 토지·건물 감정평가명세표인 첫 물리 PDF 페이지 번호(1-based). 인쇄된 Page 번호가 아니라 빨간 PDF PAGE 라벨 기준"
    )
    land_building_end_page: int = Field(
        description="토지·건물 감정평가명세표 끝 PDF 페이지 번호(1-based, 포함)"
    )
    machinery_start_page: int = Field(
        description="상단 제목이 정확히 기계기구 감정평가명세표인 첫 물리 PDF 페이지 번호(1-based). 인쇄된 Page 번호가 아니라 빨간 PDF PAGE 라벨 기준"
    )
    machinery_end_page: int = Field(description="기계기구 감정평가명세표 끝 PDF 페이지 번호(1-based, 포함)")

    @field_validator(
        "land_building_start_page", "land_building_end_page", "machinery_start_page", "machinery_end_page"
    )
    @classmethod
    def positive_page(cls, page: int) -> int:
        if page < 1:
            raise ValueError("PDF 페이지 번호는 1 이상이어야 합니다.")
        return page

    @model_validator(mode="after")
    def validate_ranges(self):
        if self.land_building_start_page > self.land_building_end_page:
            raise ValueError("토지·건물 명세표 시작 페이지가 끝 페이지보다 큽니다.")
        if self.machinery_start_page > self.machinery_end_page:
            raise ValueError("기계기구 명세표 시작 페이지가 끝 페이지보다 큽니다.")
        return self


class LandBuildingAssetItem(BaseModel):
    location: str | None = Field(description="소재지")
    lot_number: str | None = Field(description="지번 또는 건물 지상 표기")
    land_category_or_use: str | None = Field(description="지목 및 용도")
    use_zone_or_structure: str | None = Field(description="용도지역 또는 구조")
    official_area_sqm: float | int | None = Field(description="면적-공부 열의 제곱미터 숫자")
    appraised_value: int = Field(description="감정평가액-금액 열의 원 단위 정수")


class LandBuildingGroup(BaseModel):
    location_lot_number: str = Field(description="소재지와 지번 결합값")
    total_appraised_value: int = Field(description="그룹 내 평가금액 합계")
    items: list[LandBuildingAssetItem] = Field(min_length=1)


class LandBuildingExtraction(JsonModel):
    land: list[LandBuildingGroup] = Field(default_factory=list, min_length=1)
    building: list[LandBuildingGroup] = Field(default_factory=list, min_length=1)


class MachineryItem(BaseModel):
    name: str | None = None
    structure: str | None = None
    specification: str | None = None
    manufacturer: str | None = None
    manufacture_date: str | None = None
    quantity: float | int | None = None
    unit_price: int | None = None
    amount: int = Field(description="감정평가액 금액 열의 원 단위 정수")


class MachineryExtraction(JsonModel):
    machinery: list[MachineryItem] = Field(default_factory=list, min_length=1)


class AppraisalExtraction(JsonModel):
    land: list[LandBuildingGroup] = Field(default_factory=list, min_length=1)
    building: list[LandBuildingGroup] = Field(default_factory=list, min_length=1)
    machinery: list[MachineryItem] = Field(default_factory=list, min_length=1)


class AppraisalWorkflowResult(BaseModel):
    source_path: str
    split_dir: str
    land_building_pdf: str
    machinery_pdf: str
    json_path: str
    section_plan: AppraisalSectionPlan
    data: AppraisalExtraction
