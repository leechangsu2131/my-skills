"""new_profile.py 의 화면 없는 부분 — 계정 찾기·다음 폴더 번호·창 앱 ID."""
import sys

import pytest

import new_profile as n


def test_issue169_connector_signals_and_permission_parse():
    class C:
        def __init__(self, name, kind="ButtonControl"):
            self.Name, self.ControlTypeName = name, kind
    assert n.group_connectors("투자") == ["GitLab", "Google Drive", "Google Docs", "Google Sheets"]
    assert n.group_connectors("옵시디언") == ["GitLab", "Google Sheets", "Notion"]
    assert n.group_connectors("홈페이지") == ["GitLab", "Vercel", "Supabase"]
    assert "claude에 google docs 추가" in n._connector_add_btn_names("Google Docs")
    assert n._permission_current("승인 필요, 쓰기/삭제 도구: 모든 도구에 대한 권한", "쓰기/삭제 도구") == "승인 필요"
    assert n._permission_current("항상 허용, 읽기 전용 도구: 모든 도구에 대한 권한", "읽기 전용 도구") == "항상 허용"
    assert n._is_connector_connected_here([C("gitlab 추가 옵션")], ["https://claude.ai/plugins/id/x"], "GitLab")
    assert not n._is_connector_connected_here([C("인증됨 정보"), C("투자 추가 옵션")], ["https://claude.ai/plugins/id/x"], "GitLab")
    assert n.PLUGIN_DETAIL_URLS["Google Docs"].endswith("plugin_01F7zEuKbSuoefSykF28qRRZ")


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
    monkeypatch.setattr(n, "step_settings", lambda *a, **kw: ("⏭", "필요한 기능 이미 모두 켜짐"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: ("👀", "매니저를 켜고 다시"))
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: ("👀", "GitLab·Supabase 를 이 계정으로 연결해 주세요"))

    code = n.main(["setup", "180", "--group", "홈페이지"])
    out = capsys.readouterr().out
    assert code == 1
    assert "⏭(이미 claude.ai 로그인됨)" in out
    assert "✗(그룹 지침이 비어 있음" in out
    assert "👀(매니저를 켜고 다시)" not in out and n.GROUP_KEPT in out   # 지침·연결이 안 됐으면 그룹도 안 옮김(ISSUE-200)
    assert "👀(GitLab·Supabase 를 이 계정으로 연결해 주세요)" in out

    # 실패한 단계(또는 수정 후 재실행)에서 이미 된 단계는 ⏭, project 만 ✔
    monkeypatch.setattr(n, "step_project", lambda *a, **kw: ("✔", "프로젝트 '홈페이지' 지침 저장·확인"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: ("⏭", "이미 '홈페이지' 그룹에 있음"))
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: ("⏭", "이미 모든 커넥터 연결됨"))
    code2 = n.main(["setup", "180", "--group", "홈페이지"])
    out2 = capsys.readouterr().out
    assert code2 == 0
    assert "180 | ⏭(이미 claude.ai 로그인됨) | ⏭(필요한 기능 이미 모두 켜짐) | ✔ | ⏭(이미 모든 커넥터 연결됨) | ⏭(이미 '홈페이지' 그룹에 있음)" in out2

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


def test_fedcm_account_button_two_shapes_and_none():
    """'Google로 계속하기' 뒤 Chrome 이 띄우는 구글 계정 창(FedCM) — 계정 단추를 찾고, 창이 없으면 None(ISSUE-155)."""
    class Ctrl:
        def __init__(self, ctype, name):
            self.ControlTypeName = ctype
            self.Name = name

    email = "a179@sc.gyo6.net"
    listed = [Ctrl("WindowControl", "google.com(으)로 claude.ai 계속하기"), Ctrl("TextControl", "계속하려면 계정을 선택하세요"),
              Ctrl("ButtonControl", "화천초a179 A179@sc.gyo6.net"), Ctrl("ButtonControl", "다른 계정 사용")]
    assert n.fedcm_account_button(listed, email).Name.startswith("화천초a179")
    one_tap = [Ctrl("TextControl", "google.com의 계정으로 claude.ai 사이트를 사용하세요"),
               Ctrl("ButtonControl", "a179 계정으로 계속, a179@sc.gyo6.net")]
    assert "계정으로 계속" in n.fedcm_account_button(one_tap, email).Name
    other = [Ctrl("WindowControl", "google.com(으)로 claude.ai 계속하기"), Ctrl("ButtonControl", "b@sc.gyo6.net")]
    assert n.fedcm_account_button(other, email) is None
    page_only = [Ctrl("ButtonControl", "Google로 계속하기"), Ctrl("TextControl", email)]
    assert n.fedcm_account_button(page_only, email) is None
    assert n.fedcm_account_button(listed, "") is None


def test_aumid_reads_manager_saved_original(monkeypatch):
    """매니저가 작업표시줄 묶음으로 앱 ID 를 바꾼 창도 원래 'Chrome.UserData.ProfileN' 으로 읽는다(ISSUE-155)."""
    import ctypes

    class U:
        def __init__(self):
            self.GetPropW = lambda hwnd, name: 7 if name == "MySkills.OrigAppId" else 0

    class K:
        def __init__(self):
            def get_name(atom, buf, size):
                buf.value = "Chrome.UserData.Profile32"
                return len(buf.value)
            self.GlobalGetAtomNameW = get_name

    class W:
        user32, kernel32 = U(), K()

    monkeypatch.setattr(ctypes, "windll", W(), raising=False)
    assert n._aumid(123) == "Chrome.UserData.Profile32"


def test_group_login_priority_fallback_and_missing(monkeypatch):
    """group_login: 그룹+커넥터 키 우선 → 그룹 키 대체 → 없으면 None → 모르는 그룹 None."""
    # 1) 그룹+커넥터 키 우선 (skill_env.env_values(SKILL) 가 접두어를 뗀 형태)
    monkeypatch.setattr(n.skill_env, "env_values", lambda *a, **kw: {
        "LOGIN_GITHUB_GITHUB_EMAIL": "gh-only@example.net",
        "LOGIN_GITHUB_GITHUB_PASSWORD": "pw1",
        "LOGIN_GITHUB_EMAIL": "gh-group@example.net",
        "LOGIN_GITHUB_PASSWORD": "pw2",
    })
    assert n.group_login("깃허브", "GitHub") == ("gh-only@example.net", "pw1")

    # 2) 접두어가 붙은 형태 대역 + 그룹 키로 대체 (공백 포함 커넥터명: 'Google Drive' → GOOGLEDRIVE)
    monkeypatch.setattr(n.skill_env, "env_values", lambda *a, **kw: {
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_EMAIL": "invest@example.net",
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_PASSWORD": "pw3",
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_GOOGLEDRIVE_EMAIL": "gdrive@example.net",
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_GOOGLEDRIVE_PASSWORD": "pw4",
    })
    assert n.group_login("투자", "Google Drive") == ("gdrive@example.net", "pw4")
    assert n.group_login("투자", "GitLab") == ("invest@example.net", "pw3")

    # 3) 없으면 None, 모르는 그룹 None
    monkeypatch.setattr(n.skill_env, "env_values", lambda *a, **kw: {})
    assert n.group_login("깃허브", "GitHub") is None
    assert n.group_login("모르는그룹", "GitHub") is None


