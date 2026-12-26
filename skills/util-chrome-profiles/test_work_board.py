"""ISSUE-069: 작업판 상태 줄 · 할 일 목록."""
from datetime import datetime, timedelta

import work_board as wb


def test_parse_status_line_variants():
    text = "작업을 마쳤습니다.\n\n**[상태]** 하는 일: 매매일지 정리 / 끝낸 것: 11월분 입력 / 다음: 12월분 / 막힘: 없음"
    assert wb.parse_status(text) == {"doing": "매매일지 정리", "done": "11월분 입력", "next": "12월분", "blocked": ""}
    # 마지막 줄이 이김, | 구분, 빠진 칸은 빈칸, 주소 속 / 는 안 자름
    text = "[상태] 하는 일: 옛것\n…\n> [상태] 하는일: 홈페이지 https://a.b/c | 막힘: 로그인 필요"
    assert wb.parse_status(text) == {"doing": "홈페이지 https://a.b/c", "done": "", "next": "", "blocked": "로그인 필요"}
    assert wb.parse_status("상태 줄 없음") is None
    assert wb.parse_status("[상태] 아무 말") is None
    assert wb.STATUS_HINT.splitlines()[-1].startswith("[상태]")
    assert wb.parse_status(wb.STATUS_HINT) == {"doing": "", "done": "", "next": "", "blocked": ""}   # 틀 그대로는 빈칸


def test_todo_add_assign_auto_done_and_view():
    now = datetime(2026, 12, 6, 10, 0)
    items = {}
    a = wb.add_todo(items, "  12월   매매일지 입력 ", "투자", now=now)
    assert a["text"] == "12월 매매일지 입력" and a["state"] == "todo"
    tid = next(iter(items))
    b_id = (wb.add_todo(items, "게시판 옮기기", "홈페이지", now=now), list(items)[-1])[1]
    assert wb.set_state(items, tid, "doing", sid="acct:171", now=now)
    assert wb.auto_done(items, "acct:999", {"done": "12월 매매일지 입력"}) == []          # 다른 작업자
    assert wb.auto_done(items, "acct:171", {"done": "11월분"}) == []
    assert wb.auto_done(items, "acct:171", {"done": "12월 매매일지입력 끝냄"}, now=now) == [tid]   # 띄어쓰기 달라도
    view = wb.todo_view(items, {"acct:171": "171"}, now=now)
    assert [r["state"] for r in view] == ["todo", "done"] and view[1]["who"] == "171"
    assert wb.todo_view(items, now=now + timedelta(days=4))[-1]["state"] == "todo"        # 끝난 지 3일 지나면 안 보임
    assert not wb.prune(items, now + timedelta(days=5)) and wb.prune(items, now + timedelta(days=15))
    assert list(items) == [b_id]
    assert wb.set_state(items, b_id, "del") and items == {}
    assert not wb.set_state(items, "없음", "done")


