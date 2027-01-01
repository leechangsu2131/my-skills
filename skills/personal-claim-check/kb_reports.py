"""KB 리서치 목록과 로컬 PDF를 다룬다. rc.kbsec.com 밖으로 요청하지 않는다."""
from __future__ import annotations

import argparse
import base64
import csv
import os
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "skills" / "_shared"))
from skill_env import data_dir, load_env  # noqa: E402

BASE = "https://rc.kbsec.com"
ALLOWED_HOSTS = {"rc.kbsec.com", "rcv.kbsec.com", "rdata.kbsec.com"}
CSV_FIELDS = ["documentid", "날짜", "제목", "쓴 사람", "종목", "갈래", "목표가", "의견", "목록주소"]
MAX_BUNDLE_WORDS = 450_000
INITIAL_BUNDLE_DATE = "2026-12-30"
INITIAL_BUNDLES = ("산업_기업.md", "자산배분_매크로.md", "한국 투자.md", "해외 투자.md")


def _extract_bundle_ids(text: str, pdf_by_day_title: dict[tuple[str, str], str]) -> set[str]:
    ids: set[str] = set()
    title = ""
    day = ""
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            day = ""
        elif line.startswith("- 날짜: "):
            day = line[6:].strip()
        elif line.startswith("- 문서 번호: "):
            doc_id = line[9:].strip()
            if doc_id and doc_id != "확인 안 됨":
                ids.add(safe_filename(doc_id))
            elif day and title and (day, title) in pdf_by_day_title:
                ids.add(pdf_by_day_title[(day, title)])
    return ids


def _seed_bundled_ids(root: Path, pdf_root: Path) -> set[str]:
    pdf_by_day_title: dict[tuple[str, str], str] = {}
    if pdf_root.exists():
        for pdf in pdf_root.rglob("*.pdf"):
            day = pdf.stem.partition("_")[0]
            title, _, doc_id = pdf.stem.partition("_")[2].rpartition("__")
            if day and title and doc_id:
                pdf_by_day_title[(day, title)] = safe_filename(doc_id)
    ids: set[str] = set()
    for name in INITIAL_BUNDLES:
        bundle_path = root / name
        if bundle_path.is_file():
            ids.update(_extract_bundle_ids(bundle_path.read_text(encoding="utf-8"), pdf_by_day_title))
    return ids


class KBLoginBlocked(RuntimeError):
    """Login or identity verification needs a person; do not continue requests."""


def bundle_exclusion_reason(item: dict, include_daily: bool = False) -> str:
    """Return the reason to omit repeated short market notes from a bundle."""
    title = str(item.get("제목", ""))
    category = str(item.get("갈래", ""))
    if "시황코멘트" in category and re.search(r"모닝코멘트|장마감코멘트", title):
        return "아침·장마감 시황 코멘트"
    if (
        not include_daily
        and "KB데일리" in category
        and re.search(r"^\d{4}년\s*\d{1,2}월\s*\d{1,2}일.*KB\s*데일리", title)
    ):
        return "날짜별 KB 데일리"
    return ""


def unique_reports(items: list[dict], known: set[str] | None = None) -> list[dict]:
    seen = set(known or ())
    result = []
    for item in items:
        doc_id = str(item.get("documentid", "")).strip()
        if doc_id and doc_id not in seen:
            seen.add(doc_id)
            result.append(item)
    return result


def report_matches_period_category(
    item: dict, since: date, until: date, category_filter: str | None = None
) -> bool:
    try:
        published = date.fromisoformat(str(item.get("날짜", ""))[:10])
    except ValueError:
        return False
    if published < since or published > until:
        return False
    if category_filter:
        top_category = str(item.get("갈래", "")).split(" / ", 1)[0].strip()
        return top_category.casefold() == category_filter.strip().casefold()
    return True


def safe_filename(value: str, fallback: str = "보고서") -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return (value or fallback)[:120]


