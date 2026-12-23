"""recruit(ISSUE-059) 시험 — 실제 Chrome·UIA·google.env·매니저 없이 대역과 tmp_path 만 쓴다."""
import json
import subprocess
import types
from datetime import datetime
from pathlib import Path

import pytest

import foreman as fm
import recruit as rc


@pytest.fixture(autouse=True)
def _isolate_dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("UTIL_WORKER_FOREMAN__PLANS_DIR", str(tmp_path / "groups"))
    monkeypatch.setattr(rc, "recruit_log_path", lambda: tmp_path / "data" / "recruits.jsonl")


def _fake_np(tmp_path, cfg=None, env_path=None):
    fake_file = tmp_path / "fake_new_profile.py"
    fake_file.write_text("# stub\n", encoding="utf-8")
    shared = cfg if cfg is not None else {
        "group_prompts": {
            "깃허브": {"project_name": "깃허브 작업", "instructions": "지침 내용"},
        },
        "memo_accounts": {},
        "chat_history": {},
    }

    def group_prompt_config(group, c=None):
        entry = ((shared if c is None else c).get("group_prompts") or {}).get(group) or {}
        return (entry.get("project_name") or "").strip(), (entry.get("instructions") or "").strip()

    def parse_steps(text):
        return [s.strip().lower() for s in text.split(",") if s.strip()]

    def format_dry_run_table(numbers, group, steps, c=None):
        return f"[미리 보기 --dry-run] 그룹: {group} | 번호: {','.join(numbers)} | 단계: {','.join(steps)}"

    return types.SimpleNamespace(
        __file__=str(fake_file),
        read_shared_config=lambda: shared,
        group_prompt_config=group_prompt_config,
        google_env_path=lambda: env_path,
        parse_steps=parse_steps,
        format_dry_run_table=format_dry_run_table,
    )


def test_school_numbers_parses_aliases_and_missing_file(tmp_path):
    env_file = tmp_path / "google.env"
    env_file.write_text(
        "\n".join([
            "# 주석",
            "GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=학생180",
            "GOOGLE_WALLPAPER_ACCOUNT_1_EMAIL=unused-1",
            "GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD=unused-pw",
            'GOOGLE_WALLPAPER_ACCOUNT_2_ALIAS="181"',
            "GOOGLE_WALLPAPER_ACCOUNT_3_ALIAS=선생님",
            "GOOGLE_WALLPAPER_ACCOUNT_4_ALIAS='창수'",
        ]),
        encoding="utf-8",
    )
    assert rc.school_numbers(env_file) == {"180", "181"}
    assert rc.school_numbers(tmp_path / "missing.env") == set()
    assert rc.school_numbers(None) == set()


def test_unsorted_candidates_filters_and_sorts():
    state = {
        "groups": [
            {
                "name": "미분류",
                "cards": [
                    {"name": "창수", "key": "Profile 1", "sid": "s:teacher", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "199", "key": "Profile 2", "sid": "s:199", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "182", "key": "Profile 3", "sid": "s:182", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "183", "key": "Profile 4", "sid": "s:183", "open": False, "viewing": True, "hwnd": 0},
                    {"name": "184", "key": "Profile 5", "sid": "s:184", "open": True, "viewing": False, "hwnd": 11, "status": "답하는 중"},
                    {"name": "185", "key": "Profile 6", "sid": "s:185", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "181", "key": "Profile 7", "sid": "s:181", "open": True, "viewing": False, "hwnd": 12, "status": "끝남"},
                    {"name": "186", "key": "Profile 8", "sid": "s:186", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "180", "key": "Profile 9", "sid": "s:180", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "179", "key": "Profile 10", "sid": "s:179", "open": True, "viewing": False, "hwnd": 13, "status": "끝남"},
                ],
            },
            {
                "name": "깃허브",
                "cards": [
                    {"name": "170", "key": "Profile 20", "sid": "s:170", "open": False, "viewing": False, "hwnd": 0},
                ],
            },
        ]
    }
    numbers = {"170", "179", "180", "181", "182", "183", "184", "185", "186"}
    cfg = {
        "memo_accounts": {"Profile 3": "메모 계정"},
        "chat_history": {
            "s:179": {"https://claude.ai/chat/1": {"title": "옛 일"}},
            "s:185": {"https://claude.ai/chat/2": {"title": "옛 일"}},
        },
    }
    cands = rc.unsorted_candidates(state, numbers, cfg)
    assert [c["number"] for c in cands] == ["180", "186", "181", "185", "179"]
    assert cands[0] == {
        "number": "180",
        "key": "Profile 9",
        "fresh": True,
        "open": False,
        "why": "새 계정·창 닫힘",
    }
    assert cands[2]["why"] == "새 계정·창 열림"
    assert cands[3]["why"] == "기록 있음·창 닫힘"
    assert cands[4]["why"] == "기록 있음·창 열림"


