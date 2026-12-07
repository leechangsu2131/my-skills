"""삼국지 14, 삼국지 전략판, 삼국지 전기판, 코에이 일러스트 수집 스크립트.

사용 예:
    python scripts/collect_art.py "관우"
    python scripts/collect_art.py "제갈량" --preset rtk14 --limit 10
    python scripts/collect_art.py --names "유비,관우,장비" --preset sgz --limit 5
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import sys
import time
import webbrowser
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

import requests
from PIL import Image


def _setup_shared_env() -> None:
    here = Path(__file__).resolve()
    for parent in here.parents:
        shared = parent / "_shared"
        if (shared / "skill_env.py").is_file():
            sys.path.insert(0, str(shared))
            return
    raise RuntimeError("_shared/skill_env.py 를 찾을 수 없습니다.")


_setup_shared_env()
from skill_env import data_dir, load_env  # noqa: E402

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

BLOCKED_DOMAINS = (
    "yes24.com",
    "aladin.co.kr",
    "kyobobook.co.kr",
    "interpark.com",
    "coupang.com",
    "11st.co.kr",
    "gmarket.co.kr",
    "dreamstime.com",
    "alamy.com",
    "shutterstock.com",
    "gettyimages.com",
    "istockphoto.com",
    "123rf.com",
    "depositphotos.com",
)

# 프리셋별 네이버 이미지 검색 키워드
PRESET_QUERIES: dict[str, list[str]] = {
    "rtk14": ["삼국지14 {q} 일러스트", "삼국지 14 {q} 초상화"],
    "sgz": ["삼국지 전략판 {q} 일러스트", "삼국지 전략판 {q}"],
    "sgzq": ["삼국지 전기판 {q} 일러스트", "삼국지 전기판 {q}"],
    "koei": ["코에이 삼국지 {q} 일러스트", "코에이 삼국지 {q} 초상화"],
}

# Koei Wiki / Three Kingdoms Wiki 검색을 위한 주요 무장 한-영 매핑
GENERAL_EN_MAP: dict[str, str] = {
    "유비": "Liu Bei",
    "관우": "Guan Yu",
    "장비": "Zhang Fei",
    "제갈량": "Zhuge Liang",
    "조운": "Zhao Yun",
    "마초": "Ma Chao",
    "황충": "Huang Zhong",
    "위연": "Wei Yan",
    "강유": "Jiang Wei",
    "조조": "Cao Cao",
    "하후돈": "Xiahou Dun",
    "하후연": "Xiahou Yuan",
    "장료": "Zhang Liao",
    "허저": "Xu Chu",
    "전위": "Dian Wei",
    "서황": "Xu Huang",
    "장합": "Zhang He",
    "곽가": "Guo Jia",
    "순욱": "Xun Yu",
    "사마의": "Sima Yi",
    "손견": "Sun Jian",
    "손책": "Sun Ce",
    "손권": "Sun Quan",
    "주유": "Zhou Yu",
    "노숙": "Lu Su",
    "여몽": "Lu Meng",
    "육손": "Lu Xun",
    "감녕": "Gan Ning",
    "태사자": "Taishi Ci",
    "손상향": "Sun Shangxiang",
    "대교": "Da Qiao",
    "소교": "Xiao Qiao",
    "여포": "Lu Bu",
    "초선": "Diaochan",
    "동탁": "Dong Zhuo",
    "원소": "Yuan Shao",
    "원술": "Yuan Shu",
    "가후": "Jia Xu",
    "방통": "Pang Tong",
    "황월영": "Yueying",
    "등애": "Deng Ai",
    "종회": "Zhong Hui",
    "관평": "Guan Ping",
    "관은병": "Guan Yinping",
    "장성채": "Xingcai",
    "견희": "Zhenji",
    "왕원희": "Wang Yuanji",
    "조비": "Cao Pi",
    "조인": "Cao Ren",
    "서서": "Xu Shu",
    "맹획": "Meng Huo",
    "축융": "Zhurong",
    "장굉": "Zhang Hong",
    "장소": "Zhang Zhao",
    "정보": "Cheng Pu",
    "황개": "Huang Gai",
    "주태": "Zhou Tai",
    "능통": "Ling Tong",
    "정봉": "Ding Feng",
    "제갈근": "Zhuge Jin",
    "법정": "Fa Zheng",
    "순유": "Xun You",
    "정욱": "Cheng Yu",
    "우금": "Yu Jin",
    "악진": "Yue Jin",
    "이전": "Li Dian",
    "진궁": "Chen Gong",
}


@dataclass
class ArtCandidate:
    url: str
    preset: str
    source: str
    query: str
    title: str = ""


@dataclass
class SavedArt:
    filename: str
    url: str
    preset: str
    source: str
    query: str
    width: int
    height: int
    sha256: str
    size_bytes: int


def sanitize_name(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", text.strip())
    return cleaned.strip("_") or "untitled"


def search_naver_images(query: str, preset: str, limit: int = 20) -> list[ArtCandidate]:
    """네이버 이미지 검색 결과에서 원본 이미지 URL(originalUrl)을 추출한다."""
    results: list[ArtCandidate] = []
    try:
        resp = requests.get(
            "https://search.naver.com/search.naver",
            params={"where": "image", "sm": "tab_jum", "query": query},
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"[경고] 네이버 검색 실패 ({query}): {exc}", file=sys.stderr)
        return results

    raw_urls = re.findall(r'"originalUrl":"(https?:\\?/\\?/[^"]+)"', resp.text)
    seen: set[str] = set()
    for raw in raw_urls:
        url = raw.replace("\\/", "/").encode("utf-8").decode("unicode_escape", errors="ignore")
        url = html.unescape(url)
        low = url.lower()
        if any(bad in low for bad in BLOCKED_DOMAINS):
            continue
        if url in seen:
            continue
        seen.add(url)
        results.append(
            ArtCandidate(
                url=url,
                preset=preset,
                source="naver",
                query=query,
            )
        )
        if len(results) >= limit:
            break
    return results


def search_fandom_files(
    en_name: str,
    preset: str = "wiki",
    limit: int = 12,
    rtk14_only: bool = False,
) -> list[ArtCandidate]:
    """Koei Fandom 및 Three Kingdoms Fandom의 File 네임스페이스(srnamespace=6)에서
    실제 코에이 삼국지(ROTK/RTK) 일러스트·초상화 파일을 직접 검색한다."""
    results: list[ArtCandidate] = []
    wikis = ["koei.fandom.com", "threekingdoms.fandom.com"]
    queries = (
        [f"{en_name} ROTK14", f"{en_name} RTK14"]
        if rtk14_only
        else [f"{en_name} ROTK14", f"{en_name} ROTK", f"{en_name} RTK"]
    )

    name_tokens = [tok.lower() for tok in en_name.split() if len(tok) >= 2]
    collected_titles: list[tuple[str, str]] = []  # (wiki, File:...)
    seen_titles: set[tuple[str, str]] = set()

    for wiki in wikis:
        api_url = f"https://{wiki}/api.php"
        for q in queries:
            try:
                resp = requests.get(
                    api_url,
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": q,
                        "srnamespace": 6,
                        "format": "json",
                        "srlimit": 20,
                    },
                    headers=HEADERS,
                    timeout=15,
                )
                resp.raise_for_status()
                hits = resp.json().get("query", {}).get("search", [])
            except requests.RequestException:
                continue

            for hit in hits:
                title = hit.get("title", "")
                low = title.lower()
                if not any(low.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp")):
                    continue
                if any(skip in low for skip in ("icon", "logo", "sprite", "flag", "symbol", "vgm")):
                    continue
                if not all(tok in low for tok in name_tokens):
                    continue
                if rtk14_only and not any(k in low for k in ("rotk14", "rtk14", "rtkxiv", "rotkxiv")):
                    continue
                key = (wiki, title)
                if key not in seen_titles:
                    seen_titles.add(key)
                    collected_titles.append(key)

    # 우선순위 정렬: ROTK14 > ROTK13/12/11/10/9 > 기타 ROTK/RTK
    def _rank(item: tuple[str, str]) -> tuple[int, str]:
        low = item[1].lower()
        if "rotk14" in low or "rtk14" in low or "rtkxiv" in low:
            return (0, low)
        if any(k in low for k in ("rotk13", "rtkxiii", "rotk12", "rotk11", "rotk10", "rotk9", "rotk8")):
            return (1, low)
        if "rotk" in low or "rtk" in low:
            return (2, low)
        return (3, low)

    collected_titles.sort(key=_rank)

    # imageinfo 배치 조회로 실제 이미지 URL 확보
    by_wiki: dict[str, list[str]] = {}
    for wiki, title in collected_titles[: limit * 3]:
        by_wiki.setdefault(wiki, []).append(title)

    for wiki, titles in by_wiki.items():
        api_url = f"https://{wiki}/api.php"
        for i in range(0, len(titles), 20):
            batch = titles[i : i + 20]
            try:
                info_resp = requests.get(
                    api_url,
                    params={
                        "action": "query",
                        "titles": "|".join(batch),
                        "prop": "imageinfo",
                        "iiprop": "url|size",
                        "format": "json",
                    },
                    headers=HEADERS,
                    timeout=15,
                )
                info_resp.raise_for_status()
                pages = info_resp.json().get("query", {}).get("pages", {})
            except requests.RequestException:
                continue

            # 원래 정렬 순서 유지
            url_by_title: dict[str, str] = {}
            for page in pages.values():
                infos = page.get("imageinfo", [])
                if infos and infos[0].get("url"):
                    url_by_title[page.get("title", "")] = infos[0]["url"]

            for title in batch:
                url = url_by_title.get(title)
                if not url:
                    continue
                results.append(
                    ArtCandidate(
                        url=url,
                        preset=preset,
                        source=wiki.split(".")[0],
                        query=en_name,
                        title=title,
                    )
                )
                if len(results) >= limit:
                    return results
    return results


def build_candidates(query: str, preset: str, limit_per_preset: int) -> list[ArtCandidate]:
    en_name = GENERAL_EN_MAP.get(query.strip(), query.strip())
    candidates: list[ArtCandidate] = []

    if preset == "custom":
        candidates.extend(search_naver_images(query, "custom", limit=limit_per_preset * 2))
        return candidates

    if preset in ("all", "wiki", "koei"):
        candidates.extend(
            search_fandom_files(
                en_name,
                preset="koei" if preset == "koei" else "wiki",
                limit=limit_per_preset,
                rtk14_only=False,
            )
        )
        time.sleep(0.3)

    if preset == "rtk14":
        candidates.extend(
            search_fandom_files(en_name, preset="rtk14", limit=limit_per_preset, rtk14_only=True)
        )
        time.sleep(0.3)

    presets_to_run = (
        ["rtk14", "sgz", "sgzq", "koei"]
        if preset == "all"
        else ([preset] if preset in PRESET_QUERIES else [])
    )

    for p in presets_to_run:
        for tmpl in PRESET_QUERIES[p]:
            q_str = tmpl.format(q=query, en=en_name)
            candidates.extend(search_naver_images(q_str, p, limit=limit_per_preset))
            time.sleep(0.4)

    deduped: list[ArtCandidate] = []
    seen_urls: set[str] = set()
    for c in candidates:
        if c.url not in seen_urls:
            seen_urls.add(c.url)
            deduped.append(c)
    return deduped


def download_and_validate(
    candidates: Iterable[ArtCandidate],
    out_dir: Path,
    query_label: str,
    limit: int,
    min_width: int,
    min_height: int,
) -> list[SavedArt]:
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[SavedArt] = []
    seen_hashes: set[str] = set()
    preset_counts: dict[str, int] = {}

    for cand in candidates:
        if preset_counts.get(cand.preset, 0) >= limit:
            continue

        req_headers = dict(HEADERS)
        if cand.source == "naver":
            req_headers["Referer"] = "https://search.naver.com/"
        elif cand.source in ("koei", "threekingdoms") or "wikia.nocookie.net" in cand.url:
            wiki_host = "threekingdoms" if cand.source == "threekingdoms" else "koei"
            req_headers["Referer"] = f"https://{wiki_host}.fandom.com/"

        try:
            resp = requests.get(cand.url, headers=req_headers, timeout=15)
            resp.raise_for_status()
            content = resp.content
        except requests.RequestException:
            continue

        if len(content) < 4096:
            continue

        try:
            with Image.open(io.BytesIO(content)) as img:
                img.verify()
            with Image.open(io.BytesIO(content)) as img2:
                width, height = img2.size
                fmt = (img2.format or "JPEG").lower()
        except Exception:
            continue

        if width < min_width or height < min_height:
            continue

        digest = hashlib.sha256(content).hexdigest()
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)

        ext = "jpg" if fmt == "jpeg" else fmt
        if ext not in ("jpg", "png", "webp", "gif"):
            ext = "jpg"

        safe_q = sanitize_name(query_label)
        seq = len(saved) + 1
        filename = f"{seq:02d}_{cand.preset}_{safe_q}_{width}x{height}.{ext}"
        file_path = out_dir / filename
        file_path.write_bytes(content)

        preset_counts[cand.preset] = preset_counts.get(cand.preset, 0) + 1
        saved.append(
            SavedArt(
                filename=filename,
                url=cand.url,
                preset=cand.preset,
                source=cand.source,
                query=cand.query,
                width=width,
                height=height,
                sha256=digest,
                size_bytes=len(content),
            )
        )
        print(f"  [저장] {filename} ({width}x{height}, {cand.source})")
        time.sleep(0.15)

    return saved


def write_gallery(out_dir: Path, query_label: str, items: list[SavedArt]) -> Path:
    manifest_path = out_dir / "manifest.json"
    manifest = {
        "query": query_label,
        "collected_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(items),
        "items": [asdict(item) for item in items],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    cards = []
    for item in items:
        cards.append(
            f"""
        <div class="card">
          <a href="{html.escape(item.filename)}" target="_blank">
            <img src="{html.escape(item.filename)}" alt="{html.escape(item.filename)}" loading="lazy">
          </a>
          <div class="meta">
            <span class="badge">{html.escape(item.preset)}</span>
            <span>{item.width}x{item.height} ({html.escape(item.source)})</span>
            <a href="{html.escape(item.url)}" target="_blank" rel="noopener">원본</a>
          </div>
        </div>"""
        )

    gallery_html = f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <title>삼국지 일러스트 수집 - {html.escape(query_label)}</title>
  <style>
    body {{ font-family: 'Malgun Gothic', sans-serif; background: #141418; color: #eee; margin: 24px; }}
    h1 {{ font-size: 22px; margin-bottom: 6px; }}
    p.sub {{ color: #aaa; margin-top: 0; font-size: 13px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 16px; margin-top: 20px; }}
    .card {{ background: #1f1f26; border-radius: 10px; overflow: hidden; border: 1px solid #2e2e38; }}
    .card img {{ width: 100%; height: 260px; object-fit: contain; background: #0d0d10; display: block; }}
    .meta {{ padding: 10px; font-size: 12px; display: flex; justify-content: space-between; align-items: center; color: #bbb; gap: 6px; }}
    .badge {{ background: #7b2d26; color: #fff; padding: 2px 7px; border-radius: 4px; font-weight: bold; text-transform: uppercase; }}
    a {{ color: #8ecae6; text-decoration: none; }}
  </style>
</head>
<body>
  <h1>삼국지 일러스트 수집: {html.escape(query_label)}</h1>
  <p class="sub">총 {len(items)}장 · {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
  <div class="grid">
    {''.join(cards)}
  </div>
</body>
</html>
"""
    index_path = out_dir / "index.html"
    index_path.write_text(gallery_html, encoding="utf-8")
    return index_path


