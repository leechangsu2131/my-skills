# -*- coding: utf-8 -*-
"""collect_youtube_channel_urls.py 단위 테스트 (외부 네트워크 없이 mock 사용)."""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import sys
import urllib.parse

import pytest

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import collect_youtube_channel_urls as yt  # noqa: E402


def test_parse_channel_input_variants() -> None:
    assert yt.parse_channel_input("@chesley") == ("handle", "chesley")
    assert yt.parse_channel_input("https://www.youtube.com/@chesley/videos") == ("handle", "chesley")
    assert yt.parse_channel_input("UC1234567890123456789012") == ("id", "UC1234567890123456789012")
    assert yt.parse_channel_input("https://www.youtube.com/channel/UC1234567890123456789012/streams") == (
        "id",
        "UC1234567890123456789012",
    )
    assert yt.parse_channel_input("https://www.youtube.com/user/legacyuser") == ("username", "legacyuser")
    assert yt.parse_channel_input("https://www.youtube.com/c/customname") == ("search", "customname")


def test_parse_iso_duration() -> None:
    assert yt.parse_iso_duration("PT45S") == (45, "0:45")
    assert yt.parse_iso_duration("PT12M5S") == (725, "12:05")
    assert yt.parse_iso_duration("PT1H2M3S") == (3723, "1:02:03")
    assert yt.parse_iso_duration("PT0S") == (0, "0:00")


def _make_mock_http(playlist_pages: dict[str, dict], videos_by_id: dict[str, dict]):
    calls: list[str] = []

    def fake_get(url: str) -> dict:
        calls.append(url)
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        endpoint = parsed.path.rsplit("/", 1)[-1]

        if endpoint == "channels":
            return {
                "items": [
                    {
                        "id": "UC1234567890123456789012",
                        "snippet": {"title": "테스트 채널", "customUrl": "@testchannel"},
                        "contentDetails": {"relatedPlaylists": {"uploads": "UU1234567890123456789012"}},
                    }
                ]
            }
        if endpoint == "search":
            return {"items": [{"id": {"channelId": "UC1234567890123456789012"}}]}
        if endpoint == "playlistItems":
            token = qs.get("pageToken", [""])[0]
            return playlist_pages.get(token, {"items": []})
        if endpoint == "videos":
            ids = qs.get("id", [""])[0].split(",")
            return {"items": [videos_by_id[vid] for vid in ids if vid in videos_by_id]}
        raise AssertionError(f"Unexpected endpoint: {endpoint}")

    return fake_get, calls


def _video_item(
    vid: str,
    title: str,
    published_at: str,
    duration: str,
    views: int = 100,
    live_status: str = "none",
    archived_live: bool = False,
) -> dict:
    item = {
        "id": vid,
        "snippet": {
            "title": title,
            "description": "",
            "publishedAt": published_at,
            "liveBroadcastContent": live_status,
        },
        "contentDetails": {"duration": duration},
        "statistics": {"viewCount": str(views), "likeCount": "10"},
    }
    if archived_live:
        item["liveStreamingDetails"] = {"actualStartTime": published_at}
    return item


