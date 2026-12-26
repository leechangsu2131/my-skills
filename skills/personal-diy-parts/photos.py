"""부품 사진 준비: 카카오톡 받은 사진에서 중복을 빼고, 방향을 바로잡아 한눈 보기·확대 사진·이름표 그림을 만든다.

  py -3.13 photos.py list  [--date 20261225] [--dir 폴더]          번호가 붙은 한눈 보기(8장씩)를 만든다
  py -3.13 photos.py zoom 23 0.1 0.25 0.3 0.2 [--turn 90]          23번 사진의 일부를 확대한다(왼쪽·위·너비·높이, 0~1)
  py -3.13 photos.py label 이름표.json [--dir 폴더]                 사진에 이름표를 얹은 그림을 만든다(아래 label 설명)

label 의 json 은 그림 하나에 한 칸이고, 두 모양이 있다. "사진"은 --dir 안의 파일 이름이나 전체 경로다.
  {"어댑터_12V": {"칸": [{"사진": "a.jpg", "돌리기": 90, "큰글": "12V 1A", "작은글": "KT · 극성 재기"}]},
   "센서_상자": {"사진": "b.jpg", "이름표": [["초음파 센서", 0.66, 0.29]]}}
"칸"은 물건마다 사진 위에 큰 글자를 단 표, "이름표"는 한 사진 위에 이름을 얹는다(왼쪽에서·위에서, 0~1).

원본 사진은 고치지 않는다. 결과는 내 문서\\my-skills-data\\personal-diy-parts\\<날짜>\\ 에 둔다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, documents_dir  # noqa: E402

from PIL import Image, ImageDraw, ImageFont, ImageOps  # noqa: E402

CELL, COLS, ROWS = 480, 4, 2
CARD, HEAD = 600, 132  # 이름표 표의 한 칸 크기, 글자 자리 높이
FONTS = ("malgunbd.ttf", "malgun.ttf", "NotoSansCJK-Bold.ttc", "NotoSansKR-Bold.ttf", "NanumGothicBold.ttf", "AppleSDGothicNeo.ttc")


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


def korean_font(size: int) -> ImageFont.FreeTypeFont:
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    sys.exit("한글 글꼴을 찾지 못했습니다. photos.py 의 FONTS 에 글꼴 파일을 더하세요")


def open_photo(folder: pathlib.Path, item: dict) -> Image.Image:
    im = upright(folder / item["사진"])  # 전체 경로를 적었으면 folder 는 무시된다
    return im.rotate(item.get("돌리기", 0), expand=True)


def card_sheet(cards: list[dict], folder: pathlib.Path, cols: int = 3) -> Image.Image:
    """물건마다 한 칸. 사진 위에 큰 글자(전압·전류)와 작은 글자(어느 것인지)를 단다."""
    big, small = korean_font(66), korean_font(38)
    sheet = Image.new("RGB", (CARD * cols, CARD * -(-len(cards) // cols)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, c in enumerate(cards):
        x, y = i % cols * CARD + 5, i // cols * CARD
        sheet.paste(ImageOps.fit(open_photo(folder, c), (CARD - 10, CARD - HEAD - 8)), (x, y + HEAD))
        draw.text((x + 12, y + 4), c["큰글"], font=big, fill="#d02010")
        draw.text((x + 12, y + 80), c.get("작은글", ""), font=small, fill="#15171f")
    return sheet


def tagged_photo(item: dict, folder: pathlib.Path) -> Image.Image:
    """한 사진 위에 노란 이름표를 얹는다."""
    im = open_photo(folder, item)
    im.thumbnail((1600, 1600))
    draw, font = ImageDraw.Draw(im), korean_font(40)
    for text, left, top in item["이름표"]:
        at = (int(left * im.width), int(top * im.height))
        x0, y0, x1, y1 = draw.textbbox(at, text, font=font)
        draw.rounded_rectangle((x0 - 10, y0 - 7, x1 + 10, y1 + 7), 9, fill="#ffe34d", outline="#15171f", width=2)
        draw.text(at, text, font=font, fill="#15171f")
    return im


def label(spec: dict, folder: pathlib.Path, out: pathlib.Path) -> list[pathlib.Path]:
    made = []
    for name, item in spec.items():
        im = card_sheet(item["칸"], folder) if "칸" in item else tagged_photo(item, folder)
        made.append(out / f"{name}.jpg")
        im.save(made[-1], quality=88)
    return made


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["list", "zoom", "label"])
    ap.add_argument("nums", nargs="*", help="zoom: 번호 왼쪽 위 너비 높이 / label: json 파일")
    ap.add_argument("--date", default=dt.date.today().strftime("%Y%m%d"))
    ap.add_argument("--dir", type=pathlib.Path, default=documents_dir() / "카카오톡 받은 파일")
    ap.add_argument("--turn", type=int, default=0, help="왼쪽으로 돌릴 각도")
    a = ap.parse_args()

    if a.what == "label":
        if len(a.nums) != 1:
            sys.exit("쓰는 법: label <이름표.json>")
        out = data_dir() / a.date
        out.mkdir(parents=True, exist_ok=True)
        for p in label(json.loads(pathlib.Path(a.nums[0]).read_text(encoding="utf-8")), a.dir, out):
            print(p)
        return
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
    a.nums = [float(n) for n in a.nums]
    if len(a.nums) != 5 or not 0 <= int(a.nums[0]) < len(photos):
        sys.exit("쓰는 법: zoom <번호> <왼쪽> <위> <너비> <높이>  (번호는 list 로 확인)")
    target = out / f"확대_{int(a.nums[0])}.jpg"
    zoom(photos[int(a.nums[0])], a.nums[1:], a.turn, target)
    print(target)


if __name__ == "__main__":
    main()
