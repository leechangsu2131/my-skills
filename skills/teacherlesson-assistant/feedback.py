"""📣 신고·제안 — 수업 비서 화면에서 남긴 '문제 신고'와 '제안'을 이 PC 데이터 폴더에 모은다.

크롬프로필 매니저의 '문제 신고'(util-chrome-profiles ISSUE-151)와 같은 생각이다: 선생님이 "이상해"·"이런 게 있으면"
한마디만 하면, 나중에 Claude 가 그 묶음부터 읽고 어느 화면에서 무슨 일이 있었는지 바로 안다.

저장 위치(저장소 밖): 내 문서\\my-skills-data\\teacherlesson-assistant\\feedback\\<YYYYMMDD-HHMMSS>-<report|idea>\\
    README.txt   시각·종류·PC·어느 수업 화면이었나·선생님이 적은 글 (사람이 읽는 용)
    state.json   같은 내용을 기계가 읽게 + 화면 상태 + 서버 상태(비밀값 없음)
    errors.txt   (문제 신고만) 최근 30분 서버 오류 + 화면(브라우저) 오류
    screen.png   보내기를 누른 때의 PC 화면 전체(교사 결정 12-25). 못 찍으면 README 에 까닭만 적고 신고는 저장한다
    처리됨.txt    Claude 가 읽고 처리했다는 표시(없으면 아직 안 본 것)

학생 정보: 글 파일에는 수업 메모·녹음·학생 이름을 **자동으로 붙이지 않는다**. 화면이 보내는 값도 허용 목록 낱말만 받는다.
화면 사진과 선생님 글에는 학생 이름이 있을 수 있어 이 폴더는 저장소에 올리지 않고, ISSUES 로 옮길 때는 '학생A' 로 바꾼다.

    python feedback.py list [--all]          안 본 신고·제안 목록(--all: 처리한 것까지)
    python feedback.py show <번호>            한 건 전체
    python feedback.py done <번호> [메모]      처리 표시(폴더는 지우지 않음)
"""
from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
import threading
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

SKILL = "teacherlesson-assistant"
FOLDER = "feedback"
KINDS = {"report": "🐞 문제 신고", "idea": "💡 제안"}
MAX_TEXT = 2000          # 글 길이(글자)
MAX_PAGE_ERRORS = 20     # 화면 오류 개수
MAX_SHIFT_LOG = 12       # 최근 Shift/blur 신호 개수(글자 키는 없음)
MAX_SHIFT_GAP_MS = 3_600_000
MAX_SHIFT_CODE_LEN = 32
_SHIFT_CODE_RE = re.compile(r"^[A-Za-z0-9_:-]*$")
MAX_ERR_LEN = 300        # 오류 한 줄 길이
MAX_DETAIL_LEN = 1500    # 서버 오류의 호출 기록 길이
ERROR_MINUTES = 30       # 문제 신고에 붙일 서버 오류 범위
KEEP_DONE = 100          # 처리한 것은 이만큼만 남김(안 본 것은 절대 안 지움)
DONE_FILE = "처리됨.txt"
SCREEN_FILE = "screen.png"
ID_RE = re.compile(r"^\d{8}-\d{6}-(?:report|idea)(?:-\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_VIEWPORT_RE = re.compile(r"^\d{2,5}x\d{2,5}$")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")


def _clean_text(value: str) -> str:
    return _SURROGATE_RE.sub("\ufffd", value)


def _write_text(path: Path, content: str) -> None:
    path.write_text(_clean_text(content), encoding="utf-8")


def _one_line(value, limit: int) -> str:
    return " ".join(_clean_text(_CTRL_RE.sub("", str(value))).split())[:limit]


