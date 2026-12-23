"""stuck_watch.py 순수 함수·판정 규칙 시험 (ISSUE-202 조각 1)."""
import json
import math

import stuck_watch as sw


CHAT_URL = "https://claude.ai/chat/abc-123"


def _two_looks(watch: sw.Watch, snap: sw.Snapshot, t1: float = 10.0, t2: float = 20.0):
    assert watch.update(snap, t1) is None
    return watch.update(snap, t2)


def test_repo_add_dialog_is_strange():
    text = (
        "이 세션에 저장소를 추가하려고 합니다 "
        "Owner leechangsu2131 Repo my-skills Access push 거부 한 번 허용"
    )
    buttons = ["거부", "한 번 허용", "응답 중지"]
    assert sw.strange_buttons(buttons) == ["거부", "한 번 허용"]

    watch = sw.Watch("계정1", sent_at=0.0)
    snap = sw.Snapshot(url=CHAT_URL, status="답하는 중", text=text, buttons=buttons)
    hit = _two_looks(watch, snap, 10.0, 20.0)
    assert hit is not None
    assert hit["kind"] == "모르는 화면"
    assert hit["buttons"] == ["거부", "한 번 허용"]
    assert hit["since"] == 10.0
    assert hit["sig"] == sw.signature("모르는 화면", CHAT_URL, ["거부", "한 번 허용"])


def test_connector_settings_is_not_stuck():
    text = "항상 허용 승인 필요 차단됨"
    buttons = ["항상 허용, 읽기 전용 도구: 모든 도구에 대한 권한"]
    assert sw.strange_buttons(buttons) == []

    # 설정 화면 주소·문구에서는 짧은 허용 단추가 함께 있어도 막힘이 아니다
    for url, body, btns in (
        (CHAT_URL, text, ["항상 허용", "차단됨"]),
        ("https://claude.ai/settings/connectors", "커넥터 목록", ["항상 허용", "승인"]),
        ("https://claude.ai/customize/connectors", "커넥터 목록", ["허용", "거부"]),
    ):
        watch = sw.Watch("계정1", sent_at=0.0)
        snap = sw.Snapshot(url=url, status="답하는 중", text=body, buttons=btns)
        assert watch.update(snap, 10.0) is None
        assert watch.update(snap, 20.0) is None


def test_cookie_banner_is_not_stuck():
    buttons = ["모든 쿠키 허용", "모든 쿠키 거부", "쿠키 설정 사용자 지정"]
    assert sw.strange_buttons(buttons) == []

    watch = sw.Watch("계정1", sent_at=0.0)
    snap = sw.Snapshot(url="https://claude.ai/new", status="답하는 중", text="쿠키 안내", buttons=buttons)
    assert watch.update(snap, 10.0) is None
    assert watch.update(snap, 20.0) is None


def test_words_in_chat_are_not_stuck():
    text = "이 도구는 허용 목록과 권한 확인이 필요합니다."
    buttons = ["Checking the allowed redirect domains an…", "보내기", "복사", "재시도", "응답 중지"]
    assert sw.strange_buttons(buttons) == []

    watch = sw.Watch("계정1", sent_at=0.0)
    snap = sw.Snapshot(url=CHAT_URL, status="답하는 중", text=text, buttons=buttons)
    assert watch.update(snap, 10.0) is None
    assert watch.update(snap, 20.0) is None


def test_needs_two_looks():
    watch = sw.Watch("계정1", sent_at=0.0)
    snap_a = sw.Snapshot(url=CHAT_URL, status="답하는 중", text="화면", buttons=["거부", "한 번 허용"])
    snap_clear = sw.Snapshot(url=CHAT_URL, status="답하는 중", text="화면", buttons=["응답 중지"])
    snap_b = sw.Snapshot(url=CHAT_URL, status="답하는 중", text="화면", buttons=["승인", "거부"])

    assert watch.update(snap_a, 10.0) is None
    assert watch.update(snap_clear, 15.0) is None
    assert watch.update(snap_a, 20.0) is None
    # 단추 묶음이 바뀌면 연속 횟수가 다시 1부터 시작된다
    assert watch.update(snap_b, 25.0) is None
    hit = watch.update(snap_b, 30.0)
    assert hit is not None
    assert hit["kind"] == "모르는 화면"
    assert hit["buttons"] == ["승인", "거부"]
    assert hit["since"] == 25.0


