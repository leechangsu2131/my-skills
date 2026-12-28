"""이 폴더 시험 공통.
- Qt 를 화면 없는 모드(offscreen)로 — 시험용 매니저의 알림('계정1 — 06:05 이 됐습니다'·'계정1 · 끝남')·팝업·트레이가
  교사 화면에 뜨지 않게(2026-12-04 교사: "알림이 계정1, 계정2 이렇게 떠서 뭘 말하는지 모르겠다", ISSUE-062).
  QApplication 을 만들기 전에 정해야 해서 이 파일을 읽을 때 바로 정한다.
- 시험이 실제 데이터 폴더의 automation.log 에 쓰지 않게 한다(ISSUE-057·060).
"""
import gc
import os
import tempfile

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
gc.disable()   # 뒤 스레드에서 청소가 돌면 닫힌 Qt 창을 지우다 파이썬째 죽는다 — 아래 _collect_here 가 주 스레드에서 돌린다(ISSUE-235)
# 시험이 실제 자료 폴더(신고 묶음·상태·보낼 답)를 아예 못 보게 — 시험이 만든 자동 묶음 9개가 진짜 묶음을 밀어낸 일(12-23, ISSUE-183)
# 잘못 읽은 진짜 답 모음만은 진짜 자리에서 읽는다(읽기만, ISSUE-231) — 자료 폴더를 바꾸기 전에 자리를 적어 둔다
try:
    import reply_cases
    os.environ.setdefault("REPLY_CASES_FILE", str(reply_cases.cases_path()))
except Exception:   # 공용 로더가 없는 환경 — 그 시험은 건너뜀
    pass
os.environ["MY_SKILLS_DATA_DIR"] = tempfile.mkdtemp(prefix="my-skills-test-data-")


def _keep_real_settings_safe() -> None:
    """QSettings("MySkills", …)는 윈도우 레지스트리 = 선생님 매니저의 실제 설정이다. 시험은 임시 ini 파일을 쓰게 바꾼다 —
    시험을 나눠 한꺼번에 돌리자 '되돌리기'가 엇갈려 보던 탭이 바뀌어 남았다(ISSUE-223). 다른 모듈이 QSettings 를 가져가기 전에 해야 한다."""
    try:
        from PySide6 import QtCore
    except Exception:
        return
    real = QtCore.QSettings
    folder = os.environ["MY_SKILLS_DATA_DIR"]

    class TestSettings(real):
        def __init__(self, *args, **kwargs):
            if len(args) >= 2 and isinstance(args[0], str) and isinstance(args[1], str):
                super().__init__(os.path.join(folder, f"{args[0]}-{args[1]}.ini"), real.Format.IniFormat)
            else:
                super().__init__(*args, **kwargs)

    QtCore.QSettings = TestSettings


_keep_real_settings_safe()


@pytest.fixture(autouse=True)
def _collect_here():
    """매니저가 켜져 있을 때처럼 청소는 주 스레드에서만(main_gc.py, ISSUE-235)."""
    yield
    if gc.get_count()[0] > gc.get_threshold()[0]:
        gc.collect(1)


@pytest.fixture(autouse=True)
def _isolated_chat_text_db(monkeypatch, tmp_path):
    """본문 모음 시험은 임시 DB만 쓰고 writer·대기 줄·콜백을 다음 시험에 넘기지 않는다."""
    try:
        import chat_text
    except Exception:
        yield
        return
    chat_text.flush(2.0)
    chat_text.set_callbacks()
    def stop_writer():
        thread = chat_text._writer
        if thread and thread.is_alive():
            chat_text._queue.put(None)
            thread.join(2.0)
        chat_text._writer = None
        chat_text._pending = 0
        chat_text._idle.set()
    while True:
        try:
            chat_text._queue.get_nowait()
        except chat_text.queue.Empty:
            break
    stop_writer()
    monkeypatch.setattr(chat_text, "DB_PATH", tmp_path / "chat_text.sqlite3")
    yield
    chat_text.flush(2.0)
    chat_text.set_callbacks()
    stop_writer()
    while True:
        try:
            chat_text._queue.get_nowait()
        except chat_text.queue.Empty:
            break


