# -*- coding: utf-8 -*-
"""YouTube Data API v3 기반 특정 채널 영상 제목·URL·메타데이터 수집기."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Callable

# skills/_shared/skill_env.py 로드 (중앙 .env 및 data_dir() 지원)
_SHARED_DIR = next(
    (p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file()),
    None,
)
if _SHARED_DIR is not None:
    sys.path.insert(0, str(_SHARED_DIR))
    from skill_env import data_dir, load_env  # type: ignore
else:  # pragma: no cover - fallback when copied standalone
    def load_env(*_args: Any, **_kwargs: Any) -> None:
        return None

    def data_dir(skill_name: str | None = None) -> pathlib.Path:
        return pathlib.Path.cwd() / "output" / (skill_name or "personal-video-url")


YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{20,}$")
_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


class YouTubeApiError(RuntimeError):
    """YouTube Data API v3 호출 실패."""


@dataclass
class ChannelInfo:
    channel_id: str
    title: str
    handle: str
    url: str
    uploads_playlist_id: str


@dataclass
class VideoItem:
    video_id: str
    title: str
    url: str
    published_at: str
    published_date: str
    duration: str
    duration_sec: int
    view_count: int | None
    like_count: int | None
    is_short: bool
    is_live: bool


HttpGetFn = Callable[[str], dict[str, Any]]


def _default_http_get(url: str) -> dict[str, Any]:
    """HTTP GET 요청 후 JSON 파싱. 오류 메시지에 API 키가 노출되지 않도록 마스킹한다."""
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        detail = body
        try:
            err_json = json.loads(body)
            msg = err_json.get("error", {}).get("message")
            reasons = [e.get("reason") for e in err_json.get("error", {}).get("errors", []) if e.get("reason")]
            if msg:
                detail = f"{msg} ({', '.join(reasons)})" if reasons else msg
        except Exception:
            pass
        raise YouTubeApiError(f"YouTube API HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        safe_reason = re.sub(r"key=[^&\s]+", "key=***", str(exc.reason))
        raise YouTubeApiError(f"YouTube API 네트워크 오류: {safe_reason}") from None


def _api_call(
    endpoint: str,
    params: dict[str, Any],
    api_key: str,
    http_get: HttpGetFn = _default_http_get,
) -> dict[str, Any]:
    query = {k: v for k, v in params.items() if v is not None and v != ""}
    query["key"] = api_key
    url = f"{YOUTUBE_API_BASE}/{endpoint}?{urllib.parse.urlencode(query)}"
    return http_get(url)


def parse_channel_input(raw: str) -> tuple[str, str]:
    """채널 입력값을 (kind, value)로 정규화한다.

    kind: 'id' | 'handle' | 'username' | 'search'
    """
    text = raw.strip()
    if not text:
        raise ValueError("채널 주소, @핸들 또는 채널 ID를 입력하세요.")

    if _CHANNEL_ID_RE.match(text):
        return ("id", text)
    if text.startswith("@"):
        return ("handle", text.lstrip("@").split("/")[0])

    if "://" in text or text.startswith("www.youtube.com") or text.startswith("youtube.com"):
        if "://" not in text:
            text = "https://" + text
        parsed = urllib.parse.urlparse(text)
        parts = [p for p in parsed.path.split("/") if p]
        if not parts:
            raise ValueError(f"유효한 유튜브 채널 URL이 아닙니다: {raw}")
        first = urllib.parse.unquote(parts[0])
        if first.startswith("@"):
            return ("handle", first.lstrip("@"))
        if first == "channel" and len(parts) >= 2:
            return ("id", parts[1])
        if first == "user" and len(parts) >= 2:
            return ("username", urllib.parse.unquote(parts[1]))
        if first == "c" and len(parts) >= 2:
            return ("search", urllib.parse.unquote(parts[1]))
        return ("search", first)

    return ("search", text)


def resolve_channel(
    channel_input: str,
    api_key: str,
    http_get: HttpGetFn = _default_http_get,
) -> ChannelInfo:
    """채널 입력값으로 채널 정보와 uploads 재생목록 ID를 조회한다."""
    kind, value = parse_channel_input(channel_input)
    params: dict[str, Any] = {"part": "snippet,contentDetails"}
    if kind == "id":
        params["id"] = value
    elif kind == "handle":
        params["forHandle"] = value
    elif kind == "username":
        params["forUsername"] = value
    else:
        search_res = _api_call(
            "search",
            {"part": "snippet", "type": "channel", "q": value, "maxResults": 1},
            api_key,
            http_get,
        )
        items = search_res.get("items", [])
        if not items:
            raise YouTubeApiError(f"채널을 찾을 수 없습니다: {channel_input}")
        ch_id = items[0].get("id", {}).get("channelId") or items[0].get("snippet", {}).get("channelId")
        if not ch_id:
            raise YouTubeApiError(f"채널 ID를 해석할 수 없습니다: {channel_input}")
        params["id"] = ch_id

    data = _api_call("channels", params, api_key, http_get)
    items = data.get("items", [])
    if not items:
        raise YouTubeApiError(f"채널을 찾을 수 없습니다: {channel_input}")

    item = items[0]
    channel_id = item["id"]
    snippet = item.get("snippet", {})
    uploads_id = item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
    if not uploads_id:
        raise YouTubeApiError(f"채널의 uploads 재생목록을 찾을 수 없습니다: {channel_id}")

    custom_url = snippet.get("customUrl", "")
    handle = custom_url if custom_url.startswith("@") else (f"@{value}" if kind == "handle" else "")
    url = f"https://www.youtube.com/{handle}" if handle else f"https://www.youtube.com/channel/{channel_id}"
    return ChannelInfo(
        channel_id=channel_id,
        title=snippet.get("title", ""),
        handle=handle,
        url=url,
        uploads_playlist_id=uploads_id,
    )


def parse_iso_duration(iso_str: str) -> tuple[int, str]:
    """ISO 8601 길이(예: PT1H2M3S)를 (총 초, 'H:MM:SS' 또는 'M:SS')로 변환한다."""
    if not iso_str:
        return (0, "0:00")
    m = _ISO_DURATION_RE.match(iso_str.strip())
    if not m:
        return (0, "0:00")
    days = int(m.group("days") or 0)
    hours = int(m.group("hours") or 0) + days * 24
    minutes = int(m.group("minutes") or 0)
    seconds = int(m.group("seconds") or 0)
    total = hours * 3600 + minutes * 60 + seconds
    if hours > 0:
        return (total, f"{hours}:{minutes:02d}:{seconds:02d}")
    return (total, f"{minutes}:{seconds:02d}")


def _is_short_video(snippet: dict[str, Any], duration_sec: int, short_max_seconds: int) -> bool:
    if duration_sec <= 0:
        return False
    if duration_sec <= short_max_seconds:
        return True
    title = (snippet.get("title") or "").lower()
    desc = (snippet.get("description") or "").lower()
    return "#shorts" in title or "#shorts" in desc


def _is_live_video(item: dict[str, Any]) -> bool:
    snippet = item.get("snippet", {})
    if snippet.get("liveBroadcastContent") in {"live", "upcoming"}:
        return True
    return bool(item.get("liveStreamingDetails"))


def _parse_date(date_str: str | None) -> dt.date | None:
    if not date_str:
        return None
    return dt.date.fromisoformat(date_str.strip())


def _published_date(published_at: str) -> str:
    if not published_at:
        return ""
    return published_at[:10]


def fetch_channel_videos(
    channel: ChannelInfo,
    api_key: str,
    *,
    limit: int | None = None,
    since: dt.date | None = None,
    until: dt.date | None = None,
    keywords: list[str] | None = None,
    include_shorts: bool = False,
    include_live: bool = False,
    short_max_seconds: int = 60,
    http_get: HttpGetFn = _default_http_get,
) -> list[VideoItem]:
    """uploads 재생목록과 videos.list를 순회하며 조건에 맞는 영상을 수집한다."""
    norm_keywords = [k.strip().lower() for k in (keywords or []) if k.strip()]
    collected: list[VideoItem] = []
    page_token: str | None = None

    while True:
        pl_res = _api_call(
            "playlistItems",
            {
                "part": "snippet,contentDetails",
                "playlistId": channel.uploads_playlist_id,
                "maxResults": 50,
                "pageToken": page_token,
            },
            api_key,
            http_get,
        )
        pl_items = pl_res.get("items", [])
        if not pl_items:
            break

        video_ids: list[str] = []
        stop_by_since = False
        for entry in pl_items:
            vid = entry.get("contentDetails", {}).get("videoId") or entry.get("snippet", {}).get("resourceId", {}).get("videoId")
            pub_raw = entry.get("contentDetails", {}).get("videoPublishedAt") or entry.get("snippet", {}).get("publishedAt", "")
            pub_date_str = _published_date(pub_raw)
            if since and pub_date_str:
                try:
                    if dt.date.fromisoformat(pub_date_str) < since:
                        stop_by_since = True
                        break
                except ValueError:
                    pass
            if vid:
                video_ids.append(vid)

        if video_ids:
            vid_res = _api_call(
                "videos",
                {
                    "part": "snippet,contentDetails,statistics,liveStreamingDetails",
                    "id": ",".join(video_ids),
                },
                api_key,
                http_get,
            )
            by_id = {v["id"]: v for v in vid_res.get("items", [])}

            for vid in video_ids:
                item = by_id.get(vid)
                if not item:
                    continue
                snippet = item.get("snippet", {})
                title = snippet.get("title", "")
                pub_raw = snippet.get("publishedAt", "")
                pub_date_str = _published_date(pub_raw)

                if pub_date_str:
                    try:
                        pub_d = dt.date.fromisoformat(pub_date_str)
                        if since and pub_d < since:
                            continue
                        if until and pub_d > until:
                            continue
                    except ValueError:
                        pass

                if norm_keywords and not any(kw in title.lower() for kw in norm_keywords):
                    continue

                iso_dur = item.get("contentDetails", {}).get("duration", "")
                dur_sec, dur_fmt = parse_iso_duration(iso_dur)
                is_live = _is_live_video(item)
                is_short = _is_short_video(snippet, dur_sec, short_max_seconds)

                if not include_live and is_live:
                    continue
                if not include_shorts and is_short:
                    continue

                stats = item.get("statistics", {})
                collected.append(
                    VideoItem(
                        video_id=vid,
                        title=title,
                        url=f"https://www.youtube.com/watch?v={vid}",
                        published_at=pub_raw,
                        published_date=pub_date_str,
                        duration=dur_fmt,
                        duration_sec=dur_sec,
                        view_count=int(stats.get("viewCount") or 0),
                        like_count=int(stats.get("likeCount") or 0),
                        is_short=is_short,
                        is_live=is_live,
                    )
                )
                if limit is not None and len(collected) >= limit:
                    return collected

        if stop_by_since:
            break
        page_token = pl_res.get("nextPageToken")
        if not page_token:
            break

    return collected


def fetch_channel_videos_ytdlp(
    channel_input: str,
    *,
    limit: int | None = None,
    since: dt.date | None = None,
    until: dt.date | None = None,
    keywords: list[str] | None = None,
    include_shorts: bool = False,
    include_live: bool = False,
    short_max_seconds: int = 60,
) -> tuple[ChannelInfo, list[VideoItem]]:
    """기존 YouTube 자동화 스킬과 같은 yt-dlp 평면 목록 방식으로 공개 영상을 읽는다."""
    try:
        import yt_dlp
    except ImportError as exc:
        raise YouTubeApiError(
            "API 키 대체 수집에는 yt-dlp가 필요합니다. `python -m pip install yt-dlp` 후 다시 실행하세요."
        ) from exc

    kind, value = parse_channel_input(channel_input)
    if kind == "handle":
        channel_url = f"https://www.youtube.com/@{value}"
        handle = f"@{value}"
    elif kind == "id":
        channel_url = f"https://www.youtube.com/channel/{value}"
        handle = ""
    elif kind == "username":
        channel_url = f"https://www.youtube.com/user/{value}"
        handle = ""
    else:
        channel_url = channel_input if "://" in channel_input else f"https://www.youtube.com/{value}"
        handle = ""

    opts: dict[str, Any] = {
        "extract_flat": "in_playlist",
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "ignoreerrors": True,
        "extractor_args": {"youtube": {"lang": ["ko"]}},
        "logger": _QuietYtDlpLogger(),
    }
    collected: list[VideoItem] = []
    sort_times: dict[str, float] = {}
    channel_title = ""
    channel_id = value if kind == "id" else ""
    norm_keywords = [k.strip().lower() for k in (keywords or []) if k.strip()]
    sections = [("video", "/videos")]
    if include_shorts:
        sections.append(("short", "/shorts"))
    if include_live:
        sections.append(("live", "/streams"))

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            for section, suffix in sections:
                info = ydl.extract_info(channel_url.rstrip("/") + suffix, download=False)
                if not info:
                    continue
                channel_title = channel_title or info.get("channel") or info.get("uploader") or info.get("title", "")
                channel_id = channel_id or info.get("channel_id", "")
                for entry in info.get("entries") or []:
                    if not entry or not entry.get("id"):
                        continue
                    video_id = str(entry["id"])
                    title = str(entry.get("title") or video_id)
                    duration_sec = int(entry.get("duration") or 0)
                    is_short = section == "short" or (
                        duration_sec > 0 and duration_sec <= short_max_seconds
                    ) or "#shorts" in title.lower()
                    is_live = section == "live" or entry.get("live_status") in {"is_live", "is_upcoming"}
                    if is_short and not include_shorts:
                        continue
                    if is_live and not include_live:
                        continue
                    if norm_keywords and not any(kw in title.lower() for kw in norm_keywords):
                        continue

                    raw_date = str(entry.get("upload_date") or entry.get("release_date") or "")
                    if len(raw_date) == 8 and raw_date.isdigit():
                        pub_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}"
                        pub_at = pub_date
                    else:
                        timestamp = entry.get("release_timestamp") or entry.get("timestamp")
                        pub_at = dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).isoformat() if timestamp else ""
                        pub_date = pub_at[:10]
                    if since or until:
                        if not pub_date:
                            continue
                        pub_day = dt.date.fromisoformat(pub_date)
                        if since and pub_day < since:
                            continue
                        if until and pub_day > until:
                            continue

                    view_raw = entry.get("view_count")
                    video = VideoItem(
                        video_id=video_id,
                        title=title,
                        url=f"https://www.youtube.com/watch?v={video_id}",
                        published_at=pub_at,
                        published_date=pub_date,
                        duration=fmt_duration_seconds(duration_sec) if duration_sec else "",
                        duration_sec=duration_sec,
                        view_count=int(view_raw) if view_raw is not None else None,
                        like_count=None,
                        is_short=is_short,
                        is_live=is_live,
                    )
                    existing_index = next((i for i, v in enumerate(collected) if v.video_id == video_id), None)
                    if existing_index is None:
                        collected.append(video)
                    elif section in {"short", "live"}:
                        collected[existing_index] = video
                    timestamp = entry.get("release_timestamp") or entry.get("timestamp")
                    sort_times[video_id] = float(timestamp or sort_times.get(video_id, 0))

        if not collected:
            raise YouTubeApiError(f"yt-dlp가 공개 채널 영상 목록을 찾지 못했습니다: {channel_input}")
        if since or until:
            if not any(v.published_date for v in collected):
                raise YouTubeApiError("yt-dlp 목록에 업로드 날짜가 없어 --since/--until 필터를 적용할 수 없습니다.")
        collected.sort(key=lambda v: sort_times.get(v.video_id, 0), reverse=True)
        if limit is not None:
            collected = collected[:limit]
    except YouTubeApiError:
        raise
    except Exception as exc:
        raise YouTubeApiError(f"yt-dlp 채널 목록 조회 실패: {type(exc).__name__}: {exc}") from None

    url = channel_url.rstrip("/")
    return (
        ChannelInfo(
            channel_id=channel_id,
            title=channel_title or value,
            handle=handle,
            url=url,
            uploads_playlist_id="",
        ),
        collected,
    )


class _QuietYtDlpLogger:
    """yt-dlp의 예상 가능한 탭 오류가 콘솔을 어지럽히지 않게 한다."""

    def debug(self, _message: str) -> None:
        return None

    def warning(self, _message: str) -> None:
        return None

    def error(self, _message: str) -> None:
        return None


def fmt_duration_seconds(seconds: int) -> str:
    """초를 H:MM:SS 또는 M:SS로 바꾼다."""
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"


def write_outputs(
    channel: ChannelInfo,
    videos: list[VideoItem],
    output_dir: pathlib.Path,
    formats: set[str],
    prefix: str = "youtube_channel_videos",
    filters_summary: dict[str, Any] | None = None,
) -> list[pathlib.Path]:
    """수집 결과를 CSV / Markdown / JSON 파일로 저장한다."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[pathlib.Path] = []

    if "csv" in formats:
        csv_path = output_dir / f"{prefix}.csv"
        fieldnames = [
            "index",
            "title",
            "url",
            "video_id",
            "published_date",
            "published_at",
            "duration",
            "duration_sec",
            "view_count",
            "like_count",
            "is_short",
            "is_live",
        ]
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for idx, v in enumerate(videos, start=1):
                row = asdict(v)
                row["index"] = idx
                writer.writerow(row)
        written.append(csv_path)

    if "md" in formats:
        md_path = output_dir / f"{prefix}.md"
        lines = [
            f"# {channel.title} 영상 목록",
            "",
            f"- 채널 URL: {channel.url}",
            f"- 채널 ID: `{channel.channel_id}`",
            f"- 수집 건수: {len(videos)}개",
            "",
            "| # | 구분 | 제목 | 업로드일 | 길이 | 조회수 | URL |",
            "|---:|---|---|---|---:|---:|---|",
        ]
        for idx, v in enumerate(videos, start=1):
            safe_title = v.title.replace("|", "\\|").replace("\n", " ")
            kind = "Shorts" if v.is_short else ("라이브" if v.is_live else "영상")
            pub_date = v.published_date or "—"
            duration = v.duration or "—"
            views = f"{v.view_count:,}" if v.view_count is not None else "—"
            lines.append(
                f"| {idx} | {kind} | {safe_title} | {pub_date} | {duration} | {views} | {v.url} |"
            )
        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(md_path)

    if "json" in formats:
        json_path = output_dir / f"{prefix}.json"
        payload = {
            "channel": asdict(channel),
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "filters": filters_summary or {},
            "count": len(videos),
            "videos": [asdict(v) for v in videos],
        }
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append(json_path)

    return written


