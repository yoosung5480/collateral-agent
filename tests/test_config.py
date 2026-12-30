"""실제 키나 네트워크 없이 환경변수와 단계별 모델 선택을 확인한다."""

import os
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from src import config
from src.runs import clients


class ConfigurationTests(TestCase):
    def read_config(self, contents: str, **shell):
        # 실행 중인 앱의 .env와 환경변수를 건드리지 않고 같은 설정 코드를 실행한다.
        with TemporaryDirectory() as directory, patch.dict(os.environ, shell, clear=True):
            root = Path(directory)
            (root / ".env").write_text(contents, encoding="utf-8")
            module = root / "config.py"
            module.write_bytes(Path(config.__file__).read_bytes())
            return SimpleNamespace(**runpy.run_path(str(module)))

    def test_defaults_and_overrides(self):
        defaults = self.read_config("")
        self.assertEqual(defaults.MINI_MODEL_NAME, "gpt-5.6-luna")
        self.assertEqual(defaults.SOL_MODEL_NAME, defaults.MINI_MODEL_NAME)
        self.assertEqual(defaults.FORMAT_MODEL_NAME, defaults.MINI_MODEL_NAME)
        self.assertEqual((defaults.WEB_MAX_RETRIES, defaults.BATCH_MAX_RETRIES), (3, 6))

        settings = self.read_config(
            "MINI_MODEL_NAME=file\nFORMAT_MODEL_NAME=\nPDF_VALIDATION_MODEL_NAME=verify\n",
            MINI_MODEL_NAME="shell",
        )
        self.assertEqual(settings.MINI_MODEL_NAME, "shell")
        self.assertEqual(settings.PDF_VALIDATION_MODEL_NAME, "verify")
        self.assertEqual(settings.FORMAT_MODEL_NAME, settings.DEFAULT_MODEL)

    def test_each_model_reaches_its_web_and_batch_steps(self):
        settings = self.read_config(
            "OPENAI_API_KEY=test\nMINI_MODEL_NAME=split\nSOL_MODEL_NAME=extract\nFORMAT_MODEL_NAME=style\n"
        )
        with patch.object(clients, "config", settings), patch.object(clients, "ChatOpenAI", SimpleNamespace):
            tracker = object()
            web = clients.web_models(tracker)
            validation, batch = clients.batch_models(tracker)
            self.assertEqual(clients.chat_model(tracker).model, "split")
            self.assertEqual(validation.model, "split")
            for models in (web, batch):
                self.assertEqual(models.sections.model, "split")
                self.assertEqual(models.extraction.model, "extract")
                self.assertEqual(models.formatting.model, "style")
            self.assertEqual((web.appraisal.model, web.matching.model), ("split", "split"))
            self.assertEqual((batch.appraisal.model, batch.matching.model), ("extract", "extract"))
