"""🪟 창은 하나만을 안 보이는 크롬으로 대신 해 본다. 임시 데이터 폴더·빈 포트에서만.

    python skills/_shared/teacher_check.py run single_click
"""
# 찾는 말: 창 하나 여러 개 중복
import json
import os
import socket
import subprocess
import sys
import tempfile
import shutil
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.stdout.reconfigure(encoding="utf-8")
SK = Path(__file__).resolve().parents[1]
with socket.socket() as _s:
    _s.bind(("127.0.0.1", 0))
    PORT = _s.getsockname()[1]
URL = f"http://127.0.0.1:{PORT}/"
tmp = Path(tempfile.mkdtemp(prefix="sgcheck-")); (tmp / "empty.env").write_text("", encoding="utf-8")
env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SUPABASE")}
env.update(MY_SKILLS_DATA_DIR=str(tmp / "data"), MY_SKILLS_ENV=str(tmp / "empty.env"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", LESSON_ASSISTANT_NO_PIP="1")
D = tmp / "data" / "teacherlesson-assistant"; D.mkdir(parents=True)
cfg = json.loads((SK / "config.example.json").read_text(encoding="utf-8-sig")); cfg["port"] = PORT
(D / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
log = open(tmp / "server.log", "w", encoding="utf-8")
srv = subprocess.Popen([sys.executable, "assistant_server.py"], cwd=SK, env=env, stdout=log, stderr=log)
res = []


def ok(no, what, good, note=""):
    res.append(bool(good)); print(("✔" if good else "✘"), no, what, note)


def wait(test, sec=20):
    end = time.time() + sec
    while time.time() < end:
        try:
            if test():
                return True
        except Exception:
            pass
        time.sleep(.3)
    return False


def up():
    with urllib.request.urlopen(URL + "api/version", timeout=2) as r:
        return r.status == 200


try:
    ok("0", "켜짐", wait(up))
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        ctx = b.new_context(viewport={"width": 1200, "height": 900})
        errs = []

        def open_page():
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(URL + "?date=2026-12-21")
            wait(lambda: pg.evaluate("!!S"))
            return pg

        def alive():
            return [x for x in ctx.pages if not x.is_closed() and not x.query_selector("#singleCover")]

        a = open_page()
        c = open_page()
        ok("①", "둘을 열면 새 창 하나만", wait(lambda: a.wait_for_timeout(300) if not a.is_closed() and not a.query_selector("#singleCover") else True, 10)
           and alive() == [c], f"닫힘={a.is_closed()}")
        c.evaluate("document.querySelector('[data-workspace-tab=lesson]').click()")
        c.evaluate("const e=document.getElementById('memoIn');e.value='쓰던 메모';e.dispatchEvent(new Event('input',{bubbles:true}))")
        d = open_page()
        d.wait_for_timeout(3000)
        ok("②", "메모를 쓰던 창은 안 닫힘", not c.is_closed() and c.input_value("#memoIn") == "쓰던 메모")
        ok("②", "새 창에 안내줄", wait(lambda: "먼저 열린 창에 저장 안 된 글" in d.inner_text("#singleNote"), 10))
        c.evaluate("const e=document.getElementById('memoIn');e.value='';e.dispatchEvent(new Event('input',{bubbles:true}))")
        ok("②", "다 쓰면 그때 닫힘", wait(lambda: d.wait_for_timeout(300) or c.is_closed() or bool(c.query_selector("#singleCover")), 15),
           f"닫힘={c.is_closed()}")
        ok("②", "안내줄이 사라짐", wait(lambda: not d.is_visible("#singleNote"), 10))
        e = open_page(); f = open_page()
        e.wait_for_timeout(4000)
        ok("③", "여러 개를 열어도 하나", alive() == [f], f"남음 {len(alive())}")
        g = open_page()
        for x in alive():
            x.evaluate("location.reload()")
        time.sleep(5)
        ok("④", "같이 새로고침해도 하나는 남음", len(alive()) == 1, f"남음 {len(alive())}")
        # 닫기가 안 먹는 일반 탭
        h = alive()[0]
        h.evaluate("window.close = () => {}")
        i = open_page()
        ok("⑤", "닫기가 안 먹으면 덮음", wait(lambda: i.wait_for_timeout(300) or bool(h.query_selector("#singleCover")), 15))
        h.click("#singleCover button")
        ok("⑤", "'이 창에서 계속 쓰기'면 그 창이 남음", wait(lambda: h.wait_for_timeout(500) or (not h.query_selector("#singleCover") and alive() == [h]), 20))
        # 밤새 켜 둔 창을 다시 꺼내면 오늘로, 서버가 새로 켜졌으면 곧바로 새로 읽음
        # (가짜 시계라 태어난 때가 옛날이 되니 다른 창과 안 만나게 따로)
        n = b.new_context(viewport={"width": 1200, "height": 900}).new_page(); n.on("pageerror", lambda e: errs.append(str(e)))
        n.clock.set_fixed_time("2026-12-21T21:00:00"); n.goto(URL); wait(lambda: n.evaluate("!!S")); n.wait_for_timeout(1500)
        n.clock.set_fixed_time("2026-12-22T08:00:00"); n.evaluate("window.dispatchEvent(new Event('focus'))")
        ok("⑦", "어제 켠 창을 꺼내면 오늘로", wait(lambda: n.wait_for_timeout(300) or n.evaluate("S.date") == "2026-12-22", 10), n.evaluate("S.date"))
        n.evaluate("window.__same = 1")
        n.route("**/api/version", lambda r: r.fulfill(json={**r.fetch().json(), "boot": "other"}))
        n.evaluate("window.dispatchEvent(new Event('focus'))")
        ok("⑦", "서버가 새로 켜졌으면 바로 새로 읽음", wait(lambda: n.wait_for_timeout(300) or n.evaluate("!window.__same && !!S"), 10))
        print("   화면 오류:", errs[:3] or "없음"); ok("화면", "오류 없음", not errs)
        b.close()
        # 진짜처럼 --app 으로 연 창은 덮지 않고 정말 닫힌다
        app = p.chromium.launch_persistent_context(str(tmp / "profile"), channel="chrome", headless=True,
                                                   args=[f"--app={URL}?date=2026-12-21"], ignore_default_args=["about:blank"])
        first = app.pages[0] if app.pages else app.wait_for_event("page")
        ready = wait(lambda: first.evaluate("!!S"))
        length = first.evaluate("history.length") if ready else "?"
        second = app.new_page(); second.goto(URL + "?date=2026-12-21")
        ok("⑥", "앱 창은 정말 닫힘", wait(lambda: second.wait_for_timeout(300) or first.is_closed(), 15), f"history {length}")
        app.close()
finally:
    srv.terminate(); srv.wait(10)
    log.close()
    if not all(res):
        print((tmp / "server.log").read_text(encoding="utf-8", errors="replace")[-2000:])
    shutil.rmtree(tmp, ignore_errors=True)
print("통과", sum(res), "/", len(res))
sys.exit(0 if all(res) else 1)
