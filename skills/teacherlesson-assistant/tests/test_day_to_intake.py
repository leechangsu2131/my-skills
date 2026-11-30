"""day_to_intake.py (T119): 가짜 구간 표·가짜 받아쓰기·임시 폴더만 쓴다. 실제 녹음·마이크·faster-whisper·네트워크는 쓰지 않는다."""
import json
import pathlib
import sys
from datetime import date

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import day_to_intake as di  # noqa: E402
import transcribe  # noqa: E402

DAY = date(2026, 11, 30)
STAMP = "2026-11-30"


def seg(kind, start, end, *pieces, video=None):
    s = {"종류": kind, "시작": start, "끝": end, "근거": "추정", "길이초": 1800, "빈초": 0,
         "조각": [{"파일": f, "시작초": a, "끝초": b} for f, a, b in pieces]}
    if video:
        s["영상"] = video
    return s


@pytest.fixture
def env(tmp_path):
    data, intake = tmp_path / "data", tmp_path / "intake"
    (data / "day_split").mkdir(parents=True)
    (data / "day_audio" / STAMP).mkdir(parents=True)
    return data, intake


def split(data, *segments):
    (data / "day_split" / f"{STAMP}.json").write_text(json.dumps({"날짜": STAMP, "구간": list(segments)}, ensure_ascii=False), encoding="utf-8")


def audio(data, name):
    path = data / "day_audio" / STAMP / name
    path.write_bytes(b"fake")
    return path


class Fake:
    """받아쓰기 흉내: 파일마다 정해 둔 조각을 돌려주고 부른 횟수를 센다."""

    def __init__(self, table):
        self.table, self.calls = table, []

    def __call__(self, path):
        self.calls.append(path.name)
        return self.table[path.name]


AFTER = seg("방과 후", "16:00:00", "16:30:00", ("160000.webm", 0, 1800))


def test_appends_section_to_a_new_inbox_file(env):
    data, intake = env
    split(data, seg("교시1", "09:00:00", "09:40:00", ("090000.webm", 0, 2400)), AFTER)
    audio(data, "160000.webm")
    fake = Fake({"160000.webm": [{"start": 5, "end": 9, "text": "학생A 상담 내일 하기"}, {"start": 70.5, "end": 75, "text": " 칠판   정리 "}]})
    result = di.run(DAY, data, intake, fake)
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert text.startswith(f"---\ndate: {STAMP}\n") and "## 방과 후 녹음" in text
    assert "[16:00:05] 학생A 상담 내일 하기" in text and "[16:01:10] 칠판 정리" in text
    assert result["줄수"] == 2 and result["새로넣은구간"] == 1
    assert fake.calls == ["160000.webm"]


def test_appends_after_existing_gemini_file_without_touching_it(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    inbox = intake / "inbox"
    inbox.mkdir(parents=True)
    original = f"---\ndate: {STAMP}\nsource: gemini\n---\n# {STAMP} 하루 기록\n\n## 조각\n### [할일] 복사\n- 내용: x\n- 민감: 아니오\n"
    (inbox / f"{STAMP}.md").write_text(original, encoding="utf-8")
    di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "회의 정리"}]}))
    text = (inbox / f"{STAMP}.md").read_text(encoding="utf-8")
    assert text.startswith(original) and text.count("## 방과 후 녹음") == 1 and "[16:00:01] 회의 정리" in text


def test_second_run_does_not_insert_the_same_segment_twice(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    fake = Fake({"160000.webm": [{"start": 1, "end": 2, "text": "한 번만"}]})
    di.run(DAY, data, intake, fake)
    again = di.run(DAY, data, intake, fake)
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert again["새로넣은구간"] == 0 and text.count("한 번만") == 1 and text.count("day-to-intake:") == 1
    assert fake.calls == ["160000.webm"]  # 받아쓴 글(.transcript.json)을 다시 써서 두 번 받아쓰지 않음


def test_second_segment_goes_under_the_same_heading(env):
    data, intake = env
    split(data, AFTER, seg("방과 후", "17:00:00", "17:30:00", ("170000.webm", 0, 1800)))
    audio(data, "160000.webm"), audio(data, "170000.webm")
    di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "가"}], "170000.webm": [{"start": 1, "end": 2, "text": "나"}]}))
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert text.count("## 방과 후 녹음") == 1 and text.count("day-to-intake:") == 2


