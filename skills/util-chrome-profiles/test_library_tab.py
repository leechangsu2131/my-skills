"""담당·스킬 탭(ISSUE-254) — 프로젝트·스킬 보기, 찾기, 스킬 붙여 맡기기, 드라이브. 창·드라이브·보내기는 모두 대역, 이름은 지어낸 것."""
import copy
import threading
import time

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest

import chrome_profiles as cp
import inventory
import side_bar
import specialty as sp
from test_chrome_profiles_ui import _make_manager
from test_specialty import PID, TABLE

REAL_READ = sp.read_library
GROUPS = {"수업": ["Profile 1", "Profile 2"], "투자": ["Profile 3"]}


def _skill(repo, folder, name, what, category="수업·교사 도구", path="."):
    return {"id": f"{repo}/{folder}", "repo": repo, "path": path, "dir": f"skills/{folder}", "name": name,
            "what": what, "desc": what + " 긴 설명.", "category": category}


SKILLS = [_skill("my-skills", "teacher-quiz", "teacher-quiz", "퀴즈를 만든다"),
          _skill("my-skills", "classmanage-note", "classmanage-note", "관찰 기록", "학생 기록·평가"),
          _skill("other-repo", "util-clip", "util-clip", "영상 자르기", "공통 유틸")]


def _lib(skills=None):
    return {"repos": {}, "by_group": {"수업": ["my-skills"]}, "skills": copy.deepcopy(skills or SKILLS),
            "used": {"skills/teacher-quiz": [("가람", "12-20")]}}


def _cfg(m):
    m.cfg["project_ids"] = {
        "acct:a@example.com": {"수업 자료": "p1", "새 채팅": "p9"},
        "acct:b@example.com": {"보고서 작성": PID},
        "acct:away@example.com": {"먼 프로젝트": "p7"},
    }
    m.cfg["chat_history"] = {"acct:a@example.com": {
        "https://claude.ai/chat/c1": {"title": "수납장", "project": "수업 자료", "seen": "2026-12-24T12:37"}}}


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):
    settings = QSettings("MySkills", "ChromeProfilesManager")
    settings.remove("specialty_open")
    previous_tab = settings.value("right_tab")
    doc = tmp_path / "specialists.md"
    doc.write_text(TABLE, encoding="utf-8")
    monkeypatch.setattr(sp, "DOC", doc)
    monkeypatch.setattr(sp, "read_library", lambda *a: _lib())
    m = _make_manager(tmp_path, monkeypatch)
    _cfg(m)
    monkeypatch.setattr(m, "group_names", lambda: list(GROUPS))
    monkeypatch.setattr(m, "group_profile_keys", lambda g: list(GROUPS[g]))
    monkeypatch.setattr(m, "group_of", lambda k: next((g for g, ks in GROUPS.items() if k in ks), None))
    monkeypatch.setattr(m, "idle_accounts", lambda *a: [])
    monkeypatch.setattr(m, "launch_next", lambda: None)
    m.launch_queue.clear()
    m.specialty_tab.lib = _lib()
    m.specialty_tab.refresh()
    yield m
    m.windows.clear()
    m.close()
    settings.remove("specialty_open")
    if previous_tab is None:
        settings.remove("right_tab")
    else:
        settings.setValue("right_tab", previous_tab)


def _items(tab):
    stack = [tab.tree.topLevelItem(i) for i in range(tab.tree.topLevelItemCount())]
    while stack:
        item = stack.pop(0)
        yield item
        stack[:0] = [item.child(i) for i in range(item.childCount())]


def _find(tab, nid):
    return next(i for i in _items(tab) if i.data(0, sp.ROLE)["id"] == nid)


def _ids(tab):
    return [i.data(0, sp.ROLE)["id"] for i in _items(tab)]


def _top(tab):
    return [tab.tree.topLevelItem(i).text(0) for i in range(tab.tree.topLevelItemCount())]


