"""new_profile.py 의 화면 없는 부분 — 계정 찾기·다음 폴더 번호·창 앱 ID."""
import pytest

import new_profile as n


def _env(tmp_path, text):
    p = tmp_path / "google.env"
    p.write_text(text, encoding="utf-8")
    return p


def test_account_by_student_alias(tmp_path):
    p = _env(tmp_path, "# 주석\nGOOGLE_WALLPAPER_ACCOUNT_01_ALIAS=학생176\nGOOGLE_WALLPAPER_ACCOUNT_01_EMAIL=a@x.net\n"
                       "GOOGLE_WALLPAPER_ACCOUNT_01_PASSWORD=p1\nGOOGLE_WALLPAPER_ACCOUNT_02_ALIAS=학생177\n"
                       "GOOGLE_WALLPAPER_ACCOUNT_02_EMAIL=\"b@x.net\"\nGOOGLE_WALLPAPER_ACCOUNT_02_PASSWORD=p2\n")
    assert n.account("177", p) == ("b@x.net", "p2")
    assert n.account("176", p) == ("a@x.net", "p1")


def test_account_plain_number_alias_and_missing(tmp_path):
    p = _env(tmp_path, "GOOGLE_WALLPAPER_ACCOUNT_03_ALIAS=1427\nGOOGLE_WALLPAPER_ACCOUNT_03_EMAIL=c@x.net\n")
    assert n.account("1427", p) == ("c@x.net", "")
    with pytest.raises(n.Stop):
        n.account("999", p)


def test_next_free_folder_skips_used_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(n, "USER_DATA", tmp_path)
    (tmp_path / "Profile 33").mkdir()   # Local State 에서 빠졌어도 폴더가 남아 있으면 피한다
    cache = {"Default": {}, "Profile 9": {}, "Profile 32": {}}
    assert n.next_free_folder(cache) == "Profile 34"
    assert n.next_free_folder({}) == "Profile 34"


def test_aumid_for():
    assert n.aumid_for("Default") == "Chrome"
    assert n.aumid_for("Profile 31") == "Chrome.UserData.Profile31"


def test_folder_for_ignores_case():
    cache = {"Profile 31": {"user_name": "X@Y.net"}, "Profile 30": {"user_name": ""}}
    assert n.folder_for("x@y.net", cache) == "Profile 31"
    assert n.folder_for("z@y.net", cache) is None


def test_missing_number_is_added_like_other_school_accounts(tmp_path):
    """12-18: 학교 번호 계정(학생179…)은 줄이 없어도 다른 학생 줄과 같은 꼴로 더한다."""
    env = tmp_path / "google.env"
    env.write_text("GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=학생177\nGOOGLE_WALLPAPER_ACCOUNT_1_EMAIL=x177@school.example\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD=pw\nGOOGLE_WALLPAPER_ACCOUNT_2_ALIAS=학생178\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_2_EMAIL=x178@school.example\nGOOGLE_WALLPAPER_ACCOUNT_2_PASSWORD=pw\n",
                   encoding="utf-8")
    assert n.account("179", env) == ("x179@school.example", "pw")
    assert "GOOGLE_WALLPAPER_ACCOUNT_3_ALIAS=학생179" in env.read_text(encoding="utf-8")
    assert n.account("179", env) == ("x179@school.example", "pw")      # 두 번째는 더하지 않고 읽음
    assert env.read_text(encoding="utf-8").count("학생179") == 1


def test_no_guess_when_accounts_differ(tmp_path):
    env = tmp_path / "google.env"
    env.write_text("GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=학생177\nGOOGLE_WALLPAPER_ACCOUNT_1_EMAIL=x177@school.example\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD=pw\nGOOGLE_WALLPAPER_ACCOUNT_2_ALIAS=학생178\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_2_EMAIL=x178@school.example\nGOOGLE_WALLPAPER_ACCOUNT_2_PASSWORD=other\n",
                   encoding="utf-8")
    import pytest
    with pytest.raises(n.Stop):
        n.account("179", env)
    assert "학생179" not in env.read_text(encoding="utf-8")


