from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import summary
from tools import export_shan


class SummaryTests(unittest.TestCase):
    def test_knowledge_test_scores(self):
        output = StringIO()
        with redirect_stdout(output):
            summary.main()
        lines = output.getvalue().splitlines()
        self.assertIn("echo 知识测试答题覆盖率 0.254902 答对数 0/204 全卷正确率 0.0", lines)
        self.assertIn("constant 知识测试答题覆盖率 1.0 答对数 4/204 全卷正确率 0.019608", lines)

    def test_legacy_reports_reject_byte_changes(self):
        with TemporaryDirectory() as tmp, patch.object(summary, "DATA", Path(tmp)):
            data = b'{"version": "fixture"}\n'
            inventory = {"baseline_report_sha256": hashlib.sha256(data).hexdigest()}
            for task in ("practice", "knowledge"):
                with self.subTest(task=task):
                    (Path(tmp) / f"{task}-inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
                    report = Path(tmp) / f"{task}-results.json"
                    report.write_bytes(data)
                    self.assertEqual(summary.read(task, "results"), {"version": "fixture"})
                    report.write_bytes(data + b"\n")
                    with self.assertRaisesRegex(ValueError, "SHA-256"):
                        summary.read(task, "results")


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.study = Path(tmp.name)
        self.destination = self.study / "export"
        self.rows_dir = self.study / "private"
        self.rows_dir.mkdir()
        manifest = b'{"version": "fixture", "rows": 1}\n'
        (self.study / "manifest.json").write_bytes(manifest)
        self.report = {"version": "fixture", "manifest_sha256": hashlib.sha256(manifest).hexdigest()}
        self.original = json.dumps(self.report).encode("utf-8") + b"\r\n"
        (self.study / "report.json").write_bytes(self.original)
        self.answer = {"id": "q", "split": "test", "track": "t", "family": "f"}
        self.evidence = {"id": "q", "source_ids": ["s", "s"]}
        self.write_rows("answers", self.answer)
        self.write_rows("evidence", self.evidence)
        self.write_rows("sources", {
            "source_id": "s", "title": "Fixture", "url": "https://example.org", "landing": None,
            "accessed": "2000-01-01", "bytes": 1, "sha256": "0" * 64,
        })
        studies = patch.object(export_shan, "STUDIES", (("practice", "", "fixture", "report.json", 1, 1),))
        studies.start()
        self.addCleanup(studies.stop)

    def write_rows(self, kind, *rows):
        (self.rows_dir / f"{kind}.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_export_records_both_report_hashes(self):
        export_shan.export(self.study, self.destination)
        with patch.object(summary, "DATA", self.destination):
            inventory = summary.read("practice", "inventory")
            public_file = self.destination / "practice-results.json"
            public = public_file.read_bytes()
            self.assertNotEqual(public, self.original)
            self.assertEqual(inventory["baseline_report_sha256"], hashlib.sha256(self.original).hexdigest())
            self.assertEqual(inventory["public_report_sha256"], hashlib.sha256(public).hexdigest())
            self.assertEqual(summary.read("practice", "results"), self.report)
            self.assertEqual(summary.read("practice", "sources")[0]["cited_by_items"], 1)
            public_file.write_bytes(self.original)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                summary.read("practice", "results")

    def test_duplicate_ids(self):
        for kind, row in (("answers", self.answer), ("evidence", self.evidence)):
            with self.subTest(kind=kind):
                self.write_rows(kind, row, row)
                with self.assertRaisesRegex(ValueError, f"duplicate id in {kind}"):
                    export_shan.export(self.study, self.destination)
                self.assertFalse(self.destination.exists())
                self.write_rows(kind, row)

    def test_invalid_source_ids(self):
        for cites in ([], "s", {"s": 1}, None, 1, [1], [""], [["s"]]):
            with self.subTest(cites=cites):
                self.write_rows("evidence", {"id": "q", "source_ids": cites})
                with self.assertRaisesRegex(ValueError, "source_ids"):
                    export_shan.export(self.study, self.destination)
                self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