def _wait(qapp, done):
    end = time.monotonic() + 5
    while not done() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)
    qapp.processEvents()
    assert done()


def test_three_sections_with_counts_and_folding(mgr):
    tab = mgr.specialty_tab
    assert _top(tab) == ["담당 일 3", "계정별 프로젝트 3", "스킬 3"]
    assert [tab.tree.topLevelItem(i).isExpanded() for i in range(3)] == [True, False, False]
    ids = _ids(tab)
    assert ids.index("g:수업") < ids.index("g:투자") < ids.index("away")
    assert "d:acct:a@example.com" in ids and _find(tab, "d:acct:a@example.com").text(0) == "대화 제목이 섞인 듯 1"
    assert "가람 12-20" in _find(tab, "k:my-skills/teacher-quiz").text(0)
    assert "저장소: my-skills" in _find(tab, "k:my-skills/teacher-quiz").toolTip(0)


@pytest.mark.parametrize("query, shown", [
    ("3D", "job:3D 모형"), ("수업 자료", "p:acct:a@example.com:p1"),
    ("퀴즈", "k:my-skills/teacher-quiz"), ("계정2", f"p:acct:b@example.com:{PID}")])
def test_search_expands_hits_and_restores_folding(mgr, query, shown):
    tab = mgr.specialty_tab
    _find(tab, "s:skill").setExpanded(True)
    before = [i.isExpanded() for i in (tab.tree.topLevelItem(n) for n in range(3))]
    tab.search.setText(query)
    item = _find(tab, shown)
    while item.parent():
        item = item.parent()
        assert item.isExpanded()
    tab.search.clear()
    assert [tab.tree.topLevelItem(n).isExpanded() for n in range(3)] == before == [True, False, True]
    assert QSettings("MySkills", "ChromeProfilesManager").value("specialty_open") == ["s:jobs", "s:skill"]


def test_search_with_nothing_says_so(mgr):
    mgr.specialty_tab.search.setText("없는말xyz")
    assert _top(mgr.specialty_tab) == ["'없는말xyz' 없음"]


def test_redraw_keeps_chosen_line(mgr):
    tab = mgr.specialty_tab
    tab.tree.setCurrentItem(_find(tab, "k:other-repo/util-clip"))
    mgr.windows[5] = {"key": "Profile 1"}   # 상태가 바뀌어 다시 그려짐
    tab.refresh()
    assert tab.current()["id"] == "k:other-repo/util-clip"


def test_skill_names_drop_prefix_but_tooltip_and_search_keep_it(mgr):
    tab = mgr.specialty_tab
    item = _find(tab, "k:my-skills/teacher-quiz")
    assert item.text(0).startswith("quiz — ") and item.toolTip(0).startswith("teacher-quiz\n")
    tab.search.setText("teacher-quiz")
    assert "k:my-skills/teacher-quiz" in _ids(tab)
    dialog = sp.AskDialog(tab, {})
    dialog.skill_search.setText("teacher-quiz")
    assert dialog.matches.item(0).text() == "quiz — 퀴즈를 만든다"
    assert "저장소: my-skills" in dialog.matches.item(0).toolTip()
    tab.search.clear()
    tab.lib = _lib(SKILLS[:2])   # 저장소가 하나면 풍선에 적지 않는다
    tab.refresh()
    assert "저장소" not in _find(tab, "k:my-skills/teacher-quiz").toolTip(0)


