"""📣 신고·제안(feedback.py, 서버 연결) 시험.

    python -m pytest tests/test_feedback.py -v      (teacherlesson-assistant 폴더에서)

가짜 글·임시 폴더만 쓴다. 실제 데이터 폴더·네트워크는 건드리지 않는다.
"""
import http.client
import json
import pathlib
import sys
import threading
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import feedback  # noqa: E402

NOW = datetime(2026, 12, 22, 11, 30, 0)


def _save(tmp_path, **over):
    body = {"kind": "report", "text": "저장 단추가 안 눌려요", "client": {"date": "2026-12-22", "period": "3", "subject": "수학", "title": "분수의 덧셈(2)"}}
    body.update(over)
    return feedback.save(tmp_path, body, server_info={"commit": "abc1234"}, errors=[], now=NOW)


def test_report_writes_four_files(tmp_path):
    out = _save(tmp_path)
    folder = tmp_path / "feedback" / out["id"]
    assert out["id"] == "20261222-113000-report" and out["folder"] == "feedback/20261222-113000-report"
    assert {p.name for p in folder.iterdir()} == {"README.txt", "state.json", "errors.txt"}
    readme = (folder / "README.txt").read_text(encoding="utf-8")
    assert "🐞 문제 신고" in readme and "2026-12-22 3교시 수학 분수의 덧셈(2)" in readme and "저장 단추가 안 눌려요" in readme
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    assert state["kind"] == "report" and state["server"] == {"commit": "abc1234"} and state["client"]["subject"] == "수학"


def test_idea_has_no_errors_file_and_needs_text(tmp_path):
    out = _save(tmp_path, kind="idea", text="  시간표 인쇄 단추  ")
    folder = tmp_path / "feedback" / out["id"]
    assert not (folder / "errors.txt").exists()
    assert json.loads((folder / "state.json").read_text(encoding="utf-8"))["text"] == "시간표 인쇄 단추"
    with pytest.raises(ValueError, match="제안 내용"):
        _save(tmp_path, kind="idea", text="   ")
    assert len(list((tmp_path / "feedback").iterdir())) == 1   # 거절된 건 폴더도 안 만듦


def test_report_may_have_empty_text(tmp_path):
    out = _save(tmp_path, text="")
    assert "글 없음" in (tmp_path / "feedback" / out["id"] / "README.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("body,msg", [
    ({"kind": "x", "text": "a"}, "골라"), ({"kind": "report", "text": 5}, "모양"), ("문자열", "모양"),
    ({"kind": "report", "text": "가" * (feedback.MAX_TEXT + 1)}, "글자"),
])
def test_bad_input_rejected_and_nothing_written(tmp_path, body, msg):
    with pytest.raises(ValueError, match=msg):
        feedback.save(tmp_path, body, now=NOW)
    assert not (tmp_path / "feedback").exists() or not list((tmp_path / "feedback").iterdir())


def test_exact_max_text_allowed(tmp_path):
    assert _save(tmp_path, text="가" * feedback.MAX_TEXT)["kind"] == "report"


def test_same_second_gets_unique_folder(tmp_path):
    a, b, c = _save(tmp_path), _save(tmp_path), _save(tmp_path)
    assert [a["id"], b["id"], c["id"]] == ["20261222-113000-report", "20261222-113000-report-2", "20261222-113000-report-3"]


def test_clean_client_keeps_only_allowed_keys_and_shapes():
    raw = {"date": "2026-12-22", "period": 3, "subject": "수학", "memos": ["학생A 발표"], "notice": "비밀", "student": "학생A",
           "viewport": "1280x720", "user_agent": "UA" * 300, "title": "가\n나", "mode": "focus",
           "page_errors": ["오류"] * 30}
    out = feedback.clean_client(raw)
    assert set(out) == {"date", "period", "subject", "viewport", "user_agent", "title", "mode", "page_errors"}
    assert out["period"] == "3" and out["title"] == "가 나" and len(out["user_agent"]) == 200
    assert len(out["page_errors"]) == 20 and "학생" not in json.dumps(out, ensure_ascii=False)


