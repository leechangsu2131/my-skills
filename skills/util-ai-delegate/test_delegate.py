import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import delegate as d


def use_tmp_data(monkeypatch, tmp_path):
    monkeypatch.setattr(d, "data_dir", lambda skill, *sub, create=True: tmp_path / skill)
    monkeypatch.setattr(d, "env_values", lambda skill=None: {})
    monkeypatch.setattr(d, "_codex_home", lambda name: tmp_path / "codex-home" / name)  # 진짜 ~/.codex 를 읽지 않게
    monkeypatch.setattr(d, "_app_home", lambda: tmp_path / "dot-codex")  # 진짜 ~/.codex/auth.json 도 읽지 않게
    monkeypatch.setattr(d, "_update_agy", lambda: None)  # 시험이 진짜 agy 를 새 판으로 바꾸지 않게
    monkeypatch.setattr(d, "_read_codex_live", lambda name, exe: (None, "시험"))  # 진짜 Codex 를 부르지 않게
    monkeypatch.setattr(d, "_quota_config_path", lambda: tmp_path / "chrome-config.json")  # 진짜 매니저 설정을 안 건드리게


def test_initial_state_and_atomic_save(monkeypatch, tmp_path):
    use_tmp_data(monkeypatch, tmp_path)
    state = d._state()
    assert list(state["codex"]) == ["default"]
    assert list(state["agy"]) == ["default"]
    state["codex"]["a2"] = {"email": "x@example.com", "paused_until": None,
                               "last_used": None, "status": "ok"}
    d._save(state)
    assert d._state()["codex"]["a2"]["email"] == "x@example.com"
    assert not list((tmp_path / d.SKILL).glob("state-*.tmp"))


def test_pause_and_resume_command(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    assert d.main(["pause", "codex", "default", "--hours", "2"]) == 0
    assert d._parse_time(d._state()["codex"]["default"]["paused_until"]) > datetime.now(timezone.utc)
    assert d.main(["resume", "codex", "default"]) == 0
    assert d._state()["codex"]["default"]["paused_until"] is None
    assert "다시 사용 가능" in capsys.readouterr().out


def test_usage_limit_time_detection():
    now = datetime(2026, 12, 12, 0, 0, tzinfo=timezone.utc)
    assert d._resume_time("Usage limit. Try again in 3 days 4 hours", "codex", now) == now + timedelta(days=3, hours=4)
    assert d._resume_time("rate limit, in 45 minutes", "agy", now) == now + timedelta(minutes=45)
    assert d._resume_time("quota resets at 2:30 PM", "codex", now).hour == 14
    assert d._resume_time("429", "agy", now) == now + timedelta(hours=24)


def test_quota_pause_file_is_read_only(monkeypatch, tmp_path):
    config = tmp_path / "config.json"
    until = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    config.write_text('{"quota_pauses":{"codex":{"acct:a@example.com":"' + until + '"}}}', encoding="utf-8")
    monkeypatch.setattr(d, "_quota_config_path", lambda: config)
    row = {"email": "a@example.com", "paused_until": None}
    # 매니저 기록은 손으로 적어 틀릴 수 있어 막는 데 쓰지 않는다(ISSUE-003). 파일도 건드리지 않는다.
    assert d._is_paused("codex", "a1", row) is None
    assert "quota_pauses" in config.read_text(encoding="utf-8")


def test_codex_limits_read_from_session_log(monkeypatch, tmp_path):
    use_tmp_data(monkeypatch, tmp_path)
    sessions = tmp_path / "home" / "sessions" / "2026" / "12" / "12"
    sessions.mkdir(parents=True)
    line = '{"type":"event_msg","payload":{"type":"token_count","rate_limits":{"primary":{"used_percent":31.0,"window_minutes":43200,"resets_at":1799627579},"rate_limit_reached_type":null}}}'
    (sessions / "rollout-x.jsonl").write_text(line + "\n", encoding="utf-8")
    monkeypatch.setattr(d, "_codex_home", lambda name: tmp_path / "home")
    limits = d._read_codex_limits("a2", 0)
    assert limits["used_percent"] == 31.0 and limits["resets_at"].startswith("2027-") and not limits["reached"]


def test_success_prints_final_answer_and_records_last_use(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        assert engine == "codex"
        assert "read-only" in cmd
        assert input_data is None
        output = cmd[cmd.index("-o") + 1]
        open(output, "w", encoding="utf-8").write("PONG")
        return 0, "diagnostic", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "codex", "Reply with exactly: PONG"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("PONG\n")
    assert "engine=codex account=default" in out
    assert d._state()["codex"]["default"]["last_used"]


def test_quota_fails_over_to_next_account(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    state = d._state()
    state["codex"]["a2"] = {"email": "", "paused_until": None, "last_used": None, "status": "ok"}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    calls = []

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        calls.append(env.get("CODEX_HOME"))
        if len(calls) == 1:
            return 1, "", "Usage limit reached. Try again in 3 hours"
        output = cmd[cmd.index("-o") + 1]
        open(output, "w", encoding="utf-8").write("done")
        return 0, "", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "codex", "do it"]) == 0
    assert len(calls) == 2
    assert d._state()["codex"]["default"]["paused_until"]
    assert "done" in capsys.readouterr().out


def test_once_stops_after_failure_but_still_skips_blocked_accounts(monkeypatch, tmp_path):
    """크롬 매니저 '대신 돌리기'(cp#230): 실패한 명령을 다른 계정이 또 돌리지 않는다. 사용량이 막힌 계정은 넘어간다."""
    use_tmp_data(monkeypatch, tmp_path)
    state = d._state()
    for name in ("a2", "a3"):
        state["codex"][name] = {"email": "", "paused_until": None, "last_used": None, "status": "ok"}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    calls = []

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        calls.append(engine)
        return (1, "", "Usage limit reached. Try again in 3 hours") if len(calls) == 1 else (1, "", "boom")

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "codex", "--once", "do it"]) == 1
    assert len(calls) == 2


def test_long_codex_prompt_uses_stdin(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    monkeypatch.setattr(d, "_codex_stdin_supported", lambda exe, env: True)

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        assert cmd[-1] == "-"
        assert len(input_data) == 8000
        open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8").write("ok")
        return 0, "", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "codex", "x" * 8000]) == 0
    assert capsys.readouterr().out.startswith("ok\n")


def test_agy_usage_parsed():
    got = d._parse_agy_usage("Gemini Models\tWeekly Limit Remaining\t6%\t2026-12-18T22:00:57Z\n")
    assert got["used_percent"] == 94
    assert got["resets_at"].startswith("2026-12-18T22:00:57")
    assert d._parse_agy_usage("Error: Please sign in") is None


def test_auto_tries_antigravity_first_then_codex(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    calls = []
    usage_reads = []

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        if cmd[1:2] == ["usage"]:  # 실행 전엔 50% 남음, 실행 뒤엔 다 씀
            usage_reads.append(1)
            left = "50" if len(usage_reads) == 1 else "0"
            return 0, f"Gemini Models\tWeekly Limit Remaining\t{left}%\t2099-01-01T00:00:00Z", ""
        calls.append(engine)
        if engine == "agy":
            return 1, "", "Weekly limit reached"
        open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8").write("done")
        return 0, "", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "do it"]) == 0
    assert calls == ["agy", "codex"]
    agy = d._state()["agy"]["default"]
    assert agy["used_percent"] == 100 and agy["paused_until"].startswith("2099-01-01")


