"""chat_room 판단 부분 시험 (지비톡·윈도우 없이, 아무것도 올리지 않음)."""
import sys
from pathlib import Path
from types import SimpleNamespace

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


def test_post_runs_through_final_confirmation_and_logs_once(tmp_path, monkeypatch, capsys):
    """가짜 창에서 전송 성공 뒤 화면 저장·완료 안내까지 한 번 돈다."""
    import ctypes
    import time
    import win32gui

    state = {"typed": 0, "body": ""}
    class Shot:
        def save(self, path): Path(path).write_bytes(b"fake screenshot")
    class User32:
        def SendMessageW(self, *_args): return state["typed"]
    monkeypatch.setattr(cr, "room_window", lambda _room: (11, "Fake room"))
    monkeypatch.setattr(cr.sn, "one", lambda *_a, **_k: 22)
    monkeypatch.setattr(cr.sn, "tops", lambda *_a, **_k: [])
    monkeypatch.setattr(cr.sn, "post", lambda *_a: state.update(typed=0))
    monkeypatch.setattr(cr.sn, "set_text", lambda _h, value: state.update(body=value, typed=len(value)))
    monkeypatch.setattr(cr.sn, "wait", lambda predicate, _timeout: predicate())
    monkeypatch.setattr(cr.sn, "shot", lambda _h: Shot())
    monkeypatch.setattr(cr.sn, "folder", lambda: tmp_path)
    monkeypatch.setattr(cr.ctypes, "windll", SimpleNamespace(user32=User32()), raising=False)
    monkeypatch.setattr(time, "sleep", lambda *_a: None)
    monkeypatch.setattr(win32gui, "GetWindowText", lambda _h: "Fake room", raising=False)
    body = tmp_path / "body.txt"; body.write_text("hello", encoding="utf-8")
    args = SimpleNamespace(room="fake", body_file=str(body), body=None, attach=[], confirm="SEND_CHAT")
    assert cr.cmd_post(args) == 0
    assert (tmp_path / "after_chat.png").exists()
    log = (tmp_path / "sent_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(log) == 1 and '"body": "hello"' in log[0]
    assert "올림 — 화면 확인" in capsys.readouterr().out


def test_post_screenshot_failure_warns_after_log_without_retry(tmp_path, monkeypatch):
    import ctypes
    import time
    import win32gui

    state = {"typed": 0}
    class Shot:
        def save(self, _path):
            assert (tmp_path / "sent_log.jsonl").exists(), "기록이 화면 저장보다 먼저여야 함"
            raise OSError("screenshot disk error")
    class User32:
        def SendMessageW(self, *_args): return state["typed"]
    monkeypatch.setattr(cr, "room_window", lambda _room: (11, "Fake room"))
    monkeypatch.setattr(cr.sn, "one", lambda *_a, **_k: 22)
    monkeypatch.setattr(cr.sn, "tops", lambda *_a, **_k: [])
    monkeypatch.setattr(cr.sn, "post", lambda *_a: state.update(typed=0))
    monkeypatch.setattr(cr.sn, "set_text", lambda _h, value: state.update(typed=len(value)))
    monkeypatch.setattr(cr.sn, "wait", lambda predicate, _timeout: predicate())
    monkeypatch.setattr(cr.sn, "shot", lambda _h: Shot())
    monkeypatch.setattr(cr.sn, "folder", lambda: tmp_path)
    monkeypatch.setattr(cr.ctypes, "windll", SimpleNamespace(user32=User32()), raising=False)
    monkeypatch.setattr(time, "sleep", lambda *_a: None)
    monkeypatch.setattr(win32gui, "GetWindowText", lambda _h: "Fake room", raising=False)
    args = SimpleNamespace(room="fake", body_file=None, body="sent", attach=[], confirm="SEND_CHAT")
    with pytest.raises(SystemExit, match="이미 올라갔습니다. 다시 올리지 마세요.*화면 저장 실패.*없음"):
        cr.cmd_post(args)


def test_post_mid_file_failure_names_already_uploaded_file(tmp_path, monkeypatch):
    import ctypes
    import time
    import win32gui

    state = {"waits": 0}
    class User32:
        def SendMessageW(self, *_args): return 0
    first = tmp_path / "first.txt"; second = tmp_path / "second.txt"
    first.write_text("1", encoding="utf-8"); second.write_text("2", encoding="utf-8")
    monkeypatch.setattr(cr, "room_window", lambda _room: (11, "Fake room"))
    monkeypatch.setattr(cr.sn, "one", lambda *_a, **_k: 22)
    monkeypatch.setattr(cr.sn, "tops", lambda *_a, **_k: [])
    monkeypatch.setattr(cr.sn, "post", lambda *_a: None)
    monkeypatch.setattr(cr.sn, "set_text", lambda *_a: None)
    def wait(predicate, _timeout=None):
        state["waits"] += 1
        return [33] if state["waits"] == 1 else (predicate() if state["waits"] == 2 else [])
    monkeypatch.setattr(cr.sn, "wait", wait)
    monkeypatch.setattr(cr.sn, "folder", lambda: tmp_path)
    monkeypatch.setattr(cr.ctypes, "windll", SimpleNamespace(user32=User32()), raising=False)
    monkeypatch.setattr(time, "sleep", lambda *_a: None)
    monkeypatch.setattr(win32gui, "GetWindowText", lambda _h: "Fake room", raising=False)
    args = SimpleNamespace(room="fake", body_file=None, body=None, attach=[str(first), str(second)], confirm="SEND_CHAT")
    with pytest.raises(SystemExit, match="이미 올라갔습니다. 다시 올리지 마세요.*second.txt.*이미 올라간 파일: first.txt"):
        cr.cmd_post(args)


def test_post_log_failure_warns_after_send_without_retry(tmp_path, monkeypatch):
    import builtins
    import ctypes
    import time
    import win32gui

    state = {"typed": 0}
    class User32:
        def SendMessageW(self, *_args): return state["typed"]
    monkeypatch.setattr(cr, "room_window", lambda _room: (11, "Fake room"))
    monkeypatch.setattr(cr.sn, "one", lambda *_a, **_k: 22)
    monkeypatch.setattr(cr.sn, "tops", lambda *_a, **_k: [])
    monkeypatch.setattr(cr.sn, "post", lambda *_a: state.update(typed=0))
    monkeypatch.setattr(cr.sn, "set_text", lambda _h, value: state.update(typed=len(value)))
    monkeypatch.setattr(cr.sn, "wait", lambda predicate, _timeout: predicate())
    monkeypatch.setattr(cr.sn, "folder", lambda: tmp_path)
    monkeypatch.setattr(cr.ctypes, "windll", SimpleNamespace(user32=User32()), raising=False)
    monkeypatch.setattr(time, "sleep", lambda *_a: None)
    monkeypatch.setattr(win32gui, "GetWindowText", lambda _h: "Fake room", raising=False)
    real_open = builtins.open
    def fail_log(path, *args, **kwargs):
        if Path(path).name == "sent_log.jsonl":
            raise OSError("log disk error")
        return real_open(path, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", fail_log)
    args = SimpleNamespace(room="fake", body_file=None, body="sent", attach=[], confirm="SEND_CHAT")
    with pytest.raises(SystemExit, match="이미 올라갔습니다. 다시 올리지 마세요.*기록 저장 실패.*없음"):
        cr.cmd_post(args)
