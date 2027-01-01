"""주간 사용량 기록(ISSUE-292) — 임시 폴더만 쓴다."""
import json
from datetime import datetime

import pytest

import weekly_usage as wu

NOW = datetime(2027, 1, 1, 9, 36)
BAN = "주간 한도의 77%를 사용했습니다"
LIMIT = "주간 메시지 한도에 도달했습니다. 한도는 1월 3일 오전 10:00에 초기화됩니다."


@pytest.fixture(autouse=True)
def _fresh_cache():
    wu._last_seen.clear()


@pytest.mark.parametrize("line", [BAN, BAN + ".", "답을 마쳤습니다. 오후 8:28 " + BAN, BAN + " · 업그레이드"])
def test_banner_line_is_read(line):
    assert wu.parse(f"앞 답\n{line}\nClaude는 AI이며 실수할 수 있습니다", now=NOW) == (77, None)


@pytest.mark.parametrize("line", [
    f"「{BAN}」가 뜰 때가 있습니다", f"> {BAN}", f'"{BAN}"', BAN + "가 뜬다", f"화면에 {BAN} 라고 나옵니다",
    "- 주간 메시지 한도에 도달했습니다. 한도는 1월 3일 오전 10:00에 초기화됩니다.",
    "168 은 주간 한도에 도달해 1월 3일 오전 10:00에 풀립니다",
    "세션 한도의 90%를 사용했습니다", "5시간 한도의 91%를 사용했습니다",
])
def test_quoted_or_other_limit_is_not_read(line):
    assert wu.parse(f"앞 답\n{line}\n끝", now=NOW) is None


def test_limit_banner_gives_100_and_reset():
    assert wu.parse(LIMIT, now=NOW) == (100, datetime(2027, 1, 3, 10))
    assert wu.parse("", pause_line="업그레이드하고 계속 채팅하기 " + LIMIT, now=NOW) == (100, datetime(2027, 1, 3, 10))
    wrapped = "주간 메시지 한도에 도달했습니다.\n한도는 1월 3일 오전 10:00에 초기화됩니다."
    assert wu.parse(wrapped, now=NOW) == (100, datetime(2027, 1, 3, 10))


def test_year_end_dates():
    assert wu.parse(LIMIT, now=datetime(2026, 12, 30, 12)) == (100, datetime(2027, 1, 3, 10))
    old = "주간 메시지 한도에 도달했습니다. 한도는 12월 31일 오전 10:00에 초기화됩니다."
    assert wu.parse(old, now=NOW) is None   # 열어 둔 옛 창 — 다음 해 12월로 넘기지 않는다


def test_percent_dropped_after_reset_and_next_is_estimate():
    entry = {"pct": 100, "read_at": "2026-12-26T17:41", "reset": "2026-12-27T10:00"}
    v = wu.view(entry, NOW)
    assert v["pct"] is None and v["estimated"] and v["reset"] == datetime(2027, 1, 3, 10)
    assert wu.label(v) == "주간 모름 · 01-03 10:00 초기화(추정)"


def test_new_week_value_uses_estimated_reset(tmp_path):
    path = tmp_path / wu.FILE_NAME
    wu.record(path, "a", 100, datetime(2026, 12, 27, 10), datetime(2026, 12, 26, 17, 41))
    wu.record(path, "a", 77, None, NOW)
    v = wu.view(wu.load(path)["a"], NOW)
    assert wu.label(v) == "주간 23% 남음(01-01 09:36 읽음) · 01-03 10:00 초기화(추정)"


def test_stale_window_after_reset_is_ignored(tmp_path):
    path = tmp_path / wu.FILE_NAME
    wu.record(path, "a", 77, None, datetime(2026, 12, 20, 9))
    assert wu.record(path, "a", 77, None, NOW) is None   # 7일이 지났는데 똑같은 % — 옛 창
    assert wu.view(wu.load(path)["a"], NOW)["pct"] is None


