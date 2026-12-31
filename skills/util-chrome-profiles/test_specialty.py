"""담당 탭(ISSUE-154) — 표 읽기·프로필과 프로젝트 찾기·열기·맡기기. 실제 창은 건드리지 않는다."""
import pytest

pytest.importorskip("PySide6")
import chrome_profiles as cp
import specialty as sp
from test_chrome_profiles_ui import _make_manager

TABLE = """# 제목
| 다른 | 표 |
|---|---|
| 1 | 2 |

| 일 | 담당 창 | 이어 갈 곳 | 특징 | 받은 뒤 |
|---|---|---|---|---|
| 3D 모형 | Chrome **계정1** | 대화 '수납장' · 프로젝트는 아직 없음([지침 초안](specialists/3d-printer.md)) | 치수 | x |
| 짧은 글 | **제미나이 웹**(전용 크롬 9223) | `gemini_web.py ask` | 매니저가 여는 창이 아님 | x |
| **공문** · 한글 | Edge **한멜** | 프로젝트 '한글 문서 작성'(따로 있는지 확인) | 품질 | x |
| 보고서 | Chrome **계정2** | 프로젝트 '보고서 작성' | hwpx | x |

끝
"""
PID = "01a156c2-8680-733b-a06f-37c156c36dc5"


def test_parse_reads_only_specialist_table():
    a, b, c = sp.parse(TABLE)   # 제미나이 웹 줄은 빠진다
    assert (a["job"], a["browser"], a["name"], a["project"], a["chat"], a["guide"]) == \
        ("3D 모형", "chrome", "계정1", "", "수납장", "specialists/3d-printer.md")
    assert (b["job"], b["browser"], b["name"], b["project"]) == ("공문 · 한글", "edge", "한멜", "한글 문서 작성")
    assert c["project"] == "보고서 작성"


def test_real_table_is_readable():
    rows = sp.load()
    assert len(rows) >= 3 and all(r["job"] and r["name"] and (r["project"] or r["chat"]) for r in rows)
    assert all((sp.DOC.parent / r["guide"]).is_file() for r in rows if r["guide"])


def test_find_key_exact_and_browser():
    profiles = {"P1": "185", "P2": "1850", "edge:P1": "Edge · 한멜", "P3": "한멜"}
    assert sp.find_key({"browser": "chrome", "name": "185"}, profiles) == "P1"
    assert sp.find_key({"browser": "edge", "name": "한멜"}, profiles) == "edge:P1"
    assert sp.find_key({"browser": "chrome", "name": "없음"}, profiles) is None
    assert sp.find_key({"browser": "chrome", "name": "185"}, {"A": "185", "B": "185"}) is None


REAL = {"Profile 1": "185 (kim185@example.com)", "Profile 2": "1850 (kim1850@example.com)",
        "edge:Profile 1": "Edge · 네이버 공문서", "edge:Profile 2": "Edge · 개인 (lee@example.com)",
        "edge:Profile 3": "Edge · 내 Chrome"}
SIDS = {"edge:acct:lee@example.com": "edge:Profile 2", "edge:acct:n@example.com": "edge:Profile 1"}


def _key(browser, name, project="", ids=None, profiles=REAL):
    return sp.find_key({"browser": browser, "name": name, "project": project}, profiles, ids or {}, SIDS.get)


def test_find_key_reads_real_profile_names():
    assert _key("chrome", "185") == "Profile 1"
    assert _key("edge", "네이버") == "edge:Profile 1"   # 낱말
    assert _key("edge", "개인") == "edge:Profile 2"     # 이메일을 뗀 이름
    assert _key("edge", "C") is None and _key("edge", "185") is None and _key("chrome", "네이버") is None
    assert _key("edge", "네이버", profiles={**REAL, "edge:Profile 4": "Edge · 네이버 사진"}) is None


