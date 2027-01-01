"""주장 확인 도구: 영상 자막·화면 받기, 가격·경제 자료 받기, '이런 때 그 뒤에 어떻게 됐나' 세기.

  python claimcheck.py setup                                  최신 yt-dlp 를 데이터 폴더에 (영상 받기가 403 일 때)
  python claimcheck.py list <채널주소 | 검색어> [--grep 낱말|낱말]
  python claimcheck.py captions <결과폴더> <영상ID>...
  python claimcheck.py slides <결과폴더> <영상ID> 1:20 3:05 ...
  python claimcheck.py prices <파일.csv> ^GSPC ^VIX KRW=X ... [--start 1990-01-01]
  python claimcheck.py fred <폴더> QKRN628BIS ICSA ...
  python claimcheck.py after <파일.csv> --col ^GSPC --when "c <= peak(c)*0.9" --days 252
      식에서 쓰는 것: c(고른 열) · col('^VIX') · ma(x,200) · chg(x,252) · peak(x) · low(x,252)

  python claimcheck.py report <결과폴더> [PDF주소|파일] [--grep "낱말|낱말"]   보고서 받아 쪽 번호 붙은 글로, 필요한 쪽만 찾기

'-' 로 시작하는 영상 ID 는 '=' 없이 그대로 적어도 된다(예: captions 폴더 -- -i792cQ9j0w).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

ID = re.compile(r"[A-Za-z0-9_-]{11}")


def ytdlp(*args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    new = data_dir("personal-claim-check") / "ytdlp"
    if new.is_dir():
        env["PYTHONPATH"] = str(new)
    return subprocess.run([sys.executable, "-m", "yt_dlp", "--js-runtimes", "node", "--no-warnings", "--no-progress", *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=timeout)


def check_id(v: str) -> str:
    if not ID.fullmatch(v):
        sys.exit(f"영상 ID 모양이 아님: {v}")
    return v


def json3_to_text(events: list[dict]) -> str:
    """자막 조각을 '[분] 글' 문단으로 잇는다."""
    out, cur = [], -1
    for e in events:
        s = "".join(x.get("utf8", "") for x in e.get("segs", [])).replace("\n", " ").strip()
        if not s:
            continue
        m = e.get("tStartMs", 0) // 60000
        if m != cur:
            out.append(f"\n[{m}] ")
            cur = m
        out.append(s + " ")
    return "".join(out).strip() + "\n" if out else ""


def cmd_setup(a) -> int:
    to = data_dir("personal-claim-check") / "ytdlp"
    return subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "--pre", "--target", str(to), "yt-dlp[default]"]).returncode


def cmd_list(a) -> int:
    url = a.what if a.what.startswith("http") else f"ytsearch25:{a.what}"
    r = ytdlp("--flat-playlist", "--extractor-args", "youtubetab:approximate_date", "--print",
              "%(id)s|%(upload_date)s|%(duration_string)s|%(channel)s|%(title)s", "--", url)
    rows = [x for x in r.stdout.splitlines() if not a.grep or re.search(a.grep, x)]
    print("\n".join(rows))
    print(f"({len(rows)}편. 날짜는 어림값 — 정확한 날짜는 captions 가 알려 줌)", file=sys.stderr)
    if not r.stdout:
        print(r.stderr[-500:], file=sys.stderr)
    return 0 if r.stdout else 1


def cmd_captions(a) -> int:
    out, bad = Path(a.out), 0
    (out / "captions").mkdir(parents=True, exist_ok=True)
    for v in map(check_id, a.ids):
        r = ytdlp("--skip-download", "--write-info-json", "--write-subs", "--write-auto-subs", "--sub-langs", a.lang, "--sub-format", "json3",
                  "-o", str(out / "captions" / "%(id)s.%(ext)s"), f"https://www.youtube.com/watch?v={v}")
        info, cap = out / "captions" / f"{v}.info.json", out / "captions" / f"{v}.{a.lang}.json3"
        if not (info.is_file() and cap.is_file()):
            bad += 1
            print(f"✗ {v} 자막 없음: {(r.stderr or r.stdout)[-200:].strip()}")
            continue
        text = json3_to_text(json.loads(cap.read_text(encoding="utf-8")).get("events", []))
        (out / f"{v}.txt").write_text(text, encoding="utf-8")
        i = json.loads(info.read_text(encoding="utf-8"))
        print(f"✓ {i.get('upload_date')} {v} {i.get('duration_string')} {len(text)}자 {i.get('title')}")
    return 1 if bad else 0


def cmd_slides(a) -> int:
    import cv2
    import numpy as np
    v, out = check_id(a.id), Path(a.out)
    for d in ("video", "slides"):
        (out / d).mkdir(parents=True, exist_ok=True)
    mp4 = out / "video" / f"{v}.mp4"
    if not mp4.is_file():
        r = ytdlp("-f", "bv*[height<=720][ext=mp4]/bv*[height<=720]", "-o", str(mp4), f"https://www.youtube.com/watch?v={v}", timeout=600)
        if not mp4.is_file():
            print("✗ 영상을 못 받음(403 이면 setup 을 먼저):", r.stderr[-300:])
            return 1
    cap, frames = cv2.VideoCapture(str(mp4)), []
    for t in a.times:
        m, s = t.split(":")
        cap.set(cv2.CAP_PROP_POS_MSEC, (int(m) * 60 + int(s)) * 1000)
        ok, f = cap.read()
        if not ok:
            print("화면 없음", t)
            continue
        cv2.putText(f, t, (5, 25), 0, .8, (0, 0, 255), 2)
        frames.append((t, f))
    for n in range(0, len(frames), 4):
        group = frames[n:n + 4]
        b = [f for _, f in group] + [np.zeros_like(frames[0][1])] * (4 - len(group))
        p = out / "slides" / f"{v}_{group[0][0].replace(':', '-')}.jpg"  # 못 읽은 시각이 있어도 첫 화면의 시각
        p.write_bytes(cv2.imencode(".jpg", np.vstack([np.hstack(b[:2]), np.hstack(b[2:])]), [1, 90])[1].tobytes())
        print(p)
    return 0 if frames else 1


def cmd_prices(a) -> int:
    import yfinance as yf
    d = yf.download(a.tickers, start=a.start, auto_adjust=True, progress=False)["Close"]
    d = d[[t for t in a.tickers if t in d]].dropna(how="all")
    d.index = d.index.tz_localize(None)
    d.to_csv(a.csv)
    for t in a.tickers:
        s = d[t].dropna() if t in d else []
        print(f"{'✓' if len(s) else '✗'} {t}", f"{s.index[0].date()}~{s.index[-1].date()} {len(s)}일" if len(s) else "자료 없음")
    return 0 if all(t in d and d[t].notna().any() for t in a.tickers) else 1


def cmd_fred(a) -> int:
    Path(a.out).mkdir(parents=True, exist_ok=True)
    bad = 0
    for s in a.series:
        if not re.fullmatch(r"[A-Z0-9]+", s):
            sys.exit(f"FRED 이름 모양이 아님: {s}")
        try:
            b = urllib.request.urlopen(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", timeout=60).read()
        except OSError as e:
            bad += 1
            print("✗", s, e)
            continue
        (Path(a.out) / f"{s}.csv").write_bytes(b)
        rows = b.decode().split()
        print("✓", s, rows[1], "~", rows[-1])
    return 1 if bad else 0


def count_after(frame, col: str, when: str, days: int, gap: int):
    """조건이 켜진 날 뒤 days 거래일의 수익을, 아무 날이나 산 것과 견준다. gap 안에 다시 켜진 것은 한 번으로 묶는다."""
    import pandas as pd
    c = frame[col].dropna()
    env = {"c": c, "col": lambda n: frame[n].ffill().reindex(c.index), "ma": lambda x, n: x.rolling(n).mean(),  # 그날까지의 가장 최근 값
           "chg": lambda x, n: x / x.shift(n) - 1, "peak": lambda x: x.cummax(), "low": lambda x, n: x.rolling(n).min()}
    on = pd.Series(eval(when, {"__builtins__": {}}, env), index=c.index).fillna(False).astype(bool)  # noqa: S307 — 본인이 적은 식
    fwd = (c.shift(-days) / c - 1) * 100
    # 그 뒤 days 안에 더 빠진 폭(산 날 다음 날부터)
    worst = (c[::-1].rolling(days, min_periods=1).min()[::-1].shift(-1) / c - 1).clip(upper=0) * 100
    first, last = [], None
    for i, flag in enumerate(on.to_numpy()):
        if flag:
            if last is None or i - last > gap:
                first.append(c.index[i])
            last = i
    return on, fwd, worst, first


def cmd_after(a) -> int:
    import pandas as pd
    f = pd.read_csv(a.csv, index_col=0, parse_dates=True)
    on, fwd, worst, first = count_after(f, a.col, a.when, a.days, a.gap)
    base, hit = fwd.dropna(), fwd[on].dropna()
    done = [d for d in first if pd.notna(fwd[d])]
    print(f"조건이 켜진 날 {int(on.sum())}일, 묶으면 {len(first)}번 (그중 {a.days}거래일이 지난 것 {len(done)}번)")
    show = lambda n, z: print(f"  {n}: 평균 {z.mean():+.1f}%  가운데 {z.median():+.1f}%  오른 비율 {(z > 0).mean() * 100:.0f}%") if len(z) else print(f"  {n}: 없음")
    show("아무 날이나", base)
    show("켜진 모든 날", hit)
    show("처음 켜진 날만", fwd[done])
    for d in first[-a.show:]:
        print(f"    {d.date()}  뒤 {'아직' if pd.isna(fwd[d]) else format(fwd[d], '+.1f') + '%'}  그사이 더 빠진 폭 {'-' if pd.isna(worst[d]) else format(worst[d], '.1f') + '%'}")
    if len(done) < 10:
        print("  ⚠ 열 번이 안 됨 — '늘 그렇다'고 적지 말 것")
    return 0


def pdf_pages(pdf: Path) -> list[str]:
    """한 쪽씩 뽑는다. 통째로 뽑아 \\f 로 나누면 글자 속 \\f 까지 쪽으로 세어 번호가 밀린다(167쪽이 254쪽으로)."""
    from pypdf import PdfReader   # 쪽수만 센다. pdftotext 는 없는 쪽을 달라 해도 오류를 안 낸다

    def one(i):
        r = subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", "-f", str(i), "-l", str(i), str(pdf), "-"], capture_output=True, timeout=60, check=True)
        return r.stdout.decode("utf-8", "replace").replace("\f", " ")
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, range(1, len(PdfReader(pdf).pages) + 1)))


def mark_pages(pages: list[str]) -> str:
    return "".join(f"=== p{i}\n{t.rstrip()}\n" for i, t in enumerate(pages, 1))


def find_in_pages(text: str, pattern: str) -> list[tuple[int, str]]:
    hits, page = [], 0
    for line in text.splitlines():
        m = re.fullmatch(r"=== p(\d+)", line)
        if m:
            page = int(m[1])
        elif re.search(pattern, line, re.I):
            hits.append((page, re.sub(r"\s+", " ", line).strip()))
    return hits


def cmd_report(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pdf, txt = out / "원문.pdf", out / "원문.txt"
    if a.src:
        if re.match(r"https?://", a.src):
            req = urllib.request.Request(a.src, headers={"User-Agent": "research-client/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
        else:
            data = Path(a.src).read_bytes()
        if not data.startswith(b"%PDF"):
            print("PDF 가 아닙니다(로그인 화면이나 안내 쪽일 수 있음). 저장하지 않았습니다.")
            return 1
        pdf.write_bytes(data)
        txt.write_text(mark_pages(pdf_pages(pdf)), encoding="utf-8")
    text = txt.read_text(encoding="utf-8")
    print(f"{text.count('=== p')}쪽, {len(text):,}자 → {txt}")
    for page, line in find_in_pages(text, r"confidential|do not (forward|distribute|copy)|대외비|무단 (전재|배포)")[:3]:
        print(f"  ⚠ 배포 제한 표시 p{page}: {line[:110]}")
    for page, line in find_in_pages(text, a.grep)[: a.show] if a.grep else []:
        print(f"  p{page}: {line[:150]}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("setup").set_defaults(f=cmd_setup)
    q = s.add_parser("list"); q.add_argument("what"); q.add_argument("--grep"); q.set_defaults(f=cmd_list)
    q = s.add_parser("captions"); q.add_argument("--lang", default="ko"); q.add_argument("out"); q.add_argument("ids", nargs="+"); q.set_defaults(f=cmd_captions)
    q = s.add_parser("slides"); q.add_argument("out"); q.add_argument("id"); q.add_argument("times", nargs="+"); q.set_defaults(f=cmd_slides)
    q = s.add_parser("prices"); q.add_argument("--start", default="1990-01-01"); q.add_argument("csv"); q.add_argument("tickers", nargs="+"); q.set_defaults(f=cmd_prices)
    q = s.add_parser("fred"); q.add_argument("out"); q.add_argument("series", nargs="+"); q.set_defaults(f=cmd_fred)
    q = s.add_parser("after"); q.add_argument("csv"); q.add_argument("--col", required=True); q.add_argument("--when", required=True)
    q.add_argument("--days", type=int, default=252); q.add_argument("--gap", type=int, default=126); q.add_argument("--show", type=int, default=15); q.set_defaults(f=cmd_after)
    q = s.add_parser("report"); q.add_argument("out"); q.add_argument("src", nargs="?"); q.add_argument("--grep"); q.add_argument("--show", type=int, default=40); q.set_defaults(f=cmd_report)
    a = p.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
