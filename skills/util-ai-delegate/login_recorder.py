"""사람이 로그인하는 과정을 관찰해 '따라 하기 순서(레시피)'로 남긴다 — 매달 하는 다시 로그인을 자동화하려고(교사 12-13).

C:\\Python313\\python.exe login_recorder.py --email lee2131@gyo6.net [--seconds 900]

- 0.25초마다 키보드 초점이 있는 화면 요소를 본다: 어느 페이지(주소, 물음표 앞)에서 어느 칸·단추로 갔는지.
- **입력값은 저장하지 않는다.** 칸을 떠날 때 값을 종류로만 적는다: 이메일과 같으면 {EMAIL}, 숫자 4~8자리면 {CODE},
  그 밖은 {TEXT}. 비밀번호 칸은 값을 읽지 않고 {PASSWORD} 로만 적는다(실제 비밀번호는 OneDrive .env 에만).
- 기록: 데이터 폴더 recordings/<날짜>-<이메일 앞부분>.jsonl (한 줄 = 한 사건). 끝나면 같은 이름 .recipe.json 에
  실수를 걷어 낸 순서(페이지마다 마지막으로 넣은 칸들 + 다음 페이지로 넘어가게 한 마지막 동작)를 쓴다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import uiautomation as auto

WATCH = ("openai.com", "chatgpt.com", "accounts.google.com", "localhost:1455", "127.0.0.1:1455",
         "mail.naver.com", "nid.naver.com", "mail.nate.com", "nate.com", "outlook.live.com", "login.live.com",
         "mail.google.com", "gyo6.net")
WATCH_ALL = False


def _data_dir():
    shared = next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())
    sys.path.insert(0, str(shared))
    from skill_env import data_dir
    return data_dir("util-ai-delegate", "recordings")


def _page(c):
    """초점 요소가 들어 있는 문서의 (주소 물음표 앞, 문서 이름)."""
    cur, depth = c, 0
    while cur and depth < 40:
        if cur.ControlTypeName == "DocumentControl":
            try:
                vp = cur.GetPattern(auto.PatternId.ValuePattern)
                url = (vp.Value if vp else "") or ""
            except Exception:
                url = ""
            return url.split("?")[0].split("#")[0], (cur.Name or "")[:80]
        try:
            cur = cur.GetParentControl()
        except Exception:
            return "", ""
        depth += 1
    return "", ""


def _is_password(c):
    for attr in ("IsPassword",):
        try:
            if getattr(c, attr):
                return True
        except Exception:
            pass
    return "password" in (c.AutomationId or "").lower() or "비밀번호" in (c.Name or "")


def _kind(value, email):
    v = (value or "").strip()
    if not v:
        return None
    if v.lower() == email.lower():
        return "{EMAIL}"
    if re.fullmatch(r"\d{4,8}", v):
        return "{CODE}"
    return "{TEXT}"


def _desc(c):
    return {"type": c.ControlTypeName.replace("Control", ""), "name": (c.Name or "").strip()[:80],
            "id": (c.AutomationId or "")[:60]}


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None


def record(email, seconds, out):
    events = []
    last_key, last_edit, last_url = None, None, None
    end = time.time() + seconds
    with out.open("a", encoding="utf-8") as f:
        def put(ev):
            ev["t"] = datetime.now().strftime("%H:%M:%S")
            events.append(ev)
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{ev['t']}] {ev['act']:6} {ev.get('url', '')[-45:]:45} {ev.get('what', {}).get('name', '')[:30]} {ev.get('value', '')}",
                  flush=True)
        print(f"녹화 시작 — {email}, {seconds // 60}분. 값은 저장하지 않고 종류만 적습니다. Ctrl+C 로 끝.", flush=True)
        while time.time() < end:
            try:
                try:
                    c = auto.GetFocusedControl()
                    url, title = _page(c) if c else ("", "")
                    key = (url, c.ControlTypeName, c.Name, c.AutomationId) if c else None
                except Exception:
                    continue
                if not url or not (WATCH_ALL or any(w in url for w in WATCH)):
                    continue
                if url != last_url:
                    put({"act": "page", "url": url, "title": title})
                    last_url = url
                if key != last_key:
                    if last_edit is not None:   # 칸을 떠남 → 칸에 있는 동안 읽어 둔 값 종류만(떠난 뒤엔 칸이 사라질 수 있음)
                        if last_edit["kind"]:
                            put({"act": "fill", "url": last_edit["url"], "what": last_edit["what"], "value": last_edit["kind"]})
                        last_edit = None
                    if c.ControlTypeName == "EditControl":
                        try:
                            last_edit = {"url": url, "what": _desc(c), "pw": _is_password(c), "kind": None}
                        except Exception:
                            last_edit = None
                    elif c.ControlTypeName in ("ButtonControl", "HyperlinkControl", "CheckBoxControl", "RadioButtonControl",
                                               "ListItemControl", "MenuItemControl"):
                        what = _safe(_desc, c)
                        if what:
                            put({"act": "click", "url": url, "what": what})
                    last_key = key
                if last_edit is not None:   # 칸에 있는 동안 값 종류를 계속 갱신(값 자체는 안 남김)
                    if last_edit["pw"]:
                        last_edit["kind"] = "{PASSWORD}"
                    else:
                        try:
                            vp = c.GetPattern(auto.PatternId.ValuePattern)
                            last_edit["kind"] = _kind(vp.Value if vp else "", email) or last_edit["kind"]
                        except Exception:
                            pass
            except Exception as exc:   # 화면이 바뀌는 중 요소가 사라짐 — 다음 번에 다시
                print(f"(다시 봄: {type(exc).__name__})", flush=True)
            finally:
                time.sleep(0.25)
    return events


def recipe(events):
    """실수 걷어 내기: 페이지마다 (그 페이지 칸에 마지막으로 넣은 값 종류) + (다음 페이지로 넘어가기 직전 마지막 누름).
    칸 값은 칸이 있던 페이지(fill 의 url)로 묶는다 — 칸을 떠나는 순간 이미 다음 페이지라 덩어리로 묶으면 엇갈림(12-13)."""
    steps = []
    pages = [e for e in events if e["act"] == "page"]
    for n, page in enumerate(pages):
        start = events.index(page)
        stop = events.index(pages[n + 1]) if n + 1 < len(pages) else len(events)
        fills = {}
        for e in events:
            if e["act"] == "fill" and e["url"] == page["url"] and start <= events.index(e) <= stop + 1:
                fills[(e["what"]["type"], e["what"]["name"], e["what"]["id"])] = e
        clicks = [e for e in events[start + 1:stop] if e["act"] == "click" and e["url"] == page["url"]]
        if not fills and not clicks:
            continue
        steps.append({"url": page["url"], "title": page.get("title", ""),
                      "fill": [{"what": e["what"], "value": e["value"]} for e in fills.values()],
                      "then": clicks[-1]["what"] if clicks else {"type": "Key", "name": "Enter"}})
    return steps


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--seconds", type=int, default=900)
    ap.add_argument("--all", action="store_true", help="모든 주소 기록(처음 보는 웹메일 주소를 모를 때, 12-13 교육넷)")
    a = ap.parse_args(argv)
    global WATCH_ALL
    WATCH_ALL = a.all
    folder = _data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    base = folder / f"{datetime.now():%Y%m%d-%H%M}-{a.email.split('@')[0]}"
    out = base.with_suffix(".jsonl")
    try:
        events = record(a.email, a.seconds, out)
    except KeyboardInterrupt:
        events = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
    steps = recipe(events)
    base.with_suffix(".recipe.json").write_text(json.dumps({"email_kind": a.email.split("@")[1], "steps": steps},
                                                           ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"기록 {len(events)}건 → 따라 하기 {len(steps)}단계: {base.with_suffix('.recipe.json')}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
