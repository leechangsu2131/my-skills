import http.client
import json

import pytest

import dashboard


@pytest.fixture
def server():
    srv = dashboard.DashboardServer(port=0)   # 빈 포트
    srv.start()
    yield srv
    srv.stop()


def _request(srv, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
    conn.request(method, path, body=body, headers=headers or {})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, data


def test_page_and_state_need_token(server):
    server.set_state({"updated": "10:00:00", "groups": [], "todo": []})
    assert _request(server, "GET", "/")[0] == 403
    assert _request(server, "GET", "/api/state?t=wrong")[0] == 403
    status, body = _request(server, "GET", f"/?t={server.token}")
    assert status == 200 and "현황판".encode("utf-8") in body
    status, body = _request(server, "GET", f"/api/state?t={server.token}")
    assert status == 200 and json.loads(body)["updated"] == "10:00:00"


def test_other_host_is_refused(server):
    # DNS rebinding 처럼 다른 이름으로 들어오는 요청은 열쇠가 맞아도 거절
    assert _request(server, "GET", f"/api/state?t={server.token}", headers={"Host": "evil.example"})[0] == 403


def test_action_is_queued_only_from_same_origin(server):
    path = f"/api/action?t={server.token}"
    body = json.dumps({"action": "focus", "key": "Profile 1", "hwnd": 701})
    status, _ = _request(server, "POST", path, body, {"Content-Type": "application/json",
                                                      "Origin": "https://evil.example"})
    assert status == 403 and server.actions.empty()
    status, _ = _request(server, "POST", path, json.dumps({"action": "rm -rf"}), {"Content-Type": "application/json"})
    assert status == 400 and server.actions.empty()
    status, _ = _request(server, "POST", path, body, {"Content-Type": "application/json",
                                                      "Origin": f"http://127.0.0.1:{server.port}"})
    assert status == 200
    assert server.actions.get_nowait() == {"action": "focus", "key": "Profile 1", "hwnd": 701}


def test_rename_action_carries_cleaned_title(server):
    path = f"/api/action?t={server.token}"
    headers = {"Content-Type": "application/json"}
    status, _ = _request(server, "POST", path, json.dumps({"action": "rename", "key": "Profile 1", "hwnd": 701,
                                                          "title": "  2학기   과제 정리 " + "가" * 300}), headers)
    assert status == 200
    req = server.actions.get_nowait()
    assert req["action"] == "rename" and req["title"].startswith("2학기 과제 정리 가")
    assert len(req["title"]) == dashboard.MAX_TITLE
    status, _ = _request(server, "POST", path, json.dumps({"action": "rename", "hwnd": 701, "title": "  "}), headers)
    assert status == 400 and server.actions.empty()


def test_chat_endpoint_returns_one_window_conversation(server):
    server.set_chats({701: {"messages": [{"who": "Claude", "text": "긴 답변\n두 줄째", "when": ""}]}})
    assert _request(server, "GET", "/api/chat?hwnd=701")[0] == 403   # 열쇠 없으면 거절
    status, body = _request(server, "GET", f"/api/chat?t={server.token}&hwnd=701")
    assert status == 200 and json.loads(body)["messages"][0]["text"] == "긴 답변\n두 줄째"
    status, body = _request(server, "GET", f"/api/chat?t={server.token}&hwnd=999")
    assert status == 200 and json.loads(body) == {"messages": []}
    assert _request(server, "GET", f"/api/chat?t={server.token}&hwnd=abc")[0] == 200


def test_url_contains_token(server):
    assert server.url == f"http://127.0.0.1:{server.port}/?t={server.token}"


def test_info_file_written_on_start_and_removed_on_stop(tmp_path):
    info = tmp_path / "sub" / "dashboard.json"
    srv = dashboard.DashboardServer(port=0, info_path=info)
    srv.start()
    try:
        data = json.loads(info.read_text(encoding="utf-8"))
        assert data["port"] == srv.port and data["token"] == srv.token and data["url"] == srv.url
        srv.set_state({"updated": "1", "groups": [], "todo": []})
        assert dashboard._call(data, "GET", "/api/state")["updated"] == "1"
    finally:
        srv.stop()
    assert not info.exists()


def test_stop_keeps_info_file_of_another_manager(tmp_path):
    info = tmp_path / "dashboard.json"
    srv = dashboard.DashboardServer(port=0, info_path=info)
    srv.start()
    info.write_text(json.dumps({"token": "other"}), encoding="utf-8")   # 다른 매니저가 새로 적음
    srv.stop()
    assert info.exists()


def test_enter_action_is_queued(server):
    status, _ = _request(server, "POST", f"/api/action?t={server.token}",
                         body=json.dumps({"action": "enter", "key": "Profile 1", "hwnd": 7}),
                         headers={"Content-Type": "application/json"})
    assert status == 200
    assert server.actions.get_nowait() == {"action": "enter", "key": "Profile 1", "hwnd": 7}


def test_assign_action_needs_group_and_item(server):
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}", body=json.dumps(body),  # noqa: E731
                                 headers={"Content-Type": "application/json"})[0]
    assert post({"action": "assign", "group": "홈페이지"}) == 400
    assert post({"action": "assign", "group": " 홈페이지 ", "item": "math-3-2-5-perf"}) == 200
    assert server.actions.get_nowait() == {"action": "assign", "key": "", "hwnd": 0,
                                           "group": "홈페이지", "item": "math-3-2-5-perf"}


