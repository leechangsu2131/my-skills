"""한 건 맡기기(handoff) 시험 — 가짜 기록만 쓴다. 매니저·GitLab·브라우저에 묻지 않는다."""
from datetime import datetime, timedelta

import json
import os
import pytest

import foreman as fm
import handoff as ho

NOW = datetime(2026, 12, 14, 11, 20)

LOG = """[2026-12-14 08:51:41] ② 계속 일괄 진행
  성공 171 (262a171@sc.gyo6.net) — '다음' 보냄

[2026-12-14 08:54:08] 소진으로 연 창 단추
  164 (262a164@sc.gyo6.net) — '다시 시도' 누름

[2026-12-14 09:00:00] 소진 기록
  165 (262a165@sc.gyo6.net) — 답 받음 · 무엇 · 13:50 풀림

[2026-12-14 11:15:20] 맡기기
  성공 Edge · 한멜 (lee2131@hanmail.net) — T120 국어사전
"""


def card(name, sid, **kw):
    return {"name": name, "sid": sid, "key": "P-" + name, "kind": "done", "open": False, "hwnd": 0, **kw}


def test_log_activity_reads_sends_and_clicks_not_quota_lines():
    act = ho.log_activity(LOG)
    assert act["262a164@sc.gyo6.net"][0] == datetime(2026, 12, 14, 8, 54)
    assert "소진으로 연 창 단추" in act["262a164@sc.gyo6.net"][1]
    assert act["262a171@sc.gyo6.net"][1] == "계속 일괄 진행"
    assert "262a165@sc.gyo6.net" not in act          # 소진 기록은 활동이 아님
    assert act["lee2131@hanmail.net"][0] == datetime(2026, 12, 14, 11, 15)


def test_account_status_5h_rule_pause_and_refill():
    act = ho.log_activity(LOG)
    c164 = card("164", "acct:262a164@sc.gyo6.net")
    # 12-14 11:20 에 164 는 08:54 '다시 시도' 뒤 5시간 안 → 맡기지 않음(그날 실제로 1분 만에 소진됨)
    st = ho.account_status(c164, {}, None, act, NOW)
    assert st["state"] == "recent" and "08:54" in st["why"]
    # 사용량 대기 중이면 막힘
    assert ho.account_status(c164, {}, {"resume": "2026-12-14T13:50"}, act, NOW)["state"] == "paused"
    # 한도가 다시 찬 뒤(14:00)에는 그 전 활동을 세지 않음 → 맡길 수 있음
    later = datetime(2026, 12, 14, 14, 0)
    assert ho.account_status(c164, {}, {"resume": "2026-12-14T13:50"}, act, later)["state"] == "free"
    # 기록이 오래됐으면 맡길 수 있음
    old = {"u": {"title": "옛 일", "first": "2026-12-13T16:33", "seen": "2026-12-14T11:13", "status": "끝남"}}
    assert ho.account_status(card("167", "acct:262a167@sc.gyo6.net"), old, None, {}, NOW)["state"] == "free"
    # 새 대화가 5시간 안에 생겼으면(선생님이 시킨 일) 뒤로
    new = {"u": {"title": "선생님 일", "first": "2026-12-14T10:00", "seen": "2026-12-14T10:00"}}
    assert ho.account_status(card("166", "acct:x@y"), new, None, {}, NOW)["state"] == "recent"
    # 지금 답하는 중이면 일하는 중
    busy = card("163", "acct:z@y", hwnd=5, status="답하는 중", kind="run")
    assert ho.account_status(busy, {}, None, {}, NOW)["state"] == "busy"


def test_experience_and_rank_prefers_free_experienced():
    hist = {
        "acct:a@x": {"1": {"title": "3학년 수행평가 html 만들기", "project": "학습 웹페이지 관리", "seen": "2026-12-01T10:00"},
                     "2": {"title": "단원평가 HTML", "project": "학습 웹페이지 관리", "seen": "2026-12-02T10:00"}},
        "acct:b@x": {"1": {"title": "투자 시트", "project": "투자", "seen": "2026-12-10T10:00"}},
        "acct:c@x": {"1": {"title": "수행평가 채점표", "project": "", "first": "2026-12-14T10:30", "seen": "2026-12-14T10:30"}},
    }
    assert ho.experience(hist["acct:a@x"], ["수행평가", "HTML"])[0] == 2
    state = {"groups": [
        {"name": "미분류", "cards": [card("me", "acct:me@x")]},
        {"name": "홈페이지", "cards": [card("A", "acct:a@x"), card("B", "acct:b@x"), card("C", "acct:c@x")]},
    ]}
    rows = ho.rank_accounts(state, {"chat_history": hist}, {}, {}, ["수행평가", "html"], NOW)
    assert [r["name"] for r in rows] == ["A", "B", "C"]   # C 는 경험 있지만 5시간 안 활동 → 뒤로, 미분류는 빠짐
    assert rows[0]["score"] == 2 and rows[2]["state"] == "recent"


def test_parse_remote_ssh_alias_https_and_github():
    assert ho.parse_remote("git@gitlab.com-homepage:changsu423/homepage.git") == ("gitlab", "changsu423/homepage")
    assert ho.parse_remote("https://gitlab.com/changsu4231/obsidian.git\n") == ("gitlab", "changsu4231/obsidian")
    assert ho.parse_remote("https://github.com/leechangsu2131/my-skills.git") == ("github", "leechangsu2131/my-skills")
    with pytest.raises(ValueError):
        ho.parse_remote("https://example.com/x/y.git")


TASKS = """| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |
|---|---|---|---|---|
| T119 | 다른 일 | `a.html` | 기준 | 완료 |
| T120 | 국어사전 | `dictionary-practice.html` `education.html` | 기준 | 검토(MR !71, claude-web-167 12-14) |
<!-- 할 일 끝 -->"""


def test_tasks_status_and_set_only_that_row():
    assert ho.tasks_status(TASKS, "T120").startswith("검토(MR !71")
    assert ho.tasks_status(TASKS, "T999") == ""
    out = ho.set_tasks_status(TASKS, "T120", "선생님(12-14 합침)")
    assert ho.tasks_status(out, "T120") == "선생님(12-14 합침)"
    assert ho.tasks_status(out, "T119") == "완료"
    assert "`dictionary-practice.html` `education.html` | 기준 |" in out
    with pytest.raises(ValueError):
        ho.set_tasks_status(TASKS, "T999", "x")


