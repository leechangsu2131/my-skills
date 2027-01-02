"""작업반장 시험 — 가짜 현황판 상태만 쓴다. 진짜 매니저에 묻거나 보내지 않는다."""
import json
import re
from pathlib import Path
from datetime import datetime, timedelta

import pytest

import foreman as fm

URL_A = "https://claude.ai/chat/aaaa"
URL_B = "https://claude.ai/chat/bbbb"


@pytest.fixture(autouse=True)
def _screen_is_open(monkeypatch):
    """시험은 이 PC 화면이 잠겨 있어도 같은 결과여야 한다(ISSUE-077)."""
    monkeypatch.setattr(fm, "screen_locked", lambda: False)


def test_open_card_does_not_open_window_while_screen_locked(monkeypatch):
    calls = []
    monkeypatch.setattr(fm, "screen_locked", lambda: True)
    monkeypatch.setattr(fm, "call", lambda *a, **k: calls.append(a) or {})
    for hwnd in (0, 7):   # 닫힌 창도, 열렸지만 다른 대화를 보는 창도
        card, why = fm.open_card({"key": "Profile 1", "name": "164", "hwnd": hwnd, "chat_url": URL_B}, URL_A, force=True)
        assert card is None and "화면이 잠겨" in why
    assert calls == []
    here = {"key": "Profile 1", "name": "164", "hwnd": 7, "chat_url": URL_A}
    assert fm.open_card(here, URL_A) == (here, "")   # 이미 그 대화면 막지 않는다


def test_where_manager_off_uses_empty_state(monkeypatch):
    def off(*args, **kwargs):
        raise fm.ManagerOff("꺼짐")

    monkeypatch.setattr(fm, "call", off)
    assert fm.where_manager_state() == {}


def test_scene_note_matches_screen_work_without_false_positive_followups():
    alert = "⚠ 화면 일인데 「쓰는 장면」이 없음 — 표를 더하거나(양식 docs/templates/INTENT.md), 필요 없으면 글에 '쓰는 장면: 없음 — 까닭' 한 줄"
    assert fm.scene_note("학생 비밀번호 화면에 확인 칸을 추가해 주세요.") == alert
    assert fm.scene_note("화면에서 버튼을 누르면 안내를 보이게 고쳐 주세요. 쓰는 장면: 학생이 로그인") == ""
    assert fm.scene_note("로그인 화면의 버튼을 고쳐 주세요. 쓰는 장면: 없음 — 교사가 한 번만 씀") == ""
    assert fm.scene_note("화면에 버튼을 추가해 주세요. docs/intents/T210.md 에 장면을 적었습니다.") == ""
    assert fm.scene_note("T205 이어서. 화면 파일을 확인하고 합쳐 주세요.") == ""
    assert fm.scene_note("이전 일 이어받기 규칙대로 화면 변경을 마무리해 주세요.") == ""
    assert fm.scene_note("T207 배포 승인입니다. 시험 파일만 고치고 사이트에 반영합니다.") == ""
    assert fm.scene_note("다음 일로 T37(tools/claim_task.py 를 고치기)을 이어받아 주세요. 앞서 화면 확인을 했습니다.") == ""
    assert fm.scene_note("학생 작품 화면을 보고 떠 있는 부품 원인을 조사해 주세요.") == ""
    assert fm.scene_note("앞서 검토한 PR을 마저 끝내 주세요. 화면 동작 5가지를 확인해 주세요.") == ""
    assert fm.scene_note("T127 시험 전용 작업입니다. 화면 시험을 고쳐 주세요.") == ""
    assert fm.scene_note("학생용 사전 찾기 연습 페이지를 새로 만들고 메뉴에 카드를 추가해 주세요.") == alert
    assert fm.scene_note("T207 을 검토하고 합쳐 주세요. 시험 화면을 확인했습니다.") == ""
    assert fm.scene_note("docs/templates/INTENT.md 문장을 고쳐 주세요.") == ""
    assert fm.scene_note("") == ""
    # 진짜 글의 모양: 앞머리에 화면 말이 없고, 뒤에 배포·합치기·이어받기 안내가 붙어도 놓치지 않는다
    long = ("T209 학생 비밀번호 만들 때 두 번 입력·안내 (선생님 요청)." + "\n확인한 사실을 적습니다." * 20
            + "\n3. 「👁 보기」 단추로 쓴 것을 확인할 수 있게 합니다.\n서버는 배포하지 말고 합치지 마세요. 소진되면 이어받기 쉽게 저장합니다.")
    assert fm.scene_note(long) == alert
    assert fm.scene_note("PR #325 를 재검토해 주세요. 화면에 단추를 더한 고침입니다.") == ""


def test_scene_note_does_not_change_check_send_result():
    text = "로그인 화면에 확인 칸을 추가해 주세요."
    card = {"hwnd": 1, "chat_url": URL_A, "can_reply": True}
    draft = {"title": "T210", "text": text, "url": URL_A, "why": "화면 고치기"}
    assert fm.scene_note(text)
    assert fm.check_send(draft, card) == ""


@pytest.fixture(autouse=True)
def _own_plans_dir(tmp_path, monkeypatch):
    """시험이 이 PC 의 진짜 OneDrive 작전판을 읽지 않게(ISSUE-041)."""
    monkeypatch.setenv("UTIL_WORKER_FOREMAN__PLANS_DIR", str(tmp_path / "groups"))


def state():
    return {
        "groups": [
            {"name": "홈페이지", "cards": [
                {"key": "Profile 1", "name": "161", "kind": "run", "status": "답하는 중", "hwnd": 11, "open": True,
                 "chat_url": URL_A, "chat_title": "일하는 중"},
                {"key": "Profile 2", "name": "162", "kind": "ask", "kind_note": "질문으로 끝남", "status": "내 답 필요",
                 "hwnd": 12, "open": True, "chat_url": URL_B, "chat_title": "질문",
                 "work": {"doing": "T1 만들기", "blocked": "권한"}, "last": "어느 쪽이 좋을까요?",
                 "rec_label": "판단", "repo": "T1 브랜치 푸시됨"},
            ]},
            {"name": "투자", "repo": "invest-sheet", "cards": [
                {"key": "Profile 3", "name": "163", "kind": "idle", "open": False, "hwnd": 0,
                 "recent": {"url": "https://claude.ai/chat/cccc", "title": "옛 일", "status": "끝남", "seen": "2026-12-08T16:22"}},
                {"key": "Profile 5", "name": "165", "kind": "stopped", "kind_note": "03:20 풀림 · 닫을 때 작업 중 멈춤",
                 "open": False, "hwnd": 0, "closed": {"state": "interrupted", "label": "중단됨", "title": "손실한도", "at": "22:24"}},
                {"key": "Profile 6", "name": "166", "kind": "idle", "open": False, "hwnd": 0},
                {"key": "Profile 4", "name": "164", "kind": "done", "kind_note": "답이 끝남", "status": "끝남",
                 "hwnd": 14, "open": True, "chat_url": "https://claude.ai/chat/dddd", "chat_title": "끝"},
            ]},
        ],
        "todo": [{"text": "❓ 162: 질문으로 끝남"}],
        "log": [],
    }


def test_brief_is_by_group_open_in_detail_closed_in_one_line():
    text = fm.make_brief(state(), datetime(2026, 12, 9, 23, 0))
    home, invest = text.index("## 홈페이지"), text.index("## 투자")
    assert home < text.index("### ❓ 162") < text.index("### ⏳ 161") < invest   # 그룹 안은 살펴볼 차례
    assert "하는 일: T1 만들기 / 막힘: 권한" in text and "저장소 일지: T1 브랜치 푸시됨" in text
    assert "## 투자 — ⏸1 ✅2 ·1 · 저장소 invest-sheet" in text
    assert "- ⏸ 165 (닫힘) — 03:20 풀림 · 닫을 때 작업 중 멈춤 · 멈춘 대화 「손실한도」(22:24 중단됨)" in text
    assert "- ✅ 163 (닫힘) · 최근 「옛 일」 끝남 · 12-08 16:22 봄" in text   # 닫혀도 마지막 대화 상태로(ISSUE-007)
    assert "- · 기록 없음(닫힘): 166" in text


def test_done_uses_manager_work_done_and_prints_its_result(tmp_path, monkeypatch, capsys):
    fake = {"groups": [{"name": "투자", "cards": [{"key": "Profile 4", "name": "164", "sid": "acct:164", "group": "투자"}]}], "log": []}
    posts = []
    def call(method, path, body=None):
        if method == "POST":
            posts.append(body)
            return {}
        if posts: return {**fake, "log": [{"seq": 1, "text": "닫음 0개 / 안 닫음 1개 — 164: 답하는 중"}]}
        return fake
    monkeypatch.setattr(fm, "call", call)
    monkeypatch.setattr(fm.time, "sleep", lambda *_: None)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    fm.cmd_done(["164", "T40-1나", "--why", "검토 끝"])
    assert posts == [{"action": "work_done", "group": "투자", "number": "T40-1나", "only": "acct:164", "why": "검토 끝"}]
    assert capsys.readouterr().out.strip() == "닫음 0개 / 안 닫음 1개 — 164: 답하는 중"
    assert not (tmp_path / "work_done.json").exists()


def test_done_missing_account_is_explicit_and_handover_requires_same_branch(monkeypatch, capsys):
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: state())
    fm.cmd_done(["1427", "T40-1"])
    assert "안 닫음 — 1427: 그런 계정이 없음" in capsys.readouterr().out
    assert fm.task_ids("T118 homepage MR142 PR316") == {"T118"}
    assert fm._shared_work_number({"subject": "homepage T118", "text": "MR142 based on PR316"}) == "T118"
    assert fm._shared_work_number({"subject": "MP3 cleanup T77", "text": "MR142"}) == "T77"
    assert fm._shared_work_number({"subject": "T40-1가", "text": ""}, {"work_no": "T40-1나"}) == ""
    assert fm._shared_work_number({"subject": "T40-1가", "text": ""}, {"work_no": "T40-1가"}) == "T40-1가"
    assert fm._shared_work_number({"subject": "T40-1가", "text": ""}, {"hwnd": 0}) == "T40-1가"   # 닫힌 창은 카드에 번호가 없다


def test_done_manager_off_says_it_was_not_recorded(monkeypatch, capsys):
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: (_ for _ in ()).throw(fm.ManagerOff("매니저 꺼짐")))
    fm.cmd_done(["164", "T40-1"])
    assert "적지 못함 — 매니저 꺼짐" in capsys.readouterr().out


def _after_fake(monkeypatch, chains, reject=False):
    """매니저 `/api/state` 의 chains 모양 그대로(after 는 앞 계정 key) 걸고 빼는 가짜."""
    posts = []

    def call(method, path, body=None):
        if method == "GET":
            return {**state(), "chains": [dict(r) for r in chains]}
        posts.append(body)
        if reject:
            return {}
        if body["action"] == "chain_add":
            chains.append({"id": "c9", "after": body["key"], "after_name": "161", "to": "", "text": body["text"], "at": 1.0, "ready": False})
        else:
            chains[:] = [r for r in chains if r["id"] != body["id"]]
        return {}
    monkeypatch.setattr(fm, "call", call)
    monkeypatch.setattr(fm, "NEXT_WAIT_SECONDS", 0.0)
    return posts


def test_after_previews_then_adds_and_removes_only_with_go(monkeypatch, capsys):
    other = {"id": "c1", "after": "Profile 2", "after_name": "162", "to": "", "text": "남의 잇기", "at": 1.0, "ready": False}
    chains = [other]
    posts = _after_fake(monkeypatch, chains)
    fm.cmd_after(["161", "--text", "검토해 줘"])
    assert posts == [] and "미리보기" in capsys.readouterr().out
    fm.cmd_after(["161", "--text", "검토해 줘", "--go"])
    assert posts == [{"action": "chain_add", "key": "Profile 1", "text": "검토해 줘"}]
    assert "걸기 확인" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="이미"):
        fm.cmd_after(["161", "--text", "검토해 줘", "--go"])
    fm.cmd_after(["161"])
    out = capsys.readouterr().out
    assert "1개" in out and "남의 잇기" not in out
    fm.cmd_after(["161", "--remove", "1"])
    assert len(posts) == 1
    fm.cmd_after(["161", "--remove", "1", "--go"])
    assert posts[-1]["id"] == "c9" and chains == [other]


def test_after_reports_failure_and_old_manager(monkeypatch):
    _after_fake(monkeypatch, [], reject=True)
    with pytest.raises(SystemExit, match="확인 실패"):
        fm.cmd_after(["161", "--text", "검토해 줘", "--go"])
    monkeypatch.setattr(fm, "call", lambda *a, **k: state())
    with pytest.raises(SystemExit, match="아직 잇기를 모릅니다"):
        fm.cmd_after(["161"])


def test_drafts_added_once_only_for_cards_needing_answer():
    text, added = fm.add_drafts("", state())
    assert added == ["162", "163", "164"]   # 닫힌 ✅(163)도, 일하는 중·사용량 대기(165)·기록 없음은 칸 없음(ISSUE-027)
    again, added2 = fm.add_drafts(text, state())
    assert added2 == [] and again == text   # 같은 프로필·같은 대화 칸이 있으면 안 더함
    drafts = fm.parse_drafts(text)
    assert [d["key"] for d in drafts] == ["Profile 2", "Profile 3", "Profile 4"]
    assert all(not d["approved"] and not d["text"] for d in drafts)   # 자리 글은 빈 글로


@pytest.mark.parametrize("args", [["--help"], ["-h"], ["165", "--help"]])
def test_drafts_help_is_read_only(args, monkeypatch, capsys):
    monkeypatch.setattr(fm, "drafts_path", lambda: pytest.fail("help must not inspect the draft file"))
    monkeypatch.setattr(fm, "call", lambda *a, **k: pytest.fail("help must not read manager state"))

    fm.cmd_drafts(args)

    assert "사용법:" in capsys.readouterr().out


@pytest.mark.parametrize("args", [["--hepl"], ["--group"], ["--group", "-new"], ["--new"]])
def test_drafts_invalid_options_fail_before_read_or_write(args, monkeypatch):
    monkeypatch.setattr(fm, "drafts_path", lambda: pytest.fail("invalid options must not inspect the draft file"))
    monkeypatch.setattr(fm, "call", lambda *a, **k: pytest.fail("invalid options must not read manager state"))

    with pytest.raises(SystemExit):
        fm.cmd_drafts(args)


def filled(approve="x"):
    text, _ = fm.add_drafts("", state())
    first = text.index("## 162")
    sec = text[first:].replace("- 까닭: \n", "- 까닭: 묻는 말에 답\n", 1).replace(
        "- 승인: [ ]", f"- 승인: [{approve}]", 1).replace(fm.PLACEHOLDER, "1번으로 해 주세요.", 1)
    return text[:first] + sec


def test_parse_approved_and_mark_sent():
    d = fm.parse_drafts(filled())[0]
    assert d["approved"] and d["text"] == "1번으로 해 주세요." and d["url"] == URL_B
    sent = fm.mark_sent(filled(), d, "12-09 23:10 — 보냄")
    again = fm.parse_drafts(sent)
    assert again[0]["sent"] and not again[1]["sent"]   # 그 칸만
    assert "- 승인: [x]\n- 보냄: 12-09 23:10 — 보냄" in sent
    assert not fm.parse_drafts(filled(approve=" "))[0]["approved"]


@pytest.mark.parametrize("text, expected", [
    ("읽기 전용으로 우선순위를 정리해 줘서 고마워요. T97 경합 문제가 지금 가장 준비된 3D 후속 후보라는 점 확인했습니다. T121 제안 등록 여부는 선생님께 여쭤 둔 상태라, 답 전까지 파일이나 코드는 건드리지 말아 주세요.", True),
    ("확인했습니다. 선생님 답 전까지 파일·코드는 건드리지 말아 주세요.", True),
    ("고마워요!", True),
    ("…우선순위 1개를 추천해 주세요. … 끝에 [상태] 한 줄.", False),
    ("계속", False), ("다음", False),
    ("고마워요. 이제 T121 을 시작해 주세요.", False),
    ("T97 가지에서 이어서 하세요", False), ("왜 실패했나요?", False),
])
def test_no_ask(text, expected):
    assert fm.no_ask(text) is expected


def test_check_send_blocks_no_ask_unless_judged():
    d = {"text": "고마워요!", "url": URL_A, "why": ""}
    assert "ISSUE-046" in fm.check_send(d, {"hwnd": 1, "chat_url": URL_A})
    assert "ISSUE-046" not in fm.check_send(d, {"hwnd": 1, "chat_url": URL_A}, judged=True)


def test_assigned_count_excludes_readonly_and_no_ask():
    entries = [
        {"text": "T97 읽기만 조사해 주세요"},
        {"text": "고마워요! T97 확인했습니다"},
        {"text": "T121 을 시작해 주세요"},
        {"text": "새 채팅으로 새 업무를 맡아 주세요"},
    ]
    assert fm.assigned_count(entries) == 2


@pytest.mark.parametrize("assigned, body, expected", [
    (0, "", "⚠ [노는 작업자] 바퀴 끝에 쉬는 작업자 164, 165 "),
    (1, "", None),
    (0, "## 남은 일\n- 쉬게 둠: 164·165 — 3D 파일이 겹쳐 T97 합친 뒤에\n", None),   # 까닭이 있으면 통과(선생님 12-15)
    (0, "## 남은 일\n- 쉬게 둠: 164 — 맡길 만한 일 없음\n", "쉬는 작업자 165 인데"),     # 까닭 없는 사람만 경고
])
def test_cmd_check_warns_for_idle_workers_only_without_assignment(tmp_path, monkeypatch, capsys, assigned, body, expected):
    report = tmp_path / "홈페이지-20261215-0710.md"
    report.write_text("# 보고\n" + body, encoding="utf-8")
    monkeypatch.setattr(fm, "reports_dir", lambda: tmp_path)
    monkeypatch.setattr(fm, "drafts_path", lambda: tmp_path / "drafts.md")
    monkeypatch.setattr(fm, "notes_path", lambda: tmp_path / "notes.md")
    monkeypatch.setattr(fm, "knowhow_path", lambda _g: tmp_path / "knowhow.md")
    monkeypatch.setattr(fm, "sent_since", lambda _s: {})
    monkeypatch.setattr(fm, "sent_entries_since", lambda _s: ([{"name": "164", "time": "2026-12-15 07:00", "text": "T121 을 시작해 주세요"}] if assigned else []))
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: {"groups": [{"name": "홈페이지", "cards": [{"name": "164"}]}]})
    monkeypatch.setattr(fm, "_recent", lambda _s: {})
    monkeypatch.setattr(fm, "idle_section", lambda *_a: ["### 홈페이지 — 놀고 있는 2: 164, 165", "- 맡길 일 T9 [대기] 시험 고치기"])
    fm.cmd_check("홈페이지", report)
    output = capsys.readouterr().out
    assert (expected in output) if expected else "⚠ [노는 작업자]" not in output


def test_cmd_check_manager_exception_is_reported(tmp_path, monkeypatch, capsys):
    report = tmp_path / "홈페이지-20261215-0710.md"
    report.write_text("# 보고\n", encoding="utf-8")
    monkeypatch.setattr(fm, "reports_dir", lambda: tmp_path)
    monkeypatch.setattr(fm, "drafts_path", lambda: tmp_path / "drafts.md")
    monkeypatch.setattr(fm, "notes_path", lambda: tmp_path / "notes.md")
    monkeypatch.setattr(fm, "knowhow_path", lambda _g: tmp_path / "knowhow.md")
    monkeypatch.setattr(fm, "sent_since", lambda _s: {})
    monkeypatch.setattr(fm, "sent_entries_since", lambda _s: [])
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: (_ for _ in ()).throw(fm.ManagerOff("offline")))
    fm.cmd_check("홈페이지", report)
    assert "ℹ 현황판에 못 붙어 노는 작업자 검사는 건너뜀" in capsys.readouterr().out


