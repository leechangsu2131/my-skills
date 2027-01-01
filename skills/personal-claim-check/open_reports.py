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
from playwright.sync_api import sync_playwright

import requests
from bs4 import BeautifulSoup

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills" / "_shared"))
from skill_env import data_dir  # noqa: E402

OUT = data_dir("personal-claim-check", "공개보고서")
UA = "OpenReports/1.0 (personal public-report reader)"
FIELDS = ["source", "date", "title", "url", "pdf_url", "status", "attachment", "links"]
CUTOFF_DAYS = 30
PAUSE = 0.5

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
SHORT_HOSTS = {"tinyurl.com", "bit.ly", "vo.la", "han.gl", "buly.kr", "zrr.kr", "link24.kr"}
REPORT_HOSTS = BROKER_HOSTS | {"home-files.tossinvest.com"}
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


DAILY_KEYWORD_RE = re.compile(
    r"(장전\s*코멘트|장전|장마감|마감시황|오늘의\s*시황|데일리\s*시황|시황\s*브리핑|Morning\s*Talk|운송\s*데일리|퀀트\s*Daily|데일리\s*뉴스|Daily\s*뉴스|Tech\s*Daily|Daily\s*News\s*Clipping|\b\d{1,2}/\d{1,2}\s*Daily\b|::\s*신한\s+[^\n]*뉴스\s*\(\d{6}\)\s*::)",
    re.I,
)
DAILY_HEAD_RE = re.compile(
    r"^\s*(?:[\*•\-]\s*)?(?:"
    r"\d{1,2}/\d{1,2}(?:\s*[~\-]\s*\d{1,2}/\d{1,2})?\s*(?:미\s*증시|나스닥|뉴욕\s*증시|아시아\s*(?:증시|시장)|한국\s*(?:등\s*아시아\s*)?(?:증시|시장)|주말\s*금융시장|연휴\s*기간\s*금융시장|주간\s*변화요인)"
    r"|뉴욕\s*증시는"
    r"|특징\s*종목\s*:"
    r"|한국\s*증시\s*관련\s*수치\s*:"
    r"|\[?\s*\d{1,2}/\d{1,2}\s*\([월화수목금토일]\)\s*,\s*[^\]]*Daily\s*\]?"
    r")",
    re.I,
)
PROMO_LINE_RE = re.compile(
    r"^\s*(?:"
    r"[\*•\-※]?\s*동\s*자료는\s*Compliance\s*규정을\s*준수하여.*"
    r"|[\*•\-※]?\s*메리츠\s+[^\n]*(?:채널\s*링크|개별\s*텔[레래]그램\s*링크|통합\s*채널\s*링크)\s*[:：]?\s*"
    r"|!!\s*신한\s+[^\n]*텔레그램\s*채널\s*!!"
    r"|\*?\s*미래에셋증권\s*전략/퀀트"
    r"|텔레그램\s*[:：]?\s*(?:https?://)?t\.me/[A-Za-z0-9_]+/?"
    r"|텔레그램\s*[:：]"
    r"|(?:https?://)?t\.me/[A-Za-z0-9_]+/?"
    r")\s*$",
    re.I,
)
INLINE_CHANNEL_PROMO_RE = re.compile(r"\s*텔레그램\s*[:：]\s*(?:https?://)?t\.me/[A-Za-z0-9_]+/?", re.I)


def is_daily_telegram_post(body: str) -> bool:
    """Return True for daily market wraps / morning talks / daily quant monitors."""
    cleaned = clean_telegram_body(body)
    first_lines = "\n".join(line for line in cleaned.splitlines() if line.strip())
    head = "\n".join(first_lines.splitlines()[:3])
    return bool(DAILY_KEYWORD_RE.search(head) or DAILY_HEAD_RE.search(cleaned))


