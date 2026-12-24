"""tools/fix_context.py — 이슈 '종류'로 비슷한 요구가 몇 번째인지(교사 승인 2026-12-25)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import fix_context as fc


def _skill(tmp_path, monkeypatch, count):
    d = tmp_path / "skills" / "demo"
    d.mkdir(parents=True)
    body = "".join(f"### ISSUE-{n:03d}: 일 {n} (2026-12-2{n})\n- **상태**: 🟢\n- **종류**: 권한\n\n" for n in range(1, count + 1))
    (d / "ISSUES.md").write_text(body + "### ISSUE-009: 딴 일 (2026-12-20)\n- **상태**: 🟢\n- **종류**: 없음\n", encoding="utf-8")
    monkeypatch.setattr(fc, "ROOT", tmp_path)
    monkeypatch.setattr(fc, "recent_commits", lambda *a: [])
    monkeypatch.setattr(fc, "confirm_results", lambda *a: {})


def test_third_of_same_kind_asks_for_root_fix(tmp_path, monkeypatch):
    _skill(tmp_path, monkeypatch, 2)
    out = fc.build("demo", [], [2], 14)          # 이슈 번호만 줘도 그 종류를 알아냄
    assert "2번, 이번에 고치면 3번째: 001 · 002" in out and "뿌리를 고친다" in out


def test_second_of_same_kind_is_not_warned(tmp_path, monkeypatch):
    _skill(tmp_path, monkeypatch, 1)
    out = fc.build("demo", [], [], 14, ["권한"])
    assert "이번에 고치면 2번째" in out and "뿌리" not in out


def test_none_kind_is_not_counted_and_unknown_kind_lists_known(tmp_path, monkeypatch):
    _skill(tmp_path, monkeypatch, 1)
    assert fc.kinds_of(fc.parse_issues("demo")) == {"권한": [1]}
    assert "있는 종류: 권한" in fc.build("demo", [], [], 14, ["없는것"])
    assert "비슷한 요구" not in fc.build("demo", [], [9], 14)
