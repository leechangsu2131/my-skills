"""복사해 실행한 명령의 결과를 그 대화 입력칸에 (ISSUE-191)."""
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from PySide6.QtTest import QTest

import chrome_profiles as cp
import confirm_check as cc
import shell_result as sr
from test_auto_resume_slots import CHAT_1, CHAT_2, _setup_mgr
from test_chrome_profiles_ui import qapp  # noqa: F401

PS = r"PS C:\repos\my-skills> "
T = "77:1"


def E(*lines):
    return sr.parse_entries("\r\n".join(x + "   " for x in lines))


def step(tr, now, *lines, key=T):
    return tr.update({key: E(*lines)}, now)


def test_slow_test_result_is_caught_once_when_prompt_returns():
    tr = sr.Tracker()
    tr.add_copy("python -m pytest -q\n", 5, "172", CHAT_1, now=0)
    assert step(tr, 0, PS) == []
    assert step(tr, 1, PS + "python -m pytest -q") == []
    assert step(tr, 90, PS + "python -m pytest -q", "....", "1 failed, 3 passed") == []
    assert tr.running_urls() == {CHAT_1}
    done = (PS + "python -m pytest -q", "....", "1 failed, 3 passed", PS)
    assert step(tr, 95, *done) == []   # 그리는 도중일 수 있어 두 번 봄
    got = step(tr, 96, *done)
    assert len(got) == 1 and got[0].url == CHAT_1 and got[0].seconds == 95
    assert got[0].text == PS + "python -m pytest -q\n....\n1 failed, 3 passed"
    assert got[0].last_line() == "1 failed, 3 passed"
    assert step(tr, 97, *done) == [] and not tr.running_urls()


def test_old_run_before_copy_ignored_and_rerun_caught():
    tr = sr.Tracker()
    old = (PS + "git status", "옛 결과", PS)
    tr.add_copy("git status", 5, "172", CHAT_1, now=0)
    assert step(tr, 0, *old) == [] and step(tr, 1, *old) == []
    new = (PS + "git status", "옛 결과", PS + "git status", "새 결과", PS)
    step(tr, 2, *new)
    assert [r.text for r in step(tr, 3, *new)] == [PS + "git status\n새 결과"]


def test_only_the_block_that_was_run_is_reported():
    """'이것부터, 안 되면 이것' — 복사한 것 가운데 실제로 실행한 것만."""
    tr = sr.Tracker()
    tr.add_copy("npm test", 5, "172", CHAT_1, now=0)
    tr.add_copy("npm test -- --force", 5, "172", CHAT_1, now=1)
    step(tr, 1, PS)
    rows = (PS + "npm test -- --force", "ok", PS)
    step(tr, 2, *rows)
    assert [r.text for r in step(tr, 3, *rows)] == [PS + "npm test -- --force\nok"]


@pytest.mark.parametrize("rows", [
    (PS + "cd a", PS + "python b.py", "끝", PS),                    # 한 줄씩 따로 실행됨
    (PS + "cd a", ">> python b.py", "끝", PS),                      # 한꺼번에 붙음
    (r"C:\repos>cd a", "", r"C:\repos\a>python b.py", "끝", "", r"C:\repos\a>"),   # cmd
])
def test_multi_line_block(rows):
    tr = sr.Tracker()
    tr.add_copy("cd a\n\npython b.py\n", 5, "172", CHAT_1, now=0)
    step(tr, 0, rows[-1])
    assert step(tr, 1, rows[0]) == [] and step(tr, 2, rows[0]) == []
    step(tr, 3, *rows)
    got = step(tr, 4, *rows)
    assert len(got) == 1 and got[0].last_line() == "끝" and "cd a" in got[0].text


def test_multi_line_not_finished_until_last_line():
    tr = sr.Tracker()
    tr.add_copy("python a.py\npython b.py", 5, "172", CHAT_1, now=0)
    step(tr, 0, PS)
    half = (PS + "python a.py", "a 끝", PS)
    assert step(tr, 1, *half) == [] and step(tr, 2, *half) == []
    assert tr.running_urls() == {CHAT_1}


def test_closed_terminal_stops_waiting_but_hidden_tab_keeps():
    tr = sr.Tracker()
    tr.add_copy("python a.py", 5, "172", CHAT_1, now=0)
    step(tr, 0, PS)
    step(tr, 1, PS + "python a.py")
    tr.update({}, 2, {77})
    assert tr.running_urls() == {CHAT_1}
    tr.update({}, 3, set())
    assert not tr.running_urls()
    assert not tr.active(3 + sr.COPY_KEEP_SEC)


def test_hand_typed_fix_after_copied_command_goes_to_same_chat():
    """12-23 실제 흐름: 복사한 명령이 바깥 폴더라 실패 → cd e2e 를 직접 치고 다시 실행."""
    tr = sr.Tracker()
    tr.add_copy("git fetch\nnode site.test.js", 5, "165", CHAT_1, now=0, title="T172")
    step(tr, 0, PS)
    rows = [PS + "git fetch", PS + "node site.test.js", "Error: Cannot find module", PS]
    step(tr, 1, *rows)
    first = step(tr, 2, *rows)
    assert len(first) == 1 and "git fetch" in first[0].text
    rows = rows[:-1] + [PS + "cd e2e", PS]
    assert step(tr, 3, *rows) == []            # 출력 없는 것만으로는 안 보냄
    rows = rows[:-1] + [PS + "node site.test.js --fix"]
    assert step(tr, 4, *rows) == [] and tr.running_urls(5) == {CHAT_1}
    assert tr.running_urls(4 + sr.TYPED_WAIT_SEC + 1) == set()   # 치다 만 글이 결과를 영영 막지 않게
    step(tr, 5, *rows, "  OK 하나")
    assert tr.running_urls(500) == {CHAT_1}
    got = step(tr, 95, *rows, "  OK 하나", "실패 0건", PS)
    assert [(r.url, r.who(), r.seconds) for r in got] == [(CHAT_1, "165 「T172」", 91)]
    assert got[0].text == PS + "cd e2e\n" + PS + "node site.test.js --fix\n  OK 하나\n실패 0건"
    assert step(tr, 96, *rows, "  OK 하나", "실패 0건", PS) == []