def test_already_applied_day_goes_to_a_new_numbered_file(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    (intake / "inbox" / "done").mkdir(parents=True)
    (intake / "inbox" / "done" / f"{STAMP}.md").write_text("처리됨", encoding="utf-8")
    result = di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "늦은 말"}]}))
    assert result["파일"].name == f"{STAMP}-2.md" and not (intake / "inbox" / f"{STAMP}.md").exists()
    # 처리된 날의 done 파일은 그대로, 다음에 또 돌려도 -2 에 두 번 넣지 않음
    again = di.run(DAY, data, intake, Fake({}))
    assert again["새로넣은구간"] == 0 and (intake / "inbox" / f"{STAMP}-2.md").read_text(encoding="utf-8").count("늦은 말") == 1
    assert (intake / "inbox" / "done" / f"{STAMP}.md").read_text(encoding="utf-8") == "처리됨"


def test_only_words_inside_the_segment_range_and_video_lines_are_left_out(env):
    data, intake = env
    split(data, seg("방과 후", "16:00:00", "16:30:00", ("160000.webm", 100, 600), video=[["16:05:00", "16:06:00"]]))
    audio(data, "160000.webm")
    fake = Fake({"160000.webm": [{"start": 10, "end": 20, "text": "구간 앞"},
                                  {"start": 150, "end": 160, "text": "구간 안"},
                                  {"start": 310, "end": 320, "text": "영상 대사"},   # 16:05:10 → 영상 구간
                                  {"start": 700, "end": 710, "text": "구간 뒤"},
                                  {"start": 200, "end": 210, "text": "   "}]})
    result = di.run(DAY, data, intake, fake)
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert "구간 안" in text and "구간 앞" not in text and "구간 뒤" not in text and "영상 대사" not in text
    assert "영상이 재생된 때의 말 1줄" in text and result["줄수"] == 1


def test_no_transcriber_uses_only_existing_text(env):
    data, intake = env
    split(data, seg("방과 후", "16:00:00", "16:30:00", ("160000.webm", 0, 600), ("161000.webm", 0, 600)))
    audio(data, "160000.webm"), audio(data, "161000.webm")
    (data / "day_audio" / STAMP / "160000.transcript.json").write_text(
        json.dumps({"segments": [{"start": 1, "end": 2, "text": "있던 글"}]}, ensure_ascii=False), encoding="utf-8")
    result = di.run(DAY, data, intake, None)
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert "있던 글" in text and any("161000.webm" in n for n in result["알림"])


def test_transcriber_output_is_saved_next_to_the_recording(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "저장됨"}]}))
    doc = json.loads((data / "day_audio" / STAMP / "160000.transcript.json").read_text(encoding="utf-8"))
    assert doc["recording"] == "160000.webm" and doc["segments"][0]["text"] == "저장됨"


def test_errors_without_split_table_or_after_school_segment(env):
    data, intake = env
    with pytest.raises(di.IntakeError):
        di.run(DAY, data, intake, None)
    split(data, seg("교시1", "09:00:00", "09:40:00", ("090000.webm", 0, 2400)))
    with pytest.raises(di.IntakeError):
        di.run(DAY, data, intake, None)
    (data / "day_split" / f"{STAMP}.json").write_text("{깨짐", encoding="utf-8")
    with pytest.raises(di.IntakeError):
        di.run(DAY, data, intake, None)


def test_path_like_piece_name_is_not_read(env):
    data, intake = env
    split(data, seg("방과 후", "16:00:00", "16:30:00", ("../secret.webm", 0, 600)))
    (data / "day_audio" / "secret.webm").write_bytes(b"x")
    fake = Fake({})
    result = di.run(DAY, data, intake, fake)
    assert fake.calls == [] and any("찾지 못했어요" in n for n in result["알림"])


def test_cli_prints_counts_not_the_text_and_reports_missing_whisper(env, capsys):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    fake = Fake({"160000.webm": [{"start": 1, "end": 2, "text": "학생A 비밀 이야기"}]})
    assert di.main(["--date", STAMP], transcriber=fake, data=data, intake_data=intake) == 0
    out = capsys.readouterr().out
    assert "1구간·1줄" in out and "비밀" not in out and "학생A" not in out
    assert di.main(["--date", STAMP], transcriber=fake, data=data, intake_data=intake) == 0
    assert "이미 넣은 구간" in capsys.readouterr().out


