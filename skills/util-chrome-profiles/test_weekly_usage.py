"""주간 사용량 기록(ISSUE-292) — 임시 폴더만 쓴다."""
import json
from datetime import datetime
from itertools import permutations

import pytest

import weekly_usage as wu

NOW = datetime(2027, 1, 1, 9, 36)
BAN = "주간 한도의 77%를 사용했습니다"
LIMIT = "주간 메시지 한도에 도달했습니다. 한도는 1월 3일 오전 10:00에 초기화됩니다."
ME = "acct:a@x"


@pytest.fixture(autouse=True)
def _fresh_cache():
    wu._last_seen.clear()
    wu._unreadable.clear()


@pytest.mark.parametrize("line", [BAN, BAN + ".", "오후 8:28 " + BAN, "12월 31일 오후 8:28 " + BAN, BAN + " · 업그레이드"])
def test_banner_line_is_read(line):
    assert wu.parse(f"앞 답\n{line}\nClaude는 AI이며 실수할 수 있습니다", now=NOW) == (77, None)


@pytest.mark.parametrize("line", [
    f"「{BAN}」가 뜰 때가 있습니다", f"> {BAN}", f'"{BAN}"', BAN + "가 뜬다", f"화면에 {BAN} 라고 나옵니다",
    "- 주간 메시지 한도에 도달했습니다. 한도는 1월 3일 오전 10:00에 초기화됩니다.",
    "168 은 주간 한도에 도달해 1월 3일 오전 10:00에 풀립니다",
    "세션 한도의 90%를 사용했습니다", "5시간 한도의 91%를 사용했습니다",
    # PR #363 검토 댓글(claude-web-195) 1번 표
    f"{BAN} 문구가 뜨면 초기화 날짜도 적기", f"{BAN} 라고 뜨는데 언제 초기화돼?", f"{BAN} 업그레이드 화면은 열지 않는다",
    f"- 예: 오후 8:28 {BAN}", "> 화면 글: 오후 8:28 주간 한도의 99%를 사용했습니다",
    "주간 한도에 도달했습니다 라는 안내가 뜬 168 계정은 1월 3일 오전 10:00에 풀립니다",
    "답을 마쳤습니다. 오후 8:28 " + BAN,   # 앞에 다른 말 — 애매하면 안 적는다
    LIMIT + " 라고 뜨면 알려 줘",
])
def test_quoted_or_other_limit_is_not_read(line):
    assert wu.parse(f"앞 답\n{line}\n끝", now=NOW) is None


def test_banner_with_reset_notice():
    assert wu.parse(BAN + " · 1월 3일 오전 10:00에 초기화됩니다", now=NOW) == (77, datetime(2027, 1, 3, 10))


def test_limit_banner_gives_100_and_reset():
    real = ("주간 메시지 한도에 도달했습니다. 한도는 1월 3일 오전 10:00에 초기화되며, 또는 업그레이드하여 "
            "더 높은 한도를 이용하실 수 있습니다.")
    assert wu.parse(real, now=NOW) == (100, datetime(2027, 1, 3, 10))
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


def test_same_value_is_not_rewritten_and_lower_value_is_ignored(tmp_path):
    path = tmp_path / wu.FILE_NAME
    assert wu.record(path, "a", 77, None, NOW)
    before = path.read_bytes()
    assert wu.record(path, "a", 77, None, datetime(2027, 1, 1, 12)) is None
    assert wu.record(path, "a", 50, None, datetime(2027, 1, 1, 12)) is None
    assert path.read_bytes() == before
    assert wu.record(path, "a", 80, None, datetime(2027, 1, 1, 12))["pct"] == 80


def test_lower_value_never_replaces_high_in_same_week(tmp_path):
    path = tmp_path / wu.FILE_NAME
    wu.record(path, "a", 91, None, datetime(2027, 1, 1, 9))
    for hour in (10, 11, 20):   # 안 고쳐진 옛 창만 남아 여러 번 읽혀도
        assert wu.record(path, "a", 50, None, datetime(2027, 1, 1, hour)) is None
    assert wu.load(path)["a"]["pct"] == 91


@pytest.mark.parametrize("entries, want", [
    ([(99, "2027-01-01T11:00"), (70, "2027-01-03T12:00"), (45, "2027-01-02T12:00")], 99),
    ([(91, "2026-12-20T09:00"), (30, "2026-12-29T09:00"), (60, "2027-01-01T09:00")], 60),
    ([(77, "2026-12-20T09:00"), (77, "2027-01-01T09:00"), (50, "2027-01-01T10:00")], 50),
])
def test_three_files_give_same_result_in_any_order(tmp_path, entries, want):
    names = [wu.FILE_NAME, "weekly_usage-PC2.json", "weekly_usage-PC3.json"]
    results = []
    for i, order in enumerate(permutations(entries)):
        folder = tmp_path / str(i)
        folder.mkdir()
        for name, (pct, read_at) in zip(names, order):
            (folder / name).write_text(json.dumps({"a": {"pct": pct, "read_at": read_at, "reset": None}}), encoding="utf-8")
        results.append(wu.load(folder / wu.FILE_NAME)["a"])
    assert all(r == results[0] for r in results)
    assert results[0]["pct"] == want


