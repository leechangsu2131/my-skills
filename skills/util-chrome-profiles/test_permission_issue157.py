"""권한 요청 자동 허용 원인 기록 (ISSUE-157)."""

import pytest

import chrome_profiles as cp


def test_permission_allow_diagnostics_log_once_per_window_tool_and_reason(monkeypatch):
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _hwnd: "teacher@example.com - Claude")
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.0)
    scanner = cp.TextScanner()
    scanner.allow_level = "all"

    prompt = "Claude가 gitlab에서 Get file contents을(를) 사용하려고 합니다"
    scanner.try_allow(101, prompt)
    scanner.try_allow(101, prompt)  # 10분 안 같은 창·도구·사유는 한 번
    assert len(logs) == 1
    assert logs[0][0] == "권한 요청 — 쓰는 중이라 미룸 (ISSUE-157)"
    assert "teacher@example.com" not in str(logs)

    # 다른 도구의 단추 못 찾음
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)
    monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: None)
    monkeypatch.setattr(scanner, "_permission_allow_buttons", lambda _h: ["허용", "Always allow"])
    scanner.try_allow(101, "Claude가 gitlab에서 Get branch을(를) 사용하려고 합니다")
    assert logs[-1][0] == "권한 요청 — 단추 못 찾음 (ISSUE-157)"
    assert "허용" in logs[-1][1][0]

    # 예외 이름만 기록
    monkeypatch.setattr(cp, "auto_click_once", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("secret")))
    scanner.try_allow(101, "Claude가 gitlab에서 Get project을(를) 사용하려고 합니다")
    assert logs[-1][0] == "권한 요청 — 오류 ValueError (ISSUE-157)"
    assert "secret" not in str(logs[-1])


def test_unparsed_permission_phrase_requires_allow_button(monkeypatch):
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _hwnd: "user@example.com - Claude")
    scanner = cp.TextScanner()
    monkeypatch.setattr(scanner, "_permission_allow_buttons", lambda _h: ["허용"])
    text = "Claude wants to access GitHub repository private/repo user@example.com"
    assert cp.permission_prompt(text) is None
    assert scanner.try_allow(202, text) is None
    assert len(logs) == 1
    assert logs[0][0] == "권한 요청 — 문구 못 읽음 (ISSUE-157)"
    assert "허용" in logs[0][1][0]
    assert "user@example.com" not in str(logs)

    monkeypatch.setattr(scanner, "_permission_allow_buttons", lambda _h: [])
    scanner.try_allow(203, "일반 대화입니다. 허용이란 단어만 있음")
    assert len(logs) == 1


def test_permission_foreground_window_not_deferred_by_recent_input(monkeypatch):
    """ISSUE-180 (12-22 신고 '182 항상 허용 못누름'): 단추는 Invoke 라 앞 창이면 입력 중이어도 바로 누른다.
    뒤 창은 3초 안 입력이면 미룸."""
    logs, pressed = [], []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _hwnd: "182 - Claude")
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 202)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 1.0)
    monkeypatch.setattr(cp, "auto_click_once", lambda h, names, **_kw: pressed.append(h) or names[0])
    scanner = cp.TextScanner()
    scanner.allow_level = "all"
    prompt = "Claude가 Google Docs에서 Update document content을(를) 사용하려고 합니다"
    monkeypatch.setattr(cp, "is_foreground_window", lambda h: h == 202)
    assert scanner.try_allow(202, prompt) is not None and pressed == [202]
    assert scanner.try_allow(303, prompt) is None and pressed == [202]
    assert logs[-1][0] == "권한 요청 — 쓰는 중이라 미룸 (ISSUE-157)"


# ISSUE-249: 12-25 새 문구 — '에서' 뒤 빈칸 없음, 커넥터 이름에 빈칸
NEW249 = ("spreadsheet. 승인 필요 \ufffc Claude가 Google Sheets에서Append values to a spreadsheet을(를) 사용하려고 합니다 "
          "\ufffc Privacy Policy 거부 항상 허용 한 번 허용 원치 않는 권한 요청 신고")


def test_new_phrase_without_space_after_eseo_reads_multiword_connector():
    assert cp.permission_prompt(NEW249) == ("Google Sheets", "Append values to a spreadsheet")
    assert cp.permission_prompt("Claude가 Google Sheets에서 Append values을(를) 사용하려고") == ("Google Sheets", "Append values")


def test_old_phrase_shapes_read_exactly_as_before():
    assert cp.permission_prompt("Claude가 \ngitlab\n에서 \nList merge requests, 설명\n을(를) 사용하려고 합니다") == ("gitlab", "List merge requests")
    assert cp.permission_prompt("Claude가 gitlab에서 List merge requests을(를) 사용하려고 합니다") == ("gitlab", "List merge requests")
    assert cp.permission_prompt("Claude가 ‘ gitlab ’의  List commits, 설명  도구를 사용하려고 합니다") == ("gitlab", "List commits")
    assert cp.permission_prompt("Claude wants to use Create branch from GitHub. Deny") == ("GitHub", "Create branch")
    assert cp.permission_prompt("Claude가 이 세션에 저장소를 추가하려고 합니다 Owner changsu423 Repo my Access push") == (cp.REPO_ADD, "changsu423/my push")
    assert cp.permission_prompt("Claude가 사용했습니다 — 답이 끝남") is None