def test_task_tab_rows_merges_history_and_todos_and_sorts():
    now = datetime(2026, 12, 18, 19, 30)
    group = {
        "name": "홈페이지",
        "cards": [
            {"key": "Profile 163", "sid": "acct:163", "hwnd": 11, "name": "163", "worker": "claude-web-163",
             "kind": "run", "work": {"doing": "T59 수학 수행"}},
            {"key": "Profile 164", "sid": "acct:164", "hwnd": 12, "name": "164", "worker": "claude-web-164",
             "kind": "ask", "work": {"doing": "T53 도덕 수행"}},
            {"key": "Profile 178", "sid": "acct:178", "hwnd": 0, "name": "178", "worker": "",
             "kind": "idle", "work": {"doing": ""}},
        ],
    }
    history = {
        "group": "홈페이지",
        "older_done": 2,
        "rows": [
            {"id": "T59", "title": "수학 수행평가", "name": "짧은 시험지 이름", "status": "진행", "status_head": "진행", "done": False,
             "worker": "claude-web-163", "trail": ["claude-web-163"], "merge": None, "last_news": "옛 소식", "locked_by": []},
            {"id": "T53", "title": "도덕 수행평가", "status": "선생님", "status_head": "선생님", "done": False,
             "worker": "claude-web-164", "trail": ["claude-web-164"], "merge": None, "last_news": "", "locked_by": []},
            {"id": "T60", "title": "아무도 안 잡은 일", "status": "열림", "status_head": "열림", "done": False,
             "worker": "", "trail": [], "merge": None, "last_news": "", "locked_by": []},
            {"id": "T61", "title": "잠긴 일 🔒T60", "status": "열림", "status_head": "열림", "done": False,
             "worker": "", "trail": [], "merge": None, "last_news": "", "locked_by": ["T60"]},
            {"id": "T40", "title": "먼저 끝남", "status": "완료", "status_head": "완료", "done": True, "done_at": "2026-12-16",
             "worker": "claude-web-163", "trail": ["claude-web-163"],
             "merge": {"merger": "claude-web-176", "authors": ["claude-web-163"], "at": "2026-12-16T09:15:00+09:00"},
             "last_news": "", "locked_by": []},
            {"id": "T42", "title": "방금 끝남", "status": "완료", "status_head": "완료", "done": True, "done_at": "2026-12-18",
             "worker": "claude-web-164", "trail": ["claude-web-164"],
             "merge": {"merger": "", "authors": ["claude-web-소연긴이름입니다"], "at": "2026-12-18T18:45:00+09:00"},
             "last_news": "", "locked_by": []},
            {"id": "T30", "title": "6일 전 끝남", "status": "완료", "status_head": "완료", "done": True, "done_at": "2026-12-12",
             "worker": "163", "trail": [], "merge": {"merger": "176", "at": "2026-12-12T10:00:00+09:00"},
             "last_news": "", "locked_by": []},
        ],
    }
    todos = [
        {"id": "t1", "group": "홈페이지", "text": "T59 수학", "state": "doing", "who": "163새", "key": "Profile 163",
         "hwnd": 11, "news": "시험 통과", "kind": "run"},
        {"id": "t2", "group": "홈페이지", "text": "투자사고", "state": "todo", "who": "", "key": "", "hwnd": 0},
        {"id": "t3", "group": "홈페이지", "text": "MR50 검토 요청", "state": "todo", "who": "", "key": "", "hwnd": 0},
        {"id": "t4", "group": "다른그룹", "text": "T99 남의 일", "state": "todo", "who": ""},
    ]

    res = wb.task_tab_rows(group, todos, history, now=now)
    # 일 없는 계정은 open 에 안 들어가고 idle_accounts 로
    assert res["idle_accounts"] == ["178"]
    assert all("178" not in r["text"] for r in res["open"])

    # 같은 T59 작업표+맡김표 → 한 줄, 작업표 제목 + 맡김표 잡은 사람·소식
    t59_rows = [r for r in res["open"] if r["no"] == "T59"]
    assert len(t59_rows) == 1
    assert t59_rows[0]["title"] == "짧은 시험지 이름"
    assert "작업표 전체: 수학 수행평가" in t59_rows[0]["tooltip"]
    assert t59_rows[0]["who"] == "163새"
    assert t59_rows[0]["news"] == "시험 통과"
    assert t59_rows[0]["key"] == "Profile 163"

    # 작업표에만 있는 일(T60) → ❗ 안 잡음, who=""
    t60 = next(r for r in res["open"] if r["no"] == "T60")
    assert t60["who"] == "" and t60["unassigned"] is True and "❗ 안 잡음" in t60["text"]

    # T 번호 없는 맡김표 일(투자사고·MR50 검토 요청)도 줄로
    titles = [r["title"] for r in res["open"]]
    assert "투자사고" in titles and "MR50 검토 요청" in titles
    assert "T99 남의 일" not in " ".join(titles)

    # 정렬: 선생님이 할 것(❓ T53 · 🔍 MR50) → 답하는 중(✍ T59) → ❗ 안 잡음(T60 → 투자사고) → 🔒 잠김(T61)
    open_keys = [(r["no"] or r["title"], r["icon"]) for r in res["open"]]
    assert open_keys == [
        ("T53", "❓"),
        ("MR50 검토 요청", "🔍"),
        ("T59", "✍"),
        ("T60", "❗"),
        ("투자사고", "❗"),
        ("T61", "🔒"),
    ]

    # done: 최근 것 먼저(T42 -> T40), 6일 전(T30) 제외되어 older_done 에 +1, 누가 = 합친 사람/작성자
    assert [r["no"] for r in res["done"]] == ["T42", "T40"]
    assert res["done"][0]["who"] == "소연긴이름입"   # 6자
    assert "12-18 18:45" in res["done"][0]["text"]
    assert res["done"][1]["who"] == "176" and "✅ 176" in res["done"][1]["text"]
    assert "12-16 09:15" in res["done"][1]["text"]
    assert res["older_done"] == 3