class ErrorLog:
    """최근 서버 오류를 메모리에 조금 담아 둔다(파일 아님 — 서버를 끄면 사라짐). 같은 오류가 이어지면 횟수만 올린다."""

    def __init__(self, size: int = 50):
        self._items: deque[dict] = deque(maxlen=size)
        self._lock = threading.Lock()

    def add(self, where: str, message: str, detail: str = "", now: datetime | None = None) -> None:
        item = {"at": (now or datetime.now()).isoformat(timespec="seconds"),
                "where": _one_line(where, 120), "message": _one_line(message, MAX_ERR_LEN),
                "detail": _clean_text(_CTRL_RE.sub("", str(detail)))[-MAX_DETAIL_LEN:], "count": 1}
        with self._lock:
            last = self._items[-1] if self._items else None
            if last and last["where"] == item["where"] and last["message"] == item["message"]:
                last["count"] += 1
                last["at"] = item["at"]
            else:
                self._items.append(item)

    def add_exception(self, where: str = "서버", exc_info=None, now: datetime | None = None) -> None:
        """처리 못 한 예외(서버 handle_error 에서). 브라우저가 연결을 끊은 것(ConnectionError)은 정상이라 안 담는다."""
        import traceback
        etype, evalue, tb = exc_info or sys.exc_info()
        if etype is None or issubclass(etype, ConnectionError):
            return
        self.add(where, f"{etype.__name__}: {evalue}", "".join(traceback.format_exception(etype, evalue, tb)), now)

    def recent(self, minutes: int = ERROR_MINUTES, now: datetime | None = None) -> list[dict]:
        since = (now or datetime.now()) - timedelta(minutes=minutes)
        with self._lock:
            return [dict(i) for i in self._items if datetime.fromisoformat(i["at"]) >= since]


def git_head(root: Path) -> str:
    """지금 코드 커밋(짧은 번호). 읽기만 하고, 안 되면 빈 글."""
    try:
        res = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(root), capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return res.stdout.strip() if res.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def clean_client(raw) -> dict:
    """화면이 보낸 상태에서 허용 목록 낱말만 받는다(길이 제한). 메모·이름이 섞일 길이 없게 나머지는 버린다."""
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    date_value = str(raw.get("date", "")).strip()
    if _DATE_RE.match(date_value):
        out["date"] = date_value
    for key, limit in (("period", 10), ("subject", 40), ("title", 80), ("record_key", 120), ("mode", 20)):
        value = _one_line(raw.get(key, ""), limit) if raw.get(key) is not None else ""
        if value:
            out[key] = value
    viewport = str(raw.get("viewport", "")).strip()
    if _VIEWPORT_RE.match(viewport):
        out["viewport"] = viewport
    if raw.get("user_agent"):
        out["user_agent"] = _one_line(raw["user_agent"], 200)
    errs = raw.get("page_errors")
    if isinstance(errs, list):
        out["page_errors"] = [e for e in (_one_line(x, MAX_ERR_LEN) for x in errs[-MAX_PAGE_ERRORS:] if isinstance(x, str)) if e]
    if isinstance(raw.get("key_menu_opened"), bool):
        out["key_menu_opened"] = raw["key_menu_opened"]
    slog = raw.get("shift_log")
    if isinstance(slog, list):
        cleaned_log = []
        for ev in slog[-MAX_SHIFT_LOG:]:
            if not isinstance(ev, dict):
                continue
            et = ev.get("t")
            gap = ev.get("gap")
            if not (isinstance(gap, int) and not isinstance(gap, bool) and 0 <= gap <= MAX_SHIFT_GAP_MS):
                continue
            if et == "blur":
                cleaned_log.append({"t": "blur", "gap": gap})
            elif et in ("down", "up"):
                side = ev.get("side")
                rep = ev.get("repeat")
                if side in ("L", "R", "?") and isinstance(rep, bool):
                    item = {"t": et, "side": side, "repeat": rep, "gap": gap}
                    if side == "?":
                        raw_code = ev.get("code")
                        if isinstance(raw_code, str):
                            code = _one_line(raw_code, MAX_SHIFT_CODE_LEN)
                            if _SHIFT_CODE_RE.match(code):
                                item["code"] = code
                        loc = ev.get("location")
                        if isinstance(loc, int) and not isinstance(loc, bool) and 0 <= loc <= 9:
                            item["location"] = loc
                    cleaned_log.append(item)
        out["shift_log"] = cleaned_log
    return out


def grab_screen(path: Path) -> None:
    """지금 PC 화면(모니터 모두)을 PNG 로. 못 찍으면 예외."""
    from PIL import ImageGrab
    ImageGrab.grab(all_screens=True).save(path, "PNG")