@pytest.fixture(autouse=True)
def _no_real_automation_log(monkeypatch, tmp_path, request):
    import state_log
    monkeypatch.setattr(state_log, "state_dir", lambda: tmp_path / "state")   # 상태 기록도 시험 폴더에(ISSUE-064)
    try:
        import chrome_profiles as cp
    except Exception:   # PySide6·pywin32 가 없는 환경 — 그 시험들은 어차피 건너뜀
        return
    monkeypatch.setattr(cp, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(cp, "PROFILE_LINKS", tmp_path / "profile_links.json")
    monkeypatch.setattr(cp, "SHELL_FOLDERS_HERE", tmp_path / "shell_folders_here.json")
    monkeypatch.setattr(cp, "_is_worktree_read_only", lambda: False)
    monkeypatch.setattr(cp, "automation_log", lambda *a, **kw: None)
    monkeypatch.setattr(cp.Manager, "BRIEF_FIRST_SCAN_MS", 10**8, raising=False)   # 시험 매니저가 실제 지시서 폴더·git 을 읽지 않게(ISSUE-186)
    monkeypatch.setattr(cp.off_ui, "ENABLED", request.module.__name__ == "test_off_ui" or bool(os.environ.get("OFF_UI_TEST")))   # 창 다루기를 그 자리에서 바로(OFF_UI_TEST=1 이면 진짜처럼 뒤 스레드로, ISSUE-244)
    monkeypatch.setattr(cp, "QUIET_SEND", request.module.__name__ == "test_send_behind_279")   # 나머지는 옛 방식 대역을 쓴다(ISSUE-279)
    if request.module.__name__ != "test_merge_watch":   # 시험이 실제 GitLab 에 묻지 않게(ISSUE-194)
        monkeypatch.setattr(cp.merge_watch, "check", lambda _waits: {})
    if request.module.__name__ != "test_input_guard":   # 그 파일은 이 함수 자체를 시험
        monkeypatch.setattr(cp, "user_idle_seconds", lambda: 999.0)   # 교사가 키보드를 쓰는 동안 시험이 'user_typing' 으로 흔들리지 않게(ISSUE-188)
    monkeypatch.setattr(cp.Manager, "_send_queue_path", lambda self: tmp_path / "send_queue.json", raising=False)   # 실제 보낼 답 파일을 읽고 지우지 않게(ISSUE-188)
    if request.module.__name__ != "test_memory_guard":   # 이 PC 메모리가 차 있어도 시험이 새 창을 미루지 않게(ISSUE-257)
        monkeypatch.setattr(cp.memory_guard, "read_percent", lambda: 50)
    monkeypatch.setattr(cp, "set_wake_task", lambda _when: True)   # 실제 예약 작업(PC 깨우기)을 등록·삭제하지 않게(ISSUE-187)
    monkeypatch.setattr(cp.shell_result, "read_terminals", lambda hwnds=None: {})   # 교사 명령 창을 읽지 않게(ISSUE-191)
    monkeypatch.setattr(cp.shell_result, "terminal_windows", lambda: [])
    if request.module.__name__ not in ("test_remote_mode", "test_phone_wake"):   # 시험 매니저가 이 PC 의 실제 원격 상태·절전을 건드리지 않게(ISSUE-197)
        monkeypatch.setattr(cp.remote_mode.RemoteControl, "poll", lambda self: None)
    if request.module.__name__ != "test_phone_wake":   # 시계를 바꾸는 시험이 실제 윈도우 기록·원격을 건드리지 않게(ISSUE-253)
        monkeypatch.setattr(cp.remote_mode.RemoteControl, "woke", lambda self: None)
    monkeypatch.setattr(cp, "browser_main_info", lambda: {})   # 시험마다 실제 브라우저 프로세스를 조회하지 않게
    monkeypatch.setattr(cp, "_install_keyboard_hook", lambda _proc: 0xBEEF)   # 시험에서 실제 저수준 키보드 훅을 걸지 않게
    monkeypatch.setattr(cp, "_uninstall_keyboard_hook", lambda _hook: True)


def pytest_sessionfinish(session):
    """시험이 닫기만 한 매니저(전체를 돌리면 121개, 딸린 창까지 700개쯤)를 파이썬이 끝나기 전에 지운다. 남겨 두면 정리되는 도중에
    _FlowLayout.takeAt 같은 파이썬 함수를 불러 'Fatal Python error: Aborted' 로 가끔 죽었다(ISSUE-208)."""
    drop_leftover_windows()


def drop_leftover_windows():
    """앞 시험이 남긴 창을 지운다. 닫기만 한 매니저는 타이머가 계속 돌아, 시간을 재는 시험이 순서에 따라 흔들린다(ISSUE-257)."""
    import sys
    if "PySide6.QtWidgets" not in sys.modules:
        return
    import shiboken6
    from PySide6.QtWidgets import QApplication
    if not isinstance(QApplication.instance(), QApplication):
        return
    for widget in QApplication.topLevelWidgets():
        if shiboken6.isValid(widget) and widget.parent() is None:   # 앞에서 함께 지워졌을 수 있다
            shiboken6.delete(widget)


@pytest.fixture(scope="session")
def qapp():
    """시험 파일마다 따로 두지 않아도 쓰는 QApplication(파일 안에 같은 이름이 있으면 그쪽이 먼저)."""
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