def test_goto_and_rename_url_only_claude_chats(server):
    """카드 대화 목록(ISSUE-049): goto 는 claude.ai 대화 주소가 꼭 있어야, rename 의 주소도 claude.ai 대화만."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}", body=json.dumps(body),  # noqa: E731
                                 headers={"Content-Type": "application/json"})[0]
    good = "https://claude.ai/chat/0123abcd-0123-4567-89ab-0123456789ab"
    assert post({"action": "goto", "key": "P", "hwnd": 3}) == 400
    assert post({"action": "goto", "key": "P", "hwnd": 3, "url": "https://evil.example/chat/x"}) == 400
    assert post({"action": "rename", "key": "P", "hwnd": 3, "title": "새 이름", "url": "javascript:alert(1)"}) == 400
    assert post({"action": "goto", "key": "P", "hwnd": 3, "url": good}) == 200
    assert server.actions.get_nowait() == {"action": "goto", "key": "P", "hwnd": 3, "url": good}
    assert post({"action": "goto", "key": "P", "hwnd": 3, "url": good, "quiet": True}) == 200   # 작업반장(ISSUE-202)
    assert server.actions.get_nowait()["quiet"] is True
    assert post({"action": "open", "key": "P", "hwnd": 0, "quiet": True}) == 200
    assert server.actions.get_nowait()["quiet"] is True
    assert post({"action": "open", "key": "P", "hwnd": 0}) == 200
    assert "quiet" not in server.actions.get_nowait()
    assert post({"action": "rename", "key": "P", "hwnd": 3, "title": "새 이름", "url": good}) == 200
    assert server.actions.get_nowait() == {"action": "rename", "key": "P", "hwnd": 3, "title": "새 이름", "url": good}


def test_reply_and_run_cmd_actions_are_checked(server):
    path = f"/api/action?t={server.token}"
    headers = {"Content-Type": "application/json"}
    url = "https://claude.ai/chat/" + "a" * 8 + "-" + "b" * 4 + "-" + "c" * 4 + "-" + "d" * 4 + "-" + "e" * 12
    # 대화 주소가 없거나 claude.ai 대화가 아니면, 글이 비면 거절
    for bad in ({"text": "네", "url": ""}, {"text": "네", "url": "https://evil.example/chat/x"}, {"text": "  ", "url": url}):
        assert _request(server, "POST", path, json.dumps({"action": "reply", "key": "P", "hwnd": 7, **bad}), headers)[0] == 400
    assert server.actions.empty()
    status, _ = _request(server, "POST", path, json.dumps({"action": "reply", "key": "P", "hwnd": 7,
                                                          "text": " 2번으로 해 주세요 ", "url": url}, ensure_ascii=False).encode(), headers)
    assert status == 200
    assert server.actions.get_nowait() == {"action": "reply", "key": "P", "hwnd": 7, "text": "2번으로 해 주세요", "url": url}
    assert _request(server, "POST", path, json.dumps({"action": "run_cmd", "key": "P", "hwnd": 7, "cmd": " "}), headers)[0] == 400
    status, _ = _request(server, "POST", path, json.dumps({"action": "run_cmd", "key": "P", "hwnd": 7,
                                                          "cmd": "python  scripts/a.py   --x"}), headers)
    assert status == 200 and server.actions.get_nowait()["cmd"] == "python scripts/a.py --x"


def test_new_chat_action_needs_window_and_text(server):
    """ISSUE-094: 작업반장 — 그 창 그룹 프로젝트에 새 대화로 맡기기. 열린 창(hwnd)과 글이 있어야 함."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}",  # noqa: E731
                                 body=json.dumps(body, ensure_ascii=False).encode(), headers={"Content-Type": "application/json"})[0]
    assert post({"action": "new_chat", "key": "P", "hwnd": 0, "text": "일"}) == 400
    assert post({"action": "new_chat", "key": "P", "hwnd": 7, "text": "  "}) == 400
    assert server.actions.empty()
    assert post({"action": "new_chat", "key": "P", "hwnd": 7, "text": " U7 맡아 주세요 ", "title": " U7  배당 "}) == 200
    assert server.actions.get_nowait() == {"action": "new_chat", "key": "P", "hwnd": 7, "text": "U7 맡아 주세요", "title": "U7 배당"}
    # ISSUE-110: 프로젝트를 지정하면 그 프로젝트로(학교 보고서는 '보고서 작성')
    assert post({"action": "new_chat", "key": "P", "hwnd": 7, "text": "일", "project": " 보고서  작성 "}) == 200
    assert server.actions.get_nowait()["project"] == "보고서 작성"


