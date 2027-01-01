import builtins
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pytest

_spec = importlib.util.spec_from_file_location("youtube_desk_yt", Path(__file__).parents[1] / "yt.py")
yt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(yt)


def _make_subtitle_video(path: Path, seconds: int = 60, fps: int = 10, with_subs: bool = True) -> None:
    import cv2
    import numpy as np

    width, height = 640, 480
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    assert writer.isOpened(), "VideoWriter failed to open"
    try:
        total_frames = seconds * fps
        for i in range(total_frames):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            if with_subs:
                idx = i // (3 * fps)
                # White subtitle changing every 3 seconds with distinct pixel layout
                label = f"SUBTITLE #{idx:02d} " + ("W" * (4 + (idx % 5)))
                cv2.putText(
                    frame,
                    label,
                    (60 + (idx % 4) * 35, int(height * 0.93)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1.0,
                    (255, 255, 255),
                    3,
                )
            writer.write(frame)
    finally:
        writer.release()


# 1. extract_strips
def test_extract_strips_60s_video(tmp_path, monkeypatch):
    folder = tmp_path / "테스트 영상 abcdefghijk"
    video_dir = folder / "video"
    video_dir.mkdir(parents=True)
    video_path = video_dir / "abcdefghijk.480.mp4"
    _make_subtitle_video(video_path, seconds=60, fps=10, with_subs=True)
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)

    strips, ranges = yt.extract_strips("abcdefghijk", (0.865, 0.975))

    assert strips == folder / "strips"
    assert (strips / "strip00.jpg").exists()
    assert not (strips / "strip01.jpg").exists()
    assert len(ranges) == 1
    start, end = ranges[0]
    assert start == 0
    assert 54 <= end <= 59


def test_extract_strips_no_white_subtitles_returns_empty(tmp_path, monkeypatch):
    folder = tmp_path / "자막없음 abcdefghijk"
    video_dir = folder / "video"
    video_dir.mkdir(parents=True)
    _make_subtitle_video(video_dir / "abcdefghijk.480.mp4", seconds=12, fps=10, with_subs=False)
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)

    strips, ranges = yt.extract_strips("abcdefghijk", (0.865, 0.975))

    assert ranges == []
    assert not (strips / "strip00.jpg").exists()