def test_task_tab_rows_done_three_day_boundary_and_max():
    now = datetime(2026, 12, 18, 12, 0)
    rows = [
        {"id": "T1", "title": "딱 3일", "status": "완료", "done": True, "done_at": "2026-12-15",
         "merge": {"merger": "176", "at": "2026-12-15T12:00:00"}, "worker": "163"},
        {"id": "T2", "title": "3일 1분 지남", "status": "완료", "done": True, "done_at": "2026-12-15",
         "merge": {"merger": "176", "at": "2026-12-15T11:59:00"}, "worker": "163"},
    ]
    res = wb.task_tab_rows({"name": "g", "cards": []}, [], {"group": "g", "older_done": 0, "rows": rows}, now=now)
    assert wb.DONE_DAYS == 3 and wb.DONE_MAX == 10
    assert [r["no"] for r in res["done"]] == ["T1"]
    assert res["older_done"] == 1

    # 3일 안에 12개 완료 → 최근 10개만 남고 2개는 older_done 으로
    many = [
        {"id": f"T{100 + i}", "title": f"완료{i}", "status": "완료", "done": True,
         "merge": {"merger": "176", "at": f"2026-12-18T{10 + (i // 6):02d}:{(i % 6) * 10:02d}:00"}, "worker": "163"}
        for i in range(12)
    ]
    res_many = wb.task_tab_rows({"name": "g", "cards": []}, [], {"group": "g", "older_done": 4, "rows": many}, now=now)
    assert len(res_many["done"]) == 10
    assert res_many["done"][0]["no"] == "T111" and res_many["done"][-1]["no"] == "T102"
    assert res_many["older_done"] == 6


def test_task_tab_rows_splits_teacher_proposal_hold_and_my_skills():
    now = datetime(2026, 12, 18, 19, 30)
    group = {
        "name": "홈페이지",
        "cards": [
            {"key": "Profile 163", "sid": "acct:163", "hwnd": 11, "name": "163", "worker": "claude-web-163",
             "kind": "ask", "work": {"doing": "T53 도덕 확인"}},
            {"key": "Profile 164", "sid": "acct:164", "hwnd": 12, "name": "164", "worker": "claude-web-164",
             "kind": "review", "work": {"doing": "T90 수학 검토"}},
            {"key": "Profile 165", "sid": "acct:165", "hwnd": 13, "name": "165", "worker": "claude-web-165",
             "kind": "idle", "work": {"doing": ""}},
        ],
    }
    history = {
        "group": "홈페이지",
        "older_done": 3,
        "rows": [
            {"id": "T53", "title": "카드 질문 뜬 선생님 일", "status": "선생님", "status_head": "선생님",
             "done": False, "worker": "163", "locked_by": []},
            {"id": "T10", "title": "최근 바뀐 선생님 일", "status": "선생님", "status_head": "선생님",
             "done": False, "worker": "165", "last_news": "- 2026-12-18 14:00 T10 확인 요청", "locked_by": []},
            {"id": "T11", "title": "예전 바뀐 선생님 일", "status": "선생님(12-16)", "status_head": "선생님",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T40", "title": "날짜 없는 작은 번호", "status": "선생님", "status_head": "선생님",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T80", "title": "날짜 없는 큰 번호", "status": "선생님", "status_head": "선생님",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T20", "title": "작은 제안", "status": "제안", "status_head": "제안",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T70", "title": "큰 제안", "status": "제안(PR 참고)", "status_head": "제안",
             "done": False, "worker": "", "last_news": "PR 올림", "locked_by": []},
            {"id": "T30", "title": "보류 일", "status": "보류", "status_head": "보류",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T91", "title": "대기 일", "status": "대기", "status_head": "대기",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T90", "title": "진행 중 일", "status": "진행", "status_head": "진행",
             "done": False, "worker": "164", "locked_by": []},
            {"id": "T92", "title": "새 완료", "status": "완료", "status_head": "완료",
             "done": True, "done_at": "2026-12-18", "merge": {"merger": "176", "at": "2026-12-18T18:00:00"}, "worker": "164"},
        ],
    }
    res = wb.task_tab_rows(group, [], history, now=now)
    # 펼친 줄에는 선생님(❓ 제외)·제안·보류가 없어야 하고, 카드가 ❓ 인 T53 과 진행 T90, 대기 T91 만 남음
    assert [(r["no"], r["icon"]) for r in res["open"]] == [("T53", "❓"), ("T90", "🔍"), ("T91", "❗")]
    # 일 없는 계정 165 는 T10 이 선생님 칸으로 가더라도 idle_accounts 에 남음
    assert res["idle_accounts"] == ["165"]
    # 선생님 칸: 날짜 최근(T10 12-18 -> T11 12-16) 먼저, 그다음 번호 큰 것(T80 -> T40)
    assert [r["no"] for r in res["teacher"]] == ["T10", "T11", "T80", "T40"]
    # 제안 칸: 번호 큰 것 먼저(T70 -> T20), last_news 의 PR 문구 때문에 open 으로 새지 않음
    assert [r["no"] for r in res["proposal"]] == ["T70", "T20"]
    # 보류 칸
    assert [r["no"] for r in res["hold"]] == ["T30"]
    assert [r["no"] for r in res["done"]] == ["T92"] and res["older_done"] == 3

    # my-skills 꼴('P · 열림' → 접힘 💻 교사 PC 에서 할 일, 누가 잡은 'P · 진행' → 펼친 줄 유지)
    ms_hist = {
        "group": "my-skills",
        "older_done": 0,
        "rows": [
            {"id": "T120", "title": "알림장", "status": "P · 열림", "done": False, "worker": "", "locked_by": []},
            {"id": "T121", "title": "창 고치기", "status": "P · 진행(claude-code)", "done": False, "worker": "claude-code", "locked_by": []},
        ],
    }
    ms = wb.task_tab_rows({"name": "my-skills", "cards": []}, [], ms_hist, now=now)
    assert [(r["no"], r["icon"]) for r in ms["open"]] == [("T121", "📋")]
    assert [r["no"] for r in ms["pc_only"]] == ["T120"]
    assert ms["teacher"] == [] and ms["proposal"] == [] and ms["hold"] == []