def test_connectors_missing_plugins_ui():
    """플러그인 화면(12-19 기록): 'GitHub 추가' 단추 있으면 안 됨, '“인증됨” 정보' 또는 추가 단추 없음이면 됨."""
    class Ctrl:
        def __init__(self, ctype, name):
            self.ControlTypeName = ctype
            self.Name = name

    not_connected = [
        Ctrl("EditControl", "내 플러그인 필터링"),
        Ctrl("TextControl", "GitHub"),
        Ctrl("ButtonControl", "GitHub 추가"),
    ]
    assert n.connectors_missing(not_connected, ["GitHub"]) == ["GitHub"]

    connected_detail = [
        Ctrl("TextControl", "GitHub"),
        Ctrl("ButtonControl", "“인증됨” 정보"),
        Ctrl("ButtonControl", "GitHub 추가 옵션"),
    ]
    assert n.connectors_missing(connected_detail, ["GitHub"]) == []

    connected_list_no_add = [
        Ctrl("EditControl", "내 플러그인 필터링"),
        Ctrl("TextControl", "GitHub"),
    ]
    assert n.connectors_missing(connected_list_no_add, ["GitHub"]) == []

    # 'GitHub 추가' 단추와 '“인증됨” 정보' 가 같이 있어도 추가 단추가 우선(안 됨)
    mixed = [
        Ctrl("TextControl", "GitHub"),
        Ctrl("ButtonControl", "GitHub 추가"),
        Ctrl("ButtonControl", "“인증됨” 정보"),
    ]
    assert n.connectors_missing(mixed, ["GitHub"]) == ["GitHub"]


def test_choose_google_account_action_group_or_other():
    """구글 계정 고르기: 그룹 계정이 목록에 있으면 pick, 없으면 '다른 계정 사용'(other)."""
    class Ctrl:
        def __init__(self, ctype, name):
            self.ControlTypeName = ctype
            self.Name = name

    ctrls = [
        Ctrl("HyperlinkControl", "화천초262a179 student179@sc.gyo6.net"),
        Ctrl("ButtonControl", "다른 계정 사용"),
    ]
    action_pick, ctrl_pick = n.choose_google_account_action(ctrls, "student179@sc.gyo6.net")
    assert action_pick == "pick" and ctrl_pick.ControlTypeName == "HyperlinkControl"

    action_other, ctrl_other = n.choose_google_account_action(ctrls, "group@example.net")
    assert action_other == "other" and ctrl_other.Name == "다른 계정 사용"

    action_none, ctrl_none = n.choose_google_account_action([], "group@example.net")
    assert action_none == "none" and ctrl_none is None


def test_choose_project_action_open_or_create():
    """프로젝트 목록·고정됨에 같은 이름이 있으면 'open', 없으면 'create'."""
    class Ctrl:
        def __init__(self, ctype, name, href=""):
            self.ControlTypeName = ctype
            self.Name = name
            self.href = href

    list_ctrls = [
        Ctrl("HyperlinkControl", "깃허브", "/project/abc-123"),
        Ctrl("HyperlinkControl", "홈페이지", "/project/def-456"),
    ]
    assert n.choose_project_action(list_ctrls, "깃허브") == ("open", "https://claude.ai/project/abc-123")
    assert n.choose_project_action(list_ctrls, "투자") == ("create", "")

    # 왼쪽 '고정됨' 아래(href 없이 이름만 있는 경우도 열기로 판단)
    pinned_ctrls = [
        Ctrl("TextControl", "고정됨"),
        Ctrl("HyperlinkControl", "깃허브"),
        Ctrl("TextControl", "최근"),
        Ctrl("HyperlinkControl", "투자"),
    ]
    assert n.choose_project_action(pinned_ctrls, "깃허브") == ("open", "")
    assert n.choose_project_action(pinned_ctrls, "투자") == ("create", "")


def test_dry_run_table_auto_or_eye_and_no_email_leak(monkeypatch):
    """dry-run 표 연결 칸: .env 그룹 계정이 있으면 (자동), 없으면 (👀), 이메일·비밀번호는 안 보임."""
    secret_email = "group-secret@example.net"
    secret_pw = "GroupSecretPw!99"
    monkeypatch.setattr(n, "read_shared_config", lambda *a, **kw: {
        "group_prompts": {"깃허브": {"project_name": "깃허브", "instructions": "지침"}}
    })
    monkeypatch.setattr(n.skill_env, "env_values", lambda *a, **kw: {
        "LOGIN_GITHUB_EMAIL": secret_email,
        "LOGIN_GITHUB_PASSWORD": secret_pw,
    })
    out_auto = n.format_dry_run_table(["180"], "깃허브", ["login", "project", "group", "connect"])
    assert "GitHub(자동)" in out_auto
    assert secret_email not in out_auto and secret_pw not in out_auto

    monkeypatch.setattr(n.skill_env, "env_values", lambda *a, **kw: {})
    out_eye = n.format_dry_run_table(["180"], "깃허브", ["login", "project", "group", "connect"])
    assert "GitHub(👀)" in out_eye
    assert secret_email not in out_eye and secret_pw not in out_eye


