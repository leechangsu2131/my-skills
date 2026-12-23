"""한 줄로 일 지정하기 계획기 (ISSUE-185, 조각 1 — 순수 코드).

Qt·win32·AI 를 부르지 않고, 입력 한 줄과 현재 상태 dict 로 어디에·누구에게·어떤 방식으로
맡길지 정하는 `plan(text, context) -> dict | None` 만 둔다.
"""
from __future__ import annotations

import re
from datetime import datetime

_TASK_NO_RE = re.compile(r"(?<![A-Za-z0-9-])(?:T|MR|PR)\d+(?:-\d+)?(?![A-Za-z0-9-])", re.I)
_WORD_RE = re.compile(r"[0-9A-Za-z가-힣]+")
_PARTICLES = ("에서", "으로", "은", "는", "이", "가", "을", "를", "에", "의", "로", "과", "와", "도", "만", "서")
_MODE_WORDS = {"같이": "together", "나중에": "later"}


def _acc_key(acc: dict) -> str:
    return str(acc.get("key") or "").strip()


def _acc_label(acc: dict) -> str:
    return str(acc.get("name") or acc.get("key") or "").strip()


def _acc_matches_token(acc: dict, token: str) -> bool:
    low = token.lower()
    for field in ("key", "name"):
        val = str(acc.get(field) or "").strip().lower()
        if val and val == low:
            return True
    return False


def _task_pattern(task_no: str) -> re.Pattern[str]:
    return re.compile(r"(?<![A-Za-z0-9-])" + re.escape(task_no) + r"(?![A-Za-z0-9-])", re.I)


def _find_task_numbers(text: str) -> list[str]:
    seen: list[str] = []
    for m in _TASK_NO_RE.finditer(text or ""):
        key = m.group(0).upper()
        if key not in seen:
            seen.append(key)
    return seen


def _parse_leading(text: str, accounts: list[dict], groups: list[str]) -> tuple[str, dict | None, str, str]:
    """맨 앞 낱말(같이·나중에·그룹 이름·계정 번호/이름)을 떼어낸다.

    돌려주는 값: (mode, explicit_account, explicit_group, message).
    계정과 그룹은 정확히 같은 낱말일 때만 인정한다(`3학년`·`167쪽` 은 계정이 아님).
    """
    mode = "send"
    mode_set = False
    explicit_acc: dict | None = None
    explicit_group = ""
    rest = " ".join(str(text or "").split())
    group_list = sorted((str(g).strip() for g in groups if str(g).strip()), key=len, reverse=True)

    while rest:
        token, sep, tail = rest.partition(" ")
        if not mode_set and token in _MODE_WORDS:
            mode = _MODE_WORDS[token]
            mode_set = True
            rest = tail.lstrip()
            continue
        if not explicit_group:
            matched_group = ""
            for g in group_list:
                if rest == g or rest.startswith(g + " "):
                    matched_group = g
                    break
            if matched_group:
                explicit_group = matched_group
                rest = rest[len(matched_group):].lstrip()
                continue
        if explicit_acc is None:
            matched_acc = next((a for a in accounts if _acc_matches_token(a, token)), None)
            if matched_acc is not None:
                explicit_acc = matched_acc
                rest = tail.lstrip()
                continue
        break

    return mode, explicit_acc, explicit_group, rest.strip()


def _extract_words(text: str) -> list[str]:
    out: list[str] = []
    for raw in _WORD_RE.findall(str(text or "").lower()):
        if len(raw) >= 2 and raw not in out:
            out.append(raw)
    return out


def _strip_particle(word: str) -> str:
    for p in _PARTICLES:
        if word.endswith(p) and len(word) - len(p) >= 2:
            return word[: -len(p)]
    return word


def _term_matches(term: str, message_low: str, msg_words: list[str], msg_stems: list[str]) -> bool:
    t = str(term or "").strip().lower()
    if len(t) < 2:
        return False
    if " " in t or "-" in t:
        if t.isascii():
            return bool(re.search(r"(?<![A-Za-z0-9-])" + re.escape(t) + r"(?![A-Za-z0-9-])", message_low))
        return t in message_low
    if t.isascii() and t.isalnum():
        return any(w == t for w in msg_words)
    t_stem = _strip_particle(t)
    for w, st in zip(msg_words, msg_stems):
        if w == t or st == t or st == t_stem:
            return True
        if len(t) >= 2 and w.startswith(t):
            return True
    return False