def test_cd_typed_then_same_copied_command_again():
    tr = sr.Tracker()
    tr.add_copy("node site.test.js", 5, "165", CHAT_1, now=0)
    step(tr, 0, PS)
    rows = (PS + "node site.test.js", "Error: Cannot find module", PS)
    step(tr, 1, *rows)
    assert len(step(tr, 2, *rows)) == 1
    rows = rows[:-1] + (PS + "cd e2e", PS + "node site.test.js", "실패 4건", PS)
    got = step(tr, 60, *rows) + step(tr, 61, *rows) + step(tr, 62, *rows)
    assert [r.text for r in got] == [PS + "cd e2e\n" + PS + "node site.test.js\n실패 4건"]


def test_trail_ends_when_other_chat_copied_or_long_after():
    base = (PS + "git status", "깨끗", PS)
    for late, other in ((3, True), (3 + sr.TRAIL_SEC + 1, False)):
        tr = sr.Tracker()
        tr.add_copy("git status", 5, "165", CHAT_1, now=0)
        step(tr, 0, PS)
        step(tr, 1, *base)
        assert len(step(tr, 2, *base)) == 1
        if other:
            tr.add_copy("npm test", 6, "166", CHAT_2, now=3)
        assert step(tr, late, *base[:-1], PS + "git push", "딴 일", PS) == []


def test_copied_command_after_trail_is_reported_once():
    tr = sr.Tracker()
    tr.add_copy("git status", 5, "165", CHAT_1, now=0)
    step(tr, 0, PS)
    rows = (PS + "git status", "깨끗", PS)
    step(tr, 1, *rows)
    step(tr, 2, *rows)
    tr.add_copy("npm test", 5, "165", CHAT_1, now=3)
    step(tr, 3, *rows)
    rows = rows[:-1] + (PS + "npm test", "ok", PS)
    got = step(tr, 4, *rows) + step(tr, 5, *rows) + step(tr, 6, *rows)
    assert [r.command for r in got] == ["npm test"]


def test_trim_keeps_command_and_end():
    text = PS + "pytest\n" + "\n".join(f"line {i}" for i in range(3000)) + "\nFAILED x"
    short = sr.trim(text)
    assert short.startswith(PS + "pytest") and short.endswith("FAILED x") and len(short) < sr.RESULT_CHARS + 60
    assert "줄 줄임" in short


def test_trim_keeps_failures_buried_in_the_middle():
    """12-23 실제 예: 1,000줄 가운데 FAIL 4줄 — 앞뒤만 남기면 다 빠졌다."""
    ok = [f"  OK   3D 도장({i}): 화면 오류 없음 · 실패하면 안내" for i in range(500)]
    text = "\n".join([PS + "node site.test.js", "== chromium-desktop", *ok[:300],
                      "  FAIL 사용법 시험 중 오류 — locator.click: Timeout 30000ms exceeded.", *ok[:200],
                      "== webkit-ipad", *ok[:100], "  FAIL 3D 제한 · 파일 32개 불러오기", *ok, "실패 4건"])
    short = sr.trim(text)
    assert short.count("FAIL") == 2 and short.endswith("실패 4건") and short.startswith(PS + "node site.test.js")
    assert len(short) < sr.RESULT_CHARS + 200


def test_saved_and_loaded_with_who_asked(tmp_path):
    tr = sr.Tracker()
    tr.add_copy("node site.test.js", 5, "165", CHAT_1, now=0, key="Profile 18", title="T172")
    step(tr, 0, PS)
    step(tr, 1, PS + "node site.test.js")
    path = tmp_path / "state" / "shell_results.json"
    sr.save(path, tr.copies, [])
    again = sr.Tracker()   # 매니저를 다시 켬 — 돌던 것을 이어서 본다
    again.copies, _ = sr.load(path)
    done = (PS + "node site.test.js", "실패 4건", PS)
    step(again, 50, *done)
    got = step(again, 51, *done)
    assert [(r.who(), r.key, r.command) for r in got] == [("165 「T172」", "Profile 18", "node site.test.js")]
    sr.save(path, again.copies, got)
    assert sr.load(path)[1][0].who() == "165 「T172」"
    path.write_text("깨진 글", encoding="utf-8")
    assert sr.load(path) == ([], [])


# ── 마지막 줄이 Enter 를 기다림 (ISSUE-240) ──
def W(*lines):
    rows = E(*lines)
    rows[-1].waiting = True
    return rows


THREE = "git fetch\ngit status\ngit checkout main"
RAN = (PS + "git fetch", PS + "git status", "깨끗")


def _three():
    tr = sr.Tracker()
    tr.add_copy(THREE, 5, "172", CHAT_1, now=0)
    step(tr, 0, PS)
    return tr