@pytest.mark.parametrize("change, why", [
    (lambda c: c.update(chat_url=URL_A), "대화가 초안 때와 다름"),
    (lambda c: c.update(status="답하는 중"), "답하는 중"),
    (lambda c: c.update(hwnd=None), "창이 닫혀 있음"),
    (lambda c: c.update(can_reply=False), "답을 못 보낸다"),
])
def test_send_refuses_when_unsafe(change, why):
    d = fm.parse_drafts(filled())[0]
    card = fm.find_card(state(), "Profile 2")
    assert fm.check_send(d, card) == ""
    change(card)
    assert why in fm.check_send(d, card)
    assert "비어" in fm.check_send({**d, "text": ""}, fm.find_card(state(), "Profile 2"))


def test_find_card_by_name_worker_or_key():
    s = state()
    assert fm.find_card(s, "162")["key"] == "Profile 2"
    assert fm.find_card(s, "Profile 4")["name"] == "164"
    assert fm.find_card(s, "없음") is None


def test_find_card_matches_name_prefix_when_window_label_changes():
    s = {"groups": [{"cards": [{"key": "Profile 1427", "name": "1427 (claude-web-1427)", "worker": ""}]}]}
    assert fm.find_card(s, "1427")["key"] == "Profile 1427"
    assert fm.find_card(s, "claude-web-1427")["key"] == "Profile 1427"


def test_find_card_prefix_match_ambiguous_returns_none():
    s = {"groups": [{"cards": [
        {"key": "p1", "name": "1427 (claude-web-1427)"},
        {"key": "p2", "name": "1427 (claude-web-1427 extra)"},
    ]}]}
    assert fm.find_card(s, "1427") is None


def test_find_card_same_name_twice_prefers_open_window():
    s = {"groups": [{"cards": [{"key": "p1", "name": "163"}, {"key": "p1", "name": "163", "open": True, "hwnd": 7}]}]}
    assert fm.find_card(s, "163")["hwnd"] == 7
    assert fm.find_card(s, "163 (claude-web-163)")["hwnd"] == 7


def test_chat_uses_full_message_when_available(monkeypatch, capsys):
    monkeypatch.setattr(fm, "call", lambda *_a, **_kw: {"groups": [{"cards": [
        {"key": "p1", "name": "1427", "worker": "", "hwnd": 1, "open": True}
    ]}]} if _a[1] == "/api/state" else {"messages": [{"who": "Claude", "text": "short", "full": "complete list output"}]})
    monkeypatch.setattr(fm, "drafts_path", lambda: Path("missing-drafts"))
    fm.cmd_chat(["1427"])
    assert "complete list output" in capsys.readouterr().out


def test_manager_off_is_reported(tmp_path):
    with pytest.raises(fm.ManagerOff):
        fm.call("GET", "/api/state", info_path=tmp_path / "없음.json")


def test_drafts_for_named_closed_account_use_last_chat_and_send_says_open_first():
    text, added = fm.add_drafts("", state(), ["163"])
    assert added == ["163"]
    d = fm.parse_drafts(text)[0]
    assert d["url"] == "https://claude.ai/chat/cccc" and "창 닫힘(send 가 열고 보냄)" in text
    d["text"] = "다음 일 하세요"
    assert "open 163" in fm.check_send(d, fm.find_card(state(), "163"))


def test_open_refused_while_usage_waits():
    s = state()
    assert "03:20 풀림" in fm.open_blocker(fm.find_card(s, "165"))
    assert fm.open_blocker(fm.find_card(s, "165"), force=True) == ""
    assert fm.open_blocker(fm.find_card(s, "163")) == ""
    assert "사용량 대기" in fm.open_blocker({"pause": "⏸ 00:20까지 (1시간)"})
    assert fm.open_blocker({"pause": "⚠ 90% 사용 · 00:20 초기화"}) == ""   # 90% 경고는 멈춘 게 아님


def test_weekly_limit_days_ahead_is_waiting_and_not_soon():
    """주간 한도는 '내일 10:00 풀림'·'12/30 10:00 풀림' 으로 온다(util-chrome-profiles ISSUE-262)."""
    assert "(내일 10:00 풀림)" in fm.open_blocker({"kind_note": "내일 10:00 풀림 · 작업 중 멈춤"})
    assert "(12/30 10:00 풀림)" in fm.open_blocker({"kind_note": "12/30 10:00 풀림 · 작업 중 멈춤"})
    now = datetime(2026, 12, 26, 9, 30)
    assert fm._unlock_soon({"kind_note": "10:00 풀림"}, now)
    assert not fm._unlock_soon({"kind_note": "내일 10:00 풀림"}, now) and not fm._unlock_soon({"kind_note": "12/30 10:00 풀림"}, now)
    assert fm._unlock_soon({"kind_note": "내일 00:10 풀림"}, datetime(2026, 12, 26, 23, 40))


# ---------- 작전판 (ISSUE-004) ----------

def test_brief_shows_group_board_and_plan():
    s = state()
    s["groups"][1]["board"] = {"error": "", "counts": {"보고됨": 58, "대기": 6},
                               "open": [{"id": "P3", "status": "대기", "worker": "", "text": "margin_history 고치기"}]}
    text = fm.make_brief(s, datetime(2026, 12, 10), {"투자": "# 투자 작전판\n\n## 선생님에게 물을 것\n- 규칙 변경"})
    inv = text[text.index("## 투자"):]
    assert "- 작업표: 보고됨 58 · 대기 6" in inv and "  - P3 [대기] — margin_history 고치기" in inv
    assert "📋 작전판" in inv and "    - 규칙 변경" in inv
    assert "📋 작전판" not in text[:text.index("## 투자")]   # 작전판 없는 그룹엔 안 붙음


def test_last_round_report_carries_left_work_and_upper_answer(tmp_path, monkeypatch):
    """바퀴 보고의 '남은 일'·'상위 답'이 다음 brief 에 나온다 — 긴 프롬프트 없이 이어가게(ISSUE-010)."""
    monkeypatch.setenv("UTIL_WORKER_FOREMAN__PLANS_DIR", str(tmp_path))
    fm.cmd_report(["투자"])
    p = fm.latest_report("투자")
    assert p and p.parent == tmp_path / "reports"
    empty = fm.report_sections(p.read_text(encoding="utf-8"))
    assert empty == ["## 남은 일 (다음 바퀴가 이어서)", "## 상위 답 (선생님·Claude Code)"]   # 빈 '-' 줄은 안 보임
    text = p.read_text(encoding="utf-8").replace("## 남은 일 (다음 바퀴가 이어서)\n-", "## 남은 일 (다음 바퀴가 이어서)\n- T48 교사 화면 다시")
    text = text.replace("## 상위 답 (선생님·Claude Code)\n-", "## 상위 답 (선생님·Claude Code)\n- look 고침, 다시 보기")
    brief = fm.make_brief(state(), datetime(2026, 12, 10), {"투자": "# 투자 작전판"}, {"투자": (p, text)})
    inv = brief[brief.index("## 투자"):]
    assert "🔁 지난 바퀴 보고" in inv and "    - T48 교사 화면 다시" in inv and "    - look 고침, 다시 보기" in inv
    assert "보냄:" not in inv   # 한 일 절은 안 붙음


def test_group_knowhow_template_shown_in_brief_only_when_filled(tmp_path, monkeypatch, capsys):
    """그룹 요령(작업반장 몫 노하우)은 빈 틀이면 brief 에 안 붙고, 채운 줄만 절 제목과 함께 붙는다.
    바퀴 보고에는 '배운 것 → 옮긴 곳' 칸이 있다(ISSUE-018)."""
    monkeypatch.setenv("UTIL_WORKER_FOREMAN__PLANS_DIR", str(tmp_path))
    fm.cmd_knowhow(["투자"])
    path = tmp_path / "knowhow" / "투자.md"
    empty = path.read_text(encoding="utf-8")
    assert fm.knowhow_lines(empty) == []
    brief = fm.make_brief(state(), datetime(2026, 12, 10), {}, {}, {"투자": empty})
    assert "🧰" not in brief
    filled = empty.replace("## 저장소·명령 (경로, 쓸 파이썬, 푸시·로그인)\n-",
                           "## 저장소·명령 (경로, 쓸 파이썬, 푸시·로그인)\n- 스크립트는 Python313 으로 (→ 투자-20261210)")
    brief = fm.make_brief(state(), datetime(2026, 12, 10), {}, {}, {"투자": filled})
    inv = brief[brief.index("## 투자"):]
    assert "🧰 그룹 요령" in inv and "    ## 저장소·명령 (경로, 쓸 파이썬, 푸시·로그인)" in inv
    assert "    - 스크립트는 Python313 으로 (→ 투자-20261210)" in inv and "화면·대리 확인" not in inv   # 빈 절은 안 붙음
    fm.cmd_report(["투자"])
    assert "## 배운 것 → 옮긴 곳" in fm.latest_report("투자").read_text(encoding="utf-8")


def test_decision_appended_to_plan_section():
    plan = fm.PLAN_TEMPLATE.format(group="투자")
    once = fm.note_decision(plan, "- 12-10 은정: 분할 매도 → 답: 추천대로")
    twice = fm.note_decision(once, "- 12-10 171: Drive 에도 → 답: 네")
    sec = twice[twice.index("## 결정 기록"):]
    assert sec.splitlines()[1:3] == ["- 12-10 은정: 분할 매도 → 답: 추천대로", "- 12-10 171: Drive 에도 → 답: 네"]
    mid = fm.note_decision("## 결정 기록\n- a\n\n## 다른 절\n- b\n", "- c")
    assert mid == "## 결정 기록\n- a\n- c\n\n## 다른 절\n- b\n"   # 다음 절 앞에
    assert fm.note_decision("# 판", "- x").endswith("## 결정 기록\n- x\n")


def test_old_drafts_head_is_refreshed_and_why_parsed():
    old = "# 작업반장 답 초안\n\n> 옛 안내\n\n## 162\n- 까닭: 선생님 판단 — 추천 A\n- 승인: [ ]\n"
    new = fm.refresh_head(old)
    assert new.startswith(fm.DRAFTS_HEAD) and "옛 안내" not in new and "## 162" in new
    assert fm.parse_drafts(new)[0]["why"] == "선생님 판단 — 추천 A"


# ---------- 중간 관리자가 보냄 · 선생님 판단은 막음 (ISSUE-006) ----------

def test_teacher_judgment_draft_needs_judged_flag():
    d = fm.parse_drafts(filled())[0]
    card = fm.find_card(state(), "Profile 2")
    assert fm.check_send(d, card) == ""   # 중간 관리자가 스스로 판단한 칸은 그냥 보냄
    judged = {**d, "why": "선생님 판단 — 추천 A / 다른 안 B"}
    assert "선생님 판단" in fm.check_send(judged, card)
    assert fm.check_send(judged, card, judged=True) == ""


def test_brief_lists_commands_from_reply():
    s = state()
    s["groups"][0]["cards"][1]["commands"] = [{"cmd": "python x.py --gaps", "ok": True, "why": ""},
                                              {"cmd": "python y.py", "ok": False, "why": "저장소 밖"}]
    text = fm.make_brief(s, datetime(2026, 12, 10))
    assert "- 답에 있는 명령: `python x.py --gaps`" in text
    assert "- 답에 있는 명령: `python y.py` (매니저 허용 목록 밖: 저장소 밖)" in text


def test_only_one_group_for_now():
    """'우선 투자만'(ISSUE-006): --group 이면 그 그룹 카드·작업자의 할 일만."""
    s = state()
    s["todo"] = [{"text": "❓ 162: 질문", "who": "162"}, {"text": "❓ 164: 질문", "who": "164"},
                 {"text": "⚠ 투자: P3 — 두 곳에서 맡음", "who": ""}]
    inv = fm.only_groups(s, ["투자"])
    assert [g["name"] for g in inv["groups"]] == ["투자"]
    assert [t["text"] for t in inv["todo"]] == ["❓ 164: 질문", "⚠ 투자: P3 — 두 곳에서 맡음"]
    assert fm.only_groups(s, []) is s
    assert fm.group_args(["163", "--group", "투자", "--dry-run"]) == (["투자"], ["163", "--dry-run"])
    _, added = fm.add_drafts("", inv)
    assert added == ["163", "164"]   # 홈페이지 162 는 안 들어옴(닫힌 ✅ 163 은 투자라 들어옴)


# ---------- 대리 확인 look (ISSUE-008) — 9222 에 붙지 않는 부분만 ----------

def test_look_guards_write_buttons_and_login_redirect():
    import look as lk
    assert lk.is_write("제출하기") and lk.is_write("선택 삭제") and lk.is_write("🚀 수업방 열기 (HC302)")
    assert not lk.is_write("안 낸 사람 3명 ▾") and not lk.is_write("단원평가 배포 관리")
    with pytest.raises(ValueError, match="--write"):   # Chrome 에 붙기 전에 막힘
        lk.look("https://x/a.html", clicks=["선택 삭제"])
    for live in ("✅ 완전 배포", "시험 배포 · 오답노트 미배포", "🚀 수업방 열기 (HC302)", "알리기"):
        with pytest.raises(ValueError, match="안 누름"):   # 진짜 학생 화면이 바뀌는 단추는 --write 로도
            lk.look("https://x/a.html", clicks=[live], write=True)
    assert lk.host_warning("https://a.gitlab.io/classroom/teacher.html", "https://b.vercel.app/").startswith("로그인 뒤 다른 곳")
    assert lk.host_warning("https://b.vercel.app/t.html", "https://b.vercel.app/t.html") == ""
    sb = "https://x.supabase.co/auth/v1/authorize?provider=google&redirect_to=y"
    assert lk.with_select_account(sb) == sb + "&prompt=select_account"   # 9222 에 계정이 둘일 때 고르게
    assert lk.with_select_account(sb + "&prompt=consent") == sb + "&prompt=consent"
    assert json.dumps("1427") in lk.pick_account_js("1427")
    shown = lk.mask_names("1번\n● 가나다\n2번\n라마\n제출 17/19명 · 안 낸 사람 2명\n4번 가나다, 16번 라마바\n수학 2단원")
    assert shown == "1번\n○○\n2번\n○○\n제출 17/19명 · 안 낸 사람 2명\n4번 ○○, 16번 ○○\n수학 2단원"
    ls = {"profile": {"info_cache": {"Default": {"user_name": ""}, "Profile 3": {"user_name": "a1427@school.kr"}}}}
    assert lk.profile_of(ls, "1427") == "Profile 3" and lk.profile_of(ls, "0828") == ""   # 프로필을 바꿔 로그인한 계정
    assert json.dumps("안 낸") in lk.click_js("안 낸") and set(lk.DEVICES) == {"tablet", "phone", "desktop"}


# ---------- 닫힌 계정도 마지막 대화 상태로 (ISSUE-007) ----------

def test_closed_account_asking_ranks_first_and_gets_draft():
    """홈페이지 12-10: 닫힌 164·166·168 이 '내 답 필요'인데 '· 쉬는 중'으로 묻혔다."""
    s = state()
    s["groups"][0]["cards"].append({"key": "Profile 8", "name": "168", "kind": "idle", "open": False, "hwnd": 0,
                                    "recent": {"url": "https://claude.ai/chat/eeee", "title": "3D", "status": "내 답 필요",
                                               "seen": "2026-12-10T08:48"}})
    text = fm.make_brief(s, datetime(2026, 12, 10))
    home = text[text.index("## 홈페이지"):text.index("## 투자")]
    assert home.startswith("## 홈페이지 — ❓2 ⏳1")
    assert home.index("- ❓ 168 (닫힘)") < home.index("### ⏳ 161")
    _, added = fm.add_drafts("", s)
    assert added == ["162", "168", "163", "164"]   # 닫힌 ❓·✅ 는 저절로, 사용량 대기(165)는 이름을 줄 때만
    assert fm.kind_of({"kind": "idle", "hwnd": 0, "closed": {"title": "x"},
                       "recent": {"status": "내 답 필요"}}) == "idle"   # 소진 기록이 있으면 매니저 판단 그대로


def test_teacher_answers_in_chat_then_judge_sends_only_that(tmp_path, monkeypatch, capsys):
    """선생님 판단은 작업반장이 대화로 여쭙고, 답을 받으면 judge 가 그 칸만 승인·보냄(ISSUE-012)."""
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        "# 작업반장 답 초안\n\n## 165\n- 프로필: P18\n- 대화: https://claude.ai/chat/a\n"
        "- 까닭: 선생님 판단 — SQL 실행 승인. 추천: 승인\n- 승인: [ ]\n\n```글\n그대로 실행해 주세요.\n```\n\n"
        "## 167\n- 프로필: P20\n- 대화: https://claude.ai/chat/b\n- 까닭: 작전판 규칙\n- 승인: [ ]\n\n```글\n계속\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    fm.cmd_questions([])
    out = capsys.readouterr().out
    assert "1. 165 — SQL 실행 승인" in out and "167" not in out
    sent = []
    monkeypatch.setattr(fm, "cmd_send", lambda a: sent.append(a))
    with pytest.raises(SystemExit):
        fm.cmd_judge(["165"])   # 근거(--said) 없이는 안 보냄 — 총괄의 추천이 승인으로 읽힌 일(ISSUE-015)
    fm.cmd_judge(["165", "--said", "선생님: 0·1단계만", "--text", "0·1단계만 실행해 주세요."])
    text = drafts.read_text(encoding="utf-8")
    d165, d167 = fm.parse_drafts(text)
    assert d165["approved"] and d165["text"] == "0·1단계만 실행해 주세요." and not d167["approved"]
    assert d165["said"] == "선생님: 0·1단계만"
    assert sent == [["165", "--judged"]]
    with pytest.raises(SystemExit):
        fm.cmd_judge(["165", "--said", "선생님: 응"])   # 이미 승인 — 다시 안 함


def test_look_student_never_words_and_find_snippets():
    """학생 탭에서만 '선생님께 알리기'·'문제 알리기' 허용(교사 탭은 금지), --find 는 앞뒤 2줄+이름 가림."""
    import look as lk
    assert lk.is_never("이름 없이 선생님께 알리기", student=False)
    assert lk.is_never("문제 알리기", student=False)
    assert not lk.is_never("이름 없이 선생님께 알리기", student=True)
    assert not lk.is_never("문제 알리기", student=True)
    assert lk.is_never("반 전체 알리기", student=True)
    assert lk.is_never("완전 배포", student=True)
    assert lk.is_never("수업방 열기", student=True)
    full = "\n".join(["머리", "60번 홍길동", "국어 매체 수행평가", "수학 5단원", "꼬리"])
    matches = lk.find_snippets(full, ["국어 매체"])
    assert len(matches) == 1 and "국어 매체 수행평가" in matches[0][1]
    out = lk.report({"device": "tablet", "url": "https://x", "title": "t", "did": [], "warn": [],
                     "dialogs": [], "errs": [], "over": 0, "shot": "x.png", "text": "앞", "matches": matches})
    assert "60번 ○○" in out and "홍길동" not in out
    surr = lk.report({"device": "tablet", "url": "https://x", "title": "t", "did": [], "warn": [],
                      "dialogs": [], "errs": [], "over": 0, "shot": "x.png", "text": "앞\ud83d", "matches": []})
    assert surr.encode("utf-8") and "구글 교사 로그인" in lk.TEACHER_LOGINS


def test_send_unconfirmed_skips_mark_sent_and_decision(tmp_path, monkeypatch, capsys):
    """전송 결과를 확인하지 못하면 drafts.md '- 보냄:' 과 작전판 결정 기록을 남기지 않는다(ISSUE-019)."""
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        "# 작업반장 답 초안\n\n## 은정\n- 프로필: Profile 8\n- 대화: https://claude.ai/chat/a\n"
        "- 까닭: 선생님 판단 — 추천 A\n- 승인: " + fm.approved_mark() + "\n- 근거: 선생님: 응\n\n```글\n추천대로\n```\n",
        encoding="utf-8")
    plan = tmp_path / "투자.md"
    plan.write_text("# 투자 작전판\n\n## 결정 기록\n- 기존\n", encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    monkeypatch.setattr(fm, "read_plan", lambda _g: plan.read_text(encoding="utf-8"))
    monkeypatch.setattr(fm, "plan_path", lambda _g: plan)
    fake_state = {"groups": [{"name": "투자", "cards": [{"key": "Profile 8", "name": "은정", "group": "투자",
                                                        "hwnd": 123, "chat_url": "https://claude.ai/chat/a",
                                                        "status": "질문으로 끝남", "can_reply": True}]}], "log": []}
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: fake_state if m == "GET" else {"ok": True})
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "결과 확인 못 함(대기)")
    fm.cmd_send(["--judged"])
    out = capsys.readouterr().out
    assert "보냄 표시·결정 기록 보류" in out
    assert not fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]["sent"]
    assert "은정:" not in plan.read_text(encoding="utf-8")
    assert "결과 확인 못 함" in (tmp_path / "sent.log").read_text(encoding="utf-8")
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "✉ 은정 (x): 보내지 못했습니다 — 입력칸에 못 넣음")
    fm.cmd_send(["--judged"])
    assert not fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]["sent"]
    assert "은정:" not in plan.read_text(encoding="utf-8")


