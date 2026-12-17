"""2단계 — 평가 자료 찾기: 출판사 CD(지도서 자료) 폴더에서 수행평가지·채점 기준·단원평가지를 찾고 글을 뽑는다.

  python find_materials.py index [--root <CD 폴더>] [--rebuild]      목록 만들기(한 번, 몇 초)
  python find_materials.py find --subject 수학 [--sem 2] [--unit 5] [--kind 수행] [--lesson 9]
  python find_materials.py text <파일>                               hwp·hwpx·pdf 글 뽑기(채점 기준 읽기용)

CD 폴더: 설정 CLASSMANAGE_SEMESTER_GRADING__CD_ROOT, 없으면 바탕 화면의 `cd` 폴더.
폴더 안 모양(과목별로 다름)은 파일 이름에서 학년-학기-단원-차시를 읽는다:
  수학  3-2-5_9차시_수행 평가.hwp          과학  [과학]3-1-1-6_협력학습평가.hwp
  사회  [사회]3-1-2-1주제_과정중심평가.hwp   국어  평가자료_지3-2-1_120쪽.hwp
  도덕  도덕3_4_평가 기준안.pdf
`find --subject` 는 CD 결과 뒤에 지도서 폴더(설정 GUIDE_ROOT, 없으면 `D:\\지도서` — 수업 비서가 받아 둔 곳)의 그 과목 파일도 보여 준다.
CD 에 없는 과목(미술·음악)은 출판사 사이트에서 받는다 — 수업 비서의 사이트 도우미(sites/)로 그 차시 화면을 연다.
"""
from __future__ import annotations

import argparse
import os
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path

from common import SKILL, data_dir, read_json, setting, write_json

EXTS = {".hwp", ".hwpx", ".pdf", ".docx", ".xlsx", ".zip"}
KEYWORDS = ("평가", "수행", "채점", "체크리스트", "루브릭", "관찰")
KINDS = [  # (찾을 말, 붙일 이름) — 앞에 있는 것이 먼저
    (r"수행\s*평가", "수행평가"), (r"과정\s*중심", "과정중심평가"), (r"서술형", "서술형평가"),
    (r"단원\s*평가", "단원평가"), (r"형성\s*평가", "형성평가"), (r"진단\s*평가", "진단평가"),
    (r"평가\s*기준안|채점\s*기준|평가방법및채점", "채점기준"), (r"평가\s*활동지", "평가활동지"),
    (r"자기\s*평가", "자기평가지"), (r"동료\s*평가", "동료평가지"), (r"협력\s*학습\s*평가", "협력학습평가"),
    (r"기초\s*평가", "기초평가"), (r"실력\s*평가", "실력평가"), (r"역량\s*체크리스트", "교과역량체크리스트"),
    (r"체크리스트", "교사체크리스트"), (r"평가\s*자료", "평가자료"),
]
SUBJECT_WORDS = ["국어", "수학", "사회", "과학", "도덕", "음악", "미술", "체육", "영어", "실과"]


def default_root() -> Path:
    env = setting("CD_ROOT")
    if env:
        return Path(os.path.expandvars(env))
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    for desk in (home / "Desktop", home / "바탕 화면", Path(os.environ.get("OneDrive", "")) / "바탕 화면"):
        if (desk / "cd").is_dir():
            return desk / "cd"
    return home / "Desktop" / "cd"


def guide_root() -> Path:
    """수업 비서가 지도서를 받아 두는 폴더(teacherlesson-guide 와 같은 기본값)."""
    env = setting("GUIDE_ROOT") or os.environ.get("GUIDE_ROOT") or r"D:\지도서"
    return Path(os.path.expandvars(env))


GUIDE_EXTS = {".pdf", ".hwp", ".hwpx"}
GUIDE_SKIP_DIRS = {"auto_split", "교체된_분할"}  # 분할 도구의 중간 결과·옛 조각


def find_guides(root: Path, subject: str, semester=None) -> list[str]:
    """지도서 폴더 `<과목> <학년-학기>/…` 에서 그 과목 파일의 전체 경로.

    파일 이름에 단원·차시 규칙이 없어 과목과 학기(폴더 이름)로만 거른다. CD 목록(plan.py·assess_pack.py 가 씀)과는 섞지 않는다.
    """
    if not root.is_dir():
        return []
    out = []
    for top in sorted(p for p in root.iterdir() if p.is_dir() and subject in p.name):
        m = re.search(r"\d-([12])(?!\d)", top.name)
        if semester and m and int(m.group(1)) != semester:
            continue
        for dirpath, dirs, names in os.walk(top):
            dirs[:] = sorted(x for x in dirs if x not in GUIDE_SKIP_DIRS)
            out += [str(Path(dirpath) / n) for n in sorted(names) if Path(n).suffix.lower() in GUIDE_EXTS]
    return out


