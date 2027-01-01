import importlib.util
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SKILL = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("youtube_desk_notebook", SKILL / "notebook.py")
nb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nb)


def test_stamp_lines_keeps_one_time_marker_about_every_90_seconds():
    text = "[0:00] one\n[0:20] two\n[1:31] three\n[3:10] four"
    assert nb.stamp_lines(text) == "[0:00:00] one\ntwo\n[0:01:31] three\n[0:03:10] four"


def test_partial_screen_transcript_is_rejected_and_build_warns_about_short_auto(tmp_path,capsys,monkeypatch):
    screen=tmp_path/"screen.txt"; auto=tmp_path/"auto.txt"
    screen.write_text("[1:39] partial start\n[3:39] partial end\n",encoding="utf-8")
    auto.write_text("[0:00] full start\n[28:00] full end\n",encoding="utf-8")
    video={"id":"dKahIpCWuhg","title":"병목","length":"28분 16초"}
    assert not nb._screen_transcript_complete(screen,1696)
    rendered,source=nb.render_video(video,{"duration":1696},tmp_path)
    assert source=="자동 자막(auto.txt)"
    assert "full start" in rendered and "partial start" not in rendered
    monkeypatch.setattr(nb,"OUT_ROOT",tmp_path/"out")
    monkeypatch.setattr(nb,"playlist",lambda _name:({"name":"목록"},[video]))
    monkeypatch.setattr(nb,"metadata",lambda _video:({"duration":1696,"title":"병목"},tmp_path))
    assert nb.cmd_build("목록")==0
    assert "짧은 대본 의심" in capsys.readouterr().out