def test_worker_of_title_and_card_lookup():
    assert ho.worker_of_title("[claude-web-167] T120 국어사전") == "167"
    assert ho.worker_of_title("[claude-web-한멜] T120") == "한멜"
    assert ho.worker_of_title("T120 이름 없음") == ""
    state = {"groups": [{"name": "깃허브", "cards": [card("Edge · 한멜", "edge:acct:l@h")]},
                        {"name": "홈페이지", "cards": [card("167", "acct:262a167@x")]}]}
    assert ho.card_by_worker(state, "167")["name"] == "167"
    assert ho.card_by_worker(state, "한멜")["name"] == "Edge · 한멜"


def test_merge_draft_parses_as_approved_draft():
    c = card("167", "acct:262a167@x", chat_url="https://claude.ai/chat/abc", hwnd=3, open=True)
    text = fm.DRAFTS_HEAD + ho.merge_draft(c, 71, "515a9a89" * 5, "1쪽 통과", "[claude-web-167] T120")
    d = fm.parse_drafts(text)[-1]
    assert d["title"] == "167" and d["approved"] and not d["sent"]
    assert "sha=515a9a89" in d["text"] and "합치기만" in d["text"]


def test_idle_section_holds_recent_accounts(tmp_path, monkeypatch):
    monkeypatch.setattr(fm, "plan_path", lambda g: tmp_path / "plan.md")
    (tmp_path / "plan.md").write_text("x", encoding="utf-8")
    state = {"groups": [{"name": "홈페이지", "cards": [card("164", "s1", kind="idle"), card("167", "s2", kind="idle")]}]}
    lines = fm.idle_section(state, {"164": "마지막 활동 12-14 08:54 — 5시간 안"})
    assert any("뺀 1" in ln and "164" in ln for ln in lines)
    assert any("놀고 있는 1" in ln and "167" in ln and "164" not in ln for ln in lines)


def test_head_of_status():
    assert ho._head("선생님(12-14 합침)") == "선생님"
    assert ho._head("진행(claude-web-167 12-14 12:16)") == "진행"
    assert ho._head("검토") == "검토" and ho._head("") == ""