def test_find_key_prefers_the_account_that_has_the_project():
    ids = {"edge:acct:lee@example.com": {"한글 문서 작성": "a"}, "acct:c@example.com": {"한글 문서 작성": "b"},
           "group:수업": {"한글 문서 작성": "c"}}
    assert _key("edge", "한멜", "한글 문서 작성", ids) == "edge:Profile 2"
    two = {**ids, "edge:acct:n@example.com": {"한글문서 작성": "d"}}
    assert _key("edge", "한멜", "한글 문서 작성", two) is None
    assert _key("edge", "네이버", "한글 문서 작성", two) == "edge:Profile 1"   # 여럿이면 이름으로
    away = {"edge:acct:away@example.com": {"보고서 작성": "a"}}
    assert _key("edge", "네이버", "보고서 작성", away) is None   # 주인이 이 PC 에 없음


def test_project_id_never_guesses():
    row = {"project": "보고서 작성"}
    assert sp.project_id(row, {"깃허브 관리": "a", "보고서작성": "b"}) == "b"
    assert sp.project_id(row, {"보고서 작성 옛것": "a"}) == ""
    assert sp.project_id(row, {"보고서 작성": "a", "보고서작성": "b"}) == ""
    assert sp.project_id({"project": ""}, {"": "a"}) == ""


def test_recent_chats_by_project_or_title():
    history = {"u1": {"title": "가", "project": "보고서 작성", "seen": "2026-12-01"},
               "u2": {"title": "나", "project": "보고서 작성", "seen": "2026-12-24"},
               "u3": {"title": "수납장", "project": "", "seen": "2026-12-20"}, "u4": "깨진 값"}
    assert [c["url"] for c in sp.recent_chats({"project": "보고서 작성", "chat": ""}, history)] == ["u2", "u1"]
    assert [c["url"] for c in sp.recent_chats({"project": "", "chat": "수납장"}, history)] == ["u3"]
    assert sp.recent_chats({"project": "", "chat": ""}, history) == []


@pytest.fixture
def mgr(qapp, tmp_path, monkeypatch):
    settings = cp.QSettings("MySkills", "ChromeProfilesManager")
    previous_tab = settings.value("right_tab")   # 선생님이 보던 탭을 시험이 바꾸지 않게
    doc = tmp_path / "specialists.md"
    doc.write_text(TABLE, encoding="utf-8")
    monkeypatch.setattr(sp, "DOC", doc)
    monkeypatch.setattr(sp, "read_library", lambda *a: {"repos": {}, "by_group": {}, "skills": [], "used": {}})
    settings.remove("specialty_open")
    m = _make_manager(tmp_path, monkeypatch)
    m.cfg["project_ids"] = {"acct:b@example.com": {"보고서 작성": PID, "깃허브": "x"}}
    m.cfg["chat_history"] = {"acct:a@example.com": {"https://claude.ai/chat/c1": {"title": "수납장", "seen": "2026-12-24T12:37"}}}
    monkeypatch.setattr(m, "launch_next", lambda: None)
    m.launch_queue.clear()
    yield m
    m.close()
    if previous_tab is None:
        settings.remove("right_tab")
    else:
        settings.setValue("right_tab", previous_tab)


def _job(tab, n):
    return tab.tree.topLevelItem(0).child(n)


def _pick(tab, n):
    tab.refresh()
    tab.tree.setCurrentItem(_job(tab, n))
    return tab.rows()[n]


def test_tab_is_last_and_shows_rows(mgr):
    assert [mgr.right_tabs.tabText(i) for i in range(mgr.right_tabs.count())] == ["작업", "할 일", "미리보기", "담당·스킬"]
    tab = mgr.specialty_tab
    tab.refresh()
    assert [_job(tab, i).text(2) for i in range(3)] == ["닫힘", "이 PC 에 없음", "닫힘"]
    assert _job(tab, 0).child(0).text(0) == "수납장"


def test_timer_only_while_shown(mgr, monkeypatch):
    monkeypatch.setattr(mgr, "isVisible", lambda: True)
    mgr.right_tabs.setCurrentIndex(3)
    assert mgr.specialty_tab.timer.isActive() and not mgr.task_view_timer.isActive()
    mgr.right_tabs.setCurrentIndex(2)
    assert not mgr.specialty_tab.timer.isActive()


