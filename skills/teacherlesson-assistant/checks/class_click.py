"""🏫 수업 중에 쓰는 화면(메모·진도·저장 실패·복사 막힘·타이머)을 안 보이는 크롬으로 눌러 본다.
임시 폴더만 쓰고, 진도·저장·녹음·사이트 열기는 가짜 답으로 대신한다(진짜 진도표·켜져 있는 수업 비서 안 씀).

    python skills/_shared/teacher_check.py run class_click
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright
sys.stdout.reconfigure(encoding="utf-8")
SK = Path(__file__).resolve().parents[1]
with socket.socket() as _s:
    _s.bind(("127.0.0.1", 0))
    PORT = _s.getsockname()[1]
URL = f"http://127.0.0.1:{PORT}/"
tmp = Path(tempfile.mkdtemp(prefix="clcheck-")); (tmp / "empty.env").write_text("", encoding="utf-8")
env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SUPABASE")}
env.update(MY_SKILLS_DATA_DIR=str(tmp / "data"), MY_SKILLS_ENV=str(tmp / "empty.env"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", LESSON_ASSISTANT_NO_PIP="1")
D = tmp / "data" / "teacherlesson-assistant"; D.mkdir(parents=True)
cfg = json.loads((SK / "config.example.json").read_text(encoding="utf-8-sig")); cfg["port"] = PORT
(D / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")


def lesson(period, subject, n):
    return {"period": period, "subject": subject, "title": f"시험 차시 {n}", "lesson": str(n), "unit": "시험 단원", "publisher": "시험출판",
            "record_key": f"test-key-{n}", "slot_id": f"test-slot-{n}", "status": "planned", "cautions": [], "recent_memos": [], "saved": None}


fail = {"state": False, "session": False, "rec": False}
progress, sessions, opened = [], [], []


def answer(route):
    u = urlsplit(route.request.url); path = u.path
    send = lambda body, status=200: route.fulfill(status=status, content_type="application/json", body=json.dumps(body, ensure_ascii=False))
    if path == "/api/state":
        if fail["state"]:
            return send({"status": "error", "message": "시험용 실패"}, 500)
        return send({"date": parse_qs(u.query)["date"][0], "source": "진도표", "periods": [{"no": 3, "start": "10:40", "end": "11:20"}, {"no": 4, "start": "11:30", "end": "12:10"}],
                     "lessons": [lesson(3, "사회", 1), lesson(4, "수학", 2)], "links": [], "ai_sites": [], "phones": [], "overdue": [], "hiclass_url": "https://example.invalid/"})
    if path.startswith("/api/progress/"):
        progress.append((path.rsplit("/", 1)[1], route.request.post_data_json))
        return send({"status": "success", "message": "수업 완료를 기록했어요."})
    if path == "/api/session":
        sessions.append(not fail["session"])
        return send({"status": "error"}, 500) if fail["session"] else send({"status": "success"})
    if path == "/api/recordings":
        return send({"status": "error"}, 500) if fail["rec"] else send({"items": []})
    if path == "/api/open-site":
        opened.append(route.request.post_data_json)
        return send({"status": "success"})
    return route.fallback()


res = []
def ok(no, what, good, note=""):
    res.append(bool(good)); print(("✔" if good else "✘"), no, what, "" if good else note)


srv = subprocess.Popen([sys.executable, "assistant_server.py"], cwd=SK, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(40):
        try: urllib.request.urlopen(URL, timeout=1); break
        except OSError: time.sleep(.25)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True); ctx = b.new_context(viewport={"width": 1200, "height": 900})
        pg = ctx.new_page(); pg.set_default_timeout(5000)
        errs, dialogs, seen = [], [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
        pg.route("**/api/**", answer)

        def go():
            pg.goto(URL + "?date=2026-12-21"); pg.wait_for_timeout(1200)
            pg.locator("nav [data-workspace-tab=lesson]").first.click()   # 첫 화면(오늘)에서 '수업' 화면으로

        def look():   # 접힌 칸을 모두 펼치고 보이는 글을 모은다
            pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
            seen.append(pg.inner_text("body"))

        tab = lambda i: pg.click(f"#tabs button[data-i='{i}']")
        go(); look()
        ok("준비", "3교시·4교시 수업이 뜸", "사회" in pg.inner_text("#lTitle") and pg.locator("#tabs button").count() == 2)

        pg.fill("#memoIn", "쓰던 메모"); tab(1); blank = pg.input_value("#memoIn"); tab(0)
        ok("①", "교시를 바꾸면 칸이 비고 돌아오면 그대로", blank == "" and pg.input_value("#memoIn") == "쓰던 메모", repr((blank, pg.input_value("#memoIn"))))
        pg.fill("#memoIn", "")
        def ftab(i):   # 🎯 화면에는 교시 단추가 없어 준비 화면에서 바꾸고 돌아온다
            pg.click("#focusToggle"); tab(i); pg.click("#focusToggle")
        pg.click("#focusToggle"); pg.fill("#focusMemoIn", "수업 화면 메모"); ftab(1); blank = pg.input_value("#focusMemoIn"); ftab(0)
        ok("①", "🎯 화면 메모 칸도 같음", blank == "" and pg.input_value("#focusMemoIn") == "수업 화면 메모", repr((blank, pg.input_value("#focusMemoIn"))))
        look(); pg.fill("#focusMemoIn", ""); pg.click("#focusToggle")

        look()
        pg.click("button[data-p=done]"); pg.wait_for_timeout(150); pg.click("button[data-p=done]")   # 답이 빨리 온 뒤 화면이 다시 뜨기 전의 두 번째 누름
        pg.wait_for_timeout(1300)
        done = [x for x in progress if x[0] == "done"]
        ok("②", "확인창 없이 바로, 되돌리기가 보임", not dialogs and done and pg.is_visible("#undoBtn"), str(dialogs))
        ok("②", "두 번 빠르게 눌러도 done 은 한 번", len(done) == 1, f"{len(done)}번")
        pg.click("#undoBtn"); pg.wait_for_timeout(1300)
        undone = [x[1] for x in progress if x[0] == "undone"]
        ok("②", "되돌리기 → undone 이 그 칸으로 한 번", len(undone) == 1 and undone[0].get("slot_id") == "test-slot-1", str(undone))
        pg.click("button[data-p=done]"); pg.wait_for_timeout(1300)
        ok("②", "다시 불러온 뒤에는 진도 단추가 다시 눌림", len([x for x in progress if x[0] == "done"]) == 2)

        n = len(progress); look(); pg.click("button[data-p=extend]"); pg.wait_for_timeout(400)
        ok("③", "'한 차시 더 필요'는 확인창, 취소하면 안 보냄", len(dialogs) == 1 and len(progress) == n, str(dialogs))

        fail["session"] = True
        look(); pg.fill("#memoIn", "저장 시험"); pg.press("#memoIn", "Enter"); pg.wait_for_timeout(1500)
        ok("④", "저장 실패를 알림", pg.is_visible("#saveMsg") and "저장하지 못했어요" in pg.inner_text("#saveMsg"))
        look(); fail["session"] = False
        pg.wait_for_function("document.querySelector('#saveMsg').textContent==='저장했어요'", timeout=8000)
        ok("④", "5초쯤 뒤 스스로 저장되고 '저장했어요'", sessions[-1] and pg.is_visible("#saveMsg"))

        fail["state"] = True; go(); look()
        ok("⑤", "수업을 못 불러옴 + 다시 불러오기", pg.is_visible("#loadRetry") and "수업을 못 불러왔어요" in pg.inner_text("#loadError"))
        fail["state"] = False; pg.click("#loadRetry"); pg.wait_for_timeout(700)
        ok("⑤", "누르면 수업이 뜸", "사회" in pg.inner_text("#lTitle") and not pg.is_visible("#loadError"))

        fail["rec"] = True; go(); look()
        t = pg.inner_text("#loadRecordings")
        ok("⑥", "녹음 목록 실패는 0건과 다름", "못 불러왔어요 — 눌러서 다시" in t and "0건" not in t, t)
        fail["rec"] = False; pg.click("#loadRecordings"); pg.wait_for_timeout(500)
        ok("⑥", "눌러서 다시 불러옴", "0건" in pg.inner_text("#loadRecordings"), pg.inner_text("#loadRecordings"))

        pg.evaluate("()=>{navigator.clipboard.writeText=()=>Promise.reject(new Error('blocked'))}")
        look(); pg.fill("#notice", "알림장 시험 글"); pg.wait_for_timeout(1200); opened.clear()
        pg.click("#noticeBtn"); pg.wait_for_timeout(700)
        picked = pg.evaluate("(()=>{const t=document.querySelector('#notice');return document.activeElement===t&&t.selectionStart===0&&t.selectionEnd===t.value.length})()")
        ok("⑦", "복사가 막혔다고 알리고 글이 골라짐", "복사가 막혔어요" in pg.inner_text("#toast") and picked)
        ok("⑦", "하이클래스는 아직 안 열림", not opened, str(opened))
        look(); pg.keyboard.press("Control+C"); pg.wait_for_timeout(700)
        ok("⑦", "Ctrl+C 를 누르면 그때 열림", len(opened) == 1, str(opened))

        look(); pg.fill("#timerInput", "다섯분"); pg.click("#timerStart"); pg.wait_for_timeout(300)
        ok("⑧", "타이머 틀린 값 → 창 없이 칸 아래 글", len(dialogs) == 1 and pg.is_visible("#timerNote") and "분:초로 적어 주세요" in pg.inner_text("#timerNote"),
           str((dialogs, pg.is_visible("#timerNote"), pg.inner_text("#timerNote"))))
        look()

        bad = [w for w in ("Supabase", ".env", "transcribe.py") if any(w in s for s in seen)]
        ok("⑨", "화면 오류 없음", not errs, str(errs[:3]))
        ok("⑨", "보이는 글에 개발 속말 없음", not bad, str(sorted({l for s in seen for l in s.splitlines() if any(w in l for w in bad)})))
        b.close()
finally:
    srv.terminate(); srv.wait(10)
    shutil.rmtree(tmp, ignore_errors=True)
print("통과", sum(res), "/", len(res))
sys.exit(0 if res and all(res) else 1)
