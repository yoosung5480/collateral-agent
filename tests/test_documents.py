"""Synthetic PDFs exercise the actual parsers without a network or an API key."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pypdf import PdfReader

from src.documents import parse_documents
from src.pdf_validator import validate_inputs_async
from tests.fixtures import StructuredModel, document_models, sample_pdfs, validation_model


class DocumentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.uploaded = sample_pdfs(self.root)

    async def test_three_documents_produce_the_expected_files(self):
        sections, extraction, appraisal = document_models()
        registry, appraisal_json, mortgage_json = await parse_documents(
            uploaded=self.uploaded,
            output_root=self.root / "output",
            gpt_mini=sections,
            gpt_sol=extraction,
            appraisal_llm=appraisal,
        )

        self.assertEqual([pair["original_pages"] for pair in registry], [[1, 2], [3, 4]])
        for pair, width in zip(registry, (100, 120), strict=True):
            for key, expected_width in (("title", width), ("encumbrance", width + 10)):
                path = pair[f"{key}_path"]
                self.assertEqual(PdfReader(path).pages[0].mediabox.width, expected_width)
                self.assertEqual(json.loads(Path(pair[f"{key}_json"]).read_text())["registry_id"], path)
        self.assertEqual(json.loads(appraisal_json.read_text())["machinery"][0]["amount"], 20)
        mortgage = json.loads(mortgage_json.read_text())
        self.assertEqual(mortgage["mortgage_lists"][0]["source_pages"], [2, 4])
        self.assertEqual(mortgage["summary"]["machinery_item_count"], 1)
        compatibility = mortgage_json.parent / "mortgage_list" / "mortgage_assets.json"
        self.assertEqual(mortgage_json.read_bytes(), compatibility.read_bytes())

    async def test_validation_returns_and_saves_all_results(self):
        model = validation_model()
        report = self.root / "report.json"
        for parallel in (True, False):
            results = await validate_inputs_async(
                uploaded=self.uploaded,
                gpt_validation=model,
                validation_report_path=report,
                parallel=parallel,
            )
            self.assertEqual({k: v.expected_type for k, v in results.items()}, {k: k for k in self.uploaded})
            self.assertEqual(
                json.loads(report.read_text())["results"], {k: v.model_dump() for k, v in results.items()}
            )

    async def test_validation_failure_policy(self):
        missing = {name: path.with_suffix(".missing") for name, path in self.uploaded.items()}
        report = self.root / "report.json"
        with self.assertRaises(FileNotFoundError):
            await validate_inputs_async(
                uploaded=missing,
                gpt_validation=StructuredModel(),
                validation_report_path=report,
                parallel=False,
            )
        self.assertFalse(report.exists())
        with self.assertRaises(ValueError):
            await validate_inputs_async(
                uploaded=missing,
                gpt_validation=StructuredModel(),
                validation_report_path=report,
                parallel=True,
            )
        self.assertEqual(len(json.loads(report.read_text())["errors"]), 3)