def _score_account(acc: dict, message_low: str, msg_words: list[str], msg_stems: list[str]) -> tuple[int, list[str]]:
    """계정의 전문 주제(2점)·지난 대화 제목 낱말(1점) 일치 점수와 맞은 낱말 목록."""
    score = 0
    hits: list[str] = []
    seen_hits: set[str] = set()

    for topic in acc.get("topics") or []:
        t = str(topic or "").strip()
        if _term_matches(t, message_low, msg_words, msg_stems):
            score += 2
            tl = t.lower()
            if tl not in seen_hits:
                seen_hits.add(tl)
                hits.append(t)

    title_words: set[str] = set()
    for title in acc.get("titles") or []:
        for w in _extract_words(str(title or "")):
            st = _strip_particle(w)
            if len(st) >= 2:
                title_words.add(st)

    for w in sorted(title_words):
        if w in seen_hits:
            continue
        if _term_matches(w, message_low, msg_words, msg_stems):
            score += 1
            seen_hits.add(w)
            hits.append(w)

    return score, hits


def _idle_key(acc: dict) -> float:
    val = acc.get("idle_since")
    return float(val) if isinstance(val, (int, float)) else float("inf")


def _format_idle(idle_since, now) -> str:
    if not isinstance(idle_since, (int, float)) or not isinstance(now, (int, float)):
        return "쉬는 중"
    diff = int(now - idle_since)
    if diff < 60:
        return "방금 쉼"
    if diff < 3600:
        return f"{diff // 60}분 쉼"
    if diff < 86400:
        return f"{diff // 3600}시간 쉼"
    return f"{diff // 86400}일 쉼"


