"""task_done 과 매니저 '작업' 탭 완료로 적기 UI 시험 (ISSUE-138)."""
from __future__ import annotations

import copy
import subprocess
import sys
import time
from pathlib import Path

import pytest

import task_board
import task_done


def _run_git(cwd: Path, *args: str) -> str:
    p = subprocess.run(
        ["git", "-c", "core.quotepath=false", "-C", str(cwd), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    return p.stdout.strip()


def _init_remote_and_clones(tmp_path: Path, tasks_rel: str = "docs/TASKS.md",
                            initial_bytes: bytes | None = None,
                            autocrlf: str = "false") -> tuple[Path, Path, Path]:
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(remote)],
                   capture_output=True, text=True, check=True)

    seed = tmp_path / "seed"
    subprocess.run(["git", "clone", str(remote), str(seed)], capture_output=True, text=True, check=True)
    _run_git(seed, "config", "user.name", "Seed")
    _run_git(seed, "config", "user.email", "seed@example.com")
    _run_git(seed, "config", "core.autocrlf", autocrlf)
    _run_git(seed, "checkout", "-B", "main")
    target = seed / tasks_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if initial_bytes is None:
        initial_bytes = (
            "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |\r\n"
            "|---|---|---|---|---|\r\n"
            "| T141 | 첫째 작업 | a.html | 확인 | 선생님 |\r\n"
            "| T142 | 둘째 작업 | b.html | 확인 | 선생님 |\r\n"
            "| T143 | 셋째 작업 | c.html | 확인 | 열림 |\r\n"
            "| T99 | 이미 끝남 | z.html | 확인 | 완료 |\r\n"
        ).encode("utf-8")
    target.write_bytes(initial_bytes)
    _run_git(seed, "add", tasks_rel)
    _run_git(seed, "commit", "-m", "init tasks")
    _run_git(seed, "push", "-u", "origin", "main")

    clone1 = tmp_path / "clone1"
    clone2 = tmp_path / "clone2"
    subprocess.run(["git", "clone", str(remote), str(clone1)], capture_output=True, text=True, check=True)
    subprocess.run(["git", "clone", str(remote), str(clone2)], capture_output=True, text=True, check=True)
    for cl, name in ((clone1, "Teacher"), (clone2, "OtherWorker")):
        _run_git(cl, "config", "user.name", name)
        _run_git(cl, "config", "user.email", f"{name.lower()}@example.com")
        _run_git(cl, "config", "core.autocrlf", autocrlf)
    return remote, clone1, clone2


def test_mark_done_line_formats_and_errors():
    homepage_md = "\n".join([
        "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |",
        "|---|---|---|---|---|",
        "| T142 | 화면 정리 | `web/a.html` | 확인 | 선생님 |",
        "| T99 | 옛 일 | `web/b.html` | 확인 | 완료(12-10) |",
    ])
    old_line, new_line = task_done.mark_done_line(homepage_md, "T142", "12-18 21:10")
    assert old_line == "| T142 | 화면 정리 | `web/a.html` | 확인 | 선생님 |"
    assert new_line == "| T142 | 화면 정리 | `web/a.html` | 확인 | 완료(선생님 확인 12-18 21:10) |"

    myskills_md = "\n".join([
        "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |",
        "|---|---|---|---|---|",
        "| T105 | 창 고치기 | x.py | 됨 | P · 진행(claude-code 12-03) |",
        "| T120 | 알림장 | y.py | 됨 | R · 열림 |",
        "| T100 | 끝난 일 | z.py | 됨 | R · 완료 |",
    ])
    _, new_p = task_done.mark_done_line(myskills_md, "T105", "12-18 21:10")
    assert new_p == "| T105 | 창 고치기 | x.py | 됨 | P · 완료(선생님 확인 12-18 21:10) |"
    _, new_r = task_done.mark_done_line(myskills_md, "T120", "12-18 21:10")
    assert new_r == "| T120 | 알림장 | y.py | 됨 | R · 완료(선생님 확인 12-18 21:10) |"

    obsidian_md = "\n".join([
        "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 | 작업자 |",
        "|---|---|---|---|---|---|",
        "| T21 | 일기 되돌림 | daily/ | 확인 | 진행 | claude-web-162 |",
    ])
    _, new_obs = task_done.mark_done_line(obsidian_md, "T21", "12-18 21:10")
    assert new_obs == "| T21 | 일기 되돌림 | daily/ | 확인 | 완료(선생님 확인 12-18 21:10) | claude-web-162 |"

    with pytest.raises(ValueError):
        task_done.mark_done_line(homepage_md, "T404", "12-18 21:10")
    with pytest.raises(ValueError):
        task_done.mark_done_line(homepage_md, "T99", "12-18 21:10")
    with pytest.raises(ValueError):
        task_done.mark_done_line(myskills_md, "T100", "12-18 21:10")


