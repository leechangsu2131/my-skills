"""Collect public reports only from sites whose robots rules allow it."""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills" / "_shared"))
from skill_env import data_dir  # noqa: E402

OUT = data_dir("personal-claim-check", "공개보고서")
UA = "OpenReports/1.0 (personal public-report reader)"
FIELDS = ["source", "date", "title", "url", "pdf_url", "status", "attachment"]
CUTOFF_DAYS = 30
PAUSE = 2.0

# RSS URLs are published by BOK. The website's robots.txt allows /portal/.
RSS = {
    "한국은행 금융안정": "https://www.bok.or.kr/portal/bbs/P0000593/news.rss?menuNo=200769",
    "한국은행 경제전망": "https://www.bok.or.kr/portal/bbs/P0002359/news.rss?menuNo=200443",
    "한국은행 통화신용정책": "https://www.bok.or.kr/portal/bbs/B0000156/news.rss?menuNo=200754",
    "한국은행 조사연구": "https://www.bok.or.kr/portal/bbs/B0000232/news.rss?menuNo=200725",
}
LISTS = {
    "KDI": "https://www.kdi.re.kr/research/reportList",
    "자본시장연구원": "https://www.kcmi.re.kr/report/report_list",
}
TOSS_LIST = "https://corp.tossinvest.com/ko/investment-info"
TOSS_HOSTS = {"corp.tossinvest.com", "home-files.tossinvest.com"}
TELEGRAM_CHANNELS = {
    "meritz_research": "메리츠증권",
    "shsmallcap": "신한투자증권",
    "shinhan_park": "신한투자증권",
    "shinhanconsumer": "신한투자증권",
    "thetransport": "한국투자증권",
    "kmj_retailcosmetics": "한국투자증권",
    "KISemicon": "한국투자증권",
    "enc210406": "한국투자증권",
    "mk81_koreainvestment": "한국투자증권",
    "s_esthermobility": "삼성증권",
    "jw_tech": "삼성증권",
    "eqmirae": "미래에셋증권",
    "bioksm": "미래에셋증권",
    "ehdwl": "미래에셋증권",
    "semirae": "미래에셋증권",
    "KB_EPC_MJ": "KB증권",
}
BROKER_HOSTS = {
    "home.imeritz.com", "bbs2.shinhansec.com", "research.koreainvestment.com",
    "samsungpop.com", "img.securities.miraeasset.com", "rcv.kbsec.com",
}
MANUAL = {
    "국제금융센터": "robots.txt 가 정해 둔 검색 로봇 말고는 막음. 손으로 보기",
    "한경 컨센서스": "robots.txt Disallow: /. 자동 수집 금지",
    "네이버페이 증권": "robots.txt Disallow: /. 자동 수집 금지",
    "미래에셋증권": "목록이 JavaScript로 열림. PDF 주소 자동 확인이 필요해 손으로 보기",
    "금융연구원": "무료 개인회원 로그인 필요. 로그인하지 않고 손으로 보기",
}
NO_AUTO_PDF = {"한국은행 금융안정", "한국은행 경제전망", "한국은행 통화신용정책", "한국은행 조사연구"}


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA})
    return s


def _day(text: str) -> str:
    m = re.search(r"(20\d{2})[.\-/년 ]\s*(\d{1,2})[.\-/월 ]\s*(\d{1,2})", text)
    if not m:
        return ""
    try:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    except ValueError:
        return ""


def _pdf_link(soup: BeautifulSoup, base: str) -> str:
    for a in soup.select("a[href]"):
        href = urljoin(base, a.get("href", ""))
        label = " ".join(a.get_text(" ", strip=True).split())
        if urlparse(href).path.lower().endswith(".pdf") or re.search(r"첨부|다운로드|원문", label, re.I):
            if urlparse(href).scheme in {"http", "https"}:
                return href
    for button in soup.select("button[onclick]"):
        code = button.get("onclick", "")
        match = re.search(r"location\.href\s*=\s*['\"]([^'\"]+)['\"]", code)
        if match:
            return urljoin(base, match.group(1))
    return ""