def _git(*args, cwd):
    import subprocess
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_record_updates_tasks_and_log_on_main_via_temp_worktree(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git("init", "-q", "--bare", str(origin), cwd=tmp_path)
    _git("clone", "-q", str(origin), str(work), cwd=tmp_path)
    _git("config", "user.email", "t@t", cwd=work)
    _git("config", "user.name", "t", cwd=work)
    (work / "docs" / "worklog").mkdir(parents=True)
    (work / "docs" / "TASKS.md").write_text(TASKS + "\n", encoding="utf-8")
    _git("add", ".", cwd=work)
    _git("commit", "-q", "-m", "init", cwd=work)
    _git("branch", "-M", "main", cwd=work)
    _git("push", "-q", "origin", "main", cwd=work)
    _git("fetch", "-q", "origin", cwd=work)
    sha = ho.record(work, "T120", "선생님(시험)", ["- 2026-12-14 13:00 T120 합침 (시험)"])
    assert sha
    _git("fetch", "-q", "origin", cwd=work)
    import subprocess
    show = lambda f: subprocess.run(["git", "show", f"origin/main:{f}"], cwd=work, capture_output=True,   # noqa: E731
                                    encoding="utf-8").stdout
    assert ho.tasks_status(show("docs/TASKS.md"), "T120") == "선생님(시험)"
    assert "T120 합침 (시험)" in show("docs/worklog/claude-code-T120.md")
    msg = subprocess.run(["git", "log", "-1", "--format=%s", "origin/main"], cwd=work, capture_output=True, encoding="utf-8").stdout
    assert msg.strip().endswith("[skip ci]")
    assert subprocess.run(["git", "status", "--porcelain"], cwd=work, capture_output=True, encoding="utf-8").stdout == ""   # 원래 폴더는 안 건드림


def test_drafts_attach_line_parsed_and_checked(tmp_path):
    f = tmp_path / "검사지.pdf"
    f.write_bytes(b"%PDF")
    text = fm.DRAFTS_HEAD + f"""
## 167
- 프로필: Profile 23
- 대화: https://claude.ai/chat/abc
- 까닭: 시험
- 첨부: {f}; `{tmp_path / '없는.pdf'}`
- 승인: [x]

```글
첨부한 PDF 를 읽어 주세요.
```
"""
    d = fm.parse_drafts(text)[-1]
    assert d["files"] == [str(f), str(tmp_path / "없는.pdf")]
    c = card("167", "s", hwnd=3, open=True, chat_url="https://claude.ai/chat/abc")
    assert "없는.pdf" in fm.check_send(d, c)
    d["files"] = [str(f)]
    assert fm.check_send(d, c) == ""
    d["files"] = ["상대경로.pdf"]
    assert "절대 경로" in fm.check_send(d, c)


def test_bulk_first_seen_is_not_new_chat():
    """매니저가 프로젝트 목록을 처음 읽으면 옛 대화 여럿이 같은 'first' 를 받는다 — 새 대화로 세지 않음(12-14 Edge·네이버)."""
    hist = {str(i): {"title": f"옛 대화 {i}", "first": "2026-12-14T10:21", "seen": "2026-12-14T10:21"} for i in range(4)}
    assert ho.account_status(card("N", "acct:n@x"), hist, None, {}, NOW)["state"] == "free"
    hist["new"] = {"title": "새 일", "first": "2026-12-14T10:40", "seen": "2026-12-14T10:40"}
    assert ho.account_status(card("N", "acct:n@x"), hist, None, {}, NOW)["state"] == "recent"


def test_tasks_status_with_grade_prefix_my_skills():
    rows = "| T123 | 답안지 | `a/` | 기준 | R · 검토 대기 |"
    assert ho.tasks_status(rows, "T123") == "검토 대기"
    assert ho.set_tasks_status(rows, "T123", "선생님(합침)").endswith("| R · 선생님(합침) |")


class _Response:
    def __init__(self, value):
        self.value = value
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        import json
        return json.dumps(self.value).encode()


def test_gitlab_api_token_headers_and_send(monkeypatch):
    seen = []
    monkeypatch.setattr(ho.urllib.request, "urlopen", lambda req, **kw: (seen.append(req) or _Response({"ok": True})))
    monkeypatch.setattr(ho, "gitlab_token", lambda: "fake-secret-token")
    assert ho.api_get("gitlab", "owner/repo", "/x") == {"ok": True}
    assert seen[-1].get_header("Private-token") == "fake-secret-token"
    assert ho.api_send("gitlab", "owner/repo", "PUT", "/x", {"sha": "abc"}) == {"ok": True}
    assert seen[-1].get_header("Private-token") == "fake-secret-token"
    assert seen[-1].data == b'{"sha": "abc"}'
    monkeypatch.setattr(ho, "gitlab_token", lambda: "")
    ho.api_get("gitlab", "owner/repo", "/x")
    assert seen[-1].get_header("Private-token") is None


def test_gitlab_merge_waits_then_merges_with_sha(monkeypatch, tmp_path):
    statuses = iter(["unchecked", "mergeable"])
    requests = []
    monkeypatch.setattr(ho, "api_get", lambda *a: {"detailed_merge_status": next(statuses)})
    monkeypatch.setattr(ho, "api_send", lambda *a: (requests.append(a) or {"state": "merged"}))
    monkeypatch.setattr(ho, "get_mr", lambda *a: {"iid": 4, "state": "merged", "merge_sha": "m"})
    slept = []
    monkeypatch.setattr(ho, "_sleep", slept.append)
    got = ho.merge_gitlab(tmp_path, "o/r", {"iid": 4, "sha": "headsha", "branch": "task/T4-x"})
    assert slept == [5]
    assert got["state"] == "merged"
    assert requests == [("gitlab", "o/r", "PUT", "/merge_requests/4/merge",
                         {"sha": "headsha", "should_remove_source_branch": True, "squash": False})]


def test_conflict_tasks_only_fixes_and_retries_with_new_sha(monkeypatch, tmp_path):
    statuses = iter(["conflict", "mergeable"])
    sends = []
    monkeypatch.setattr(ho, "api_get", lambda *a: {"detailed_merge_status": next(statuses)})
    monkeypatch.setattr(ho, "conflict_files", lambda *a: ["docs/TASKS.md"])
    monkeypatch.setattr(ho, "fix_log_conflicts", lambda *a: "newsha")
    monkeypatch.setattr(ho, "git", lambda *a, **kw: "newsha	refs/heads/task/T4-x")
    monkeypatch.setattr(ho, "api_send", lambda *a: (sends.append(a) or {"state": "merged"}))
    monkeypatch.setattr(ho, "get_mr", lambda *a: {"iid": 4, "state": "merged"})
    got = ho.merge_gitlab(tmp_path, "o/r", {"iid": 4, "sha": "oldsha", "branch": "task/T4-x"})
    assert got["state"] == "merged"
    assert sends[0][-1]["sha"] == "newsha"


def test_conflict_other_files_and_ci_stop_without_merge(monkeypatch, tmp_path):
    monkeypatch.setattr(ho, "api_get", lambda *a: {"detailed_merge_status": "conflict"})
    monkeypatch.setattr(ho, "conflict_files", lambda *a: ["docs/TASKS.md", "src/app.py"])
    monkeypatch.setattr(ho, "api_send", lambda *a: pytest.fail("conflicting MR must not merge"))
    with pytest.raises(RuntimeError, match="docs/TASKS.md, src/app.py"):
        ho.merge_gitlab(tmp_path, "o/r", {"iid": 4, "sha": "s", "branch": "task/T4-x"})
    monkeypatch.setattr(ho, "api_get", lambda *a: {"detailed_merge_status": "ci_still_running"})
    with pytest.raises(RuntimeError, match="CI "+"\uAC00 "+"\uC544\uC9C1 "+"\uB3C8\uB2E4"):
        ho.merge_gitlab(tmp_path, "o/r", {"iid": 4, "sha": "s", "branch": "task/T4-x"})


def test_merge_draft_mentions_missing_token_not_login():
    c = card("167", "acct:262a167@x", chat_url="https://claude.ai/chat/abc")
    text = ho.merge_draft(c, 71, "sha", "시험 통과", "T120")
    assert "GITLAB_TOKEN 이 없어" in text
    assert "\uB85C\uADF8\uC778" not in text


def test_token_never_appears_in_http_error_or_stdout(monkeypatch, capsys):
    import io
    import urllib.error
    secret = "fake-secret-token"
    monkeypatch.setattr(ho, "gitlab_token", lambda: secret)
    err = urllib.error.HTTPError("https://gitlab.test/api", 401, "Unauthorized", {}, io.BytesIO(
        ('{"message":"bad token: ' + secret + '"}').encode()))
    safe = ho._http_error(err)
    print(safe)
    captured = capsys.readouterr()
    assert secret not in str(safe)
    assert secret not in captured.out
    assert secret not in captured.err


def test_issue_log_conflict_is_auto_fixed_once(monkeypatch, tmp_path):
    statuses = iter(["conflict", "conflict"])
    fixes = []
    monkeypatch.setattr(ho, "api_get", lambda *a: {"detailed_merge_status": next(statuses)})
    monkeypatch.setattr(ho, "conflict_files", lambda *a: ["ISSUE_LOG.md", "docs/TASKS.md"])
    monkeypatch.setattr(ho, "fix_log_conflicts", lambda *a: (fixes.append(a[3]) or "newsha"))
    monkeypatch.setattr(ho, "api_send", lambda *a: pytest.fail("still conflicting MR must not merge"))
    with pytest.raises(RuntimeError, match="충돌 파일"):   # 고친 뒤에도 충돌이면 또 고치지 않고 멈춤
        ho.merge_gitlab(tmp_path, "o/r", {"iid": 4, "sha": "s", "branch": "task/T4-x"})
    assert fixes == [["ISSUE_LOG.md", "docs/TASKS.md"]]


def test_keep_both_strips_markers_only():
    text = "a\r\n<<<<<<< HEAD\r\nmine\r\n=======\r\ntheirs\r\n>>>>>>> origin/main\r\nb"
    assert ho.keep_both(text) == "a\r\nmine\r\ntheirs\r\nb"


def test_wait_rechecks_once_then_plain_reads(monkeypatch):
    urls = []
    states = iter(["unchecked", "checking", "mergeable"])
    monkeypatch.setattr(ho, "api_get", lambda k, p, rest: (urls.append(rest) or {"detailed_merge_status": next(states)}))
    monkeypatch.setattr(ho, "_sleep", lambda s: None)
    assert ho._wait_status("o/r", 9)["detailed_merge_status"] == "mergeable"
    assert urls == ["/merge_requests/9?with_merge_status_recheck=true", "/merge_requests/9", "/merge_requests/9"]


def test_429_waits_and_retries(monkeypatch):
    import io
    import urllib.error
    calls = []
    def fake(req, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise urllib.error.HTTPError("u", 429, "Too Many", {"Retry-After": "7"}, io.BytesIO(b"{}"))
        return _Response({"ok": 1})
    slept = []
    monkeypatch.setattr(ho.urllib.request, "urlopen", fake)
    monkeypatch.setattr(ho, "_sleep", slept.append)
    monkeypatch.setattr(ho, "gitlab_token", lambda: "")
    assert ho.api_get("gitlab", "o/r", "/x") == {"ok": 1}
    assert slept == [7.0]


def test_codex_log_reads_rollout_and_advises(tmp_path):
    import json as _j
    from datetime import datetime as _dt
    import codex_log as cl
    rows = [
        {"timestamp": "2026-12-14T22:32:00Z", "type": "session_meta", "payload": {"creator_account_id": "acc1"}},
        {"timestamp": "2026-12-14T22:32:00Z", "type": "event_msg", "payload": {"type": "task_started"}},
        {"timestamp": "2026-12-14T22:32:01Z", "type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "UserMessage", "content": [{"text": "/worker-foreman 홈페이지"}]}}},
        {"timestamp": "2026-12-14T22:33:00Z", "type": "event_msg", "payload": {"type": "item_completed", "item": {"type": "CommandExecution", "command": ["pwsh", "-Command", "python foreman.py send"], "exit_code": 1}}},
        {"timestamp": "2026-12-14T22:33:00Z", "type": "event_msg", "payload": {"type": "token_count", "info": {"last_token_usage": {"input_tokens": 140000}, "total_token_usage": {"input_tokens": 4000000}, "model_context_window": 258400}}},
        {"timestamp": "2026-12-14T22:42:00Z", "type": "event_msg", "payload": {"type": "task_complete", "error": {"message": "You've hit your usage limit."}}},
    ]
    p = tmp_path / "rollout.jsonl"
    p.write_text("\n".join(_j.dumps(r) for r in rows) + "\nnot json\n", encoding="utf-8")
    s = cl.read_rollout(p)
    assert s["end"] == "사용량 끊김" and s["user"][0][1].startswith("/worker-foreman") and s["bad"] == 1
    assert s["cmds"][0][1] == "python foreman.py send" and s["last_input"] == 140000
    assert "새 대화" in cl.advice(s, {"updated_at": _dt.now().timestamp()})   # 끊겼어도 54% > 40% 면 새 대화(ISSUE-053)
    s.update(last_input=90000)                                                    # 35% — 끊기면 같은 대화에서 이어서
    assert "이어 가기" in cl.advice(s, {"updated_at": _dt.now().timestamp()})
    s.update(end="끝남", last_input=110000)                                       # 43% > 40%
    assert "새 대화" in cl.advice(s, {"updated_at": _dt.now().timestamp()})
    s.update(last_input=50000)
    assert "이어 가도 됨" in cl.advice(s, {"updated_at": _dt.now().timestamp()})
    assert "날이 바뀜" in cl.advice(s, {"updated_at": 1})


def test_codex_log_show_prints_top5_big_outputs_and_total(tmp_path, monkeypatch, capsys):
    import json as _j
    from datetime import datetime as _dt
    import codex_log as cl

    long_cmd = "Get-Content docs/WORKER_GUIDE.md; Get-Content docs/TASKS.md; " + ("x" * 60)
    entries = [
        ("2026-12-16T00:17:00Z", "echo small", 5_000),
        ("2026-12-16T00:18:00Z", "cmd-12k", 12_000),
        ("2026-12-16T00:19:00Z", long_cmd, 48_000),
        ("2026-12-16T00:20:00Z", "cmd-21k", 21_000),
        ("2026-12-16T00:21:00Z", "cmd-36k", 36_000),
        ("2026-12-16T00:22:00Z", "cmd-15k", 15_000),
        ("2026-12-16T00:23:00Z", "cmd-63k", 63_000),
    ]
    rows = [
        {"timestamp": ts, "type": "event_msg", "payload": {
            "type": "item_completed",
            "item": {"type": "CommandExecution", "command": cmd, "exit_code": 0, "aggregated_output": "a" * n},
        }}
        for ts, cmd, n in entries
    ]
    p = tmp_path / "rollout.jsonl"
    p.write_text("\n".join(_j.dumps(r) for r in rows), encoding="utf-8")
    monkeypatch.setattr(cl, "threads", lambda *a, **kw: [
        {"id": "t1", "title": "홈페이지 한 바퀴", "rollout_path": str(p), "updated_at": _dt.now().timestamp()}
    ])
    cl.cmd_show("1", False)
    out = capsys.readouterr().out
    sec = out.split("## 큰 출력\n", 1)[1].split("\n## ", 1)[0]
    lines = [ln for ln in sec.splitlines() if ln.strip()]
    assert len(lines) == 6
    assert [ln.split(" · ")[1] for ln in lines[:5]] == ["63,000자", "48,000자", "36,000자", "21,000자", "15,000자"]
    assert len(lines[1].split(" · ")[2]) == 80
    assert "cmd-12k" not in sec and "echo small" not in sec
    assert lines[-1] == "명령 출력 합 20.0만 자"


def test_is_test_or_doc_and_finish_test_only_mr(monkeypatch, tmp_path):
    for p in ("tests/a.js", "sub/tests/b.py", "e2e/smoke.spec.js", "a.test.js", "b_test.js", "docs/TASKS.md", "README.md"):
        assert ho.is_test_or_doc(p), p
    for p in ("index.html", "src/app.js", "my_tests/a.js"):
        assert not ho.is_test_or_doc(p), p

    recorded = []
    monkeypatch.setattr(ho, "group_repo", lambda g: tmp_path)
    def fake_git(repo, *args, check=True, timeout=120):
        if args[:2] == ("remote", "get-url"):
            return "git@gitlab.com-homepage:changsu423/homepage.git"
        return ""   # merged diff 가 비어 GitLab MR changes API 로 fallback
    monkeypatch.setattr(ho, "git", fake_git)
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 76, "state": "merged", "sha": "head1234", "merge_sha": "abcdef123456",
        "branch": "task/T127-tests", "url": "https://gitlab.test/mr/76", "title": "[claude-web-167] T127 시험",
    })
    def fake_api_get(kind, path, rest):
        if rest.endswith("/changes"):
            return {"changes": [
                {"new_path": "tests/unit.test.js", "new_file": True},
                {"new_path": "e2e/run.js"},
                {"new_path": "docs/worklog/claude-code-T127.md"},
            ]}
        if rest.startswith("/pipelines?"):
            return [{"id": 9, "status": "success"}]
        raise AssertionError(rest)
    monkeypatch.setattr(ho, "api_get", fake_api_get)
    monkeypatch.setattr(ho, "site_of", lambda g: "")
    monkeypatch.setattr(ho, "live_matches", lambda *a: pytest.fail("시험 전용 MR 은 운영 주소를 확인하지 않음"))
    monkeypatch.setattr(ho, "record", lambda repo, tid, status, lines: (recorded.append((tid, status, lines)) or "c123456"))

    ho.cmd_finish(["홈페이지", "76"])
    tid, status, log_lines = recorded[-1]
    assert tid == "T127"
    assert status.startswith("완료(")
    assert "합침 MR !76 → abcdef1, 시험 전용 — 실기기 확인 없음. 공통 시험" in status
    assert "운영 주소 모름" not in status and "실기기 확인 ⏳" not in status
    assert all("운영 주소 모름" not in ln and "실기기 확인 ⏳" not in ln for ln in log_lines)

    # 일반 코드 MR 은 기존처럼 선생님 실기기 확인 ⏳
    monkeypatch.setattr(ho, "git", lambda repo, *args, **kw: (
        "git@gitlab.com-homepage:changsu423/homepage.git" if args[:2] == ("remote", "get-url")
        else ("M\tapp.js\n" if args[:2] == ("diff", "--name-status") else "")
    ))
    ho.cmd_finish(["홈페이지", "76"])
    _, normal_status, _ = recorded[-1]
    assert normal_status.startswith("선생님(") and "선생님 실기기 확인 ⏳" in normal_status

    # 운영 주소가 main 과 같고 CI 성공이면 선생님 확인 없이 완료(교사 결정 12-18)
    monkeypatch.setattr(ho, "site_of", lambda g: "https://site.test")
    monkeypatch.setattr(ho, "live_matches", lambda *a: [])
    ho.cmd_finish(["홈페이지", "76"])
    _, ok_status, _ = recorded[-1]
    assert ok_status.startswith("완료(") and "운영(https://site.test)" in ok_status and "⏳" not in ok_status
    # MR 에 '선생님 확인'·👀 이 있으면 그래도 선생님
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 76, "state": "merged", "sha": "head1234", "merge_sha": "abcdef123456", "branch": "task/T127-x",
        "url": "u", "title": "[claude-web-167] T127 화면 👀", "body": ""})
    ho.cmd_finish(["홈페이지", "76"])
    _, ask_status, _ = recorded[-1]
    assert ask_status.startswith("선생님(") and "MR 에 선생님 확인 표시" in ask_status


