"""Offline tests for public report collection and safe source handling."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import open_reports as reports


class _FixedDay(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 31)  # 시험 글(12월)이 늘 '최근 30일' 안이게 — 실제 날짜와 상관없이 같은 결과


class ReportToolsTest(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(reports, "date", _FixedDay)
        patcher.start()
        self.addCleanup(patcher.stop)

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

    def test_toss_row_accepts_only_official_pdf_host(self):
        row = reports._toss_row("QnA 2027 2026.12.15 다운로드", "https://corp.tossinvest.com/ko/post?id=1",
                                "https://home-files.tossinvest.com/files/investment-info/a.pdf")
        self.assertEqual(row["title"], "QnA 2027")
        self.assertEqual(row["date"], "2026-12-15")
        self.assertIsNone(reports._toss_row("Outside 2026.12.15", "", "https://example.test/a.pdf"))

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

    def test_telegram_resolves_short_link_with_one_head_without_following_and_keeps_full_post(self):
        long_text = "엔비디아 산업 전망과 실적 분석을 자세히 봅니다. " * 8
        class Response:
            def __init__(self, content=b"", headers=None): self.content, self.headers = content, headers or {}
            def raise_for_status(self): pass
        class Session:
            def __init__(self): self.head_calls = []
            def get(self, url, **kwargs):
                return Response(f'''<div class="tgme_widget_message" data-post="example/3"><time datetime="2026-12-30T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/3"></a><div class="tgme_widget_message_text">첫 줄<br>둘째 줄 {long_text}<a href="https://vo.la/report">자료</a><a href="https://news.example/story">뉴스</a></div></div>'''.encode())
            def head(self, url, **kwargs):
                self.head_calls.append((url, kwargs))
                return Response(headers={"Location": "https://research.koreainvestment.com/streamdocs/view/abc"})
        session = Session()
        rows = reports.read_telegram("example", "한국투자증권", session)
        self.assertEqual(len(rows), 1)
        self.assertIn("\n", rows[0]["title"])
        self.assertGreater(len(rows[0]["title"]), 160)
        self.assertEqual(rows[0]["links"].splitlines(), ["https://vo.la/report", "https://news.example/story"])
        self.assertEqual(len(session.head_calls), 1)
        self.assertFalse(session.head_calls[0][1]["allow_redirects"])

    def test_meritz_short_domain_is_classified_as_report_host(self):
        self.assertTrue({"buly.kr", "zrr.kr", "link24.kr"}.issubset(reports.SHORT_HOSTS))
        self.assertIn("home.imeritz.com", reports.REPORT_HOSTS)

    def test_telegram_keeps_long_unlinked_stock_analysis_and_scrubs_contact(self):
        body = "삼성전자 산업 분석과 실적 전망 " * 12 + "문의 010-1234-5678"
        class Response:
            content = f'''<div class="tgme_widget_message" data-post="example/4"><time datetime="2026-12-30T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/4"></a><div class="tgme_widget_message_text">{body}</div></div>'''.encode()
            def raise_for_status(self): pass
        class Session:
            def get(self, *args, **kwargs): return Response()
        rows = reports.read_telegram("example", "한국투자증권", Session())
        self.assertEqual(len(rows), 1)
        self.assertNotIn("010-1234-5678", rows[0]["title"])
        self.assertIn("[전화번호 지움]", rows[0]["title"])

    def test_telegram_excludes_daily_market_commentary_title(self):
        class Response:
            content = ('''<div class="tgme_widget_message" data-post="example/5"><time datetime="2026-12-30T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/5"></a><div class="tgme_widget_message_text">12/01 미 증시, 시장 분석 전망 실적 투자 하락 상승 동향. ''' + "a" * 240 + "</div></div>").encode()
            def raise_for_status(self): pass
        class Session:
            def get(self, *args, **kwargs): return Response()
        stats = {}
        rows = reports.read_telegram("example", "한국투자증권", Session(), stats)
        self.assertEqual(rows, [])
        self.assertEqual(stats["일일 시황"], 1)

    def test_telegram_bundle_groups_posts_by_channel(self):
        rows = [{"source": "텔레그램 한국투자증권 @example", "date": "2026-12-30",
                 "title": "Report", "url": "https://t.me/example/1",
                 "pdf_url": "https://research.example/report.pdf", "status": "텔레그램 글·링크만"}]
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            reports.OUT.mkdir(parents=True, exist_ok=True)
            reports.save_index(rows)
            paths = reports.bundle(30)
            self.assertEqual([p.name for p in paths], ["텔레그램_한국투자증권_example.md", "텔레그램_모음.md"])
            for path in paths:
                text = path.read_text(encoding="utf-8")
                self.assertIn("2026-12-30", text)
                self.assertIn("https://t.me/example/1", text)
                self.assertIn("https://research.example/report.pdf", text)
            combined = paths[1].read_text(encoding="utf-8")
            self.assertIn("한국투자증권", combined)
            self.assertIn("@example", combined)

    def test_telegram_bundle_keeps_every_link_and_full_text(self):
        body = "첫 줄\n" + "산업 분석 전망 " * 40
        rows = [{"source": "텔레그램 한국투자증권 @example", "date": "2026-12-30", "title": body,
                 "url": "https://t.me/example/1", "pdf_url": "", "links": "https://vo.la/a\nhttps://news.example/b",
                 "status": "텔레그램 글·링크만"}]
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            reports.save_index(rows)
            path = reports.bundle(30)[0]
            text = path.read_text(encoding="utf-8")
            self.assertIn(body.strip(), text)
            self.assertIn("https://vo.la/a", text)
            self.assertIn("https://news.example/b", text)

    def test_telegram_keeps_substantial_post_with_unknown_short_link(self):
        body = "조선업 주간 수익률과 실적 전망 및 투자 의견 요약. " * 8
        class Response:
            def __init__(self, content=b"", headers=None): self.content, self.headers = content, headers or {}
            def raise_for_status(self): pass
        class Session:
            def get(self, url, **kwargs):
                return Response(f'''<div class="tgme_widget_message" data-post="meritz_research/45359"><time datetime="2026-12-19T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/meritz_research/45359"></a><div class="tgme_widget_message_text">{body}<a href="https://link24.kr/unknown">자료</a><a href="https://t.me/meritzbae">채널</a></div></div>'''.encode())
            def head(self, url, **kwargs):
                return Response(headers={"Location": "https://unknown.example/landing"})
        stats = {}
        rows = reports.read_telegram("meritz_research", "메리츠증권", Session(), stats)
        self.assertEqual(len(rows), 1)
        self.assertEqual(stats["담음"], 1)
        self.assertEqual(stats["뉴스 링크만"], 0)

    def test_telegram_counts_empty_image_post_as_image_only(self):
        class Response:
            content = b'''<div class="tgme_widget_message" data-post="example/7"><time datetime="2026-12-30T01:00:00+00:00"></time><a class="tgme_widget_message_date" href="/example/7"></a><a class="tgme_widget_message_photo_wrap"><div class="tgme_widget_message_photo"></div></a></div>'''
            def raise_for_status(self): pass
        class Session:
            def get(self, *args, **kwargs): return Response()
        stats = {}
        rows = reports.read_telegram("example", "메리츠증권", Session(), stats)
        self.assertEqual(rows, [])
        self.assertEqual(stats["그림만"], 1)
        self.assertEqual(stats["보고서 여부 확인 안 됨"], 0)
        self.assertEqual(stats["검토용 제외"][0]["reason"], "그림만")

    def test_daily_filter_excludes_wraps_and_keeps_deep_outlook(self):
        self.assertTrue(reports.is_daily_telegram_post("*특징 종목: 엔비디아 상승"))
        self.assertTrue(reports.is_daily_telegram_post("특징 종목: 마이크론 하락"))
        self.assertTrue(reports.is_daily_telegram_post("*한국 증시 관련 수치: 수급"))
        self.assertTrue(reports.is_daily_telegram_post("뉴욕증시는 반도체 중심으로 하락했습니다."))
        self.assertTrue(reports.is_daily_telegram_post("[12/2 (수), 미래에셋증권 퀀트 Daily] 수급 모니터링"))
        self.assertTrue(reports.is_daily_telegram_post("📮\n[메리츠증권 음식료 김정욱]\nF&B Morning Talk 2026.12.22(화)"))
        self.assertTrue(reports.is_daily_telegram_post("[한투증권 최고운] 운송 데일리 2026년 12월 21일 기준"))
        self.assertTrue(reports.is_daily_telegram_post("[ 26.12.24 화장품/섬유의복 데일리 뉴스 ]"))
        self.assertTrue(reports.is_daily_telegram_post("[한투증권 Tech Team] Tech Daily (Dec 28 2026)\n● Daily News Clipping"))
        self.assertTrue(reports.is_daily_telegram_post("[미래에셋 제약/바이오 김승민]\n12/16 Daily"))
        self.assertTrue(reports.is_daily_telegram_post("신한 자동차/철강금속 박광래\n→\n:: 신한 자동차 뉴스 (261202) ::"))
        self.assertFalse(reports.is_daily_telegram_post("📮\n[MERITZ Strategy Daily 전략공감2.0] 2026.12.8(화)\n[반도체/디스플레이 김선우] 2027 Outlook (해설판)"))
        self.assertFalse(reports.is_daily_telegram_post("양자컴퓨팅: 엔비디아와 양자컴퓨터의 기술적 결합 확대"))

    def test_scrub_contacts_keeps_article_url_ids(self):
        text = "문의 010-1234-5678 / a@b.com https://n.news.naver.com/article/008/0005123456?sid=101"
        cleaned = reports._scrub_contacts(text)
        self.assertIn("[전화번호 지움]", cleaned)
        self.assertIn("[연락처 지움]", cleaned)
        self.assertIn("https://n.news.naver.com/article/008/0005123456?sid=101", cleaned)

    def test_bundle_keeps_longest_copy_when_deduping(self):
        short_copy = "삼성전자 반도체 HBM4 공급망 분석과 2027년 실적 전망 요약입니다. " * 6
        long_copy = short_copy + "추가 심층 분석 문장입니다."
        rows = [
            {"source": "텔레그램 미래에셋증권 @eqmirae", "date": "2026-12-02",
             "title": short_copy, "url": "https://t.me/eqmirae/1", "pdf_url": "", "links": "",
             "status": "텔레그램 글·링크만"},
            {"source": "텔레그램 미래에셋증권 @eqmirae", "date": "2026-12-02",
             "title": long_copy, "url": "https://t.me/eqmirae/2", "pdf_url": "", "links": "",
             "status": "텔레그램 글·링크만"},
        ]
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            reports.save_index(rows)
            reports.bundle(30)
            combined = (reports.OUT / "텔레그램_모음.md").read_text(encoding="utf-8")
            self.assertIn("추가 심층 분석 문장입니다.", combined)
            self.assertEqual(combined.count("## 2026-12-02"), 1)

    def test_bundle_cleans_promos_disclaimers_and_dedups_cross_channel(self):
        shared = (
            "📮\n"
            "반도체 HBM4 공급망 분석과 2027년 실적 전망 요약입니다. " * 6
            + "\n* 동 자료는 Compliance 규정을 준수하여 사전 공표된 자료이며, 고객의 증권 투자 결과에 대한 법적 책임소재의 증빙자료로 사용될 수 없습니다.\n"
            "* 메리츠 음식료유통 채널 링크\n"
            "https://t.me/meritz_fnb\n"
        )
        rows = [
            {"source": "텔레그램 메리츠증권 @meritz_research", "date": "2026-12-18",
             "title": shared, "url": "https://t.me/meritz_research/1",
             "pdf_url": "", "links": "https://link24.kr/abc\nhttps://t.me/meritz_fnb",
             "status": "텔레그램 글·링크만"},
            {"source": "텔레그램 한국투자증권 @KISemicon", "date": "2026-12-18",
             "title": shared, "url": "https://t.me/KISemicon/9",
             "pdf_url": "", "links": "https://link24.kr/abc\nhttps://t.me/meritz_fnb",
             "status": "텔레그램 글·링크만"},
            {"source": "텔레그램 한국투자증권 @mk81_koreainvestment", "date": "2026-12-18",
             "title": "뉴욕증시는 상승했습니다.", "url": "https://t.me/mk81_koreainvestment/5",
             "pdf_url": "", "links": "", "status": "텔레그램 글·링크만"},
        ]
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            reports.save_index(rows)
            paths = reports.bundle(30)
            combined = (reports.OUT / "텔레그램_모음.md").read_text(encoding="utf-8")
            self.assertEqual(combined.count("반도체 HBM4 공급망 분석"), 6)
            self.assertEqual(combined.count("## 2026-12-18"), 1)
            self.assertNotIn("Compliance 규정을 준수하여", combined)
            self.assertNotIn("메리츠 음식료유통 채널 링크", combined)
            self.assertNotIn("https://t.me/meritz_fnb", combined)
            self.assertNotIn("뉴욕증시는 상승했습니다", combined)
            self.assertIn("https://link24.kr/abc", combined)
            self.assertIn("일일 시황 제외 1건, 중복 제외 1건", combined)

    def test_write_excluded_samples_groups_by_reason(self):
        samples = [
            {"date": "2026-12-01", "channel": "c1", "reason": "그림만", "body": "", "url": "u1"},
            {"date": "2026-12-02", "channel": "c1", "reason": "그림만", "body": "", "url": "u2"},
            {"date": "2026-12-03", "channel": "c1", "reason": "그림만", "body": "", "url": "u3"},
            {"date": "2026-12-04", "channel": "c1", "reason": "그림만", "body": "", "url": "u4"},
            {"date": "2026-12-05", "channel": "c2", "reason": "뉴스 링크만", "body": "뉴스", "url": "u5"},
            {"date": "2026-12-06", "channel": "c3", "reason": "일일 시황", "body": "미 증시", "url": "u6"},
        ]
        with patch.object(reports, "OUT", Path(tempfile.mkdtemp())):
            reports._write_excluded_samples(samples)
            text = (reports.OUT / "검토용_제외10.md").read_text(encoding="utf-8")
            self.assertIn("까닭: 그림만 (표본 3건)", text)
            self.assertIn("까닭: 뉴스 링크만 (표본 1건)", text)
            self.assertIn("까닭: 일일 시황 (표본 1건)", text)
            self.assertNotIn("u4", text)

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


class RepeatRunTest(unittest.TestCase):
    """받은 뒤 다시 돌릴 때 (ISSUE-013)."""

    def setUp(self):
        for patcher in (patch.object(reports, "date", _FixedDay), patch.object(reports, "OUT", Path(tempfile.mkdtemp())),
                        patch.object(reports, "PAUSE", 0)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _pdf(self, name: str) -> Path:
        from pypdf import PdfWriter

        path = reports.OUT / "pdf" / "KDI" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        with path.open("wb") as f:
            writer.write(f)
        return path

    def test_listing_again_keeps_downloaded_record(self):
        url = "https://www.kdi.re.kr/research/reportView?pub_no=1"
        got = {"source": "KDI", "date": "2026-12-30", "title": "A", "url": url, "pdf_url": "https://www.kdi.re.kr/a.pdf", "status": "받음"}
        self._pdf("2026-12-30_A.pdf")
        reports.save_index([got])
        reports.save_index([{**got, "pdf_url": "", "status": "목록"}])  # 'list' 를 다시 돌림
        text = next(p for p in reports.bundle(30) if p.name == "KDI.md").read_text(encoding="utf-8")
        self.assertIn(f"- 원문 주소: {url}", text)
        self.assertIn("- 낸 곳: KDI", text)

    def test_broken_pdf_does_not_stop_the_other_bundles(self):
        self._pdf("2026-12-30_good.pdf")
        (reports.OUT / "pdf" / "KDI" / "2026-12-29_broken.pdf").write_bytes(b"%PDF-1.7 truncated")
        paths = reports.bundle(30)
        text = next(p for p in paths if p.name == "KDI.md").read_text(encoding="utf-8")
        self.assertIn("2026-12-30_good", text)
        self.assertNotIn("broken", text)

    def test_telegram_follows_days_option(self):
        body = "삼성전자 산업 분석과 실적 전망 " * 12
        page = (f'<div class="tgme_widget_message" data-post="c/9"><time datetime="2026-11-16T01:00:00+00:00"></time>'
                f'<a class="tgme_widget_message_date" href="/c/9"></a><div class="tgme_widget_message_text">{body}</div></div>')

        class Response:
            def __init__(self, content): self.content = content.encode()
            def raise_for_status(self): pass

        class Session:
            def get(self, url, **kwargs): return Response("" if "before=" in url else page)

        with patch.object(reports, "RSS", {}), patch.object(reports, "LISTS", {}), patch.object(reports, "read_toss", lambda *a: []), \
                patch.object(reports, "TELEGRAM_CHANNELS", {"c": "시험증권"}), patch.object(reports, "_session", Session):
            rows, _ = reports.collect(60)
            self.assertEqual([r["date"] for r in rows], ["2026-11-16"])  # 45일 전 글
            self.assertEqual(reports.collect(30)[0], [])


if __name__ == "__main__":
    unittest.main()
