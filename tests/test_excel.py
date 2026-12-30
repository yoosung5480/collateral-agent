"""실제 모델 호출 없이 분석 JSON부터 XLSX 파일까지 검증한다."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock

from openpyxl import load_workbook

from src.excel_generation import generate_workbook, load_json, write_json
from src.excel_generation.models import RealEstateMatchDecision, RealEstateMatchVerification


class WorkbookTest(IsolatedAsyncioTestCase):
    async def test_missing_list_and_failed_format_still_produce_a_workbook(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            title = {"registry_id": "registry_01", "property_type": "건물", "location": "서울 12-3"}
            mortgage = {
                "registration": "2020-01-01",
                "maximum_claim": "금 5,000원",
                "mortgage_list_no": "2020-1",
            }
            pair = {
                "title_json": write_json(root / "title.json", title),
                "encumbrance_json": write_json(
                    root / "encumbrance.json", {"registry_id": "registry_01", "mortgages": [mortgage]}
                ),
            }
            appraisal = {
                "building": [{"location_lot_number": "12-3", "total_appraised_value": 4500}],
                "machinery": [{"name": "선반", "quantity": 2, "unit_price": 70, "amount": 140}],
            }

            # 모델이 건물 배정을 생략해도 지번이 일치하는 유일한 그룹에 집계해야 한다.
            matching = Mock()
            matching.with_structured_output.return_value.invoke.side_effect = [
                RealEstateMatchDecision(status="ok"),
                RealEstateMatchVerification(status="ok"),
            ]
            formatting = Mock()
            formatting.with_structured_output.side_effect = TimeoutError("offline")
            completed = []
            result = await generate_workbook(
                run_id="test",
                borrower_name="테스트",
                registry_pairs=[pair],
                appraisal_json_path=write_json(root / "appraisal.json", appraisal),
                mortgage_json_path=write_json(root / "mortgage.json", {"mortgage_lists": []}),
                output_path=root / "result.xlsx",
                artifacts_dir=root / "artifacts",
                matching_llm=matching,
                format_llm=formatting,
                on_finish=lambda step, detail: completed.append(step),
            )

            self.assertEqual(
                completed,
                [
                    "manifest",
                    "merge",
                    "realEstate",
                    "machineryBase",
                    "machineryMatch",
                    "workbookPlan",
                    "format",
                    "excel",
                ],
            )
            plan = load_json(result.workbook_plan_path)
            self.assertEqual(plan["real_estate_tables"][0]["total_appraised_value"], 4500)
            self.assertIn("missing_mortgage_list_source", {note["code"] for note in plan["review_required"]})
            self.assertIn("TimeoutError", str(load_json(result.excel_format_plan_path)["notes"]))
            workbook = load_workbook(result.output_path)
            try:
                sheet = workbook.active
                self.assertEqual(sheet["A1"].value, "채무자 : 테스트")
                row = next(cell.row for cell in sheet["B"] if cell.value == "선반")
                self.assertEqual(sheet[f"I{row}"].value, 140)
                self.assertEqual(sheet[f"J{row}"].value, "X")
                self.assertEqual(sheet[f"I{row + 1}"].value, f"=SUM(I{row}:I{row})")
            finally:
                workbook.close()