def test_search_starts_at_top_and_returns_to_old_place(qapp, mgr):
    tab = mgr.specialty_tab
    tab.lib = _lib([_skill("my-skills", f"util-s{i:02}", f"util-s{i:02}", "지어낸 설명", "공통 유틸") for i in range(60)])
    tab.opened = {"s:skill", "c:공통 유틸"}
    tab._loaded_at = time.monotonic()   # 탭을 열며 다시 읽어 지어낸 60줄이 바뀌지 않게
    mgr.right_tabs.setCurrentWidget(tab)
    mgr.show()
    tab.timer.stop()
    qapp.processEvents()
    tab.refresh()
    qapp.processEvents()
    bar = tab.tree.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    before = bar.value()
    assert before > 0
    tab.search.setText("지어낸")
    qapp.processEvents()
    assert bar.value() == 0
    bar.setValue(3)
    mgr.windows[5] = {"key": "Profile 1"}   # 찾는 중 다시 그려져도 자리 그대로
    tab.refresh()
    assert bar.value() == 3
    tab.search.setText("지어낸 설명")
    assert bar.value() == 0
    tab.search.clear()
    qapp.processEvents()
    assert bar.value() == before


def test_paused_account_cannot_be_chosen(mgr, monkeypatch):
    monkeypatch.setattr(mgr, "is_hard_pause", lambda k: k == "Profile 1")
    monkeypatch.setattr(mgr, "pause_text", lambda k, _n: "⏸ 14:00까지" if k == "Profile 1" else None)
    dialog = sp.AskDialog(mgr.specialty_tab, {})
    last = dialog.who.count() - 1
    assert dialog.who.itemData(last) == "Profile 1" and "⏸ 14:00까지" in dialog.who.itemText(last)
    assert not dialog.who.model().item(last).isEnabled() and dialog.key() != "Profile 1"


def _dialog(mgr, key, skill):
    dialog = sp.AskDialog(mgr.specialty_tab, {"key": key, "skills": [copy.deepcopy(skill)]})
    dialog.text.setPlainText("문제 열 개")
    return dialog


def test_same_repo_sends_words_only(mgr, monkeypatch):
    monkeypatch.setattr(inventory, "pack", lambda *a: pytest.fail("zip 을 만들면 안 됨"))
    dialog = _dialog(mgr, "Profile 1", SKILLS[0])
    assert dialog.preview.text().startswith("이렇게 붙습니다: 먼저 저장소의 `skills/teacher-quiz/SKILL.md`")
    dialog.try_send()
    assert dialog.result() and dialog.zips == []
    assert dialog.message().startswith("먼저 저장소의 `skills/teacher-quiz") and dialog.message().endswith("문제 열 개")


def test_student_record_skill_warns(mgr):
    assert _dialog(mgr, "Profile 1", SKILLS[1]).warning.text() == "학생 이름·기록은 글에 넣지 마세요"


def test_other_repo_skill_goes_as_zip_and_signal_after_send(mgr, qapp, monkeypatch):
    sent, signals = [], []
    monkeypatch.setattr(inventory, "pack", lambda s, folder: folder / "teacher-quiz.zip")
    monkeypatch.setattr(cp, "confirm_signal", lambda n, t, **k: signals.append(t))
    monkeypatch.setattr(cp, "prioritize_claude_hwnds", lambda h: h)

    def run_assign(*a, **k):
        sent.append((a, k))
        mgr._last_assign_ok = True
    monkeypatch.setattr(mgr, "run_assign", run_assign)

    def fake_exec(dialog):
        dialog.text.setPlainText("문제 열 개")
        dialog.try_send()
        _wait(qapp, lambda: dialog.result() or "프로젝트" in dialog.error.text())
        return dialog.result()
    monkeypatch.setattr(sp.AskDialog, "exec", fake_exec)
    mgr.windows[77] = {"key": "Profile 3"}   # '투자' 그룹은 연결한 저장소가 없음
    mgr.specialty_tab.ask({"key": "Profile 3", "skills": [copy.deepcopy(SKILLS[0])]})
    assert sent == []   # 프로젝트를 모르면 보내지 않음
    mgr.cfg["project_ids"]["acct:c@example.com"] = {"점검": "p3"}
    mgr.specialty_tab.ask({"key": "Profile 3", "skills": [copy.deepcopy(SKILLS[0])]})
    (_h, _g, title, _t, text, _s), kw = sent[-1]
    assert title == "문제 열 개" and text.startswith("붙인 `teacher-quiz.zip`")
    assert kw["files"][0].endswith("teacher-quiz.zip") and kw["project"] == "점검"
    assert signals[-1] == "스킬 붙여 맡김: teacher-quiz → 계정3"


