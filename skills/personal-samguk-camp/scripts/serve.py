"""삼국지 군영을 이 PC 안에서만 열어 준다(127.0.0.1). 창을 닫으면 끝난다.

/app/...  → 저장소의 app 폴더 (화면, 뽑기 규칙)
/data/... → 내 문서\\my-skills-data\\personal-samguk-camp (장수 명부, 그림)
"""
import http.server
import pathlib
import sys
import urllib.parse
import webbrowser

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

APP = pathlib.Path(__file__).resolve().parent.parent / "app"
DATA = data_dir("personal-samguk-camp")


class Handler(http.server.SimpleHTTPRequestHandler):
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