def _log_sent(folder, title, url, text, result="결과 확인 못 함(대기)"):
    with open(folder / "sent.log", "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M}] {title} {url}\n{text}\n→ {result}\n\n")


def test_repeat_guard_compares_whole_message(tmp_path, monkeypatch):
    """ISSUE-041: 빈 줄이 있는 글도 막고, 긴 글의 일부일 뿐인 짧은 글은 막지 않는다."""
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    long = "T2 를 해 주세요.\n\n→ 순서: 시험 먼저.\n\n끝에 [상태] 줄."
    _log_sent(tmp_path, "169", URL_B, long)
    _log_sent(tmp_path, "Edge · 개인", fm.NEW_CHAT, "이어서 계속 해 주세요", "✉ 보냄\n\n덧붙은 결과 줄")
    assert fm._recently_sent("169", long)
    assert fm._recently_sent("Edge · 개인", "이어서 계속 해 주세요")
    assert not fm._recently_sent("169", "T2 를 해 주세요.")
    assert not fm._recently_sent("Edge · 개인", "계속")
    assert not fm._recently_sent("Edge", "이어서 계속 해 주세요")   # 이름 앞부분만 같은 다른 작업자
    # 7일 막이(ISSUE-037)는 여러 문단 긴 지시에도 듣는다
    from datetime import timedelta
    two = "PC에서 읽기 전용으로 확인했습니다. 드라이브가 연결되어 있습니다.\n\n일지에 적고 끝에 [상태] 줄을 붙여 주세요."
    with open(tmp_path / "sent.log", "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now() - timedelta(hours=5):%Y-%m-%d %H:%M}] 170 {URL_B}\n{two}\n→ ✉ 보냄\n\n")
    assert fm._recently_sent("170", two)


def test_send_does_not_fall_back_to_older_draft(tmp_path, monkeypatch, capsys):
    """ISSUE-041: 맨 새 초안이 이미 보낸 글이면, 같은 작업자의 옛 초안을 대신 보내지 않는다."""
    block = "## 162\n- 프로필: Profile 2\n- 대화: {url}\n- 까닭: x\n- 승인: " + fm.approved_mark() + "\n\n```글\n{msg}\n```\n"
    drafts = tmp_path / "drafts.md"
    drafts.write_text("# 작업반장 답 초안\n\n" + block.format(url=URL_B, msg="옛 지시") + "\n"
                      + block.format(url=URL_B, msg="새 지시"), encoding="utf-8")
    _log_sent(tmp_path, "162", URL_B, "새 지시")
    posted = []
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: state() if m == "GET" else posted.append(body))
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "✉ 보냄")
    for args in ([], ["--dry-run"]):
        fm.cmd_send(args)
        out = capsys.readouterr().out
        assert posted == [] and "보낼 수 있음" not in out and "이미 하나" in out


def test_look_starts_9222_chrome_only_when_off(monkeypatch, tmp_path):
    """9222 Chrome 이 꺼져 있으면 look 이 정해 둔 폴더로 켠다 — 이미 켜져 있으면 안 띄움(ISSUE-020)."""
    import look as lk
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    launched = []
    monkeypatch.setattr(lk.subprocess, "Popen", lambda args, **kw: launched.append(args))
    monkeypatch.setattr(lk.time, "sleep", lambda s: None)
    monkeypatch.setattr(lk, "chrome_up", lambda http=lk.CDP_HTTP: True)
    assert lk.start_9222() and launched == []
    ups = iter([False, False, True])
    monkeypatch.setattr(lk, "chrome_up", lambda http=lk.CDP_HTTP: next(ups))
    assert lk.start_9222()
    assert "--remote-debugging-port=9222" in launched[0]
    assert f"--user-data-dir={tmp_path / 'my-skills' / 'chrome-9222'}" in launched[0]
    monkeypatch.setattr(lk, "chrome_up", lambda http=lk.CDP_HTTP: False)
    assert not lk.start_9222(timeout=0)


def test_upper_notes_unread_then_done(tmp_path, monkeypatch, capsys):
    """총괄 메모(ISSUE-022): note 로 남기면 inbox 에 안 읽음으로 보이고, --done 뒤엔 안 보인다."""
    monkeypatch.setenv("UTIL_WORKER_FOREMAN__PLANS_DIR", str(tmp_path))
    fm.cmd_note(["T49·T50 을 옵시디언 작업자에게"])
    fm.cmd_note(["둘째 말"])
    capsys.readouterr()
    fm.cmd_inbox([])
    out = capsys.readouterr().out
    assert "T49·T50 을 옵시디언 작업자에게" in out and "둘째 말" in out
    fm.cmd_inbox(["--done"])
    assert "2개" in capsys.readouterr().out
    fm.cmd_inbox([])
    assert "없음" in capsys.readouterr().out
    assert fm.notes_path().read_text(encoding="utf-8").count("— 읽음") == 2


def test_agy_log_reads_teacher_and_model_text_from_protobuf(tmp_path, monkeypatch):
    """Antigravity 대화 읽기(ISSUE-022): steps 표의 protobuf 에서 선생님 말(19,2)·답(20,1)·시각(5,1,1)."""
    import sqlite3
    import agy_log as al

    def varint(n):
        out = b""
        while True:
            b = n & 0x7F
            n >>= 7
            out += bytes([b | (0x80 if n else 0)])
            if not n:
                return out

    def ld(field, payload):
        return varint(field << 3 | 2) + varint(len(payload)) + payload

    def when(secs):
        return ld(5, ld(1, varint(1 << 3 | 0) + varint(secs)))

    user = when(1796943600) + ld(19, ld(2, "켰다".encode()))
    model = when(1796943660) + ld(20, ld(1, "확인했습니다".encode()))
    tool = when(1796943670) + ld(20, ld(7, json_args := b'{"CommandLine":"python foreman.py brief"}'))
    db = tmp_path / "conversations" / "abc.db"
    db.parent.mkdir()
    con = sqlite3.connect(db)
    con.execute("create table steps (idx integer, step_type integer, step_payload blob)")
    con.executemany("insert into steps values (?,?,?)", [(1, 14, user), (2, 15, model), (3, 15, tool), (4, 132, b"x")])
    con.commit()
    con.close()
    (tmp_path / "annotations").mkdir()
    (tmp_path / "annotations" / "abc.pbtxt").write_text('title:"Worker Foreman" last_user_view_time:{seconds:1}', encoding="utf-8")
    monkeypatch.setattr(al, "AGY", tmp_path)
    assert al.pick() == ("abc", "Worker Foreman")
    steps = al.read_steps(db, tools=True)
    assert [(s["who"], s["text"]) for s in steps] == [("선생님", "켰다"), ("작업반장", "확인했습니다"),
                                                     ("명령", "python foreman.py brief")]
    assert "🧑 선생님" in al.render(steps) and json_args


def test_send_opens_closed_worker_then_sends_but_not_while_usage_waits(tmp_path, monkeypatch, capsys):
    """닫힌 작업자도 send 가 매니저로 열고 그 대화로 옮긴 뒤 보낸다 — 사용량 대기면 열지 않는다(ISSUE-027)."""
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        "# 작업반장 답 초안\n\n## 163\n- 프로필: Profile 3\n- 대화: https://claude.ai/chat/cccc\n"
        "- 까닭: 작전판 다음 할 일\n- 승인: " + fm.approved_mark() + "\n\n```글\nT5 하세요\n```\n\n"
        "## 165\n- 프로필: Profile 5\n- 대화: https://claude.ai/chat/ffff\n"
        "- 까닭: 작전판 다음 할 일\n- 승인: " + fm.approved_mark() + "\n\n```글\n계속\n```\n", encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    s = state()
    posts = []

    def fake_call(method, path, body=None):
        if method == "POST":
            posts.append(body)
            card = fm.find_card(s, body["key"])
            for g in s["groups"]:
                for c in g["cards"]:
                    if c["key"] == card["key"] and body["action"] == "open":
                        c.update(hwnd=33, open=True, chat_url="https://claude.ai/chat/zzzz")
                    if c["key"] == card["key"] and body["action"] == "goto":
                        c.update(chat_url=body["url"])
            return {"ok": True}
        return s

    monkeypatch.setattr(fm, "call", fake_call)
    monkeypatch.setattr(fm.time, "sleep", lambda _x: None)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "✉ 163: 답을 보냈습니다")
    fm.cmd_send(["--dry-run"])
    out = capsys.readouterr().out
    assert "163: 창을 열고 보낼 수 있음" in out and "165: 안 보냄 — 창이 닫혀 있고 열지 않음 — 사용량 대기" in out
    assert posts == []
    fm.cmd_send([])
    assert [p["action"] for p in posts] == ["open", "goto", "reply"]
    assert posts[2]["hwnd"] == 33 and posts[2]["url"] == "https://claude.ai/chat/cccc" and posts[2]["text"] == "T5 하세요"
    d163, d165 = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    assert d163["sent"] and not d165["sent"]


def test_wait_returns_when_a_sent_worker_finishes_and_not_twice(tmp_path, monkeypatch, capsys):
    """한 바퀴 안에서 보내고 → 기다렸다 → 끝난 작업자를 알림. 이미 알린 답은 다시 안 알림(ISSUE-028)."""
    now = datetime.now()
    stamp = f"{now:%m-%d %H:%M}"
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        f"# 작업반장 답 초안\n\n## 162\n- 프로필: Profile 2\n- 대화: {URL_B}\n- 까닭: x\n- 승인: [x]\n- 보냄: {stamp} — ✉ 보냄\n\n```글\n해 주세요\n```\n\n"
        f"## 161\n- 프로필: Profile 1\n- 대화: {URL_A}\n- 까닭: x\n- 승인: [x]\n- 보냄: {stamp} — ✉ 보냄\n\n```글\n계속\n```\n"
        "\n## 164\n- 프로필: Profile 4\n- 대화: https://claude.ai/chat/dddd\n- 까닭: x\n- 승인: [x]\n- 보냄: 01-01 09:00 — 옛날\n\n```글\n옛 글\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    s = state()
    s["groups"][0]["cards"][1].update(status="답하는 중", kind="run")   # 162 는 보낸 뒤 일하는 중
    polls = {"n": 0}

    def fake_call(method, path, body=None):
        polls["n"] += 1
        if polls["n"] >= 3:   # 두 번째 읽기부터 162 가 질문으로 끝남
            s["groups"][0]["cards"][1].update(status="내 답 필요", kind="ask")
        return s

    monkeypatch.setattr(fm, "call", fake_call)
    monkeypatch.setattr(fm.time, "sleep", lambda _x: None)
    assert set(fm.recent_sent(drafts.read_text(encoding="utf-8"), now)) == {"Profile 2", "Profile 1"}   # 오래된 164 는 뺌
    fm.cmd_wait([])
    out = capsys.readouterr().out
    assert "## 끝난 작업자" in out and "❓ 162" in out and "drafts 162" in out
    assert "아직 일하는 중: 161" in out   # 161 은 여전히 답하는 중
    seen = json.loads((tmp_path / "wait_seen.json").read_text(encoding="utf-8"))
    assert seen == {"Profile 2": stamp}
    assert fm.wait_targets(fm.recent_sent(drafts.read_text(encoding="utf-8"), now), seen) == ["Profile 1"]   # 162 는 다시 안 알림


def test_wait_with_nothing_sent_says_finish_round(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fm, "drafts_path", lambda: tmp_path / "없음.md")
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    monkeypatch.setattr(fm, "call", lambda *a, **k: state())
    fm.cmd_wait([])
    assert "기다릴 작업자 없음" in capsys.readouterr().out


def test_new_chat_draft_is_sent_as_new_chat_and_idle_lists_free_workers_with_tasks(tmp_path, monkeypatch, capsys):
    """놀고 있는 작업자에게 새 대화로 일 맡기기(ISSUE-029): idle 이 맡길 일을 보이고, '새 채팅' 칸은 new_chat 으로 보냄."""
    s = state()
    s["groups"][1]["board"] = {"open": [
        {"id": "U7", "status": "대기", "worker": "", "text": "배당 기록 정리"},
        {"id": "U8", "status": "대기", "worker": "claude-web-170", "text": "남이 맡은 일"},
        {"id": "U9", "status": "검토 !33", "worker": "", "text": "MR 검토"}]}
    monkeypatch.setattr(fm, "plan_path", lambda g: tmp_path / ("투자.md" if g == "투자" else "없음.md"))
    (tmp_path / "투자.md").write_text("# 투자", encoding="utf-8")
    lines = fm.idle_section(s)
    assert lines[0].startswith("### 투자 — 놀고 있는 3: 163(닫힘), 166(닫힘), 164")   # 165(사용량 대기)는 빠짐
    assert any("맡길 일 U7" in l for l in lines) and not any("U8" in l for l in lines) and any("곁일(검토) U9" in l for l in lines)
    assert not any("홈페이지" in l for l in lines)   # 작전판 없는 그룹은 안 나옴
    text, added = fm.add_drafts("", s, ["164"], new=True)
    assert added == ["164"] and f"- 대화: {fm.NEW_CHAT}" in text and "- 제목: " in text
    again, added2 = fm.add_drafts(text, s, ["164"], new=True)
    assert added2 == []   # 안 보낸 새 채팅 칸이 있으면 또 안 만듦
    drafts = tmp_path / "drafts.md"
    drafts.write_text(text.replace("- 제목: \n", "- 제목: U7 배당 기록\n").replace("- 새 대화인 까닭: (", "- 새 대화인 까닭: 다른 일 (").replace("- 승인: [ ]", "- 승인: " + fm.approved_mark() + "")
                      .replace(fm.PLACEHOLDER, "U7 배당 기록 정리를 맡아 주세요."), encoding="utf-8")
    d = fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]
    assert d["subject"] == "U7 배당 기록" and fm.check_send(d, fm.find_card(s, "164")) == ""   # 대화 주소 비교 안 함
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    posts = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: posts.append(body) or {"ok": True} if m == "POST" else s)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "📌 164: 'U7 배당 기록' 첫 메시지를 보냈습니다 — …")
    fm.cmd_send([])
    assert posts == [{"action": "new_chat", "key": "Profile 4", "hwnd": 14,
                      "text": f"U7 배당 기록 정리를 맡아 주세요.\n\n{fm.TEACHER_CHECK_ASK}",
                      "title": "U7 배당 기록"}]
    assert fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]["sent"]


def test_check_report_flags_deferred_work_and_unmoved_knowhow():
    """ISSUE-032: 총괄이 메모로 짚던 것을 작업반장이 바퀴 끝에 스스로 거르게."""
    from datetime import datetime
    import foreman as fm
    text = """# 투자 바퀴 보고
## 한 일
- 보냄: 169
## 선생님 판단 (drafts.md 에 추천안 있음)
- `은정`: 외부 관점 규칙
## 선생님 체크리스트 (흉내로 못 보는 것만)
- [ ] invest-sheet PC 실행 확인: 분위기 수집 명령 따라 해 보기
- [ ] 도장 실물 시험 출력
## 도구 문제 (작은 것은)
- 170 이 20분 넘게 응답 멈춤 상태 — 보고만
- 168 --new 실패
## 배운 것 → 옮긴 곳 (명령이)
- 없음
## 남은 일 (다음 바퀴가)
- P9(--spy PC 실행) 작업반장 PC 확인
- 165·163 (11:40 사용량 풀림) 다음 바퀴 확인
## 상위 답 (선생님·Claude Code)
-
"""
    since = datetime(2026, 12, 12, 6, 20)
    out = fm.check_report(text, since, None, None, [{"title": "은정", "why": "작업 지시"}], unread=1,
                          prev_answers=["- 선생님 결정: 169 넣는다"])
    joined = "\n".join(out)
    assert "총괄 메모 1개" in joined
    assert "P9" in joined and "170" in joined                 # 미룬 일·보고만
    assert "11:40 사용량" not in joined                       # 사용량 대기는 정당
    assert "분위기 수집" in joined and "실물 시험 출력" not in joined   # 체크리스트: 명령은 직접, 실물만 남김
    assert "'없음'인데 도구 문제에 실패" in joined
    assert "`은정` 에 맞는 drafts 칸" in joined
    # ISSUE-049: 보고 줄 앞이 작업자 이름이 아니어도 그 낱말이 '선생님 판단' 칸 까닭에 있으면 통과
    t101 = "## 선생님 판단 (x)\n- T101 D-10: ① 명단 대조 없음 ② 일치(추천)\n"
    drafts = [{"title": "167", "why": "선생님 판단: T101 D-10 입장 기준: ① … 추천: ②"}]
    assert not [x for x in fm.check_report(t101, since, None, None, drafts) if "선생님 판단" in x]
    assert fm.judge_question(drafts[0]["why"]).startswith("T101 D-10 입장 기준")
    assert fm.judge_question("선생님 판단 — 추천 A / 다른 안 B") == "추천 A / 다른 안 B"
    assert fm.judge_question("선생님 판단(12-15) — SQL 실행") == "SQL 실행"
    assert "169 넣는다" in joined
    moved = text.replace("- 없음\n## 남은", "- 3d 요령 → `knowhow 투자`\n## 남은")
    assert any("그룹 요령에 옮겼다고" in x for x in fm.check_report(moved, since, datetime(2026, 12, 11), None, []))
    assert not any("그룹 요령에 옮겼다고" in x for x in fm.check_report(moved, since, datetime(2026, 12, 12, 6, 50), None, []))
    clean = "## 남은 일 (x)\n- 162 결과 확인 (일하는 중)\n## 선생님 체크리스트 (x)\n- 없음\n"
    assert not [x for x in fm.check_report(clean, since, None, None, []) if x.startswith("⚠")]


def test_principles_come_from_skill_md():
    """ISSUE-033: 원칙은 SKILL.md 한 곳에서 읽어 brief 맨 위에."""
    import foreman as fm
    text = fm.principles()
    assert text.startswith("## 작업반장 원칙") and "병목은 선생님의 판단" in text and "## 작업반장의 역할" not in text


def test_new_chat_needs_reason():
    """ISSUE-034: 새 대화로 보낼 때는 까닭이 있어야 — 앞 대화 맥락이 필요한 후속까지 새 대화로 열지 않게."""
    import foreman as fm
    card = {"hwnd": 1, "chat_url": "https://claude.ai/chat/a", "status": "끝남", "can_reply": False}
    base = {"why": "다음 일", "text": "해 주세요", "url": fm.NEW_CHAT}
    assert "새 대화인 까닭" in fm.check_send({**base, "new_why": ""}, card)
    assert "새 대화인 까닭" in fm.check_send({**base, "new_why": "(앞 대화와 다른 일 / …)"}, card)
    assert fm.check_send({**base, "new_why": "T55 끝남, 다른 목표의 일"}, card) == ""
    block = fm.draft_block({"name": "162", "key": "P12", "kind": "done", "hwnd": 1}, new=True)
    d = fm.parse_drafts(block)[0]
    assert d["url"] == fm.NEW_CHAT and d["new_why"].startswith("(")


def test_teacher_decision_never_goes_to_new_chat():
    import foreman as fm
    card = {"hwnd": 1, "chat_url": "https://claude.ai/chat/a", "status": "끝남"}
    d = {"why": "선생님 결정(12-12) — 외부 관점 한 줄 추가", "text": "추가해 주세요", "url": fm.NEW_CHAT, "new_why": "다른 일"}
    assert "질문이 나온 대화" in fm.check_send(d, card)