def test_transcript_quote_checks_distinguish_exact_similar_missing_wrong_video_and_time(monkeypatch,tmp_path):
    video={"id":"video-one","title":"영상 하나","length":"5분"}
    other={"id":"video-two","title":"영상 둘","length":"5분"}
    folders={"video-one":tmp_path/"one","video-two":tmp_path/"two"}
    for folder in folders.values(): folder.mkdir()
    (folders["video-one"]/"auto.txt").write_text("[0:00] alpha exact phrase appears here\n[1:00] another sentence\n[4:50] end\n",encoding="utf-8")
    (folders["video-two"]/"auto.txt").write_text("[0:00] totally different words appear here\n[4:50] end\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda v:({"title":v["title"],"duration":300,"webpage_url":f"https://youtube.com/watch?v={v['id']}"},folders[v["id"]]))
    answer='“alpha exact phrase appears here” (영상 하나, [0:00]) “alpha exact phrase appears slightly” (영상 하나, [0:00]) “totally different words appear here” (영상 하나, [5:30]) “invented quote” (영상 둘, [1:30])'
    rows=nb.transcript_quote_checks(answer,[video,other])
    assert [r["status"] for r in rows]==["있음","비슷함","있음","없음"]
    assert rows[0]["timestamp"]=="0:00" and rows[0]["timestamp_match"]=="맞음"
    assert rows[2]["video_match"]=="틀림"
    assert rows[2]["timestamp_match"]=="틀림"


def test_quote_check_finds_text_across_timestamp_and_subtitle_markers(monkeypatch,tmp_path):
    video={"id":"crossing-video","title":"경계 영상","length":"2분"}
    folder=tmp_path/"crossing"; folder.mkdir()
    (folder/"auto.txt").write_text("[0:00] 첫 문장 연결\n## 0:30 중간 소제목\n[0:31] 표시 경계를 넘습니다.\n[1:30] 끝\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda _v:({"title":"경계 영상","duration":120},folder))
    row=nb.transcript_quote_checks('“첫 문장 연결 표시 경계를 넘습니다.” (경계 영상, [0:20])',[video])[0]
    assert row["status"]=="있음"
    assert row["video_match"]=="맞음"
    assert row["timestamp"]=="0:00"
    assert row["timestamp_match"]=="맞음"


def test_quote_check_keeps_paragraphs_and_accepts_nearby_or_before_timestamps(monkeypatch,tmp_path):
    video={"id":"video-one","title":"영상 하나","length":"5분"}
    folder=tmp_path/"one"; folder.mkdir()
    (folder/"auto.txt").write_text("## 1:00 소제목\n[1:01] 첫 번째 문장입니다. 두 번째 문장이 이어집니다.\n[2:20] 다음 내용입니다.\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda _v:({"title":"영상 하나","duration":300},folder))
    answer='첫 인용: “첫 번째 문장입니다.” (영상 하나, [1:25])\n\n뒤 인용 [0:20] “다음 내용입니다.”'
    rows=nb.transcript_quote_checks(answer,[video])
    assert [row["status"] for row in rows]==["있음","있음"]
    assert [row["timestamp_match"] for row in rows]==["맞음","틀림"]
    assert [row["timestamp"] for row in rows]==["1:01","2:20"]


def test_quote_check_splits_ellipsis_and_keeps_unreadable_time_unknown(monkeypatch,tmp_path):
    video={"id":"video-one","title":"영상 하나","length":"5분"}
    folder=tmp_path/"one"; folder.mkdir()
    (folder/"auto.txt").write_text("[0:40] 하나의 마크다운 파일부터 시작해라.\n[1:41] 맥락을 추려내서 저장을 하는 겁니다.\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda _v:({"title":"영상 하나","duration":300},folder))
    rows=nb.transcript_quote_checks('“하나의 마크다운 파일부터 시작해라... 맥락을 추려내서 저장을 하는 겁니다.”',[video])
    assert len(rows)==1
    assert rows[0]["status"]=="있음"
    assert rows[0]["timestamp_match"]=="모름"


def test_quote_check_prefers_uploaded_bundle_heading_and_timestamp(monkeypatch,tmp_path):
    video={"id":"video-one","title":"실제 영상 제목","length":"5분"}
    folder=tmp_path/"one"; folder.mkdir()
    (folder/"auto.txt").write_text("[0:00] fallback should not win\n[4:50] end\n",encoding="utf-8")
    bundle=tmp_path/"bundle";bundle.mkdir()
    (bundle/"topic.md").write_text("# 주제\n\n## 실제 영상 제목\n- 주소: https://www.youtube.com/watch?v=video-one\n- 대본: 자동 자막(auto.txt)\n\n### 0:00 서론\n[0:00:00] 처음 문장입니다.\n\n### 2:23 5살에게 설명하는 AI 공용 일기장\n[0:02:23] 첫 번째는 아이 정보는 되게 중요하네. 저장해야 된다.\n\n---\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda _v:({"title":"실제 영상 제목","duration":300},folder))
    rows=nb.transcript_quote_checks('영상: 5살에게 설명하는 AI 공용 일기장 “첫 번째는 아이 정보는 되게 중요하네. 저장해야 된다.” [0:02:23]',[video],bundle)
    assert rows[0]["status"]=="있음"
    assert rows[0]["timestamp"]=="0:02:23"
    assert rows[0]["timestamp_match"]=="맞음"
    assert rows[0]["subtitle"]=="5살에게 설명하는 AI 공용 일기장"
    assert rows[0]["video_match"]=="소제목"


def test_quote_check_handles_multiple_times_and_subtitle_title(monkeypatch,tmp_path):
    video={"id":"synthetic-video","title":"짧은 대본 제목","length":"3분"}
    folder=tmp_path/"synthetic"; folder.mkdir()
    (folder/"auto.txt").write_text("## 1:00 작은 주제\n[1:01] 지어낸 짧은 대본 문장입니다.\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda _v:({"title":"짧은 대본 제목","duration":180},folder))
    answer='[분:초]: [0:58] / [1:22]\n(작은 주제) “지어낸 짧은 대본 문장입니다.”'
    row=nb.transcript_quote_checks(answer,[video])[0]
    assert row["status"]=="있음"
    assert row["answer_timestamp"]==["0:58","1:22"]
    assert row["timestamp_match"]=="맞음"
    assert row["video_match"]=="소제목"


def test_quote_check_reads_hour_minute_second_and_leaves_unknown_title(monkeypatch,tmp_path):
    video={"id":"synthetic-video","title":"짧은 대본 제목","length":"2시간"}
    folder=tmp_path/"synthetic"; folder.mkdir()
    (folder/"auto.txt").write_text("[1:00:00] 지어낸 또 다른 문장입니다.\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda _v:({"title":"짧은 대본 제목","duration":7200},folder))
    row=nb.transcript_quote_checks('[1:00:20] “지어낸 또 다른 문장입니다.”',[video])[0]
    assert row["status"]=="있음"
    assert row["answer_timestamp"]==["1:00:20"]
    assert row["timestamp_match"]=="맞음"
    assert row["video_match"]=="모름"


def test_quote_check_uses_real_bundle_without_auto_file_and_prefers_citation_title(monkeypatch,tmp_path):
    video={"id":"synthetic-video","title":"대본에 있는 영상","length":"3분"}
    folder=tmp_path/"synthetic"; folder.mkdir()
    bundle=tmp_path/"bundle"; bundle.mkdir()
    (bundle/"guide.md").write_text("# 길잡이\n- 대본에 있는 영상 — https://www.youtube.com/watch?v=synthetic-video\n",encoding="utf-8")
    (bundle/"topic.md").write_text("## 대본에 있는 영상\n- 주소: https://www.youtube.com/watch?v=synthetic-video\n- 대본: 자동 자막(auto.txt)\n### 1:00 작은 주제\n[1:01] 묶음 글에서만 읽히는 짧은 문장입니다.\n---\n",encoding="utf-8")
    monkeypatch.setattr(nb,"metadata",lambda _v:({"title":"대본에 있는 영상","duration":180},folder))
    answer='앞에 다른 영상 제목이 있어도 괜찮습니다. “묶음 글에서만 읽히는 짧은 문장입니다.” (대본에 있는 영상, [1:00])'
    row=nb.transcript_quote_checks(answer,[],bundle)[0]
    assert row["status"]=="있음"
    assert row["timestamp_match"]=="맞음"
    assert row["video_match"]=="맞음"


def test_cited_title_uses_nearest_numbered_video_item_when_answer_is_unbroken():
    answer="1. 영상: 첫 영상 제목 (채널: A) 요약 2. 영상: 두 번째 영상 제목 (채널: B) 인용 문장"
    assert nb._cited_video_title(answer,"인용 문장",["첫 영상 제목","두 번째 영상 제목"])=="두 번째 영상 제목"


def test_page_reader_scrolls_until_all_137_playlist_links_are_collected():
    state = {"page": 0}
    pages = []
    for start in range(0, 137, 10):
        controls = []
        for index in range(start, min(start + 10, 137)):
            vid = f"{index:011d}"
            controls.append(SimpleNamespace(
                Name=f"제목 {index}", ControlTypeName="HyperlinkControl",
                Element=SimpleNamespace(GetCachedPropertyValue=lambda _prop, url=f"https://youtube.com/watch?v={vid}&list=PL1": url),
            ))
        controls.append(SimpleNamespace(Name="동영상 137개", ControlTypeName="TextControl"))
        pages.append(controls)

    class Scroll:
        def Scroll(self, _horizontal, _vertical):
            state["page"] = min(state["page"] + 1, len(pages) - 1)

    scroll_control = SimpleNamespace(Name="", ControlTypeName="PaneControl", GetPattern=lambda _pattern: Scroll())

    class Quiet:
        @staticmethod
        def read(_hwnd, reader, _done, seconds=4):
            return reader()

    # Read_all takes a control window; its fresh tree changes after each ScrollPattern call.
    class Window:
        @property
        def controls(self):
            return pages[state["page"]] + [scroll_control]

    class UiaFast:
        VALUE = 1
        @staticmethod
        def read_controls(_window):
            return _window.controls

    links, texts = nb.yt.page_reader.read_all(
        Window(), 1, Quiet, UiaFast, SimpleNamespace(PatternId=SimpleNamespace(Scroll=1)),
        lambda url: url.split("v=")[1].split("&")[0], nb.yt.page_reader.playlist_total,
    )
    assert len(links) == 137
    assert nb.yt.page_reader.playlist_total(texts) == 137


def test_build_only_rewrites_topic_that_gains_a_video(tmp_path, monkeypatch):
    first = {"id": "aaaaaaaaaaa", "title": "파이썬 자동화", "channel": "A", "length": "10분"}
    second = {"id": "bbbbbbbbbbb", "title": "GPT 모델", "channel": "B", "length": "12분"}
    third = {"id": "ccccccccccc", "title": "파이썬 새 영상", "channel": "C", "length": "11분"}
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "AI 코딩"}, [first, second]))
    folders = {}

    def metadata(video):
        return ({"title": video["title"], "duration": 600, "upload_date": "20260101"}, folders[video["id"]])

    for video in (first, second, third):
        folder = tmp_path / (video["id"] + "-transcript")
        folder.mkdir()
        (folder / "auto.txt").write_text("자막 출처: 자동 한국어\n[0:00] 시작\n[2:00] 끝\n", encoding="utf-8")
        folders[video["id"]] = folder
    out = tmp_path / "AI 코딩"
    out.mkdir()
    (out / "주제.csv").write_text("id,제목,주제\naaaaaaaaaaa,파이썬 자동화,코딩·개발\nbbbbbbbbbbb,GPT 모델,생성형 AI·모델\n", encoding="utf-8")
    monkeypatch.setattr(nb, "metadata", metadata)
    old_file = out / "코딩·개발.md"
    other_file = out / "생성형 AI·모델.md"
    assert nb.cmd_build("AI 코딩") == 0
    old_stat = other_file.stat().st_mtime_ns
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "AI 코딩"}, [first, second, third]))
    topic_map = nb.read_topics(out / "주제.csv")
    topic_map[third["id"]] = "코딩·개발"
    (out / "주제.csv").write_text("id,제목,주제\n" + "\n".join(f"{v['id']},{v['title']},{topic_map[v['id']]}" for v in (first, second, third)), encoding="utf-8")
    monkeypatch.setattr(nb.time, "time", lambda: 100)
    assert nb.cmd_build("AI 코딩") == 0
    assert old_file.exists()
    assert other_file.stat().st_mtime_ns == old_stat
    assert "GPT 모델" in other_file.read_text(encoding="utf-8")
    assert json.loads((out / "묶음.json").read_text(encoding="utf-8")) == ["생성형 AI·모델.md", "코딩·개발.md"]
    assert nb.render_video(first, {"title": "파이썬 자동화", "duration": 600}, folders[first["id"]])[0].startswith("## 파이썬 자동화\n")


def test_build_lowers_chapter_headings_below_video_heading(tmp_path, monkeypatch):
    folder = tmp_path / "video"
    folder.mkdir()
    (folder / "auto.txt").write_text("## 0:00 시작\n## 1:20 다음\n", encoding="utf-8")
    monkeypatch.setattr(nb, "metadata", lambda _video: ({"title": "영상", "duration": 100}, folder))
    rendered, _ = nb.render_video({"id": "aaaaaaaaaaa"}, {}, folder)
    assert "## aaaaaaaaaaa" in rendered
    assert "### 0:00:00 시작 · 영상: aaaaaaaaaaa" in rendered
    assert "\n## 0:00 시작" not in rendered


def test_fetch_stops_on_429_and_next_run_can_resume(tmp_path, monkeypatch):
    item = {"name": "AI 코딩"}
    videos = [{"id": "aaaaaaaaaaa", "title": "처음 영상"}, {"id": "bbbbbbbbbbb", "title": "429 영상"}]
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: (item, videos))
    folders = {v["id"]: tmp_path / v["id"] for v in videos}
    for folder in folders.values(): folder.mkdir()
    monkeypatch.setattr(nb, "metadata", lambda video: ({}, folders[video["id"]]))
    calls = []
    info = {"title": "제목", "subtitles": {"ko": [{}]}, "automatic_captions": {}}

    def fake_info(video_id, _tempdir):
        calls.append(video_id)
        if video_id == "bbbbbbbbbbb" and calls.count(video_id) == 1:
            return None, SimpleNamespace(returncode=1, stderr="HTTP Error 429: Too Many Requests", stdout="")
        return info, SimpleNamespace(returncode=0, stderr="", stdout="")

    def fake_subtitle(video_id, tempdir, _lang, _auto):
        (tempdir / f"{video_id}.ko.json3").write_text(json.dumps({"events": [{"tStartMs": 0, "segs": [{"utf8": "captured"}]}]}), encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr(nb.yt, "ytdlp_info", fake_info)
    monkeypatch.setattr(nb.yt, "ytdlp_subtitle", fake_subtitle)
    monkeypatch.setattr(nb.time, "sleep", lambda *_: None)
    assert nb.cmd_fetch("AI 코딩") == 2
    assert (folders["aaaaaaaaaaa"] / "auto.txt").exists()
    assert not (folders["bbbbbbbbbbb"] / "auto.txt").exists()
    assert nb.cmd_fetch("AI 코딩") == 0
    assert calls == ["aaaaaaaaaaa", "bbbbbbbbbbb", "bbbbbbbbbbb"]
    assert all((folder / "auto.txt").exists() for folder in folders.values())


def test_fetch_does_not_freeze_transient_info_or_subtitle_failures(tmp_path, monkeypatch):
    item = {"name": "AI 코딩"}
    video = {"id": "aaaaaaaaaaa", "title": "잠깐 오류"}
    folder = tmp_path / video["id"]
    folder.mkdir()
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: (item, [video]))
    monkeypatch.setattr(nb, "metadata", lambda _video: ({}, folder))
    monkeypatch.setattr(nb.time, "sleep", lambda *_: None)
    calls = {"info": 0, "subtitle": 0}

    def info(_video_id, _temp):
        calls["info"] += 1
        return (None, SimpleNamespace(returncode=1, stderr="temporary network failure", stdout="")) if calls["info"] == 1 else (
            {"subtitles": {"ko": [{}]}}, SimpleNamespace(returncode=0, stderr="", stdout=""))

    def subtitle(_video_id, _temp, _lang, _auto):
        calls["subtitle"] += 1
        if calls["subtitle"] == 1:
            return SimpleNamespace(returncode=1, stderr="temporary download failure", stdout="")
        (_temp / "aaaaaaaaaaa.ko.json3").write_text(json.dumps({"events": [{"tStartMs": 0, "segs": [{"utf8": "ok"}]}]}), encoding="utf-8")
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr(nb.yt, "ytdlp_info", info)
    monkeypatch.setattr(nb.yt, "ytdlp_subtitle", subtitle)
    assert nb.cmd_fetch("AI 코딩") == 0
    assert calls == {"info": 1, "subtitle": 0}
    assert nb.cmd_fetch("AI 코딩") == 0
    assert calls == {"info": 2, "subtitle": 1}
    assert nb.cmd_fetch("AI 코딩") == 0
    assert calls == {"info": 3, "subtitle": 2}
    saved = json.loads((tmp_path / "AI 코딩" / "자막없음.json").read_text(encoding="utf-8"))
    assert saved == {}


