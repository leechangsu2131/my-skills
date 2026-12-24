"""ISSUE-231 잘못 읽은 진짜 답 모음 — 판정을 고칠 때마다 전부 다시."""
import json
from datetime import datetime

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("win32gui")

import chrome_profiles as cp
import reply_cases as rc
from test_chrome_profiles_ui import _make_manager

DONE = "작업 마쳤습니다.\n사용자가 결정하거나 해줄 일: 없음"


def test_real_replies_are_all_still_read_right():
    """선생님 PC 에 모아 둔 진짜 답 전부. 틀리면 그 판정 고침이 앞의 것을 깨뜨린 것이다."""
    cases = rc.load()
    if not cases:
        pytest.skip("모아 둔 답이 없는 PC")
    bad, _notes = rc.check(cases)
    assert not bad, "\n" + "\n".join(bad)


def test_check_separates_new_mistakes_from_known_ones():
    right = {"id": "a", "text": DONE, "want": {"상태": "끝남", "새일": "예", "할일": "없음"}}
    miss = {"id": "b", "text": DONE, "want": {"상태": "내 답 필요"}}
    bad, notes = rc.check([right, miss, {**miss, "id": "c", "known": True}, {**right, "id": "d", "known": True}])
    assert len(bad) == 1 and bad[0].startswith("b ") and "'내 답 필요' 여야 하는데 '끝남'" in bad[0]
    assert "아직 못 고친 것 — c" in notes[0] and "이제 맞음" in notes[1]


def test_not_value_only_rejects_that_value():
    assert rc.wrong({"text": DONE, "want": {"맺음": "!midway"}}) == {}
    assert "맺음" in rc.wrong({"text": DONE, "want": {"맺음": "!finished"}})


@pytest.mark.parametrize("items", [[], ["상태=완료"], ["몰라=예"]])
def test_want_must_be_known_words(items):
    with pytest.raises(ValueError):
        rc.parse_want(items)


def test_same_reply_is_kept_once(tmp_path):
    path = tmp_path / "cases.jsonl"
    rc.save_case({"text": "답  하나", "mine": "응", "want": {"상태": "끝남"}}, path)
    rc.save_case({"text": "답 하나", "mine": "응", "want": {"상태": "내 답 필요"}}, path)
    assert [c["want"] for c in rc.load(path)] == [{"상태": "내 답 필요"}]


def test_done_line_after_todo_none_is_not_midway():
    """194·198: 앞머리 '시작하겠습니다' 가 남아 있어도 '해줄 일: 없음' + [상태] 완료 면 끝난 것."""
    text = "카드 8장을 시작하겠습니다.\n" + DONE + "\n[상태] T123 완료: 8권 채움, 남은 일 없음 오후 1:01"
    assert cp.reply_finish_state(text)[0] == "finished"
    assert cp.reply_finish_state("카드 8장을 시작하겠습니다.")[0] == "midway"


@pytest.mark.parametrize("text,state", [
    ("이 칸도 고치겠습니다. 구조 확인 중. 작은 정사각형으로 고쳤습니다. 새로고침해 보세요.", ""),   # 166 — 하겠다 뒤에 했다
    ("시험이 통과했습니다. 이제 올리겠습니다.", "midway"),                                          # 했다 뒤에 하겠다 = 아직
    ("전체 시험을 돌리는 중입니다. 앞의 3개는 통과했습니다.", "midway"),                              # 돌고 있는 것은 그대로 진행 중
    ("시트에 둘 비율을 정하시면 됩니다.", "asking"),                                                # 171
    ("해주실 일\n182 에게 「검토해줘」", "asking"),                                                  # 182
    ("막힘으로 두었습니다. 해주실 일 182 “검토해줘”", "asking"),
    ("모두 끝났습니다. 해주실 일 없습니다.", "finished"),
])
def test_promise_then_done_is_done(text, state):
    assert cp.reply_finish_state(text)[0] == state


def test_problem_report_keeps_what_was_read(qapp, monkeypatch, tmp_path):
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        mgr.windows = {7: {"key": "P1", "folder": "P1"}, 8: {"key": "P2", "folder": "P2"}}
        mgr.profiles = {"P1": "163 (Chrome)", "P2": "164"}
        mgr.replies = {7: {"status": "끝남", "chat": {"messages": [{"who": "나", "text": "좋다"}, {"who": "Claude", "text": "네", "full": "네."}]}},
                       8: {"status": "메시지 없음", "chat": {"messages": []}}}
        rows = mgr._problem_report_snapshot(datetime(2026, 12, 25, 5, 0))["replies"]
        assert rows == [{"name": "163", "shown": "끝남", "text": "네", "full": "네.", "mine": "좋다"}]
        monkeypatch.setattr(cp, "_run_git_readonly", lambda *a, **k: "")
        name, folder = cp.write_problem_report(tmp_path, {"replies": rows}, writer_cfg_path=tmp_path / "config.json", repo_root=tmp_path)
        assert json.loads((folder / "replies.json").read_text(encoding="utf-8")) == rows
        assert "replies" not in json.loads((folder / "state.json").read_text(encoding="utf-8"))
        monkeypatch.setattr(rc.data_paths, "data_dir", lambda _s, *sub, create=True: tmp_path.joinpath(*sub))
        assert rc.from_report(name, "163")["mine"] == "좋다" and rc.from_report(name, "없음") == {}
    finally:
        mgr.windows, mgr.replies = {}, {}
        mgr.deleteLater()
