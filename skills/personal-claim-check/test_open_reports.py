"""Offline tests for public report collection and safe source handling."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import open_reports as reports


class ReportToolsTest(unittest.TestCase):
    def test_date_parse_and_bad_date(self):
        self.assertEqual(reports._day("발행일 2026.12.30"), "2026-12-30")
        self.assertEqual(reports._day("2026-13-42"), "")

    def test_kcmi_card_parse_keeps_title_date_and_detail(self):
        class Response:
            url = "https://www.kcmi.re.kr/report/report_list"
            content = b'''<div class="sign_guide"><div class="rpt_title"><strong>Report A</strong><em>Analyst <span>2026.12.30</span></em></div></div><a onclick='viewpage(321, "./report_view", "_self");'>view</a>'''
            def raise_for_status(self): pass

        class Session:
            def get(self, *args, **kwargs): return Response()

        rows = reports.read_list("자본시장연구원", "https://www.kcmi.re.kr/report/report_list", Session())
        self.assertEqual(rows[0]["title"], "Report A")
        self.assertEqual(rows[0]["date"], "2026-12-30")
        self.assertIn("report_no=321", rows[0]["url"])

    def test_kdi_skips_navigation_and_nonreport_links(self):
        class Response:
            url = "https://www.kdi.re.kr/research/reportList"
            content = b'''<ul><li><a href="./reportView?pub_no=99"><div class="rpt_tit"><strong>Actual report</strong></div></a><span>2026.12.30</span></li><li><a href="/share/newsletter?vno=2">News notice 2026.12.30</a></li></ul>'''
            def raise_for_status(self): pass

        class Session:
            def get(self, *args, **kwargs): return Response()

        rows = reports.read_list("KDI", "https://www.kdi.re.kr/research/reportList", Session())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Actual report")

    def test_pdf_link_chooses_download_not_preview(self):
        from bs4 import BeautifulSoup

        soup = BeautifulSoup('''<a href="/research/preView?pub_no=9">PDF 미리보기</a><button onclick="location.href='/file/download?atch_no=abc'">원문 다운로드</button>''', "html.parser")
        self.assertEqual(reports._pdf_link(soup, "https://www.kdi.re.kr/research/reportView"),
                         "https://www.kdi.re.kr/file/download?atch_no=abc")

    def test_public_bok_pdf_is_not_automatically_downloaded(self):
        row = {"source": "한국은행 금융안정", "url": "https://www.bok.or.kr/a", "title": "report", "date": "2026-12-30", "pdf_url": "", "status": "목록"}
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            counts = reports.get_reports([row])
        self.assertEqual(counts, {})
        self.assertIn("직접 열기", row["status"])

    def test_save_index_adds_only_new_url(self):
        rows = [{"source": "KDI", "date": "2026-12-30", "title": "A", "url": "https://example.test/a", "pdf_url": "", "status": "목록"}]
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            self.assertEqual(reports.save_index(rows), 1)
            self.assertEqual(reports.save_index(rows), 0)


if __name__ == "__main__":
    unittest.main()
