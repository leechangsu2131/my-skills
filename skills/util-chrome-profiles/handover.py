"""답 카드에서 다른 계정에 넘기기 — 같은 그룹에 검토 · 다른 그룹에 보내기의 글·고르기(ISSUE-251)."""
from __future__ import annotations

AGAIN_SECONDS = 10 * 60   # 같은 것을 이 안에 두 번 보내지 않는다


def pick(candidates: list[dict], writer_key: str, writer_name: str = "", busy=()) -> dict | None:
    """할 일 없는 계정 목록(idle_accounts, 추천 순)에서 첫 사람. 쓴 계정·보내는 중·일하다 멈춘 계정은 뺀다."""
    for cand in candidates:
        key = cand.get("key")
        if key == writer_key or key in busy or (writer_name and cand.get("name") == writer_name):
            continue
        if str(cand.get("why") or "").startswith("멈춰"):
            continue
        return cand
    return None


def review_text(refs: list[str], writer: str) -> str:
    kind = "PR" if all(r.startswith("PR") for r in refs) else "MR"
    return (f"{', '.join(refs)} 를 독립 검토해 줘. 쓴 사람: {writer}. WORKER_START.md 와 검토 규칙대로 하고, "
            f"고칠 것은 {kind} 댓글로, 통과면 규칙대로 합쳐 줘.")


def group_message(group: str, name: str, did: str, todo: str) -> str:
    lines = [f"[{group} {name} 에서 넘어온 일]"]
    if did:
        lines.append(f"한 일: {did}")
    if todo:
        lines.append(f"하실 일: {todo}")
    return "\n".join(lines)


def sent_recently(sent: dict, keys, now: float) -> str:
    """keys 가운데 10분 안에 보낸 것이 있으면 받은 사람 이름, 없으면 ''."""
    for key in keys:
        row = sent.get(key)
        if row and now - row[0] < AGAIN_SECONDS:
            return row[1]
    return ""
