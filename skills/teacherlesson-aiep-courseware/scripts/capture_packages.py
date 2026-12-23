# -*- coding: utf-8 -*-
"""내 수업꾸러미 목록 화면을 보고서용으로 밝게 캡처한다(읽기만). 먼저 `python aiep_login.py`.

    python scripts/capture_packages.py [결과.png]   → '총 N개' 와 꾸러미 이름, PNG(기본 data_dir()/captures)

작업용 크롬의 '자동 어둡게'는 그리는 단계에서 걸려 prefers-color-scheme 흉내로는 안 풀린다 →
내 탭에만 `:root{color-scheme:only light}` 를 넣는다.
"""
from __future__ import annotations

import base64
import pathlib
import sys
import time

_HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(next(p / "_shared" for p in _HERE.parents if (p / "_shared" / "cdp_tab.py").is_file())))
from cdp_tab import Tab  # noqa: E402
from skill_env import data_dir  # noqa: E402

URL = "https://aiep-courseware.gbe.kr/course/list?my=true"
LIGHT = ("(()=>{const s=document.createElement('style');"
         "s.textContent=':root{color-scheme:only light !important}';document.head.append(s);})()")
NAMES = ("JSON.stringify({total:(document.body.innerText.match(/총\\s*\\d+개/)||[''])[0],"
         "names:[...document.querySelectorAll('a.card__cover')].map(a=>(a.innerText||a.getAttribute('aria-label')||'')"
         ".replace(', 학습화면 미리보기','').trim())})")


def _print_png(tab: Tab, out: pathlib.Path) -> None:
    import fitz
    tab.call("Emulation.setEmulatedMedia", {"media": "screen"}, timeout=10)
    pdf = tab.call("Page.printToPDF", {"printBackground": True, "paperWidth": 14.6, "paperHeight": 9.5,
                                       "marginTop": 0, "marginBottom": 0, "marginLeft": 0, "marginRight": 0,
                                       "pageRanges": "1"}, timeout=30)
    with fitz.open(stream=base64.b64decode(pdf["data"]), filetype="pdf") as d:
        d[0].get_pixmap(dpi=150).save(out)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = pathlib.Path(argv[0]) if argv else data_dir() / "captures" / f"packages_{time.strftime('%Y%m%d')}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    tab = Tab.new("about:blank")
    try:
        tab.call("Emulation.setDeviceMetricsOverride",
                 {"width": 1400, "height": 860, "deviceScaleFactor": 1.5, "mobile": False}, timeout=10)
        tab.call("Emulation.setAutoDarkModeOverride", {"enabled": False}, timeout=10)
        tab.call("Page.navigate", {"url": URL}, timeout=15)
        time.sleep(6)
        if "aiep-auth" in (tab.js("location.href", timeout=10) or ""):
            print("NEED_LOGIN — python aiep_login.py 먼저")
            return 1
        tab.js(LIGHT, timeout=10)
        time.sleep(1.5)
        print(tab.js(NAMES, timeout=10))
        try:
            shot = tab.call("Page.captureScreenshot", {"format": "png"}, timeout=12)
            out.write_bytes(base64.b64decode(shot["data"]))
        except TimeoutError:   # 창이 최소화·가려짐 → 화면이 안 그려진다. 인쇄(PDF)는 창 없이도 된다
            print("화면 찍기 멈춤 → PDF 로 뽑음")
            _print_png(tab, out)
        print("저장", out)
        return 0
    finally:
        tab.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