def read_rss(name: str, url: str, session: requests.Session) -> list[dict]:
    response = session.get(url, timeout=30)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    rows = []
    for node in root.findall(".//item"):
        title = (node.findtext("title") or "").strip()
        link = (node.findtext("link") or "").strip()
        pub = node.findtext("pubDate") or ""
        try:
            day = datetime.strptime(pub[:25], "%a, %d %b %Y %H:%M:%S").date().isoformat()
        except ValueError:
            day = _day(pub)
        if title and link:
            rows.append({"source": name, "date": day, "title": title, "url": link, "pdf_url": "", "status": "목록"})
    return rows


def read_list(name: str, url: str, session: requests.Session) -> list[dict]:
    response = session.get(url, timeout=30)
    response.raise_for_status()
    soup = BeautifulSoup(response.content, "html.parser")
    if name == "자본시장연구원":
        rows = []
        for card in soup.select(".sign_guide"):
            title = card.select_one(".rpt_title strong")
            day_node = card.select_one(".rpt_title span")
            link = card.find_next("a", onclick=True)
            if not title or not day_node or not link:
                continue
            report_id = re.search(r"viewpage\((\d+)", link.get("onclick", ""))
            if not report_id:
                continue
            rows.append({"source": name, "date": _day(day_node.get_text(" ", strip=True)),
                         "title": title.get_text(" ", strip=True),
                         "url": urljoin(url, "/report/report_view?report_no=" + report_id[1]),
                         "pdf_url": "", "status": "목록"})
        return rows
    rows = []
    for a in soup.select("a[href]"):
        title_node = a.select_one(".rpt_tit strong") or a.select_one("strong")
        title = " ".join((title_node.get_text(" ", strip=True) if title_node else a.get_text(" ", strip=True)).split())
        if len(title) < 8 or title in {"자본시장연구원 Korea Capital Market Institute"}:
            continue
        href = urljoin(response.url, a.get("href", ""))
        if urlparse(href).hostname != urlparse(response.url).hostname:
            continue
        if name == "KDI" and not re.search(r"/research/(?:reportView|focusView|jep)", urlparse(href).path):
            continue
        row = a.find_parent(["li", "tr", "article", "div"])
        context = " ".join(row.get_text(" ", strip=True).split()) if row else title
        day = _day(context)
        # Exclude navigation and undated links; listing pages expose dates beside report titles.
        if not day:
            continue
        rows.append({"source": name, "date": day, "title": title, "url": href, "pdf_url": "", "status": "목록"})
    unique = {}
    for row in rows:
        unique.setdefault(row["url"], row)
    return list(unique.values())


def collect(days: int = CUTOFF_DAYS) -> tuple[list[dict], dict[str, str]]:
    session = _session()
    rows: list[dict] = []
    states: dict[str, str] = {name: reason for name, reason in MANUAL.items()}
    sources = list(RSS.items()) + list(LISTS.items()) + [("토스증권", TOSS_LIST)]
    for index, (name, url) in enumerate(sources):
        try:
            if name.startswith("한국은행"):
                got = read_rss(name, url, session)
            elif name == "토스증권":
                got = read_toss(url, session)
            else:
                got = read_list(name, url, session)
            rows.extend(got)
            states[name] = f"목록 {len(got)}건 읽음"
        except Exception as exc:  # One source must not stop the others.
            states[name] = f"막힘: {type(exc).__name__}: {exc}"
        if index + 1 < len(sources):
            time.sleep(PAUSE)
    for channel, broker in TELEGRAM_CHANNELS.items():
        name = f"텔레그램 {broker} @{channel}"
        try:
            got = read_telegram(channel, broker, session)
            rows.extend(got)
            states[name] = f"글 {len(got)}건 읽음 (리서치 글만)"
        except Exception as exc:
            states[name] = f"막힘: {type(exc).__name__}: {exc}"
        time.sleep(PAUSE)
    cutoff = date.today() - timedelta(days=days - 1)
    kept = [r for r in rows if r["date"] and date.fromisoformat(r["date"]) >= cutoff]
    return kept, states


