"""중앙 .env 가 옛 모양으로 돌아간 것 찾기 — 가짜 파일로만."""
import os
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import env_watch as W  # noqa: E402

OLD = "A=1\nMAIL_PW=old\nDRY_RUN=1\n"
NEW = "NAVER_1_ID=me\nNAVER_1_PW=new\nA=1\nMAIL_PW=new\nDRY_RUN=0\n"


@pytest.fixture
def box(tmp_path):
    env, st, told = tmp_path / ".env", tmp_path / "state.json", []
    clock = [1_700_000_000]

    def put(text):
        clock[0] += 100
        env.write_text(text, encoding="utf-8", newline="\r\n")
        os.utime(env, (clock[0],) * 2)
        return look(0)

    def look(after):
        return W.watch(env, st, now=clock[0] + after, alert=told.append)
    return env, st, told, put, look


def test_revert_is_told_once_after_wait(box):
    env, st, told, put, look = box
    assert put(OLD) == {} and put(NEW) == {}
    p = put(OLD)   # 옛 내용으로 통째로 덮임
    assert p == {"lost": ["NAVER_1_ID", "NAVER_1_PW"], "back": ["MAIL_PW"]}, "설정(DRY_RUN)이 오가는 것은 안 셈"
    assert look(300) and told == [], "10분 안에는 고치는 중일 수 있음"
    look(700), look(1500)
    assert told == [p], "한 번만"
    assert put(NEW) == {} and "problem" not in W.load(st), "되살리면 저절로 풀림"


def test_normal_edits_are_quiet(box):
    env, st, told, put, look = box
    put(NEW)
    assert put(NEW.replace("MAIL_PW=new", "MAIL_PW=newer") + "B=2\n") == {}
    assert put(NEW.replace("MAIL_PW=new", "MAIL_PW=newer") + "B=\n")["lost"] == ["B"], "값이 빈 것도"
    W.accept(env, st)
    assert look(900) == {} and told == []


def test_state_and_message_have_no_values(box):
    env, st, told, put, look = box
    put("X_PW=hunter22\n"), put("Y=1\n")
    assert "hunter22" not in st.read_text(encoding="utf-8")
    assert "hunter22" not in W.message(look(0)) and "X_PW" in W.message(look(0))


def test_copies_are_limited_and_keep_bytes(box, monkeypatch):
    env, st, told, put, look = box
    monkeypatch.setattr(W, "KEEP", 3)
    for i in range(6):
        put(f"A={i}\n")
    assert len(W.copies(env)) == 3 and W.copies(env)[-1].read_bytes() == env.read_bytes()


def test_broken_state_is_preserved_and_compared_with_previous_backup(box, monkeypatch):
    env, st, _told, put, _look = box
    put(NEW)
    st.write_text("{half", encoding="utf-8")
    env.write_text(OLD, encoding="utf-8")
    clock = [0.0]
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(W.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + max(delay, 0.3)))
    result = W.watch(env, st, now=1_700_001_000)
    assert result["lost"]
    broken = list(st.parent.glob("state.json.broken-*"))
    assert len(broken) == 1 and broken[0].read_text(encoding="utf-8") == "{half"
    assert json.loads(st.read_text(encoding="utf-8"))["problem"] == result


def test_broken_state_keeps_missing_names_until_env_is_restored(box, monkeypatch):
    env, st, _told, put, _look = box
    put(NEW)
    st.write_text("{half", encoding="utf-8")
    env.write_text(OLD, encoding="utf-8")
    clock = [0.0]
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(W.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + max(delay, 0.3)))
    first = W.watch(env, st, now=1_700_001_000)
    assert "NAVER_1_PW" in first["lost"]
    saved = json.loads(st.read_text(encoding="utf-8"))
    assert "__broken__" not in saved and "NAVER_1_PW" in saved["names"]

    env.write_text(OLD.replace("DRY_RUN=1", "DRY_RUN=0"), encoding="utf-8")
    second = W.watch(env, st, now=1_700_001_100)
    assert "NAVER_1_PW" in second["lost"]
    assert W.load(st)["names"] and "__broken__" not in W.load(st)

    env.write_text(NEW, encoding="utf-8")
    assert W.watch(env, st, now=1_700_001_200) == {}


def test_read_only_pending_does_not_move_broken_state_before_watch(box, monkeypatch):
    env, st, _told, put, _look = box
    put(NEW)
    st.write_text("{half", encoding="utf-8")
    env.write_text(OLD, encoding="utf-8")
    monkeypatch.setattr(W, "state_file", lambda: st)
    clock = [0.0]
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(W.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + max(delay, 0.3)))

    assert W.load(st) == {"__broken__": True}
    assert W.pending() == ""
    assert st.read_text(encoding="utf-8") == "{half"
    result = W.watch(env, st, now=1_700_001_000)
    assert "NAVER_1_PW" in result["lost"]
    assert len(list(st.parent.glob("state.json.broken-*"))) == 1


def test_accept_broken_state_archives_and_sets_current_baseline(box, monkeypatch):
    env, st, _told, put, _look = box
    put(NEW)
    st.write_text("{half", encoding="utf-8")
    env.write_text(OLD, encoding="utf-8")
    clock = [0.0]
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(W.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + max(delay, 0.3)))

    W.accept(env, st)
    saved = W.load(st)
    assert saved["names"] == ["A", "DRY_RUN", "MAIL_PW"]
    assert len(list(st.parent.glob("state.json.broken-*"))) == 1
    assert W.watch(env, st, now=1_700_001_000) == {}


def test_pending_and_main_survive_unreadable_state(box, monkeypatch, capsys):
    _env, st, _told, _put, _look = box
    monkeypatch.setattr(W, "state_file", lambda: st)
    monkeypatch.setattr(W, "load", lambda _path: (_ for _ in ()).throw(OSError("busy")))
    assert W.pending() == ""
    assert W.main() == 0
    assert "상태 파일을 읽지 못했어요" in capsys.readouterr().out