def test_step_settings_turns_on_required_and_skips_when_on(monkeypatch):
    """설정 → 기능: 꺼진 필수 기능만 눌러 켜고, 다 켜졌으면 ⏭(선생님 12-19, ISSUE-155)."""
    class Ctrl:
        def __init__(self, name, on):
            self.ControlTypeName, self.Name, self.on = "ButtonControl", name, on

    ctrls = [Ctrl(nm, nm != "파일 생성 중 인터넷 사용") for nm in n.REQUIRED_CAPABILITIES] + [Ctrl("탭 검색", None)]
    pressed = []
    monkeypatch.setattr(n, "_goto_url", lambda *a, **k: [])
    monkeypatch.setattr(n, "snapshot", lambda folder: [(None, ctrls, ["https://claude.ai/new#settings/capabilities"])])
    monkeypatch.setattr(n, "toggle_on", lambda c: c.on)
    monkeypatch.setattr(n.time, "sleep", lambda s: None)

    def press(c, why):
        pressed.append(c.Name)
        c.on = True
        return True
    monkeypatch.setattr(n, "press", press)
    assert n.step_settings("180", "Profile 33") == ("✔", "켬: 파일 생성 중 인터넷 사용")
    assert pressed == ["파일 생성 중 인터넷 사용"]
    assert n.step_settings("180", "Profile 33")[0] == "⏭"
    assert n.parse_steps("login,settings") == ["login", "settings"]


def test_terms_checkboxes_required_vs_optional_and_accept(monkeypatch):
    """새 계정 약관 화면: 필수 두 칸만 체크, 프로모션(선택)은 안 함, 다 체크됐으면 [계정 만들기](선생님 12-19, ISSUE-155)."""
    class Ctrl:
        def __init__(self, ctype, name, on=False):
            self.ControlTypeName, self.Name, self.on = ctype, name, on

    a, b, c = Ctrl("CheckBoxControl", ""), Ctrl("CheckBoxControl", ""), Ctrl("CheckBoxControl", "")
    make = Ctrl("ButtonControl", "계정 만들기")
    ctrls = [Ctrl("TextControl", "계정을 만들어 볼까요"),
             a, Ctrl("TextControl", "Anthropic의"), Ctrl("HyperlinkControl", "고객 서비스 약관"),
             Ctrl("TextControl", "에 동의하며, 만 19세 이상임을 확인합니다."),
             b, Ctrl("HyperlinkControl", "한국 동의 고지문"), Ctrl("TextControl", "에 따른 개인정보 수집 및 이용에 동의합니다."),
             c, Ctrl("TextControl", "가끔 발송되는 프로모션 이메일 및 알림을 구독합니다. (선택)"),
             make]
    got = n.terms_checkboxes(ctrls)
    assert [req for _, _, req in got] == [True, True, False]
    pressed = []

    def press(ctrl, why):
        pressed.append(ctrl)
        ctrl.on = True
        return True
    monkeypatch.setattr(n, "press", press)
    monkeypatch.setattr(n, "_is_checked", lambda ctrl: ctrl.on)
    assert n.accept_terms(ctrls) is True
    assert pressed == [a, b] and not c.on
    assert n.accept_terms(ctrls) is True and pressed[-1] is make
    assert n.accept_terms([Ctrl("TextControl", "계정을 만들어 볼까요"), make]) is None


def test_step_settings_presses_allow_dialog_that_hides_toggles(monkeypatch):
    """API 키 토글을 켜면 '허용' 창이 뒤를 가림 — 허용을 먼저 누르고 다시 본다(선생님 12-19, ISSUE-155)."""
    class Ctrl:
        def __init__(self, ctype, name, on=None):
            self.ControlTypeName, self.Name, self.on = ctype, name, on

    toggles = [Ctrl("ButtonControl", nm, nm != "모든 조직의 API 키 및 로그인 허용") for nm in n.REQUIRED_CAPABILITIES]
    allow = Ctrl("ButtonControl", "그래도 허용")
    state = {"dialog": False}
    monkeypatch.setattr(n, "_goto_url", lambda *a, **k: [])
    monkeypatch.setattr(n, "snapshot", lambda folder: [(None, [allow] if state["dialog"] else toggles, [])])
    monkeypatch.setattr(n, "toggle_on", lambda c: c.on)
    monkeypatch.setattr(n.time, "sleep", lambda s: None)

    def press(c, why):
        if c is allow:
            state["dialog"] = False
            toggles[2].on = True
        else:
            state["dialog"] = True
        return True
    monkeypatch.setattr(n, "press", press)
    assert n.step_settings("181", "Profile 34") == ("✔", "켬: 모든 조직의 API 키 및 로그인 허용")


def test_dismiss_upgrade_popup_never_presses_tab_close(monkeypatch):
    """무료 계정 옆 띠 '업그레이드' + Chrome 탭 '닫기'만 있으면 아무것도 안 누름(12-19 180 탭이 닫힘, ISSUE-155)."""
    class Ctrl:
        def __init__(self, ctype, name):
            self.ControlTypeName, self.Name = ctype, name

    pressed = []
    monkeypatch.setattr(n, "press", lambda c, why: pressed.append(c) or True)
    page = [Ctrl("ButtonControl", "업그레이드"), Ctrl("TextControl", "무료 플랜"), Ctrl("ButtonControl", "닫기")]
    assert n._dismiss_upgrade_popup(page) is False and pressed == []


def test_phone_wall_ignores_claude_pages():
    """지침 글에 '전화번호'가 있어도 claude.ai 화면은 본인 확인 화면이 아님(ISSUE-155)."""
    class Ctrl:
        def __init__(self, name):
            self.ControlTypeName, self.Name = "TextControl", name

    ctrls = [Ctrl("학생 정보·전화번호는 적지 않는다")]
    assert n.phone_wall(ctrls, ["https://claude.ai/project/abc"]) is False
    assert n.phone_wall(ctrls, ["https://accounts.google.com/v3/signin/challenge/ipp"]) is True
    assert n.phone_wall([Ctrl("다른 글")], ["https://accounts.google.com/x"]) is False


def test_onboard_choice_matches_name_with_description():
    """'개인용 자신만의 …' 처럼 설명이 붙은 단추도 고르고, '팀과 함께'는 안 고름(12-19 181, ISSUE-155)."""
    class Ctrl:
        def __init__(self, name):
            self.ControlTypeName, self.Name = "ButtonControl", name

    team, personal = Ctrl("팀과 함께 대규모로 협업하고 구축하려는 조직에 적합"), Ctrl("개인용 자신만의 프로젝트를 만들고 실험해 보고 싶은 개인에게 적합합니다")
    assert n.onboard_choice([team, personal]) is personal
    assert n.onboard_choice([team]) is None
    assert n.onboard_choice([Ctrl("개인용")]).Name == "개인용"