def test_stopped_card_allows_unblocked_send_and_new_chat():
    """ISSUE-035: kind=stopped(사용량 아님)는 status 가 '보낸 뒤 대기'·'답하는 중'으로 남아도 reply(can_reply=True)와 --new 를 막지 않는다."""
    import foreman as fm
    stalled = {"hwnd": 1, "chat_url": URL_B, "kind": "stopped", "status": "답하는 중", "pause": "", "can_reply": False}
    waiting = {"hwnd": 1, "chat_url": URL_B, "kind": "stopped", "status": "보낸 뒤 대기", "pause": "", "can_reply": True}
    paused = {**waiting, "pause": "⏸ 20:50까지"}
    reply = {"why": "계속", "text": "계속", "url": URL_B}
    new_d = {"why": "응답 멈춤으로 새 대화 재시작", "text": "이어서 해 주세요", "url": fm.NEW_CHAT, "new_why": "기존 대화가 can_reply=False 로 멈춤"}
    assert fm.check_send(reply, waiting) == ""
    assert "답하는 중" in fm.check_send(reply, stalled)
    assert fm.check_send(new_d, stalled) == ""
    assert "사용량 대기" in fm.check_send(reply, paused)   # ISSUE-036: 사용량 대기가 먼저


def test_send_guards_quota_and_repeat(monkeypatch, tmp_path):
    """ISSUE-036: 열린 창이라도 사용량 대기면 안 보내고, 3시간 안 같은 글(확인 못 함 포함)은 다시 안 보낸다."""
    import foreman as fm
    open_paused = {"hwnd": 1, "chat_url": URL_B, "kind": "idle", "status": "끝남", "pause": "", "can_reply": True,
                   "kind_note": "21:50 풀림 — 사용량"}
    assert "사용량 대기" in fm.check_send({"why": "계속", "text": "T2 진행해 주세요", "url": URL_B}, open_paused)
    monkeypatch.setattr(fm, "data_dir", lambda skill: tmp_path)
    from datetime import datetime, timedelta
    (tmp_path / "sent.log").write_text(f"[{datetime.now():%Y-%m-%d %H:%M}] Edge · 개인 {URL_B}\nT2 진행\n→ 확인 못 함\n\n", encoding="utf-8")
    assert fm._recently_sent("Edge · 개인", "T2 진행")
    assert not fm._recently_sent("Edge · 개인", "다른 일")
    assert not fm._recently_sent("169", "T2 진행")
    # ISSUE-037: 긴 지시는 drafts '보냄' 줄이 지워져도 7일 동안 다시 안 나감, 짧은 '계속'은 3시간만
    long_msg = "PC에서 읽기 전용으로 확인했습니다. G: 드라이브가 연결되어 있고 README.md 가 있습니다. 일지에 적어 주세요."
    (tmp_path / "sent.log").write_text(f"[2000-01-01 00:00] 170 {URL_B}\n계속\n→ ✉\n\n"
                                       f"[{(datetime.now() - timedelta(hours=5)):%Y-%m-%d %H:%M}] 170 {URL_B}\n계속\n→ ✉\n\n"
                                       f"[{(datetime.now() - timedelta(hours=5)):%Y-%m-%d %H:%M}] 170 {URL_B}\n{long_msg}\n→ ✉\n\n", encoding="utf-8")
    assert fm._recently_sent("170", long_msg)
    assert not fm._recently_sent("170", "계속")
    d = {"title": "170", "approved": True, "sent": "", "text": long_msg}
    assert fm.unmarked_sent([d]) and "보냄" in fm.unmarked_sent([d])[0]
    assert not fm.unmarked_sent([dict(d, sent="12-13 04:55 — ✉")])
    # ISSUE-108: 매니저가 글을 넣기 전에 멈춘 실패(새 탭·복원 작은 창 등)는 보낸 것으로 안 셈 — 같은 작업자에게 다시 send
    (tmp_path / "sent.log").write_text(
        f"[{datetime.now():%Y-%m-%d %H:%M}] 164 new\n{long_msg}\n→ 📌 164: 'T122' 맡기지 못함 — claude.ai 로 못 감 — "
        "주소창 조작 실패, 로그인 문제 아님 · 글은 안 넣음, 잠시 뒤 다시\n\n", encoding="utf-8")
    assert not fm._recently_sent("164", long_msg)


def test_check_sent_claims():
    """ISSUE-038: 보고 '한 일'의 '보냄:' 주장을 sent 결과(맞음·없음·실패)와 대조한다."""
    import foreman as fm
    sent = {"170": True, "Edge · 개인": True, "169": False, "다른그룹": True}
    report = (
        "# 투자 바퀴 보고\n"
        "## 한 일\n"
        "- 보냄: 170(T7 PC 확인, 커밋), Edge · 개인(새 채팅), 172(보고만?), 169(재지시)\n"
        "## 남은 일\n- 없음\n"
    )
    warns = fm.check_sent_claims(report, sent)
    assert len(warns) == 2
    assert "172" in warns[0] and "sent.log 에 없음" in warns[0]
    assert "169" in warns[1] and "실패·확인 못 함" in warns[1]
    assert not any("170" in w or "Edge · 개인" in w or "다른그룹" in w for w in warns)

    assert fm.check_sent_claims("## 한 일\n- 보냄: 없음\n", sent) == []
    assert fm.check_sent_claims("## 한 일\n- 저장소에 적은 것: TASKS 정리\n", sent) == []


def test_sent_since_and_cmd_check(monkeypatch, tmp_path, capsys):
    """ISSUE-038: sent.log 블록(다중 줄·빈칸 포함 이름·성공/실패/시각) 파싱과 cmd_check 합치기."""
    from datetime import timedelta
    import foreman as fm
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    monkeypatch.setenv("UTIL_WORKER_FOREMAN__PLANS_DIR", str(tmp_path))
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: {"groups": []})
    monkeypatch.setattr(fm, "idle_section", lambda *_a: [])
    assert fm.sent_since(None) == {}

    now = datetime.now()
    t_old = now - timedelta(hours=5)
    t_since = now - timedelta(hours=2)
    t_in = now - timedelta(hours=1)
    log_text = (
        f"[{t_old:%Y-%m-%d %H:%M}] 160 {URL_A}\n옛 지시\n→ ✉ 160: 답을 보냈습니다\n\n"
        f"[{t_in:%Y-%m-%d %H:%M}] 170 {URL_B}\n첫 줄\n\n둘째 줄\n→ ✉ 170 (t): 답을 보냈습니다\n\n"
        f"[{t_in:%Y-%m-%d %H:%M}] Edge · 개인 {fm.NEW_CHAT}\n새 대화\n→ ✉ 첫 메시지를 보냈습니다\n\n"
        f"[{t_in:%Y-%m-%d %H:%M}] 169 {URL_A}\n지시\n→ 확인 못 함\n\n"
        f"[{t_in:%Y-%m-%d %H:%M}] 168 {URL_A}\n지시\n→ ✉ 168 (t): 보내지 못했습니다\n\n"
        f"[{t_in:%Y-%m-%d %H:%M}] 171 {URL_A}\n첫 시도\n→ 확인 못 함\n\n"
        f"[{t_in:%Y-%m-%d %H:%M}] 171 {URL_A}\n둘째 시도\n→ ✉ 171 (t): 답을 보냈습니다\n\n"
    )
    (tmp_path / "sent.log").write_text(log_text, encoding="utf-8")

    res = fm.sent_since(t_since)
    assert res == {"170": True, "Edge · 개인": True, "169": False, "168": False, "171": True}
    res_default = fm.sent_since(None)
    assert "160" not in res_default and res_default["170"] is True

    rep = tmp_path / "reports" / f"투자-{now:%Y%m%d-%H%M}.md"
    rep.parent.mkdir(parents=True)
    rep.write_text("# 투자 바퀴 보고\n## 한 일\n- 보냄: 170(확인), 172(미전송), 169(실패)\n## 남은 일\n- 없음\n", encoding="utf-8")
    fm.cmd_check("투자", rep)
    out = capsys.readouterr().out
    assert "[보냄] `172`" in out and "[보냄] `169`" in out


def test_report_prefills_this_round_sent_messages_by_group(monkeypatch, tmp_path, capsys):
    from datetime import timedelta

    monkeypatch.setenv("UTIL_WORKER_FOREMAN__PLANS_DIR", str(tmp_path / "groups"))
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    reports = tmp_path / "groups" / "reports"
    reports.mkdir(parents=True)
    old_report = datetime.now() - timedelta(minutes=10)
    (reports / f"홈페이지-{old_report:%Y%m%d-%H%M}.md").write_text("# 지난 보고\n", encoding="utf-8")
    old = datetime.now() - timedelta(minutes=20)
    recent = datetime.now() - timedelta(minutes=2)
    (tmp_path / "sent.log").write_text(
        f"[{old:%Y-%m-%d %H:%M}] 167 {URL_A}\n지난 바퀴 글\n→ ✉ 답을 보냈습니다\n\n"
        f"[{recent:%Y-%m-%d %H:%M}] 167 {URL_A}\nT101 결정 답을 보냈습니다\n→ ✉ 답을 보냈습니다\n\n"
        f"[{recent:%Y-%m-%d %H:%M}] 168 새 채팅\nT123 새 일\n→ ✉ 첫 메시지를 보냈습니다\n\n"
        f"[{recent:%Y-%m-%d %H:%M}] 170 {URL_B}\n투자 글\n→ ✉ 답을 보냈습니다\n\n", encoding="utf-8")
    fake_state = {"groups": [
        {"name": "홈페이지", "cards": [{"name": "167"}, {"name": "168"}]},
        {"name": "투자", "cards": [{"name": "170"}]},
    ]}
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: fake_state)

    fm.cmd_report(["홈페이지"])

    report = fm.latest_report("홈페이지").read_text(encoding="utf-8")
    assert f"167({recent:%m-%d %H:%M} 기존 대화" in report and "T101 결정 답을 보냈습니다" in report
    assert f"168({recent:%m-%d %H:%M} 새 대화): T123 새 일" in report
    assert "지난 바퀴 글" not in report and "투자 글" not in report


def test_send_sends_teacher_decision_before_new_chat_and_defers_new_chat(tmp_path, monkeypatch, capsys):
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        "# 작업반장 답 초안\n\n"
        f"## 167\n- 프로필: Profile 7\n- 대화: {URL_A}\n"
        "- 까닭: 선생님 판단 — T101의 2와 읽기 허용\n- 승인: " + fm.approved_mark() + "\n\n```글\n2와 읽기 허용\n```\n\n"
        "## 167\n- 프로필: Profile 7\n- 대화: 새 채팅\n- 까닭: 홈페이지 다음 할 일\n"
        "- 새 대화인 까닭: T123 별도 작업\n- 제목: T123 자기소개 설문\n- 승인: " + fm.approved_mark() + "\n\n```글\nT123 구현해 주세요\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    fake_state = {"groups": [{"name": "홈페이지", "cards": [{"key": "Profile 7", "name": "167",
        "group": "홈페이지", "hwnd": 77, "chat_url": URL_A, "status": "끝남", "can_reply": True}]}], "log": []}
    posts = []
    monkeypatch.setattr(fm, "call", lambda method, _path, body=None: posts.append(body) or {"ok": True} if method == "POST" else fake_state)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "✉ 167: 답을 보냈습니다")

    fm.cmd_send(["--judged"])
    out = capsys.readouterr().out

    assert [p["action"] for p in posts] == ["reply"]
    assert posts[0]["text"] == "2와 읽기 허용" and posts[0]["url"] == URL_A
    assert "T101 결정 먼저" in out
    parsed = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    assert parsed[0]["sent"] and not parsed[1]["sent"]

    fm.cmd_send([])
    assert [p["action"] for p in posts] == ["reply", "new_chat"]
    assert fm.parse_drafts(drafts.read_text(encoding="utf-8"))[1]["sent"]


def test_send_blocks_new_chat_when_teacher_decision_reply_failed(tmp_path, monkeypatch, capsys):
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        "# 작업반장 답 초안\n\n"
        f"## 167\n- 프로필: Profile 7\n- 대화: {URL_A}\n- 까닭: 선생님 판단 — T101 답\n"
        "- 승인: " + fm.approved_mark() + "\n\n```글\n결정 답\n```\n\n"
        "## 167\n- 프로필: Profile 7\n- 대화: 새 채팅\n- 까닭: 홈페이지 다음 일\n"
        "- 새 대화인 까닭: T123 별도 일\n- 승인: " + fm.approved_mark() + "\n\n```글\n새 일\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    fake_state = {"groups": [{"name": "홈페이지", "cards": [{"key": "Profile 7", "name": "167",
        "group": "홈페이지", "hwnd": 77, "chat_url": URL_A, "status": "끝남", "can_reply": True}]}], "log": []}
    posts = []
    monkeypatch.setattr(fm, "call", lambda method, _path, body=None: posts.append(body) or {"ok": True} if method == "POST" else fake_state)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "결과 확인 못 함")

    fm.cmd_send(["--judged"])
    out = capsys.readouterr().out

    assert [p["action"] for p in posts] == ["reply"]
    assert "T101 결정 먼저" in out
    assert all(not d["sent"] for d in fm.parse_drafts(drafts.read_text(encoding="utf-8")))


def test_send_distinguishes_same_worker_new_chat_drafts_by_content(tmp_path, monkeypatch, capsys):
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        "# 작업반장 답 초안\n\n"
        "## 168\n- 프로필: Profile 21\n- 대화: 새 채팅\n- 제목: T122 이전 일\n"
        "- 까닭: 앞서 보낸 일\n- 승인: " + fm.approved_mark() + "\n- 보냄: 12-15 10:25 — 전송 완료\n\n```글\n이전 T122 지시\n```\n\n"
        "## 168\n- 프로필: Profile 21\n- 대화: 새 채팅\n- 제목: T102 시험 실행 수정\n"
        "- 새 대화인 까닭: 현재 T122 대화와 별도 과업\n- 까닭: MR 시험 러너 오류 수정\n- 승인: " + fm.approved_mark() + "\n\n```글\nT102 시험 러너를 고쳐 주세요\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    fake_state = {"groups": [{"name": "홈페이지", "cards": [{"key": "Profile 21", "name": "168",
        "group": "홈페이지", "hwnd": 88, "chat_url": URL_A, "status": "끝남", "can_reply": True}]}], "log": []}
    posts = []
    monkeypatch.setattr(fm, "call", lambda method, _path, body=None: posts.append(body) or {"ok": True} if method == "POST" else fake_state)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "✉ 168: 답을 보냈습니다")

    fm.cmd_send([])
    capsys.readouterr()

    assert len(posts) == 1 and posts[0]["action"] == "new_chat"
    assert posts[0]["text"] == f"T102 시험 러너를 고쳐 주세요\n\n{fm.NO_WAIT_ASK}\n\n{fm.TEACHER_CHECK_ASK}"
    parsed = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    assert parsed[0]["sent"] and parsed[1]["sent"]


def test_task_ids_and_same_task_new_chat():
    import foreman as fm
    assert fm.task_ids("U1212-3 공개 SPY") == {"U1212-3"}
    assert fm.task_ids("T96·T99 그리고 MR !37, 2026-12-13") == {"T96", "T99"}
    assert fm.task_ids("Today Test") == set()
    d = {"url": fm.NEW_CHAT, "subject": "U1212-3 공개 SPY 업종 자료 구현",
         "new_why": "조사 보고가 끝난 뒤의 별도 구현 단계이며, 선생님 지시는 MR !37 합친 뒤 별도 작업으로 진행하는 것임.",
         "text": "U1212-3 공개 SPY 업종 자료를 구현해 주세요."}
    blocked = fm.same_task_new_chat(d, "U1212-3 SPY 업종 대안 조사")
    assert "U1212-3" in blocked
    assert fm.same_task_new_chat({**d, "new_why": "앞 대화가 길어 맥락이 꽉 참"}, "U1212-3 SPY 업종 대안 조사") == ""
    assert fm.same_task_new_chat({**d, "subject": "U1212-3 별도 일"}, "T2 Google Docs 읽기") == ""
    assert fm.same_task_new_chat({**d, "url": "https://claude.ai/chat/a"}, "U1212-3 SPY") == ""


def test_check_send_blocks_same_task_new_chat():
    import foreman as fm
    d = {"why": "다음 단계", "text": "U1212-3 공개 SPY 업종 자료를 시작해 주세요", "subject": "U1212-3 공개 SPY 업종 자료 구현",
         "url": fm.NEW_CHAT, "new_why": "다른 단계", "status_line": "✅ 답이 끝남 · 새 대화로 맡김 — 앞 대화 「U1212-3 SPY 업종 대안 조사」"}
    card = {"hwnd": 1, "chat_url": "https://claude.ai/chat/a", "chat_title": "U1212-3 SPY 업종 대안 조사", "last": "U1212-3 조사 보고 완료"}
    assert "U1212-3" in fm.check_send(d, card)
    assert fm.check_send({**d, "new_why": "앞 대화가 길어 맥락이 꽉 참"}, card) == ""


def test_same_task_new_chat_uses_subject_not_passing_mentions():
    """ISSUE-039 검토: 보낼 글에 앞 일 번호가 지나가듯 나와도, 새 대화 제목이 다른 일이면 막지 않는다."""
    import foreman as fm
    d = {"url": fm.NEW_CHAT, "subject": "U1212-3 공개 SPY 업종 자료 구현", "new_why": "다른 일",
         "text": "T2 는 끝났으니 U1212-3 구현을 시작해 주세요."}
    assert fm.same_task_new_chat(d, "T2 Google Docs 읽기") == ""
    assert "U1212-3" in fm.same_task_new_chat(d, "U1212-3 SPY 업종 대안 조사")


def test_standing_task_number_needs_same_skill():
    """ISSUE-068: S8 은 늘 같은 번호, ISSUE 번호는 스킬마다 따로 — 스킬이 다르면 다른 일."""
    d = {"url": fm.NEW_CHAT, "new_why": "다른 스킬", "text": "S8 …", "subject": "S8 teacherlesson-guide 다음 일"}
    prev = "S8 classmanage-semester-grading ISSUE-005 · #297"
    assert fm.same_task_new_chat(d, prev) == ""
    assert fm.same_task_new_chat({**d, "subject": "S8 다음 일"}, prev) == ""
    assert "S8" in fm.same_task_new_chat({**d, "subject": "S8 classmanage-semester-grading 이어서"}, prev)
    assert fm.same_task_new_chat({**d, "subject": "teacherlesson-guide ISSUE-005"}, prev) == ""
    assert "ISSUE-005" in fm.same_task_new_chat({**d, "subject": "ISSUE-005 이어서"}, prev)   # 스킬을 모르면 전처럼 막음