def test_startup_urls_reads_secure_preferences_first(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(n, "USER_DATA", tmp_path)
    d = tmp_path / "Profile 9"
    d.mkdir()
    (d / "Preferences").write_text(json.dumps({"session": {"restore_on_startup": 4, "startup_urls": ["https://x"]}}), encoding="utf-8")
    (d / "Secure Preferences").write_text(json.dumps({"session": {"restore_on_startup": 4, "startup_urls": ["https://claude.ai/new"]}}), encoding="utf-8")
    assert n.startup_urls("Profile 9") == ["https://claude.ai/new"]
    (d / "Secure Preferences").write_text(json.dumps({"session": {"restore_on_startup": 1}}), encoding="utf-8")
    assert n.startup_urls("Profile 9") is None       # '중단한 위치에서 계속'
    (d / "Secure Preferences").write_text("{}", encoding="utf-8")
    assert n.startup_urls("Profile 9") == ["https://x"]
    assert n.startup_urls("Profile 99") is None


def test_setup_dry_run_table_and_connectors(monkeypatch, capsys):
    monkeypatch.setattr(n, "read_shared_config", lambda *a, **kw: {
        "group_prompts": {"홈페이지": {"project_name": "홈페이지 제작", "instructions": "[claude-web-170]\n공통 지침"}}
    })
    monkeypatch.setattr(n, "_ensure_uia", lambda: (_ for _ in ()).throw(AssertionError("dry-run 에서 UIA 호출 금지")))
    monkeypatch.setattr(n, "launch", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("dry-run 에서 Chrome 실행 금지")))
    assert n.main(["setup", "180", "181", "--group", "홈페이지", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "180" in out and "181" in out
    assert "홈페이지 제작" in out
    assert "GitLab" in out and "Supabase" in out and "연결(connect)" in out

    # 모르는 그룹은 연결 칸 없음
    assert n.main(["setup", "180", "--group", "없는그룹", "--dry-run"]) == 0
    out2 = capsys.readouterr().out
    assert "180" in out2 and "없는그룹" in out2
    assert "연결" not in out2 and "connect" not in out2


def test_setup_result_table_skip_and_retry_failed_only(monkeypatch, capsys):
    monkeypatch.setattr(n, "_ensure_uia", lambda: None)
    monkeypatch.setattr(n, "account", lambda num: (f"acct{num}@example.net", "pw!"))
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 36")
    monkeypatch.setattr(n, "read_shared_config", lambda *a, **kw: {"group_prompts": {}})
    monkeypatch.setattr(n, "step_login", lambda *a, **kw: ("⏭", "이미 claude.ai 로그인됨"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: ("👀", "매니저를 켜고 다시"))
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: ("👀", "GitLab·Supabase 를 이 계정으로 연결해 주세요"))

    code = n.main(["setup", "180", "--group", "홈페이지"])
    out = capsys.readouterr().out
    assert code == 1
    assert "⏭(이미 claude.ai 로그인됨)" in out
    assert "✗(그룹 지침이 비어 있음" in out
    assert "👀(매니저를 켜고 다시)" in out
    assert "👀(GitLab·Supabase 를 이 계정으로 연결해 주세요)" in out

    # 실패한 단계(또는 수정 후 재실행)에서 이미 된 단계는 ⏭, project 만 ✔
    monkeypatch.setattr(n, "step_project", lambda *a, **kw: ("✔", "프로젝트 '홈페이지' 지침 저장·확인"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: ("⏭", "이미 '홈페이지' 그룹에 있음"))
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: ("⏭", "이미 모든 커넥터 연결됨"))
    code2 = n.main(["setup", "180", "--group", "홈페이지"])
    out2 = capsys.readouterr().out
    assert code2 == 0
    assert "180 | ⏭(이미 claude.ai 로그인됨) | ✔ | ⏭(이미 '홈페이지' 그룹에 있음) | ⏭(이미 모든 커넥터 연결됨)" in out2

    # 실패한 단계만 골라서 실행
    assert n.main(["setup", "180", "--group", "홈페이지", "--steps", "project"]) == 0


def test_setup_project_empty_instructions_and_uia_order_and_mismatch(monkeypatch):
    # 그룹 지침이 비면 ✗
    assert n.step_project("180", "Profile 36", "홈페이지", cfg={"group_prompts": {}}) == (
        "✗", "그룹 지침이 비어 있음 — 매니저 그룹별 설정에서 먼저"
    )

    calls = []
    pasted = []
    monkeypatch.setattr(n, "project_open_or_create", lambda folder, name: (calls.append(("create", name)) or "created"))
    monkeypatch.setattr(n, "project_read_instructions", lambda folder: (calls.append(("read", folder)) or ""))
    monkeypatch.setattr(n, "project_paste_instructions", lambda folder, text: (calls.append(("paste", text)), pasted.append(text)))
    monkeypatch.setattr(n, "project_save_instructions", lambda folder: calls.append(("save", folder)))
    monkeypatch.setattr(n, "project_reload_and_read", lambda folder: (calls.append(("reload_read", folder)) or pasted[-1]))

    cfg = {"group_prompts": {"홈페이지": {"project_name": "홈페이지", "instructions": "[claude-web-163] ← 이름\n\n규칙 본문"}}}
    mark, _ = n.step_project("180", "Profile 36", "홈페이지", cfg=cfg)
    assert mark == "✔"
    assert [c[0] for c in calls] == ["create", "read", "paste", "save", "reload_read"]
    assert pasted[0].startswith("[claude-web-180] ← 이름\n\n규칙 본문")

    # 이미 같은 지침이면 ⏭ (paste/save 안 함)
    calls.clear()
    monkeypatch.setattr(n, "project_read_instructions", lambda folder: "[claude-web-180] ← 이름\n\n규칙 본문\n")
    closed = []
    monkeypatch.setattr(n, "project_close_instructions", lambda folder: closed.append(folder))
    mark2, _ = n.step_project("180", "Profile 36", "홈페이지", cfg=cfg)
    assert mark2 == "⏭" and closed == ["Profile 36"]
    assert [c[0] for c in calls] == ["create"]

    # 다시 읽은 글이 다르면 ✗
    monkeypatch.setattr(n, "project_read_instructions", lambda folder: "")
    monkeypatch.setattr(n, "project_reload_and_read", lambda folder: "다른 글")
    mark3, why3 = n.step_project("180", "Profile 36", "홈페이지", cfg=cfg)
    assert mark3 == "✗" and "다름" in why3


def test_setup_group_queue_and_manager_off(tmp_path, monkeypatch):
    import dashboard
    missing_info = tmp_path / "nope.json"
    # 매니저 꺼짐 → 👀 (공유 config 직접 수정 금지)
    assert n.step_group("180", "Profile 36", "u180@example.net", "홈페이지",
                        cfg={"groups": []}, info_path=missing_info) == ("👀", "매니저를 켜고 다시")

    # 매니저 켜짐 대역(DashboardServer) → 명령 큐에 move_group 들어감
    info_path = tmp_path / "dashboard.json"
    srv = dashboard.DashboardServer(port=0, info_path=info_path)
    srv.set_state({"updated": "10:00:00", "groups": [{"name": "미분류", "cards": [{"key": "Profile 36"}]}], "log": []})
    srv.start()
    try:
        mark, _ = n.step_group("180", "Profile 36", "u180@example.net", "홈페이지",
                               cfg={"groups": []}, info_path=info_path, confirm_wait=0)
        assert mark == "✔"
        assert srv.actions.get_nowait() == {"action": "move_group", "key": "Profile 36", "hwnd": 0, "group": "홈페이지"}

        # 이미 그 그룹에 있으면 ⏭
        srv.set_state({"updated": "10:00:01", "groups": [{"name": "홈페이지", "cards": [{"key": "Profile 36"}]}], "log": []})
        mark2, _ = n.step_group("180", "Profile 36", "u180@example.net", "홈페이지",
                                cfg={"groups": []}, info_path=info_path, confirm_wait=0)
        assert mark2 == "⏭" and srv.actions.empty()
    finally:
        srv.stop()


def test_setup_does_not_leak_email_or_password(tmp_path, monkeypatch, capsys):
    secret_email = "secret262a180@sc.gyo6.net"
    secret_pw = "S3cr3tPw!987"
    env = _env(tmp_path, f"GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=학생180\n"
                         f"GOOGLE_WALLPAPER_ACCOUNT_1_EMAIL={secret_email}\n"
                         f"GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD={secret_pw}\n")
    monkeypatch.setenv("GOOGLE_WALLPAPER_ENV", str(env))
    monkeypatch.setattr(n, "_ensure_uia", lambda: None)
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 36")
    monkeypatch.setattr(n, "read_shared_config", lambda *a, **kw: {"group_prompts": {}})
    # 오류 메시지에 실수로 이메일/비밀번호가 들어와도 출력에서 가려져야 함
    monkeypatch.setattr(n, "step_login", lambda *a, **kw: (_ for _ in ()).throw(
        n.Stop(f"로그인 실패: {secret_email} / {secret_pw}")))

    assert n.main(["setup", "180", "--group", "홈페이지"]) == 1
    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert secret_email not in combined and secret_pw not in combined

    # dry-run 에도 안 나옴
    assert n.main(["setup", "180", "--group", "홈페이지", "--dry-run"]) == 0
    captured2 = capsys.readouterr()
    assert secret_email not in captured2.out and secret_pw not in captured2.out


def test_pick_google_account_prefers_data_identifier_hyperlink_and_connectors_missing():
    class Ctrl:
        def __init__(self, ctype, name):
            self.ControlTypeName = ctype
            self.Name = name

    # outer ListItemControl 이 먼저 나와도 HyperlinkControl([data-identifier]) 을 우선 고름(ISSUE-117)
    ctrls = [Ctrl("ListItemControl", "a@sc.gyo6.net 전체"), Ctrl("HyperlinkControl", "a@sc.gyo6.net")]
    picked = n.pick_google_account_ctrl(ctrls, "a@sc.gyo6.net")
    assert picked.ControlTypeName == "HyperlinkControl"

    # 커넥터 화면: GitLab 은 연결됨, Supabase 는 연결 단추만 있음
    conn_ctrls = [
        Ctrl("TextControl", "GitLab"), Ctrl("ButtonControl", "연결 해제"),
        Ctrl("TextControl", "Supabase"), Ctrl("ButtonControl", "연결"),
    ]
    assert n.connectors_missing(conn_ctrls, ["GitLab", "Supabase"]) == ["Supabase"]
    assert n.connectors_missing([Ctrl("TextControl", "GitLab"), Ctrl("TextControl", "연결됨")], ["GitLab"]) == []