def test_parse_setup_output():
    text = "\n".join([
        "[180] 시작 (그룹: 깃허브)",
        "[180] login: ✔ 로그인 완료",
        "[180] project: ⏭ 이미 같은 지침",
        "[180] group: ✔ 깃허브로 옮김",
        "[180] connect: 👀 GitHub 를 이 계정으로 연결해 주세요",
        "[181] 멈춤(login): 전화번호 확인 필요",
        "[182] 오류(project): TimeoutError: 시간 초과",
    ])
    parsed = rc.parse_setup_output(text)
    assert parsed["login"] == ("✗", "전화번호 확인 필요")
    assert parsed["project"] == ("✗", "TimeoutError: 시간 초과")
    assert parsed["group"] == ("✔", "깃허브로 옮김")
    assert parsed["connect"] == ("👀", "GitHub 를 이 계정으로 연결해 주세요")

    ok_parsed = rc.parse_setup_output(
        "[180] login: ✔ 로그인됨\n[180] project: ⏭ 이미 됨\n[180] connect: 👀 GitHub 연결\n"
    )
    assert ok_parsed == {
        "login": ("✔", "로그인됨"),
        "project": ("⏭", "이미 됨"),
        "connect": ("👀", "GitHub 연결"),
    }


def test_cmd_recruit_dry_run(tmp_path, monkeypatch, capsys):
    cfg = {
        "group_prompts": {"깃허브": {"project_name": "깃허브", "instructions": "지침"}},
        "memo_accounts": {},
        "chat_history": {"s:180": {"chat": {}}},
    }
    state = {
        "groups": [
            {
                "name": "미분류",
                "cards": [
                    {"name": "180", "key": "Profile 1", "sid": "s:180", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "181", "key": "Profile 2", "sid": "s:181", "open": False, "viewing": False, "hwnd": 0},
                    {"name": "182", "key": "Profile 3", "sid": "s:182", "open": True, "viewing": False, "hwnd": 5, "status": "끝남"},
                ],
            }
        ]
    }
    monkeypatch.setattr(rc, "_new_profile", lambda: _fake_np(tmp_path, cfg=cfg))
    monkeypatch.setattr(rc, "school_numbers", lambda _p: {"180", "181", "182"})
    monkeypatch.setattr(fm, "call", lambda m, p: state)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("dry-run must not call subprocess.run"))

    rc.cmd_recruit(["깃허브", "--dry-run"])

    out = capsys.readouterr().out
    assert "181" in out
    assert "[미리 보기 --dry-run] 그룹: 깃허브 | 번호: 181" in out
    assert not rc.recruit_log_path().exists()


