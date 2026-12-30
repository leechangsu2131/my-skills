"""Build three topic shelves from reports already stored on this PC."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Iterable

from kb_reports import app_data, bundle_exclusion_reason, safe_filename

SHELF = "책장"
STATE = "올린기록.json"
MAX_WORDS = 450_000
SECTORS = (
    "반도체", "전력·유틸리티", "조선", "자동차", "2차전지", "화학", "철강", "건설·건자재",
    "바이오·제약", "은행·금융", "증권·자산운용", "보험", "인터넷·플랫폼", "소프트웨어·AI",
    "통신", "미디어·엔터", "유통·소비재", "운송·물류", "방산·우주", "기계·로봇",
)
MERGE_SECTOR = {"2차전지": "화학", "철강": "화학", "운송·물류": "조선"}
CODE_RULES = {
    "005930": "반도체", "000660": "반도체", "000990": "반도체", "042700": "반도체",
    "005490": "철강", "051910": "화학", "006400": "2차전지", "373220": "2차전지",
    "005380": "자동차", "000270": "자동차", "009150": "반도체", "035420": "인터넷·플랫폼",
    "035720": "인터넷·플랫폼", "005930": "반도체", "030200": "통신", "017670": "통신",
    "105560": "은행·금융", "055550": "은행·금융", "086790": "은행·금융", "032830": "보험",
    "000100": "바이오·제약", "068270": "바이오·제약", "207940": "바이오·제약",
    "012450": "방산·우주", "047810": "방산·우주", "010140": "조선", "329180": "조선",
    "028260": "건설·건자재", "000720": "건설·건자재", "003550": "건설·건자재",
    "035900": "미디어·엔터", "041510": "미디어·엔터", "352820": "미디어·엔터",
    "035760": "미디어·엔터", "004170": "유통·소비재", "051900": "유통·소비재",
    "003670": "2차전지", "010950": "화학", "010130": "철강", "011200": "운송·물류",
    "003490": "운송·물류", "000815": "전력·유틸리티", "015760": "전력·유틸리티",
    "034020": "전력·유틸리티", "267260": "전력·유틸리티", "010120": "전력·유틸리티",
}
KEYWORD_RULES = (
    ("전력·유틸리티", r"전력|유틸리티|원전|원자력|전력망|송전|변압기|가스 발전|한국전력|한전"),
    ("반도체", r"반도체|메모리|HBM|파운드리|디램|낸드|팹리스|칩"),
    ("조선", r"조선|조선사|선박|해운|컨테이너선|탱커|벌크선|LNG선"),
    ("자동차", r"자동차|완성차|전기차|현대차|기아차|차량"),
    ("2차전지", r"2차전지|배터리|양극재|음극재|전해액|셀 업체"),
    ("바이오·제약", r"바이오|제약|신약|임상|의약품|바이오시밀러"),
    ("은행·금융", r"은행|금융지주|대출|예대|여신|저축은행"),
    ("보험", r"보험|손해율|생명보험|보험료"),
    ("증권·자산운용", r"증권사|자산운용|브로커리지|거래대금|IB 사업"),
    ("인터넷·플랫폼", r"플랫폼|인터넷|검색|커머스|네이버|카카오"),
    ("소프트웨어·AI", r"소프트웨어|인공지능|생성형 AI|AI 모델|클라우드|데이터센터"),
    ("통신", r"통신사|통신|5G|6G|무선 가입자"),
    ("미디어·엔터", r"엔터|음반|콘텐츠|방송|미디어|게임|웹툰"),
    ("유통·소비재", r"유통|소비재|화장품|면세점|백화점|식품|의류|소매"),
    ("운송·물류", r"항공|물류|운송|해운|택배|항만"),
    ("방산·우주", r"방산|방위산업|우주|미사일|항공엔진"),
    ("기계·로봇", r"기계|로봇|공작기계|자동화|장비"),
    ("화학", r"화학|석유화학|정유|정제마진|에틸렌"),
    ("철강", r"철강|철광석|열연|냉연|제철"),
    ("건설·건자재", r"건설|건자재|주택|분양|시멘트|건축"),
)
MACRO_WORDS = re.compile(r"금리|물가|환율|경기|경제|거시|인플레|성장률|고용|통화|재정|채권|주식시장|증시|밸류에이션|유동성|무역|관세|중앙은행|연준|국채|원자재|자산배분|시장전망", re.I)
DAILY_WORDS = re.compile(r"모닝코멘트|장마감코멘트|KB\s*데일리|데일리\s*시황|데일리\s*뉴스", re.I)


@dataclass
class Report:
    date: str
    source: str
    author: str
    title: str
    doc_id: str
    text: str
    sector: str = ""
    code: str = ""
    file: str = ""
    page_refs: list[tuple[int, str]] = field(default_factory=list)

    @property
    def words(self) -> int:
        return len(re.findall(r"\S+", self.text))


def classify(category: str, code: str, title: str, text: str = "") -> str:
    """Map known KB top categories first, then stock code, then title/body words."""
    c = category.casefold()
    if any(x in c for x in ("자산배분", "매크로", "경제", "시황")):
        return "__macro__"
    if code in CODE_RULES:
        return CODE_RULES[code]
    for sector, pattern in KEYWORD_RULES:
        if re.search(pattern, title, re.I):
            return sector
    leaf = category.rsplit(" / ", 1)[-1]
    for sector, pattern in KEYWORD_RULES:
        if re.search(pattern, leaf, re.I):
            return sector
    haystack = text[:1200]
    for sector, pattern in KEYWORD_RULES:
        if re.search(pattern, haystack, re.I):
            return sector
    if MACRO_WORDS.search(haystack):
        return "__macro__"
    return ""


def _date(value: str) -> str:
    m = re.search(r"(20\d{2})[-./](\d{1,2})[-./](\d{1,2})", value or "")
    return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}" if m else "날짜 확인 안 됨"


def _words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def _clean_text(text: str) -> str:
    # PDF text extraction occasionally emits the Unicode replacement glyph.
    return text.replace("\ufffd", "")


def _find_pdf(pdf_root: Path, doc_id: str, title: str = "") -> Path | None:
    matches = list(pdf_root.rglob(f"*{doc_id}*.pdf")) if doc_id else []
    if not matches and title:
        safe = safe_filename(title)[:45]
        matches = list(pdf_root.rglob(f"*{safe}*.pdf"))
    return matches[0] if matches else None


def _pdf_text(path: Path) -> tuple[str, list[tuple[int, str]]]:
    from pypdf import PdfReader
    pages = []
    for n, page in enumerate(PdfReader(str(path), strict=False).pages, 1):
        text = page.extract_text() or ""
        pages.append((n, text))
    return "\n\n".join(t for _, t in pages), pages


def _kb_reports(root: Path, unclassified: list[Report] | None = None) -> tuple[list[Report], Counter]:
    folder = root / "KB리서치"
    index = folder / "목록.csv"
    if not index.exists():
        return [], Counter()
    reports, omitted = [], Counter()
    with index.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    # Prefer the already extracted KB bundles. They preserve page labels and
    # avoid repeatedly parsing hundreds of PDFs on every build.
    bundled: dict[str, Report] = {}
    for bundle in folder.glob("*.md"):
        if bundle.name.startswith(("결과", "조사", "지시", "번들_")):
            continue
        text = bundle.read_text(encoding="utf-8")
        chunks = re.split(r"(?=^# )", text, flags=re.M)
        for chunk in chunks:
            head = re.search(r"^# (.+)$", chunk, re.M)
            dm = re.search(r"^- 날짜:\s*(.+)$", chunk, re.M)
            author = re.search(r"^- 쓴 사람:\s*(.+)$", chunk, re.M)
            ident = re.search(r"^- 문서 번호:\s*(.+)$", chunk, re.M)
            if not head or not dm or not ident:
                continue
            doc_id = ident.group(1).strip()
            if not doc_id or doc_id == "확인 안 됨" or doc_id in bundled:
                continue
            title = head.group(1).strip()
            page_refs = [(int(n), body) for n, body in re.findall(r"〔p\.(\d+)〕\n(.*?)(?=\n\n〔p\.\d+〕|\Z)", chunk, re.S)]
            body = "\n\n".join(part for _, part in page_refs).strip()
            if body:
                category = "자산배분/매크로" if bundle.name == "자산배분_매크로.md" else "산업/기업"
                sector = classify(category, "", title, body)
                if sector:
                    bundled[doc_id] = Report(_date(dm.group(1)), "KB증권", author.group(1).strip() if author else "확인 안 됨",
                                             title, doc_id, body, sector, "", str(bundle), page_refs)
    # Index once: doing a recursive glob for every one of the 270 rows makes this
    # build needlessly quadratic on the teacher's large PDF folder.
    pdf_by_id = {}
    for candidate in (folder / "pdf").rglob("*.pdf"):
        match = re.search(r"__(\d{10,}[A-Z]?)\.pdf$", candidate.name, re.I)
        if match:
            pdf_by_id[match.group(1)] = candidate
    if not pdf_by_id:
        for candidate in (folder / "pdf").rglob("*.pdf"):
            pdf_by_id[candidate.stem] = candidate
    for row in rows:
        reason = bundle_exclusion_reason(row)
        if reason or DAILY_WORDS.search(row.get("제목", "")):
            omitted[reason or "일일 시황·데일리"] += 1
            continue
        doc_id, title = row.get("documentid", ""), row.get("제목", "")
        if doc_id in bundled:
            existing = bundled[doc_id]
            # The list adds ticker/category metadata that the older bundle header lacks.
            existing.code = row.get("종목", "")
            existing.sector = classify(row.get("갈래", ""), existing.code, title, existing.text)
            if not existing.sector:
                omitted["분류못함"] += 1
                if unclassified is not None:
                    unclassified.append(existing)
                del bundled[doc_id]
            continue
        pdf = pdf_by_id.get(doc_id) or next((p for key, p in pdf_by_id.items() if doc_id and doc_id in key), None)
        if not pdf:
            omitted["PDF 없음"] += 1
            continue
        try:
            body, pages = _pdf_text(pdf)
        except Exception:
            omitted["PDF 읽기 실패"] += 1
            continue
        if not body.strip():
            omitted["PDF에서 글자 추출 안 됨"] += 1
            continue
        category = row.get("갈래", "")
        sector = classify(category, row.get("종목", ""), title, body)
        if not sector:
            omitted["분류못함"] += 1
            if unclassified is not None:
                unclassified.append(Report(_date(row.get("날짜", "")), "KB증권", row.get("쓴 사람", ""),
                                           title, doc_id or "확인 안 됨", body, "", row.get("종목", ""), str(pdf), pages))
            continue
        reports.append(Report(_date(row.get("날짜", "")), "KB증권", row.get("쓴 사람", ""), title,
                              doc_id or "확인 안 됨", body, sector, row.get("종목", ""), str(pdf), pages))
    reports.extend(bundled.values())
    return reports, omitted


def _read_public(root: Path, unclassified: list[Report] | None = None) -> tuple[list[Report], Counter]:
    folder, reports, omitted = root / "공개보고서", [], Counter()
    # Use canonical source files and never consume prior generated shelves.
    seen = set()
    for path in folder.glob("*.md"):
        if path.stem == "텔레그램_모음":
            continue  # per-channel files are the canonical sources
        if path.name.startswith(("결과", "조사", "검토용", "분류못함")):
            continue
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            continue
        # Each public bundle has headings with date/source metadata, or Telegram post headings.
        chunks = re.split(r"(?=^#(?:#)? )", content, flags=re.M)
        for chunk in chunks:
            heading = re.search(r"^#{1,2} (.+)$", chunk, re.M)
            if not heading:
                continue
            title = heading.group(1).strip()
            dm = re.search(r"(?:날짜|date):\s*(20\d{2}[-./]\d{1,2}[-./]\d{1,2})", chunk, re.I)
            day = _date(dm.group(1)) if dm else _date(title)
            sm = re.search(r"(?:낸 곳|출처|source):\s*([^\n]+)", chunk, re.I)
            source = sm.group(1).strip() if sm else ("텔레그램" if "텔레그램" in path.name else path.stem)
            am = re.search(r"쓴 사람:\s*([^\n]+)", chunk)
            im = re.search(r"문서 번호:\s*([^\n]+)", chunk)
            body = re.sub(r"^#{1,2} .*?$", "", chunk, count=1, flags=re.M).strip()
            if not body:
                continue
            dedupe = (day, title.strip(), source)
            if dedupe in seen:
                continue
            seen.add(dedupe)
            if DAILY_WORDS.search(title + " " + body[:250]):
                omitted["일일 시황·데일리"] += 1
                continue
            sector = classify("", "", title, body)
            if not sector:
                omitted["분류못함"] += 1
                if unclassified is not None:
                    unclassified.append(Report(day, source, am.group(1).strip() if am else "확인 안 됨", title,
                                               im.group(1).strip() if im else "확인 안 됨", body, "", file=str(path)))
                continue
            page_refs = [(int(n), part.strip()) for n, part in re.findall(r"〔p\.(\d+)〕\s*\n(.*?)(?=\n\s*〔p\.\d+〕|\Z)", body, re.S)]
            reports.append(Report(day, source, am.group(1).strip() if am else "확인 안 됨", title,
                                  im.group(1).strip() if im else "확인 안 됨", body, sector, file=str(path), page_refs=page_refs))
    return reports, omitted


def _special_reports(root: Path) -> list[Report]:
    reports = []
    # Howard Marks letters are grouped by publication decade.
    folder = root / "하워드막스" / "원문"
    if folder.exists():
        for path in folder.glob("*.txt"):
            m = re.match(r"(\d{4})-\d{2}-\d{2}_(.+)", path.name)
            if not m:
                continue
            year, title = int(m[1]), m[2].rsplit(".", 1)[0]
            reports.append(Report(f"{year:04d}-01-01", "하워드 막스 / 오크트리", "하워드 막스", title,
                                  path.stem, path.read_text(encoding="utf-8"), "__macro__", file=str(path)))
    one_page = root / "산업한장" / "반도체" / "반도체_한장.md"
    if one_page.is_file():
        reports.append(Report("2026-12-31", "우리 정리", "선생님", "[우리정리] 반도체 한장", "반도체_한장",
                              one_page.read_text(encoding="utf-8"), "반도체", file=str(one_page)))
    # User-authored notes explicitly requested for the macro/industry shelves.
    drive = Path("G:/내 드라이브/invest/docs/깊이보기")
    for name in ("시대비교/4_요인_총괄정리.md", "시대비교/5_시대표_총괄정리.md"):
        p = drive / name
        if p.is_file():
            reports.append(Report("날짜 확인 안 됨", "우리 정리", "선생님", p.stem, p.name,
                                  p.read_text(encoding="utf-8"), "__macro__", file=str(p)))
    return reports


def _stock_codes(root: Path) -> set[str]:
    codes = set()
    bases = [Path("C:/Users/lee21/Documents/GitHub/invest-sheet/docs/notes"),
             Path("G:/내 드라이브/invest/docs/깊이보기")]
    for base in bases:
        if not base.exists():
            continue
        for path in base.rglob("*.md"):
            text = path.name + "\n" + path.read_text(encoding="utf-8", errors="replace")[:5000]
            codes.update(re.findall(r"(?<!\d)(\d{6})(?!\d)", text))
            codes.update(x for x in re.findall(r"\b([A-Z]{1,5})\b", path.stem) if x not in {"MD", "PDF", "TXT"})
    return codes


def _sector_for(report: Report, tracked: set[str]) -> str:
    if report.sector == "__macro__":
        return report.sector
    # Individually shelved only when a stock note exists; otherwise keep it in industry.
    return report.sector


def partition_reports(reports: list[Report]) -> tuple[list[Report], list[Report]]:
    """Return disjoint macro and industry inputs; unclassified reports stay out."""
    macro = [r for r in reports if r.sector == "__macro__"]
    industries = [r for r in reports if r.sector and r.sector != "__macro__"]
    return macro, industries


def _entry(report: Report, stock: bool = False) -> str:
    source = "우리 정리" if report.source == "우리 정리" else report.source
    out = [f"## {report.title}", f"- 날짜: {report.date}", f"- 증권사·출처: {source}",
           f"- 쓴 사람: {report.author or '확인 안 됨'}", f"- 문서 번호: {report.doc_id or '확인 안 됨'}"]
    if report.page_refs:
        body = "\n\n".join(f"〔{report.date} {source} p.{page}〕\n{_clean_text(text)}" for page, text in report.page_refs)
    else:
        body = _clean_text(report.text.strip())
    out += ["", body, "", "---", ""]
    return "\n".join(out)


def _split_reports(reports: Iterable[Report], prefix: str, directory: Path, period: str | None = None) -> dict[Path, list[Report]]:
    groups: dict[Path, list[Report]] = defaultdict(list)
    for report in reports:
        key = "날짜 확인 안 됨"
        if re.match(r"20\d{2}-\d{2}", report.date):
            key = "전체"
        if period == "quarter" and re.match(r"20\d{2}-\d{2}", report.date):
            y, m = map(int, report.date[:7].split("-"))
            key = f"{y}년{(m - 1)//3 + 1}분기"
        elif period == "half" and re.match(r"20\d{2}-\d{2}", report.date):
            y, m = map(int, report.date[:7].split("-"))
            key = f"{y}년{'상' if m <= 6 else '하'}반기"
        path = directory / f"{prefix}_{key}.md"
        groups[path].append(report)
    result = {}
    for path, items in groups.items():
        chunks, current, words, part = [], [], 0, 1
        for report in items:
            entry = _entry(report)
            size = _words(entry)
            if current and words + size > MAX_WORDS:
                actual = path if part == 1 else path.with_name(path.stem + f"_{part}" + path.suffix)
                result[actual] = current
                current, words, part = [], 0, part + 1
            current.append(report)
            words += size
        if current:
            actual = path if part == 1 else path.with_name(path.stem + f"_{part}" + path.suffix)
            result[actual] = current
    return result


def build(root: Path | None = None) -> dict:
    root = root or app_data().parent
    out = root / SHELF
    for child in ("투자 1 거시경제 역사", "투자 2 산업별", "투자 3 종목별"):
        (out / child).mkdir(parents=True, exist_ok=True)
    # Earlier versions wrote unsplit *_전체.md files. Remove only files that
    # have this builder's matching generated heading so stale sources do not
    # remain alongside the new half-year sources.
    for stale in (out / "투자 2 산업별").glob("*_전체.md"):
        try:
            first = stale.read_text(encoding="utf-8").splitlines()[0]
        except (OSError, IndexError, UnicodeError):
            continue
        if first == f"# {stale.stem}":
            stale.unlink()
    unclassified: list[Report] = []
    kb, omitted = _kb_reports(root, unclassified)
    public, public_omit = _read_public(root, unclassified)
    omitted.update(public_omit)
    special = _special_reports(root)
    reports = kb + public + special
    tracked = _stock_codes(root)
    macro, industries = partition_reports(reports)
    # Howard letters are chronological by decade, and the two local summary files are branded.
    for r in macro:
        if r.source == "우리 정리":
            r.title = "[우리정리] " + r.title
    macro_groups: dict[Path, list[Report]] = {}
    regular = [r for r in macro if r.source != "하워드 막스 / 오크트리"]
    macro_groups.update(_split_reports(regular, "거시", out / "투자 1 거시경제 역사", "quarter"))
    for decade in sorted({int(r.date[:4]) // 10 * 10 for r in macro if r.source == "하워드 막스 / 오크트리"}):
        macro_groups[out / "투자 1 거시경제 역사" / f"하워드막스_{decade}년대.md"] = [r for r in macro if r.source == "하워드 막스 / 오크트리" and int(r.date[:4]) // 10 * 10 == decade]
    industry_groups: dict[Path, list[Report]] = {}
    for sector in SECTORS:
        sector_reports = [r for r in industries if MERGE_SECTOR.get(r.sector, r.sector) == sector]
        # Pick stock-specific reports only if a matching ticker note exists; this list is deliberately bounded.
        separate = [r for r in sector_reports if (r.code and r.code in tracked) or
                    any(re.search(rf"\b{re.escape(symbol)}\b", r.title, re.I) for symbol in tracked if symbol.isalpha())]
        rest = [r for r in sector_reports if r not in separate]
        if rest:
            industry_groups.update(_split_reports(rest, sector, out / "투자 2 산업별", "half"))
        if separate:
            stock_dir = out / "투자 3 종목별"
            by_code: dict[str, list[Report]] = defaultdict(list)
            for report in separate:
                by_code[report.code].append(report)
            for code, entries in by_code.items():
                name = safe_filename(entries[0].title.split("(")[0].strip())
                industry_groups.setdefault(out / "투자 2 산업별" / f"{sector}_종목별글.md", [])
                # Emit stock shelf and an index of omitted titles in the industry file.
                stock_path = stock_dir / f"{name}_{code}.md"
                macro_groups[stock_path] = entries
                industry_groups[out / "투자 2 산업별" / f"{sector}_종목별글.md"].extend(entries)
    written = {}
    for path, items in {**macro_groups, **industry_groups}.items():
        # Titles only in industry index when duplicated into stock shelf.
        if path.name.endswith("_종목별글.md"):
            body = "# 종목별 책장에 있는 글\n\n" + "\n".join(f"- {r.title} ({r.date}, {r.doc_id})" for r in items) + "\n"
            word_count = _words(body)
        else:
            body = f"# {path.stem}\n\n" + "".join(_entry(r) for r in sorted(items, key=lambda x: (x.date, x.title)))
            word_count = _words(body)
        path.write_text(body, encoding="utf-8", newline="\n")
        written[str(path)] = {"sources": len(items), "words": word_count, "sha256": hashlib.sha256(body.encode()).hexdigest()}
    # Save records for uploading without marking freshly built outputs as uploaded.
    (out / "책장요약.json").write_text(json.dumps(written, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "분류못함.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["날짜", "출처", "쓴 사람", "제목", "문서 번호", "원본 파일", "이유"])
        for r in unclassified: w.writerow([r.date, r.source, r.author, r.title, r.doc_id, r.file, "산업·거시 분류 규칙과 일치하지 않음"])
    image_pdfs = sorted((root / "산업한장").rglob("*한국투자*.pdf"))
    with (out / "그림PDF_따로올릴목록.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(["산업", "파일", "올릴 곳", "이유"])
        for pdf in image_pdfs:
            sector = "반도체" if "반도체" in str(pdf) else "산업 확인 필요"
            w.writerow([sector, str(pdf), "투자 2 산업별", "그림 중심 PDF라 글 묶음에 넣지 않음"])
    write_result(out, reports, macro_groups, industry_groups, omitted, unclassified)
    return {"reports": len(reports), "omitted": dict(omitted), "unclassified": len(unclassified), "files": written}


def changed(root: Path | None = None) -> list[Path]:
    root = root or app_data().parent
    out = root / SHELF
    summary = out / "책장요약.json"
    state_path = out / STATE
    if not summary.exists(): return []
    outputs = json.loads(summary.read_text(encoding="utf-8"))
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    return [Path(p) for p, meta in outputs.items() if state.get(p) != meta["sha256"]]


def mark_uploaded(paths: list[str], root: Path | None = None) -> int:
    root = root or app_data().parent; out = root / SHELF
    summary = json.loads((out / "책장요약.json").read_text(encoding="utf-8"))
    state_path = out / STATE
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    for raw in paths:
        path = Path(raw)
        key = str(path if path.is_absolute() else out / path)
        if key not in summary: raise ValueError(f"책장 결과에 없는 파일: {raw}")
        state[key] = summary[key]["sha256"]
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(paths)


def write_result(out: Path, reports: list[Report], macro, industry, omitted: Counter, unresolved: list[Report]) -> None:
    lines = ["# 책장 만들기 결과", "", f"- 읽은 글: {len(reports)}건", f"- 분류못함: {len(unresolved)}건", "", "## 책장별 소스 수·낱말 수", ""]
    lines.append("| 책장 파일 | 소스 수 | 낱말 수 |")
    lines.append("|---|---:|---:|")
    summary = json.loads((out / "책장요약.json").read_text(encoding="utf-8"))
    for p, meta in sorted(summary.items()): lines.append(f"| {Path(p).relative_to(out)} | {meta['sources']} | {meta['words']} |")
    written = sum(v["sources"] for v in summary.values())
    unavailable = omitted.get("PDF 없음", 0)
    excluded = sum(v for reason, v in omitted.items() if reason != "PDF 없음" and reason != "분류못함")
    not_classified = omitted.get("분류못함", 0)
    considered = len(reports) + excluded + not_classified
    lines += ["", "## 건수 맞춤", "", f"- 읽어 분류한 글: {len(reports)}", f"- 책장에 넣은 글: {written}",
              f"- 뺀 글: {excluded} ({', '.join(f'{k} {v}' for k,v in omitted.items() if k not in {'PDF 없음', '분류못함'}) or '없음'})",
              f"- 분류못함: {not_classified}", f"- 목록에만 있고 PDF를 받지 않아 이번에 읽지 않은 건: {unavailable}",
              f"- 확인식: 읽어 본 글 {considered} = 책장 {written} + 뺀 글 {excluded} + 분류못함 {not_classified}",
              f"- 목록 후보 전체(미수집 포함): {considered + unavailable}", "", "## 산업별 제목 표본", ""]
    for sector in SECTORS:
        items = [r for r in reports if MERGE_SECTOR.get(r.sector, r.sector) == sector]
        if items: lines += [f"### {sector} ({len(items)}건)", ""] + [f"- {r.title}" for r in items[:5]] + [""]
    lines += ["## 분류가 애매한 규칙", "", "- 산업/기업 갈래는 종목코드가 있으면 코드표를 먼저 적용하고, 나머지는 제목·본문의 산업 낱말을 적용했습니다.", "- 여러 산업에 걸치는 주제는 코드가 없는 경우 제목·본문에서 먼저 만난 규칙으로 한 곳에 넣었습니다.", "- 어떤 산업 규칙에도 맞지 않으면 `분류못함.csv`에 남겼습니다.", ""]
    (out / "결과.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build"); sub.add_parser("changed")
    mark = sub.add_parser("mark-uploaded"); mark.add_argument("files", nargs="+")
    args = parser.parse_args(argv)
    if args.command == "build":
        result = build(); print(f"책장 생성: {result['reports']}건, 분류못함 {result['unclassified']}건")
    elif args.command == "changed":
        for path in changed(): print(path)
    else:
        print(f"올린 기록 {mark_uploaded(args.files)}건 갱신")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
