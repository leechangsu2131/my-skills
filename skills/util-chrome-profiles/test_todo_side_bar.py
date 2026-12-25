"""답에 적힌 할 일이 세로줄에 보이고, 끝난 부탁은 빠지나 (ISSUE-246 2단계)."""
import pytest

import chrome_profiles as cp
import side_bar
import todo_route
from test_chrome_profiles_ui import _make_manager, qapp  # noqa: F401

FORM = "다 고쳤습니다.\n[할 일]\n{}\n오후 8:40"


def _chat(full, mine="해 줘"):
    text = "\n".join(ln for ln in full.splitlines() if ln[:1] not in "•-")   # 화면의 text 에는 목록 글이 빠진다
    return {"streaming": False, "messages": [{"who": "나", "text": mine}, {"who": "Claude", "text": text, "full": full}]}


@pytest.mark.parametrize("rows, left, status, ready", [
    ("• 없음", [], "끝남", True),
    ("• 봐도 됨: 새 화면", [], "끝남", True),
    ("• 선생님: 회의 이름이 맞는지", ["회의 이름이 맞는지"], "내 답 필요", False),
    ("• 합치기: !159\n• 선생님: 이름 정하기", ["합치기: !159", "이름 정하기"], "내 답 필요", False),
    ("• PC: python a.py 돌리기", ["PC: python a.py 돌리기"], "내 답 필요", False),
])
def test_form_decides_status(rows, left, status, ready):
    full = FORM.format(rows)
    assert todo_route.form_left(full) == left
    assert cp.reply_status(_chat(full)) == status
    assert cp.chat_ready(_chat(full)) is ready
    assert cp.close_state(_chat(full)) == ("asking" if left else "done")
    assert bool(cp.extract_ask_sentence(full, 240)) is bool(left)


def test_form_beats_words_above_it():
    """위에 '정해 주세요'가 있어도 묶음이 없음이면 끝난 것이다."""
    full = FORM.format("• 없음").replace("다 고쳤습니다.", "이름을 정해 주세요라는 문구를 넣었습니다.")
    assert cp.reply_status(_chat(full)) == "끝남"


def test_form_heading_without_rows_falls_back():
    assert todo_route.form_left("끝\n[할 일]\n오후 8:40") is None


@pytest.fixture
def manager(qapp, tmp_path, monkeypatch):  # noqa: F811
    m = _make_manager(tmp_path, monkeypatch)
    m.profiles = {"K": "163 (a@b)", "J": "182 (c@d)"}
    monkeypatch.setattr(m, "group_of", lambda key: "홈페이지")
    monkeypatch.setattr(m, "worker_name", lambda key: "")
    return m


ASK = "MR !159 를 올렸습니다.\n사용자가 결정하거나 해줄 일:\n• 시험할 수 있는 채팅에 「MR !159 합쳐줘」라고 해 주세요."


def test_settled_only_when_really_merged(manager):
    assert manager.settled_todos("K", None, ASK) == ""   # 아직 안 물어봄 — 모르면 그대로 보인다
    manager._todo_states = {("홈페이지", ("MR", "159")): ("열림", 1.0)}
    assert manager.settled_todos("K", None, ASK) == ""
    manager._todo_states = {("홈페이지", ("MR", "159")): ("12-25 15:54 합쳐짐", 1.0)}
    assert "합쳐짐" in manager.settled_todos("K", None, ASK)


def test_settled_when_the_check_line_says_nothing_now(manager):
    """163 의 진짜 답 모양 — 끝 줄에 번호가 없다."""
    manager._todo_states = {("홈페이지", ("MR", "159")): ("12-25 15:54 합쳐짐", 1.0)}
    full = ASK + "\n선생님 확인: 지금은 없음 (합친 뒤 교사 화면에서 이야기방이 열리는지 보시면 됩니다.)"
    assert "합쳐짐" in manager.settled_todos("K", None, full)


def test_settled_keeps_another_question(manager):
    manager._todo_states = {("홈페이지", ("MR", "159")): ("12-25 15:54 합쳐짐", 1.0)}
    assert manager.settled_todos("K", None, "[상태] 끝낸 것: x / 다음: !159 합치기 / 막힘: 없음\n이름을 가나로 할까요?") == ""


def test_teacher_todos_of_a_finished_reply(manager):
    full = "정리했습니다.\n선생님 확인: 태블릿에서 글이 보이는지"
    assert manager.teacher_todos("K", None, _chat(full)) == ["태블릿에서 글이 보이는지"]
    assert manager.teacher_todos("K", None, _chat("정리했습니다.\n선생님 확인: 없음")) == []


def test_due_refs_skip_known_ends(manager):
    manager.windows = {1: {"key": "K"}}
    manager.shown_reply = lambda hwnd: {"chat": _chat(ASK)}
    k = ("홈페이지", ("MR", "159"))
    assert manager.todo_refs_due(1000.0) == [k]
    manager._todo_states = {k: ("열림", 990.0)}
    assert manager.todo_refs_due(1000.0) == [] and manager.todo_refs_due(1990.0) == [k]
    manager._todo_states = {k: ("12-25 15:54 합쳐짐", 0.0)}
    assert manager.todo_refs_due(9999.0) == []


def test_failed_lookup_keeps_unknown(manager):
    k = ("홈페이지", ("MR", "159"))
    manager._on_todo_refs((True, {k: ""}, None, 1))
    assert manager._todo_states[k][0] == ""
    manager._on_todo_refs((True, {k: "열림"}, None, 1))
    manager._on_todo_refs((True, {k: ""}, None, 1))
    assert manager._todo_states[k][0] == "열림"


def _card(**kw):
    return {"kind": "done", "open": True, "name": "184", "chat_url": "u", "key": "K", "hwnd": 1, **kw}


def test_side_bar_rows():
    def names(*cards):
        return [r["text"] for r in side_bar.ask_rows([{"name": "옵시디언", "cards": list(cards)}])[0]]
    assert names(_card()) == []
    assert names(_card(mine=["이름 확인"], ask_short="이름 확인")) == ["? 184 이름 확인"]
    assert names(_card(mine=["이름 확인"], put_away=True)) == []
    assert names(_card(kind="ask", put_away=True)) == []
    assert names(_card(mine=["이름 확인"], old="12/20")) == []


def test_did_button_hides_until_a_new_reply(manager, monkeypatch):
    saved = []
    monkeypatch.setattr(manager, "save", lambda *a, **k: saved.append(1))
    full = "정리했습니다.\n선생님 확인: 태블릿에서 보기"
    manager._put_away_todo({"key": "K", "name": "163", "reply_full": full + "\n오후 8:40"})
    mark = manager.cfg["todo_did"][manager.sid("K")]
    assert saved and mark == cp.reply_mark(full)   # 이튿날 시각 글이 바뀌어도 같은 답
    assert mark != cp.reply_mark("다시 고쳤습니다.\n선생님 확인: 글씨 크기")
