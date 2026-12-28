"""ISSUE-286: 총괄이 받아서 끝낸 일은 '이어서'가 나가는 어느 길에서도 다시 시키지 않는다.

진짜 Manager 와 진짜 대화 저장소(chat_text.save_batch 가 만든 sqlite)로 돈다. 대역은 창을 열고 글을 보내는 맨 끝뿐이다.
"""
import time
from datetime import datetime, timedelta

import pytest

import chat_text
import chrome_profiles as cp
import closed_work as cw
import config_merge
import state_log
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401

TAIL = " 끝나면 ㄱ 표만 답으로 적고 멈춰 주세요. 메시지 접힘 "
FIRST = {   # 실제로 맡긴 글(12-28)
    "169": "투자 T40-1가, 옛 회사들이 성숙기에 몇 해 머물렀는지 세는 일을 맡아 주세요.",
    "1427": "투자 T40-1가, 옛 회사들이 성숙기에 몇 해 머물렀는지 세는 일을 이어받아 주세요. 앞 작업자 둘(169, 181)이 회사 셋까지 마치고 사용량이 떨어졌어요.",
    "171": "투자 T40-1나, 옛 회사들이 성숙기에 몇 해 머물렀는지 세는 일을 이어받아 주세요. 앞 작업자(182)가 회사 셋을 마치고 사용량이 떨어졌어요.",
    "182": "투자 T40-1나, 옛 회사들이 성숙기에 몇 해 머물렀는지 세는 일을 맡아 주세요.",
    "172": "투자 T39-14, 구글 설계 두 벌을 하나로 합쳐 주세요.",
    "191": "투자 T40-7, 브로드컴 노트를 검사해 주세요.",
}
NAMES = list(FIRST)
CLOSING = ("확인 끝났습니다. T40-1 은 받아서 쓰고 있습니다. 더 이어서 할 것은 없습니다. 새 일을 맡기셔도 됩니다. 아래 두 줄만 답해 줘: "
           "확인 끝 — T40-1 마침. [할 일] 없음")


def sid_of(n):
    return f"acct:{n}@example.com"


def key_of(n):
    return f"Profile {NAMES.index(n) + 1}"


def url_of(n):
    return f"https://claude.ai/chat/{NAMES.index(n) + 1:08d}-0000-0000-0000-000000000000"


def say(n, *texts, url=None):
    chat_text.save_batch([{"sid": sid_of(n), "url": url or url_of(n), "title": "t",
                           "messages": [{"who": "나", "text": t} for t in texts]}], chat_text.DB_PATH)


def unlock(m, *names, minutes=-5):
    """소진 기록 — minutes 가 음수면 이미 풀림."""
    now = datetime.now()
    for n in names:
        m.cfg.setdefault("closed_states", {})[sid_of(n)] = {
            "state": "interrupted", "at": (now - timedelta(minutes=60)).isoformat(timespec="minutes"),
            "resume": (now + timedelta(minutes=minutes)).isoformat(timespec="minutes"), "title": "t", "url": url_of(n)}


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(chat_text, "DB_PATH", tmp_path / "chat.sqlite3")
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 120)
    (tmp_path / "state").mkdir()
    for n, text in FIRST.items():
        say(n, text + TAIL + "오후 6:59", "다음 12월 28일 오후 10:10")
    m = _make_manager(tmp_path, monkeypatch, profiles=lambda browser, _edge: {
        key_of(n): {"name": n, "folder": key_of(n), "browser": browser, "sid": sid_of(n)} for n in NAMES})
    monkeypatch.setattr(m, "group_of_key", lambda k: "옵시디언" if k == key_of("191") else "투자")
    m.cfg.setdefault("worker_names", {}).update({sid_of(n): n for n in NAMES})
    m.writer_role = True
    m.signals_seen = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **_kw: m.signals_seen.append((issue, text)))
    m.sent = []   # 실제로 이어 가려고 연 계정
    monkeypatch.setattr(m, "resume_accounts", lambda items, *a, **kw: m.sent.extend(k for k, _u in items))
    monkeypatch.setattr(m, "continue_spent_open", lambda items, **kw: m.sent.extend(i[0] for i in items))
    monkeypatch.setattr(m, "open_fresh_chats", lambda keys, **kw: m.sent.extend(keys))
    yield m
    m.close()


