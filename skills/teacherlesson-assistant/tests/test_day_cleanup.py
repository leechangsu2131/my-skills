"""day_cleanup.py (T118): 가짜 구간 표·가짜 녹음 파일만 쓴다(임시 폴더). 실제 녹음·마이크·네트워크는 쓰지 않는다."""
import json
import pathlib
import sys
from datetime import date

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import day_cleanup as dc  # noqa: E402

TODAY = date(2026, 11, 30)
OLD = "2026-11-20"      # 10일 전 → 후보
EDGE = "2026-11-23"     # 정확히 7일 전 → 아직 후보 아님
NEW = "2026-11-24"


def seg(kind, start, end, *pieces, length=600):
    return {"종류": kind, "시작": start, "끝": end, "근거": "추정", "길이초": length, "빈초": 0,
            "조각": [{"파일": f, "시작초": a, "끝초": b} for f, a, b in pieces]}


def make(tmp_path, day, segments, files=()):
    """구간 표 하나와 녹음 파일들(내용 가짜)을 만든다."""
    folder = tmp_path / "day_split"
    folder.mkdir(exist_ok=True)
    (folder / f"{day}.json").write_text(json.dumps({"날짜": day, "구간": segments}, ensure_ascii=False), encoding="utf-8")
    audio = tmp_path / "day_audio" / day
    audio.mkdir(parents=True, exist_ok=True)
    for name in files:
        (audio / name).write_bytes(b"fake")
    return audio


def full(tmp_path):
    """실제 길이 = 표가 가리키는 마지막 초(뒷소리 없는 정상 파일). delete_candidates 의 length 자리에 쓴다."""
    ends = {}
    for table in tmp_path.glob("day_split/2*.json"):
        for s_ in json.loads(table.read_text(encoding="utf-8"))["구간"]:
            for p_ in s_["조각"]:
                ends[pathlib.PurePath(p_["파일"]).name] = max(ends.get(pathlib.PurePath(p_["파일"]).name, 0), p_["끝초"])
    return lambda path: ends.get(path.name)


def keys(items):
    return [c["key"] for c in items]


def test_only_break_and_lunch_older_than_seven_days_are_candidates(tmp_path):
    for day in (OLD, EDGE, NEW):
        make(tmp_path, day, [seg("교시1", "09:00:00", "09:40:00", ("a.webm", 0, 2400)),
                             seg("쉬는 시간", "09:40:00", "09:50:00", ("a.webm", 2400, 3000)),
                             seg("점심", "12:00:00", "13:00:00", ("b.webm", 0, 3600), length=3600),
                             seg("방과 후", "15:00:00", "16:00:00", ("c.webm", 0, 3600), length=3600)])
    got = dc.candidates(tmp_path, TODAY)
    assert keys(got) == [f"{OLD} 09:40:00-09:50:00", f"{OLD} 12:00:00-13:00:00"]


def test_file_shared_with_a_lesson_is_not_deleted_only_marked(tmp_path):
    audio = make(tmp_path, OLD, [seg("교시1", "09:00:00", "09:40:00", ("a.webm", 0, 2400)),
                                 seg("쉬는 시간", "09:40:00", "09:50:00", ("a.webm", 2400, 3000))], files=["a.webm"])
    (item,) = dc.candidates(tmp_path, TODAY)
    assert item["지울파일"] == [] and item["표시만"] == ["a.webm"]
    result = dc.delete_candidates(tmp_path, [item["key"]], TODAY, length=full(tmp_path))
    assert (audio / "a.webm").exists() and result["지운파일"] == []
    assert dc.load_marks(tmp_path)[1] == {item["key"]}
    assert dc.candidates(tmp_path, TODAY) == []  # 표시한 구간은 다시 안 나옴


def test_file_only_in_break_segments_is_deleted(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600)),
                                 seg("점심", "12:00:00", "13:00:00", ("c.webm", 0, 3600), length=3600)],
                 files=["b.webm", "c.webm", "z.webm"])
    result = dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=full(tmp_path))
    assert sorted(result["지운파일"]) == [f"{OLD}/b.webm", f"{OLD}/c.webm"]
    assert not (audio / "b.webm").exists() and (audio / "z.webm").exists()  # 표에 없는 파일은 그대로