def read_toss(url: str, session: requests.Session) -> list[dict]:
    """Read report entries exposed in the public corporate-site HTML only."""
    response = session.get(url, timeout=30)
    response.raise_for_status()
    if urlparse(response.url).hostname != "corp.tossinvest.com":
        raise ValueError("토스 공식 기업 사이트 밖으로 이동해 멈춤")
    soup = BeautifulSoup(response.content, "html.parser")
    rows = []
    for a in soup.select("a[href]"):
        href = urljoin(response.url, a.get("href", ""))
        title = " ".join(a.get_text(" ", strip=True).split())
        date_node = a.find_parent(["li", "article", "div"])
        day = _day(date_node.get_text(" ", strip=True) if date_node else "")
        host = urlparse(href).hostname
        if title and day and host in TOSS_HOSTS and urlparse(href).path.lower().endswith(".pdf"):
            rows.append({"source": "토스증권", "date": day, "title": title,
                         "url": response.url, "pdf_url": href, "status": "목록"})
    if not rows:
        raise ValueError("공식 리서치센터 목록이 동적 화면이라 공개 HTML에서 확인되지 않음")
    unique = {r["pdf_url"]: r for r in rows}
    return list(unique.values())


def read_telegram(channel: str, broker: str, session: requests.Session) -> list[dict]:
    from bs4 import BeautifulSoup

    base = f"https://t.me/s/{channel}"
    cutoff = date.today() - timedelta(days=CUTOFF_DAYS - 1)
    rows = []
    seen: set[str] = set()
    before = None
    while True:
        response = session.get(base if before is None else f"{base}?before={before}", timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, "html.parser")
        posts = soup.select(".tgme_widget_message")
        if not posts:
            break
        ids = []
        oldest = None
        for post in posts:
            post_id = post.get("data-post", "").rsplit("/", 1)[-1]
            if post_id.isdigit():
                ids.append(int(post_id))
            time_node = post.select_one("time[datetime]")
            if not time_node:
                continue
            day = _day(time_node.get("datetime", ""))
            oldest = day if oldest is None or (day and day < oldest) else oldest
            link = post.select_one(".tgme_widget_message_date[href]")
            post_url = urljoin("https://t.me", link.get("href", "")) if link else ""
            if not day or date.fromisoformat(day) < cutoff or post_url in seen:
                continue
            seen.add(post_url)
            message = post.select_one(".tgme_widget_message_text")
            body = " ".join(message.get_text(" ", strip=True).split()) if message else ""
            links = [a.get("href", "") for a in (message.select("a[href]") if message else [])]
            document = post.select_one(".tgme_widget_message_document_title")
            attachment = document.get_text(" ", strip=True) if document else ""
            report_link = any(
                urlparse(href).path.lower().endswith(".pdf") or
                (urlparse(href).hostname in BROKER_HOSTS and re.search(r"리포트|보고서|research|streamdocs", href, re.I))
                for href in links
            )
            if not (report_link or attachment.lower().endswith(".pdf")):
                continue  # Exclude news-only posts and daily market comments.
            rows.append({"source": f"텔레그램 {broker} @{channel}", "date": day,
                         "title": body[:160] or attachment, "url": post_url,
                         "pdf_url": next((x for x in links if urlparse(x).path.lower().endswith(".pdf")), ""),
                         "attachment": attachment,
                         "status": "텔레그램 글·링크만"})
        if oldest and date.fromisoformat(oldest) < cutoff:
            break
        next_before = min(ids) if ids else None
        if next_before is None or next_before == before:
            break
        before = next_before
        time.sleep(PAUSE)
    return rows