def test_known_prompt_is_left_alone():
    watch = sw.Watch("계정1", sent_at=0.0)
    snap = sw.Snapshot(
        url=CHAT_URL,
        status="답하는 중",
        text="도구 실행 권한 요청",
        buttons=["거부", "한 번 허용"],
        known_prompt=True,
    )
    assert watch.update(snap, 10.0) is None
    assert watch.update(snap, 20.0) is None
    assert watch.update(snap, 30.0) is None


def test_login_lost():
    for url in (
        "https://claude.ai/login?returnTo=%2Fchat",
        "https://claude.ai/onboarding",
        "https://claude.ai/logout",
        "https://accounts.google.com/o/oauth2/v2/auth",
    ):
        watch = sw.Watch("계정1", sent_at=0.0)
        snap = sw.Snapshot(url=url, status="", text="로그인", buttons=[])
        hit = _two_looks(watch, snap, 10.0, 20.0)
        assert hit is not None
        assert hit["kind"] == "로그인 풀림"
        assert hit["since"] == 10.0

    # 대화 주소는 로그인 풀림이 아님
    watch = sw.Watch("계정1", sent_at=0.0)
    chat_snap = sw.Snapshot(url="https://claude.ai/chat/login-check", status="답하는 중", text="대화")
    assert watch.update(chat_snap, 10.0) is None
    assert watch.update(chat_snap, 20.0) is None


def test_human_check_only_outside_chat():
    for url, body in (
        ("https://claude.ai/challenge", "계속하려면 사람인지 확인해 주세요"),
        ("https://claude.ai/", "Please Verify you are human"),
    ):
        watch = sw.Watch("계정1", sent_at=0.0)
        snap = sw.Snapshot(url=url, status="", text=body, buttons=[])
        hit = _two_looks(watch, snap, 5.0, 15.0)
        assert hit is not None
        assert hit["kind"] == "사람 확인"

    # 대화 안에서 그 말이 나온 것은 막힘이 아님
    watch = sw.Watch("계정1", sent_at=0.0)
    chat_snap = sw.Snapshot(url=CHAT_URL, status="답하는 중", text="사람인지 확인 / Verify you are human 문구 설명")
    assert watch.update(chat_snap, 5.0) is None
    assert watch.update(chat_snap, 15.0) is None


def test_never_started():
    watch = sw.Watch("계정1", sent_at=100.0)
    snap = sw.Snapshot(url=CHAT_URL, status="보낸 뒤 대기", text="질문 보냄")
    assert watch.update(snap, 100.0) is None
    assert watch.update(snap, 219.0) is None
    hit = watch.update(snap, 220.0)
    assert hit is not None
    assert hit["kind"] == "시작 안 함"
    assert hit["since"] == 100.0

    # 글이 바뀌면 시작 안 함이 아님
    watch_changed = sw.Watch("계정1", sent_at=100.0)
    assert watch_changed.update(snap, 100.0) is None
    assert watch_changed.update(sw.Snapshot(url=CHAT_URL, status="보낸 뒤 대기", text="답이 조금 보임"), 220.0) is None


def test_frozen_answer_and_recovery():
    watch = sw.Watch("계정1", sent_at=0.0)
    s1 = sw.Snapshot(url=CHAT_URL, status="답하는 중", text="생각하는 중…")
    assert watch.update(s1, 0.0) is None
    assert watch.update(s1, 599.0) is None
    hit = watch.update(s1, 600.0)
    assert hit is not None
    assert hit["kind"] == "멈춤"
    assert hit["since"] == 0.0

    # 글이 바뀌면 바로 풀리고 시간을 처음부터 다시 센다
    s2 = sw.Snapshot(url=CHAT_URL, status="답하는 중", text="생각하는 중… 다음 줄")
    assert watch.update(s2, 605.0) is None
    assert watch.update(s2, 1204.0) is None
    hit2 = watch.update(s2, 1205.0)
    assert hit2 is not None
    assert hit2["kind"] == "멈춤"
    assert hit2["since"] == 605.0