def work_done(m, qapp, number, group="투자", **opts):  # noqa: F811
    seq = m._dashboard_seq
    m._dashboard_work_done({"group": group, "number": number, **opts})
    end = time.monotonic() + 5
    while m._dashboard_seq == seq and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    return m.dashboard_log[-1]["text"]


THREE = {"only": "1427,171,182"}


def close_three(m, qapp):  # noqa: F811
    text = work_done(m, qapp, "T40-1", **THREE)
    assert text == "닫음 3개 — 1427 T40-1가 · 171 T40-1나 · 182 T40-1나"


WAYS = {
    "저절로": lambda m: m._run_auto_resume(time.time()),
    "모두 이어서": lambda m: m.resume_spent(confirm=False),
    "세로줄": lambda m: m.resume_spent_from_band(),
    "하나씩": lambda m: m.start_one_by_one(confirm=False),
}


@pytest.fixture
def ways(monkeypatch, mgr):
    monkeypatch.setattr(mgr, "step_one_by_one", lambda: mgr.sent.extend(q[0] for q in mgr.one_by_one["queue"]))
    return WAYS


@pytest.mark.parametrize("way", WAYS)
def test_closed_before_unlock_is_never_resumed(mgr, qapp, ways, way):  # noqa: F811
    unlock(mgr, "1427", "171", "182", minutes=60)      # 08:40 에 풀림 — 미리 적는다
    close_three(mgr, qapp)
    assert mgr.spent_waiting(key_of("1427"))           # 풀릴 때까지는 그대로 멈춤
    unlock(mgr, "1427", "171", "182")
    before = dict(mgr.cfg["closed_states"][sid_of("1427")])
    assert mgr.spent_count() == 0
    assert mgr.cfg["closed_states"][sid_of("1427")] == before and 286 not in dict(mgr.signals_seen)   # 세기만 할 때는 안 바꿈
    ways[way](mgr)
    assert mgr.sent == []


@pytest.mark.parametrize("way", WAYS)
def test_only_the_open_one_goes_on(mgr, qapp, ways, way):  # noqa: F811
    unlock(mgr, "1427", "171", "182", "169")
    close_three(mgr, qapp)
    assert mgr.spent_count() == 1
    ways[way](mgr)
    assert mgr.sent == [key_of("169")]
    assert sorted(t for i, t in mgr.signals_seen if i == 286) == [
        "총괄이 끝낸 일이라 이어서 뺌: 1427 T40-1가", "총괄이 끝낸 일이라 이어서 뺌: 171 T40-1나", "총괄이 끝낸 일이라 이어서 뺌: 182 T40-1나"]


@pytest.mark.parametrize("new", ["홈페이지 T118 시험 재전송을 고쳐 주세요.", "투자 T41 검토해 줘", "삼성전자 배당 표로 정리해줘",
                                 "코닥 1984년만 한 번 더 찾아봐 오전 9:10"])
def test_new_work_in_the_same_chat_goes_on_without_restart(mgr, qapp, new):  # noqa: F811
    unlock(mgr, "1427")
    close_three(mgr, qapp)
    assert mgr.spent_count() == 0
    say("1427", new)
    assert mgr.spent_count() == 1
    say("1427", FIRST["1427"] + TAIL + "12월 28일 오후 6:59")   # 다음 날 다시 읽어 옛 글이 새 줄로 또 쌓여도
    mgr._run_auto_resume(time.time())
    assert mgr.sent == [key_of("1427")]


@pytest.mark.parametrize("later", ["다음 오전 3:48", "계속 오전 3:10", "다음 12월 29일 오전 8:41", "다음 어제 오후 10:10", "계속.",
                                   "다음 (그 사이 #316·!138 은 다른 창이 합쳤습니다. 남은 것만 이어서 해 주세요.) 오전 8:41",
                                   CLOSING, CLOSING + " 오전 8:41", FIRST["1427"] + TAIL + "12월 28일 오후 6:59",
                                   FIRST["1427"] + TAIL + "어제 오후 6:59"])