def test_cmd_recruit_actual_eyes_and_failure(tmp_path, monkeypatch, capsys):
    np = _fake_np(tmp_path)
    monkeypatch.setattr(rc, "_new_profile", lambda: np)
    monkeypatch.setattr(rc, "school_numbers", lambda _p: {"180"})
    monkeypatch.setattr(rc, "wait_user_idle", lambda: True)

    eyes_out = "\n".join([
        "[180] 시작 (그룹: 깃허브)",
        "[180] login: ✔ 로그인 완료",
        "[180] project: ⏭ 이미 있음",
        "[180] group: ✔ 옮김",
        "[180] connect: 👀 GitHub 를 이 계정으로 연결해 주세요",
    ])
    calls = []

    def fake_run_eyes(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return types.SimpleNamespace(returncode=0, stdout=eyes_out, stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run_eyes)
    rc.cmd_recruit(["깃허브", "180"])

    out = capsys.readouterr().out
    assert "👀 선생님 할 일(보고 '선생님 할 일'에 넣을 것): 180 GitHub 를 이 계정으로 연결해 주세요" in out
    assert calls[0][1]["env"]["PYTHONIOENCODING"] == "utf-8"
    assert calls[0][1]["timeout"] == 1500
    assert calls[0][0][2:5] == ["setup", "180", "--group"]
    lines = rc.recruit_log_path().read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert "@" not in lines[0]
    rec = json.loads(lines[0])
    assert rec["group"] == "깃허브"
    assert rec["number"] == "180"
    assert rec["steps"]["connect"][0] == "👀"

    fail_out = "\n".join([
        "[180] login: ✔ 로그인 완료",
        "[180] 멈춤(project): 저장 단추 못 찾음",
    ])
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, **kwargs: types.SimpleNamespace(returncode=1, stdout=fail_out, stderr=""),
    )
    rc.cmd_recruit(["깃허브", "180", "--now"])
    out2 = capsys.readouterr().out
    assert "✗ project: 저장 단추 못 찾음 — 다시: python foreman.py recruit 깃허브 180 --steps settings,project,connect,push,group" in out2


def test_recruit_summary_does_not_claim_github_group_was_entered(capsys):
    parsed = {
        "connect": ("👀", "GitHub 승인 필요"),
        "group": ("⏭", "GitHub 연결 단계가 안 끝나 그룹은 그대로 둠 — GitHub 승인 필요"),
    }
    rc._print_summary("깃허브", "180", ["connect", "group"], parsed)
    out = capsys.readouterr().out
    assert "→ 깃허브 준비 끝" not in out
    assert "그룹 이동 안 함" in out


def test_recruit_summary_push_denied_says_obsidian(capsys):
    done = {k: ("✔", "됨") for k in ("project", "connect", "group")} | {"push": ("⏭", "푸시 권한 없음 (41초)")}
    rc._print_summary("깃허브", "190", ["project", "connect", "push", "group"], done)
    out = capsys.readouterr().out
    assert "✅ 190 → 옵시디언 준비 끝" in out and "→ 깃허브 준비 끝" not in out


def test_wait_user_idle_and_now_skips_wait(tmp_path, monkeypatch, capsys):
    seq = iter([10, 30, 200])
    sleeps = []
    assert rc.wait_user_idle(min_idle=120, max_wait=1800, sleep=sleeps.append, idle=lambda: next(seq)) is True
    assert sleeps == [15.0, 15.0]
    out = capsys.readouterr().out
    assert out.count("선생님이 PC 를 쓰는 중 — 2분 쉬면 시작") == 1

    sleeps2 = []
    assert rc.wait_user_idle(min_idle=120, max_wait=30, sleep=sleeps2.append, idle=lambda: 10) is False
    assert sum(sleeps2) == 30

    monkeypatch.setattr(rc, "_new_profile", lambda: _fake_np(tmp_path))
    monkeypatch.setattr(rc, "school_numbers", lambda _p: {"180"})
    monkeypatch.setattr(rc, "wait_user_idle", lambda: pytest.fail("--now must skip wait_user_idle"))
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, **kwargs: types.SimpleNamespace(
            returncode=0,
            stdout="[180] login: ✔ 됨\n[180] settings: ⏭ 이미 켜짐\n[180] project: ✔ 됨\n[180] group: ✔ 됨\n[180] connect: ⏭ 없음\n[180] push: ✔ 푸시 됨 (30초)\n",
            stderr="",
        ),
    )
    rc.cmd_recruit(["깃허브", "180", "--now"])
    assert "✅ 180 → 깃허브 준비 끝 — 다음 바퀴 idle 에 나옴" in capsys.readouterr().out


