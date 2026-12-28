"""현황판: 매니저가 이 PC 안에서만 여는 작은 웹 페이지 (ISSUE-030 ①).

- 주소: http://127.0.0.1:<포트>/?t=<열쇠>. 127.0.0.1 에만 열려 밖(다른 PC)에서는 못 들어온다.
- 열쇠(token)는 매니저를 켤 때마다 새로 만든다. 열쇠 없는 요청, Host·Origin 이 이 주소가 아닌 요청은 거절
  (다른 웹사이트가 몰래 단추를 누르게 하는 것 막기).
- 화면 데이터는 매니저(화면 스레드)가 몇 초마다 set_state 로 넣어 두고, 서버 스레드는 그것만 내준다.
- 단추는 서버가 직접 하지 않고 actions 대기열에 넣는다. 매니저가 화면 스레드에서 꺼내 처리한다.
  메시지를 실제로 보내는 일(추천 실행)은 매니저 창에서 한 번 더 확인을 받는다.
- 켜져 있는 동안 주소·열쇠를 이 PC 로컬 파일(INFO_PATH, OneDrive 아님)에 적어 둔다 → 같은 PC 의 Claude Code 가
  `python dashboard.py state` 처럼 읽어 쓸 수 있다(ISSUE-040). 끌 때 지운다. 열쇠는 매번 바뀌므로 파일도 그때뿐.
"""
from __future__ import annotations

import json
import os
import queue
import re
import secrets
import sys
import threading
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ACTIONS = ("focus", "open", "recommend", "rename", "suggest", "dismiss", "resume", "enter", "assign", "goto", "resume_all", "one_by_one", "stop_one_by_one", "reply", "run_cmd", "work_done",
           "watch", "unwatch", "bookmark", "open_chat", "refresh_chats",   # 우클릭 메뉴(ISSUE-067)
           "spent_schedule",   # 소진 풀린 것 시각 예약(ISSUE-068)
           "auto_close",   # 일시 중지 창 자동 닫기 켜고 끄기(ISSUE-079)
           "todo_add", "todo_set", "todo_assign", "todo_adopt", "line_up_add", "line_up_remove",   # 다음 차례(ISSUE-195)
           "chain_add", "chain_remove",   # 다음 계정으로 잇기(ISSUE-198)
           "new_chat",   # 작업반장이 그 창 그룹 프로젝트에 새 대화로 일 맡기기(ISSUE-094)
            "move_group", "pin_group_project",   # 프로필 그룹·그룹 프로젝트 설정
            "problem_report", "shell_done")   # 문제 신고 묶음 만들기(ISSUE-151) · 명령 창 완료(ISSUE-176)
TODO_ID = re.compile(r"^[0-9a-f]{12}$")
MAX_TODO = 300
CHAT_URL = re.compile(r"^https://claude\.ai/chat/[0-9a-f-]{36}$")   # 카드 대화 목록의 대화 주소만 받는다(ISSUE-049)
MAX_BODY = 16384
MAX_TITLE = 120
MAX_REPLY = 4000   # 카드에서 보내는 답(ISSUE-030 ①)
MAX_FILES = 10


def _files(data: dict) -> list[str]:
    """reply·new_chat 에 붙일 파일(절대 경로, 10개까지, ISSUE-105) — 이 PC 의 파일만, 없거나 모양이 틀리면 뺀다.
    현황판은 이 PC 안(127.0.0.1)에서만 받으니 경로는 이 PC 사람이 준 것."""
    raw = data.get("files")
    if not isinstance(raw, list):
        return []
    out = []
    for f in raw[:MAX_FILES]:
        f = str(f or "").strip()
        if f and len(f) < 400 and os.path.isabs(f) and os.path.isfile(f):
            out.append(f)
    return out


def _files_field(data: dict) -> dict:
    files = _files(data)
    return {"files": files} if files else {}
MAX_CMD = 400
INFO_PATH = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "my-skills" / "util-chrome-profiles" / "dashboard.json"


class DashboardServer:
    def __init__(self, port: int = 8765, info_path: Path | None = None):
        self.token = secrets.token_urlsafe(16)
        self.actions: queue.Queue[dict] = queue.Queue()
        self._state = b"{}"
        self._chats: dict[int, bytes] = {}   # hwnd → 그 창에서 읽은 최근 대화(카드를 펼칠 때만 받아 감)
        self._lock = threading.Lock()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.port = port
        self.info_path = info_path   # 주소·열쇠를 적어 둘 로컬 파일(None 이면 안 적음 — 시험용)

    # ───── 매니저 쪽에서 부르는 것 ─────
    def start(self) -> None:
        handler = _make_handler(self)
        try:
            self._httpd = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        except OSError:   # 포트를 다른 프로그램이 쓰면 빈 포트로
            self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="dashboard", daemon=True)
        self._thread.start()
        self._write_info()

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        self._remove_info()

    def _write_info(self) -> None:
        if not self.info_path:
            return
        try:
            self.info_path.parent.mkdir(parents=True, exist_ok=True)
            info = {"url": self.url, "port": self.port, "token": self.token, "pid": os.getpid(),
                    "started": time.strftime("%Y-%m-%d %H:%M:%S")}
            self.info_path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass   # 못 적어도 현황판은 그대로 쓴다

    def _remove_info(self) -> None:
        if not self.info_path:
            return
        try:   # 다른 매니저가 새로 적은 것은 지우지 않는다
            if json.loads(self.info_path.read_text(encoding="utf-8")).get("token") == self.token:
                self.info_path.unlink()
        except (OSError, ValueError):
            pass

    @property
    def running(self) -> bool:
        return self._httpd is not None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?t={self.token}"

    def set_state(self, state: dict) -> None:
        started = time.perf_counter()
        cpu = time.thread_time()
        data = json.dumps(state, ensure_ascii=False).encode("utf-8")
        encode = ((time.perf_counter() - started) * 1000.0, (time.thread_time() - cpu) * 1000.0)
        started = time.perf_counter()
        cpu = time.thread_time()
        with self._lock:
            self._state = data
        self._last_state_parts = (encode, ((time.perf_counter() - started) * 1000.0,
                                           (time.thread_time() - cpu) * 1000.0))

    def state_bytes(self) -> bytes:
        with self._lock:
            return self._state

    def set_chats(self, chats: dict[int, dict]) -> None:
        started = time.perf_counter()
        cpu = time.thread_time()
        before = self.__dict__.get("_chats_made") or {}   # hwnd → (대화, 바이트). 대화가 같을 때만 다시 씀(ISSUE-252)
        made = {}
        for h, c in chats.items():
            old = before.get(int(h))
            made[int(h)] = old if old and old[0] == c else (c, json.dumps(c, ensure_ascii=False).encode("utf-8"))
        self._chats_made = made
        data = {h: row[1] for h, row in made.items()}
        encode = ((time.perf_counter() - started) * 1000.0, (time.thread_time() - cpu) * 1000.0)
        started = time.perf_counter()
        cpu = time.thread_time()
        with self._lock:
            self._chats = data
        self._last_chats_parts = (encode, ((time.perf_counter() - started) * 1000.0,
                                           (time.thread_time() - cpu) * 1000.0))

    def chat_bytes(self, hwnd: int) -> bytes | None:
        with self._lock:
            return self._chats.get(hwnd)