def test_merged_waiting_check_and_teacher_split_and_ask_badge():
    assert wb.merged_waiting_check("선생님 — MR !91·!92·!93 모두 12-18 선생님 승인으로 합침 → 이 줄의 코드 작업은 끝, 남은 것은 운영 주소 실제 기기 확인 ⏳") is True
    assert wb.merged_waiting_check("MR 올림, 합치기만 남음") is False
    assert wb.merged_waiting_check("합칠 것") is False
    assert wb.merged_waiting_check("합치기 요청") is False
    assert wb.merged_waiting_check("main 직접 20a4ac31, 운영 반영 확인") is True
    assert wb.merged_waiting_check("선생님 결정 필요") is False
    assert wb.merged_waiting_check("병합(MR !12)") is True
    assert wb.merged_waiting_check("배포 확인만 남음") is True
    assert wb.merged_waiting_check("합쳐 주세요") is False

    now = datetime(2026, 12, 18, 20, 0)
    group = {
        "name": "홈페이지",
        "cards": [
            {"key": "Profile 1", "sid": "acct:1", "hwnd": 11, "name": "163", "worker": "163",
             "kind": "ask", "work": {"doing": "T142 기기 확인"}},
            {"key": "Profile 2", "sid": "acct:2", "hwnd": 12, "name": "164", "worker": "164",
             "kind": "ask", "work": {"doing": "T143 방향 질문"}},
        ],
    }
    history = {
        "group": "홈페이지",
        "older_done": 0,
        "rows": [
            {"id": "T142", "title": "운영 확인", "status": "선생님 — MR !91 합침 → 운영 주소 확인", "status_head": "선생님",
             "done": False, "worker": "163", "locked_by": []},
            {"id": "T143", "title": "질문 일", "status": "선생님 결정 필요", "status_head": "선생님",
             "done": False, "worker": "164", "locked_by": []},
            {"id": "T140", "title": "합침 확인1", "status": "선생님(12-18 main 직접 20a4ac31)", "status_head": "선생님",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T139", "title": "합침 확인2", "status": "선생님(12-17 배포 확인)", "status_head": "선생님",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T141", "title": "결정1", "status": "선생님(12-18 방향 결정)", "status_head": "선생님",
             "done": False, "worker": "", "locked_by": []},
            {"id": "T138", "title": "결정2", "status": "선생님(합치기만 남음)", "status_head": "선생님",
             "done": False, "worker": "", "locked_by": []},
        ],
    }
    res = wb.task_tab_rows(group, [], history, now=now)
    assert [r["no"] for r in res["teacher_check"]] == ["T140", "T139"]
    assert [r["no"] for r in res["teacher_decide"]] == ["T141", "T138"]
    t142 = next(r for r in res["open"] if r["no"] == "T142")
    t143 = next(r for r in res["open"] if r["no"] == "T143")
    assert t142["text"].endswith("· ❓ 답변 필요 · 🧪 합침됨")
    assert t143["text"].endswith("· ❓ 답변 필요")
    assert "합침됨" not in t143["text"]




