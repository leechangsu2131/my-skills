"""'이 차시 완료' 되돌리기(undone)와 진도표 연결 정보 안내 — 가짜 저장소로만."""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import assistant_server as server
import supabase_schedule as sm


@pytest.fixture
def store(monkeypatch):
    slots = [{"id": "s1", "status": "done", "lesson": {}},
             {"id": "s2", "status": "done", "lesson": {}},
             {"id": "s3", "status": "planned", "lesson": {}}]
    patches = []
    monkeypatch.setattr(sm, "_slots_joined", lambda: slots)
    monkeypatch.setattr(sm, "_patch", lambda table, row_id, values: patches.append((table, row_id, values)))
    return patches


def test_undone_changes_only_that_slot(store):
    assert sm.progress("undone", {"slot_id": "s1"})["status"] == "success"
    assert store == [(sm.SLOTS, "s1", {"status": "planned"})]


@pytest.mark.parametrize("body", [{"slot_id": "s3"}, {"slot_id": "없는칸"}, {}, {"slot_id": "", "record_key": "k1"}])
def test_undone_refuses(store, body):
    assert sm.progress("undone", body)["status"] == "error"
    assert store == []


def test_undone_is_an_allowed_action(store, monkeypatch):
    monkeypatch.setattr(server, "load_config", lambda: {"schedule_backend": "supabase"})
    assert server.progress("undone", {"slot_id": "s2"})["status"] == "success"


def test_undone_is_not_sent_to_the_legacy_server(monkeypatch):
    monkeypatch.setattr(server, "load_config", lambda: {"schedule_backend": "google_sheets"})
    monkeypatch.setattr(server.urllib.request, "urlopen", lambda *a, **k: pytest.fail("옛 서버를 부름"))
    assert server.progress("undone", {"slot_id": "s1"})["status"] == "error"


def test_missing_key_message_is_replaced_only_on_screen(capsys):
    handler = server.Handler.__new__(server.Handler)
    handler.path, handler.command, sent = "/api/upcoming", "GET", []
    handler._send = lambda code, body, ctype: sent.append(json.loads(body))
    handler._json({"status": "error", "message": server.SCHEDULE_KEY_ERROR})
    assert sent[0]["message"] == server.SCHEDULE_KEY_NOTICE
    assert server.SCHEDULE_KEY_ERROR in capsys.readouterr().err
    assert server.SCHEDULE_KEY_ERROR in pathlib.Path(sm.__file__).read_text(encoding="utf-8")
