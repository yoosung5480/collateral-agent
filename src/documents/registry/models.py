from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ..json_model import JsonModel


class RegistrySplitPlan(JsonModel):
    start_pages: list[int] = Field(
        min_length=1,
        description=(
            "각 독립 등기사항전부증명서가 시작하는 원본 PDF 페이지 번호. "
            "1부터 시작하며 중복 없이 오름차순이어야 한다."
        ),
    )

    @field_validator("start_pages")
    @classmethod
    def validate_start_pages(cls, pages: list[int]) -> list[int]:
        if not pages or pages[0] != 1:
            raise ValueError("첫 번째 문서의 시작 페이지는 1이어야 합니다.")
        if any(page < 1 for page in pages):
            raise ValueError("페이지 번호는 1 이상이어야 합니다.")
        if pages != sorted(set(pages)):
            raise ValueError("페이지 번호는 중복 없이 오름차순이어야 합니다.")
        return pages


class RegistrySectionPlan(JsonModel):
    title_pages: list[int] = Field(
        min_length=1,
        description="현재 등기부등본 PDF에서 표제부가 존재하는 1-based 페이지 번호",
    )
    encumbrance_pages: list[int] = Field(
        min_length=1,
        description="현재 등기부등본 PDF에서 을구가 존재하는 1-based 페이지 번호",
    )

    @field_validator("title_pages", "encumbrance_pages")
    @classmethod
    def validate_page_list(cls, pages: list[int]) -> list[int]:
        if any(page < 1 for page in pages):
            raise ValueError("페이지 번호는 1 이상이어야 합니다.")
        if pages != sorted(set(pages)):
            raise ValueError("페이지 번호는 중복 없이 오름차순이어야 합니다.")
        return pages


class TitleSection(JsonModel):
    registry_id: str = Field(description="출처가 되는 분할 등기부등본 PDF 경로")
    property_type: Literal["토지", "건물"] = Field(description="등기부등본의 부동산 종류")
    location: str = Field(description="현재 유효한 소재지와 건물의 동·호 정보")
    details: str = Field(
        description=(
            "말소된 내용과 변경 전 과거 정보는 제외하고, 현재 유효한 "
            "부동산 내역만 원문의 자연어 형식으로 작성"
        )
    )


class Mortgage(BaseModel):
    registration: str = Field(description="접수 기준 근저당권의 최초 설정 등기일자. 예: 2012.8.20")
    maximum_claim: str = Field(description="변경등기를 반영한 현재 채권최고액. 예: 금 5,040,000,000원")
    mortgagee: str = Field(description="변경등기를 반영한 현재 근저당권자")
    shared_collateral: str = Field(
        default="",
        description=(
            "해당 근저당권에 공동담보가 설정되어 있으면 '공용담보'로 반환하고, "
            "공동담보 관련 기재가 없으면 빈 문자열('')로 반환"
        ),
    )
    mortgage_list_no: str = Field(
        default="",
        description=(
            "해당 근저당권에 연결된 공장 및 광업재단 저당법상 목록의 명칭과 번호를 "
            "원문대로 반환. 예: '공장 및 광업재단 저당법 제6조 목록 제2018-234호'. "
            "관련 목록이 기재되어 있지 않으면 빈 문자열('')로 반환"
        ),
    )


class EulSection(JsonModel):
    registry_id: str = Field(description="출처가 되는 분할 등기부등본 PDF 경로")
    mortgages: list[Mortgage] = Field(default_factory=list, description="을구에서 현재 유효한 근저당권 목록")