def test_plugin_detail_not_connected_despite_sidebar_more_options():
    """상세 화면에 [추가]가 있으면 연결 안 됨 — 왼쪽 띠 '깃허브 추가 옵션'에 속지 않음(12-19 181, ISSUE-155)."""
    class Ctrl:
        def __init__(self, ctype, name):
            self.ControlTypeName, self.Name = ctype, name

    url = ["https://claude.ai/plugins/id/plugin_016cHrqRTP4zWpxPu3GQHxz5"]
    side = [Ctrl("ButtonControl", "깃허브 추가 옵션"), Ctrl("ButtonControl", "Claude와의 첫 채팅 추가 옵션")]
    before = side + [Ctrl("TextControl", "GitHub"), Ctrl("ButtonControl", "“인증됨” 정보"), Ctrl("ButtonControl", "추가"), Ctrl("ButtonControl", "GitHub에 설치")]
    after = side + [Ctrl("TextControl", "GitHub"), Ctrl("ButtonControl", "“인증됨” 정보"), Ctrl("ButtonControl", "GitHub 추가 옵션")]
    assert n._is_connector_connected_here(before, url, "GitHub") is False
    assert n._is_connector_connected_here(side + [Ctrl("TextControl", "GitHub"), Ctrl("ButtonControl", "“인증됨” 정보")], url, "GitHub") is False
    assert n._is_connector_connected_here(after, url, "GitHub") is True


def test_snapshot_retries_while_page_changes(monkeypatch):
    """누른 뒤 페이지가 바뀌는 중 COMError 는 다시 읽음 — 181 connect 가 그 오류로 끝났음(ISSUE-155)."""
    calls = []

    def once(folder):
        calls.append(folder)
        if len(calls) < 3:
            raise OSError("COMError -2147220991")
        return [("w", [], ["https://claude.ai/new"])]
    monkeypatch.setattr(n, "_snapshot_once", once)
    monkeypatch.setattr(n.time, "sleep", lambda s: None)
    assert n.snapshot("Profile 34") == [("w", [], ["https://claude.ai/new"])] and len(calls) == 3


# ---- ISSUE-169: 투자 그룹 커넥터(GitLab·Google Drive·Google Docs) · 권한 '항상 허용' — 182 화면 기록 그대로 ----

class _C169:
    def __init__(self, name, kind="ButtonControl", kids=None, parent=None, rid=None):
        self.Name, self.ControlTypeName = name, kind
        self._kids = list(kids or [])
        self._parent = parent
        self._rid = rid or (id(self),)
        for k in self._kids:
            k._parent = self

    def GetChildren(self):
        return self._kids

    def GetParentControl(self):
        return self._parent

    def GetRuntimeId(self):
        return list(self._rid)


def _flat169(*roots):
    out = []
    for r in roots:
        out.append(r)
        out.extend(n._descendants(r))
    return out


def test_issue169_gitlab_login_picks_google_button_not_github_or_username():
    ctrls = [_C169("사용자 이름 또는 기본 이메일", "EditControl"), _C169("비밀번호", "EditControl"),
             _C169("로그인"), _C169("깃허브 깃허브"), _C169("구글 구글"), _C169("ChatGPT ChatGPT")]
    assert n.gitlab_google_button(ctrls).Name == "구글 구글"
    assert n.gitlab_google_button([_C169("깃허브 깃허브"), _C169("로그인")]) is None


def test_issue169_gitlab_authorize_only_on_authorize_page():
    ctrls = [_C169("MCP 서버에 대한 읽기/쓰기 액세스 권한을 부여합니다."),
             _C169("[검증되지 않은 동적 애플리케이션] 승인 Claude"), _C169("취소")]
    url = ["https://gitlab.com/oauth/authorize?client_id=x"]
    assert n.gitlab_authorize_button(ctrls, url).Name.startswith("[검증되지 않은 동적 애플리케이션] 승인")
    assert n.gitlab_authorize_button(ctrls, ["https://gitlab.com/users/sign_in"]) is None
    assert n.gitlab_authorize_button([_C169("취소")], url) is None


def test_issue169_gitlab_bot_screen_words():
    assert n.gitlab_bot_screen("잠시만 기다리십시오… - Chrome")
    assert n.gitlab_bot_screen("Verify you are human")
    assert not n.gitlab_bot_screen("로그인 · GitLab - Chrome 사용자 이름 또는 기본 이메일")


def test_issue169_custom_connector_steps_inside_window_only():
    outside_add = _C169("추가")                       # 상세 화면 오른쪽 위 [추가] — 창 밖
    toast = _C169("gitlab 플러그인이 추가되었습니다.", "WindowControl")
    # 1) 설정 완료하기 창: [추가…]
    setup1 = _C169("gitlab 설정 완료하기", "WindowControl", [_C169("추가…"), _C169("완료")])
    assert n.connector_setup_action(_flat169(outside_add, setup1, toast), "GitLab")[0] == "setup_add"
    # 2) 커스텀 1단계: [계속]
    step1 = _C169("커스텀 커넥터 추가 \xa02단계 중 1단계", "WindowControl",
                  [_C169("GitHub에서 문제를 보고하고 업데이트 받기", "HyperlinkControl"), _C169("취소"), _C169("계속")])
    what, btn = n.connector_setup_action(_flat169(outside_add, step1, toast), "GitLab")
    assert (what, btn.Name) == ("custom_continue", "계속")
    # 3) 커스텀 2단계: '추가 옵션'·'추가 헤더 추가' 말고 정확히 [추가], 창 밖 [추가] 아님
    inner_add = _C169("추가")
    step2 = _C169("커스텀 커넥터 추가 \xa02단계 중 2단계", "WindowControl",
                  [_C169("로그인 방법 정보"), _C169("추가 헤더 추가"), _C169("추가 옵션"), inner_add])
    what, btn = n.connector_setup_action(_flat169(outside_add, step2, toast), "GitLab")
    assert what == "custom_add" and btn is inner_add
    # 4) 설정 완료하기 창: [연결] → 연결 중…
    setup2 = _C169("gitlab 설정 완료하기", "WindowControl", [_C169("연결"), _C169("완료")])
    assert n.connector_setup_action(_flat169(setup2), "GitLab")[0] == "connect"
    setup3 = _C169("gitlab 설정 완료하기", "WindowControl", [_C169("연결 중…"), _C169("완료")])
    assert n.connector_setup_action(_flat169(setup3), "GitLab")[0] == "connecting"
    # 창이 없으면(Drive 등) None
    assert n.connector_setup_action([outside_add, _C169("연결")], "Google Drive") is None