def _screen_note(folder: Path, grab) -> str:
    """사진을 찍고 README 에 적을 한 줄. 사진 때문에 신고가 막히지 않게 실패는 글로만 남긴다."""
    path = folder / SCREEN_FILE
    try:
        grab(path)
        return SCREEN_FILE
    except Exception as exc:   # Pillow 없음·화면 잠김 등
        path.unlink(missing_ok=True)
        return f"못 찍음 ({_one_line(f'{type(exc).__name__}: {exc}', 150)})"


def _make_folder(base: Path, stamp: str, kind: str, max_tries: int = 50) -> Path:
    for i in range(1, max_tries + 1):
        cand = base / (f"{stamp}-{kind}" if i == 1 else f"{stamp}-{kind}-{i}")
        try:
            cand.mkdir()
            return cand
        except FileExistsError:
            continue
    raise FileExistsError("같은 시각에 저장된 신고·제안이 너무 많아요. 잠시 뒤 다시 보내 주세요.")


def _lesson_line(client: dict) -> str:
    parts = [client.get("date"), f"{client['period']}교시" if client.get("period") else "", client.get("subject"), client.get("title")]
    return " ".join(p for p in parts if p) or "(알 수 없음)"


def _errors_text(errors: list[dict], page_errors: list[str], minutes: int) -> str:
    lines = [f"■ 서버 오류 (최근 {minutes}분)"]
    if not errors:
        lines.append("(없음)")
    for e in errors:
        times = f" ×{e['count']}" if e.get("count", 1) > 1 else ""
        lines.append(f"[{e['at'][11:]}] {e['where']} — {e['message']}{times}")
        if e.get("detail"):
            lines.append(e["detail"].rstrip())
    lines += ["", "■ 화면(브라우저) 오류 — 이 창을 연 뒤 최근 것"]
    lines += page_errors or ["(없음)"]
    return "\n".join(lines) + "\n"


def save(base_dir: Path, body: dict, *, server_info: dict | None = None, errors: list[dict] | None = None,
         now: datetime | None = None, keep_done: int = KEEP_DONE, grab=None) -> dict:
    """신고·제안 한 건을 base_dir/feedback/<시각>-<종류>/ 에 저장한다. 잘못된 입력은 ValueError(저장 안 함).
    grab(경로) 을 주면 화면 사진도 넣는다(서버는 grab_screen)."""
    if not isinstance(body, dict):
        raise ValueError("보낸 모양이 잘못됐어요.")
    kind = body.get("kind")
    if kind not in KINDS:
        raise ValueError("문제 신고와 제안 중 하나를 골라 주세요.")
    raw_text = body.get("text", "")
    if not isinstance(raw_text, str):
        raise ValueError("글 모양이 잘못됐어요.")
    text = _clean_text(_CTRL_RE.sub("", raw_text).replace("\r\n", "\n")).strip()
    if kind == "idea" and not text:
        raise ValueError("제안 내용을 한 줄이라도 적어 주세요.")
    if len(text) > MAX_TEXT:
        raise ValueError(f"글은 {MAX_TEXT}글자 안으로 적어 주세요. (지금 {len(text)}글자)")

    now_dt = now or datetime.now()
    client = clean_client(body.get("client"))
    base = Path(base_dir) / FOLDER
    base.mkdir(parents=True, exist_ok=True)
    folder = _make_folder(base, now_dt.strftime("%Y%m%d-%H%M%S"), kind)
    try:
        screen = [f"화면 사진: {_screen_note(folder, grab)}"] if grab else []   # 화면이 바뀌기 전에 맨 먼저
        created = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        pc = platform.node()

        state = {"id": folder.name, "kind": kind, "text": text, "created": created, "pc": pc,
                 "client": client, "server": dict(server_info or {})}
        _write_text(folder / "state.json", json.dumps(state, ensure_ascii=False, indent=2))
        _write_text(folder / "README.txt", "\n".join([
            f"종류: {KINDS[kind]}", f"시각: {created}", f"PC: {pc}", f"그때 화면: {_lesson_line(client)}",
            f"번호: {folder.name}", *screen, "", text or "(글 없음 — 화면·오류 기록만 남김)"]) + "\n")
        if kind == "report":
            _write_text(folder / "errors.txt", _errors_text(errors or [], client.get("page_errors", []), ERROR_MINUTES))
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    prune(base, keep_done)
    return {"id": folder.name, "folder": f"{FOLDER}/{folder.name}", "kind": kind}


