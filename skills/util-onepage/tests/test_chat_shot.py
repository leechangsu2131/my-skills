"""chat_shot.py 단위·통합 시험 (가짜 대화 기록만 사용)."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "chat_shot.py"
spec = importlib.util.spec_from_file_location("chat_shot", SCRIPT)
chat_shot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chat_shot)


def _write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(r, ensure_ascii=False) for r in records]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _sample_records() -> list[dict]:
    return [
        # 이어받기 요약 -> 제외
        {
            "type": "user",
            "timestamp": "2026-12-14T01:00:00Z",
            "isCompactSummary": True,
            "message": {"content": "이전 대화를 이어서 진행합니다."},
        },
        # 영문 이어받기 요약 -> 제외
        {
            "type": "user",
            "timestamp": "2026-12-14T01:01:00Z",
            "message": {"content": "This session is being continued from a previous conversation."},
        },
        # 자동 태그들 -> 제외
        {
            "type": "user",
            "timestamp": "2026-12-14T01:02:00Z",
            "message": {"content": "<task-notification><status>completed</status></task-notification>"},
        },
        {
            "type": "user",
            "timestamp": "2026-12-14T01:03:00Z",
            "message": {"content": [{"type": "text", "text": "<system-reminder>자동 알림</system-reminder>"}]},
        },
        {
            "type": "user",
            "timestamp": "2026-12-14T01:04:00Z",
            "message": {"content": "<ide_opened_file>sample.py</ide_opened_file>"},
        },
        # 도구 결과만 있는 user -> 제외
        {
            "type": "user",
            "timestamp": "2026-12-14T01:05:00Z",
            "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "사전 결과"}]},
        },
        # 진짜 #1 선생님 말 (앞에 ide 태그가 같이 있어도 사람 말은 남김)
        {
            "type": "user",
            "timestamp": "2026-12-14T02:08:53.024Z",
            "message": {
                "content": [
                    {"type": "text", "text": "<ide_selection>ignore</ide_selection>"},
                    {"type": "text", "text": "앞 인사말입니다. 가운데 연습 페이지를 만들어 볼까요? 뒷 문장입니다."},
                ]
            },
        },
        # 도구 호출만 있는 assistant -> 제외
        {
            "type": "assistant",
            "timestamp": "2026-12-14T02:10:00Z",
            "message": {"content": [{"type": "tool_use", "id": "u1", "name": "Read", "input": {}}]},
        },
        # 진짜 #2 Claude 답
        {
            "type": "assistant",
            "timestamp": "2026-12-14T02:12:29.288Z",
            "message": {
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "지금 작업 중이에요.\n"
                            "- **자료 확인:** 임시 폴더의 `guide.pdf`가 단원 자료(10쪽)인 것을 확인했어요.\n"
                            "- **할 일:** 계정 정보는 뺍니다.\n"
                            "- **목록 반영:** **T999 「연습 페이지」**를 올렸어요.\n"
                            "끝."
                        ),
                    }
                ]
            },
        },
        # #3 민감 정보 테스트용 말
        {
            "type": "user",
            "timestamp": "2026-12-14T02:20:00Z",
            "message": {
                "content": (
                    "이메일은 sample@example.com 이고 "
                    "전화는 010-1234-5678 이며 "
                    r"경로는 C:\Users\demo\secret.txt 입니다."
                )
            },
        },
    ]


class ChatShotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name) / "projects"
        self.conv = self.proj / "proj-a" / "abc12345-0000-0000-0000-000000000000.jsonl"
        _write_jsonl(self.conv, _sample_records())

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_filters_auto_and_tool_records(self):
        msgs = chat_shot.load_messages(self.conv)
        self.assertEqual(len(msgs), 3)
        self.assertEqual([m["num"] for m in msgs], [1, 2, 3])
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "user"])
        self.assertEqual(chat_shot.fmt_kst(msgs[0]["ts"]), "2026. 12. 14. 11:08")
        self.assertNotIn("자동 알림", msgs[0]["text"])
        self.assertNotIn("ignore", msgs[0]["text"])

    def test_find_matches_exact_num_and_excludes_tool_results(self):
        hits = chat_shot.find_hits("연습 페이지", self.proj)
        self.assertEqual([h["num"] for h in hits], [1, 2])
        # 도구 결과에만 들어 있는 낱말은 나오면 안 된다.
        self.assertEqual(chat_shot.find_hits("사전 결과", self.proj), [])

    def test_find_days_filter(self):
        # 2026-12-14 기록은 --days 1 로는 현재 시점에 따라 거를 수 있게 mtime 기준 검증
        old_conv = self.proj / "proj-old" / "old00000-0000-0000-0000-000000000000.jsonl"
        old_ts = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=10)).isoformat()
        _write_jsonl(old_conv, [{"type": "user", "timestamp": old_ts, "message": {"content": "오래된 낱말"}}])
        old_epoch = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=10)).timestamp()
        import os
        os.utime(old_conv, (old_epoch, old_epoch))
        self.assertEqual(chat_shot.find_hits("오래된 낱말", self.proj, days=3), [])
        self.assertEqual(len(chat_shot.find_hits("오래된 낱말", self.proj, days=30)), 1)

    def test_slice_auto_ellipsis_and_merge_same_message(self):
        msgs = chat_shot.load_messages(self.conv)
        bubbles = chat_shot.build_bubbles(msgs, [
            "1:가운데 연습~볼까요?",
            "2:**자료 확인:**",
            "2:단원 자료(10쪽)~확인했어요.",
            "2:**목록 반영:**~올렸어요.",
        ])
        self.assertEqual(len(bubbles), 2)
        b0_kinds = [s["kind"] for s in bubbles[0]["segments"]]
        self.assertEqual(b0_kinds, ["ellipsis", "text", "ellipsis"])
        self.assertEqual(bubbles[0]["verbatim_parts"], ["가운데 연습 페이지를 만들어 볼까요?"])

        b1 = bubbles[1]
        self.assertEqual(b1["verbatim_parts"], [
            "**자료 확인:**",
            "단원 자료(10쪽)인 것을 확인했어요.",
            "**목록 반영:** **T999 「연습 페이지」**를 올렸어요.",
        ])
        ell_segs = [s for s in b1["segments"] if s["kind"] == "ellipsis"]
        self.assertEqual(len(ell_segs), 4)  # 앞, 같은 줄 사이, 줄바꿈 사이, 뒤
        self.assertFalse(ell_segs[1]["newline"])
        self.assertTrue(ell_segs[2]["newline"])

    def test_missing_marker_errors_without_png(self):
        out = Path(self.tmp.name) / "nope.png"
        p = subprocess.run(
            [sys.executable, str(SCRIPT), "shot", str(self.conv), "--pick", "1:없는낱말~볼까요?", "--out", str(out)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("찾지 못했습니다", p.stderr)
        self.assertFalse(out.exists())

    def test_out_of_order_or_duplicate_slices_error(self):
        msgs = chat_shot.load_messages(self.conv)
        with self.assertRaises(ValueError):
            chat_shot.build_bubbles(msgs, ["2:**목록 반영:**~올렸어요.", "2:**자료 확인:**"])

    def test_sensitive_info_blocks_png(self):
        cases = [
            ("3:sample@example.com", "이메일"),
            ("3:010-1234-5678", "전화번호"),
            (r"3:C:\Users\demo\secret.txt", "사용자 경로"),
        ]
        for pick, label in cases:
            out = Path(self.tmp.name) / "blocked.png"
            p = subprocess.run(
                [sys.executable, str(SCRIPT), "shot", str(self.conv), "--pick", pick, "--out", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(p.returncode, 0, pick)
            self.assertIn(label, p.stderr, pick)
            self.assertFalse(out.exists(), pick)

    def test_render_wide_png_and_resolve_by_id(self):
        out = Path(self.tmp.name) / "wide.png"
        p = subprocess.run(
            [
                sys.executable, str(SCRIPT), "shot", "abc12345",
                "--projects-dir", str(self.proj),
                "--pick", "1:가운데 연습~볼까요?",
                "--pick", "2:**자료 확인:**",
                "--pick", "2:단원 자료(10쪽)~확인했어요.",
                "--pick", "2:**목록 반영:**~올렸어요.",
                "--ratio", "7.0",
                "--width", "2100",
                "--out", str(out),
            ],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(out.is_file())
        self.assertGreater(out.stat().st_size, 5000)
        self.assertIn("2100x300px", p.stdout)
        self.assertIn("기록 대조 통과", p.stdout)
        self.assertIn("나란히", p.stdout)

    def test_html_header_format_and_no_fake_chrome(self):
        msgs = chat_shot.load_messages(self.conv)
        bubbles = chat_shot.build_bubbles(msgs, ["1:가운데 연습~볼까요?", "2:**자료 확인:**"])
        page, w, h, side = chat_shot.build_html(bubbles, ratio=7.0, width=2100)
        self.assertTrue(side)
        self.assertEqual((w, h), (2100, 300))
        self.assertIn("Claude Code 대화 기록 · 2026. 12. 14. 11:08", page)
        self.assertIn("Malgun Gothic", page)
        self.assertNotIn("traffic", page.lower())
        self.assertNotIn("<svg", page.lower())


if __name__ == "__main__":
    unittest.main()