def test_quota_handoff_passes_progress_to_next_account(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    state = d._state()
    state["agy"]["b2"] = {"email": "", "paused_until": None, "last_used": "2000-01-01T00:00:00+00:00", "status": "ok"}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    monkeypatch.setattr(d, "_agy_accounts_per_day", lambda usable, now_local=None: 5)
    prompts = []

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        if cmd[1:2] == ["usage"]:
            return 1, "", ""
        prompts.append(cmd[cmd.index("-p") + 1])
        if len(prompts) == 1:
            return 1, "169에게 T2 보냄", "Individual quota reached. Resets in 166h"
        return 0, "끝", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "agy", "한 바퀴"]) == 0
    assert "169에게 T2 보냄" in prompts[1] and "다시 하지 말고" in prompts[1]
    assert prompts[1].startswith("한 바퀴")


def test_agy_accounts_per_day_follows_pool_size():
    weekday, saturday = datetime(2026, 12, 14, 9), datetime(2026, 12, 12, 9)
    assert (d._agy_accounts_per_day(10, weekday), d._agy_accounts_per_day(10, saturday)) == (2, 4)
    assert (d._agy_accounts_per_day(45, weekday), d._agy_accounts_per_day(45, saturday)) == (10, 20)
    assert (d._agy_accounts_per_day(3, weekday), d._agy_accounts_per_day(3, saturday)) == (1, 1)


def test_agy_account_opened_earlier_this_week_is_not_new():
    now = datetime(2026, 12, 22, 3, tzinfo=timezone.utc)
    assert d._agy_open_this_week({"used_percent": 50, "resets_at": "2026-12-25T11:00:00Z"}, now)
    assert not d._agy_open_this_week({"used_percent": 0, "resets_at": "2026-12-25T11:00:00Z"}, now)   # 안 쓴 새 계정
    assert not d._agy_open_this_week({"used_percent": 99, "resets_at": "2026-12-19T11:00:00Z"}, now)  # 이미 다시 참


def test_agy_new_account_waits_when_todays_accounts_used(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    state = d._state()
    state["agy"]["default"]["last_used"] = now           # 오늘 이미 연 계정(다 씀)
    state["agy"]["default"]["paused_until"] = "2099-01-01T00:00:00+00:00"
    state["agy"]["b2"] = {"email": "", "paused_until": None, "last_used": None, "status": "ok"}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    monkeypatch.setattr(d, "_agy_accounts_per_day", lambda usable, now_local=None: 1)
    calls = []

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        if cmd[1:2] == ["usage"]:
            return 0, "Gemini Models\tWeekly Limit Remaining\t100%\t2099-01-01T00:00:00Z", ""
        calls.append(engine)
        open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8").write("done")
        return 0, "", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "do it"]) == 0
    assert calls == ["codex"]                              # 새 안티그래비티 계정(b2)은 내일로
    assert "몫(계정 1개)" in capsys.readouterr().err


def test_agy_account_opened_today_is_finished_first(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    today = datetime.now().strftime("%Y-%m-%d")
    state = d._state()
    state["agy"]["b2"] = {"email": "", "paused_until": None, "last_used": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "status": "ok", "used_percent": 40.0, "day": {"date": today, "start": 0.0}}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    monkeypatch.setattr(d, "_agy_accounts_per_day", lambda usable, now_local=None: 1)
    used = []

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        if cmd[1:2] == ["usage"]:
            return 0, "Gemini Models\tWeekly Limit Remaining\t60%\t2099-01-01T00:00:00Z", ""
        used.append(env.get("HOME", "default"))
        return 0, "ok", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "agy", "do it"]) == 0
    assert "[util-ai-delegate] engine=agy account=b2" in capsys.readouterr().out


def test_manager_sync_codex_score_and_agy_spent(monkeypatch, tmp_path):
    import json
    use_tmp_data(monkeypatch, tmp_path)
    config = tmp_path / "chrome-config.json"
    config.write_text(json.dumps({"quota_pauses": {"codex": {}, "antigravity": {"acct:b@x.net": "2026-12-01T00:00"}},
                                  "quota_scores": {}, "other": 1,
                                  "profile_options": {"acct:c@x.net": {"unavailable_services": ["codex"]}}}), encoding="utf-8")
    reset = "2026-12-19T08:33:33+00:00"
    assert d._sync_manager("codex", {"email": "A@x.net", "used_percent": 34.0, "resets_at": reset})
    assert d._sync_manager("agy", {"email": "a@x.net", "used_percent": 99.0, "resets_at": reset})
    assert d._sync_manager("agy", {"email": "b@x.net", "used_percent": 40.0, "resets_at": reset})   # 남음 → 지움
    assert not d._sync_manager("codex", {"email": "c@x.net", "used_percent": 10.0, "resets_at": reset})   # × 계정
    assert not d._sync_manager("agy", {"email": "", "used_percent": 10.0})
    got = json.loads(config.read_text(encoding="utf-8"))
    local = d._parse_time(reset).astimezone().strftime("%Y-%m-%dT%H:%M")
    assert got["quota_scores"] == {"acct:a@x.net": 66}
    assert got["quota_pauses"]["codex"] == {"acct:a@x.net": local}
    assert got["quota_pauses"]["antigravity"] == {"acct:a@x.net": local}
    assert got["quota_left"]["antigravity"] == {"acct:b@x.net": {"left": 60, "resets": local}}
    assert got["other"] == 1


def test_settings_read_with_or_without_skill_prefix(monkeypatch):
    # 중앙 .env 읽기는 'UTIL_AI_DELEGATE__' 를 떼고 준다
    assert d._setting("GOOGLE_PW", {"GOOGLE_PW": "a"}) == "a"
    assert d._setting("GOOGLE_PW", {"UTIL_AI_DELEGATE__GOOGLE_PW": "b"}) == "b"
    monkeypatch.setenv("UTIL_AI_DELEGATE__AGY_EXE", "c")
    assert d._setting("AGY_EXE", {}) == "c"


def test_codex_try_again_date_is_read_as_that_day():
    now = datetime(2026, 12, 12, 11, 0, tzinfo=timezone.utc)
    got = d._resume_time("You've hit your usage limit. ... or try again at Dec 31st, 2026 2:17 PM.", "codex", now)
    assert got.astimezone().strftime("%Y-%m-%d %H:%M") == "2026-12-31 14:17"


def test_manager_sync_uses_memo_key_for_memo_accounts(monkeypatch, tmp_path):
    import json
    use_tmp_data(monkeypatch, tmp_path)
    config = tmp_path / "chrome-config.json"
    config.write_text(json.dumps({"memo_accounts": {"memo:1": "Lee@x.net"}, "quota_pauses": {}, "quota_scores": {}}), encoding="utf-8")
    assert d._memo_accounts() == {"lee@x.net": "memo:1"}
    assert d._sync_manager("codex", {"email": "lee@x.net", "used_percent": 20.0, "resets_at": "2026-12-30T00:00:00+00:00"})
    assert json.loads(config.read_text(encoding="utf-8"))["quota_scores"] == {"memo:1": 80}