def test_task_tab_rows_done_task_chat_does_not_reopen_row():
    """ISSUE-140(12-18 178): 작업표에서 끝난 T128 을 제목에 단 대화가 '질문으로 끝남'이어도 T128 을 진행 줄로 다시 열지 않음.
    T124 처럼 제목에 '검토'·'합치기'가 있어 검토 중으로 잡히던 끝난 대화는 할 일 없는 계정으로."""
    now = datetime(2026, 12, 18, 21, 0)
    rows = [
        {"id": "T128", "title": "저장소 길", "status": "완료(2026-12-17 합침 — PR #289)", "done": True,
         "merge": {"merger": "175", "at": "2026-12-18T07:40:00"}, "worker": "claude-web-178"},
        {"id": "T124", "title": "PC 점검", "status": "완료(2026-12-18 합침 — PR #286)", "done": True,
         "merge": {"merger": "175", "at": "2026-12-18T07:40:00"}, "worker": "claude-web-175"},
    ]
    cards = [
        {"key": "Profile 30", "sid": "acct:178", "name": "178", "hwnd": 11, "kind": "ask", "kind_note": "질문으로 끝남",
         "status": "내 답 필요", "chat_title": "PR289 검토 · T128 GitHub 레포지토리 충돌 확인",
         "work": {"doing": "PR289 검토 · T128 GitHub 레포지토리 충돌 확인"}},
        {"key": "Profile 27", "sid": "acct:175", "name": "175", "hwnd": 12, "kind": "idle", "status": "끝남",
         "chat_title": "T124 287 검토 내용 합치기", "work": {"doing": "T124 287 검토 내용 합치기"}},
    ]
    res = wb.task_tab_rows({"name": "깃허브", "cards": cards}, [], {"group": "깃허브", "older_done": 0, "rows": rows}, now=now)
    assert {r["no"] for r in res["done"]} == {"T128", "T124"}
    assert all(r["no"] not in ("T128", "T124") for r in res["open"])
    ask = [r for r in res["open"] if r["who"] == "178"]
    assert len(ask) == 1 and ask[0]["no"] == "" and ask[0]["title"].startswith("T128 끝남")
    assert ask[0]["label"] == "답변 필요" and ask[0]["hwnd"] == 11
    assert "175" in res["idle_accounts"]


def test_task_tab_rows_finished_review_card_goes_to_idle():
    """ISSUE-141: finished=True 인 카드는 제목에 '검토'·'합치기'가 있어도 검토/합침이 아니라 idle_accounts 로."""
    now = datetime(2026, 12, 18, 21, 0)
    cards = [
        {"key": "Profile 27", "sid": "acct:175", "name": "175", "hwnd": 12,
         "kind": "done", "finished": True, "finish_note": "더 시키신 작업 다 끝남",
         "status": "끝남", "chat_title": "PR #289 검토 · 합치기", "work": {"doing": "PR #289 검토"}},
    ]
    assert wb._card_kind_key(cards[0]) == "done"
    res = wb.task_tab_rows({"name": "깃허브", "cards": cards}, [], {"group": "깃허브", "older_done": 0, "rows": []}, now=now)
    assert res["idle_accounts"] == ["175"]
    assert res["open"] == []


