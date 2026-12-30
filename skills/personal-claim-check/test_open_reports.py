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

    def test_save_index_keeps_telegram_attachment_name(self):
        row = {"source": "텔레그램 한국투자증권 @example", "date": "2026-12-30",
               "title": "report.pdf", "url": "https://t.me/example/1", "pdf_url": "",
               "attachment": "report.pdf", "status": "텔레그램 글·링크만"}
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            reports.save_index([row])
            with (reports.OUT / "목록.csv").open(encoding="utf-8-sig", newline="") as f:
                saved = next(iter(__import__("csv").DictReader(f)))
        self.assertEqual(saved["attachment"], "report.pdf")

    def test_toss_reader_accepts_only_corporate_site_pdf_links(self):
        class Response:
            url = "https://corp.tossinvest.com/ko/investment-info"
            content = b'''<ul><li><a href="https://home-files.tossinvest.com/report.pdf">Toss report</a><span>2026.12.30</span></li><li><a href="https://example.test/report.pdf">Outside</a><span>2026.12.30</span></li></ul>'''
            def raise_for_status(self): pass

        class Session:
            def get(self, *args, **kwargs): return Response()

        rows = reports.read_toss(reports.TOSS_LIST, Session())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Toss report")

    def test_telegram_keeps_research_link_and_skips_news_only(self):
        class Response:
            url = "https://t.me/s/example"
            content = b'''<div class="tgme_widget_message" data-post="example/1"><time datetime="2026-12-30T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/1"></a><div class="tgme_widget_message_text"><b>Report</b><a href="https://research.koreainvestment.com/streamdocs/view/report">report</a></div></div><div class="tgme_widget_message" data-post="example/2"><time datetime="2026-12-30T02:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/2"></a><div class="tgme_widget_message_text"><a href="https://news.example/article">News</a></div></div>'''
            def raise_for_status(self): pass

        class Session:
            def get(self, *args, **kwargs): return Response()

        rows = reports.read_telegram("example", "한국투자증권", Session())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["date"], "2026-12-30")
        self.assertTrue(rows[0]["url"].endswith("/example/1"))

    def test_telegram_bundle_groups_posts_by_channel(self):
        rows = [{"source": "텔레그램 한국투자증권 @example", "date": "2026-12-30",
                 "title": "Report", "url": "https://t.me/example/1",
                 "pdf_url": "https://research.example/report.pdf", "status": "텔레그램 글·링크만"}]
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            reports.OUT.mkdir(parents=True, exist_ok=True)
            reports.save_index(rows)
            paths = reports.bundle(30)
            self.assertEqual(len(paths), 1)
            text = paths[0].read_text(encoding="utf-8")
            self.assertIn("2026-12-30", text)
            self.assertIn("https://t.me/example/1", text)
            self.assertIn("https://research.example/report.pdf", text)

    def test_telegram_reader_pages_back_to_cutoff(self):
        class Response:
            def __init__(self, content): self.content = content
            def raise_for_status(self): pass

        class Session:
            def __init__(self): self.urls = []
            def get(self, url, **kwargs):
                self.urls.append(url)
                if "before=" in url:
                    return Response(b'''<div class="tgme_widget_message" data-post="example/8"><time datetime="2026-11-29T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/8"></a><div class="tgme_widget_message_text"><a href="https://research.koreainvestment.com/old.pdf">old</a></div></div>''')
                return Response(b'''<div class="tgme_widget_message" data-post="example/9"><time datetime="2026-12-30T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/9"></a><div class="tgme_widget_message_text"><a href="https://research.koreainvestment.com/new.pdf">new</a></div></div>''')

        session = Session()
        rows = reports.read_telegram("example", "한국투자증권", session)
        self.assertEqual(len(rows), 1)
        self.assertTrue(session.urls[1].endswith("?before=9"))

    def test_telegram_attachment_app_redirect_is_not_saved_as_pdf(self):
        class Response:
            def __init__(self, url, content=b"", status_code=200):
                self.url, self.content, self.status_code = url, content, status_code
            def raise_for_status(self): pass

        class Session:
            def get(self, url, **kwargs):
                if url.endswith("/1"):
                    return Response(url, b'<a href="//telegram.org/dl?tme=sample">Download</a>')
                return Response(url, status_code=302)

        row = {"source": "텔레그램 한국투자증권 @example", "date": "2026-12-30",
               "title": "report.pdf", "url": "https://t.me/example/1", "pdf_url": "",
               "attachment": "report.pdf", "status": "텔레그램 글·링크만"}
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())), patch.object(reports, "_session", return_value=Session()):
            reports.get_reports([row])
            self.assertIn("HTTP 302", row["status"])
            self.assertFalse((reports.OUT / "pdf").exists())


if __name__ == "__main__":
    unittest.main()
