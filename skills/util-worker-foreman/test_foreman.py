"""작업반장 시험 — 가짜 현황판 상태만 쓴다. 진짜 매니저에 묻거나 보내지 않는다."""
from datetime import datetime

import pytest

import foreman as fm

URL_A = "https://claude.ai/chat/aaaa"
URL_B = "https://claude.ai/chat/bbbb"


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
            {"name": "투자", "cards": [
                {"key": "Profile 3", "name": "163", "kind": "idle", "open": False},
                {"key": "Profile 4", "name": "164", "kind": "done", "kind_note": "답이 끝남", "status": "끝남",
                 "hwnd": 14, "open": True, "chat_url": "https://claude.ai/chat/dddd", "chat_title": "끝"},
            ]},
        ],
        "todo": [{"text": "❓ 162: 질문으로 끝남"}],
        "log": [],
    }


def test_brief_orders_by_need_and_folds_idle():
    text = fm.make_brief(state(), datetime(2026, 12, 9, 23, 0))
    ask, done, run = text.index("### 162"), text.index("### 164"), text.index("### 161")
    assert ask < done < run   # 답 필요 → 끝남 → 일하는 중
    assert "하는 일: T1 만들기 / 막힘: 권한" in text and "저장소: T1 브랜치 푸시됨" in text
    assert "## · 쉬는 중 1" in text and "### 163" not in text   # 쉬는 것은 한 줄로
    assert "### 163" in fm.make_brief(state(), datetime(2026, 12, 9), show_all=True)


def test_drafts_added_once_only_for_open_cards_needing_answer():
    text, added = fm.add_drafts("", state())
    assert added == ["162", "164"]   # 일하는 중·닫힌 것은 칸 없음
    again, added2 = fm.add_drafts(text, state())
    assert added2 == [] and again == text   # 같은 프로필·같은 대화 칸이 있으면 안 더함
    drafts = fm.parse_drafts(text)
    assert [d["key"] for d in drafts] == ["Profile 2", "Profile 4"]
    assert all(not d["approved"] and not d["text"] for d in drafts)   # 자리 글은 빈 글로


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


@pytest.mark.parametrize("change, why", [
    (lambda c: c.update(chat_url=URL_A), "대화가 초안 때와 다름"),
    (lambda c: c.update(status="답하는 중"), "답하는 중"),
    (lambda c: c.update(hwnd=None), "열려 있지 않음"),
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


def test_manager_off_is_reported(tmp_path):
    with pytest.raises(fm.ManagerOff):
        fm.call("GET", "/api/state", info_path=tmp_path / "없음.json")