def test_task_tab_rows_pc_only_teacher_decisions_pr_map_and_merge_vs_run():
    """ISSUE-143: ① 미배정 P 일·P1~P5 → pc_only(잡은 P 일은 open) ② 교사 결정/교사 검토 → teacher_decide
    ③ PR/MR 번호 → 작업 번호(done_nos 태움) ④ 합치기 요청+명령 → 🔀, running 중엔 ⌨·🔀 안 붙음 ⑤ HTML 색 풍선."""
    now = datetime(2026, 12, 18, 21, 30)
    rows = [
        {"id": "P1", "title": "로컬 IDE — Antigravity (ag-1)", "status": "진행 중 — 1차 합침", "grade": "P", "done": False, "worker": ""},
        {"id": "P2", "title": "로컬 IDE — Codex", "status": "진행 중", "grade": "P", "done": False, "worker": "claude-web-162",
         "last_news": "2026-11-30 CI 고치기 PR 올림"},
        {"id": "T41", "title": "메모 특징 후보", "status": "열림", "grade": "P", "done": False, "worker": ""},
        {"id": "T77", "title": "잠금 감싸기", "status": "P · 열림", "done": False, "worker": ""},
        {"id": "T120", "title": "알림장", "status": "P · 열림", "done": False, "worker": "",
         "last_news": "2026-12-01 합치기 끝 — S2 PR#262 검토"},
        {"id": "T125", "title": "첫 실행", "status": "P · T124 뒤", "done": False, "worker": ""},
        {"id": "T97", "title": "T52 개선안", "status": "P · 결정 대기(교사가 개선안 검토)", "status_head": "결정", "grade": "P", "done": False, "worker": "orchestrator"},
        {"id": "T49", "title": "메모 동기화", "status": "교사 결정 대기", "status_head": "교사", "done": False, "worker": ""},
        {"id": "T130", "title": "R 열린 일", "status": "열림", "grade": "R", "done": False, "worker": ""},
        {"id": "T124", "title": "PC 점검", "status": "R · 완료(2026-12-18 합침 — PR #286)", "done": True,
         "merge": {"kind": "PR", "number": 292, "merger": "175", "at": "2026-12-18T07:41:00"}, "worker": "177"},
    ]
    cards = [
        # PR #286(→T124 끝남) 에 대해 pr_queue.py --merge 명령이 남아 있어도 끝난 PR 이므로 idle 로
        {"key": "Profile 176", "sid": "acct:176", "hwnd": 11, "name": "176", "kind": "done", "status": "끝남",
         "chat_title": "#286 병합", "work": {"doing": "#286 병합"},
         "commands": [{"cmd": "python tools/pr_queue.py --merge 286 --name 176", "ok": True}]},
        # 살아 있는 합치기 요청 + 코드 블록(아직 안 끝난 #287) → ⌨ 대신 🔀
        {"key": "Profile 177", "sid": "acct:177", "hwnd": 12, "name": "177", "kind": "done", "status": "끝남",
         "chat_title": "#287 확인", "work": {"doing": "#287 확인"},
         "last": "재검토 통과 — 합쳐 주세요",
         "commands": [{"cmd": "python tools/pr_queue.py --merge 287 --name 177", "ok": True}]},
        # 답하는 중(run) 이면 commands·합치기 문구가 있어도 ✍ 답하는 중 (⌨·🔀 안 붙음)
        {"key": "Profile 178", "sid": "acct:178", "hwnd": 13, "name": "178", "kind": "run", "status": "답하는 중",
         "chat_title": "T131 작업", "work": {"doing": "T131 작업"},
         "last": "합쳐 주세요", "commands": [{"cmd": "python tools/pr_queue.py --merge 288 --name 178", "ok": True}]},
        # 교사 검토 문구는 🔍 검토로 잡지 않음
        {"key": "Profile 179", "sid": "acct:179", "hwnd": 14, "name": "179", "kind": "done", "status": "끝남",
         "chat_title": "교사 검토 자료 정리", "work": {"doing": "교사 검토 자료 정리"}},
    ]
    assert wb._card_kind_key(cards[3]) == "done"
    res = wb.task_tab_rows({"name": "깃허브", "cards": cards}, [], {"group": "깃허브", "older_done": 0, "rows": rows}, now=now)

    assert [r["no"] for r in res["pc_only"]] == ["P1", "T41", "T77", "T120", "T125"]
    assert "클로드 웹은 못 맡음" in res["pc_only"][0]["tooltip"]
    assert "#7aa2f7" in res["pc_only"][0]["tooltip"]
    assert [r["no"] for r in res["teacher_decide"]] == ["T97", "T49"]
    assert [(r["no"], r["icon"]) for r in res["open"]] == [("P2", "🔀"), ("", "🔀"), ("T131", "✍"), ("T130", "❗")]
    assert res["open"][1]["who"] == "177" and "검토 끝, 합칠 차례" in res["open"][1]["tooltip"]
    assert res["open"][2]["who"] == "178" and res["open"][2]["icon"] == "✍"
    assert set(res["idle_accounts"]) == {"176", "179"}

    # 끝난 PR #286 대화에 질문(ask)이 뜨면 T124 끝남 · 같은 대화에서 이어진 일로
    cards[0]["kind"] = "ask"
    cards[0]["status"] = "내 답 필요"
    res2 = wb.task_tab_rows({"name": "깃허브", "cards": cards[:1]}, [], {"group": "깃허브", "older_done": 0, "rows": rows}, now=now)
    ask_row = next(r for r in res2["open"] if r["who"] == "176")
    assert ask_row["no"] == "" and ask_row["title"].startswith("T124 끝남") and ask_row["icon"] == "❓"
    assert "#e6a23c" in ask_row["tooltip"] and "작업자가 선생님께 물음" in ask_row["tooltip"]

    # _TAB_KIND 모든 키가 TAB_LEGEND 에 색·뜻을 가짐
    assert set(wb._TAB_KIND).issubset(wb.TAB_LEGEND)
    legend = wb.legend_tooltip_html(["ask", "pc_only", "hold"])
    assert "<html>" in legend and "#e6a23c" in legend and "#7aa2f7" in legend and "#89939e" in legend