# 2. cmd_screen probe, screen.txt, missing range reporting
def test_cmd_screen_burned_in_writes_screen_and_reports_missing(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "제목 abcdefghijk"
    strips = folder / "strips"
    strips.mkdir(parents=True)
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    ranges = [(0, 120), (125, 240), (245, 360), (365, 480)]
    monkeypatch.setattr(yt, "extract_strips", lambda v, b: (strips, ranges))

    calls = []

    def fake_read(strip_dir, chunk_ranges, request=yt.gemini_call, start_index=0):
        calls.append((start_index, len(chunk_ranges)))
        answers = []
        missing = []
        for offset, (s, e) in enumerate(chunk_ranges):
            idx = start_index + offset
            if idx == 2:
                answers.append("")
                missing.append((s, e))
            else:
                lines = [f"{yt.stamp(s + k * 10)}\t줄 {idx}-{k}" for k in range(8)]
                answers.append("\n".join(lines))
        return answers, missing

    monkeypatch.setattr(yt, "read_strips", fake_read)

    rc = yt.cmd_screen("abcdefghijk", (0.865, 0.975))
    out = capsys.readouterr().out

    assert rc == 1
    assert calls == [(0, 2), (2, 2)]
    assert (folder / "screen.txt").exists()
    content = (folder / "screen.txt").read_text(encoding="utf-8")
    assert "[0:00] 줄 0-0" in content
    assert "[6:05] 줄 3-0" in content
    assert "4:05~6:00" in out


def test_cmd_screen_stops_after_two_sheets_when_no_burned_in(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "제목 abcdefghijk"
    strips = folder / "strips"
    strips.mkdir(parents=True)
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    ranges = [(0, 120), (125, 240), (245, 360), (365, 480)]
    monkeypatch.setattr(yt, "extract_strips", lambda v, b: (strips, ranges))

    calls = []

    def fake_read(strip_dir, chunk_ranges, request=yt.gemini_call, start_index=0):
        calls.append((start_index, len(chunk_ranges)))
        # Only 2 lines total across ~4 minutes (< 3 lines/min)
        return ["0:10\t화면 로고", "2:10\t제목"], []

    monkeypatch.setattr(yt, "read_strips", fake_read)

    rc = yt.cmd_screen("abcdefghijk", (0.865, 0.975))
    out = capsys.readouterr().out

    assert rc == 0
    assert calls == [(0, 2)]
    assert not (folder / "screen.txt").exists()
    assert "화면 자막 없음" in out


def test_cmd_screen_empty_ranges_skips_gemini(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "제목 abcdefghijk"
    strips = folder / "strips"
    strips.mkdir(parents=True)
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    monkeypatch.setattr(yt, "extract_strips", lambda v, b: (strips, []))
    called = []
    monkeypatch.setattr(yt, "read_strips", lambda *a, **kw: called.append(a))

    rc = yt.cmd_screen("abcdefghijk", (0.865, 0.975))
    out = capsys.readouterr().out

    assert rc == 0
    assert not called
    assert "화면 자막 없음" in out
    assert not (folder / "screen.txt").exists()


# 3. 480p and 720p separation + legacy fallback
def test_cmd_shots_uses_720_over_480_and_accepts_legacy(tmp_path, monkeypatch):
    folder = tmp_path / "샷 테스트 abcdefghijk"
    video_dir = folder / "video"
    video_dir.mkdir(parents=True)
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    # Only 480p exists: shots must NOT use 480p and should request 720p download
    _make_subtitle_video(video_dir / "abcdefghijk.480.mp4", seconds=4, fps=5, with_subs=False)
    downloaded = []

    def fake_yt_dlp(*args, **kwargs):
        downloaded.append(args)
        _make_subtitle_video(video_dir / "abcdefghijk.720.mp4", seconds=4, fps=5, with_subs=False)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(yt, "yt_dlp", fake_yt_dlp)
    assert yt.cmd_shots("abcdefghijk", ["0:01"]) == 0
    assert len(downloaded) == 1
    assert any("720" in str(a) for a in downloaded[0])
    assert (folder / "shots" / "0-01.jpg").exists()

    # Legacy <id>.mp4 fallback when <id>.720.mp4 does not exist
    (video_dir / "abcdefghijk.720.mp4").unlink()
    _make_subtitle_video(video_dir / "abcdefghijk.mp4", seconds=4, fps=5, with_subs=False)
    downloaded.clear()
    assert yt.cmd_shots("abcdefghijk", ["0:02"]) == 0
    assert downloaded == []
    assert (folder / "shots" / "0-02.jpg").exists()


# 4. Folder naming, brackets in title, auto-get, no huge info.json left behind
def test_folder_naming_and_brackets_in_title(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    bracket_dir = tmp_path / "[강의] 파이썬 자동화 abcdefghijk"
    bracket_dir.mkdir()

    assert yt.find_existing_folder("abcdefghijk") == bracket_dir
    assert yt.video_folder("abcdefghijk", "다른제목") == bracket_dir

    long_title = "a" * 50 + "[특수]:?*/<>|"
    new_dir = yt.video_folder("zzzzzzzzzzz", long_title)
    assert new_dir.parent == tmp_path
    assert new_dir.name.endswith(" zzzzzzzzzzz")
    assert len(new_dir.name) <= 40 + 1 + 11


def test_cmd_get_creates_titled_folder_single_sub_no_raw_info(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    info = {
        "id": "abcdefghijk",
        "title": "[테스트] 멋진 영상 제목",
        "channel": "채널A",
        "upload_date": "20261225",
        "duration": 120,
        "chapters": [{"start_time": 0, "title": "시작"}],
        "description": "설명",
        "webpage_url": "https://www.youtube.com/watch?v=abcdefghijk",
        "formats": [{"url": "huge-junk"}],
        "subtitles": {},
        "automatic_captions": {"ko": [{}], "en-orig": [{}]},
    }
    sub_calls = []

    def fake_info(value, outdir):
        (outdir / "abcdefghijk.info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        return info, subprocess.CompletedProcess([], 0, "", "")

    def fake_sub(value, outdir, lang, is_auto):
        sub_calls.append((lang, is_auto))
        data = {
            "events": [
                {"tStartMs": 0, "segs": [{"utf8": "hello world"}]},
                {"tStartMs": 2000, "segs": [{"utf8": "hello world"}]},
                {"tStartMs": 35000, "segs": [{"utf8": "next line"}]},
            ]
        }
        (outdir / f"abcdefghijk.{lang}.json3").write_text(json.dumps(data), encoding="utf-8")
        return subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(yt, "ytdlp_info", fake_info)
    monkeypatch.setattr(yt, "ytdlp_subtitle", fake_sub)

    assert yt.cmd_get("abcdefghijk") == 0
    assert sub_calls == [("en-orig", True)]

    folder = yt.find_existing_folder("abcdefghijk")
    assert folder is not None
    assert folder.name == "[테스트] 멋진 영상 제목 abcdefghijk"
    assert not (folder / "abcdefghijk.info.json").exists()
    saved_info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
    assert "formats" not in saved_info
    auto_text = (folder / "auto.txt").read_text(encoding="utf-8")
    assert auto_text.startswith("자막 출처: en-orig\n")
    assert auto_text.count("hello world") == 1


def test_ensure_folder_calls_get_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "saved_root", lambda: tmp_path)
    called = []

    def fake_get(value):
        called.append(value)
        (tmp_path / "자동생성폴더 abcdefghijk").mkdir()
        return 0

    monkeypatch.setattr(yt, "cmd_get", fake_get)
    folder = yt.ensure_folder("abcdefghijk")
    assert called == ["abcdefghijk"]
    assert folder == tmp_path / "자동생성폴더 abcdefghijk"


# 5. Caption selection priority & auto dedupe
def test_caption_priority_ignores_auto_ko_translation():
    info_translated = {"automatic_captions": {"ko": [{}], "en-orig": [{}]}}
    assert yt.pick_caption_track(info_translated) == ("en-orig", True, "en-orig")
    assert yt.choose_caption(info_translated, {"ko.json3": "tr.json3", "en-orig.json3": "orig.json3"}) == (
        "orig.json3",
        "en-orig",
    )

    info_human_en = {"subtitles": {"en-GB": [{}]}, "automatic_captions": {"en-orig": [{}], "ko": [{}]}}
    assert yt.pick_caption_track(info_human_en) == ("en-GB", False, "en")

    info_auto_ko = {"subtitles": {"en": [{}]}, "automatic_captions": {"ko-orig": [{}]}}
    assert yt.pick_caption_track(info_auto_ko) == ("ko-orig", True, "ko-orig")

    info_human_ko = {"subtitles": {"ko-KR": [{}]}, "automatic_captions": {"ko-orig": [{}]}}
    assert yt.pick_caption_track(info_human_ko) == ("ko-KR", False, "ko")

    assert yt.pick_caption_track({}) is None
    assert yt.choose_caption({}, {}) is None


def test_caption_group_chapter_and_auto_dedupe():
    events = [(0, "안녕"), (12, "반가워요"), (35, "다음")]
    chapters = [{"start_time": 20, "title": "둘째"}]
    assert yt.captions_text(events, chapters) == "[0:00] 안녕 반가워요\n## 0:20 둘째\n[0:35] 다음\n"
    dup_events = [(0, "같은 줄"), (3, "같은 줄"), (6, "다른 줄")]
    assert yt.captions_text(dup_events, dedupe=True) == "[0:00] 같은 줄 다른 줄\n"


# 6. maybe_reexec uses subprocess.run, preserves spaces, checks uiautomation
def test_reexec_guard(monkeypatch):
    monkeypatch.setenv("YT_CV2_REEXEC", "1")
    yt.maybe_reexec()


@pytest.mark.parametrize("missing_mod", ["cv2", "uiautomation"])
def test_reexec_preserves_spaced_args_and_returncode(monkeypatch, missing_mod):
    calls = []
    original = builtins.__import__

    def importer(name, *args, **kwargs):
        if name == missing_mod:
            raise ImportError(f"fake missing {missing_mod}")
        return original(name, *args, **kwargs)

    class FakePath:
        def __init__(self, value):
            self.value = str(value)

        def __truediv__(self, other):
            return FakePath(self.value + "/" + str(other))

        def is_file(self):
            return True

        def resolve(self):
            return FakePath("resolved:" + self.value)

        def __str__(self):
            return self.value

    def fake_run(cmd, env=None, **kwargs):
        calls.append((cmd, env))
        return subprocess.CompletedProcess(cmd, 7)

    monkeypatch.delenv("YT_CV2_REEXEC", raising=False)
    monkeypatch.setitem(sys.modules, missing_mod, None)
    monkeypatch.setattr(builtins, "__import__", importer)
    monkeypatch.setattr(yt, "Path", FakePath)
    monkeypatch.setattr(yt.sys, "executable", r"C:\OtherPython\python.exe")
    monkeypatch.setattr(yt.sys, "argv", ["yt.py", "find", "내가 최근에 저장한 영상"])
    monkeypatch.setattr(yt.subprocess, "run", fake_run)

    with pytest.raises(SystemExit) as exc:
        yt.maybe_reexec()

    assert exc.value.code == 7
    assert len(calls) == 1
    cmd, env = calls[0]
    assert cmd[-1] == "내가 최근에 저장한 영상"
    assert env["YT_CV2_REEXEC"] == "1"


# 7. cmd_find dedupe likes, missing matched playlist fetch, history competes without saving
def test_cmd_find_dedupes_new_and_old_likes(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(yt, "lists_path", lambda: tmp_path / "lists.json")
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    monkeypatch.setattr(yt, "load_saved_videos", lambda: [])
    old_likes = tmp_path / "personal-knowledge-inbox" / "youtube" / "likes.json"
    old_likes.parent.mkdir(parents=True)
    old_likes.write_text(
        json.dumps([{"id": "abcdefghijk", "title": "파이썬 강의", "channel": "채널", "length": "5분"}]),
        encoding="utf-8",
    )
    yt.write_list_cache(
        {
            "read_at": "2099-12-25T00:00:00+00:00",
            "playlists": [],
            "lists": {
                "좋아요": {
                    "id": "LL",
                    "videos": [
                        {"id": "other000001", "title": "다른 영상", "channel": "채널", "length": "3분"},
                        {"id": "abcdefghijk", "title": "파이썬 강의", "channel": "채널", "length": "5분"},
                    ],
                }
            },
        }
    )

    assert yt.cmd_find("파이썬", no_desc=True) == 0
    out = capsys.readouterr().out
    line = next(row for row in out.splitlines() if "abcdefghijk" in row)
    cols = line.split("\t")
    assert cols[5] == "좋아요 2번째"
    expected = yt.score("파이썬", {"title": "파이썬 강의", "channel": "채널"}, 2, ["좋아요"])
    assert float(cols[6]) == pytest.approx(expected, abs=0.1)


def test_cmd_find_fetches_only_missing_matched_playlist(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "lists_path", lambda: tmp_path / "lists.json")
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    monkeypatch.setattr(yt, "load_saved_videos", lambda: [])
    yt.write_list_cache(
        {
            "read_at": "2099-12-25T00:00:00+00:00",
            "playlists": [{"name": "자동화", "id": "PLAUTO1"}],
            "lists": {"좋아요": {"id": "LL", "videos": []}},
        }
    )
    read_urls = []

    def fake_read(url):
        read_urls.append(url)
        return [("https://youtube.com/watch?v=dKahIpCWuhg&list=PLAUTO1", "에이전트 관리 10분")], ["에이전트 관리", "채널"]

    monkeypatch.setattr(yt, "read_page", fake_read)
    assert yt.cmd_find("자동화에 저장한 오케스트레이션", no_desc=True) == 0
    assert read_urls == ["https://www.youtube.com/playlist?list=PLAUTO1"]
    saved = json.loads((tmp_path / "lists.json").read_text(encoding="utf-8"))
    assert "자동화" in saved["lists"]


def test_history_competes_in_same_table_and_not_saved(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(yt, "lists_path", lambda: tmp_path / "lists.json")
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    monkeypatch.setattr(yt, "load_saved_videos", lambda: [])
    yt.write_list_cache(
        {
            "read_at": "2099-12-25T00:00:00+00:00",
            "playlists": [],
            "lists": {"좋아요": {"id": "LL", "videos": []}},
        }
    )
    before = (tmp_path / "lists.json").read_text(encoding="utf-8")
    monkeypatch.setattr(
        yt,
        "read_page",
        lambda url: ([("https://youtube.com/watch?v=abcdefghijk&t=292s", "찾을 제목")], ["찾을 제목", "채널"]),
    )

    assert yt.cmd_find("찾을", history=True, no_desc=True) == 0
    out = capsys.readouterr().out
    assert "1\tabcdefghijk\t찾을 제목\t채널\t\t시청 기록 1번째\t" in out
    assert (tmp_path / "lists.json").read_text(encoding="utf-8") == before


# 8. words & score
def test_words_strips_particles_and_stopwords():
    query = "내가 최근에 우리 유튜브를 좋은 누르고 저장한 저장한것 것같아 같아 영상 보고 토대로 자동화에 파이썬으로 클로드하고"
    assert yt.words(query) == ["자동화", "파이썬", "클로드"]


@pytest.mark.parametrize("query", ["AI코딩", "ai 코딩", "AI·코딩"])
def test_playlist_names_ignore_punctuation_and_spacing(query):
    playlists = [{"name": "AI·코딩", "id": "PLAI"}]
    assert yt.match_playlists(query, playlists) == playlists
    assert yt.playlist_match_words(query, ["AI·코딩"])
    assert yt.score(query, {"title": "영상", "channel": ""}, 1, ["AI·코딩"]) > 0


def test_playlist_name_commas_and_short_fragment_boundary():
    assert yt.match_playlists("노트 지식관리", [{"name": "노트,지식관리", "id": "PL1"}])
    assert yt.match_playlists("수업", [{"name": "수업준비", "id": "PL2"}])
    assert not yt.match_playlists("메일", [{"name": "AI·코딩", "id": "PL3"}])


def test_score_joint_like_playlist_rank_and_no_playlist_title_bias():
    query = "최근에 오케스트레이션 관련해서 좋은유튜브를 좋아요 누르고 자동화에 저장"
    target = {"id": "dKahIpCWuhg", "title": "내가 병목인 이유 | 에이전트를 관리하는 법", "channel": "작업실"}
    old_auto = {"id": "x0000000000", "title": "자동화 오래된 영상", "channel": "채널"}
    others = [
        {"id": f"x{i:010d}"[-11:], "title": f"다른 주제 영상 {i}", "channel": "채널"}
        for i in range(1, 20)
    ]
    rows = [target, old_auto, *others]
    scored = sorted(
        rows,
        key=lambda v: yt.score(
            query,
            v,
            1 if v is old_auto else rows.index(v) + 1,
            ["좋아요", "자동화"] if v is target else ["자동화"],
        ),
    )
    assert scored[-1]["id"] == target["id"]
    assert yt.score("자동화", old_auto, 1, ["자동화"]) == yt.score(
        "자동화", {"title": "전혀 다른 제목", "channel": "채널"}, 1, ["자동화"]
    )


# 9. playlists_from dedupe by id, keep WL once
def test_playlist_links_dedupe_by_id_keep_wl_once():
    links = [
        ("https://youtube.com/watch?v=abcdefghijk&list=PL123", "자동화"),
        ("https://youtube.com/playlist?list=PL123", "전체 재생목록 보기"),
        ("https://youtube.com/playlist?list=PL123", "자동화 별칭"),
        ("https://youtube.com/playlist?list=PL456", "자동화"),
        ("https://youtube.com/playlist?list=WL", "나중에 볼 동영상"),
        ("https://youtube.com/playlist?list=WL", "나중에 볼 동영상"),
    ]
    assert yt.playlists_from(links) == [
        {"name": "자동화", "id": "PL123"},
        {"name": "자동화", "id": "PL456"},
        {"name": "나중에 볼 동영상", "id": "WL"},
    ]


def test_playlist_and_history_rows():
    links = [
        ("https://youtube.com/watch?v=abcdefghijk&list=PL1", "제목 28분 16초"),
        ("https://youtube.com/watch?v=zyxwvutsrqp&t=292s", "기록 영상 4분 2초"),
        ("https://youtube.com/shorts/12345678901", "짧은 영상 1분"),
    ]
    texts = ["제목", "채널A", "기록 영상", "채널B", "짧은 영상", "채널C"]
    assert yt.rows_from(links, texts) == [{"id": "abcdefghijk", "title": "제목", "length": "28분 16초", "channel": "채널A"}]
    assert [v["id"] for v in yt.history_rows(links, texts)] == ["abcdefghijk", "zyxwvutsrqp", "12345678901"]


@pytest.mark.parametrize(
    "value, expected",
    [
        ("https://youtu.be/abcdefghijk?si=x", "abcdefghijk"),
        ("https://youtube.com/watch?v=abcdefghijk&t=3", "abcdefghijk"),
        ("https://youtube.com/shorts/abcdefghijk", "abcdefghijk"),
        ("-i792cQ9j0w", "-i792cQ9j0w"),
    ],
)
def test_id(value, expected):
    assert yt.get_id(value) == expected


# 10. merge_strip_answers supports 3-digit minutes and filters out-of-range (±5s)
def test_strip_merge_100min_and_range_filter():
    merged = yt.merge_strip_answers(
        ["0:12 hello\nnoise", "0:20 hello\n0:08 world\nbad\n100:05 late"],
    )
    assert merged == [(8, "world"), (12, "hello"), (6005, "late")]

    ranged = yt.merge_strip_answers(
        ["0:04 too-early\n0:05 edge-ok\n0:35 edge-high\n0:36 too-late", "100:05 valid-long\n99:50 out"],
        ranges=[(10, 30), (6000, 6020)],
    )
    assert ranged == [(5, "edge-ok"), (35, "edge-high"), (6005, "valid-long")]
    assert yt.has_burned_in([(1, "a"), (2, "b"), (3, "c")], 1)
    assert not yt.has_burned_in([(1, "a"), (2, "b")], 1)


def test_term_diff():
    assert yt.term_diff("[0:10] Soul GPT Herdr\n[0:20] Sol Herdr", "[0:10] 소울 GPT 허더\n") == [
        ("Herdr", 10, 2),
        ("Soul", 10, 1),
        ("Sol", 20, 1),
    ]


def test_gemini_retries_and_cached(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    for i in range(3):
        (tmp_path / f"strip{i:02d}.jpg").write_bytes(b"x")
    (tmp_path / "strip00.txt").write_text("0:00 cached", encoding="utf-8")
    calls = []

    def request(paths, key, model, thinking=True):
        calls.append((paths[0].name, model, thinking))
        if len(calls) == 1:
            raise RuntimeError("thinking config unsupported")
        if model == "gemini-3.8-flash":
            raise RuntimeError("HTTP 429")
        return f"0:{len(calls):02d} text"

    answers, missing = yt.read_strips(tmp_path, [(0, 10), (12, 20), (22, 30)], request)
    assert not missing and answers[0] == "0:00 cached"
    assert any(m == "gemini-3.7-flash" for _, m, _ in calls)
    assert any(not t for _, _, t in calls)


# 11. No fake data_dir fallback & no semicolon statement chaining
def test_no_fake_data_dir_or_semicolon_statements():
    src = (Path(__file__).parents[1] / "yt.py").read_text(encoding="utf-8")
    assert "from skill_env import data_dir, load_env" in src
    assert "def data_dir(" not in src
    assert "def load_env(" not in src
    assert len(src.splitlines()) <= 1000
    assert not any(";" in line and not line.lstrip().startswith("#") for line in src.splitlines())


def test_cli_accepts_leading_dash_id(monkeypatch):
    monkeypatch.setenv("YT_CV2_REEXEC", "1")
    got = []
    monkeypatch.setattr(yt, "cmd_get", lambda value: got.append(value) or 0)
    assert yt.main(["get", "-i792cQ9j0w"]) == 0
    assert got == ["-i792cQ9j0w"]


def test_cmd_new_without_visible_sort_uses_likes_direction_fallback(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    monkeypatch.setattr(yt, "read_list_cache", lambda: {"read_at": "", "playlists": [], "lists": {}})
    monkeypatch.setattr(yt, "write_list_cache", lambda cache: None)
    calls = []
    def fake_read(url):
        calls.append(url)
        if "feed/playlists" in url:
            return [("https://youtube.com/playlist?list=PLAI", "AI·코딩")], []
        return ([
            ("https://youtube.com/watch?v=dKahIpCWuhg&list=PLAI", "이미 본 영상"),
            ("https://youtube.com/watch?v=abcdefghijk&list=PLAI", "새 영상 1분"),
            ("https://youtube.com/watch?v=zyxwvutsrqp&list=PLAI", "새 영상 둘"),
        ], ["이미 본 영상", "채널", "새 영상", "채널", "새 영상 둘", "채널"])
    monkeypatch.setattr(yt, "read_page", fake_read)
    assert yt.cmd_new("최근 저장한 유튜브 AI코딩") == 0
    out = capsys.readouterr().out
    assert "abcdefghijk" in out and "zyxwvutsrqp" in out
    assert "dKahIpCWuhg" not in out
    assert out.index("zyxwvutsrqp") < out.index("abcdefghijk")
    assert len(calls) == 2


def test_cmd_new_records_hidden_count_and_retries_short_playlist_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    cache = {"read_at": "", "playlists": [], "lists": {}}
    monkeypatch.setattr(yt, "read_list_cache", lambda: cache)
    monkeypatch.setattr(yt, "write_list_cache", lambda value: None)
    reads = []
    def fake_read(url):
        reads.append(url)
        if "feed/playlists" in url:
            return ([ ("https://youtube.com/playlist?list=PLHID", "투자") ], [])
        if len(reads) == 2:
            return ([ (f"https://youtube.com/watch?v=video00000{i}&list=PLHID", f"영상 {i}") for i in range(1, 3) ],
                    ["동영상 5개", "사용할 수 없는 동영상 2개가 숨겨졌습니다"])
        return ([ (f"https://youtube.com/watch?v=video00000{i}&list=PLHID", f"영상 {i}") for i in range(1, 4) ],
                ["동영상 5개", "사용할 수 없는 동영상 2개가 숨겨졌습니다"])
    monkeypatch.setattr(yt, "read_page", fake_read)
    monkeypatch.setattr(yt, "vault_video_ids", lambda: set())
    assert yt.cmd_new("투자") == 0
    output = capsys.readouterr().out
    assert len(reads) == 3
    assert cache["lists"]["투자"]["hidden_count"] == 2
    assert len(cache["lists"]["투자"]["videos"]) == 3
    assert "숨겨진 영상 2편(삭제·비공개)" in output
    assert "목록에서 읽지 못함" not in output


def test_cmd_new_refreshes_only_selected_read_at_and_find_keeps_fresh_cache(monkeypatch, capsys):
    old_global = (yt.datetime.now(yt.timezone.utc) - yt.timedelta(minutes=5)).isoformat()
    cache = {"read_at": old_global, "playlists": [], "lists": {"좋아요": {"id": "LL", "read_at": old_global, "videos": [{"id": "likes-old"}]}}}
    writes = []
    reads = []
    monkeypatch.setattr(yt, "read_list_cache", lambda: cache)
    monkeypatch.setattr(yt, "write_list_cache", lambda value: writes.append(json.loads(json.dumps(value))))
    monkeypatch.setattr(yt, "read_page", lambda url: reads.append(url) or (
        ([ ("https://youtube.com/playlist?list=PLAI", "AI·코딩") ], []) if "feed/playlists" in url else
        ([("https://youtube.com/watch?v=abcdefghijk&list=PLAI", "새 영상")], ["새 영상", "채널"])
    ))
    monkeypatch.setattr(yt, "vault_video_ids", lambda: set())
    assert yt.cmd_new("AI코딩") == 0
    capsys.readouterr()
    assert cache["read_at"] == old_global
    assert cache["lists"]["AI·코딩"]["read_at"] != old_global
    assert yt.cmd_find("없는 영상", no_desc=True) == 0
    assert len(reads) == 2


def test_done_is_idempotent_and_bad_json_is_preserved(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    assert yt.cmd_done(["abcdefghijk"], "확인") == 0
    assert yt.cmd_done(["abcdefghijk"], "다시") == 0
    path = tmp_path / "personal-youtube-desk" / "audited.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["videos"]["dKahIpCWuhg"]["date"] == "2026-12-25"
    assert data["videos"]["abcdefghijk"]["note"] == "확인"
    path.write_text("{broken", encoding="utf-8")
    assert yt.cmd_done(["zyxwvutsrqp"]) == 1
    assert path.read_text(encoding="utf-8") == "{broken"


def test_read_audited_initial_date_is_real_review_date(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    assert yt.read_audited()["videos"]["dKahIpCWuhg"]["date"] == "2026-12-25"


def test_recent_direction_top_is_recent():
    videos = [{"id": x} for x in "abcde"]
    liked = [{"id": x} for x in "abcde"]
    reverse, reason = yt.recent_direction(videos, liked)
    assert not reverse and "겹침 5편" in reason


def test_recent_direction_bottom_is_recent():
    videos = [{"id": x} for x in "abcde"]
    liked = [{"id": x} for x in "edcba"]
    reverse, reason = yt.recent_direction(videos, liked)
    assert reverse and "겹침 5편" in reason


def test_recent_direction_few_overlaps_guesses_bottom():
    videos = [{"id": x} for x in "abc"]
    reverse, reason = yt.recent_direction(videos, [{"id": "a"}, {"id": "x"}])
    assert reverse and "짐작" in reason and "겹침 1편" in reason


@pytest.mark.parametrize(
    ("label", "reverse", "recent_text"),
    [
        ("최근에 추가된 날짜 (최신순)", False, "위가 최근"),
        ("최근에 추가된 날짜 (오래된 순)", True, "아래가 최근"),
    ],
)
def test_sort_direction_reads_visible_recent_order(label, reverse, recent_text):
    got_reverse, reason = yt.sort_direction(label)
    assert got_reverse is reverse
    assert recent_text in reason and label in reason


@pytest.mark.parametrize("label", ["인기순", "직접"])
def test_sort_direction_reports_non_time_sort(label):
    reverse, reason = yt.sort_direction(label)
    assert reverse is None
    assert "저장 시각 순서가 아님" in reason


def test_playlist_sort_label_reads_only_sort_control_between_header_and_filters():
    assert yt.playlist_sort_label(["동영상 96개", "조회수 3회", "모두 재생", "직접", "전체", "동영상"]) == "직접"
    assert yt.playlist_sort_label(["동영상 96개", "모두 재생", "전체", "동영상"]) is None


def test_cmd_new_prefers_visible_sort_label_over_likes_guess(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    monkeypatch.setattr(yt, "read_list_cache", lambda: {"read_at": "", "playlists": [], "lists": {"좋아요": {"videos": [{"id": "a0000000001"}, {"id": "b0000000002"}, {"id": "c0000000003"}]}}})
    monkeypatch.setattr(yt, "write_list_cache", lambda cache: None)
    def fake_read(url):
        if "feed/playlists" in url:
            return [("https://youtube.com/playlist?list=PLAI", "AI·코딩")], []
        links = [(f"https://youtube.com/watch?v={vid}&list=PLAI", vid) for vid in ("a0000000001", "b0000000002", "c0000000003")]
        return links, ["동영상 3개", "조회수 3회", "모두 재생", "최근에 추가된 날짜 (최신순)", "전체", "동영상", "a0000000001", "채널", "b0000000002", "채널", "c0000000003", "채널"]
    monkeypatch.setattr(yt, "read_page", fake_read)
    monkeypatch.setattr(yt, "vault_video_ids", lambda: set())

    assert yt.cmd_new("AI코딩") == 0

    out = capsys.readouterr().out
    assert out.splitlines()[0] == "방향: 위가 최근 · 정렬 이름: 최근에 추가된 날짜 (최신순) (위가 최근)"
    assert out.index("a0000000001") < out.index("c0000000003")


def test_cmd_new_direct_sort_uses_likes_to_find_recent_bottom(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    liked = [{"id": vid} for vid in ("c0000000003", "b0000000002", "a0000000001")]
    monkeypatch.setattr(yt, "read_list_cache", lambda: {"read_at": "", "playlists": [], "lists": {"좋아요": {"videos": liked}}})
    monkeypatch.setattr(yt, "write_list_cache", lambda cache: None)
    def fake_read(url):
        if "feed/playlists" in url:
            return [("https://youtube.com/playlist?list=PLAI", "AI·코딩")], []
        links = [(f"https://youtube.com/watch?v={vid}&list=PLAI", vid) for vid in ("a0000000001", "b0000000002", "c0000000003")]
        return links, ["동영상 3개", "모두 재생", "직접", "전체", "영상"]
    monkeypatch.setattr(yt, "read_page", fake_read)
    monkeypatch.setattr(yt, "vault_video_ids", lambda: set())

    assert yt.cmd_new("AI코딩") == 0

    out = capsys.readouterr().out
    assert out.splitlines()[0] == "정렬: 직접 · 아래가 최근(좋아요 3편과 견줌)"
    assert out.index("c0000000003") < out.index("b0000000002") < out.index("a0000000001")


def test_likes_rows_falls_back_to_inbox_likes_json(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    path = tmp_path / "personal-knowledge-inbox" / "youtube" / "likes.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps([{"id": "abcdefghijk"}]), encoding="utf-8")
    assert yt.likes_rows({}) == [{"id": "abcdefghijk"}]


def test_rows_from_actual_playlist_card_shape_and_missing_channel():
    links = [
        ("https://youtube.com/watch?v=abcdefghijk&list=PL1", "설명 영상"),
        ("https://youtube.com/watch?v=lmnopqrstuv&list=PL1", "채널 없는 영상"),
    ]
    texts = ["설명 영상 21분", "설명 영상", "실제 채널", "•", "9.8만", "채널 없는 영상 8분 4초", "채널 없는 영상", "다음 카드 영상 7분"]
    rows = yt.rows_from(links, texts)
    assert rows == [
        {"id": "abcdefghijk", "title": "설명 영상", "length": "21분", "channel": "실제 채널"},
        {"id": "lmnopqrstuv", "title": "채널 없는 영상", "length": "8분 4초", "channel": ""},
    ]


def test_cmd_new_filters_vault_and_reports_missing_vault(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(yt, "data_dir", lambda name: tmp_path / name)
    monkeypatch.setattr(yt, "read_list_cache", lambda: {"read_at": "", "playlists": [], "lists": {"좋아요": {"videos": []}}})
    monkeypatch.setattr(yt, "write_list_cache", lambda cache: None)
    monkeypatch.setattr(yt, "read_page", lambda url: (
        ([ ("https://youtube.com/playlist?list=PLAI", "AI·코딩") ], []) if "feed/playlists" in url else
        ([(f"https://youtube.com/watch?v={v}&list=PLAI", v) for v in ("abcdefghijk", "lmnopqrstuv")], ["abcdefghijk", "채널", "lmnopqrstuv", "채널"])
    ))
    monkeypatch.setattr(yt, "vault_video_ids", lambda: {"abcdefghijk"})
    assert yt.cmd_new("AI코딩") == 0
    out = capsys.readouterr().out
    assert "점검함 0 · 볼트에 정리됨 1" in out
    assert "abcdefghijk" not in out and "lmnopqrstuv" in out
    monkeypatch.setattr(yt, "vault_video_ids", lambda: (_ for _ in ()).throw(RuntimeError("vault missing")))
    assert yt.cmd_new("AI코딩") == 0
    out = capsys.readouterr().out
    assert "볼트를 찾지 못해 제외하지 않음" in out
    assert "abcdefghijk" in out


def test_new_no_playlist_lists_available_names(monkeypatch, capsys):
    monkeypatch.setattr(yt, "read_page", lambda url: ([("https://youtube.com/playlist?list=PL1", "요리")], []))
    assert yt.cmd_new("게임") == 1
    assert "요리" in capsys.readouterr().out


def test_gemini_read_timeout_moves_to_next_model(tmp_path, monkeypatch):
    """대답 없이 끊겨도 전체가 멈추지 않고 다음 모델로 읽는다(ISSUE-001, 12-26)."""
    monkeypatch.setattr(yt, "load_env", lambda *a, **kw: None)
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    (tmp_path / "strip00.jpg").write_bytes(b"x")
    used = []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self):
            if len(used) == 1:
                raise TimeoutError("The read operation timed out")
            return b'{"candidates":[{"content":{"parts":[{"text":"[0:01] ok"}]}}]}'

    def fake_open(req, timeout=0):
        used.append(req.full_url)
        return Reply()

    monkeypatch.setattr(yt.urllib.request, "urlopen", fake_open)
    answers, missing = yt.read_strips(tmp_path, [(0, 10)])
    assert answers == ["[0:01] ok"] and missing == []
    assert len(used) == 2 and used[0] != used[1]


def test_playlist_total_and_rows_keep_more_than_100_videos():
    links = [(f"https://www.youtube.com/watch?v={i:011d}&list=PLtest", f"영상 {i}") for i in range(137)]
    assert yt.page_reader.playlist_total(["동영상 137개"]) == 137
    assert len(yt.rows_from(links, [f"영상 {i}" for i in range(137)])) == 137


def test_failed_window_close_does_not_raise_or_change_collected_read():
    page = ([('url', '제목')], ['동영상 1개', '제목'])
    win32gui = Mock()
    win32gui.IsWindow.return_value = True
    win32gui.PostMessage.side_effect = RuntimeError("close failed")
    assert yt.page_reader.close_opened_window(22, {11}, win32gui) is False
    assert page[0][0][1] == "제목"
    win32gui.PostMessage.assert_called_once_with(22, 0x0010, 0, 0)


def test_close_only_targets_window_opened_by_this_call():
    win32gui = Mock()
    win32gui.IsWindow.return_value = True
    assert yt.page_reader.close_opened_window(22, {22}, win32gui) is False
    win32gui.PostMessage.assert_not_called()
