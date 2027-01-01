import base64
import csv
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from datetime import date
from unittest.mock import patch
from pypdf.errors import PdfReadError

import kb_reports

from kb_reports import (
    _safe_url,
    _redirect_url,
    append_csv,
    bundle_pdfs,
    bundle_exclusion_reason,
    document_filename,
    get_pdfs,
    report_matches_period_category,
    _open_report_list,
    safe_filename,
    unique_reports,
    write_pdf_atomically,
)


class KBReportHelpersTest(unittest.TestCase):
    def test_period_and_category_filters_use_inclusive_dates_and_top_level_category(self):
        item = {"날짜": "2026-09-01", "갈래": "산업/기업 / 해외 투자 / 산업/기업"}
        self.assertTrue(report_matches_period_category(item, date(2026, 9, 1), date(2026, 11, 30), "산업/기업"))
        self.assertFalse(report_matches_period_category(item, date(2026, 9, 2), date(2026, 11, 30), "산업/기업"))
        self.assertFalse(report_matches_period_category(item, date(2026, 9, 1), date(2026, 11, 30), "해외 투자"))

    def test_since_last_uses_bundle_document_ids_including_same_day_new_reports(self):
        class Page:
            def extract_text(self):
                return "새 보고서 내용"

        class Reader:
            pages = [Page()]

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            pdf_dir = root / "pdf" / "산업"
            pdf_dir.mkdir(parents=True)
            (pdf_dir / "2026-12-30_옛 보고서__old1.pdf").write_bytes(b"fake")
            (pdf_dir / "2026-12-30_아이디 누락 보고서__old_missing.pdf").write_bytes(b"fake")
            (pdf_dir / "2026-12-30_같은 날 저녁 보고서__evening1.pdf").write_bytes(b"fake")
            (root / "산업_기업.md").write_text(
                "# 옛 보고서\n\n- 날짜: 2026-12-30\n- 쓴 사람: 홍길동\n- 문서 번호: old1\n\n"
                "# 아이디 누락 보고서\n\n- 날짜: 2026-12-30\n- 쓴 사람: 확인 안 됨\n- 문서 번호: 확인 안 됨\n\n",
                encoding="utf-8",
            )
            with (root / "목록.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=["documentid", "날짜", "제목", "쓴 사람", "갈래"])
                writer.writeheader()
                writer.writerow({"documentid": "old1", "날짜": "2026-12-30", "제목": "옛 보고서", "갈래": "산업"})
                writer.writerow({"documentid": "evening1", "날짜": "2026-12-30", "제목": "같은 날 저녁 보고서", "갈래": "산업"})
            with patch("kb_reports.app_data", return_value=root), patch("pypdf.PdfReader", return_value=Reader()):
                first = bundle_pdfs(since_last=True)
                (pdf_dir / "2026-12-31_later__later.pdf").write_bytes(b"fake")
                with (root / "목록.csv").open("a", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=["documentid", "날짜", "제목", "쓴 사람", "갈래"])
                    writer.writerow({"documentid": "later", "날짜": "2026-12-31", "제목": "다음 날 보고서", "갈래": "산업"})
                second = bundle_pdfs(since_last=True)
                third = bundle_pdfs(since_last=True)
            self.assertEqual(1, len(first))
            self.assertRegex(first[0].name, r"^산업_\d{4}-\d{2}-\d{2}\.md$")
            first_text = first[0].read_text(encoding="utf-8")
            self.assertIn("evening1", first_text)
            self.assertNotIn("old1", first_text)
            self.assertNotIn("아이디 누락 보고서", first_text)
            self.assertEqual(1, len(second))
            self.assertIn("추가02", second[0].name)
            self.assertEqual([], third)
            saved = json.loads((root / "bundle_state.json").read_text(encoding="utf-8"))
            self.assertEqual("2026-12-30", saved["baseline_date"])
            self.assertEqual("2026-12-31", saved["last_bundle_date"])
            self.assertEqual(["evening1", "later", "old1", "old_missing"], saved["bundled_ids"])

    def test_bundle_omits_daily_comment_and_date_named_daily(self):
        morning = {"갈래": "한국 투자 / 시황코멘트", "제목": "12/30 KB 리서치 모닝코멘트 연말"}
        closing = {"갈래": "한국 투자 / 시황코멘트", "제목": "12/30 KB 리서치 장마감코멘트 연말"}
        daily = {"갈래": "자산배분/매크로 / KB데일리", "제목": "2026년 12월 30일 (수): KB 데일리 시장 요약"}
        regular = {"갈래": "산업/기업 / 산업/기업 / IT / 반도체", "제목": "반도체 공급 전망"}
        self.assertEqual("아침·장마감 시황 코멘트", bundle_exclusion_reason(morning))
        self.assertEqual("아침·장마감 시황 코멘트", bundle_exclusion_reason(closing))
        self.assertEqual("날짜별 KB 데일리", bundle_exclusion_reason(daily))
        self.assertEqual("", bundle_exclusion_reason(daily, include_daily=True))
        self.assertEqual("", bundle_exclusion_reason(regular))

    def test_download_continues_after_one_report_runtime_error(self):
        pdf_url = "https://rdata.kbsec.com/report.pdf"
        encoded = base64.urlsafe_b64encode(pdf_url.encode()).decode().rstrip("=")

        class Element:
            def inner_text(self):
                return ""

            def all_inner_texts(self):
                return []

        class Page:
            url = "https://rcv.kbsec.com/view"

            def route(self, *_args):
                pass

            def goto(self, *_args, **_kwargs):
                pass

            def wait_for_timeout(self, *_args):
                pass

            def locator(self, *_args):
                return Element()

        class Response:
            status = 200
            url = pdf_url
            headers = {}

            def body(self):
                return b"%PDF-test"

        class Context:
            request = type("Request", (), {"get": lambda *_args, **_kwargs: Response()})()

            def new_page(self):
                return Page()

        class Browser:
            def new_context(self, **_kwargs):
                return Context()

            def close(self):
                pass

        class Playwright:
            chromium = type("Chromium", (), {"launch": lambda *_args, **_kwargs: Browser()})()

        class Manager:
            def __enter__(self):
                return Playwright()

            def __exit__(self, *_args):
                pass

        items = [
            {"documentid": "bad", "날짜": "2026-12-30", "갈래": "산업/기업", "제목": "제한", "_raw": {"urlLink": "https://bad.example/view"}},
            {"documentid": "good", "날짜": "2026-12-30", "갈래": "산업/기업", "제목": "정상", "_raw": {"urlLink": f"https://rcv.kbsec.com/view?url={encoded}"}},
        ]
        with tempfile.TemporaryDirectory() as folder:
            failures = []

            def save_pdf(payload, target):
                target.parent.mkdir(parents=True, exist_ok=True)
                return target.write_bytes(payload)

            with (
                patch("kb_reports._browser_state", return_value=(Manager(), Path(folder) / "state.json")),
                patch("kb_reports._open_report_list"),
                patch("kb_reports.app_data", return_value=Path(folder)),
                patch("kb_reports.write_pdf_atomically", side_effect=save_pdf),
                patch("kb_reports.time.sleep"),
            ):
                saved = get_pdfs(items, limit=2, failures=failures)
        self.assertEqual(1, saved)
        self.assertEqual(["bad"], [failure["documentid"] for failure in failures])

    def test_login_error_does_not_echo_page_text(self):
        class Field:
            def fill(self, _value):
                pass

            @property
            def first(self):
                return self

            def click(self):
                pass

            def inner_text(self):
                return "아이디 또는 비밀번호 오류: account-details-marker"

        class Page:
            url = ""

            def route(self, *_args):
                pass

            def goto(self, url, **_kwargs):
                self.url = "https://rc.kbsec.com/login.able"

            def locator(self, _selector):
                return Field()

            def get_by_role(self, *_args, **_kwargs):
                return Field()

            def wait_for_load_state(self, *_args, **_kwargs):
                pass

            def wait_for_timeout(self, *_args):
                pass

        with patch("kb_reports.load_env"), patch.dict(os.environ, {"KB_ID": "test", "KB_Password": "test"}):
            with self.assertRaisesRegex(RuntimeError, "KB 로그인 오류") as caught:
                _open_report_list(Page(), object(), Path("state.json"))
        self.assertNotIn("account-details-marker", str(caught.exception))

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


class KBCommandTest(unittest.TestCase):
    """받기 명령이 빠뜨린 것을 말해 주는지 (ISSUE-014)."""

    def test_get_names_ids_that_are_not_in_the_period(self):
        items = [{"documentid": "1", "제목": "a", "날짜": date.today().isoformat()}]
        with tempfile.TemporaryDirectory() as folder, patch("kb_reports.app_data", return_value=Path(folder)), \
                patch("kb_reports.read_reports", return_value=items), patch("kb_reports.get_pdfs", return_value=1), \
                patch("sys.argv", ["kb_reports.py", "get", "--ids", "1,2"]), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(kb_reports.main(), 0)
        self.assertIn("기간 안에 없는 문서 번호 1건: 2", out.getvalue())

    def test_list_says_when_a_later_page_failed(self):
        today = date.today().isoformat()

        class Response:
            def __init__(self, status, rows=()):
                self.status, self.rows = status, list(rows)

            def json(self):
                return {"response": {"reportList": self.rows}}

        class Request:
            def post(self, url, data, **kwargs):
                return Response(200, [{"documentid": str(i), "publicDate": today} for i in range(60)]) if data["pageNo"] == 1 else Response(503)

        class Context:
            request = Request()

            def new_page(self):
                return object()

        class Browser:
            def new_context(self, **kwargs):
                return Context()

            def close(self):
                pass

        class Manager:
            def __enter__(self):
                chromium = type("C", (), {"launch": staticmethod(lambda **kwargs: Browser())})
                return type("P", (), {"chromium": chromium})()

            def __exit__(self, *args):
                return False

        with patch("kb_reports._browser_state", return_value=(Manager(), Path("no-state.json"))), \
                patch("kb_reports._open_report_list"), patch("kb_reports.time.sleep"), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(len(kb_reports.read_reports(1)), 60)
        self.assertIn("목록 2쪽", err.getvalue())
        self.assertIn("HTTP 503", err.getvalue())