@pytest.mark.parametrize("stray", ["", "E"])
def test_last_line_waiting_for_enter_sends_the_rest_then_the_last(stray):
    tr = _three()
    rows = {T: W(*RAN, PS + "git checkout main" + stray)}
    assert tr.update(rows, 1) == [] and tr.update(rows, 2) == []
    got = tr.update(rows, 1 + sr.ENTER_WAIT_SEC) + tr.update(rows, 2 + sr.ENTER_WAIT_SEC)
    assert len(got) == 1 and got[0].url == CHAT_1 and "깨끗" in got[0].text
    assert got[0].pending == "git checkout main" + stray and "아직 실행하지 않음" in got[0].text
    assert tr.running_urls(8) == set()
    assert tr.update(rows, 60) == []
    if stray:
        return
    done = (*RAN, PS + "git checkout main", "Switched to branch", PS)   # 나중에 Enter
    late = step(tr, 61, *done) + step(tr, 62, *done) + step(tr, 63, *done)
    assert [r.text for r in late] == [PS + "git checkout main\nSwitched to branch"]


def test_last_line_running_quietly_is_not_waiting():
    tr = _three()
    rows = (*RAN, PS + "git checkout main")
    for now in (1, 10, 60):
        assert step(tr, now, *rows) == []
    assert tr.running_urls(60) == {CHAT_1}


def test_enter_soon_reports_once_as_before():
    tr = _three()
    tr.update({T: W(*RAN, PS + "git checkout main")}, 1)
    done = (*RAN, PS + "git checkout main", "Switched", PS)
    got = step(tr, 3, *done) + step(tr, 4, *done) + step(tr, 5, *done)
    assert len(got) == 1 and not got[0].pending and "Switched" in got[0].text


def test_only_pasted_single_line_is_not_a_result():
    tr = sr.Tracker()
    tr.add_copy("python a.py", 5, "172", CHAT_1, now=0)
    step(tr, 0, PS)
    rows = {T: W(PS + "python a.py")}
    assert tr.update(rows, 1) == [] and tr.update(rows, 60) == [] and not tr.running_urls(60)


def test_last_line_replaced_by_other_command_keeps_earlier_results():
    tr = _three()
    tr.update({T: W(*RAN, PS + "git checkout main")}, 1)
    other = (*RAN, PS + "git checkout dev", "Switched", PS)
    got = step(tr, 2, *other) + step(tr, 3, *other) + step(tr, 4, *other)
    assert got and "깨끗" in got[0].text and not tr.running_urls(500)
    assert sum("깨끗" in r.text for r in got) == 1


def test_finished_command_ignores_text_typed_at_returned_prompt():
    tr = sr.Tracker()
    tr.add_copy("python -m pytest -q", 5, "172", CHAT_1, now=0)
    step(tr, 0, PS)
    rows = (PS + "python -m pytest -q", "1 passed", PS + "신고할 내용이")
    step(tr, 1, *rows)
    got = step(tr, 2, *rows)
    assert len(got) == 1
    assert got[0].text == PS + "python -m pytest -q\n1 passed"
    assert "신고할 내용이" not in got[0].text
    assert not tr.running_urls()


def test_text_typed_while_command_is_running_does_not_finish_it():
    tr = sr.Tracker()
    tr.add_copy("python slow.py", 5, "172", CHAT_1, now=0)
    step(tr, 0, PS)
    rows = (PS + "python slow.py", "중간 출력 신고할 내용이")
    assert step(tr, 1, *rows) == []
    assert step(tr, 2, *rows) == []
    assert tr.running_urls() == {CHAT_1}


def test_same_copy_back_from_other_pc_keeps_first_owner():
    tr = _three()
    tr.add_copy(THREE + "\0\0\0\0", 6, "169", CHAT_2, now=1)
    assert [c.url for c in tr.copies] == [CHAT_1]
    done = (*RAN, PS + "git checkout main\0", "Switched", PS)
    got = step(tr, 2, *done) + step(tr, 3, *done)
    assert [r.url for r in got] == [CHAT_1]


@pytest.mark.parametrize("before, want", [
    (PS + "git checkout main", True), ("앞\r\n" + PS + "x", True), (PS + "git checkout main\r\n", False), ("", False)])
def test_at_prompt(before, want):
    assert sr.at_prompt(before) is want


# ── 매니저 ──
@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):  # noqa: F811
    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
    m.put, m.said, m.clip = [], [], []
    m.windows[5] = {"key": "Profile 1", "folder": "Profile 1", "chat_url": CHAT_1}
    m.windows[6] = {"key": "Profile 2", "folder": "Profile 2", "chat_url": CHAT_2}
    monkeypatch.setattr(cp, "page_url", lambda h: m.windows.get(h, {}).get("chat_url", ""))
    monkeypatch.setattr(m, "_put_shell_results", lambda h, u, g, **_kw: m.put.append((h, u, [r.text for r in g])) or m.ok)
    monkeypatch.setattr(m.popup, "show_text", lambda t, *_a: m.said.append(t))
    monkeypatch.setattr(m, "notify", lambda *a, **k: m.said.append(a[1]))
    monkeypatch.setattr(m, "_read_shells", lambda then: None)
    monkeypatch.setattr(cp, "set_clipboard", m.clip.append)
    monkeypatch.setattr(cp, "is_claude_title", lambda t: False)
    monkeypatch.setattr(cp._user32, "GetAsyncKeyState", lambda vk: 0)
    m.ok = True
    yield m
    m.close()


def _result(url=CHAT_1, hwnd=5, text="> a\nb", key=T):
    return sr.Result(text, url, hwnd, "172", key, 30, 0)


def test_auto_puts_into_origin_chat_only_when_hands_off(mgr, monkeypatch):
    mgr._shell_results = [_result(text="하나"), _result(text="둘"), _result(CHAT_2, 6, "셋")]
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.0)
    mgr._deliver_shell_results()
    assert mgr.put == []
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 9.0)
    mgr._deliver_shell_results()
    assert mgr.put == [(5, CHAT_1, ["하나", "둘"])]


