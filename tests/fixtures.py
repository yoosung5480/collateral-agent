"""Synthetic local inputs shared by the parser and end-to-end tests."""

from pathlib import Path
from unittest.mock import AsyncMock, Mock

from pypdf import PdfWriter


class StructuredModel:
    """Only the structured model response is replaced. PDF and JSON I/O stay real."""

    def __init__(self, **responses):
        self.responses = responses

    def with_structured_output(self, schema, *, method):
        def respond(_messages):
            return schema.model_validate(self.responses[schema.__name__])

        return Mock(invoke=respond, ainvoke=AsyncMock(side_effect=respond))


def sample_pdfs(root: Path) -> dict[str, Path]:
    uploaded = {}
    for name in ("registry", "appraisal", "mortgage_list"):
        path = root / f"{name}.pdf"
        pdf = PdfWriter()
        for width in (100, 110, 120, 130):
            pdf.add_blank_page(width=width, height=150)
        pdf.write(path)
        uploaded[name] = path

    return uploaded


def document_models():
    sections = StructuredModel(
        RegistrySplitPlan={"start_pages": [1, 3]},
        RegistrySectionPlan={"title_pages": [1], "encumbrance_pages": [2]},
        AppraisalSectionPlan={
            "land_building_start_page": 1,
            "land_building_end_page": 2,
            "machinery_start_page": 3,
            "machinery_end_page": 4,
        },
        MortgageListSplitPlan={"slices": [{"mortgage_list_no": "2018-1", "start_page": 2, "end_page": 3}]},
    )
    extraction = StructuredModel(
        TitleSection={"registry_id": "", "property_type": "토지", "location": "가", "details": "나"},
        EulSection={"registry_id": "", "mortgages": []},
        MortgageListGroup={"mortgage_list_no": "2018-1", "machinery_items": [{"name": "설비"}]},
    )
    group = {
        "location_lot_number": "가 1",
        "total_appraised_value": 10,
        "items": [
            {
                "location": "가",
                "lot_number": "1",
                "land_category_or_use": None,
                "use_zone_or_structure": None,
                "official_area_sqm": None,
                "appraised_value": 10,
            }
        ],
    }
    appraisal = StructuredModel(
        LandBuildingExtraction={"land": [group], "building": [group]},
        MachineryExtraction={"machinery": [{"amount": 20}]},
    )
    return sections, extraction, appraisal


def validation_model():
    return StructuredModel(
        PdfValidationResult={
            "expected_type": "registry",
            "detected_type": "registry",
            "is_valid": True,
            "confidence": "high",
            "evidence": ["표 제목"],
        }
    )