def test_zip_failure_keeps_text_and_sends_nothing(mgr, qapp, monkeypatch):
    def fail(*_a):
        raise ValueError(inventory.NOT_PUSHED)
    monkeypatch.setattr(inventory, "pack", fail)
    dialog = _dialog(mgr, "Profile 2", SKILLS[2])
    dialog.try_send()
    _wait(qapp, lambda: dialog.send.isEnabled())
    assert inventory.NOT_PUSHED in dialog.error.text() and not dialog.result()
    assert dialog.text.toPlainText() == "문제 열 개"


def test_drive_button_says_when_no_drive_and_reports_counts(mgr, qapp, tmp_path, monkeypatch):
    tab, signals = mgr.specialty_tab, []
    monkeypatch.setattr(cp, "confirm_signal", lambda n, t, **k: signals.append(t))
    monkeypatch.setattr(inventory, "drive_folder", lambda: None)
    tab.export_drive()
    _wait(qapp, tab.drive_button.isEnabled)
    assert tab.note.text() == "구글 드라이브가 이 PC 에 연결돼 있지 않습니다" and not [x for x in signals if x.startswith("스킬")]
    monkeypatch.setattr(inventory, "drive_folder", lambda: tmp_path)
    monkeypatch.setattr(inventory, "export", lambda rows, folder, progress: {"new": 1, "same": 2, "failed": []})
    tab.export_drive()
    _wait(qapp, tab.drive_button.isEnabled)
    assert tab.note.text() == "스킬 3개 담음(새로 1 · 그대로 2)" and tab.drive_button.text() == "드라이브에 담기"
    assert [x for x in signals if x.startswith("스킬")] == ["스킬 드라이브에 담음: 새로 1 · 그대로 2"]


def test_skills_are_read_off_the_screen_thread(mgr, qapp, monkeypatch):
    seen, signals = [], []
    monkeypatch.setattr(sp, "read_library", REAL_READ)
    monkeypatch.setattr(cp, "confirm_signal", lambda n, t, **k: signals.append(t))
    monkeypatch.setattr(inventory, "skills", lambda repos: seen.append(threading.get_ident()) or copy.deepcopy(SKILLS))
    monkeypatch.setattr(sp, "read_sent", lambda: [])
    tab = mgr.specialty_tab
    tab.lib = None
    tab.refresh()
    assert seen == []
    tab.load_library()
    assert _find(tab, "loading").text(0) == "읽는 중…"
    _wait(qapp, lambda: tab.lib is not None)
    assert seen and seen[0] != threading.get_ident()
    assert any(t.startswith("담당·스킬 탭: 담당 ") and t.endswith("스킬 3") for t in signals)


def test_read_failure_shows_reason_and_retry(mgr, qapp, monkeypatch):
    def fail(*_a):
        raise RuntimeError("git 없음")
    monkeypatch.setattr(sp, "read_library", fail)
    tab = mgr.specialty_tab
    tab.lib = None
    tab.load_library()
    _wait(qapp, lambda: not tab._loading)
    assert "git 없음" in _find(tab, "retry").text(0)
    monkeypatch.setattr(sp, "read_library", lambda *a: _lib())
    tab.open_item(_find(tab, "retry"))
    _wait(qapp, lambda: tab.lib is not None)


def test_search_keys(mgr, monkeypatch):
    asked = []
    tab = mgr.specialty_tab
    monkeypatch.setattr(tab, "ask", asked.append)
    tab.search.setText("퀴즈")
    QTest.keyClick(tab.search, Qt.Key.Key_Down)
    assert tab.current()["kind"] == "skill"
    QTest.keyClick(tab.search, Qt.Key.Key_Return)
    assert asked[0]["skills"][0]["name"] == "teacher-quiz"
    QTest.keyClick(tab.search, Qt.Key.Key_Escape)
    assert tab.search.text() == ""