def test_issue169_connected_detection_and_docs_add_button():
    detail = ["https://claude.ai/plugins/id/x"]
    assert n._is_connector_connected_here([_C169("gitlab 추가 옵션")], detail, "GitLab")
    # 실패 화면: 인증 배지·왼쪽 띠 '투자 추가 옵션'만
    assert not n._is_connector_connected_here([_C169("“인증됨” 정보"), _C169("투자 추가 옵션")], detail, "GitLab")
    # Drive 연결 전 상세: 추가·Google Drive·연결 → 연결 안 됨
    drive_pre = [_C169("추가"), _C169("Google Drive"), _C169("연결"), _C169("로그인 필요", "ListItemControl")]
    assert not n._is_connector_connected_here(drive_pre, detail, "Google Drive")
    assert n._named_any(drive_pre, ("연결", "Connect")).Name == "연결"
    # 목록 화면 Docs 추가 단추
    assert n._find_connector_add_btn([_C169("Claude에 Google Docs 추가")], "Google Docs").Name == "Claude에 Google Docs 추가"


def test_issue169_pick_group_permission_radio_mixed_menus():
    # 도구 한 줄 라디오(3개)가 먼저 있고, 그룹 메뉴(4개, 사용자 지정 포함)가 새로 뜸
    row = _C169("Get commit", "GroupControl", [_C169("항상 허용", "RadioButtonControl"),
                                                _C169("승인 필요", "RadioButtonControl"),
                                                _C169("차단됨", "RadioButtonControl")])
    before = _flat169(row)
    group_allow = _C169("항상 허용", "RadioButtonControl")
    menu = _C169("", "MenuControl", [_C169("차단됨", "RadioButtonControl"), _C169("승인 필요", "RadioButtonControl"),
                                      group_allow, _C169("사용자 지정", "RadioButtonControl")])
    after = _flat169(row, menu)
    assert n.pick_group_permission_radio(before, after, "항상 허용") is group_allow
    # 메뉴가 아직 안 뜸 → None
    assert n.pick_group_permission_radio(before, before, "항상 허용") is None
    # 그룹 단추 이름 읽기
    assert n._permission_current("승인 필요, 쓰기/삭제 도구: 모든 도구에 대한 권한", "쓰기/삭제 도구") == "승인 필요"
    assert n._permission_current("Get commit", "쓰기/삭제 도구") is None


def test_issue169_docs_login_uses_drive_key_and_dry_run(monkeypatch):
    monkeypatch.setattr(n.skill_env, "env_values", lambda *a, **kw: {
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_GITLAB_EMAIL": "gl@example.net",
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_GITLAB_PASSWORD": "p1",
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_GOOGLEDRIVE_EMAIL": "gd@example.net",
        "UTIL_CHROME_PROFILES__LOGIN_INVEST_GOOGLEDRIVE_PASSWORD": "p2",
    })
    assert n.group_login("투자", "GitLab") == ("gl@example.net", "p1")
    assert n.group_login("투자", "Google Docs") == ("gd@example.net", "p2")
    table = n.format_dry_run_table(["183"], "투자", ["connect"], cfg={"group_prompts": {}})
    assert "GitLab(자동)" in table and "Google Drive(자동)" in table and "Google Docs(자동)" in table
    assert "gl@example.net" not in table and "gd@example.net" not in table


def test_github_group_runs_only_after_successful_connect(monkeypatch):
    monkeypatch.setattr(n, "account", lambda num: (f"acct{num}@example.net", "pw!"))
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 36")
    monkeypatch.setattr(n, "group_login", lambda *a: None)
    calls = []
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: calls.append("connect") or ("✔", "GitHub 연결 확인"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: calls.append("group") or ("✔", "옮김"))
    row = n.setup_one("180", "깃허브", ["group", "connect"])
    assert calls == ["connect", "group"]
    assert row["group"][0] == "✔"


@pytest.mark.parametrize("mark", ["✗", "👀"])
def test_github_group_skips_when_connect_not_confirmed(monkeypatch, mark):
    monkeypatch.setattr(n, "account", lambda num: (f"acct{num}@example.net", "pw!"))
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 36")
    monkeypatch.setattr(n, "group_login", lambda *a: None)
    calls = []
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: calls.append("connect") or (mark, "연결 결과 설명"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: calls.append("group") or ("✔", "옮김"))
    row = n.setup_one("180", "깃허브", ["group", "connect"])
    assert calls == ["connect"]
    assert row["group"] == ("⏭", f"{n.GROUP_KEPT} — 연결 결과 설명")


def test_github_group_runs_when_connect_is_already_done(monkeypatch):
    monkeypatch.setattr(n, "account", lambda num: (f"acct{num}@example.net", "pw!"))
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 36")
    monkeypatch.setattr(n, "group_login", lambda *a: None)
    calls = []
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: calls.append("connect") or ("⏭", "이미 연결됨"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: calls.append("group") or ("✔", "옮김"))
    row = n.setup_one("180", "깃허브", ["group", "connect"])
    assert calls == ["connect", "group"] and row["group"][0] == "✔"


def test_github_group_is_filled_when_connect_stops_and_manual_group_only_runs(monkeypatch):
    monkeypatch.setattr(n, "account", lambda num: (f"acct{num}@example.net", "pw!"))
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 36")
    monkeypatch.setattr(n, "group_login", lambda *a: None)
    calls = []
    def stop_connect(*a, **kw):
        calls.append("connect")
        raise n.Stop("사람 확인 필요")
    monkeypatch.setattr(n, "step_connect", stop_connect)
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: calls.append("group") or ("✔", "옮김"))
    row = n.setup_one("180", "깃허브", ["connect", "group"])
    assert calls == ["connect"]
    assert row["group"][0] == "⏭" and "사람 확인 필요" in row["group"][1]
    calls.clear()
    row = n.setup_one("180", "깃허브", ["group"])
    assert calls == ["group"] and row["group"][0] == "✔"


def test_setup_step_order_group_is_last_and_dry_run(monkeypatch, capsys):
    assert n.ordered_setup_steps("깃허브", ["login", "group", "connect"]) == ["login", "connect", "group"]
    assert n.ordered_setup_steps("투자", ["login", "group", "connect"]) == ["login", "connect", "group"]
    monkeypatch.setattr(n, "group_login", lambda *a: None)
    table = n.format_dry_run_table(["180"], "깃허브", ["login", "group", "connect"], cfg={"group_prompts": {}})
    assert table.index("연결(connect)") < table.index("그룹(group)")