def classify(rel: str) -> dict:
    """CD 안 상대 경로 → {subject, grade, semester, unit, lesson, kind, variant}."""
    name = Path(rel).stem
    top = rel.replace("\\", "/").split("/")[0]
    subj = next((s for s in SUBJECT_WORDS if f"[{s}]" in name), None) or next((s for s in SUBJECT_WORDS if s in top), "")
    info = {"subject": subj, "grade": None, "semester": None, "unit": None, "lesson": None, "kind": "", "variant": ""}
    pats = [
        r"(?P<g>\d)-(?P<s>[12])-(?P<u>\d+)_(?P<l>\d+)차시",                      # 수학
        r"\](?P<g>\d)-(?P<s>[12])-(?P<u>\d+)-(?P<l>\d+)(?:주제|차시|__|_)",     # 과학·사회 차시/주제
        r"\](?P<g>\d)-(?P<s>[12])-(?P<u>\d+)(?:단원|-)",                         # 사회 단원평가, 과학 창의 차시
        r"지(?P<g>\d)-(?P<s>[12])-(?P<u>\d+|독|매)_",                            # 국어
        r"[가-힣]+(?P<g>\d)_(?P<u>\d+)_",                                       # 도덕(학년 통합)
        r"(?P<g>\d)-(?P<s>[12])-(?P<u>\d+)(?:_|$)",                              # 수학 단원 공통
    ]
    for p in pats:
        m = re.search(p, name)
        if m:
            d = m.groupdict()
            info["grade"] = int(d["g"]) if d.get("g") else None
            info["semester"] = int(d["s"]) if d.get("s") else None
            u = d.get("u")
            info["unit"] = int(u) if u and u.isdigit() else ({"독": "독서", "매": "매체"}.get(u, u) if u else None)
            info["lesson"] = int(d["l"]) if d.get("l") else None
            break
    if info["semester"] is None:  # 폴더 이름의 '3-2', '2학기'
        m = re.search(r"\d-(?P<s>[12])(?:[^\d]|$)", rel) or re.search(r"(?P<s>[12])학기", rel)
        if m:
            info["semester"] = int(m.group("s"))
    for pat, kind in KINDS:
        if re.search(pat, name):
            info["kind"] = kind
            break
    v = re.search(r"\((기본|보충|심화)\)", name)
    info["variant"] = v.group(1) if v else ""
    return info


def build_index(root: Path) -> dict:
    files = []
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            ext = Path(n).suffix.lower()
            if ext not in EXTS:
                continue
            full = Path(dirpath) / n
            rel = str(full.relative_to(root))
            if not any(k in rel for k in KEYWORDS):
                continue
            files.append({"path": rel, "ext": ext, **classify(rel)})
    return {"root": str(root), "count": len(files), "files": files}


def index_path() -> Path:
    return data_dir(SKILL) / "cd_index.json"


def load_index(root: Path, rebuild=False) -> dict:
    idx = read_json(index_path())
    if rebuild or not idx or idx.get("root") != str(root):
        if not root.is_dir():
            raise SystemExit(f"CD 폴더가 없습니다: {root}  (설정 CLASSMANAGE_SEMESTER_GRADING__CD_ROOT 또는 --root)")
        idx = build_index(root)
        write_json(index_path(), idx)
    return idx


def find(idx: dict, subject=None, semester=None, unit=None, lesson=None, kind=None) -> list[dict]:
    out = []
    for f in idx["files"]:
        if subject and f["subject"] != subject:
            continue
        if semester and f["semester"] not in (semester, None):
            continue
        if unit is not None and str(f["unit"]) != str(unit):
            continue
        if lesson is not None and f["lesson"] != lesson:
            continue
        if kind and kind not in f["kind"] and kind not in f["path"]:
            continue
        out.append(f)
    order = {k: i for i, (_p, k) in enumerate(KINDS)}
    return sorted(out, key=lambda f: (str(f["unit"]), f["lesson"] or 0, order.get(f["kind"], 99), f["path"]))


# ─────────────────────────── 글 뽑기 ───────────────────────────
def hwp_text(path: Path) -> str:
    """한글 5 바이너리(.hwp)의 본문 글. olefile 이 필요하다(pip install olefile)."""
    try:
        import olefile  # type: ignore
    except ImportError:
        raise SystemExit("hwp 글을 읽으려면 먼저: python -m pip install olefile")
    ole = olefile.OleFileIO(str(path))
    header = ole.openstream("FileHeader").read()
    compressed = bool(header[36] & 1)
    if header[36] & 2:
        raise SystemExit("암호가 걸린 hwp 입니다. 한글에서 열어 확인해 주세요.")
    sections = sorted((e for e in ole.listdir() if e[0] == "BodyText"), key=lambda e: int(re.sub(r"\D", "", e[1]) or 0))
    paras = []
    for sec in sections:
        data = ole.openstream("/".join(sec)).read()
        if compressed:
            data = zlib.decompress(data, -15)
        i = 0
        while i + 4 <= len(data):
            hdr = struct.unpack_from("<I", data, i)[0]
            tag, size = hdr & 0x3FF, (hdr >> 20) & 0xFFF
            i += 4
            if size == 0xFFF:
                size = struct.unpack_from("<I", data, i)[0]
                i += 4
            if tag == 67:  # HWPTAG_PARA_TEXT
                paras.append(_para_text(data[i:i + size]))
            i += size
    return "\n".join(p for p in paras if p.strip())


