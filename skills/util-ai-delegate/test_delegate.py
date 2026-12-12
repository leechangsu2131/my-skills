from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import delegate as d


def use_tmp_data(monkeypatch, tmp_path):
    monkeypatch.setattr(d, "data_dir", lambda skill, *sub, create=True: tmp_path / skill)
    monkeypatch.setattr(d, "env_values", lambda skill=None: {})
    monkeypatch.setattr(d, "_codex_home", lambda name: tmp_path / "codex-home" / name)  # 진짜 ~/.codex 를 읽지 않게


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

    def fake_run(engine, cmd, env, cwd, timeout, input_data=None):
        if cmd[1:2] == ["usage"]:  # 실행 뒤 남은 % 읽기: 다 씀
            return 0, "Gemini Models\tWeekly Limit Remaining\t0%\t2099-01-01T00:00:00Z", ""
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