def test_stays_closed(mgr, qapp, later):  # noqa: F811
    unlock(mgr, "1427")
    close_three(mgr, qapp)
    say("1427", later)
    mgr._run_auto_resume(time.time())
    assert mgr.sent == []


def test_group_continue_word_is_not_new_work(mgr, qapp):  # noqa: F811
    mgr.cfg["group_prompts"] = {"투자": {"continue": "이어서 해 주세요."}}
    unlock(mgr, "1427")
    close_three(mgr, qapp)
    say("1427", "이어서 해 주세요. 오전 8:41")
    assert mgr.spent_count() == 0


def test_survives_restart_and_last_one_left_in_queue(mgr, qapp, tmp_path):  # noqa: F811
    unlock(mgr, "1427")
    close_three(mgr, qapp)
    assert cp.json.loads(cp.CONFIG.read_text(encoding="utf-8"))["work_closed"]
    mgr.__dict__.pop("_closed_work_cache", None)
    cp.atomic_file.write_text(state_log.state_dir() / "resume_waiting.json",
                              cp.json.dumps({"at": time.time(), "sids": [sid_of("1427")]}))
    mgr._resume_after_restart()
    assert mgr.sent == []


def test_teacher_picking_one_account_is_not_blocked(mgr, qapp):  # noqa: F811
    unlock(mgr, "1427", "171")
    close_three(mgr, qapp)
    mgr.resume_spent(confirm=False, only={key_of("1427")})
    assert mgr.sent == [key_of("1427")]


def test_newer_chat_of_the_account_goes_on(mgr, qapp):  # noqa: F811
    unlock(mgr, "1427")
    close_three(mgr, qapp)
    mgr.cfg["closed_states"][sid_of("1427")]["top"] = {"url": "https://claude.ai/chat/99999999-0000-0000-0000-000000000000"}
    mgr._run_auto_resume(time.time())
    assert mgr.sent == [key_of("1427")]


def test_continue_many_windows_skips_closed(mgr, qapp, monkeypatch):  # noqa: F811
    close_three(mgr, qapp)
    mgr.windows = {11: {"key": key_of("1427"), "folder": "x"}, 12: {"key": key_of("169"), "folder": "x"}, 13: {"key": key_of("171"), "folder": "x"}}
    monkeypatch.setattr(mgr, "target_windows", lambda t: ([11, 12, 13], "전체"))
    monkeypatch.setattr(cp, "page_url", lambda h: url_of({11: "1427", 12: "169", 13: "171"}[h]))
    seen = []
    monkeypatch.setattr(cp.QMessageBox, "question", lambda *a, **kw: seen.append(a[2]) or cp.QMessageBox.StandardButton.No)
    mgr.run_group_mode("continue")
    assert len(seen) == 1 and "창 1개" in seen[0]


def test_spent_window_waiting_for_an_answer_still_resumes(mgr, qapp):  # noqa: F811
    """소진으로 끊긴 열린 창은 '보낸 뒤 대기'로 읽힌다 — 끝난 일로 안 적었으면 전처럼 이어진다."""
    unlock(mgr, "169")
    mgr.windows, mgr.replies = {77: {"key": key_of("169")}}, {77: {"status": "보낸 뒤 대기"}}
    mgr._run_auto_resume(time.time())
    assert mgr.sent == [key_of("169")]


def test_work_done_picks_only_what_matches(mgr, qapp):  # noqa: F811
    assert work_done(mgr, qapp, "T40-1", dry_run=True) == "미리보기 4개 — 1427 T40-1가 · 169 T40-1가 · 171 T40-1나 · 182 T40-1나"
    assert not mgr.cfg.get("work_closed")
    assert work_done(mgr, qapp, "T40-1나") == "닫음 2개 — 171 T40-1나 · 182 T40-1나"
    assert work_done(mgr, qapp, "T40").startswith("닫음 0개")
    assert work_done(mgr, qapp, "T40-1", only="172") == "닫음 0개 / 안 닫음 1개 — 172: 지금은 다른 일(T39-14)"
    assert work_done(mgr, qapp, "T40-7") == "닫음 1개 — 191 T40-7"                       # 다른 그룹 계정: 글에 '투자 T40-7'
    assert work_done(mgr, qapp, "T40-7", group="홈페이지").startswith("닫음 0개 — 그런 그룹이 없음")
    assert work_done(mgr, qapp, "T40-7", only="191").startswith("닫음 1개")
    assert work_done(mgr, qapp, "마흔").startswith("닫음 0개 — 번호를 모르겠음")


