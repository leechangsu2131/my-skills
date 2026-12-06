"""삼국지14 사실 무장 표(wikiwiki.jp)를 내려받아 장수 명부를 만든다.

결과: 내 문서\\my-skills-data\\personal-samguk-camp\\generals.json, generals.csv
(남이 정리한 표에서 온 자료라 저장소에는 올리지 않는다.)

준비: pip install --no-deps hanja   (한자 → 한국 독음. 의존성 pyyaml 옛 버전이 설치에 실패해 --no-deps 로 깐다)
사용: python scripts\\build_roster.py [--html 내려받은파일.html]
      python scripts\build_roster.py --traits   (이미 만든 명부에 한국어 특기만 다시 채움, 내려받지 않음)
"""
import argparse
import csv
import json
import pathlib
import sys
import urllib.request
from collections import Counter
from html.parser import HTMLParser

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

URL = "https://wikiwiki.jp/sangokushi14/%E5%8F%B2%E5%AE%9F%E6%AD%A6%E5%B0%86%28PK%29"
FIX = {"감령": "감녕"}  # 우리말 관습과 다른 독음 손보기 (甘寧)
# 특기(개성) 독음 손보기: 일본 글자꼴·이체자라 독음이 어긋나는 것
TRAIT_FIX = {"諌止": "간지", "胆力": "담력"}
# 등급: 점수 순서로 S 30명, A 120명, 그다음 상위 40%까지 B, 70%까지 C, 나머지 D
S_COUNT, A_COUNT, B_TO, C_TO = 30, 120, 0.40, 0.70


class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = ""

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.row is not None and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data


def add_traits(gen: list[dict], hanja) -> None:
    """개성 원문(일본 한자 낱말)을 한국 독음으로 → 특기 (예: 猪突 → 저돌, 智嚢 → 지낭)."""
    for g in gen:
        g["특기"] = [TRAIT_FIX.get(w) or hanja.translate(w, "substitution") for w in (g.get("개성_원문") or "").split()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="이미 내려받은 페이지 파일")
    ap.add_argument("--traits", action="store_true", help="이미 만든 명부에 한국어 특기만 채움")
    args = ap.parse_args()
    try:
        import hanja
    except ImportError:
        raise SystemExit("hanja 가 없습니다: pip install --no-deps hanja")

    out = data_dir("personal-samguk-camp")
    if args.traits:
        p = out / "generals.json"
        gen = json.loads(p.read_text(encoding="utf-8"))
        add_traits(gen, hanja)
        p.write_text(json.dumps(gen, ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"장수 {len(gen)}명에 한국어 특기를 채웠습니다 → {p}")
        return
    if args.html:
        html = pathlib.Path(args.html).read_text(encoding="utf-8")
    else:
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")

    parser = Rows()
    parser.feed(html)
    gen, seen = [], set()
    for r in parser.rows:  # 열: 相性 名前 読み 性別 生年 登場 没年 統率 武力 知力 政治 魅力 主義 政策 Lv 個性×5 陣形…
        if len(r) != 25 or not r[7].isdigit() or r[1] in seen:
            continue
        seen.add(r[1])
        st = [int(x) for x in r[7:12]]
        name = hanja.translate(r[1], "substitution")
        gen.append(dict(
            name=FIX.get(name, name), name_ja=r[1], 성별="여" if r[3] == "女" else "남", born=r[4], appear=r[5], died=r[6],
            통솔=st[0], 무력=st[1], 지력=st[2], 정치=st[3], 매력=st[4], 합계=sum(st),
            # 점수 = 가장 높은 능력치 둘의 합 + 다섯 능력치 합의 10% (특기형과 만능형을 함께 살림)
            점수=round(sum(sorted(st)[-2:]) + 0.1 * sum(st), 1),
            개성_원문=" ".join(x for x in r[15:20] if x),
        ))
    if len(gen) < 500:
        raise SystemExit(f"장수가 {len(gen)}명만 읽혔습니다. 페이지 구조가 바뀌었는지 확인하세요.")

    gen.sort(key=lambda g: (-g["점수"], -g["합계"]))
    dup = Counter(g["name"] for g in gen)
    n = len(gen)
    for i, g in enumerate(gen):
        g["표시명"] = f"{g['name']}({g['name_ja']})" if dup[g["name"]] > 1 else g["name"]
        g["등급"] = "S" if i < S_COUNT else "A" if i < S_COUNT + A_COUNT else "B" if (i + 1) / n <= B_TO else "C" if (i + 1) / n <= C_TO else "D"

    add_traits(gen, hanja)
    (out / "generals.json").write_text(json.dumps(gen, ensure_ascii=False, indent=0), encoding="utf-8")
    with open(out / "generals.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(gen[0].keys()))
        w.writeheader()
        w.writerows(gen)
    print(f"장수 {n}명 → {out}")
    print("등급:", dict(Counter(g["등급"] for g in gen)))


if __name__ == "__main__":
    main()
