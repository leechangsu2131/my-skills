import csv
import tempfile
import unittest
from pathlib import Path

from kb_reports import append_csv, safe_filename, unique_reports


class KBReportHelpersTest(unittest.TestCase):
    def test_unique_by_document_id(self):
        rows = [{"documentid": "A"}, {"documentid": "A"}, {"documentid": "B"}]
        self.assertEqual(["A", "B"], [row["documentid"] for row in unique_reports(rows)])
        self.assertEqual(["B"], [row["documentid"] for row in unique_reports(rows, {"A"})])

    def test_csv_append_skips_existing_document(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "목록.csv"
            rows = [
                {"documentid": "A", "날짜": "2026-12-30", "제목": "예시 제목"},
                {"documentid": "A", "날짜": "2026-12-30", "제목": "중복"},
                {"documentid": "B", "날짜": "2026-12-30", "제목": "다른 제목"},
            ]
            self.assertEqual(2, append_csv(rows, target))
            self.assertEqual(0, append_csv(rows, target))
            with target.open(encoding="utf-8-sig", newline="") as f:
                self.assertEqual(["A", "B"], [r["documentid"] for r in csv.DictReader(f)])

    def test_filename_removes_windows_reserved_characters(self):
        self.assertEqual("a_b_c", safe_filename('a:b/c'))
        self.assertEqual("보고서", safe_filename(' . '))


if __name__ == "__main__":
    unittest.main()