# ---------- T128: finish 끝 — 요령을 스킬 파일에 덧붙이라는 안내 ----------

def test_skill_note_only_when_repo_has_skills():
    assert ho.skill_note(False, "T7") == ""   # 스킬 없는 그룹은 예전과 같음(아무것도 안 더함)
    note = ho.skill_note(True, "T7")
    assert note.startswith("➡ T7 일에서 배운 요령") and "skills/<이름>/SKILL.md" in note and "\n" not in note
    assert ho.skill_note(True).startswith("➡ 이 일에서 배운 요령")


def test_repo_has_skills_reads_origin_main(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git("init", "-q", "--bare", str(origin), cwd=tmp_path)
    _git("clone", "-q", str(origin), str(work), cwd=tmp_path)
    _git("config", "user.email", "t@t", cwd=work)
    _git("config", "user.name", "t", cwd=work)
    (work / "docs").mkdir()
    (work / "docs" / "TASKS.md").write_text("x\n", encoding="utf-8")
    _git("add", ".", cwd=work)
    _git("commit", "-q", "-m", "init", cwd=work)
    _git("branch", "-M", "main", cwd=work)
    _git("push", "-q", "origin", "main", cwd=work)
    _git("fetch", "-q", "origin", cwd=work)
    assert ho.repo_has_skills(work) is False
    (work / "skills" / "a-skill").mkdir(parents=True)
    (work / "skills" / "a-skill" / "SKILL.md").write_text("---\nname: a-skill\n---\n", encoding="utf-8")
    _git("add", ".", cwd=work)
    _git("commit", "-q", "-m", "skill", cwd=work)
    _git("push", "-q", "origin", "main", cwd=work)
    _git("fetch", "-q", "origin", cwd=work)
    assert ho.repo_has_skills(work) is True
    assert ho.repo_has_skills(tmp_path / "없음") is False


def test_main_owner_before_backup_and_backup_when_main_is_away():
    """주 담당(topics) 먼저, 주 담당이 없을 때만 예비(backup) — 역할 재배치 12-24(cp ISSUE-118)."""
    main = card("187", "acct:m@x", role={"role": "만들기", "tag": "곱셈", "topics": ["곱셈"]})
    spare = card("189", "acct:s@x", role={"role": "만들기", "tag": "곱셈 예비", "topics": [], "backup": ["곱셈"]})
    rows = ho.rank_accounts({"groups": [{"name": "홈페이지", "cards": [spare, main]}]}, {}, {}, {}, ["곱셈"], NOW)
    assert [(r["name"], r["role_hit"]) for r in rows] == [("187", 2), ("189", 1)]
    assert "예비: 곱셈" in rows[1]["why"]
    assert "187" in fm._idle_topic_hint("곱셈 화면 고치기", [spare, main])
    assert "189" in fm._idle_topic_hint("곱셈 화면 고치기", [spare]) and "예비" in fm._idle_topic_hint("곱셈", [spare])
    assert fm._idle_topic_hint("도장", [spare, main]) == ""


def test_rank_accounts_and_pick_use_roles_topics_and_review_bonus(tmp_path, monkeypatch, capsys):
    """ISSUE-056: pick 이 카드 role·config worker_roles(sid→key)에서 전문(+2/낱말)·검토(+3)를 더해 순위·why 를 낸다."""
    cfg = {
        "chat_history": {
            "acct:d@x": {"1": {"title": "MOC 옛 대화", "project": "", "seen": "2026-12-01T10:00"}},
        },
        "worker_roles": {
            "acct:b@x": {"role": "검토·합치기", "tag": "🔍합침", "topics": []},
            "P-C": {"role": "시각화", "tag": "📊차트", "topics": ["차트"]},
        },
    }
    state = {"groups": [{"name": "옵시디언", "cards": [
        card("A", "acct:a@x", role={"role": "노트 정리", "tag": "🗂️정리", "topics": ["MOC", "노트 연결"]}),
        card("B", "acct:b@x", role={}),   # 빈 role dict → cfg.worker_roles[sid] 사용
        card("C", "", role=None),         # sid 없음 → cfg.worker_roles[key] 사용
        card("D", "acct:d@x"),            # role 없음 — 예전과 같음
    ]}]}

    rows_topic = ho.rank_accounts(state, cfg, {}, {}, ["MOC", "노트"], NOW)
    by_name = {r["name"]: r for r in rows_topic}
    assert [r["name"] for r in rows_topic[:2]] == ["A", "D"]
    assert by_name["A"]["role_hit"] == 4 and by_name["A"]["exp_score"] == 0 and by_name["A"]["score"] == 4
    assert "전문: MOC, 노트 연결" in by_name["A"]["why"]
    assert by_name["D"]["role_hit"] == 0 and by_name["D"]["score"] == 1 and "전문:" not in by_name["D"]["why"]

    rows_chart = ho.rank_accounts(state, cfg, {}, {}, ["차트"], NOW)
    assert rows_chart[0]["name"] == "C" and rows_chart[0]["role_hit"] == 2 and "전문: 차트" in rows_chart[0]["why"]

    rows_rev = ho.rank_accounts(state, cfg, {}, {}, ["MR", "검토"], NOW)
    assert rows_rev[0]["name"] == "B" and rows_rev[0]["role_hit"] == 3 and "검토·합치기" in rows_rev[0]["why"]

    # cmd_pick 출력에도 경험과 따로 역할 점수가 보이고 추천이 B 로 나옴
    mgr_dir = tmp_path / "mgr"
    mgr_dir.mkdir()
    import json
    (mgr_dir / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(ho, "manager_shared_dir", lambda: mgr_dir)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path / "none")
    monkeypatch.setattr(fm, "call", lambda m, p: state)
    ho.cmd_pick(["옵시디언", "MR", "검토"])
    out = capsys.readouterr().out
    assert "B (옵시디언) — 경험 없음 · 역할 +3" in out
    assert "역할: 검토·합치기" in out
    assert "추천: B" in out
    assert "👀 같아 보임" not in out

    # ISSUE-057 1번: pick 낱말에 디자인·화면배치 같은 말이 있으면 맨 아래 👀 안내
    ho.cmd_pick(["홈페이지", "화면배치", "디자인"])
    eye_out = capsys.readouterr().out.strip().splitlines()
    assert eye_out[-1] == "👀 같아 보임 — 혼자 맡기기보다 '선생님 할 일'에 같이 볼 것으로"


def test_finish_teacher_check_note_in_mr_body(monkeypatch, tmp_path):
    """ISSUE-057 3번: MR 설명의 '선생님 확인: 없음' 은 지금처럼, '<무언가>' 는 완료 상태 끝에 '— 볼 것:' 추가."""
    recorded = []
    monkeypatch.setattr(ho, "group_repo", lambda _g: tmp_path)
    monkeypatch.setattr(ho, "git", lambda repo, *args, **kw: (
        "git@gitlab.com-homepage:changsu423/homepage.git" if args[:2] == ("remote", "get-url")
        else ("M\tapp.js\n" if args[:2] == ("diff", "--name-status") else "")
    ))
    monkeypatch.setattr(ho, "api_get", lambda k, p, rest: [{"id": 9, "status": "success"}] if rest.startswith("/pipelines?") else {})
    monkeypatch.setattr(ho, "site_of", lambda _g: "https://site.test")
    monkeypatch.setattr(ho, "live_matches", lambda *_a: [])
    monkeypatch.setattr(ho, "record", lambda repo, tid, status, lines: (recorded.append((tid, status, lines)) or "c123456"))

    # 1) 선생님 확인: 없음 → 지금처럼 '완료(...)' (볼 것 없음, '선생님' 으로 안 바뀜)
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 81, "state": "merged", "sha": "head1234", "merge_sha": "abcdef123456",
        "branch": "task/T130-fix", "url": "u", "title": "[167] T130 정리",
        "body": "요약\n\n선생님 확인: 없음",
    })
    ho.cmd_finish(["홈페이지", "81"])
    _, st_none, _ = recorded[-1]
    assert st_none.startswith("완료(") and "볼 것:" not in st_none and "⏳" not in st_none

    # 2) 선생님 확인: 홈 화면 단추 색 → '완료(...) — 볼 것: 홈 화면 단추 색'
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 82, "state": "merged", "sha": "head1234", "merge_sha": "abcdef123456",
        "branch": "task/T131-btn", "url": "u", "title": "[167] T131 단추",
        "body": "요약\n\n- 선생님 확인: 홈 화면 단추 색",
    })
    ho.cmd_finish(["홈페이지", "82"])
    _, st_note, _ = recorded[-1]
    assert st_note.startswith("완료(") and st_note.endswith(" — 볼 것: 홈 화면 단추 색") and "⏳" not in st_note

    # 3) 60자 넘는 볼 것 → 60자로 줄임
    long_note = "가" * 75
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 83, "state": "merged", "sha": "head1234", "merge_sha": "abcdef123456",
        "branch": "task/T132-long", "url": "u", "title": "[167] T132 긴 확인",
        "body": f"선생님 확인: {long_note}",
    })
    ho.cmd_finish(["홈페이지", "83"])
    _, st_long, _ = recorded[-1]
    assert st_long.startswith("완료(") and st_long.endswith(f" — 볼 것: {'가' * 59}…")


