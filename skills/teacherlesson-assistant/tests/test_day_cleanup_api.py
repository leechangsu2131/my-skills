"""지울 녹음 후보 화면용 서버 함수(T118) — day_cleanup_list / day_cleanup_post. 가짜 구간 표·임시 폴더만 쓴다."""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import assistant_server as app  # noqa: E402

OLD = "2026-01-05"  # 오늘보다 확실히 7일 넘게 지난 날


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app.day_cleanup, "real_length", lambda data: (lambda path: 600))  # ffmpeg 없이: 표 끝과 같은 길이
    (tmp_path / "day_split").mkdir()
    (tmp_path / "day_split" / f"{OLD}.json").write_text(json.dumps({"구간": [
        {"종류": "쉬는 시간", "시작": "09:40:00", "끝": "09:50:00", "길이초": 600,
         "조각": [{"파일": "b.webm", "시작초": 0, "끝초": 600}]}]}, ensure_ascii=False), encoding="utf-8")
    audio = tmp_path / "day_audio" / OLD
    audio.mkdir(parents=True)
    (audio / "b.webm").write_bytes(b"fake")
    return tmp_path


KEY = f"{OLD} 09:40:00-09:50:00"


def test_list_shows_candidates_and_deletes_nothing(data):
    got = app.day_cleanup_list()
    assert got["status"] == "success" and [c["key"] for c in got["candidates"]] == [KEY]
    assert (data / "day_audio" / OLD / "b.webm").exists()


def test_delete_without_confirm_is_refused(data):
    with pytest.raises(ValueError):
        app.day_cleanup_post("delete", {"keys": [KEY]})
    with pytest.raises(ValueError):
        app.day_cleanup_post("delete", {"keys": [KEY], "confirm": "true"})
    assert (data / "day_audio" / OLD / "b.webm").exists()


def test_delete_with_confirm_removes_file_and_marks(data):
    got = app.day_cleanup_post("delete", {"keys": [KEY, "../etc"], "confirm": True})
    assert got["status"] == "success" and got["지운파일"] == [f"{OLD}/b.webm"] and got["건너뜀"] == ["../etc"]
    assert not (data / "day_audio" / OLD / "b.webm").exists()
    assert app.day_cleanup_list()["candidates"] == []


def test_keep_and_unkeep(data):
    app.day_cleanup_post("keep", {"key": KEY})
    assert app.day_cleanup_list()["candidates"] == []
    app.day_cleanup_post("unkeep", {"key": KEY})
    assert len(app.day_cleanup_list()["candidates"]) == 1


def test_bad_requests(data):
    for action, body in (("keep", {}), ("keep", {"key": 3}), ("delete", {"confirm": True}), ("zap", {})):
        with pytest.raises(ValueError):
            app.day_cleanup_post(action, body)


def test_unreadable_marks_become_runtime_error(data):
    (data / "day_split" / "keep.json").write_text("{깨짐", encoding="utf-8")
    with pytest.raises(RuntimeError):
        app.day_cleanup_list()
