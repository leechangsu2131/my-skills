"""일 안 하는 창 판정(ISSUE-257)."""
import pytest

import idle_windows as iw

NOW = 1_000_000.0


def info(**over):
    base = {"streaming": False, "pending_reply": False, "queued": False, "draft": "", "paused": False,
            "status": "끝남", "last_who": "Claude", "since": NOW - 60, "merge_wait": False,
            "asking": False, "todo": "", "finish_state": "finished"}
    return {**base, **over}


@pytest.mark.parametrize("over, expected", [
    ({"streaming": True, "paused": True}, (False, "일하는 중")),
    ({"pending_reply": True}, (False, "일하는 중")),
    ({"status": "답하는 중"}, (False, "일하는 중")),
    ({"queued": True, "draft": "글"}, (False, "다음 일 기다림")),
    ({"draft": "글", "paused": True}, (False, "쓰던 글 있음")),
    ({"paused": True, "draft": None, "status": None}, (True, "토큰 끝남")),
    ({"draft": None}, (False, "못 읽음")),
    ({"status": None}, (False, "못 읽음")),
    ({"status": "메시지 없음", "since": NOW - 599}, (False, "방금 연 창")),
    ({"status": "메시지 없음", "since": NOW - 600}, (True, "빈 새 대화")),
    ({"status": "메시지 없음", "since": None}, (False, "방금 연 창")),
    ({"last_who": "나"}, (False, "답 안 옴")),
    ({"merge_wait": True, "todo": "합쳐 주세요"}, (False, "합치기 기다림")),
    ({"todo": "서명해 주세요"}, (False, "하실 일: 서명해 주세요")),   # 끝남이어도 할 일이 남으면 안 닫음
    ({"asking": True, "since": NOW - 86399}, (False, "하실 일: 답이 필요해요")),
    ({"asking": True, "since": NOW - 86400, "todo": "가" * 50}, (False, "오래된 물음: " + "가" * 40)),
    ({"asking": True, "since": None}, (False, "하실 일: 답이 필요해요")),
    ({}, (True, "끝남")),
    ({"finish_state": "midway", "since": NOW - 1799}, (False, "방금 멈춤")),
    ({"finish_state": "midway", "since": NOW - 1800}, (True, "멈춘 지 오래됨")),
    ({"finish_state": "", "since": None}, (False, "방금 멈춤")),
])
def test_judge(over, expected):
    assert iw.judge(info(**over), NOW) == expected


@pytest.mark.parametrize("tail", [
    "바뀐 줄을 확인했습니다.\n선생님 확인: Changes 에서 '확인 필요' 네 곳을 보시면 됩니다.",
    "따로 없다면 보신 뒤 \"합쳐 줘\"라고 하시면 됩니다. 말씀 전까지는 합치지 않겠습니다.",
    "이름이 겹치는지 보려면 열린 대화가 몇 개인지 봐 주셔야 해요.",
    "대신 아래 글을 그대로 붙여 넣으시는 것을 추천합니다.\n```\n스킬을 고쳐 줘.\n```\n지침은 그대로 두면 됩니다.",
])
def test_request_the_sidebar_missed_keeps_window(tail):
    line = iw.demand_line("앞 설명입니다.\n" + tail)
    assert line
    close, why = iw.judge({"draft": "", "status": "끝남", "last_who": "Claude", "since": 0.0,
                                     "finish_state": "midway", "demand": line}, 10**6)
    assert not close and iw.is_ask(why)


@pytest.mark.parametrize("tail", [
    "숫자를 고치고 다시 읽은 결과도 확인했습니다. 이제 결과를 정리해 알려 드립니다.",
    "선생님 확인: 원하실 때 네 단계 (안 하셔도 작업은 끝난 상태입니다)",
    "선생님 확인: 없음",
    "작업을 완료했습니다. 더 할 일이 있으면 말씀해 주세요.",
    "```\n이 글을 고쳐 주세요.\n```\n위 글은 이미 보냈습니다.",
])
def test_plain_report_is_not_a_request(tail):
    assert iw.demand_line(tail) == ""