def test_relogin_keeps_name_email_and_pause(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    state = d._state()
    state["codex"]["yi"] = {"email": "yi@nate.com", "paused_until": "2026-12-31T00:00:00+00:00",
                            "last_used": None, "status": "ok"}
    d._save(state)
    calls = []

    def fake_login(engine, name, email):
        calls.append((engine, name, email))
        st = d._state()
        assert name not in st[engine]   # 다시 로그인하는 동안엔 빠져 있다(_login 이 '이미 등록됨'으로 막지 않게)
        st[engine][name] = {"email": email, "paused_until": None, "last_used": None, "status": "ok"}
        d._save(st)
        return 0

    monkeypatch.setattr(d, "_login", fake_login)
    assert d.main(["relogin", "codex"]) == 0
    assert calls == [("codex", "yi", "yi@nate.com")]   # default 는 빼고
    assert d._state()["codex"]["yi"]["paused_until"] == "2026-12-31T00:00:00+00:00"


def test_relogin_failure_restores_entry(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    state = d._state()
    state["codex"]["yi"] = {"email": "yi@nate.com", "paused_until": None, "last_used": None, "status": "ok"}
    d._save(state)
    monkeypatch.setattr(d, "_login", lambda engine, name, email: 2)
    assert d.main(["relogin", "codex", "yi"]) == 1
    assert d._state()["codex"]["yi"]["status"] == "ok"   # 옛 로그인은 폴더에 그대로 — 기록도 그대로


def test_mail_code_reads_openai_code_and_keys():
    import email.message
    import mail_code as m
    msg = email.message.EmailMessage()
    msg["From"] = "OpenAI <noreply@tm.openai.com>"
    msg["Subject"] = "ChatGPT 코드는 482913입니다"
    msg.set_content("2026년 12월 13일 요청 코드 482913")
    assert m.code_in(msg) == "482913"
    other = email.message.EmailMessage()
    other["From"] = "네이버 <x@naver.com>"
    other["Subject"] = "인증번호 111111"
    assert m.code_in(other) is None
    assert m.key("yi2131@nate.com") == "YI2131_NATE_COM"
    vals = {"MAIL_YI2131_HOTMAIL_COM": "box@naver.com", "MAILPW_BOX_NAVER_COM": "s"}
    assert m.mailbox_for("yi2131@hotmail.com", vals) == ("box@naver.com", None, "s"), "네이버에는 IMAP 으로 비밀번호를 보내지 않는다(ISSUE-123)"
    assert m.mailbox_for("lee@gyo6.net", {})[1] is None


def test_webmail_helpers():
    import pytest
    pytest.importorskip("uiautomation")
    import webmail_code as w
    assert w.site_for("lee@gyo6.net") is w.GYO6 and w.site_for("x@hotmail.com") is w.OUTLOOK
    assert w.site_for("a@naver.com") is w.NAVER and w.site_for("a@nate.com") is None
    assert w._profile_name("lee2131m@naver.com") == "mailbrowser-lee2131m"
    assert w._profile_name("lee@gyo6.net") == "mail-browser"
    assert w._host("https://nid.naver.com/nidlogin.login?url=https://mail.naver.com/") == "nid.naver.com/nidlogin.login"
    text = "Your temporary ChatGPT login code 오후 6:32 Enter this temporary verification code to continue: 482913."
    assert w._code_from_text(text) == "482913"
    assert w._code_from_text("New sign-in to your OpenAI account 2026-10-25") is None


def test_window_id_survives_chrome_manager_grouping():
    """ISSUE-119: 매니저가 창 앱 ID 를 묶음용으로 바꿔도 보관된 원래 값으로 우리 창을 알아본다."""
    import ctypes
    import pytest
    pytest.importorskip("uiautomation")
    import login_clicker as lc
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u.CreateWindowExW.restype = ctypes.c_void_p
    u.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong] + [ctypes.c_int] * 4 + [ctypes.c_void_p] * 4
    u.SetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p]
    u.RemovePropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    u.DestroyWindow.argtypes = [ctypes.c_void_p]
    k.GlobalAddAtomW.restype = ctypes.c_ushort
    hwnd = u.CreateWindowExW(0, "STATIC", "t", 0, 0, 0, 1, 1, None, None, None, None)
    atom = k.GlobalAddAtomW("Chrome.mailbrowserlee2131m")
    try:
        assert u.SetPropW(hwnd, "MySkills.OrigAppId", atom)
        assert lc._aumid(hwnd) == "Chrome.mailbrowserlee2131m"
    finally:
        u.RemovePropW(hwnd, "MySkills.OrigAppId")
        u.DestroyWindow(hwnd)
        k.GlobalDeleteAtom(atom)


def test_empty_or_denied_run_is_not_success():
    """ISSUE-008: 정상 종료라도 답이 비면 실패, headless 권한 거절은 denied."""
    denied = 'jetski: no output produced — a tool required the "command" permission that headless mode cannot prompt for, so it was auto-denied.'
    assert d._failure_kind("agy", 0, denied, "") == "denied"
    assert d._failure_kind("agy", 0, "", "") == "error"
    assert d._failure_kind("codex", 0, "", "끝냈습니다") == "ok"
    assert d._failure_kind("codex", 1, "usage limit reached, try again in 2 hours", "") == "quota"


def test_shared_block_keeps_human_text_and_replaces_old_block():
    """ISSUE-009: 계정마다 같은 공용 지식 안내 — 사람이 쓴 지침은 그대로, 묶음만 바뀜."""
    first = d.merge_shared_block("", "A")
    assert d.SHARED_BEGIN in first and "A" in first
    mine = "내 지침\n\n" + first
    again = d.merge_shared_block(mine, "B")
    assert again.startswith("내 지침") and "B" in again and "\nA\n" not in again
    assert again.count(d.SHARED_BEGIN) == 1


def test_words_in_work_output_are_not_login_or_quota(monkeypatch, tmp_path, capsys):
    """ISSUE-017: 시간 초과로 끝난 긴 일의 출력 속 '401'·'429'·'quota' 때문에 로그인 안 됨·사용량 막힘이 되지 않는다."""
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    work = ("읽음: test_delegate.py:401: rate limit, 429, unauthorized, auto-denied\n"
            + "".join(f"작업 {i} 번째 줄\n" for i in range(60)) + "app.py:401: assert ok\n응답 429개 처리")
    monkeypatch.setattr(d, "_run_process", lambda *a, **k: (124, "", work + "\n시간 초과 (1800초)"))
    d.main(["run", "--engine", "codex", "--account", "default", "일"])
    entry = d._state()["codex"]["default"]
    assert entry["status"] == "error" and not entry["paused_until"]


def test_real_cli_errors_at_end_are_still_detected():
    """ISSUE-017: 끝에 뜨는 진짜 오류 문구는 그대로 알아본다."""
    head = "".join(f"작업 {i}\n" for i in range(60))
    kind = lambda engine, err: d._failure_kind(engine, 1, d._error_tail("", head + err), "")
    assert kind("codex", "ERROR: last status: 429 Too Many Requests") == "quota"
    assert kind("codex", "You've hit your usage limit.") == "quota"
    assert kind("codex", "unexpected status 401 Unauthorized") == "login"
    assert kind("codex", "HTTP 401") == "login"
    assert kind("agy", "error 429") == "quota"
    assert kind("agy", "Individual quota reached") == "quota"
    assert kind("agy", "You are not logged in") == "login"


def test_state_waits_when_file_is_briefly_locked(monkeypatch, tmp_path):
    """ISSUE-128: 다른 실행이 같은 순간에 쓰면 윈도우가 잠깐 거절한다 — 기다렸다 다시 하고, 끝내 못 읽으면 빈 목록으로 넘어가지 않는다."""
    import pytest
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    state = d._state()
    state["codex"]["keep"] = {"email": "k@x"}
    d._save(state)
    path, real_read, real_replace, left = d._paths()[1], Path.read_text, d.os.replace, {"read": 2, "replace": 2}

    def locked(kind, real):
        def call(*args, **kw):
            if left[kind] > 0:
                left[kind] -= 1
                raise PermissionError(13, "잠깐 잠김")
            return real(*args, **kw)
        return call

    monkeypatch.setattr(Path, "read_text", locked("read", real_read))
    monkeypatch.setattr(d.os, "replace", locked("replace", real_replace))
    state = d._state()
    assert "keep" in state["codex"]
    state["codex"]["more"] = {"email": "m@x"}
    d._save(state)
    assert {"keep", "more"} <= set(d._state()["codex"]) and left == {"read": 0, "replace": 0}
    left["read"] = float("inf")
    clock = iter(range(10 ** 6))
    monkeypatch.setattr(d.time, "monotonic", lambda: next(clock))   # 진짜로 5초 기다리지 않게
    with pytest.raises(PermissionError):
        d._state()
    assert "keep" in real_read(path, encoding="utf-8")