def app_data() -> Path:
    return data_dir("personal-claim-check", "KB리서치")


def _guard_route(route) -> None:
    parsed = urlparse(route.request.url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in ALLOWED_HOSTS or parsed.username or parsed.password:
        route.abort()
        return
    route.continue_()


def _safe_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in ALLOWED_HOSTS or parsed.username or parsed.password:
        raise RuntimeError(f"URL host is not allowed: {parsed.hostname or 'unknown'}")
    return value


def _redirect_url(current: str, location: str) -> str:
    if not location:
        raise RuntimeError("Redirect has no Location")
    return _safe_url(urljoin(current, location))


def document_filename(day: str, title: str, document_id: str) -> str:
    return f"{day}_{safe_filename(title)}__{safe_filename(document_id)}.pdf"


def write_pdf_atomically(payload: bytes, target: Path) -> None:
    if not payload.startswith(b"%PDF"):
        raise ValueError("PDF signature missing")
    from pypdf import PdfReader

    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".part")
    try:
        temp.write_bytes(payload)
        PdfReader(str(temp), strict=True)
        temp.replace(target)
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def _browser_state():
    from playwright.sync_api import sync_playwright

    load_env(skill="personal-claim-check")
    state = app_data() / "kb_login_state.json"
    return sync_playwright(), state


def _open_report_list(page, context, state: Path) -> None:
    page.route("**/*", _guard_route)
    page.goto(BASE + "/report/reportList.able", wait_until="networkidle", timeout=60000)
    if urlparse(page.url).hostname not in ALLOWED_HOSTS:
        raise RuntimeError("Report list redirected outside allowed hosts")
    if "/login.able" not in page.url:
        return
    load_env(skill="personal-claim-check")
    user, password = os.environ.get("KB_ID"), os.environ.get("KB_Password")
    if not user or not password:
        raise RuntimeError("KB_ID/KB_Password를 찾지 못했습니다.")
    page.goto(BASE + "/login.able", wait_until="domcontentloaded", timeout=60000)
    if urlparse(page.url).hostname not in ALLOWED_HOSTS:
        raise RuntimeError("Login page redirected outside allowed hosts")
    page.locator("#unionLoginId").fill(user)
    page.locator("#pw").fill(password)
    page.get_by_role("button", name="로그인 하기").first.click()
    page.wait_for_load_state("domcontentloaded", timeout=30000)
    page.wait_for_timeout(1000)
    body = page.locator("body").inner_text()
    blocked = re.search(r"[^\n]*(?:아이디.{0,20}비밀번호|비밀번호.{0,20}변경|잠금|본인 확인|동의)[^\n]*", body)
    if blocked:
        raise KBLoginBlocked("KB 로그인 오류 또는 추가 확인이 필요합니다.")
    page.goto(BASE + "/report/reportList.able", wait_until="networkidle", timeout=60000)
    if urlparse(page.url).hostname not in ALLOWED_HOSTS:
        raise RuntimeError("Login redirected outside allowed hosts")
    if "/login.able" in page.url:
        raise RuntimeError("로그인 뒤에도 보고서 목록이 열리지 않습니다.")
    context.storage_state(path=str(state))