def test_fetch_records_no_caption_and_continues(tmp_path, monkeypatch, capsys):
    item = {"name": "AI 코딩"}
    videos = [{"id": "aaaaaaaaaaa", "title": "자막 없음"}, {"id": "bbbbbbbbbbb", "title": "정보 있음"}]
    folders = {v["id"]: tmp_path / v["id"] for v in videos}
    for folder in folders.values():
        folder.mkdir()
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: (item, videos))
    monkeypatch.setattr(nb, "metadata", lambda video: ({"title": video["title"]}, folders[video["id"]]))
    monkeypatch.setattr(nb.yt, "pick_caption_track", lambda _info: None)
    monkeypatch.setattr(nb.time, "sleep", lambda *_: None)
    assert nb.cmd_fetch("AI 코딩") == 0
    saved = json.loads((tmp_path / "AI 코딩" / "자막없음.json").read_text(encoding="utf-8"))
    assert set(saved) == {"aaaaaaaaaaa", "bbbbbbbbbbb"}
    assert "자막 없음" in capsys.readouterr().out


def test_status_counts_only_matching_uploaded_hashes(tmp_path, monkeypatch, capsys):
    video = {"id": "aaaaaaaaaaa", "title": "title"}
    folder = tmp_path / "video"
    folder.mkdir()
    (folder / "auto.txt").write_text("[0:00] body", encoding="utf-8")
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "AI coding", "total_count": 1}, [video]))
    monkeypatch.setattr(nb, "metadata", lambda _video: ({}, folder))
    out = tmp_path / "AI coding"
    out.mkdir()
    uploaded = out / "uploaded.md"
    changed = out / "changed.md"
    uploaded.write_text("source", encoding="utf-8")
    changed.write_text("new", encoding="utf-8")
    (out / "stale-old-bundle.md").write_text("old", encoding="utf-8")
    (out / "묶음.json").write_text(json.dumps([uploaded.name, changed.name]), encoding="utf-8")
    (out / "올림.json").write_text(json.dumps({
        uploaded.name: hashlib.sha256(uploaded.read_bytes()).hexdigest(),
        changed.name: "old hash",
    }), encoding="utf-8")
    assert nb.cmd_status("AI coding") == 0
    result = capsys.readouterr().out
    assert "노트북에 올림 1개 · 새로 바뀐 묶음 1개" in result
    assert "목록에서 읽지 못함 0편" not in result