def test_refresh_keeps_changes_made_while_reading(monkeypatch, tmp_path):
    """ISSUE-017: 남은 %를 읽는 동안 다른 실행이 고친 상태(계정 빼기·더하기·마지막 사용)를 덮어쓰지 않는다."""
    use_tmp_data(monkeypatch, tmp_path)
    row = {"email": "", "paused_until": None, "last_used": None, "status": "ok"}
    state = d._state()
    state["agy"]["old"] = dict(row)
    d._save(state)

    def read(name):
        other = d._state()   # 읽는 동안 다른 창이 고침
        other["agy"].pop("old", None)
        other["codex"]["new"] = dict(row)
        other["agy"]["default"]["last_used"] = "2026-12-13T00:00:00+00:00"
        d._save(other)
        return {"used_percent": 40.0, "resets_at": None}

    monkeypatch.setattr(d, "_read_agy_limits", read)
    d._accounts(refresh=True)
    after = d._state()
    assert "old" not in after["agy"] and "new" in after["codex"]
    assert after["agy"]["default"]["last_used"] == "2026-12-13T00:00:00+00:00"
    assert after["agy"]["default"]["used_percent"] == 40.0


# ── Codex 앱 대화 이어 쓰기(continue)·앱 계정(app-account) ──
import base64 as _b64
import json as _json
import sqlite3 as _sq


def _jwt(email):
    body = _b64.urlsafe_b64encode(_json.dumps({"email": email}).encode()).decode().rstrip("=")
    return f"hdr.{body}.sig-SECRET"


def _auth(path, email):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json.dumps({"tokens": {"id_token": _jwt(email), "access_token": "TOKEN-SECRET"}}), encoding="utf-8")


def app_setup(monkeypatch, tmp_path, end_events, accounts=("b1", "b2")):
    use_tmp_data(monkeypatch, tmp_path)
    home = tmp_path / "dot-codex"
    home.mkdir()
    monkeypatch.setattr(d, "_app_home", lambda: home)
    _auth(home / "auth.json", "me@x")
    rollout = tmp_path / "rollout.jsonl"
    rows = [{"timestamp": t, "type": "event_msg", "payload": p} for t, p in end_events]
    rollout.write_text("\n".join(_json.dumps(r) for r in rows), encoding="utf-8")
    con = _sq.connect(home / "state_5.sqlite")
    con.execute("create table threads (id text, rollout_path text, cwd text, title text, updated_at int, archived int)")
    con.execute("insert into threads values ('old','x','\\\\?\\C:\\nope','다른 일',1,0)")
    con.execute("insert into threads values ('T1', ?, ?, '/worker-foreman 홈페이지', 2, 0)", ("\\\\?\\" + str(rollout), str(tmp_path)))
    con.commit(); con.close()
    state = d._state()
    for n in accounts:
        state["codex"][n] = {"email": "", "paused_until": None, "last_used": None, "status": "ok"}
        _auth(tmp_path / d.SKILL / "accounts" / "codex" / n / "auth.json", f"{n}@x")
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    return home, rollout


LIMIT = ("2026-12-14T22:42:00Z", {"type": "task_complete", "error": {"message": "You've hit your usage limit. try again at Dec 22nd, 2026 1:21 PM."}})


def test_threads_pick_foreman_and_strip_prefix(monkeypatch, tmp_path):
    app_setup(monkeypatch, tmp_path, [LIMIT])
    rows = d._app_threads()
    assert rows[0]["id"] == "T1" and not rows[0]["rollout_path"].startswith("\\\\?\\")


def test_thread_state_running_stale_and_limit(monkeypatch, tmp_path):
    p = tmp_path / "r.jsonl"
    now = datetime.now(timezone.utc)
    p.write_text(_json.dumps({"type": "event_msg", "timestamp": now.isoformat(), "payload": {"type": "task_started"}}), encoding="utf-8")
    assert d._thread_state(p)[0] == "도는 중"
    p.write_text(_json.dumps({"type": "event_msg", "timestamp": (now - timedelta(hours=1)).isoformat(), "payload": {"type": "task_started"}}), encoding="utf-8")
    assert d._thread_state(p)[0] == "멈춤"
    p.write_text(_json.dumps({"type": "event_msg", "timestamp": "2026-12-14T22:42:00Z", "payload": LIMIT[1]}), encoding="utf-8")
    assert d._thread_state(p)[0] == "사용량 끊김"


def test_running_thread_is_not_touched(monkeypatch, tmp_path):
    app_setup(monkeypatch, tmp_path, [(datetime.now(timezone.utc).isoformat(), {"type": "task_started"})])
    monkeypatch.setattr(d, "_run_process", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run")))
    assert d.main(["continue", "--prompt", "이어서", "--switch"]) == 2


def test_limit_switches_account_and_resumes_same_thread(monkeypatch, tmp_path, capsys):
    home, rollout = app_setup(monkeypatch, tmp_path, [LIMIT])
    seen = []

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        seen.append((cmd, env["CODEX_HOME"], _json.loads((home / "auth.json").read_text())["tokens"]["id_token"]))
        if len(seen) == 1:   # 첫 계정도 막힘 → 다음 계정
            return 1, "", "ERROR: You've hit your usage limit. try again at Dec 22nd, 2026 1:21 PM."
        open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8").write("이어서 끝냄")
        with open(rollout, "a", encoding="utf-8") as f:
            f.write("\n" + _json.dumps({"type": "event_msg", "timestamp": "2026-12-15T09:00:00Z", "payload": {"type": "task_complete"}}))
        return 0, "", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["continue", "--prompt", "이어서", "--switch"]) == 0
    assert [c[0][1:3] for c in seen] == [["exec", "resume"]] * 2 and all("T1" in c[0] for c in seen)
    assert seen[0][1] == str(home) and _jwt("b1@x") == seen[0][2] and _jwt("b2@x") == seen[1][2]
    st = d._state()
    assert st["app_account"] == "b2" and st["codex"]["default"]["paused_until"] and st["codex"]["b1"]["paused_until"]
    backups = tmp_path / d.SKILL / "app-auth"
    assert _jwt("me@x") in (backups / "original.json").read_text()
    out = capsys.readouterr().out
    assert "이어서 끝냄" in out and "b2@x" in out and "SECRET" not in out


def test_limit_without_switch_does_not_change_account(monkeypatch, tmp_path, capsys):
    home, _ = app_setup(monkeypatch, tmp_path, [LIMIT])
    monkeypatch.setattr(d, "_run_process", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run")))
    assert d.main(["continue", "--prompt", "이어서"]) == 3
    assert _jwt("me@x") in (home / "auth.json").read_text()


def test_same_email_account_is_skipped_and_restore(monkeypatch, tmp_path, capsys):
    home, _ = app_setup(monkeypatch, tmp_path, [LIMIT], accounts=("dup", "b2"))
    _auth(tmp_path / d.SKILL / "accounts" / "codex" / "dup" / "auth.json", "me@x")   # 앱 계정과 같은 사람
    assert d._next_accounts(d._state(), "default") == ["b2"]
    assert d.main(["app-account", "--next"]) == 0 and _jwt("b2@x") in (home / "auth.json").read_text()
    assert d.main(["app-account", "--restore"]) == 0 and _jwt("me@x") in (home / "auth.json").read_text()
    assert d._state()["app_account"] == "default"
    assert "SECRET" not in capsys.readouterr().out


def test_dry_run_changes_nothing(monkeypatch, tmp_path, capsys):
    home, _ = app_setup(monkeypatch, tmp_path, [LIMIT])
    assert d.main(["continue", "--prompt", "이어서", "--switch", "--dry-run"]) == 0
    assert d._state()["codex"]["default"]["paused_until"] is None and _jwt("me@x") in (home / "auth.json").read_text()
    assert "쓸 계정 순서: b1, b2" in capsys.readouterr().out


def test_active_writer_stops_without_switching_more(monkeypatch, tmp_path, capsys):
    home, _ = app_setup(monkeypatch, tmp_path, [LIMIT])
    calls = []
    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        calls.append(1)
        return 1, "", "Error: thread/resume failed: thread T1 already has an active writer (code -32600)"
    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["continue", "--prompt", "이어서", "--switch"]) == 4
    assert len(calls) == 1 and d._state()["codex"]["b1"]["paused_until"] is None   # 계정을 막힘으로 적지 않음
    assert "active writer" in capsys.readouterr().out