def test_pick_suggests_knack_and_matching_skills_when_experienced_busy_or_paused(tmp_path, monkeypatch, capsys):
    """ISSUE-053: 해 본 계정이 ✅ 가 아니면(🔄/⏸) 추천 줄에 '해 봤음' + 맞는 저장소 스킬 명령(최대 2개)/없음 안내, ✅ 면 기존과 같음."""
    import json
    from datetime import timedelta

    repo = tmp_path / "repo"
    for folder, name, desc in (
        ("unit-test-html-builder", "unit-test-html-builder", "단원평가 HTML 만들기"),
        ("survey-html", "survey-html", "설문 HTML 페이지"),
        ("other-note", "other-note", "옵시디언 노트 정리"),
    ):
        d = repo / "skills" / folder
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {desc}\n---\n", encoding="utf-8")

    cfg = {
        "chat_history": {
            "acct:167@x": {"1": {"title": "수행평가 HTML 단원평가 제작 아주 긴 제목이라 잘리는 대화", "project": "", "seen": "2026-12-01T10:00"}},
        }
    }
    mgr_dir = tmp_path / "mgr"
    mgr_dir.mkdir()
    (mgr_dir / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(ho, "manager_shared_dir", lambda: mgr_dir)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path / "none")
    monkeypatch.setattr(ho, "group_repo", lambda g, cfg=None: repo if g == "홈페이지" else pytest.fail(f"unexpected group {g}"))

    # 1) 해 본 계정(167)이 🔄 일 하는 중 → 추천 168 + '해 봤음' + 맞는 스킬 최대 2개(점수 순)
    state_busy = {"groups": [{"name": "홈페이지", "cards": [
        card("167", "acct:167@x", hwnd=1, status="답하는 중"),
        card("168", "acct:168@x"),
    ]}]}
    monkeypatch.setattr(fm, "call", lambda m, p: state_busy)
    ho.cmd_pick(["HTML", "단원평가"])   # --group 없이 호출해도 추천 계정(168) 그룹으로 저장소 스킬 찾음
    out_busy = capsys.readouterr().out
    assert "추천: 168 →" in out_busy
    short_title = fm.short("수행평가 HTML 단원평가 제작 아주 긴 제목이라 잘리는 대화", 28)
    assert f"이 일은 167 이 해 봤음(대화 '{short_title}') — 지금 🔄 지금 답하는 중" in out_busy
    idx1 = out_busy.index("python foreman.py drafts 168 --new --skill skills/unit-test-html-builder --subject \"…\"")
    idx2 = out_busy.index("python foreman.py drafts 168 --new --skill skills/survey-html --subject \"…\"")
    assert idx1 < idx2
    assert "skills/other-note" not in out_busy

    # 2) 해 본 계정(167)이 ⏸ 사용량 대기 + 맞는 스킬 없음 → 안내 줄
    resume_at = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    (mgr_dir / "pauses.json").write_text(json.dumps({"acct:167@x": {"resume": resume_at}}), encoding="utf-8")
    monkeypatch.setattr(fm, "call", lambda m, p: {"groups": [{"name": "홈페이지", "cards": [
        card("167", "acct:167@x"),
        card("168", "acct:168@x"),
    ]}]})
    ho.cmd_pick(["--group", "홈페이지", "수행평가"])
    out_paused = capsys.readouterr().out
    assert "추천: 168 →" in out_paused
    assert "이 일은 167 이 해 봤음" in out_paused and "— 지금 ⏸" in out_paused
    assert "맞는 저장소 스킬 없음 — 맡김 글에 '해 본 계정·대화 제목' 한 줄을 넣고, 끝나면 finish 가 요령을 스킬로 남기게" in out_paused

    # 3) 해 본 계정(167)이 ✅ 맡길 수 있음 → 기존과 같음('해 봤음'·스킬 명령 없음)
    (mgr_dir / "pauses.json").write_text("{}", encoding="utf-8")
    ho.cmd_pick(["--group", "홈페이지", "HTML", "단원평가"])
    out_free = capsys.readouterr().out
    assert "추천: 167 →" in out_free
    assert "이 일은 " not in out_free
    assert "--skill " not in out_free