def test_pin_group_project_action_needs_sid_and_title(server):
    path = f"/api/action?t={server.token}"
    headers = {"Content-Type": "application/json"}
    post = lambda data: _request(server, "POST", path, json.dumps(data, ensure_ascii=False).encode(), headers)[0]
    assert post({"action": "pin_group_project", "sid": "account"}) == 400
    assert server.actions.empty()
    assert post({"action": "pin_group_project", "sid": "account", "title": " 깃허브  작업 "}) == 200
    assert server.actions.get_nowait() == {"action": "pin_group_project", "key": "", "hwnd": 0,
                                           "sid": "account", "title": "깃허브 작업"}


def test_watch_actions_need_claude_chat_url(server):
    """ISSUE-067: 우클릭 메뉴 — 자동감시·북마크·대화 열기는 claude.ai 대화 주소만."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}", body=json.dumps(body),  # noqa: E731
                                 headers={"Content-Type": "application/json"})[0]
    url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    assert post({"action": "watch", "key": "Profile 1", "hwnd": 0, "url": "https://evil.example/x"}) == 400
    assert post({"action": "watch", "key": "", "hwnd": 0, "url": url}) == 400
    assert post({"action": "watch", "key": "Profile 1", "hwnd": 0, "url": url, "title": "  가   나 "}) == 200
    assert server.actions.get_nowait() == {"action": "watch", "key": "Profile 1", "hwnd": 0, "url": url, "title": "가 나"}
    assert post({"action": "unwatch", "key": "Profile 1", "hwnd": 0}) == 200
    assert post({"action": "refresh_chats", "key": "Profile 1", "hwnd": 7}) == 200


def test_spent_schedule_action_takes_hhmm_or_blank(server):
    """ISSUE-068: 시각 예약은 'HH:MM' 또는 ''(취소)만."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}", body=json.dumps(body),  # noqa: E731
                                 headers={"Content-Type": "application/json"})[0]
    for bad in ("2pm", "25:00", "14:60", "1400"):
        assert post({"action": "spent_schedule", "hwnd": 0, "time": bad}) == 400
    assert post({"action": "spent_schedule", "hwnd": 0, "time": "14:00"}) == 200
    assert server.actions.get_nowait() == {"action": "spent_schedule", "key": "", "hwnd": 0, "time": "14:00"}
    assert post({"action": "spent_schedule", "hwnd": 0, "time": ""}) == 200
    assert server.actions.get_nowait()["time"] == ""