@pytest.mark.parametrize("final, sent, log_has", [
    ("📌 162 (x): '검토' 첫 메시지를 보냈습니다 — 답이 시작되면", True, "→ ✉ 📌 162"),
    ("📌 보내지 못해 세로줄 '적어 둔 일'에 남겼습니다 — 검토해", True, "→ 📌 보내지 못해"),
    ("📌 162 (x): '검토' 맡기지 못함 — 입력칸 못 찾음 · 글은 안 넣음", False, "글은 안 넣음"),
    ("새 대화 건너뜀 — 프로젝트 모름", False, "글은 안 넣음"),
])
def test_waiting_new_chat_is_marked_then_settled(tmp_path, monkeypatch, capsys, final, sent, log_has):
    """ISSUE-068: 매니저가 맡아 둔 글은 보냄으로 적고, 결과가 나오면 drafts.md·sent.log 를 고쳐 적는다."""
    s = state() | {"log": []}
    drafts = tmp_path / "drafts.md"
    drafts.write_text(fm.DRAFTS_HEAD + f"\n## 162\n- 프로필: Profile 2\n- 대화: {fm.NEW_CHAT}\n- 제목: 검토\n- 새 대화인 까닭: 다른 일\n- 까닭: 규칙\n"
                      f"- 승인: {fm.approved_mark()}\n\n```글\n검토해 주세요.\n```\n", encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "mark_teacher", lambda c: c)
    monkeypatch.setattr(fm, "wait_result", lambda h, q, _t, real=fm.wait_result: real(h, q, 0.01))
    monkeypatch.setattr(fm.time, "sleep", lambda _s: None)
    hwnd = fm.find_card(s, "162")["hwnd"]
    def call(m, _p, body=None):
        if m == "POST":
            s["log"].append({"seq": 5, "hwnd": hwnd, "text": "📌 162: 새 대화로 맡기기 — (30분까지 기다림)", "done": False})
        return s
    monkeypatch.setattr(fm, "call", call)
    fm.cmd_send(["162"])
    read = lambda: fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]
    assert "다시 보내지 않는다" in capsys.readouterr().out and read()["sent"]
    assert fm.settle_waiting() == {"Profile 2"} and read()["sent"]          # 아직 — 그대로 두고 기다리는 중으로 알림
    s["log"] += [{"seq": 6, "hwnd": 999, "text": "📌 다른 창: 첫 메시지를 보냈습니다", "done": True},
                 {"seq": 7, "hwnd": hwnd, "text": "🔐 162 — 한 번 허용", "done": True}]
    assert fm.settle_waiting() == {"Profile 2"}
    s["log"].append({"seq": 8, "hwnd": hwnd, "text": final, "done": True})
    assert fm.settle_waiting() == set()
    log = (tmp_path / "sent.log").read_text(encoding="utf-8")
    assert read()["sent"] is sent and log_has in log and "⏳" not in log
    assert "⏳" not in drafts.read_text(encoding="utf-8")


def test_wait_does_not_call_held_message_finished(tmp_path, monkeypatch, capsys):
    """ISSUE-068: 매니저가 아직 들고 있는 글이면 앞 대화의 답을 '끝난 작업자'로 알리지 않는다."""
    s = state() | {"log": []}
    drafts = tmp_path / "drafts.md"
    now = f"{datetime.now():%m-%d %H:%M}"
    drafts.write_text(fm.DRAFTS_HEAD + f"\n## 162\n- 프로필: Profile 2\n- 대화: {fm.NEW_CHAT}\n- 승인: [x]\n"
                      f"- 보냄: {now} — ⏳ 매니저가 기다리는 중 (창 1 · 기록 4 · {now})\n\n```글\n검토\n```\n", encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: s)
    monkeypatch.setattr(fm, "WAIT_SETTLE", 0)
    monkeypatch.setattr(fm, "WAIT_POLL", 0)
    monkeypatch.setattr(fm, "idle_section", lambda *_a: [])
    monkeypatch.setattr(fm, "_recent", lambda *_a: {})
    fm.cmd_wait(["--max", "0.002"])
    assert "끝난 작업자가 없습니다" in capsys.readouterr().out


def test_idle_lists_stopped_account_once_usage_is_back(tmp_path, monkeypatch):
    """ISSUE-050: 멈췄다가 사용량이 다시 찬 계정(⏸ '풀림 — 열고 이어서')도 노는 계정 — 전엔 빠져 166 이 놀았음.
    아직 사용량 대기(pause)인 계정은 그대로 뺀다."""
    s = {"groups": [{"name": "홈페이지", "board": {"open": []}, "cards": [
        {"name": "166", "key": "P1", "kind": "stopped", "hwnd": 0, "pause": "", "kind_note": "풀림 — 열고 이어서"},
        {"name": "167", "key": "P2", "kind": "stopped", "hwnd": 0, "pause": "⏸ 12:40까지", "kind_note": "12:40 풀림"}]}]}
    monkeypatch.setattr(fm, "plan_path", lambda g: tmp_path / "홈페이지.md")
    (tmp_path / "홈페이지.md").write_text("# 홈페이지", encoding="utf-8")
    lines = fm.idle_section(s)
    assert lines[0].startswith("### 홈페이지 — 놀고 있는 1: 166(풀림")
    assert not any("167" in l for l in lines)


def test_round_end_waits_for_working_and_reads_finished(tmp_path, monkeypatch):
    """ISSUE-051(선생님 12-15 '가'): 바퀴를 끝내기 전에 일하는 작업자는 합쳐 30분까지 기다리고, 끝난 답은 읽는다.
    wait --max 1 을 여러 번 해도 기다린 시간이 합쳐지고, chat 으로 읽어도 '본 것'. 사용량 대기로 멈춘 작업자는 안 잡음."""
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    st = {"groups": [{"name": "홈페이지", "cards": [
        {"name": "164", "key": "Profile 19", "hwnd": 1, "kind": "run", "status": "답하는 중"},
        {"name": "163", "key": "Profile 17", "hwnd": 2, "kind": "done", "status": "끝남"},
        {"name": "167", "key": "Profile 23", "hwnd": 0, "kind": "stopped", "pause": "⏸ 12:40까지"}]}]}
    sent = {"Profile 19": "12-15 10:41", "Profile 17": "12-15 10:10", "Profile 23": "12-15 10:05"}
    out = fm.round_followups(st, sent, {}, {})
    assert len(out) == 2 and "[기다림] 164" in out[0] and "--max 30" in out[0] and "[결과 안 봄] 163" in out[1]
    for _ in range(3):
        fm.add_waited("Profile 19", "12-15 10:41", 1)
    fm.mark_seen("Profile 17", "12-15 10:10")
    seen, spent = fm._json_file("wait_seen.json")[1], fm._json_file("wait_spent.json")[1]
    out = fm.round_followups(st, sent, seen, spent)
    assert out == [x for x in out if "164" in x] and "3분 기다림" in out[0] and "--max 27" in out[0]
    fm.add_waited("Profile 19", "12-15 10:41", 27)
    assert fm.round_followups(st, sent, seen, fm._json_file("wait_spent.json")[1]) == []
    fm.add_waited("Profile 19", "12-15 11:30", 1)   # 새로 보내면 다시 셈
    assert fm._json_file("wait_spent.json")[1]["Profile 19"] == {"stamp": "12-15 11:30", "min": 1}


def test_drafts_fill_creates_new_and_checks_send(tmp_path, monkeypatch, capsys):
    """ISSUE-054: drafts 한 명령으로 새 칸을 만들고 제목·까닭·새 대화인 까닭·글·첨부·승인을 채운 뒤 check_send 결과 출력."""
    drafts = tmp_path / "drafts.md"
    attach = tmp_path / "guide.txt"
    attach.write_text("ok", encoding="utf-8")
    fake_state = {"groups": [{"name": "홈페이지", "cards": [
        {"key": "Profile 21", "name": "168", "hwnd": 88, "kind": "done", "status": "끝남",
         "chat_url": URL_A, "chat_title": "이전 일", "can_reply": True}]}]}
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: fake_state)

    fm.cmd_drafts(["168", "--new", "--subject", "T125 새 작업", "--why", "작전판 다음 일",
                   "--new-why", "다른 일", "--text", "로그인 화면에 확인 칸을 추가해 주세요.",
                   "--file", str(attach), "--approve"])
    out = capsys.readouterr().out
    assert "(시험) 168: 보낼 수 있음" in out
    assert out.count("⚠ 화면 일인데") == 1
    d = fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]
    assert d["url"] == fm.NEW_CHAT and d["subject"] == "T125 새 작업" and d["why"] == "작전판 다음 일"
    assert d["new_why"] == "다른 일" and d["text"] == "로그인 화면에 확인 칸을 추가해 주세요."
    assert d["files"] == [str(attach)] and d["approved"]

    # 채우기 옵션에 이름 2개 또는 없는 옵션은 실패
    with pytest.raises(SystemExit):
        fm.cmd_drafts(["168", "167", "--approve"])
    monkeypatch.setattr(fm, "drafts_path", lambda: pytest.fail("must not read"))
    fm.main(["drafts", "--help"])
    assert "--new-why" in capsys.readouterr().out


def test_drafts_fill_edits_bottom_unsent_only_and_keeps_sent_and_others(tmp_path, monkeypatch, capsys):
    """ISSUE-054: 같은 작업자 칸이 여럿이면 맨 아래 안 보낸 칸만 고치고 보낸 칸·위 칸·다른 작업자 칸은 건드리지 않는다."""
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        fm.DRAFTS_HEAD + "\n\n"
        f"## 168\n- 프로필: Profile 21\n- 대화: {URL_A}\n- 상태: ✅ 끝남 · 「옛 대화」\n"
        "- 까닭: 이미 보낸 것\n- 승인: [x]\n- 보냄: 12-15 09:00 — ✉ 답을 보냈습니다\n\n```글\n보낸 글\n```\n\n"
        f"## 168\n- 프로필: Profile 21\n- 대화: {URL_A}\n- 상태: ✅ 끝남 · 「지금 대화」\n"
        "- 까닭: 첫 안 보낸 칸\n- 승인: [ ]\n\n```글\n첫 초안\n```\n\n"
        f"## 168\n- 프로필: Profile 21\n- 대화: {URL_A}\n- 상태: ✅ 끝남 · 「지금 대화」\n"
        "- 까닭: 둘째 안 보낸 칸\n- 승인: [ ]\n\n```글\n둘째 초안\n```\n\n"
        f"## 162\n- 프로필: Profile 2\n- 대화: {URL_B}\n- 상태: ❓\n"
        "- 까닭: 남의 칸\n- 승인: [ ]\n\n```글\n남의 글\n```\n",
        encoding="utf-8")
    fake_state = {"groups": [{"name": "홈페이지", "cards": [
        {"key": "Profile 21", "name": "168", "hwnd": 88, "kind": "done", "status": "끝남",
         "chat_url": URL_A, "chat_title": "지금 대화", "can_reply": True}]}]}
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: fake_state)

    fm.cmd_drafts(["168", "--why", "고친 까닭", "--text", "고친 글 해 주세요.", "--approve"])
    capsys.readouterr()
    parsed = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    assert parsed[0]["sent"] and parsed[0]["text"] == "보낸 글"
    assert not parsed[1]["approved"] and parsed[1]["why"] == "첫 안 보낸 칸" and parsed[1]["text"] == "첫 초안"
    assert parsed[2]["approved"] and parsed[2]["why"] == "고친 까닭" and parsed[2]["text"] == "고친 글 해 주세요."
    assert parsed[3]["title"] == "162" and parsed[3]["text"] == "남의 글"

    # 보낸 칸만 남아 있을 때는 보낸 칸을 건드리지 않고 새 칸을 만들어 채운다
    drafts.write_text(
        fm.DRAFTS_HEAD + "\n\n"
        f"## 168\n- 프로필: Profile 21\n- 대화: {URL_A}\n"
        "- 까닭: 보낸 것\n- 승인: [x]\n- 보냄: 12-15 09:00 — ✉\n\n```글\n원본 보낸 글\n```\n",
        encoding="utf-8")
    fm.cmd_drafts(["168", "--text", "새 답 해 주세요.", "--approve"])
    capsys.readouterr()
    parsed2 = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    assert len(parsed2) == 2
    assert parsed2[0]["sent"] and parsed2[0]["text"] == "원본 보낸 글"
    assert not parsed2[1]["sent"] and parsed2[1]["approved"] and parsed2[1]["text"] == "새 답 해 주세요."


def test_drafts_text_stdin_utf8_and_refuses_approve_teacher_judgment(tmp_path, monkeypatch, capsys):
    """ISSUE-054: --text - 는 cp949 표준 입력 wrapper 에서도 UTF-8 바이트로 읽고, '선생님 판단' 칸 --approve 는 거절한다."""
    import io
    drafts = tmp_path / "drafts.md"
    fake_state = {"groups": [{"name": "홈페이지", "cards": [
        {"key": "Profile 21", "name": "168", "hwnd": 88, "kind": "done", "status": "끝남",
         "chat_url": URL_A, "chat_title": "대화", "can_reply": True}]}]}
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: fake_state)
    korean = "한글 지시 사항: T125 를 확인해 주세요.\n둘째 줄도 깨지지 않음"
    monkeypatch.setattr(fm.sys, "stdin", io.TextIOWrapper(io.BytesIO(korean.encode("utf-8")), encoding="cp949"))

    fm.cmd_drafts(["168", "--why", "작전판 기준", "--text", "-", "--approve"])
    out = capsys.readouterr().out
    assert "(시험) 168: 보낼 수 있음" in out
    assert fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]["text"] == korean

    # 선생님 판단 칸은 --approve 거절 + judge 안내
    with pytest.raises(SystemExit) as exc:
        fm.cmd_drafts(["168", "--why", "선생님 판단 — 1안 / 2안", "--text", "1안으로 해 주세요", "--approve"])
    assert "judge" in str(exc.value)
    # 기존 칸이 선생님 판단일 때도 거절
    drafts.write_text(
        fm.DRAFTS_HEAD + "\n\n"
        f"## 168\n- 프로필: Profile 21\n- 대화: {URL_A}\n- 까닭: 선생님 판단 — 고르기\n- 승인: [ ]\n\n```글\n추천안 해 주세요\n```\n",
        encoding="utf-8")
    with pytest.raises(SystemExit) as exc2:
        fm.cmd_drafts(["168", "--approve"])
    assert "judge" in str(exc2.value)
    assert not fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]["approved"]


def test_handover_decision_check_send_and_mark_source(tmp_path, monkeypatch, capsys):
    """ISSUE-054: 원래 작업자가 사용량 대기일 때만 결정 답 이어받기 새 대화를 허용하고, 보내면 원래 칸에 이어받음을 적는다."""
    from datetime import timedelta
    later = (datetime.now() + timedelta(hours=3)).strftime("%H:%M")
    paused_card = {"key": "Profile 7", "name": "167", "group": "홈페이지", "hwnd": 0,
                   "pause": f"⏸ {later}까지", "kind_note": f"{later} 풀림 — 사용량"}
    active_card = {"key": "Profile 7", "name": "167", "group": "홈페이지", "hwnd": 77,
                   "pause": "", "kind_note": "", "chat_url": URL_A, "status": "끝남"}
    new_worker = {"key": "Profile 21", "name": "168", "group": "홈페이지", "hwnd": 88,
                  "chat_url": URL_B, "chat_title": "T101 앞 조사", "last": "T101 확인", "status": "끝남", "can_reply": True}
    d = {"title": "168", "key": "Profile 21", "url": fm.NEW_CHAT, "subject": "T101 결정 이어받기",
         "why": "선생님 결정 — T101의 2와 읽기 허용", "new_why": "이어받기: 167 사용량 대기",
         "text": "T101 을 2와 읽기 허용으로 진행해 주세요.", "status_line": "✅ 끝남 · 새 대화로 맡김 — 앞 대화 「T101 앞 조사」"}

    assert fm.check_send(d, new_worker, state={"groups": [{"cards": [paused_card, new_worker]}]}) == ""
    blocked = fm.check_send(d, new_worker, state={"groups": [{"cards": [active_card, new_worker]}]})
    assert "질문이 나온 대화" in blocked

    # 실제 전송 시 167의 승인된 미발송 '선생님 판단' 칸에 '- 보냄: 이어받음 → 168 (...)' 기록
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        fm.DRAFTS_HEAD + "\n\n"
        f"## 167\n- 프로필: Profile 7\n- 대화: {URL_A}\n"
        "- 까닭: 선생님 판단 — T101 입장 기준\n- 승인: " + fm.approved_mark() + "\n\n```글\n2와 읽기 허용으로 해 주세요.\n```\n\n"
        "## 168\n- 프로필: Profile 21\n- 대화: 새 채팅\n- 제목: T101 결정 이어받기\n"
        "- 새 대화인 까닭: 이어받기: 167 사용량 대기\n"
        "- 까닭: 선생님 결정 — T101의 2와 읽기 허용\n- 승인: " + fm.approved_mark() + "\n\n```글\nT101 을 2와 읽기 허용으로 진행해 주세요.\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    monkeypatch.setattr(fm, "plan_path", lambda _g: tmp_path / "없는작전판.md")
    fake_state = {"groups": [{"name": "홈페이지", "cards": [paused_card, new_worker]}], "log": []}
    posts = []
    monkeypatch.setattr(fm, "call", lambda m, _p, body=None: posts.append(body) or {"ok": True} if m == "POST" else fake_state)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "✉ 첫 메시지를 보냈습니다")

    fm.cmd_send(["--judged"])
    out = capsys.readouterr().out
    assert "✋ 167: 안 보냄" in out and "→ 기다리지 않으려면 쉬는 작업자에게:" in out and '이어받기: 167 사용량 대기' in out
    assert [p["action"] for p in posts] == ["new_chat", "work_done"]   # 보낸 뒤 앞 계정의 일을 끝난 일로 적는다(ISSUE-075)
    assert posts[1]["number"] == "T101" and posts[1]["only"] == "167"
    parsed = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    assert parsed[0]["sent"] and parsed[1]["sent"]
    assert "- 보냄: 이어받음 → 168 (" in drafts.read_text(encoding="utf-8")


def test_send_decision_usage_wait_soon_vs_later(tmp_path, monkeypatch, capsys):
    """ISSUE-054: 사용량 대기로 결정 답을 못 보낼 때 1시간 안이면 '곧 풀림 — 기다려도 됨' 안내."""
    from datetime import timedelta
    soon = (datetime.now() + timedelta(minutes=25)).strftime("%H:%M")
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        fm.DRAFTS_HEAD + "\n\n"
        f"## 167\n- 프로필: Profile 7\n- 대화: {URL_A}\n"
        "- 까닭: 선생님 판단 — T101\n- 승인: " + fm.approved_mark() + "\n\n```글\n진행해 주세요.\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    fake_state = {"groups": [{"name": "홈페이지", "cards": [
        {"key": "Profile 7", "name": "167", "group": "홈페이지", "hwnd": 0,
         "pause": f"⏸ {soon}까지", "kind_note": f"{soon} 풀림"}]}]}
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: fake_state)

    fm.cmd_send(["--judged", "--dry-run"])
    out = capsys.readouterr().out
    assert "✋ 167: 안 보냄" in out and "→ 곧 풀림 — 기다려도 됨" in out


# ---------- T128: 그룹 저장소 스킬 길 ----------

def _git_run(*args, cwd):
    import subprocess
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _skill_md(name, desc, extra=""):
    return f"---\nname: {name}\ndescription: {desc}\nmetadata:\n  category: 시험\n  summary: 안쪽 글\n{extra}---\n\n# 본문\n"


def test_skill_front_reads_one_line_quoted_and_folded_description():
    assert fm.skill_front(_skill_md("a-skill", "한 줄 설명")) == ("a-skill", "한 줄 설명")
    assert fm.skill_front('---\nname: "b"\ndescription: "따옴표 설명"\n---\n') == ("b", "따옴표 설명")
    assert fm.skill_front("---\nname: c\ndescription: >\n  첫째 줄\n  둘째 줄\nmetadata:\n  x: 1\n---\n") == ("c", "첫째 줄 둘째 줄")
    assert fm.skill_front("앞머리 없음") == ("", "")   # metadata 안쪽 summary 는 name·description 으로 안 읽힘(위 첫 줄)


def test_repo_skills_working_tree_when_not_git(tmp_path):
    (tmp_path / "skills" / "unit-test-html-builder-light").mkdir(parents=True)
    (tmp_path / "skills" / "unit-test-html-builder-light" / "SKILL.md").write_text(
        _skill_md("unit-test-html-builder-light", "단원평가 HTML 만들기"), encoding="utf-8")
    (tmp_path / "skills" / "빈폴더").mkdir()   # SKILL.md 없는 폴더는 건너뜀
    found, source = fm.repo_skills(tmp_path)
    assert source == "작업 폴더"
    assert found == [{"dir": "skills/unit-test-html-builder-light", "name": "unit-test-html-builder-light", "description": "단원평가 HTML 만들기"}]
    assert fm.repo_skills(tmp_path / "없음") == ([], "")


