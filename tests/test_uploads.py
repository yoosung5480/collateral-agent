"""업로드 파일 저장 동작을 확인한다."""

import base64
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from src.runs.uploads import CreateJobRequest, UploadedPdf, save_uploads


class UploadTests(TestCase):
    def test_three_uploads_with_the_same_name_remain_distinct(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        contents = {name: b"%PDF-" + name.encode() for name in ("registry", "appraisal", "mortgage_list")}
        request = CreateJobRequest(
            **{
                key: UploadedPdf(filename="문서.pdf", content_base64=base64.b64encode(value).decode())
                for key, value in contents.items()
            }
        )
        saved = save_uploads(root, request)
        self.assertEqual({key: path.read_bytes() for key, path in saved.items()}, contents)