def test_auto_waits_for_other_command_of_same_chat_and_respects_off(mgr):
    mgr._shell_results = [_result()]
    c = mgr.shell_tracker.add_copy("python slow.py", 5, "172", CHAT_1)
    c.running[T] = 1.0
    mgr._deliver_shell_results()
    assert mgr.put == []
    c.running.clear()
    mgr.cfg["shell_result_auto"] = False
    mgr._deliver_shell_results()
    assert mgr.put == []
    mgr._shell_forced.add(CHAT_1)
    mgr._deliver_shell_results()
    assert len(mgr.put) == 1


def test_auto_failure_tried_once_and_keeps_result(mgr):
    mgr.ok = False
    mgr._shell_results = [_result()]
    mgr._deliver_shell_results()
    mgr._deliver_shell_results()
    assert len(mgr.put) == 1 and len(mgr._shell_results) == 1 and "못 넣었습니다" in mgr.said[-1]
    assert mgr.clip == []   # 저절로 할 때는 선생님 클립보드를 바꾸지 않음


def test_hotkey_front_claude_gets_it_and_terminal_goes_to_origin(mgr):
    done = {T: E(PS + "python a.py", "끝", PS)}
    mgr._shell_results = [_result(text=PS + "python a.py\n끝")]
    mgr._shell_hotkey_ready(6, done)
    mgr._shell_hotkey_ready(77, done)
    assert [(h, u) for h, u, _ in mgr.put] == [(6, CHAT_2), (5, CHAT_1)]


def test_hotkey_hand_typed_command_and_nowhere_to_put(mgr):
    done = {T: E(PS + "python 고친것.py", "끝", PS)}
    mgr._shell_hotkey_ready(6, done)
    assert mgr.put[-1][2] == [PS + "python 고친것.py\n끝"]
    mgr._shell_hotkey_ready(77, done)   # 복사해 온 대화가 없음
    assert "고친것" in mgr.clip[-1] and "Ctrl+V" in mgr.said[-1]
    mgr._shell_hotkey_ready(77, {T: E(PS)})
    assert "넣을 결과가 없습니다" in mgr.said[-1]


def test_hotkey_leftover_letter_is_not_a_running_command(mgr):
    """ISSUE-215 — 12-24 14:38: 끝난 결과 뒤 프롬프트에 'E' 가 남아 '아직 도는 중'으로 보고 끝없이 기다림."""
    rows = {T: E(PS + "node site.test.js", "OK", "실패 2건", PS + "E")}
    mgr._shell_results = [_result(text=PS + "node site.test.js\nOK\n실패 2건")]
    mgr._shell_hotkey_ready(77, rows)
    assert [(h, u) for h, u, _ in mgr.put] == [(5, CHAT_1)] and not mgr.shell_tracker.running_urls()
    mgr.put.clear()
    mgr._shell_results = []            # 지켜보던 결과가 없어도 바로 앞 명령의 결과를
    mgr._shell_hotkey_ready(6, rows)
    assert mgr.put == [(6, CHAT_2, [PS + "node site.test.js\nOK\n실패 2건"])]
    mgr._shell_hotkey_ready(6, {T: E(PS + "dir", "a", PS + "python slow.py")})   # 출력이 아직 없는 진짜 명령은 기다린다
    assert len(mgr.put) == 1 and "끝나면" in mgr.said[-1]


def test_hotkey_unsure_put_is_not_repeated(mgr):
    mgr.ok = False
    mgr._shell_results = [_result(text=PS + "python a.py\n끝")]
    mgr._shell_hotkey_ready(77, {T: E(PS + "python a.py", "끝", PS)})
    mgr._deliver_shell_results()
    assert len(mgr.put) == 1 and "Ctrl+V" in mgr.said[-1] and "확인하지 못했습니다" in mgr.said[-1] and mgr.clip


def test_long_paste_turned_into_card_counts_as_put(monkeypatch):
    """ISSUE-215 — 3,430자를 붙이니 입력칸은 그대로고 앞부분만 보이는 카드가 생겼는데 '실패'라고 했다."""
    page = ["PC 에서 실행한 결과입니다. 지난번에 보낸 것", "쓰던 글"]
    clip = []
    monkeypatch.setattr(cp, "read_input_draft", lambda h: "쓰던 글")
    monkeypatch.setattr(cp, "focus_input", lambda h, c: True)
    monkeypatch.setattr(cp, "set_clipboard", clip.append)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 5)
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    monkeypatch.setattr(cp, "_uia", lambda: (type("A", (), {"ControlFromHandle": staticmethod(lambda h: h)}), None))
    monkeypatch.setattr(cp.uia_fast, "read_controls", lambda w, d: [type("C", (), {"Name": n}) for n in page])
    text = sr.message([_result()])
    monkeypatch.setattr(cp, "press_ctrl_v", lambda: None)
    assert cp.append_to_input(5, object(), text) is False      # 전에 보낸 같은 꼴 글만으로는 아님
    monkeypatch.setattr(cp, "press_ctrl_v", lambda: page.append(clip[-1].strip()[:300]))
    assert cp.append_to_input(5, object(), text) is True


def test_hotkey_without_copy_record_gathers_all_lines_of_that_answer(mgr):
    """매니저가 꺼져 있을 때 복사한 세 줄 — 열린 대화의 답을 보고 셋을 함께."""
    mgr.replies = {5: {"last_text": "e2e git pull node setup.js node site.test.js 줄이 OK 이면 합칠게요"}}
    mgr._shell_hotkey_ready(77, {T: E(PS + "dir", "딴 것", PS + "git pull", "새것", PS + "node setup.js",
                                      PS + "node site.test.js", "실패 2건", PS)})
    assert mgr.put == [(5, CHAT_1, [PS + "git pull\n새것\n" + PS + "node setup.js\n" + PS + "node site.test.js\n실패 2건"])]