def _make_handler(server: DashboardServer):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):   # pythonw 에서는 콘솔이 없으니 조용히
            pass

        def _allowed(self) -> bool:
            host_ok = self.headers.get("Host", "") in (f"127.0.0.1:{server.port}", f"localhost:{server.port}")
            token = parse_qs(urlparse(self.path).query).get("t", [""])[0]
            return host_ok and secrets.compare_digest(token, server.token)

        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self._allowed():
                return self._send(403, "열쇠가 맞지 않습니다. 매니저에서 '현황판 열기'로 다시 여세요.".encode("utf-8"),
                                  "text/plain; charset=utf-8")
            path = urlparse(self.path).path
            if path == "/":
                return self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            if path == "/api/state":
                return self._send(200, server.state_bytes(), "application/json; charset=utf-8")
            if path == "/api/chat":
                try:
                    hwnd = int(parse_qs(urlparse(self.path).query).get("hwnd", ["0"])[0])
                except ValueError:
                    hwnd = 0
                body = server.chat_bytes(hwnd) or b'{"messages":[]}'
                return self._send(200, body, "application/json; charset=utf-8")
            return self._send(404, b"not found", "text/plain")

        def do_POST(self):
            origin = self.headers.get("Origin")
            if (not self._allowed() or urlparse(self.path).path != "/api/action"
                    or (origin and origin not in (f"http://127.0.0.1:{server.port}", f"http://localhost:{server.port}"))):
                return self._send(403, b'{"ok":false}', "application/json")
            try:
                length = min(int(self.headers.get("Content-Length", "0")), MAX_BODY)
                data = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, OSError):
                return self._send(400, b'{"ok":false}', "application/json")
            if not isinstance(data, dict) or data.get("action") not in ACTIONS:
                return self._send(400, b'{"ok":false}', "application/json")
            try:
                hwnd = int(data.get("hwnd") or 0)
            except (TypeError, ValueError):
                return self._send(400, b'{"ok":false}', "application/json")
            req = {"action": data["action"], "key": str(data.get("key") or ""), "hwnd": hwnd}
            if data["action"] in ("open", "open_chat", "goto") and data.get("quiet") is True:
                req["quiet"] = True   # 작업반장이 시킨 것 — 화면을 뺏지 않게(ISSUE-202). 현황판에서 누른 것에는 없다
            if data["action"] == "shell_done":
                try:
                    code = int(data.get("code", 0))
                except (TypeError, ValueError):
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(profile=str(data.get("profile") or "")[:80], cmd=str(data.get("cmd") or "")[:2000],
                           code=code, output=str(data.get("output") or "")[-4000:],
                           cwd=str(data.get("cwd") or "")[:500])
            if data["action"] == "rename":
                title = " ".join(str(data.get("title") or "").split())[:MAX_TITLE]
                if not title:
                    return self._send(400, b'{"ok":false}', "application/json")
                req["title"] = title
            if data["action"] == "work_done":
                group = str(data.get("group") or "").strip()[:100]
                number = str(data.get("number") or "").strip()[:40]
                if not group or not number:
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(group=group, number=number, only=str(data.get("only") or "")[:500],
                           why=str(data.get("why") or "")[:500], dry_run=bool(data.get("dry_run")),
                           undo=bool(data.get("undo")), force=bool(data.get("force")))
            if data["action"] in ("rename", "goto"):   # 카드 대화 목록의 다른 대화(ISSUE-049) — claude.ai 대화 주소만
                url = str(data.get("url") or "")
                if url and not CHAT_URL.match(url) or data["action"] == "goto" and not url:
                    return self._send(400, b'{"ok":false}', "application/json")
                if url:
                    req["url"] = url
            if data["action"] in ("watch", "bookmark", "open_chat", "todo_adopt"):   # 우클릭 메뉴(ISSUE-067) — claude.ai 대화 주소만
                url = str(data.get("url") or "")
                if not CHAT_URL.match(url) or not req["key"]:
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(url=url, title=" ".join(str(data.get("title") or "").split())[:MAX_TITLE])
            if data["action"] == "spent_schedule":   # 'HH:MM' 예약, '' 취소(ISSUE-068)
                hhmm = str(data.get("time") or "")
                if hhmm and not (re.fullmatch(r"\d\d:\d\d", hhmm) and hhmm[:2] < "24" and hhmm[3:] < "60"):
                    return self._send(400, b'{"ok":false}', "application/json")
                req["time"] = hhmm
            if data["action"] == "auto_close":
                req["on"] = data.get("on") is True
            if data["action"] == "todo_add":   # 할 일 목록(ISSUE-069)
                text = " ".join(str(data.get("text") or "").split())[:MAX_TODO]
                if not text:
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(text=text, group=" ".join(str(data.get("group") or "").split())[:MAX_TITLE])
            if data["action"] == "line_up_add":
                text = str(data.get("text") or "").strip()[:MAX_REPLY]
                if not text or not req["key"]:
                    return self._send(400, b'{"ok":false}', "application/json")
                req["text"] = text
            if data["action"] == "line_up_remove":
                tid = str(data.get("id") or "")
                if not TODO_ID.fullmatch(tid):
                    return self._send(400, b'{"ok":false}', "application/json")
                req["id"] = tid
            if data["action"] == "chain_add":
                text = str(data.get("text") or "").strip()[:MAX_REPLY]
                if not text or not req["key"]:
                    return self._send(400, b'{"ok":false}', "application/json")
                req["text"] = text
            if data["action"] == "chain_remove":
                tid = str(data.get("id") or "")
                if not TODO_ID.fullmatch(tid):
                    return self._send(400, b'{"ok":false}', "application/json")
                req["id"] = tid
            if data["action"] in ("todo_set", "todo_assign"):
                tid = str(data.get("id") or "")
                state = str(data.get("state") or "")
                mode = str(data.get("mode") or "new")
                if (not TODO_ID.match(tid) or data["action"] == "todo_set" and state not in ("todo", "doing", "done", "del")
                        or data["action"] == "todo_assign" and (not hwnd or mode not in ("new", "here"))):
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(id=tid, **({"state": state} if data["action"] == "todo_set" else {"mode": mode}))
            if data["action"] == "reply":   # 카드에서 답 보내기 — 쓸 때 보던 대화 주소와 함께(다른 대화면 매니저가 안 보냄)
                text = str(data.get("text") or "").strip()[:MAX_REPLY]
                url = str(data.get("url") or "")
                if not text or not CHAT_URL.match(url):
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(text=text, url=url, **_files_field(data))
            if data["action"] == "new_chat":   # 새 대화로 맡기기(ISSUE-094) — 열린 창에만, 글은 답과 같은 길이까지
                text = str(data.get("text") or "").strip()[:MAX_REPLY]
                if not text or not hwnd:
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(text=text, title=" ".join(str(data.get("title") or "").split())[:MAX_TITLE], **_files_field(data),
                           **({"project": p} if (p := " ".join(str(data.get("project") or "").split())[:MAX_TITLE]) else {}))   # 프로젝트 지정(ISSUE-110)
            if data["action"] == "run_cmd":   # 명령 대기함 — 매니저가 지금 답에 있는 명령인지·허용 목록인지 다시 보고 확인 창
                cmd = " ".join(str(data.get("cmd") or "").split())[:MAX_CMD]
                if not cmd:
                    return self._send(400, b'{"ok":false}', "application/json")
                req["cmd"] = cmd
            if data["action"] == "assign":   # 맡김표 [맡기기](ISSUE-048) — 매니저 창에서 창·메시지를 확인받는다
                group, item = (" ".join(str(data.get(k) or "").split())[:MAX_TITLE] for k in ("group", "item"))
                if not (group and item):
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(group=group, item=item)
            if data["action"] == "move_group":   # 프로필을 지정한 그룹으로(ISSUE-124)
                group = " ".join(str(data.get("group") or "").split())[:MAX_TITLE]
                if not req["key"] or not group:
                    return self._send(400, b'{"ok":false}', "application/json")
                req["group"] = group
            if data["action"] == "pin_group_project":
                sid = " ".join(str(data.get("sid") or "").split())[:MAX_TITLE]
                title = " ".join(str(data.get("title") or "").split())[:MAX_TITLE]
                if not sid or not title:
                    return self._send(400, b'{"ok":false}', "application/json")
                req.update(sid=sid, title=title)
            if data["action"] == "problem_report":   # 문제 신고 묶음 만들기(ISSUE-151)
                req["note"] = " ".join(str(data.get("note") or "").split())[:MAX_TODO]
            server.actions.put(req)
            return self._send(200, b'{"ok":true}', "application/json")

    return Handler


