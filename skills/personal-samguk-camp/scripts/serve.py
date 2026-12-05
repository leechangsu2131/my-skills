"""삼국지 군영을 이 PC 안에서만 열어 준다(127.0.0.1). 창을 닫으면 끝난다.

/app/...     → 저장소의 app 폴더 (화면, 뽑기 규칙)
/data/...    → 내 문서\\my-skills-data\\personal-samguk-camp (장수 명부, 그림)
/api/camp    → 저장소 작업 현황을 전장으로(camp_state.py, 읽기만). ?fetch=1 이면 먼저 git fetch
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

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/api/camp":
            body = camp_json(fetch=urllib.parse.parse_qs(url.query).get("fetch") == ["1"])
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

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
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