def test_repo_skills_prefers_origin_main_over_stale_working_tree(tmp_path):
    origin, other, work = tmp_path / "origin.git", tmp_path / "other", tmp_path / "work"
    _git_run("init", "-q", "--bare", str(origin), cwd=tmp_path)
    for d in (other, work):
        _git_run("clone", "-q", str(origin), str(d), cwd=tmp_path)
        _git_run("config", "user.email", "t@t", cwd=d)
        _git_run("config", "user.name", "t", cwd=d)
    (other / "skills" / "x-skill").mkdir(parents=True)
    (other / "skills" / "x-skill" / "SKILL.md").write_text(_skill_md("x-skill", "엑스 일"), encoding="utf-8")
    (other / "skills" / "x-skill" / "notes.md").write_text("다른 파일", encoding="utf-8")
    _git_run("add", ".", cwd=other)
    _git_run("commit", "-q", "-m", "skills", cwd=other)
    _git_run("branch", "-M", "main", cwd=other)
    _git_run("push", "-q", "origin", "main", cwd=other)
    # work 는 비어 있어 origin/main 을 받아 와서(fetch) 읽어야 한다
    found, source = fm.repo_skills(work)
    assert source == "origin/main" and [s["dir"] for s in found] == ["skills/x-skill"]
    assert found[0]["description"] == "엑스 일"


def test_cmd_skills_lists_and_says_none(monkeypatch, tmp_path, capsys):
    import handoff
    repo = tmp_path / "repo"
    (repo / "skills" / "y-skill").mkdir(parents=True)
    (repo / "skills" / "y-skill" / "SKILL.md").write_text(_skill_md("y-skill", "와이 일 " * 40), encoding="utf-8")
    monkeypatch.setattr(handoff, "group_repo", lambda g, cfg=None: repo)
    fm.cmd_skills(["홈페이지"])
    out = capsys.readouterr().out
    assert "홈페이지 저장소 스킬 1개 (작업 폴더 기준)" in out and "- skills/y-skill — " in out and "와이 일" in out
    assert "…" in out and len(out.splitlines()[1]) < 160 and "--skill skills/<이름>" in out   # 긴 설명은 줄임
    monkeypatch.setattr(handoff, "group_repo", lambda g, cfg=None: tmp_path / "빈저장소")
    fm.cmd_skills(["투자"])
    assert "작업자 스킬(skills/*/SKILL.md)이 없음 — 예전처럼" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        fm.cmd_skills([])


def test_cmd_skills_shows_used_workers_from_sent_log_and_omits_when_none(monkeypatch, tmp_path, capsys):
    import handoff
    repo = tmp_path / "repo"
    for sk, desc in (("a-skill", "에이 일"), ("b-skill", "비 일")):
        (repo / "skills" / sk).mkdir(parents=True)
        (repo / "skills" / sk / "SKILL.md").write_text(_skill_md(sk, desc), encoding="utf-8")
    monkeypatch.setattr(handoff, "group_repo", lambda g, cfg=None: repo)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    (tmp_path / "sent.log").write_text(
        "[2026-12-10 09:00] 167 새 채팅\n먼저 저장소의 `skills/a-skill/SKILL.md` 를 읽고\n\n일\n→ ✉ 보냄\n\n"
        "[2026-12-12 09:00] 161 새 채팅\n먼저 저장소의 `skills/a-skill/SKILL.md` 를 읽고\n\n일\n→ ✉ 보냄\n\n"
        "[2026-12-14 09:00] 162 새 채팅\n- 스킬: skills/a-skill\n일\n→ ✉ 보냄\n\n"
        "[2026-12-15 11:00] 167 새 채팅\n먼저 저장소의 `skills/a-skill/SKILL.md` 를 읽고\n\n일\n→ ✉ 보냄\n\n"
        "[2026-12-17 15:00] 178 새 채팅\n먼저 저장소의 `skills/a-skill/SKILL.md` 를 읽고\n\n일\n→ ✉ 보냄\n\n"
        "[2026-12-16 10:00] 169 새 채팅\n먼저 저장소의 `skills/b-skill/SKILL.md` 를 읽고\n\n일\n→ 확인 못 함\n\n",
        encoding="utf-8",
    )
    fm.cmd_skills(["홈페이지"])
    lines = capsys.readouterr().out.splitlines()
    line_a = next(ln for ln in lines if "skills/a-skill" in ln)
    line_b = next(ln for ln in lines if "skills/b-skill" in ln)
    assert line_a.endswith("· 써 본 작업자: 178(12-17), 167(12-15), 162(12-14)")
    assert "161(" not in line_a   # 최근 3명만
    assert "써 본 작업자" not in line_b   # 실패한 전송은 제외 → 기록 없으면 붙이지 않음


def test_skill_ref_only_skills_dir_shape():
    assert fm.skill_ref_bad("") == "" and fm.skill_ref_bad("skills/a-b_c.1") == "" and fm.skill_ref_bad("`skills/a/SKILL.md`") == ""
    for bad in ("../skills/a", "skills/a/../b", "/etc/passwd", "docs/x", "skills/a b", "skills/a/notes.md"):
        assert "skills/<이름>" in fm.skill_ref_bad(bad), bad
    card = {"hwnd": 1, "chat_url": URL_B, "status": "끝남"}
    base = {"why": "다음 일", "text": "해 주세요", "url": URL_B}
    assert fm.check_send({**base, "skill": "skills/a"}, card) == ""
    assert "skills/<이름>" in fm.check_send({**base, "skill": "../x"}, card)
    assert fm.check_send(base, card) == ""   # 스킬 줄 없는 초안은 예전과 같음


def test_outgoing_text_prefixes_skill_once_and_leaves_others_alone():
    d = {"text": "U7 을 맡아 주세요.", "skill": "skills/unit-test-html-builder-light"}
    out = fm.outgoing_text(d)
    assert out.startswith("먼저 저장소의 `skills/unit-test-html-builder-light/SKILL.md` 를 읽고") and out.endswith("\n\nU7 을 맡아 주세요.")
    assert fm.outgoing_text({**d, "text": out}) == out   # 이미 붙어 있으면 또 안 붙임
    assert fm.outgoing_text({**d, "skill": "skills/a/SKILL.md"}).count("skills/a/SKILL.md") == 1
    assert fm.outgoing_text({"text": "그대로", "skill": ""}) == "그대로" and fm.outgoing_text({"text": "그대로"}) == "그대로"
    assert fm.outgoing_text({"text": "그대로", "skill": "../x"}) == "그대로"   # 잘못된 줄은 붙이지 않음(check_send 가 막음)


def test_new_chat_block_has_skill_line_and_drafts_skill_option_fills_it():
    block = fm.draft_block({"name": "162", "key": "P12", "kind": "done", "hwnd": 1}, new=True)
    d = fm.parse_drafts(block)[0]
    assert "- 스킬: \n" in block and d["skill"] == ""
    filled = fm._fill_draft_block(block, d, skill="skills/x-skill", body="맡아 주세요", approve=True)
    d2 = fm.parse_drafts(filled)[0]
    assert d2["skill"] == "skills/x-skill" and d2["approved"] and d2["text"] == "맡아 주세요"
    # 옛 칸(스킬 줄 없음)에도 넣을 수 있고, 줄은 '승인' 앞에 붙는다
    old = fm.draft_block({"name": "162", "key": "P12", "kind": "done", "hwnd": 1, "chat_url": URL_B, "chat_title": "t"})
    assert "- 스킬:" not in old
    od = fm.parse_drafts(fm._fill_draft_block(old, fm.parse_drafts(old)[0], skill="skills/z"))[0]
    assert od["skill"] == "skills/z"


def test_send_puts_skill_line_in_front_of_new_chat_text_and_log(monkeypatch, tmp_path):
    s = state()
    text, _ = fm.add_drafts("", s, ["164"], new=True)
    drafts = tmp_path / "drafts.md"
    drafts.write_text(text.replace("- 제목: \n- 스킬: \n", "- 제목: U7 배당 기록\n- 스킬: skills/dividend-notes\n")
                      .replace("- 새 대화인 까닭: (", "- 새 대화인 까닭: 다른 일 (").replace("- 승인: [ ]", "- 승인: " + fm.approved_mark() + "")
                      .replace(fm.PLACEHOLDER, "U7 배당 기록 정리를 맡아 주세요."), encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    posts = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: posts.append(body) or {"ok": True} if m == "POST" else s)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "📌 164: 'U7 배당 기록' 첫 메시지를 보냈습니다 — …")
    fm.cmd_send([])
    assert posts[0]["text"] == f"먼저 저장소의 `skills/dividend-notes/SKILL.md` 를 읽고 그 안내대로 시작해 주세요.\n\nU7 배당 기록 정리를 맡아 주세요.\n\n{fm.TEACHER_CHECK_ASK}"
    assert posts[0]["text"] in (tmp_path / "sent.log").read_text(encoding="utf-8")
    assert fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]["sent"]


def test_idle_recommends_reviewer_and_topics_and_excludes_reviewer_when_side_exists(tmp_path, monkeypatch):
    """ISSUE-056: idle 이 역할 tag·검토 전담(🔍)·topics 일치를 추천하고, 곁일 있으면 전담을 맡길 일에서 뺌."""
    monkeypatch.setattr(fm, "plan_path", lambda _g: tmp_path / "옵시디언.md")
    (tmp_path / "옵시디언.md").write_text("# 옵시디언", encoding="utf-8")
    cards = [
        {"name": "161", "key": "P1", "kind": "done", "hwnd": 1,
         "role": {"role": "검토·합치기", "tag": "🔍합침", "topics": ["MOC"]}},
        {"name": "162", "key": "P2", "kind": "idle", "hwnd": 0,
         "role": {"role": "노트 정리", "tag": "🗂️정리", "topics": ["MOC", "노트 연결"]}},
        {"name": "163", "key": "P3", "kind": "idle", "hwnd": 0, "role": None},
    ]
    s = {"groups": [{"name": "옵시디언", "cards": cards, "board": {"open": [
        {"id": "O1", "status": "대기", "worker": "", "text": "🤖 MOC 노트 연결 정리"},
        {"id": "O2", "status": "대기", "worker": "", "text": "일반 문서 오타"},
        {"id": "O9", "status": "검토 !11", "worker": "", "text": "MR 검토"},
    ]}}]}
    lines = fm.idle_section(s)
    assert lines[0] == "### 옵시디언 — 놀고 있는 3: 161 🔍합침, 162 🗂️정리(닫힘), 163(닫힘)"
    o1 = next(ln for ln in lines if "맡길 일 O1" in ln)
    o2 = next(ln for ln in lines if "맡길 일 O2" in ln)
    o9 = next(ln for ln in lines if "곁일(검토) O9" in ln)
    assert o1.endswith("→ 162(전문: MOC, 노트 연결)")   # 곁일 O9 가 있어 161 은 빠지고 162 추천
    assert "→" not in o2
    assert o9.endswith("→ 🔍 161")

    # 곁일이 없으면 검토·합치기 전담도 topics 일치 시 맡길 일 추천 대상에 들어감
    s_no_side = {"groups": [{"name": "옵시디언", "cards": [cards[0], cards[2]], "board": {"open": [
        {"id": "O3", "status": "대기", "worker": "", "text": "MOC 인덱스 고치기"},
    ]}}]}
    lines2 = fm.idle_section(s_no_side)
    assert next(ln for ln in lines2 if "맡길 일 O3" in ln).endswith("→ 161(전문: MOC)")


def test_idle_separates_eye_together_tasks_from_todo(tmp_path, monkeypatch):
    """ISSUE-057 안 2: 👀 함께 일은 맡길 일에서 빼고 따로 보이며, 🤖 표시는 그대로 맡길 일에 남김."""
    monkeypatch.setattr(fm, "plan_path", lambda _g: tmp_path / "홈페이지.md")
    (tmp_path / "홈페이지.md").write_text("# 홈페이지", encoding="utf-8")
    s = {"groups": [{"name": "홈페이지", "cards": [{"name": "164", "key": "P4", "kind": "done", "hwnd": 1}],
                     "board": {"open": [
                         {"id": "T10", "status": "대기", "worker": "", "text": "👀 화면 디자인 고르기"},
                         {"id": "T11", "status": "대기", "worker": "", "text": "🤖 단위 시험 추가"},
                         {"id": "T12", "status": "제안", "worker": "", "text": "👀 색상 안 고르기"},
                     ]}}]}
    lines = fm.idle_section(s)
    assert not any("맡길 일 T10" in ln for ln in lines)
    assert not any("올릴 만한 제안 T12" in ln for ln in lines)
    assert any("맡길 일 T11 [대기] 🤖 단위 시험 추가" in ln for ln in lines)
    assert any(ln == "- 👀 선생님과 같이 볼 일 T10 👀 화면 디자인 고르기" for ln in lines)
    assert any(ln == "- 👀 선생님과 같이 볼 일 T12 👀 색상 안 고르기" for ln in lines)
    assert any("선생님 할 일" in ln and "혼자 맡기지 말고" in ln for ln in lines)


def test_idle_flags_eye_word_candidates_without_removing_them(tmp_path, monkeypatch):
    """ISSUE-057 1번: 표시 없는 '대기' 줄에 EYE_WORDS 가 있으면 👀 추정 꼬리를 붙이고, 이미 👀·🤖 인 줄은 건드리지 않음."""
    monkeypatch.setattr(fm, "plan_path", lambda _g: tmp_path / "홈페이지.md")
    (tmp_path / "홈페이지.md").write_text("# 홈페이지", encoding="utf-8")
    s = {"groups": [{"name": "홈페이지", "cards": [{"name": "164", "key": "P4", "kind": "done", "hwnd": 1}],
                     "board": {"open": [
                         {"id": "T20", "status": "대기", "worker": "", "text": "화면배치 시안 손보기"},
                         {"id": "T21", "status": "대기", "worker": "", "text": "단위 시험 추가"},
                         {"id": "T22", "status": "대기", "worker": "", "text": "👀 화면 디자인 고르기"},
                         {"id": "T23", "status": "대기", "worker": "", "text": "🤖 로그인 단위 시험 고치기"},
                     ]}}]}
    lines = fm.idle_section(s)
    t20 = next(ln for ln in lines if "맡길 일 T20" in ln)
    t21 = next(ln for ln in lines if "맡길 일 T21" in ln)
    t23 = next(ln for ln in lines if "맡길 일 T23" in ln)
    assert t20.endswith("· 👀 같아 보임(화면 배치, 시안) — 함께 볼 일이면 TASKS 줄에 👀")
    assert "👀 같아 보임" not in t21
    assert "👀 같아 보임" not in t23
    assert not any("맡길 일 T22" in ln for ln in lines)
    assert any(ln == "- 👀 선생님과 같이 볼 일 T22 👀 화면 디자인 고르기" for ln in lines)


def test_outgoing_text_and_send_append_teacher_check_only_for_new_chat(monkeypatch, tmp_path):
    """ISSUE-057 3번: 새 대화(--new) 글 끝에만 '선생님 확인:' 요청을 붙이고, 이미 있거나 이어 쓰기·결정 답엔 안 붙임."""
    # 1) 새 대화 + 스킬: 앞엔 스킬 안내, 끝엔 선생님 확인 요청
    out_skill = fm.outgoing_text({"url": fm.NEW_CHAT, "skill": "skills/a", "text": "U7 구현해 주세요."})
    assert out_skill.startswith("먼저 저장소의 `skills/a/SKILL.md` 를 읽고")
    assert out_skill.endswith(f"\n\nU7 구현해 주세요.\n\n{fm.TEACHER_CHECK_ASK}")
    assert fm.outgoing_text({"url": fm.NEW_CHAT, "skill": "skills/a", "text": out_skill}) == out_skill

    # 2) 글에 이미 '선생님 확인' 이 있으면 안 붙임
    already = "고치고 보고 끝에 선생님 확인 한 줄 적어 주세요."
    assert fm.outgoing_text({"url": fm.NEW_CHAT, "text": already}) == already

    # 3) 앞 대화 이어 쓰기·선생님 판단 결정 답엔 안 붙임
    assert fm.outgoing_text({"url": URL_B, "text": "이어서 계속 해 주세요."}) == "이어서 계속 해 주세요."
    assert fm.outgoing_text({"url": URL_A, "why": "선생님 판단 — 1번과 2번", "text": "1번으로 해 주세요."}) == "1번으로 해 주세요."

    # 4) cmd_send 가 sent.log 에도 실제 보낸 글 그대로 남김(이어 쓰기·결정 답은 그대로, 새 대화는 끝 줄 포함)
    s = state()
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        fm.DRAFTS_HEAD + "\n\n"
        f"## 162\n- 프로필: Profile 2\n- 대화: {URL_B}\n- 까닭: 선생님 판단 — 기준\n- 승인: " + fm.approved_mark() + "\n\n```글\n1번으로 진행해 주세요.\n```\n\n"
        "## 164\n- 프로필: Profile 4\n- 대화: 새 채팅\n- 제목: T9 새 일\n- 새 대화인 까닭: 별도 일\n"
        "- 까닭: 대기 일\n- 승인: " + fm.approved_mark() + "\n\n```글\nT9 맡아 주세요.\n```\n",
        encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda _s: tmp_path)
    monkeypatch.setattr(fm, "plan_path", lambda _g: tmp_path / "없는작전판.md")
    posts = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: posts.append(body) or {"ok": True} if m == "POST" else s)
    monkeypatch.setattr(fm, "wait_result", lambda *_a: "✉ 보냈습니다")
    fm.cmd_send(["--judged"])
    assert posts[0]["action"] == "reply" and posts[0]["text"] == "1번으로 진행해 주세요."
    assert posts[1]["action"] == "new_chat" and posts[1]["text"] == f"T9 맡아 주세요.\n\n{fm.NO_WAIT_ASK}\n\n{fm.TEACHER_CHECK_ASK}"
    sent_log = (tmp_path / "sent.log").read_text(encoding="utf-8")
    assert posts[1]["text"] in sent_log
    assert "1번으로 진행해 주세요.\n\n끝나면" not in sent_log


def test_teacher_login_picks_teacher_account_by_default(monkeypatch):
    """계정을 안 주면 고르기 화면에서 교사 계정(0828), 주면 그 계정(ISSUE-060)."""
    import look as lk
    got = []
    monkeypatch.setattr(lk, "follow_google", lambda t, account, wait: got.append(account) or [])
    monkeypatch.setattr(lk, "_wait_event", lambda *a, **k: None)
    monkeypatch.setattr(lk, "host_warning", lambda *a: "")

    class T:
        def js(self, code):
            return "example.com" if "location" in code else ""

        def call(self, *a, **k):
            return {}
    lk.teacher_login(T(), "https://example.com")
    lk.teacher_login(T(), "https://example.com", "1427")
    assert got == ["0828", "1427"]


def test_send_to_viewed_chat_when_other_chat_waits():
    """답이 밀린 다른 대화 주소가 chat_url 로 와도, 창이 초안의 대화를 보고 있으면 보낸다(ISSUE-061)."""
    want, other = "https://claude.ai/chat/aaa", "https://claude.ai/chat/bbb"
    draft = {"url": want, "text": "확인해 주세요", "title": "167", "status_line": "❓ 답이 필요함 · 「T101 검토」"}
    card = {"key": "P", "hwnd": 3, "chat_url": other, "can_reply": False, "status": "내 답 필요", "viewing": "T101 검토"}
    assert fm.check_send(draft, card, judged=True) == ""
    assert fm.check_send(draft, {**card, "viewing": "다른 대화"}, judged=True).startswith("대화가 초안 때와 다름")
    assert fm.on_chat({**card, "viewing": "x", "recents": [{"url": want, "current": True}]}, want)
    assert not fm.on_chat({"chat_url": other, "viewing": ""}, want, "T101 검토")
    assert fm.check_send(draft, {**card, "viewing": "", "chat_url": want}, judged=True).startswith("매니저가")


def test_next_help_is_read_only_and_warns_approval(monkeypatch, capsys):
    monkeypatch.setattr(fm, "call", lambda *a, **k: pytest.fail("help must not call manager"))
    fm.main(["next", "--help"])
    out = capsys.readouterr().out
    assert "사용법: python foreman.py next" in out
    assert "승인" in out and "--go" in out


