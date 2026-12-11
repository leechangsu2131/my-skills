"""quick_save.py(지비톡 쪽지 빠른 저장)의 순수 함수와 저장 묶음 시험.

    python -m pytest tests/test_quick_save.py -v      (admin-gbetalk 폴더에서)

가짜 쪽지 글만 쓴다. 지비톡 창 읽기·단축키·확인 창·Gemini·구글 시트 호출은 시험하지 않고, 시트는 가짜 DB 로 바꾼다.
"""
import json
import pathlib
import sys
from datetime import date

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import quick_save as qs  # noqa: E402

TODAY = date(2026, 12, 10)  # 목요일


@pytest.mark.parametrize("text, expected", [
    ("겨울방학 방과후 신청서를 12월 18일(금)까지 제출 바랍니다.", date(2026, 12, 18)),
    ("제출기한: 2026. 12. 22.(화) 17:00", date(2026, 12, 22)),
    ("11/30 연수는 끝났고 12/15 회의가 있습니다", date(2026, 12, 15)),  # 지난 날짜는 건너뜀
    ("1월 5일 방학식 준비", date(2027, 1, 5)),  # 연도 넘김
    ("내일까지 회신 부탁드립니다", date(2026, 12, 11)),
    ("성취율 3.5% 증가, 회의는 14:30", None),  # 비율·시각은 날짜가 아님
    ("날짜가 없는 안내입니다", None),
])
def test_guess_date(text, expected):
    assert qs.guess_date(text, TODAY) == expected


def test_guess_line_skips_greetings_and_bullets():
    body = "선생님들 안녕하세요^^\n\n교무부입니다.\n1. 겨울방학 방과후 신청서 제출\n"
    assert qs.guess_line(body) == "교무부입니다."
    assert qs.guess_line("안녕하세요\n- 체육대회 물품 확인") == "체육대회 물품 확인"
    assert len(qs.guess_line("가" * 200)) == qs.MAX_TEXT


def test_local_guess_marks_business_trip():
    g = qs.local_guess("12/16 출장 복명서 제출", TODAY)
    assert g == {"date": date(2026, 12, 16), "category": "출장", "text": "12/16 출장 복명서 제출"}


def test_parse_ai_answer():
    ans = '```json\n{"date": "2026-12-18", "category": "개인", "text": "방과후 신청서 제출 (교무부)"}\n```'
    assert qs.parse_ai_answer(ans, TODAY) == {"date": date(2026, 12, 18), "category": "개인",
                                              "text": "방과후 신청서 제출 (교무부)"}
    assert qs.parse_ai_answer('{"date": null, "category": "이상함", "text": "안내 확인"}', TODAY) == \
        {"date": None, "category": "개인", "text": "안내 확인"}
    assert qs.parse_ai_answer("모르겠어요", TODAY) is None
    assert qs.parse_ai_answer('{"date": "2026-12-18", "text": ""}', TODAY) is None
    assert qs.parse_ai_answer("[1, 2]", TODAY) is None


@pytest.mark.parametrize("value, expected", [
    ("2026-12-18", date(2026, 12, 18)),
    ("12/18", date(2026, 12, 18)),
    ("12월 18일", date(2026, 12, 18)),
    ("내일", date(2026, 12, 11)),
    ("금요일", date(2026, 12, 11)),
    ("다음주 화요일", date(2026, 12, 15)),
    ("언젠가", None),
    ("", None),
])
def test_parse_date_field(value, expected):
    assert qs.parse_date_field(value, TODAY) == expected


def test_build_row_matches_school_todo_rules():
    row = qs.build_row(date(2026, 12, 18), "개인", "  방과후   신청서 제출 ")
    assert row == {"키": "1218-방과후신청서제출", "날짜": "2026-12-18", "구분": "개인", "내용": "방과후 신청서 제출",
                   "상태": "", "출처": "지비톡", "대상": "전체"}


def test_parse_hotkey():
    assert qs.parse_hotkey("ctrl+alt+s") == (0x3, ord("S"))
    assert qs.parse_hotkey("Ctrl + Shift + F9") == (0x6, 0x78)
    with pytest.raises(ValueError):
        qs.parse_hotkey("s")
    with pytest.raises(ValueError):
        qs.parse_hotkey("ctrl+alt+enter")


class FakeDb:
    def __init__(self, rows=(), fail=False):
        self._rows = list(rows)
        self.fail = fail

    def rows(self):
        if self.fail:
            raise ConnectionError("network")
        return list(self._rows)

    def append(self, rows):
        self._rows.extend(rows)