def test_hotkey_while_running_puts_when_finished(mgr):
    mgr.cfg["shell_result_auto"] = False
    mgr._shell_hotkey_ready(6, {T: E(PS + "python slow.py", "...")})
    assert mgr.put == [] and "끝나면" in mgr.said[-1] and mgr._shell_forced == {CHAT_2}
    end = {T: E(PS + "python slow.py", "...", "3 passed", PS)}
    mgr.shell_tracker.update(end, 10)
    mgr._shell_results += mgr.shell_tracker.update(end, 11)
    mgr._deliver_shell_results()
    assert mgr.put == [(6, CHAT_2, [PS + "python slow.py\n...\n3 passed"])]


def test_closed_chat_waits_then_gets_result_when_reopened(mgr):
    mgr.windows.pop(5)
    mgr._shell_results = [_result()]
    mgr._shell_results[0].title = "T172"
    mgr._deliver_shell_results()
    mgr._deliver_shell_results()
    assert mgr.put == [] and sum("닫혀 있습니다" in x for x in mgr.said) == 1 and "172 「T172」" in mgr.said[-1]
    mgr.windows[9] = {"key": "Profile 1", "folder": "Profile 1", "chat_url": CHAT_1}
    mgr.pending_continue["Profile 1"] = 1.0   # 소진 이어서가 입력칸을 쓰는 중
    mgr._deliver_shell_results()
    assert mgr.put == []
    mgr.pending_continue.clear()
    mgr._deliver_shell_results()
    assert mgr.put == [(9, CHAT_1, ["> a\nb"])]


def test_window_showing_another_chat_counts_as_closed(mgr):
    mgr.windows[5]["chat_url"] = CHAT_2
    mgr._shell_results = [_result()]
    mgr._deliver_shell_results()
    assert mgr.put == []


def _prepare_real_put(mgr, monkeypatch, state, guard=""):
    monkeypatch.setattr(cp, "page_url", lambda _h: CHAT_1)
    monkeypatch.setattr(cp, "read_messages", lambda _h: {"messages": [{"who": "나", "text": "이전 질문"}]})
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 5)
    monkeypatch.setattr(cp, "dismiss_popups", lambda _h: None)
    monkeypatch.setattr(cp, "find_input", lambda _h: (object(), None))
    draft_reads = {"count": 0}
    def read_draft(_h):
        draft_reads["count"] += 1
        return None if guard == "unread" and draft_reads["count"] == 1 else state["draft"]
    monkeypatch.setattr(cp, "read_input_draft", read_draft)
    monkeypatch.setattr(cp, "is_streaming", lambda _h: guard == "streaming")
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.0 if guard == "typing" else cp.TYPING_IDLE + 2)
    def append(_h, _c, text):
        state["puts"] += 1
        state["draft"] = "different" if guard == "verify" else (state["draft"] + "\n\n" if state["draft"] else "") + text
        return True
    monkeypatch.setattr(cp, "append_to_input", append)
    monkeypatch.setattr(cp, "press_keys", lambda *_a, **_k: state.update(sent=state["sent"] + 1))
    monkeypatch.setattr(cp, "confirm_sent", lambda _h: guard != "send_unknown")
    monkeypatch.setattr(mgr, "_in_claude_tab_off_ui", lambda _h, go: go())
    monkeypatch.setattr(mgr, "_save_shell_results", lambda: None)
    monkeypatch.setattr(cp, "confirm_signal", lambda *_a, **_k: None)


@pytest.mark.parametrize("guard,expected_sent", [("code_fence", 1), ("idle_after_hotkey", 1), ("typing_during_put", 0)])
def test_real_manager_put_checks_code_fence_and_typing_during_append(mgr, monkeypatch, guard, expected_sent):
    r = _result(text="python a.py\n끝")
    state = {"draft": "", "sent": 0, "puts": 0}
    _prepare_real_put(mgr, monkeypatch, state, guard)
    if guard == "code_fence":
        def append_as_claude_code(_h, _c, text):
            state["puts"] += 1
            state["draft"] = text.replace("```", "")
            return True
        monkeypatch.setattr(cp, "append_to_input", append_as_claude_code)
    if guard in {"idle_after_hotkey", "typing_during_put"}:
        ticks = [10.0, 10.5]
        monkeypatch.setattr(cp.time, "monotonic", lambda: ticks.pop(0) if ticks else 10.5)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 1.0 if guard == "idle_after_hotkey" else 0.1)
    mgr._shell_results = [r]
    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, [r])
    assert state["sent"] == expected_sent


def test_real_manager_put_sends_once_only_when_input_is_safe(mgr, monkeypatch):
    """Manager 경로를 그대로 돌리고 브라우저 I/O 경계만 대역으로 둔다."""
    r = _result(text="python a.py\n끝")
    state = {"draft": "", "sent": 0, "puts": 0}
    _prepare_real_put(mgr, monkeypatch, state)
    mgr._shell_results = [r]
    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, [r])
    assert state["sent"] == 1 and state["puts"] == 1

    r2 = _result(text="python b.py\n끝")
    state.update(draft="선생님이 쓰던 문장", sent=0, puts=0)
    notices = []
    monkeypatch.setattr(mgr.popup, "show_text", lambda text, *_a: notices.append(text))
    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, [r2])
    assert state["sent"] == 0 and state["puts"] == 1
    assert "쓰시던 글이 있어 넣기만 했습니다 — 보고 보내세요" in notices[-1]

    # 다른 대화로 바뀌면 실제 넣기 전에 멈춘다.
    state.update(draft="", sent=0, puts=0)
    assert not cp.Manager._put_shell_results(mgr, 5, CHAT_1 + "/wrong", [_result()])
    assert state["sent"] == 0 and state["puts"] == 0