def test_status_names_unread_playlist_count_without_guessing_cause(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "AI coding", "total_count": 101}, []))
    assert nb.cmd_status("AI coding") == 0
    assert "목록에서 읽지 못함 101편 · 원인 확인 필요" in capsys.readouterr().out


def test_safe_name_rejects_replacement_and_incomplete_names():
    with pytest.raises(ValueError, match="이름이 깨졌거나 불완전"):
        nb.safe_name("AI___")
    with pytest.raises(ValueError, match="이름이 깨졌거나 불완전"):
        nb.safe_name("AI\ufffd코딩")


def _upload_fixture(tmp_path, monkeypatch, content="new body"):
    out = tmp_path / "AI coding"
    out.mkdir()
    path = out / "topic.md"
    path.write_text(content, encoding="utf-8")
    (out / "\uBB36\uC74C.json").write_text(json.dumps([path.name]), encoding="utf-8")
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "AI coding"}, []))
    return out, path


def _result(payload=None, code=0, stdout="ok"):
    return SimpleNamespace(returncode=code, stdout=json.dumps(payload) if payload is not None else stdout, stderr="failed" if code else "")


def test_upload_fresh_source_uses_hash_name_and_keeps_local_name(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    calls = []
    def fake_run(args, **_kw):
        calls.append(args)
        return _result({"sources": 0, "source_names": []}) if "--check" in args else _result()
    monkeypatch.setattr(nb.subprocess, "run", fake_run)
    assert nb.cmd_upload("AI coding") == 0
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.name == "topic.md"
    assert calls[1][-1].endswith(f"topic [{digest[:6]}].md")
    record = json.loads((out / "\uC62C\uB9BC.json").read_text(encoding="utf-8"))[path.name]
    assert record == {"hash": digest, "source_name": f"topic [{digest[:6]}].md", "delete_names": []}


def test_upload_replaces_owned_legacy_source_after_saving_pending_delete(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    (out / "\uC62C\uB9BC.json").write_text(json.dumps({path.name: "old-hash"}), encoding="utf-8")
    calls = []
    def fake_run(args, **_kw):
        calls.append(args)
        if len(calls) == 1:
            return _result({"sources": 1, "source_names": [path.name]})
        if "--delete-source" in args:
            record = json.loads((out / "\uC62C\uB9BC.json").read_text(encoding="utf-8"))[path.name]
            assert record["delete_names"] == [path.name]
        return _result()
    monkeypatch.setattr(nb.subprocess, "run", fake_run)
    assert nb.cmd_upload("AI coding") == 0
    assert len(calls) == 3
    assert "--delete-source" not in calls[1]
    assert "--delete-source" in calls[-1]
    saved = json.loads((out / "\uC62C\uB9BC.json").read_text(encoding="utf-8"))[path.name]
    assert saved["delete_names"] == []


def test_upload_resumes_new_source_without_reuploading(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    target = f"topic [{digest[:6]}].md"
    state = {path.name: {"hash": digest, "source_name": target, "delete_names": [path.name]}}
    (out / "\uC62C\uB9BC.json").write_text(json.dumps(state), encoding="utf-8")
    calls = []
    monkeypatch.setattr(nb.subprocess, "run", lambda args, **_kw: calls.append(args) or (_result({"sources": 2, "source_names": [path.name, target]}) if "--check" in args else _result()))
    assert nb.cmd_upload("AI coding") == 0
    assert len(calls) == 2 and "--delete-source" in calls[1]


def test_upload_resumes_after_old_source_was_already_deleted(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    target = f"topic [{digest[:6]}].md"
    state = {path.name: {"hash": digest, "source_name": target, "delete_names": [path.name]}}
    (out / "\uC62C\uB9BC.json").write_text(json.dumps(state), encoding="utf-8")
    calls = []
    monkeypatch.setattr(nb.subprocess, "run", lambda args, **_kw: calls.append(args) or (_result({"sources": 1, "source_names": [target]}) if "--check" in args else _result()))
    assert nb.cmd_upload("AI coding") == 0
    assert len(calls) == 1
    assert json.loads((out / "\uC62C\uB9BC.json").read_text(encoding="utf-8"))[path.name]["delete_names"] == []


def test_upload_keeps_unrecorded_source_with_the_plain_bundle_name(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    target = f"topic [{digest[:6]}].md"
    (out / "올림.json").write_text(json.dumps({path.name: {
        "hash": digest, "source_name": target, "delete_names": [],
    }}), encoding="utf-8")
    calls = []

    def fake_run(args, **_kw):
        calls.append(args)
        return _result({"sources": 2, "source_names": [target, path.name]}) if "--check" in args else _result()

    monkeypatch.setattr(nb.subprocess, "run", fake_run)
    assert nb.cmd_upload("AI coding") == 0
    # 기록에 없는 이름은 선생님이 직접 넣은 자료일 수 있으니 지우지 않는다.
    assert len(calls) == 1
    assert not any("--delete-source" in call for call in calls)


def test_upload_keeps_duplicate_owned_old_names_and_does_not_delete(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    target = f"topic [{digest[:6]}].md"
    (out / "\uC62C\uB9BC.json").write_text(json.dumps({path.name: {"hash": digest, "source_name": target, "delete_names": ["old.md"]}}), encoding="utf-8")
    calls = []
    def fake_run(args, **_kw):
        calls.append(args)
        return _result({"sources": 3, "source_names": [target, "old.md", "old.md"]}) if "--check" in args else _result()
    monkeypatch.setattr(nb.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="2개 있어 삭제하지 않았습니다"):
        nb.cmd_upload("AI coding")
    assert len(calls) == 1


def test_upload_does_not_delete_unrecorded_similar_source(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    target = f"topic [{digest[:6]}].md"
    calls = []
    monkeypatch.setattr(nb.subprocess, "run", lambda args, **_kw: calls.append(args) or (_result({"sources": 1, "source_names": [target]}) if "--check" in args else _result()))
    assert nb.cmd_upload("AI coding") == 0
    assert len(calls) == 1
    assert json.loads((out / "\uC62C\uB9BC.json").read_text(encoding="utf-8"))[path.name]["delete_names"] == []


def test_upload_removes_recorded_source_for_topic_removed_from_current_list_after_uploads(tmp_path, monkeypatch):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    stale_bundle = "옛 주제.md"
    stale_source = "옛 주제 [123abc].md"
    (out / "올림.json").write_text(json.dumps({
        path.name: "not uploaded yet",
        stale_bundle: {"hash": "old", "source_name": stale_source, "delete_names": []},
    }), encoding="utf-8")
    calls = []

    def fake_run(args, **_kw):
        calls.append(args)
        if "--check" in args:
            return _result({"sources": 1, "source_names": [stale_source]})
        return _result()

    monkeypatch.setattr(nb.subprocess, "run", fake_run)
    assert nb.cmd_upload("AI coding") == 0
    assert "--delete-source" in calls[-1]
    assert calls[-1][-1] == stale_source
    assert set(json.loads((out / "올림.json").read_text(encoding="utf-8"))) == {path.name}


def test_upload_reports_no_new_bundles_when_nothing_was_uploaded_or_deleted(tmp_path, monkeypatch, capsys):
    out, path = _upload_fixture(tmp_path, monkeypatch)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    source_name = nb._source_name(path, digest)
    (out / "올림.json").write_text(json.dumps({path.name: {
        "hash": digest, "source_name": source_name, "delete_names": [],
    }}), encoding="utf-8")
    monkeypatch.setattr(nb.subprocess, "run", lambda _args, **_kw: _result({"sources": 1, "source_names": [source_name]}))
    assert nb.cmd_upload("AI coding") == 0
    assert "올릴 새 묶음이 없습니다" in capsys.readouterr().out


def test_upload_legacy_state_reads_filename_as_old_source_name():
    assert nb._upload_record("old-hash", "topic.md") == {"hash": "old-hash", "source_name": "topic.md", "delete_names": []}


def test_upload_counts_temporary_growth_against_40_source_limit(tmp_path, monkeypatch):
    out, _path = _upload_fixture(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(nb.subprocess, "run", lambda args, **_kw: calls.append(args) or _result({"sources": 40, "source_names": []}))
    with pytest.raises(RuntimeError, match="일시적으로 소스 40개를 넘습니다"):
        nb.cmd_upload("AI coding")
    assert len(calls) == 1


def _long_video_bundle(tmp_path, monkeypatch):
    video={"id":"long-one","title":"긴 강의 모음","length":"10분"}
    folder=tmp_path/"long"; folder.mkdir()
    monkeypatch.setattr(nb,"metadata",lambda v:({"title":v["title"],"duration":600,"webpage_url":f"https://youtube.com/watch?v={v['id']}"},folder))
    bundle=tmp_path/"bundle"; bundle.mkdir()
    (bundle/"긴 영상.md").write_text(
        "# 긴 영상\n\n## 긴 강의 모음\n- 채널: 가\n- 주소: https://www.youtube.com/watch?v=long-one\n- 대본: 자동 자막(auto.txt)\n\n"
        "### 0:00 시작\n[0:00:00] 첫 부분에서 하는 말입니다\n"
        "## 5:00 둘째 단원\n[0:05:02] 둘째 단원에서 하는 말입니다\n[0:06:40] 한참 뒤에 이어지는 설명입니다\n\n---\n",encoding="utf-8")
    return video,bundle


def test_big_heading_inside_a_long_transcript_does_not_end_the_video(tmp_path,monkeypatch):
    video,bundle=_long_video_bundle(tmp_path,monkeypatch)
    row,=nb.transcript_quote_checks('1. 긴 강의 모음\n"한참 뒤에 이어지는 설명입니다" (긴 강의 모음, [6:40])',[video],bundle)
    assert (row["status"],row["video_match"],row["timestamp_match"])==("있음","맞음","맞음")


def test_heading_time_counts_and_far_time_does_not(tmp_path,monkeypatch):
    video,bundle=_long_video_bundle(tmp_path,monkeypatch)
    check=lambda when: nb.transcript_quote_checks(f'"한참 뒤에 이어지는 설명입니다" (긴 강의 모음, [{when}])',[video],bundle)[0]["timestamp_match"]
    assert check("5:00")=="맞음" and check("0:30")=="틀림"


def test_quoted_titles_and_single_words_are_not_transcript_quotes(tmp_path,monkeypatch):
    video,bundle=_long_video_bundle(tmp_path,monkeypatch)
    assert nb.transcript_quote_checks('"긴 강의 모음" 에서 "MCP" 를 말합니다.',[video],bundle)==[]


def test_ask_remembers_sent_questions_across_result_folders(tmp_path,monkeypatch):
    monkeypatch.setattr(nb,"OUT_ROOT",tmp_path/"out")
    monkeypatch.setattr(nb,"playlist",lambda _name:({"name":"목록"},[]))
    seen=[]
    def fake_run(command,**_kwargs):
        seen.append([Path(command[i+1]).read_text(encoding="utf-8") for i,part in enumerate(command) if part=="--owned-question-file"])
        question=Path(command[command.index("--question-file")+1]); out=Path(command[command.index("--out")+1]); out.mkdir(parents=True)
        (out/f"{question.stem}.json").write_text(json.dumps({"answer":"없음"}),encoding="utf-8")
        (out/f"{question.stem}.md").write_text("# 물음 1\n",encoding="utf-8")
        return SimpleNamespace(returncode=0,stdout="",stderr="")
    monkeypatch.setattr(nb.subprocess,"run",fake_run)
    for name in ("하나","둘"):
        source=tmp_path/f"{name}.txt"; source.write_text(f"{name} 물음",encoding="utf-8")
        assert nb.cmd_ask("목록",[source],tmp_path/f"답-{name}")==0
    assert seen==[[],["하나 물음"]]


def test_shortened_or_rebracketed_title_is_the_same_video():
    titles=["[활용 가이드] 자동매매 봇 구축하기","다른 영상의 아주 긴 제목"]
    answer='1. 다른 영상의 아주 긴 제목\n"앞 영상의 말"\n\n2. (활용 가이드) 자동매매 봇 구축\n\n영상 제목: (활용 가이드) 자동매매 봇 구축[1]\n\n대본 문장:\n"이 영상의 말"'
    assert nb._cited_video_title(answer,"이 영상의 말",titles,["구축"])==titles[0]
    assert nb._cited_video_title(answer,"앞 영상의 말",titles,["구축"])==titles[1]


def test_ask_uses_answer_kept_from_an_interrupted_run_and_never_deletes_others(tmp_path,monkeypatch):
    monkeypatch.setattr(nb,"OUT_ROOT",tmp_path/"out")
    monkeypatch.setattr(nb,"playlist",lambda _name:({"name":"목록"},[]))
    source=tmp_path/"하나.txt"; source.write_text("하나 물음",encoding="utf-8")
    other=tmp_path/"둘.txt"; other.write_text("둘 물음",encoding="utf-8")
    root=tmp_path/"답"
    for index,question in ((1,"하나 물음"),(2,"전혀 다른 물음")):
        kept=root/f"_run-{index}"; kept.mkdir(parents=True)
        (kept/f"_question-{index}.json").write_text(json.dumps({"question":question,"answer":f"받아 둔 답 {index}"}),encoding="utf-8")
        (kept/f"_question-{index}.md").write_text("# 물음 1\n",encoding="utf-8")
    monkeypatch.setattr(nb.subprocess,"run",lambda *_a,**_k: SimpleNamespace(returncode=1,stdout="",stderr="화면 오류"))
    assert nb.cmd_ask("목록",[source,other],root)==1
    assert json.loads((root/"하나.json").read_text(encoding="utf-8"))["answer"]=="받아 둔 답 1"
    left=[json.loads(path.read_text(encoding="utf-8"))["answer"] for path in root.glob("앞-실행-2-*/_question-2.json")]
    assert left==["받아 둔 답 2"]


def test_topic_for_uses_playlist_specific_topics_and_keeps_ai_unchanged():
    assert nb.topic_for("파이썬 자동화") == "AI 에이전트·자동화"
    assert nb.topic_for("파이썬 자동화", "AI·코딩") == "AI 에이전트·자동화"
    assert nb.topic_for("알 수 없는 제목", "AI·코딩") == "생성형 AI·모델"
    assert nb.topic_for("(시황분석) 계속된 금리인상이 주가를 끌어내린다!!!", "투자") == "매일 시황"
    assert nb.topic_for("금리는 언제 내려가나? FOMC 리뷰", "투자") == "금리·환율·거시"
    assert nb.topic_for("플라자 합의와 일본 버블 붕괴에서 IMF 외환위기까지", "투자") == "위기와 역사"
    assert nb.topic_for("행동경제학으로 바라본 투자자들의 인지 오류", "투자") == "투자 원칙과 심리"
    assert nb.topic_for("1636. 강환국 5-10월 자산배분", "투자") == "자산배분·금·채권·코인"
    assert nb.topic_for("너무 비싼 HBM…삼성전자·하이닉스 독주", "투자") == "기업과 산업"
    assert nb.topic_for("Valuation Modeling: Excel as a tool", "투자") == "가치평가와 분석 도구"
    assert nb.topic_for("옛날 시골집 지붕의 태양열 온수기", "투자") == "기타"


def test_build_prefers_topic_csv_over_playlist_keywords(tmp_path, monkeypatch):
    video = {"id": "csvwins0001", "title": "(시황분석) 금리인상 이야기", "channel": "A", "length": "10분"}
    folder = tmp_path / "video"
    folder.mkdir()
    (folder / "auto.txt").write_text("[0:00] 시작\n[2:00] 끝\n", encoding="utf-8")
    out = tmp_path / "투자"
    out.mkdir()
    (out / "주제.csv").write_text("id,제목,주제\ncsvwins0001,(시황분석) 금리인상 이야기,금리·환율·거시\n", encoding="utf-8")
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "투자"}, [video]))
    monkeypatch.setattr(nb, "metadata", lambda _video: ({"title": video["title"], "duration": 600}, folder))
    assert nb.cmd_build("투자") == 0
    assert json.loads((out / "묶음.json").read_text(encoding="utf-8")) == ["금리·환율·거시.md"]
    assert not (out / "매일 시황.md").exists()


def test_upload_creates_notebook_only_for_first_file_when_confirmed_missing(tmp_path, monkeypatch):
    out = tmp_path / "투자"
    out.mkdir()
    first = out / "첫 주제.md"
    second = out / "둘째 주제.md"
    first.write_text("one", encoding="utf-8")
    second.write_text("two", encoding="utf-8")
    (out / "묶음.json").write_text(json.dumps([first.name, second.name]), encoding="utf-8")
    monkeypatch.setattr(nb, "OUT_ROOT", tmp_path)
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "투자"}, []))
    calls = []

    def fake_run(args, **_kw):
        calls.append(args)
        if "--check" in args:
            return SimpleNamespace(
                returncode=2,
                stdout="",
                stderr="멈춤: 지정한 노트북('유튜브 투자')을 찾지 못했습니다. 홈에서 본 제목: 유튜브 AI·코딩, 투자 1",
            )
        return _result()

    monkeypatch.setattr(nb.subprocess, "run", fake_run)
    assert nb.cmd_upload("투자") == 0
    assert len(calls) == 3
    assert "--create" in calls[1]
    assert "--create" not in calls[2]


@pytest.mark.parametrize(
    ("code", "stderr"),
    [
        (2, "멈춤: 지정한 노트북('유튜브 투자')을 찾지 못했습니다. 홈에서 본 제목: (없음)"),
        (2, "멈춤: 같은 제목('유튜브 투자')의 노트북이 2개 있어 멈췄습니다: https://a, https://b"),
        (2, "멈춤: 계정이 일치하는 CDP 연결을 찾지 못했습니다."),
        (2, "멈춤: 지정한 노트북('다른 이름')을 찾지 못했습니다. 홈에서 본 제목: 유튜브 AI·코딩"),
        (1, "unexpected failure"),
    ],
)
def test_upload_does_not_create_when_check_fails_or_home_is_empty(tmp_path, monkeypatch, code, stderr):
    out, _path = _upload_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(nb, "playlist", lambda _name: ({"name": "투자"}, []))
    (tmp_path / "투자").mkdir(exist_ok=True)
    for src in (out / "topic.md", out / "묶음.json"):
        (tmp_path / "투자" / src.name).write_bytes(src.read_bytes())
    calls = []
    monkeypatch.setattr(
        nb.subprocess,
        "run",
        lambda args, **_kw: calls.append(args) or SimpleNamespace(returncode=code, stdout="", stderr=stderr),
    )
    assert nb.cmd_upload("투자") == code
    assert len(calls) == 1
    assert not any("--create" in arg for call in calls for arg in call)


def _synth_video(tmp_path, monkeypatch, entries):
    videos = []
    folders = {}
    for vid, title, text in entries:
        folder = tmp_path / vid
        folder.mkdir()
        (folder / "auto.txt").write_text(text, encoding="utf-8")
        videos.append({"id": vid, "title": title, "length": "40분"})
        folders[vid] = folder
    monkeypatch.setattr(
        nb,
        "metadata",
        lambda v: ({"title": v["title"], "duration": 2400, "webpage_url": f"https://youtube.com/watch?v={v['id']}"}, folders[v["id"]]),
    )
    return videos


def test_quote_check_handles_parenthesized_and_unclosed_inner_paren_titles(tmp_path, monkeypatch):
    videos = _synth_video(
        tmp_path,
        monkeypatch,
        [
            ("v1", "[진행자] 오늘의 시장 이야기", "[0:10:00] 첫 번째 지어낸 대본 문장입니다.\n"),
            ("v2", "앞으로의 방향 정리 (박사 특강)", "[0:05:20] 두 번째 지어낸 대본 문장입니다.\n"),
            ("v3", "다르다고 말하던 날 / 해설 (주간 방송 전체판)", "[0:01:39] 세 번째 지어낸 대본 문장입니다.\n"),
        ],
    )
    answer = (
        '"첫 번째 지어낸 대본 문장입니다." ((진행자) 오늘의 시장 이야기, [0:10:00])\n'
        '((진행자) 오늘의 시장 이야기, [0:10:00]) "첫 번째 지어낸 대본 문장입니다."\n'
        '"두 번째 지어낸 대본 문장입니다." (앞으로의 방향 정리 (박사 특강), [0:05:20])\n'
        '"세 번째 지어낸 대본 문장입니다." (다르다고 말하던 날 / 해설 (주간 방송, [0:01:39])\n'
        '"첫 번째 지어낸 대본 문장입니다." ((진행자) 오늘의 시장 이야기, [0:10:00])'
    )
    rows = nb.transcript_quote_checks(answer, videos)
    assert len(rows) == 5
    assert all(r["status"] == "있음" and r["video_match"] == "맞음" and r["timestamp_match"] == "맞음" for r in rows)


def test_quote_check_matches_changed_or_shortened_title_endings(tmp_path, monkeypatch):
    videos = _synth_video(
        tmp_path,
        monkeypatch,
        [
            ("v1", "주간 경제 점검 | 길고 자세한 부제가 붙은 제목", "[0:02:00] 앞부분만 적은 제목의 문장입니다.\n"),
            ("v2", "[기획 특집] 알기 쉬운 정리 - 방송 본편", "[0:03:00] 괄호와 끝이 바뀐 제목의 문장입니다.\n"),
        ],
    )
    answer = (
        '1. 주간 경제 점검\n"앞부분만 적은 제목의 문장입니다." [0:02:00]\n'
        '2. (기획 특집) 알기 쉬운 정리 (특집판)\n"괄호와 끝이 바뀐 제목의 문장입니다." [0:03:00]\n'
    )
    rows = nb.transcript_quote_checks(answer, videos)
    assert [(r["video_match"], r["timestamp_match"]) for r in rows] == [("맞음", "맞음"), ("맞음", "맞음")]


def test_unique_eight_character_numbered_title_prefix_matches_but_ambiguous_is_unknown(tmp_path, monkeypatch):
    titles = ["주간 경제 점검 | 긴 부제", "주간 경제 점검과 다른 제목"]
    assert nb._match_unique_title_prefix("주간 경제 점검", titles) is None
    assert nb._match_unique_title_prefix("주간 경제 점검", titles[:1]) == titles[0]


def test_quote_check_distinguishes_part_one_and_part_two_with_same_prefix(tmp_path, monkeypatch):
    t1 = "[연재] 길고 똑같은 앞부분을 가진 강의 시리즈 - 1부"
    t2 = "[연재] 길고 똑같은 앞부분을 가진 강의 시리즈 - 2부"
    videos = _synth_video(
        tmp_path,
        monkeypatch,
        [
            ("p1", t1, "[0:01:00] 일 부에서만 나오는 짧은 대본입니다.\n"),
            ("p2", t2, "[0:02:00] 이 부에서만 나오는 짧은 대본입니다.\n"),
        ],
    )
    answer = (
        f'"일 부에서만 나오는 짧은 대본입니다." ({t1.replace("[연재]", "(연재)")}, [0:01:00])\n'
        f'"이 부에서만 나오는 짧은 대본입니다." ({t2.replace("[연재]", "(연재)")}, [0:02:00])\n'
        f'"일 부에서만 나오는 짧은 대본입니다." ({t2.replace("[연재]", "(연재)")}, [0:01:00])\n'
    )
    rows = nb.transcript_quote_checks(answer, videos)
    assert [r["video_match"] for r in rows] == ["맞음", "맞음", "틀림"]


def test_quote_check_accepts_timestamp_range_and_does_not_steal_next_quote_time(tmp_path, monkeypatch):
    videos = _synth_video(
        tmp_path,
        monkeypatch,
        [
            ("v1", "구간과 시각 시험 영상", "[0:01:00] 시각이 없는 첫 번째 문장입니다.\n[0:31:10] 구간 안에 들어가는 두 번째 문장입니다.\n"),
            ("v2", "전혀 다른 두 번째 영상", "[0:05:00] 다른 영상에 있는 세 번째 문장입니다.\n"),
        ],
    )
    answer = (
        '1. 구간과 시각 시험 영상\n"시각이 없는 첫 번째 문장입니다."\n'
        '2. 전혀 다른 두 번째 영상\n[분:초]: [0:05:00]\n"다른 영상에 있는 세 번째 문장입니다."\n'
        '3. 구간과 시각 시험 영상 [[0:30:03] ~ [0:33:09]]\n"구간 안에 들어가는 두 번째 문장입니다."\n'
    )
    rows = nb.transcript_quote_checks(answer, videos)
    assert [r["answer_timestamps"] for r in rows] == [[], ["0:05:00"], ["0:30:03 ~ 0:33:09"]]
    assert [r["timestamp_match"] for r in rows] == ["모름", "맞음", "맞음"]


def test_quote_check_still_flags_really_wrong_title_and_handles_nfd_title(tmp_path, monkeypatch):
    import unicodedata

    nfd_title = unicodedata.normalize("NFD", "2027년 시장 점검 영상 제목")
    videos = _synth_video(
        tmp_path,
        monkeypatch,
        [
            ("v1", nfd_title, "[0:04:00] 한글 조합형이 달라도 찾아야 하는 문장입니다.\n"),
            ("v2", "완전히 다른 제목의 참고 영상", "[0:08:00] 엉뚱한 제목을 댄 짧은 문장입니다.\n"),
        ],
    )
    answer = (
        '"한글 조합형이 달라도 찾아야 하는 문장입니다." (2027년 시장 점검 영상 제목, [0:04:00])\n'
        '"엉뚱한 제목을 댄 짧은 문장입니다." (2027년 시장 점검 영상 제목, [0:08:00])\n'
    )
    rows = nb.transcript_quote_checks(answer, videos)
    assert [(r["video_match"], r["timestamp_match"]) for r in rows] == [("맞음", "맞음"), ("틀림", "맞음")]


def test_first_video_survives_the_play_all_button_that_shares_its_address():
    row=lambda vid,name: SimpleNamespace(Name=name,ControlTypeName="HyperlinkControl",
        Element=SimpleNamespace(GetCachedPropertyValue=lambda _prop: f"https://youtube.com/watch?v={vid}&list=PL1"))
    controls=[row("aaaaaaaaaaa","모두 재생"),row("aaaaaaaaaaa","맨 위 영상 12분"),row("bbbbbbbbbbb","다음 영상 3분"),
              SimpleNamespace(Name="동영상 2개",ControlTypeName="TextControl")]
    links,texts=nb.yt.page_reader.read_all(
        None,1,SimpleNamespace(read=lambda _h,reader,_d,seconds=4: reader()),SimpleNamespace(VALUE=1,read_controls=lambda _w: controls),
        SimpleNamespace(PatternId=SimpleNamespace(Scroll=1)),nb.yt.get_id,nb.yt.page_reader.playlist_total)
    assert [v["title"] for v in nb.yt.rows_from(links,texts)]==["맨 위 영상","다음 영상"]


def test_topic_for_notes_playlist_and_keeps_other_playlists_unchanged():
    assert nb.topic_for("LLM Wiki 석 달 써 보니 — 옵시디언 + 클로드", "노트,지식관리") == "AI 지식창고(LLM Wiki)"
    assert nb.topic_for("노션 버리고 옵시디언 갈아탄 이유? 무료 플러그인", "노트,지식관리") == "옵시디언 쓰는 법·플러그인"
    assert nb.topic_for("기업이 꼭 알아야 할 '온톨로지'의 모든 것", "노트,지식관리") == "RAG·검색·온톨로지"
    assert nb.topic_for("시맨틱 검색으로 옵시디언 노트 잘 찾기 | QMD", "노트,지식관리") == "RAG·검색·온톨로지"
    assert nb.topic_for("쏟아지는 일을 처리하는 검증된 프레임워크 | GTD", "노트,지식관리") == "기록·생각·공부법"
    assert nb.topic_for("핵심만 쏙쏙 빼먹는 AI 독서법", "노트,지식관리") == "기록·생각·공부법"
    assert nb.topic_for("천재처럼 생각하도록 뇌를 강제하라 | 리처드 파인만", "노트,지식관리") == "기록·생각·공부법"
    assert nb.topic_for("클로드는 이렇게 쓰는 겁니다: 나만의 'AI 업무 시스템' 4단계 구축법", "노트,지식관리") == "AI 업무 시스템·에이전트"
    assert nb.topic_for("[Full 버전] 데이터 분석 8시간 무료강의", "노트,지식관리") == "기타"
    assert nb.topic_for("AI를 활용한 생활기록부 작성하기", "노트,지식관리") == "기타"
    assert nb.topic_for("알 수 없는 제목", "노트,지식관리") == "기타"
    # 투자·AI·코딩 결과는 그대로 유지
    assert nb.topic_for("파이썬 자동화", "AI·코딩") == "AI 에이전트·자동화"
    assert nb.topic_for("알 수 없는 제목", "AI·코딩") == "생성형 AI·모델"
    assert nb.topic_for("(시황분석) 계속된 금리인상이 주가를 끌어내린다!!!", "투자") == "매일 시황"
    assert nb.topic_for("옛날 시골집 지붕의 태양열 온수기", "투자") == "기타"