def test_cli_missing_whisper_gives_install_help(env, capsys, monkeypatch):
    data, intake = env
    split(data, AFTER)

    def unavailable(*a, **k):
        raise transcribe.Unavailable("faster-whisper 를 설치하세요")
    monkeypatch.setattr(transcribe, "load_transcriber", unavailable)
    assert di.main(["--date", STAMP], data=data, intake_data=intake) == 1
    assert "설치" in capsys.readouterr().err and not (intake / "inbox").exists()


def test_intake_parser_still_reads_the_appended_file(env):
    """personal-daily-intake 의 parse 가 덧붙인 절 때문에 깨지지 않는다(그 스킬 코드는 고치지 않음)."""
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "말"}]}))
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "personal-daily-intake"))
    import importlib
    intake_mod = importlib.import_module("intake")
    doc = intake_mod.parse((intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8"))
    assert doc.date == STAMP and doc.pieces == [] and "방과 후 녹음" in doc.body


def test_lines_from_several_pieces_are_in_time_order(env):
    data, intake = env
    split(data, seg("방과 후", "16:00:00", "17:00:00", ("163000.webm", 0, 1800), ("160000.webm", 0, 1800)))
    audio(data, "160000.webm"), audio(data, "163000.webm")
    di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 10, "end": 11, "text": "먼저"}], "163000.webm": [{"start": 10, "end": 11, "text": "나중"}]}))
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert text.index("먼저") < text.index("나중")


def _marker_line(text="또"):
    return f"[16:00:01] {text}"


def test_line_already_in_a_numbered_file_is_not_inserted_again(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    inbox = intake / "inbox"
    inbox.mkdir(parents=True)
    (inbox / f"{STAMP}.md").write_text(f"---\ndate: {STAMP}\n---\n# x\n", encoding="utf-8")
    (inbox / f"{STAMP}-2.md").write_text(f"## 방과 후 녹음\n\n{_marker_line()}\n", encoding="utf-8")
    result = di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "또"}]}))
    assert result["새로넣은구간"] == 0 and "또" not in (inbox / f"{STAMP}.md").read_text(encoding="utf-8")


def test_line_already_in_the_plain_file_is_not_inserted_into_a_numbered_one(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    inbox = intake / "inbox"
    inbox.mkdir(parents=True)
    (inbox / f"{STAMP}.md").write_text(f"## 방과 후 녹음\n\n{_marker_line()}\n", encoding="utf-8")
    (inbox / f"{STAMP}-2.md").write_text("# 다른 글\n", encoding="utf-8")
    result = di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "또"}]}))
    assert result["새로넣은구간"] == 0 and "또" not in (inbox / f"{STAMP}-2.md").read_text(encoding="utf-8")


def test_changed_segment_times_only_add_the_new_lines(env):
    """표를 다시 만들어 구간 끝 시각이 바뀌어도 앞서 넣은 말은 두 번 들어가지 않는다."""
    data, intake = env
    audio(data, "160000.webm"), audio(data, "163000.webm")
    fake = Fake({"160000.webm": [{"start": 1, "end": 2, "text": "처음 말"}], "163000.webm": [{"start": 1, "end": 2, "text": "새로 늘어난 말"}]})
    split(data, seg("방과 후", "16:00:00", "16:30:00", ("160000.webm", 0, 1800)))
    di.run(DAY, data, intake, fake)
    split(data, seg("방과 후", "16:00:00", "17:00:00", ("160000.webm", 0, 1800), ("163000.webm", 0, 1800)))
    again = di.run(DAY, data, intake, fake)
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert text.count("처음 말") == 1 and text.count("새로 늘어난 말") == 1 and again["줄수"] == 1


def test_lines_moved_to_done_are_still_recognised(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    fake = Fake({"160000.webm": [{"start": 1, "end": 2, "text": "한 번"}]})
    di.run(DAY, data, intake, fake)
    inbox = intake / "inbox"
    (inbox / "done").mkdir()
    (inbox / f"{STAMP}.md").replace(inbox / "done" / f"{STAMP}.md")  # apply 가 옮긴 것처럼
    again = di.run(DAY, data, intake, fake)
    assert again["새로넣은구간"] == 0 and list(inbox.glob(f"{STAMP}*.md")) == []


def test_empty_segment_is_not_inserted_and_fills_in_later(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    first = di.run(DAY, data, intake, None)  # 받아쓴 글도 받아쓰기 도구도 없음
    assert first["새로넣은구간"] == 0 and not (intake / "inbox" / f"{STAMP}.md").exists()
    later = di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "이제 받아씀"}]}))
    assert later["새로넣은구간"] == 1 and "이제 받아씀" in (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")


def test_non_utf8_existing_file_is_left_alone_with_a_clear_message(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    inbox = intake / "inbox"
    inbox.mkdir(parents=True)
    raw = "한글 메모".encode("cp949")
    (inbox / f"{STAMP}.md").write_bytes(raw)
    with pytest.raises(di.IntakeError):
        di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "말"}]}))
    assert (inbox / f"{STAMP}.md").read_bytes() == raw