def test_unreadable_window():
    # 한 번도 못 읽은 경우: 보낸 시각부터 180초
    w1 = sw.Watch("계정1", sent_at=0.0)
    blind = sw.Snapshot(url=CHAT_URL, status="", text=None)
    assert w1.update(blind, 10.0) is None
    assert w1.update(blind, 179.0) is None
    hit1 = w1.update(blind, 180.0)
    assert hit1 is not None
    assert hit1["kind"] == "못 읽음"
    assert hit1["since"] == 0.0

    # 읽힌 적이 있으면 마지막으로 읽힌 시각부터 180초
    w2 = sw.Watch("계정1", sent_at=0.0)
    assert w2.update(sw.Snapshot(url=CHAT_URL, status="답하는 중", text="안녕"), 50.0) is None
    assert w2.update(blind, 229.0) is None
    hit2 = w2.update(blind, 230.0)
    assert hit2 is not None
    assert hit2["kind"] == "못 읽음"
    assert hit2["since"] == 50.0

    # 다시 읽히면 바로 회복
    assert w2.update(sw.Snapshot(url=CHAT_URL, status="답하는 중", text="안녕!"), 240.0) is None


def test_closed_before_done():
    watch = sw.Watch("계정1", sent_at=0.0)
    closed = sw.Snapshot(url=CHAT_URL, status="답하는 중", text="", alive=False)
    hit = _two_looks(watch, closed, 10.0, 20.0)
    assert hit is not None
    assert hit["kind"] == "창 닫힘"
    assert hit["since"] == 10.0

    # 다시 살아나면 회복
    assert watch.update(sw.Snapshot(url=CHAT_URL, status="답하는 중", text="", alive=True), 30.0) is None


def test_finished_is_never_stuck():
    for status in ("끝남", "답 받음", "내 답 필요", "소진", "일시 중지"):
        watch = sw.Watch("계정1", sent_at=0.0)
        done_snap = sw.Snapshot(
            url="https://claude.ai/login",
            status=status,
            text="사람인지 확인",
            buttons=["거부", "한 번 허용"],
            alive=False,
        )
        assert watch.update(done_snap, 1000.0) is None
        assert watch.done is True
        # 끝난 뒤에는 상태가 비거나 창이 닫혀도 계속 None
        assert watch.update(sw.Snapshot(url="https://claude.ai/login", status="", text=None, alive=False), 2000.0) is None


def test_same_kind_same_signature():
    s1 = sw.signature(
        "모르는 화면",
        "https://claude.ai/chat/aaa-111?tab=1",
        ["Allow leechangsu2131/my-skills 12", "Deny user@example.com"],
    )
    s2 = sw.signature(
        "모르는 화면",
        "https://claude.ai/chat/bbb-999?tab=2",
        ["Deny other@school.kr", "Allow another-org/other-repo 99"],
    )
    assert s1 == s2

    s3 = sw.signature(
        "모르는 화면",
        "https://claude.ai/settings/connectors",
        ["Deny", "Allow"],
    )
    assert s1 != s3


def test_seen_kinds_roundtrip_and_bad_data():
    seen = sw.SeenKinds()
    assert seen.is_new("k1", 1000.0) is True
    assert seen.is_new("k1", 1000.0 + sw.SEEN_TTL_SEC - 1) is False
    # 직전 확인으로 마지막 시각이 갱신되었으므로 7일 지나야 다시 True
    last = 1000.0 + sw.SEEN_TTL_SEC - 1
    assert seen.is_new("k1", last + sw.SEEN_TTL_SEC) is True

    raw = json.dumps(seen.to_dict())
    restored = sw.SeenKinds.from_dict(json.loads(raw))
    assert restored.is_new("k1", last + sw.SEEN_TTL_SEC + 10) is False

    # 200개 상한
    many = sw.SeenKinds()
    for i in range(250):
        many.is_new(f"sig-{i}", float(i))
    data = many.to_dict()
    assert len(data) == 200
    assert "sig-0" not in data
    assert "sig-249" in data

    # 깨진 값은 조용히 버림
    bad = {
        "": 10.0,
        "ok": 50.0,
        "bad_str": "nope",
        "bad_none": None,
        "bad_bool": True,
        "bad_list": [1],
        "bad_nan": math.nan,
        "bad_inf": math.inf,
    }
    cleaned = sw.SeenKinds.from_dict(bad)
    assert cleaned.to_dict() == {"ok": 50.0}
    assert sw.SeenKinds.from_dict(["not", "a", "dict"]).to_dict() == {}
    assert sw.SeenKinds.from_dict(None).to_dict() == {}


