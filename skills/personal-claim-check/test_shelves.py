import json
import tempfile
import unittest
from pathlib import Path

import shelves


class ShelfClassificationTests(unittest.TestCase):
    def test_macro_category_wins(self):
        self.assertEqual(shelves.classify("자산배분/매크로", "005930", "삼성전자"), "__macro__")

    def test_stock_code_wins_over_ambiguous_title(self):
        self.assertEqual(shelves.classify("산업/기업 / 반도체", "005930", "실적 전망"), "반도체")

    def test_title_keyword_classifies_industry(self):
        self.assertEqual(shelves.classify("산업/기업", "", "전력망 투자가 바꾸는 유틸리티 산업"), "전력·유틸리티")

    def test_unknown_is_explicit(self):
        self.assertEqual(shelves.classify("산업/기업", "", "낯선 주제"), "")

    def test_each_classified_report_goes_to_one_top_level_shelf(self):
        reports = [
            shelves.Report("2026-12-01", "KB증권", "가", "물가와 금리", "1", "", "__macro__"),
            shelves.Report("2026-12-02", "KB증권", "나", "반도체 전망", "2", "", "반도체"),
            shelves.Report("2026-12-03", "KB증권", "다", "낯선 주제", "3", "", ""),
        ]
        macro, industry = shelves.partition_reports(reports)
        self.assertEqual([r.doc_id for r in macro + industry], ["1", "2"])
        self.assertEqual(len({r.doc_id for r in macro + industry}), 2)

    def test_text_output_drops_pdf_replacement_glyph(self):
        report = shelves.Report("2026-12-01", "KB증권", "가", "제목", "1", "본문\ufffd 이어짐", "반도체")
        self.assertNotIn("\ufffd", shelves._entry(report))


class ShelfUploadStateTests(unittest.TestCase):
    def test_changed_and_mark_uploaded_use_current_content_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / "책장"
            path = out / "투자 1 거시경제 역사" / "거시_2026년4분기.md"
            path.parent.mkdir(parents=True)
            path.write_text("# 처음", encoding="utf-8")
            import hashlib
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            (out / "책장요약.json").write_text(json.dumps({str(path): {"sha256": digest}}), encoding="utf-8")
            self.assertEqual(shelves.changed(root), [path])
            shelves.mark_uploaded([str(path)], root)
            self.assertEqual(shelves.changed(root), [])
            path.write_text("# 바뀜", encoding="utf-8")
            digest2 = hashlib.sha256(path.read_bytes()).hexdigest()
            (out / "책장요약.json").write_text(json.dumps({str(path): {"sha256": digest2}}), encoding="utf-8")
            self.assertEqual(shelves.changed(root), [path])


if __name__ == "__main__":
    unittest.main()