def test_finish_skill_guidance_with_and_without_skill(tmp_path, monkeypatch, capsys):
    """ISSUE-053: finish 끝 요령 안내 — 스킬로 맡긴 일이면 drafts 명령, 스킬 없이 맡긴 일이면 새 스킬 제안."""
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    monkeypatch.setattr(fm, "drafts_path", lambda: tmp_path / "drafts.md")
    monkeypatch.setattr(ho, "group_repo", lambda g: tmp_path)
    monkeypatch.setattr(ho, "git", lambda repo, *args, **kw: (
        "git@gitlab.com-homepage:changsu423/homepage.git" if args[:2] == ("remote", "get-url")
        else ("M\tapp.js\n" if args[:2] == ("diff", "--name-status") else "")
    ))
    monkeypatch.setattr(ho, "api_get", lambda k, p, rest: [{"id": 9, "status": "success"}])
    monkeypatch.setattr(ho, "site_of", lambda g: "https://site.test")
    monkeypatch.setattr(ho, "live_matches", lambda *a: [])
    monkeypatch.setattr(ho, "record", lambda repo, tid, status, lines: "c123456")

    # 1) drafts.md 에서 스킬 줄로 맡긴 일(T123, 167)
    (tmp_path / "drafts.md").write_text(
        "## 167\n- 프로필: P1\n- 대화: 새 채팅\n- 제목: T123 단원평가\n"
        "- 스킬: skills/unit-test-html-builder-light\n- 까닭: 새 일\n- 승인: [x]\n"
        "- 보냄: 12-18 10:00 — ✉\n\n```글\nT123 맡아 주세요.\n```\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 76, "state": "merged", "sha": "head1", "merge_sha": "m1",
        "branch": "task/T123-html", "url": "u", "title": "[claude-web-167] T123 단원평가",
    })
    ho.cmd_finish(["홈페이지", "76"])
    out1 = capsys.readouterr().out
    assert 'python foreman.py drafts 167 --text "' in out1
    assert "skills/unit-test-html-builder-light/SKILL.md" in out1

    # 2) sent.log 에서 send 가 붙인 SKILL.md 문구로 맡긴 일(T124, 168)
    (tmp_path / "drafts.md").write_text("", encoding="utf-8")
    (tmp_path / "sent.log").write_text(
        "[2026-12-18 10:00] 168 새 채팅\n"
        "먼저 저장소의 `skills/survey-html/SKILL.md` 를 읽고 그 안내대로 시작해 주세요.\n\nT124 설문\n→ ✉ 보냄\n\n"
        "[2026-12-17 09:00] 169 새 채팅\n"
        "먼저 저장소의 `skills/old-skill/SKILL.md` 를 읽고 그 안내대로 시작해 주세요.\n\nT100 옛 일\n→ ✉ 보냄\n\n"
        "[2026-12-18 11:00] 169 새 채팅\nT125 스킬 없이 맡김\n→ ✉ 보냄\n\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 77, "state": "merged", "sha": "head2", "merge_sha": "m2",
        "branch": "task/T124-survey", "url": "u", "title": "[claude-web-168] T124 설문",
    })
    ho.cmd_finish(["홈페이지", "77"])
    out2 = capsys.readouterr().out
    assert 'python foreman.py drafts 168 --text "' in out2
    assert "skills/survey-html/SKILL.md" in out2

    # 3) 스킬 없이 맡긴 일(T125, 169 — 169 에게 옛 T100 스킬이 있었더라도 T125 는 스킬 없음)
    monkeypatch.setattr(ho, "get_mr", lambda k, p, i: {
        "iid": 78, "state": "merged", "sha": "head3", "merge_sha": "m3",
        "branch": "task/T125-other", "url": "u", "title": "[claude-web-169] T125 기타",
    })
    ho.cmd_finish(["홈페이지", "78"])
    out3 = capsys.readouterr().out
    assert "이 일 요령을 `skills/<새 이름>/SKILL.md` 로 만들어 달라고 할지 — 같은 종류 일이 또 오면" in out3
    assert "skills/old-skill" not in out3