def read_reports(
    days: int | None = None,
    kind: str | None = None,
    since: date | None = None,
    until: date | None = None,
    category_filter: str | None = None,
) -> list[dict]:
    """로그인 상태로 사이트의 목록 API만 읽고, 요청한 기간으로 거른다."""
    from playwright.sync_api import Error as PlaywrightError

    manager, state = _browser_state()
    with manager as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(state) if state.is_file() else None)
        page = context.new_page()
        _open_report_list(page, context, state)
        # 페이지가 쓰는 공개 목록 API만 호출한다. 외부 링크 필드는 사용하지 않는다.
        end_date = until or date.today()
        cutoff = since or (end_date - timedelta(days=(days or 1) - 1))
        query = {
            "pageSize": 60, "registdateFrom": cutoff.strftime("%Y%m%d"),
            "registdateTo": end_date.strftime("%Y%m%d"),
            "keyword": "", "templateid": "", "lowTempId": "", "folderid": "",
            "callGbn": "RCLIST",
        }
        response = context.request.post(BASE + "/ajax/rcCategoryReportList.json", data={"pageNo": 1, **query}, timeout=60000, max_redirects=0)
        if response.status != 200:
            browser.close()
            raise RuntimeError(f"목록 API 응답 오류: HTTP {response.status}")
        payload = response.json().get("response", {})
        items = list(payload.get("reportList", []))
        # 서버는 12개씩 반환한다. 페이지 끝까지 같은 도메인에서 이어 읽는다.
        page_no = 2
        while len(items) >= (page_no - 1) * 60 and page_no <= 100:
            time.sleep(0.25)
            response = context.request.post(BASE + "/ajax/rcCategoryReportList.json", data={"pageNo": page_no, **query}, timeout=60000, max_redirects=0)
            if response.status != 200:
                print(f"⚠ 목록 {page_no}쪽 응답 오류(HTTP {response.status}) — 뒤쪽 보고서가 빠졌을 수 있습니다.", file=sys.stderr)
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
        if published < cutoff or published > end_date:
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
        if (not kind or kind.casefold() in category.casefold()) and report_matches_period_category(
            item, cutoff, end_date, category_filter
        ):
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


def get_pdfs(items: list[dict], limit: int = 20, pause: float = 2.0, failures: list[dict] | None = None) -> int:
    """허용된 뷰어에서 저장 제한을 확인하고 원본 PDF를 원자적으로 저장한다."""
    manager, state = _browser_state()
    count = 0
    viewer_checked = False
    with manager as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(state) if state.is_file() else None)
        page = context.new_page()
        page.route("**/*", _guard_route)
        _open_report_list(page, context, state)
        for item in items:
            if count >= limit:
                break
            folder = safe_filename(str(item.get("갈래", "기타")).split(" / ")[0])
            target = app_data() / "pdf" / folder / document_filename(
                str(item.get("날짜", "")), str(item.get("제목", "report")), str(item.get("documentid", "unknown"))
            )
            if target.is_file() and target.read_bytes()[:4] == b"%PDF":
                continue
            try:
                viewer_url = _safe_url(str(item.get("_raw", {}).get("urlLink", "")))
                if urlparse(viewer_url).hostname != "rcv.kbsec.com":
                    raise RuntimeError("PDF viewer host must be rcv.kbsec.com")
                page.goto(viewer_url, wait_until="domcontentloaded", timeout=60000)
                if urlparse(page.url).hostname not in ALLOWED_HOSTS:
                    raise RuntimeError("Viewer redirected outside allowed hosts")
                if urlparse(page.url).path.endswith("/login.able"):
                    raise KBLoginBlocked("KB 로그인 오류 또는 추가 확인이 필요합니다.")
                page.wait_for_timeout(1200)
                body = page.locator("body").inner_text()
                if re.search(r"아이디.{0,20}비밀번호|비밀번호.{0,20}변경|잠금|본인 확인", body):
                    raise KBLoginBlocked("KB 로그인 오류 또는 추가 확인이 필요합니다.")
                restriction = re.search(
                    r"[^\n]*(?:암호|저장.{0,12}(?:불가|금지|제한)|다운로드.{0,12}(?:불가|금지|제한))[^\n]*", body
                )
                if restriction:
                    raise RuntimeError("Viewer restriction: " + restriction.group(0).strip())
                # Viewer toolbar text is observed before retrieving its explicit rdata PDF URL.
                labels = page.locator("a").all_inner_texts()
                has_save_control = any(re.search(r"저장|다운로드", label, re.I) for label in labels)
                if not viewer_checked:
                    print("뷰어 저장 단추:", "있음" if has_save_control else "없음")
                    viewer_checked = True
                encoded = parse_qs(urlparse(viewer_url).query).get("url", [""])[0]
                pdf_url = base64.urlsafe_b64decode(encoded + "===").decode("utf-8")
            except Exception as exc:
                if isinstance(exc, KBLoginBlocked):
                    raise
                if isinstance(exc, RuntimeError):
                    if failures is None:
                        raise
                    failures.append({"documentid": str(item.get("documentid", "")), "kind": str(exc).split(":", 1)[0]})
                    continue
                if failures is None:
                    raise RuntimeError("Viewer did not provide a valid PDF address") from exc
                failures.append({"documentid": str(item.get("documentid", "")), "kind": type(exc).__name__})
                continue
            try:
                pdf_url = _safe_url(pdf_url)
                if urlparse(pdf_url).hostname != "rdata.kbsec.com":
                    raise RuntimeError("PDF host must be rdata.kbsec.com")
                for _ in range(5):
                    response = context.request.get(pdf_url, timeout=60000, max_redirects=0)
                    if response.status not in {301, 302, 303, 307, 308}:
                        break
                    location = response.headers.get("location", "")
                    pdf_url = _redirect_url(pdf_url, location)
                    if urlparse(pdf_url).hostname != "rdata.kbsec.com":
                        raise RuntimeError("PDF redirect left rdata.kbsec.com")
                else:
                    raise RuntimeError("Too many PDF redirects")
                if response.status != 200 or urlparse(response.url).hostname != "rdata.kbsec.com":
                    raise RuntimeError(f"PDF response failed: HTTP {response.status}")
                payload = response.body()
                if not payload.startswith(b"%PDF"):
                    raise RuntimeError("PDF signature missing")
                write_pdf_atomically(payload, target)
            except Exception as exc:
                if isinstance(exc, KBLoginBlocked):
                    raise
                if failures is None:
                    if isinstance(exc, RuntimeError):
                        raise
                    raise RuntimeError("PDF download failed") from exc
                kind = str(exc).split(":", 1)[0] if isinstance(exc, RuntimeError) else type(exc).__name__
                failures.append({"documentid": str(item.get("documentid", "")), "kind": kind})
                continue
            count += 1
            time.sleep(max(2.0, pause))
        browser.close()
    return count


