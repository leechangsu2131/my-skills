"""ISSUE-202 조각 3: 전송·읽기·막힘 표시 배선 시험."""
import json
import sys
import time

import pytest
from pathlib import Path
from types import SimpleNamespace

import chrome_profiles as cp
import failure_watch as fw
import stuck_watch as sw


URL = "https://claude.ai/chat/11111111-1111-1111-1111-111111111111"
OTHER = "https://claude.ai/chat/22222222-2222-2222-2222-222222222222"
DIALOG = ["새 채팅", "Review access", "Authorize app", "Cancel"]


def _manager(tmp_path):
    mgr = cp.Manager.__new__(cp.Manager)
    mgr.windows = {41: {"key": "worker-key", "chat_url": URL}}
    mgr.profiles = {"worker-key": "Worker One"}
    mgr._stuck_watches = {}
    mgr._stuck_seen = sw.SeenKinds()
    mgr._stuck_log_at = {}
    mgr._stuck_path = tmp_path / "stuck_watch.json"
    mgr.is_hard_pause = lambda key: False
    mgr.reads = []
    mgr.stuck_reader = SimpleNamespace(start=lambda hwnds: mgr.reads.append(sorted(hwnds)))
    mgr._failure_name = lambda key: "Worker One"
    mgr.notify = lambda *args: None
    mgr.replies = {}
    mgr.reports = []
    mgr._write_stuck_report = lambda *args: mgr.reports.append(args)
    return mgr


class _Clock:
    """보낸 창 하나를 실제 배선(_process_stuck_results)으로 돌린다. 읽을 때마다 20초가 간다."""

    def __init__(self, monkeypatch, tmp_path):
        fw.reset()
        self.now, self.mgr, self.logged = 1000.0, _manager(tmp_path), []
        monkeypatch.setattr(cp.time, "time", lambda: self.now)
        monkeypatch.setattr(cp, "automation_log", lambda *a: self.logged.append(a))
        self.mgr._watch_sent_window(41, URL)

    def read(self, buttons=(), text="대화 글", status="답하는 중", url=URL.removeprefix("https://"), read_at=None):
        self.now += 20
        last = {"보낸 뒤 대기": "나", "끝남": "Claude"}.get(status)
        chat = {"streaming": status == "답하는 중", "messages": [{"who": last, "text": "다 했습니다."}] if last else []}
        self.mgr._process_stuck_results({41: {
            "url": url, "text": text, "chat": chat if "claude.ai" in url else None, "buttons": list(buttons),
            "read_at": self.now - 5 if read_at is None else read_at}})

    @property
    def lines(self):
        return [x for x in fw.active(self.now) if x["feature"] == "막힘"]


def test_sent_window_is_watched(tmp_path):
    mgr = _manager(tmp_path)
    mgr._watch_sent_window(41, URL)
    assert 41 in mgr._stuck_watches
    mgr.windows[42] = {"key": "other"}
    mgr._start_stuck_read()
    assert mgr.reads == [[41]]   # 시킨 창만 읽는다


def test_user_window_is_not_watched(tmp_path):
    mgr = _manager(tmp_path)
    mgr._start_stuck_read()
    assert mgr._stuck_watches == {} and mgr.reads == [[]]


def test_unknown_dialog_goes_to_side_bar(monkeypatch, tmp_path):
    from side_bar import failure_lines
    clock = _Clock(monkeypatch, tmp_path)
    clock.read(DIALOG)
    assert clock.lines == []   # 한 번 튄 값으로는 안 띄움
    clock.read(DIALOG)
    assert clock.lines[0]["names"] == ["Worker One"] and "Authorize app" in clock.lines[0]["text"]
    assert clock.logged[0][0] == "막힘 — 모르는 화면 (ISSUE-202)"
    other = {"id": "x", "feature": "이어서", "text": "이어서 못 함", "names": ["187"], "count": 1}
    rows = failure_lines([other, *clock.lines])
    assert rows[0]["text"].startswith("🧱 Worker One — ") and rows[0]["names"] == ["Worker One"]


def test_old_answer_before_send_does_not_end_watch(monkeypatch, tmp_path):
    """보내기 전에 읽기 시작한 결과의 '끝남'은 지난 답이다 — 그것으로 지켜보기를 끝내지 않는다."""
    clock = _Clock(monkeypatch, tmp_path)
    clock.read(status="끝남", read_at=999.0)
    assert 41 in clock.mgr._stuck_watches
    clock.read(status="끝남")
    assert 41 not in clock.mgr._stuck_watches