def test_clean_client_page_errors_skip_blank_and_non_text():
    assert feedback.clean_client({"page_errors": ["가", "", None, 7, "  ", "나"]})["page_errors"] == ["가", "나"]


@pytest.mark.parametrize("raw", [None, "x", [], 3])
def test_clean_client_bad_shapes(raw):
    assert feedback.clean_client(raw) == {}


def test_clean_client_rejects_bad_date_and_viewport():
    assert feedback.clean_client({"date": "내일", "viewport": "크게"}) == {}


def test_clean_client_keeps_valid_key_debug_and_caps_at_12():
    raw_log = [{"t": "down", "side": "L", "repeat": False, "gap": i} for i in range(15)]
    raw_log[-2] = {"t": "blur", "gap": 42}
    raw_log[-1] = {"t": "up", "side": "?", "repeat": True, "gap": 10}
    out = feedback.clean_client({"key_menu_opened": False, "shift_log": raw_log})
    assert out["key_menu_opened"] is False
    assert len(out["shift_log"]) == 12
    assert out["shift_log"][0] == {"t": "down", "side": "L", "repeat": False, "gap": 3}
    assert out["shift_log"][-2:] == [{"t": "blur", "gap": 42}, {"t": "up", "side": "?", "repeat": True, "gap": 10}]


def test_clean_client_rejects_bad_shift_log_and_strips_extra_keys():
    out = feedback.clean_client({
        "key_menu_opened": "true",
        "shift_log": [
            {"t": "down", "side": "R", "repeat": True, "gap": 25, "key": "비밀", "code": "KeyA", "text": "학생A"},
            {"t": "key", "side": "L", "repeat": False, "gap": 10},
            {"t": "down", "side": "X", "repeat": False, "gap": 10},
            {"t": "down", "side": "L", "repeat": 1, "gap": 10},
            {"t": "down", "side": "L", "repeat": False, "gap": True},
            {"t": "down", "side": "L", "repeat": False, "gap": -1},
            {"t": "blur", "gap": 9_999_999},
            {"t": "blur", "gap": 15, "extra": "비밀"},
            "이상한값",
        ],
    })
    assert "key_menu_opened" not in out
    assert out["shift_log"] == [
        {"t": "down", "side": "R", "repeat": True, "gap": 25},
        {"t": "blur", "gap": 15},
    ]
    assert "비밀" not in json.dumps(out, ensure_ascii=False)
    assert "학생" not in json.dumps(out, ensure_ascii=False)


def test_clean_client_keeps_code_and_location_only_for_unknown_shift():
    out = feedback.clean_client({
        "shift_log": [
            {"t": "down", "side": "?", "repeat": True, "gap": 314, "code": "", "location": 0, "key": "비밀"},
            {"t": "up", "side": "?", "repeat": False, "gap": 10, "code": "Unidentified", "location": 3},
            {"t": "down", "side": "?", "repeat": False, "gap": 24, "code": "X" * 50, "location": 9},
            {"t": "down", "side": "?", "repeat": False, "gap": 5, "code": "학생A 비밀", "location": 10},
            {"t": "up", "side": "?", "repeat": False, "gap": 5, "code": "Shift\nBad", "location": True},
            {"t": "down", "side": "L", "repeat": False, "gap": 0, "code": "ShiftLeft", "location": 1},
            {"t": "blur", "gap": 12, "code": "BlurCode", "location": 0},
        ],
    })
    assert out["shift_log"] == [
        {"t": "down", "side": "?", "repeat": True, "gap": 314, "code": "", "location": 0},
        {"t": "up", "side": "?", "repeat": False, "gap": 10, "code": "Unidentified", "location": 3},
        {"t": "down", "side": "?", "repeat": False, "gap": 24, "code": "X" * 32, "location": 9},
        {"t": "down", "side": "?", "repeat": False, "gap": 5},
        {"t": "up", "side": "?", "repeat": False, "gap": 5},
        {"t": "down", "side": "L", "repeat": False, "gap": 0},
        {"t": "blur", "gap": 12},
    ]
    assert "비밀" not in json.dumps(out, ensure_ascii=False)
    assert "학생" not in json.dumps(out, ensure_ascii=False)