def bundle_pdfs(days: int = 7, include_daily: bool = False, since_last: bool = False) -> list[Path]:
    from pypdf import PdfReader

    root = app_data() / "pdf"
    state_path = app_data() / "bundle_state.json"
    last_date = INITIAL_BUNDLE_DATE
    baseline_date = INITIAL_BUNDLE_DATE
    bundled_ids: set[str] = set()
    if since_last:
        bundled_ids = _seed_bundled_ids(app_data(), root)
        if state_path.is_file():
            try:
                saved = json.loads(state_path.read_text(encoding="utf-8"))
                last_date = max(last_date, str(saved.get("last_bundle_date", INITIAL_BUNDLE_DATE)))
                date.fromisoformat(last_date)
                baseline_date = str(saved.get("baseline_date", INITIAL_BUNDLE_DATE))
                date.fromisoformat(baseline_date)
                bundled_ids.update(safe_filename(str(value)) for value in saved.get("bundled_ids", []) if str(value).strip())
            except (ValueError, TypeError, json.JSONDecodeError):
                raise RuntimeError(f"묶음 기준 날짜를 읽을 수 없습니다: {state_path}")
    metadata: dict[str, dict[str, str]] = {}
    cutoff = date.today() - timedelta(days=days - 1)
    index = app_data() / "목록.csv"
    if index.is_file():
        with index.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                metadata[safe_filename(row.get("documentid", ""))] = row
    outputs = []
    excluded_rows = []
    excluded_ids = set()
    included_dates: list[str] = []
    included_ids: set[str] = set()
    for folder in sorted(p for p in root.iterdir() if p.is_dir()) if root.exists() else []:
        bundles: list[list[str]] = [[]]
        bundle_words = 0
        for pdf in sorted(folder.glob("*.pdf")):
            day = pdf.stem.partition("_")[0]
            title, _, doc_id = pdf.stem.partition("_")[2].rpartition("__")
            safe_doc_id = safe_filename(doc_id) if doc_id else ""
            try:
                report_date = date.fromisoformat(day)
                if since_last:
                    if safe_doc_id and safe_doc_id in bundled_ids:
                        continue
                elif report_date < cutoff:
                    continue
            except ValueError:
                continue
            row = metadata.get(doc_id, {})
            exclusion = bundle_exclusion_reason(row, include_daily=include_daily)
            if exclusion:
                excluded_rows.append({
                    "날짜": row.get("날짜", day), "갈래": row.get("갈래", folder.name),
                    "제목": row.get("제목") or title or pdf.stem,
                    "문서 번호": row.get("documentid") or doc_id or "확인 안 됨", "제외 이유": exclusion,
                })
                excluded_ids.add(doc_id)
                continue
            reader = PdfReader(str(pdf))
            page_texts = [(page.extract_text() or "").strip() for page in reader.pages]
            combined = "\n".join(page_texts)
            word_count = len(combined.split())
            if bundle_words and bundle_words + word_count > MAX_BUNDLE_WORDS:
                bundles.append([])
                bundle_words = 0
            article = [
                f"# {row.get('제목') or title or pdf.stem}\n\n",
                f"- 날짜: {row.get('날짜', day)}\n- 쓴 사람: {row.get('쓴 사람', '확인 안 됨')}\n",
                f"- 문서 번호: {row.get('documentid') or doc_id or '확인 안 됨'}\n\n",
            ]
            for number, text in enumerate(page_texts, 1):
                article.append(f"〔p.{number}〕\n{text}\n\n")
            char_count = len("".join(combined.split()))
            image_only = char_count < 100
            article.append(
                f"- 추출 글자 수: {char_count}; 낱말 수: {word_count}; 이미지뿐 PDF: {'예' if image_only else '아니요'}\n\n"
            )
            bundles[-1].extend(article)
            bundle_words += word_count
            included_dates.append(day)
            if safe_doc_id:
                included_ids.add(safe_doc_id)
        nonempty = [chunks for chunks in bundles if chunks]
        for number, chunks in enumerate(nonempty, 1):
            suffix = f"_{number:02d}" if len(nonempty) > 1 else ""
            date_suffix = f"_{date.today().isoformat()}" if since_last else ""
            stem = f"{safe_filename(folder.name)}{date_suffix}{suffix}"
            target = app_data() / f"{stem}.md"
            if since_last and target.exists():
                part = 2
                while (app_data() / f"{stem}_추가{part:02d}.md").exists():
                    part += 1
                target = app_data() / f"{stem}_추가{part:02d}.md"
            target.write_text("".join(chunks), encoding="utf-8")
            outputs.append(target)
    for doc_id, row in metadata.items():
        if doc_id in excluded_ids or bundle_exclusion_reason(row, include_daily=include_daily) == "":
            continue
        try:
            if date.fromisoformat(row.get("날짜", "")) < cutoff:
                continue
        except ValueError:
            continue
        excluded_rows.append({
            "날짜": row.get("날짜", ""), "갈래": row.get("갈래", ""),
            "제목": row.get("제목", ""), "문서 번호": row.get("documentid", doc_id),
            "제외 이유": bundle_exclusion_reason(row, include_daily=include_daily),
        })
    excluded_path = app_data() / "번들_제외목록.csv"
    with excluded_path.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["날짜", "갈래", "제목", "문서 번호", "제외 이유"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(excluded_rows)
    if since_last:
        newest = max(included_dates, default=last_date)
        state_path.write_text(json.dumps({
            "baseline_date": INITIAL_BUNDLE_DATE,
            "last_bundle_date": newest,
            "bundled_ids": sorted(bundled_ids | included_ids),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return outputs


def main() -> int:
    from playwright.sync_api import Error as PlaywrightError

    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="command", required=True)
    listing = subs.add_parser("list")
    listing.add_argument("--days", type=int, default=7)
    listing.add_argument("--since", help="시작 날짜(YYYY-MM-DD), 포함")
    listing.add_argument("--until", help="끝 날짜(YYYY-MM-DD), 포함")
    listing.add_argument("--category", help="최상위 갈래 이름(정확히)")
    listing.add_argument("--kind")
    getting = subs.add_parser("get")
    getting.add_argument("--days", type=int, default=1)
    getting.add_argument("--since", help="시작 날짜(YYYY-MM-DD), 포함")
    getting.add_argument("--until", help="끝 날짜(YYYY-MM-DD), 포함")
    getting.add_argument("--category", help="최상위 갈래 이름(정확히)")
    getting.add_argument("--ids", help="쉼표로 나눈 문서 번호만 받기")
    getting.add_argument("--kind")
    getting.add_argument("--match")
    getting.add_argument("--limit", type=int, default=20)
    bundle = subs.add_parser("bundle")
    bundle.add_argument("--days", type=int, default=7)
    bundle.add_argument("--include-daily", action="store_true", help="날짜별 KB 데일리도 묶음에 포함")
    bundle.add_argument("--since-last", action="store_true", help="기존 묶음 넷의 문서 번호를 빼고 새 보고서만 날짜가 붙은 파일로 묶음")
    args = parser.parse_args()
    try:
        if args.command == "bundle":
            for path in bundle_pdfs(args.days, include_daily=args.include_daily, since_last=args.since_last):
                content = path.read_text(encoding="utf-8")
                chars = sum(map(int, re.findall(r"추출 글자 수: (\d+)", content)))
                words = sum(map(int, re.findall(r"낱말 수: (\d+)", content)))
                image_only = content.count("이미지뿐 PDF: 예")
                print(f"{path} | {path.stat().st_size} bytes | 글자 {chars} | 낱말 {words} | 그림뿐 {image_only}건")
            return 0
        since = date.fromisoformat(args.since) if args.since else None
        until = date.fromisoformat(args.until) if args.until else None
        if since and until and since > until:
            raise RuntimeError("시작 날짜가 끝 날짜보다 늦습니다.")
        items = read_reports(args.days, args.kind, since, until, args.category)
        if args.command == "list":
            path = app_data() / "목록.csv"
            print(f"새로 추가 {append_csv(items, path)}건; 전체 결과 {len(items)}건; {path}")
            return 0
        requested_ids = {value.strip() for value in (args.ids or "").split(",") if value.strip()}
        missing = sorted(requested_ids - {item["documentid"] for item in items})
        if missing:  # get 의 기본 기간은 하루라, 며칠 전 번호를 주면 조용히 0건이 됨
            looked = f"{since or '처음'}~{until or '오늘'}" if since or until else f"최근 {args.days}일"
            print(f"⚠ 기간 안에 없는 문서 번호 {len(missing)}건: {', '.join(missing)} — {looked}만 봄. --since 로 넓혀 다시 받으세요.")
        if args.match:
            items = [item for item in items if args.match.casefold() in item["제목"].casefold()]
        if args.ids:
            items = [item for item in items if item["documentid"] in requested_ids]
        append_csv(items, app_data() / "목록.csv")
        print(f"기간 안 {len(items)}건, 새로 받는 상한 {args.limit}건")
        failures = []
        saved = get_pdfs(items, args.limit, failures=failures)
        print(f"PDF 저장 {saved}건; 실패 {len(failures)}건")
        for failure in failures:
            print(f"실패 문서 {failure.get('documentid', '확인 안 됨')}: {failure.get('kind', '확인 안 됨')}")
    except (RuntimeError, PlaywrightError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