def run_single(
    query: str,
    preset: str,
    limit: int,
    min_width: int,
    min_height: int,
    base_out: Path,
    dry_run: bool,
    open_gallery: bool,
) -> None:
    print(f"\n=== [{query}] 검색 시작 (preset={preset}, limit={limit}) ===")
    candidates = build_candidates(query, preset, limit_per_preset=limit)
    print(f"후보 URL {len(candidates)}건 발견")

    if dry_run:
        for i, c in enumerate(candidates[: limit * 4], start=1):
            label = f"{c.title} | " if c.title else ""
            print(f"  {i:02d}. [{c.preset}/{c.source}] {label}{c.url}")
        return

    out_dir = base_out / sanitize_name(query)
    saved = download_and_validate(
        candidates,
        out_dir=out_dir,
        query_label=query,
        limit=limit,
        min_width=min_width,
        min_height=min_height,
    )
    index_path = write_gallery(out_dir, query, saved)
    print(f"완료: {len(saved)}장 저장 -> {out_dir}")
    print(f"갤러리: {index_path}")
    if open_gallery and saved:
        webbrowser.open(index_path.as_uri())


def main() -> None:
    load_env()
    parser = argparse.ArgumentParser(
        description="삼국지 14 / 전략판 / 전기판 / 코에이 일러스트 수집기"
    )
    parser.add_argument("query", nargs="?", help="검색할 무장 이름 또는 키워드")
    parser.add_argument("--names", help="쉼표로 구분한 여러 무장 일괄 수집 (예: 유비,관우,장비)")
    parser.add_argument(
        "--preset",
        choices=["all", "rtk14", "sgz", "sgzq", "koei", "wiki", "custom"],
        default="all",
        help="검색 출처 프리셋 (기본: all)",
    )
    parser.add_argument("--limit", type=int, default=8, help="프리셋당 최대 저장 개수 (기본: 8)")
    parser.add_argument("--min-width", type=int, default=256, help="최소 가로 해상도(px)")
    parser.add_argument("--min-height", type=int, default=256, help="최소 세로 해상도(px)")
    parser.add_argument("--out", help="저장할 기본 폴더 경로")
    parser.add_argument("--dry-run", action="store_true", help="다운로드 없이 후보 URL만 출력")
    parser.add_argument("--open", action="store_true", help="완료 후 index.html 갤러리 열기")

    args = parser.parse_args()
    targets: list[str] = []
    if args.names:
        targets.extend([n.strip() for n in args.names.split(",") if n.strip()])
    if args.query:
        targets.append(args.query.strip())

    if not targets:
        parser.error("검색할 이름(query) 또는 --names 옵션을 입력하세요.")

    base_out = Path(args.out) if args.out else data_dir()
    for target in targets:
        run_single(
            query=target,
            preset=args.preset,
            limit=args.limit,
            min_width=args.min_width,
            min_height=args.min_height,
            base_out=base_out,
            dry_run=args.dry_run,
            open_gallery=args.open,
        )


if __name__ == "__main__":
    main()