def clean_telegram_body(body: str) -> str:
    """Remove repeated compliance disclaimers and self-promo channel lines."""
    lines = []
    for raw in body.splitlines():
        line = INLINE_CHANNEL_PROMO_RE.sub("", raw).rstrip()
        if not line.strip() or line.strip() == "📮":
            lines.append("")
            continue
        if PROMO_LINE_RE.match(line):
            continue
        lines.append(line)
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return cleaned


def _is_channel_promo_link(href: str) -> bool:
    parsed = urlparse(href)
    if parsed.hostname not in {"t.me", "telegram.me"}:
        return False
    parts = [part for part in parsed.path.split("/") if part]
    return len(parts) == 1


def _telegram_dedup_key(body: str, attachment: str = "") -> str:
    norm = re.sub(r"\s+", " ", clean_telegram_body(body)).strip()
    if len(norm) >= 40:
        return norm[:160]
    return f"{norm}|{attachment.strip()}"


PHONE_RE = re.compile(r"(?<!/)\b(?:\+\d{1,3}[ -]?\d{1,4}[ -]?\d{3,4}[ -]?\d{4}|01[016789][ -]?\d{3,4}[ -]?\d{4}|0[2-6]\d?[ -]\d{3,4}[ -]\d{4})\b(?!/)")


def _scrub_contacts(body: str) -> str:
    body = PHONE_RE.sub("[전화번호 지움]", body)
    body = re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[연락처 지움]", body)
    return body
def _parse_telegram_source(source: str) -> tuple[str, str]:
    match = re.match(r"^텔레그램\s+(.+?)\s+(@\S+)$", source)
    return (match.group(1), match.group(2)) if match else (source, "")