def test_github_failure_is_written_on_the_step_that_stopped(monkeypatch):
    """그룹 옮기기에서 멈추면 그 칸에, 로그인에서 멈추면 로그인 칸에 — 연결 탓이라고 하지 않는다."""
    monkeypatch.setattr(n, "account", lambda num: (f"acct{num}@example.net", "pw!"))
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 36")
    monkeypatch.setattr(n, "group_login", lambda *a: None)

    def boom(*a, **kw):
        raise n.Stop("여기서 멈춤")
    monkeypatch.setattr(n, "step_login", lambda *a, **kw: ("⏭", "이미 로그인"))
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: ("✔", "연결됨"))
    monkeypatch.setattr(n, "step_group", boom)
    row = n.setup_one("180", "깃허브", ["login", "group", "connect"])
    assert row["login"][0] == "⏭" and row["connect"][0] == "✔" and row["group"] == ("✗", "여기서 멈춤")
    monkeypatch.setattr(n, "step_login", boom)
    row = n.setup_one("180", "깃허브", ["login", "group", "connect"])
    assert row["login"] == ("✗", "여기서 멈춤") and "connect" not in row
    assert row["group"][0] == "⏭" and "login 에서 멈춤" in row["group"][1]


def test_find_profile_by_key_or_shown_name_and_edge():
    chrome = {"Profile 5": {"name": "가나"}, "Profile 7": {"name": "같은이름"}}
    edge = {"Profile 1": {"name": "사과 학생"}, "Profile 2": {"name": "같은이름"}}
    assert n.find_profile("Profile 5", chrome, edge) == ("Profile 5", "가나")
    assert n.find_profile("사과 학생", chrome, edge) == ("edge:Profile 1", "사과 학생")
    for bad in ("같은이름", "없는이름", "가"):   # 여럿이거나 일부만 맞으면 엉뚱한 계정을 건드리지 않고 멈춤
        with pytest.raises(n.Stop):
            n.find_profile(bad, chrome, edge)


def test_edge_launch_and_window_id(monkeypatch):
    monkeypatch.setattr(n, "edge_exe", lambda: "msedge.exe")
    monkeypatch.setattr(n, "chrome_exe", lambda: "chrome.exe")
    got = []
    monkeypatch.setattr(n.subprocess, "Popen", lambda args, *a, **kw: got.append(args))
    n.launch("edge:Profile 1", "https://claude.ai/new")
    n.launch("Profile 5")
    assert got[0][0] == "msedge.exe" and "--profile-directory=Profile 1" in got[0]
    assert got[1][0] == "chrome.exe" and "--profile-directory=Profile 5" in got[1]
    assert n.aumid_for("edge:Profile 1") == "MSEdge.UserData.Profile1"


def test_setup_unnumbered_profile_uses_name_and_never_reads_password(monkeypatch, capsys):
    monkeypatch.setattr(n, "_ensure_uia", lambda: None)
    monkeypatch.setattr(n, "info_cache", lambda: {"Profile 5": {"name": "가나"}})
    monkeypatch.setattr(n, "edge_info_cache", lambda: {})
    monkeypatch.setattr(n, "account", lambda num: pytest.fail("번호 없는 계정은 google.env 를 안 봄"))
    seen = []
    monkeypatch.setattr(n, "step_project", lambda num, folder, group, *a, **kw: seen.append((num, folder, group)) or ("✔", "저장"))
    assert n.main(["setup", "--profile", "가나", "--group", "옵시디언", "--steps", "project"]) == 0
    assert seen == [("가나", "Profile 5", "옵시디언")]
    with pytest.raises(SystemExit):
        n.main(["setup", "--group", "옵시디언"])


def test_obsidian_borrows_login_and_own_key_wins(monkeypatch):
    vals = {"UTIL_CHROME_PROFILES__LOGIN_GITHUB_EMAIL": "g@x.net", "UTIL_CHROME_PROFILES__LOGIN_GITHUB_PASSWORD": "p"}
    monkeypatch.setattr(n.skill_env, "env_values", lambda *a: vals)
    assert n.group_login("옵시디언", "GitLab") == ("g@x.net", "p") == n.group_login("옵시디언", "Google Sheets")
    assert n.group_login("홈페이지", "Supabase") == ("g@x.net", "p") and n.group_login("홈페이지", "GitLab") is None
    vals["UTIL_CHROME_PROFILES__LOGIN_OBSIDIAN_GITLAB_EMAIL"] = "own@x.net"
    assert n.group_login("옵시디언", "GitLab")[0] == "own@x.net"


def test_group_not_moved_when_connect_failed_in_any_group(monkeypatch):
    monkeypatch.setattr(n, "step_project", lambda *a, **kw: ("✔", "저장"))
    monkeypatch.setattr(n, "step_connect", lambda *a, **kw: ("👀", "GitLab 승인 필요"))
    monkeypatch.setattr(n, "step_group", lambda *a, **kw: pytest.fail("연결이 안 됐는데 그룹을 옮김"))
    row = n.setup_one("가나", "옵시디언", ["project", "connect", "group"], profile="Profile 5")
    assert row["group"][0] == "⏭" and "GitLab 승인 필요" in row["group"][1]


def test_wait_for_returns_as_soon_as_ready(monkeypatch):
    shots = [[("w", [], ["a"])], [("w", [], ["b"])]]
    monkeypatch.setattr(n, "snapshot", lambda folder: shots.pop(0) if len(shots) > 1 else shots[0])
    assert n.wait_for("P", lambda w, c, u: u[0] == "b" and "됨", 5, every=0) == "됨"
    assert n.wait_for("P", lambda *a: None, 0) is None


def test_site_action_same_frame_and_wrong_account():
    class C:
        def __init__(self, name, kind="ButtonControl"):
            self.Name, self.ControlTypeName = name, kind
    assert n.on_connector_site(["https://www.notion.so/install"], "Notion")
    assert not n.on_connector_site(["https://notvercel.com/x", "https://claude.ai/?next=vercel.com"], "Vercel")
    assert n.site_action([C("Continue with GitHub"), C("Continue with Google")], "Supabase", "g@x.net")[1].Name == "Continue with GitHub"
    assert n.site_action([C("Continue with Google"), C("Continue with GitHub")], "Vercel", "g@x.net")[1].Name == "Continue with Google"
    assert n.site_action([C("G@x.net", "TextControl"), C("취소"), C("Authorize Claude")], "Vercel", "g@x.net")[0] == "approve"
    assert n.site_action([C("other@x.net", "TextControl"), C("Allow access")], "Notion", "g@x.net") == ("wrong", None)
    assert n.site_action([C("Delete workspace")], "Notion", "g@x.net") == ("", None)


