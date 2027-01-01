import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import shelves


def _dummy_stocks():
    return [
        shelves.StockInfo("가나다칩", "GNC", ["가나다", "Ganada"], "반도체"),
        shelves.StockInfo("알파클라우드", "ALC", ["AlphaCloud"], "소프트웨어·AI"),
        shelves.StockInfo("나비", "NBV", ["NabiTest"], "인터넷·플랫폼"),
        shelves.StockInfo("대한메모리", "000001", ["대한반도체"], "반도체"),
    ]


class ShelfClassificationTests(unittest.TestCase):
    def test_kb_uses_category_and_title_only_ignoring_body(self):
        # 채권·ESG·미국 전략 갈래는 본문에 다른 산업 낱말이 많아도 갈래로만 간다.
        self.assertEqual(
            shelves.classify_kb("한국 투자 / 채권/크레딧 / 채권/크레딧 / 국내채권", "채권 주간 국제유가와 예산안 점검"),
            ("macro", "채권·신용"),
        )
        self.assertEqual(
            shelves.classify_kb("산업/기업 / 산업/기업 / ESG / ESG", "Global ESG Brief 탄소 비용과 공시"),
            ("industry", "ESG·기후·에너지전환"),
        )
        self.assertEqual(
            shelves.classify_kb("산업/기업 / 산업/기업 / ESG / ESG", "ESG insight COP31 이후 전기화 병목"),
            ("industry", "전력"),
        )
        self.assertEqual(
            shelves.classify_kb("산업/기업 / 산업/기업 / IT / IT부품장비", "기판 수급 점검"),
            ("industry", "반도체·IT부품"),
        )
        self.assertEqual(
            shelves.classify_kb("산업/기업 / 산업/기업 / 소재 / 화학", "석유화학 월간 점검"),
            ("industry", "철강·비철·정유·화학"),
        )
        self.assertEqual(
            shelves.classify_kb("해외 투자 / 해외투자 / 미국 / 미국 전략", "Global Insights AI 시장 위험"),
            ("macro", "거시·전략"),
        )
        self.assertEqual(
            shelves.classify_kb("해외 투자 / 해외투자 / 미국 / 미국 산업/기업", "알 수 없는 해외 기업 분석"),
            ("industry", "해외 기업 그 밖"),
        )

    def test_protagonist_stock_matching_rules(self):
        stocks = _dummy_stocks()
        # 명확한 주인공: 티커 표기·앞머리·단일 분야 콜론 뒤
        self.assertEqual(shelves.match_protagonist_stock("가나다칩 (GNC US) 실적 전망", stocks).name, "가나다칩")
        self.assertEqual(shelves.match_protagonist_stock("[AI 실적속보: 알파클라우드 (ALC US)] 1분기 리뷰", stocks).name, "알파클라우드")
        self.assertEqual(shelves.match_protagonist_stock("소프트웨어: 알파클라우드 투자비용 논란에도 반등", stocks).name, "알파클라우드")
        self.assertEqual(shelves.match_protagonist_stock("[테스트증권] 대한메모리, 신규 라인 증설", stocks).name, "대한메모리")

        # 오탐 거르기: 합성어, 다른 회사 뒤, 병렬 연결, 복수 종목 비교, 시황 모음
        self.assertIsNone(shelves.match_protagonist_stock("㈜나비테스트바이오 공개매수 안내", stocks))
        self.assertIsNone(shelves.match_protagonist_stock("다른전자, 가나다칩 공급망 평가 통과", stocks))
        self.assertIsNone(shelves.match_protagonist_stock("양자컴퓨팅: 가나다칩과 연구 협력 확대", stocks))
        self.assertIsNone(shelves.match_protagonist_stock("알파클라우드가 가나다칩을 추월할까", stocks))
        self.assertIsNone(shelves.match_protagonist_stock("KB Global Tracker+ 가나다칩 급등 속 지수 상승", stocks))

    def test_telegram_channel_and_header_rules_avoid_broker_and_tag_false_positives(self):
        # 브로커 이름의 '증권'이 금융으로 오탐되지 않아야 함
        self.assertEqual(
            shelves.classify_telegram("meritz_research", "[메리츠증권 제약/바이오 홍길동]", "[메리츠증권 제약/바이오 홍길동] 2026.12.22"),
            ("industry", "바이오·제약"),
        )
        # 담당 말머리의 '우주'가 통신 주간 글에 오탐되지 않아야 함
        self.assertEqual(
            shelves.classify_telegram("meritz_research", "[메리츠증권 통신/우주/미디어 홍길동]", "[메리츠증권 통신/우주/미디어 홍길동] 통신서비스 Weekly"),
            ("industry", "통신"),
        )
        # 스몰캡 '신한투자증권'의 '증권'도 금융으로 오탐되지 않아야 함
        self.assertEqual(
            shelves.classify_telegram("shsmallcap", "[신한투자증권 혁신성장 홍길동]", "[신한투자증권 혁신성장 홍길동] 가나다(123456.KQ) - 2027년은 공연의 해"),
            ("industry", "엔터·레저"),
        )
        # KISemicon 채널 우선
        self.assertEqual(
            shelves.classify_telegram("KISemicon", "[한투증권 홍길동] 소재 점검", "[한투증권 홍길동] 소재 점검"),
            ("industry", "반도체·IT부품"),
        )

    def test_public_allowlist_ignores_instructions_and_keeps_h2_intact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pub = root / "공개보고서"
            pub.mkdir()
            (pub / "지시_테스트.md").write_text("# 지시서\n\n본문", encoding="utf-8")
            (pub / "결과.md").write_text("# 결과\n\n본문", encoding="utf-8")
            (pub / "텔레그램_모음.md").write_text("# 모음\n\n## 2026-12-01\n\n중복", encoding="utf-8")
            (pub / "자본시장연구원.md").write_text(
                "# 기업가치 제고 계획 공시의 정보효과 분석\n\n- 낸 곳: 자본시장연구원\n- 날짜: 2026-12-29\n- 원문 주소: https://example.com/1\n\n"
                "〔p.1〕\n본문 시작\n\n## 소제목 하나\n소제목 본문\n\n"
                "# 경영권 분쟁 사례 및 쟁점 연구\n\n- 낸 곳: 자본시장연구원\n- 날짜: 2026-12-30\n- 원문 주소: https://example.com/2\n\n"
                "〔p.1〕\n분쟁 본문\n",
                encoding="utf-8",
            )
            (pub / "텔레그램_한국투자증권_KISemicon.md").write_text(
                "# 텔레그램 한국투자증권 @KISemicon 최근 글\n\n## 2026-12-10\n\n[한투증권 홍길동] 웨이퍼 공급 부족\n",
                encoding="utf-8",
            )
            unclassified = []
            reports, _, _ = shelves._read_public(root, unclassified)
            titles = [r.title for r in reports]
            self.assertEqual(len(reports), 3)
            self.assertNotIn("지시서", titles)
            self.assertNotIn("결과", titles)
            self.assertNotIn("소제목 하나", titles)
            groups = {r.title: (r.shelf, r.group) for r in reports}
            self.assertEqual(groups["기업가치 제고 계획 공시의 정보효과 분석"], ("macro", "기업·주주 제도"))
            self.assertEqual(groups["경영권 분쟁 사례 및 쟁점 연구"], ("macro", "기업·주주 제도"))

    def test_each_classified_report_goes_to_one_top_level_shelf(self):
        reports = [
            shelves.Report("2026-12-01", "KB증권", "가", "물가와 금리", "1", "", shelf="macro", group="거시·전략"),
            shelves.Report("2026-12-02", "KB증권", "나", "반도체 전망", "2", "", shelf="industry", group="반도체·IT부품"),
            shelves.Report("2026-12-03", "KB증권", "다", "단일 종목", "3", "", shelf="stock", group="가나다칩_GNC"),
            shelves.Report("2026-12-04", "KB증권", "라", "미분류", "4", "", shelf="", group=""),
        ]
        macro, industry, stock = shelves.partition_reports(reports)
        self.assertEqual([r.doc_id for r in macro + industry + stock], ["1", "2", "3"])

    def test_page_marker_format_and_replacement_glyph_removal(self):
        report = shelves.Report(
            "2026-11-02",
            "KB증권",
            "가",
            "제목",
            "1",
            "본문",
            shelf="industry",
            group="반도체·IT부품",
            page_refs=[(21, "본문\ufffd 이어짐")],
        )
        rendered = shelves._entry(report)
        self.assertIn("〔2026-11-02 KB p.21〕", rendered)
        self.assertNotIn("\ufffd", rendered)