def test_real_manager_put_sends_when_result_is_an_attachment_card(mgr, monkeypatch):
    state = {"draft": "", "sent": 0, "puts": 0}
    _prepare_real_put(mgr, monkeypatch, state)
    monkeypatch.setattr(cp, "append_to_input", lambda *_a: state.update(puts=state["puts"] + 1) or True)
    mgr._shell_results = [_result(text="x" * 30000)]
    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, mgr._shell_results)
    assert state["sent"] == 1 and state["puts"] == 1


@pytest.mark.parametrize("unread_when", ["before", "after"])
def test_real_manager_put_does_not_send_when_draft_cannot_be_read(mgr, monkeypatch, unread_when):
    state = {"draft": "", "sent": 0, "puts": 0}
    _prepare_real_put(mgr, monkeypatch, state)
    reads = {"count": 0}
    def read_draft(_h):
        reads["count"] += 1
        if (unread_when == "before" and reads["count"] == 1) or (unread_when == "after" and reads["count"] == 2):
            return None
        return state["draft"]
    monkeypatch.setattr(cp, "read_input_draft", read_draft)
    notices = []
    monkeypatch.setattr(mgr.popup, "show_text", lambda text, *_a: notices.append(text))
    mgr._shell_results = [_result()]
    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, mgr._shell_results)
    assert state["sent"] == 0 and "입력칸을 읽지 못해 넣기만 했습니다 — 보고 보내세요" in notices[-1]


@pytest.mark.parametrize("change", ["foreground", "url"])
def test_real_manager_put_rechecks_foreground_and_chat_before_enter(mgr, monkeypatch, change):
    state = {"draft": "", "sent": 0, "puts": 0, "front": 5, "url": CHAT_1}
    _prepare_real_put(mgr, monkeypatch, state)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: state["front"])
    monkeypatch.setattr(cp, "page_url", lambda _h: state["url"])
    def append(_h, _c, text):
        state["puts"] += 1
        state["draft"] = text
        state["front" if change == "foreground" else "url"] = 9 if change == "foreground" else CHAT_2
        return True
    monkeypatch.setattr(cp, "append_to_input", append)
    notices = []
    monkeypatch.setattr(mgr.popup, "show_text", lambda text, *_a: notices.append(text))
    mgr._shell_results = [_result()]
    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, mgr._shell_results)
    assert state["sent"] == 0 and notices[-1] == "다른 창으로 옮기셔서 넣기만 했습니다 — 보고 보내세요"


@pytest.mark.parametrize("guard", ["streaming", "pending", "typing", "verify", "unread", "send_unknown"])
def test_real_manager_put_does_not_send_when_confirmation_is_unsafe(mgr, monkeypatch, guard):
    r = _result(text="python a.py\n끝")
    if guard == "pending":
        r.pending = "python next.py"
    state = {"draft": "", "sent": 0, "puts": 0}
    _prepare_real_put(mgr, monkeypatch, state, guard)
    notices = []
    monkeypatch.setattr(mgr.popup, "show_text", lambda text, *_a: notices.append(text))
    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, [r])
    assert state["sent"] == (0 if guard != "send_unknown" else 1)
    if guard == "send_unknown":
        assert notices[-1] == "넣었는데 보내졌는지 못 봤습니다"


def test_hotkey_opens_closed_chat(mgr, monkeypatch):
    opened = []
    monkeypatch.setattr(mgr, "open_chat_url", lambda k, u: opened.append((k, u)))
    mgr.profile_info["Profile 1"] = {"sid": "a", "name": "165", "folder": "Profile 1"}
    mgr.windows.pop(5)
    r = _result(text=PS + "python a.py\n끝")
    r.key = "Profile 1"
    mgr._shell_results = [r]
    mgr._shell_hotkey_ready(77, {T: E(PS + "python a.py", "끝", PS)})
    assert opened == [("Profile 1", CHAT_1)] and mgr.put == []
    mgr.windows[9] = {"key": "Profile 1", "folder": "Profile 1", "chat_url": CHAT_1}
    mgr._deliver_shell_results()
    assert mgr.put == [(9, CHAT_1, [PS + "python a.py\n끝"])]


def test_who_asked_found_in_open_reply_and_history_menu(mgr):
    from PySide6.QtWidgets import QMenu
    mgr.replies = {5: {"last_text": "아래를 이어서 입력해 주세요. cd e2e node site.test.js"}, 6: {"last_text": "다른 답"}}
    assert mgr._who_asked("node site.test.js").url == CHAT_1
    assert mgr._who_asked("node other.js") is None
    r = _result()
    r.command, r.title = "node site.test.js", "T172"
    mgr._shell_history = [r]
    menu = QMenu()
    mgr._shell_history_menu(menu)
    assert "172 「T172」 — node site.test.js → b" in menu.actions()[0].text()


def test_copy_from_claude_window_only_and_not_own_text(mgr, monkeypatch):
    from PySide6.QtWidgets import QApplication
    monkeypatch.setattr(cp._user32, "GetAncestor", lambda h, _f: mgr.front)
    board = QApplication.clipboard()
    mgr.front = 999
    board.setText("python x.py")
    assert mgr.shell_tracker.copies == []
    mgr.front = 5
    board.setText("python y.py")
    assert [(c.text, c.url) for c in mgr.shell_tracker.copies] == [("python y.py", CHAT_1)]
    assert mgr._shell_timer.isActive()
    monkeypatch.setattr(cp, "_OWN_CLIP", ("매니저가 넣은 글", cp.time.monotonic()))
    board.setText("매니저가 넣은 글")
    assert len(mgr.shell_tracker.copies) == 1