def test_next_show_and_preview_do_not_post(tmp_path, monkeypatch, capsys):
    s = state()
    s["groups"][0]["cards"][1]["line_up"] = [
        {"tid": "aaaaaaaaaaaa", "no": 1, "text": "첫째 긴 작업 내용", "short": "첫째 긴 작업 내용"},
    ]
    calls = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: calls.append((m, p, body)) or s)

    # 글 없이 부르면 남은 차례만 보여 줌
    fm.cmd_next(["162"])
    out = capsys.readouterr().out
    assert "162" in out and "1번 [aaaaaaaaaaaa]" in out and "첫째 긴 작업 내용" in out
    assert all(m == "GET" for m, _, _ in calls)

    # --text 만 주면 미리보기만, POST 없음
    calls.clear()
    fm.cmd_next(["162", "--text", "두 번째 일"])
    out = capsys.readouterr().out
    assert "미리보기" in out and "두 번째 일" in out and "승인" in out
    assert all(m == "GET" for m, _, _ in calls)

    # --file 만 주면 파일 읽어 미리보기만, POST 없음
    msg_file = tmp_path / "next_msg.md"
    msg_file.write_text("파일에서 읽은 다음 일\n둘째 줄", encoding="utf-8")
    calls.clear()
    fm.cmd_next(["162", "--file", str(msg_file)])
    out = capsys.readouterr().out
    assert "미리보기" in out and "파일에서 읽은 다음 일" in out
    assert all(m == "GET" for m, _, _ in calls)

    # --remove 만 주면 미리보기만, POST 없음
    calls.clear()
    fm.cmd_next(["162", "--remove", "1"])
    out = capsys.readouterr().out
    assert "미리보기" in out and "aaaaaaaaaaaa" in out
    assert all(m == "GET" for m, _, _ in calls)


def test_next_go_add_rereads_and_confirms(monkeypatch, capsys):
    monkeypatch.setattr(fm, "NEXT_WAIT_SECONDS", 0.0)
    before = state()
    before["groups"][0]["cards"][1]["line_up"] = []
    after = state()
    after["groups"][0]["cards"][1]["line_up"] = [
        {"tid": "bbbbbbbbbbbb", "no": 1, "text": "새 다음 일", "short": "새 다음 일"},
    ]
    calls = []
    gets = [before, after]

    def fake_call(m, p, body=None):
        calls.append((m, p, body))
        if m == "GET":
            return gets.pop(0)
        return {"ok": True}

    monkeypatch.setattr(fm, "call", fake_call)
    fm.cmd_next(["162", "--text", "새 다음 일", "--go"])
    out = capsys.readouterr().out
    assert "넣음 확인" in out and "1번째" in out and "bbbbbbbbbbbb" in out
    assert calls[0][0] == "GET"
    assert calls[1] == ("POST", "/api/action",
                        {"action": "line_up_add", "key": "Profile 2", "hwnd": 12, "text": "새 다음 일"})
    assert calls[2][0] == "GET"


def test_next_go_reports_reason_when_not_added(monkeypatch):
    monkeypatch.setattr(fm, "NEXT_WAIT_SECONDS", 0.0)
    before = state()
    before["groups"][0]["cards"][1]["line_up"] = []
    after = state()
    after["groups"][0]["cards"][1]["line_up"] = []
    after["log"] = [{"seq": 1, "hwnd": 0, "text": "다음 차례 거절 — 계정마다 3개까지 줄 세울 수 있음"}]
    gets = [before, after]
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: gets.pop(0) if m == "GET" else {"ok": True})

    with pytest.raises(SystemExit) as exc:
        fm.cmd_next(["162", "--text", "넷째 일", "--go"])
    assert "계정마다 3개까지" in str(exc.value)


def test_next_go_remove_rereads_and_confirms(monkeypatch, capsys):
    monkeypatch.setattr(fm, "NEXT_WAIT_SECONDS", 0.0)
    before = state()
    before["groups"][0]["cards"][1]["line_up"] = [
        {"tid": "cccccccccccc", "no": 1, "text": "뺄 일", "short": "뺄 일"},
    ]
    after = state()
    after["groups"][0]["cards"][1]["line_up"] = []
    calls = []
    gets = [before, after]

    def fake_call(m, p, body=None):
        calls.append((m, p, body))
        return gets.pop(0) if m == "GET" else {"ok": True}

    monkeypatch.setattr(fm, "call", fake_call)
    fm.cmd_next(["162", "--remove", "1", "--go"])
    out = capsys.readouterr().out
    assert "뺌 확인" in out and "cccccccccccc" in out
    assert calls[1] == ("POST", "/api/action",
                        {"action": "line_up_remove", "key": "Profile 2", "hwnd": 12, "id": "cccccccccccc"})


def test_next_refuses_same_work_and_too_long_text_before_posting(monkeypatch):
    s = state()
    s["groups"][0]["cards"][1]["line_up"] = [{"tid": "aaaaaaaaaaaa", "no": 1, "text": "같은 일", "short": "같은 일"}]
    calls = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: calls.append(m) or s)
    with pytest.raises(SystemExit) as exc:
        fm.cmd_next(["162", "--text", "같은  일", "--go"])
    assert "이미 있습니다" in str(exc.value)
    with pytest.raises(SystemExit) as exc:
        fm.cmd_next(["162", "--text", "가" * (fm.NEXT_MAX_TEXT + 1), "--go"])
    assert "너무 깁니다" in str(exc.value)
    assert "POST" not in calls


# ---------- ISSUE-063 ----------

def _two_unsent(tmp_path, monkeypatch):
    text = (fm.DRAFTS_HEAD + "\n## 164\n- 프로필: P1\n- 대화: https://claude.ai/chat/a\n- 까닭: 앞\n- 승인: [x]\n- 보냄: 12-24 15:00 — ✉\n\n```글\n보낸 글\n```\n"
            "\n## 164\n- 프로필: P1\n- 대화: https://claude.ai/chat/b\n- 까닭: 재촉\n- 승인: [x]\n\n```글\n멈춘 것 같습니다\n```\n"
            "\n## 171 (claude-web-171)\n- 프로필: P2\n- 대화: 새 채팅\n- 까닭: 조사\n- 승인: [x]\n\n```글\n조사해 줘\n```\n")
    path = tmp_path / "drafts.md"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: path)
    monkeypatch.setattr(fm, "call", lambda *a, **k: pytest.fail("매니저를 부르면 안 됨"))
    return path


def test_drop_removes_only_the_unsent_draft_and_keeps_a_copy(tmp_path, monkeypatch, capsys):
    path = _two_unsent(tmp_path, monkeypatch)
    fm.cmd_drafts(["--unsent"])
    assert [ln[:2] for ln in capsys.readouterr().out.splitlines()] == ["1.", "2."]
    fm.cmd_drafts(["--drop", "164", "--why", "T184 끝남"])
    left = path.read_text(encoding="utf-8")
    assert "보낸 글" in left and "멈춘 것 같습니다" not in left and "조사해 줘" in left
    gone = (tmp_path / "drafts-dropped.md").read_text(encoding="utf-8")
    assert "멈춘 것 같습니다" in gone and "T184 끝남" in gone


def test_drop_refuses_sent_unknown_and_ambiguous(tmp_path, monkeypatch):
    path = _two_unsent(tmp_path, monkeypatch)
    before = path.read_text(encoding="utf-8")
    for bad in (["--drop", "999"], ["--drop"], ["--drop", "164", "171"], ["165", "--drop", "1"]):
        with pytest.raises(SystemExit):
            fm.cmd_drafts(bad)
    twice = before + before[before.index("\n## 164", before.index("보낸 글")):before.index("\n## 171")]
    path.write_text(twice, encoding="utf-8")
    with pytest.raises(SystemExit):
        fm.cmd_drafts(["--drop", "164"])
    assert path.read_text(encoding="utf-8") == twice


def test_new_task_chat_says_do_not_wait_but_questions_do_not():
    new = {"url": fm.NEW_CHAT, "text": "T185 학생 화면을 만들어 주세요."}
    assert fm.NO_WAIT_ASK in fm.outgoing_text(new)
    assert fm.NO_WAIT_ASK not in fm.outgoing_text({**new, "text": "조사해 줘"})
    assert fm.NO_WAIT_ASK not in fm.outgoing_text({**new, "url": "https://claude.ai/chat/a"})


def test_nameless_send_skips_old_approvals(tmp_path, monkeypatch, capsys):
    """끝난 일의 옛 승인 글(12-24 T119·T127·T184)은 이름을 불러야만 나간다(ISSUE-065)."""
    now = datetime.now()
    ago = lambda h: fm.approved_mark(now - timedelta(hours=h))
    block = "## {who}\n- 프로필: {key}\n- 대화: {url}\n- 까닭: {why}\n- 승인: {mark}\n\n```글\n{msg}\n```\n\n"
    drafts = tmp_path / "drafts.md"
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: state())
    for mark, why, goes in ((ago(0), "작전판 규칙", True), (ago(5), "작전판 규칙", False), ("[x]", "작전판 규칙", False),
                            (ago(5), "선생님 판단 — A", True), (ago(30), "선생님 판단 — A", False)):
        drafts.write_text(fm.DRAFTS_HEAD + "\n" + block.format(who="162", key="Profile 2", url=URL_B, why=why, mark=mark,
                                                               msg="1번으로 해 주세요."), encoding="utf-8")
        fm.cmd_send(["--dry-run", "--judged"])
        out = capsys.readouterr().out
        assert ("보낼 수 있음" in out) is goes, (mark, why, out)
        assert ("--drop" in out) is not goes
        fm.cmd_send(["--dry-run", "--judged", "162"])   # 이름을 부르면 오래됐어도 보냄
        assert "보낼 수 있음" in capsys.readouterr().out
    drafts.write_text(fm.approve_draft(filled(" "), fm.parse_drafts(filled(" "))[0]), encoding="utf-8")
    assert fm.stale_approval(fm.parse_drafts(drafts.read_text(encoding="utf-8"))[0]) == ""   # judge·--approve 가 시각을 남김


NOW = datetime(2026, 12, 24, 17, 40)


@pytest.mark.parametrize("messages, sent, expected", [
    ([("나", "여기도 밑에는 좋고 오후 5:28")], [], "17:28"),
    ([("나", "좋다"), ("Claude", "다행입니다. 오후 2:43")], [], ""),                       # 두 시간 넘음 — 뒤따른 답의 시각으로 앎
    ([("나", "검토해줘"), ("Claude", "봤습니다. 오후 5:30 5시간 사용량 제한의 90% 이상 사용됨 · 오후 8:50에 초기화")], [], "17:30"),
    ([("나", "이걸 스킬화해줄수 있나"), ("Claude", "네. 12월 23일 오후 4:50")], [], ""),       # 어제
    ([("나", "주소가 잘못된듯 오후 5:26"), ("나", "운영에 올라갔습니다(claude-code 확인, 17:36)")], [], "17:26"),   # 총괄 글은 건너뜀
    ([("나", "T5 시험을 고쳐 주세요. T5 시험을 고쳐 주세요. 끝에 상태 줄 오후 5:30")], ["T5 시험을 고쳐 주세요.\n끝에 상태 줄"], ""),
    # 화면에서 읽은 긴 글: 첫 문장 두 번·백틱과 목록 기호 없음·끝에 '메시지 접힘'(ISSUE-067)
    ([("나", "PR #296(feat: 쪽 범위 채우기)을 독립 검토해 주세요. )을 독립 검토해 주세요. 합치기는 하지 말고 검토 댓글까지만 남겨 주세요. "
             "저장소 맨 위 WORKER_START.md 를 읽고 시작합니다. 메시지 접힘 오후 5:30")],
     ["PR #296(`feat: 쪽 범위 채우기`)을 독립 검토해 주세요. 합치기는 하지 말고 **검토 댓글까지만** 남겨 주세요. - 저장소 맨 위 `WORKER_START.md` 를 읽고 시작합니다."], ""),
    ([("나", "PR #296 검토는 그만하고 다른 스킬의 이슈를 먼저 봐 주세요. 메시지 접힘 오후 5:30")],
     ["PR #296(`feat: 쪽 범위 채우기`)을 독립 검토해 주세요. 합치기는 하지 말고 **검토 댓글까지만** 남겨 주세요. - 저장소 맨 위 `WORKER_START.md` 를 읽고 시작합니다."], "17:30"),
    # 백틱 안 글이 화면에서 통째로 빠진 긴 글(ISSUE-072, 12-28 178·188)
    ([("나", "#320 재검토·합치기(38b461a9) 수고하셨습니다. 이어서 작성자 가 13:00 까지 사용량 대기 중이므로 아래 두 PR 을 이어받아( --rescue 성격) 고치고 "
             "푸시해 주세요. 이어받아 고치기 git fetch origin git merge origin/main 끝에 [상태] 하는 일 / 끝낸 것 / 다음 / 막힘 한 줄을 붙여 주세요. 메시지 접힘"),
      ("Claude", "했습니다. 오후 5:31")],
     ["#320 재검토·합치기(`38b461a9`) 수고하셨습니다. 이어서 작성자 `claude-web-185` 가 13:00 까지 사용량 대기 중이므로 아래 두 PR 을 이어받아(`--rescue` 성격) "
      "고치고 푸시해 주세요. 1. **PR #315(`task/T272-title-matcher`) 이어받아 고치기** - `git fetch origin` 후 `task/T272-title-matcher` 를 체크아웃하고 "
      "`git merge origin/main` 으로 `docs/worklog/claude-web-185.md` 를 풉니다. 끝에 `[상태] 하는 일 / 끝낸 것 / 다음 / 막힘` 한 줄을 붙여 주세요."], ""),
    ([("나", "보내기 방법을 바꾸고 한 번 더 확인하는 글입니다(할 일 없음). 한 마디만 답해 주세요. 오후 5:30")],   # 짧은 글에서 백틱이 빠짐
     ["보내기 방법을 바꾸고 한 번 더 확인하는 글입니다(할 일 없음). `확인` 한 마디만 답해 주세요."], ""),
    # 같은 낱말이 많아도 선생님이 새로 적으신 긴 글은 선생님 말씀
    ([("나", "#320 합치기는 그만하고 오늘은 수업 자료부터 먼저 봐 주세요. 사회 3단원 활동지에 들어갈 그림이 빠졌고 글자가 너무 작아서 뒤에 앉은 아이들이 "
             "못 읽습니다. 고치고 나서 인쇄 모양도 같이 확인해 주세요 오후 5:30")],
     ["#320 재검토·합치기 수고하셨습니다. 이어서 아래 두 PR 을 이어받아 고치고 푸시해 주세요. 끝에 상태 한 줄을 붙여 주세요. 합치기는 다른 창이 합니다. "
      "확인해 주세요."], "17:30"),
    ([("나", "계속 오후 5:30")], [], ""),                                                # 매니저도 저절로 보내는 말
    ([("나", "방금 친 말")], [], "방금"),
    ([], [], ""),
])
def test_teacher_words(messages, sent, expected):
    sent = [s.split("\n")[0] for s in sent]
    got = fm.teacher_words([{"who": w, "text": t} for w, t in messages], sent, NOW)
    assert got.startswith(expected) if expected else got == ""


def test_teacher_window_is_shown_and_not_sent_to(tmp_path, monkeypatch, capsys):
    """선생님이 쓰시는 창에는 send 가 새 대화도 답도 안 보내고, 선생님이 고른 것(--judged)만 보낸다(ISSUE-066)."""
    s = state()
    chat = {"messages": [{"who": "나", "text": f"크기가 안 맞네 {'오전' if datetime.now().hour < 12 else '오후'} "
                                               f"{datetime.now().hour % 12 or 12}:{datetime.now():%M}"}]}
    drafts = tmp_path / "drafts.md"
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    posted = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: posted.append(body) if m == "POST" else chat if "/api/chat" in p else s)
    for url in (URL_B, fm.NEW_CHAT):
        drafts.write_text(fm.DRAFTS_HEAD + f"\n## 162\n- 프로필: Profile 2\n- 대화: {url}\n- 새 대화인 까닭: 다른 일\n- 까닭: 규칙\n"
                          f"- 승인: {fm.approved_mark()}\n\n```글\n1번으로 해 주세요.\n```\n", encoding="utf-8")
        fm.cmd_send(["162"])
        assert "선생님이 직접 쓰시는 창" in capsys.readouterr().out and not posted
        fm.cmd_send(["162", "--judged", "--dry-run"])
        assert "보낼 수 있음" in capsys.readouterr().out
    card = fm.mark_teacher(fm.find_card(state(), "162"))
    assert any("🧑‍🏫" in ln for ln in fm.card_lines(card))
    assert "🧑‍🏫" in fm._recent(s)["162"]   # 노는 작업자에서도 빠짐


@pytest.mark.parametrize("work, body, warned", [
    ("- 맡길 일 T9 [대기] 시험 고치기", "", True),
    ("- 맡길 일이 없음 — 쉬게 두면 된다", "", False),
    ("- 맡길 일 T9 [대기] 시험 고치기", "## 한 일\n" + fm.ANSWERS_ONLY + "\n", False),
])
def test_check_asks_idle_reason_only_when_there_is_work(tmp_path, monkeypatch, capsys, work, body, warned):
    report = tmp_path / "홈페이지-20261224-1800.md"
    report.write_text("# 보고\n" + body, encoding="utf-8")
    for name, value in (("reports_dir", tmp_path), ("drafts_path", tmp_path / "d.md"), ("notes_path", tmp_path / "n.md")):
        monkeypatch.setattr(fm, name, lambda v=value: v)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "knowhow_path", lambda _g: tmp_path / "k.md")
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: {"groups": [{"name": "홈페이지", "cards": [{"name": "164"}]}]})
    monkeypatch.setattr(fm, "_recent", lambda _s: {})
    monkeypatch.setattr(fm, "idle_section", lambda *_a: ["### 홈페이지 — 놀고 있는 1: 164", work, "### 투자 — 놀고 있는 1: 170", "- 맡길 일 U1"])
    fm.cmd_check("홈페이지", report)
    assert ("[노는 작업자]" in capsys.readouterr().out) is warned


