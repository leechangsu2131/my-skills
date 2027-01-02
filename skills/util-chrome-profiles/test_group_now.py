"""ISSUE-232 그룹이 지금 하는 일 — 실제 답·작업표(2026-12-25 홈페이지·투자)에서 뽑은 꼴."""
from datetime import date, datetime, timedelta

import group_now as gn
import pytest

BOARD = {
    "tasks": {
        "T174": {"text": "(선생님 요청 2026-12-23) 글쓰기 연습장 3 「의견을 제시하는 글」: 문제 상황 찾기", "status": "완료(12-24)"},
        "T176": {"text": "(선생님 요청 2026-12-23) 교사용 관리 종합 페이지: 한 페이지에 모아", "status": "완료(12-24 닫음)"},
        "T177": {"text": "(선생님 요청 2026-12-23 「시작」) 내 그림 도장을 3D 공작소에 넣기: 제작 화면", "status": "진행(claude-web-166)"},
        "T184": {"text": "(제안, claude-code 12-24) 곱셈 연습 수모형 조작판 고치기: ① 단추 그림", "status": "완료(12-24)"},
        "T185": {"text": "(선생님 승인 2026-12-24) 학생 「시험 미션」 만들기(`docs/P.md`): 표", "status": "완료(12-24: MR !144·!146 합침)"},
        "T188": {"text": "(요청) 첫 화면 교사 칸 정리. T176 !135 가지 위에 쌓음", "status": "완료(12-24 합침 MR !139)"},
        "T191": {"text": "(선생님 요청 「라운지(방과후)」) 1단계: 방향 단추·키를 누르고 있으면 계속 걷기, 방 화면", "status": "진행"},
    },
    "merges": [{"subject": "[antigravity-1] Merge branch 'task/T184-mul-blocks' into 'main' (MR !142)"}],
}


@pytest.mark.parametrize("tid,name", [
    ("T174", "글쓰기 연습장 3 「의견을 제시하는 글」"), ("T177", "내 그림 도장을 3D 공작소에 넣기"),
    ("T185", "학생 「시험 미션」 만들기"), ("T191", "방향 단추·키를 누르고 있으면 계속 걷기, 방 화면")])
def test_topic_from_board_text(tid, name):
    assert gn.topic(BOARD["tasks"][tid]["text"]) == name


def test_merge_number_finds_its_own_job():
    index = gn.merge_index(BOARD)
    assert index[("MR", "142")] == "T184"      # 합침 커밋의 가지 이름
    assert index[("MR", "146")] == "T185"      # 상태 칸 'MR !144·!146'
    assert index[("MR", "135")] == "T176"      # 'T176 !135' — 그 말을 적은 T188 이 아니다


@pytest.mark.parametrize("card,job", [
    ({"chat_title": "MR !142", "first_title": "T184 곱셈 수모형 조작판 수정"}, ("T184", "곱셈 연습 수모형 조작판 고치기")),
    ({"chat_title": "학생 이미지 도장 제작", "task_now": "T177"}, ("T177", "내 그림 도장을 3D 공작소에 넣기")),
    ({"chat_title": "T17 · T30", "first_title": "아이스크림미디어 기업분석"}, ("", "아이스크림미디어 기업분석")),
    ({"chat_title": "MR !64 · T17", "first_title": "DART 오류 메시지 API 키 가리기 (MR !64)"}, ("", "DART 오류 메시지 API 키 가리기")),
    ({"chat_title": "", "closed": {"title": "라운지 개선 ✅"}}, ("", "라운지 개선")),
    ({"chat_title": "MR !999"}, ("", "MR !999")),
])
def test_job_of_card(card, job):
    assert gn.job_of(card, BOARD, gn.merge_index(BOARD)) == job
    assert gn.job_of(card, None)[1]             # 작업표가 없어도 이름은 있다