def test_resolve_and_fetch_filters_shorts_live_and_keywords() -> None:
    playlist_pages = {
        "": {
            "nextPageToken": "PAGE2",
            "items": [
                {"contentDetails": {"videoId": "v_normal_1", "videoPublishedAt": "2026-11-28T09:00:00Z"}},
                {"contentDetails": {"videoId": "v_short", "videoPublishedAt": "2026-11-27T09:00:00Z"}},
                {"contentDetails": {"videoId": "v_live", "videoPublishedAt": "2026-11-26T09:00:00Z"}},
            ],
        },
        "PAGE2": {
            "items": [
                {"contentDetails": {"videoId": "v_normal_2", "videoPublishedAt": "2026-11-25T09:00:00Z"}},
                {"contentDetails": {"videoId": "v_old", "videoPublishedAt": "2026-11-10T09:00:00Z"}},
            ]
        },
    }
    videos_by_id = {
        "v_normal_1": _video_item("v_normal_1", "파이썬 강의 1편", "2026-11-28T09:00:00Z", "PT15M20S", views=1500),
        "v_short": _video_item("v_short", "짧은 팁 #shorts", "2026-11-27T09:00:00Z", "PT45S", views=5000),
        "v_live": _video_item("v_live", "주말 라이브", "2026-11-26T09:00:00Z", "PT1H00M", views=300, archived_live=True),
        "v_normal_2": _video_item("v_normal_2", "파이썬 강의 2편", "2026-11-25T09:00:00Z", "PT20M00S", views=800),
        "v_old": _video_item("v_old", "오래된 영상", "2026-11-10T09:00:00Z", "PT10M00S", views=200),
    }
    fake_get, _ = _make_mock_http(playlist_pages, videos_by_id)

    ch = yt.resolve_channel("https://www.youtube.com/@testchannel", "FAKE_KEY", http_get=fake_get)
    assert ch.channel_id == "UC1234567890123456789012"
    assert ch.title == "테스트 채널"

    # 기본값: Shorts·라이브 제외 + since 이후만
    videos = yt.fetch_channel_videos(
        ch,
        "FAKE_KEY",
        since=dt.date(2026, 11, 20),
        http_get=fake_get,
    )
    assert [v.video_id for v in videos] == ["v_normal_1", "v_normal_2"]
    assert videos[0].url == "https://www.youtube.com/watch?v=v_normal_1"
    assert videos[0].duration == "15:20"
    assert videos[0].view_count == 1500

    # 키워드 + limit 필터
    kw_videos = yt.fetch_channel_videos(
        ch,
        "FAKE_KEY",
        keywords=["2편"],
        limit=1,
        http_get=fake_get,
    )
    assert [v.video_id for v in kw_videos] == ["v_normal_2"]

    # Shorts·라이브 모두 포함
    all_videos = yt.fetch_channel_videos(
        ch,
        "FAKE_KEY",
        include_shorts=True,
        include_live=True,
        http_get=fake_get,
    )
    assert len(all_videos) == 5


def test_write_outputs_creates_csv_md_json(tmp_path: pathlib.Path) -> None:
    ch = yt.ChannelInfo(
        channel_id="UC1234567890123456789012",
        title="테스트 채널",
        handle="@testchannel",
        url="https://www.youtube.com/@testchannel",
        uploads_playlist_id="UU1234567890123456789012",
    )
    videos = [
        yt.VideoItem(
            video_id="abc123",
            title="제목 | 파이프 포함",
            url="https://www.youtube.com/watch?v=abc123",
            published_at="2026-11-28T09:00:00Z",
            published_date="2026-11-28",
            duration="10:05",
            duration_sec=605,
            view_count=1234,
            like_count=56,
            is_short=False,
            is_live=False,
        )
    ]
    written = yt.write_outputs(ch, videos, tmp_path, {"csv", "md", "json"}, prefix="test_out")
    assert len(written) == 3

    with (tmp_path / "test_out.csv").open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["title"] == "제목 | 파이프 포함"
    assert rows[0]["url"] == "https://www.youtube.com/watch?v=abc123"

    md_text = (tmp_path / "test_out.md").read_text(encoding="utf-8")
    assert "제목 \\| 파이프 포함" in md_text
    assert "1,234" in md_text

    json_data = json.loads((tmp_path / "test_out.json").read_text(encoding="utf-8"))
    assert json_data["count"] == 1
    assert json_data["videos"][0]["video_id"] == "abc123"


def test_missing_api_key_returns_error(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(yt, "load_env", lambda *_a, **_kw: None)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("PERSONAL_VIDEO_URL__YOUTUBE_API_KEY", raising=False)

    rc = yt.main(["--channel", "@testchannel"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "YOUTUBE_API_KEY" in err