def test_manager_config_falls_back_to_onedrive(tmp_path, monkeypatch):
    """안티그래비티 셸: MY_SKILLS_DATA_DIR 에는 매니저 설정이 없고 OneDrive 에만 있다(ISSUE-063)."""
    own, one = tmp_path / "docs", tmp_path / "one"
    shared = one / "95. 개인" / "my-skills-data" / ho.MANAGER
    env = {"MY_SKILLS_DATA_DIR": str(own), "OneDrive": str(one)}
    assert ho.manager_shared_dir(env) == own / ho.MANAGER      # 둘 다 없으면 정한 곳
    shared.mkdir(parents=True)
    (shared / "config.json").write_text("{}", encoding="utf-8")
    assert ho.manager_shared_dir(env) == shared
    (own / ho.MANAGER).mkdir(parents=True)
    (own / ho.MANAGER / "config.json").write_text("{}", encoding="utf-8")
    os.utime(own / ho.MANAGER / "config.json", (1, 1))         # 옛날에 멈춘 사본
    assert ho.manager_shared_dir(env) == shared
    os.utime(shared / "config.json", (0, 0))
    assert ho.manager_shared_dir(env) == own / ho.MANAGER
    monkeypatch.setattr(ho, "manager_shared_dir", lambda: tmp_path / "nowhere")
    with pytest.raises(SystemExit, match="설정 파일을 못 찾음"):
        ho.group_repo("홈페이지")


