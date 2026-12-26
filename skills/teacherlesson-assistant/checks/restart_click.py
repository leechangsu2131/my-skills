"""🔄 새 판이면 스스로 다시 켜기를 안 보이는 크롬으로 대신 해 본다. 스킬 폴더를 임시로 복사해 거기서만 고친다.

    python skills/_shared/teacher_check.py run restart_click
"""
# 찾는 말: 다시 켜기 새 판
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
from playwright.sync_api import sync_playwright
sys.stdout.reconfigure(encoding="utf-8")
SK = Path(__file__).resolve().parents[1]
with socket.socket() as _s:
    _s.bind(("127.0.0.1", 0))
    PORT = _s.getsockname()[1]
URL = f"http://127.0.0.1:{PORT}/"
tmp = Path(tempfile.mkdtemp(prefix="rscheck-")); (tmp / "empty.env").write_text("", encoding="utf-8")
skip = shutil.ignore_patterns("__pycache__", ".pytest_cache")
shutil.copytree(SK.parent / "_shared", tmp / "skills" / "_shared", ignore=skip)
COPY = tmp / "skills" / SK.name
shutil.copytree(SK, COPY, ignore=skip)
env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SUPABASE")}
env.update(MY_SKILLS_DATA_DIR=str(tmp / "data"), MY_SKILLS_ENV=str(tmp / "empty.env"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", LESSON_ASSISTANT_NO_PIP="1")
D = tmp / "data" / "teacherlesson-assistant"; D.mkdir(parents=True)
cfg = json.loads((SK / "config.example.json").read_text(encoding="utf-8-sig")); cfg["port"] = PORT
(D / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
log = open(tmp / "server.log", "w", encoding="utf-8")
srv = subprocess.Popen([sys.executable, "assistant_server.py", "--supervise"], cwd=COPY, env=env, stdout=log, stderr=log)
res = []
def ok(no, what, good, note=""): res.append(bool(good)); print(("✔" if good else "✘"), no, what, note); good or print("   실패 때 화면:", seen())
pg = None
def seen():   # 드물게 흔들릴 때 까닭을 알 수 있게(ISSUE-061)
    try: return repr({k: pg.evaluate(js) for k, js in {"알림": "document.getElementById('toast')?.innerText", "아래 표시": "document.getElementById('updateNote')?.innerText", "단추": "updateBtn.textContent+' | '+updateBtn.title", "날짜": "S&&S.date"}.items()}) + " " + repr(version())
    except Exception as e: return f"못 읽음 {type(e).__name__}"
def version():
    try:
        with urllib.request.urlopen(URL + "api/version", timeout=2) as r: return json.load(r)
    except OSError: return {}
def wait(test, sec=20):
    end = time.time() + sec
    while time.time() < end:
        try:
            if test(): return True
        except Exception: pass   # 새로고침 중
        time.sleep(.3)
    return False
def edit(line):
    with open(COPY / "ment.py", "a", encoding="utf-8") as f: f.write("\n" + line + "\n")
def alive():
    with socket.socket() as s:
        s.settimeout(1); return s.connect_ex(("127.0.0.1", PORT)) == 0
try:
    ok("0", "지켜보는 방식으로 켜짐", wait(version) and version().get("supervised"))
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True); pg = b.new_page(viewport={"width": 1200, "height": 900})
        pg.add_init_script("window.__suTiming={poll:1000,hidden:1000,idle:3000,give:30000}")
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(URL + "?date=2026-12-21")
        wait(lambda: pg.evaluate("!!S") and "보던 자리" in pg.get_attribute("#updateBtn", "title"))
        boot = version().get("boot")
        pg.evaluate("document.querySelector('[data-workspace-tab=lesson]').click()")
        pg.evaluate("const e=document.getElementById('memoIn');e.value='시험 글 그대로';e.dispatchEvent(new Event('input',{bubbles:true}))")
        pg.click("#updateBtn")
        ok("①", "단추를 누르면 새로 켜짐", wait(lambda: version().get("boot") not in (None, boot)))
        ok("①", "바꿨다는 글", wait(lambda: "새 판으로 바꿨어요" in pg.inner_text("#toast"), 15))
        ok("①", "날짜·글칸 그대로", pg.input_value("#datePick") == "2026-12-21" and pg.input_value("#memoIn") == "시험 글 그대로",
           f"{pg.input_value('#datePick')} / {pg.input_value('#memoIn')}")
        pg.goto(URL + "?date=2026-12-21"); wait(lambda: pg.evaluate("!!S"))
        boot = version().get("boot"); edit("# 시험: 새 판")
        ok("②", "'새 판'이 뜸", wait(lambda: "새 판" in pg.inner_text("#updateBtn"), 10))
        ok("②", "손을 안 쓰면 저절로 바뀜", wait(lambda: version().get("boot") not in (None, boot), 25))
        wait(lambda: pg.inner_text("#updateBtn") == "🔄", 15)
        boot = version().get("boot"); good = (COPY / "ment.py").read_text(encoding="utf-8"); edit("def (:")
        ok("③", "문법이 틀리면 까닭이 보임", wait(lambda: "문법 오류" in pg.get_attribute("#updateBtn", "title"), 15))
        pg.wait_for_timeout(5000); pg.click("#updateBtn"); pg.wait_for_timeout(2000)
        ok("③", "안 바뀜(눌러도)", version().get("boot") == boot, pg.inner_text("#toast")[:60])
        (COPY / "ment.py").write_text(good, encoding="utf-8")
        urllib.request.urlopen(urllib.request.Request(URL + "api/rec?date=2026-12-21&name=t&seq=0", data=b"abc", method="POST"), timeout=5).close()
        boot = version().get("boot"); edit("# 시험: 녹음 중 새 판")
        ok("④", "까닭이 '녹음 중'", wait(lambda: "녹음 중" in pg.get_attribute("#updateBtn", "title"), 15))
        pg.wait_for_timeout(8000); pg.click("#updateBtn"); pg.wait_for_timeout(2000)
        ok("④", "녹음 조각 직후에는 안 바뀜(눌러도)", version().get("boot") == boot)
        print("   화면 오류:", errs[:3] or "없음"); ok("화면", "오류 없음", not errs)
        b.close()
finally:
    srv.terminate(); srv.wait(10)
    ok("⑤", "끝난 뒤 포트가 비고 남은 프로세스 없음", wait(lambda: not alive(), 10))
    log.close()
    if not all(res): print((tmp / "server.log").read_text(encoding="utf-8", errors="replace")[-2000:])
    shutil.rmtree(tmp, ignore_errors=True)
    ok("⑤", "임시 폴더 지워짐(잡고 있는 프로세스 없음)", not tmp.exists())
print("통과", sum(res), "/", len(res))
sys.exit(0 if all(res) else 1)
