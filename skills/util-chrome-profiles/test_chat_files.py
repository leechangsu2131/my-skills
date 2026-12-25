"""chat_files.py — 창 없이 되는 부분(ISSUE-245)."""
import os
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path

import chat_files as f

C = namedtuple("C", "ControlTypeName Name")


class Names(unittest.TestCase):
    def test_screen_name_matches_file_name(self):
        self.assertEqual(f.key("일선관료제 정리"), f.key("일선관료제_정리.md"))

    def test_only_download_buttons(self):
        rows = [C("HyperlinkControl", "앱 및 확장 프로그램 다운로드"), C("ButtonControl", "가 정리 보기"),
                C("ButtonControl", "가 정리 다운로드"), C("ButtonControl", "가 정리 다운로드"), C("ButtonControl", "나 다운로드")]
        self.assertEqual(f.file_names(rows), ["가 정리", "나"])

    def test_wanted(self):
        self.assertEqual(f.wanted(["조직공정성 정리", "숙제 기록표"], ["조직공정성_정리"]), ["조직공정성 정리"])

    def test_main_part_drops_sidebar(self):
        rows = [C("HyperlinkControl", "대화"), C("ThumbControl", "사이드바 크기 조정"), C("HyperlinkControl", "본문")]
        self.assertEqual([r.Name for r in f.main_part(rows)], ["사이드바 크기 조정", "본문"])
        self.assertEqual(len(f.main_part(rows[:1])), 1)


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_new_file_ignores_partial_and_old(self):
        (self.dir / "옛.md").write_text("1", encoding="utf-8")
        before = f.listing(self.dir)
        (self.dir / "새.md.crdownload").write_text("2", encoding="utf-8")
        self.assertIsNone(f.new_file(before, self.dir))
        (self.dir / "새.md").write_text("2", encoding="utf-8")
        self.assertEqual(f.new_file(before, self.dir).name, "새.md")

    def test_overwritten_file_counts_as_new(self):
        p = self.dir / "같은.md"
        p.write_text("1", encoding="utf-8")
        before = f.listing(self.dir)
        os.utime(p, (1, 1))
        self.assertEqual(f.new_file(before, self.dir), p)

    def test_place_never_overwrites(self):
        src = self.dir / "정리 (1).md"
        src.write_text("새 글", encoding="utf-8")
        to = self.dir / "이론"
        first = f.place(src, to)
        self.assertEqual(first.name, "정리.md")
        self.assertEqual(f.place(src, to), first)          # 같은 내용이면 그대로
        first.write_text("선생님이 고친 글", encoding="utf-8")
        second = f.place(src, to)
        self.assertNotEqual(second, first)
        self.assertEqual(first.read_text(encoding="utf-8"), "선생님이 고친 글")

    def test_download_dir_per_profile(self):
        home = Path("home")
        self.assertEqual(f.download_dir({}, home), home / "Downloads")
        self.assertEqual(f.download_dir({"savefile": {"default_directory": str(self.dir)}}, home), self.dir)
        self.assertEqual(f.download_dir({"savefile": {"default_directory": str(self.dir / "없음")}}, home), home / "Downloads")


if __name__ == "__main__":
    unittest.main()