def test_background_tab_done_ends_watch(monkeypatch, tmp_path):
    """다른 탭이 앞이면 답이 끝난 것은 큰 읽기(뒤 탭)로 안다 — 새로 읽은 답 상태로만."""
    clock = _Clock(monkeypatch, tmp_path)
    clock.read(DIALOG, url="example.com/x"); clock.read(DIALOG, url="example.com/x")
    assert clock.lines
    mgr = clock.mgr
    mgr._on_texts = lambda results: mgr.replies.update({41: {"status": "끝남"}})
    mgr.on_texts({41: {"chat": {"messages": []}, "url": "example.com/x", "read_at": 900.0}})
    assert 41 in mgr._stuck_watches   # 보내기 전에 읽은 것
    mgr.on_texts({41: {"chat": {"messages": []}, "url": "example.com/x", "read_at": clock.now}})
    assert mgr._stuck_watches == {} and clock.lines == []


def test_reader_reads_front_page_only(monkeypatch):
    monkeypatch.setattr(cp, "page_url", lambda h: "127.0.0.1:5000")
    monkeypatch.setattr(cp, "page_text", lambda h: "앞에 뜬 화면")
    monkeypatch.setattr(cp, "read_messages", lambda h: (_ for _ in ()).throw(AssertionError("claude 가 아닌데 대화를 읽음")))
    reader = cp.StuckReader()
    reader.button_names = lambda h: ["Cancel"]
    row = reader.read(41)
    assert (row["url"], row["text"], row["buttons"], row["chat"]) == ("127.0.0.1:5000", "앞에 뜬 화면", ["Cancel"], None)


def test_reader_result_arrives_through_signal(monkeypatch):
    """읽은 결과가 실제 Qt 신호를 지나도 창 번호째 그대로 온다 — Signal(dict) 는 빈 {} 로 바꿔 알림이 하나도 안 떴다."""
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    reader, got = cp.StuckReader(), []
    monkeypatch.setattr(reader, "read", lambda hwnd: {"url": "127.0.0.1:5000", "buttons": DIALOG})
    reader.done.connect(lambda res: got.append(res))
    reader.start([10554790])
    end = time.monotonic() + 5
    while not got and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert got == [{10554790: {"url": "127.0.0.1:5000", "buttons": DIALOG}}]
    reader._thread.join(1)
    assert not reader._thread.is_alive()   # ??? ?? ??? QThread ? ?? ??? ??(? Manager ??? Qt ?? ?? ??)


def test_other_chat_in_same_window_is_ignored(monkeypatch, tmp_path):
    clock = _Clock(monkeypatch, tmp_path)
    for _ in range(3):
        clock.read(DIALOG, url=OTHER)
    assert clock.lines == [] and 41 in clock.mgr._stuck_watches
    for _ in range(2):
        clock.read(url="accounts.google.com/signin")   # 대화가 아닌 화면은 본다
    assert "로그인" in clock.lines[0]["text"]


def test_acknowledged_line_stays_gone(monkeypatch, tmp_path):
    clock = _Clock(monkeypatch, tmp_path)
    clock.read(DIALOG); clock.read(DIALOG)
    assert fw.acknowledge(clock.lines[0]["id"])
    clock.read(DIALOG)
    assert clock.lines == []


def test_new_chat_adopts_chat_address(monkeypatch, tmp_path):
    clock = _Clock(monkeypatch, tmp_path)
    clock.mgr._watch_sent_window(41, "https://claude.ai/project/abc")
    clock.read()
    assert clock.mgr._stuck_watches[41]["url"] == URL


def test_unknown_button_is_never_pressed(monkeypatch):
    names = [f"왼쪽 목록 {i}" for i in range(80)] + ["Authorize app", "Cancel", "Cancel", ""]

    class Found:
        Length = len(names)

        def GetElement(self, i):
            return SimpleNamespace(CachedName=names[i])   # 이름만 있고 누를 길이 없다

    client = SimpleNamespace(CreateCacheRequest=lambda: SimpleNamespace(AddProperty=lambda _p: None),
                             CreatePropertyCondition=lambda *_a: None)
    auto = SimpleNamespace(PropertyId=SimpleNamespace(NameProperty=1, ControlTypeProperty=2),
                           ControlType=SimpleNamespace(ButtonControl=3),
                           ControlFromHandle=lambda _h: SimpleNamespace(
                               Element=SimpleNamespace(FindAllBuildCache=lambda *_a: Found())))
    monkeypatch.setattr(cp, "_uia", lambda: (auto, client))
    got = cp.StuckReader.button_names(41)
    assert len(got) == 82 and got[-2:] == ["Authorize app", "Cancel"]   # 뒤쪽 대화 단추까지 읽는다