def _format_free_at(free_at, now) -> str:
    if not isinstance(free_at, (int, float)):
        return ""
    if isinstance(now, (int, float)):
        diff = int(free_at - now)
        if diff <= 0:
            return "곧"
        if diff < 60:
            return "1분 안"
        if diff < 3600:
            return f"{(diff + 59) // 60}분 뒤"
        hours, mins = divmod(diff // 60, 60)
        return f"{hours}시간 {mins}분 뒤" if mins else f"{hours}시간 뒤"
    return datetime.fromtimestamp(free_at).strftime("%H:%M")


def _short_title(text: str, item_key: str) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= 28:
        return clean
    return clean[:28].rstrip()


def _chat_group(chat: dict, acc_by_key: dict[str, dict], acc_by_name: dict[str, dict] | None = None) -> str:
    g = str(chat.get("group") or "").strip()
    if g:
        return g
    ck = str(chat.get("key") or "").strip()
    acc = acc_by_key.get(ck) if ck else None
    if acc is None and ck and acc_by_name:
        acc = acc_by_name.get(ck)
    return str(acc.get("group") or "").strip() if acc else ""


def _find_matching_chat(chats: list[dict], item_key: str, acc_by_key: dict[str, dict],
                        explicit_acc: dict | None, explicit_group: str,
                        last_group: str = "", acc_by_name: dict[str, dict] | None = None) -> tuple[dict | None, bool]:
    if not item_key:
        return None, False
    pat = _task_pattern(item_key)
    matches = [c for c in chats if isinstance(c, dict) and pat.search(str(c.get("title") or ""))]
    if not matches:
        return None, False
    if explicit_acc is not None:
        exp_key = _acc_key(explicit_acc)
        exp_name = str(explicit_acc.get("name") or "").strip()
        for c in matches:
            ck = str(c.get("key") or "").strip()
            if not ck:
                continue
            if (exp_key and ck == exp_key) or (not exp_key and exp_name and ck == exp_name):
                return c, False
        for c in matches:
            ck = str(c.get("key") or "").strip()
            if ck and exp_name and ck == exp_name and ck not in acc_by_key:
                return c, False
        return None, False
    if explicit_group:
        for c in matches:
            if _chat_group(c, acc_by_key, acc_by_name) == explicit_group:
                return c, False
        return None, False
    match_groups = list(dict.fromkeys(
        g for g in (_chat_group(c, acc_by_key, acc_by_name) for c in matches) if g
    ))
    if len(match_groups) >= 2:
        if last_group:
            for c in matches:
                if _chat_group(c, acc_by_key, acc_by_name) == last_group:
                    return c, True
        return matches[0], True
    return matches[0], False


def _guess_group(accounts: list[dict], groups: list[str], last_group: str,
                 message_low: str, msg_words: list[str], msg_stems: list[str]) -> tuple[str, bool]:
    candidates = [str(g).strip() for g in groups if str(g).strip()]
    if not candidates:
        candidates = list(dict.fromkeys(str(a.get("group") or "").strip() for a in accounts if str(a.get("group") or "").strip()))

    best_group = ""
    best_score = 0
    for g in candidates:
        g_score = 0
        for a in accounts:
            if str(a.get("group") or "").strip() == g:
                s, _ = _score_account(a, message_low, msg_words, msg_stems)
                g_score += s
        if g_score > best_score or (g_score > 0 and g_score == best_score and g == last_group):
            best_score = g_score
            best_group = g

    if best_group:
        return best_group, True
    if last_group:
        return last_group, True
    return "", False


def _rank_idle(candidates: list[dict], message_low: str, msg_words: list[str], msg_stems: list[str]) -> list[tuple[int, float, dict, list[str]]]:
    scored = []
    for acc in candidates:
        if acc.get("state") != "idle":
            continue
        score, hits = _score_account(acc, message_low, msg_words, msg_stems)
        scored.append((-score, _idle_key(acc), acc, hits))
    scored.sort(key=lambda row: (row[0], row[1], _acc_label(row[2])))
    return scored


def plan(text: str, context: dict | None = None) -> dict | None:
    """한 줄 지시를 실행 계획 dict 로 바꾼다. 빈 글이면 None."""
    if not text or not str(text).strip():
        return None

    ctx = context or {}
    accounts = [a for a in (ctx.get("accounts") or []) if isinstance(a, dict)]
    groups = [str(g).strip() for g in (ctx.get("groups") or []) if str(g).strip()]
    chats = [c for c in (ctx.get("chats") or []) if isinstance(c, dict)]
    last_group = str(ctx.get("last_group") or "").strip()
    now = ctx.get("now")

    import chain
    after_acc, after_rest = chain.split(text, accounts)
    if after_acc is not None and after_rest:
        after_key = _acc_key(after_acc)
        after_name = _acc_label(after_acc)
        after_group = str(after_acc.get("group") or "").strip()
        filtered_accounts = [
            a for a in accounts
            if not (after_key and _acc_key(a) == after_key) and a is not after_acc
        ]
        filtered_chats = [
            c for c in chats
            if not (after_key and str(c.get("key") or "").strip() == after_key)
        ]
        _m, inner_exp_acc, inner_exp_group, _inner_msg = _parse_leading(after_rest, filtered_accounts, groups)
        narrow_accounts = filtered_accounts
        inner_last_group = last_group
        if inner_exp_acc is None and not inner_exp_group and after_group:
            narrow_accounts = [
                a for a in filtered_accounts
                if str(a.get("group") or "").strip() == after_group
            ]
            inner_last_group = after_group
        inner = plan(after_rest, {
            **ctx,
            "accounts": narrow_accounts,
            "chats": filtered_chats,
            "last_group": inner_last_group,
        })
        if inner is None:
            return None
        is_idle = after_acc.get("state") == "idle"
        prefix_why = f"{after_name} 의 다음 답이 끝나면" if is_idle else f"{after_name} 끝나면"
        if inner_exp_acc is None:
            who = "쉬는 계정"
            who_key = ""
        else:
            who = str(inner.get("who") or "").strip() or _acc_label(inner_exp_acc)
            who_key = str(inner.get("who_key") or "").strip() or _acc_key(inner_exp_acc)
        inner_why = str(inner.get("why") or "").strip()
        why = f"{prefix_why} · {inner_why}" if inner_why else prefix_why
        return {
            "who": who,
            "who_key": who_key,
            "group": str(inner.get("group") or after_group).strip(),
            "where": str(inner.get("where") or "새 대화").strip(),
            "chat_url": str(inner.get("chat_url") or "").strip() if inner_exp_acc is not None else "",
            "item_key": str(inner.get("item_key") or "").strip(),
            "title": _short_title(after_rest, str(inner.get("item_key") or "").strip()),
            "message": after_rest,
            "mode": "chain",
            "after_key": after_key,
            "after_name": after_name,
            "queue_no": 0,
            "why": why,
            "guess": False,
            "others": [],
            "others_keys": [],
        }

    mode, explicit_acc, explicit_group, message = _parse_leading(text, accounts, groups)
    if not message:
        return None

    task_nos = _find_task_numbers(message)
    item_key = task_nos[0] if task_nos else ""
    acc_by_key = {_acc_key(a): a for a in accounts if _acc_key(a)}
    name_counts: dict[str, int] = {}
    for a in accounts:
        name = str(a.get("name") or "").strip()
        if name:
            name_counts[name] = name_counts.get(name, 0) + 1
    acc_by_name = {
        str(a.get("name") or "").strip(): a
        for a in accounts
        if str(a.get("name") or "").strip() and name_counts.get(str(a.get("name") or "").strip()) == 1
    }

    message_low = message.lower()
    msg_words = _extract_words(message)
    msg_stems = [_strip_particle(w) for w in msg_words]

    matched_chat, multi_group_chat = _find_matching_chat(
        chats, item_key, acc_by_key, explicit_acc, explicit_group,
        last_group=last_group, acc_by_name=acc_by_name,
    )
    chat_key_raw = str(matched_chat.get("key") or "").strip() if matched_chat else ""
    chat_acc = (acc_by_key.get(chat_key_raw) or acc_by_name.get(chat_key_raw)) if chat_key_raw else None

    guess = False
    group_guessed = False
    if explicit_group:
        group = explicit_group
    elif explicit_acc is not None and str(explicit_acc.get("group") or "").strip():
        group = str(explicit_acc.get("group") or "").strip()
    elif matched_chat is not None and _chat_group(matched_chat, acc_by_key, acc_by_name):
        group = _chat_group(matched_chat, acc_by_key, acc_by_name)
    else:
        group, group_guessed = _guess_group(accounts, groups, last_group, message_low, msg_words, msg_stems)
    guess = bool(group_guessed or multi_group_chat)

    scope = [a for a in accounts if str(a.get("group") or "").strip() == group] if group else list(accounts)
    ranked_idle = _rank_idle(scope, message_low, msg_words, msg_stems)

    who = ""
    who_key = ""
    where = ""
    chat_url = ""
    why_parts: list[str] = []
    other_rows: list[dict] = []
    chosen_acc: dict | None = None

    if explicit_acc is not None:
        chosen_acc = explicit_acc
        who = _acc_label(explicit_acc)
        who_key = _acc_key(explicit_acc)
        state = explicit_acc.get("state")
        if matched_chat:
            where = "하던 대화"
            chat_url = str(matched_chat.get("url") or "").strip()
            why_parts.append(f"{item_key} 하던 대화 이어서")
        else:
            where = "적어 두기" if mode == "later" else "새 대화"
            why_parts.append("직접 고름")
        if state in ("run", "ask"):
            why_parts.append("일하는 중")
        elif state == "paused":
            why_parts.append("멈춤")
        other_rows = [
            row[2] for row in ranked_idle
            if (row[2] is not explicit_acc) and (not who_key or _acc_key(row[2]) != who_key)
        ][:3]
    elif matched_chat is not None:
        chosen_acc = chat_acc
        who_key = _acc_key(chat_acc) if chat_acc else chat_key_raw
        who = _acc_label(chat_acc) if chat_acc else chat_key_raw
        where = "하던 대화"
        chat_url = str(matched_chat.get("url") or "").strip()
        why_parts.append(f"{item_key} 하던 대화 이어서")
        if chat_acc:
            if chat_acc.get("state") in ("run", "ask"):
                why_parts.append("일하는 중")
            elif chat_acc.get("state") == "paused":
                why_parts.append("멈춤")
        other_rows = [
            row[2] for row in ranked_idle
            if (row[2] is not chat_acc) and (not who_key or _acc_key(row[2]) != who_key)
        ][:3]
    elif ranked_idle:
        neg_score, _, chosen, hits = ranked_idle[0]
        chosen_acc = chosen
        who = _acc_label(chosen)
        who_key = _acc_key(chosen)
        where = "적어 두기" if mode == "later" else "새 대화"
        if neg_score < 0 and hits:
            why_parts.append(f"{', '.join(hits[:2])} 해 봄")
        else:
            why_parts.append("가장 오래 쉼")
        why_parts.append(_format_idle(chosen.get("idle_since"), now))
        other_rows = [
            row[2] for row in ranked_idle[1:]
            if (row[2] is not chosen) and (not who_key or _acc_key(row[2]) != who_key)
        ][:3]
    else:
        who = ""
        who_key = ""
        where = "적어 두기" if mode == "later" else ""
        free_candidates = [a for a in scope if isinstance(a.get("free_at"), (int, float))]
        if free_candidates:
            earliest = min(free_candidates, key=lambda a: float(a["free_at"]))
            when = _format_free_at(earliest["free_at"], now)
            label = _acc_label(earliest)
            why_parts.append(f"지금은 쉬는 계정 없음 · 가장 빨리 {label}({when})")
        else:
            why_parts.append("지금은 쉬는 계정 없음")

    queue_no = 0
    if mode == "send" and "일하는 중" in why_parts:
        mode = "line_up"
        queue_no = int((chosen_acc or {}).get("queue_count") or 0) + 1

    if multi_group_chat:
        why_parts.append(f"{item_key} 가 여러 그룹에 있음")
        why_parts.append("짐작")
    elif group_guessed:
        why_parts.append("그룹 짐작")

    others = [_acc_label(a) for a in other_rows]
    others_keys = [_acc_key(a) for a in other_rows]

    return {
        "who": who,
        "who_key": who_key,
        "group": group,
        "where": where,
        "chat_url": chat_url,
        "item_key": item_key,
        "title": _short_title(message, item_key),
        "message": message,
        "mode": mode,
        "queue_no": queue_no,
        "why": " · ".join(p for p in why_parts if p),
        "guess": guess,
        "others": others,
        "others_keys": others_keys,
    }
