# -*- coding: utf-8 -*-
"""하이톡 한 분께 보내기 — 채우고 멈춤(fill) → 확인한 뒤 보내기(send).

  python send_one.py fill --student 학생A --body-file 글.txt [--again]
  python send_one.py send --confirm SEND_HITALK     (fill 로 채워 둔 그 글만)
  python send_one.py cancel                         (채운 칸을 비움)

결과는 표준출력에 JSON 한 줄: status = filled / sent / unknown / cancelled / blocked.
끝난 값: 0 정상, 1 막힘(안 보냄), 2 보냈는지 확인 못 함.

- 받는 분: 이름이 똑같은 학부모 방이 정확히 하나일 때만. 고른 뒤 머리글이 같은지 다시 봄.
  (여러 명 보내기의 click_student 는 이름 일부만 같아도 누르므로 쓰지 않는다.)
- 'sent' 는 화면에서 확인했을 때만. 모르면 'unknown' 이고 저절로 다시 보내지 않는다.
- 같은 학생에게 같은 글은 두 번 안 보낸다. 선생님이 하이톡을 보고 다시 보내기로 했으면 fill --again.
- 기록(이름·글)은 data_dir()/send_one 아래에만.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import pathlib
import re
import socket
import sys
import time
from datetime import datetime

SKILL_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SKILL_DIR))
sys.path.insert(0, str(SKILL_DIR.parent / "_shared"))
import hitalk_sender as hs  # noqa: E402
from skill_env import data_dir  # noqa: E402

CONFIRM = "SEND_HITALK"
CSS, XPATH = "css selector", "xpath"      # selenium By 의 값 (selenium 없이도 시험이 돌게 글자로)
WAIT_HEADER, WAIT_SENT, SETTLE, POLL = 4.0, 8.0, 1.0, 0.3
LOCK_STALE_SEC = 600

PARENT = r"(?:학부모님|학부모|보호자|어머님|어머니|아버님|아버지|엄마|아빠)"


# contenteditable 칸: 값만 바꾸면 '보내기'가 안 켜져 execCommand 로 넣는다. 줄은 하나씩(통째로 넣으면 빈 줄이 늘어남).
# 끝에 이어 쓰므로 늦게 뜬 쓰던 글이 있어도 덮지 않는다. Enter 를 치지 않아 쓰다가 나가는 일이 없다.
INSERT_JS = """const box = arguments[0]; box.focus(); if (document.activeElement !== box) return;
const sel = window.getSelection(); sel.selectAllChildren(box); sel.collapseToEnd();
arguments[1].split('\\n').forEach((line, i) => {
  if (i) document.execCommand('insertLineBreak');
  if (line) document.execCommand('insertText', false, line);
});"""
CLEAR_JS = """const box = arguments[0]; box.focus(); if (document.activeElement !== box) return;
window.getSelection().selectAllChildren(box); document.execCommand('delete');"""


class Blocked(Exception):
    """보내지 않고 멈춤. code 는 부르는 쪽(T289)용, message 는 선생님이 읽는 글."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


# ──────────────────────────── 판단 ────────────────────────────

def squash(text: str) -> str:
    return re.sub(r"[\s\u200b]+", "", text or "")