def test_todo_actions_validated(server):
    """ISSUE-069: 할 일 — 글은 다듬고, id 는 12자리, 상태·맡기기 방식은 정해진 것만, 맡기기는 창 번호 필요."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}", body=json.dumps(body),  # noqa: E731
                                 headers={"Content-Type": "application/json"})[0]
    assert post({"action": "todo_add", "hwnd": 0, "text": "   "}) == 400
    assert post({"action": "todo_add", "hwnd": 0, "text": " 12월  매매일지 ", "group": "투자"}) == 200
    assert server.actions.get_nowait() == {"action": "todo_add", "key": "", "hwnd": 0, "text": "12월 매매일지", "group": "투자"}
    tid = "0123456789ab"
    assert post({"action": "todo_set", "hwnd": 0, "id": "../x", "state": "done"}) == 400
    assert post({"action": "todo_set", "hwnd": 0, "id": tid, "state": "boom"}) == 400
    assert post({"action": "todo_set", "hwnd": 0, "id": tid, "state": "done"}) == 200
    assert server.actions.get_nowait()["state"] == "done"
    assert post({"action": "todo_assign", "hwnd": 0, "id": tid}) == 400
    assert post({"action": "todo_assign", "hwnd": 5, "id": tid, "mode": "evil"}) == 400
    assert post({"action": "todo_assign", "hwnd": 5, "id": tid, "mode": "here"}) == 200
    assert server.actions.get_nowait() == {"action": "todo_assign", "key": "", "hwnd": 5, "id": tid, "mode": "here"}


def test_todo_adopt_needs_claude_chat_url(server):
    """ISSUE-071: 열린 대화를 작업으로 등록 — claude.ai 대화 주소와 계정이 있어야."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}", body=json.dumps(body),  # noqa: E731
                                 headers={"Content-Type": "application/json"})[0]
    url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    assert post({"action": "todo_adopt", "key": "Profile 1", "hwnd": 3, "url": "https://x.example/"}) == 400
    assert post({"action": "todo_adopt", "key": "", "hwnd": 3, "url": url}) == 400
    assert post({"action": "todo_adopt", "key": "Profile 1", "hwnd": 3, "url": url, "title": " 학교  기물 "}) == 200
    assert server.actions.get_nowait()["title"] == "학교 기물"


