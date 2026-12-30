"""KB 리서치 목록과 로컬 PDF를 다룬다. rc.kbsec.com 밖으로 요청하지 않는다."""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills" / "_shared"))
from skill_env import data_dir, load_env  # noqa: E402

BASE = "https://rc.kbsec.com"
CSV_FIELDS = ["documentid", "날짜", "제목", "쓴 사람", "종목", "갈래", "목표가", "의견", "목록주소"]


def unique_reports(items: list[dict], known: set[str] | None = None) -> list[dict]:
    seen = set(known or ())
    result = []
    for item in items:
        doc_id = str(item.get("documentid", "")).strip()
        if doc_id and doc_id not in seen:
            seen.add(doc_id)
            result.append(item)
    return result


def safe_filename(value: str, fallback: str = "보고서") -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return (value or fallback)[:120]


def app_data() -> Path:
    return data_dir("personal-claim-check", "KB리서치")


def _browser_state():
    from playwright.sync_api import sync_playwright

    load_env(skill="personal-claim-check")
    state = app_data() / "kb_login_state.json"
    return sync_playwright(), state


def _open_report_list(page, context, state: Path) -> None:
    page.goto(BASE + "/report/reportList.able", wait_until="networkidle", timeout=60000)
    if "/login.able" not in page.url:
        return
    load_env(skill="personal-claim-check")
    user, password = os.environ.get("KB_ID"), os.environ.get("KB_Password")
    if not user or not password:
        raise RuntimeError("KB_ID/KB_Password를 찾지 못했습니다.")
    page.goto(BASE + "/login.able", wait_until="domcontentloaded", timeout=60000)
    page.locator("#unionLoginId").fill(user)
    page.locator("#pw").fill(password)
    page.get_by_role("button", name="로그인 하기").first.click()
    page.wait_for_load_state("domcontentloaded", timeout=30000)
    page.wait_for_timeout(1000)
    body = page.locator("body").inner_text()
    blocked = re.search(r"[^\n]*(?:아이디.{0,20}비밀번호|비밀번호.{0,20}변경|잠금|본인 확인|동의)[^\n]*", body)
    if blocked:
        raise RuntimeError(blocked.group(0).strip())
    page.goto(BASE + "/report/reportList.able", wait_until="networkidle", timeout=60000)
    if "/login.able" in page.url:
        raise RuntimeError("로그인 뒤에도 보고서 목록이 열리지 않습니다.")
    context.storage_state(path=str(state))


def read_reports(days: int, kind: str | None = None) -> list[dict]:
    """로그인 상태로 사이트의 목록 API만 읽고, 요청한 기간으로 거른다."""
    from playwright.sync_api import Error as PlaywrightError

    manager, state = _browser_state()
    with manager as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(state) if state.is_file() else None)
        page = context.new_page()
        _open_report_list(page, context, state)
        # 페이지가 쓰는 공개 목록 API만 호출한다. 외부 링크 필드는 사용하지 않는다.
        cutoff = date.today() - timedelta(days=days - 1)
        query = {
            "pageSize": 60, "registdateFrom": cutoff.strftime("%Y%m%d"),
            "registdateTo": date.today().strftime("%Y%m%d"),
            "keyword": "", "templateid": "", "lowTempId": "", "folderid": "",
            "callGbn": "RCLIST",
        }
        response = context.request.post(BASE + "/ajax/rcCategoryReportList.json", data={"pageNo": 1, **query}, timeout=60000)
        if response.status != 200:
            browser.close()
            raise RuntimeError(f"목록 API 응답 오류: HTTP {response.status}")
        payload = response.json().get("response", {})
        items = list(payload.get("reportList", []))
        # 서버는 12개씩 반환한다. 페이지 끝까지 같은 도메인에서 이어 읽는다.
        page_no = 2
        while len(items) >= (page_no - 1) * 60 and page_no <= 100:
            time.sleep(0.25)
            response = context.request.post(BASE + "/ajax/rcCategoryReportList.json", data={"pageNo": page_no, **query}, timeout=60000)
            if response.status != 200:
                break
            rows = response.json().get("response", {}).get("reportList", [])
            if not rows:
                break
            items.extend(rows)
            if len(rows) < 60:
                break
            page_no += 1
        browser.close()
    result = []
    for raw in unique_reports(items):
        try:
            published = date.fromisoformat(str(raw.get("publicDate", ""))[:10])
        except ValueError:
            continue
        if published < cutoff:
            continue
        category = str(raw.get("foldertemplate") or "").replace(">", " / ")
        item = {
            "documentid": str(raw.get("documentid", "")), "날짜": published.isoformat(),
            "제목": " ".join(filter(None, [raw.get("docTitle"), raw.get("docTitleSub")])),
            "쓴 사람": raw.get("analystNm", ""), "종목": raw.get("stkCd", ""),
            "갈래": category, "목표가": raw.get("tp", ""), "의견": raw.get("recomm", ""),
            "목록주소": BASE + "/detailView.able?documentid=" + str(raw.get("documentid", "")),
            "_raw": raw,
        }
        if not kind or kind.casefold() in category.casefold():
            result.append(item)
    return result