def test_mark_done_preserves_bytes_crlf_and_teacher_working_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(task_done, "data_dir", lambda _skill: tmp_path / "data")
    remote, clone1, _clone2 = _init_remote_and_clones(tmp_path)

    # 선생님 작업 폴더는 다른 브랜치에 미커밋 수정 + 새 파일이 있는 상태
    _run_git(clone1, "checkout", "-b", "feature/wip")
    wip_tasks = clone1 / "docs" / "TASKS.md"
    wip_before = wip_tasks.read_bytes() + b"\r\n<!-- wip note -->\r\n"
    wip_tasks.write_bytes(wip_before)
    untracked = clone1 / "scratch.txt"
    untracked.write_text("keep me", encoding="utf-8")

    res = task_done.mark_done(clone1, ["T142", "T141", "T99"], "12-18 21:10", "docs/TASKS.md")
    assert res["error"] == ""
    assert res["done"] == ["T142", "T141"]
    assert set(res["skipped"]) == {"T99"}
    assert res["commit"]

    # 선생님 작업 폴더 상태 그대로 유지
    assert _run_git(clone1, "branch", "--show-current") == "feature/wip"
    assert wip_tasks.read_bytes() == wip_before
    assert untracked.read_text(encoding="utf-8") == "keep me"

    # 원격 main 확인: CRLF 유지, 다른 줄 바이트 그대로, 커밋 한 개에 두 번호
    remote_bytes = subprocess.run(
        ["git", "-C", str(remote), "show", "main:docs/TASKS.md"],
        capture_output=True, check=True,
    ).stdout
    assert b"\r\n" in remote_bytes
    lines = remote_bytes.split(b"\r\n")
    assert lines[0] == "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 상태 |".encode("utf-8")
    assert lines[2] == "| T141 | 첫째 작업 | a.html | 확인 | 완료(선생님 확인 12-18 21:10) |".encode("utf-8")
    assert lines[3] == "| T142 | 둘째 작업 | b.html | 확인 | 완료(선생님 확인 12-18 21:10) |".encode("utf-8")
    assert lines[4] == "| T143 | 셋째 작업 | c.html | 확인 | 열림 |".encode("utf-8")

    subj = _run_git(remote, "log", "-1", "--format=%s", "main")
    assert subj == "docs: T142·T141 완료 (선생님 확인, 크롬 프로필 매니저)"
    numstat = _run_git(remote, "diff", "--numstat", "main~1", "main")
    assert numstat.startswith("2\t2\t")

    # 임시 worktree 정리 확인
    assert _run_git(clone1, "worktree", "list", "--porcelain").count("worktree ") == 1
    assert not list((tmp_path / "data" / "worktrees").glob("mark-done-*"))


def test_mark_done_preserves_lf_and_auto_detects_tasks_path(tmp_path, monkeypatch):
    monkeypatch.setattr(task_done, "data_dir", lambda _skill: tmp_path / "data")
    lf_bytes = (
        "| 번호 | 할 일 | 고칠 파일 | 끝난 기준 | 등급·상태 |\n"
        "|---|---|---|---|---|\n"
        "| T10 | LF 테스트 | a.py | 됨 | P · 열림 |\n"
    ).encode("utf-8")
    remote, clone1, _clone2 = _init_remote_and_clones(tmp_path, tasks_rel="TASKS.md", initial_bytes=lf_bytes)
    res = task_done.mark_done(clone1, ["T10"], "12-18 21:15")
    assert res["error"] == "" and res["done"] == ["T10"]
    remote_bytes = subprocess.run(
        ["git", "-C", str(remote), "show", "main:TASKS.md"],
        capture_output=True, check=True,
    ).stdout
    assert b"\r\n" not in remote_bytes
    assert "| T10 | LF 테스트 | a.py | 됨 | P · 완료(선생님 확인 12-18 21:15) |\n".encode("utf-8") in remote_bytes


