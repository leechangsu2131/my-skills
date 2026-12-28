"""일 안 하는 창 판정(ISSUE-257) — 화면 없는 함수만. 헷갈리면 남긴다."""
import re

BLANK_AFTER = 600.0      # 빈 새 대화가 이만큼 그대로면 닫아도 됨
STOPPED_AFTER = 1800.0   # 마쳤다는 말 없이 멈춘 답
OLD_ASK = 86400.0        # 이보다 오래된 물음
TODO_CHARS = 40
ASK_HEADS = ("하실 일", "오래된 물음", "확인해 보세요")
TAIL_CHARS = 1200        # 부탁은 답 끝에 온다
# 세로줄이 '할 일'로 못 잡은 부탁(12-26 진짜 답 여덟 가운데 넷). 넓게 잡고, 틀리면 남기는 쪽
_DEMAND = re.compile(r"선생님 확인\s*[:：]\s*(?!\s*(?:없|해당|원하실|안 하셔도))|주세요|주셔야|(?:하|보|넘기|고르|누르|넣)시면 (?:됩니다|돼요)|"
                     r"말씀(?:해 주| 전까지)|(?:하|넣으|보)시(?:는 것|기)[을를]? (?:추천|권)|정해\s*주|골라\s*주|할까요|될까요")
_NOT_DEMAND = re.compile(r"안 하셔도|있으(?:시)?면 (?:언제든 )?(?:말씀|알려)|봐도 됨|감사합니다|필요하(?:시)?면|원하(?:시)?면|궁금하(?:시)?면")
LOCKED = ("일하는 중", "쓰던 글 있음", "못 읽음")   # 묻는 창에서 체크할 수 없음
KNOWN = ("끝남", "내 답 필요", "메시지 없음", "보낸 뒤 대기", "답하는 중")


def demand_line(full: str) -> str:
    """답 끝부분에서 선생님께 부탁하는 줄 하나(마지막 것). 붙여 넣을 글(``` 안)의 '~해 줘'는 보지 않는다."""
    text = re.sub(r"```.*?(?:```|$)", "\n", full or "", flags=re.S)[-TAIL_CHARS:]
    hits = [ln.strip(" •-*\t") for ln in re.split(r"\n|(?<=[.?!요]) ", text) if _DEMAND.search(ln) and not _NOT_DEMAND.search(ln)]
    return hits[-1] if hits else ""


def judge(info: dict, now: float) -> tuple[bool, str]:
    """창 하나 → (닫을까, 까닭). 위에서부터 먼저 걸리는 것이 이긴다.
    info: streaming, pending_reply, queued, draft(None=못 읽음), paused, status, last_who,
    since(화면이 그대로인 때), merge_wait, asking, todo(선생님 할 일 한 줄), demand(부탁 같은 줄), finish_state."""
    status = info.get("status")
    if info.get("streaming") or info.get("pending_reply") or status == "답하는 중":
        return False, "일하는 중"
    if info.get("queued"):
        return False, "다음 일 기다림"
    draft = info.get("draft")
    if draft:
        return False, "쓰던 글 있음"
    if info.get("paused"):
        return True, "토큰 끝남"
    if draft is None or status not in KNOWN:
        return False, "못 읽음"
    since = info.get("since")
    age = None if since is None else now - float(since)
    if status == "메시지 없음":
        return (True, "빈 새 대화") if age is not None and age >= BLANK_AFTER else (False, "방금 연 창")
    if info.get("last_who") == "나" or status == "보낸 뒤 대기":
        return False, "답 안 옴"
    if info.get("merge_wait"):
        return False, "합치기 기다림"
    todo = " ".join(str(info.get("todo") or "").split())
    if info.get("asking") or todo:
        head = ASK_HEADS[1] if age is not None and age >= OLD_ASK else ASK_HEADS[0]
        return False, f"{head}: {(todo or '답이 필요해요')[:TODO_CHARS]}"
    demand = " ".join(str(info.get("demand") or "").split())
    if demand:
        return False, f"{ASK_HEADS[2]}: {demand[:TODO_CHARS]}"
    if info.get("finish_state") == "finished":
        return True, "끝남"
    if age is not None and age >= STOPPED_AFTER:
        return True, "멈춘 지 오래됨"
    return False, "방금 멈춤"


def is_ask(why: str) -> bool:
    return why.startswith(ASK_HEADS)


def keeps_for_teacher(why: str) -> bool:
    """자리가 모자라 저절로 닫을 때도 남길 까닭인가 — 선생님 몫이 남은 창(ISSUE-258)."""
    return is_ask(why) or why == "합치기 기다림"


def kind(why: str) -> str:
    """'남긴 창: 질문 1 · 일하는 중 1' 처럼 셀 때의 이름."""
    return "질문" if is_ask(why) else why