def test_finish_ignores_flaws_already_on_main():
    """전부터 있던 흠은 막지 않고, 더 넓어진 넘침·처음 보는 오류·다른 너비는 막는다(ISSUE-064)."""
    base = ["index.html 390px 가로 넘침 27px", "school.html 820px 스크립트 오류: localhost:8870 blocked by CORS"]
    fresh, old = ho.already_there(["index.html 390px 가로 넘침 27px", "school.html 820px 스크립트 오류: localhost:8812 blocked by CORS"], base)
    assert fresh == [] and len(old) == 2
    fresh, old = ho.already_there(["index.html 390px 가로 넘침 60px", "index.html 820px 가로 넘침 5px",
                                   "school.html 820px 스크립트 오류: x is not defined"], base)
    assert len(fresh) == 3 and old == []
    assert ho.already_there(["a.html 390px 가로 넘침 9px"], [])[0] == ["a.html 390px 가로 넘침 9px"]


def test_weekly_usage_breaks_ties_only(tmp_path, monkeypatch, capsys):
    """점수가 같을 때만 곧 초기화되는 계정이 앞. 상태 순서·경험 점수는 그대로, 모르면 안 올린다(ISSUE-080)."""
    now = datetime.now()
    at = now.strftime("%Y-%m-%dT%H:%M")

    def week(pct, hours):
        return {"pct": pct, "read_at": at, "reset": (now + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")}

    names = ["unknown", "far", "little", "much", "exp", "waiting"]
    state = {"groups": [{"name": "홈페이지", "cards": [card(n, f"acct:{n}@x") for n in names]}]}
    cfg = {"chat_history": {"acct:exp@x": {"1": {"title": "곱셈 만들기", "seen": "2026-12-01T10:00"}}}}
    pauses = {"acct:waiting@x": {"resume": (now + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")}}
    weekly = {"acct:far@x": week(1, 100), "acct:little@x": week(80, 40), "acct:much@x": week(20, 47),
              "acct:waiting@x": week(1, 3)}

    def order(weekly_data):
        return [r["name"] for r in ho.rank_accounts(state, cfg, pauses, {}, ["곱셈"], now, weekly=weekly_data)]

    assert order(None) == ["exp", "unknown", "far", "little", "much", "waiting"]   # 기록이 없으면 지금 순서
    assert order(weekly) == ["exp", "much", "little", "unknown", "far", "waiting"]

    (tmp_path / "weekly_usage.json").write_text(json.dumps(weekly), encoding="utf-8")
    monkeypatch.setattr(ho, "manager_shared_dir", lambda *a: tmp_path)
    monkeypatch.setattr(fm, "data_dir", lambda *a: tmp_path)
    monkeypatch.setattr(fm, "call", lambda *a, **kw: state)
    ho.cmd_pick([])
    lines = {ln.split()[1]: ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("- ")}
    assert "주간 80% 남음(" in lines["much"] and "초기화" in lines["much"]
    assert lines["unknown"].endswith("주간 모름")
    assert "주간 99% 남음(" in lines["waiting"]


def _track_once(monkeypatch, kind):
    """PR 이 열렸는데 TASKS 는 「열림」 그대로인 깃허브 모양. 두 번째 바퀴로 넘어가면 LookupError."""
    monkeypatch.setattr(ho, "group_repo", lambda group: "repo")
    monkeypatch.setattr(ho, "parse_remote", lambda url: ("github", "me/repo"))
    monkeypatch.setattr(ho, "git", lambda *a, **k: "")
    monkeypatch.setattr(ho, "task_branches", lambda repo, tid: {"task/T9-x": "abc"})
    monkeypatch.setattr(ho, "find_mrs", lambda *a: [{"iid": 7, "state": "opened", "title": "T9", "url": "u"}])
    monkeypatch.setattr(ho, "tasks_status", lambda text, tid: "열림")
    monkeypatch.setattr(ho.fm, "call", lambda *a, **k: {})
    monkeypatch.setattr(ho, "card_by_worker", lambda state, who: card("176", "sid"))
    monkeypatch.setattr(ho.fm, "kind_of", lambda c: kind)
    monkeypatch.setattr(ho.fm, "is_busy", lambda c: kind == "busy")

    def stop(seconds):
        raise LookupError
    monkeypatch.setattr(ho.time, "sleep", stop)
    ho.cmd_track(["깃허브", "T9", "--worker", "176"])


def test_track_ends_when_pr_open_and_answer_done_though_tasks_still_open(monkeypatch, capsys):
    _track_once(monkeypatch, "done")
    assert "끝: MR !7 올라옴" in capsys.readouterr().out


def test_track_keeps_watching_while_worker_still_answering(monkeypatch):
    with pytest.raises(LookupError):
        _track_once(monkeypatch, "busy")