def test_old_limit_in_rollout_is_not_read_as_new_failure(monkeypatch, tmp_path, capsys):
    app_setup(monkeypatch, tmp_path, [LIMIT])
    monkeypatch.setattr(d, "_run_process", lambda *a, **k: (1, "", "Error: something else"))
    assert d.main(["continue", "--prompt", "이어서", "--switch"]) == 1
    assert d._state()["codex"]["b1"]["paused_until"] is None and "something else" in capsys.readouterr().out


def test_restart_app_quits_resumes_and_reopens_even_on_failure(monkeypatch, tmp_path, capsys):
    app_setup(monkeypatch, tmp_path, [("2026-12-15T08:00:00Z", {"type": "task_complete"})])
    order = []
    monkeypatch.setattr(d, "_quit_app", lambda: order.append("quit") or True)
    monkeypatch.setattr(d, "_start_app", lambda: order.append("start"))
    def boom(*a, **k):
        order.append("run")
        raise RuntimeError("x")
    monkeypatch.setattr(d, "_run_process", boom)
    try:
        d.main(["continue", "--prompt", "이어서", "--restart-app"])
    except RuntimeError:
        pass
    assert order == ["quit", "run", "start"]


def test_restart_app_refuses_when_another_thread_runs(monkeypatch, tmp_path, capsys):
    home, _ = app_setup(monkeypatch, tmp_path, [("2026-12-15T08:00:00Z", {"type": "task_complete"})])
    busy = tmp_path / "busy.jsonl"
    busy.write_text(_json.dumps({"type": "event_msg", "timestamp": datetime.now(timezone.utc).isoformat(), "payload": {"type": "task_started"}}), encoding="utf-8")
    con = _sq.connect(home / "state_5.sqlite")
    con.execute("insert into threads values ('B', ?, '', '다른 일 도는 중', 3, 0)", (str(busy),))
    con.commit(); con.close()
    monkeypatch.setattr(d, "_quit_app", lambda: (_ for _ in ()).throw(AssertionError("must not quit")))
    assert d.main(["continue", "--thread", "T1", "--prompt", "이어서", "--restart-app"]) == 2
    assert "도는 중" in capsys.readouterr().out


# ── PC 전용 계정(only_pc)·default 이메일 맞추기 (ISSUE-110) ──

def test_pinned_account_for_this_pc_is_chosen_first_despite_later_last_used(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setenv("COMPUTERNAME", "home-pc")
    state = d._state()
    state["codex"]["default"]["last_used"] = "2026-12-01T00:00:00+00:00"
    state["codex"]["other"] = {"email": "o@x", "paused_until": None, "last_used": "2026-12-02T00:00:00+00:00", "status": "ok"}
    state["codex"]["pinned"] = {"email": "p@x", "paused_until": None, "last_used": "2026-12-19T00:00:00+00:00", "status": "ok", "only_pc": "home-pc"}
    d._save(state)
    assert d._state()["codex"]["pinned"]["only_pc"] == "HOME-PC"
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        if engine == "agy":
            return (0, "Gemini Models\tWeekly Limit Remaining\t50%\t2099-01-01T00:00:00Z", "") if cmd[1:2] == ["usage"] else (0, "ok", "")
        open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8").write("ok")
        return 0, "", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "codex", "do it"]) == 0
    assert "engine=codex account=pinned" in capsys.readouterr().out
    # 엔진 순서는 그대로(auto + --write 없음 → agy 먼저)
    assert d.main(["run", "do it"]) == 0
    assert "engine=agy account=default" in capsys.readouterr().out