def test_mark_done_retry_on_push_conflict_other_and_same_line(tmp_path, monkeypatch):
    monkeypatch.setattr(task_done, "data_dir", lambda _skill: tmp_path / "data")
    remote, clone1, clone2 = _init_remote_and_clones(tmp_path)

    # 1) 첫 push 직전 다른 클론이 다른 줄(T143)을 고쳐 push → 처음 push 거절 → 재시도 후 둘 다 반영
    orig_git = task_done._git
    intercepted = {"done": False}

    def push_race_other(repo, *args, timeout=60):
        if args[:2] == ("push", "origin") and not intercepted["done"]:
            intercepted["done"] = True
            p = clone2 / "docs" / "TASKS.md"
            raw = p.read_bytes().replace(
                "| T143 | 셋째 작업 | c.html | 확인 | 열림 |".encode("utf-8"),
                "| T143 | 셋째 작업 | c.html | 확인 | 진행(codex) |".encode("utf-8"),
            )
            p.write_bytes(raw)
            _run_git(clone2, "add", "docs/TASKS.md")
            _run_git(clone2, "commit", "-m", "other line change")
            _run_git(clone2, "push", "origin", "main")
        return orig_git(repo, *args, timeout=timeout)

    monkeypatch.setattr(task_done, "_git", push_race_other)
    res = task_done.mark_done(clone1, ["T141"], "12-18 21:10", "docs/TASKS.md")
    assert res["error"] == "" and res["done"] == ["T141"] and intercepted["done"]

    remote_md = subprocess.run(
        ["git", "-C", str(remote), "show", "main:docs/TASKS.md"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    parsed = task_board.parse_tasks(remote_md)
    assert parsed["T141"]["status"] == "완료(선생님 확인 12-18 21:10)"
    assert parsed["T143"]["status"] == "진행(codex)"

    # 2) 첫 push 직전 다른 클론이 같은 줄(T142)을 이미 완료로 바꿔 push → T142 는 skipped, T143 만 올림
    _run_git(clone2, "pull", "--ff-only", "origin", "main")
    intercepted2 = {"done": False}

    def push_race_same(repo, *args, timeout=60):
        if args[:2] == ("push", "origin") and not intercepted2["done"]:
            intercepted2["done"] = True
            p = clone2 / "docs" / "TASKS.md"
            raw = p.read_bytes().replace(
                "| T142 | 둘째 작업 | b.html | 확인 | 선생님 |".encode("utf-8"),
                "| T142 | 둘째 작업 | b.html | 확인 | 완료(다른 사람) |".encode("utf-8"),
            )
            p.write_bytes(raw)
            _run_git(clone2, "add", "docs/TASKS.md")
            _run_git(clone2, "commit", "-m", "T142 done by other")
            _run_git(clone2, "push", "origin", "main")
        return orig_git(repo, *args, timeout=timeout)

    monkeypatch.setattr(task_done, "_git", push_race_same)
    res2 = task_done.mark_done(clone1, ["T142", "T143"], "12-18 21:20", "docs/TASKS.md")
    assert res2["error"] == ""
    assert res2["done"] == ["T143"]
    assert "T142" in res2["skipped"]
    assert not list((tmp_path / "data" / "worktrees").glob("mark-done-*"))


def test_mark_done_cleans_up_worktree_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(task_done, "data_dir", lambda _skill: tmp_path / "data")
    _remote, clone1, _clone2 = _init_remote_and_clones(tmp_path)

    orig_git = task_done._git

    def fail_push(repo, *args, timeout=60):
        if args[:2] == ("push", "origin"):
            return 1, "", "simulated push failure"
        return orig_git(repo, *args, timeout=timeout)

    monkeypatch.setattr(task_done, "_git", fail_push)
    res = task_done.mark_done(clone1, ["T141"], "12-18 21:10", "docs/TASKS.md", retries=2)
    assert res["done"] == [] and res["commit"] == "" and "simulated push failure" in res["error"]
    assert _run_git(clone1, "worktree", "list", "--porcelain").count("worktree ") == 1
    assert not list((tmp_path / "data" / "worktrees").glob("mark-done-*"))


def _make_ui_manager(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    pytest.importorskip("win32gui")
    from PySide6.QtWidgets import QApplication
    import chrome_profiles as cp

    app = QApplication.instance() or QApplication(sys.argv)
    monkeypatch.setattr(cp.diag_log, "log_path", lambda: tmp_path / "diagnostics" / "events.jsonl")
    monkeypatch.setattr(cp, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(cp, "PROFILE_LINKS", tmp_path / "profile_links.json")
    monkeypatch.setattr(cp.usage_pause, "store_path", lambda: tmp_path / "pauses.json")
    browser = cp.BROWSERS[0]
    monkeypatch.setattr(cp, "load_profiles", lambda: {
        "Profile 1": {"name": "계정1", "folder": "Profile 1", "browser": browser, "sid": "acct:a@example.com"},
        "Profile 2": {"name": "계정2", "folder": "Profile 2", "browser": browser, "sid": "acct:b@example.com"},
    })
    monkeypatch.setattr(cp, "chrome_windows", lambda: [])
    monkeypatch.setattr(cp, "browser_render_status", lambda: {})
    monkeypatch.setattr(cp.Manager, "register_hotkeys", lambda self: None)
    monkeypatch.setattr(cp.RepoStatusReader, "start", lambda self: None)
    monkeypatch.setattr(cp.Manager, "start_scan", lambda self: None)
    mgr = cp.Manager()
    for t in (mgr.scan_timer, mgr.monitor_timer, mgr.config_timer, mgr.watch_timer, mgr.code_timer):
        t.stop()
    return app, cp, mgr


def test_manager_task_tree_mark_done_menu_multi_section_and_click(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    pytest.importorskip("win32gui")
    from PySide6.QtCore import Qt, QSettings
    from PySide6.QtWidgets import QAbstractItemView, QApplication, QDialog, QMenu, QMessageBox, QTreeWidgetItem

    monkeypatch.setattr(task_done, "data_dir", lambda _skill: tmp_path / "data")
    remote, clone1, _clone2 = _init_remote_and_clones(tmp_path)

    settings = QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")
    settings.setValue("right_tab", 0)
    app, cp, mgr = _make_ui_manager(tmp_path, monkeypatch)
    logs = []
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logs.append((title, lines)))
    try:
        monkeypatch.setattr(mgr, "isVisible", lambda: True)
        assert mgr.task_tree.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection

        mgr.cfg["groups"] = [
            {"name": "홈페이지", "profiles": ["acct:a@example.com"]},
            {"name": "미연결", "profiles": ["acct:b@example.com"]},
        ]
        mgr.cfg["group_repos"] = {"홈페이지": str(clone1)}
        state = {
            "groups": [
                {
                    "name": "홈페이지",
                    "cards": [
                        {"key": "Profile 1", "hwnd": 0, "name": "163", "worker": "163", "kind": "idle", "work": {"doing": ""}},
                    ],
                },
                {"name": "미연결", "cards": []},
            ],
            "todo": [],
            "todos": [],
            "task_history": [
                {
                    "group": "홈페이지",
                    "older_done": 0,
                    "rows": [
                        {"id": "T143", "title": "셋째 작업", "status": "열림", "status_head": "열림", "done": False, "worker": "", "locked_by": []},
                        {"id": "T141", "title": "첫째 작업", "status": "선생님", "status_head": "선생님", "done": False, "worker": "", "locked_by": []},
                        {"id": "T142", "title": "둘째 작업", "status": "선생님", "status_head": "선생님", "done": False, "worker": "", "locked_by": []},
                        {"id": "T99", "title": "이미 끝남", "status": "완료", "status_head": "완료", "done": True,
                         "done_at": "2026-12-18", "worker": "163", "locked_by": []},
                    ],
                },
                {
                    "group": "미연결",
                    "older_done": 0,
                    "rows": [
                        {"id": "T1", "title": "연결 없음", "status": "열림", "status_head": "열림", "done": False, "worker": "", "locked_by": []},
                    ],
                },
            ],
        }
        monkeypatch.setattr(mgr, "dashboard_state", lambda: copy.deepcopy(state))
        mgr.right_tabs.setCurrentIndex(0)
        mgr.refresh_task_tabs()

        home = mgr.task_tree.topLevelItem(0)
        unlinked = mgr.task_tree.topLevelItem(1)
        open_t143 = home.child(0)
        teacher_sec = home.child(1)
        done_sec = home.child(2)

        # 클릭·펼침 기존 동작 유지 확인
        was_exp = teacher_sec.isExpanded()
        mgr.on_task_tree_click(teacher_sec, 0)
        assert teacher_sec.isExpanded() is (not was_exp)

        activated = []
        monkeypatch.setattr(mgr, "side_bar_activate", lambda row: activated.append(row))
        idle_sec = home.child(3)
        mgr.on_task_tree_click(idle_sec.child(0), 0)
        assert activated == [{"key": "Profile 1", "hwnd": 0}]

        # 연결 없는 그룹 · 완료 줄 · T 번호 없는 줄 → 메뉴 안 보임
        seen_actions: list[str] = []

        class InspectMenu(QMenu):
            def exec(self_menu, *_a, **_kw):
                seen_actions[:] = [a.text() for a in self_menu.actions()]
                return None

        monkeypatch.setattr(cp, "QMenu", InspectMenu)
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(unlinked.child(0)).center())
        assert not any("완료로 적기" in a for a in seen_actions)

        seen_actions.clear()
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(done_sec).center())
        assert seen_actions == []

        done_sec.setExpanded(True)
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(done_sec.child(0)).center())
        assert seen_actions == []

        # T 번호 없는 open 줄 추가 → 완료로 적기 메뉴 안 보임
        no_tid_item = QTreeWidgetItem(["자유 할 일 · ❗ 안 잡음"])
        no_tid_item.setData(0, Qt.ItemDataRole.UserRole, {"group": "홈페이지", "unassigned": True, "assign_key": "자유 할 일"})
        home.addChild(no_tid_item)
        seen_actions.clear()
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(no_tid_item).center())
        assert seen_actions == ["맡기기…", "🙋 할 일 없는 계정에게 시키기"]
        home.removeChild(no_tid_item)

        # 칸 줄 우클릭 → '✅ 이 칸 모두 완료로 적기…' → 체크 대화 상자 → 확인 창 → 뒤 실행 + 즉시 다시 읽기
        teacher_sec.setExpanded(True)
        asked = []
        monkeypatch.setattr(QMessageBox, "question", lambda _p, _t, body, *_a: (asked.append(body), QMessageBox.StandardButton.Yes)[1])

        refreshed_groups = []
        monkeypatch.setattr(mgr, "read_task_board", lambda g: refreshed_groups.append(g))

        orig_select_dlg = cp.MarkDoneSelectDialog

        class AutoPickDialog(orig_select_dlg):
            def exec(self_dlg):
                assert self_dlg.selected_tids() == ["T142", "T141"] or set(self_dlg.selected_tids()) == {"T141", "T142"}
                # T141 만 남기고 T142 는 체크 해제
                for i in range(self_dlg.list_widget.count()):
                    it = self_dlg.list_widget.item(i)
                    if it.data(Qt.ItemDataRole.UserRole) == "T142":
                        it.setCheckState(Qt.CheckState.Unchecked)
                return QDialog.DialogCode.Accepted

        monkeypatch.setattr(cp, "MarkDoneSelectDialog", AutoPickDialog)

        class TriggerSectionMenu(QMenu):
            def exec(self_menu, *_a, **_kw):
                for act in self_menu.actions():
                    if "이 칸 모두 완료로 적기" in act.text():
                        act.trigger()
                        return act
                return None

        monkeypatch.setattr(cp, "QMenu", TriggerSectionMenu)
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(teacher_sec).center())

        deadline = time.monotonic() + 15.0
        while (mgr.task_done_worker.busy or not refreshed_groups) and time.monotonic() < deadline:
            QApplication.processEvents()
            time.sleep(0.02)

        assert asked and "저장소 main 에 바로 올립니다" in asked[0] and "clone1" in asked[0] and "T141" in asked[0]
        assert refreshed_groups == ["홈페이지"]
        assert "T141 완료로 적음 (" in mgr.statusBar().currentMessage()
        assert any(title.startswith("완료로 적기") and any("T141" in ln for ln in lines) for title, lines in logs)

        # 여러 줄 고르기 우클릭 → T142 + T143 한 커밋으로
        t142_item = next(teacher_sec.child(i) for i in range(teacher_sec.childCount()) if "T142" in teacher_sec.child(i).text(0))
        open_t143.setSelected(True)
        t142_item.setSelected(True)
        asked.clear()
        refreshed_groups.clear()

        class TriggerRowMenu(QMenu):
            def exec(self_menu, *_a, **_kw):
                for act in self_menu.actions():
                    if act.text() == "✅ 완료로 적기…":
                        act.trigger()
                        return act
                return None

        monkeypatch.setattr(cp, "QMenu", TriggerRowMenu)
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(t142_item).center())

        deadline = time.monotonic() + 15.0
        while (mgr.task_done_worker.busy or not refreshed_groups) and time.monotonic() < deadline:
            QApplication.processEvents()
            time.sleep(0.02)

        assert refreshed_groups == ["홈페이지"]
        assert "T143·T142 완료로 적음 (" in mgr.statusBar().currentMessage() or "T142·T143 완료로 적음 (" in mgr.statusBar().currentMessage()

        # 확인 창에서 '아니오'를 누르면 실행하지 않음
        asked.clear()
        called_mark = []
        monkeypatch.setattr(QMessageBox, "question", lambda _p, _t, body, *_a: (asked.append(body), QMessageBox.StandardButton.No)[1])
        monkeypatch.setattr(mgr.task_done_worker, "start", lambda *a, **kw: called_mark.append(a))

        class TriggerRowNo(QMenu):
            def exec(self_menu, *_a, **_kw):
                for act in self_menu.actions():
                    if act.text() == "✅ 완료로 적기…":
                        act.trigger()
                        return act
                return None

        monkeypatch.setattr(cp, "QMenu", TriggerRowNo)
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(open_t143).center())
        assert asked and not called_mark

        # '🧪 합침·실제 확인만 n개' 모양 접힌 칸도 '✅ 이 칸 모두 완료로 적기…' 메뉴가 뜸
        merge_sec = QTreeWidgetItem(["🧪 합침·실제 확인만 1개"])
        merge_sec.setData(0, Qt.ItemDataRole.UserRole, {"section": "merge_done"})
        merge_sec.setData(0, Qt.ItemDataRole.UserRole + 1, "merge_done:홈페이지")
        merge_child = QTreeWidgetItem(["T150 · 합쳐진 일 · 12-18"])
        merge_child.setData(0, Qt.ItemDataRole.UserRole, {"key": "", "hwnd": 0})
        merge_sec.addChild(merge_child)
        home.addChild(merge_sec)
        seen_actions.clear()
        monkeypatch.setattr(cp, "QMenu", InspectMenu)
        mgr.on_task_tree_menu(mgr.task_tree.visualItemRect(merge_sec).center())
        assert seen_actions == ["✅ 이 칸 모두 완료로 적기…"]
        home.removeChild(merge_sec)

        remote_md = subprocess.run(
            ["git", "-C", str(remote), "show", "main:docs/TASKS.md"],
            capture_output=True, text=True, encoding="utf-8", check=True,
        ).stdout
        parsed = task_board.parse_tasks(remote_md)
        assert task_board.is_done(parsed["T141"]["status"])
        assert task_board.is_done(parsed["T142"]["status"])
        assert task_board.is_done(parsed["T143"]["status"])
    finally:
        mgr.close()
        if previous_tab is None:
            settings.remove("right_tab")
        else:
            settings.setValue("right_tab", previous_tab)


def test_mark_done_skips_task_whose_status_changed_since_seen(tmp_path, monkeypatch):
    """선생님이 본 상태(expected)와 지금 상태가 다르면(그사이 누가 잡음) 그 번호는 건너뛴다."""
    monkeypatch.setattr(task_done, "data_dir", lambda _skill: tmp_path / "data")
    remote, clone1, _clone2 = _init_remote_and_clones(tmp_path)
    expected = {"T141": "선생님", "T142": "진행(claude-web-164 12-18 20:00)"}   # T142 는 선생님이 본 뒤 바뀐 셈
    res = task_done.mark_done(clone1, ["T141", "T142"], "12-18 21:30", "docs/TASKS.md", expected=expected)
    assert res["error"] == "" and res["done"] == ["T141"]
    assert "T142" in res["skipped"] and "바뀜" in res["skipped"]["T142"]
    text = subprocess.run(["git", "-C", str(remote), "show", "main:docs/TASKS.md"],
                          capture_output=True, check=True).stdout.decode("utf-8")
    assert "| T142 | 둘째 작업 | b.html | 확인 | 선생님 |" in text