def test_file_with_uncovered_gap_is_kept(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600)),
                                 seg("쉬는 시간", "10:30:00", "10:40:00", ("b.webm", 1500, 2100))], files=["b.webm"])
    dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=full(tmp_path))
    assert (audio / "b.webm").exists()  # 600~1500초 사이 소리가 어느 구간에도 없음


def test_deleting_only_one_of_two_segments_keeps_the_shared_file(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600)),
                                 seg("쉬는 시간", "10:30:00", "10:40:00", ("b.webm", 600, 1200))], files=["b.webm"])
    first = keys(dc.candidates(tmp_path, TODAY))[0]
    dc.delete_candidates(tmp_path, [first], TODAY, length=full(tmp_path))
    assert (audio / "b.webm").exists()  # 다른 후보 구간이 아직 이 파일을 씀
    rest = keys(dc.candidates(tmp_path, TODAY))
    assert rest == [f"{OLD} 10:30:00-10:40:00"]
    dc.delete_candidates(tmp_path, rest, TODAY, length=full(tmp_path))
    assert not (audio / "b.webm").exists()  # 이제 모든 구간이 지움 → 파일도 지움


def test_kept_segment_blocks_file_and_leaves_the_list(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600)),
                                 seg("쉬는 시간", "10:30:00", "10:40:00", ("b.webm", 600, 1200))], files=["b.webm"])
    dc.add_keep(tmp_path, f"{OLD} 10:30:00-10:40:00")
    got = dc.candidates(tmp_path, TODAY)
    assert keys(got) == [f"{OLD} 09:40:00-09:50:00"]
    dc.delete_candidates(tmp_path, keys(got), TODAY, length=full(tmp_path))
    assert (audio / "b.webm").exists()
    dc.remove_keep(tmp_path, f"{OLD} 10:30:00-10:40:00")
    assert len(dc.candidates(tmp_path, TODAY)) == 1


def test_delete_ignores_keys_that_are_not_current_candidates(tmp_path):
    audio = make(tmp_path, NEW, [seg("쉬는 시간", "09:40:00", "09:50:00", ("n.webm", 0, 600))], files=["n.webm"])
    result = dc.delete_candidates(tmp_path, [f"{NEW} 09:40:00-09:50:00", "../x", 7], TODAY, length=full(tmp_path))
    assert (audio / "n.webm").exists() and result["지운파일"] == [] and result["표시한구간"] == []
    assert len(result["건너뜀"]) == 2


def test_path_like_piece_name_is_not_followed(tmp_path):
    make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("../secret.webm", 0, 600))])
    secret = tmp_path / "day_audio" / "secret.webm"
    secret.write_bytes(b"x")
    result = dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=full(tmp_path))
    assert secret.exists() and result["지운파일"] == []


def test_summary_is_first_transcript_line_inside_the_segment(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 100, 600))], files=["b.webm"])
    (audio / "b.transcript.json").write_text(json.dumps({"segments": [
        {"start": 0, "end": 50, "text": "구간 앞 말"},
        {"start": 120, "end": 130, "text": "학생A 가 " + "길게 " * 30}]}, ensure_ascii=False), encoding="utf-8")
    (item,) = dc.candidates(tmp_path, TODAY)
    assert item["요약"].startswith("학생A 가") and item["요약"].endswith("…") and "구간 앞" not in item["요약"]
    assert len(item["요약"]) <= dc.SUMMARY_CHARS + 1


def test_transcripts_are_never_deleted(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm", "b.transcript.json"])
    dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=full(tmp_path))
    assert not (audio / "b.webm").exists() and (audio / "b.transcript.json").exists()


def test_cli_lists_by_default_and_does_not_delete_without_confirmation(tmp_path, capsys):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])
    assert dc.main([], today=TODAY, data=tmp_path) == 0
    assert (audio / "b.webm").exists() and "지울 후보 1개" in capsys.readouterr().out
    assert dc.main(["--delete"], today=TODAY, data=tmp_path, length=full(tmp_path), ask=lambda _: "아니") == 0
    assert (audio / "b.webm").exists() and "지우지 않았어요" in capsys.readouterr().out
    assert dc.main(["--delete"], today=TODAY, data=tmp_path, length=full(tmp_path), ask=lambda _: "지우기") == 0
    assert not (audio / "b.webm").exists()


