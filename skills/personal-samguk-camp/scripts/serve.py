"""삼국지 군영을 이 PC 안에서만 열어 준다(127.0.0.1). 창을 닫으면 끝난다.

/app/...     → 저장소의 app 폴더 (화면, 뽑기 규칙)
/data/...    → 내 문서\\my-skills-data\\personal-samguk-camp (장수 명부, 그림)
/api/camp    → 저장소 작업 현황을 전장으로(camp_state.py, 읽기만). ?fetch=1 이면 먼저 git fetch
/api/mgr     → 크롬 프로필 매니저의 창별 상태·내가 할 일·맡김표(mgr_state.py, 읽기만)
POST /api/assign → 출진: 매니저 맡김표 [맡기기]를 부름(매니저 창에 확인 창 — 사람이 고르고 누름)
"""
import http.server
import json
import pathlib
import sys
import threading
import time
import urllib.parse
import webbrowser

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import camp_state  # noqa: E402
import chrome_link  # noqa: E402
import mgr_state  # noqa: E402

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

APP = pathlib.Path(__file__).resolve().parent.parent / "app"
DATA = data_dir("personal-samguk-camp")


_cache = {"at": 0.0, "data": None}
_lock = threading.Lock()
CACHE_SEC = 120


def camp_json(fetch: bool) -> bytes:
    """저장소 전장 상황(읽기만). 만드는 데 10초쯤 걸려 2분 동안 저장해 둔다."""
    with _lock:
        if fetch or _cache["data"] is None or time.time() - _cache["at"] > CACHE_SEC:
            try:
                data = camp_state.build(fetch=fetch)
            except Exception as e:  # 화면이 멈추지 않게 오류도 JSON 으로
                data = {"live": False, "error": f"{type(e).__name__}: {e}"}
            # 오류는 오래 붙잡지 않는다(15초 뒤 다시 시도)
            at = time.time() if data.get("live") else time.time() - CACHE_SEC + 15
            _cache.update(at=at, data=json.dumps(data, ensure_ascii=False).encode("utf-8"))
        return _cache["data"]


_mgr = {"at": 0.0, "data": b""}
_mgr_lock = threading.Lock()


def mgr_json() -> bytes:
    """크롬 프로필 매니저의 창별 상태·내가 할 일(읽기만, 20초 저장)."""
    with _mgr_lock:
        if not _mgr["data"] or time.time() - _mgr["at"] > 8:   # 출진·귀환 연출이 늦지 않게 짧게
            try:
                data = mgr_state.build()
            except Exception as e:
                data = {"ok": False, "fresh": False, "windows": {}, "todo": [], "error": f"{type(e).__name__}: {e}"}
            _mgr.update(at=time.time(), data=json.dumps(data, ensure_ascii=False).encode("utf-8"))
        return _mgr["data"]


# ───────── 저장 · 연대기 · 그림 받기 (모두 데이터 폴더 안에만 씀) ─────────
_write_lock = threading.Lock()
ART_SLOTS = {"title", "camp", "camp_night", "world", "b_armory", "b_library", "b_tower", "b_drill", "b_depot",
             "z_obs", "z_inv", "z_hq", "z_git", "z_web",
             "p_inn", "p_board", "p_desk", "p_granary"}