def test_interrupted_write_keeps_the_existing_file(env, monkeypatch):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    inbox = intake / "inbox"
    inbox.mkdir(parents=True)
    original = f"---\ndate: {STAMP}\n---\n# 제미나이 정리본\n"
    (inbox / f"{STAMP}.md").write_text(original, encoding="utf-8")

    def boom(self, target):
        raise OSError("중간에 끊김")
    monkeypatch.setattr(pathlib.Path, "replace", boom)
    with pytest.raises(OSError):
        di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "말"}]}))
    assert (inbox / f"{STAMP}.md").read_text(encoding="utf-8") == original


def test_malformed_table_gives_a_clear_error(env):
    data, intake = env
    audio(data, "160000.webm")
    split(data, {"종류": "방과 후", "시작": "16:00:00", "조각": [{"파일": "160000.webm", "시작초": 0, "끝초": 600}]})  # '끝' 없음
    with pytest.raises(di.IntakeError):
        di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "말"}]}))
    split(data, seg("방과 후", "16:00:00", "16:30:00", ("160000.webm", "x", 600)))
    audio(data, "160000.webm")
    with pytest.raises(di.IntakeError):
        di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "말"}]}))


def test_video_range_ending_at_midnight_is_still_removed(env):
    data, intake = env
    split(data, seg("방과 후", "23:00:00", "23:59:59", ("230000.webm", 0, 3500), video=[["23:50:00", "00:00:00"]]))
    audio(data, "230000.webm")
    fake = Fake({"230000.webm": [{"start": 100, "end": 110, "text": "일반 말"}, {"start": 3000, "end": 3010, "text": "영상 대사"}]})
    di.run(DAY, data, intake, fake)  # 3000초 = 23:50:00
    text = (intake / "inbox" / f"{STAMP}.md").read_text(encoding="utf-8")
    assert "일반 말" in text and "영상 대사" not in text


def test_gemini_pieces_are_still_read_after_appending(env):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    inbox = intake / "inbox"
    inbox.mkdir(parents=True)
    (inbox / f"{STAMP}.md").write_text(f"---\ndate: {STAMP}\nsource: gemini\n---\n# 하루 기록\n\n## 조각\n### [할일] 복사\n- 내용: x\n- 민감: 아니오\n", encoding="utf-8")
    di.run(DAY, data, intake, Fake({"160000.webm": [{"start": 1, "end": 2, "text": "말"}]}))
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "personal-daily-intake"))
    import importlib
    doc = importlib.import_module("intake").parse((inbox / f"{STAMP}.md").read_text(encoding="utf-8"))
    assert [(p.kind, p.title) for p in doc.pieces] == [("할일", "복사")]


def test_cli_warns_about_daily_note_privacy(env, capsys):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    di.main(["--date", STAMP], transcriber=Fake({"160000.webm": [{"start": 1, "end": 2, "text": "말"}]}), data=data, intake_data=intake)
    assert "daily 노트" in capsys.readouterr().out


def test_cli_does_not_say_already_added_when_there_is_nothing_to_add(env, capsys):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    args = ["--date", STAMP, "--no-transcribe"]  # 받아쓴 글이 아직 없음
    assert di.main(args, data=data, intake_data=intake) == 0
    out = capsys.readouterr().out
    assert "덧붙일 말이 없어요" in out and "이미 넣은" not in out
    assert not (intake / "inbox" / f"{STAMP}.md").exists()


def test_cli_says_already_added_on_the_second_run(env, capsys):
    data, intake = env
    split(data, AFTER)
    audio(data, "160000.webm")
    fake = Fake({"160000.webm": [{"start": 1, "end": 2, "text": "회의 정리"}]})
    args = ["--date", STAMP]
    di.main(args, transcriber=fake, data=data, intake_data=intake)
    capsys.readouterr()
    di.main(args, transcriber=fake, data=data, intake_data=intake)
    assert "이미 넣은 구간" in capsys.readouterr().out