def test_account_pinned_to_other_pc_is_skipped_in_auto(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setenv("COMPUTERNAME", "OFFICE")
    state = d._state()
    state["codex"]["default"]["paused_until"] = "2099-01-01T00:00:00+00:00"
    state["codex"]["home_only"] = {"email": "h@x", "paused_until": None, "last_used": None, "status": "ok", "only_pc": "HOME"}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    monkeypatch.setattr(d, "_run_process", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not run")))
    assert d.main(["run", "--engine", "codex", "do it"]) == 3


def test_explicit_account_uses_other_pc_pinned_account(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setenv("COMPUTERNAME", "OFFICE")
    state = d._state()
    state["codex"]["home_only"] = {"email": "h@x", "paused_until": None, "last_used": None, "status": "ok", "only_pc": "HOME"}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8").write("forced")
        return 0, "", ""

    monkeypatch.setattr(d, "_run_process", fake_run)
    assert d.main(["run", "--engine", "codex", "--account", "home_only", "do it"]) == 0
    assert "engine=codex account=home_only" in capsys.readouterr().out


def test_sync_default_email_clears_old_pause_and_usage(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    home = tmp_path / "dot-codex"
    _auth(home / "auth.json", "new@naver.com")
    state = d._state()
    state["codex"]["default"].update(
        email="old@gmail.com",
        paused_until="2099-01-01T00:00:00+00:00",
        used_percent=100.0,
        resets_at="2099-01-01T00:00:00+00:00",
        day={"date": "2026-12-19", "start": 50.0},
    )
    d._save(state)
    assert d.main(["accounts"]) == 0
    out = capsys.readouterr().out
    assert "new@naver.com" in out
    entry = d._state()["codex"]["default"]
    assert entry["email"] == "new@naver.com"
    assert entry["paused_until"] is None
    assert entry["used_percent"] is None
    assert entry["resets_at"] is None
    assert entry["day"] is None


def test_pin_pc_by_email_and_clear_and_accounts_label(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setenv("COMPUTERNAME", "pc")
    state = d._state()
    state["codex"]["default"]["email"] = "yi2131@naver.com"
    state["codex"]["eunjung"] = {"email": "ej@gmail.com", "paused_until": None, "last_used": None, "status": "ok"}
    d._save(state)
    assert d.main(["pin-pc", "codex", "--email", "YI2131@naver.com"]) == 0
    assert d._state()["codex"]["default"]["only_pc"] == "PC"
    assert d.main(["pin-pc", "codex", "eunjung", "--pc", "home"]) == 0
    assert d._state()["codex"]["eunjung"]["only_pc"] == "HOME"
    assert d.main(["accounts"]) == 0
    out = capsys.readouterr().out
    assert "사용 가능 [PC 전용]" in out
    assert "사용 가능 [HOME 전용]" in out
    assert d.main(["pin-pc", "codex", "--email", "yi2131@naver.com", "--clear"]) == 0
    assert d._state()["codex"]["default"]["only_pc"] is None
    assert d.main(["accounts"]) == 0
    out = capsys.readouterr().out
    assert "[PC 전용]" not in out
    assert "[HOME 전용]" in out


def test_window_open_needs_a_first_message():
    """ISSUE-114: 안 시작한 안티그래비티는 '다시 참'이 늘 지금+7일, 지난 날짜는 다시 찬 것."""
    now = datetime(2026, 12, 23, tzinfo=timezone.utc)
    at = lambda **kw: (now + timedelta(**kw)).isoformat()
    assert not d._window_open("agy", {"used_percent": 0, "resets_at": at(days=7)}, now)
    assert d._window_open("agy", {"used_percent": 0, "resets_at": at(days=6, hours=23)}, now)   # 1% 도 안 썼지만 시작함
    assert d._window_open("agy", {"used_percent": 40, "resets_at": at(days=2)}, now)
    assert not d._window_open("agy", {"used_percent": 100, "resets_at": at(days=-3)}, now)
    assert d._window_open("codex", {"used_percent": 0, "resets_at": at(days=30)}, now)
    assert not d._window_open("codex", {"used_percent": None, "resets_at": None}, now)


def test_start_windows_sends_only_to_refilled_accounts(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    now = datetime.now(timezone.utc)
    iso = lambda **kw: (now + timedelta(**kw)).isoformat()
    row = lambda mail, **kw: {"email": mail, "status": "ok", "paused_until": None, "last_used": "2026-12-12T00:00:00+00:00", **kw}
    d._save({"codex": {"default": row("c@x")}, "agy": {
        "default": row("same@x"), "same": row("same@x"), "busy": row("busy@x"), "gone": row("gone@x", status="login"),
        "other": row("other@x", only_pc="다른PC")}})
    reads = {"busy": {"used_percent": 30.0, "resets_at": iso(days=3)}}
    monkeypatch.setattr(d, "_read_agy_limits", lambda n: reads.get(n, {"used_percent": 0.0, "resets_at": iso(days=7, minutes=1)}))
    sent = []
    def fake_run(args):
        sent.append((args.engine, args.account))
        entry = d._state()["agy"][args.account]
        entry["last_used"] = now.isoformat()
        d._save_entry("agy", args.account, entry)
        return 0
    monkeypatch.setattr(d, "_run", fake_run)
    assert d.main(["start", "agy", "--dry-run"]) == 0 and sent == []
    assert "시작시킬 계정 1개: agy/same" in capsys.readouterr().out
    assert d.main(["start", "agy"]) == 0 and sent == [("agy", "same")]
    assert not d._agy_started_today(d._state()["agy"]["same"])   # 하루 몫에 안 셈


def test_refresh_reports_accounts_it_could_not_read(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d, "_read_agy_limits", lambda n: None)
    d.main(["accounts", "--refresh"])
    assert "못 읽어 옛 값 그대로인 계정 1개: default" in capsys.readouterr().out


def test_agy_waits_while_exe_is_missing(monkeypatch, tmp_path):
    exe = tmp_path / "agy.exe"
    naps = []
    monkeypatch.setattr(d.time, "sleep", lambda s: (naps.append(s), len(naps) == 2 and exe.write_text("x")))
    monkeypatch.setattr(d.subprocess, "run", lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="ok", stderr=""))
    assert d._run_process("agy", [str(exe), "usage"], {}, None, 5)[0] == 0 and len(naps) == 2


def test_scheduled_start_waits_for_soon_refill_and_logs(monkeypatch, tmp_path):
    """ISSUE-114: 지난주와 같은 시각에 돌면 몇 초 차이로 놓친다 — 20분 안에 찰 계정은 기다렸다 보낸다."""
    use_tmp_data(monkeypatch, tmp_path)
    now = datetime.now(timezone.utc)
    iso = lambda **kw: (now + timedelta(**kw)).isoformat()
    row = lambda mail, at: {"email": mail, "status": "ok", "paused_until": None, "used_percent": 50.0, "resets_at": at}
    state = {"codex": {"default": row("a@x", iso(minutes=5)), "late": row("b@x", iso(hours=3))}, "agy": {}}
    assert 300 <= d._start_wait_seconds(state, ["codex"], now) <= 360
    assert d._start_wait_seconds({"codex": {"late": state["codex"]["late"]}}, ["codex"], now) == 0
    d._save(state)
    slept = []
    monkeypatch.setattr(d.time, "sleep", slept.append)
    assert d.main(["start", "codex", "--dry-run", "--scheduled"]) == 0
    assert len(slept) == 1 and "기다림" in (tmp_path / d.SKILL / "start.log").read_text(encoding="utf-8")


def test_agy_nearly_spent_account_goes_after_ones_with_room():
    now = datetime(2026, 12, 24, 7, 0, tzinfo=timezone.utc)
    later = "2026-12-30T00:00:00+00:00"
    assert d._agy_low({"used_percent": 98.0, "resets_at": later}, now)
    assert not d._agy_low({"used_percent": 60.0, "resets_at": later}, now)
    assert not d._agy_low({"used_percent": 98.0, "resets_at": "2026-12-24T06:00:00+00:00"}, now)   # 이미 다시 참
    assert not d._agy_low({}, now)


def test_agy_run_picks_account_with_room_first(monkeypatch, tmp_path, capsys):
    use_tmp_data(monkeypatch, tmp_path)
    state = d._state()
    row = {"email": "", "paused_until": None, "status": "ok", "resets_at": "2099-01-01T00:00:00+00:00"}
    state["agy"] = {"low": {**row, "used_percent": 98.0, "last_used": "2000-01-01T00:00:00+00:00"},
                    "room": {**row, "used_percent": 20.0, "last_used": "2026-01-01T00:00:00+00:00"}}
    d._save(state)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "fake-cli")
    monkeypatch.setattr(d, "_run_process", lambda engine, cmd, *a, **k:
                        (0, "Gemini Models\tWeekly Limit Remaining\t60%\t2099-01-01T00:00:00Z", "") if cmd[1:2] == ["usage"] else (0, "ok", ""))
    assert d.main(["run", "--engine", "agy", "do it"]) == 0
    assert "account=room" in capsys.readouterr().out


def _live(used, resets, reached=None):
    return {"rateLimits": {"primary": {"usedPercent": used, "windowDurationMins": 43200, "resetsAt": int(resets.timestamp())},
                           "rateLimitReachedType": reached}}


def test_codex_live_leaves_reset_empty_until_first_message():
    """ISSUE-118: 안 시작한 코덱스는 '다시 참'이 늘 지금+30일 — 적어 두면 start 가 시작한 계정으로 보고 건너뛴다."""
    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    fresh = d._parse_codex_live(_live(0, now + timedelta(days=30)), now)
    assert fresh["used_percent"] == 0 and fresh["resets_at"] is None and not d._window_open("codex", fresh, now)
    begun = d._parse_codex_live(_live(0, now + timedelta(days=5)), now)   # 1% 도 안 썼지만 시작함
    assert d._window_open("codex", begun, now)
    spent = d._parse_codex_live(_live(100, now + timedelta(days=2), "rate_limit_reached"), now)
    assert spent["reached"] and spent["resets_at"] == "2026-12-26T12:00:00+00:00"
    assert d._parse_codex_live({}, now) is None


def test_refresh_codex_fixes_manager_cells(monkeypatch, tmp_path, capsys):
    """ISSUE-118: 다시 찬 계정이 매니저에 0 으로 남던 것 · 엣지 계정은 엣지 칸에 · 사람이 건 막힘은 안 풂(ISSUE-121)."""
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "codex")
    monkeypatch.setattr(d, "_read_agy_limits", lambda n: None)
    future = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(timespec="seconds")
    row = lambda mail, **kw: {"email": mail, "status": "ok", "paused_until": None, "last_used": None, **kw}
    d._save({"codex": {"default": row("e@x"), "full": row("f@x", used_percent=100.0, resets_at="2026-12-01T00:00:00+00:00"),
                       "spent": row("s@x"), "held": row("h@x", paused_until=future, held=True), "auto": row("t@x", paused_until=future), "out": row("o@x", used_percent=40.0)}, "agy": {}})
    config = tmp_path / "chrome-config.json"
    config.write_text(_json.dumps({"quota_scores": {"edge:acct:e@x": 100, "acct:f@x": 0},
                                   "quota_pauses": {"codex": {"acct:f@x": "2026-12-25T16:27"}}}), encoding="utf-8")
    reads = {"default": {"used_percent": 25.0, "resets_at": future, "reached": False},
             "full": {"used_percent": 0.0, "resets_at": None, "reached": False},
             "spent": {"used_percent": 100.0, "resets_at": future, "reached": True},
             "held": {"used_percent": 10.0, "resets_at": future, "reached": False},
             "auto": {"used_percent": 10.0, "resets_at": future, "reached": False}}
    monkeypatch.setattr(d, "_read_codex_live", lambda n, exe: (reads.get(n), "다시 로그인 필요"))
    d.main(["accounts", "--refresh"])
    saved, rows = _json.loads(config.read_text(encoding="utf-8")), d._state()["codex"]
    assert saved["quota_scores"]["edge:acct:e@x"] == 75 and "acct:e@x" not in saved["quota_scores"]
    assert saved["quota_scores"]["acct:f@x"] == 100 and "acct:f@x" not in saved["quota_pauses"]["codex"]
    assert rows["spent"]["paused_until"] == future and rows["held"]["paused_until"] == future
    assert rows["auto"]["paused_until"] is None   # 도구가 짐작해 적은 막힘은 실제로 남아 있으면 풂
    assert "acct:o@x" not in saved["quota_scores"] and "acct:o@x" not in saved["quota_read"]["codex"]   # 못 읽은 옛 값은 안 적음
    assert saved["quota_read"]["codex"]["edge:acct:e@x"]
    assert rows["out"]["used_percent"] == 40.0
    assert "코덱스 남은 양을 못 읽어 옛 값 그대로인 계정 1개: out(다시 로그인 필요)" in capsys.readouterr().out


def test_refresh_codex_clears_false_login_mark(monkeypatch, tmp_path, capsys):
    """ISSUE-127: 사용량이 읽히면 로그인된 것 — 묵은 '로그인 안 됨'을 풀어 start 가 빠뜨리지 않게. 못 읽으면 그대로."""
    use_tmp_data(monkeypatch, tmp_path)
    monkeypatch.setattr(d, "_exe", lambda engine, env: "codex")
    config = tmp_path / "chrome-config.json"
    config.write_text("{}", encoding="utf-8")
    row = lambda mail: {"email": mail, "status": "login", "paused_until": None, "last_used": None}
    d._save({"codex": {"alive": row("a@x"), "dead": row("d@x")}, "agy": {}})
    reads = {"alive": {"used_percent": 0.0, "resets_at": None, "reached": False}}
    monkeypatch.setattr(d, "_read_codex_live", lambda n, exe: (reads.get(n), "다시 로그인 필요"))
    assert d.main(["start", "codex", "--dry-run"]) == 0
    rows = d._state()["codex"]
    assert rows["alive"]["status"] == "ok" and rows["dead"]["status"] == "login"
    target = capsys.readouterr().out.split("기간을 시작시킬 계정")[1]   # default 줄은 도구가 스스로 만들어 함께 나온다
    assert "codex/alive" in target and "codex/dead" not in target


def test_help_texts_print(capsys):
    """ISSUE-127: 도움말 글의 % 는 %% 로 — 아니면 그 명령의 --help 가 오류로 죽는다."""
    import pytest
    for command in ("run", "continue", "app-account", "accounts", "start", "add", "add-all", "relogin", "pause", "resume", "pin-pc", "remove"):
        with pytest.raises(SystemExit) as stop:
            d.main([command, "--help"])
        assert stop.value.code == 0
    capsys.readouterr()


def test_codex_live_talks_to_app_server(monkeypatch, tmp_path):
    """앱 서버와 주고받는 차례 — 대화(turn)는 보내지 않는다(사용량이 안 들게)."""
    import sys
    real = d._read_codex_live
    use_tmp_data(monkeypatch, tmp_path)
    assert real("a", sys.executable) == (None, "로그인 안 됨")
    home = tmp_path / "codex-home" / "a"
    home.mkdir(parents=True)
    (home / "auth.json").write_text("{}", encoding="utf-8")
    server = tmp_path / "server.py"
    server.write_text("""import json, os, sys
for line in sys.stdin:
    m = json.loads(line)
    open(os.path.join(os.environ["CODEX_HOME"], "seen.txt"), "a").write(m["method"] + "\\n")
    if m["method"] == "initialize":
        print("not json", flush=True)
        print(json.dumps({"id": 1, "result": {}}), flush=True)
    if m["method"] == "account/rateLimits/read":
        print(json.dumps({"id": 2, "result": {"rateLimits": {"primary": {"usedPercent": 29}}}}), flush=True)
""", encoding="utf-8")
    popen = d.subprocess.Popen
    monkeypatch.setattr(d.subprocess, "Popen", lambda cmd, **kw: popen([sys.executable, str(server)], **kw))
    limits, _ = real("a", "codex")
    assert limits["used_percent"] == 29.0
    assert (home / "seen.txt").read_text().split() == ["initialize", "initialized", "account/rateLimits/read"]


def test_quiet_window_redraws_after_manager_reset_and_falls_back(monkeypatch):
    """ISSUE-120: 매니저가 모양을 되돌린 창은 다시 안 보이게 · pywin32 없는 PC 는 전처럼 앞으로."""
    import pytest
    pytest.importorskip("uiautomation")
    import login_clicker as lc
    import quiet_window as q
    fronted = []
    monkeypatch.setattr(q, "bring_front", fronted.append)
    monkeypatch.setattr(q, "qv", None)
    lc._bring_front(5)
    assert fronted == [5]
    did, shown, marks = [], {7: 0}, set()
    monkeypatch.setattr(q, "qv", SimpleNamespace(
        _shown=shown, marked=lambda h: h in marks, nudge=lambda h: None,
        hide=lambda h: (did.append("hide"), shown.pop(h, None)),
        show=lambda h: (did.append("show"), shown.update({h: 0}), marks.add(h), True)[-1]))
    monkeypatch.setattr(q, "win32gui", SimpleNamespace(GetForegroundWindow=lambda: 1, IsIconic=lambda h: False))
    monkeypatch.setattr(q, "_guard", object())
    monkeypatch.setattr(q.time, "sleep", lambda s: None)
    lc._bring_front(7)
    lc._bring_front(7)
    assert did == ["hide", "show"] and fronted == [5]
    marks.clear()   # 매니저가 되돌림 → 읽기 전에 다시
    q.keep(7)
    q.keep(8)       # 우리 창이 아니면 안 건드림
    assert did == ["hide", "show"] * 2
    q.reveal(7)     # 사람에게 넘긴 창은 다시 숨기지 않는다
    q.keep(7)
    assert did == ["hide", "show"] * 2 + ["hide"] and fronted == [5, 7]


def test_protected_naver_id_asks_person_once(monkeypatch, capsys):
    """ISSUE-120: 네이버 보호조치 화면이면 그 창을 앞으로 꺼내 알리고, 로그인을 거듭하지 않는다."""
    import pytest
    pytest.importorskip("uiautomation")
    import webmail_code as w
    win = SimpleNamespace(NativeWindowHandle=9)
    monkeypatch.setattr(w, "_docs", lambda: [(win, None, "https://nid.naver.com/user2/help/idSafetyRelease")])
    monkeypatch.setattr(w, "_named", lambda doc, depth=40: [SimpleNamespace(Name="회원님의 아이디를 보호하고 있습니다.", ControlTypeName="TextControl")])
    opened, shown = [], []
    monkeypatch.setattr(w, "_open", opened.append)
    monkeypatch.setattr(w.quiet_window, "reveal", shown.append)
    monkeypatch.setattr(w, "OPENED", [9])
    monkeypatch.setattr(w, "BLOCKED", set())
    assert w._inbox("a@naver.com", {}) is None and w._inbox("a@naver.com", {}) is None
    assert shown == [9] and len(opened) == 1 and w.OPENED == []
    assert "보호조치" in capsys.readouterr().out


def test_naver_login_presses_once_then_rests(monkeypatch, tmp_path, capsys):
    """ISSUE-123: 자동 로그인은 한 번만 누른다. 막히면 창을 꺼내 사람에게 넘기고, 다시 돌려도 24시간은 안 누른다."""
    import pytest
    pytest.importorskip("uiautomation")
    import webmail_code as w
    win = SimpleNamespace(NativeWindowHandle=9)
    filled, pressed, opened, shown, docs, clock = [], [], [], [], [], [1e9]
    box = lambda name, kind: SimpleNamespace(Name=name, ControlTypeName=kind,
                                             GetPattern=lambda _: SimpleNamespace(SetValue=filled.append))
    login = [box("아이디 또는 전화번호", "EditControl"), box("비밀번호", "EditControl"), box("IP 보안", "ButtonControl"),
             box("패스키 로그인", "ButtonControl"), box("로그인", "ButtonControl")]
    screen = {"now": login}
    monkeypatch.setattr(w.naver_login, "central_env_path", lambda: tmp_path / ".env")
    monkeypatch.setattr(w.time, "time", lambda: clock[0])
    monkeypatch.setattr(w.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(w, "_docs", lambda: docs)
    monkeypatch.setattr(w, "_named", lambda doc, depth=40: screen["now"])
    monkeypatch.setattr(w, "_press", lambda c: pressed.append(c.Name) or True)
    monkeypatch.setattr(w.quiet_window, "reveal", shown.append)

    def open_(url):
        opened.append(url)
        docs.append((win, None, "https://nid.naver.com/nidlogin.login?url=https://mail.naver.com/"))
        w.OPENED.append(9)
    monkeypatch.setattr(w, "_open", open_)

    def fresh():   # 새로 켠 프로그램처럼
        for name, empty in (("OPENED", []), ("BLOCKED", set()), ("TOLD", set()), ("TRIED", {})):
            monkeypatch.setattr(w, name, empty)
        docs.clear(); opened.clear(); shown.clear(); screen["now"] = login
    vals = {"MAILPW_A_NAVER_COM": "x"}

    fresh()
    assert w._inbox("a@naver.com", vals) is None and w._inbox("a@naver.com", vals, 60) is None
    assert pressed == ["로그인"] and filled == ["a", "x"], "단추는 한 번, 보안 설정은 안 건드림"
    assert len(opened) == 1 and shown == [9] and w.OPENED == [] and capsys.readouterr().out.count("NEED_LOGIN") == 1
    docs[:] = [(win, None, "https://mail.naver.com/v2/folders/0/all")]   # 사람이 로그인함 → 이어서 쓰고 닫을 창
    screen["now"] = [box("메일", "ListItemControl")]
    assert w._inbox("a@naver.com", vals) is win and w.OPENED == [9]

    fresh()
    assert w._inbox("a@naver.com", vals) is None and pressed == ["로그인"] and shown == [9], "다시 켜도 쉼"
    fresh()
    clock[0] += 25 * 3600
    monkeypatch.setattr(w, "_press", lambda c: pressed.append(c.Name) or docs.__setitem__(
        0, (win, None, "https://mail.naver.com/v2/folders/0/all")) or screen.__setitem__("now", [box("메일", "ListItemControl")]) or True)
    assert w._inbox("a@naver.com", vals) is win and pressed == ["로그인"] * 2 and shown == []
    assert w.naver_login._tries("a", "x")[-1]["ok"] is True


def test_hand_pause_survives_agy_refresh_until_resume(monkeypatch, tmp_path):
    """ISSUE-121: 사람이 건 안티그래비티 쉬기는 새로 읽어도 남고 매니저에도 ⏸ 로 보인다."""
    use_tmp_data(monkeypatch, tmp_path)
    d._save({"codex": {}, "agy": {"a": {"email": "a@x", "status": "ok"}}})
    config = tmp_path / "chrome-config.json"
    config.write_text("{}", encoding="utf-8")
    soon = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(timespec="seconds")
    monkeypatch.setattr(d, "_read_agy_limits", lambda n: {"used_percent": 30.0, "resets_at": soon} if n == "a" else None)
    d.main(["pause", "agy", "a", "--hours", "48"])
    d.main(["accounts", "--refresh"])
    entry = d._state()["agy"]["a"]
    assert d._is_paused("agy", "a", entry) and entry["used_percent"] == 30.0
    assert "acct:a@x" in _json.loads(config.read_text(encoding="utf-8"))["quota_pauses"]["antigravity"]
    d.main(["resume", "agy", "a"])
    d.main(["accounts", "--refresh"])
    assert not d._is_paused("agy", "a", d._state()["agy"]["a"])
    assert "acct:a@x" not in _json.loads(config.read_text(encoding="utf-8"))["quota_pauses"]["antigravity"]


def test_codex_spent_elsewhere_is_skipped_before_running(monkeypatch, tmp_path, capsys):
    """ISSUE-121: 다른 곳에서 다 쓴 계정은 맡기기 전에 알아채고 다음 계정으로."""
    use_tmp_data(monkeypatch, tmp_path)
    row = lambda mail, used: {"email": mail, "status": "ok", "last_used": used}
    d._save({"codex": {"default": row("z@x", "2026-12-03T00:00:00+00:00"), "a": row("a@x", "2026-12-01T00:00:00+00:00"),
                       "b": row("b@x", "2026-12-02T00:00:00+00:00")}, "agy": {}})
    soon = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(timespec="seconds")
    monkeypatch.setattr(d, "_exe", lambda engine, env: "codex")
    monkeypatch.setattr(d, "_read_codex_live", lambda n, exe: ({"used_percent": 100.0 if n == "a" else 5.0, "resets_at": soon, "reached": n == "a"}, ""))
    ran = []

    def fake(engine, cmd, env, cwd, timeout, data=None):
        ran.append(env["CODEX_HOME"])
        open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8").write("답")
        return 0, "답", ""

    monkeypatch.setattr(d, "_run_process", fake)
    assert d.main(["run", "--engine", "codex", "일"]) == 0
    assert len(ran) == 1 and ran[0].endswith("b") and d._state()["codex"]["a"]["paused_until"] == soon


def test_agy_fake_home_keeps_real_documents(monkeypatch, tmp_path):
    """가짜 홈으로 돌려도 기록은 진짜 '내 문서'에 남는다(ISSUE-122)."""
    import skill_env
    monkeypatch.delenv("MY_SKILLS_DOCUMENTS", raising=False)
    monkeypatch.setattr(d, "_account_dir", lambda *_a: tmp_path / "acc")
    real = skill_env.documents_dir()
    env = d._agy_home_env("262a165", {})
    assert env["USERPROFILE"].startswith(str(tmp_path)) and env["MY_SKILLS_DOCUMENTS"] == str(real)
    out = subprocess.run([sys.executable, "-c", "import skill_env; print(ascii(str(skill_env.data_dir('x', create=False))))"],
                         env={**os.environ, **env}, cwd=Path(skill_env.__file__).parent, capture_output=True, text=True)
    assert out.stdout.strip() == ascii(str(real / "my-skills-data" / "x")), out.stderr
    assert "MY_SKILLS_DOCUMENTS" not in d._agy_home_env("default", {})