def saver_with(tmp_path, db):
    s = qs.Saver(tmp_path)
    s._open = lambda: db
    return s


def test_saver_appends_and_logs(tmp_path):
    db = FakeDb()
    row = qs.build_row(date(2026, 12, 18), "개인", "방과후 신청서 제출")
    ok, msg = saver_with(tmp_path, db).save(row, "본문", "지비톡")
    assert ok and msg == "저장했어요"
    assert db.rows() == [row]
    log = [json.loads(l) for l in (tmp_path / "saved.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[0]["row"] == row and log[0]["body"] == "본문"


def test_saver_skips_duplicate_key(tmp_path):
    row = qs.build_row(date(2026, 12, 18), "개인", "방과후 신청서 제출")
    db = FakeDb([dict(row, 상태="✔")])
    ok, msg = saver_with(tmp_path, db).save(row, "본문", "지비톡")
    assert ok and "이미" in msg
    assert len(db.rows()) == 1


def test_saver_queues_on_failure_then_flushes(tmp_path):
    first = qs.build_row(date(2026, 12, 18), "개인", "첫째")
    second = qs.build_row(date(2026, 12, 19), "학교", "둘째")
    db = FakeDb(fail=True)
    s = saver_with(tmp_path, db)
    ok, msg = s.save(first, "본문1", "지비톡")
    assert not ok and "모아" in msg
    assert (tmp_path / "pending.jsonl").is_file()
    db.fail = False
    s._open = lambda: db
    ok, msg = s.save(second, "본문2", "클립보드")
    assert ok and "1줄도 함께" in msg
    assert db.rows() == [first, second]
    assert not (tmp_path / "pending.jsonl").exists()


def test_saver_dry_run_does_not_touch_sheet(tmp_path):
    s = qs.Saver(tmp_path, dry_run=True)
    s._open = lambda: pytest.fail("시험 모드에서 시트를 열면 안 됨")
    ok, _ = s.save(qs.build_row(date(2026, 12, 18), "개인", "x"), "본문", "클립보드")
    assert ok and (tmp_path / "dry-run.jsonl").is_file()


def test_unpacked_extension_id_matches_chrome():
    # 2026-12-10 교사 PC Chrome(Secure Preferences)에 실제로 적힌 ID 와 같은지
    path = r"C:\Users\user\.gemini\antigravity\scratch\repos\my-skills\skills\teacherlesson-from-neis\extension"
    assert qs.unpacked_extension_id(path) == "ailcpdphbikaallefbagbjlknfegkdha"
    assert qs.unpacked_extension_id("c" + path[1:]) == "ailcpdphbikaallefbagbjlknfegkdha"  # 드라이브 소문자도 같게


def test_native_message_and_manifest():
    msg = qs.native_message({"quick_save": "started"})
    assert int.from_bytes(msg[:4], "little") == len(msg) - 4
    assert json.loads(msg[4:].decode("utf-8")) == {"quick_save": "started"}
    m = qs.host_manifest(r"D:\x\quick_save_host.bat", ["bbb", "aaa", "aaa"])
    assert m["name"] == qs.NATIVE_HOST_NAME and m["type"] == "stdio" and m["path"].endswith(".bat")
    assert m["allowed_origins"] == ["chrome-extension://aaa/", "chrome-extension://bbb/"]


def test_native_host_name_matches_extension():
    bg = (pathlib.Path(qs.EXTENSION_DIR) / "background.js").read_text(encoding="utf-8")
    assert f'"{qs.NATIVE_HOST_NAME}"' in bg
    manifest = json.loads((pathlib.Path(qs.EXTENSION_DIR) / "manifest.json").read_text(encoding="utf-8"))
    assert "nativeMessaging" in manifest["permissions"]


def test_parse_ai_answer_fixes_wrong_year():
    # 2026-12-10 실제: 쪽지 "12월 23일" 을 AI 가 2023-12-23 으로 → 지난 날짜로 막혔음
    ans = '{"date": "2023-12-23", "category": "개인", "text": "학습부진학생 결과 제출"}'
    assert qs.parse_ai_answer(ans, TODAY)["date"] == date(2026, 12, 23)
    assert qs.parse_ai_answer('{"date": "2025-01-05", "text": "x"}', TODAY)["date"] == date(2027, 1, 5)
    assert qs.parse_ai_answer('{"date": "2026-12-01", "text": "x"}', TODAY)["date"] == date(2026, 12, 1)  # 정말 지난 날은 그대로(확인 창이 막아 줌)