@pytest.mark.parametrize("card,tid,name,nos", [
    ({"chat_title": "MR !142", "first_title": "T184 곱셈"}, "T184", "곱셈 연습", ["!142", "T184"]),
    ({"chat_title": "T17 · T30", "first_title": "검토 (MR !64)"}, "", "검토", ["!64"]),
    ({"chat_title": "PR #295"}, "", "PR #295", []),            # 이름에 이미 있으면 되풀이 안 함
    ({"chat_title": "라운지"}, "", "라운지", []),
])
def test_numbers_beside_the_name(card, tid, name, nos):
    assert gn.numbers(card, tid, name) == nos


def test_number_is_shown_on_row_and_group_line(qapp):
    import side_bar as sb
    c = card("164", chat_title="MR !142", job={"id": "T184", "name": "곱셈 연습", "nos": ["!142", "T184"]}, task_now="T184")
    info = sb.card_line(c)
    assert info["task"] == "곱셈 연습" and info["hour"] == "!142" and "번호: !142 T184" in info["tooltip"]
    closed = sb.card_line({**c, "chat_title": "", "open": False, "closed": {"title": "PR289 검토 · T128"}})
    assert closed["hour"] == ""                                # 제목에 번호가 이미 있는 닫힌 창
    row = gn.lines([c], {}, set())[0]
    assert row["text"] == "164 · 곱셈 연습 (!142 T184)" and "!142 T184" in sb.NowLine(row, None).text().replace("\u2060", "")


def test_question_already_settled():
    merged = gn.merged_refs(BOARD)
    assert "이미 합쳐짐" in gn.settled_question("(먼저) MR !146을 합칠까요?", BOARD, merged)   # 165
    assert not gn.settled_question("MR !146 과 !999 를 합칠까요?", BOARD, merged)
    assert not gn.settled_question("MR !146 화면에서 어느 색이 좋을까요?", BOARD, merged)
    assert not gn.settled_question("합칠까요?", BOARD, merged)


@pytest.mark.parametrize("text,day", [
    ("답을 기다리고 있어요. 12월 1일 오전 6:10", "12/1"), ("끝. 12월 1일", "12/1"), ("끝. 12월 24일 오후 5:28", ""),
    ("끝. 오전 3:41", ""), ("마감은 12월 1일입니다", ""), ("끝. 12월 30일", "12/30")])
def test_old_day(text, day):
    assert gn.old_day(text, date(2026, 12, 25)) == day


@pytest.mark.parametrize("stamp,day", [("2026-12-20T18:36:38+09:00", "12/20"), ("2026-12-24T03:00", ""), ("", ""), (None, ""), ("모름", "")])
def test_old_stamp(stamp, day):
    assert gn.old_stamp(stamp, datetime(2026, 12, 25, 5)) == day


@pytest.mark.parametrize("text,at", [
    ("반영해줘” 12월 24일 오후 5:30", datetime(2026, 12, 24, 17, 30)), ("182가 합니다) 오전 4:03", datetime(2026, 12, 25, 4, 3)),
    ("끝. 오후 11:58", datetime(2026, 12, 24, 23, 58)), ("끝. 오전 12:10 주간 한도의 77%를 사용했습니다", datetime(2026, 12, 25, 0, 10)),
    ("끝. 12월 30일 오전 1:00", datetime(2025, 12, 30, 1, 0)), ("회의는 오후 3:00 입니다", None), ("", None)])
def test_said_at_reads_the_time_at_the_end(text, at):
    assert gn.said_at(text, datetime(2026, 12, 25, 5, 0)) == at


def card(name, kind="done", **more):
    return {"key": name, "name": name, "kind": kind, "open": True, "hwnd": int(name), **more}