def test_known_permission_not_reported(monkeypatch, tmp_path):
    clock = _Clock(monkeypatch, tmp_path)
    monkeypatch.setattr(cp, "permission_prompt", lambda text: ("GitHub", "tool"))
    clock.read(["한 번 허용", "거부"]); clock.read(["한 번 허용", "거부"])
    assert clock.lines == []


def test_report_has_that_window_not_front(tmp_path, monkeypatch):
    mgr = _manager(tmp_path)
    shot = []
    monkeypatch.setattr(cp, "capture_bits", lambda hwnd: (shot.append(hwnd), (b"\x10\x20\x30\x00" * 12, 4, 3))[1])
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    row = {"url": URL, "status": "답하는 중", "key": "worker-key"}
    detected = {"kind": "낯선 화면", "buttons": ["Review access"], "sig": "sig", "url": URL}
    cp.Manager._write_stuck_report(mgr, 41, row, detected, 1_798_000_000)
    folder = Path(row["report"])
    image = cp.QImage(str(folder / "window.png"))
    assert shot == [41] and (image.width(), image.height()) == (4, 3)
    assert json.loads((folder / "info.json").read_text(encoding="utf-8"))["host"] == "claude.ai"


def test_report_has_no_chat_body(tmp_path, monkeypatch):
    mgr = _manager(tmp_path)
    monkeypatch.setattr(cp, "capture_bits", lambda hwnd: None)
    monkeypatch.setattr(cp, "data_dir", lambda _skill: tmp_path)
    row = {"url": URL, "status": "답하는 중", "key": "worker-key"}
    cp.Manager._write_stuck_report(mgr, 41, row, {"kind": "낯선 화면", "buttons": [], "sig": "s", "url": URL}, 1_798_000_001)
    payload = json.loads((Path(row["report"]) / "info.json").read_text(encoding="utf-8"))
    assert set(payload) == {"kind", "buttons", "sig", "host", "path_first", "status"}


def test_recovered_window_clears_line(monkeypatch, tmp_path):
    clock = _Clock(monkeypatch, tmp_path)
    clock.read(DIALOG); clock.read(DIALOG)
    assert clock.lines
    clock.read()
    assert clock.lines == [] and 41 in clock.mgr._stuck_watches
    clock.read(DIALOG); clock.read(DIALOG)
    assert clock.lines
    clock.mgr._watch_sent_window(41, URL)   # 새로 보내면 앞 일의 줄은 사라짐
    assert clock.lines == []


def test_frozen_is_told_only_after_redraw(monkeypatch, tmp_path):
    """12-24 193·164 — 가려져 안 그려진 창을 '멈춤'으로 알리고 십몇 초 뒤에야 다시 그려 읽었음(ISSUE-217)."""
    clock, drawn = _Clock(monkeypatch, tmp_path), []
    clock.mgr.wake_stalled = lambda hwnd, minutes: drawn.append(minutes)
    while not drawn:
        clock.read()
    assert drawn == [10] and clock.lines == []
    clock.read(text="다시 그리니 더 나아간 글")
    for _ in range(5):
        clock.read(text="다시 그리니 더 나아간 글")
    assert clock.lines == [] and drawn == [10]
    while len(drawn) < 2:              # 이번엔 정말 멈춤
        clock.read(text="다시 그리니 더 나아간 글")
    assert clock.lines == []
    for _ in range(3):
        clock.read(text="다시 그리니 더 나아간 글")
    assert clock.lines and len(drawn) == 2
    for _ in range(30):                # 알린 뒤에는 또 그리지 않고 줄을 그대로 둠
        clock.read(text="다시 그리니 더 나아간 글")
        assert clock.lines
    assert len(drawn) == 2


def test_not_started_is_told_only_after_redraw(monkeypatch, tmp_path):
    clock, drawn = _Clock(monkeypatch, tmp_path), []
    clock.mgr.wake_stalled = lambda hwnd, minutes: drawn.append(minutes)
    while not drawn:
        clock.read(status="보낸 뒤 대기")
    assert clock.lines == []
    clock.read(text="답이 보임", status="끝남")
    assert clock.lines == [] and 41 not in clock.mgr._stuck_watches


def test_same_kind_one_report(monkeypatch, tmp_path):
    clock = _Clock(monkeypatch, tmp_path)
    for _ in range(5):
        clock.read(DIALOG)
    for t in cp.threading.enumerate():
        if t is not cp.threading.current_thread() and t.daemon and not isinstance(t, cp.threading._DummyThread):   # Qt 스레드는 기다릴 수 없음
            t.join(1)
    assert len(clock.mgr.reports) == 1 and len(clock.logged) == 1


