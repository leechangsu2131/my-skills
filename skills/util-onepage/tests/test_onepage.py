import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "onepage.py"
spec = importlib.util.spec_from_file_location("onepage", SCRIPT)
onepage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(onepage)


class OnepageTests(unittest.TestCase):
    def test_all_sections_sample(self):
        page, warns = onepage.build((SCRIPT.parent / "sample.md").read_text(encoding="utf-8"))
        self.assertEqual(warns, [])
        for x in ('class="flow"', 'class="number"', 'class="bars"', '<table>', 'class="choices"', 'data-l="영상"', '그림이 없음'):
            self.assertIn(x, page)

    def test_fenced_bom_crlf_and_first_title_after_intro(self):
        page, _ = onepage.build('\ufeff안내\r\n```markdown\r\n# 제목\r\n본문\r\n```')
        self.assertIn('<h1>제목</h1>', page)
        self.assertIn('안내', page)
        self.assertNotIn('```markdown', page)

    def test_headingless_title(self):
        page, _ = onepage.build('제목 줄\n내용 줄')
        self.assertIn('<h1>제목 줄</h1>', page)
        self.assertIn('내용 줄', page)

    def test_invalid_sections_warn_and_keep_content(self):
        text = '# 제목\n\n## 막대: 이상한 값\n- A | 많음\n설명 유지\n\n## 흐름: 빈 그림\n문장도 남음'
        page, warnings = onepage.build(text)
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all(w.startswith("주의: '") and '절을 글로 보여 줌 —' in w for w in warnings))
        self.assertIn('많음', page); self.assertIn('설명 유지', page); self.assertIn('문장도 남음', page)

    def test_escape_script_javascript_and_quote_choice(self):
        page, _ = onepage.build('# 제목\n\n## 고르기: go\n- (추천) A "B" <script>alert(1)</script> | 선택\n\n## 표: 링크\n| 이름 | 주소 |\n|---|---|\n| x | [나쁜](javascript:alert(1)) |')
        self.assertNotIn('<script>alert(1)</script>', page)
        self.assertNotIn('href="javascript:', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertIn('A &quot;B&quot;', page)
        self.assertIn('text=b.dataset.choice', page)

    def test_bar_number_shapes(self):
        for value in ('4.2', '1,234', '35%', '4.2개'):
            page, warnings = onepage.build('# 제목\n\n## 막대: 수치\n- 항목 | ' + value)
            self.assertFalse(warnings, value); self.assertIn('>' + value + '</b>', page)

    def test_bar_zero_negative_and_percent_scale(self):
        page, _ = onepage.build('# 제목\n\n## 막대: 비율\n- A | 35%\n- B | 70%')
        self.assertIn('width:35.000%', page)
        self.assertIn('width:70.000%', page)
        _, warnings = onepage.build('# 제목\n\n## 막대: 음수\n- A | -2')
        self.assertTrue(warnings)

    def test_choices_and_flow_marker_semantics(self):
        page, _ = onepage.build('# 제목\n\n## 흐름: 단계\n- [사람] 계획 | 목적\n- [AI] 생성 | 결과\n- [빈곳] 누락 | 비어 있음\n\n## 고르기: 선택\n- (추천) 첫째 | 설명')
        for x in ('class="me"', 'class="hole"', '추천', '이걸로 답하기', 'navigator.clipboard', 'i.select()'):
            self.assertIn(x, page)

    def test_status_words(self):
        for word, cls in [('완료','ok'), ('없음','bad'), ('대기','pending')]:
            page, _ = onepage.build(f'# 제목\n\n## 표: 상태\n| 상태 |\n|---|\n| {word} |')
            self.assertIn('class="' + cls + '"', page)

    def test_cp949_stdin(self):
        import os
        p = subprocess.run([sys.executable, str(SCRIPT), '-'], input='한글 제목'.encode('cp949'), capture_output=True, env={**os.environ, 'PYTHONIOENCODING':'utf-8'})
        self.assertEqual(p.returncode, 0, p.stderr.decode(errors='replace'))
        out = Path(p.stdout.decode('utf-8').strip())
        try: self.assertIn('한글 제목', out.read_text(encoding='utf-8'))
        finally: out.unlink(missing_ok=True)

    def test_bad_filename_chars_and_plain_only(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, str(SCRIPT), '-', '--out', str(Path(d)/'test.html')], input='# A<>:"/\\|?* .\n보통 글', text=True, encoding='utf-8', capture_output=True, env={**os.environ, 'PYTHONIOENCODING':'utf-8'})
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn('보통 글', Path(p.stdout.strip()).read_text(encoding='utf-8'))

    def test_empty_input_exit_one(self):
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, str(SCRIPT), '-', '--out', str(Path(d)/'x.html')], input=b' ', capture_output=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn('빈 글', p.stderr.decode('utf-8'))


if __name__ == '__main__':
    unittest.main()


def _page(md):
    return onepage.build(md)[0].split("<main>")[1]


def test_empty_flow_cell_adds_no_words():
    assert "그림이 없음" not in _page("# 제목\n## 흐름: 일\n- [빈곳] 확인 | 담당이 없음")


def test_plain_section_keeps_tables_lists_and_code():
    page = _page("# 제목\n## 보통\n| 가 | 나 |\n|---|---|\n| 1 | 2 |\n\n- 하나\n- 둘\n\n3. 셋\n\n```\na < b\n```")
    assert "<table>" in page and "<li>하나</li>" in page and '<ol start="3">' in page and "a &lt; b" in page


def test_nothing_disappears_from_kind_sections():
    page = _page("# 제목\n## 표: 셈\n| 가 |\n|---|\n| 1 | 넘친칸 |\n- 덧붙임\n## 흐름: 일\n- 가\n| 표 | 줄 |")
    assert "넘친칸" in page and "덧붙임" in page and "줄" in page


def test_web_ai_label_and_greeting_with_fence():
    assert "Markdown" not in _page("Markdown\n# 제목\n글")
    page = _page("네, 만들었습니다.\n```markdown\n# 제목\n글\n```\n더 필요하면 말씀하세요.")
    assert "```" not in page and "<h1>제목</h1>" in page and "네, 만들었습니다." in page and "더 필요하면" in page


def test_bar_units():
    page, warnings = onepage.build("# 제목\n## 막대: 시간\n- 가 | 4.2시간\n- 나 | 3시간")
    assert not warnings and "4.2시간" in page


def test_mixed_bar_units_become_text():
    page, warnings = onepage.build("# 제목\n## 막대: 값\n- 가 | 4.2\n- 나 | 35%")
    assert warnings and "35%" in page and "barrow" not in page.split("<main>")[1]