def test_errors_file_lists_server_and_page_errors(tmp_path):
    log = feedback.ErrorLog()
    log.add("POST /api/session → 400", "세션이 잘못됐어요", now=NOW - timedelta(minutes=5))
    log.add("GET /api/old → 500", "아주 옛 오류", now=NOW - timedelta(minutes=45))
    out = feedback.save(tmp_path, {"kind": "report", "text": "", "client": {"page_errors": ["TypeError ×2"]}},
                        errors=log.recent(now=NOW), now=NOW)
    text = (tmp_path / "feedback" / out["id"] / "errors.txt").read_text(encoding="utf-8")
    assert "POST /api/session → 400" in text and "세션이 잘못됐어요" in text
    assert "아주 옛 오류" not in text and "TypeError ×2" in text


def test_errorlog_collapses_repeats_and_caps_size():
    log = feedback.ErrorLog(size=3)
    for _ in range(4):
        log.add("GET /a → 404", "없는 주소", now=NOW)
    assert log.recent(now=NOW)[0]["count"] == 4 and len(log.recent(now=NOW)) == 1
    for i in range(5):
        log.add(f"GET /{i}", "x", now=NOW)
    assert len(log.recent(now=NOW)) == 3


def test_errorlog_exception_keeps_trace_but_skips_connection_errors():
    log = feedback.ErrorLog()
    try:
        raise KeyError("값")
    except KeyError:
        log.add_exception("서버")
    try:
        raise ConnectionResetError()
    except ConnectionResetError:
        log.add_exception("서버")
    items = log.recent()
    assert len(items) == 1 and items[0]["message"].startswith("KeyError") and "Traceback" in items[0]["detail"]


def test_list_show_done_and_prune(tmp_path):
    a = _save(tmp_path)
    b = feedback.save(tmp_path, {"kind": "idea", "text": "인쇄 단추\n둘째 줄"}, now=NOW + timedelta(seconds=5))
    items = feedback.list_items(tmp_path)
    assert [i["id"] for i in items] == [b["id"], a["id"]]            # 새것부터
    assert items[0]["kind"] == "idea" and "인쇄 단추" in feedback.format_list(items)
    feedback.mark_done(tmp_path, a["id"], "고침", now=NOW)
    assert [i["id"] for i in feedback.list_items(tmp_path)] == [b["id"]]
    assert {i["id"]: i["done"] for i in feedback.list_items(tmp_path, include_done=True)} == {a["id"]: True, b["id"]: False}
    feedback.mark_done(tmp_path, b["id"])
    assert feedback.prune(tmp_path / "feedback", keep_done=1) == [a["id"]]   # 오래된 처리분만
    assert (tmp_path / "feedback" / b["id"]).is_dir() and not (tmp_path / "feedback" / a["id"]).exists()


def test_prune_never_deletes_unhandled(tmp_path):
    ids = [feedback.save(tmp_path, {"kind": "idea", "text": f"제안{i}"}, now=NOW + timedelta(seconds=i))["id"] for i in range(5)]
    assert feedback.prune(tmp_path / "feedback", keep_done=0) == []
    assert all((tmp_path / "feedback" / i).is_dir() for i in ids)


@pytest.mark.parametrize("bad", ["../x", "20261222-113000-report/../..", "", "report", None, 5])
def test_mark_done_rejects_odd_ids(tmp_path, bad):
    _save(tmp_path)
    with pytest.raises(ValueError):
        feedback.mark_done(tmp_path, bad)


def test_mark_done_unknown_id(tmp_path):
    with pytest.raises(ValueError, match="없어요"):
        feedback.mark_done(tmp_path, "20261222-113000-report")


def test_list_survives_broken_state(tmp_path):
    out = _save(tmp_path)
    (tmp_path / "feedback" / out["id"] / "state.json").write_text("{깨짐", encoding="utf-8")
    (tmp_path / "feedback" / "아무거나").mkdir()
    items = feedback.list_items(tmp_path)
    assert len(items) == 1 and items[0]["kind"] == "report" and items[0]["text"] == ""