def save_index(rows: list[dict]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "목록.csv"
    old = {}
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as f:
            old = {r["url"]: r for r in csv.DictReader(f)}
    new = [r for r in rows if r["url"] not in old]
    old = {url: row for url, row in old.items()
           if not (row.get("source") == "KDI" and not re.search(r"/research/(?:reportView|focusView|jep)", urlparse(url).path))}
    old.update({r["url"]: r for r in rows})
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(old.values())
    return len(new)


def get_reports(rows: list[dict], limit: int = 60) -> dict[str, int]:
    from pypdf import PdfReader

    session = _session()
    counts: dict[str, int] = {}
    pdf_dir = OUT / "pdf"
    for row in rows:
        if row["source"].startswith("텔레그램 "):
            if row.get("attachment", "").lower().endswith(".pdf"):
                try:
                    page = session.get(row["url"], timeout=30)
                    page.raise_for_status()
                    download = next((a.get("href", "") for a in BeautifulSoup(page.content, "html.parser").select("a[href]")
                                     if a.get_text(" ", strip=True).casefold() == "download"), "")
                    download = urljoin(page.url, download)
                    host = urlparse(download).hostname
                    if host not in {"telegram.org", "t.me"}:
                        row["status"] = "첨부 PDF 공개 다운로드 링크 없음"
                        continue
                    pdf = session.get(download, timeout=60, allow_redirects=False)
                    if pdf.status_code != 200 or not pdf.content.startswith(b"%PDF"):
                        row["status"] = f"첨부 PDF 로그인/앱 이동 또는 비PDF: HTTP {pdf.status_code}"
                        continue
                    from pypdf import PdfReader
                    folder = re.sub(r"[^\w가-힣.-]+", "_", row["source"])[:50]
                    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", row["attachment"])[:100]
                    target_path = OUT / "pdf" / folder / f"{row['date']}_{title}"
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    if not target_path.exists():
                        tmp = target_path.with_suffix(target_path.suffix + ".part")
                        tmp.write_bytes(pdf.content)
                        PdfReader(str(tmp), strict=True)
                        tmp.replace(target_path)
                    row["status"] = "받음"
                except Exception as exc:
                    row["status"] = f"첨부 PDF 막힘: {type(exc).__name__}: {exc}"
            continue
        if row["source"] in NO_AUTO_PDF:
            row["status"] = "한국은행 저작권 방침에 따라 RSS·원문 주소만 저장; PDF는 직접 열기"
            continue
        if counts.get(row["source"], 0) >= limit:
            row["status"] = "상한에 닿아 남김"  # 다른 곳은 계속 받는다
            continue
        try:
            if row["source"] == "토스증권":
                pdf_url = row["pdf_url"]
                if urlparse(pdf_url).hostname not in TOSS_HOSTS:
                    row["status"] = "허용 호스트 밖 PDF: 손으로 보기"
                    continue
                page = None
            else:
                page = session.get(row["url"], timeout=30)
                page.raise_for_status()
                time.sleep(PAUSE)
                pdf_url = _pdf_link(BeautifulSoup(page.content, "html.parser"), page.url)
            if not pdf_url:
                row["status"] = "본문에 PDF 링크 없음"
                continue
            row["pdf_url"] = pdf_url
            # Only follow a PDF target linked from the public detail page; no login/session data.
            pdf = session.get(pdf_url, timeout=60, allow_redirects=False)
            if pdf.is_redirect:
                target = urljoin(pdf_url, pdf.headers.get("Location", ""))
                if urlparse(target).hostname != urlparse(pdf_url).hostname:
                    row["status"] = "다른 호스트로 이동: 손으로 보기"
                    continue
                pdf = session.get(target, timeout=60, allow_redirects=False)
                pdf_url = target
            if pdf.status_code != 200 or not pdf.content.startswith(b"%PDF"):
                row["status"] = f"PDF 받기 불가: HTTP {pdf.status_code}"
                continue
            folder = re.sub(r"[^\w가-힣.-]+", "_", row["source"])[:50]
            title = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", row["title"])[:100]
            target_path = pdf_dir / folder / f"{row['date']}_{title}.pdf"
            target_path.parent.mkdir(parents=True, exist_ok=True)
            if target_path.exists():
                row["status"] = "받음"
                continue
            tmp = target_path.with_suffix(".part")
            tmp.write_bytes(pdf.content)
            PdfReader(str(tmp), strict=True)
            tmp.replace(target_path)
            row["status"] = "받음"
            counts[row["source"]] = counts.get(row["source"], 0) + 1
            time.sleep(PAUSE)
        except Exception as exc:
            row["status"] = f"막힘: {type(exc).__name__}: {exc}"
    return counts


def bundle(days: int = CUTOFF_DAYS) -> list[Path]:
    from pypdf import PdfReader

    cutoff = date.today() - timedelta(days=days - 1)
    index = OUT / "목록.csv"
    by_file: dict[str, dict] = {}
    if index.exists():
        with index.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("status") == "받음" and r.get("pdf_url"):
                    by_file[r["date"] + "_" + re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", r["title"])[:100]] = r
    results = []
    telegram: dict[str, list[dict]] = {}
    if index.exists():
        with index.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if not row.get("source", "").startswith("텔레그램 ") or not row.get("date"):
                    continue
                try:
                    if date.fromisoformat(row["date"]) >= cutoff:
                        telegram.setdefault(row["source"], []).append(row)
                except ValueError:
                    continue
    for source, posts in telegram.items():
        lines = [f"# {source} 최근 글\n\n"]
        for post in sorted(posts, key=lambda item: (item["date"], item["url"])):
            lines.append(f"## {post['date']}\n\n{post['title']}\n\n- 글: {post['url']}\n")
            if post.get("pdf_url"):
                lines.append(f"- 링크: {post['pdf_url']}\n")
            lines.append("\n")
        name = re.sub(r"[^\w가-힣.-]+", "_", source)[:100]
        out = OUT / f"{name}.md"
        out.write_text("".join(lines), encoding="utf-8")
        results.append(out)
    root = OUT / "pdf"
    for folder in root.iterdir() if root.exists() else []:
        chunks = []
        for pdf in sorted(folder.glob("*.pdf")):
            try:
                day = date.fromisoformat(pdf.name[:10])
            except ValueError:
                continue
            if day < cutoff:
                continue
            row = by_file.get(pdf.stem, {})
            reader = PdfReader(str(pdf), strict=True)
            chunks.append(f"# {row.get('title', pdf.stem)}\n\n- 낸 곳: {row.get('source', folder.name)}\n- 날짜: {row.get('date', pdf.name[:10])}\n- 원문 주소: {row.get('url', '확인 못 함')}\n\n")
            for n, page in enumerate(reader.pages, 1):
                chunks.append(f"〔p.{n}〕\n{page.extract_text() or ''}\n\n")
        if chunks:
            out = OUT / f"{folder.name}.md"
            out.write_text("".join(chunks), encoding="utf-8")
            results.append(out)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("list", "get"):
        p = sub.add_parser(command)
        p.add_argument("--days", type=int, default=CUTOFF_DAYS)
        p.add_argument("--limit", type=int, default=60)
    p = sub.add_parser("bundle")
    p.add_argument("--days", type=int, default=CUTOFF_DAYS)
    args = parser.parse_args()
    rows, states = collect(args.days) if args.command != "bundle" else ([], {})
    if args.command == "list":
        added = save_index(rows)
        print(f"목록 새 항목 {added}건, 기간 안 {len(rows)}건")
    elif args.command == "get":
        added = save_index(rows)
        counts = get_reports(rows, args.limit)
        save_index(rows)
        print(f"목록 새 항목 {added}건; PDF 받음 {counts}")
        for name in sorted({r["source"] for r in rows}):
            errors = [r["status"] for r in rows if r["source"] == name and r["status"] not in {"받음", "목록", "텔레그램 글·링크만"} and not r["status"].startswith("한국은행 저작권")]
            if errors:
                print(f"{name}: " + " / ".join(errors[:3]))
    else:
        print("묶음:", *(str(p) for p in bundle(args.days)), sep="\n")
    for name, state in states.items():
        print(f"{name}: {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
