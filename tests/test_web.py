"""HTTP and SQLite compatibility tests, with no customer data or model calls."""

import json
import re
import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote

from fastapi.testclient import TestClient

from web_service.server import create_app


class WebTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = root / "jobs"
        self.database = root / "app.db"

    def client(self):
        app = create_app(runtime_root=self.jobs, database_path=self.database)
        return TestClient(app)

    def seed_snapshots(self, *jobs):
        """Write the original schema directly to catch incompatible storage changes."""
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("""
                CREATE TABLE jobs (
                    job_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL, payload TEXT NOT NULL
                )
            """)
            for job in jobs:
                db.execute(
                    "INSERT INTO jobs VALUES (?, ?, CURRENT_TIMESTAMP, ?)",
                    (job["job_id"], job["created_at"], json.dumps(job)),
                )

    def test_pages_and_health(self):
        with self.client() as client:
            for route in ["/", "/developer"]:
                response = client.get(route)
                self.assertEqual(response.status_code, 200)
                self.assertIn("text/html", response.headers["content-type"])
                assets = re.findall(r'(?:src|href)="(/static/[^"]+)"', response.text)
                self.assertTrue(any(path.endswith(".js") for path in assets))
                for path in assets:
                    self.assertEqual(client.get(path).status_code, 200, path)
            health = client.get("/api/health").json()
            self.assertEqual(health["status"], "ok")
            self.assertEqual(health["databasePath"], str(self.database))
            self.assertEqual(health["runtimeRoot"], str(self.jobs))
            self.assertEqual(client.get("/api/dashboard").json()["jobs"], [])

    def test_missing_job_and_invalid_requests(self):
        with self.client() as client:
            self.assertEqual(client.get("/api/jobs/missing").status_code, 404)
            self.assertEqual(client.get("/api/jobs/missing/download").status_code, 404)
            self.assertEqual(client.post("/api/jobs/missing/rag/build").status_code, 404)
            chat = "/api/jobs/missing/chat"
            self.assertEqual(client.post(chat, json={"message": "결과"}).status_code, 404)
            for message in ["", "a" * 4001]:
                self.assertEqual(client.post(chat, json={"message": message}).status_code, 422)
            self.assertEqual(client.post("/api/jobs", json={}).status_code, 422)

    def test_invalid_upload_fails_before_model_calls(self):
        with self.client() as client:
            for encoded in ["!invalid!", "bm90IGEgcGRm"]:  # bad Base64, then non-PDF bytes
                with self.subTest(content=encoded):
                    payload = {
                        key: {"filename": f"{key}.pdf", "contentBase64": encoded}
                        for key in ["registry", "appraisal", "mortgageList"]
                    }
                    response = client.post("/api/jobs", json=payload)
                    self.assertEqual(response.status_code, 200)
                    links = response.json()
                    url = f"/api/jobs/{links['jobId']}"
                    self.assertEqual(links["statusUrl"], url)
                    self.assertEqual(links["downloadUrl"], url + "/download")
                    self.assertEqual(links["chatStartUrl"], url + "/rag/build")
                    self.assertEqual(links["chatUrl"], url + "/chat")
                    self.assertEqual(links["inputFiles"]["mortgage_list"], "mortgageList.pdf")

                    # The worker records its final costs after reporting an upload error.
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        job = client.get(url).json()
                        if job["status"] == "failed" and job["paths"].get("costSummaryPath"):
                            break
                        time.sleep(0.02)
                    else:
                        self.fail(f"Upload did not finish: {job}")
                    self.assertEqual(job["currentStep"], "upload")
                    self.assertEqual(job["steps"][0]["status"], "failed")
                    self.assertTrue(job["error"])
                    self.assertIsNone(job["downloadUrl"])
                    self.assertEqual(client.get(links["downloadUrl"]).status_code, 409)
                    self.assertEqual(client.post(links["chatStartUrl"]).status_code, 409)
                    chat = client.post(links["chatUrl"], json={"message": "결과"})
                    self.assertEqual(chat.status_code, 409)

        with self.client() as restarted:
            dashboard = restarted.get("/api/developer/dashboard").json()
            self.assertEqual(dashboard["failedJobs"], 2)
            self.assertEqual(dashboard["totalLlmCalls"], 0)

    def test_interrupted_jobs_stay_failed_after_restart(self):
        created = "2026-01-01T00:00:00+00:00"
        self.seed_snapshots(
            {"job_id": "a", "created_at": created, "status": "queued"},
            {"job_id": "b", "created_at": created, "status": "running"},
        )
        with self.client() as client:
            jobs = client.get("/api/dashboard").json()["jobs"]
            self.assertEqual(len(jobs), 2)
            for job in jobs:
                self.assertEqual(job["status"], "failed")
                self.assertIn("재시작", job["error"])
                self.assertTrue(job["finishedAt"])
        with closing(sqlite3.connect(self.database)) as db:
            saved = [json.loads(raw)["status"] for (raw,) in db.execute("SELECT payload FROM jobs")]
            self.assertEqual(saved, ["failed", "failed"])

    def test_saved_workbook_chat_and_developer_costs(self):
        workbook = self.database.parent / "result.xlsx"
        workbook.write_bytes(b"saved workbook")
        history = [{"role": "assistant", "message": "보고서", "type": "initial_report"}]
        self.seed_snapshots(
            {
                "job_id": "done",
                "created_at": "2026-01-01T15:00:00+00:00",
                "status": "completed",
                "paths": {"finalOutputPath": str(workbook)},
                "initial_report": "보고서",
                "chat_history": history,
                "rag_ready": True,
                "rag_chunk_count": 3,
                "cost_summary": {
                    "estimated_total_cost_usd": 1.25,
                    "llm_call_count": 3,
                    "totals": {"total_tokens": 20},
                },
                "rag_cost_summary": {
                    "estimatedTotalCostUsd": 0.25,
                    "llm": {"llmCallCount": 2},
                    "totalTokens": 10,
                },
            }
        )
        with self.client() as client:
            job = client.get("/api/jobs/done").json()
            self.assertEqual(job["requestTime"], "2026-01-02 00:00:00")
            self.assertEqual(job["progress"], 100)
            self.assertEqual(job["chatHistory"], history)
            self.assertTrue(job["ragReady"])
            self.assertEqual(job["ragChunkCount"], 3)
            self.assertNotIn("costSummary", job)
            self.assertNotIn("ragCostSummary", job)
            self.assertEqual(client.get("/api/dashboard").json()["jobs"], [job])

            developer = client.get("/api/developer/dashboard").json()
            self.assertEqual(developer["completedJobs"], 1)
            self.assertEqual(developer["totalTokens"], 30)
            self.assertEqual(developer["totalLlmCalls"], 5)
            self.assertEqual(developer["estimatedTotalCostUsd"], 1.5)
            self.assertEqual(developer["jobs"][0]["costSummary"]["totalTokens"], 20)
            self.assertEqual(developer["jobs"][0]["ragCostSummary"]["totalTokens"], 10)

            download = client.get(job["downloadUrl"])
            self.assertEqual(download.content, workbook.read_bytes())
            self.assertIn("담보물배분표.xlsx", unquote(download.headers["content-disposition"]))
            workbook.unlink()
            self.assertEqual(client.get(job["downloadUrl"]).status_code, 404)
