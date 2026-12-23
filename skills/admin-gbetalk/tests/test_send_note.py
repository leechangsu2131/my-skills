"""send_note 판단 부분 시험 (지비톡·윈도우 없이, 아무것도 보내지 않음)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import send_note as sn  # noqa: E402

LINES = [(8, "홍길동 교감(중등)"), (30, "가나중학교"), (58, "홍 길동 교사(초등)"), (80, "다라초등학교")]


def test_pick_row_uses_school_for_same_name():
    assert sn.pick_row(LINES, "홍길동", "다라초등학교") == (1, True)
    assert sn.pick_row(LINES, "홍길동", "가나중학교") == (0, True)


def test_pick_row_stops_when_none_or_two():
    with pytest.raises(ValueError):
        sn.pick_row(LINES, "홍길동", "마바초등학교")
    with pytest.raises(ValueError):
        sn.pick_row(LINES + [(108, "홍길동 강사"), (130, "다라초등학교")], "홍길동", "다라초등학교")


def test_pick_row_tolerates_ocr_misreads_but_not_other_schools():
    assert sn.pick_row([(8, "홍길동 교사(초등)"), (30, "화전초들학교")], "홍길동", "화천초등학교") == (0, False)
    both = [(8, "홍길동 교감"), (30, "의성중학교"), (58, "홍길동 교사"), (80, "화전초들학교")]
    assert sn.pick_row(both, "홍길동", "화천초등학교") == (1, False)
    two = [(8, "홍길동"), (30, "화전초등학교"), (58, "홍길동"), (80, "화선초등학교")]
    with pytest.raises(ValueError):      # 비슷한 학교가 둘이면 사람이 정한다
        sn.pick_row(two, "홍길동", "화천초등학교")
    assert sn.pick_row(two + [(108, "홍길동"), (130, "화천초등학교")], "홍길동", "화천초등학교") == (2, True)


def test_header_must_hold_exactly_the_people():
    one = "홍길동 교사(초등)(다라초등학교)"
    assert sn.header_ok(one, ["홍길동"])
    assert not sn.header_ok(one, ["김철수"])
    assert not sn.header_ok(one + ", 김철수 교사(초등)(다라초등학교)", ["홍길동"])   # 다른 사람이 끼면 멈춤
    assert sn.header_ok(one + ", 김철수 교사(초등)(다라초등학교)", ["홍길동", "김철수"])


def test_body_key_ignores_attachment_marks_and_newlines():
    assert sn.body_key("\ufffc \r\n안녕\r\n하세요") == sn.body_key("안녕\n하세요")
    assert sn.body_key("안녕") != sn.body_key("안녕히")


def test_send_needs_confirm_word():
    with pytest.raises(SystemExit):
        sn.main(["send"])
