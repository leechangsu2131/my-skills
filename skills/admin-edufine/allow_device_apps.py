"""9222 Chrome: allow ONE site permission -- klef.gbe.kr '기기에 있는 앱'(loopback-network).

왜: 에듀파인은 127.0.0.1:16106 의 보안 프로그램(AnySign 등)에 설치 여부를 묻는다.
크롬 158 의 '기기에 있는 앱' 권한이 차단이면 이 요청이 막혀 install.html(설치 안내)로 튕긴다(ISSUE-015).

범위(교사 허락, 2026-12-11): 사이트 하나 + 권한 하나만. 인자를 받지 않는다 — 다른 사이트·권한으로 넓히지 말 것.
방법: 내 백그라운드 탭에 chrome://settings 사이트 설정을 열어 그 항목만 '허용'으로 바꾸고 탭을 닫는다.
(CDP Browser.setPermission 은 연결이 끊기면 풀려서 쓰지 않는다. 설정 화면에서 바꾸면 프로필에 남는다.)
"""
import json
import sys
import time
import urllib.request

import websocket

SITE = "https://klef.gbe.kr"
CATEGORY = "loopback-network"  # 설정 화면 이름: 기기에 있는 앱

FIND = r"""(() => {
  function all(root, sel, out = []) {
    root.querySelectorAll(sel).forEach(e => out.push(e));
    root.querySelectorAll('*').forEach(e => { if (e.shadowRoot) all(e.shadowRoot, sel, out); });
    return out;
  }
  const p = all(document, 'site-details-permission').find(x => x.category === '%s');
  const s = p && p.shadowRoot && p.shadowRoot.querySelector('select');
  if (!s) return 'NOT_FOUND';
  if (%s) { s.value = 'allow'; s.dispatchEvent(new Event('change', {bubbles: true})); }
  return s.value;
})()"""


def main() -> int:
    ver = json.load(urllib.request.urlopen("http://127.0.0.1:9222/json/version"))
    ws = websocket.create_connection(ver["webSocketDebuggerUrl"], timeout=20, suppress_origin=True)
    n = [0]

    def call(method, params=None, sid=None):
        n[0] += 1
        msg = {"id": n[0], "method": method, "params": params or {}}
        if sid:
            msg["sessionId"] = sid
        ws.send(json.dumps(msg))
        while True:
            r = json.loads(ws.recv())
            if r.get("id") == n[0]:
                return r

    def ev(js, sid):
        return call("Runtime.evaluate", {"expression": js, "returnByValue": True}, sid)["result"]["result"].get("value")

    url = "chrome://settings/content/siteDetails?site=" + SITE
    tid = call("Target.createTarget", {"url": url, "background": True})["result"]["targetId"]
    try:
        sid = call("Target.attachToTarget", {"targetId": tid, "flatten": True})["result"]["sessionId"]
        before = None
        for _ in range(20):
            before = ev(FIND % (CATEGORY, "false"), sid)
            if before not in (None, "NOT_FOUND"):
                break
            time.sleep(0.5)
        if before in (None, "NOT_FOUND"):
            print(f"[실패] 설정 화면에서 {CATEGORY} 항목을 못 찾음")
            return 1
        if before != "allow":
            ev(FIND % (CATEGORY, "true"), sid)
            time.sleep(1)
        after = ev(FIND % (CATEGORY, "false"), sid)
        print(f"{SITE} {CATEGORY}: {before} -> {after}")
        return 0 if after == "allow" else 1
    finally:
        call("Target.closeTarget", {"targetId": tid})


if __name__ == "__main__":
    sys.exit(main())
