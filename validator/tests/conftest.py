"""원본 고객 파일 없이도 엑셀 생성기와 평가기의 연결을 확인한다."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def validator_working_directory(monkeypatch):
    """기존 평가기 테스트의 상대 경로는 validator/를 기준으로 한다."""
    monkeypatch.chdir(Path(__file__).resolve().parents[1])


@pytest.fixture
def target_workbook(tmp_path: Path) -> Path:
    original = Path("우리시스템/휴먼중공업 담보물배분표.xlsx")
    if original.is_file():
        return original

    from src.excel_generation import create_collateral_distribution_workbook, write_json

    # 주소 오류와 필지 목록을 원문 그대로 추출하는지 검사하는 예제.
    registry = tmp_path / "registry_01"
    write_json(
        registry / "title.json",
        {
            "registry_id": "registry_01",
            "property_type": "건물",
            "location": "경상남도 합천군 철서면 예시리 12, 13-3, 13-4, 14-2, 18, 22",
            "details": "제에이동호 공장 100㎡",
        },
    )
    write_json(
        registry / "encumbrance.json",
        {
            "registry_id": "registry_01",
            "mortgages": [
                {
                    "registration": "2023-01-23",
                    "maximum_claim": "금 10,000원",
                    "mortgagee": "테스트은행",
                    "mortgage_list_no": "2023-1",
                }
            ],
        },
    )
    return create_collateral_distribution_workbook(
        registry,
        tmp_path / "sample.xlsx",
        appraisal={"machinery_items": [{"name": "Over Head Crane", "amount": 10, "quantity": 1}]},
    )
