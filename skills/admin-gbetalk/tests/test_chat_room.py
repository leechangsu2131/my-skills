"""chat_room 판단 부분 시험 (지비톡·윈도우 없이, 아무것도 올리지 않음)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chat_room as cr  # noqa: E402


def test_pick_room_matches_only_the_bracket_name():
    rooms = [(1, "(5명) [가나초 3학년] 홍길동 교사(초등)"), (2, "(3명) [가나초 4학년] 3학년부장"), (3, "받은 쪽지읽기")]
    assert cr.pick_room(rooms, "3학년")[0] == 1
    with pytest.raises(ValueError):
        cr.pick_room(rooms, "가나초")
    with pytest.raises(ValueError):
        cr.pick_room(rooms, "5학년")


def test_shift_finds_overlap_and_top():
    np = pytest.importorskip("numpy")
    long = np.random.default_rng(1).integers(0, 255, (900, 120, 3), dtype="uint8")
    assert cr.shift(long[100:600], long[300:800]) == 200
    assert cr.shift(long[100:600], long[100:600]) == 0                 # 더 안 올라감 = 맨 위
    assert cr.shift(long[:300], long[600:900]) is None


def test_save_links_only_unsaved_files():
    lines = [(230, "저장 | 다른 이름으로 저장 | 실행"), (320, "실행 | 폴더열기"), (400, "내일 저장해 주세요")]
    assert cr.save_links(lines) == [230]


def test_only_left_side_files_are_received():
    Image = pytest.importorskip("PIL.Image")
    im = Image.new("RGB", (382, 100), (176, 214, 242))
    im.paste((0, 0, 0), (84, 12, 104, 22))        # 왼쪽 '저장' 글자
    im.paste((0, 0, 0), (160, 62, 180, 72))       # 오른쪽(내가 올린 파일) '저장' 글자
    assert cr.is_received(im, 10) and not cr.is_received(im, 60)