def test_open_project_and_account(mgr, monkeypatch):
    opened = []
    monkeypatch.setattr(mgr, "open_profiles", lambda keys, **k: opened.append(keys))
    tab = mgr.specialty_tab
    tab.open_item(_find(tab, f"p:acct:b@example.com:{PID}"))
    assert list(mgr.launch_queue) == [("Profile 2", f"https://claude.ai/project/{PID}", True)]
    tab.open_item(_find(tab, "a:acct:c@example.com"))
    assert opened == [["Profile 3"]]


def test_skill_menu(mgr):
    menu = mgr.specialty_tab.item_menu({"kind": "skill", "skill": SKILLS[0]})
    assert [a.text() for a in menu.actions()] == ["이 스킬로 새 일 맡기기…", "SKILL.md 열기", "파일로 만들기(다른 계정에 넣을 때)…"]


def test_hotkey_opens_search_and_is_listed(mgr, monkeypatch):
    assert cp.DEFAULT_HOTKEYS["library"] == "Ctrl+Alt+L" and cp.HOTKEY_IDS["library"] == 0xB035
    assert len(set(cp.HOTKEY_IDS.values())) == len(cp.HOTKEY_IDS) and cp.check_hotkeys(dict(cp.DEFAULT_HOTKEYS)) == []
    assert "Ctrl+Alt+L  담당·스킬 찾기" in side_bar.hotkey_sheet_lines(cp.DEFAULT_HOTKEYS)
    called = []
    monkeypatch.setattr(mgr, "show_manager", lambda: called.append("show"))
    monkeypatch.setattr(mgr.specialty_tab, "focus_search", lambda: called.append("focus"))
    mgr.on_hotkey(cp.HOTKEY_IDS["library"])
    assert called == ["show", "focus"] and mgr.right_tabs.currentWidget() is mgr.specialty_tab


def test_redraw_is_fast_with_real_sizes(qapp, tmp_path, monkeypatch):
    profiles = lambda b, _e: {f"Profile {i}": {"name": f"계정{i}", "folder": f"Profile {i}", "browser": b,
                                               "sid": f"acct:u{i}@example.com"} for i in range(47)}
    monkeypatch.setattr(sp, "read_library", lambda *a: _lib())
    m = _make_manager(tmp_path, monkeypatch, profiles=profiles)
    try:
        m.cfg["project_ids"] = {f"acct:u{i % 47}@example.com": {} for i in range(47)}
        for i in range(99):
            m.cfg["project_ids"][f"acct:u{i % 47}@example.com"][f"프로젝트 {i}"] = f"id{i}"
        tab = m.specialty_tab
        tab.lib = _lib([_skill("my-skills", f"util-s{i}", f"util-s{i}", "지어낸 설명", "공통 유틸") for i in range(88)])
        tab.opened = {"s:jobs", "s:proj", "s:skill", "c:공통 유틸"}
        took = []
        for _ in range(3):
            tab._sig = None
            start = time.perf_counter()
            tab.refresh()
            took.append(time.perf_counter() - start)
        assert _top(tab)[1:] == ["계정별 프로젝트 99", "스킬 88"]
        assert min(took) < 0.05, took
    finally:
        m.close()


def test_repo_paths_split_and_keep_only_git_folders(tmp_path):
    (tmp_path / "a" / ".git").mkdir(parents=True)
    (tmp_path / "b").mkdir()
    assert sp.repo_paths("b; a ;없음", tmp_path) == [tmp_path / "a"]


def test_short_first_sentence_is_joined():
    assert inventory._what("수업 비서. 수업을 녹음해 요약한다. 그 밖.") == "수업 비서. 수업을 녹음해 요약한다."