def _atomic(path: pathlib.Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def write_save(state: dict) -> dict:
    """진행 저장. 하루 한 번 backups/save-YYYYMMDD.json 으로도 남긴다(최근 14개)."""
    if not isinstance(state, dict):
        return {"ok": False}
    body = json.dumps(state, ensure_ascii=False).encode("utf-8")
    with _write_lock:
        _atomic(DATA / "save.json", body)
        bk = DATA / "backups" / f"save-{time.strftime('%Y%m%d')}.json"
        if not bk.is_file():
            _atomic(bk, body)
            for old in sorted(bk.parent.glob("save-*.json"))[:-14]:
                old.unlink(missing_ok=True)
    return {"ok": True}


def add_chronicle(entry: dict) -> dict:
    """연대기 한 줄: 의형제·S급 획득·그림 봉납·함락 같은 큰일."""
    if not isinstance(entry, dict):
        return {"ok": False}
    line = {"at": time.strftime("%Y-%m-%d %H:%M"), "kind": str(entry.get("kind", ""))[:20], "text": str(entry.get("text", ""))[:300]}
    with _write_lock:
        with open(DATA / "chronicle.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    return {"ok": True, **line}


def read_chronicle(limit: int = 300) -> list:
    p = DATA / "chronicle.jsonl"
    if not p.is_file():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]:
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out


_names: set[str] = set()


def roster_names() -> set[str]:
    if not _names and (DATA / "generals.json").is_file():
        _names.update(g["표시명"] for g in json.loads((DATA / "generals.json").read_text(encoding="utf-8")))
    return _names


def save_art(name: str, data: bytes) -> tuple[dict, int]:
    """그림 받기. 이름은 정해진 자리(ART_SLOTS)나 portrait:/sd: + 명부의 표시명만. 그림 파일(PNG·JPEG·WEBP)인지 머리를 확인한다."""
    if not (data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")):
        return {"ok": False, "error": "그림 파일(PNG·JPG·WEBP)이 아닙니다"}, 400
    if name in ART_SLOTS:
        path = DATA / "art" / f"{name}.png"
    elif name.startswith(("portrait:", "sd:")):
        kind, _, who = name.partition(":")
        if who not in roster_names():
            return {"ok": False, "error": "명부에 없는 장수입니다"}, 400
        path = DATA / ("portraits" if kind == "portrait" else "sd") / f"{who}.png"
    else:
        return {"ok": False, "error": "알 수 없는 자리입니다"}, 400
    with _write_lock:
        if path.is_file():  # 바꾸기 전 그림은 old/ 에 남긴다
            _atomic(path.parent / "old" / f"{path.stem}-{time.strftime('%Y%m%d%H%M%S')}.png", path.read_bytes())
        _atomic(path, data)
    return {"ok": True, "path": str(path.relative_to(DATA)).replace("\\", "/")}, 200


class Handler(http.server.SimpleHTTPRequestHandler):
    def _host_ok(self) -> bool:
        """다른 웹사이트가 이 서버를 부르지 못하게(DNS 리바인딩·몰래 fetch) Host 를 확인한다."""
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def list_directory(self, path):  # 폴더 목록은 보여 주지 않는다
        self.send_error(404)
        return None

    def do_HEAD(self):
        if not self._host_ok():
            return self.send_error(403)
        super().do_HEAD()

    def _json(self, obj, code: int = 200):
        body = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        url = urllib.parse.urlsplit(self.path)
        # 다른 사이트가 <img src=…/api/camp?fetch=1> 로 git fetch 를 일으키지 못하게(브라우저가 붙이는 Sec-Fetch-Site 확인)
        if url.path.startswith("/api/") and self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            return self.send_error(403)
        if url.path == "/api/camp":
            return self._json(camp_json(fetch=urllib.parse.parse_qs(url.query).get("fetch") == ["1"]))
        if url.path == "/api/mgr":
            return self._json(mgr_json())
        if url.path == "/api/mgr/chat":  # 그 장수 창의 마지막 답(현황판이 켜져 있을 때, 읽기만)
            sid = urllib.parse.parse_qs(url.query).get("sid", [""])[0][:200]
            try:
                return self._json(mgr_state.last_chat(sid))
            except Exception as e:
                return self._json({"ok": False, "msg": f"{type(e).__name__}: {e}"})
        if url.path == "/api/save":
            p = DATA / "save.json"
            return self._json(p.read_bytes() if p.is_file() else b"{}")
        if url.path == "/api/chronicle":
            return self._json(read_chronicle())
        if url.path == "/api/profiles":
            try:
                return self._json(chrome_link.info())
            except Exception as e:
                return self._json({"profiles": [], "groups": {}, "lastClaude": {}, "error": str(e)})
        super().do_GET()

    def do_POST(self):
        # 다른 웹사이트가 몰래 보내는 요청(CSRF)을 막는다: Host·Origin 이 이 서버여야 하고, 본문 형식도 맞아야 한다
        port = self.server.server_address[1]
        origin_ok = self.headers.get("Origin", "") in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")
        if not self._host_ok() or not origin_ok:
            return self.send_error(403)
        url = urllib.parse.urlsplit(self.path)
        ctype = self.headers.get("Content-Type", "")
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send_error(400)
        if url.path in ("/api/save", "/api/chronicle", "/api/open", "/api/assign"):
            if not ctype.startswith("application/json") or size > 2_000_000:
                return self.send_error(415 if size <= 2_000_000 else 413)
            try:
                data = json.loads(self.rfile.read(size).decode("utf-8"))
            except ValueError:
                return self.send_error(400)
            if url.path == "/api/save":
                return self._json(write_save(data))
            if url.path == "/api/assign":  # 출진 = 매니저 맡김표 [맡기기] — 매니저 창에 확인 창(사람이 고르고 누름)
                ok, msg = mgr_state.assign(str(data.get("group", "")), str(data.get("item", ""))) if isinstance(data, dict) else (False, "잘못된 요청")
                with _mgr_lock:
                    _mgr["at"] = 0.0  # 다음 읽기 때 새로
                return self._json({"ok": ok, "msg": msg}, 200 if ok else 400)
            if url.path == "/api/open":  # 장수의 크롬 프로필로 열기(claude.ai·chatgpt.com·gemini 만)
                if not isinstance(data, dict):
                    return self._json({"ok": False, "msg": "잘못된 요청"}, 400)
                sid, target = str(data.get("sid", "")), str(data.get("url", ""))
                # Claude 는 그 계정의 열린 창이 있으면 새 탭 대신 그 창으로(같은 대화면 앞으로만). 안 되면 예전처럼 새 탭
                if target.startswith("https://claude.ai/"):   # 주소 검사는 매니저(goto)·open_url 이 다시 함
                    try:
                        done, why = mgr_state.focus_or_goto(sid, target)
                    except Exception as e:
                        done, why = False, f"{type(e).__name__}"
                    if done:
                        return self._json({"ok": True, "msg": why, "reused": True})
                ok, msg = chrome_link.open_url(sid, target)
                return self._json({"ok": ok, "msg": msg}, 200 if ok else 400)
            return self._json(add_chronicle(data))
        if url.path == "/api/art":
            if not ctype.startswith("application/octet-stream") or size > 25_000_000:
                return self.send_error(415 if size <= 25_000_000 else 413)
            name = urllib.parse.parse_qs(url.query).get("name", [""])[0]
            return self._json(*save_art(name, self.rfile.read(size)))
        self.send_error(404)

    def translate_path(self, path):
        route = urllib.parse.urlsplit(path).path
        if route.startswith("/data/"):
            self.directory, path = str(DATA), path[len("/data"):]
        else:
            self.directory = str(APP)
            if route.startswith("/app/"):
                path = path[len("/app"):]
        return super().translate_path(path)  # '..' 는 기본 처리에서 걸러진다

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


class Server(http.server.ThreadingHTTPServer):
    # 윈도우에서 SO_REUSEADDR 를 켜면 이미 쓰는 포트(예: 크롬 프로필 매니저 8765)에 겹쳐 붙을 수 있어 끈다
    allow_reuse_address = False


PORTS = range(8790, 8810)


def main():
    no_browser = "--no-browser" in sys.argv
    if not (DATA / "generals.json").is_file():
        print("장수 명부가 없습니다. 먼저 실행하세요: python scripts\\build_roster.py", flush=True)
    import get_assets
    if get_assets.missing():  # 글꼴이 없으면 뒤에서 받는다(못 받아도 기본 글꼴로 뜸)
        print("글꼴을 내려받는 중… (처음 한 번, 약 5MB)", flush=True)
        threading.Thread(target=get_assets.fetch, kwargs={"quiet": True}, daemon=True).start()
    server = None
    for port in PORTS:
        try:
            server = Server(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        raise SystemExit(f"빈 포트를 찾지 못했습니다({PORTS.start}~{PORTS.stop - 1}).")
    url = f"http://127.0.0.1:{port}/app/index.html"
    print("삼국지 군영:", url, flush=True)
    print("이 창을 닫으면 군영도 닫힙니다.", flush=True)
    if not no_browser:
        # 매니저 현황판이 뜨는 크롬 프로필('🚫 제외' 계정)의 새 탭으로. 못 찾으면 기본 브라우저
        try:
            win = mgr_state.build().get("windows", {})
            ok, who = chrome_link.open_camp(url, {s for s, w in win.items() if w.get("open")})
        except Exception as e:
            ok, who = False, f"{type(e).__name__}: {e}"
        if ok:
            print(f"현황판과 같은 크롬 프로필({who})에서 열었습니다.", flush=True)
        else:
            print(f"현황판 프로필로 열지 못해 기본 브라우저로 엽니다: {who}", flush=True)
            webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