def test_cli_list_show_done(tmp_path, monkeypatch, capsys):
    sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
    import skill_env
    monkeypatch.setattr(skill_env, "data_dir", lambda *_a, **_k: tmp_path)
    out = _save(tmp_path)
    assert feedback.main(["list"]) == 0 and out["id"] in capsys.readouterr().out
    assert feedback.main(["show", out["id"]]) == 0 and "저장 단추가 안 눌려요" in capsys.readouterr().out
    assert feedback.main(["done", out["id"], "고쳤어요"]) == 0
    assert feedback.main(["list"]) == 0 and "없어요" in capsys.readouterr().out
    assert feedback.main(["show", "../x"]) == 1


# ── 화면 사진 (교사 결정 12-25) ──
@pytest.mark.parametrize("kind", ["report", "idea"])
def test_screen_photo_is_saved_and_noted(tmp_path, kind):
    out = feedback.save(tmp_path, {"kind": kind, "text": "가"}, now=NOW, grab=lambda p: p.write_bytes(b"png"))
    folder = tmp_path / "feedback" / out["id"]
    assert (folder / "screen.png").read_bytes() == b"png"
    assert "화면 사진: screen.png" in (folder / "README.txt").read_text(encoding="utf-8")


def test_screen_photo_failure_still_saves_report(tmp_path):
    def broken(path):
        path.write_bytes(b"half")
        raise OSError("screen grab failed")
    out = feedback.save(tmp_path, {"kind": "report", "text": "가"}, now=NOW, grab=broken)
    folder = tmp_path / "feedback" / out["id"]
    assert not (folder / "screen.png").exists() and (folder / "errors.txt").is_file()
    assert "못 찍음 (OSError: screen grab failed)" in (folder / "README.txt").read_text(encoding="utf-8")


def test_rejected_input_takes_no_photo(tmp_path):
    shots = []
    with pytest.raises(ValueError):
        feedback.save(tmp_path, {"kind": "idea", "text": ""}, grab=shots.append)
    assert shots == []


