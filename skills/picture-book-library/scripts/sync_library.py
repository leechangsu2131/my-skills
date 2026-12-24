"""그림책 목록 동기화 (sync_library.py)

읽는 것
- 책 카드: 옵시디언 볼트 `40_자료/그림책/*.md` (작업자와 선생님이 고치는 원본, ISSUE-003)
- 수업 자료: 원드라이브 `8. 그림책과 서재/그림책/` 의 PPT·PDF·한글 파일
- 옛 목록(html): 쪽수·첫 장 그림처럼 다시 만들기 어려운 값만 이어 쓴다

만드는 것 (모두 저절로 만드는 파일 — 손으로 고치지 않는다)
- 원드라이브: 그림책_목록.html · 그림책_목록.csv · 그림책_색인.md
- 볼트: 40_자료/수업자료 목록.md (원드라이브를 못 보는 웹 작업자용)

사용: python sync_library.py [--dry-run]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
import skill_env  # noqa: E402

LIBRARY_NAME = "8. 그림책과 서재"
MATERIAL_EXTS = {".ppt", ".pptx", ".show", ".pdf", ".hwp", ".hwpx"}
EMPTY_BODY = "(아직 없음)"
DATA_RE = re.compile(r"const DATA = (\[.*?\]);", re.DOTALL)


def library_root() -> Path:
    value = skill_env.env_values("picture-book-library").get("LIBRARY_DIR")
    return Path(value) if value else Path.home() / "OneDrive - gyo6.net" / LIBRARY_NAME


def obsidian_vault() -> Path | None:
    """이 PC 옵시디언에 등록된 볼트 가운데 책 카드가 있는 것(열어 둔 것 먼저)."""
    try:
        data = json.loads((Path(os.environ["APPDATA"]) / "obsidian" / "obsidian.json").read_text(encoding="utf-8"))
        vaults = sorted(data["vaults"].values(), key=lambda v: (not v.get("open"), -v.get("ts", 0)))
    except (OSError, ValueError, KeyError):
        return None
    return next((Path(v["path"]) for v in vaults
                 if v.get("path") and (Path(v["path"]) / "40_자료" / "그림책").is_dir()), None)


def vault_root() -> Path:
    """중앙 .env 는 두 PC 가 함께 써서 다른 PC 경로일 수 있다 — 그 폴더가 없으면 옵시디언 등록에서 찾는다."""
    value = skill_env.env_values("personal-obsidansystem-main").get("VAULT")
    path = Path(value) if value else skill_env.documents_dir() / "GitHub" / "leechangsu"
    return path if path.is_dir() else obsidian_vault() or path


def _value(raw: str):
    raw = raw.strip()
    if raw[:1] in "\"'" and raw[:1]:
        end = raw.find(raw[0], 1)
        return raw[1:end] if end > 0 else raw[1:]
    raw = re.sub(r"(^|\s+)#.*$", "", raw).strip()
    if raw.startswith("[") and raw.endswith("]"):
        return [x.strip().strip("'\"") for x in raw[1:-1].split(",") if x.strip()]
    return raw


def parse_card(text: str) -> tuple[dict, str]:
    """카드의 속성과 본문. 속성 값 뒤의 `# 설명`은 값에 넣지 않는다."""
    text = text.replace("\r\n", "\n")
    m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", text, re.DOTALL)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).split("\n"):
        if ":" in line and not line.lstrip().startswith("#"):
            key, raw = line.split(":", 1)
            meta[key.strip()] = _value(raw)
    return meta, text[m.end():].strip()


def section(body: str, title: str) -> str:
    m = re.search(rf"(?ms)^## {re.escape(title)}[^\n]*\n(.*?)(?=^## |\Z)", body)
    text = " ".join(m.group(1).split()) if m else ""
    return "" if text in {EMPTY_BODY, "-"} else text


def _list(value) -> list[str]:
    return value if isinstance(value, list) else [value] if value else []


def read_cards(vault: Path) -> list[dict]:
    cards = []
    for path in sorted((vault / "40_자료" / "그림책").glob("*.md")):
        meta, body = parse_card(path.read_text(encoding="utf-8-sig"))
        if meta.get("type") == "자료카드":
            cards.append({**meta, "title": meta.get("title") or path.stem, "file": path.stem,
                          "memo": section(body, "선생님 메모"), "use": section(body, "수업 활용")})
    return cards


def read_materials(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in (root / "그림책").rglob("*")
                  if p.suffix.lower() in MATERIAL_EXTS and not p.name.startswith("~$"))


def _material_kind(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1]
    if "학습지" in rel or "활동지" in name or "활동 모음" in name:
        return "학습지"
    return "강의자료" if "연수생용" in name else "그림책"


def build_items(root: Path, vault: Path, old: list[dict]) -> list[dict]:
    """화면·색인에 넣을 항목: 카드(자료가 있으면 합침) + 카드 없는 자료 + 옛 목록의 메모만 있는 책."""
    cards, files = read_cards(vault), read_materials(root)
    by_path = {d["path"]: d for d in old if d.get("path")}
    by_title = {d["title"]: d for d in old if d.get("slides") is not None or d.get("mb") is not None}
    vault_name, items, used = vault.name, [], set()

    def base(rel: str) -> dict:
        prev = by_path.get(rel, {})
        path = root / rel
        pdf = (root / "PDF변환" / rel).with_suffix(".pdf")
        return {"folder": rel.rsplit("/", 1)[0], "slides": prev.get("slides"),
                "mb": round(path.stat().st_size / 1024 / 1024, 1), "date": prev.get("date", ""),
                "thumb": prev.get("thumb", ""), "first": prev.get("first", ""), "cloud": False,
                "ext": path.suffix[1:].upper(), "href": urllib.parse.quote(rel), "path": rel,
                "pdf": urllib.parse.quote(pdf.relative_to(root).as_posix()) if pdf.exists() else ""}

    for c in cards:
        rel = c.get("자료") or ""
        if rel and rel not in files:
            print(f"  ! 자료를 못 찾음: {c['title']} — {rel}")
            rel = ""
        link = "obsidian://open?" + urllib.parse.urlencode(
            {"vault": vault_name, "file": f"40_자료/그림책/{c['file']}"}, quote_via=urllib.parse.quote)
        item = base(rel) if rel else {"folder": "책 카드", "slides": None, "mb": None, "date": "", "thumb": "",
                                      "first": "", "cloud": False, "ext": "", "href": link, "path": "", "pdf": ""}
        if rel:
            used.add(rel)
            if item["slides"] is None:
                item["slides"] = by_title.get(c["title"], {}).get("slides")
        cover = c.get("cover") or ""
        cover = urllib.parse.quote(cover) if cover and (root / cover).exists() else ""
        by = " · ".join(x for x in (c.get("author"), c.get("publisher")) if x)
        grade = f"학년 {c['학년']}" if c.get("학년") else ""
        note = " / ".join(x for x in (c["memo"], c.get("내용"), grade, c["use"]) if x)
        items.append({**item, "title": c["title"], "kind": c.get("종류") or "그림책", "topics": _list(c.get("topics")),
                      "subjects": _list(c.get("subjects")), "note": note, "by": by, "owned": c.get("보유") == "예",
                      "thumb": cover or item["thumb"], "cover": cover, "card": link, "grade": c.get("학년") or "",
                      "story": c.get("내용") or "", "memo": c["memo"], "use": c["use"]})
    blank = {"topics": [], "subjects": [], "note": "", "by": "", "owned": False, "cover": "", "card": "",
             "grade": "", "story": "", "memo": "", "use": ""}
    for rel in files:
        if rel not in used:
            prev = by_path.get(rel, {})
            title = prev.get("title") or re.sub(r"^\[(그림책|책)\]\s*", "", Path(rel).stem)
            items.append({**blank, **base(rel), "title": title, "kind": _material_kind(rel), "note": "" if prev.get("note", "").startswith("#") else prev.get("note", "")})
    titles = {i["title"] for i in items}
    for d in old:  # 파일도 카드도 없이 메모만 있던 책은 잃지 않는다
        if not d.get("path") and not d.get("card") and d.get("note") and d["title"] not in titles:
            items.append({**blank, **d})
    return items


def render_index(items: list[dict]) -> str:
    lines = ["# 그림책 색인", "",
             f"이 파일은 그림책·보유도서 목록을 한 권당 몇 줄로 줄인 색인입니다 (총 {len(items)}건, sync_library.py 가 저절로 만듦).",
             "수업 주제나 교과를 말하면 아래 '메모', '내용', '학년', '수업 활용'을 근거로 책을 골라 주세요.",
             "적혀 있지 않은 내용은 추측하지 말고, 정보가 부족하면 부족하다고 말해 주세요. '위치'는 폴더 안 경로입니다."]
    for kind in dict.fromkeys(i["kind"] for i in items):
        lines += ["", f"# {kind}"]
        for i in (x for x in items if x["kind"] == kind):
            head = [f"형식: {i['ext']}" if i["ext"] else "", "보유: 예" if i["owned"] else "",
                    f"지은이·출판사: {i['by']}" if i["by"] else "", f"{i['slides']}장" if i["slides"] else ""]
            tags = [f"주제: {', '.join(i['topics'])}" if i["topics"] else "",
                    f"교과: {', '.join(i['subjects'])}" if i["subjects"] else "", f"학년: {i['grade']}" if i["grade"] else ""]
            lines += ["", f"## {i['title']}"]
            lines += [f"- {' | '.join(x for x in row if x)}" for row in (head, tags) if any(row)]
            lines += [f"- {name}: {i[key]}" for name, key in (("메모", "memo"), ("내용", "story"), ("수업 활용", "use")) if i[key]]
            if i["note"] and not i["card"]:
                lines.append(f"- 메모: {i['note']}")
            lines.append(f"- 위치: {i['path'] or '(파일 없음)'}")
    return "\n".join(lines) + "\n"


def render_materials(items: list[dict]) -> str:
    """볼트용: 카드가 없는 수업 자료만. 날짜를 넣지 않아 바뀐 것이 있을 때만 파일이 달라진다."""
    lines = ["---", "type: 자료카드", "종류: 목록", "---", "# 수업자료 목록", "",
             "> 원드라이브 `8. 그림책과 서재`에 있지만 책 카드가 없는 파일이다. PC의 `sync_library.py`가 저절로 만드니 손으로 고치지 않는다.",
             "> 카드가 있는 책의 자료는 그 카드의 `자료` 칸에 있다. 선생님이 책도 가지고 있는지는 이 목록으로 알 수 없다."]
    rest = [i for i in items if not i["card"]]
    for kind in dict.fromkeys(i["kind"] for i in rest):
        lines += ["", f"## {kind}", ""]
        for i in (x for x in rest if x["kind"] == kind):
            size = f" ({i['ext']}{', ' + str(i['slides']) + '장' if i['slides'] else ''})" if i["ext"] else ""
            note = f" — {i['note']}" if i["note"] else ""
            lines.append(f"- {i['title']}{size}{note}" + (f" · `{i['path']}`" if i["path"] else " · 파일 없음"))
    return "\n".join(lines) + "\n"


def render_csv(items: list[dict]) -> str:
    keys = ["title", "kind", "owned", "by", "grade", "story", "memo", "use", "topics", "subjects", "ext", "slides", "mb", "path"]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=keys, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for i in items:
        writer.writerow({**i, "owned": "예" if i["owned"] else "", "topics": ", ".join(i["topics"]), "subjects": ", ".join(i["subjects"])})
    return out.getvalue()


def write_if_changed(path: Path, text: str, *, bom: bool = False, dry: bool = False) -> bool:
    old = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n") if path.exists() else None
    if old == text:
        return False
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8-sig" if bom else "utf-8", newline="\n")
    return True


def sync(root: Path, vault: Path, dry: bool = False) -> list[dict]:
    html_path = root / "그림책_목록.html"
    html = html_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    m = DATA_RE.search(html)
    if not m:
        raise SystemExit("그림책_목록.html 에서 목록 데이터를 찾지 못했습니다")
    if not (vault / "40_자료" / "그림책").is_dir():
        raise SystemExit(f"볼트에서 책 카드를 찾지 못했습니다: {vault}")
    items = build_items(root, vault, json.loads(m.group(1)))
    if not any(i["card"] for i in items):
        raise SystemExit("책 카드가 하나도 없어 멈춥니다(볼트를 내려받았는지 확인)")
    data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    outputs = [(html_path, html[:m.start()] + f"const DATA = {data};" + html[m.end():], True),
               (root / "그림책_목록.csv", render_csv(items), True),
               (root / "그림책_색인.md", render_index(items), False),
               (vault / "40_자료" / "수업자료 목록.md", render_materials(items), False)]
    for path, text, bom in outputs:
        changed = write_if_changed(path, text, bom=bom, dry=dry)
        print(f"  {'(미리보기) ' if dry else ''}{'바뀜' if changed else '그대로'}: {path.name}")
    print(f"카드 {sum(bool(i['card']) for i in items)}권 · 카드 없는 자료 {sum(not i['card'] for i in items)}건 · 모두 {len(items)}건")
    return items


def main() -> None:
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="볼트 책 카드와 원드라이브 수업 자료로 그림책 목록을 새로 만든다")
    parser.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 무엇이 바뀌는지만 본다")
    parser.add_argument("--library", type=Path, help="그림책과 서재 폴더")
    parser.add_argument("--vault", type=Path, help="옵시디언 볼트 폴더")
    args = parser.parse_args()
    sync(args.library or library_root(), args.vault or vault_root(), args.dry_run)


if __name__ == "__main__":
    main()