def test_lines_join_people_on_the_same_job():
    ask = "선생님이 같이 정해 보자고 하신 질문이야. " * 4
    cards = [
        card("166", task_now="T177", job={"id": "T177", "name": "도장"}, chat_title="도장"),
        card("182", chat_title="MR !64 · T30", first_title="77 검토", job={"id": "", "name": "77 검토"}),
        card("181", chat_title="MR !64 · T17", first_title="DART 키 가리기 (MR !64)", job={"id": "", "name": "DART 키 가리기"}),
        card("171", job={"id": "", "name": "하이닉스 보류"}), card("172", "ask", job={"id": "", "name": "하이닉스 기준"}),
        card("189", "stopped", open=False, closed={"state": "interrupted"}, job={"id": "T193", "name": "별 줍기"}),
        card("163", fresh=True, job={"id": "T174", "name": "글쓰기"}), card("162", old="12/1", job={"id": "", "name": "정리"}),
        card("168", "run", job={"id": "", "name": "종합 페이지"}),
    ]
    infos = {
        "182": {"reply": "해주실 일 claude-web-1427 “!64 검토 댓글 반영해줘”", "mine": "검토해줘", "at": "2026-12-24T17:30"},
        "181": {"reply": "선생님 확인: 없음 (코드 확인은 182가 합니다)", "mine": "MR !64 의 검토 댓글을 네가 대신 반영해 줘", "at": "2026-12-25T04:03"},
        "171": {"mine": ask, "todo": "비율을 정하시면 됩니다"}, "172": {"mine": ask},
    }
    rows = gn.lines(cards, infos, {"166", "182", "181", "1427"})
    assert [(r["icon"], r["text"]) for r in rows] == [
        ("✍", "168 · 종합 페이지"),
        ("❓", "171·172 · 하이닉스 보류"),                 # 똑같이 시킨 말 = 같은 일
        ("🔗", "181 → 182 검토 차례 · DART 키 가리기"),    # 더 늦게 말한 181 의 말이 지금 상태
        ("🔨", "166 · 도장"),
        ("⏸", "189 · 별 줍기"),
        ("💤", "쉼 163"),
        ("🕰", "오래된 대화 162(12/1)"),
    ]
    assert cards[1]["job"]["name"] == "검토: DART 키 가리기"
    assert rows[2]["key"] == "182"                       # 누르면 다음 차례인 창


def test_seen_text_shows_the_day_when_not_today():
    assert gn.seen_text("2026-12-24T19:10", date(2026, 12, 25)) == "12/24 19:10"
    assert gn.seen_text("2026-12-25T04:51", date(2026, 12, 25)) == "04:51" and gn.seen_text("") == ""


def test_unread_windows_are_not_called_resting(monkeypatch):
    """12-25 05:03 다시 켠 직후: 가려진 창 32개가 모두 '쉼'(새 일을 줄 수 있음)으로 나왔다."""
    monkeypatch.setattr(gn, "seen_text", lambda stamp: stamp[11:16])   # 시험 날짜와 상관없이
    cards = [card(n, "unread", job={"id": "", "name": f"일 {n}"}) for n in ("163", "164", "168", "176")]
    infos = {"163": {"last": "끝남", "at": "2026-12-25T04:46"}, "168": {"last": "내 답 필요", "at": "2026-12-25T04:51"},
             "164": {"last": "답하는 중", "at": "2026-12-25T04:51"}, "176": {}}
    rows = gn.lines(cards, infos, set())
    assert [(r["icon"], r["text"]) for r in rows] == [
        ("❓", "168 · 일 168 · 04:51 기준"), ("❔", "아직 못 읽음 164·176"), ("💤", "쉼 163")]
    assert "아직 못 읽음" in rows[0]["tip"]


def test_lines_limit_and_empty():
    rows = gn.lines([card(str(n), "run", job={"id": "", "name": f"일 {n}"}) for n in range(100, 110)], {}, set())
    assert len(rows) == gn.LINE_MAX + 1 and rows[-1]["text"] == "외 3가지"
    assert gn.lines([], {}, set()) == []