def clean_body(text: str) -> str:
    """하이톡은 Enter 가 전송이라 줄바꿈은 \\n 하나로, 탭(칸을 옮겨 감)은 빈칸으로."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    return text.strip()


def same_text(draft: str, body: str) -> bool:
    def lines(t):
        t = (t or "").replace("\r\n", "\n").replace("\xa0", " ")
        return [re.sub(r" +", " ", ln).rstrip() for ln in t.strip().split("\n")]
    return lines(draft) == lines(body)


def classify(title: str, name: str) -> str:
    """대화방 제목 → parent(이 학생의 학부모) / student / unsure(같은 이름인데 모양을 모름) / other.

    목록 모양은 「이름 학부모(별명)」(2026-12-29 학교 PC). '학부모'에 붙은 괄호만 별명으로 보고 떼고 본다
    (띄어 쓴 괄호는 모르는 모양). 별명이 다른 학부모 둘은 둘 다 parent 라 pick_room 이 고르지 않는다."""
    if isinstance(title, UnknownTitle):
        # 제목 요소를 정하지 못한 행에서는 미리보기까지 포함해 이름이 보이면 멈춥니다.
        return "unsure" if squash(name) in squash(title.row_text) else "other"
    t = " ".join((title or "").split())
    t = re.sub(rf"({PARENT}|학생)\((?:[^()]|\([^()]*\))*\)$", r"\1", t)      # 짝이 맞는 괄호 하나만
    n = re.escape(name)
    if re.fullmatch(rf"{n}\s*(?:학생\s*)?(?:{PARENT}|\(\s*{PARENT}\s*\)|\[\s*{PARENT}\s*\])", t):
        return "parent"
    if re.fullmatch(rf"{n}\s*(?:학생|\(\s*학생\s*\))?", t):
        return "student"
    if re.search(rf"(?<![가-힣A-Za-z]){n}(?:(?![가-힣A-Za-z])|(?=\s*(?:학생|{PARENT})))", t):
        return "unsure"
    return "other"


def pick_room(titles: list[str], name: str) -> int:
    kinds = [classify(t, name) for t in titles]
    parents = [i for i, k in enumerate(kinds) if k == "parent"]
    if len(parents) > 1:
        raise Blocked("many", f"이름이 같은 학부모 방이 {len(parents)}개라 고르지 않았습니다. 하이톡에서 직접 보내 주세요.")
    if "unsure" in kinds:
        raise Blocked("unsure", "같은 이름인데 누구 방인지 모르는 대화방이 있어 고르지 않았습니다. 하이톡에서 직접 보내 주세요.")
    if parents:
        return parents[0]
    if "student" in kinds:
        raise Blocked("student_only", "학생 방만 있고 학부모 방이 없습니다. 보내지 않았습니다.")
    if any(name in squash(t) for t in titles):
        raise Blocked("partial", "이름이 똑같은 학부모 방이 없습니다(이름 일부만 같은 방은 고르지 않습니다).")
    raise Blocked("none", "학부모 대화방을 찾지 못했습니다. 하이클래스 로그인과 학생 이름을 확인해 주세요.")


# ──────────────────────────── 화면 ────────────────────────────

class UnknownTitle(str):
    """목록 행에서 제목 요소를 유일하게 찾지 못했을 때의 안전한 표식."""

    def __new__(cls, row_text: str):
        obj = super().__new__(cls, "")
        obj.row_text = row_text
        return obj

class Screen:
    """하이톡 화면. 선택자는 hitalk_sender.py 와 dom_selectors.json 에 있는 것만 쓴다."""

    def __init__(self, driver):
        self.d = driver

    @staticmethod
    def _text(el, selector: str) -> str:
        for found in el.find_elements(CSS, selector):
            if found.is_displayed() and found.text.strip():
                return found.text.strip()
        return ""

    def _rows(self) -> list:
        rows = [el for el in self.d.find_elements(CSS, ".profile-info-wrap")
                if el.is_displayed() and el.text.strip()
                and not el.find_elements(XPATH, "ancestor-or-self::*[contains(@class,'chatting-top-wrap')]")]
        if rows:
            return rows
        return [el for el in self.d.find_elements(CSS, "ul li")
                if el.is_displayed() and el.text.strip()
                and not el.find_elements(CSS, "li")
                and not el.find_elements(XPATH, "ancestor-or-self::*[contains(@class,'chatting-top-wrap')]")]

    def rooms(self) -> list[tuple[str, object]]:
        out = []
        for row in self._rows():
            title = " ".join(self._text(row, ".name").split())
            if not title:
                titles = [el for el in row.find_elements(CSS, "span.font-bold.text-text-default")
                          if el.is_displayed() and el.text.strip()]
                title = " ".join(titles[0].text.split()) if len(titles) == 1 else UnknownTitle(row.text)
            out.append((title, row))
        return out

    def search(self, name: str) -> bool:
        # 이 스킬은 화면에 보이는 정확한 HiTalk 검색칸 하나만 사용합니다.
        inputs = [el for el in self.d.find_elements(CSS, "input[type='text']")
                  if el.is_displayed() and el.get_attribute("placeholder") in
                  ("대화방 검색", "이름, #태그 검색")]
        if len(inputs) != 1:
            return False
        box = inputs[0]
        box.click()
        time.sleep(0.1)
        box.send_keys("\ue009a")        # Keys.CONTROL + "a" (React 검색칸 비우기)
        time.sleep(0.1)
        box.send_keys("\ue017")         # Keys.DELETE
        time.sleep(0.1)
        box.send_keys(name)
        if (box.get_attribute("value") or "") != name:
            return False
        time.sleep(1.5)
        return True

    def open(self, row) -> None:
        self.d.execute_script("arguments[0].scrollIntoView({block:'center'});", row)
        row.click()

    def header(self) -> str:
        old_selectors = (".chatting-top-wrap .chatting-opponent-info p", ".chatting-opponent-info p")
        selectors = (*old_selectors, "p.min-w-0.shrink.truncate.font-bold.text-leading-b1.text-text-default")
        candidates = []
        seen = set()
        for selector in selectors:
            for el in self.d.find_elements(CSS, selector):
                identity = getattr(el, "id", id(el))
                if identity in seen:
                    continue
                seen.add(identity)
                if not el.is_displayed() or not el.text.strip():
                    continue
                if el.find_elements(XPATH, "ancestor-or-self::ul"):
                    continue
                value = " ".join(el.text.split())
                if re.fullmatch(rf".+\s+{PARENT}(?:\s*\(.*\))?", value):
                    candidates.append(value)
        if len(candidates) > 1:
            raise Blocked("header_candidates", "방 제목 모양의 머리글 후보가 둘 이상입니다. 보내지 않았습니다.")
        if candidates:
            return candidates[0]
        # 확인된 새 선택자에 제목 모양이 없을 때는 원래 선택자의 글을 그대로 돌려준다.
        for selector in old_selectors:
            for el in self.d.find_elements(CSS, selector):
                if el.is_displayed() and el.text.strip():
                    return " ".join(el.text.splitlines()[0].split())
        return ""

    def draft(self) -> str | None:
        box = hs.find_chat_input(self.d)
        if not box:
            return None
        if box.tag_name.lower() == "textarea":
            return box.get_attribute("value") or ""
        return self.d.execute_script("return arguments[0].innerText", box) or ""

    def type(self, text: str) -> None:
        box = hs.find_chat_input(self.d)
        if box.tag_name.lower() == "textarea":
            hs.type_message_with_newlines(self.d, box, text)
        else:
            self.d.execute_script(INSERT_JS, box, text)

    def clear_draft(self) -> None:
        box = hs.find_chat_input(self.d)
        if box.tag_name.lower() == "textarea":
            hs.clear_chat_input(self.d, box)
        else:
            self.d.execute_script(CLEAR_JS, box)

    def clear_search(self) -> None:
        hs.clear_search(self.d)

    def send_control(self):
        """'보내기' 라고만 적힌 단추. 없으면 확인한 그 입력칸에서 Enter (지금 코드의 방법)."""
        buttons = [b for b in self.d.find_elements(XPATH, "//button[contains(., '보내기')]")
                   if b.is_displayed() and squash(b.text) == "보내기"]
        if len(buttons) > 1:
            raise Blocked("send_button", "'보내기' 단추가 여러 개라 누르지 않았습니다.")
        if buttons:
            if not buttons[0].is_enabled() or buttons[0].get_attribute("aria-disabled") == "true":
                raise Blocked("button_off", "'보내기' 단추가 꺼져 있어 보내지 않았습니다. 하이톡의 글 쓰는 칸을 확인해 주세요.")
            return buttons[0].click
        box = hs.find_chat_input(self.d)
        if not box:
            raise Blocked("no_input", "글 쓰는 칸을 찾지 못해 보내지 않았습니다.")
        return lambda: box.send_keys("\ue007")      # Keys.ENTER

    def shown(self, body: str) -> int:
        """대화 화면에 이 글이 몇 번 보이나 (왼쪽 목록의 미리보기와 글 쓰는 칸은 뺌)."""
        key = squash(body)
        page = squash(self.d.execute_script("return document.body.innerText") or "")
        elsewhere = [r.text for r in self._rows()]
        box = hs.find_chat_input(self.d)
        if box and box.tag_name.lower() != "textarea":      # DIV 칸의 글은 화면 글에 섞여 나온다
            elsewhere.append(self.draft())
        return page.count(key) - sum(squash(t).count(key) for t in elsewhere)


# ──────────────────────────── 기록 ────────────────────────────

def folder() -> pathlib.Path:
    return pathlib.Path(data_dir("admin-hitalk-sender", "send_one"))


def message_key(name: str, body: str) -> str:
    return hashlib.sha256(f"{squash(name)}\n{squash(body)}".encode("utf-8")).hexdigest()


def history(key: str) -> str:
    """이 학생·글의 마지막 기록: '' / sending / sent / unknown.
    aborted(누르기 전에 멈춤)는 바로 앞의 sending 만 물린다 — 그 전의 '보냄'은 남는다."""
    f = folder() / "sent_log.jsonl"
    last = before = ""
    if f.is_file():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if row["key"] == key:
                    if row["status"] == "aborted":
                        last = before
                    else:
                        before, last = last, row["status"]
            except (ValueError, KeyError, TypeError):
                raise Blocked("log_broken", f"보낸 기록을 읽지 못해 멈춥니다: {f}")
    return last


def record(state: dict, status: str) -> None:
    row = {"at": datetime.now().isoformat(timespec="seconds"), "status": status,
           **{k: state[k] for k in ("student", "to", "key", "body")}}
    with open(folder() / "sent_log.jsonl", "a", encoding="utf-8") as fp:
        fp.write(json.dumps(row, ensure_ascii=False) + "\n")


def refuse_repeat(key: str) -> None:
    last = history(key)
    if last == "sent":
        raise Blocked("already_sent", "이 학생에게 같은 글을 이미 보냈습니다.")
    if last in ("sending", "unknown"):
        raise Blocked("maybe_sent", "같은 글을 보냈는지 확인 못 한 적이 있습니다. 하이톡에서 먼저 확인해 주세요.")


def state_path() -> pathlib.Path:
    return folder() / "state.json"


def load_state() -> dict | None:
    try:
        return json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@contextlib.contextmanager
def only_one():
    """단추를 두 번 눌러도 두 벌이 같이 돌지 않게."""
    lock = folder() / "lock"
    if lock.exists() and time.time() - lock.stat().st_mtime > LOCK_STALE_SEC:
        lock.unlink(missing_ok=True)
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        raise Blocked("busy", "앞 보내기가 아직 하는 중입니다. 잠시 뒤 다시 하세요.")
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


# ──────────────────────────── 세 가지 일 ────────────────────────────

def wait_for(check, seconds: float) -> bool:
    end = time.time() + seconds
    while True:
        if check():
            return True
        if time.time() >= end:
            return False
        time.sleep(POLL)


def in_room(screen, room: str) -> bool:
    return squash(screen.header()) == squash(room)


def fill(screen, name: str, body: str, again: bool = False) -> dict:
    name, body = " ".join((name or "").split()), clean_body(body)
    key = message_key(name, body)
    previous = load_state()
    if previous and previous.get("key") != key:
        state_path().unlink(missing_ok=True)     # 다른 학생·글을 채우려다 막혀도 앞 것이 send 되지 않게
        previous = None
    if not name:
        raise Blocked("no_student", "학생 이름이 비었습니다.")
    if not body:
        raise Blocked("no_body", "보낼 글이 비었습니다.")
    if not again:
        refuse_repeat(key)

    if not screen.search(name):
        raise Blocked("no_search", "하이톡 검색칸이 안 보입니다. 하이클래스에 로그인하고 하이톡 화면을 열어 주세요.")
    rooms = screen.rooms()
    time.sleep(SETTLE)                       # 늦게 뜨는 검색 결과가 있으면 다시 읽어서 잡는다
    rooms = screen.rooms()
    title, row = rooms[pick_room([t for t, _ in rooms], name)]
    screen.open(row)
    if not wait_for(lambda: in_room(screen, title), WAIT_HEADER):
        raise Blocked("header", "대화방을 눌렀는데 머리글의 이름이 다릅니다. 아무것도 쓰지 않았습니다.")
    time.sleep(SETTLE)                       # 쓰던 글이 머리글보다 늦게 뜰 수 있다
    draft = screen.draft()
    if draft is None:
        raise Blocked("no_input", "글 쓰는 칸을 찾지 못했습니다.")
    ours = bool(previous and previous.get("key") == key and same_text(draft, body))
    if draft.strip() and not ours:
        raise Blocked("draft_exists", "그 대화방에 쓰던 글이 있습니다. 지우지 않았습니다. 보내거나 지운 뒤 다시 하세요.")
    if not ours:
        screen.type(body)
        if not in_room(screen, title):
            raise Blocked("room_changed", "글을 쓰는 동안 대화방이 바뀌었습니다. 하이톡의 글 쓰는 칸을 확인해 주세요.")
        typed = screen.draft() or ""
        if not same_text(typed, body):
            if squash(typed) in squash(body):    # 방금 이 도구가 쓰다 만 것만 지운다
                screen.clear_draft()
                raise Blocked("body_differs", "글이 다 들어가지 않아 칸을 비웠습니다.")
            raise Blocked("body_differs", "칸의 글이 넣으려던 글과 다릅니다. 지우지 않았으니 하이톡에서 확인해 주세요.")

    last_blocked = None

    def send_ready() -> bool:
        nonlocal last_blocked
        try:
            screen.send_control()
            return True
        except Blocked as e:
            if e.code != "button_off":
                raise
            last_blocked = e
            return False

    try:
        ready = wait_for(send_ready, WAIT_HEADER)
    except Blocked:
        if in_room(screen, title) and same_text(screen.draft() or "", body):
            screen.clear_draft()
            state_path().unlink(missing_ok=True)
        raise
    if not ready:
        # 글을 넣은 뒤 보내기 단추가 안 켜지면 우리가 넣은 글은 되돌리고 filled 라고 하지 않는다.
        if in_room(screen, title) and same_text(screen.draft() or "", body):
            screen.clear_draft()
            state_path().unlink(missing_ok=True)
        raise last_blocked

    state = {"student": name, "to": title, "body": body, "key": key, "again": again,
             "at": datetime.now().isoformat(timespec="seconds")}
    state_path().write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "status": "filled", "student": name, "to": title, "body": body,
            "message": "채웠습니다. 아직 보내지 않았습니다."}


def send(screen, confirm: str) -> dict:
    if confirm != CONFIRM:
        raise Blocked("no_confirm", f"보내려면 --confirm {CONFIRM}")
    state = load_state()
    if not state:
        raise Blocked("not_filled", "채워 둔 글이 없습니다. fill 부터 하세요.")
    room, body = state["to"], state["body"]
    if not state.get("again"):
        refuse_repeat(state["key"])

    def check():
        titles = [t for t, _ in screen.rooms()]
        try:                                 # 그새 별명이 다른 학부모가 더 보여도 멈춘다
            same = squash(titles[pick_room(titles, state["student"])]) == squash(room)
        except Blocked:
            same = False
        if not same:
            raise Blocked("room_list", "왼쪽 목록에서 받는 분 방이 하나로 보이지 않습니다. fill 부터 다시 하세요.")
        if not in_room(screen, room):
            raise Blocked("room_changed", "채운 뒤 다른 대화방으로 바뀌었습니다. 보내지 않았습니다.")
        if not same_text(screen.draft() or "", body):
            raise Blocked("body_changed", "채운 뒤 글이 바뀌었습니다. 보내지 않았습니다.")

    check()
    record(state, "sending")                 # 누르기 전에 적어 둔다: 중간에 꺼져도 다시 안 보냄
    try:
        press = screen.send_control()
        before = screen.shown(body)
        check()                              # 누르기 바로 전에 한 번 더
        state_path().unlink()                # 누른 뒤 꺼져도 send 가 같은 글을 또 보내지 않게
    except BaseException:
        record(state, "aborted")
        raise

    def confirmed():
        draft = screen.draft()
        return in_room(screen, room) and draft is not None and not draft.strip() and screen.shown(body) > before

    try:
        press()
        ok = wait_for(confirmed, WAIT_SENT)
    except Exception:
        ok = False                           # 눌렀는지·갔는지 모름
    with contextlib.suppress(OSError):      # 못 적어도 'sending' 이 남아 다시 안 보냄. 결과는 그대로 알린다
        record(state, "sent" if ok else "unknown")
    return {"ok": ok, "status": "sent" if ok else "unknown", "student": state["student"], "to": room, "body": body,
            "message": "보냈습니다." if ok else "보냈는지 확인 못 함 — 하이톡에서 확인해 주세요. 저절로 다시 보내지 않습니다."}


def cancel(screen) -> dict:
    state = load_state()
    if not state:
        return {"ok": True, "status": "cancelled", "message": "채워 둔 글이 없습니다."}
    cleared = in_room(screen, state["to"]) and same_text(screen.draft() or "", state["body"])
    if cleared:
        screen.clear_draft()
        screen.clear_search()
    state_path().unlink(missing_ok=True)
    return {"ok": True, "status": "cancelled", "student": state["student"], "to": state["to"],
            "message": "보내지 않고 칸을 비웠습니다." if cleared else
                       "보내지 않습니다. 대화방이나 글이 바뀌어 칸은 그대로 두었으니 하이톡에서 확인해 주세요."}


# ──────────────────────────── 크롬 연결 ────────────────────────────

def remote_port() -> int:
    try:
        return int(json.loads((SKILL_DIR / "config.json").read_text(encoding="utf-8")).get("remote_port", 9223))
    except (OSError, ValueError, TypeError):
        return 9223


def candidate_ports() -> list[int]:
    """9222를 먼저 확인하고 설정 포트는 중복 없이 뒤에 둡니다."""
    return list(dict.fromkeys([9222, remote_port()]))


def wake_tab(driver) -> None:
    """가려진 탭에서 타이머·상태 갱신이 멈추지 않게 한다(탭을 앞으로 꺼내지 않음)."""
    for method, params in (
        ("Emulation.setFocusEmulationEnabled", {"enabled": True}),
        ("Page.setWebLifecycleState", {"state": "active"}),
    ):
        with contextlib.suppress(Exception):
            driver.execute_cdp_cmd(method, params)


def open_screen() -> Screen:
    if hs.SELENIUM_IMPORT_ERROR is not None:
        raise Blocked("no_selenium", f'selenium이 없습니다: python -m pip install -r "{hs.REQUIREMENTS_PATH}"')
    attempts = []
    for port in candidate_ports():
        try:
            socket.create_connection(("localhost", port), timeout=0.4).close()
        except OSError:
            attempts.append(f"{port}: 연결할 수 없음")
            continue
        try:
            # attach() 가 내는 진행 글이 결과 JSON에 섞이지 않게 한다.
            with contextlib.redirect_stdout(io.StringIO()):
                driver = hs.attach(port)
            targets = driver.execute_cdp_cmd("Target.getTargets", {})["targetInfos"]
            tabs = [t for t in targets if t.get("type") == "page" and "hitalk" in t.get("url", "").lower()]
            if len(tabs) > 1:
                raise Blocked("no_tab", f"{port}: 하이톡 탭이 {len(tabs)}개라 어느 탭인지 정하지 못했습니다. 하나만 남겨 주세요.")
            if not tabs:
                attempts.append(f"{port}: 하이톡 탭 없음")
                continue
            target_id = tabs[0]["targetId"]
            handles = driver.window_handles
            handle = next((h for h in handles if h in (target_id, "CDwindow-" + target_id)), None)
            if handle is None:
                attempts.append(f"{port}: 하이톡 탭 핸들을 찾지 못함")
                continue
            if driver.current_window_handle != handle:
                driver.switch_to.window(handle)
            wake_tab(driver)
            return Screen(driver)
        except Blocked:
            raise
        except (Exception, SystemExit) as e:
            attempts.append(f"{port}: attach/탭 확인 실패({type(e).__name__})")
            continue
    if not attempts or all("연결할 수 없음" in item for item in attempts):
        raise Blocked("no_chrome", "하이톡 크롬이 없습니다. launch_chrome_hiclass.bat 으로 이미 로그인된 크롬을 열어 주세요.")
    raise Blocked("no_tab", "하이톡 크롬 확인 실패 — " + "; ".join(attempts) + ". 로그인된 크롬에서 하이톡 탭 하나를 열어 주세요.")


def main(argv: list[str] | None = None, screen_factory=open_screen) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fill")
    f.add_argument("--student", required=True)
    f.add_argument("--body-file", required=True)
    f.add_argument("--again", action="store_true")
    s = sub.add_parser("send")
    s.add_argument("--confirm", default="")
    sub.add_parser("cancel")
    a = ap.parse_args(argv)

    try:
        # 가져다 쓰는 함수가 학생 이름을 화면에 찍으므로 버린다 (표준출력은 JSON 한 줄만)
        with contextlib.redirect_stdout(io.StringIO()):
            if a.cmd == "send" and a.confirm != CONFIRM:
                raise Blocked("no_confirm", f"보내려면 --confirm {CONFIRM}")
            body = pathlib.Path(a.body_file).read_text(encoding="utf-8-sig") if a.cmd == "fill" else ""
            with only_one():
                screen = screen_factory()
                if a.cmd == "fill":
                    out = fill(screen, a.student, body, a.again)
                elif a.cmd == "send":
                    out = send(screen, a.confirm)
                else:
                    out = cancel(screen)
    except Blocked as e:
        out = {"ok": False, "status": "blocked", "code": e.code, "message": e.message}
    except Exception as e:      # 화면이 바뀌는 등 — 글·이름이 섞일 수 있는 오류 문장은 내보내지 않는다
        out = {"ok": False, "status": "blocked", "code": "error",
               "message": f"하이톡 화면에서 멈췄습니다({type(e).__name__}). 하이톡을 확인한 뒤 다시 하세요."}
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 2 if out["status"] == "unknown" else 1


if __name__ == "__main__":
    raise SystemExit(main())
