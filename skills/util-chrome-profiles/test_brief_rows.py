"""지시서 줄(ISSUE-186) — 순수 판정, 누르기 흐름, 실제 띠·매니저에 이어졌는지."""
from pathlib import Path

from PySide6.QtWidgets import QPushButton

import brief_rows as br
import brief_run
import chrome_profiles as cp
from side_bar import SideBar
from test_assign_send import _cleanup, _make_manager


def _write(folder, state="대기", title="작업", after=0, note="", name="t.md"):
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_text(f"<!-- 맡김: {state}{' ' + note if note else ''} -->\n가지 `task/186-x`\n# {title}\n"
                 + (f"ISSUE-{after} 이 main 에 들어간 뒤\n" if after else ""), encoding="utf-8")
    return p


def _cache(tmp_path, monkeypatch, issues="", on_done=None):
    repo = tmp_path / "repo" / "my-skills"
    repo.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(br, "main_repo", lambda here: repo)
    (tmp_path / "ISSUES.md").write_text(issues, encoding="utf-8")
    return br.BriefCache(tmp_path / "prompts", tmp_path / "ISSUES.md", tmp_path, on_done)


def _press(cache, yes=True):
    asked, copied, told, launched = [], [], [], []
    br.activate(cache.snapshot()[0], cache.repo, cache.running, lambda q: asked.append(q) or yes, copied.append, told.append,
                lambda *a: launched.append(a))
    return asked, copied, told, launched


def test_merged_issues_reads_real_status_lines():
    text = "### ISSUE-185: 가\n- **상태**: 🟡 구현\n### ISSUE-187: 나\n- **상태**: 📌 지시서만\n### ISSUE-9: 다\n글\n"
    assert br.merged_issues(text) == {185}
    real = br.merged_issues((Path(cp.__file__).parent / "ISSUES.md").read_text(encoding="utf-8"))
    assert 184 in real and 177 not in real


def test_waiting_brief_asks_then_launches(tmp_path, monkeypatch):
    path = _write(tmp_path / "prompts")
    cache = _cache(tmp_path, monkeypatch)
    cache.scan()
    asked, _c, _t, launched = _press(cache)
    assert asked[0].startswith("맡길까요?") and launched == [(path, cache.repo, False)]
    assert _press(cache, yes=False)[3] == []


def test_blocked_brief_not_clickable(tmp_path, monkeypatch):
    _write(tmp_path / "prompts", after=185)
    cache = _cache(tmp_path, monkeypatch, "### ISSUE-185: 가\n- **상태**: 📌 아직\n")
    cache.scan()
    assert cache.snapshot()[0]["text"].startswith("… 앞 일 기다림(185)") and _press(cache) == ([], [], [], [])
    (tmp_path / "ISSUES.md").write_text("### ISSUE-185: 가\n- **상태**: 🟡 구현\n", encoding="utf-8")
    cache.scan()
    assert cache.snapshot()[0]["clickable"]


def test_existing_folder_asks_resume(tmp_path, monkeypatch):
    _write(tmp_path / "prompts")
    cache = _cache(tmp_path, monkeypatch)
    (tmp_path / "repo" / "my-skills-wt-186-x").mkdir(parents=True)
    cache.scan()
    asked, _c, _t, launched = _press(cache)
    assert asked[0].startswith("이어서 맡길까요?") and launched[0][2] is True


def test_running_brief_cannot_be_started_again(tmp_path, monkeypatch):
    _write(tmp_path / "prompts", "하는 중", name="a.md")
    _write(tmp_path / "prompts", "대기", name="b.md")
    cache = _cache(tmp_path, monkeypatch)
    monkeypatch.setattr(br, "runner_alive", lambda: True)
    cache.scan()
    first, second = cache.snapshot()
    assert first["text"].startswith("하는 중") and not first["clickable"]
    launched = []
    assert not br.activate(second, cache.repo, cache.running, lambda q: True, None, lambda s: None, lambda *a: launched.append(a))
    assert launched == []


def test_dead_runner_shown_as_stopped(tmp_path, monkeypatch):
    path = _write(tmp_path / "prompts", "하는 중")
    cache = _cache(tmp_path, monkeypatch)
    monkeypatch.setattr(br, "runner_alive", lambda: False)
    born = path.stat().st_mtime
    cache.scan(now=born + 30)
    assert cache.snapshot()[0]["state"] == "하는 중"
    cache.scan(now=born + 90)
    assert cache.snapshot()[0]["text"] == "멈춤: 작업" and "도중에 꺼짐" in cache.snapshot()[0]["tooltip"]


def test_review_copies_line(tmp_path, monkeypatch):
    _write(tmp_path / "prompts", "검토 기다림", note="12-23 11:00 my-skills-wt-186-x 7분")
    cache = _cache(tmp_path, monkeypatch)
    cache.scan()
    _a, copied, told, launched = _press(cache)
    assert copied == ["my-skills-wt-186-x 검토해 줘 — 지시서 t.md"] and told and launched == []


def test_done_signal_once(tmp_path, monkeypatch):
    seen = []
    _write(tmp_path / "prompts", "검토 기다림", title="옛것", name="old.md")
    path = _write(tmp_path / "prompts", "하는 중")
    cache = _cache(tmp_path, monkeypatch, on_done=lambda r: seen.append(br.done_text(r)))
    cache.scan()
    assert seen == []          # 켤 때 이미 있던 것은 신호 없음
    briefs_note = "12-23 11:00 my-skills-wt-186-x 7분"
    br.briefs.set_state(path, "검토 기다림", briefs_note)
    cache.scan(); cache.scan()
    assert seen == ["지시서 끝남: 작업 7분"]


def test_no_file_read_on_ui_thread(tmp_path, monkeypatch):
    _write(tmp_path / "prompts")
    cache = _cache(tmp_path, monkeypatch)
    cache.scan()

    def boom(*a, **k):
        raise AssertionError("화면 스레드에서 파일을 읽음")
    monkeypatch.setattr(br.briefs, "scan", boom)
    monkeypatch.setattr(Path, "exists", boom)
    monkeypatch.setattr(Path, "read_text", boom)
    assert cache.snapshot() and _press(cache)[3]


def test_connected_to_real_side_bar_and_manager(qapp, tmp_path, monkeypatch):
    _write(tmp_path / "prompts", title="띠에 보일 일")
    mgr = _make_manager(tmp_path, monkeypatch)
    launched = []
    monkeypatch.setattr(brief_run, "launch", lambda *a: launched.append(a))
    monkeypatch.setattr(cp.QMessageBox, "question", lambda *a, **k: cp.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(cp, "run_in_background", lambda fn: fn())
    try:
        mgr._brief_cache = _cache(tmp_path, monkeypatch)
        mgr.start_brief_scan()
        bar = SideBar(mgr)
        bar.collapsed = False
        bar._refresh_assign_rows({})
        buttons = [b for b in bar.findChildren(QPushButton) if b.text() == "지시서: 띠에 보일 일"]
        assert len(buttons) == 1
        buttons[0].click()
        assert len(launched) == 1
        bar.deleteLater()
    finally:
        _cleanup(mgr)


def test_manager_has_running_timer(qapp, tmp_path, monkeypatch):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        assert mgr._brief_timer.isActive() and mgr._brief_timer.interval() == 60_000
        assert mgr._brief_cache.issues_file.is_file()
    finally:
        _cleanup(mgr)
