"""권한 요청 자동 허용 원인 기록 (ISSUE-157)."""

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