def resolve_api_key(cli_key: str | None) -> str:
    """CLI 인자 또는 환경변수(중앙 .env 포함)에서 YouTube API 키를 찾는다."""
    load_env()
    for candidate in (
        cli_key,
        os.environ.get("PERSONAL_VIDEO_URL__YOUTUBE_API_KEY"),
        os.environ.get("YOUTUBE_API_KEY"),
        os.environ.get("GOOGLE_CLOUD_API_KEY"),
        os.environ.get("GOOGLE_API_KEY"),
    ):
        if candidate and candidate.strip():
            return candidate.strip()
    raise YouTubeApiError(
        "YouTube Data API 키를 찾지 못했습니다."
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="YouTube Data API v3로 특정 유튜브 채널의 영상 제목·URL·메타데이터를 추출합니다."
    )
    parser.add_argument("--channel", required=True, help="채널 URL, @핸들, 또는 채널 ID(UC...)")
    parser.add_argument(
        "--api-key",
        default=None,
        help="YouTube Data API v3 키 (중앙 .env의 YouTube 키 또는 GOOGLE_CLOUD_API_KEY/GOOGLE_API_KEY 사용)",
    )
    parser.add_argument("--output-dir", default=None, help="저장 폴더 (기본: 내 문서\\my-skills-data\\personal-video-url\\youtube)")
    parser.add_argument("--prefix", default="youtube_channel_videos", help="출력 파일명 접두어")
    parser.add_argument("--format", default="csv,md,json", help="저장 형식 (csv,md,json 중 쉼표 구분)")
    parser.add_argument("--limit", type=int, default=None, help="최신 N개만 추출")
    parser.add_argument("--since", default=None, help="이 날짜 이후 영상만 (YYYY-MM-DD)")
    parser.add_argument("--until", default=None, help="이 날짜 이전 영상만 (YYYY-MM-DD)")
    parser.add_argument("--keyword", action="append", default=[], help="제목 키워드 필터 (여러 번 지정 가능)")
    parser.add_argument("--include-shorts", action="store_true", help="Shorts 포함 (기본 제외)")
    parser.add_argument("--include-live", action="store_true", help="라이브/스트리밍 포함 (기본 제외)")
    parser.add_argument("--short-max-seconds", type=int, default=60, help="Shorts 판별 최대 길이(초, 기본 60)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        since_date = _parse_date(args.since)
        until_date = _parse_date(args.until)
        formats = {f.strip().lower() for f in args.format.split(",") if f.strip()}
        valid_formats = {"csv", "md", "json"}
        unknown = formats - valid_formats
        if not formats or unknown:
            raise ValueError(f"지원하지 않는 출력 형식입니다: {sorted(unknown)}")

        api_key: str | None = None
        api_error: YouTubeApiError | None = None
        try:
            api_key = resolve_api_key(args.api_key)
        except YouTubeApiError as exc:
            api_error = exc

        source = "YouTube Data API v3"
        if api_key:
            try:
                channel = resolve_channel(args.channel, api_key)
                videos = fetch_channel_videos(
                    channel,
                    api_key,
                    limit=args.limit,
                    since=since_date,
                    until=until_date,
                    keywords=args.keyword,
                    include_shorts=args.include_shorts,
                    include_live=args.include_live,
                    short_max_seconds=args.short_max_seconds,
                )
            except YouTubeApiError as exc:
                api_error = exc
                api_key = None

        if not api_key:
            reason = "API 키가 없거나 YouTube Data API 호출이 거부되었습니다."
            if api_error and "HTTP " in str(api_error):
                reason = str(api_error)
            print(f"{reason} yt-dlp 공개 목록으로 전환합니다.", file=sys.stderr)
            source = "yt-dlp 공개 목록"
            channel, videos = fetch_channel_videos_ytdlp(
                args.channel,
                limit=args.limit,
                since=since_date,
                until=until_date,
                keywords=args.keyword,
                include_shorts=args.include_shorts,
                include_live=args.include_live,
                short_max_seconds=args.short_max_seconds,
            )
        out_dir = pathlib.Path(args.output_dir) if args.output_dir else (data_dir("personal-video-url") / "youtube")
        written = write_outputs(
            channel,
            videos,
            out_dir,
            formats,
            prefix=args.prefix,
            filters_summary={
                "limit": args.limit,
                "since": args.since,
                "until": args.until,
                "keywords": args.keyword,
                "include_shorts": args.include_shorts,
                "include_live": args.include_live,
                "short_max_seconds": args.short_max_seconds,
                "source": source,
            },
        )
    except (ValueError, YouTubeApiError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1

    print(f"채널: {channel.title} ({channel.url})")
    print(f"수집 방식: {source}")
    print(f"수집: {len(videos)}개")
    for p in written:
        print(f"저장: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