def test_work_done_does_not_close_over_a_later_request_or_running_chat(mgr, qapp):  # noqa: F811
    say("1427", "삼성전자 배당 표로 정리해줘")
    assert "뒤에 다른 부탁이 있음 「삼성전자 배당 표로 정리해줘」" in work_done(mgr, qapp, "T40-1", only="1427")
    assert work_done(mgr, qapp, "T40-1", only="1427", force=True) == "닫음 1개 — 1427 T40-1가"
    mgr.windows, mgr.replies = {5: {"key": key_of("171")}}, {5: {"status": "답하는 중"}}
    assert work_done(mgr, qapp, "T40-1", only="171") == "닫음 0개 / 안 닫음 1개 — 171: 답하는 중"


def test_undo_opens_again_and_wins_over_the_other_pc(mgr, qapp):  # noqa: F811
    unlock(mgr, "1427")
    close_three(mgr, qapp)
    other_pc = {k: dict(v) for k, v in mgr.cfg["work_closed"].items()}
    assert work_done(mgr, qapp, "T40-1", only="1427", undo=True) == "다시 엶 1개 — 1427 T40-1가"
    assert mgr.spent_count() == 1
    merged = config_merge.merge_config({}, {"work_closed": mgr.cfg["work_closed"]}, {"work_closed": other_pc})["work_closed"]
    active = {r["sid"]: r["active"] for r in merged.values()}
    assert active == {sid_of("1427"): False, sid_of("171"): True, sid_of("182"): True}
    assert work_done(mgr, qapp, "T40-1", only="1427") == "닫음 1개 — 1427 T40-1가"   # 다시 닫기
    assert mgr.spent_count() == 0


def test_unreadable_store_keeps_it_closed(mgr, qapp, monkeypatch, tmp_path):  # noqa: F811
    unlock(mgr, "1427")
    close_three(mgr, qapp)
    monkeypatch.setattr(chat_text, "DB_PATH", tmp_path / "없음.sqlite3")
    assert mgr.spent_count() == 0


def test_reason_text(mgr):
    assert mgr._handoff_reason(cp.CLOSED_WORK) == "총괄이 끝냄"
    assert mgr._handoff_reason(sid_of("171")) == "171 이 이어받음"


def test_dashboard_card_fields_follow_current_conversation(mgr, qapp):
    key, url = key_of("1427"), url_of("1427")
    number, closed = mgr._card_work_closed(key, url)
    assert number == "T40-1" + chr(0xAC00) and not closed
    work_done(mgr, qapp, "T40-1", only="1427")
    number, closed = mgr._card_work_closed(key, url)
    assert number == "T40-1" + chr(0xAC00) and closed


def test_only_accepts_short_long_and_missing_name(mgr, qapp):
    unlock(mgr, "1427", "171")
    # 1427 is a configured worker name; 171 deliberately has no worker_names entry.
    result = work_done(mgr, qapp, "T40-1", only=f"1427,claude-web-1427,262a171,{sid_of('171')},9999")
    assert "1427 T40-1" in result
    assert "171 T40-1" in result
    assert "\uc548 \ub2eb\uc74c \u2014 9999: \uadf8\ub7f0 \uacc4\uc815\uc774 \uc5c6\uc74c" in result


def test_numbers():
    assert cw.task_ref("T40-1가,") == ("T40-1", "가") and cw.task_ref("T40-1은") == ("T40-1", None)
    assert cw.matches("T40-1", "T40-1나") and not cw.matches("T40-1가", "T40-1나") and not cw.matches("T40", "T40-1가")
    assert not cw.last_work([{"who": "나", "text": "녹음 MP3 파일 정리해 줘"}])["number"]
    assert not cw.is_closing("이것까지 끝나면 맡긴 일은 끝입니다. 다 하면 두 줄만: 확인 끝 — T199 마침. [할 일] 없음")