def _write_excluded_samples(samples: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    by_reason: dict[str, list[dict]] = {}
    for item in samples:
        bucket = by_reason.setdefault(item["reason"], [])
        if len(bucket) < 3:
            bucket.append(item)
    sample_lines = ["# 제외 글 수동 검토 표본\n\n"]
    for reason, items in by_reason.items():
        sample_lines.append(f"## 까닭: {reason} (표본 {len(items)}건)\n\n")
        for item in items:
            snippet = item["body"] or "(글 없음)"
            sample_lines.append(f"### {item['date']} · {item['channel']} · {item['reason']}\n\n{snippet}\n\n- 글: {item['url']}\n\n")
    (OUT / "검토용_제외10.md").write_text("".join(sample_lines), encoding="utf-8")


def collect(days: int = CUTOFF_DAYS) -> tuple[list[dict], dict[str, str]]:
    session = _session()
    rows: list[dict] = []
    states: dict[str, str] = {name: reason for name, reason in MANUAL.items()}
    excluded_samples: list[dict] = []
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
            counts: dict = {"검토용 제외": []}
            got = read_telegram(channel, broker, session, counts, days)
            excluded_samples.extend(counts.get("검토용 제외", []))
            rows.extend(got)
            excluded = ", ".join(f"{key} {value}" for key, value in counts.items() if key not in {"전체", "담음", "검토용 제외"} and value)
            states[name] = f"전체 {counts.get('전체', 0)} / 담음 {counts.get('담음', 0)} / 제외 {excluded or '없음'}"
        except Exception as exc:
            states[name] = f"막힘: {type(exc).__name__}: {exc}"
        print(f"{name}: {states[name]}", flush=True)
        time.sleep(PAUSE)
    if excluded_samples:
        _write_excluded_samples(excluded_samples)
    cutoff = date.today() - timedelta(days=days - 1)
    kept = [r for r in rows if r["date"] and date.fromisoformat(r["date"]) >= cutoff]
    return kept, states


def read_toss(url: str, session: requests.Session) -> list[dict]:
    """Read the public research page through its visible, headless browser UI."""
    rows = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(accept_downloads=True)
        page.goto(url, wait_until="networkidle", timeout=60000)
        if urlparse(page.url).hostname != "corp.tossinvest.com":
            browser.close()
            raise ValueError("토스 공식 기업 사이트 밖으로 이동해 멈춤")
        # The UI exposes four pages for each tab. Read both Korean tabs via their visible controls.
        for tab in ("research-insight", "research-comment"):
            page.goto(f"{url}?tab={tab}", wait_until="networkidle", timeout=60000)
            for page_no in range(1, 5):
                if page_no > 1:
                    button = page.get_by_role("button", name=str(page_no), exact=True)
                    if button.count() == 0:
                        break
                    button.first.click()
                    page.wait_for_load_state("networkidle")
                data_rows = page.evaluate("""() => {
                    const pdfs = [...document.querySelectorAll("a[href*='home-files.tossinvest.com/files/investment-info']")];
                    const posts = [...document.querySelectorAll("a[href*='/ko/post?type=research-']")];
                    return pdfs.map((e, i) => ({text:e.parentElement.parentElement.innerText, post:posts[i]?.href || '', pdf:e.href}));
                }""")
                for data in data_rows:
                    card_text = " ".join((data.get("text") or "").split())
                    post_url = data.get("post", "")
                    # Download is initiated only by the visible Download link on the card.
                    pdf_url = data.get("pdf", "")
                    row = _toss_row(card_text, post_url, pdf_url)
                    if row:
                        rows.append(row)
        browser.close()
    if not rows:
        raise ValueError("공식 리서치센터 화면에서 PDF 목록을 확인하지 못함")
    unique = {r["pdf_url"]: r for r in rows}
    return list(unique.values())


def _toss_row(card_text: str, post_url: str, pdf_url: str) -> dict | None:
    day = _day(card_text)
    title = re.sub(r"\s+\d{4}[.]\d{2}[.]\d{2}.*$", "", card_text).strip()
    if not day or not title or urlparse(pdf_url).hostname not in TOSS_HOSTS:
        return None
    return {"source": "토스증권", "date": day, "title": title,
            "url": post_url, "pdf_url": pdf_url, "status": "목록"}


def read_telegram(channel: str, broker: str, session: requests.Session, stats_out: dict | None = None,
                  days: int = CUTOFF_DAYS) -> list[dict]:
    from bs4 import BeautifulSoup

    base = f"https://t.me/s/{channel}"
    cutoff = date.today() - timedelta(days=days - 1)
    rows = []
    stats = {"전체": 0, "담음": 0, "그림만": 0, "뉴스 링크만": 0, "일일 시황": 0, "보고서 여부 확인 안 됨": 0, "검토용 제외": []}
    seen: set[str] = set()
    resolved: dict[str, str] = getattr(session, "_open_reports_short_cache", {})
    before = None
    while True:
        response = session.get(base if before is None else f"{base}?before={before}", timeout=15)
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
            stats["전체"] += 1
            message = post.select_one(".tgme_widget_message_text")
            body = message.get_text("\n", strip=True) if message else ""
            body = _scrub_contacts(body)
            links = [a.get("href", "") for a in (message.select("a[href]") if message else []) if a.get("href")]
            links.extend(re.sub(r"[.,;\])}]+$", "", link) for link in re.findall(r"https?://[^\s<>]+", body))
            links = list(dict.fromkeys(links))
            document = post.select_one(".tgme_widget_message_document_title")
            attachment = document.get_text(" ", strip=True) if document else ""
            report_link = any(
                urlparse(href).path.lower().endswith(".pdf") or
                (urlparse(href).hostname in BROKER_HOSTS and re.search(r"리포트|보고서|research|streamdocs|pdf|report", href, re.I))
                for href in links
            )
            for href in links:
                if urlparse(href).hostname not in SHORT_HOSTS or href in resolved:
                    continue
                try:
                    response = session.head(href, timeout=15, allow_redirects=False)
                    target = urljoin(href, response.headers.get("Location", ""))
                    resolved[href] = target
                    if urlparse(target).hostname in REPORT_HOSTS:
                        report_link = True
                except requests.RequestException:
                    resolved[href] = ""
                time.sleep(PAUSE)
            has_pdf_attachment = attachment.lower().endswith(".pdf")
            has_media = bool(post.select_one(
                ".tgme_widget_message_photo_wrap, .tgme_widget_message_photo, "
                ".tgme_widget_message_video_player, .tgme_widget_message_sticker"
            ))
            if not body and not has_pdf_attachment and has_media:
                stats["그림만"] += 1
                stats["검토용 제외"].append({"date": day, "channel": channel, "reason": "그림만", "body": "", "url": post_url})
                continue
            substantial = len(body) > 200 and bool(re.search(r"종목|산업|기업|업종|실적|전망|분석|투자", body))
            daily = is_daily_telegram_post(body)
            if daily:
                stats["일일 시황"] += 1
                stats["검토용 제외"].append({"date": day, "channel": channel, "reason": "일일 시황", "body": body, "url": post_url})
                continue
            if not (report_link or has_pdf_attachment or substantial):
                reason = "뉴스 링크만" if links else "보고서 여부 확인 안 됨"
                stats[reason] += 1
                stats["검토용 제외"].append({"date": day, "channel": channel, "reason": reason, "body": body, "url": post_url})
                continue
            stats["담음"] += 1
            rows.append({"source": f"텔레그램 {broker} @{channel}", "date": day,
                         "title": body or attachment, "url": post_url,
                         "pdf_url": next((x for x in links if urlparse(x).path.lower().endswith(".pdf")), ""),
                         "attachment": attachment, "links": "\n".join(links),
                         "status": "텔레그램 글·링크만"})
        if oldest and date.fromisoformat(oldest) < cutoff:
            break
        next_before = min(ids) if ids else None
        if next_before is None or next_before == before:
            break
        before = next_before
        time.sleep(PAUSE)
    if stats_out is not None:
        stats_out.update(stats)
    session._open_reports_short_cache = resolved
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
           if not ((row.get("source") == "KDI" and not re.search(r"/research/(?:reportView|focusView|jep)", urlparse(url).path))
                   or (row.get("source") == "토스증권" and not url))}
    for r in rows:  # 받아 둔 기록(원문 주소·PDF 주소)은 목록을 다시 읽거나 다시 받기가 한 번 실패해도 남긴다
        if not (old.get(r["url"], {}).get("status") == "받음" and r.get("status") != "받음"):
            old[r["url"]] = r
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
                folder = re.sub(r"[^\w가-힣.-]+", "_", row["source"])[:50]
                title = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", row["title"])[:100]
                target_path = pdf_dir / folder / f"{row['date']}_{title}.pdf"
                target_path.parent.mkdir(parents=True, exist_ok=True)
                if not target_path.exists():
                    with sync_playwright() as p:
                        browser = p.chromium.launch(headless=True)
                        page = browser.new_page(accept_downloads=True)
                        tab = "research-comment" if "research-comment" in urlparse(row["url"]).query else "research-insight"
                        page.goto(f"{TOSS_LIST}?tab={tab}", wait_until="networkidle", timeout=60000)
                        link = page.locator(f"a[href='{pdf_url}']")
                        if link.count() == 0:
                            browser.close()
                            row["status"] = "공식 화면의 다운로드 링크를 다시 찾지 못함"
                            continue
                        with page.expect_download(timeout=60000) as info:
                            link.first.click()
                        info.value.save_as(str(target_path))
                        browser.close()
                if not target_path.read_bytes().startswith(b"%PDF"):
                    target_path.unlink(missing_ok=True)
                    row["status"] = "공식 화면 다운로드 결과가 PDF가 아님"
                    continue
                PdfReader(str(target_path), strict=True)
                row["status"] = "받음"
                counts[row["source"]] = counts.get(row["source"], 0) + 1
                continue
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
    telegram_rows: list[dict] = []
    if index.exists():
        with index.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if not row.get("source", "").startswith("텔레그램 ") or not row.get("date"):
                    continue
                try:
                    if date.fromisoformat(row["date"]) >= cutoff:
                        telegram_rows.append(row)
                except ValueError:
                    continue
    telegram: dict[str, list[dict]] = {}
    combined_posts: list[dict] = []
    dedup_groups: dict[str, list[dict]] = {}
    daily_skipped = 0
    for row in sorted(telegram_rows, key=lambda item: (item["date"], item["source"], item["url"])):
        raw_body = row.get("title", "")
        if is_daily_telegram_post(raw_body):
            daily_skipped += 1
            continue
        dedup_key = _telegram_dedup_key(raw_body, row.get("attachment", ""))
        dedup_groups.setdefault(dedup_key, []).append(row)
    dup_skipped = 0
    for items in dedup_groups.values():
        dup_skipped += len(items) - 1
        row = max(items, key=lambda item: (len(clean_telegram_body(item.get("title", ""))), -len(item.get("url", ""))))
        raw_body = row.get("title", "")
        cleaned_body = clean_telegram_body(raw_body)
        if not cleaned_body and not row.get("attachment"):
            continue
        kept_links = [
            link for link in (row.get("links") or row.get("pdf_url", "")).splitlines()
            if link and not _is_channel_promo_link(link)
        ]
        cleaned_row = dict(row)
        cleaned_row["title"] = cleaned_body or row.get("attachment", "")
        cleaned_row["links"] = "\n".join(dict.fromkeys(kept_links))
        telegram.setdefault(cleaned_row["source"], []).append(cleaned_row)
        combined_posts.append(cleaned_row)
    combined_posts.sort(key=lambda item: (item["date"], item["source"], item["url"]))
    for source, posts in sorted(telegram.items()):
        lines = [f"# {source} 최근 글\n\n"]
        for post in sorted(posts, key=lambda item: (item["date"], item["url"])):
            lines.append(f"## {post['date']}\n\n{post['title']}\n\n- 글: {post['url']}\n")
            for link in post["links"].splitlines():
                if link:
                    lines.append(f"- 링크: {link}\n")
            lines.append("\n")
        name = re.sub(r"[^\w가-힣.-]+", "_", source)[:100]
        out = OUT / f"{name}.md"
        out.write_text("".join(lines), encoding="utf-8")
        results.append(out)
    if combined_posts:
        lines = [f"# 텔레그램 공식 채널 모음 (최근 {days}일)\n\n"]
        lines.append(f"- 담은 글: {len(combined_posts)}건 (일일 시황 제외 {daily_skipped}건, 중복 제외 {dup_skipped}건)\n\n")
        for post in combined_posts:
            broker, channel = _parse_telegram_source(post["source"])
            header = f"## {post['date']} · {broker} · {channel}".strip(" ·")
            lines.append(f"{header}\n\n{post['title']}\n\n- 글: {post['url']}\n")
            for link in post["links"].splitlines():
                if link:
                    lines.append(f"- 링크: {link}\n")
            lines.append("\n")
        combined_out = OUT / "텔레그램_모음.md"
        combined_out.write_text("".join(lines), encoding="utf-8")
        results.append(combined_out)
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
            try:
                texts = [page.extract_text() or "" for page in PdfReader(str(pdf), strict=True).pages]
            except Exception as exc:  # 깨진 파일 하나가 나머지 묶음을 멈추지 않게
                print(f"⚠ 못 읽는 PDF 건너뜀: {pdf.name} ({type(exc).__name__})")
                continue
            chunks.append(f"# {row.get('title', pdf.stem)}\n\n- 낸 곳: {row.get('source', folder.name)}\n- 날짜: {row.get('date', pdf.name[:10])}\n- 원문 주소: {row.get('url', '확인 못 함')}\n\n")
            chunks.extend(f"〔p.{n}〕\n{text}\n\n" for n, text in enumerate(texts, 1))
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