def test_check_report_warns_for_unmentioned_recruit_eyes():
    recruits = [
        {"time": "2026-12-19T15:00:00", "group": "깃허브", "number": "180", "steps": {"connect": ["👀", "GitHub 연결"]}},
        {"time": "2026-12-19T15:05:00", "group": "깃허브", "number": "181", "steps": {"login": ["✔", "됨"]}},
    ]
    warns = fm.check_report("# 보고\n## 한 일\n- 없음\n", None, None, None, [], recruits=recruits)
    assert any("⚠ recruit 180(깃허브) 👀/✗ 남음" in w for w in warns)
    assert not any("181" in w for w in warns)

    warns_ok = fm.check_report("# 보고\n## 남은 일\n- 180 커넥터 연결 필요\n", None, None, None, [], recruits=recruits)
    assert not any("recruit 180" in w for w in warns_ok)


def test_idle_section_suggests_recruit_when_no_free_and_todo_exists(tmp_path):
    plan = fm.plan_path("깃허브")
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# 깃허브 작전판\n", encoding="utf-8")

    state = {
        "groups": [
            {
                "name": "깃허브",
                "cards": [
                    {"name": "170", "kind": "run", "status": "답하는 중", "hwnd": 11, "open": True},
                ],
                "board": {
                    "open": [
                        {"id": "T1", "status": "대기", "worker": "", "text": "🤖 일반 작업"},
                        {"id": "T2", "status": "대기", "worker": "", "text": "👀 선생님과 같이 볼 일"},
                        {"id": "T3", "status": "대기", "worker": "170", "text": "이미 맡음"},
                    ]
                },
            }
        ]
    }
    lines = fm.idle_section(state)
    assert lines == ["- 빈 계정 없음, 대기 1 — 미분류 데려오기: python foreman.py recruit 깃허브 --dry-run"]


def test_read_recruits_filters_by_since(tmp_path):
    log = rc.recruit_log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "\n".join([
            json.dumps({"time": "2026-12-19T10:00:00", "group": "깃허브", "number": "180", "steps": {}}, ensure_ascii=False),
            json.dumps({"time": "2026-12-19T15:00:00", "group": "깃허브", "number": "181", "steps": {}}, ensure_ascii=False),
        ]) + "\n",
        encoding="utf-8",
    )
    rows = rc.read_recruits(datetime(2026, 12, 19, 12, 0))
    assert [r["number"] for r in rows] == ["181"]


def test_cmd_recruit_missing_instructions_and_no_candidates(tmp_path, monkeypatch, capsys):
    empty_cfg = {"group_prompts": {"투자": {"project_name": "투자", "instructions": ""}}}
    monkeypatch.setattr(rc, "_new_profile", lambda: _fake_np(tmp_path, cfg=empty_cfg))
    with pytest.raises(SystemExit) as exc:
        rc.cmd_recruit(["투자"])
    assert exc.value.code == 1
    assert "✗ 그 그룹 지침이 매니저에 없음 — 그룹별 설정에서 먼저" in capsys.readouterr().out

    monkeypatch.setattr(rc, "_new_profile", lambda: _fake_np(tmp_path))
    monkeypatch.setattr(rc, "school_numbers", lambda _p: {"180"})
    monkeypatch.setattr(fm, "call", lambda m, p: {"groups": [{"name": "미분류", "cards": []}]})
    rc.cmd_recruit(["깃허브"])
    assert "미분류에 데려올 계정 없음" in capsys.readouterr().out


def test_parse_setup_output_eye_stop_is_not_failure():
    out = rc.parse_setup_output("[179] 멈춤(login): 👀 Claude 새 계정 약관·나이 확인 화면 — 선생님이 체크하고 [계정 만들기] 뒤 다시(ISSUE-155)")
    assert out["login"][0] == "👀"
    assert out["login"][1].startswith("Claude 새 계정 약관")