def test_installed_but_setup_left_is_not_connected():
    class C:
        def __init__(self, name, kind="ButtonControl"):
            self.Name, self.ControlTypeName = name, kind
    url = [n.PLUGIN_DETAIL_URLS["GitLab"]]
    assert not n._is_connector_connected_here([C("gitlab 추가 옵션"), C("설정 완료")], url, "GitLab")
    assert not n._is_connector_connected_here([C("gitlab 추가 옵션"), C("로딩 중", "TextControl")], url, "GitLab")
    assert n._is_connector_connected_here([C("gitlab 추가 옵션")], url, "GitLab")


def test_search_never_uses_the_page_that_was_already_open(monkeypatch):
    """12-23 샤한: 깃랩 상세가 열린 채 구글 시트를 찾다가 깃랩의 [추가]를 누름."""
    monkeypatch.setattr(n, "_goto_url", lambda *a, **kw: [])
    monkeypatch.setattr(n, "wait_for", lambda *a, **kw: None)
    monkeypatch.setattr(n, "snapshot", lambda folder: [("w", [], [n.PLUGIN_DETAIL_URLS["GitLab"]])])
    with pytest.raises(n.Stop, match="Vercel"):
        n._open_plugin_detail("Profile 5", "Vercel")
    assert "Vercel" not in n.DETAIL_SEEN


def test_setup_done_button_only_after_connected():
    class C:
        def __init__(self, name, kind="TextControl", kids=()):
            self.Name, self.ControlTypeName, self.kids = name, kind, list(kids)

        def GetChildren(self):
            return self.kids
    done = C("완료", "ButtonControl")
    assert n.setup_done_button([C("gitlab 설정 완료하기", "WindowControl", [C("연결됨"), done])], "GitLab") is done
    assert n.setup_done_button([C("gitlab 설정 완료하기", "WindowControl", [C("연결되지 않음"), done])], "GitLab") is None
    assert n.setup_done_button([C("연결됨"), done], "GitLab") is None


def test_permission_groups_button_and_dropdown_screens():
    class C:
        def __init__(self, name, kind="ButtonControl", kids=()):
            self.Name, self.ControlTypeName, self.kids = name, kind, list(kids)

        def GetChildren(self):
            return self.kids
    word = "읽기 전용 도구: 모든 도구에 대한 권한"
    page = [C("읽기 전용 도구"), C(f"혼합, {word}", "ComboBoxControl"), C("승인 필요, 앱 전용 도구: 모든 도구에 대한 권한"),
            C("항상 허용", "ListItemControl")]
    assert list(n.permission_groups(page)) == ["읽기 전용 도구", "앱 전용 도구"]
    want = C("항상 허용", "ListItemControl")
    menu = C(f"혼합, {word}", "ListControl", [want, C("승인 필요", "ListItemControl"), C("혼합", "ListItemControl")])
    assert n.pick_permission_option(page, page + [menu], "읽기 전용 도구") is want   # 도구 한 줄의 '항상 허용'이 아니라 묶음 목록 것
    assert n.pick_permission_option(page, page, "읽기 전용 도구") is None


def test_push_verdict_only_from_clear_last_line():
    assert n.push_verdict("저장소를 봤어요.\n푸시: 됨") is True
    assert n.push_verdict("**푸시: 안 됨**") is False and n.push_verdict("푸시: **안됨**") is False
    assert n.push_verdict("'푸시: 됨'일 줄 알았는데\n푸시: 안 됨") is False
    assert n.push_verdict("확인해 볼게요") is None and n.push_verdict("") is None


def test_push_denied_goes_to_obsidian_but_unclear_stays(monkeypatch):
    calls = []
    monkeypatch.setattr(n, "account", lambda num: ("a@x.net", "pw"))
    monkeypatch.setattr(n, "folder_for", lambda email: "Profile 9")
    monkeypatch.setattr(n, "step_project", lambda num, folder, group, **kw: calls.append(("project", group)) or ("✔", "저장"))
    monkeypatch.setattr(n, "step_connect", lambda num, folder, group: calls.append(("connect", group)) or ("✔", "연결"))
    monkeypatch.setattr(n, "step_group", lambda num, folder, email, group, **kw: calls.append(("group", group)) or ("✔", "옮김"))
    monkeypatch.setattr(n, "step_push", lambda *a, **kw: ("⏭", n.PUSH_DENIED))
    steps = ["project", "connect", "push", "group"]
    n.setup_or_fallback("190", "깃허브", steps)
    assert calls == [("project", "깃허브"), ("connect", "깃허브"), ("project", "옵시디언"), ("connect", "옵시디언"), ("group", "옵시디언")]
    calls.clear()
    monkeypatch.setattr(n, "step_push", lambda *a, **kw: ("👀", "답을 못 읽음"))
    row = n.setup_or_fallback("190", "깃허브", steps)
    assert ("group", "깃허브") not in calls and all(g == "깃허브" for _, g in calls) and row["group"][0] == "⏭"
    calls.clear()
    monkeypatch.setattr(n, "step_push", lambda *a, **kw: ("✔", "푸시 됨"))
    n.setup_or_fallback("190", "깃허브", steps)
    assert calls[-1] == ("group", "깃허브")


def test_github_has_no_permission_screen_and_push_is_github_only():
    assert n.set_connector_permissions("Profile 9", "GitHub")[0] == "⏭"   # 화면을 열지 않음
    assert "push" not in n.ordered_setup_steps("옵시디언", list(n.SETUP_STEPS))
    assert n.ordered_setup_steps("깃허브", list(n.SETUP_STEPS))[-2:] == ["push", "group"]
    assert "푸시 확인(push)" in n.format_dry_run_table(["191"], "깃허브", list(n.SETUP_STEPS), cfg={"group_prompts": {}})


def test_chrome_profile_switch_bubble_is_never_consent():
    """12-23 190: 말풍선 '기존 Chrome 프로필로 전환'의 [계속]을 구글 동의로 알고 눌러 창이 닫힘."""
    class C:
        def __init__(self, name, kind="ButtonControl", parent=None, url=""):
            self.Name, self.ControlTypeName, self.parent, self.url = name, kind, parent, url
    page = C("Google", "DocumentControl", url="https://accounts.google.com/x")
    real = C("계속", parent=page)
    bubble = C("", "DocumentControl", url="chrome://signin-dice-web-intercept.top-chrome/")
    box = C("전환하시겠습니까?", "WindowControl", parent=bubble)
    cancel = C("취소", parent=box)
    kept, got = n.split_profile_switch([bubble, box, C("계속", parent=box), cancel, page, real])
    assert kept == [page, real] and got is cancel
    assert n.split_profile_switch([page, real]) == ([page, real], None)