def test_open_closed_window_goes_to_project(mgr):
    _pick(mgr.specialty_tab, 2)
    mgr.specialty_tab.open_selected()
    assert list(mgr.launch_queue) == [("Profile 2", f"https://claude.ai/project/{PID}", True)]


def test_open_window_already_there_or_new_tab(mgr, monkeypatch):
    mgr.windows[77] = {"key": "Profile 2"}
    monkeypatch.setattr(cp, "prioritize_claude_hwnds", lambda h: h)
    fronted, page = [], [f"claude.ai/project/{PID}"]
    monkeypatch.setattr(cp, "activate", lambda h: fronted.append(h))
    monkeypatch.setattr(cp, "page_url", lambda h: page[0])
    _pick(mgr.specialty_tab, 2)
    mgr.specialty_tab.open_selected()
    assert fronted == [77] and not mgr.launch_queue
    page[0] = "claude.ai/chat/other"
    mgr.specialty_tab.open_selected()
    assert list(mgr.launch_queue) == [("Profile 2", f"https://claude.ai/project/{PID}", False)]
    mgr.windows.clear()


def test_open_without_project_goes_to_last_chat(mgr, monkeypatch):
    opened = []
    monkeypatch.setattr(mgr, "open_chat_url", lambda key, url: opened.append((key, url)))
    _pick(mgr.specialty_tab, 0)
    mgr.specialty_tab.open_selected()
    assert opened == [("Profile 1", "https://claude.ai/chat/c1")]


def test_assign_uses_named_project(mgr, monkeypatch):
    mgr.windows[77] = {"key": "Profile 2"}
    monkeypatch.setattr(cp, "prioritize_claude_hwnds", lambda h: h)
    calls = []
    monkeypatch.setattr(mgr, "run_assign", lambda *a, **k: calls.append((a, k)))
    mgr.specialty_tab.assign(_pick(mgr.specialty_tab, 2), "결과 보고서 써 줘\n자세히", ["C:/a.hwpx"])
    (hwnd, _group, title, _t, text, send), kw = calls[0]
    assert (hwnd, title, text, send) == (77, "결과 보고서 써 줘", "결과 보고서 써 줘\n자세히", True)
    assert kw == {"project": "보고서 작성", "files": ["C:/a.hwpx"]}
    mgr.windows.clear()


def test_assign_closed_window_opens_then_waits_or_keeps_text(mgr, monkeypatch):
    later, waited, kept = [], [], []
    monkeypatch.setattr(sp.QTimer, "singleShot", lambda _ms, fn: later.append(fn))
    monkeypatch.setattr(cp, "prioritize_claude_hwnds", lambda h: h)
    monkeypatch.setattr(mgr, "wait_new_chat", lambda *a: waited.append(a))
    monkeypatch.setattr(mgr, "defer_assign_message", lambda *a: kept.append(a))
    row = _pick(mgr.specialty_tab, 2)
    mgr.specialty_tab.assign(row, "글", [])
    assert len(mgr.launch_queue) == 1
    later.pop()()
    assert not waited and len(later) == 1
    mgr.windows[88] = {"key": "Profile 2"}
    later.pop()()
    assert waited[0][0] == 88 and waited[0][4] == "보고서 작성"
    mgr.windows.clear()
    monkeypatch.setattr(sp.SpecialtyTab, "OPEN_WAIT", -1)
    mgr.specialty_tab.assign(row, "잃으면 안 되는 글", [])
    later.pop()()
    assert kept[0][2] == "잃으면 안 되는 글"


@pytest.mark.parametrize("n, paused", [(0, False), (1, False), (2, True)])
def test_assign_refuses_with_reason(mgr, monkeypatch, n, paused):
    said = []
    monkeypatch.setattr(sp.QMessageBox, "information", lambda *a: said.append(a[2]))
    monkeypatch.setattr(sp, "AskDialog", lambda *a: pytest.fail("묻지 말아야 함"))
    monkeypatch.setattr(mgr, "is_hard_pause", lambda _k: paused)
    _pick(mgr.specialty_tab, n)
    mgr.specialty_tab.assign_selected()
    assert len(said) == 1