def _para_text(raw: bytes) -> str:
    chars = struct.unpack(f"<{len(raw) // 2}H", raw[: len(raw) // 2 * 2])
    out, i = [], 0
    while i < len(chars):
        c = chars[i]
        if c < 32:
            if c in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23):
                if c == 9:
                    out.append("\t")
                i += 8  # 인라인·확장 컨트롤은 8글자 크기
                continue
            if c in (10, 13):
                out.append(" ")
            i += 1
            continue
        out.append(chr(c))
        i += 1
    return "".join(out)


def hwpx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        parts = sorted(n for n in z.namelist() if re.match(r"Contents/section\d+\.xml", n))
        text = []
        for n in parts:
            xml = z.read(n).decode("utf-8", "replace")
            for p in re.findall(r"<hp:p[ >].*?</hp:p>", xml, flags=re.S):
                t = "".join(re.findall(r"<hp:t[^>]*>(.*?)</hp:t>", p, flags=re.S))
                t = re.sub(r"<[^>]+>", "", t)
                if t.strip():
                    text.append(t)
        return "\n".join(text)


def pdf_text(path: Path) -> str:
    for mod in ("fitz", "pypdf"):
        try:
            if mod == "fitz":
                import fitz  # type: ignore
                with fitz.open(str(path)) as doc:
                    return "\n".join(page.get_text() for page in doc)
            from pypdf import PdfReader  # type: ignore
            return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
        except ImportError:
            continue
    raise SystemExit("pdf 글을 읽으려면: python -m pip install pymupdf (또는 pypdf)")


def extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".hwp":
        return hwp_text(path)
    if ext == ".hwpx":
        return hwpx_text(path)
    if ext == ".pdf":
        return pdf_text(path)
    raise SystemExit(f"글 뽑기를 지원하지 않는 형식: {ext}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("index")
    a.add_argument("--root", type=Path)
    a.add_argument("--rebuild", action="store_true")
    f = sub.add_parser("find")
    f.add_argument("--root", type=Path)
    f.add_argument("--subject")
    f.add_argument("--sem", type=int)
    f.add_argument("--unit")
    f.add_argument("--lesson", type=int)
    f.add_argument("--kind", help="수행, 단원평가, 채점기준, 체크리스트 … (일부만 적어도 됨)")
    f.add_argument("--full", action="store_true", help="전체 경로로 출력")
    f.add_argument("--guide-root", type=Path, help="지도서 폴더 (기본: 설정 GUIDE_ROOT 또는 D:\\지도서)")
    t = sub.add_parser("text")
    t.add_argument("file", type=Path)
    t.add_argument("--root", type=Path)
    args = ap.parse_args()

    root = args.root or default_root()
    if args.cmd == "index":
        idx = load_index(root, rebuild=True)
        from collections import Counter
        c = Counter((f["subject"] or "?", f["kind"] or "기타") for f in idx["files"])
        print(f"[목록] {root} — 평가 관련 파일 {idx['count']}개 → {index_path()}")
        for subj in sorted({k[0] for k in c}):
            print(f"  {subj}: " + ", ".join(f"{k} {n}" for (s, k), n in sorted(c.items()) if s == subj))
    elif args.cmd == "find":
        guides = []
        if args.subject and (not args.kind or args.kind == "지도서"):
            guides = find_guides(args.guide_root or guide_root(), args.subject, args.sem)
        try:
            idx = load_index(root)
        except SystemExit as e:
            if not guides:
                raise
            print(e)
            idx = {"root": str(root), "files": []}
        rows = find(idx, args.subject, args.sem, args.unit, args.lesson, args.kind)
        for r in rows:
            where = f"{r['grade'] or ''}-{r['semester'] or ''}-{r['unit'] or ''}" + (f" {r['lesson']}차시" if r["lesson"] else "")
            path = str(Path(idx["root"]) / r["path"]) if args.full else r["path"]
            print(f"{r['subject']:<3} {where:<12} {r['kind'] or '기타':<8} {r['variant']:<3} {path}")
        print(f"({len(rows)}개)")
        if guides:
            print(f"[지도서 폴더] {args.subject} {len(guides)}개" + (" — 단원·차시로는 거르지 않음" if args.unit or args.lesson else ""))
            for g in guides:
                print(f"  {g}")
    else:
        p = args.file if args.file.is_absolute() or args.file.exists() else root / args.file
        print(extract_text(p))


if __name__ == "__main__":
    main()