def test_cli_yes_skips_prompt(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])

    def boom(_):
        raise AssertionError("묻지 말아야 함")
    assert dc.main(["--delete", "--yes"], today=TODAY, data=tmp_path, length=full(tmp_path), ask=boom) == 0
    assert not (audio / "b.webm").exists()


def test_broken_split_file_is_skipped_and_broken_marks_are_reported(tmp_path, capsys):
    folder = tmp_path / "day_split"
    folder.mkdir()
    (folder / f"{OLD}.json").write_text("{깨짐", encoding="utf-8")
    assert dc.candidates(tmp_path, TODAY) == []
    (folder / "keep.json").write_text("{깨짐", encoding="utf-8")
    assert dc.main([], today=TODAY, data=tmp_path) == 1


def test_unreadable_transcript_only_drops_the_summary(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])
    (audio / "b.transcript.json").write_text("{깨짐", encoding="utf-8")
    (item,) = dc.candidates(tmp_path, TODAY)
    assert item["요약"] == ""


def test_file_longer_than_table_end_is_kept_but_segment_marked(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])
    result = dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=lambda p: 900)
    assert (audio / "b.webm").exists() and result["남긴파일"] == [f"{OLD}/b.webm"] and result["지운파일"] == []
    assert dc.candidates(tmp_path, TODAY) == []


def test_unmeasurable_length_keeps_the_file(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])
    dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=lambda p: None)
    assert (audio / "b.webm").exists()


def test_front_gap_of_one_and_a_half_seconds_keeps_the_file(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 1.5, 600))], files=["b.webm"])
    dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=lambda p: 600)
    assert (audio / "b.webm").exists()


def test_non_audio_name_and_symlink_are_not_deleted(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.transcript.json", 0, 600)),
                                 seg("점심", "12:00:00", "13:00:00", ("link.webm", 0, 600))], files=["b.transcript.json"])
    real = tmp_path / "real.webm"
    real.write_bytes(b"x")
    (audio / "link.webm").symlink_to(real)
    dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=lambda p: 600)
    assert (audio / "b.transcript.json").exists() and real.exists() and (audio / "link.webm").is_symlink()


def test_export_copy_goes_with_the_recording(tmp_path):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])
    (audio / "export").mkdir()
    (audio / "export" / "b.mp3").write_bytes(b"x")
    (audio / "export" / "other.mp3").write_bytes(b"x")
    dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=full(tmp_path))
    assert not (audio / "export" / "b.mp3").exists() and (audio / "export" / "other.mp3").exists()


def test_unlink_failure_is_reported_and_segment_comes_back(tmp_path, monkeypatch):
    audio = make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])
    real_unlink = pathlib.Path.unlink

    def locked(self, *a, **k):
        if self.name == "b.webm":
            raise PermissionError("열려 있음")
        return real_unlink(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "unlink", locked)
    result = dc.delete_candidates(tmp_path, keys(dc.candidates(tmp_path, TODAY)), TODAY, length=full(tmp_path))
    assert result["지운파일"] == [] and any("PermissionError" in x for x in result["건너뜀"])
    assert len(dc.candidates(tmp_path, TODAY)) == 1  # 표시하지 않았으니 다음에 다시 나옴


def test_wrong_shaped_keep_file_stops_instead_of_forgetting_marks(tmp_path):
    make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))], files=["b.webm"])
    (tmp_path / "day_split" / "keep.json").write_text(json.dumps([f"{OLD} 09:40:00-09:50:00"]), encoding="utf-8")
    with pytest.raises(dc.CleanupError):
        dc.candidates(tmp_path, TODAY)


def test_one_bad_day_table_does_not_hide_other_days(tmp_path):
    make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", None, 600))])
    make(tmp_path, "2026-11-19", [seg("쉬는 시간", "09:40:00", "09:50:00", ("c.webm", 0, 600))])
    assert keys(dc.candidates(tmp_path, TODAY)) == ["2026-11-19 09:40:00-09:50:00"]


def test_candidate_shows_basis(tmp_path):
    make(tmp_path, OLD, [seg("쉬는 시간", "09:40:00", "09:50:00", ("b.webm", 0, 600))])
    (item,) = dc.candidates(tmp_path, TODAY)
    assert item["근거"] == "추정"
