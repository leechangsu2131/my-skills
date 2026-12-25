"""기판 사진 준비: 카카오톡 받은 사진에서 중복을 빼고, 방향을 바로잡아 한눈 보기와 확대 사진을 만든다.

  py -3.13 photos.py list  [--date 20261225] [--dir 폴더]          번호가 붙은 한눈 보기(8장씩)를 만든다
  py -3.13 photos.py zoom 23 0.1 0.25 0.3 0.2 [--turn 90]          23번 사진의 일부를 확대한다(왼쪽·위·너비·높이, 0~1)

원본 사진은 고치지 않는다. 결과는 내 문서\\my-skills-data\\personal-diy-parts\\<날짜>\\ 에 둔다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import pathlib
import sys

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, documents_dir  # noqa: E402

from PIL import Image, ImageDraw, ImageFont, ImageOps  # noqa: E402

CELL, COLS, ROWS = 480, 4, 2


def pick(folder: pathlib.Path, date: str) -> list[pathlib.Path]:
    """그 날짜의 사진. 내용이 같은 것('… (1).jpg')은 이름이 짧은 하나만 남긴다."""
    found: dict[str, pathlib.Path] = {}
    files = [p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png") and date in p.name]
    for p in sorted(files, key=lambda p: (len(p.name), p.name)):
        found.setdefault(hashlib.md5(p.read_bytes()).hexdigest(), p)
    return sorted(found.values(), key=lambda p: p.stem)


def upright(path: pathlib.Path) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def contact_sheets(photos: list[pathlib.Path], out: pathlib.Path) -> list[pathlib.Path]:
    made, per = [], COLS * ROWS
    for start in range(0, len(photos), per):
        sheet = Image.new("RGB", (CELL * COLS, CELL * ROWS))
        draw = ImageDraw.Draw(sheet)
        for i, path in enumerate(photos[start:start + per]):
            x, y = i % COLS * CELL, i // COLS * CELL
            im = upright(path)
            im.thumbnail((CELL, CELL))
            sheet.paste(im, (x, y))
            draw.rectangle((x, y, x + 60, y + 36), fill="black")
            draw.text((x + 6, y + 4), str(start + i), fill="yellow", font=ImageFont.load_default(26))
        made.append(out / f"한눈보기_{start // per + 1}.jpg")
        sheet.save(made[-1], quality=90)
    return made


def zoom(path: pathlib.Path, box: list[float], turn: int, target: pathlib.Path) -> None:
    im = upright(path)
    x, y, w, h = box
    im = im.crop((int(x * im.width), int(y * im.height), int((x + w) * im.width), int((y + h) * im.height)))
    k = 1600 / max(im.size)
    im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    im.rotate(turn, expand=True).save(target, quality=92)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["list", "zoom"])
    ap.add_argument("nums", nargs="*", type=float, help="zoom: 번호 왼쪽 위 너비 높이")
    ap.add_argument("--date", default=dt.date.today().strftime("%Y%m%d"))
    ap.add_argument("--dir", type=pathlib.Path, default=documents_dir() / "카카오톡 받은 파일")
    ap.add_argument("--turn", type=int, default=0, help="왼쪽으로 돌릴 각도")
    a = ap.parse_args()

    photos = pick(a.dir, a.date)
    if not photos:
        sys.exit(f"{a.dir} 에 {a.date} 사진이 없습니다")
    out = data_dir() / a.date
    out.mkdir(parents=True, exist_ok=True)
    if a.what == "list":
        for i, p in enumerate(photos):
            print(i, p.name)
        for p in contact_sheets(photos, out):
            print(p)
        return
    if len(a.nums) != 5 or not 0 <= int(a.nums[0]) < len(photos):
        sys.exit("쓰는 법: zoom <번호> <왼쪽> <위> <너비> <높이>  (번호는 list 로 확인)")
    target = out / f"확대_{int(a.nums[0])}.jpg"
    zoom(photos[int(a.nums[0])], a.nums[1:], a.turn, target)
    print(target)


if __name__ == "__main__":
    main()