def test_issue_281_read_only_phrases_and_button_fallback():
    assert cp.permission_prompt("Claude가 커넥터 리소스를 나열하려고 합니다 거부 항상 허용 한 번 허용") == ("커넥터", "read 커넥터 리소스")
    assert cp.permission_prompt("Claude가 저장소 목록을 조회하려고 합니다 거부 항상 허용 한 번 허용") == ("커넥터", "read 저장소 목록")
    assert cp.permission_prompt("답 글에 Claude가 커넥터 리소스를 나열하려고 합니다") is None
    assert cp.permission_prompt("Claude가 저장소를 삭제하려고 합니다 거부 항상 허용") is None


def _scanner(monkeypatch, level, buttons, chat="https://claude.ai/chat/x"):
    logs, pressed = [], []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    monkeypatch.setattr(cp.win32gui, "GetWindowText", lambda _hwnd: "172 - Claude")
    monkeypatch.setattr(cp.win32gui, "GetForegroundWindow", lambda: 172)
    monkeypatch.setattr(cp, "is_foreground_window", lambda h: True)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 60.0)
    monkeypatch.setattr(cp, "auto_click_once", lambda h, names, **_kw: pressed.append(names[0]) or names[0])
    monkeypatch.setattr(cp, "_CONFIRM_SIGNAL_LAST", {})
    scanner = cp.TextScanner()
    scanner.allow_level = level
    scanner._allow_chat[172] = chat
    monkeypatch.setattr(scanner, "_permission_allow_buttons", lambda _h: list(buttons))
    return scanner, logs, pressed


def test_new_phrase_is_allowed_and_leaves_confirm_signal_after_pressing(monkeypatch):
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["거부", "항상 허용", "한 번 허용"])
    assert scanner.try_allow(172, NEW249) == ("always", "Google Sheets", "Append values to a spreadsheet")
    assert pressed == ["항상 허용"]
    assert any(t == "확인 신호 — 새 문구 권한 허용: Google Sheets · Append values to a spreadsheet (ISSUE-249)" for t, _ in logs)
    assert not any("ISSUE-281" in t for t, _ in logs)


def test_issue_281_signal_only_on_read_ko_and_once_fallback(monkeypatch):
    text = "Claude가 커넥터 리소스를 나열하려고 합니다 거부 한 번 허용"
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["거부", "한 번 허용"])
    assert cp.permission_choice("커넥터", "read 커넥터 리소스") == "always"
    # '항상 허용' 이 없으면 '한 번 허용'으로 넘어간다
    monkeypatch.setattr(cp, "auto_click_once",
                        lambda _h, names, **_kw: pressed.append(names[0]) or (names[0] if "한 번 허용" in names else None))
    assert scanner.try_allow(172, text) == ("always", "커넥터", "read 커넥터 리소스")
    assert pressed == ["항상 허용", "한 번 허용"]
    assert any("ISSUE-281" in t for t, _ in logs)


def test_unread_phrase_presses_only_when_level_all_and_deny_and_allow_buttons_and_request_words(monkeypatch):
    text = "알 수 없는 새 문구 승인 필요 Claude가 뭔가를 사용하려고 합니다 거부 항상 허용 한 번 허용"
    assert cp.permission_prompt(text) is None
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["거부", "항상 허용", "한 번 허용"])
    assert scanner.try_allow(172, text) == ("always", "(문구 못 읽음)", "(모름)")
    assert pressed == ["항상 허용"]
    assert any("새 문구 권한 허용" in t for t, _ in logs)
    # 항상 허용이 없으면 한 번 허용
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["거부", "한 번 허용"])
    assert scanner.try_allow(172, text)[0] == "once" and pressed == ["한 번 허용"]


@pytest.mark.parametrize("level", ["notify", "read"])
def test_unread_phrase_not_pressed_unless_level_all(monkeypatch, level):
    text = "승인 필요 Claude가 뭔가를 사용하려고 합니다 거부 항상 허용 한 번 허용"
    scanner, logs, pressed = _scanner(monkeypatch, level, ["거부", "항상 허용", "한 번 허용"])
    assert scanner.try_allow(172, text) is None and pressed == []
    assert logs[-1][0] == "권한 요청 — 문구 못 읽음 (ISSUE-157)"
    assert "거부" not in logs[-1][1][0].split("단추:")[1]


def test_unread_phrase_not_pressed_when_only_words_in_body_or_deny_missing(monkeypatch):
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["항상 허용", "한 번 허용"])   # 거부 없음
    assert scanner.try_allow(172, "승인 필요 Claude가 뭔가를 사용하려고 합니다") is None and pressed == []
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["거부", "항상 허용"])   # 문구에 요청 낱말 없음(본문에 단추 이름만)
    assert scanner.try_allow(172, "대화 본문에 거부 항상 허용 이라는 낱말만 있음, 권한 이야기") is None and pressed == []
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["거부", "모든 쿠키 허용"])   # 허용 단추가 쿠키 것
    assert scanner.try_allow(172, "승인 필요 사용하려고 합니다") is None and pressed == []


def test_common_package_manager_settings_are_never_clicked(monkeypatch):
    text = "자주 사용되는 패키지 관리자에 액세스하는 것을 허용합니다. 클라우드 샌드박스 모든 조직의 API 키 및 로그인"
    scanner, logs, pressed = _scanner(monkeypatch, "all", ["모든 조직의 API 키 및 로그인 허용"])
    assert scanner.try_allow(172, text) is None
    assert pressed == []
