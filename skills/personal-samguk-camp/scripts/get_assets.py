"""군영 화면에 쓸 무료 글꼴(OFL)을 데이터 폴더로 내려받는다. 저장소에는 올리지 않는다(용량).

    python scripts/get_assets.py

- 송명체(Song Myung): 본문 — 고전 서책 느낌
- 나눔손글씨 붓(Nanum Brush Script): 제목 — 붓글씨
둘 다 SIL Open Font License 1.1 (google/fonts 저장소). 라이선스 글도 함께 받는다.
그림(title.png 등)은 내려받지 않는다 — references/art_prompts.md 대로 AI로 만들어 art 폴더에 넣는다.
"""
import pathlib
import sys
import urllib.request

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FILES = {
    "SongMyung-Regular.ttf": "songmyung/SongMyung-Regular.ttf",
    "SongMyung-OFL.txt": "songmyung/OFL.txt",
    "NanumBrushScript-Regular.ttf": "nanumbrushscript/NanumBrushScript-Regular.ttf",
    "NanumBrushScript-OFL.txt": "nanumbrushscript/OFL.txt",
}


def fonts_dir() -> pathlib.Path:
    return data_dir("personal-samguk-camp", "fonts")


def missing() -> list[str]:
    d = fonts_dir()
    return [n for n in FILES if not (d / n).is_file()]


def fetch(quiet: bool = False) -> bool:
    d, ok = fonts_dir(), True
    for name in missing():
        try:
            req = urllib.request.Request(BASE + FILES[name], headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=60).read()
            tmp = d / (name + ".part")
            tmp.write_bytes(data)
            tmp.replace(d / name)
            if not quiet:
                print("받음:", name, len(data))
        except Exception as e:  # 인터넷이 없어도 군영은 기본 글꼴(궁서)로 뜬다
            ok = False
            if not quiet:
                print("못 받음:", name, e)
    return ok


if __name__ == "__main__":
    print("완료" if fetch() else "일부 실패 — 기본 글꼴로 보입니다", fonts_dir())
