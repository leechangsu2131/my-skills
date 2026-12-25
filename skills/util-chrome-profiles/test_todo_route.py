"""답에 적힌 할 일을 누가 할지 나누기 (ISSUE-246). 문장은 실제 답의 꼴만 따르고 내용은 지어낸 것."""
import json

import pytest

import todo_route as tr

DONE = {("MR", "12"): "12-03 10:20 합쳐짐", ("PR", "34"): "닫힘", ("MR", "56"): "열림"}


def kinds(full, me="101", names=("101", "102"), states=None):
    return [(t.kind, t.why) for t in tr.route(full, me, names, states or {})]


@pytest.mark.parametrize("full, want", [
    ("다 했습니다.\n사용자가 결정하거나 해줄 일: 없음", []),
    ("선생님 확인: 지금 볼 것은 없음 (목록은 문서에 있음)", []),
    ("[상태] 하는 일: 없음 / 끝낸 것: MR !12 합침 / 다음: 없음(이 일 하나만) / 막힘: 없음", []),
    ("[상태] 하는 일: 노트 / 끝낸 것: 저장 / 다음: 자리 시험(원하실 때) / 막힘: 없음", []),
    ("해주실 일\n• MR(병합 요청) 번호: !12 (병합 완료, 가지 삭제)", []),
    ("새 도구 collect.py 를 T12 에 넣었고 시험 63개가 통과합니다.\n확인해 주세요 라는 안내 글도 고쳤습니다.", []),   # 끝맺음 밖의 글은 뽑지 않는다
    ("사용자가 결정하거나 해줄 일:\n[상태] 하는 일: 가 / 다음: 없음 / 막힘: 없음", [("teacher", "목록을 못 읽음")]),
    ("해주실 일\n• 회의 이름이 맞나요? 맞으면 그대로 둡니다.", [("teacher", "")]),
    ("해주실 일\n• 병합 완료 표시를 남길지 정해 주세요.", [("teacher", "")]),
    ("해주실 일\n• 결과를 학부모 문자로 보내 주세요.", [("teacher", "조심할 낱말")]),
    ("해주실 일\n• 라벨 사진을 보내 주시고 크기를 알려 주세요.", [("teacher", "")]),
    ("해주실 일\n• python clean.py --all 로 옛 기록 삭제를 실행해 주세요.", [("teacher", "조심할 낱말")]),
    ("선생님 확인: 목록에서 학년 칸을 보시면 됩니다.", [("optional", "")]),
    ("선생님 확인: 교사 PC에서 count.py를 한 번 돌린 뒤 0건인 줄이 있는지 봐 주세요.", [("pc", ""), ("teacher", "앞 일 뒤에")]),
    ("[상태] 하는 일: 없음 / 끝낸 것: !12 검토 / 다음: 사용자 PC --check, 결과에 [경고]가 있으면 알려 주기 / 막힘: 없음", [("pc", "")]),
    ("해주실 일\n• 저장소를 받을 수 있는 작업자(예: 코드)에게 「T9 시험해 줘」라고 맡겨 주세요.", [("other", "")]),
    ("해주실 일\n• claude-web-102에게 “시트를 다시 읽어 줘”라고 전해 주세요.", [("tell", "")]),
    ("해주실 일\n• 999에게 “시트를 다시 읽어 줘”라고 전해 주세요.", [("teacher", "모르는 이름")]),
    ("해주실 일\n• 101에게 “이어서”라고 전해 주세요.", []),
])
def test_free_text(full, want):
    assert kinds(full, states=DONE) == want


@pytest.mark.parametrize("item, states, want", [
    ("「MR !12 시험하고 통과하면 합쳐줘」라고 전해 주세요.", DONE, ("settled", "12-03 10:20 합쳐짐")),
    ("#34(문구)는 다른 작업자가 합치거나 PC에서 합쳐도 돼요.", DONE, ("settled", "닫힘")),
    ("!56 을 검토하고 합쳐 주세요.", DONE, ("merge", "")),
    ("!56 을 검토하고 합쳐 주세요.", {}, ("merge", "상태 모름")),
    ("!12 와 !56 을 합쳐 주세요.", DONE, ("merge", "")),   # 하나라도 남았으면 끝난 것이 아니다
    ("선생님이 바뀐 줄을 보신 뒤 “!56 합쳐 줘”라고 하시면 됩니다.", DONE, ("teacher", "선생님이 보신 뒤 합치기")),
    ("MR !12 (노트): 아직 합치지 않고 남아 있습니다.", DONE, ("settled", "12-03 10:20 합쳐짐")),
])
def test_merge_asks_follow_the_real_state(item, states, want):
    assert kinds("해주실 일\n• " + item, states=states) == [want]


