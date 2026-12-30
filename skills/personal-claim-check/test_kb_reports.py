import csv
import tempfile
import unittest
from pathlib import Path
from pypdf.errors import PdfReadError

from kb_reports import (
    _safe_url,
    _redirect_url,
    append_csv,
    document_filename,
    safe_filename,
    unique_reports,
    write_pdf_atomically,
)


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

    def test_allowed_hosts_are_exact(self):
        for host in ("rc.kbsec.com", "rcv.kbsec.com", "rdata.kbsec.com"):
            self.assertEqual(host, __import__("urllib.parse").parse.urlparse(_safe_url(f"https://{host}/x")).hostname)
        for host in ("rc.kbsec.com.example.com", "www.kbsec.com", "evil.example"):
            with self.assertRaises(RuntimeError):
                _safe_url(f"https://{host}/x")
        for url in ("ftp://rdata.kbsec.com/x", "https://secret@rdata.kbsec.com/x"):
            with self.assertRaises(RuntimeError):
                _safe_url(url)
        self.assertEqual("rdata.kbsec.com", __import__("urllib.parse").parse.urlparse(_safe_url("http://rdata.kbsec.com/x")).hostname)
        self.assertEqual("https://rdata.kbsec.com/new.pdf", _redirect_url("https://rdata.kbsec.com/old.pdf", "/new.pdf"))
        with self.assertRaises(RuntimeError):
            _redirect_url("https://rdata.kbsec.com/old.pdf", "https://rc.kbsec.com.example.com/escape")

    def test_same_title_documents_get_distinct_names(self):
        first = document_filename("2026-12-30", "같은 제목", "A")
        second = document_filename("2026-12-30", "같은 제목", "B")
        self.assertNotEqual(first, second)

    def test_partial_pdf_is_removed_when_validation_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "report.pdf"
            with self.assertRaises((ValueError, PdfReadError)):
                write_pdf_atomically(b"%PDF-invalid", target)
            self.assertFalse(target.exists())
            self.assertFalse(target.with_name(target.name + ".part").exists())


if __name__ == "__main__":
    unittest.main()
