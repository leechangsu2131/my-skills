"""🤖 신고·제안(점검표 F-1~F-5)을 안 보이는 크롬으로 대신 눌러 본다. 임시 폴더만 쓰고 끝나면 지운다(진짜 자료·Supabase 안 씀).

    python skills/_shared/teacher_check.py run feedback_click
"""
# 찾는 말: F-1~F-5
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
tmp = Path(tempfile.mkdtemp(prefix="fbcheck-")); (tmp / "empty.env").write_text("", encoding="utf-8")
env = {k: v for k, v in os.environ.items() if not k.upper().startswith("SUPABASE")}
env.update(MY_SKILLS_DATA_DIR=str(tmp / "data"), MY_SKILLS_ENV=str(tmp / "empty.env"), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", LESSON_ASSISTANT_NO_PIP="1")
D = tmp / "data" / "teacherlesson-assistant"; D.mkdir(parents=True)
cfg = json.loads((SK / "config.example.json").read_text(encoding="utf-8-sig")); cfg["port"] = PORT
(D / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
srv = subprocess.Popen([sys.executable, "assistant_server.py"], cwd=SK, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
res = []
def ok(no, what, good, note=""): res.append(good); print(("✔" if good else "✘"), no, what, note)
def cli(*a): return subprocess.run([sys.executable, "feedback.py", *a], cwd=SK, env=env, capture_output=True, text=True, encoding="utf-8").stdout
FB = D / "feedback"; dirs = lambda: sorted(p.name for p in FB.iterdir()) if FB.is_dir() else []
MARK = "시험메모-절대나가면안됨"
try:
    for _ in range(40):
        try: urllib.request.urlopen(URL, timeout=1); break
        except OSError: time.sleep(.25)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True); pg = b.new_page(viewport={"width": 900, "height": 900})
        pg.add_init_script("const f=window.fetch;window.__open=[];window.fetch=(u,o)=>{if(String(u).includes('/api/feedback'))window.__open.push(!!document.querySelector('#fbDialog')?.open);return f(u,o)}")
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(URL); pg.wait_for_timeout(2500)
        n = pg.evaluate("m=>{let n=0;document.querySelectorAll('textarea').forEach(t=>{t.value=m;t.dispatchEvent(new Event('input',{bubbles:true}));n++});return n}", MARK)
        op = lambda: pg.evaluate("!!document.querySelector('#fbDialog')?.open")
        pg.click("#feedbackBtn"); ok("F-1", "📣 단추로 창 열림", op()); pg.click("#fbCancel")
        keys = lambda: (pg.keyboard.down("ShiftLeft"), pg.keyboard.down("ShiftRight"), pg.keyboard.up("ShiftRight"), pg.keyboard.up("ShiftLeft"))
        keys(); pg.keyboard.press("KeyG"); ok("F-1", "양쪽 Shift → G 로 창 열림", op()); pg.click("#fbCancel")
        keys(); pg.evaluate("window.dispatchEvent(new KeyboardEvent('keydown',{key:'ㅎ',code:'KeyG',bubbles:true}))")
        ok("F-1", "한글 입력 상태(키 이름이 ㅎ)로도 열림", op())
        pg.click("#fbSend"); pg.wait_for_timeout(3000); d = dirs()
        files = sorted(x.name for x in (FB / d[0]).iterdir()) if d else []
        ok("F-2", "빈 신고 저장", len(d) == 1 and d[0].endswith("-report") and {"README.txt", "state.json", "errors.txt"} <= set(files) and not op(), str(files))
        ok("F-2", "안내 글", pg.evaluate("document.body.innerText.includes('신고를 저장했어요')"))
        ok("사진", "보낼 때 신고 창이 닫혀 있음", pg.evaluate("window.__open") == [False])
        from PIL import Image
        im = Image.open(FB / d[0] / "screen.png"); ok("사진", "PC 화면이 찍힘", im.width >= 1000 and len(im.convert("L").resize((64, 64)).getcolors(9999)) > 5, f"{im.size} {(FB / d[0] / 'screen.png').stat().st_size // 1024}KB"); im.close()
        pg.click("#feedbackBtn"); pg.check("input[name=fbKind][value=idea]"); pg.fill("#fbText", ""); pg.click("#fbSend"); pg.wait_for_timeout(400)
        ok("F-3", "빈 제안은 막힘", len(dirs()) == 1 and "한 줄이라도" in pg.inner_text("#fbMsg"))
        pg.fill("#fbText", "자동 시험 제안 한 줄"); pg.click("#fbSend"); pg.wait_for_timeout(3000)
        ok("F-3", "한 줄 적으면 저장", len(dirs()) == 2 and any(x.endswith("-idea") for x in dirs()))
        pg.goto(URL + "?date=2026-12-21"); pg.wait_for_timeout(2000)
        real = pg.evaluate("typeof cur!=='undefined' && cur ? JSON.stringify([cur.period,cur.subject,cur.title]) : ''")
        print("   화면이 고른 수업:", real or "없음 → 시험용 수업을 넣음")
        if not real: pg.evaluate("cur={period:3,subject:'사회',title:'시험 차시',memo:'"+MARK+"'}")
        pg.click("#feedbackBtn"); pg.click("#fbSend"); pg.wait_for_timeout(3000)
        r3 = [x for x in dirs() if x.endswith("-report")][-1]; t3 = (FB / r3 / "README.txt").read_text(encoding="utf-8")
        ok("F-4", "신고에 날짜·교시·과목이 적힘", "2026-12-21" in t3 and "3" in t3 and ("사회" in t3 if not real else True), t3.splitlines()[3])
        srv.terminate(); srv.wait(10)
        pg.click("#feedbackBtn"); pg.fill("#fbText", "서버 꺼진 때 쓴 글"); pg.click("#fbSend"); pg.wait_for_timeout(3500)
        ok("실패", "서버가 꺼졌으면 글 그대로 다시 열림", op() and pg.input_value("#fbText") == "서버 꺼진 때 쓴 글" and "연결하지 못했어요" in pg.inner_text("#fbMsg"))
        b.close()
    lst = cli("list"); idea = next((x for x in dirs() if x.endswith("-idea")), ""); rep = next((x for x in dirs() if x.endswith("-report")), "")
    ok("F-4", "list 에 둘 다 보임", idea in lst and rep in lst and bool(idea)); ok("F-4", "show 에 적은 글", "자동 시험 제안" in cli("show", idea))
    everything = "".join(f.read_text(encoding="utf-8", errors="replace") for f in FB.rglob("*") if f.suffix in (".txt", ".json"))
    ok("F-4", f"메모 글(칸 {n}개에 넣음)이 어디에도 없음", n > 0 and MARK not in everything)
    cli("done", idea); ok("F-5", "처리하면 목록에서 빠지고 폴더는 남음", idea not in cli("list") and idea in cli("list", "--all") and (FB / idea).is_dir())
    print("화면 오류:", errs[:3] or "없음")
finally:
    srv.terminate(); srv.wait(10)
    shutil.rmtree(tmp, ignore_errors=True)   # 찍힌 화면 사진까지 지움
print("통과", sum(res), "/", len(res))
sys.exit(0 if all(res) else 1)