def append_csv(items: list[dict], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = set()
    if path.exists():
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            existing = {row.get("documentid", "") for row in csv.DictReader(f)}
    fresh = unique_reports(items, existing)
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerows(fresh)
    return len(fresh)


def get_pdfs(items: list[dict], limit: int = 20) -> int:
    """PDF 주소가 허용 도메인 밖이면 중단한다. 현재 사이트는 PDF를 외부 호스트로 보낸다."""
    for item in items[:limit]:
        folder = safe_filename(str(item.get("갈래", "기타")).split(" / ")[0])
        target = app_data() / "pdf" / folder / f"{item.get('날짜', '')}_{safe_filename(item.get('제목', ''))}.pdf"
        if target.is_file():
            continue
        raw = item.get("_raw", {})
        encoded = raw.get("urlLink", "")
        # urlLink는 rcv.kbsec.com PDF 뷰어이며 원본도 rdata.kbsec.com이다.
        host = urlparse(encoded).hostname
        if host and host != "rc.kbsec.com":
            raise RuntimeError(f"PDF 받기 중단: 보고서 PDF가 허용 범위 밖 호스트({host})를 사용합니다.")
        raise RuntimeError("PDF 주소를 rc.kbsec.com 안에서 확인할 수 없어 받기를 중단합니다.")
    return 0


def bundle_pdfs(days: int = 7) -> list[Path]:
    from pypdf import PdfReader

    root = app_data() / "pdf"
    metadata: dict[tuple[str, str], dict[str, str]] = {}
    cutoff = date.today() - timedelta(days=days - 1)
    index = app_data() / "목록.csv"
    if index.is_file():
        with index.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                metadata[(row.get("날짜", ""), safe_filename(row.get("제목", "")))] = row
    outputs = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []:
        chunks = []
        for pdf in sorted(folder.glob("*.pdf")):
            day = pdf.stem.partition("_")[0]
            try:
                if date.fromisoformat(day) < cutoff:
                    continue
            except ValueError:
                continue
            reader = PdfReader(str(pdf))
            _, _, title = pdf.stem.partition("_")
            row = metadata.get((day, title), {})
            chunks.append(
                f"# {row.get('제목') or title or pdf.stem}\n\n"
                f"- 날짜: {row.get('날짜', day)}\n- 쓴 사람: {row.get('쓴 사람', '확인 안 됨')}\n"
                f"- 문서 번호: {row.get('documentid', '확인 안 됨')}\n\n"
            )
            for number, page in enumerate(reader.pages, 1):
                text = (page.extract_text() or "").strip()
                chunks.append(f"〔p.{number}〕\n{text}\n\n")
        if chunks:
            target = app_data() / f"{safe_filename(folder.name)}.md"
            target.write_text("".join(chunks), encoding="utf-8")
            outputs.append(target)
    return outputs


def main() -> int:
    from playwright.sync_api import Error as PlaywrightError

    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="command", required=True)
    listing = subs.add_parser("list")
    listing.add_argument("--days", type=int, default=7)
    listing.add_argument("--kind")
    getting = subs.add_parser("get")
    getting.add_argument("--days", type=int, default=1)
    getting.add_argument("--kind")
    getting.add_argument("--match")
    getting.add_argument("--limit", type=int, default=20)
    bundle = subs.add_parser("bundle")
    bundle.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    try:
        if args.command == "bundle":
            for path in bundle_pdfs(args.days): print(path)
            return 0
        items = read_reports(args.days, args.kind)
        if args.command == "list":
            path = app_data() / "목록.csv"
            print(f"새로 추가 {append_csv(items, path)}건; 전체 결과 {len(items)}건; {path}")
            return 0
        if args.match:
            items = [item for item in items if args.match.casefold() in item["제목"].casefold()]
        print(f"대상 {min(len(items), args.limit)}건")
        get_pdfs(items, args.limit)
    except (RuntimeError, PlaywrightError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