# ── 서버 연결 ──
@pytest.fixture
def server(tmp_path, monkeypatch):
    import assistant_server as app
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "FEEDBACK_ERRORS", feedback.ErrorLog())
    monkeypatch.setattr(feedback, "grab_screen", lambda path: path.write_bytes(b"png"))   # 시험이 진짜 화면을 찍지 않게
    srv = app._Server(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, app, tmp_path
    srv.shutdown()
    srv.server_close()


def _call(srv, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, data


def test_server_saves_report_with_recent_server_error(server):
    srv, app, tmp = server
    assert _call(srv, "GET", "/api/nothing-here")[0] == 404          # 오류 하나 만들어 두기
    code, data = _call(srv, "POST", "/api/feedback", {"kind": "report", "text": "안 열려요", "client": {"subject": "수학"}})
    j = json.loads(data)
    assert code == 200 and j["status"] == "success" and j["kind"] == "report"
    folder = tmp / "feedback" / j["id"]
    assert "nothing-here" in (folder / "errors.txt").read_text(encoding="utf-8")
    assert (folder / "screen.png").read_bytes() == b"png"
    server_info = json.loads((folder / "state.json").read_text(encoding="utf-8"))["server"]
    assert {"commit", "python", "schedule_backend", "supabase_keys", "ffmpeg"} <= set(server_info)
    assert isinstance(server_info["supabase_keys"], bool)
    assert "SERVICE_ROLE" not in (folder / "state.json").read_text(encoding="utf-8")


def test_server_saves_shift_log_without_char_keys(server):
    srv, _app, tmp = server
    code, data = _call(srv, "POST", "/api/feedback", {
        "kind": "report",
        "text": "시프트 안 먹음",
        "client": {
            "subject": "국어",
            "key_menu_opened": False,
            "shift_log": [{"t": "down", "side": "L", "repeat": False, "gap": 0, "key": "비밀"}],
        },
    })
    assert code == 200
    folder = tmp / "feedback" / json.loads(data)["id"]
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    assert state["client"]["key_menu_opened"] is False
    assert state["client"]["shift_log"] == [{"t": "down", "side": "L", "repeat": False, "gap": 0}]
    assert "비밀" not in (folder / "state.json").read_text(encoding="utf-8")


def test_server_rejects_bad_feedback_without_polluting_error_log(server):
    srv, app, tmp = server
    code, data = _call(srv, "POST", "/api/feedback", {"kind": "idea", "text": ""})
    assert code == 400 and "제안 내용" in json.loads(data)["message"]
    assert app.FEEDBACK_ERRORS.recent() == []                   # 신고 창의 거절은 오류 기록에 안 남김
    assert not (tmp / "feedback").exists()


def test_server_serves_feedback_js_and_index_links_it(server):
    srv, app, _ = server
    code, data = _call(srv, "GET", "/feedback.js")
    assert code == 200 and b"api/feedback" in data
    html = (app.WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="feedbackBtn"' in html and '<script src="/feedback.js"></script>' in html


def test_error_log_failure_does_not_block_response(server, monkeypatch):
    srv, app, _ = server

    class _BrokenLog:
        def add(self, *args, **kwargs):
            raise RuntimeError("기록 실패")

        def add_exception(self, *args, **kwargs):
            raise RuntimeError("예외 기록 실패")

    monkeypatch.setattr(app, "FEEDBACK_ERRORS", _BrokenLog())
    code, data = _call(srv, "GET", "/api/nothing-here")
    assert code == 404 and json.loads(data)["status"] == "error"

    called = []
    monkeypatch.setattr(app.ThreadingHTTPServer, "handle_error", lambda self, req, addr: called.append(addr))
    try:
        raise ValueError("원래 예외")
    except ValueError:
        srv.handle_error(None, ("127.0.0.1", 1234))
    assert called == [("127.0.0.1", 1234)]


def test_two_saves_same_second_both_kept(tmp_path):
    n = 20
    barrier = threading.Barrier(n)
    results = []
    errors = []
    lock = threading.Lock()

    def worker(i):
        try:
            barrier.wait()
            out = _save(tmp_path, text=f"동시 저장 {i}")
            with lock:
                results.append(out["id"])
        except Exception as exc:  # pragma: no cover
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    assert errors == []
    assert len(results) == n and len(set(results)) == n
    assert len(list((tmp_path / "feedback").iterdir())) == n
    for item_id in results:
        folder = tmp_path / "feedback" / item_id
        assert {p.name for p in folder.iterdir()} == {"README.txt", "state.json", "errors.txt"}


def test_lone_surrogate_is_saved(tmp_path):
    bad = "앞\ud83d뒤"
    err = [{"at": NOW.isoformat(timespec="seconds"), "where": "GET \ud83d", "message": "실패 \ud83d", "detail": "trace \ud83d", "count": 1}]
    out = feedback.save(
        tmp_path,
        {"kind": "report", "text": bad, "client": {"title": bad, "page_errors": ["오류" + "\ud83d"]}},
        server_info={"note": bad},
        errors=err,
        now=NOW,
    )
    folder = tmp_path / "feedback" / out["id"]
    for name in ("state.json", "README.txt", "errors.txt"):
        content = (folder / name).read_text(encoding="utf-8")
        assert "\ufffd" in content
        assert not any(0xD800 <= ord(ch) <= 0xDFFF for ch in content)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    assert state["text"] == "앞\ufffd뒤"
    assert state["client"]["page_errors"] == ["오류\ufffd"]
    assert state["server"]["note"] == "앞\ufffd뒤"


def test_failed_write_leaves_no_half_folder(tmp_path, monkeypatch):
    kept = _save(tmp_path, text="먼저 저장됨")
    real_write = feedback._write_text

    def fail_on_readme(path, content):
        if path.name == "README.txt":
            raise OSError("쓰기 실패")
        return real_write(path, content)

    monkeypatch.setattr(feedback, "_write_text", fail_on_readme)
    with pytest.raises(OSError, match="쓰기 실패"):
        _save(tmp_path, text="반쯤 저장")
    assert [p.name for p in (tmp_path / "feedback").iterdir()] == [kept["id"]]