def prune(feedback_dir: Path, keep_done: int = KEEP_DONE) -> list[str]:
    """처리 표시된 것만 오래된 순으로 지운다(keep_done 개 남김). 안 본 것은 절대 안 지운다."""
    if not feedback_dir.is_dir():
        return []
    done = sorted(p for p in feedback_dir.iterdir() if p.is_dir() and ID_RE.match(p.name) and (p / DONE_FILE).is_file())
    removed = []
    for old in done[:max(0, len(done) - keep_done)]:
        shutil.rmtree(old, ignore_errors=True)
        removed.append(old.name)
    return removed


def _read_state(folder: Path) -> dict:
    try:
        data = json.loads((folder / "state.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def list_items(base_dir: Path, include_done: bool = False) -> list[dict]:
    """새것부터. 각 항목: id·kind·created·text·lesson·done."""
    root = Path(base_dir) / FOLDER
    if not root.is_dir():
        return []
    items = []
    for folder in sorted((p for p in root.iterdir() if p.is_dir() and ID_RE.match(p.name)), reverse=True):
        done = (folder / DONE_FILE).is_file()
        if done and not include_done:
            continue
        state = _read_state(folder)
        kind = state.get("kind") if state.get("kind") in KINDS else folder.name.split("-")[2]
        items.append({"id": folder.name, "kind": kind, "created": state.get("created", ""), "text": state.get("text", ""),
                      "lesson": _lesson_line(state.get("client") or {}), "done": done})
    return items


def mark_done(base_dir: Path, item_id: str, note: str = "", now: datetime | None = None) -> Path:
    """Claude 가 읽고 처리했다는 표시. 폴더 이름만 받고(경로 문자 거부), 없는 번호는 ValueError."""
    if not isinstance(item_id, str) or not ID_RE.match(item_id):
        raise ValueError("번호 모양이 잘못됐어요.")
    folder = Path(base_dir) / FOLDER / item_id
    if not folder.is_dir():
        raise ValueError("그 번호의 신고·제안이 없어요.")
    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    path = folder / DONE_FILE
    _write_text(path, f"처리: {stamp}\n{_one_line(note, 500)}\n")
    return path


def format_list(items: list[dict]) -> str:
    if not items:
        return "안 본 신고·제안이 없어요."
    lines = []
    for it in items:
        first = (it["text"].splitlines() or [""])[0][:70] or "(글 없음)"
        lines.append(f"{it['id']}  {KINDS.get(it['kind'], it['kind'])}{'  ✔처리함' if it['done'] else ''}\n    {it['lesson']} — {first}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(next(p / "_shared" for p in here.parents if (p / "_shared" / "skill_env.py").is_file())))
    from skill_env import data_dir

    parser = argparse.ArgumentParser(description="수업 비서 신고·제안 읽기")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list")
    p_list.add_argument("--all", action="store_true")
    sub.add_parser("show").add_argument("id")
    p_done = sub.add_parser("done")
    p_done.add_argument("id")
    p_done.add_argument("note", nargs="*")
    args = parser.parse_args(argv)
    base = data_dir(SKILL)
    try:
        if args.cmd == "list":
            print(format_list(list_items(base, include_done=args.all)))
        elif args.cmd == "show":
            if not ID_RE.match(args.id):
                raise ValueError("번호 모양이 잘못됐어요.")
            folder = base / FOLDER / args.id
            if not folder.is_dir():
                raise ValueError("그 번호의 신고·제안이 없어요.")
            for name in ("README.txt", "errors.txt"):
                if (folder / name).is_file():
                    print(f"──── {name}\n{(folder / name).read_text(encoding='utf-8')}")
            print(f"──── state.json\n{(folder / 'state.json').read_text(encoding='utf-8')}")
            if (folder / SCREEN_FILE).is_file():
                print(f"──── 화면 사진\n{folder / SCREEN_FILE}")
        else:
            mark_done(base, args.id, " ".join(args.note))
            print(f"처리 표시했어요: {args.id}")
    except ValueError as exc:
        print(f"⚠ {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
