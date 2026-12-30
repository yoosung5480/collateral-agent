"""Compare real batch and HTTP pipelines with deterministic model responses."""

import asyncio
import base64
import io
import time
import unittest
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from openpyxl import load_workbook

from src.main import main_async
from tests.fixtures import StructuredModel, document_models, sample_pdfs, validation_model
from web_service.server import create_app


class OfflineEmbeddings:
    model = "offline"

    def embed_documents(self, texts):
        return [[1, 0] for _ in texts]

    def embed_query(self, question):
        return [1, 0]


@contextmanager
def offline_models():
    sections, extraction, appraisal = document_models()
    model = StructuredModel(
        **sections.responses,
        **extraction.responses,
        **appraisal.responses,
        **validation_model().responses,
        RealEstateMatchDecision={"status": "ok"},
        RealEstateMatchVerification={"status": "ok"},
        ExcelFormatPlan={"status": "ok", "date_number_format": "mm-dd-yy", "amount_number_format": "#,##0"},
    )
    chat = FakeListChatModel(responses=["# 결과 요약", "근거를 확인했습니다."])
    with (
        patch("src.runs.clients.connection_options", return_value={}),
        patch("src.runs.clients.ChatOpenAI", return_value=model),
        patch("src.runs.reports.chat_model", return_value=chat),
        patch("src.runs.reports.embeddings", return_value=OfflineEmbeddings()),
        patch("rag_chat.manager._token_count", return_value=10),
    ):
        yield


def workbook_rows(source):
    workbook = load_workbook(source)
    try:
        return list(workbook.active.values)
    finally:
        workbook.close()


class RunTests(unittest.TestCase):
    def test_web_and_batch_workbooks_and_chat(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        docs = sample_pdfs(root)
        self.enterContext(offline_models())
        with redirect_stdout(io.StringIO()):
            batch = asyncio.run(main_async(**docs, output_root=root / "batch"))
        check = "00_input_validation/pdf_validation_report.json"
        self.assertTrue((batch.manifest_path.parent / check).is_file())

        app = create_app(runtime_root=root / "jobs", database_path=root / "app.db")
        with TestClient(app) as client:
            payload = {
                key: {"filename": path.name, "contentBase64": base64.b64encode(path.read_bytes()).decode()}
                for key, path in docs.items()
            }
            payload["mortgageList"] = payload.pop("mortgage_list")
            url = client.post("/api/jobs", json=payload).json()["statusUrl"]
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                job = client.get(url).json()
                if job["status"] in {"failed", "completed"}:
                    break
                time.sleep(0.03)
            self.assertEqual(job["status"], "completed", job["error"])
            self.assertEqual([step["status"] for step in job["steps"]], ["completed"] * 13)
            self.assertFalse((Path(job["paths"]["pipelineArtifactsDir"]) / check).exists())
            self.assertEqual(job["initialReport"], "# 결과 요약")
            download = client.get(job["downloadUrl"])
            self.assertEqual(workbook_rows(io.BytesIO(download.content)), workbook_rows(batch.output_path))

            index = client.post(url + "/rag/build").json()
            self.assertGreater(index["chunkCount"], 0)
            reply = client.post(url + "/chat", json={"message": "근거는?"}).json()
            self.assertEqual(reply["answer"], "근거를 확인했습니다.")
            self.assertTrue(reply["sources"])
            self.assertEqual(reply["ragCostSummary"]["embedding"]["embeddingCallCount"], 2)

        restarted = create_app(runtime_root=root / "jobs", database_path=root / "app.db")
        with TestClient(restarted) as client:
            saved = client.get(url).json()
            self.assertTrue(saved["ragReady"])
            self.assertEqual([m["role"] for m in saved["chatHistory"]], ["assistant", "user", "assistant"])