def test_same_value_is_not_rewritten_and_lower_value_is_old_screen(tmp_path):
    path = tmp_path / wu.FILE_NAME
    assert wu.record(path, "a", 77, None, NOW)
    before = path.read_bytes()
    assert wu.record(path, "a", 77, None, datetime(2027, 1, 1, 12)) is None
    assert wu.record(path, "a", 50, None, datetime(2027, 1, 1, 12)) is None
    assert path.read_bytes() == before
    assert wu.record(path, "a", 80, None, datetime(2027, 1, 1, 12))["pct"] == 80


def test_two_pcs_newer_read_wins(tmp_path):
    path = tmp_path / wu.FILE_NAME
    wu.record(path, "a", 80, None, datetime(2027, 1, 1, 12))
    assert wu.record(path, "a", 90, None, NOW) is None   # 더 옛 시각에 읽은 것은 못 덮는다
    (tmp_path / "weekly_usage-PC2.json").write_text(json.dumps({
        "a": {"pct": 91, "read_at": "2027-01-01T13:00", "reset": "2027-01-03T10:00"},
        "b": {"pct": 10, "read_at": "2027-01-01T08:00", "reset": None}}), encoding="utf-8")
    data = wu.load(path)
    assert (data["a"]["pct"], data["a"]["reset"]) == (91, "2027-01-03T10:00")
    assert data["b"]["pct"] == 10


def test_unreadable_file_is_not_overwritten_and_retried(tmp_path):
    pauses, path = tmp_path / "pauses.json", tmp_path / wu.FILE_NAME
    path.write_text("{쓰다 만", encoding="utf-8")
    result = {"text": BAN, "url": "claude.ai/chat/1"}
    assert wu.note(pauses, "a", result) is None and path.read_text(encoding="utf-8") == "{쓰다 만"
    path.write_text("{}", encoding="utf-8")
    assert wu.note(pauses, "a", result)["pct"] == 77


def test_note_stores_numbers_only_and_skips_other_sites(tmp_path):
    pauses = tmp_path / "pauses.json"
    assert wu.note(pauses, "a", {"text": BAN, "url": "https://example.com"}) is None
    assert wu.note(pauses, "a", {"text": "안내 없음", "url": "claude.ai/new"}) is None
    assert not (tmp_path / wu.FILE_NAME).exists()
    wu.note(pauses, "a", {"text": "비밀 대화 글\n" + BAN, "url": "claude.ai/chat/1"})
    saved = json.loads((tmp_path / wu.FILE_NAME).read_text(encoding="utf-8"))
    assert set(saved["a"]) == {"pct", "read_at", "reset"} and "비밀" not in json.dumps(saved, ensure_ascii=False)


def test_left_if_soon():
    def left(pct, reset):
        return wu.left_if_soon(wu.view({"pct": pct, "read_at": "2027-01-01T09:00", "reset": reset}, NOW), NOW)
    assert left(23, "2027-01-03T09:00") == 77
    assert left(23, "2027-01-03T10:00") is None   # 48시간 넘음
    assert left(100, "2027-01-02T10:00") is None
    assert left(23, None) is None
    assert wu.label(wu.view(None, NOW)) == "주간 모름"


def test_manager_passes_read_text_to_weekly_record(tmp_path, monkeypatch, request):
    """매니저 on_texts 가 읽은 글을 pauses.json 옆 파일에 적는다 — 윈도우에서만(PySide6·pywin32)."""
    pytest.importorskip("PySide6")
    pytest.importorskip("win32api")
    import chrome_profiles as cp
    from test_chrome_profiles_ui import _make_manager
    request.getfixturevalue("qapp")
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {701: {"key": "Profile 1", "folder": "Profile 1", "browser": "chrome", "item": cp.QListWidgetItem(),
                             "watch": False, "last_change": 0.0, "alerted": False, "last_read": 0.0,
                             "text_watch": set(), "text_seen": set()}}
        mgr.note_spent = lambda _hwnd: None
        mgr.notify = lambda *args, **kwargs: None
        mgr.on_texts({701: {"text": "답\n" + BAN, "pause_line": None, "url": "https://claude.ai/chat/1"}})
        saved = wu.load(mgr.pause_path.with_name(wu.FILE_NAME))
        assert saved[mgr.sid("Profile 1")]["pct"] == 77
    finally:
        mgr.close()