def test_site_action_accepts_login_id_without_domain():
    class C:
        def __init__(self, name, kind="ButtonControl"):
            self.Name, self.ControlTypeName = name, kind
    page = [C("abc@x.net", "TextControl"), C("계속하기")]
    assert n.site_action(page, "Notion", "abc")[0] == "approve" and n.site_action(page, "Notion", "ab")[0] == "wrong"


def test_push_asks_teachers_words_first_then_verdict(monkeypatch):
    import types
    chat, sent, allow = [], [], []
    answers = {n.PUSH_ASK_FIRST: "my-skills 가 연결돼 있어요.", n.PUSH_QUESTION: "됩니다.\n푸시: 됨"}

    def send(hwnd, box, text):
        sent.append(text)
        chat.extend([{"who": "나", "text": text}, {"who": "Claude", "text": answers[text]}])
        return True
    fake = types.SimpleNamespace(find_input=lambda h: ("box", ""), type_and_send=send, ALLOW_ALWAYS_NAMES=("항상 허용",),
                                 read_messages=lambda h: {"messages": list(chat), "streaming": False})
    monkeypatch.setitem(n.sys.modules, "chrome_profiles", fake)
    monkeypatch.setattr(n.time, "sleep", lambda s: None)
    monkeypatch.setattr(n, "project_open_or_create", lambda *a, **kw: "opened")
    monkeypatch.setattr(n, "group_prompt_config", lambda *a: ("깃허브", "지침"))
    monkeypatch.setattr(n, "windows", lambda f: [types.SimpleNamespace(NativeWindowHandle=1)])
    monkeypatch.setattr(n, "_bring_front", lambda h: None)
    button = types.SimpleNamespace(Name="항상 허용", ControlTypeName="ButtonControl")
    monkeypatch.setattr(n, "snapshot", lambda f: [("w", [] if allow else [button], [])])
    monkeypatch.setattr(n, "press", lambda c, why: allow.append(c.Name) or True)
    assert n.step_push("191", "P", "깃허브") == ("✔", "푸시 됨 · 허용 창 허용")
    assert sent == [n.PUSH_ASK_FIRST, n.PUSH_QUESTION] and allow == ["항상 허용"]
    answers[n.PUSH_QUESTION] = "권한이 없어요.\n푸시: 안 됨"
    assert n.step_push("191", "P", "깃허브") == ("⏭", n.PUSH_DENIED)
    answers[n.PUSH_QUESTION] = "잘 모르겠어요."
    assert n.step_push("191", "P", "깃허브")[0] == "👀"


def test_new_page_that_turns_into_signup_is_not_logged_in(monkeypatch):
    shots = [[("w", [], ["https://claude.ai/new"])], [("w", [], ["https://claude.ai/onboarding"])]]
    monkeypatch.setattr(n, "snapshot", lambda f: shots.pop(0) if len(shots) > 1 else shots[0])
    monkeypatch.setattr(n, "is_claude_logged_in", lambda c, u: "onboarding" not in u[0])
    monkeypatch.setattr(n.time, "sleep", lambda s: None)
    assert n.stays_logged_in("P", 0.2) is False
    monkeypatch.setattr(n, "snapshot", lambda f: [("w", [], ["https://claude.ai/new"])])
    assert n.stays_logged_in("P", 0.01) is True


def test_repo_attach_prompt_allows_only_our_repo():
    from types import SimpleNamespace as C

    def prompt(repo, title="Claude가 이 세션에 저장소를 추가하려고 합니다"):
        rows = [("GroupControl", "권한 요청: " + title), ("ButtonControl", title), ("TextControl", "Owner"), ("TextControl", "me"),
                ("TextControl", "Repo"), ("TextControl", repo), ("TextControl", "Access"), ("TextControl", "push"),
                ("ButtonControl", "거부"), ("ButtonControl", "한 번 허용")]
        return [C(ControlTypeName=t, Name=x) for t, x in rows]
    assert n.repo_attach_button(prompt("my-skills")).Name == "한 번 허용"
    assert n.repo_attach_button(prompt("other")) is None
    assert n.repo_attach_button(prompt("my-skills", "Claude가 파일을 지우려고 합니다")) is None


def _paste_env(monkeypatch, pasted):
    """pasted: Ctrl+V 때마다 글칸에 들어갈 글(None 이면 복사된 글 그대로). (글칸, 복사칸, 되돌린 때의 글칸)"""
    import types
    box, clip, restored = {"v": ""}, {"v": "옛 글"}, []

    def send(keys, **kw):
        if keys == "{Ctrl}v":
            got = pasted.pop(0) if pasted else None
            box["v"] = clip["v"] if got is None else got

    def set_clip(text):
        if text == "옛 글":
            restored.append(box["v"])
        clip["v"] = text
    monkeypatch.setitem(sys.modules, "uiautomation", types.SimpleNamespace(SendKeys=send))
    monkeypatch.setattr(n, "_bring_front", lambda h: None)
    monkeypatch.setattr(n, "_get_clipboard", lambda: clip["v"])
    monkeypatch.setattr(n, "_set_clipboard", set_clip)
    monkeypatch.setattr(n, "_field_value", lambda f: box["v"])
    monkeypatch.setattr(n.time, "sleep", lambda s: None)
    monkeypatch.setattr(n.ctypes, "windll", types.SimpleNamespace(user32=types.SimpleNamespace(GetForegroundWindow=lambda: 7)))
    return types.SimpleNamespace(SetFocus=lambda: None), box, restored


def test_paste_checked_retries_wrong_text_and_restores_after(monkeypatch):
    field, box, restored = _paste_env(monkeypatch, ["ava엉뚱한 글"])
    assert n._paste_checked(7, field, "옵시디언", wait=0) is True
    assert box["v"] == "옵시디언" and restored == ["옵시디언"]   # 맞게 들어간 뒤에야 복사칸을 되돌림


def test_paste_checked_fails_when_never_right_or_other_window(monkeypatch):
    field, box, _ = _paste_env(monkeypatch, ["딴 글"] * 3)
    assert n._paste_checked(7, field, "옵시디언", wait=0) is False
    field, box, _ = _paste_env(monkeypatch, [])
    assert n._paste_checked(8, field, "옵시디언", wait=0) is False and box["v"] == ""   # 다른 창이 앞이면 안 침