def test_connector_settings_not_counted(monkeypatch):
    logged = []
    scanner = cp.TextScanner()
    monkeypatch.setattr(cp, "permission_prompt", lambda text: None)
    monkeypatch.setattr(scanner, "_permission_allow_buttons", lambda hwnd: ["항상 허용"])
    monkeypatch.setattr(scanner, "_log_allow_diagnostic", lambda *a: logged.append(a))
    assert scanner.try_allow(41, "권한 항상 허용 승인 필요 차단됨") is None and logged == []
    scanner.try_allow(41, "GitHub 도구를 사용하려고 합니다. 항상 허용")
    assert len(logged) == 1   # 진짜 권한 창은 그대로 센다


def test_click_brings_window_front(monkeypatch):
    mgr = _manager(Path("."))
    mgr.profile_info = {"worker-key": {}}
    monkeypatch.setattr(cp, "activate", lambda hwnd: calls.append(hwnd))
    calls = []
    mgr.side_bar_activate({"key": "worker-key", "hwnd": 41})
    assert calls == [41]


def test_foreman_brief_and_wait_show_stuck(monkeypatch, tmp_path, capsys):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "util-worker-foreman"))
    import foreman
    state = {"stuck": [{"key": "worker-key", "hwnd": 41, "name": "Worker One",
                        "kind": "낯선 화면", "why": "확인 필요"}]}
    assert foreman._stuck_for_cards(state, {"Worker One": {"key": "worker-key", "name": "Worker One"}})
    monkeypatch.setattr(foreman.time, "sleep", lambda _: None)
    monkeypatch.setattr(foreman.time, "time", lambda: 0)
    monkeypatch.setattr(foreman, "call", lambda *a: state)
    monkeypatch.setattr(foreman, "find_card", lambda _s, _w: {"key": "worker-key", "name": "Worker One", "status": "답하는 중"})
    foreman.cmd_wait(["Worker One"])
    assert "🧱 막힘" in capsys.readouterr().out
    monkeypatch.setattr(foreman, "group_args", lambda _args: ([], []))
    monkeypatch.setattr(foreman, "only_groups", lambda s, _groups: s)
    monkeypatch.setattr(foreman, "make_brief", lambda *_args: "기존 브리프")
    monkeypatch.setattr(foreman, "call", lambda *a: state)
    monkeypatch.setattr(foreman, "notes_path", lambda: tmp_path / "notes.md")
    monkeypatch.setattr(foreman, "principles", lambda: "")
    monkeypatch.setattr(foreman, "data_dir", lambda *_args: tmp_path)
    foreman.cmd_brief([])
    assert capsys.readouterr().out.startswith("## 🧱 막힘")


def test_restart_keeps_watching(monkeypatch, tmp_path):
    clock = _Clock(monkeypatch, tmp_path)
    for t in cp.threading.enumerate():
        if t is not cp.threading.current_thread() and t.daemon and not isinstance(t, cp.threading._DummyThread):   # Qt 스레드는 기다릴 수 없음
            t.join(2)
    again = _manager(tmp_path)
    clock.now += 600
    again._load_stuck_state()
    clock.mgr = again
    again._start_stuck_read()
    assert again.reads == [[41]]   # 주소로 찾기 전엔 그 계정 창을 읽는다
    clock.read(status="보낸 뒤 대기")
    assert 41 in again._stuck_watches and not again._stuck_watches[41]["restored"]
    assert clock.lines == []   # 다시 켠 첫 읽기를 '시작 안 함'으로 잘못 보지 않는다


def test_broken_state_file(tmp_path):
    mgr = _manager(tmp_path)
    mgr._stuck_path.write_text("{broken", encoding="utf-8")
    mgr._load_stuck_state()
    assert mgr._stuck_watches == {}


def test_stuck_reports_do_not_push_out_teacher_reports(tmp_path):
    for i in range(15):
        (tmp_path / f"20261224-0700{i:02d}-stuck").mkdir()
    (tmp_path / "20261201-070000").mkdir()
    cp._prune_old_reports(tmp_path)
    left = [p.name for p in tmp_path.iterdir()]
    assert "20261201-070000" in left and len(left) == 1 + cp.REPORT_AUTO_KEEP_COUNT


@pytest.fixture(scope="module", autouse=True)
def _clear_test_windows_after_stuck_module():
    yield
    import conftest
    conftest.drop_leftover_windows()
