"""Build three topic shelves from reports already stored on this PC."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Iterable

from kb_reports import app_data, bundle_exclusion_reason, safe_filename

SHELF = "책장"
STATE = "올린기록.json"
SUMMARY = "책장요약.json"
MAX_WORDS = 450_000
SHELF_DIRS = ("투자 1 거시경제 역사", "투자 2 산업별", "투자 3 종목별")

MACRO_GROUPS = (
    "거시·전략",
    "채권·신용",
    "중국·신흥국",
    "원자재·환율·가상자산",
    "기업·주주 제도",
)

# KB 갈래 끝부분 → (책장 종류, 세부 이름). 본문을 보지 않고 목록 갈래만으로 정한다.
KB_MACRO_LEAF = {
    "매크로": "거시·전략",
    "미국경제": "거시·전략",
    "한국경제": "거시·전략",
    "자산배분": "거시·전략",
    "미국 전략": "거시·전략",
    "주식전략": "거시·전략",
    "주식시황": "거시·전략",
    "계량분석": "거시·전략",
    "국내채권": "채권·신용",
    "국내크레딧": "채권·신용",
    "해외채권": "채권·신용",
    "중국 전략": "중국·신흥국",
    "인디아": "중국·신흥국",
    "원자재": "원자재·환율·가상자산",
    "환율": "원자재·환율·가상자산",
    "부동산/리츠": "원자재·환율·가상자산",
    "가상자산": "원자재·환율·가상자산",
}

KB_INDUSTRY_LEAF = {
    "반도체": "반도체·IT부품",
    "IT부품장비": "반도체·IT부품",
    "IT하드웨어": "반도체·IT부품",
    "디스플레이": "반도체·IT부품",
    "IT소프트웨어": "소프트웨어·AI",
    "유틸리티": "전력",
    "정유": "철강·비철·정유·화학",
    "화학": "철강·비철·정유·화학",
    "철강/비철금속": "철강·비철·정유·화학",
    "운송": "운송",
    "조선": "조선",
    "건설": "건설·건자재",
    "자동차/부품": "자동차",
    "제약/바이오": "바이오·제약",
    "통신": "통신",
    "은행": "은행·보험·증권",
    "보험": "은행·보험·증권",
    "증권": "은행·보험·증권",
    "인터넷": "인터넷·게임·미디어",
    "게임": "인터넷·게임·미디어",
    "미디어": "인터넷·게임·미디어",
    "엔터/레저": "엔터·레저",
    "음식료": "음식료·의류",
    "섬유/의류": "음식료·의류",
    "화장품": "화장품·의료기기",
    "의료기기": "화장품·의료기기",
}

# 기계·지주회사·스몰캡·비상장·해외 기업 제목 판별용(본문은 보지 않음)
TITLE_SECTOR_RULES = (
    ("바이오·제약", r"바이오|제약|신약|치매약|임상|원료의약품|생체소재|인체조직|X선|헬스케어|수술용\s*로봇"),
    ("전력", r"전력|전기화|데이터센터\s*전력|원전|원자력|변압기|송배전|파워\s*&\s*제어|ESS|충전사업|가스발전|LNG\s*시장"),
    ("반도체·IT부품", r"반도체|메모리|HBM|디램|DRAM|낸드|NAND|파운드리|기판|PR\s*소재|팹|웨이퍼|소부장|RF\s*필터"),
    ("소프트웨어·AI", r"소프트웨어|SaaS|AI\s*에이전트|사이버\s*보안|클라우드|AX\s*토탈|AIDC"),
    ("방산·기계·로봇", r"방산|방위산업|미사일|잠수함|무기|우주|로봇|로보틱스|휴머노이드|굴착기|공작기계|기계산업|레이저"),
    ("조선", r"조선|선박|신조선|LNG선|컨테이너선"),
    ("운송", r"운송|해운|항공|물류|컨테이너"),
    ("자동차", r"자동차|완성차|전기차|타이어|모빌리티|자율주행"),
    ("철강·비철·정유·화학", r"철강|비철|석유화학|정유|정제마진|화학|이차전지|2차전지|배터리|구리|리튬|스포듀민"),
    ("건설·건자재", r"건설|건자재|주택|인프라|시멘트"),
    ("은행·보험·증권", r"은행|금융지주|보험|증권|기타금융|BDC"),
    ("인터넷·게임·미디어", r"인터넷|게임|미디어|광고|웹툰|콘텐츠"),
    ("엔터·레저", r"엔터|레저|공연|카지노|호텔|관광|K-?Pop|크루즈|여행"),
    ("화장품·의료기기", r"화장품|뷰티|의료기기|미용"),
    ("음식료·의류", r"음식료|식품|유통|소매|의류|패션|소비재"),
    ("통신", r"통신|5G|6G"),
)

# 종목목록.csv의 산업 이름을 책장 산업 파일 이름으로 맞춘다.
STOCK_INDUSTRY_ALIAS = {
    "반도체": "반도체·IT부품",
    "미디어·엔터": "인터넷·게임·미디어",
}

BROKER_NAME_RE = re.compile(r"(?:KB|메리츠|신한투자|한국투자|한투|삼성|미래에셋|NH투자|키움|하나|대신|유안타)\s*증권", re.I)

# 텔레그램 채널 맡은 분야(먼저 채널을 보고, 여러 분야를 다루는 채널만 말머리·제목으로 가름)
TELEGRAM_CHANNEL_RULES = {
    "KB_EPC_MJ": "건설·건자재",
    "bioksm": "바이오·제약",
    "s_esthermobility": "자동차",
    "shinhan_park": "자동차",  # 제목에 철강·금속이 주인공이면 철강·비철·정유·화학
    "shinhanconsumer": "화장품·의료기기",
    "kmj_retailcosmetics": "화장품·의료기기",
    "KISemicon": "반도체·IT부품",
    "jw_tech": "반도체·IT부품",
    "thetransport": "운송",
    "enc210406": "조선",  # 조선/방산 담당
    "eqmirae": "__macro__:거시·전략",
    "mk81_koreainvestment": "__macro__:거시·전략",
    "ehdwl": "__overseas__",
    "meritz_research": "__multi__",
    "shsmallcap": "__smallcap__",
}

# 공개 보고서 폴더에서 읽을 파일만 명시(지시서·결과·조사·텔레그램_모음.md 제외)
PUBLIC_FIXED_FILES = {
    "자본시장연구원.md": "자본시장연구원",
    "KDI.md": "KDI",
    "토스증권.md": "토스",
}
TELEGRAM_FILE_RE = re.compile(r"^텔레그램_([^_]+)_(.+)\.md$")

# 시장 시황 묶음·주간 모음 등은 단일 종목 글로 빼지 않는다.
MARKET_WRAP_RE = re.compile(
    r"KB\s*Global\s*Tracker\+|KB\s*ETF\+|KB\s*China\s*Theme|KB\s*Research\s*Calendar|"
    r"KB\s*월간\s*비상장|KB\s*비상장\s*Tracker\+|Biopharma\s*Deals|"
    r"\bWeekly\b|Bi-?weekly|뉴스\s*정리|연말\s*쇼핑행사",
    re.I,
)
DAILY_WORDS = re.compile(r"모닝코멘트|장마감코멘트|KB\s*데일리|데일리\s*시황|데일리\s*뉴스", re.I)

# 단일 종목 주인공 판별 때 제목 앞부분에서 걷어 낼 머리말
TITLE_PREFIX_RE = re.compile(
    r"^(?:\s*(?:"
    r"\[\s*(?=(?:AI\s*실적속보|실적속보)\s*:)|"
    r"\[[^\]]*\]\s*|"
    r"\d{1,2}/\d{1,2}\s*|"
    r"AI\s*실적속보\s*:\s*|"
    r"글로벌기업\+\s*|"
    r"KB\s*이슈\s*플러스\s*|"
    r"#{1,2}\s*|"
    r"『\s*|"
    r"◆\s*|"
    r"▶\s*|"
    r"★\s*"
    r"))+",
)

SHORT_SOURCE_MAP = {
    "KB증권": "KB",
    "토스증권": "토스",
    "KDI": "KDI",
    "자본시장연구원": "자본시장연구원",
}

INDUSTRY_FALLBACK_MERGE_MIN = 3
CANONICAL_UNMERGED = {"그 밖의 회사", "해외 기업 그 밖", "ESG·기후·에너지전환"}


@dataclass
class StockInfo:
    name: str
    code: str
    aliases: list[str]
    industry: str

    @property
    def terms(self) -> list[str]:
        items = [self.name, *self.aliases]
        return sorted({x.strip() for x in items if x.strip() and len(x.strip()) >= 2}, key=len, reverse=True)


@dataclass
class Report:
    date: str
    source: str
    author: str
    title: str
    doc_id: str
    text: str
    shelf: str = ""  # "macro" | "industry" | "stock" | ""
    group: str = ""  # 거시 묶음명 / 산업명 / 종목 파일명
    code: str = ""
    category: str = ""
    file: str = ""
    channel: str = ""
    stock_name: str = ""
    is_summary: bool = False
    page_refs: list[tuple[int, str]] = field(default_factory=list)

    @property
    def words(self) -> int:
        return _words(self.text)

    @property
    def page_source(self) -> str:
        return SHORT_SOURCE_MAP.get(self.source, self.source)


def _date(value: str) -> str:
    m = re.search(r"(20\d{2})[-./](\d{1,2})[-./](\d{1,2})", value or "")
    return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}" if m else "날짜 확인 안 됨"


def _words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def _clean_text(text: str) -> str:
    return text.replace("\ufffd", "")


def _split_pages(chunk: str) -> list[tuple[int, str]]:
    """Extract 〔p.N〕 markers whether at start of body or separated by blank lines."""
    pattern = re.compile(r"(?:^|\n)〔p\.(\d+)〕\s*\n(.*?)(?=\n+〔p\.\d+〕|\Z)", re.S)
    return [(int(n), body.strip()) for n, body in pattern.findall(chunk)]


def load_stocks(root: Path) -> list[StockInfo]:
    path = root / SHELF / "종목목록.csv"
    if not path.is_file():
        return []
    stocks = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            name = (row.get("이름") or "").strip()
            if not name:
                continue
            code = (row.get("코드") or "").strip()
            aliases = [x.strip() for x in (row.get("다른이름") or "").split("|") if x.strip()]
            industry = (row.get("산업") or "").strip()
            stocks.append(StockInfo(name=name, code=code, aliases=aliases, industry=industry))
    return stocks


def _term_boundary_pattern(term: str) -> re.Pattern[str]:
    esc = re.escape(term)
    # 한글 조사(은/는/이/가/을/를/의/에/와/과/도)는 허용하되, 합성 회사명 일부 오탐은 막는다.
    return re.compile(rf"(?<![가-힣A-Za-z0-9]){esc}(?:[은는이가을를의에와과도]|(?![가-힣A-Za-z0-9]))", re.I)


def match_protagonist_stock(title: str, stocks: list[StockInfo]) -> StockInfo | None:
    """Return the tracked stock only when it is clearly the protagonist of the title."""
    if not title or not stocks or MARKET_WRAP_RE.search(title):
        return None
    cleaned = TITLE_PREFIX_RE.sub("", title).strip()
    if not cleaned:
        return None

    # 1) "회사명 (티커 US)" 또는 "회사명 (6자리 코드)" 꼴은 단일 기업 분석으로 본다.
    for stock in stocks:
        if not stock.code:
            continue
        code_esc = re.escape(stock.code)
        code_re = re.compile(rf"\(\s*{code_esc}(?:\s+US|\.[A-Z]{{2}})?\s*(?:/[^)]*)?\)", re.I)
        if code_re.search(cleaned):
            for term in stock.terms:
                if _term_boundary_pattern(term).search(cleaned):
                    return stock

    # 2) 복수 추적 종목이 제목에 함께 나오면 비교 글일 수 있으므로 단일 종목에서 제외한다.
    mentioned = []
    for stock in stocks:
        if any(_term_boundary_pattern(term).search(cleaned) for term in stock.terms):
            mentioned.append(stock)
    if len(mentioned) >= 2:
        return None

    # 3) 제목 앞머리(또는 "소프트웨어: 회사명 …" 같은 단일 분야 콜론 뒤)에 주인공으로 오는 경우만 채택.
    candidates = [cleaned]
    if ":" in cleaned:
        left, right = cleaned.split(":", 1)
        left_s = left.strip()
        # 왼쪽이 짧은 분야 라벨(1~2어절)이고 회사명 쉼표 나열이 아닐 때만 오른쪽 앞머리를 본다.
        if len(left_s) <= 15 and "," not in left_s and re.fullmatch(r"[가-힣A-Za-z/·\s]+", left_s):
            candidates.append(right.strip())

    for cand in candidates:
        # "다른회사, 추적회사 …" 는 앞의 다른 회사가 주인공이므로 제외.
        head_seg = cand.split(",", 1)[0].strip() if "," in cand else cand
        for stock in mentioned:
            for term in stock.terms:
                # "회사명과 다른주제의…" 같은 병렬 결합은 단일 종목 주인공에서 뺀다.
                m = re.match(rf"^{re.escape(term)}(?:[은는이가을를의에도]|(?![가-힣A-Za-z0-9]))", head_seg, re.I)
                if m:
                    after = cand[m.end():].lstrip()
                    if re.match(r"^(?:검색량|지도|뉴스\s*모음|트렌드\s*차트)", after):
                        continue
                    return stock
    return None


def verify_stock_codes_with_kb(stocks: list[StockInfo], kb_rows: list[dict]) -> list[dict]:
    """Compare 종목목록.csv codes against KB 목록.csv titles like '이름 (TICKER US)' or '이름 (123456)'."""
    checks = []
    for stock in stocks:
        found_tickers: Counter[str] = Counter()
        for row in kb_rows:
            title = row.get("제목", "")
            for term in stock.terms:
                m = re.search(rf"(?<![가-힣A-Za-z0-9]){re.escape(term)}\s*\(\s*([A-Z0-9]{{1,6}})(?:\s+US|\.[A-Z]{{2}})?\s*\)", title, re.I)
                if m:
                    found_tickers[m.group(1).upper()] += 1
                    break
        if found_tickers:
            kb_code, count = found_tickers.most_common(1)[0]
            expected = stock.code.upper()
            checks.append({
                "name": stock.name,
                "csv_code": expected,
                "kb_code": kb_code,
                "count": count,
                "match": (not expected) or expected == kb_code,
            })
        else:
            checks.append({
                "name": stock.name,
                "csv_code": stock.code.upper(),
                "kb_code": "KB 목록 표기 없음",
                "count": 0,
                "match": True,
            })
    return checks


def _title_sector(title: str, default: str = "") -> str:
    cleaned = BROKER_NAME_RE.sub("", title)
    cleaned = re.sub(r"^\[[^\]]+\]\s*", "", cleaned)
    for sector, pattern in TITLE_SECTOR_RULES:
        if re.search(pattern, cleaned, re.I):
            return sector
    return default


def classify_kb(category: str, title: str) -> tuple[str, str]:
    """Classify a KB report strictly from 목록.csv category and title (never body text)."""
    cat = (category or "").strip()
    leaf = cat.rsplit(" / ", 1)[-1].strip() if cat else ""

    if leaf in KB_MACRO_LEAF:
        return "macro", KB_MACRO_LEAF[leaf]
    if "시황코멘트" in cat:
        if "비상장 포커스" in title:
            return "industry", _title_sector(title, "그 밖의 회사")
        return "macro", "거시·전략"
    if leaf == "ESG" or cat.endswith("/ ESG"):
        if re.search(r"전력|전기화|데이터센터\s*전력", title, re.I):
            return "industry", "전력"
        return "industry", "ESG·기후·에너지전환"
    if leaf in KB_INDUSTRY_LEAF:
        return "industry", KB_INDUSTRY_LEAF[leaf]
    if leaf == "기계":
        return "industry", _title_sector(title, "그 밖의 회사")
    if leaf in {"지주회사", "스몰캡", "비상장기업", "기타발간"}:
        return "industry", _title_sector(title, "그 밖의 회사")
    if leaf in {"미국 산업/기업", "일본 산업/기업", "중국 산업/기업"}:
        if MARKET_WRAP_RE.search(title):
            return "industry", "해외 기업 그 밖"
        return "industry", _title_sector(title, "해외 기업 그 밖")
    if leaf == "종목/이슈테마 코멘트":
        return "industry", _title_sector(title, "그 밖의 회사")
    return "", ""


def classify_public(source_tag: str, title: str) -> tuple[str, str]:
    if source_tag == "자본시장연구원":
        if re.search(r"기업가치\s*제고|경영권\s*분쟁", title):
            return "macro", "기업·주주 제도"
        if re.search(r"국고채|채권|크레딧", title):
            return "macro", "채권·신용"
        if re.search(r"증권사", title):
            return "industry", "은행·보험·증권"
        return "macro", "거시·전략"
    if source_tag == "KDI":
        return "macro", "거시·전략"
    if source_tag == "토스":
        if re.search(r"반도체", title):
            return "industry", "반도체·IT부품"
        return "macro", "거시·전략"
    return "", ""


def classify_telegram(channel: str, first_line: str, title: str) -> tuple[str, str]:
    rule = TELEGRAM_CHANNEL_RULES.get(channel)
    if rule and rule.startswith("__macro__:"):
        target = rule.split(":", 1)[1]
        if channel == "eqmirae" and re.search(r"중국|인디아|신흥국", title):
            return "macro", "중국·신흥국"
        return "macro", target
    if rule == "__overseas__":
        prefix = title.split(":", 1)[0] if ":" in title else title
        if re.search(r"비트코인|가상자산|원자재|환율", prefix):
            return "macro", "원자재·환율·가상자산"
        if re.search(r"금융|은행|보험|증권", prefix):
            return "industry", "은행·보험·증권"
        if re.search(r"인터넷|미디어|엔터|플랫폼|게임", prefix):
            return "industry", "인터넷·게임·미디어"
        if re.search(r"소프트웨어|사이버\s*보안|클라우드", prefix):
            return "industry", "소프트웨어·AI"
        if re.search(r"반도체|칩|메모리", prefix):
            return "industry", "반도체·IT부품"
        if re.search(r"우주|로봇|방산|테마", prefix):
            return "industry", "방산·기계·로봇"
        if re.search(r"바이오|제약|헬스케어", prefix):
            return "industry", "바이오·제약"
        if re.search(r"자동차|전기차|모빌리티", prefix):
            return "industry", "자동차"
        if re.search(r"전력|에너지|원전|유틸리티", prefix):
            return "industry", "전력"
        if re.search(r"화학|정유|배터리|철강", prefix):
            return "industry", "철강·비철·정유·화학"
        if re.search(r"항공|해운|물류|운송", prefix):
            return "industry", "운송"
        if re.search(r"크루즈|여행|호텔|카지노", prefix):
            return "industry", "엔터·레저"
        if re.search(r"최근\s*시장의\s*변동성", title):
            return "macro", "거시·전략"
        return "industry", "해외 기업 그 밖"
    if rule == "__multi__":
        head = first_line
        body_title = re.sub(r"^\[[^\]]+\]\s*", "", title).strip()
        if "MERITZ Strategy Daily" in head or re.search(r"경제분석|투자전략|퀀트/ETF", head):
            return "macro", "거시·전략"
        if re.search(r"채권분석|채권전략", head):
            return "macro", "채권·신용"
        if re.search(r"음식료|유통", head):
            return "industry", "음식료·의류"
        if re.search(r"반도체|디스플레이|전기전자|IT부품", head):
            return "industry", "반도체·IT부품"
        if re.search(r"통신/우주/미디어", head):
            if re.search(r"우주|위성", body_title):
                return "industry", "방산·기계·로봇"
            if re.search(r"미디어|OTT|방송|광고", body_title):
                return "industry", "인터넷·게임·미디어"
            return "industry", "통신"
        if re.search(r"인터넷/게임|인터넷|게임|미디어", head):
            return "industry", "인터넷·게임·미디어"
        if re.search(r"조선/방산|조선/기계", head):
            if re.search(r"방산|방위|무기|전차|미사일|기계|로봇", body_title):
                return "industry", "방산·기계·로봇"
            return "industry", "조선"
        if re.search(r"엔터/레저", head):
            return "industry", "엔터·레저"
        if re.search(r"이차전지|석유화학|철강|금속|화학|정유", head):
            return "industry", "철강·비철·정유·화학"
        if re.search(r"금융|은행|보험|증권", BROKER_NAME_RE.sub("", head)):
            return "industry", "은행·보험·증권"
        if re.search(r"제약/바이오|바이오", head):
            return "industry", "바이오·제약"
        if re.search(r"화장품|생활소비재", head):
            return "industry", "화장품·의료기기"
        if re.search(r"비상장", head):
            return "industry", _title_sector(body_title, "그 밖의 회사")
        return "industry", _title_sector(body_title, "그 밖의 회사")
    if rule == "__smallcap__":
        body_title = re.sub(r"^\[[^\]]+\]\s*", "", title).strip()
        if "의료기기" in first_line:
            return "industry", "화장품·의료기기"
        if "기타금융" in first_line:
            return "industry", "은행·보험·증권"
        if "퀀트팀" in first_line:
            return "macro", "거시·전략"
        if "AI·로보틱스" in first_line:
            return "industry", _title_sector(body_title, "소프트웨어·AI")
        return "industry", _title_sector(body_title, "그 밖의 회사")
    if channel == "shinhan_park":
        if re.search(r"철강|비철|금속|구리|리튬|스포듀민|제련|머트리얼즈", title) and "자동차" not in title:
            return "industry", "철강·비철·정유·화학"
        return "industry", "자동차"
    if channel == "shinhanconsumer":
        if re.search(r"음식료|식품|라면|제과", title):
            return "industry", "음식료·의류"
        return "industry", "화장품·의료기기"
    if channel == "enc210406":
        if re.search(r"원전|코즐로두이|SMR|냉각시스템|데이터센터", title):
            return "industry", "전력"
        if re.search(r"방산|방위|수권법|미사일|무기|전차|K-?방산", title) and "조선" not in title:
            return "industry", "방산·기계·로봇"
        return "industry", "조선"
    if rule:
        return "industry", rule
    return "", ""


def _extract_telegram_title(body: str, fallback: str) -> tuple[str, str]:
    """Return (first_meaningful_line, display_title) for a Telegram post body."""
    lines = []
    for raw in body.splitlines():
        s = raw.strip()
        if not s or s.startswith(("- ", "[원본", "http://", "https://", "보고서 링크", "* 리포트 링크", "▼[자료", "자료 링크")):
            continue
        if re.fullmatch(r"[=\-_*#·•▶📈🔔🚀⭐️📊📌🔎💡✅❌🔥]+", s):
            continue
        if s in {"[", "]", "→", "pinned «"}:
            continue
        lines.append(s)
    if not lines:
        return fallback, fallback
    first = lines[0]
    # "[메리츠증권 ...]" 처럼 소속만 적힌 줄 다음 줄이 진짜 제목이다.
    if re.fullmatch(r"\[[^\]]+\]", first) and len(lines) >= 2:
        second = lines[1]
        if second in {"▶", "★", "📈", "🔔"} and len(lines) >= 3:
            second = lines[2]
        return first, f"{first} {second}"[:120]
    if first.startswith("2026.") and len(lines) >= 2:
        return first, lines[1][:120]
    return first, first[:120]


def _kb_pdf_index(folder: Path) -> dict[str, Path]:
    pdf_by_id: dict[str, Path] = {}
    pdf_root = folder / "pdf"
    if not pdf_root.exists():
        return pdf_by_id
    for candidate in pdf_root.rglob("*.pdf"):
        match = re.search(r"__(\d{10,}[A-Z]?)\.pdf$", candidate.name, re.I)
        if match:
            pdf_by_id[match.group(1)] = candidate
    return pdf_by_id


def _pdf_text(path: Path) -> tuple[str, list[tuple[int, str]]]:
    from pypdf import PdfReader

    pages = []
    for n, page in enumerate(PdfReader(str(path), strict=False).pages, 1):
        pages.append((n, page.extract_text() or ""))
    return "\n\n".join(t for _, t in pages), pages


def _kb_reports(root: Path, unclassified: list[Report]) -> tuple[list[Report], Counter, list[dict], dict[str, int]]:
    folder = root / "KB리서치"
    index = folder / "목록.csv"
    if not index.exists():
        return [], Counter(), [], {"pdfs": 0, "excluded_pdfs": 0}
    with index.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    row_by_id = {r.get("documentid", "").strip(): r for r in rows if r.get("documentid", "").strip()}
    pdf_by_id = _kb_pdf_index(folder)
    pdf_by_day_title: dict[tuple[str, str], tuple[str, Path]] = {}
    for did, p in pdf_by_id.items():
        day = p.stem.partition("_")[0]
        title = p.stem.partition("_")[2].rpartition("__")[0]
        if day and title:
            pdf_by_day_title[(day, title)] = (did, p)

    bundled: dict[str, Report] = {}
    for bundle in sorted(folder.glob("*.md")):
        if bundle.name.startswith(("결과", "조사", "지시", "번들_")):
            continue
        text = bundle.read_text(encoding="utf-8")
        # 본문 표 머리도 "# 날짜 업체명 …" 처럼 시작한다. 바로 밑에 "- 날짜:" 가 있는 것만 새 글로 본다.
        for chunk in re.split(r"(?=^# [^\n]+\n\s*- 날짜:)", text, flags=re.M):
            head = re.search(r"^# (.+)$", chunk, re.M)
            dm = re.search(r"^- 날짜:\s*(.+)$", chunk, re.M)
            author = re.search(r"^- 쓴 사람:\s*(.+)$", chunk, re.M)
            ident = re.search(r"^- 문서 번호:\s*(.+)$", chunk, re.M)
            if not head or not dm or not ident:
                continue
            title = head.group(1).strip()
            day = _date(dm.group(1))
            doc_id = ident.group(1).strip()
            if doc_id == "확인 안 됨" and (day, safe_filename(title)) in pdf_by_day_title:
                doc_id = pdf_by_day_title[(day, safe_filename(title))][0]
            if not doc_id or doc_id in bundled:
                continue
            page_refs = _split_pages(chunk)
            body = "\n\n".join(part for _, part in page_refs).strip()
            if not body:
                continue
            bundled[doc_id] = Report(
                date=day,
                source="KB증권",
                author=author.group(1).strip() if author else "확인 안 됨",
                title=title,
                doc_id=doc_id,
                text=body,
                file=str(bundle),
                page_refs=page_refs,
            )

    reports: list[Report] = []
    omitted: Counter = Counter()
    seen_ids: set[str] = set()
    excluded_pdfs = 0

    for row in rows:
        doc_id = row.get("documentid", "").strip()
        title = row.get("제목", "").strip()
        reason = bundle_exclusion_reason(row)
        if not reason and re.match(r"US Market Pulse|KB Asia Market Headline", title):
            reason = "매일 나오는 해외 장 요약"  # 역사 책장에 쌓이면 찾기만 어려워진다
        if reason:
            omitted[reason] += 1
            seen_ids.add(doc_id)  # 아래 "목록에 없는 글"로 다시 들어오지 않게
            if doc_id in pdf_by_id:
                excluded_pdfs += 1
            continue
        if doc_id in seen_ids:
            continue
        if doc_id in bundled:
            seen_ids.add(doc_id)
            r = bundled[doc_id]
            r.code = row.get("종목", "").strip()
            r.category = row.get("갈래", "").strip()
            r.shelf, r.group = classify_kb(r.category, title)
            if not r.shelf:
                omitted["분류못함"] += 1
                unclassified.append(r)
            else:
                reports.append(r)
            continue
        pdf = pdf_by_id.get(doc_id)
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
        seen_ids.add(doc_id)
        cat = row.get("갈래", "").strip()
        shelf, group = classify_kb(cat, title)
        rep = Report(
            date=_date(row.get("날짜", "")),
            source="KB증권",
            author=row.get("쓴 사람", "").strip() or "확인 안 됨",
            title=title,
            doc_id=doc_id or "확인 안 됨",
            text=body,
            shelf=shelf,
            group=group,
            code=row.get("종목", "").strip(),
            category=cat,
            file=str(pdf),
            page_refs=pages,
        )
        if not shelf:
            omitted["분류못함"] += 1
            unclassified.append(rep)
        else:
            reports.append(rep)

    # 목록.csv에 없는 번들 글(PDF는 존재)도 빠뜨리지 않는다.
    for doc_id, r in bundled.items():
        if doc_id in seen_ids:
            continue
        seen_ids.add(doc_id)
        pdf = pdf_by_id.get(doc_id)
        cat_hint = ""
        if pdf:
            rel_top = pdf.relative_to(folder / "pdf").parts[0]
            if rel_top == "한국 투자":
                cat_hint = "한국 투자 / 주식전략"
            elif rel_top == "해외 투자":
                cat_hint = "해외 투자 / 미국 전략"
            elif rel_top == "자산배분_매크로":
                cat_hint = "자산배분/매크로 / 매크로"
            elif rel_top == "산업_기업":
                cat_hint = "산업/기업 / 기타발간"
        r.category = cat_hint or "목록외 PDF"
        r.shelf, r.group = classify_kb(r.category, r.title)
        if not r.shelf:
            omitted["분류못함"] += 1
            unclassified.append(r)
        else:
            reports.append(r)

    pdf_stats = {"pdfs": len(pdf_by_id), "excluded_pdfs": excluded_pdfs}
    return reports, omitted, rows, pdf_stats


def _read_public(root: Path, unclassified: list[Report]) -> tuple[list[Report], Counter, int]:
    """Read ONLY allowlisted public report markdown files."""
    folder = root / "공개보고서"
    reports: list[Report] = []
    omitted: Counter = Counter()
    if not folder.exists():
        return reports, omitted, 0
    public_pdf_count = len(list((folder / "pdf").rglob("*.pdf"))) if (folder / "pdf").exists() else 0

    for filename, source_tag in PUBLIC_FIXED_FILES.items():
        path = folder / filename
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8")
        # 보고서 단위(# )로만 나눈다. 안의 ## 소제목은 쪼개지 않는다.
        for idx, chunk in enumerate(re.split(r"(?=^# )", content, flags=re.M), 1):
            heading = re.search(r"^# (.+)$", chunk, re.M)
            if not heading:
                continue
            title = heading.group(1).strip()
            dm = re.search(r"^- 날짜:\s*(.+)$", chunk, re.M)
            day = _date(dm.group(1)) if dm else _date(title)
            url_m = re.search(r"^- 원문 주소:\s*(.+)$", chunk, re.M)
            doc_id = url_m.group(1).strip() if url_m else f"{source_tag}_{idx}"
            page_refs = _split_pages(chunk)
            if page_refs:
                body = "\n\n".join(part for _, part in page_refs).strip()
            else:
                body = re.sub(r"^# .*?$", "", chunk, count=1, flags=re.M).strip()
            if not body:
                continue
            shelf, group = classify_public(source_tag, title)
            rep = Report(
                date=day,
                source=source_tag,
                author=source_tag,
                title=title,
                doc_id=doc_id,
                text=body,
                shelf=shelf,
                group=group,
                category=source_tag,
                file=str(path),
                page_refs=page_refs,
            )
            if not shelf:
                omitted["분류못함"] += 1
                unclassified.append(rep)
            else:
                reports.append(rep)

    # 텔레그램은 텔레그램_<증권사>_<채널>.md 개별 파일만 읽는다(텔레그램_모음.md 제외).
    for path in sorted(folder.glob("텔레그램_*.md")):
        if path.name == "텔레그램_모음.md":
            continue
        m = TELEGRAM_FILE_RE.match(path.name)
        if not m:
            continue
        broker, channel = m.group(1), m.group(2)
        source = f"텔레그램 {broker} @{channel}"
        content = path.read_text(encoding="utf-8")
        # 텔레그램 개별 파일은 ## YYYY-MM-DD 로만 나눈다.
        for idx, chunk in enumerate(re.split(r"(?=^## )", content, flags=re.M), 1):
            heading = re.search(r"^## (.+)$", chunk, re.M)
            if not heading:
                continue
            day = _date(heading.group(1))
            body = re.sub(r"^## .*?$", "", chunk, count=1, flags=re.M).strip()
            if not body:
                continue
            link_m = re.search(r"^- (?:링크|원문|주소):\s*(\S+)", body, re.M)
            doc_id = link_m.group(1) if link_m else f"{channel}_{day}_{idx}"
            first_line, title = _extract_telegram_title(body, f"{broker} {day}")
            shelf, group = classify_telegram(channel, first_line, title)
            rep = Report(
                date=day,
                source=source,
                author=f"{broker} @{channel}",
                title=title,
                doc_id=doc_id,
                text=body,
                shelf=shelf,
                group=group,
                category=f"텔레그램/{channel}",
                file=str(path),
                channel=channel,
            )
            if not shelf:
                omitted["분류못함"] += 1
                unclassified.append(rep)
            else:
                reports.append(rep)

    return reports, omitted, public_pdf_count


def _special_reports(root: Path) -> list[Report]:
    reports = []
    # 하워드 막스 원문
    hm_dir = root / "하워드막스" / "원문"
    if hm_dir.exists():
        for path in sorted(hm_dir.glob("*.txt")):
            m = re.match(r"(\d{4}-\d{2}-\d{2})_(.+)", path.name)
            if not m:
                continue
            title = m[2].rsplit(".", 1)[0]
            reports.append(Report(
                date=m[1],
                source="하워드 막스 / 오크트리",
                author="하워드 막스",
                title=title,
                doc_id=path.stem,
                text=path.read_text(encoding="utf-8"),
                shelf="macro",
                group="하워드막스",
                file=str(path),
            ))
    # 우리 정리(거시): 책장/우리정리/*.md — 원문과 섞지 않고 따로 파일로 둔다.
    ours_dir = root / SHELF / "우리정리"
    if ours_dir.exists():
        for path in sorted(ours_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                continue
            first = text.splitlines()[0].lstrip("# ").strip() or path.stem
            day = _date(first)
            reports.append(Report(
                date=day,
                source="우리 정리",
                author="선생님·총괄",
                title=first,
                doc_id=path.stem,
                text=text,
                shelf="macro",
                group=path.stem,
                file=str(path),
                is_summary=True,
            ))
    # 산업 한 장: 산업한장/<산업>/<산업>_한장.md (첫판·지시_한장 제외)
    onepage_dir = root / "산업한장"
    if onepage_dir.exists():
        for path in sorted(onepage_dir.glob("*/*_한장.md")):
            sector = path.parent.name
            if path.name != f"{sector}_한장.md":
                continue
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                continue
            first = text.splitlines()[0].lstrip("# ").strip() or f"{sector} 한 장"
            reports.append(Report(
                date=date.fromtimestamp(path.stat().st_mtime).isoformat(),
                source="우리 정리",
                author="선생님·총괄",
                title=first,
                doc_id=path.stem,
                text=text,
                shelf="industry",
                group=sector,
                file=str(path),
                is_summary=True,
            ))
    return reports


def partition_reports(reports: list[Report]) -> tuple[list[Report], list[Report], list[Report]]:
    """Return disjoint macro, industry, and stock lists; unclassified reports stay out."""
    macro = [r for r in reports if r.shelf == "macro"]
    industry = [r for r in reports if r.shelf == "industry"]
    stock = [r for r in reports if r.shelf == "stock"]
    return macro, industry, stock


def _entry(report: Report) -> str:
    out = [
        f"## {report.title}",
        f"- 날짜: {report.date}",
        f"- 증권사·출처: {report.source}",
        f"- 쓴 사람: {report.author or '확인 안 됨'}",
        f"- 문서 번호: {report.doc_id or '확인 안 됨'}",
    ]
    if report.page_refs:
        body = "\n\n".join(f"〔{report.date} {report.page_source} p.{page}〕\n{_clean_text(text)}" for page, text in report.page_refs)
    else:
        body = _clean_text(report.text.strip())
    out += ["", body, "", "---", ""]
    return "\n".join(out)


def _split_reports(
    reports: Iterable[Report],
    prefix: str,
    directory: Path,
    period: str | None = None,
    suffix_lines: list[str] | None = None,
) -> dict[Path, tuple[list[Report], list[str]]]:
    groups: dict[Path, list[Report]] = defaultdict(list)
    for report in reports:
        if period == "quarter" and re.match(r"20\d{2}-\d{2}", report.date):
            y, m = map(int, report.date[:7].split("-"))
            key = f"{y}년{(m - 1) // 3 + 1}분기"
        elif period == "half" and re.match(r"20\d{2}-\d{2}", report.date):
            y, m = map(int, report.date[:7].split("-"))
            key = f"{y}년{'상' if m <= 6 else '하'}반기"
        elif period == "decade" and re.match(r"(?:19|20)\d{2}", report.date):
            key = f"{int(report.date[:4]) // 10 * 10}년대"
        else:
            key = "날짜 확인 안 됨"
        groups[directory / f"{prefix}_{key}.md"].append(report)

    result: dict[Path, tuple[list[Report], list[str]]] = {}
    items_sorted = sorted(groups.items(), key=lambda x: x[0].name)
    for g_idx, (path, items) in enumerate(items_sorted):
        current: list[Report] = []
        words = 0
        part = 1
        emitted: list[Path] = []
        for report in sorted(items, key=lambda x: (x.date, x.title)):
            size = _words(_entry(report))
            if current and words + size > MAX_WORDS:
                actual = path if part == 1 else path.with_name(f"{path.stem}_{part}{path.suffix}")
                result[actual] = (current, [])
                emitted.append(actual)
                current, words, part = [], 0, part + 1
            current.append(report)
            words += size
        if current:
            actual = path if part == 1 else path.with_name(f"{path.stem}_{part}{path.suffix}")
            result[actual] = (current, [])
            emitted.append(actual)
        if suffix_lines and emitted and g_idx == len(items_sorted) - 1:
            last = emitted[-1]
            result[last] = (result[last][0], suffix_lines)
    return result


def _cleanup_stale_files(out: Path, new_paths: set[str], prev_summary: dict) -> list[str]:
    """Delete only builder-owned files inside the three shelf folders that are absent this run."""
    removed = []
    allowed_roots = {(out / d).resolve() for d in SHELF_DIRS}
    candidates: set[Path] = {Path(p) for p in prev_summary.keys()}
    for d in SHELF_DIRS:
        folder = out / d
        if folder.exists():
            for md in folder.glob("*.md"):
                try:
                    first = md.read_text(encoding="utf-8").splitlines()[0]
                except (OSError, IndexError, UnicodeError):
                    continue
                if first == f"# {md.stem}":
                    candidates.add(md)
    for path in sorted(candidates):
        if str(path) in new_paths or not path.is_file():
            continue
        if path.resolve().parent in allowed_roots:
            path.unlink()
            removed.append(str(path))
    return removed


def build(root: Path | None = None) -> dict:
    root = root or app_data().parent
    out = root / SHELF
    for child in SHELF_DIRS:
        (out / child).mkdir(parents=True, exist_ok=True)
    summary_path = out / SUMMARY
    prev_summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}

    stocks = load_stocks(root)
    unclassified: list[Report] = []
    kb, omitted, kb_rows, kb_pdf_stats = _kb_reports(root, unclassified)
    public, public_omit, public_pdf_count = _read_public(root, unclassified)
    omitted.update(public_omit)
    special = _special_reports(root)

    # 종목목록.csv의 종목이 제목의 주인공이면 종목 책장으로 옮긴다(거시 갈래·우리 정리 제외).
    stock_reports_by_name: dict[str, list[Report]] = defaultdict(list)
    stock_index_by_sector: dict[str, list[Report]] = defaultdict(list)
    for rep in kb + public:
        if rep.shelf != "industry" or rep.is_summary:
            continue
        matched = match_protagonist_stock(rep.title, stocks)
        if matched:
            rep.shelf = "stock"
            rep.stock_name = matched.name
            rep.group = f"{safe_filename(matched.name)}_{matched.code}" if matched.code else safe_filename(matched.name)
            stock_reports_by_name[rep.group].append(rep)
            mapped_ind = STOCK_INDUSTRY_ALIAS.get(matched.industry, matched.industry) or "그 밖의 회사"
            stock_index_by_sector[mapped_ind].append(rep)

    reports = kb + public + special
    macro, industry, stock = partition_reports(reports)

    # 결과 파일 조립: (Path -> (reports, suffix_lines))
    file_plan: dict[Path, tuple[list[Report], list[str]]] = {}
    macro_dir = out / SHELF_DIRS[0]
    ind_dir = out / SHELF_DIRS[1]
    stock_dir = out / SHELF_DIRS[2]

    # 거시 책장
    hm = [r for r in macro if r.group == "하워드막스"]
    if hm:
        file_plan.update(_split_reports(hm, "하워드막스", macro_dir, "decade"))
    for r in macro:
        if r.is_summary:
            file_plan[macro_dir / f"[우리정리] {r.group}.md"] = ([r], [])
    for m_group in MACRO_GROUPS:
        items = [r for r in macro if not r.is_summary and r.group == m_group]
        if items:
            file_plan.update(_split_reports(items, m_group, macro_dir, "quarter"))

    # 산업 책장: 3건 미만 산업은 '그 밖의 회사'로 합치되 이름에 드러내지 않고 별도 안내
    raw_ind_groups: dict[str, list[Report]] = defaultdict(list)
    for r in industry:
        if r.is_summary:
            file_plan[ind_dir / f"[우리정리] {r.group} 한 장.md"] = ([r], [])
        else:
            raw_ind_groups[r.group].append(r)

    merged_notes: list[str] = []
    small_names = sorted(k for k, v in raw_ind_groups.items() if len(v) < INDUSTRY_FALLBACK_MERGE_MIN and k not in CANONICAL_UNMERGED)
    if small_names:
        merged_name = "·".join([*small_names, "그 밖의 회사"]) if "그 밖의 회사" not in raw_ind_groups else "·".join(small_names)
        merged_items: list[Report] = []
        for s in small_names:
            merged_items.extend(raw_ind_groups.pop(s))
        raw_ind_groups[merged_name].extend(merged_items)
        merged_notes.append(f"3건 미만 산업 합침: {', '.join(small_names)} → {merged_name} ({len(merged_items)}건)")

    for sector in sorted(set(raw_ind_groups.keys()) | set(stock_index_by_sector.keys())):
        items = raw_ind_groups.get(sector, [])
        stock_items = sorted(stock_index_by_sector.get(sector, []), key=lambda x: (x.date, x.title))
        suffix = []
        if stock_items:
            suffix = ["## 종목별 책장에 있는 글", ""] + [
                f"- {r.stock_name} | {r.title} ({r.date}, {r.doc_id})" for r in stock_items
            ] + [""]
        if items:
            file_plan.update(_split_reports(items, sector, ind_dir, "half", suffix_lines=suffix))
        elif suffix:
            file_plan[ind_dir / f"{sector}_종목별글.md"] = ([], suffix)

    # 종목 책장
    for group_name, entries in sorted(stock_reports_by_name.items()):
        file_plan[stock_dir / f"{group_name}.md"] = (sorted(entries, key=lambda x: (x.date, x.title)), [])

    written: dict[str, dict] = {}
    for path, (items, suffix) in sorted(file_plan.items(), key=lambda x: str(x[0])):
        lines = [f"# {path.stem}", ""]
        if items:
            lines.extend(_entry(r) for r in sorted(items, key=lambda x: (x.date, x.title)))
        if suffix:
            lines.extend(suffix)
        body = "\n".join(lines).rstrip() + "\n"
        path.write_text(body, encoding="utf-8", newline="\n")
        written[str(path)] = {
            "shelf": path.parent.name,
            "sources": len(items),
            "words": _words(body),
            "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        }

    removed = _cleanup_stale_files(out, set(written.keys()), prev_summary)
    summary_path.write_text(json.dumps(written, ensure_ascii=False, indent=2), encoding="utf-8")

    with (out / "분류못함.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["날짜", "출처", "쓴 사람", "제목", "문서 번호", "갈래", "원본 파일", "이유"])
        for r in unclassified:
            w.writerow([r.date, r.source, r.author, r.title, r.doc_id, r.category, r.file, "분류 규칙과 일치하지 않음"])

    image_pdfs = sorted((root / "산업한장").rglob("*한국투자*.pdf")) if (root / "산업한장").exists() else []
    with (out / "그림PDF_따로올릴목록.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["산업", "파일", "올릴 곳", "이유"])
        for pdf in image_pdfs:
            sector = pdf.parent.parent.name if pdf.parent.name == "다른증권사" else pdf.parent.name
            w.writerow([sector, str(pdf), SHELF_DIRS[1], "그림 중심 PDF라 글 묶음에 넣지 않음"])

    code_checks = verify_stock_codes_with_kb(stocks, kb_rows)
    write_titles(out, file_plan)
    write_result(
        out=out,
        reports=reports,
        written=written,
        omitted=omitted,
        unresolved=unclassified,
        removed=removed,
        kb_pdf_stats=kb_pdf_stats,
        public_pdf_count=public_pdf_count,
        kb_count=len(kb),
        public_count=len(public),
        special_count=len(special),
        code_checks=code_checks,
        merged_notes=merged_notes,
        stocks=stocks,
    )
    return {
        "reports": len(reports),
        "macro": len(macro),
        "industry": len(industry),
        "stock": len(stock),
        "omitted": dict(omitted),
        "unclassified": len(unclassified),
        "removed": removed,
        "files": written,
    }


def write_titles(out: Path, file_plan: dict[Path, tuple[list[Report], list[str]]]) -> None:
    lines = ["# 책장 전체 제목 목록", ""]
    for shelf_name in SHELF_DIRS:
        shelf_files = sorted(
            ((p, v) for p, v in file_plan.items() if p.parent.name == shelf_name),
            key=lambda x: x[0].name,
        )
        lines.append(f"## {shelf_name} ({len(shelf_files)}파일)")
        lines.append("")
        if not shelf_files:
            lines.append("- (비어 있음)")
            lines.append("")
            continue
        for path, (items, suffix) in shelf_files:
            lines.append(f"### {path.name} ({len(items)}건)")
            for r in sorted(items, key=lambda x: (x.date, x.title)):
                cat_info = f" [{r.category}]" if r.category else ""
                lines.append(f"- {r.date} | {r.source}{cat_info} | {r.title}")
            if suffix:
                lines.append(f"- (종목별 책장 안내 줄 {sum(1 for s in suffix if s.startswith('- '))}건)")
            lines.append("")
    (out / "제목목록.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def write_result(
    out: Path,
    reports: list[Report],
    written: dict[str, dict],
    omitted: Counter,
    unresolved: list[Report],
    removed: list[str],
    kb_pdf_stats: dict[str, int],
    public_pdf_count: int,
    kb_count: int,
    public_count: int,
    special_count: int,
    code_checks: list[dict],
    merged_notes: list[str],
    stocks: list[StockInfo],
) -> None:
    by_shelf = {d: {"files": 0, "sources": 0, "words": 0} for d in SHELF_DIRS}
    for meta in written.values():
        s = by_shelf[meta["shelf"]]
        s["files"] += 1
        s["sources"] += meta["sources"]
        s["words"] += meta["words"]
    empty_shelves = [d for d in SHELF_DIRS if by_shelf[d]["sources"] == 0]

    lines = ["# 책장 만들기 결과", ""]
    if empty_shelves:
        lines.append(f"> **경고: 빈 책장이 있습니다 — {', '.join(empty_shelves)}**")
        lines.append("")
    lines.append("## 책장별 요약")
    lines.append("")
    lines.append("| 책장 | 파일 수 | 글 수 | 낱말 수 |")
    lines.append("|---|---:|---:|---:|")
    for d in SHELF_DIRS:
        s = by_shelf[d]
        lines.append(f"| {d} | {s['files']} | {s['sources']} | {s['words']:,} |")
    lines.append("")

    lines.append("## 파일별 소스 수·낱말 수")
    lines.append("")
    lines.append("| 책장 파일 | 글 수 | 낱말 수 |")
    lines.append("|---|---:|---:|")
    for p, meta in sorted(written.items()):
        lines.append(f"| {Path(p).relative_to(out)} | {meta['sources']} | {meta['words']:,} |")
    lines.append("")

    total_written = sum(v["sources"] for v in written.values())
    excluded = sum(v for reason, v in omitted.items() if reason not in {"PDF 없음", "분류못함"})
    unavailable = omitted.get("PDF 없음", 0)
    not_classified = omitted.get("분류못함", 0)
    lines += [
        "## 건수·PDF 맞춤",
        "",
        f"- KB PDF 파일: {kb_pdf_stats['pdfs']}개 (목록 제외 아침·장마감·KB 데일리 PDF {kb_pdf_stats['excluded_pdfs']}개 포함, 포함 대상 {kb_pdf_stats['pdfs'] - kb_pdf_stats['excluded_pdfs']}개)",
        f"- KB 넣은 글: {kb_count}건",
        f"- 공개 PDF 파일: {public_pdf_count}개 (자본시장연구원·KDI·토스증권 묶음 포함)",
        f"- 공개 글(PDF 3곳 + 텔레그램 15채널): {public_count}건",
        f"- 하워드 막스·우리정리: {special_count}건",
        f"- 책장에 넣은 글 합계: {total_written}건 (분류 {len(reports)}건)",
        f"- 목록에서 뺀 글: {excluded}건 ({', '.join(f'{k} {v}' for k, v in omitted.items() if k not in {'PDF 없음', '분류못함'}) or '없음'})",
        f"- 분류못함: {not_classified}건",
        f"- KB 목록에만 있고 PDF 미수집: {unavailable}건",
        f"- 이번에 치운 이전 생성 파일: {len(removed)}개",
    ]
    if removed:
        for rp in removed:
            lines.append(f"  - 치움: `{Path(rp).relative_to(out)}`")
    if merged_notes:
        lines.append("")
        for note in merged_notes:
            lines.append(f"- {note}")
    lines.append("")

    lines += ["## 종목코드 KB 목록 대조", "", "| 종목 | 종목목록.csv 코드 | KB 목록 코드 | 건수 | 일치 |", "|---|---|---|---:|---|"]
    for c in code_checks:
        lines.append(f"| {c['name']} | {c['csv_code'] or '-'} | {c['kb_code']} | {c['count']} | {'일치' if c['match'] else '불일치'} |")
    lines.append("")

    # 요청 확인 항목 자동 점검
    lines += ["## 꼭 확인할 항목", ""]
    semi_20261102 = [r for r in reports if r.date == "2026-11-02" and "450510" in r.title]
    power_20261027 = [r for r in reports if r.date == "2026-10-27" and "551039" in r.title]
    lines.append(
        f"- 반도체 2026-11-02 114쪽 글: "
        + (f"{semi_20261102[0].group} ({len(semi_20261102[0].page_refs)}쪽)" if semi_20261102 else "찾지 못함")
    )
    lines.append(
        f"- 전력 2026-10-27 50쪽 글: "
        + (f"{power_20261027[0].group} ({len(power_20261027[0].page_refs)}쪽)" if power_20261027 else "찾지 못함")
    )
    stock_counts = Counter(r.stock_name for r in reports if r.shelf == "stock")
    lines.append("- 종목별 책장 현황: " + (", ".join(f"{s.name} {stock_counts[s.name]}건" for s in stocks) if stocks else "종목목록 없음"))
    lines += [
        "",
        "## 날짜 쪽 표시 표본(눈 확인용)",
        "",
    ]
    sample_markers = []
    for r in reports:
        if r.date == "2026-11-02" and r.page_refs:
            for pno, body in r.page_refs:
                if pno == 21:
                    sample_markers.append(f"- 〔{r.date} {r.page_source} p.{pno}〕 {body.splitlines()[0][:60] if body else ''}")
                    break
        if len(sample_markers) >= 1:
            break
    for r in reports:
        if r.source == "토스" and r.page_refs:
            sample_markers.append(f"- 〔{r.date} {r.page_source} p.{r.page_refs[0][0]}〕 {r.title[:50]}")
            break
    for r in reports:
        if r.date == "2026-10-27" and r.page_refs and "551039" in r.title:
            sample_markers.append(f"- 〔{r.date} {r.page_source} p.1〕 {r.title[:50]}")
            break
    lines.extend(sample_markers or ["- 표본 없음"])
    lines += [
        "",
        "## 분류 기준 요약",
        "",
        "- KB 글은 목록의 갈래와 제목만 보고 분류(본문 낱말을 보지 않음).",
        "- 공개 보고서는 `자본시장연구원.md`·`KDI.md`·`토스증권.md`·`텔레그램_<증권사>_<채널>.md`만 읽음(`텔레그램_모음.md`·`지시*.md` 등 제외).",
        "- 종목별 책장은 `책장/종목목록.csv`만 읽고 제목의 주인공이 그 종목인 글만 넣음.",
        "- 우리 정리 글은 원문 파일에 섞지 않고 `[우리정리]` 파일로 따로 둠.",
        "- 전체 제목 목록은 `제목목록.md`에 저장됨.",
        "",
    ]
    (out / "결과.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def changed(root: Path | None = None) -> list[Path]:
    root = root or app_data().parent
    out = root / SHELF
    summary = out / SUMMARY
    state_path = out / STATE
    if not summary.exists():
        return []
    outputs = json.loads(summary.read_text(encoding="utf-8"))
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    return [Path(p) for p, meta in outputs.items() if state.get(p) != meta["sha256"]]


def removed_uploads(root: Path | None = None) -> list[Path]:
    """올렸는데 지금 책장에는 없는 파일 — 노트북에 옛 소스가 남아 겹치니 빼야 한다."""
    out = (root or app_data().parent) / SHELF
    if not (out / SUMMARY).exists() or not (out / STATE).exists():
        return []
    summary = json.loads((out / SUMMARY).read_text(encoding="utf-8"))
    return sorted(Path(p) for p in json.loads((out / STATE).read_text(encoding="utf-8")) if p not in summary)


def mark_uploaded(paths: list[str], root: Path | None = None) -> int:
    root = root or app_data().parent
    out = root / SHELF
    summary = json.loads((out / SUMMARY).read_text(encoding="utf-8"))
    state_path = out / STATE
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    for raw in paths:
        path = Path(raw)
        key = str(path if path.is_absolute() else out / path)
        if key in summary:
            state[key] = summary[key]["sha256"]
        elif key in state:
            del state[key]  # 책장에서 없어져 노트북에서도 뺀 것
        else:
            raise ValueError(f"책장 결과에 없는 파일: {raw}")
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(paths)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("changed")
    mark = sub.add_parser("mark-uploaded")
    mark.add_argument("files", nargs="+")
    args = parser.parse_args(argv)
    if args.command == "build":
        result = build()
        print(
            f"책장 생성: {result['reports']}건 "
            f"(거시 {result['macro']}, 산업 {result['industry']}, 종목 {result['stock']}), "
            f"분류못함 {result['unclassified']}건, 치움 {len(result['removed'])}개"
        )
    elif args.command == "changed":
        for path in changed():
            print(path)
        for path in removed_uploads():  # 올릴 경로 목록(stdout)과 섞이지 않게 따로
            print(f"뺄 것(노트북의 옛 소스를 빼고 mark-uploaded 에 함께): {path}", file=sys.stderr)
    else:
        print(f"올린 기록 {mark_uploaded(args.files)}건 갱신")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