def test_reply_and_new_chat_pass_only_existing_absolute_files(server, tmp_path):
    """ISSUE-105: 파일 첨부 — 이 PC 에 있는 절대 경로만 넘김(10개까지), 없거나 상대 경로는 뺌, 없으면 files 칸 없음."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}",  # noqa: E731
                                 body=json.dumps(body, ensure_ascii=False).encode(), headers={"Content-Type": "application/json"})[0]
    pdf = tmp_path / "검사지.pdf"
    pdf.write_bytes(b"%PDF")
    url = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
    assert post({"action": "reply", "key": "P", "hwnd": 7, "text": "봐 주세요", "url": url,
                 "files": [str(pdf), str(tmp_path / "없음.pdf"), "상대.pdf", 3]}) == 200
    assert server.actions.get_nowait()["files"] == [str(pdf)]
    assert post({"action": "new_chat", "key": "P", "hwnd": 7, "text": "맡아 주세요", "files": [str(pdf)] * 12}) == 200
    assert len(server.actions.get_nowait()["files"]) == 10
    assert post({"action": "new_chat", "key": "P", "hwnd": 7, "text": "맡아 주세요", "files": "C:/a.pdf"}) == 200
    assert "files" not in server.actions.get_nowait()


def test_task_history_in_page_and_state(server):
    """ISSUE-119 1단계: 현황판 HTML 과 /api/state 에 task_history 가 들어간다."""
    sample = [{
        "group": "깃허브",
        "error": "",
        "days": 5,
        "older_done": 3,
        "rows": [{
            "id": "T130",
            "title": "후속 일 🔒T129",
            "status": "열림",
            "done": False,
            "worker": "",
            "trail": ["claude-web-176"],
            "merge": None,
            "last_news": "2026-12-18 10:00 T130 시작",
            "locked_by": ["T129"],
        }],
    }]
    server.set_state({"updated": "10:00:00", "groups": [], "todo": [], "task_history": sample})
    status, page = _request(server, "GET", f"/?t={server.token}")
    html = page.decode("utf-8")
    assert status == 200 and 'id="taskhistory"' in html and "function taskHistory(" in html
    assert "jumpHistoryRow" in html and "끝난 일 " in html
    status, body = _request(server, "GET", f"/api/state?t={server.token}")
    assert status == 200 and json.loads(body)["task_history"] == sample


def test_move_group_action_is_validated_and_queued(server):
    """ISSUE-124: 새 프로필 첫 설정 — move_group 액션은 프로필 키와 그룹 이름이 있어야 대기열에 들어간다."""
    post = lambda body: _request(server, "POST", f"/api/action?t={server.token}",  # noqa: E731
                                 body=json.dumps(body, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json"})[0]
    assert post({"action": "move_group", "key": "", "group": "홈페이지"}) == 400
    assert post({"action": "move_group", "key": "Profile 36", "group": "  "}) == 400
    assert server.actions.empty()
    assert post({"action": "move_group", "key": "Profile 36", "hwnd": 0, "group": " 홈페이지 "}) == 200
    assert server.actions.get_nowait() == {"action": "move_group", "key": "Profile 36", "hwnd": 0, "group": "홈페이지"}


def test_line_up_add_and_remove_validation(server):
    """ISSUE-195: line_up_add(빈 글·빈 key 거절, MAX_REPLY 한도)·line_up_remove(TODO_ID 꼴만) 및 토큰·출처 검사."""
    path = f"/api/action?t={server.token}"
    headers = {"Content-Type": "application/json"}
    post = lambda body, hdr=headers, p=path: _request(server, "POST", p,  # noqa: E731
                                                      body=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                                      headers=hdr)[0]
    # 토큰·출처 거절은 기존과 같음
    assert post({"action": "line_up_add", "key": "P1", "text": "다음 일"},
                p="/api/action?t=wrong") == 403
    assert post({"action": "line_up_add", "key": "P1", "text": "다음 일"},
                hdr={**headers, "Origin": "https://evil.example"}) == 403
    # line_up_add: 빈 글·빈 key 거절
    assert post({"action": "line_up_add", "key": "P1", "text": "   "}) == 400
    assert post({"action": "line_up_add", "key": "", "text": "다음 일"}) == 400
    assert server.actions.empty()
    # line_up_add: 긴 글은 MAX_REPLY 로 잘리고, 정상 요청은 대기열에 들어감
    long_text = "  가" + "나" * (dashboard.MAX_REPLY + 50) + "  "
    assert post({"action": "line_up_add", "key": "P1", "hwnd": 0, "text": long_text}) == 200
    req = server.actions.get_nowait()
    assert req["action"] == "line_up_add" and req["key"] == "P1"
    assert len(req["text"]) == dashboard.MAX_REPLY
    assert req["text"].startswith("가나")
    # line_up_remove: TODO_ID 꼴(소문자 16진 12자)만 허용
    for bad_id in ("", "abc", "12345678901", "1234567890123", "ABCDEF123456", "12345678901g"):
        assert post({"action": "line_up_remove", "key": "P1", "id": bad_id}) == 400
    assert server.actions.empty()
    valid_id = "012345abcdef"
    assert post({"action": "line_up_remove", "key": "P1", "id": valid_id}) == 200
    assert server.actions.get_nowait() == {"action": "line_up_remove", "key": "P1", "hwnd": 0, "id": valid_id}