def test_tabs_and_card_use_the_same_lines(tmp_path, monkeypatch, qapp):
    """매니저 길 그대로: 카드 → 그룹 줄 → 작업 탭·할 일 탭."""
    cp = pytest.importorskip("chrome_profiles")
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        state = mgr.dashboard_state()
        group = next(g for g in state["groups"] if g["cards"])
        assert isinstance(group["now"], list) and all("job" in c for c in group["cards"])
        line = {"icon": "🔗", "state": "next", "who": "181 → 182", "name": "DART", "text": "181 → 182 검토 차례 · DART",
                "tip": "다음 사람 차례", "key": group["cards"][0]["key"], "hwnd": 0}
        group["now"] = [line]
        todo = [{"text": "▶ 160: 이어서", "key": "a", "bundle": "returned", "who": "160"},
                {"text": "❓ 168: 종합 페이지 — 맞는지", "key": "b", "bundle": "ask", "who": "168"},
                {"text": "▶ 182: 이어서", "key": "c", "bundle": "returned", "who": "182"},
                {"text": "🕰 샤한", "key": "d", "bundle": "old", "who": "샤한(12/18)"}]
        state["todo"] = todo
        assert [r["text"] for r in cp.bundle_todo(todo)] == [
            "❓ 168: 종합 페이지 — 맞는지", "▶ 하던 일을 이을 수 있는 계정 2: 160 · 182", "🕰 오래된 물음 1: 샤한(12/18)"]
        monkeypatch.setattr(mgr, "dashboard_state", lambda *a, **k: state)
        if hasattr(mgr, "recent_dashboard_state"):
            monkeypatch.setattr(mgr, "recent_dashboard_state", lambda *a, **k: state)
        mgr.show()
        mgr.right_tabs.setCurrentIndex(0)
        mgr.refresh_task_tabs()
        tree = [mgr.task_tree.topLevelItem(i) for i in range(mgr.task_tree.topLevelItemCount())]
        assert any(r.childCount() and r.child(0).text(0) == "🔗 181 → 182 검토 차례 · DART" for r in tree)
        mgr.right_tabs.setCurrentIndex(1)
        mgr.refresh_task_tabs()
        first = mgr.todo_tree.topLevelItem(0)
        assert first.childCount() == 3 and first.child(0).text(0).startswith("❓ 168")
    finally:
        mgr.close()


def test_group_now_is_not_recomputed_until_something_changes(tmp_path, monkeypatch, qapp):
    pytest.importorskip("chrome_profiles")
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        calls = {"job": 0, "lines": 0}
        job_of, lines = gn.job_of, gn.lines
        monkeypatch.setattr(gn, "job_of", lambda *a: (calls.__setitem__("job", calls["job"] + 1), job_of(*a))[1])
        monkeypatch.setattr(gn, "lines", lambda *a: (calls.__setitem__("lines", calls["lines"] + 1), lines(*a))[1])
        mgr.task_boards = {"홈페이지": {**BOARD, "error": ""}}

        def cards():
            return [{**card("181", chat_title="MR !142", first_title="T184 곱셈"), "viewing": False, "hwnd": 0},
                    {**card("182", chat_title="MR !142", first_title="77 검토"), "viewing": False, "hwnd": 0, "task_now": ""}]

        first = cards()
        rows = mgr.add_group_now("홈페이지", first, [])
        again = cards()
        assert mgr.add_group_now("홈페이지", again, []) == rows and calls == {"job": 2, "lines": 1}
        assert [c["job"] for c in again] == [c["job"] for c in first]
        changed = cards()
        changed[0]["kind"] = "run"
        assert mgr.add_group_now("홈페이지", changed, []) != rows and calls == {"job": 2, "lines": 2}
        mgr.task_boards = {"홈페이지": {**BOARD, "tasks": {**BOARD["tasks"], "T184": {"text": "새 이름으로 바꾼 일", "status": "진행"}}, "error": ""}}
        renamed = cards()
        mgr.add_group_now("홈페이지", renamed, [])
        assert renamed[0]["job"]["name"] == "새 이름으로 바꾼 일"
    finally:
        mgr.close()