def test_append_keeps_draft_and_never_sends(monkeypatch):
    draft, keys = {"t": "쓰던 글"}, []
    clip = []
    monkeypatch.setattr(cp, "read_input_draft", lambda h: draft["t"])
    monkeypatch.setattr(cp, "focus_input", lambda h, c: True)
    monkeypatch.setattr(cp, "set_clipboard", clip.append)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 5)
    monkeypatch.setattr(cp, "press_ctrl_v", lambda: draft.update(t=draft["t"] + clip[-1]))
    monkeypatch.setattr(cp, "press_keys", lambda *a: keys.append(a))
    monkeypatch.setattr(cp.time, "sleep", lambda s: None)
    text = sr.message([_result()])
    assert cp.append_to_input(5, object(), text) is True
    assert draft["t"].startswith("쓰던 글\n\nPC 에서") and keys == []
    monkeypatch.setattr(cp, "press_ctrl_v", lambda: None)   # 안 들어감
    draft["t"] = ""
    assert cp.append_to_input(5, object(), text) is False


def test_real_read_path_updates_results(qapp, tmp_path, monkeypatch):  # noqa: F811
    """다른 스레드에서 읽은 것이 화면 스레드로 돌아와 결과가 된다."""
    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        # 이 경로는 단말 읽기를 대역으로 두므로 여기서는 UIA 스레드 초기화만 제공한다.
        monkeypatch.setitem(sys.modules, "uiautomation", SimpleNamespace(UIAutomationInitializerInThread=nullcontext))
        rows = {"now": E(PS)}
        monkeypatch.setattr(sr, "read_terminals", lambda hwnds=None: {T: rows["now"]})
        monkeypatch.setattr(sr, "terminal_windows", lambda: [77])
        monkeypatch.setattr(cp, "page_url", lambda h: CHAT_2)
        m.shell_tracker.add_copy("python a.py", 5, "172", "")
        m.cfg["shell_result_auto"] = False   # 이 시험은 읽기 경로만 본다

        def read():
            m._read_shells(None)
            end = cp.time.monotonic() + 5
            while m._shell_reading and cp.time.monotonic() < end:
                qapp.processEvents()
                QTest.qWait(10)
        read()
        rows["now"] = E(PS + "python a.py", "끝", PS)
        for _ in range(5):   # UIA 화면이 두 바퀴 연달아 같아질 때만 결과로 내보냄
            read()
            if m._shell_results:
                break
        assert [r.url for r in m._shell_results] == [CHAT_2]
    finally:
        m.close()


@pytest.mark.parametrize("now_url,ok", [(CHAT_1, True), (CHAT_2, False)])
def test_put_checks_chat_and_restores_clipboard(qapp, tmp_path, monkeypatch, now_url, ok):  # noqa: F811
    m = _setup_mgr(tmp_path, monkeypatch, qapp)
    try:
        m.windows[5] = {"key": "Profile 1", "folder": "Profile 1", "chat_url": CHAT_1}
        clip, put, back = [], [], []
        monkeypatch.setattr(cp, "run_in_claude_tab", lambda h, go: go())
        monkeypatch.setattr(cp, "page_url", lambda h: now_url)
        monkeypatch.setattr(cp, "dismiss_popups", lambda h: None)
        monkeypatch.setattr(cp, "activate", lambda h: True)
        monkeypatch.setattr(cp, "find_input", lambda h: (object(),))
        draft = {"text": ""}
        monkeypatch.setattr(cp, "read_input_draft", lambda h: draft["text"])
        monkeypatch.setattr(cp, "is_streaming", lambda h: False)
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: cp.TYPING_IDLE + 2)
        def append(h, c, t):
            put.append(t)
            draft["text"] += ("\n\n" if draft["text"] else "") + t
            return True
        monkeypatch.setattr(cp, "append_to_input", append)
        monkeypatch.setattr(cp, "press_keys", lambda *_a, **_kw: None)
        monkeypatch.setattr(cp, "confirm_sent", lambda h: True)
        monkeypatch.setattr(cp, "read_messages", lambda _h: {"messages": [{"who": "나", "text": "이전 질문"}]})
        monkeypatch.setattr(cp.off_ui, "run", lambda go: go())
        monkeypatch.setattr(cp, "get_clipboard", lambda: "복사해 둔 글")
        monkeypatch.setattr(cp, "set_clipboard", clip.append)
        monkeypatch.setattr(cp, "keep_foreground", back.append)
        monkeypatch.setattr(cp.time, "sleep", lambda s: None)
        m._shell_results = [_result()]
        assert m._put_shell_results(5, CHAT_1, list(m._shell_results)) is ok
        assert bool(put) is ok and bool(m._shell_results) is not ok
        assert [bool(r.put_at) for r in m._shell_history] == ([True] if ok else [])
        assert clip == ["복사해 둔 글"] and len(back) == 1
    finally:
        m.close()


def test_issue_301_direct_hotkey_keeps_a_safe_send_wait_when_reply_is_streaming(mgr, monkeypatch):
    r = _result(text="python a.py\n?")
    state = {"draft": "", "sent": 0, "puts": 0}
    _prepare_real_put(mgr, monkeypatch, state, "streaming")
    mgr._shell_results = [r]

    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, [r])
    assert state["puts"] == 1 and state["sent"] == 0
    assert mgr._shell_send_waits[0]["expected"] == state["draft"]
    assert mgr._shell_results == []