def test_settled_ask_does_not_swallow_the_command_beside_it():
    got = tr.route("해주실 일\n• MR !12 가 검토를 기다립니다. PC의 --selftest 실행은 직접 해 주셔야 합니다.", states=DONE)
    assert [t.kind for t in got] == ["pc", "settled"]


def test_status_next_is_not_counted_twice_but_merge_stays():
    full = "[상태] 하는 일: 가 / 끝낸 것: MR !56 / 다음: 실제 태블릿 확인 / 막힘: 없음\n선생님 확인: 태블릿에서 별명이 그대로인지 봐 주세요."
    assert kinds(full) == [("teacher", "")]
    full = "[상태] 하는 일: 가 / 끝낸 것: MR !56 / 다음: 총괄이 보고 합치기 / 막힘: 없음\n선생님 확인: 4곳을 보시면 됩니다."
    assert kinds(full, states=DONE) == [("merge", ""), ("optional", "")]


def test_number_from_whole_reply_only_when_single():
    tail = "\n[상태] PR 올림, 검토 대기"
    assert tr.route("PR #56 을 올렸습니다." + tail)[0].what == "PR #56"
    assert tr.route("#55 를 보고 #56 을 올렸습니다." + tail)[0].why == "번호를 못 찾음"


def test_names_with_underscore_are_kept():
    assert "build_catalog.py" in tr.route("해주실 일\n• PC에서 `build_catalog.py --check` 를 돌려 주세요.")[0].what


FORM = """끝났습니다. 해주실 일: 이 줄은 무시
[할 일]
- 합치기: !12 | 시험하고 통과하면
• 전하기：102 | 시트를 다시 읽어 달라고
- 다른 작업자: T9 시험
- PC: python x.py --check | 경고가 있으면 알려 주기
- 선생님: 태블릿에서 별명 보기
- 기타: 무언가
- PC: 결과를 메일로 보내기"""


def test_form_wins_over_free_text():
    got = tr.route(FORM, "101", ("101", "102"), DONE)
    assert [(t.kind, t.who, t.why) for t in got] == [
        ("settled", "", "12-03 10:20 합쳐짐"), ("tell", "102", ""), ("other", "", ""), ("pc", "", ""),
        ("teacher", "", ""), ("teacher", "", "형식을 못 읽음"), ("teacher", "", "조심할 낱말")]
    assert got[1].what == "시트를 다시 읽어 달라고"


def test_form_nothing_and_empty():
    assert tr.route("[할 일]\n- 없음") == []
    assert tr.route("**[할 일]**\n")[0].why == "목록을 못 읽음"


def _call(replies):
    def call(path):
        assert path.startswith(("/api/state", "/api/chat?hwnd=")), path   # 읽기만
        if path == "/api/state":
            return {"groups": [{"name": "홈페이지", "cards": [{"hwnd": i, "name": n, "kind": k, "ask_short": a} for i, (n, k, a, _) in enumerate(replies, 1)]}]}
        return {"messages": [{"who": "Claude", "full": replies[int(path.split("=")[1]) - 1][3]}]}
    return call


def test_read_all_asks_state_once_and_keeps_bare_questions():
    asked = []
    rows = tr.read_all(_call([("101", "ask", "합칠까요", "해주실 일\n• MR !12 합쳐 주세요."), ("102", "ask", "몇 번입니까?", "후보는 셋입니다. 몇 번입니까?"),
                              ("103", "done", "", "인사만 했습니다."), ("104", "done", "", "해주실 일\n• !12 합쳐 주세요.")]),
                       lambda g, r: asked.append((g, r)) or "12-03 10:20 합쳐짐")
    assert asked == [("홈페이지", ("MR", "12"))]
    assert [[(t.kind, t.why) for t in r["todos"]] for r in rows] == [
        [("settled", "12-03 10:20 합쳐짐")], [("teacher", "물음으로 끝남")], [], [("settled", "12-03 10:20 합쳐짐")]]


def test_unknown_state_is_never_called_done(monkeypatch):
    monkeypatch.setattr(tr.merge_watch, "fetch_mr", lambda *a, **k: (_ for _ in ()).throw(OSError("끊김")))
    assert tr.ref_state("홈페이지", ("MR", "12")) == "" and tr.ref_state("없는 그룹", ("MR", "12")) == ""


def test_md_is_onepage_form():
    md = tr.to_md([{"group": "가", "name": "101", "todos": tr.route(FORM, "101", ("102",), DONE)}])
    assert md.startswith("# 선생님이 하실 일은 3개입니다") and "## 표: 이미 됨" in md
    json.dumps(md)