def test_settled_and_old_questions_leave_the_todo_list(tmp_path, monkeypatch, qapp):
    cp = pytest.importorskip("chrome_profiles")
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        key = "Profile 1"
        mgr.windows = {}
        monkeypatch.setattr(mgr, "is_claude_window", lambda _h: True)
        monkeypatch.setattr(cp, "win_title", lambda _h: "시험 미션 - Claude")
        monkeypatch.setattr(cp, "is_foreground_window", lambda _h: False)
        monkeypatch.setattr(mgr, "group_of", lambda _k: "홈페이지")
        mgr.task_boards = {"홈페이지": {**BOARD, "error": ""}}
        mgr.windows = {7: {"key": key, "chat_url": "https://claude.ai/chat/00000000-0000-0000-0000-000000000007", "folder": "x"}}

        def todo_and_card(text):
            mgr.replies = {7: {"status": "내 답 필요", "chat": {"messages": [{"who": "Claude", "text": text}], "streaming": False}}}
            todo = []
            return todo, mgr.dashboard_card(key, cp.datetime.now(), todo, group_name="홈페이지")

        todo, c = todo_and_card("해줄 일: MR !146을 합칠까요?")
        assert not [t for t in todo if t.get("bundle") in ("ask", "old")] and c["kind"] == "done" and "이미 합쳐짐" in c["kind_note"]
        todo, c = todo_and_card("해줄 일: MR !999를 합칠까요?")
        assert [t["bundle"] for t in todo] == ["ask"] and c["kind"] == "ask"
        old = cp.datetime.now() - cp.timedelta(days=9)
        todo, c = todo_and_card(f"MR !999를 합칠까요? {old.month}월 {old.day}일 오전 6:10")
        assert [t["bundle"] for t in todo] == ["old"] and c["old"] == f"{old.month}/{old.day}"
    finally:
        mgr.windows = {}
        mgr.close()


def test_returned_account_that_moved_on_is_not_a_todo(tmp_path, monkeypatch, qapp):
    """164: 멈췄던 옛 대화가 풀렸지만 그 뒤 다른 대화를 끝냄 — '다시 쓸 수 있어요'가 아니다."""
    cp = pytest.importorskip("chrome_profiles")
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        now = cp.datetime.now()
        mgr.cfg["returned_pauses"] = {"s": {"url": "old", "at": now.isoformat(timespec="minutes")}}
        mgr.cfg["chat_history"] = {"s": {"old": {"status": "일시 중지"}, "new": {"status": "끝남"}}}
        mgr.work_chats_records = {"s": {"url": "old"}}
        assert mgr.returned_with_work("s", "", now)
        mgr.work_chats_records = {"s": {"url": "new"}}
        assert not mgr.returned_with_work("s", "", now)
    finally:
        mgr.close()


def test_todo_says_whose_turn_when_someone_took_over(tmp_path, monkeypatch, qapp):
    """182 의 물음은 '1427에게 전하기'였지만 그 뒤 181 이 고쳤다 — 할 일도 그룹 줄과 같은 말을 해야 한다."""
    pytest.importorskip("chrome_profiles")
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        cards = [{**card("182", "ask", chat_title="MR !64", first_title="77 검토", ask_text="claude-web-1427 반영해줘"), "viewing": False},
                 {**card("181", chat_title="MR !64", first_title="DART 키 가리기 (MR !64)"), "viewing": False}]
        # 실제 화면은 when 이 비고 시각은 글 끝에만 있다(12-25 — '3시간 전'으로 쓴 시험은 통과하고 실제는 안 됐다)
        said = lambda mine, text, when: {"chat": {"streaming": False, "messages": [
            {"who": "나", "text": mine, "when": ""}, {"who": "Claude", "text": f"{text} {when}", "full": text, "when": ""}]}}
        # 날짜를 박아 두면 그 날 전후로 해(올해·작년)가 갈려 깨진다(ISSUE-297) — 지난 날짜를 오늘에서 센다
        day = lambda ago: f"{(d := datetime.now() - timedelta(days=ago)).month}월 {d.day}일"
        mgr.replies = {182: said("검토해줘", "해주실 일 claude-web-1427 에게 반영해줘", f"{day(3)} 오후 5:30"),
                       181: said("검토 댓글을 네가 반영해 줘", "고쳤습니다. 코드 확인은 182가 합니다", f"{day(2)} 오전 4:03")}
        mgr.profiles = {**mgr.profiles, "a": "181", "b": "182", "c": "1427"}
        ask = {"text": "❓ 182: 답이 필요해요", "key": "182", "hwnd": 182, "bundle": "ask", "who": "182"}
        rows = mgr.add_group_now("투자", cards, [ask])
        assert rows[0]["icon"] == "🔗" and rows[0]["passed"] == ["182"]
        assert ask["text"].startswith("🔗 181 → 182 검토 차례 · DART 키 가리기")
        mgr.replies[182] = said("검토해줘", "더 고칠까요?", f"{day(2)} 오전 9:10")      # 182 가 더 늦게 물었으면 그 물음 그대로
        ask["text"] = ""
        mgr.add_group_now("투자", cards, [ask])
        assert ask["text"].startswith("❓ 182: ")
    finally:
        mgr.replies = {}
        mgr.close()