class ShelfBuildAndStateTests(unittest.TestCase):
    def test_build_separates_summaries_and_cleans_stale_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shelf = root / "책장"
            ours = shelf / "우리정리"
            ours.mkdir(parents=True)
            (ours / "4_요인_총괄정리.md").write_text("# 요인 정리 (2026-12-29)\n\n내용", encoding="utf-8")

            one = root / "산업한장" / "반도체"
            one.mkdir(parents=True)
            (one / "반도체_한장.md").write_text("# 반도체 정리\n\n내용", encoding="utf-8")
            (one / "반도체_한장_첫판.md").write_text("# 첫판\n\n제외", encoding="utf-8")
            (one / "지시_한장.md").write_text("# 지시\n\n제외", encoding="utf-8")

            stale_dir = shelf / "투자 2 산업별"
            stale_dir.mkdir(parents=True)
            stale_file = stale_dir / "옛산업_2026년하반기.md"
            stale_file.write_text("# 옛산업_2026년하반기\n\n낡음", encoding="utf-8")
            keep_manual = stale_dir / "내메모.md"
            keep_manual.write_text("내가 직접 쓴 메모", encoding="utf-8")

            (shelf / "종목목록.csv").write_text("이름,코드,다른이름,산업\n가나다칩,GNC,가나다,반도체\n", encoding="utf-8")
            shelves.build(root)

            self.assertFalse(stale_file.exists())
            self.assertTrue(keep_manual.exists())
            self.assertTrue((shelf / "투자 1 거시경제 역사" / "[우리정리] 4_요인_총괄정리.md").exists())
            self.assertTrue((shelf / "투자 2 산업별" / "[우리정리] 반도체 한 장.md").exists())
            self.assertFalse((shelf / "투자 2 산업별" / "[우리정리] 지시 한 장.md").exists())
            self.assertTrue((shelf / "제목목록.md").exists())
            result_text = (shelf / "결과.md").read_text(encoding="utf-8")
            self.assertIn("빈 책장이 있습니다 — 투자 3 종목별", result_text)

    def test_table_header_with_hash_does_not_cut_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            kb = root / "KB리서치"
            kb.mkdir()
            (kb / "목록.csv").write_text(
                "documentid,날짜,제목,쓴 사람,종목,갈래\nD1,2026-12-09,KB 월간 비상장,가,,산업/기업 / 비상장기업\n", encoding="utf-8-sig")
            (kb / "산업_기업.md").write_text(
                "# KB 월간 비상장\n\n- 날짜: 2026-12-09\n- 쓴 사람: 가\n- 문서 번호: D1\n\n〔p.1〕\n앞글\n"
                "# 날짜 업체명 총투자금액\n1 2026-11-29 표안의줄\n\n〔p.2〕\n뒷글\n", encoding="utf-8")
            reports = shelves._kb_reports(root, [])[0]
            self.assertEqual(len(reports), 1)
            self.assertIn("표안의줄", reports[0].text)
            self.assertIn("뒷글", reports[0].text)

    def test_changed_and_mark_uploaded_use_current_content_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / "책장"
            path = out / "투자 1 거시경제 역사" / "거시·전략_2026년4분기.md"
            path.parent.mkdir(parents=True)
            path.write_text("# 처음", encoding="utf-8")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            (out / "책장요약.json").write_text(json.dumps({str(path): {"sha256": digest}}), encoding="utf-8")
            self.assertEqual(shelves.changed(root), [path])
            shelves.mark_uploaded([str(path)], root)
            self.assertEqual(shelves.changed(root), [])
            path.write_text("# 바뀜", encoding="utf-8")
            digest2 = hashlib.sha256(path.read_bytes()).hexdigest()
            (out / "책장요약.json").write_text(json.dumps({str(path): {"sha256": digest2}}), encoding="utf-8")
            self.assertEqual(shelves.changed(root), [path])

    def test_uploaded_source_that_disappeared_is_reported(self):
        """합친 산업 파일처럼 이름이 바뀌면 노트북에 남은 옛 소스를 빼라고 알려 준다 (ISSUE-015)."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / "책장"
            old = out / "투자 2 산업별" / "가·나_2026년하반기.md"
            new = out / "투자 2 산업별" / "가_2026년하반기.md"
            new.parent.mkdir(parents=True)
            new.write_text("# 새", encoding="utf-8")
            (out / "책장요약.json").write_text(json.dumps({str(new): {"sha256": "n"}}), encoding="utf-8")
            (out / "올린기록.json").write_text(json.dumps({str(old): "o"}), encoding="utf-8")
            self.assertEqual(shelves.removed_uploads(root), [old])
            self.assertEqual(shelves.mark_uploaded([str(old), str(new)], root), 2)
            self.assertEqual((shelves.changed(root), shelves.removed_uploads(root)), ([], []))
            with self.assertRaises(ValueError):
                shelves.mark_uploaded(["없는파일.md"], root)

    def test_memo_keeps_real_date_not_new_years_day(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "하워드막스" / "원문"
            folder.mkdir(parents=True)
            (folder / "2000-11-16_Sample.txt").write_text("memo", encoding="utf-8")
            self.assertEqual([r.date for r in shelves._special_reports(root)], ["2000-11-16"])


if __name__ == "__main__":
    unittest.main()