@pytest.mark.parametrize("second_pct, second_at, want", [
    (95, "2027-01-01T13:00", 95), (50, "2027-01-01T13:00", 91), (95, "2027-01-01T08:00", 95),
])
def test_two_pcs_same_week_keeps_higher(tmp_path, second_pct, second_at, want):
    path = tmp_path / wu.FILE_NAME
    wu.record(path, "a", 91, datetime(2027, 1, 3, 10), datetime(2027, 1, 1, 9))
    (tmp_path / "weekly_usage-PC2.json").write_text(json.dumps({
        "a": {"pct": second_pct, "read_at": second_at, "reset": None},
        "b": {"pct": 10, "read_at": "2027-01-01T08:00", "reset": None}}), encoding="utf-8")
    data = wu.load(path)
    assert (data["a"]["pct"], data["a"]["reset"]) == (want, "2027-01-03T10:00")
    assert data["b"]["pct"] == 10


def test_unreadable_file_is_not_overwritten_logged_once_and_retried(tmp_path):
    pauses, path = tmp_path / "pauses.json", tmp_path / wu.FILE_NAME
    path.write_text("{쓰다 만", encoding="utf-8")
    result, logs = {"text": BAN, "url": "claude.ai/chat/1"}, []
    for _ in range(3):
        assert wu.note(pauses, ME, result, log=lambda title, lines: logs.append(title)) is None
    assert path.read_text(encoding="utf-8") == "{쓰다 만" and len(logs) == 1
    path.write_text("{}", encoding="utf-8")
    assert wu.note(pauses, ME, result)["pct"] == 77


@pytest.mark.parametrize("url", ["", None, "https://example.com", "https://www.google.com/search?q=claude.ai",
                                 "https://claude.ai.example.com/x", "https://evil.com/claude.ai",
                                 "claude.ai@evil.com/x"])
def test_other_or_unknown_address_is_not_written(tmp_path, url):
    assert wu.note(tmp_path / "pauses.json", ME, {"text": BAN, "url": url}) is None
    assert not (tmp_path / wu.FILE_NAME).exists()


@pytest.mark.parametrize("key", ["Profile 1", "Default", "edge:Profile 1", "@other", "memo:1"])
def test_profile_without_known_email_is_not_written(tmp_path, key):
    assert wu.note(tmp_path / "pauses.json", key, {"text": BAN, "url": "claude.ai/new"}) is None
    assert not (tmp_path / wu.FILE_NAME).exists()


def test_edge_account_is_written(tmp_path):
    assert wu.note(tmp_path / "pauses.json", "edge:acct:a@x", {"text": BAN, "url": "claude.ai/new"})["pct"] == 77


def test_note_stores_numbers_only(tmp_path):
    pauses = tmp_path / "pauses.json"
    assert wu.note(pauses, ME, {"text": "안내 없음", "url": "claude.ai/new"}) is None
    assert not (tmp_path / wu.FILE_NAME).exists()
    wu.note(pauses, ME, {"text": "비밀 대화 글\n" + BAN, "url": "https://claude.ai/chat/1"})
    saved = json.loads((tmp_path / wu.FILE_NAME).read_text(encoding="utf-8"))
    assert set(saved[ME]) == {"pct", "read_at", "reset"} and "비밀" not in json.dumps(saved, ensure_ascii=False)


@pytest.mark.parametrize("line", [   # 이 PC 기록의 5시간 안내(글자 그대로) — 주간으로 적지 않는다
    "5시간 사용량 제한의 90% 이상 사용됨 · 오전 12:30에 초기화업그레이드",
    "5시간 사용량 제한의 90% 이상 사용됨 · 오전 2:20에 초기화",
    "오후 8:385시간 사용량 제한의 90% 이상 사용됨 · 오전 1:10에 초기화",
])
def test_five_hour_banner_is_not_weekly(line):
    assert wu.parse(f"주간 계획 답\n{line}", pause_line=line, now=NOW) is None


# 추정한 주간 꼴 — 진짜 글은 못 봄
WEEK_LEAST = "주간 사용량 제한의 90% 이상 사용됨 · 1월 3일 오전 10:00에 초기화"


@pytest.mark.parametrize("line", [WEEK_LEAST, WEEK_LEAST + "업그레이드", "오후 8:38" + WEEK_LEAST])
def test_guessed_weekly_least_banner(line):
    assert wu.parse(line, now=NOW) == (90, datetime(2027, 1, 3, 10), True)


def test_guessed_banner_without_date_or_not_whole_line(tmp_path):
    clock = "주간 사용량 제한의 90% 이상 사용됨 · 오전 2:20에 초기화"
    assert wu.parse(clock, now=NOW) == (90, None, True)
    for line in (clock + " 라고 뜨면", "- " + clock, "주간 사용량 제한의 90% 이상 사용됨"):
        assert wu.parse(line, now=NOW) is None
    assert wu.parse(WEEK_LEAST, now=datetime(2027, 1, 4)) is None   # 적힌 날짜가 지난 옛 안내


def test_least_value_is_shown_as_upper_bound(tmp_path):
    assert wu.note(tmp_path / "pauses.json", ME, {"text": WEEK_LEAST, "url": "claude.ai/new"}, now=NOW)["least"]
    v = wu.view(wu.load(tmp_path / wu.FILE_NAME)[ME], NOW)
    assert wu.label(v) == "주간 10% 이하 남음(01-01 09:36 읽음) · 01-03 10:00 초기화"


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
        read = {701: {"text": "답\n" + BAN, "pause_line": None, "url": "https://claude.ai/chat/1"}}
        weekly_path = mgr.pause_path.with_name(wu.FILE_NAME)
        mgr.sid = lambda key: key   # 이메일을 모르는 프로필
        mgr.on_texts(read)
        assert not weekly_path.exists()
        mgr.sid = lambda key: "acct:a@x"
        mgr.on_texts(read)
        assert wu.load(weekly_path)["acct:a@x"]["pct"] == 77
    finally:
        mgr.close()