def test_task_tab_rows_reported_rows_go_to_teacher_sections_and_last_reply_is_not_review():
    """12-18 선생님(투자 U1128-5): '보고됨 (MR !10 합쳐짐 …, 실제 KRX 실행 확인은 사용자 PC에서 남음)' 이
    상태 글 속 'MR' 때문에 🔍 검토로 뜸 → 보고됨은 작업자 끝·선생님 몫: 합침이면 🧪, 아니면 👀.
    또 대화의 마지막 답에 'PR'·'검토' 낱말만 있다고 🔍 가 되지 않음(마지막 답은 합치기 요청 찾기에만)."""
    now = datetime(2026, 12, 18, 22, 0)
    rows = [
        {"id": "U1128-5", "title": "KRX VKOSPI 확인", "status": "보고됨 (MR !10 합쳐짐 2026-11-30, 실제 KRX 실행 확인은 사용자 PC에서 남음)",
         "done": False, "worker": "claude-web-170"},
        {"id": "U1204-6", "title": "UNH 하방", "status": "보고됨", "done": False, "worker": "claude-web-172"},
    ]
    res = wb.task_tab_rows({"name": "투자", "cards": []}, [], {"group": "투자", "older_done": 0, "rows": rows}, now=now)
    assert [r["no"] for r in res["teacher_check"]] == ["U1128-5"]
    assert [r["no"] for r in res["teacher_decide"]] == ["U1204-6"]
    assert not any(r.get("no") in ("U1128-5", "U1204-6") for r in res["open"])

    card = {"key": "Profile 9", "name": "9", "kind": "done", "status": "끝남", "chat_title": "T200 작업",
            "work": {"doing": "T200 작업"}, "last": "PR #300 을 검토해 보니 고칠 것이 없었습니다."}
    assert wb._card_kind_key(card) != "review"
    assert wb._short_who("Edge · 애플 학생") == "E(애플)"


def test_issue146_every_section_shows_the_short_name_and_keeps_the_full_text():
    def h(tid, status):
        return {"id": tid, "title": f"이름{tid} — 아주 긴 설명", "name": f"이름{tid}", "status": status, "status_head": status}
    rows = [h("T1", "대기"), h("T2", "제안"), h("T3", "보류"), h("T4", "선생님"), h("T5", "열림")]
    data = wb.task_tab_rows({"cards": []}, [], {"rows": rows})
    seen = {r["no"]: r for part in data.values() if isinstance(part, list) for r in part if isinstance(r, dict) and r.get("no")}
    assert set(seen) == {"T1", "T2", "T3", "T4", "T5"}
    for no, row in seen.items():
        assert row["title"] == f"이름{no}" and "긴 설명" not in row["text"]
        assert "아주 긴 설명" in row["tooltip"] and "아주 긴 설명" in row["assign_title"]