def test_why_has_no_mail_or_body():
    secret_mail = "teacher.secret@example.com"
    secret_body = "비밀대화본문XYZ123"
    cases = [
        sw.Snapshot(
            url=CHAT_URL,
            status="답하는 중",
            text=f"{secret_mail} {secret_body}",
            buttons=[f"거부 {secret_mail}", "한 번 허용"],
        ),
        sw.Snapshot(
            url=f"https://claude.ai/login?email={secret_mail}",
            status="",
            text=f"{secret_mail} {secret_body}",
        ),
        sw.Snapshot(
            url="https://claude.ai/challenge",
            status="",
            text=f"사람인지 확인 {secret_mail} {secret_body}",
        ),
        sw.Snapshot(
            url=CHAT_URL,
            status="보낸 뒤 대기",
            text=f"{secret_mail} {secret_body}",
        ),
        sw.Snapshot(
            url=CHAT_URL,
            status="답하는 중",
            text=f"{secret_mail} {secret_body}",
        ),
        sw.Snapshot(url=CHAT_URL, status="", text=None),
        sw.Snapshot(url=CHAT_URL, status="답하는 중", text="", alive=False),
    ]
    times = [
        (10.0, 20.0),
        (10.0, 20.0),
        (10.0, 20.0),
        (0.0, 120.0),
        (0.0, 600.0),
        (0.0, 180.0),
        (10.0, 20.0),
    ]
    for snap, (t1, t2) in zip(cases, times):
        watch = sw.Watch(f"계정 ({secret_mail})", sent_at=0.0)
        watch.update(snap, t1)
        hit = watch.update(snap, t2)
        assert hit is not None
        assert secret_mail not in hit["why"]
        assert "@" not in hit["why"]
        assert secret_body not in hit["why"]


def test_real_button_names_from_open_windows():
    """12-24 에 열린 창 29개에서 읽은 실제 단추 이름 — 답을 기다리는 단추가 아니다."""
    from stuck_watch import strange_buttons
    assert strange_buttons([
        "연결된 깃허브 레포지토리 확인 추가 옵션", "작업판 추가 작업 확인, 세션 이름 바꾸기", "작업자 이름을 확인하는 중",
        "연결 권한 허용 여부를 따져보는 중", "노트 분류 전 공명 확인에 대한 추가 옵션", "PR 295 내용 확인", "Allow list review",
        "항상 허용, 대화형 도구: 모든 도구에 대한 권한", "모든 쿠키 거부", "응답 중지"]) == []
    assert strange_buttons(["거부", "한 번 허용", "응답 중지"]) == ["거부", "한 번 허용"]
    assert strange_buttons(["Cancel", "Authorize app"]) == ["Cancel", "Authorize app"]
    assert strange_buttons(["건너뛰기", "설치하고 계속"]) == ["건너뛰기", "설치하고 계속"]


def test_lone_nudge_is_not_a_strange_screen():
    """'나중에' 하나뿐인 권유 안내는 막힌 것이 아니다. 고르는 단추와 나란히면 막힌 것이다."""
    assert sw.strange_buttons(["새 채팅", "나중에"]) == []
    assert sw.strange_buttons(["Skip", "Not now"]) == []
    assert sw.strange_buttons(["나중에", "허용"]) == ["나중에", "허용"]
    assert sw.strange_buttons(["Connect", "Cancel"]) == ["Cancel"]


def test_moving_text_is_not_a_strange_screen():
    from stuck_watch import Snapshot, Watch
    w = Watch("176", 0)
    for i in range(5):
        assert w.update(Snapshot("https://claude.ai/chat/x", "답하는 중", f"글 {i}", ["거부", "승인"]), 20 * i) is None
    same = Snapshot("https://claude.ai/chat/x", "답하는 중", "글 4", ["거부", "승인"])
    assert w.update(same, 100)["kind"] == "모르는 화면"