@pytest.mark.parametrize("title,done", [
    ("T184 곱셈 수모형 조작판 수정", "T184"), ("MR !146 · T185", "!146·T185"), ("T184 · T177", ""),   # T177 은 진행 중
    ("T999 모르는 일", ""), ("오늘 수업", ""), ("MR !999", "")])
def test_board_done(title, done):
    assert gn.board_done(title, BOARD) == done


def test_unread_work_chat_is_finished_when_the_board_says_so(tmp_path, monkeypatch, qapp):
    """167: 하던 T190 대화는 안 읽혔지만 작업표에 완료, 창에는 끝난 T101 대화가 떠 있음."""
    cp = pytest.importorskip("chrome_profiles")
    from test_chrome_profiles_ui import _make_manager
    mgr = _make_manager(tmp_path, monkeypatch)
    try:
        key, base = "Profile 1", "https://claude.ai/chat/00000000-0000-0000-0000-00000000000"
        monkeypatch.setattr(mgr, "is_claude_window", lambda _h: True)
        monkeypatch.setattr(cp, "win_title", lambda _h: "T101 수업방 - Claude")
        monkeypatch.setattr(cp, "is_foreground_window", lambda _h: False)
        monkeypatch.setattr(mgr, "group_of", lambda _k: "홈페이지")
        mgr.task_boards = {"홈페이지": {**BOARD, "error": ""}}
        mgr.windows = {7: {"key": key, "chat_url": base + "1", "folder": "x"}}
        sid = mgr.sid(key)
        history = mgr.cfg.setdefault("chat_history", {})[sid] = {base + "2": {"title": "T184 곱셈"}, base + "1": {"title": "T101 수업방"}}
        mgr.work_chats_records = {sid: {"url": base + "2", "title": "T184 곱셈"}}
        top = {"url": base + "2", "title": "T184 곱셈", "unread": True, "running": False}
        mgr.recent_chats[key] = [top]
        mgr.recent_tops = {key: top}

        def shown(text):
            mgr.replies = {7: {"status": "끝남", "chat": {"streaming": False, "messages": [{"who": "Claude", "text": text, "full": text}]}}}
            return mgr.dashboard_card(key, cp.datetime.now(), [], group_name="홈페이지")

        c = shown("마쳤어요. 사용자가 결정하거나 해줄 일: 없음")
        assert c["kind"] == "done" and c["finished"] and c["fresh"] and "작업표에 T184 완료" in c["kind_note"]
        c = shown("이제 고치겠습니다")                           # 떠 있는 대화가 안 끝났으면 새 일로 옮기지 않는다
        assert c["finished"] and not c["fresh"]
        top["running"] = True
        assert shown("해줄 일: 없음")["kind"] == "idle"          # 지금 일하는 중
        top["running"] = False
        history[base + "2"]["status"] = "내 답 필요"
        assert shown("해줄 일: 없음")["kind"] == "ask"           # 물음이 남은 것을 봤으면 그대로
        history[base + "2"].pop("status")
        history[base + "2"]["title"] = "T177 도장"
        assert not shown("해줄 일: 없음")["finished"]            # 작업표에서 진행 중
    finally:
        mgr.windows, mgr.replies = {}, {}
        mgr.close()
