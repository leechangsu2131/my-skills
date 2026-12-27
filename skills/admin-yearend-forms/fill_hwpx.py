# -*- coding: utf-8 -*-
"""hwpx 서식의 표 칸·본문 줄을 '틀'대로 채운다. 서식 모양(글꼴·칸·테두리)은 그대로 두고 글만 바꾼다.

  python fill_hwpx.py cells 양식.hwpx                       # 표·칸 주소와 지금 글 보기(새 틀 만들 때)
  python fill_hwpx.py fill 양식.hwpx forms/틀.json 결과.hwpx [--answers 답.json]

틀.json:
  {"cells": {"표,행,열": "{성명}({성별})", ...},          # 표 번호는 cells 로 본 순서(0부터)
   "body":  {"본문에 있는 줄 그대로": "{성명} 넣은 줄"}}
- {키} 는 내정보.json(neis_me.py) → 답.json(선생님 답) 순으로 찾는다. '학년도별.2025.구분' 처럼 점으로 깊이.
- 못 찾은 키는 【키】로 남긴다(지어내지 않음). 칸 안 줄바꿈은 \\n.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import zipfile
import pathlib

from lxml import etree

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

SKILL = "admin-yearend-forms"
HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"


def q(tag: str) -> str:
    return "{%s}%s" % (HP, tag)


def sections(z: zipfile.ZipFile) -> list[str]:
    return sorted(n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n))


def para_text(p) -> str:
    return "".join(t.text or "" for t in p.iter(q("t")))


def set_cell(sub, text: str) -> None:
    """칸(subList) 글을 바꾼다. 첫 문단·첫 런 모양을 본떠 줄마다 문단을 만든다."""
    paras = sub.findall(q("p"))
    base = paras[0]
    for p in paras[1:]:
        sub.remove(p)
    for i, line in enumerate(text.split("\n")):
        p = base if i == 0 else copy.deepcopy(base)
        if i:
            sub.append(p)
        runs = p.findall(q("run"))
        for r in runs[1:]:
            p.remove(r)
        for t in runs[0].findall(q("t")):
            runs[0].remove(t)
        etree.SubElement(runs[0], q("t")).text = line
        for ls in p.findall(q("linesegarray")):  # 한글이 줄 나눔을 다시 계산하게(글이 길어지면 자간이 눌리는 문제)
            p.remove(ls)


def cell_text(tc) -> str:
    return " / ".join(para_text(p) for p in tc.find(q("subList")).findall(q("p"))).strip()


def cell_map(root) -> dict[str, object]:
    out = {}
    for ti, tbl in enumerate(root.iter(q("tbl"))):
        for tc in tbl.iter(q("tc")):
            if tc.getparent().getparent() is not tbl:  # 표 안 표는 따로 번호가 붙는다
                continue
            a = tc.find(q("cellAddr"))
            out[f"{ti},{a.get('rowAddr')},{a.get('colAddr')}"] = tc
    return out


def resolve(template: str, values: dict) -> str:
    def get(key: str):
        cur = values
        for part in key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return None
            cur = cur[part]
        return cur
    def sub(m):
        v = get(m.group(1))
        return f"【{m.group(1)}】" if v in (None, "") else str(v)
    return re.sub(r"\{([^{}]+)\}", sub, template)


def cmd_cells(path: str) -> None:
    z = zipfile.ZipFile(path)
    for name in sections(z):
        root = etree.fromstring(z.read(name))
        print(f"== {name}")
        for key, tc in cell_map(root).items():
            span = tc.find(q("cellSpan"))
            text = cell_text(tc)
            print(f"  {key:<9} {span.get('rowSpan')}x{span.get('colSpan')}  {text[:50]}")


def cmd_fill(src: str, form: str, out: str, answers: str | None) -> None:
    values: dict = {}
    me = data_dir(SKILL) / "내정보.json"
    if me.exists():
        values.update(json.loads(me.read_text(encoding="utf-8")))
    if answers:
        values.update(json.loads(pathlib.Path(answers).read_text(encoding="utf-8")))
    spec = json.loads(pathlib.Path(form).read_text(encoding="utf-8"))
    zin = zipfile.ZipFile(src)
    name = sections(zin)[0]
    root = etree.fromstring(zin.read(name))
    cells = cell_map(root)
    missing, left, changed = [], set(), []  # changed: 원래 글이 있던 자리 (자리, 앞, 뒤)
    for key, tmpl in spec.get("cells", {}).items():
        if key not in cells:
            missing.append(key)
            continue
        text = resolve(tmpl, values)
        left.update(re.findall(r"【([^】]+)】", text))
        before = cell_text(cells[key])
        set_cell(cells[key].find(q("subList")), text)
        after = cell_text(cells[key])
        if before and before != after:
            changed.append((key, before, after))
    for old, tmpl in spec.get("body", {}).items():
        for p in root.iter(q("p")):
            if p.getparent().tag == q("subList") or para_text(p).strip() != old.strip():
                continue
            ts = list(p.iter(q("t")))
            first = next(t for t in ts if (t.text or "").strip())
            text = resolve(tmpl, values)
            left.update(re.findall(r"【([^】]+)】", text))
            before = para_text(p).strip()
            first.text = text
            after = para_text(p).strip()
            if before != after:
                changed.append(("본문", before, after))
            for ls in p.findall(q("linesegarray")):
                p.remove(ls)
            break
        else:
            missing.append("body:" + old)
    data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(out, "w") as zo:
        for info in zin.infolist():
            b = data if info.filename == name else zin.read(info.filename)
            # mimetype 은 압축하지 않고 맨 앞에(한글이 hwpx 로 알아보는 조건)
            zo.writestr(info, b, compress_type=zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED)
    print(f"[저장] {out}")
    if changed:  # 화면에만 보인다(개인정보가 있을 수 있어 파일로 남기지 않음)
        print(f"원래 글이 있던 자리를 바꾼 것 {len(changed)}곳 (앞 → 뒤):")
        for where, before, after in changed:
            print(f"  {where}: {before} → {after}")
    if missing:
        print("틀에 있는데 서식에서 못 찾은 칸: " + ", ".join(missing))
    print("남은 【 】(선생님 몫): " + (", ".join(sorted(left)) or "없음"))


def main() -> None:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("cells")
    c.add_argument("hwpx")
    f = sp.add_parser("fill")
    f.add_argument("hwpx")
    f.add_argument("form")
    f.add_argument("out")
    f.add_argument("--answers")
    a = ap.parse_args()
    if a.cmd == "cells":
        cmd_cells(a.hwpx)
    else:
        cmd_fill(a.hwpx, a.form, a.out, a.answers)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