PAGE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>현황판</title>
<style>
:root{--bg:#14181f;--card:#1e2430;--line:#323b4b;--text:#e8ecf2;--dim:#8a95a8;--ask:#ffd166;--run:#7cc4ff;--ok:#8be28b;--wait:#b8a3ff;--bad:#ff8a8a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 "Malgun Gothic",system-ui,sans-serif}
header{display:flex;align-items:baseline;gap:16px;padding:12px 20px;border-bottom:1px solid var(--line)}
header h1{font-size:18px;margin:0}header .dim{color:var(--dim);font-size:12px}
main{padding:14px 20px}
#todo{background:#262013;border:1px solid #5c4a1c;border-radius:8px;padding:10px 14px;margin-bottom:16px}
#todo h2{font-size:15px;margin:0 0 6px;color:var(--ask)}#todo ul{margin:0;padding-left:18px}#todo li{margin:3px 0}
#todo .none{color:var(--dim)}#todo .chips{display:inline-flex;flex-wrap:wrap;gap:4px;vertical-align:middle}
#todo .chip{padding:0 7px;border-radius:9px}#todo .tail{color:var(--dim);font-size:12px;margin-left:6px}
.groups{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
.group h2{font-size:15px;margin:0 0 8px;color:var(--dim);font-weight:600}
.card{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:6px;padding:8px 10px;margin-bottom:8px}
.card.ask{border-left-color:var(--ask)}.card.run{border-left-color:var(--run)}.card.done{border-left-color:var(--ok)}
.card.wait{border-left-color:var(--wait)}.card.closed{opacity:.55}
.top{display:flex;justify-content:space-between;gap:8px}.name{font-weight:700}.worker{color:var(--run);font-size:12px}
.badge{font-size:12px;padding:1px 6px;border-radius:9px;background:#2c3444;white-space:nowrap}
.chat{display:flex;align-items:center;gap:6px;margin-top:4px}.chat-title{font-size:13px;color:#f0f2f5;word-break:break-all}
button.edit{padding:0 6px;font-size:12px}
.card.clickable{cursor:pointer}.card.clickable:hover{border-color:#4a5870}
.card.expanded{border-color:#6b7d99;box-shadow:0 0 0 1px #6b7d99}
.convo{margin-top:8px;max-height:60vh;overflow:auto;border-top:1px solid var(--line);padding-top:6px;cursor:auto}
.msg{border-radius:6px;padding:6px 8px;margin:6px 0}.msg.me{background:#232b3a;margin-left:24px}.msg.ai{background:#1a2a24}
.msg .who{font-size:11px;color:var(--dim);margin-bottom:2px}.msg .text{white-space:pre-wrap;word-break:break-word;font-size:13px}
.hint{color:var(--dim);font-size:11px;margin-top:4px}
.line{color:var(--dim);font-size:12px;margin-top:3px;word-break:break-all}
.last{font-size:12px;margin-top:4px;color:#c9d1dc;max-height:3.2em;overflow:hidden}
.btns{margin-top:6px;display:flex;gap:6px;flex-wrap:wrap}
button{background:#2c3444;color:var(--text);border:1px solid #46526a;border-radius:4px;padding:2px 8px;font:inherit;font-size:12px;cursor:pointer}
button:hover{background:#3a4559}button.go{border-color:var(--run);color:var(--run)}
#err{color:var(--bad);font-size:12px}
.task{font-size:12px;margin-top:3px;color:#ffe3a3;word-break:break-all}
.checklist{background:#1a1f29;border:1px solid var(--line);border-radius:6px;padding:6px 8px;margin-bottom:8px;font-size:12px}
.ck-head{color:var(--dim);margin-bottom:3px}.ck-row{display:flex;gap:8px;padding:2px 0;border-top:1px solid #262d3a}
.ck-key{min-width:9em;font-family:Consolas,monospace;word-break:break-all}.ck-tasks{display:flex;flex-direction:column;gap:1px}
.ck-none .ck-key{color:var(--bad)}.ck-dup .ck-key{color:var(--ask)}.ck-done .ck-key,.ck-task.ck-done{color:var(--dim)}
.ck-link{cursor:pointer;text-decoration:underline dotted}.dim{color:var(--dim)}
.kinds{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:16px}
.kind{background:var(--card);border:1px solid var(--line);border-top:3px solid var(--line);border-radius:6px;padding:8px 10px;max-height:32vh;overflow:auto}
.kind h3{font-size:14px;margin:0 0 4px}.kind.stopped{border-top-color:var(--wait)}.kind.ask{border-top-color:var(--ask)}
.kind.done{border-top-color:var(--ok)}.kind .row{font-size:12px;margin:4px 0;word-break:break-all}.kind .row button{margin-left:4px}
.kinds .running{grid-column:1/-1;color:var(--dim);font-size:12px}
@media (max-width:800px){.kinds{grid-template-columns:1fr}}
.blocked{font-size:12px;margin-top:3px;color:var(--bad);word-break:break-all}.card.blocked-card{border-left-color:var(--bad)}
.reply{margin-top:6px;display:flex;gap:6px;align-items:flex-end}.reply textarea{flex:1;min-height:2.4em;max-height:30vh;resize:vertical;
background:#141a24;color:var(--text);border:1px solid #46526a;border-radius:4px;padding:4px 6px;font:inherit;font-size:13px}
.cmds{margin-top:6px;border-top:1px dashed var(--line);padding-top:4px}
.cmd{font-size:12px;margin:4px 0;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 6px;align-items:start}
.cmd .why{grid-column:1/-1;color:var(--dim);font-size:11px}
.cmd code{display:block;font-family:Consolas,monospace;background:#141a24;border:1px solid #2a3344;padding:3px 6px;border-radius:4px;
white-space:pre-wrap;word-break:break-all;max-height:4.6em;overflow:auto}
.cmd .ops{display:flex;gap:4px}.cmd .ops button{white-space:nowrap}
.cmd.no code{color:#b7c0cf}
.cm,.cm ul{position:fixed;list-style:none;margin:0;padding:4px 0;background:#232a37;border:1px solid #4a5870;border-radius:6px;
min-width:220px;max-width:420px;max-height:70vh;overflow:auto;box-shadow:0 6px 18px #0008;z-index:50;font-size:13px}
.cm li{padding:4px 12px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cm li:hover,.cm li.on{background:#34405a}
.cm li.sub::after{content:" ▸";float:right;color:var(--dim)}.cm li.off{color:var(--dim);cursor:default}.cm li.sep{border-top:1px solid #3a4559;padding:0;margin:3px 0}
.cm .seen{color:var(--dim);font-size:11px;margin-left:8px}
#watches{background:#17222b;border:1px solid #2f5068;border-radius:8px;padding:8px 14px;margin-bottom:16px}
#watches h2{font-size:15px;margin:0 0 4px;color:var(--run)}#watches .row{font-size:12px;margin:3px 0}#watches .row button{margin-left:6px}
#board{background:#182029;border:1px solid #33465c;border-radius:8px;padding:8px 14px;margin-bottom:16px}
#board h2{font-size:15px;margin:4px 0 6px;color:var(--run)}#board h2 small{color:var(--dim);font-weight:400;font-size:12px}
#boardtbl{border-collapse:collapse;width:100%;font-size:12.5px}
#boardtbl th{text-align:left;color:var(--dim);font-weight:600;border-bottom:1px solid var(--line);padding:3px 6px}
#boardtbl td{border-bottom:1px solid #262e3b;padding:3px 6px;vertical-align:top}
#boardtbl td.who{white-space:nowrap;cursor:pointer}#boardtbl td.guess,#boardtbl .guess{color:var(--dim);font-style:italic}
#boardtbl td.blk{color:var(--bad)}#boardtbl td.at{color:var(--dim);white-space:nowrap}
#tasktbl,#unlinked table{border-collapse:collapse;width:100%;font-size:12.5px}
#tasktbl th{text-align:left;color:var(--dim);font-weight:600;border-bottom:1px solid var(--line);padding:3px 6px}
#tasktbl td{border-bottom:1px solid #262e3b;padding:4px 6px;vertical-align:top}#tasktbl td.task{font-weight:600;min-width:160px}
#tasktbl td.task small{color:var(--dim);font-weight:400;margin-left:4px}#tasktbl tr.done td{color:var(--dim)}#tasktbl tr.done td.task{text-decoration:line-through}
#tasktbl td.who{white-space:nowrap;cursor:pointer;color:var(--run)}#tasktbl .guess{color:var(--dim);font-style:italic}
#tasktbl td.blk{color:var(--bad)}#tasktbl td.at,#tasktbl td.trail{color:var(--dim);white-space:nowrap}
#tasktbl td.ops{white-space:nowrap}#tasktbl td.ops button,#tasktbl td.ops select{margin:1px 2px}#tasktbl select{max-width:200px}
#unlinked{margin-top:10px;font-size:12.5px}#unlinked summary{font-size:13px;color:var(--dim);cursor:pointer}#unlinked .u{margin:2px 0}
#taskhistory{margin-top:10px}
.hist-grp{margin-top:6px;border-top:1px solid #262e3b;padding-top:4px}
.hist-grp summary{cursor:pointer;color:var(--dim);font-size:13px;font-weight:600}
.hist-tbl{border-collapse:collapse;width:100%;font-size:12px;margin-top:4px}
.hist-tbl th{text-align:left;color:var(--dim);font-weight:600;border-bottom:1px solid var(--line);padding:3px 6px}
.hist-tbl td{border-bottom:1px solid #262e3b;padding:3px 6px;vertical-align:top}
.hist-tbl td.hid{white-space:nowrap;font-weight:700;color:var(--run)}
.hist-tbl td.who.link{color:var(--run);cursor:pointer}
.hist-tbl td.trail,.hist-tbl td.hmerge,.hist-tbl td.hnews{color:var(--dim)}
.hist-tbl tr.done td{color:var(--dim)}
.hist-tbl tr.locked td{opacity:.58}
.hist-tbl .lock-ref{padding:0 5px;font-size:11px;border-color:#5c4a1c;color:var(--ask);background:#262013}
.hist-tbl tr.flash td{background:#35445e;transition:background .3s}
#workers{margin-top:10px}#workers summary{cursor:pointer;color:var(--dim);font-size:13px}
.todoadd{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}.todoadd input{flex:1;min-width:220px}
.watchline{font-size:12px;margin-top:3px;color:var(--run);word-break:break-all}
.render{background:#2a1a1a;border:1px solid #6b2f2f;color:#ffb4b4;border-radius:6px;padding:6px 10px;margin-bottom:12px;font-size:13px;
cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.render.full{white-space:normal}
</style></head><body>
<header><h1>현황판</h1><span class="dim" id="updated"></span><span id="err"></span>
<span class="dim" style="margin-left:auto">F11 = 전체 화면 · 이 PC 안에서만 열림</span></header>
<main><div id="render" class="render" hidden></div><section id="todo"><h2>내가 할 일</h2><ul id="todolist"></ul><div id="log" class="hint"></div></section><section id="board"><h2>🗂 작업 현황 <small>— 할 일 하나 = 작업 하나. 맡긴 대화·거쳐 간 계정이 그 줄에 쌓이고, 소식은 작업자가 답 끝에 붙인 [상태] 줄(흐린 글씨 = 상태 줄 없어 답 첫 문장)</small></h2>
<table id="tasktbl"></table>
<div class="todoadd"><select id="todogroup"></select><input id="todotext" placeholder="새 작업 적기 (Enter 더하기)" maxlength="300">
<button id="todoaddbtn">더하기</button><button id="hintcopy" title="프로젝트 지침에 붙여 넣을 문장">상태 줄 지침 복사</button></div>
<div id="unlinked"></div>
<div id="taskhistory"></div>
<details id="workers"><summary>👥 작업자별 한 줄</summary><table id="boardtbl"></table></details>
</section><section id="watches" hidden></section><section class="kinds" id="kinds"></section><section class="groups" id="groups"></section></main>
<script>
const token = new URLSearchParams(location.search).get("t") || "";
const expanded = new Set();   // 펼친 카드(창 번호)
const chatCache = {};         // 창 번호 → 받아 온 대화(JSON 글)
let lastState = null;
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
async function act(action, key, hwnd, title, extra) {
  try {
    const r = await fetch("/api/action?t=" + encodeURIComponent(token), {method: "POST",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({action, key, hwnd, title, ...(extra || {})})});
    if (!r.ok) throw new Error(r.status);
    setTimeout(load, 800);
  } catch (e) { document.getElementById("err").textContent = "단추를 보내지 못했습니다: " + e.message; }
}
function cls(c) {
  if (!c.open) return "closed";
  if (c.status === "내 답 필요" || c.rec === "look") return "ask";
  if (c.status === "답하는 중" || c.status === "보낸 뒤 대기") return "run";
  if (c.rec === "wait" || c.pause) return "wait";
  return "done";
}
function card(c) {
  const d = el("div", "card " + cls(c));
  const top = el("div", "top"); const left = el("div");
  left.append(el("span", "name", c.name));
  if (c.worker) left.append(el("span", "worker", "  " + c.worker));
  top.append(left);
  top.append(el("span", "badge", c.open ? (c.status || "열림") : "닫힘"));
  d.append(top);
  if (c.is_chat) {
    const t = el("div", "chat");
    t.append(el("span", "chat-title", "💬 " + (c.chat_title || "(제목 없음)")));
    const e = el("button", "edit", "✎"); e.title = "대화 이름 고치기 — claude.ai 에도 바로 적용";
    e.onclick = () => {
      const v = prompt("새 대화 이름 (claude.ai 대화 제목도 바뀝니다)", c.chat_title || "");
      if (v && v.trim() && v.trim() !== c.chat_title) act("rename", c.key, c.hwnd, v.trim());
    };
    t.append(e);
    if (c.can_suggest) {
      const s = el("button", "edit", "🪄"); s.title = "대화를 읽고 요약한 제목 제안받기(Gemini) — 바로 바꾸지는 않음";
      s.onclick = () => act("suggest", c.key, c.hwnd); t.append(s);
    }
    d.append(t);
    const sg = c.suggestion || {};
    if (sg.busy) d.append(el("div", "line", "🪄 요약 제목 만드는 중…"));
    if (sg.error) d.append(el("div", "line", "🪄 제안 못 받음: " + sg.error));
    if (sg.title) {
      const row = el("div", "chat"); row.append(el("span", "line", "🪄 제안: " + sg.title));
      const ok = el("button", "go", "적용"); ok.title = "claude.ai 대화 제목을 이 이름으로 바꿉니다";
      ok.onclick = () => act("rename", c.key, c.hwnd, sg.title);
      const no = el("button", "", "버리기"); no.onclick = () => act("dismiss", c.key, c.hwnd);
      row.append(ok, no); d.append(row);
    }
  }
  const seen = new Set(c.is_chat && c.chat_title ? [c.chat_title] : []);   // 지금 대화(💬)와 같은 것은 빼고(ISSUE-078)
  const others = (c.recents || []).filter(r => !(c.is_chat && r.current) && r.title && !seen.has(r.title) && seen.add(r.title))
                                   .slice(0, c.is_chat ? 2 : 3);   // 작업자마다 대화 셋: 지금 대화 + 최근 둘
  if (others.length) {   // 대화 목록 위(ISSUE-049): 답하는 중 ⏳, 읽지 않은 답 ●, [가기]·✎
    const box = el("div", "recents");
    for (const r of others) {
      const row = el("div", "chat");
      row.append(el("span", "line", (r.current ? "▶ " : r.running ? "⏳ " : r.unread ? "● " : "· ") + r.title));
      if (c.open && c.hwnd && !r.current) {
        const g = el("button", "edit", "가기"); g.title = "이 창을 이 대화로 옮깁니다 — 창이 잠깐 앞으로 옵니다";
        g.onclick = () => act("goto", c.key, c.hwnd, undefined, {url: r.url}); row.append(g);
        const e = el("button", "edit", "✎"); e.title = "이 대화로 가서 이름 고치기(창은 그 대화에 남음)";
        e.onclick = () => {
          const v = prompt("새 대화 이름 (claude.ai 대화 제목도 바뀝니다 — 창이 이 대화로 옮겨 갑니다)", r.title);
          if (v && v.trim() && v.trim() !== r.title) act("rename", c.key, c.hwnd, v.trim(), {url: r.url});
        };
        row.append(e);
      }
      box.append(row);
    }
    d.append(box);
  }
  if (c.closed) d.append(el("div", "line", "⏹ " + c.closed.at + " 닫을 때 " + c.closed.label +
                                          (c.closed.title ? " · " + c.closed.title : "")));
  if (c.pause) d.append(el("div", "line", "⏸ " + c.pause));
  if (c.watch) d.append(el("div", "watchline", "👁 자동감시: " + (c.watch.title || "") + " — " + (c.watch.note || "")));
  d.oncontextmenu = (ev) => { ev.preventDefault(); showMenu(ev.clientX, ev.clientY, cardMenu(c)); };
  for (const t of c.tasks || []) d.append(el("div", "task", "📋 " + t));
  if (c.repo) d.append(el("div", "line", "📒 " + c.repo));
  if (c.blocked) { d.classList.add("blocked-card"); d.append(el("div", "blocked", "🚧 일지 막힘 — " + c.blocked)); }
  if (c.rec_label) d.append(el("div", "line", "→ " + c.rec_label + (c.rec_reason ? " (" + c.rec_reason + ")" : "")));
  if (c.ask_text) d.append(el("div", "line", "❓ 물음: " + c.ask_text));
  if (c.last) d.append(el("div", "last", c.last));
  const b = el("div", "btns");
  if (c.open) { const x = el("button", "", "창 앞으로"); x.onclick = () => act("focus", c.key, c.hwnd); b.append(x); }
  else { const x = el("button", "", "열기"); x.onclick = () => act("open", c.key, 0); b.append(x); }
  if (c.open && c.hwnd && !c.is_chat) {
    const x = el("button", "", "최근 대화로"); x.title = "이 창을 프로젝트 대화 목록 맨 위(가장 최근) 대화로 옮깁니다 — 창이 잠깐 앞으로 옵니다";
    x.onclick = () => act("enter", c.key, c.hwnd); b.append(x);
  }
  if (c.can_resume) {
    const x = el("button", "go", "열고 이어서"); x.title = "닫을 때 대화를 엽니다 — 뜬 뒤 '계속'·'다시 시도' 단추를 누르고, 작업 중 멈췄던 것은 단추가 없으면 '계속'을 한 번 보냅니다";
    x.onclick = () => act("resume", c.key, 0); b.append(x);
  }
  if (c.open && (c.rec === "continue" || c.rec === "new")) {
    const x = el("button", "go", "추천 실행: " + c.rec_label); x.title = "매니저 창에서 한 번 더 확인한 뒤 보냅니다";
    x.onclick = () => act("recommend", c.key, c.hwnd); b.append(x);
  }
  d.append(b);
  if ((c.commands || []).length) d.append(commands(c));
  if (c.open && c.hwnd && c.can_reply) d.append(replyBox(c));
  if (c.open && c.hwnd) {   // 카드를 누르면 최근 대화 전체를 펼친다
    d.classList.add("clickable");
    d.onclick = (ev) => { if (!ev.target.closest("button, .convo, .reply, .cmds")) toggle(c.hwnd); };
    if (expanded.has(c.hwnd)) {
      d.classList.add("expanded");
      const p = el("div", "convo"); p.dataset.hwnd = c.hwnd;
      fillConvo(p, chatCache[c.hwnd]);
      d.append(p);
    } else {
      d.append(el("div", "hint", "▾ 눌러서 최근 대화 펼치기"));
    }
  }
  return d;
}
// ───── 카드 우클릭 메뉴(ISSUE-067): 윈도우 메뉴처럼 ▸ 에 올리면 다음 칸이 열림 ─────
let menuOpen = false;
function closeMenu() { document.querySelectorAll(".cm").forEach(m => m.remove()); menuOpen = false; }
document.addEventListener("click", (ev) => { if (!ev.target.closest(".cm")) closeMenu(); });
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape") closeMenu(); });
window.addEventListener("blur", closeMenu);
function showMenu(x, y, items, level, parentLeft) {
  level = level || 0;
  document.querySelectorAll(".cm").forEach(m => { if (+m.dataset.level >= level) m.remove(); });
  const ul = el("ul", "cm"); ul.dataset.level = level;
  for (const it of items) {
    if (it.sep) { ul.append(el("li", "sep")); continue; }
    const li = el("li", it.sub ? "sub" : (it.off ? "off" : ""), it.label);
    if (it.seen) li.append(el("span", "seen", it.seen));
    if (it.tip) li.title = it.tip;
    li.onmouseenter = () => {
      ul.querySelectorAll("li.on").forEach(o => o.classList.remove("on"));
      document.querySelectorAll(".cm").forEach(m => { if (+m.dataset.level > level) m.remove(); });
      if (it.sub) { li.classList.add("on"); const r = li.getBoundingClientRect(); showMenu(r.right - 2, r.top - 4, it.sub.length ? it.sub : [{label: "(없음)", off: true}], level + 1, ul.getBoundingClientRect().left); }
    };
    if (it.action) li.onclick = (ev) => { ev.stopPropagation(); closeMenu(); it.action(); };
    ul.append(li);
  }
  document.body.append(ul); menuOpen = true;
  const r = ul.getBoundingClientRect();   // 화면 밖으로 나가면 안쪽으로
  ul.style.left = Math.max(4, x + r.width <= innerWidth ? x : (level ? parentLeft - r.width + 2 : innerWidth - r.width - 4)) + "px";
  ul.style.top = Math.max(4, Math.min(y, innerHeight - r.height - 4)) + "px";
}
function chatItems(list, fn) {
  return (list || []).map(x => ({label: (x.watched ? "👁 " : "") + (x.marked ? "⭐ " : "") + x.title, seen: x.seen,
                                 tip: (x.project ? "📁 " + x.project + " · " : "") + (x.status ? x.status + " · " : "") + "본 때 " + x.seen,
                                 action: () => fn(x)}));
}
function chatTree(c, fn) {
  const m = c.menu || {};
  const out = [];
  if (c.chat_url) out.push({label: "▶ 지금 창의 대화" + (c.chat_title ? ": " + c.chat_title : ""), action: () => fn({url: c.chat_url, title: c.chat_title})});
  if ((m.bookmarks || []).length) out.push({label: "⭐ 북마크", sub: chatItems(m.bookmarks, fn)});
  for (const p of m.projects || []) out.push({label: "📁 " + p.name, sub: chatItems(p.chats, fn)});
  out.push({label: "💬 프로젝트 없음·모름", sub: chatItems(m.other, fn)});
  return out;
}
function cardMenu(c) {
  const items = [
    {label: "👁 자동감시 — 풀리면 이 대화 이어서", sub: [...chatTree(c, x => act("watch", c.key, c.hwnd, x.title, {url: x.url})),
      ...(c.watch ? [{sep: true}, {label: "✖ 자동감시 끄기", action: () => act("unwatch", c.key, 0)}] : [])]},
    {label: "⭐ 북마크 넣기·빼기", sub: chatTree(c, x => act("bookmark", c.key, c.hwnd, x.title, {url: x.url}))},
    {label: "📒 작업 기록 — 최근 본 대화", sub: chatItems((c.menu || {}).history, x => act("open_chat", c.key, c.hwnd, x.title, {url: x.url}))},
  ];
  if (c.open) items.push({sep: true}, {label: "↻ 대화 목록 다시 읽기", tip: "이 계정 창의 사이드바·프로젝트 목록을 다시 읽어 메뉴에 더합니다", action: () => act("refresh_chats", c.key, c.hwnd)});
  return items;
}
const KIND_ICON = {stopped: "⏸", ask: "❓", done: "✅", run: "▶", idle: "·", unread: "👁"};
let boardHint = "";
function board(s) {   // 작업판(ISSUE-069): 작업자마다 한 줄
  boardHint = s.status_hint || "";
  const tbl = document.getElementById("boardtbl"); tbl.replaceChildren();
  const head = el("tr"); for (const h of ["작업자", "", "하는 일", "끝낸 것", "다음", "막힘", "언제", ""]) head.append(el("th", "", h));
  tbl.append(head);
  const cards = (s.groups || []).flatMap(g => (g.cards || []).map(c => ({...c, group: g.name})))
    .filter(c => c.open || c.closed || (c.work && c.work.own));
  if (!cards.length) { const r = el("tr"); const d = el("td", "guess", "열린 작업자가 없습니다"); d.colSpan = 8; r.append(d); tbl.append(r); return; }
  for (const c of cards) {
    const w = c.work || {}; const r = el("tr");
    const who = el("td", "who", c.name + (c.worker ? " " + c.worker : "")); who.title = c.group + " — 누르면 창 앞으로";
    if (c.open && c.hwnd) who.onclick = () => act("focus", c.key, c.hwnd);
    r.append(who); const k = el("td", "", KIND_ICON[c.kind] || ""); k.title = c.kind_note || ""; r.append(k);
    r.append(el("td", w.own ? "" : "guess", w.doing || "—"));
    r.append(el("td", w.own ? "" : "guess", w.own ? (w.done || "") : (w.guess || "")));
    r.append(el("td", "", w.next || "")); r.append(el("td", "blk", w.blocked || ""));
    r.append(el("td", "at", w.at || "")); const b = el("td");
    if (c.can_reply && c.chat_url && s.ask_status) {
      const x = el("button", "", w.own ? "↻" : "상태 묻기"); x.title = "이 대화에 '[상태] 줄로 알려 달라'를 보냄(앞으로도 붙이게)";
      x.onclick = () => act("reply", c.key, c.hwnd, "", {text: s.ask_status, url: c.chat_url}); b.append(x);
    }
    r.append(b); tbl.append(r);
  }
}
let todoSig = "";
function candSelect(s, t) {   // 맡길 창 고르기(그룹의 빈 창 먼저)
  const cands = (s.todo_cands || {})[t.group] || [];
  if (!cands.length) return null;
  const sel = el("select");
  for (const c of cands) { const o = el("option", "", c.name + (c.why ? " · " + c.why : "")); o.value = c.hwnd; sel.append(o); }
  return sel;
}
function tasks(s) {   // 작업 기준 현황(ISSUE-071) — 바뀌었을 때만, 고르는 중이면 다시 안 그림
  const gsel = document.getElementById("todogroup"); const names = ["", ...(s.group_names || [])];
  if (gsel.dataset.sig !== names.join("|")) {
    const keep = gsel.value; gsel.replaceChildren();
    for (const n of names) { const o = el("option", "", n || "(그룹 없음)"); o.value = n; gsel.append(o); }
    gsel.value = names.includes(keep) ? keep : ""; gsel.dataset.sig = names.join("|");
  }
  const box = document.getElementById("board");
  const sig = JSON.stringify([s.todos, s.todo_cands, s.unlinked]);
  const typing = document.activeElement && ["SELECT", "INPUT"].includes(document.activeElement.tagName) && box.contains(document.activeElement);
  if (sig === todoSig || typing) return;
  todoSig = sig;
  const tbl = document.getElementById("tasktbl"); tbl.replaceChildren();
  const head = el("tr"); for (const h of ["", "작업", "지금", "지나온 계정", "마지막 소식", "다음", "막힘", "언제", ""]) head.append(el("th", "", h));
  tbl.append(head);
  const rows = s.todos || [];
  if (!rows.length) { const r = el("tr"); const d = el("td", "guess", "작업이 없습니다 — 아래에 적거나, 열린 대화를 [작업으로 등록]"); d.colSpan = 9; r.append(d); tbl.append(r); }
  for (const t of rows) {
    const r = el("tr", t.state);
    const icon = t.state === "todo" ? "☐" : t.state === "done" ? "✔" : t.waiting ? "⋯" : (KIND_ICON[t.kind] || "▶");
    const ic = el("td", "", icon); ic.title = t.state === "todo" ? "안 맡음" : t.state === "done" ? "끝" : t.waiting ? "새 대화로 맡기는 중" : (t.kind_note || "진행 중"); r.append(ic);
    const task = el("td", "task", t.text); if (t.group) task.append(el("small", "", t.group)); r.append(task);
    const who = el("td", "who", t.state === "todo" ? "" : t.who || "");
    if (t.open && t.hwnd) { who.title = "누르면 창 앞으로"; who.onclick = () => act("focus", t.key, t.hwnd); }
    r.append(who);
    r.append(el("td", "trail", (t.trail || []).length > 1 ? t.trail.join(" → ") : ""));
    const news = t.elsewhere ? "다른 대화를 하는 중" : t.news || (t.state === "doing" && t.kind_note ? t.kind_note : "");
    r.append(el("td", t.own && !t.elsewhere ? "" : "guess", news));
    r.append(el("td", "", t.next || "")); r.append(el("td", "blk", t.blocked || ""));
    r.append(el("td", "at", t.at || t.when || ""));
    const ops = el("td", "ops");
    if (t.state !== "done") {
      const handoff = t.state === "doing";
      if (t.state === "todo" || t.kind === "stopped" || !t.open) {
        const sel = candSelect(s, t);
        if (sel) {
          const go = el("button", "go", handoff ? "다른 창이 이어받기" : "새 대화로 맡기기");
          go.onclick = () => act("todo_assign", "", +sel.value, "", {id: t.id, mode: "new"});
          ops.append(sel, go);
          if (!handoff) { const here = el("button", "", "지금 대화에"); here.onclick = () => act("todo_assign", "", +sel.value, "", {id: t.id, mode: "here"}); ops.append(here); }
        } else if (t.state === "todo") ops.append(el("span", "guess", "맡길 빈 창 없음 "));
      }
      if (t.can_reply && t.chat_url && s.ask_status && !t.own) {
        const q = el("button", "", "상태 묻기"); q.onclick = () => act("reply", t.key, t.hwnd, "", {text: s.ask_status, url: t.chat_url}); ops.append(q);
      }
      const ok = el("button", handoff ? "go" : "", "✔ 끝"); ok.onclick = () => act("todo_set", "", 0, "", {id: t.id, state: "done"}); ops.append(ok);
      if (handoff) { const back = el("button", "", "↩ 안 맡음"); back.onclick = () => act("todo_set", "", 0, "", {id: t.id, state: "todo"}); ops.append(back); }
    } else { const back = el("button", "", "↩ 다시"); back.onclick = () => act("todo_set", "", 0, "", {id: t.id, state: "todo"}); ops.append(back); }
    const del = el("button", "", "✕"); del.title = "지우기";
    del.onclick = () => { if (confirm("이 작업을 지울까요?\n" + t.text)) act("todo_set", "", 0, "", {id: t.id, state: "del"}); };
    ops.append(del); r.append(ops); tbl.append(r);
  }
  const un = document.getElementById("unlinked"); un.replaceChildren();
  const list = s.unlinked || [];
  if (list.length) {   // 위 세 칸·카드와 같은 계정이 또 나오므로 접어 둠(ISSUE-078)
    const det = el("details"); det.open = unlinkedOpen; det.ontoggle = () => { unlinkedOpen = det.open; };
    det.append(el("summary", "", "작업에 안 묶인 열린 대화 · " + list.length + " — 펼쳐서 [작업으로 등록]")); un.append(det);
    for (const u of list) {
      const row = el("div", "u"); row.append(document.createTextNode((KIND_ICON[u.kind] || "·") + " "));
      row.append(el("b", "", u.name)); row.append(document.createTextNode(" · " + (u.title || "(제목 모름)") + " "));
      const x = el("button", "", "작업으로 등록"); x.onclick = () => act("todo_adopt", u.key, u.hwnd, u.title || "", {url: u.url}); row.append(x);
      det.append(row);
    }
  }
}
let unlinkedOpen = false;
let historySig = "";
const historyOpen = {};
function jumpHistoryRow(group, tid) {
  for (const det of document.querySelectorAll(".hist-grp")) {
    if (det.dataset.group === group && !det.open) { det.open = true; historyOpen[group] = true; }
  }
  const target = group + ":" + tid;
  const row = Array.from(document.querySelectorAll(".hist-tbl tr")).find(r => r.dataset.historyId === target);
  if (!row) return;
  row.scrollIntoView({behavior: "smooth", block: "center"});
  row.classList.remove("flash"); void row.offsetWidth; row.classList.add("flash");
  setTimeout(() => row.classList.remove("flash"), 1800);
}
function formatMerge(m) {
  if (!m) return "";
  const parts = [m.ref || ((m.kind || "PR") + " #" + m.number)];
  if ((m.authors || []).length) parts.push("작성 " + m.authors.join(", "));
  if (m.reviewer) parts.push("검토 " + m.reviewer);
  if (m.merger) parts.push("합침 " + m.merger);
  return parts.join(" · ");
}
function taskHistory(s) {   // 저장소 작업별 이력(ISSUE-119 1단계)
  const box = document.getElementById("taskhistory");
  const groups = s.task_history || [];
  const sig = JSON.stringify(groups);
  if (sig === historySig) return;
  historySig = sig;
  box.replaceChildren();
  if (!groups.length) return;
  for (const g of groups) {
    const det = el("details", "hist-grp");
    const gname = g.group || "";
    det.dataset.group = gname;
    det.open = (gname in historyOpen) ? historyOpen[gname] : true;
    det.ontoggle = () => { historyOpen[gname] = det.open; };
    const rows = g.rows || [];
    const openN = rows.filter(r => !r.done).length;
    const doneN = rows.length - openN;
    const sum = g.error ? ("📋 작업별 이력 · " + gname + " — " + g.error)
      : ("📋 작업별 이력 · " + gname + " (남은 " + openN + " · 최근 " + (g.days || 5) + "일 완료 " + doneN
         + (g.older_done ? " · +" + g.older_done : "") + ")");
    det.append(el("summary", "", sum));
    if (!g.error) {
      const tbl = el("table", "hist-tbl");
      const head = el("tr");
      for (const h of ["번호", "할 일", "상태", "지금", "지나온 작업자", "합침", "마지막 소식"]) head.append(el("th", "", h));
      tbl.append(head);
      if (!rows.length && !g.older_done) {
        const r = el("tr"); const d = el("td", "guess", "작업이 없습니다"); d.colSpan = 7; r.append(d); tbl.append(r);
      }
      for (const r of rows) {
        const tr = el("tr", (r.done ? "done" : "") + ((r.locked_by || []).length ? " locked" : ""));
        tr.dataset.historyId = gname + ":" + r.id;
        tr.append(el("td", "hid", r.id));
        const tdTitle = el("td", "htitle");
        for (const ref of r.locked_by || []) {
          const b = el("button", "lock-ref", "🔒" + ref);
          b.type = "button";
          b.title = ref + " 끝난 뒤 진행 (누르면 이동)";
          b.onclick = () => jumpHistoryRow(gname, ref);
          tdTitle.append(b, document.createTextNode(" "));
        }
        tdTitle.append(document.createTextNode(r.title || ""));
        tr.append(tdTitle);
        tr.append(el("td", "hstatus", r.status || ""));
        const tdWho = el("td", "who" + (r.open && r.hwnd ? " link" : ""), r.worker || "");
        if (r.open && r.hwnd) { tdWho.title = "누르면 창 앞으로"; tdWho.onclick = () => act("focus", r.key, r.hwnd); }
        if (r.chat_url) { tdWho.className = "who link"; tdWho.textContent = (r.worker || "") + " ↗대화"; tdWho.title = "누르면 그 일을 한 대화로"; tdWho.onclick = () => act("open_chat", r.chat_key, 0, undefined, {url: r.chat_url}); }
        tr.append(tdWho);
        tr.append(el("td", "trail", (r.trail || []).join(" → ")));
        tr.append(el("td", "hmerge", formatMerge(r.merge)));
        tr.append(el("td", "hnews", r.last_news || ""));
        tbl.append(tr);
      }
      if (g.older_done > 0) {
        const tr = el("tr", "older-done");
        const td = el("td", "guess", "끝난 일 " + g.older_done + "개 더(" + (g.days || 5) + "일 지남)");
        td.colSpan = 7; tr.append(td); tbl.append(tr);
      }
      det.append(tbl);
    }
    box.append(det);
  }
}
function todoAdd() {
  const t = document.getElementById("todotext"); const text = t.value.trim(); if (!text) return;
  act("todo_add", "", 0, "", {text, group: document.getElementById("todogroup").value}); t.value = ""; todoSig = "";
}
document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("todoaddbtn").onclick = todoAdd;
  document.getElementById("todotext").addEventListener("keydown", e => { if (e.key === "Enter" && !e.isComposing) todoAdd(); });
  document.getElementById("hintcopy").onclick = async () => {
    try { await navigator.clipboard.writeText(boardHint); document.getElementById("hintcopy").textContent = "복사됨 ✓"; }
    catch (e) { prompt("아래 글을 복사해 프로젝트 지침에 붙여 넣으세요", boardHint); }
    setTimeout(() => { document.getElementById("hintcopy").textContent = "상태 줄 지침 복사"; }, 2000);
  };
});
function watches(s) {
  const box = document.getElementById("watches"); const list = s.watches || [];
  box.hidden = !list.length; box.replaceChildren();
  if (!list.length) return;
  box.append(el("h2", "", "👁 자동감시 · " + list.length));
  for (const w of list) {
    const row = el("div", "row"); row.append(el("b", "", w.name));
    row.append(document.createTextNode(" · " + (w.title || "") + " — " + (w.note || "")));
    const x = el("button", "", "끄기"); x.onclick = () => act("unwatch", w.key, 0); row.append(x);
    box.append(row);
  }
}
const drafts = {};   // 창 번호 → 쓰던 답(3초마다 다시 그려도 남게)
function replyBox(c) {   // 카드에서 바로 답 보내기(ISSUE-030 ①): 쓸 때 보던 대화 주소를 같이 보내 다른 대화로 안 가게
  const box = el("div", "reply");
  const t = el("textarea"); t.placeholder = c.status === "내 답 필요" ? "질문에 답하기… (Ctrl+Enter 보내기)" : "이 대화에 보낼 말… (Ctrl+Enter 보내기)";
  t.value = drafts[c.hwnd] || ""; t.dataset.hwnd = c.hwnd;
  t.oninput = () => { drafts[c.hwnd] = t.value; };
  const send = () => {
    const v = t.value.trim(); if (!v) return;
    act("reply", c.key, c.hwnd, undefined, {text: v, url: c.chat_url});
    delete drafts[c.hwnd]; t.value = "";
  };
  t.onkeydown = (ev) => { if (ev.key === "Enter" && ev.ctrlKey) { ev.preventDefault(); send(); } };
  const x = el("button", "go", "보내기"); x.title = "그 창이 잠깐 앞으로 와서 입력칸에 넣고 보낸 뒤 이 화면으로 돌아옵니다(손 안 쓸 때 시작)";
  x.onclick = send;
  box.append(t, x); return box;
}
function commands(c) {   // 명령 대기함(ISSUE-030 ②): 마지막 답의 python 명령 — [실행]은 매니저 창에서 확인
  const box = el("div", "cmds"); box.append(el("div", "hint", "🧰 답에 있는 명령 — 그룹 저장소 안 스크립트만, 매니저 창에서 확인 뒤 실행"));
  const whys = [...new Set(c.commands.filter(m => !m.ok).map(m => m.why))];
  const oneWhy = whys.length === 1 && c.commands.every(m => !m.ok) ? whys[0] : "";   // 까닭이 모두 같으면 한 번만
  if (oneWhy) box.append(el("div", "hint", "매니저에서 바로 실행은 안 됨: " + oneWhy + " — [복사]해 터미널에서"));
  for (const m of c.commands) {   // 명령은 한 줄 상자에(길면 줄바꿈·스크롤), 아래에 [복사]·[실행…](ISSUE-078)
    const row = el("div", "cmd" + (m.ok ? "" : " no")); row.append(el("code", "", m.cmd));
    const ops = el("div", "ops");
    const cp = el("button", "", "복사"); cp.title = "이 명령을 복사 — 터미널에 붙여 넣어 실행";
    cp.onclick = async () => {
      try { await navigator.clipboard.writeText(m.cmd); cp.textContent = "복사됨 ✓"; }
      catch (e) { prompt("아래 명령을 복사하세요", m.cmd); }
      setTimeout(() => { cp.textContent = "복사"; }, 1500);
    };
    ops.append(cp);
    if (m.ok) { const x = el("button", "go", "실행…"); x.onclick = () => act("run_cmd", c.key, c.hwnd, undefined, {cmd: m.cmd}); ops.append(x); }
    row.append(ops);
    if (!m.ok && !oneWhy) row.append(el("div", "why", "매니저 실행 안 됨: " + m.why));
    box.append(row);
  }
  return box;
}
const FLAG = {none: ["❗", "아무도 안 맡음"], dup: ["⚠", "두 곳"], done: ["✅", "완료"], no_task: ["📝", "작업표에 없음"], "": ["", ""]};
function assignBtn(group, item) {   // 맡기기(ISSUE-048): 매니저 창에서 창·대화 이름·첫 메시지를 확인한 뒤 넣는다
  const x = el("button", "go", "맡기기");
  x.title = "빈 창에서 프로젝트 새 대화를 열고 첫 메시지를 넣습니다 — 매니저 창에서 창·이름·메시지를 확인";
  x.onclick = () => act("assign", "", 0, undefined, {group, item}); return x;
}
function checklist(rows, group) {   // 맡김표: 항목 → 💬 그 항목을 맡은 대화들 + 📋 저장소 작업표 일 (ISSUE-046)
  const box = el("div", "checklist"); box.append(el("div", "ck-head", "맡김표 — 💬 대화(제목·내 메시지·Claude 답에서 찾음) · 📋 저장소 작업표"));
  for (const r of rows) {
    const row = el("div", "ck-row ck-" + (r.flag || "ok"));
    const [icon, word] = FLAG[r.flag] || ["", ""];
    const k = el("span", "ck-key", (icon ? icon + " " : "") + r.key);
    if (r.aliases && r.aliases.length) k.title = "별칭: " + r.aliases.join(", ");
    row.append(k);
    const right = el("span", "ck-tasks");
    if (!r.tasks.length && !(r.chats || []).length) right.append(el("span", "dim", word));
    if (r.flag === "none") right.append(assignBtn(group, r.key));
    for (const c of r.chats || []) {
      const s = el("span", "ck-task", "💬 " + c.name + (c.title ? " '" + c.title + "'" : "") + " · " +
                   (c.at || "").slice(5) + (c.status ? " " + c.status : "") + (c.hwnd ? "" : " (닫힘)"));
      if (c.how === "맡기기" && !c.url) s.textContent = "⏳ " + s.textContent;
      s.title = "근거: " + (c.how || "?");
      if (c.hwnd) { s.classList.add("ck-link"); s.onclick = () => act("focus", c.pkey, c.hwnd); }
      right.append(s);
    }
    for (const t of r.tasks) {
      const s = el("span", "ck-task" + (t.done ? " ck-done" : ""), "📋 " + t.id + " " + t.status + (t.who ? " · " + t.who : "") +
                   (t.chat_title ? " 💬 " + t.chat_title : ""));
      if (t.hwnd) { s.classList.add("ck-link"); s.title = "그 창 앞으로"; s.onclick = () => act("focus", t.key, t.hwnd); }
      right.append(s);
    }
    row.append(right); box.append(row);
  }
  return box;
}
function toggle(hwnd) {
  if (expanded.has(hwnd)) expanded.delete(hwnd); else expanded.add(hwnd);
  if (lastState) render(lastState);
  if (expanded.has(hwnd)) {
    const p = document.querySelector('.convo[data-hwnd="' + hwnd + '"]');
    if (p) p.scrollTop = p.scrollHeight;   // 펼치면 가장 최근 메시지부터
    loadChat(hwnd);
  }
}
function fillConvo(p, text, scroll) {
  p.replaceChildren();
  if (!text) { p.append(el("div", "hint", "불러오는 중…")); return; }
  const msgs = (JSON.parse(text).messages) || [];
  if (!msgs.length) p.append(el("div", "hint", "아직 읽은 대화가 없습니다(매니저가 20초마다 읽어요)."));
  for (const m of msgs) {
    const me = m.who === "나";
    const b = el("div", "msg " + (me ? "me" : "ai"));
    b.append(el("div", "who", (me ? "나" : "Claude") + (m.when ? " · " + m.when : "")));
    b.append(el("div", "text", m.text || ""));
    p.append(b);
  }
  p.scrollTop = scroll == null ? p.scrollHeight : scroll;   // 처음 펼치면 맨 아래(가장 최근)
}
async function loadChat(hwnd) {
  try {
    const r = await fetch("/api/chat?t=" + encodeURIComponent(token) + "&hwnd=" + hwnd, {cache: "no-store"});
    const text = await r.text();
    if (chatCache[hwnd] === text) return;   // 바뀐 게 없으면 그대로(읽던 위치 유지)
    const p = document.querySelector('.convo[data-hwnd="' + hwnd + '"]');
    const atBottom = p && p.scrollHeight - p.scrollTop - p.clientHeight < 30;
    chatCache[hwnd] = text;
    if (p) fillConvo(p, text, atBottom || !p.childElementCount ? null : p.scrollTop);
  } catch (e) { /* 다음 갱신 때 다시 */ }
}
function render(s) {
  lastState = s;
  const scrolls = {};   // 다시 그려도 펼친 대화의 읽던 위치 유지
  document.querySelectorAll(".convo").forEach(p => { scrolls[p.dataset.hwnd] = p.scrollTop; });
  const a = document.activeElement;   // 답을 쓰는 중이면 다시 그린 뒤 같은 칸·커서로
  const typing = a && a.tagName === "TEXTAREA" && a.dataset.hwnd ? {hwnd: a.dataset.hwnd, s: a.selectionStart, e: a.selectionEnd} : null;
  renderInner(s);
  document.querySelectorAll(".convo").forEach(p => { if (p.dataset.hwnd in scrolls) p.scrollTop = scrolls[p.dataset.hwnd]; });
  if (typing) {
    const t = document.querySelector('.reply textarea[data-hwnd="' + typing.hwnd + '"]');
    if (t) { t.focus({preventScroll: true}); t.setSelectionRange(typing.s, typing.e); }
  }
}
const KINDS = [["stopped", "⏸ 멈춤 — 토큰 끝남·먹통"], ["ask", "❓ 내 답 필요"], ["done", "✅ 끝남"]];
function kinds(s) {   // 작업 상태 세 칸(ISSUE-050): 매니저가 카드마다 정한 kind 로 나눠 모음
  const all = (s.groups || []).flatMap(g => g.cards || []);
  const ks = document.getElementById("kinds"); ks.replaceChildren();
  for (const [k, label] of KINDS) {
    const list = all.filter(c => c.kind === k);
    const box = el("div", "kind " + k); const h = el("h3", "", label + " · " + list.length + " "); box.append(h);
    if (k === "stopped" && s.spent) {   // 소진으로 닫았다가 풀린 계정(ISSUE-052)
      const x = el("button", "go", "풀린 " + s.spent + "개 한꺼번에 이어서"); x.onclick = () => act("resume_all", "", 0); h.append(x);
    }
    if (k === "stopped") {   // 시각 예약(ISSUE-068): 그 시각부터 그날 풀리는 것을 저절로 열고 이어서
      const sc = s.spent_schedule || "";
      const y = el("button", "", sc ? "⏰ " + sc + "부터 자동 · 취소" : "⏰ 시각 예약");
      y.title = "그 시각부터 그날 안에 풀리는 소진 계정을, 키보드·마우스를 1분 안 쓸 때 저절로 열고 이어서";
      y.onclick = () => {
        if (sc) { act("spent_schedule", "", 0, "", {time: ""}); return; }
        const t = prompt("몇 시부터 저절로 열고 이어서 할까요? (예: 14:00)", "14:00");
        if (t === null) return;
        const m = t.trim().match(/^(\d{1,2}):?(\d{2})$/);
        if (!m || +m[1] > 23 || +m[2] > 59) { alert("14:00 처럼 적어 주세요"); return; }
        act("spent_schedule", "", 0, "", {time: m[1].padStart(2, "0") + ":" + m[2]});
      };
      h.append(y);
      const z = el("button", s.auto_close ? "go" : "", s.auto_close ? "🔒 자동 닫기 켬" : "자동 닫기 끔");   // ISSUE-079
      z.title = "켜면 토큰이 끝난 창을 1분 뒤 상태를 기록하고 저절로 닫습니다(일 그룹 창만, 보고 있는 창·치는 중엔 안 닫음). 누르면 바뀜";
      z.onclick = () => act("auto_close", "", 0, "", {on: !s.auto_close}); h.append(z);
    }
    if (!list.length) box.append(el("div", "dim", "없음"));
    for (const c of list) {
      const row = el("div", "row"); row.append(el("b", "", c.name));
      const title = c.chat_title || (c.closed && c.closed.title) || "";
      row.append(document.createTextNode((c.worker ? " " + c.worker : "") + (title ? " · " + title : "") + " — " + (c.ask_text ? "물음: " + c.ask_text : (c.kind_note || ""))));
      if (c.open && c.hwnd) { const x = el("button", "", "창 앞으로"); x.onclick = () => act("focus", c.key, c.hwnd); row.append(x); }
      if (c.can_resume) { const x = el("button", "go", "열고 이어서"); x.onclick = () => act("resume", c.key, 0); row.append(x); }
      box.append(row);
    }
    ks.append(box);
  }
  const running = all.filter(c => c.kind === "run");
  if (running.length) ks.append(el("div", "running", "✍ 진행 중 · " + running.length + ": " + running.map(c => c.name).join(", ")));
  const unread = all.filter(c => c.kind === "unread");   // 가려져 못 읽는 창(ISSUE-058) — 소진·끝남을 못 봄
  if (unread.length) {
    const row = el("div", "running", "👁 못 읽음 · " + unread.length + " (다른 창에 가려져 상태를 모름): ");
    for (const c of unread) { const x = el("button", "", c.name); x.title = "창 앞으로 — 보이면 매니저가 읽습니다"; x.onclick = () => act("focus", c.key, c.hwnd); row.append(x); }
    ks.append(row);
  }
}
function renderInner(s) {
  document.getElementById("updated").textContent = "갱신 " + (s.updated || "");
  document.getElementById("err").textContent = "";
  const rn = document.getElementById("render"); rn.textContent = s.render_note || ""; rn.hidden = !s.render_note;
  rn.title = "눌러서 다 보기/접기"; rn.onclick = () => rn.classList.toggle("full");
  const lg = document.getElementById("log"); lg.replaceChildren();
  for (const n of (s.log || []).slice(-4)) lg.append(el("div", "", n.at + " " + n.text));
  const ul = document.getElementById("todolist"); ul.replaceChildren();
  if (!s.todo || !s.todo.length) ul.append(el("li", "none", "지금은 없습니다."));
  const BUNDLE = {ask: ["❓ 답이 필요해요", "이름을 누르면 그 창 · 카드나 아래 ❓ 칸에서 바로 답 보내기"],
                  old: ["🕰 오래된 물음", "사흘 넘게 말이 없던 대화"],
                  returned: ["▶ 한도가 풀린 계정", "닫힌 것은 매니저 '열기 ▾ → 대기 없는 계정 일괄 열기'"]};
  const bundles = {};   // 같은 종류(❓·▶ 다시 쓸 수 있어요)는 한 줄에 이름만(ISSUE-078)
  for (const t of s.todo || []) {
    if (t.bundle && BUNDLE[t.bundle]) {
      let b = bundles[t.bundle];
      if (!b) {
        const li = el("li"); const chips = el("span", "chips"); const head = el("b");
        li.append(head, document.createTextNode(" "), chips, el("span", "tail", BUNDLE[t.bundle][1]));
        b = bundles[t.bundle] = {head, chips, n: 0}; ul.append(li);
      }
      b.n += 1; b.head.textContent = BUNDLE[t.bundle][0] + " " + b.n;
      const x = el("button", "chip", t.who || "?"); x.title = t.text;
      if (t.hwnd) x.onclick = () => act("focus", t.key, t.hwnd); else x.disabled = true;
      b.chips.append(x); continue;
    }
    const li = el("li", "", t.text + " ");
    if (t.hwnd) { const x = el("button", "", "창 앞으로"); x.onclick = () => act("focus", t.key, t.hwnd); li.append(x); }
    if (t.resume) { const x = el("button", "go", "열고 이어서"); x.onclick = () => act("resume", t.key, 0); li.append(x); }
    if (t.resume_all) {
      const x = el("button", "go", "한꺼번에 이어서 (" + t.resume_all + ")"); x.onclick = () => act("resume_all", "", 0); li.append(x);
      if (!(s.todo || []).some(r => r.stop_one_by_one)) { const o = el("button", "", "하나씩 이어서"); o.onclick = () => act("one_by_one", "", 0); li.append(o); }
    }
    if (t.stop_one_by_one) { const x = el("button", "", "멈춤"); x.onclick = () => act("stop_one_by_one", "", 0); li.append(x); }
    if (t.assign) li.append(assignBtn(t.assign.group, t.assign.item));
    ul.append(li);
  }
  board(s);
  tasks(s);
  taskHistory(s);
  watches(s);
  kinds(s);
  const g = document.getElementById("groups"); g.replaceChildren();
  for (const grp of s.groups || []) {
    if (!grp.cards.length) continue;
    const sec = el("div", "group"); sec.append(el("h2", "", grp.name + " · " + grp.cards.length));
    if (grp.board_error) sec.append(el("div", "line", "📋 저장소 작업표: " + grp.board_error));
    if (grp.checklist && grp.checklist.length) sec.append(checklist(grp.checklist, grp.name));
    else sec.append(el("div", "hint", "맡김표 없음 — 매니저에서 이 그룹 오른쪽 클릭 → '맡김표 항목…'에 맡길 일을 한 줄에 하나씩"));
    for (const c of grp.cards) sec.append(card(c));
    g.append(sec);
  }
}
async function load() {
  if (document.hidden) return;
  try {
    const r = await fetch("/api/state?t=" + encodeURIComponent(token), {cache: "no-store"});
    if (!r.ok) throw new Error(r.status);
    render(await r.json());
    for (const h of expanded) loadChat(h);
  } catch (e) { document.getElementById("err").textContent = "매니저와 연결이 끊겼습니다(매니저가 꺼졌나요?)"; }
}
load(); setInterval(load, 3000); document.addEventListener("visibilitychange", load);
</script></body></html>
"""


# ───── Claude Code 등 같은 PC 의 도구가 쓰는 작은 명령 ─────
#   python dashboard.py state            카드 목록(그룹·이름·작업자·대화 제목·상태·key·hwnd)
#   python dashboard.py state --json     현황판 데이터 그대로
#   python dashboard.py chat <hwnd>      그 창에서 읽어 둔 최근 대화
#   python dashboard.py rename <key> <hwnd> <제목>   대화 제목 바꾸기(현황판 ✎ 와 같음)
#   python dashboard.py enter <key> <hwnd>          프로젝트 최근 대화로 들어가기(카드 [최근 대화로] 와 같음)
#   python dashboard.py goto <key> <hwnd> <대화주소>  카드 대화 목록 [가기]와 같음(state 의 ▶·●·· 줄 주소)
#   python dashboard.py assign <그룹> <항목>        맡김표 [맡기기]와 같음 — 매니저 창에 확인 창이 뜬다(사람이 고르고 누름)
#   python dashboard.py reply <key> <hwnd> <대화주소> <글>  카드 답 보내기와 같음(state 의 chat_url — 다른 대화면 안 보냄)
#   rename·enter 는 매니저가 처리한 결과(현황판 state 의 log)를 20초까지 기다려 보여 준다.
def read_info(path: Path = INFO_PATH) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise SystemExit("현황판 주소 파일이 없습니다. 매니저에서 '현황판 열기'를 한 번 누르세요"
                         f"(매니저를 이 기능 이전 판으로 켰다면 다시 켜기): {path}")


def _call(info: dict, method: str, path: str, body: dict | None = None):
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", int(info["port"]), timeout=10)
    sep = "&" if "?" in path else "?"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    conn.request(method, f"{path}{sep}t={info['token']}", body=data,
                 headers={"Content-Type": "application/json"} if data else {})
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    if resp.status != 200:
        raise SystemExit(f"현황판이 거절했습니다({resp.status}) — 매니저를 다시 켰다면 '현황판 열기'를 다시 누르세요.")
    return json.loads(raw or b"{}")


def main(argv: list[str]) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    if not argv or argv[0] not in ("state", "chat", "rename", "enter", "assign", "goto", "reply", "problem_report", "work_done"):
        print(__doc__)
        print("명령: state [--json] | chat <hwnd> | rename <key> <hwnd> [대화주소] <제목> | enter <key> <hwnd> | "
              "goto <key> <hwnd> <대화주소> | assign <그룹> <항목> | reply <key> <hwnd> <대화주소> <글> | problem_report [메모] | work_done <그룹> <번호> [--only 1427,171] [--why 글] [--dry-run] [--undo] [--force]")
        return
    info = read_info()
    if argv[0] == "state":
        st = _call(info, "GET", "/api/state")
        if "--json" in argv:
            print(json.dumps(st, ensure_ascii=False, indent=1))
            return
        print(f"갱신 {st.get('updated', '')}")
        if st.get("render_note"):
            print(" ", st["render_note"])
        for t in st.get("todo", []):
            print("  할 일:", t.get("text", ""))
        for n in st.get("log", [])[-6:]:
            print("  처리:", n.get("at", ""), n.get("text", ""))
        cards = [c for g in st.get("groups", []) for c in g.get("cards", [])]
        for kind, label in (("stopped", "⏸ 멈춤(토큰·먹통)"), ("ask", "❓ 내 답 필요"), ("done", "✅ 끝남"), ("run", "✍ 진행 중"),
                            ("unread", "👁 못 읽음")):
            rows = [c for c in cards if c.get("kind") == kind]   # 작업 상태 칸(ISSUE-050)
            print(f"  {label} {len(rows)}: " + " / ".join(f"{c.get('name', '')} {c.get('kind_note', '')}".strip() for c in rows))
        for g in st.get("groups", []):
            print(f"[{g.get('name', '')}]")
            if g.get("board_error"):
                print("  작업표:", g["board_error"])
            for r in g.get("checklist") or []:   # 맡김표(ISSUE-046)
                mark = {"none": "❗", "dup": "⚠", "done": "✅", "no_task": "📝"}.get(r.get("flag"), " ")
                parts = [f"💬{c.get('name', '')} '{c.get('title', '')}' {str(c.get('at', ''))[5:]} {c.get('status', '')}"
                         + ("" if c.get("hwnd") else "(닫힘)") for c in r.get("chats") or []]
                parts += [f"📋{t['id']} {t['status']} {t.get('who', '')}" for t in r.get("tasks", [])]
                print(f"  맡김 {mark} {r.get('key')}: {' | '.join(parts) or '아무도 안 맡음'}")
            for c in g.get("cards", []):
                print(f"  {c.get('name', '')} | {c.get('worker') or '-'} | {c.get('chat_title') or '-'} | "
                      f"{c.get('status') or ('열림' if c.get('open') else '닫힘')} | key={c.get('key')} hwnd={c.get('hwnd')}"
                      + (f" chat={c['chat_url']}" if c.get("chat_url") else "")
                      + (f"\n      🚧 막힘 {c['blocked']}" if c.get("blocked") else "")
                      + "".join(f"\n      🧰 {m['cmd']}" + ("" if m.get("ok") else f" (안 됨: {m.get('why', '')})")
                                for m in c.get("commands") or [])
                      + "".join(f"\n      📋 {t}" for t in c.get("tasks") or [])
                      + "".join(f"\n      {'▶' if r.get('current') else '⏳' if r.get('running') else '●' if r.get('unread') else '·'} "
                                f"{r.get('title', '')}  {r.get('url', '')}" for r in c.get("recents") or []))
    elif argv[0] == "assign":
        print("보냄:", _call(info, "POST", "/api/action", {"action": "assign", "group": argv[1], "item": " ".join(argv[2:])}))
        print("매니저 창에 '맡기기' 확인 창이 떴습니다 — 창·이름·메시지를 골라 누르면 진행합니다.")
    elif argv[0] == "problem_report":
        print("보냄:", _call(info, "POST", "/api/action", {"action": "problem_report", "note": " ".join(argv[1:])}))
    elif argv[0] == "work_done":
        if len(argv) < 3:
            raise SystemExit("사용법: work_done <그룹> <번호> [--only 1427,171] [--why 글] [--dry-run] [--undo] [--force]")
        group, number = argv[1:3]
        opts = {"action": "work_done", "group": group, "number": number}
        i = 3
        while i < len(argv):
            if argv[i] == "--only" and i + 1 < len(argv):
                opts["only"] = argv[i + 1]; i += 2
            elif argv[i] == "--why" and i + 1 < len(argv):
                opts["why"] = argv[i + 1]; i += 2
            elif argv[i] == "--dry-run":
                opts["dry_run"] = True; i += 1
            elif argv[i] in ("--undo", "--force"):
                opts[argv[i][2:]] = True; i += 1
            else:
                raise SystemExit(f"알 수 없는 옵션: {argv[i]}")
        # 처리 결과는 매니저의 새 log 행으로 확인한다.
        seq0 = max([n.get("seq", 0) for n in _call(info, "GET", "/api/state").get("log", [])] or [0])
        print("보냄:", _call(info, "POST", "/api/action", opts))
        for _ in range(20):
            time.sleep(1)
            logs = [n for n in _call(info, "GET", "/api/state").get("log", [])
                    if n.get("seq", 0) > seq0 and str(n.get("text") or "").startswith(("닫음 ", "미리보기 ", "다시 엶 "))]
            if logs:
                print("결과:", logs[-1].get("text", "")); return
        print("20초 안에 결과가 없습니다 — 매니저 창·현황판을 확인하세요.")
    elif argv[0] == "chat":
        chat = _call(info, "GET", f"/api/chat?hwnd={int(argv[1])}")
        for m in chat.get("messages", []):
            print(f"--- {m.get('who', '')} {m.get('when', '')}")
            print(m.get("full") or m.get("text", ""))
    else:
        key, hwnd = argv[1], int(argv[2])
        body = {"action": argv[0], "key": key, "hwnd": hwnd}
        if argv[0] == "rename":   # rename <key> <hwnd> [대화주소] <제목> — 주소를 주면 그 대화로 가서 바꿈(ISSUE-049)
            rest = argv[3:]
            if rest and rest[0].startswith("https://claude.ai/chat/"):
                body["url"], rest = rest[0], rest[1:]
            body["title"] = " ".join(rest)
        if argv[0] == "goto":
            body["url"] = argv[3]
        if argv[0] == "reply":
            body["url"], body["text"] = argv[3], " ".join(argv[4:])
        seq0 = max([n.get("seq", 0) for n in _call(info, "GET", "/api/state").get("log", [])] or [0])
        print("보냄:", _call(info, "POST", "/api/action", body))
        for _ in range(20):   # 매니저가 처리한 결과 기다리기
            time.sleep(1)
            new = [n for n in _call(info, "GET", "/api/state").get("log", [])
                   if n.get("seq", 0) > seq0 and n.get("hwnd") == hwnd]
            if new and new[-1].get("done"):
                print("결과:", new[-1].get("text", ""))
                return
        print("20초 안에 결과가 없습니다 — 매니저 창·알림을 확인하세요(이 기능 이전 판 매니저면 결과 줄이 없음).")


if __name__ == "__main__":
    main(sys.argv[1:])