def test_send_keeps_draft_added_by_another_process_while_waiting(tmp_path, monkeypatch, capsys):
    """ISSUE-070 ①: send 가 기다리는 사이 다른 프로세스가 적은 칸을 덮어쓰지 않는다."""
    import subprocess
    import sys
    drafts = tmp_path / "drafts.md"
    drafts.write_text(
        fm.DRAFTS_HEAD + "\n## 162\n- 프로필: Profile 2\n- 대화: " + URL_B
        + "\n- 제목: T118 홈페이지\n- 까닭: 규칙\n- 승인: " + fm.approved_mark() + "\n\n```글\nT118 을 MR142 와 PR316 기준으로 진행해 주세요.\n```\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: {"ok": True} if m == "POST" else state())
    foreman_dir = str(Path(fm.__file__).resolve().parent)

    def fake_wait(*_a, **_k):
        script = (
            f"import sys; sys.path.insert(0, {foreman_dir!r}); from pathlib import Path; import foreman as fm; "
            f"p = Path({str(drafts)!r}); "
            "block = '\\n## 163\\n- 프로필: Profile 1\\n- 대화: https://claude.ai/chat/a\\n- 까닭: 규칙\\n- 승인: [x] 2026-12-28 10:00\\n\\n```글\\n둘째 일을 진행해 주세요.\\n```\\n'; "
            "fm.update_drafts(lambda cur: cur.rstrip('\\n') + '\\n' + block, p)"
        )
        r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        return "✉ 보냈습니다"

    monkeypatch.setattr(fm, "wait_result", fake_wait)
    fm.cmd_send(["162"])
    parsed = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    by_title = {d["title"]: d for d in parsed}
    assert by_title["162"]["sent"] is True
    assert "163" in by_title and by_title["163"]["approved"] is True and by_title["163"]["sent"] is False
    assert "python foreman.py done 162 T118" in capsys.readouterr().out


def test_send_picks_unsent_duplicate_and_explains_skips(tmp_path, monkeypatch, capsys):
    """ISSUE-070 ②: 같은 제목·같은 글이 여럿이면 안 보낸 칸을 골라 보내고, 건너뛸 때는 까닭을 찍는다."""
    drafts = tmp_path / "drafts.md"
    same_body = "같은 내용의 후속 작업을 계속 진행해 주세요."
    drafts.write_text(
        fm.DRAFTS_HEAD
        + f"\n## 162\n- 프로필: Profile 2\n- 대화: {URL_B}\n- 제목: 같은 제목\n- 까닭: 규칙\n"
        + f"- 승인: {fm.approved_mark()}\n- 보냄: 12-28 09:00 — ✉ 이전\n\n```글\n{same_body}\n```\n"
        + f"\n## 162\n- 프로필: Profile 2\n- 대화: {URL_B}\n- 제목: 같은 제목\n- 까닭: 규칙\n"
        + f"- 승인: {fm.approved_mark()}\n\n```글\n{same_body}\n```\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    posted = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: posted.append(body) if m == "POST" else state())
    monkeypatch.setattr(fm, "wait_result", lambda *_a, **_k: "✉ 다시 보냄")
    fm.cmd_send(["--resend", "162"])
    assert len(posted) == 1
    parsed = fm.parse_drafts(drafts.read_text(encoding="utf-8"))
    assert len(parsed) == 2 and all(d["sent"] for d in parsed)
    assert "다시 보냄" in drafts.read_text(encoding="utf-8")

    # 그 뒤 다시 부를 때는 보낼 것 없음 안내
    fm.cmd_send(["162"])
    assert "보낼 것 없음" in capsys.readouterr().out

    # 큐에 올랐다가 루프 중 이미 보냄으로 바뀐 경우도 말없이 continue 하지 않는다
    drafts.write_text(
        fm.DRAFTS_HEAD
        + f"\n## 162\n- 프로필: Profile 2\n- 대화: {URL_B}\n- 까닭: 규칙\n- 승인: {fm.approved_mark()}\n\n```글\n건너뜀 확인용 지시입니다.\n```\n",
        encoding="utf-8",
    )
    real_pick = fm.pick_matching_draft
    monkeypatch.setattr(fm, "pick_matching_draft", lambda ds, q, **kw: {**real_pick(ds, q, **kw), "sent": True, "sent_at": "12-28 10:00"})
    fm.cmd_send(["162"])
    out = capsys.readouterr().out
    assert "건너뜀" in out and "이미 보낸 칸" in out


def test_send_skips_draft_unapproved_while_waiting(tmp_path, monkeypatch, capsys):
    """ISSUE-079: 앞 칸을 보내는 동안 뒤 차례 칸의 승인 [x] 를 풀면 그 칸은 안 보낸다."""
    drafts = tmp_path / "drafts.md"
    block = "\n## {who}\n- 프로필: {profile}\n- 대화: {url}\n- 까닭: 규칙\n- 승인: {mark}\n\n```글\n{body}\n```\n"
    # send 는 아래 칸부터 보낸다 — 162 를 보내는 동안 164 의 승인을 푼다.
    drafts.write_text(
        fm.DRAFTS_HEAD
        + block.format(who="164", profile="Profile 4", url="https://claude.ai/chat/dddd", mark=fm.approved_mark(), body="둘째 일을 진행해 주세요.")
        + block.format(who="162", profile="Profile 2", url=URL_B, mark=fm.approved_mark(), body="첫째 일을 진행해 주세요."),
        encoding="utf-8",
    )
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    posted = []
    monkeypatch.setattr(fm, "call", lambda m, p, body=None: posted.append(body) if m == "POST" else state())

    def fake_wait(*_a, **_k):
        def unapprove(cur):
            head, sep, tail = cur.partition("\n## 164\n")
            return head + sep + re.sub(r"- 승인: .*", "- 승인: [ ]", tail, count=1)
        fm.update_drafts(unapprove, drafts)
        return "✉ 보냈습니다"

    monkeypatch.setattr(fm, "wait_result", fake_wait)
    fm.cmd_send(["162", "164"])
    assert len(posted) == 1
    by_title = {d["title"]: d for d in fm.parse_drafts(drafts.read_text(encoding="utf-8"))}
    assert by_title["162"]["sent"] is True
    assert by_title["164"]["sent"] is False and by_title["164"]["approved"] is False
    assert "164: 안 보냄 — 그사이 승인 [x] 가 풀림" in capsys.readouterr().out


def test_wait_keeps_waiting_when_one_looks_stuck_and_bundles_note(tmp_path, monkeypatch, capsys):
    """ISSUE-072 ③: 한 창(188)이 멈춘 듯해도 다른 창(179)은 계속 기다리고 끝에 묶어 알린다."""
    drafts = tmp_path / "drafts.md"
    drafts.write_text(fm.DRAFTS_HEAD, encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "WAIT_POLL", 0)
    monkeypatch.setattr(fm, "idle_section", lambda *_a: [])

    s1 = {"groups": [{"name": "G", "cards": [
        {"key": "P1", "name": "179", "worker": "w179", "hwnd": 1, "open": True, "kind": "run", "status": "답하는 중", "chat_url": URL_A},
        {"key": "P2", "name": "188", "worker": "w188", "hwnd": 2, "open": True, "kind": "stopped",
         "kind_note": "11분째 그대로 — 토큰 아님, 응답이 멈춘 듯('응답 중지' 뒤 다시 보내기)", "status": "메시지 없음", "chat_url": URL_B},
    ]}], "stuck": [{"key": "P2", "name": "188", "kind": "멈춤", "why": "화면 변화 없음"}]}
    s2 = {"groups": [{"name": "G", "cards": [
        {"key": "P1", "name": "179", "worker": "w179", "hwnd": 1, "open": True, "kind": "done", "status": "끝남", "last": "끝!", "chat_url": URL_A},
        s1["groups"][0]["cards"][1],
    ]}], "stuck": s1["stuck"]}
    seq = iter([s1, s2, s2])
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: next(seq))
    fm.cmd_wait(["179", "188", "--max", "1"])
    out = capsys.readouterr().out
    assert "끝난 작업자" in out and "179" in out
    assert "화면이 그대로 — GitHub 로 확인" in out and "188" in out
    assert "응답이 멈춘 듯" not in out


def test_wait_treats_busy_or_new_remote_commit_as_working(tmp_path, monkeypatch, capsys):
    """ISSUE-072 ③: 답하는 중 신호 또는 원격 가지 새 커밋이 있으면 '멈춘 듯'으로 단정하지 않는다."""
    import subprocess
    drafts = tmp_path / "drafts.md"
    drafts.write_text(fm.DRAFTS_HEAD, encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "WAIT_POLL", 0)
    monkeypatch.setattr(fm, "idle_section", lambda *_a: [])

    # 1) 답하는 중 신호가 있는 경우
    busy_card = {"key": "P2", "name": "188", "worker": "w188", "hwnd": 2, "open": True, "kind": "stopped",
                 "kind_note": "14분째 그대로 — 토큰 아님, 응답이 멈춘 듯('응답 중지' 뒤 다시 보내기)",
                 "status": "답하는 중", "chat_url": URL_B}
    assert fm.format_kind_note(busy_card) == "14분째 화면이 그대로 — GitHub 로 확인"
    s_busy = {"groups": [{"name": "G", "cards": [busy_card]}],
              "stuck": [{"key": "P2", "name": "188", "kind": "멈춤", "why": "화면 변화 없음"}]}
    # --max 0 으로 바로 끝내되 stuck 묶음이 아니라 '아직 일하는 중'으로 보고해야 한다.
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: s_busy)
    fm.cmd_wait(["188", "--max", "0"])
    out = capsys.readouterr().out
    assert "아직 일하는 중: 188" in out and "답하는 중 신호 있어 계속 기다림" in out

    # 2) 임시 bare git 저장소에 작업자 일지 새 커밋이 있는 경우
    import os
    import time
    origin = tmp_path / "origin.git"
    repo = tmp_path / "repo"
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@e.invalid"}
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, env=env, capture_output=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(repo)], check=True, env=env, capture_output=True)
    (repo / "docs" / "worklog").mkdir(parents=True)
    (repo / "docs" / "worklog" / "w188.md").write_text("# w188\n\n- 2026-12-28 10:00 시작\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, env=env, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "work"], cwd=repo, check=True, env=env, capture_output=True)
    subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=repo, check=True, env=env, capture_output=True)
    commit_card = {"key": "P2", "name": "188", "worker": "w188", "hwnd": 2, "open": True, "kind": "idle",
                   "kind_note": "14분째 그대로 — 토큰 아님, 응답이 멈춘 듯('응답 중지' 뒤 다시 보내기)",
                   "status": "메시지 없음", "chat_url": URL_B}
    s_commit = {"groups": [{"name": "G", "repo": str(repo), "cards": [commit_card]}],
                "stuck": [{"key": "P2", "name": "188", "kind": "멈춤", "why": "화면 변화 없음"}]}
    assert fm._worker_branch_has_new_commit(commit_card, s_commit, time.time() - 300) is True
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: s_commit)
    fm.cmd_wait(["188", "--max", "0"])
    out = capsys.readouterr().out
    assert "원격 가지에 새 커밋 있음 — 일하는 중으로 봄" in out
    assert "화면이 그대로 — GitHub 로 확인 — 기다리던 작업자" not in out


def test_wait_says_blocked_at_once_when_manager_knows_why(tmp_path, monkeypatch, capsys):
    """ISSUE-072 ③ 되돌림 막기: 로그인 풀림처럼 까닭이 분명한 막힘은 '답하는 중' 표시가 남아 있어도 '화면이 그대로' 로 흐리지 않는다."""
    drafts = tmp_path / "drafts.md"
    drafts.write_text(fm.DRAFTS_HEAD, encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "idle_section", lambda *_a: [])
    monkeypatch.setattr(fm, "_worker_branch_has_new_commit", lambda *_a: None)
    cards = [{"key": "P1", "name": "179", "worker": "w179", "hwnd": 1, "open": True, "kind": "run", "status": "답하는 중", "chat_url": URL_A},
             {"key": "P2", "name": "188", "worker": "w188", "hwnd": 2, "open": True, "kind": "stopped", "status": "메시지 없음", "chat_url": URL_B}]
    state = {"groups": [{"name": "G", "cards": cards}],
             "stuck": [{"key": "P1", "name": "179", "kind": "로그인 풀림", "why": "로그인이 풀린 화면입니다"},
                       {"key": "P2", "name": "188", "kind": "멈춤", "why": "화면 변화 없음"}]}
    monkeypatch.setattr(fm, "call", lambda *_a, **_k: state)
    fm.cmd_wait(["179", "188", "--max", "0"])
    out = capsys.readouterr().out
    assert "## 🧱 막힘 — 기다리던 작업자\n- 179 (w179): 로그인 풀림 — 로그인이 풀린 화면입니다" in out
    assert "## 🧱 화면이 그대로 — GitHub 로 확인 — 기다리던 작업자\n- 188" in out


def test_chat_and_brief_follow_only_manager_work_fields(tmp_path, monkeypatch, capsys):
    current = state()
    card = next(c for g in current["groups"] for c in g["cards"] if c["name"] == "164")
    card.update(work_no="T118", work_closed=False)
    monkeypatch.setattr(fm, "call", lambda _m, path, _body=None: current if path == "/api/state" else {"messages": []})
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "latest_report", lambda _g: None)
    monkeypatch.setattr(fm, "read_plan", lambda _g: "")
    monkeypatch.setattr(fm, "principles", lambda: "")
    monkeypatch.setattr(fm, "make_brief", lambda *_a: "base brief")
    fm.cmd_brief([])
    assert "T118" in capsys.readouterr().out
    fm.cmd_chat(["164"])
    assert "T118" in capsys.readouterr().out
    card["work_closed"] = True
    fm.cmd_brief([])
    assert "T118" not in capsys.readouterr().out
    fm.cmd_chat(["164"])
    assert "T118" not in capsys.readouterr().out


def _handover(tmp_path, monkeypatch, *, text="T118 이어서 해 주세요.", result="", dry=False, **source):
    """163 의 일을 164 가 이어받게 보내고, 찍힌 요청을 돌려준다. result 를 주면 그 결과로 곧바로 끝난다."""
    s = state()
    s["groups"][1]["cards"][0].update(source)
    drafts, posts = tmp_path / "drafts.md", []
    drafts.write_text(fm.DRAFTS_HEAD + f"\n## 164\n- 프로필: Profile 4\n- 대화: {fm.NEW_CHAT}\n- 제목: 이어받기\n- 새 대화인 까닭: 이어받기: 163 사용량 대기\n"
                      f"- 까닭: 규칙\n- 승인: {fm.approved_mark()}\n\n```글\n{text}\n```\n", encoding="utf-8")
    monkeypatch.setattr(fm, "drafts_path", lambda: drafts)
    monkeypatch.setattr(fm, "data_dir", lambda *_a: tmp_path)
    monkeypatch.setattr(fm, "mark_teacher", lambda c: c)
    monkeypatch.setattr(fm, "check_send", lambda *_a, **_k: "")
    monkeypatch.setattr(fm.time, "sleep", lambda _s: None)
    real = fm.wait_result
    monkeypatch.setattr(fm, "wait_result", lambda h, q, _t: result or real(h, q, 0.01))

    def call(m, _p, body=None):
        if m == "POST":
            posts.append(body)
            seq = len(s["log"]) + 1
            if body["action"] == "new_chat":
                s["log"].append({"seq": seq, "hwnd": 14, "text": "📌 164: 새 대화로 맡기기 — (30분까지 기다림)", "done": False})
            else:
                s["log"].append({"seq": seq, "hwnd": 0, "text": "닫음 1개 — 163 T118", "done": True})
        return s
    monkeypatch.setattr(fm, "call", call)
    fm.cmd_send(["164"] + (["--dry-run"] if dry else []))
    return s, lambda: [p for p in posts if p["action"] == "work_done"]


DONE_163 = {"action": "work_done", "group": "투자", "number": "T118", "only": "163", "why": "164 이 이어받음"}


@pytest.mark.parametrize("source", [{}, {"work_no": "T118", "work_closed": False}])
def test_handover_sent_records_the_previous_account(tmp_path, monkeypatch, capsys, source):
    _s, done = _handover(tmp_path, monkeypatch, result="✉ 첫 메시지를 보냈습니다", **source)
    assert done() == [DONE_163]
    out = capsys.readouterr().out
    assert "python foreman.py done 164 T118" in out and "닫음 1개 — 163 T118" in out


@pytest.mark.parametrize("extra", [
    {"result": "⚠ 입력칸 못 찾음 · 글은 안 넣음"}, {"dry": True},
    {"result": "✉ 첫 메시지를 보냈습니다", "work_no": "T99"},
    {"result": "✉ 첫 메시지를 보냈습니다", "work_no": "T118", "work_closed": True},
    {"result": "✉ 첫 메시지를 보냈습니다", "text": "이어서 봐 주세요."},
])
def test_handover_not_sent_or_other_work_records_nothing(tmp_path, monkeypatch, capsys, extra):
    _s, done = _handover(tmp_path, monkeypatch, **extra)
    assert done() == []
    out = capsys.readouterr().out
    assert ("foreman.py done" in out) == ("✉" in extra.get("result", "") and "text" not in extra)


@pytest.mark.parametrize("final, count", [("📌 164: '이어받기' 첫 메시지를 보냈습니다", 1), ("새 대화 건너뜀 — 프로젝트 모름", 0)])
def test_held_handover_is_recorded_once_after_it_is_really_sent(tmp_path, monkeypatch, capsys, final, count):
    s, done = _handover(tmp_path, monkeypatch)
    assert "python foreman.py done 164 T118" in capsys.readouterr().out
    fm.settle_waiting()
    assert done() == []                      # 아직 매니저가 들고 있다
    s["log"].append({"seq": 50, "hwnd": 14, "text": final, "done": True})
    fm.settle_waiting()
    fm.settle_waiting()
    assert done() == [DONE_163] * count


@pytest.mark.parametrize("dry,result", [(True, ""), (False, "✉ 첫 메시지를 보냈습니다")])
def test_send_scene_note_prints_once_for_trial_and_real_send(tmp_path, monkeypatch, capsys, dry, result):
    _handover(tmp_path, monkeypatch, text="로그인 화면에 확인 칸을 추가해 주세요.", dry=dry, result=result)
    assert capsys.readouterr().out.count("⚠ 화면 일인데") == 1


def test_wait_state_retries_and_preserves_previous_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(fm, "data_dir", lambda _skill: tmp_path)
    path = tmp_path / "wait_seen.json"
    path.write_text('{"older": "stamp"}', encoding="utf-8")
    original = Path.read_text
    calls = [0]

    def read_text(target, *args, **kwargs):
        if target == path and calls[0] < 2:
            calls[0] += 1
            raise PermissionError("brief lock")
        return original(target, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(fm.time, "sleep", lambda _delay: None)
    fm.mark_seen("new", "stamp")
    assert fm._json_file("wait_seen.json")[1] == {"older": "stamp", "new": "stamp"}
    fm.add_waited("worker", "stamp", 2)
    fm.add_waited("worker", "stamp", 3)
    assert fm._json_file("wait_spent.json")[1]["worker"]["min"] == 5
    assert calls[0] == 2
    monkeypatch.setattr(fm.os, "replace", lambda *_args: pytest.fail("같은 표시를 다시 저장했어요"))
    fm.mark_seen("new", "stamp")


def test_wait_state_unreadable_is_not_replaced_and_bad_json_is_preserved(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fm, "data_dir", lambda _skill: tmp_path)
    path = tmp_path / "wait_seen.json"
    path.write_text('{"older": "stamp"}', encoding="utf-8")
    before = path.read_bytes()
    original = Path.read_text
    clock = [0.0]

    def unreadable(target, *args, **kwargs):
        if target == path:
            raise PermissionError("held")
        return original(target, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", unreadable)
    monkeypatch.setattr(fm.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(fm.time, "sleep", lambda delay: clock.__setitem__(0, clock[0] + max(delay, 4)))
    fm.mark_seen("new", "stamp")
    assert path.read_bytes() == before and "저장하지 못했어요" in capsys.readouterr().out

    monkeypatch.setattr(Path, "read_text", original)
    path.write_text("{partial", encoding="utf-8")
    fm.mark_seen("new", "stamp")
    broken = list(tmp_path.glob("wait_seen.json.broken-*"))
    assert len(broken) == 1 and broken[0].read_text(encoding="utf-8") == "{partial"
    assert fm._json_file("wait_seen.json")[1] == {"new": "stamp"}


def test_wait_state_missing_file_starts_fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(fm, "data_dir", lambda _skill: tmp_path)
    fm.add_waited("worker", "stamp", 1)
    assert fm._json_file("wait_spent.json")[1] == {"worker": {"stamp": "stamp", "min": 1}}


@pytest.mark.parametrize("result, sent", [
    ("186 (x): 1분 동안 계속 사용 중이라 하지 않았습니다 — 다시 눌러 주세요", False),
    ("186 (x): 보냈는지 모름 — 그 창을 확인해 주세요", True),
])
def test_recently_sent_ignores_send_that_never_started(tmp_path, monkeypatch, result, sent):
    """ISSUE-083: 쓰시는 중이라 시작도 안 한 것은 '이미 보냄'이 아니다."""
    monkeypatch.setattr(fm, "data_dir", lambda *_: tmp_path)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    (tmp_path / "sent.log").write_text(f"[{now}] 186 https://claude.ai/chat/a\n보낼 글\n→ {result}\n\n", encoding="utf-8")
    assert fm._recently_sent("186", "보낼 글") is sent


def test_send_skips_a_chat_the_teacher_stopped():
    """크롬 프로필 ISSUE-299 — 세로줄에서 멈춘 대화에는 초안을 안 보낸다(새 대화·다른 대화는 그대로)."""
    draft = {"url": URL_A, "text": "이어서 표를 만들어 주세요", "why": "", "new_why": ""}
    card = {"hwnd": 1, "chat_url": URL_A, "work_url": URL_A, "halted": True}
    assert "멈춘 일" in fm.check_send(draft, card)
    assert "멈춘 일" in fm.check_send(draft, {**card, "hwnd": 0}, allow_closed=True)
    assert "멈춘 일" not in fm.check_send(draft, {**card, "halted": False})
    assert "멈춘 일" not in fm.check_send({**draft, "url": fm.NEW_CHAT, "new_why": "다른 일"}, card)