def test_issue_301_sends_waiting_result_after_reply_finishes_and_hands_are_idle(mgr, monkeypatch):
    r = _result(text="python a.py\n?")
    state = {"draft": "result", "sent": 0}
    monkeypatch.setattr(cp, "read_input_draft", lambda _h: state["draft"])
    monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 3.1)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 5)
    monkeypatch.setattr(cp, "page_url", lambda _h: CHAT_1)
    monkeypatch.setattr(cp, "press_keys", lambda *_a, **_k: state.update(sent=state["sent"] + 1))
    monkeypatch.setattr(cp, "confirm_sent", lambda _h: True)
    monkeypatch.setattr(cp, "read_messages", lambda _h: {"messages": [{"who": "나", "text": "이전 질문"}]})
    monkeypatch.setattr(mgr, "_in_claude_tab_off_ui", lambda _h, go: go())
    mgr._shell_send_waits = [{"hwnd": 5, "url": CHAT_1, "expected": "result", "group": [r], "until": 9999999999}]

    mgr._retry_shell_send_waits()
    assert state["sent"] == 1 and mgr._shell_send_waits == []


def test_issue_301_requires_more_than_three_idle_seconds(mgr, monkeypatch):
    r = _result(text="python a.py\n끝")
    monkeypatch.setattr(cp, "read_input_draft", lambda _h: "result")
    monkeypatch.setattr(cp, "read_messages", lambda _h: {"messages": [{"who": "나", "text": "이전 질문"}]})
    monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 3.0)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 5)
    monkeypatch.setattr(cp, "page_url", lambda _h: CHAT_1)
    sent = []
    monkeypatch.setattr(cp, "press_keys", lambda *_a, **_k: sent.append(1))
    mgr._shell_send_waits = [{"hwnd": 5, "url": CHAT_1, "expected": "result", "group": [r],
                              "until": 9999999999}]

    mgr._retry_shell_send_waits()
    assert sent == [] and len(mgr._shell_send_waits) == 1


@pytest.mark.parametrize("change", ["already_sent", "edited", "other_chat", "other_window"])
def test_issue_301_never_sends_after_user_change_or_navigation(mgr, monkeypatch, change):
    r = _result(text="python a.py\n끝")
    expected = sr.message([r])
    state = {"draft": expected, "sent": 0, "url": CHAT_1, "front": 5}
    if change == "already_sent":
        last_mine = expected
    else:
        last_mine = "이전 질문"
    if change == "edited":
        state["draft"] = expected + "선생님이 고친 글"
    elif change == "other_chat":
        state["url"] = CHAT_2
    elif change == "other_window":
        state["front"] = 6
    monkeypatch.setattr(cp, "read_input_draft", lambda _h: state["draft"])
    monkeypatch.setattr(cp, "read_messages", lambda _h: {"messages": [{"who": "나", "text": last_mine}]})
    monkeypatch.setattr(cp, "is_streaming", lambda _h: False)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 3.1)
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: state["front"])
    monkeypatch.setattr(cp, "page_url", lambda _h: state["url"])
    monkeypatch.setattr(cp, "press_keys", lambda *_a, **_k: state.update(sent=state["sent"] + 1))
    monkeypatch.setattr(cp, "confirm_sent", lambda _h: True)
    mgr._shell_send_waits = [{"hwnd": 5, "url": CHAT_1, "expected": expected, "group": [r],
                              "until": 9999999999}]

    mgr._retry_shell_send_waits()
    assert state["sent"] == 0
    assert len(mgr._shell_send_waits) == (1 if change == "other_window" else 0)


def test_issue_301_auto_waits_before_putting_into_streaming_chat(mgr, monkeypatch):
    mgr._shell_results = [_result(text="python a.py\n끝")]
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 10.0)
    monkeypatch.setattr(cp, "is_streaming", lambda _h: True)

    mgr._deliver_shell_results()

    assert mgr.put == [] and mgr._shell_results[0].tried is False


def test_issue_301_duplicate_result_is_not_put_again(mgr, monkeypatch):
    r = _result(text="python a.py\n끝")
    text = sr.message([r])
    state = {"draft": "", "puts": 0, "sent": 0}
    _prepare_real_put(mgr, monkeypatch, state)
    monkeypatch.setattr(cp, "read_messages", lambda _h: {"messages": [{"who": "나", "text": "답 앞 " + text + " 답 뒤"}]})
    monkeypatch.setattr(cp, "append_to_input", lambda *_a: state.update(puts=state["puts"] + 1) or True)

    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, [r])
    assert state["puts"] == state["sent"] == 0


def test_issue_301_unread_last_message_puts_without_sending(mgr, monkeypatch):
    r = _result(text="python a.py\n끝")
    state = {"draft": "", "sent": 0, "puts": 0}
    _prepare_real_put(mgr, monkeypatch, state)
    monkeypatch.setattr(cp, "read_messages", lambda _h: None)
    mgr._shell_results = [r]

    assert cp.Manager._put_shell_results(mgr, 5, CHAT_1, [r])
    assert state["puts"] == 1 and state["sent"] == 0 and mgr._shell_send_waits == []


def test_issue_301_last_pending_line_waits_then_expires_to_put_only(mgr, monkeypatch):
    r = _result(text="python a.py\n앞줄 결과")
    r.pending = "python b.py"
    mgr._shell_results = [r]
    clock = {"now": 100.0}
    monkeypatch.setattr(cp.time, "time", lambda: clock["now"])
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 10.0)
    mgr._deliver_shell_results()
    assert mgr.put == [] and mgr._shell_results == [r]

    clock["now"] = 601.0
    mgr._deliver_shell_results()
    assert mgr.put == [(5, CHAT_1, [r.text])]


def test_issue_301_confirm_check_recognizes_both_signals():
    assert cc.SIGNALS[301]["ok"] == [
        r"확인 신호 — 기다렸다가 결과 보냄: .+ \(ISSUE-301\)",
        r"확인 신호 — 이미 보내셔서 결과 안 넣음: .+ \(ISSUE-301\)",
    ]
