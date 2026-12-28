"""형식에 맞춘 마크다운을 한 장짜리 HTML로 만든다. 표준 라이브러리만 사용한다."""
from __future__ import annotations

import argparse
import datetime as dt
import html
import re
import subprocess
import sys
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, load_env

KINDS = {"흐름": "flow", "숫자": "number", "막대": "bars", "표": "table", "고르기": "choices"}
LEGEND = {"사람": "색을 채운 칸은 사람", "AI": "테두리 칸은 AI", "빈곳": "점선 칸은 비어 있는 곳"}
ITEM = re.compile(r"^\s*(?:[-*•]\s+|\d+\.\s+)(.*?)\s*$")
NUM = re.compile(r"^([0-9][0-9,]*(?:\.[0-9]+)?)([^\d\s.,-]{0,6})$")   # 4.2 · 1,234 · 35% · 4.2시간
ROW = re.compile(r"^\s*\|")
LABEL = re.compile(r"(?i)^\s*(?:markdown|md|복사|코드 복사|copy code)\s*$")   # 웹 AI 답을 읽어 올 때 코드 상자 이름이 따라온다


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def inline(s: str) -> str:
    """작은 마크다운 인라인 문법. 모든 원문은 HTML escape 뒤 제한적으로 복구한다."""
    s = esc(s)
    # 링크 주소는 escape 전 원문에서 검사해 http(s)만 허용한다.
    pat = re.compile(r"\[([^\]]+)\]\(([^\s)]+)\)")
    def link(m):
        label, raw = m.group(1), html.unescape(m.group(2))
        if urlsplit(raw).scheme.lower() not in ("http", "https"):
            return label
        return f'<a href="{esc(raw)}" rel="noopener noreferrer">{label}</a>'
    s = pat.sub(link, s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return s


def split_item(s: str) -> tuple[str, str]:
    return tuple(x.strip() for x in s.split("|", 1)) if "|" in s else (s.strip(), "")


def parse(md: str):
    md = md.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    # 형식 글이 코드 울타리로 싸여 있으면 울타리만 벗긴다. 앞뒤 인사말은 남긴다.
    fenced = re.search(r"(?m)^\s*```[ \t]*(?:markdown|md)?[ \t]*\n(?=\s*# )", md)
    if fenced:
        rest = md[fenced.end():]
        close = list(re.finditer(r"(?m)^\s*```\s*$", rest))
        if close:   # 안쪽에 코드 상자가 있을 수 있어 마지막 것
            rest = rest[:close[-1].start()] + rest[close[-1].end():]
        md = md[:fenced.start()] + "\n" + rest
    lines = md.splitlines()
    first = next((i for i, x in enumerate(lines) if x.startswith("# ")), 0)
    lines = [x for i, x in enumerate(lines) if not (i < first and LABEL.match(x))]
    title = ""
    for i, line in enumerate(lines):
        if line.startswith("# "):
            title = line[2:].strip(); del lines[i]; break
    if not title:
        title = next((x.strip() for x in lines if x.strip()), "")
        if title: lines.remove(next(x for x in lines if x.strip()))
    if not title:
        raise ValueError("빈 글입니다.")
    sections = []
    for line in lines:
        h = re.match(r"^(#{2,3})\s+(.+?)\s*$", line)
        if h:
            sections.append({"title": h.group(2), "level": len(h.group(1)), "lines": []})
        elif sections:
            sections[-1]["lines"].append(line)
        else:
            if not sections: sections.append({"title": "", "level": 0, "lines": []})
            sections[-1]["lines"].append(line)
    return title, sections


def section_kind(title: str):
    m = re.match(r"^\s*(흐름|숫자|막대|표|고르기)\s*(?:[:：]\s*(.*))?$", title)
    return (m.group(1), m.group(2) or m.group(1)) if m else (None, title)


def table_html(rows_text) -> str:
    rows = [[c.strip() for c in re.sub(r"^\||\|$", "", row.strip()).split("|")] for row in rows_text]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", x) for x in r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)   # 머리글보다 칸이 많아도 버리지 않는다
    heads, *data = [r + [""] * (width - len(r)) for r in rows]
    out = ['<div class="tablewrap"><table><thead><tr>' + "".join(f"<th>{inline(x)}</th>" for x in heads) + "</tr></thead><tbody>"]
    for row in data:
        cells = []
        for i, x in enumerate(row):
            name = f' data-l="{esc(heads[i])}"' if i and heads[i] and x else ""
            cells.append(f"<td{name}>{status(inline(x))}</td>")
        out.append("<tr>" + "".join(cells) + "</tr>")
    return "".join(out) + "</tbody></table></div>"


def paragraphs(lines):
    out, buf, i = [], [], 0
    def flush():
        if buf:
            out.append("<p>" + inline(" ".join(x.strip() for x in buf)) + "</p>"); buf.clear()
    def take(test):
        nonlocal i
        start = i
        while i < len(lines) and test(lines[i]): i += 1
        return lines[start:i]
    while i < len(lines):
        line = lines[i]
        if re.match(r"^\s*```", line):
            flush(); i += 1
            code = take(lambda x: not re.match(r"^\s*```", x)); i += 1
            out.append("<pre>" + esc("\n".join(code)) + "</pre>")
        elif ROW.match(line):
            flush(); out.append(table_html(take(ROW.match)))
        elif ITEM.match(line):
            flush(); tag = "ol" if re.match(r"^\s*\d", line) else "ul"
            start = f' start="{int(re.match(r"[0-9]+", line.strip())[0])}"' if tag == "ol" else ""
            same = take(lambda x: ITEM.match(x) and bool(re.match(r"^\s*\d", x)) == (tag == "ol"))
            out.append(f"<{tag}{start}>" + "".join(f"<li>{inline(ITEM.match(x)[1])}</li>" for x in same) + f"</{tag}>")
        else:
            if not line.strip() or re.fullmatch(r"\s*(?:-{3,}|\*{3,})\s*", line): flush()
            elif m := re.match(r"^\s*#{1,6}\s+(.+)$", line): flush(); out.append(f"<h3>{inline(m[1])}</h3>")
            else: buf.append(line)
            i += 1
    flush()
    return "\n".join(out)


def render_section(sec, warnings):
    title, lines = sec["title"], sec["lines"]
    kind, label = section_kind(title)
    items = [m.group(1) for line in lines if (m := ITEM.match(line))]
    # 그림에 안 쓰인 줄은 모두 아래에 글로 남긴다
    content_lines = [x for x in lines if not (ROW.match(x) if kind == "표" else ITEM.match(x))]
    if not kind:
        tag = "h2" if sec["level"] == 2 else "h3"
        return f"<{tag}>{inline(title)}</{tag}>\n{paragraphs(lines)}"
    reason = None
    parsed = [split_item(x) for x in items]
    if kind != "표" and not items: reason = "항목이 없습니다"
    if kind == "흐름" and not (1 <= len(items) <= 8): reason = "칸 수가 1~8개가 아닙니다"
    if kind == "막대":
        vals = [NUM.fullmatch(v.replace(" ", "")) for _, v in parsed]
        if not items or any(not v for v in vals): reason = "막대 값이 숫자가 아닙니다"
        elif len({v.group(2) for v in vals if v.group(2)}) > 1 or ("%" in {v.group(2) for v in vals} and "" in {v.group(2) for v in vals}): reason = "막대 단위가 섞여 있습니다"
    if kind == "표":
        rows = [x for x in lines if x.strip().startswith("|")]
        if len(rows) < 2: reason = "표 머리글이나 자료 행이 없습니다"
    if reason:
        warnings.append(f"주의: '{title}' 절을 글로 보여 줌 — {reason}")
        tag = "h2" if sec["level"] == 2 else "h3"
        return f"<{tag}>{inline(title)}</{tag}>\n{paragraphs(lines)}"
    out = [f"<h2>{inline(label)}</h2>"]
    if kind == "흐름":
        cells = []
        for a, b in parsed:
            mark = ""
            mm = re.match(r"^\[(사람|AI|빈곳)\]\s*", a)
            if mm: mark, a = mm.group(1), a[mm.end():]
            cls = {"사람": " me", "빈곳": " hole"}.get(mark, "")
            cells.append(f'<div class="{cls.strip()}"><b>{inline(a)}</b>{inline(b)}'
                         + "</div>")
        out.append('<div class="flow" style="--n:' + str(min(5, len(cells))) + '">' + "".join(cells) + "</div>")
        shown = [x for x in ("사람", "AI", "빈곳") if any(re.match(r"^\["+x+r"\]", a) for a, _ in parsed)]
        if shown: out.append('<p class="sub">' + ", ".join(LEGEND[x] for x in shown) + ".</p>")
    elif kind == "숫자":
        out.append('<div class="number">' + "".join(f'<div><b>{inline(v)}</b><span>{inline(k)}</span></div>' for k,v in parsed) + "</div>")
    elif kind == "막대":
        vals = [float(NUM.fullmatch(v.replace(" ", "")).group(1).replace(",", "")) for _,v in parsed]
        perc = all("%" in v for _,v in parsed)
        maximum = 100 if perc else max(vals) or 1
        out.append('<div class="bars">' + "".join(f'<div class="barrow"><span>{inline(k)}</span><div class="track"><i style="width:{min(100,n/maximum*100):.3f}%"></i></div><b>{inline(v)}</b></div>' for (k,v),n in zip(parsed,vals)) + "</div>")
    elif kind == "표":
        out.append(table_html([x for x in lines if ROW.match(x)]))
    elif kind == "고르기":
        cards = []
        for i, (a, b) in enumerate(parsed, 1):
            a, hits = re.subn(r"\s*\(추천\)\s*", " ", a)
            cards.append(f'<li><b><span>{i}.</span> <em>{inline(a.strip())}</em></b>' + '<div>' + ('<span class="recommend">추천</span> ' if hits else "")
                         + inline(b) + f'</div><button type="button" data-choice="{i}">이걸로 답하기</button></li>')
        out.append('<ol class="choices">' + "".join(cards) + "</ol>")
        out.append('<input class="copy-fallback" aria-label="복사할 문장" readonly>')
    if any(x.strip() for x in content_lines): out.append(paragraphs(content_lines))
    return "\n".join(out)


def status(s):
    t = re.sub("<[^>]*>", "", s).strip().lower()
    cls = "ok" if t in ("있음", "됨", "끝", "완료") else "bad" if t in ("없음", "안 됨", "막힘", "실패") else "pending" if t in ("일부", "진행 중", "대기") else ""
    return f'<strong class="{cls}">{s}</strong>' if cls else s


CSS = '''<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#0d1416);--ink:light-dark(#14161a,#e9eef0);--sub:light-dark(#50585f,#a9b4b9);--teal:light-dark(#0b5d63,#5cc3ca);--on:light-dark(#fff,#0d1416);--rule:light-dark(#cfd5d8,#33424a);--gap:light-dark(#b3261e,#ff9d92)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 "Noto Sans KR","Malgun Gothic",sans-serif;overflow-x:clip;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:1120px;margin:auto;padding:clamp(24px,4vw,56px) max(16px,4vw)}h1,h2{font-family:"Noto Serif KR","Batang",serif;font-weight:600;line-height:1.2;text-wrap:balance}
h1{font-size:clamp(30px,5vw,46px);margin:0 0 14px}h2{font-size:clamp(23px,3vw,30px);margin:48px 0 8px}h3{font-size:16px;margin:24px 0 0}p{max-width:44em;margin:0 0 12px}a{color:var(--teal);text-underline-offset:3px}.sub{color:var(--sub);font-size:15px}
.flow{display:grid;grid-template-columns:repeat(var(--n,5),minmax(0,1fr));gap:6px;margin:10px 0 6px}.flow b{display:block;font-size:17px}.flow div{padding:14px 12px;border:2px solid var(--teal);font-size:14px;line-height:1.5}.flow .me{background:var(--teal);color:var(--on)}.flow .hole{border:2px dashed var(--gap)}
pre{overflow-x:auto;padding:12px;border:1px solid var(--rule);font-size:14px;white-space:pre-wrap}ul,ol{max-width:44em;padding-left:1.4em;margin:0 0 12px}footer{margin-top:48px;color:var(--sub);font-size:14px}
.number{display:flex;gap:12px;flex-wrap:wrap}.number div{border-left:3px solid var(--teal);padding:8px 14px}.number b{display:block;font-size:28px;color:var(--teal)}.number span{color:var(--sub)}.bars{display:grid;gap:10px;margin:12px 0}.barrow{display:grid;grid-template-columns:minmax(0,10em) minmax(0,1fr) 5em;gap:12px;align-items:center}.track{height:12px;background:var(--rule);border-radius:8px;overflow:hidden}.track i{display:block;height:100%;background:var(--teal)}
table{width:100%;border-collapse:collapse;margin-top:14px;font-size:15px}th{text-align:start;font-weight:500;color:var(--sub);font-size:14px}th,td{padding:11px 12px 11px 0;border-bottom:1px solid var(--rule);vertical-align:top}.ok{color:var(--teal)}.bad{color:var(--gap)}.pending{color:var(--ink)}
.choices em{font-style:normal}.choices{max-width:none;padding:0;margin:18px 0;list-style:none;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:28px}.choices li{display:flex;flex-direction:column;align-items:flex-start;border-top:3px solid var(--teal);padding-top:12px}.choices li>div{padding-bottom:14px}.choices b{display:block;font-size:19px;line-height:1.35;margin-bottom:8px}.recommend{display:inline-block;color:var(--teal);font-weight:700;margin:0 0 8px}.choices button{margin-top:auto;padding:8px 12px;border:1px solid var(--teal);background:transparent;color:var(--teal);font:inherit;cursor:pointer}.copy-fallback{position:absolute;left:-9999px}
code{font-family:Consolas,"Noto Sans KR","Malgun Gothic",monospace;background:var(--rule);padding:0 3px}@media(max-width:760px){.flow{grid-template-columns:1fr}.flow div{padding:10px 12px}.choices{grid-template-columns:1fr}.tablewrap{width:100%}thead{display:none}table,tbody,tr,td{display:block;width:100%}tr{padding:12px 0;border-bottom:1px solid var(--rule)}td{border:0;padding:2px 0}td[data-l]::before{content:attr(data-l) ": ";font-weight:700;color:var(--sub)}.barrow{grid-template-columns:minmax(0,6em) minmax(0,1fr) 4em}}
</style>'''


def build(md: str, today=None):
    title, sections = parse(md); warnings = []
    body = ["<h1>" + inline(title) + "</h1>"]
    for sec in sections:
        if sec["title"]: body.append(render_section(sec, warnings))
        else: body.append(paragraphs(sec["lines"]))
    date = (today or dt.datetime.now().astimezone()).strftime("%Y년 %m월 %d일")
    script = '''<script>document.querySelectorAll('[data-choice]').forEach(b=>b.addEventListener('click',async()=>{const li=b.closest('li'),title=li.querySelector('em').textContent.trim(),text=b.dataset.choice+'번 "'+title+'" 으로 하자';try{if(!navigator.clipboard)throw Error();await navigator.clipboard.writeText(text);b.textContent='복사됨'}catch(e){const i=document.querySelector('.copy-fallback');i.value=text;i.style.position='static';i.select()}}));</script>'''
    page = '<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(re.sub(r'[*`]', '', title))+'</title>'+CSS+'</head><body><main>'+"\n".join(body)+f'<footer>만든 날짜 · {esc(date)}</footer></main>{script}</body></html>'
    return page, warnings


def read_stdin():
    return decode(sys.stdin.buffer.read())


def decode(raw: bytes) -> str:
    try: return raw.decode("utf-8-sig")
    except UnicodeDecodeError: return raw.decode("cp949")


def clipboard_text():
    if sys.platform != "win32": raise ValueError("--clip은 Windows에서만 쓸 수 있습니다")
    cmd = ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-Clipboard -Raw"]
    p = subprocess.run(cmd, capture_output=True, check=True)
    return p.stdout.decode("utf-8-sig")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(); ap.add_argument("source", nargs="?"); ap.add_argument("--out"); ap.add_argument("--open", action="store_true"); ap.add_argument("--clip", action="store_true")
    args = ap.parse_args(argv)
    try:
        load_env()
        if args.clip: md = clipboard_text()
        elif args.source == "-": md = read_stdin()
        elif args.source: md = decode(Path(args.source).read_bytes())
        else: raise ValueError("글 파일을 지정하거나 --clip을 사용하세요.")
        if not md.strip(): raise ValueError("빈 글입니다.")
        page, warnings = build(md)
        for w in warnings: print(w, file=sys.stderr)
        if args.out: target = Path(args.out)
        else:
            safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", parse(md)[0])[:40].rstrip(" .") or "한 장"
            target = data_dir("util-onepage") / (dt.datetime.now().strftime("%Y-%m-%d %H%M%S") + " " + safe + ".html")
        target.parent.mkdir(parents=True, exist_ok=True); target.write_text(page, encoding="utf-8")
        if args.open: webbrowser.open(target.resolve().as_uri())
        print(target.resolve())
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        print(str(e), file=sys.stderr); return 1


if __name__ == "__main__": raise SystemExit(main())
