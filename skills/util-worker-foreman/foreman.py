"""작업반장(중간 관리자): 크롬 프로필 매니저 현황판에서 작업자들의 상태·답을 뽑아 한 장 브리핑을 만들고,
중간 관리자(Codex·Antigravity)가 쓴 답 초안 가운데 **승인된 것만** 작업자 대화에 보낸다.

    python foreman.py brief [--group 투자]     그룹별 작업자 브리핑(열린 창·닫힌 계정 모두, --group 이면 그 그룹만) — 화면 + data_dir/briefs/
    python foreman.py where [부르는 말] [--json] 묶음별 어디까지: 일·진행자·남은 까닭·다음 한마디(--json 은 결과 dict, 읽기 전용)
    python foreman.py chat <작업자> [--last N]  한 작업자의 대화 글(최근 N개, 기본 6, 열린 창만)
    python foreman.py open <작업자> [--force]   닫힌 계정을 열고 마지막 대화로 옮김(읽으려고) — 사용량 대기 중이면 안 엶
    python foreman.py plan [그룹]               그룹 작전판 보기(없으면 빈 틀 만듦) — 브리핑에 그룹마다 함께 나옴
    python foreman.py drafts [작업자 …] [--group 투자] 살펴볼 열린 창(또는 이름을 준 작업자)마다 빈 초안 칸을 drafts.md 에 더함
    python foreman.py drafts <작업자> [--new] [--subject 글] [--why 글] [--new-why 글] [--text 글|--text-file 경로|--text -] [--file 경로] [--approve]
                                                한 칸을 채우고 승인·보낼 수 있는지 확인(drafts.md 손편집 대신 한 명령)
    python foreman.py skills <그룹>              그 그룹 저장소의 작업자 스킬 목록(skills/*/SKILL.md 앞머리 name·description) — drafts 칸 '스킬:' 줄에 쓸 이름(ISSUE-056)
    python foreman.py drafts <작업자> --new --skill skills/<이름> …   '스킬:' 줄을 채움 — send 가 글 맨 앞에 "먼저 그 SKILL.md 를 읽고" 한 줄을 붙임
    python foreman.py questions                 선생님께 대화로 여쭐 '선생님 판단' 칸(번호·추천 글·답 받으면 칠 명령)
    python foreman.py judge <작업자> --said 근거 [--text 글] 선생님이 대화로 답한 그 칸만 승인해 보냄(ISSUE-012·015)
    python foreman.py send [--dry-run] [--judged] [--resend] [작업자 …] [-h|--help] 승인된 미발송 초안 전송; 도움말은 전송하지 않음
    python foreman.py next <작업자> [--text 글|--file 경로|--remove 번호] [--go] 다음 차례 조회·미리보기; 실제 넣기·빼기는 승인된 글에만 --go
    python foreman.py wait [작업자 …] [--group 투자] [--max 15]  이번 바퀴에 보낸 작업자 중 누가 답을 끝낼 때까지 기다림(ISSUE-028)
    python foreman.py idle [--group 투자]        놀고 있는 작업자와 맡길 만한 일(작업표 대기·검토) — wait 끝에도 나옴(ISSUE-029)
    python foreman.py drafts <작업자 …> --new    새 대화로 맡길 칸('대화: 새 채팅') — send 가 그룹 프로젝트에 새 대화를 열어 보냄
    python foreman.py look <주소> [--teacher] [--account 1427] [--phone|--desktop] [--click 글자]… [--write] [--wait 초]
                                                대리 확인 — 9222 Chrome 내 탭에서 태블릿 흉내로 열고 사진·글·오류(ISSUE-008)
    python foreman.py report <그룹> [--last] [--answers]   바퀴 보고 양식(작전판 폴더 reports/) — 다음 brief 에 '남은 일'·'상위 답'이 나옴(ISSUE-010)
    python foreman.py knowhow [그룹]            그룹(저장소) 요령 — 작업반장이 고쳐 쓰는 노하우, brief 에 함께 나옴(ISSUE-018)
    python foreman.py inbox [--done]            총괄(Claude Code)이 남긴 안 읽은 메모 — brief 맨 위에도 나옴, 다 하면 --done(ISSUE-022)
    python foreman.py done <계정…> <번호> [--why 글] [--only 이름] [--dry-run] [--undo] [--force] 총괄이 받아들인 웹 작업을 적음
    python foreman.py note "글"                 (총괄이) 작업반장에게 메모 남기기 — 여러 줄은 표준 입력으로
    python foreman.py pick <낱말 …> [--group 홈페이지]   해 본 계정 찾기 — 대화 기록 낱말 + 5시간 기준(ISSUE-044, handoff.py)
    python foreman.py track <그룹> <T번호> [--worker 이름] [--max 분]   끝났는지 — 가지 커밋·MR·TASKS·작업자 사용량
    python foreman.py finish <그룹> <MR번호> [--worker 이름] [--no-merge]   공통 시험 → 작업자에게 합치기만 → 배포 확인 → 기록
    python foreman.py recruit <그룹> [<번호>] [--dry-run] [--now] [--profile <매니저 키>] [--steps login,settings,project,connect,group]   미분류 계정 하나를 그룹으로 데려와 첫 설정(recruit.py, ISSUE-059)

매니저와는 현황판 주소 파일(%LOCALAPPDATA%\\my-skills\\util-chrome-profiles\\dashboard.json)과 HTTP 로만 잇는다 —
매니저 코드를 가져다 쓰지 않는다(공용 코드 안 만듦, CONTRIBUTING). 대화 글은 학생 정보가 섞일 수 있어 저장소가 아니라 data_dir 에만.
"""
from __future__ import annotations

import contextlib
import http.client
import json
import os
import tempfile
import time
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(next(p / "_shared" for p in Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, load_env  # noqa: E402

SKILL = "util-worker-foreman"
INFO_PATH = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "my-skills" / "util-chrome-profiles" / "dashboard.json"


def plans_dir() -> Path:
    """그룹별 작전판 폴더 — 두 PC 가 함께 보게 OneDrive 공유(개인 투자 내용이 섞여 저장소엔 안 둠, ISSUE-004).
    UTIL_WORKER_FOREMAN__PLANS_DIR > MY_SKILLS_DATA_DIR/<스킬>/groups > OneDrive\\95. 개인\\my-skills-data\\<스킬>\\groups > data_dir."""
    env = os.environ
    if env.get("UTIL_WORKER_FOREMAN__PLANS_DIR"):
        return Path(os.path.expandvars(env["UTIL_WORKER_FOREMAN__PLANS_DIR"]))
    if env.get("MY_SKILLS_DATA_DIR"):
        return Path(os.path.expandvars(env["MY_SKILLS_DATA_DIR"])) / SKILL / "groups"
    onedrive = next((env[n] for n in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer") if env.get(n)), "")
    if onedrive:
        return Path(onedrive) / "95. 개인" / "my-skills-data" / SKILL / "groups"
    return data_dir(SKILL, "groups")


_BAD_NAME = re.compile(r'[\\/:*?"<>|]')


def plan_path(group: str) -> Path:
    return plans_dir() / (_BAD_NAME.sub("_", group) + ".md")


def read_plan(group: str) -> str:
    p = plan_path(group)
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def note_decision(plan: str, line: str) -> str:
    """작전판 '## 결정 기록' 절 끝에 한 줄. 절이 없으면 맨 끝에 절을 만든다."""
    m = re.search(r"^## 결정 기록[^\n]*\n", plan, re.M)
    if not m:
        return plan.rstrip("\n") + "\n\n## 결정 기록\n" + line + "\n"
    nxt = re.search(r"^## ", plan[m.end():], re.M)
    end = m.end() + nxt.start() if nxt else len(plan)
    body = plan[m.end():end].rstrip("\n")
    return plan[:m.end()] + (body + "\n" if body else "") + line + "\n" + ("\n" + plan[end:] if nxt else "")


PLAN_TEMPLATE = """# {group} 작전판

> 작업반장(중간 관리자)이 이 그룹 작업자에게 답·다음 일을 정할 때 보는 한 쪽. 쓰고 고치는 것은 선생님 + Claude Code.
> 원본 규칙은 그 그룹 저장소 문서에 있고, 여기는 판단에 쓰는 요약과 결정 기록만. 60줄 안.

## 목표 (이번 달)
-

## 다음 할 일 순서 (끝난 작업자에게 줄 일)
1.

## 스스로 정해도 되는 것
- 제안형 질문("원하시면 …해 드릴까요?")은 받아들인다 — 아래 '물을 것'에 걸리지 않으면.

## 선생님에게 물을 것
-

## 결정 기록 (보낸 '선생님 판단' 답이 저절로 한 줄씩 쌓임)
"""

# 그룹(저장소) 요령 = 작업반장 몫의 노하우(ISSUE-018). 작전판은 총괄 몫(방향·결정), 바퀴 보고는 일기(날짜별로 묻힘) —
# 그 저장소에서 일할 때 다음 바퀴가 바로 쓸 요령은 여기에 작업반장이 고쳐 쓴다. 도구 공통 요령은 저장소 KNOWHOW.md.
KNOWHOW_TEMPLATE = """# {group} 요령 (작업반장이 고쳐 씀)

> 이 그룹 저장소에서 일할 때 다음 바퀴가 바로 쓸 요령. 한 줄 = 규칙 + (→ 보고 파일 이름·이슈). 40줄 안, 고쳐 쓴다(합치고 틀린 것은 지움).
> 방향·결정·'물을 것'은 작전판(총괄 몫), 그날 일은 바퀴 보고, 모든 그룹에 통하는 도구 요령은 my-skills `skills/util-worker-foreman/KNOWHOW.md`.
> 학생 이름·노트 본문·투자 금액은 적지 않는다.

## 저장소·명령 (경로, 쓸 파이썬, 푸시·로그인)
-

## 화면·대리 확인 (look 으로 볼 때)
-

## 작업자 다루기 (자주 묻는 것 → 답, 잘 먹히는 지시)
-
"""


def knowhow_path(group: str) -> Path:
    return plans_dir() / "knowhow" / (_BAD_NAME.sub("_", group) + ".md")


def read_knowhow(group: str) -> str:
    p = knowhow_path(group)
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def knowhow_lines(text: str) -> list[str]:
    """요령 파일에서 머리말·빈 칸을 뺀 절 제목과 내용 — 브리핑에 붙일 줄."""
    out = []
    for line in text.splitlines():
        if line.startswith(("# ", ">")) or line.strip() in ("", "-"):
            continue
        out.append(line)
    return [x for i, x in enumerate(out) if not (x.startswith("## ") and (i + 1 == len(out) or out[i + 1].startswith("## ")))]


# 바퀴 보고 = 바퀴 사이 인계 자리(ISSUE-010): 작업반장이 쓰고 상위가 '상위 답'을 덧붙이면 다음 brief 에 나온다.
# 긴 프롬프트로 남은 일을 일러 주지 않아도 이어가게.
REPORT_TEMPLATE = """# {group} 바퀴 보고 — {now:%Y-%m-%d %H:%M}

> 작업반장이 바퀴 끝에 쓰고, 선생님·Claude Code 가 맨 아래 '상위 답'을 덧붙인다. 다음 바퀴 `brief` 에 '남은 일'·'상위 답'이 나온다.
> 학생 이름·글·사진은 적지 않는다(필요하면 '그 학생'). 쓰는 법: references/round.md '중간 관리자의 순서' 9.

## 한 일
- 보냄: (작업자 — 요지)
- 저장소에 적은 것: (TASKS 몇 번 → 무엇, 커밋)
- 대리 확인: (번호 — ✅ / 안 됨: 무엇)

## 선생님 판단 (drafts.md 에 추천안 있음)
-

## 선생님 체크리스트 (흉내로 못 보는 것만 — 화면 주소 · 볼 것 한 줄씩)
- [ ]

## 도구 문제 (작은 것은 고친 커밋, 작전판·다른 스킬·권한·큰 것은 적기만)
-

## 배운 것 → 옮긴 곳 (명령이 실패했거나 다른 방법으로 돌아간 일·도구 문제가 있었으면 '없음'이 아니다)
- (요령 한 줄) → 그룹 요령(`knowhow {group}`) / KNOWHOW.md §N / 작전판에 넣을 것(총괄께)

## 남은 일 (다음 바퀴가 이어서)
-

## 상위 답 (선생님·Claude Code)
-
"""
REPORT_SHOWN = ("남은 일", "상위 답")
ANSWERS_ONLY = "- 범위: 답만 — 새 일은 안 맡김"   # 선생님이 "<그룹> 답만" 이라고 부르신 바퀴(ISSUE-066)


def reports_dir() -> Path:
    return plans_dir() / "reports"


def latest_report(group: str) -> Path | None:
    d = reports_dir()
    found = sorted(d.glob(_BAD_NAME.sub("_", group) + "-*.md")) if d.is_dir() else []
    return found[-1] if found else None


def report_sections(text: str, titles=REPORT_SHOWN) -> list[str]:
    """보고에서 '## <titles…>' 절만(빈 '-' 줄은 뺌) — 브리핑에 붙일 줄."""
    out, keep = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            keep = line[3:].startswith(titles)
            if keep:
                out.append(line)
            continue
        if keep and line.strip() not in ("", "-", "- [ ]"):
            out.append(line)
    return out

# 현황판 카드 kind(크롬 프로필 work_kind) → 살펴볼 차례와 표시
KIND = {
    "ask": (0, "❓", "답이 필요함"),
    "stopped": (1, "⏸", "멈춤"),
    "done": (2, "✅", "끝나고 기다림"),
    "unread": (3, "👁", "못 읽음(가려진 창)"),
    "run": (4, "⏳", "일하는 중"),
    "idle": (5, "·", "쉬는 중"),
}
NEEDS_DRAFT = ("ask", "stopped", "done")
# 닫힌 계정은 매니저 kind 가 늘 idle — 마지막으로 연 대화의 상태로 차례를 정한다(ISSUE-007)
RECENT_KIND = {"내 답 필요": "ask", "끝남": "done"}
LAST_CHARS = 500
PLACEHOLDER = "(보낼 글)"


class ManagerOff(RuntimeError):
    pass


def call(method: str, path: str, body: dict | None = None, info_path: Path = INFO_PATH) -> dict:
    """매니저 현황판에 묻는다. 꺼져 있거나 거절하면 ManagerOff."""
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ManagerOff("매니저 현황판 주소 파일이 없습니다 — 이 PC 에서 크롬 프로필 매니저가 켜져 있어야 합니다")
    try:
        conn = http.client.HTTPConnection("127.0.0.1", int(info["port"]), timeout=10)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        sep = "&" if "?" in path else "?"
        conn.request(method, f"{path}{sep}t={info['token']}", body=data,
                     headers={"Content-Type": "application/json"} if data else {})
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
    except (OSError, KeyError, ValueError) as exc:
        raise ManagerOff(f"매니저 현황판에 연결하지 못했습니다 — {exc}")
    if resp.status != 200:
        raise ManagerOff(f"매니저 현황판이 거절했습니다(HTTP {resp.status})")
    return json.loads(raw or b"{}")


# ---------- 카드 ----------

def cards(state: dict) -> list[dict]:
    """현황판 상태 → 카드 목록(그룹 이름을 붙여서)."""
    out = []
    for g in state.get("groups") or []:
        for c in g.get("cards") or []:
            out.append({**c, "group": g.get("name", "")})
    return out


def _name_head(value: str) -> str:
    """'1427 (claude-web-1427)'·'claude-web-1427' → '1427' — 창이 열리고 닫힐 때 이름 꼴이 바뀐다(my-skills ISSUE-229)."""
    return re.sub(r"^claude-web-", "", str(value or "").split("(", 1)[0].strip(), flags=re.I).casefold()


def find_card(state: dict, who: str) -> dict | None:
    """작업자 이름(카드 이름·작업자 이름표) 또는 프로필 키로 카드 하나. 열린 창을 먼저.
    똑같은 이름이 없으면 앞 번호가 같은 카드 — 서로 다른 계정이 둘 이상이면 고르지 않고 None."""
    all_cards = cards(state)
    found = [c for c in all_cards if who in (c.get("key"), c.get("name"), c.get("worker"))]
    if not found and _name_head(who):
        found = [c for c in all_cards if _name_head(who) in (_name_head(c.get("name")), _name_head(c.get("worker")))]
        if len({c.get("key") for c in found}) > 1:
            return None
    found.sort(key=lambda c: (not c.get("hwnd"), not c.get("open")))
    return found[0] if found else None


def kind_of(c: dict) -> str:
    """살펴볼 차례에 쓰는 kind. 닫힌 계정이 쉬는 중(idle)이면 마지막 대화가 '내 답 필요'→ask, '끝남'→done."""
    kind = c.get("kind") or "idle"
    if kind == "idle" and not c.get("hwnd") and not c.get("closed"):
        return RECENT_KIND.get((c.get("recent") or {}).get("status", ""), kind)
    return kind


def order(c: dict) -> tuple:
    return (KIND.get(kind_of(c), (9, "", ""))[0], c.get("group", ""), c.get("name", ""))


def label(c: dict) -> str:
    who = c.get("name") or c.get("key") or "?"
    return f"{who} ({c['worker']})" if c.get("worker") and c.get("worker") != who else who


def card_role(c: dict, cfg: dict | None = None) -> dict:
    """카드의 역할({role, tag, topics}) — /api/state 의 role 을 먼저 쓰고, 없으면 cfg.worker_roles 에서 sid(없으면 key)로 찾음."""
    r = c.get("role")
    if isinstance(r, dict) and r:
        return r
    roles = (cfg or {}).get("worker_roles") or {}
    sid, key = c.get("sid") or "", c.get("key") or ""
    r2 = roles.get(sid) if sid else None
    if not isinstance(r2, dict) and key:
        r2 = roles.get(key)
    return r2 if isinstance(r2, dict) else {}


def short(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= n else "…" + text[-n:]


# ---------- brief ----------

STILL_NOTE_RE = re.compile(r"(\d+\s*분째)\s*그대로\s*—.*응답이 멈춘 듯.*")
STILL_PLAIN = "화면이 그대로 — GitHub 로 확인"


def is_still_note(text: str) -> bool:
    s = str(text or "")
    return "응답이 멈춘 듯" in s or "화면이 그대로" in s or "분째 그대로" in s


def format_kind_note(c: dict) -> str:
    """매니저가 준 '응답이 멈춘 듯' 문구는 매니저 값만으로 못 가리므로 '화면이 그대로 — GitHub 로 확인' 으로 고쳐 보인다(ISSUE-072)."""
    note = str(c.get("kind_note") or "")
    m = STILL_NOTE_RE.search(note)
    if m:
        return f"{m.group(1)} {STILL_PLAIN}"
    if "응답이 멈춘 듯" in note:
        return STILL_PLAIN
    return note


def closed_line(c: dict) -> str:
    """닫힌 계정 한 줄: 소진 기록이 있으면 그것, 없으면 마지막으로 연 대화(공유 설정 — 다른 PC 것도)."""
    _, icon, _ = KIND.get(kind_of(c), (9, "•", ""))
    out = f"- {icon} {label(c)} (닫힘)"
    note = format_kind_note(c)
    if note:
        out += f" — {note}"
    rec, closed = c.get("recent") or {}, c.get("closed") or {}
    if closed.get("title"):
        out += f" · 멈춘 대화 「{closed['title']}」({closed.get('at', '')} {closed.get('label', '')})"
    elif rec.get("title") or rec.get("url"):
        seen = rec.get("seen", "")
        out += (f" · 최근 「{rec.get('title') or '제목 모름'}」" + (f" {rec['status']}" if rec.get("status") else "")
                + (f" · {seen[5:10]} {seen[11:16]} 봄" if len(seen) >= 16 else ""))
    return out


def board_lines(board: dict | None) -> list[str]:
    """그룹 작업표 요약(매니저가 읽어 둔 TASKS — 저장소든 구글 문서든): 상태별 개수 + 남은 일."""
    if not board:
        return []
    if board.get("error"):
        return [f"- 작업표: 못 읽음 — {board['error']}", ""]
    counts = board.get("counts") or {}
    out = ["- 작업표: " + " · ".join(f"{k} {n}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1]))]
    for r in board.get("open") or []:
        out.append(f"  - {r['id']} [{r['status']}]" + (f" {r['worker']}" if r.get("worker") else "") + f" — {r['text']}")
    return out + [""]


def make_brief(state: dict, now: datetime, plans: dict | None = None, reports: dict | None = None,
               knowhow: dict | None = None) -> str:
    """그룹별 브리핑: 그룹마다 저장소·칸 수, 열린 창은 자세히(살펴볼 차례대로), 닫힌 계정은 한 줄씩."""
    lines = [f"# 작업자 브리핑 — {now:%Y-%m-%d %H:%M}", "",
             "> 그룹별. 그룹 안은 ❓ 답 필요 → ⏸ 멈춤 → ✅ 끝나고 기다림 → 👁 못 읽음 → ⏳ 일하는 중 → · 쉬는 중. "
             "열린 창은 자세히, 닫힌 계정은 한 줄. 대화 전체는 `chat <이름>`, 닫힌 것을 읽으려면 `open <이름>` 뒤 `chat`.", ""]
    todo = [t.get("text", "") for t in state.get("todo") or [] if t.get("text")]
    if todo:
        lines += ["## 매니저가 뽑은 '내가 할 일'", ""] + [f"- {t}" for t in todo] + [""]
    for g in state.get("groups") or []:
        members = sorted(({**c, "group": g.get("name", "")} for c in g.get("cards") or []), key=order)
        if not members:
            continue
        counts = {}
        for c in members:
            counts[kind_of(c)] = counts.get(kind_of(c), 0) + 1
        tally = " ".join(f"{KIND[k][1]}{n}" for k, n in sorted(counts.items(), key=lambda kv: KIND.get(kv[0], (9,))[0])
                         if k in KIND)
        lines += [f"## {g.get('name', '')} — {tally}" + (f" · 저장소 {g['repo']}" if g.get("repo") else ""), ""]
        lines += board_lines(g.get("board"))
        plan = plans.get(g.get("name", ""), "") if plans is not None else ""
        if plan:
            lines += [f"> 📋 작전판 ({plan_path(g.get('name', ''))}) — 판단은 이것을 따른다", ""]
            lines += ["    " + x if x else "" for x in plan.strip().splitlines()] + [""]
        tips = knowhow_lines((knowhow or {}).get(g.get("name", ""), ""))
        if tips:
            lines += [f"> 🧰 그룹 요령 ({knowhow_path(g.get('name', ''))}) — 작업반장이 고쳐 씀, 배운 것은 바퀴 끝에 여기로", ""]
            lines += ["    " + x for x in tips] + [""]
        rep =(reports or {}).get(g.get("name", ""))
        if rep:
            path, text = rep
            shown = report_sections(text)
            lines += [f"> 🔁 지난 바퀴 보고 ({path}) — 이번 바퀴는 '상위 답'과 '남은 일'부터", ""]
            lines += ["    " + x for x in shown or ["(남은 일·상위 답 없음)"]] + [""]
        quiet = []
        for c in members:
            if c.get("open"):
                lines += card_lines(c)
            elif c.get("closed") or (c.get("recent") or {}).get("url") or c.get("kind") != "idle":
                lines.append(closed_line(c))
            else:
                quiet.append(label(c))
        if quiet:
            lines.append(f"- · 기록 없음(닫힘): {', '.join(quiet)}")
        lines.append("")
    return "\n".join(lines)


def card_lines(c: dict) -> list[str]:
    """열린 창 하나를 자세히."""
    _, icon, _ = KIND.get(c.get("kind") or "idle", (9, "•", ""))
    head = f"### {icon} {label(c)} — {format_kind_note(c) or c.get('status') or ''}"
    lines = [head.rstrip(" —"), f"- 프로필: {c.get('key')}"]
    if c.get("chat_title") or c.get("chat_url"):
        lines.append(f"- 대화: 「{c.get('chat_title') or '제목 모름'}」 {c.get('chat_url') or ''}".rstrip())
    work = c.get("work") or {}
    parts = [f"{k}: {short(work.get(f), 160)}" for k, f in
             (("하는 일", "doing"), ("끝낸 것", "done"), ("다음", "next"), ("막힘", "blocked")) if work.get(f)]
    if parts:
        lines.append("- 상태 줄: " + " / ".join(parts))
    if c.get("blocked"):
        lines.append(f"- 일지 막힘: {short(c['blocked'], 200)}")
    if c.get("teacher"):
        lines.append(f"- 🧑‍🏫 선생님이 직접 쓰시는 창 — {c['teacher']}. 바로 보내지 말고 '선생님 판단' 칸으로 여쭙는다")
    if c.get("last"):
        lines.append(f"- 마지막 답(끝 {LAST_CHARS}자): {short(c['last'], LAST_CHARS)}")
    if c.get("rec_label"):
        lines.append(f"- 매니저 추천: {c['rec_label']}" + (f" — {c['rec_reason']}" if c.get("rec_reason") else ""))
    if c.get("pause"):
        lines.append(f"- 사용량: {c['pause']}")
    if c.get("repo"):
        lines.append(f"- 저장소 일지: {short(c['repo'], 300)}")
    for cmd in c.get("commands") or []:   # 작업자가 '돌려 주세요' 한 명령 — 중간 관리자가 읽어 보고 돌림(ISSUE-006)
        lines.append(f"- 답에 있는 명령: `{cmd.get('cmd', '')}`" + ("" if cmd.get("ok") else f" (매니저 허용 목록 밖: {cmd.get('why', '')})"))
    lines.append("")
    return lines


# ---------- drafts ----------

DRAFTS_HEAD = """# 작업반장 답 초안

> 중간 관리자(Codex·Antigravity)가 작업자마다 '까닭'과 '보낼 글'을 쓴다. 보낼 것이 없으면 그 칸을 지운다.
> **중간 관리자가 스스로 판단한 칸**(작전판의 다음 할 일·스스로 정해도 되는 것, '계속', 근거 있는 답, 돌린 명령 결과)은 스스로 `- 승인: [x]` 하고 보낸다.
> **까닭이 `선생님 판단` 인 칸은 [x] 를 치지 않는다** — 추천안 글을 써 두고 까닭에 `선생님 판단 — 추천 A(까닭) / 다른 안 B`. 선생님이 고르면 `send --judged` 로(그냥 send 는 이 칸을 막음).
> 보내기: `python foreman.py send` — 승인 [x] 이고 '보냄' 줄이 없는 것만. 대화 주소가 지금과 다르거나 답하는 중이면 안 보낸다.
> 닫힌 계정 칸(사용량 대기 아님)도 `send` 가 매니저로 열고 그 대화로 옮긴 뒤 보낸다 — 할 일이 없으면 칸을 지운다.
"""

_SECTION = re.compile(r"^## (.+)$", re.M)
_FENCE = re.compile(r"^```글[ \t]*\n(.*?)^```", re.M | re.S)


def chat_of(c: dict) -> tuple[str, str]:
    """카드의 대화 (주소, 제목): 열린 창이면 지금 대화, 닫혔으면 마지막으로 연 대화."""
    if c.get("hwnd"):
        return c.get("chat_url") or "", c.get("chat_title") or ""
    rec = c.get("recent") or {}
    return rec.get("url") or "", rec.get("title") or (c.get("closed") or {}).get("title") or ""


NEW_CHAT = "새 채팅"   # 초안 '대화:' 칸이 이것이면 send 가 그룹 프로젝트에 새 대화를 열어 보냄(ISSUE-029)


def task_ids(text: str) -> set[str]:
    """글에서 작업 번호만 뽑는다(날짜·MR 번호·영어 낱말 제외)."""
    return set(re.findall(r"(?<![A-Za-z0-9])(?:ISSUE-\d+|U\d{4}-\d+|[A-Z]\d+)(?![A-Za-z0-9])", text or ""))



def _shared_work_number(draft: dict, source: dict | None = None) -> str:
    """맡긴 글의 일 번호를 매니저와 같은 코드로 읽는다. 앞 계정(source)의 일이 다른 갈래면 ""."""
    try:
        try:
            import closed_work
        except ImportError:
            import importlib.util
            path = Path(__file__).resolve().parents[1] / "util-chrome-profiles" / "closed_work.py"
            spec = importlib.util.spec_from_file_location("_foreman_closed_work", path)
            if not spec or not spec.loader:
                return ""
            closed_work = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(closed_work)
        body = " ".join(str(draft.get(k) or "") for k in ("subject", "text", "why", "new_why"))
        work = closed_work.last_work([{"who": "나", "text": body}])
        number = str((work or {}).get("number") or "")
        if source:
            old = closed_work.task_ref(str(source.get("work_no") or ""))
            if old and old != closed_work.task_ref(number):   # 창이 닫힌 카드는 번호가 비어 있다 — 그때는 매니저가 대화를 읽고 가린다
                return ""
        return number
    except (ImportError, OSError):
        return ""


def _work_done_hint(who: str, number: str, *, recorded: bool = False) -> str:
    return "" if recorded else f"↳ 결과를 받아들이면: python foreman.py done {who} {number}"


def _auto_done_handover(source_name: str, number: str, taker: str) -> bool:
    """보낸 사실이 확인된 이어받기만 앞 계정에 기록한다."""
    if not source_name or not number:
        return False
    try:
        cmd_done([source_name, number, "--why", f"{taker} 이 이어받음"])
        return True
    except (ManagerOff, SystemExit):
        return False


def cmd_done(args: list[str]) -> None:
    opts, positional, i = {}, [], 0
    while i < len(args):
        if args[i] in ("--why", "--only") and i + 1 < len(args):
            opts["why" if args[i] == "--why" else "only"] = args[i + 1]; i += 2
        elif args[i] in ("--dry-run", "--undo", "--force"):
            opts[args[i][2:].replace("-", "_")] = True; i += 1
        elif args[i].startswith("-"):
            sys.exit(f"알 수 없는 done 옵션: {args[i]}")
        else:
            positional.append(args[i]); i += 1
    if len(positional) < 2:
        sys.exit("사용법: done <계정…> <번호> [--why 글] [--only 이름] [--dry-run] [--undo] [--force]")
    number, names = positional[-1], positional[:-1]
    try:
        state = call("GET", "/api/state")
    except ManagerOff as exc:
        print(f"적지 못함 — {exc}"); return
    chosen = [(name, find_card(state, name)) for name in names]
    missing = [name for name, card in chosen if not card]
    groups = {c.get("group") for _, c in chosen if c}
    if missing or len(groups) != 1 or None in groups:
        for name in missing: print(f"안 닫음 — {name}: 그런 계정이 없음")
        if not missing: print("안 닫음 — 계정이 없거나 그룹을 하나로 정할 수 없음")
        return
    group = next(iter(groups))
    only = ",".join(str(c.get("sid") or c.get("name") or name) for name, c in chosen)
    seq0 = max([r.get("seq", 0) for r in state.get("log", [])] or [0])
    body = {"action": "work_done", "group": group, "number": number, "only": only, **opts}
    try:
        call("POST", "/api/action", body)
    except ManagerOff as exc:
        print(f"적지 못함 — {exc}"); return
    if opts.get("dry_run"):
        for _ in range(20):
            time.sleep(1)
            try: logs = call("GET", "/api/state").get("log") or []
            except ManagerOff as exc: print(f"적지 못함 — {exc}"); return
            rows = [r for r in logs if r.get("seq", 0) > seq0 and str(r.get("text") or "").startswith("미리보기 ")]
            if rows: print(rows[-1]["text"]); return
        print("적지 못함 — 20초 안에 매니저 미리보기 결과가 없습니다"); return
    for _ in range(20):
        time.sleep(1)
        try: logs = call("GET", "/api/state").get("log") or []
        except ManagerOff as exc: print(f"적지 못함 — {exc}"); return
        rows = [r for r in logs if r.get("seq", 0) > seq0 and str(r.get("text") or "").startswith(("닫음 ", "다시 엶 "))]
        if rows:
            result = rows[-1]["text"]
            print(result)
            return
    print("적지 못함 — 20초 안에 매니저 결과가 없습니다")


def handover_source(new_why: str) -> str:
    """'이어받기: <원래 작업자> 사용량 대기' 꼴에서 원래 작업자 이름을 뽑는다(ISSUE-054)."""
    m = re.search(r"이어받기\s*:\s*(.+?)\s+사용량\s*대기", new_why or "")
    return m.group(1).strip() if m else ""


def skill_names(text: str) -> set[str]:
    """글에 나온 my-skills 스킬 폴더 이름."""
    known = {p.name for p in Path(__file__).resolve().parents[1].iterdir() if p.is_dir()}
    return known & set(re.findall(r"[A-Za-z0-9-]+", text or ""))


def same_task_new_chat(draft: dict, prev_title: str, prev_text: str = "") -> str:
    """앞 대화와 같은 작업 번호의 새 대화는 막는다. 대화 길이 사유는 예외."""
    if draft.get("url") != NEW_CHAT:
        return ""
    reason = draft.get("new_why", "")
    if re.search(r"길다|길어|긴 대화|길이|맥락이 꽉|토큰|사용량을 빨리", reason):
        return ""
    # 새 일은 제목의 번호로 — 보낼 글에는 앞 일 번호가 지나가듯 나올 수 있어(다른 일인데 막힘) 제목이 비었을 때만 글로
    current = task_ids(draft.get("subject", "") or "") or task_ids(draft.get("text", "") or "")
    previous = task_ids((prev_title or "") + " " + (prev_text or ""))
    overlap = current & previous
    # S8 같은 상시 일은 번호가 늘 같고 ISSUE 번호는 스킬마다 따로다 — 스킬까지 같아야 같은 일(ISSUE-068)
    now_skills = skill_names(draft.get("subject", "") + " " + draft.get("skill", ""))
    old_skills = skill_names((prev_title or "") + " " + (prev_text or ""))
    if not now_skills & old_skills:
        overlap = {i for i in overlap if not re.fullmatch(r"S\d+", i) and not (i.startswith("ISSUE-") and now_skills and old_skills)}
    overlap = sorted(overlap)
    if not overlap:
        return ""
    ids = ", ".join(overlap)
    return f"앞 대화 「{prev_title}」와 같은 일({ids})의 다음 단계 — 그 대화에서 잇는다(원칙 5). drafts 칸을 지우고 `drafts <이름>` 로 그 대화에 보내거나, 정말 대화가 길어서면 '새 대화인 까닭'에 그렇게 적기(ISSUE-039)"

SKILL_REF = re.compile(r"^skills/[A-Za-z0-9._-]+(?:/SKILL\.md)?$")


def skill_ref_bad(skill: str) -> str:
    """'스킬:' 줄 점검('' = 괜찮음 또는 비었음). 저장소 안 `skills/<이름>` 꼴만 받는다(경로 거슬러 오르기 같은 것 막음)."""
    skill = (skill or "").strip().strip("`")
    if not skill or SKILL_REF.match(skill):
        return ""
    return f"'스킬:' 줄 「{skill}」 — `skills/<이름>` 꼴로 적기(`python foreman.py skills <그룹>` 으로 이름 확인)"


def skill_md_path(skill: str) -> str:
    skill = (skill or "").strip().strip("`")
    return skill if skill.endswith("SKILL.md") else f"{skill}/SKILL.md"


TEACHER_CHECK_ASK = '끝나면 보고 맨 끝에 "선생님 확인: <무엇을 어디서 보면 되는지 한 줄, 볼 것 없으면 \'없음\'>" 을 적어 주세요.'

# 승인된 일의 다음 단계마다 「계속」을 기다려 선생님이 짧은 말을 대신 치셨다(12-24 창 넷에서 9번, ISSUE-063)
NO_WAIT_ASK = ("이 일 안의 되돌릴 수 있는 다음 단계(가짜 서버 시험, 화면 초안, 일지)는 「계속」을 기다리지 말고 끝까지 이어서 해 주세요. "
               "서버·DB·배포·삭제·학생에게 보이는 방향을 정할 때만 멈추고 물어 주세요.")


def outgoing_text(draft: dict) -> str:
    """작업자에게 실제로 보낼 글 — '스킬:' 줄이 있으면 맨 앞 안내, 새 대화(--new)면 맨 끝 확인 한 줄(작업 번호가 있으면 '기다리지 말기'도)."""
    text = draft.get("text", "")
    skill = (draft.get("skill") or "").strip().strip("`")
    if skill and not skill_ref_bad(skill):
        path = skill_md_path(skill)
        if not text.startswith("먼저 저장소의 `" + path + "`"):
            text = f"먼저 저장소의 `{path}` 를 읽고 그 안내대로 시작해 주세요.\n\n{text}"
    if draft.get("url") == NEW_CHAT and re.search(r"\bT\d+", text) and NO_WAIT_ASK not in text:
        text = f"{text.rstrip()}\n\n{NO_WAIT_ASK}"
    if draft.get("url") == NEW_CHAT and text and "선생님 확인" not in text:
        text = f"{text.rstrip()}\n\n{TEACHER_CHECK_ASK}"
    return text


def skill_front(text: str) -> tuple[str, str]:
    """SKILL.md 앞머리(--- … ---)의 맨 윗단 name·description. 한 줄·따옴표·`>`/`|` 여러 줄 모두."""
    m = re.match(r"^\ufeff?---\s*\n(.*?)\n---\s*(?:\n|$)", text or "", re.S)
    if not m:
        return "", ""
    vals: dict[str, str] = {}
    key = ""
    for line in m.group(1).splitlines():
        top = re.match(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$", line)
        if top:
            key = top.group(1)
            val = top.group(2).strip()
            vals[key] = "" if val in (">", "|", ">-", "|-") else val.strip("\"'")
        elif key and line.startswith((" ", "\t")) and key in ("name", "description"):
            vals[key] = (vals[key] + " " + line.strip()).strip()
    return vals.get("name", ""), vals.get("description", "")


def repo_skills(repo: Path) -> tuple[list[dict], str]:
    """그룹 저장소의 skills/*/SKILL.md — origin/main(받아 온 최신)을 우선, 못 읽으면 작업 폴더. [(폴더·이름·설명)], 어디서 읽었나."""
    import subprocess

    def git(*a: str) -> str:
        try:
            r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=60)
        except (OSError, subprocess.SubprocessError):
            return ""
        return r.stdout if r.returncode == 0 else ""

    out: list[dict] = []
    source = ""
    git("fetch", "-q", "origin", "main")
    paths = [x for x in git("ls-tree", "-r", "--name-only", "origin/main", "--", "skills").splitlines()
             if re.fullmatch(r"skills/[^/]+/SKILL\.md", x)]
    for x in sorted(paths):
        name, desc = skill_front(git("show", f"origin/main:{x}"))
        out.append({"dir": x.rsplit("/", 1)[0], "name": name, "description": desc})
        source = "origin/main"
    if not out:
        for f in sorted((repo / "skills").glob("*/SKILL.md")) if (repo / "skills").is_dir() else []:
            name, desc = skill_front(f.read_text(encoding="utf-8", errors="replace"))
            out.append({"dir": f"skills/{f.parent.name}", "name": name, "description": desc})
            source = "작업 폴더"
    return out, source


_SKILL_LOG_PATTERNS = (
    re.compile(r"먼저 저장소의\s+`?(skills/[A-Za-z0-9._-]+)(?:/SKILL\.md)?`?"),
    re.compile(r"(?m)^(?:-\s*)?스킬:\s*`?(skills/[A-Za-z0-9._-]+)(?:/SKILL\.md)?`?"),
)


def parse_sent_blocks() -> list[dict]:
    """sent.log 의 모든 블록 → [{time, dt, name, url, text, ok, skills}]."""
    path = data_dir(SKILL) / "sent.log"
    if not path.is_file():
        return []
    raw = path.read_text(encoding="utf-8", errors="replace").strip()
    out = []
    for block in re.split(r"\n{2,}(?=\[\d{4}-\d\d-\d\d \d\d:\d\d\] )", raw):
        lines = block.lstrip().splitlines()
        if not lines:
            continue
        m = re.match(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d)\]\s+(.+)$", lines[0])
        if not m:
            continue
        try:
            dt = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        rest = m.group(2).strip()
        url_m = re.search(rf"\s+(https?://\S+|{re.escape(NEW_CHAT)})\s*$", rest)
        url = url_m.group(1) if url_m else ""
        name = rest[:url_m.start()].strip() if url_m else rest
        if not name:
            continue
        arrow_idx = next((i for i in range(len(lines) - 1, 0, -1) if lines[i].startswith("→")), len(lines))
        res = lines[arrow_idx][1:].strip() if arrow_idx < len(lines) else ""
        ok = res.startswith("✉") and "보내지 못했습니다" not in res
        text = "\n".join(lines[1:arrow_idx]).strip()
        skills: list[str] = []
        for pat in _SKILL_LOG_PATTERNS:
            for sk in pat.findall(text):
                if sk not in skills and not skill_ref_bad(sk):
                    skills.append(sk)
        out.append({"time": m.group(1), "dt": dt, "name": name, "url": url, "text": text, "ok": ok, "skills": skills})
    return out


def skill_workers(limit: int = 3) -> dict[str, list[tuple[str, str]]]:
    """sent.log 에서 스킬별 써 본 작업자와 마지막 날짜(MM-DD, 최근 limit 명)를 뽑는다."""
    latest: dict[str, dict[str, datetime]] = {}
    for b in parse_sent_blocks():
        if not b["ok"] or not b["skills"]:
            continue
        for sk in b["skills"]:
            by_who = latest.setdefault(sk, {})
            prev = by_who.get(b["name"])
            if prev is None or b["dt"] > prev:
                by_who[b["name"]] = b["dt"]
    out: dict[str, list[tuple[str, str]]] = {}
    for sk, by_who in latest.items():
        ranked = sorted(by_who.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)[:limit]
        out[sk] = [(name, f"{dt:%m-%d}") for name, dt in ranked]
    return out


def cmd_skills(args: list[str]) -> None:
    pos = [a for a in args if not a.startswith("-")]
    if len(pos) != 1:
        sys.exit("사용법: python foreman.py skills <그룹>   — 그 그룹 저장소의 작업자 스킬 목록")
    import handoff
    repo = handoff.group_repo(pos[0])
    found, source = repo_skills(repo)
    if not found:
        print(f"{pos[0]}: 저장소에 작업자 스킬(skills/*/SKILL.md)이 없음 — 예전처럼 글만 보내면 됨")
        return
    used = skill_workers()
    print(f"{pos[0]} 저장소 스킬 {len(found)}개 ({source} 기준)")
    for s in found:
        label_ = f"{s['dir']}" + (f" ({s['name']})" if s["name"] and s["name"] != s["dir"].split("/")[-1] else "")
        who = used.get(s["dir"], [])
        used_s = f" · 써 본 작업자: {', '.join(f'{w}({d})' for w, d in who)}" if who else ""
        print(f"- {label_} — {short(s['description'] or '(설명 없음)', 110)}{used_s}")
    print("쓰는 법: 새 대화로 맡길 때 `python foreman.py drafts <이름> --new --skill skills/<이름> …` (또는 drafts.md 칸의 '- 스킬:' 줄) — "
          "보낼 글 맨 앞에 그 SKILL.md 를 먼저 읽으라는 한 줄이 붙는다.")


def draft_block(c: dict, new: bool = False) -> str:
    _, icon, title = KIND.get(kind_of(c), (9, "•", ""))
    url, chat_title = chat_of(c)
    where = "" if c.get("hwnd") else " · 창 닫힘(send 가 열고 보냄)"
    if new:
        warning_ids = sorted(i for i in task_ids(chat_title + " " + str(c.get("last") or "")) if not re.fullmatch(r"S\d+", i))
        warning = (f"- ⚠ 앞 대화의 일({', '.join(warning_ids)}) — 새 일이 같은 번호면 앞 대화에서 잇기(send 가 막음, ISSUE-039)\n"
                   if warning_ids else "")
        return (f"## {label(c)}\n- 프로필: {c.get('key')}\n- 대화: {NEW_CHAT}\n"
                f"- 상태: {icon} {format_kind_note(c) or title}{where} · 새 대화로 맡김(그룹 프로젝트) — 앞 대화 「{chat_title}」\n"
                f"{warning}"
                f"- 제목: \n- 스킬: \n- 새 대화인 까닭: (앞 대화와 다른 일 / 앞 대화가 김 — 앞 대화 맥락이 필요한 후속이면 이 칸을 지우고 drafts <이름> 로 그 대화에)\n"
                f"- 까닭: \n- 승인: [ ]\n\n```글\n{PLACEHOLDER}\n```\n")
    return (f"## {label(c)}\n- 프로필: {c.get('key')}\n- 대화: {url}\n"
            f"- 상태: {icon} {format_kind_note(c) or title}{where} · 「{chat_title}」\n"
            f"- 까닭: \n- 승인: [ ]\n\n```글\n{PLACEHOLDER}\n```\n")


def parse_drafts(text: str) -> list[dict]:
    heads = list(_SECTION.finditer(text))
    out = []
    for i, m in enumerate(heads):
        body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        fence = _FENCE.search(body)
        msg = fence.group(1).strip() if fence else ""

        def field(name: str) -> str:
            f = re.search(rf"^- {name}:[ \t]*(.*)$", body, re.M)
            return f.group(1).strip() if f else ""

        out.append({"title": m.group(1).strip(), "key": field("프로필"), "url": field("대화"), "why": field("까닭"),
                    "approved": bool(re.search(r"^- 승인:\s*\[[xX]\]", body, re.M)),
                    "approved_at": field("승인")[3:].strip(),
                    "sent": bool(re.search(r"^- 보냄:", body, re.M)), "sent_at": field("보냄")[:11], "said": field("근거"), "subject": field("제목"), "skill": field("스킬"), "new_why": field("새 대화인 까닭"),
                    "status_line": field("상태"), "text": "" if msg == PLACEHOLDER else msg, "start": m.start(),
                    "files": [f.strip().strip("`\"") for f in field("첨부").split(";") if f.strip()]})
    return out


def draft_identity(draft: dict) -> tuple[str, ...]:
    """보냄 표시를 다시 읽을 때 같은 작업자의 같은 주소 초안끼리 구분한다(ISSUE-053)."""
    return (draft["key"], draft["title"], draft["url"], draft["subject"], draft["text"])


def pick_matching_draft(drafts: list[dict], target: dict, *, prefer_unsent: bool = True) -> dict | None:
    """draft_identity 가 같은 칸이 여럿이면 안 보낸 칸을 먼저 고른다(ISSUE-070 ②)."""
    ident = draft_identity(target)
    matches = [x for x in drafts if draft_identity(x) == ident]
    if not matches:
        return None
    if prefer_unsent:
        unsent = [x for x in matches if not x["sent"]]
        if unsent:
            # 승인된 안 보낸 칸이 여럿이면 원래 위치(start)가 가장 가까운 것, 없으면 마지막 것.
            approved = [x for x in unsent if x["approved"]]
            pool = approved or unsent
            return min(pool, key=lambda x: (abs(x["start"] - target.get("start", x["start"])), -x["start"]))
    return matches[0]


@contextlib.contextmanager
def _file_lock(path: Path, timeout: float = 10.0, stale: float = 30.0):
    """두 명령이 동시에 같은 파일을 덮어쓰지 못하게 짧은 배타 잠금 파일을 쓴다(ISSUE-070 ①)."""
    lock = path.with_name(path.name + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    fd = None
    while fd is None:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {time.time():.3f}\n".encode("ascii"))
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > stale:
                    lock.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError(f"잠금을 얻지 못함({timeout:g}초): {lock}")
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            lock.unlink(missing_ok=True)
        except OSError:
            pass


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.monotonic_ns()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def update_drafts(fn, path: Path | None = None):
    """잠금 안에서 drafts.md 최신 내용을 다시 읽어 fn(current) 로 자기가 바꾼 부분만 쓰고 돌려준다(ISSUE-070 ①)."""
    target = path or drafts_path()
    with _file_lock(target):
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        res = fn(current)
        if isinstance(res, tuple):
            new_text, extra = res
        else:
            new_text, extra = res, None
        if new_text != current:
            _write_atomic(target, new_text)
        return new_text, extra


def add_drafts(existing: str, state: dict, who: list[str] | None = None, new: bool = False) -> tuple[str, list[str]]:
    """칸을 덧붙인다 — who 가 없으면 살펴볼 열린 창(질문·멈춤·끝남)과, 사용량 대기가 아닌 닫힌 계정 중
    질문·끝남으로 끝난 것(ISSUE-007·027 — 닫혔다고 건너뛰지 않게), 있으면 그 작업자들(닫힌 계정도).
    같은 프로필·같은 대화의 안 보낸 칸이 있으면 다시 안 만든다. new 면 이름 준 작업자마다 '새 채팅' 칸(ISSUE-029)."""
    text = existing or DRAFTS_HEAD
    have = {(d["key"], d["url"]) for d in parse_drafts(text) if not d["sent"]}
    added = []
    if who:
        targets = [c for c in (find_card(state, w) for w in who) if c]
    else:
        targets = [c for c in sorted(cards(state), key=order)
                   if (c.get("hwnd") and kind_of(c) in NEEDS_DRAFT and c.get("can_reply", True))
                   or (not c.get("hwnd") and kind_of(c) in ("ask", "done") and chat_of(c)[0] and not open_blocker(c))]
    for c in targets:
        if (c.get("key"), NEW_CHAT if new else chat_of(c)[0]) in have:
            continue
        text = text.rstrip("\n") + "\n\n" + draft_block(c, new=new)
        added.append(label(c))
    return text, added


def mark_sent(text: str, draft: dict, note: str) -> str:
    """그 초안 칸의 '승인' 줄 아래에 '보냄' 줄을 넣는다."""
    start = draft["start"]
    nxt = _SECTION.search(text, start + 1)
    end = nxt.start() if nxt else len(text)
    section = re.sub(r"^(- 승인:.*)$", lambda m: f"{m.group(1)}\n- 보냄: {note}", text[start:end], count=1, flags=re.M)
    return text[:start] + section + text[end:]


def check_send(draft: dict, card: dict | None, judged: bool = False, allow_closed: bool = False,
               state: dict | None = None) -> str:
    """보내면 안 되는 까닭('' = 보내도 됨). 까닭이 '선생님 판단'인 칸은 judged(선생님이 고름 — send --judged)일 때만(ISSUE-006).
    allow_closed 면 닫힌 창은 '열 수 있나'만 본다 — 대화 주소 따위는 연 뒤에 다시 본다(ISSUE-027).
    state 가 있고 새 대화 '이어받기: <원래 작업자> 사용량 대기' 이며 원래 작업자가 사용량 대기 중이면 결정 답·같은 번호 새 대화 차단을 푼다(ISSUE-054)."""
    if draft.get("why", "").startswith("선생님 판단") and not judged:
        return "선생님 판단 칸 — 선생님이 고른 뒤 상위가 send --judged 로"
    if not draft["text"]:
        return "보낼 글이 비어 있음"
    bad_skill = skill_ref_bad(draft.get("skill", ""))
    if bad_skill:
        return bad_skill
    if not judged and no_ask(draft["text"]):
        return "할 일 없는 글(감사·확인·'하지 마세요'만) — 작업자는 새 지시가 없으면 원래 아무것도 안 함. 보내지 않음(ISSUE-046)"
    missing = [f for f in draft.get("files") or [] if not Path(f).is_absolute() or not Path(f).is_file()]
    if missing:   # 파일 첨부(크롬 프로필 ISSUE-105) — 절대 경로·있는 파일만
        return "첨부 파일을 못 찾음(절대 경로로): " + ", ".join(missing)
    if not card:
        return "그 작업자를 현황판에서 못 찾음"
    if not card.get("hwnd"):
        if not allow_closed:
            return f"창이 닫혀 있음 — python foreman.py open {card.get('name') or card.get('key')} 뒤 다시 send"
        if not draft["url"]:   # 주소 없는 칸 때문에 창부터 띄워 화면을 가리지 않게
            return "대화 주소가 없음 — 칸의 '대화:' 줄을 채우거나 brief 를 다시 볼 것"
        blocker = open_blocker(card)
        return f"창이 닫혀 있고 열지 않음 — {blocker}" if blocker else ""
    if open_blocker(card):   # 열린 창이라도 사용량 대기면 받지 못한다 — 보내면 '확인 못 함'으로 남아 거듭 나감(ISSUE-036)
        return "사용량 대기 중 — 풀린 뒤에" + (f"({waiting.group(1)} 풀림)" if (waiting := _UNLOCK_AT.match(card.get("kind_note") or "")) else "")
    if card.get("teacher") and not judged:   # 말씀 나누시는 창에 끼어들거나 다른 대화로 옮기지 않게(ISSUE-066)
        return (f"선생님이 직접 쓰시는 창({card['teacher']}) — 까닭을 '선생님 판단: …' 으로 적어 여쭙고(questions), "
                "답을 들으면 judge 로")
    src_who = handover_source(draft.get("new_why", "")) if draft["url"] == NEW_CHAT else ""
    src_card = find_card(state, src_who) if (state and src_who) else None
    handover_ok = bool(src_card and open_blocker(src_card))
    if draft["url"] == NEW_CHAT and not handover_ok and re.search(r"선생님 (결정|판단)|선생님:", draft.get("why", "") + draft.get("said", "")):
        return "선생님 결정은 그 질문이 나온 대화로 — 그 대화 칸에 judge(새 대화로 보내지 않음, ISSUE-034)"
    if draft["url"] == NEW_CHAT and (not draft.get("new_why") or draft["new_why"].startswith("(")):
        return "'새 대화인 까닭' 이 비었음 — 앞 대화 맥락이 필요한 후속이면 그 대화에(drafts <이름>), 다른 일이거나 앞 대화가 길면 까닭을 적기(ISSUE-034)"
    if draft["url"] == NEW_CHAT and not handover_ok:
        match = re.search(r"앞 대화 「([^」]*)」", draft.get("status_line", ""))
        prev_title = (match.group(1) if match else "") or card.get("chat_title", "")
        same = same_task_new_chat(draft, prev_title, card.get("last", ""))
        if same:
            return same
    if draft["url"] != NEW_CHAT and (not draft["url"] or not on_chat(card, draft["url"], draft_chat_title(draft))):
        return "대화가 초안 때와 다름 — brief 를 다시 보고 초안을 고칠 것"
    if card.get("status") in ("답하는 중", "보낸 뒤 대기") and not (
        kind_of(card) == "stopped" and not card.get("pause") and (draft["url"] == NEW_CHAT or card.get("can_reply") is not False)
    ):
        return "지금 답하는 중 — 끝난 뒤에"
    if draft["url"] != NEW_CHAT and card.get("can_reply") is False and not card.get("viewing"):   # viewing 이면 위에서 그 대화임을 봤음
        return "매니저가 이 창에는 답을 못 보낸다고 함"
    return ""


def no_ask(text: str) -> bool:
    """금지 문구를 뺀 뒤 지시·요청 표지가 없는 글인지 판단한다(ISSUE-046)."""
    cleaned = re.sub(r"(하지|건드리지|고치지|수정하지|열지|누르지)\s*(?:마세요|말아\s*주세요|말\s*것|마)", " ", text or "")
    if re.fullmatch(r"\s*(?:계속|다음|이어서)\s*[.!。！?？]*\s*", cleaned):
        return False
    return not bool(re.search(r"\[상태\]|[?？]|주세요|해\s*줘(?!서)|하세요|부탁|알려|보고|골라|정해|시작|이어서|이어\s*가|맡아|해라|하라|하자|합시다|진행해|해\s*봐", cleaned))


_SCREEN = r"(?:화면|단추|버튼|페이지|메뉴|입력\s*[칸창])"
_CHANGE = r"(?:만들|만드|고치|고쳐|바꾸|바꿔|더하|더해|추가|넣|옮기|옮겨|보이게|나오게|할 수 있게|띄우|띄워|정리|둡니다)"
_SCREEN_WORK = re.compile(_SCREEN + r".{0,60}" + _CHANGE + "|" + _CHANGE + r".{0,60}" + _SCREEN)
_NOT_MAKING = re.compile(r"이어받|^(?:T\d+\S*\s*)?(?:계속|이어서)|(?:시험|검토|조사|문서|합치기|읽기)만|시험 전용|배포 승인|그대로 (?:복사|올려)"
                         r"|[#!]\d+.{0,60}(?:검토|합쳐|합치|충돌|수고|고맙)|(?:검토|수고).{0,20}고맙")


def scene_note(text: str) -> str:
    """화면을 만들거나 고치는 글인데 「쓰는 장면」이 없으면 알릴 한 줄, 아니면 빈 글(막지는 않음, ISSUE-076).

    무슨 일인지는 글 앞머리(200자)로 본다 — 뒤쪽의 '합치기'·'이어받기'는 마무리 안내라 빼는 까닭이 못 된다."""
    body = (text or "").strip()
    if re.search(r"쓰는\s*장면|막힐\s*곳|docs/intents/", body) or _NOT_MAKING.search(body[:200]):
        return ""
    if not any(_SCREEN_WORK.search(line) for line in body.splitlines()):
        return ""
    return ("⚠ 화면 일인데 「쓰는 장면」이 없음 — 표를 더하거나(양식 docs/templates/INTENT.md), "
            "필요 없으면 글에 '쓰는 장면: 없음 — 까닭' 한 줄")


# ---------- 선생님이 직접 쓰시는 창 (ISSUE-066) ----------

TEACHER_HOURS = 2   # 이 안에 선생님이 손으로 치신 말이 있으면 '선생님이 쓰시는 창'
_MSG_TIME = re.compile(r"(?:(\d{1,2})월 (\d{1,2})일 )?(오전|오후) (\d{1,2}):(\d\d)"
                       r"\s*(?:\d+시간 사용량 제한.*)?$", re.S)   # 한도가 가까우면 시각 뒤에 안내가 붙는다


def message_time(text: str, now: datetime) -> datetime | None:
    """대화 글 끝의 '오후 5:26'·'12월 23일 오후 4:44' → 시각(없으면 None)."""
    m = _MSG_TIME.search(text or "")
    if not m:
        return None
    hour = int(m.group(4)) % 12 + (12 if m.group(3) == "오후" else 0)
    try:
        at = now.replace(hour=hour, minute=int(m.group(5)), second=0, microsecond=0)
        if m.group(1):
            at = at.replace(month=int(m.group(1)), day=int(m.group(2)))
            return at if at <= now + timedelta(minutes=2) else at.replace(year=at.year - 1)
    except ValueError:
        return None
    return at if at <= now + timedelta(minutes=2) else at - timedelta(days=1)


def _letters(text: str) -> str:
    """글자·숫자만 — 화면에서 읽은 글은 백틱·목록 기호·빈칸이 원문과 다르다."""
    return re.sub(r"[\W_]+", "", text or "")


def is_sent_text(body: str, sent: list[str]) -> bool:
    """화면의 '나' 글이 작업반장이 보낸 글인가(ISSUE-067). 긴 글은 화면에서 첫 문장이 두 번 읽히고 끝에 '메시지 접힘'이
    붙어 앞부분만 견주면 틀린다 → 보낸 글을 12자씩 잘라 열에 일곱 넘게 들어 있고 길이도 비슷하면 같은 글.
    백틱 안 글은 화면에서 통째로 빠지기도 해 그 글로도 모자란다 → 화면의 낱말이 거의 다(15개부터), 또는 모두(8개부터) 보낸 글에 있어도 같은 글(ISSUE-072)."""
    flat = _letters(body)
    words = [w for w in re.findall(r"[^\W_]+", (body or "").replace("메시지 접힘", "")) if len(w) > 1]
    for text in sent:
        want = _letters(text)
        if not want:
            continue
        if flat == want or (len(want) >= 10 and flat.startswith(want[:40])):
            return True
        parts = [want[i:i + 12] for i in range(0, len(want) - 11, 12)]
        if len(flat) > len(want) * 1.5 + 40:
            continue
        if len(parts) >= 3 and sum(p in flat for p in parts) >= len(parts) * 0.7:
            return True
        if len(words) >= 8 and sum(w in want for w in words) >= len(words) * (0.95 if len(words) >= 15 else 1):
            return True
    return False


def teacher_words(messages: list[dict], sent: list[str], now: datetime) -> str:
    """선생님이 TEACHER_HOURS 안에 직접 치신 마지막 말 — '17:28 「여기도 …」'('' = 없음).
    작업반장이 보낸 글(sent), 총괄 글(claude-code), '계속' 한마디(매니저도 저절로 보냄)는 선생님 말씀으로 안 센다.
    마지막 말에는 시각이 안 붙는 때가 있어 그 뒤 답의 시각을 쓰고, 그것도 없으면 '방금'으로 본다."""
    squeeze = lambda s: re.sub(r"\s+", "", s or "")
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if m.get("who") != "나":
            continue
        body = _MSG_TIME.sub("", m.get("text") or "").strip()
        flat = squeeze(body)
        if (not flat or flat.strip(".!") == "계속" or "claude-code" in body or is_sent_text(body, sent)):
            continue
        at = next((t for t in (message_time(x.get("text") or "", now) for x in messages[i:]) if t), None)
        if at and now - at > timedelta(hours=TEACHER_HOURS):
            return ""
        return f"{at:%H:%M} 「{short(body, 30)}」" if at else f"방금 「{short(body, 30)}」"
    return ""


def mark_teacher(card: dict | None) -> dict | None:
    """열린 창이면 card['teacher'] 를 채운다. 대화를 못 읽으면 빈 칸(보내기를 막지 않음)."""
    if card and card.get("hwnd"):
        now = datetime.now()
        try:
            messages = call("GET", f"/api/chat?hwnd={int(card['hwnd'])}").get("messages") or []
        except (Exception, SystemExit):   # noqa: BLE001 — 보조 정보
            messages = []
        sent = [e["text"] for e in sent_entries_since(now - timedelta(days=2))]
        card["teacher"] = teacher_words(messages, sent, now)
    return card


def sent_entries_since(since: datetime | None) -> list[dict]:
    """sent.log의 시각·작업자·본문 항목. 제목을 현황판 그룹의 카드 이름과 맞춘다."""
    path = data_dir(SKILL) / "sent.log"
    if not path.is_file():
        return []
    cutoff = since or (datetime.now() - timedelta(hours=3))
    raw = path.read_text(encoding="utf-8", errors="replace").strip()
    out = []
    for block in re.split(r"\n{2,}(?=\[\d{4}-\d\d-\d\d \d\d:\d\d\] )", raw):
        lines = block.lstrip().splitlines()
        if not lines:
            continue
        m = re.match(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d)\]\s+(.+?)\s+(https?://\S+|새 채팅)\s*$", lines[0])
        if not m:
            continue
        try:
            sent_at = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if sent_at < cutoff:
            continue
        out.append({"time": m.group(1), "name": m.group(2).strip(), "url": m.group(3),
                    "text": "\n".join(lines[1:-1]).strip(), "new_chat": m.group(3) == "새 채팅"})
    return out


def report_sent_summary(group: str, since: datetime | None, state: dict) -> str:
    """이번 보고 구간에 해당 그룹 작업자에게 보낸 글을 한 줄씩 요약한다(ISSUE-053)."""
    names = {str(c.get("name")): c.get("group", "") for c in cards(state)}
    entries = [e for e in sent_entries_since(since) if names.get(e["name"]) == group]
    if not entries:
        return "- 보냄: 없음"
    items = []
    for e in entries:
        where = "새 대화" if e["new_chat"] else f"기존 대화 {e['url']}"
        # 앞 보고 뒤로 보낸 것이 다 나온다 — 시각이 있어야 이번 바퀴 것만 남길 수 있다(ISSUE-063)
        items.append(f"{e['name']}({e['time'][5:]} {where}): {short(e['text'], 100)}")
    return "- 보냄: " + "; ".join(items)


def assigned_count(entries: list[dict]) -> int:
    """이번 바퀴 실제 작업을 맡긴 글 수(읽기 전용·무요청·작업 번호 없는 글은 제외)."""
    readonly = re.compile(r"읽기\s*전용|읽기만|읽고만|수정하지\s*말|고치지\s*말|건드리지\s*말|파일·MR·댓글은 수정하지")
    return sum(1 for e in entries if not no_ask(e.get("text", ""))
               and not readonly.search(e.get("text", ""))
               and (e.get("new_chat") or re.search(r"T\d+|새 채팅", e.get("text", ""))))


def wait_result(hwnd: int, seq0: int, timeout_s: float) -> str:
    end = time.time() + timeout_s
    new: list[dict] = []
    shown = 0
    while time.time() < end:
        time.sleep(1)
        new = [n for n in call("GET", "/api/state").get("log", []) if n.get("seq", 0) > seq0 and n.get("hwnd") == hwnd]
        if new and new[-1].get("done"):
            return new[-1].get("text", "")
        for n in new[shown:]:   # 기다리는 까닭을 바로 — 말없이 멈춘 줄 알고 끊고 또 보내지 않게(크롬 프로필 ISSUE-287)
            print(f"  … {n.get('text', '')}", flush=True)
        shown = len(new)
        if new and "30분까지 기다림" in new[-1].get("text", "") and re.search(r"뒤에서 못 보냄|이미 기다리는 중", new[-1]["text"]):
            break   # 오래 걸릴 것이 정해졌으니 붙들고 있지 않는다
    if new and "30분까지 기다림" in new[-1].get("text", ""):   # 새 대화는 손을 뗄 때까지 매니저가 들고 있다(my-skills ISSUE-202)
        return ("⏳ 매니저가 손을 뗄 때까지 기다리는 중(30분까지) — 못 보내면 세로줄 '적어 둔 일'에 남음 "
                f"(창 {hwnd} · 기록 {seq0} · {datetime.now():%m-%d %H:%M})")   # 괄호는 settle_waiting 이 결과를 찾는 표
    return "결과 확인 못 함(사람이 키보드·마우스를 쓰는 중이면 매니저가 기다림 — 현황판 처리 줄을 볼 것)"


_WAITING = re.compile(r"⏳ 매니저가[^\n]*?\(창 (\d+) · 기록 (\d+) · (\d\d-\d\d \d\d:\d\d)\)")
_ASSIGN_END = re.compile(r"첫 메시지를 보냈습니다|맡기지 못함|새 대화 건너뜀|보내지 못해 세로줄")
WAITING_MIN = 150   # 끼어들면 매니저가 30분씩 네 번까지 다시 기다린다


def _waiting_result(m: re.Match, log: list[dict], now: datetime) -> str:
    """매니저가 맡아 둔 글의 마지막 결과('' = 아직이거나 기록이 밀려 모름)."""
    sent_at = _sent_time(m.group(3), now)
    if not sent_at or now - sent_at > timedelta(minutes=WAITING_MIN):   # 매니저를 다시 켜면 번호가 새로 시작해 남의 결과를 집을 수 있다
        return ""
    row = next((n for n in log if n.get("hwnd") == int(m.group(1)) and n.get("seq", 0) > int(m.group(2)) and n.get("done")
                and _ASSIGN_END.search(n.get("text", ""))), None)
    if not row:
        return ""
    text = " ".join(row["text"].split())
    if "첫 메시지를 보냈습니다" in text:
        return "✉ " + text
    return text + " · 글은 안 넣음" if "새 대화 건너뜀" in text else text


def settle_waiting(state: dict | None = None) -> set[str]:
    """'⏳ 매니저가 기다리는 중'으로 적힌 글이 그 뒤 어떻게 됐는지 drafts.md·sent.log 에 고쳐 적는다(ISSUE-068).
    갔거나 '적어 둔 일'로 옮겨졌으면 '보냄'을 두고, 못 보냈으면 '보냄' 줄을 뺀다. 아직 안 간 작업자를 돌려준다."""
    drafts, sent_log = drafts_path(), data_dir(SKILL) / "sent.log"
    texts = {p: p.read_text(encoding="utf-8", errors="replace") for p in (drafts, sent_log) if p.is_file()}
    now = datetime.now()
    recent = lambda m: (t := _sent_time(m.group(3), now)) and now - t <= timedelta(minutes=WAITING_MIN)
    if not any(recent(m) for text in texts.values() for m in _WAITING.finditer(text)):
        return set()
    try:
        log = (state or call("GET", "/api/state")).get("log") or []
    except ManagerOff:
        log = []
    confirmed_handoffs = []
    for path in (drafts, sent_log):
        if not path.is_file():
            continue

        def _rewrite(current: str) -> tuple[str, str]:
            lines, offset = [], 0
            parsed = parse_drafts(current) if path == drafts else []
            for line in current.split("\n"):
                m = _WAITING.search(line)
                result = _waiting_result(m, log, now) if m else ""
                if path == drafts and result.startswith("✉"):
                    here = offset + m.start()
                    starts = [d["start"] for d in parsed]
                    index = next((i for i, begin in enumerate(starts) if begin <= here and (i + 1 == len(starts) or here < starts[i + 1])), None)
                    if index is not None:
                        confirmed_handoffs.append(parsed[index])
                if result and line.startswith("- 보냄:") and not (result.startswith("✉") or "적어 둔 일" in result):
                    offset += len(line) + 1
                    continue   # 실패한 전송은 보냄 줄을 지워 다시 보낼 수 있게 한다.
                lines.append(line[:m.start()] + result + line[m.end():] if result else line)
                offset += len(line) + 1
            return "\n".join(lines), ""

        if path == drafts:
            new_text, _ = update_drafts(_rewrite, path)
            texts[path] = new_text
        else:
            with _file_lock(path):
                current = path.read_text(encoding="utf-8", errors="replace")
                new_text, _ = _rewrite(current)
                if new_text != current:
                    _write_atomic(path, new_text)
                texts[path] = new_text
    if drafts.is_file():
        for d in confirmed_handoffs:
            src_name = handover_source(d.get("new_why", ""))
            if src_name:
                src = find_card(state or call("GET", "/api/state"), src_name)
                number = _shared_work_number(d, src)
                if number and not (src or {}).get("work_closed"):
                    _auto_done_handover(src_name, number, d["title"])
    waiting = set()
    for m in _WAITING.finditer(texts.get(drafts, "")):
        if recent(m):
            d = [x for x in parse_drafts(texts[drafts]) if x["start"] < m.start()][-1:]
            waiting |= {x["key"] or x["title"] for x in d}
    return waiting


# ---------- 명령 ----------

def drafts_path() -> Path:
    return data_dir(SKILL) / "drafts.md"


def only_groups(state: dict, names: list[str]) -> dict:
    """그 그룹들만 남긴 상태(names 가 비면 그대로 — 모든 그룹, ISSUE-006). 매니저 '내가 할 일'도 그 그룹 작업자·그룹 이름이 든 줄만."""
    if not names:
        return state
    groups = [g for g in state.get("groups") or [] if g.get("name") in names]
    members = {c.get("name") for g in groups for c in g.get("cards") or []}
    todo = [t for t in state.get("todo") or []
            if t.get("who") in members or any(f" {n}:" in t.get("text", "") or f"{n}:" in t.get("text", "")[:30] for n in names)]
    return {**state, "groups": groups, "todo": todo}


def group_args(args: list[str]) -> tuple[list[str], list[str]]:
    """'--group 투자'(여러 번 가능) → (그룹들, 나머지 인자)."""
    groups, rest, i = [], [], 0
    while i < len(args):
        if args[i] == "--group" and i + 1 < len(args):
            groups.append(args[i + 1])
            i += 2
            continue
        rest.append(args[i])
        i += 1
    return groups, rest


def principles(skill_md: Path | None = None) -> str:
    """SKILL.md 의 '## 작업반장 원칙' 절(다음 '## ' 앞까지) — brief 맨 위에 붙임. 원본은 SKILL.md 한 곳(ISSUE-033)."""
    path = skill_md or Path(__file__).resolve().parent / "SKILL.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    m = re.search(r"(?ms)^## 작업반장 원칙.*?(?=^## )", text)
    return m.group(0).strip() if m else ""


def where_manager_state() -> dict:
    """매니저가 꺼졌으면 빈 상태로 계속한다 — 저장소 현황은 별도로 읽는다."""
    try:
        return call("GET", "/api/state")
    except ManagerOff:
        return {}


def cmd_where(args: list[str]) -> None:
    """상태 계산과 표시를 분리한다. 바깥 자료는 이 함수에서 한 번씩 읽는다."""
    import subprocess
    from datetime import datetime
    from goal_state import build_goal_state

    root = Path(__file__).resolve().parents[2]
    wanted = " ".join(a for a in args if not a.startswith("--")).strip()
    as_json = "--json" in args
    notes = []
    for path in sorted((root / "docs/bundles").glob("*.md")):
        if path.name == "README.md":
            continue
        body = path.read_text(encoding="utf-8")
        found = re.search(r"(?m)^- 부르는 말:\s*(.+)$", body)
        aliases = re.split(r"[,，、]", found.group(1)) if found else []
        norm = lambda s: re.sub(r"[\s_-]+", "", s).casefold()
        if not wanted or any(norm(wanted) == norm(n.strip()) for n in [path.stem, *aliases]):
            notes.append((path, body))
    if wanted and not notes:
        result = {"errors": [f"묶음 '{wanted}': 쪽지를 못 찾음"]}
        print(json.dumps(result, ensure_ascii=False) if as_json else f"묶음 '{wanted}': 모름 — 쪽지를 못 찾음\n다음 한마디: 묶음 이름을 확인해 주세요")
        return

    errors = []
    def read(cmd, timeout):
        try:
            res = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
            if res.returncode:
                errors.append(f"{' '.join(cmd[:2])}: 종료 {res.returncode}: {res.stderr.strip() or '오류 내용 없음'}")
                return ""
            return res.stdout
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(f"{' '.join(cmd[:2])}: {exc}")
            return ""

    refs_text = read(["git", "for-each-ref", "--format=%(refname:short)|%(committerdate:iso-strict)|%(authorname)", "refs/remotes/origin/task/"], 5)
    refs = {}
    for line in refs_text.splitlines():
        branch, _, rest = line.partition("|")
        stamp, _, author = rest.partition("|")
        refs[branch.removeprefix("origin/")] = (stamp, author)
    prs = []
    pr_text = read(["gh", "pr", "list", "--state", "open", "--limit", "100", "--json", "number,headRefName,isDraft,author,updatedAt"], 8)
    try:
        prs = json.loads(pr_text) if pr_text else []
    except ValueError as exc:
        errors.append(f"gh PR JSON: {exc}")
    merged_text = read(["git", "branch", "--merged", "origin/main", "--remotes", "--format=%(refname:short)"], 5)
    merged = {v.removeprefix("origin/") for v in merged_text.splitlines()}
    try:
        manager = call("GET", "/api/state")
    except ManagerOff as exc:
        manager = {}
        errors.append(f"매니저: {exc}")
    all_results = []
    now = datetime.now()
    import sys
    sys.path.insert(0, str(root / "tools"))
    import claim_task as ct
    merged.update(ct.merged_numbers())
    history = read(["git", "log", "--reverse", "--format=__WHEN__%cI", "-p", "origin/main", "--", "docs/bundles/"], 8)
    bundle_dates = {}
    commit_time = None
    current_path = None
    for line in history.splitlines():
        if line.startswith("__WHEN__"):
            commit_time = line.removeprefix("__WHEN__")
            current_path = None
        elif line.startswith("diff --git a/docs/bundles/"):
            current_path = line.split(" b/", 1)[-1]
            bundle_dates.setdefault(current_path, {"updated": commit_time, "rows": {}})["updated"] = commit_time
        elif line.startswith("+|") and commit_time and current_path in bundle_dates:
            match = re.match(r"\+\|\s*(T\d+)\s*\|", line)
            if match:
                bundle_dates[current_path]["rows"].setdefault(match.group(1), commit_time)
    for path, body in notes:
        candidates = {}
        rows, _ = ct.bundle_rows(body)
        skills = ct.bundle_field(body, "스킬")
        for branch in refs:
            task_match = bool(re.fullmatch(r"task/(T\d+)-.+", branch) and any(branch.startswith("task/" + row["no"] + "-") for row in rows))
            s8_match = bool(re.fullmatch(r"task/S8-(.+)", branch) and any(branch[8:] == skill or branch[8:].startswith(skill + "-") for skill in skills))
            if task_match or s8_match:
                candidates[branch] = refs[branch]
        for pr in prs:
            branch = pr.get("headRefName")
            if branch and (branch in candidates or branch in merged):
                candidates.setdefault(branch, ("", ""))
        for branch in merged:
            if re.fullmatch(r"task/(T\d+)-.+", branch) and any(branch.startswith("task/" + row["no"] + "-") for row in rows):
                candidates.setdefault(branch, ("", ""))
        branch_data, logs = [], {}
        for branch, (stamp, author) in candidates.items():
            branch_data.append({"name": branch, "at": stamp, "branch_owner": author})
            try:
                loglines = ct.worklog_lines("origin/" + branch) if branch not in merged else []
                shaped = []
                for who, line in loglines:
                    m = re.search(r"(?:다음|next)\s*[:：]\s*(.+)$", line, re.I)
                    shaped.append({"who": who, "kind": ct.log_kind(line), "next": m.group(1).strip() if m else "", "at": stamp, "text": line})
                logs[branch] = {"who": shaped[-1]["who"] if shaped else None, "lines": shaped, "branch_owner": author}
            except (OSError, subprocess.SubprocessError) as exc:
                errors.append(f"일지 {branch}: {exc}")
        date_info = bundle_dates.get(str(path.relative_to(root)).replace("\\", "/"), {})
        all_results.append(build_goal_state(body, branch_data, prs, logs, {"cards": cards(manager)}, now,
                                            merged, date_info.get("updated"), errors.copy(), date_info.get("rows", {})))
    if as_json:
        print(json.dumps(all_results if not wanted else all_results[0], ensure_ascii=False, indent=2))
        return
    for result in all_results:
        table_rows = [r for r in result["rows"] if r["id"].startswith("T")]
        active = sum(r["state"] in ("doing", "stopped", "review") for r in table_rows)
        print(f"{result['name']}: {result['total']}개 중 끝 {result['done']} · 진행 중 {active} · 남음 {result['total'] - result['done'] - active}")
        for row in result["rows"]:
            if row["state"] == "done":
                continue
            if row["state"] in ("doing", "stopped", "review"):
                resume = f", {row['resume_at']} 풀림" if row.get("resume_at") else ""
                pr_ref = next((e["ref"] for e in row["evidence"] if e["kind"] == "pr"), "")
                pr_text = f" · PR {pr_ref}" if pr_ref else ""
                prefix = "PR 검토 중" if row["state"] == "review" else "하는 중"
                print(f"{prefix}: {row['name']} ({row['id']}) — {row['who'] or '작업자 모름'} · {row['state']}{resume}{pr_text}")
            else:
                age = f" · {row.get('days_unclaimed', 0)}일째" if row.get("days_unclaimed", 0) else ""
                print(f"남음: {row['name']} ({row['id']}) — {row['note'] or row['state']}{age}")
        for error in result["errors"]:
            print(f"읽기 실패 — 모름: {error}")
        print("다음 한마디: " + result["next_step"])


def cmd_brief(args: list[str]) -> None:
    now = datetime.now()
    groups, _ = group_args(args)
    state = only_groups(call("GET", "/api/state"), groups)
    for g in state.get("groups") or []:
        for c in g.get("cards") or []:
            mark_teacher(c)
    plans = {g.get("name", ""): read_plan(g.get("name", "")) for g in state.get("groups") or []}
    reports = {}
    for name in plans:
        p = latest_report(name)
        if p:
            reports[name] = (p, p.read_text(encoding="utf-8"))
    knowhow = {name: read_knowhow(name) for name in plans}
    text = make_brief(state, now, plans, reports, knowhow)
    pending_done = []
    for group in state.get("groups") or []:
        for card in group.get("cards") or []:
            if kind_of(card) == "done" and card.get("work_no") and not card.get("work_closed"):
                pending_done.append(f"{card.get('name') or card.get('key') or '?'} {card['work_no']}")
    if pending_done:
        text += "\n\n## 끝난 일 적기\n\n" + f"끝난 답인데 '끝난 일'로 안 적은 것 {len(pending_done)}개 — " + " · ".join(pending_done)
    stuck_rows = state.get("stuck") or []
    if stuck_rows:
        lines = [f"- {r.get('name') or r.get('key') or '이름 모름'}: {r.get('kind') or '막힘'} — {r.get('why') or ''}"
                 + (f" · 단추: {', '.join(r.get('buttons') or [])}" if r.get("buttons") else "")
                 for r in stuck_rows]
        text = "## 🧱 막힘\n\n" + "\n".join(lines) + "\n\n" + text
    notes = unread_notes(notes_path().read_text(encoding="utf-8")) if notes_path().is_file() else []
    if notes:   # 총괄이 남긴 말이 먼저(ISSUE-022)
        head, _, rest = text.partition("\n\n")
        text = (head + "\n\n## 📨 총괄 메모 (안 읽음 — 이것부터, 다 하면 `inbox --done`)\n\n"
                + "\n\n".join(n.replace("## ", "### ", 1) for n in notes) + "\n\n" + rest)
    rules = principles()
    if rules:   # 원칙이 맨 위 — 규칙·메모보다 먼저 판단 기준을 본다(ISSUE-033)
        head, _, rest = text.partition("\n\n")
        text = head + "\n\n" + rules + "\n\n" + rest
    path = data_dir(SKILL, "briefs") / f"{now:%Y%m%d-%H%M}.md"
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"\n(저장: {path})")


def cmd_chat(args: list[str]) -> None:
    if not args:
        sys.exit("작업자 이름을 주세요: python foreman.py chat 163")
    n = int(args[args.index("--last") + 1]) if "--last" in args else 6
    who = args[0]
    card = find_card(call("GET", "/api/state"), who)
    if not card or not card.get("hwnd"):
        sys.exit(f"'{who}' 의 열린 창이 없습니다")
    chat = call("GET", f"/api/chat?hwnd={int(card['hwnd'])}")
    if not is_busy(card) and drafts_path().is_file():   # 끝난 답을 읽음 = 바퀴 끝 '결과 안 봄' 에서 뺌(ISSUE-051)
        # 점검(cmd_check)이 하루치를 보므로 여기도 하루치 — 짧게 보면 읽어도 '결과 안 봄' 이 안 없어짐(ISSUE-063)
        for sent_who, stamp in recent_sent(drafts_path().read_text(encoding="utf-8"), datetime.now(), minutes=24 * 60).items():
            if (find_card({"groups": [{"cards": [card]}]}, sent_who) or {}).get("key") == card.get("key"):
                mark_seen(sent_who, stamp)
    print(f"# {label(card)} — 「{card.get('chat_title') or ''}」 {card.get('chat_url') or ''}")
    for m in (chat.get("messages") or [])[-n:]:
        print(f"\n--- {m.get('who', '')} {m.get('when', '')}")
        print(m.get("full") or m.get("text", ""))
    if kind_of(card) == "done" and card.get("work_no") and not card.get("work_closed"):
        print("\n" + _work_done_hint(str(card.get("name") or who), str(card["work_no"])))


# 매니저가 적는 풀림 시각 — 오늘 '10:00', 내일 '내일 10:00', 그 뒤 '12/30 10:00'(주간 한도, util-chrome-profiles ISSUE-262)
_UNLOCK_AT = re.compile(r"((?:내일 |\d\d/\d\d )?\d\d:\d\d) 풀림")


def open_blocker(card: dict, force: bool = False) -> str:
    """닫힌 계정을 열면 안 되는 까닭('' = 열어도 됨): 사용량 대기 중이면 열어도 일을 못 하고, 자동 닫기가 곧 닫는다."""
    if force:
        return ""
    waiting = _UNLOCK_AT.match(card.get("kind_note") or "")
    if str(card.get("pause") or "").startswith("⏸") or waiting:
        return ("사용량 대기 중" + (f"({waiting.group(1)} 풀림)" if waiting else "")
                + " — 열어도 일을 못 하고 자동 닫기가 곧 닫음. 멈춘 대화 제목은 brief 에 있음(꼭 읽어야 하면 --force)")
    return ""


def wait_card(who: str, test, timeout_s: float) -> dict | None:
    end = time.time() + timeout_s
    while time.time() < end:
        time.sleep(2)
        card = find_card(call("GET", "/api/state"), who)
        if card and test(card):
            return card
    return None


def _group_repo_for_card(state: dict, card: dict) -> Path | None:
    """카드가 속한 그룹의 로컬 git 저장소 경로를 찾는다(없으면 None)."""
    target_key = card.get("key")
    target_group = card.get("group")
    raw = ""
    for g in state.get("groups") or []:
        if (target_group and g.get("name") == target_group) or any(c.get("key") == target_key for c in g.get("cards") or []):
            raw = str(g.get("repo") or "").strip()
            break
    if not raw:
        return None
    for part in raw.split(";"):
        cand = Path(part.strip())
        if cand.is_dir() and (cand / ".git").exists():
            return cand
    return None


def _worker_branch_has_new_commit(card: dict, state: dict, since_ts: float) -> bool | None:
    """작업자의 원격 가지에 since_ts 이후 새 커밋(작업자 일지 포함)이 있는지 본다.
    못 읽으면 None(모름) — '괜찮음'도 '멈춤'도 아닌 모름으로 다룬다(ISSUE-072)."""
    worker = str(card.get("worker") or "").strip()
    if not worker:
        return None
    repo = _group_repo_for_card(state, card)
    if not repo:
        return None
    try:
        fetched = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(repo), "fetch", "--quiet", "origin"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        if fetched.returncode != 0:
            return None
        res = subprocess.run(
            ["git", "-c", "core.quotepath=false", "-C", str(repo), "log", "--remotes=origin",
             f"--since=@{int(since_ts)}", "--format=%H", "-n", "1", "--", f"docs/worklog/{worker}.md"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return bool(res.stdout.strip())


def card_streaming_busy(c: dict | None) -> bool:
    """매니저가 주는 답하는 중·스트리밍 신호로 일하는 중인지 본다."""
    if not c or not c.get("hwnd"):
        return False
    return bool(is_busy(c) or c.get("is_busy") or c.get("streaming"))


def _stuck_for_cards(state: dict, targets: dict[str, dict]) -> list[dict]:
    """기다리던 작업자 중 막힌 창이 있는지 현황판 상태에서 찾는다."""
    identities = set()
    for who, card in targets.items():
        identities.update(str(v).strip().casefold() for v in
                          (who, card.get("key"), card.get("name"), card.get("worker")) if v)
    out = []
    for row in state.get("stuck") or []:
        names = (row.get("key"), row.get("name"))
        if any(str(v or "").strip().casefold() in identities for v in names):
            out.append(row)
    return out


def draft_chat_title(draft: dict) -> str:
    """초안 '상태:' 줄 「…」 안의 대화 제목('' = 없음)."""
    match = re.search(r"「([^」]+)」", draft.get("status_line") or "")
    return match.group(1).strip() if match else ""


def on_chat(card: dict, url: str, title: str = "") -> bool:
    """그 창이 지금 그 대화를 보고 있나. 답이 밀린 다른 대화가 있으면 매니저는 chat_url 에 **그 다른 대화** 주소를,
    viewing 에 보는 대화 제목을 준다(ISSUE-061) — 주소는 매니저가 보내기 직전에 다시 확인한다."""
    if not card.get("viewing"):
        return card.get("chat_url") == url
    if any(r.get("current") and r.get("url") == url for r in card.get("recents") or []):
        return True
    return bool(title) and card["viewing"].strip() == title


def screen_locked() -> bool:
    """화면 보호기나 잠금 화면이 떠 있나 — 그동안은 주소창에 글을 못 넣어 대화를 못 옮긴다(ISSUE-077). 풀지는 않는다."""
    if sys.platform != "win32":
        return False
    import ctypes
    user32, saver = ctypes.windll.user32, ctypes.c_int(0)
    for _ in range(2):   # 창이 바뀌는 순간에도 앞 창이 잠깐 0 이라 두 번 본다
        user32.SystemParametersInfoW(0x0072, 0, ctypes.byref(saver), 0)   # SPI_GETSCREENSAVERRUNNING
        if not saver.value and user32.GetForegroundWindow():
            return False
        time.sleep(0.5)
    return True


def open_card(card: dict, url: str = "", force: bool = False, goto: bool = True, title: str = "") -> tuple[dict | None, str]:
    """닫힌 계정을 열고(매니저 '열기') url(없으면 마지막으로 연 대화)로 옮긴다 — goto=False 면 열기만(새 채팅용).
    (연 카드 또는 None, 까닭)."""
    who = card.get("key") or card.get("name") or ""
    url = (url or (card.get("recent") or {}).get("url") or "") if goto else ""
    if url and not (card.get("hwnd") and on_chat(card, url, title)) and screen_locked():
        return None, "안 엶 — 화면이 잠겨 있거나 화면 보호기가 켜져 있어 대화를 못 옮깁니다. 화면을 연 뒤 다시 하세요(초안은 그대로)"
    if not card.get("hwnd"):
        why = open_blocker(card, force)
        if why:
            return None, f"안 엶 — {why}"
        call("POST", "/api/action", {"action": "open", "key": card["key"], "hwnd": 0, "quiet": True})
        print(f"{label(card)}: 여는 중…")
        opened = wait_card(who, lambda c: bool(c.get("hwnd")), 60)
        if not opened:
            return None, "60초 안에 창이 안 떴습니다 — 매니저 창·알림을 확인하세요"
        card = opened
    if url and not on_chat(card, url, title):
        call("POST", "/api/action", {"action": "goto", "key": card["key"], "hwnd": card["hwnd"], "url": url, "quiet": True})
        print("그 대화로 옮기는 중…(키보드·마우스를 3초 안 쓰면 매니저가 시작)")
        moved = wait_card(who, lambda c: on_chat(c, url, title), 60)
        if not moved:
            return card, (f"창은 열렸으나 60초 안에 그 대화로 못 옮겼습니다(사람이 키보드·마우스를 쓰는 중일 수 있음) — "
                          f"초안은 고치지 말고 python foreman.py open {card.get('name') or who} 로 그 대화로 옮긴 뒤 다시 send")
        card = moved
    return card, ""


NEXT_WAIT_SECONDS = 5.0
NEXT_MAX_TEXT = 4000   # dashboard.MAX_REPLY 와 같게 — 넘으면 매니저가 뒤를 잘라 버린다
NEXT_USAGE = (
    "사용법: python foreman.py next <작업자> [--text 글 | --file 경로 | --remove 번호] [--go]\n"
    "  (옵션 없음)       그 계정의 남은 다음 차례를 보여 줌\n"
    "  --text 글         넣을 글과 대상을 미리 보여 줌(--go 를 붙였을 때만 넣음)\n"
    "  --file 경로       파일(UTF-8) 내용을 읽은 미리보기(--go 를 붙였을 때만 넣음)\n"
    "  --remove 번호     지정한 차례 번호를 빼는 미리보기(--go 를 붙였을 때만 뺌)\n"
    "  --go              실제 넣기·빼기 실행\n"
    "  --help, -h        이 도움말만 표시\n"
    "주의: 넣은 글은 매니저가 나중에 저절로 보냅니다 — cmd_send 승인 규칙과 같이 선생님이 승인한 글만 --go 로 넣으세요."
)


def _norm_line_up_text(text: str) -> str:
    return " ".join(str(text or "").split())


def _wait_next_state(seq0: int, key: str, check, timeout_s: float | None = None) -> tuple[dict, dict | None, str]:
    wait_s = NEXT_WAIT_SECONDS if timeout_s is None else float(timeout_s)
    deadline = time.time() + max(0.0, wait_s)
    while True:
        after = call("GET", "/api/state")
        after_card = find_card(after, key)
        if after_card and check(after_card):
            return after, after_card, ""
        notes = [str(n.get("text") or "") for n in after.get("log", [])
                 if n.get("seq", 0) > seq0 and n.get("hwnd", 0) == 0 and "다음 차례" in str(n.get("text") or "")]
        rejects = [t for t in notes if ("거절" in t or "못 뺌" in t)]
        if rejects:
            return after, after_card, rejects[-1]
        if time.time() >= deadline:
            return after, after_card, (notes[-1] if notes else "")
        time.sleep(0.5)


def cmd_next(args: list[str]) -> None:
    """계정의 다음 차례 조회·미리보기·넣기·빼기(ISSUE-195)."""
    if "--help" in args or "-h" in args:
        print(NEXT_USAGE)
        return
    who = ""
    text_arg: str | None = None
    file_arg: str | None = None
    remove_arg: str | None = None
    go = False
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--go":
            go = True
        elif arg in ("--text", "--file", "--remove"):
            if i + 1 >= len(args):
                sys.exit(f"{arg} 뒤에 값이 필요합니다\n{NEXT_USAGE}")
            val = args[i + 1]
            if arg == "--text":
                text_arg = val
            elif arg == "--file":
                file_arg = val
            else:
                remove_arg = val
            i += 1
        elif arg.startswith("-"):
            sys.exit(f"알 수 없는 next 옵션: {arg}\n{NEXT_USAGE}")
        elif not who:
            who = arg
        else:
            sys.exit(f"알 수 없는 next 인자: {arg}\n{NEXT_USAGE}")
        i += 1
    if not who:
        sys.exit(f"작업자 이름을 주세요\n{NEXT_USAGE}")
    modes = sum(x is not None for x in (text_arg, file_arg, remove_arg))
    if modes > 1:
        sys.exit(f"--text·--file·--remove 중 하나만 주세요\n{NEXT_USAGE}")
    if modes == 0 and go:
        sys.exit(f"--go 는 --text·--file·--remove 와 함께 씁니다\n{NEXT_USAGE}")

    add_text = ""
    if file_arg is not None:
        p = Path(file_arg)
        if not p.is_file():
            sys.exit(f"파일을 찾을 수 없습니다: {file_arg}")
        add_text = p.read_text(encoding="utf-8").strip()
        if not add_text:
            sys.exit("빈 파일은 넣을 수 없습니다")
    elif text_arg is not None:
        add_text = text_arg.strip()
        if not add_text:
            sys.exit("빈 글은 넣을 수 없습니다")
    if len(add_text) > NEXT_MAX_TEXT:
        sys.exit(f"글이 너무 깁니다({len(add_text)}자) — {NEXT_MAX_TEXT}자까지. 긴 지시는 파일로 두고 '그 파일을 읽어라'로 줄이세요")

    remove_no = 0
    if remove_arg is not None:
        if not remove_arg.isdigit() or int(remove_arg) <= 0:
            sys.exit(f"--remove 는 1 이상의 번호여야 합니다: {remove_arg}")
        remove_no = int(remove_arg)

    state = call("GET", "/api/state")
    card = find_card(state, who)
    if not card:
        sys.exit(f"'{who}' 를 현황판에서 못 찾았습니다")
    key = card.get("key") or ""
    rows = sorted(list(card.get("line_up") or []), key=lambda r: int(r.get("no") or 999))
    seq0 = max((n.get("seq", 0) for n in state.get("log", [])), default=0)

    if modes == 0:
        print(f"{label(card)} — 다음 차례 {len(rows)}개")
        if not rows:
            print("(비어 있음)")
            return
        for r in rows:
            desc = r.get("short") or _norm_line_up_text(r.get("text", ""))[:40]
            print(f"  {r.get('no')}번 [{r.get('tid', '')}] {desc}")
        return

    if remove_arg is not None:
        target = next((r for r in rows if int(r.get("no") or 0) == remove_no), None)
        if not target:
            sys.exit(f"{label(card)} 의 다음 차례에 {remove_no}번이 없습니다(현재 {len(rows)}개)")
        tid = str(target.get("tid") or "")
        if not tid:
            sys.exit(f"{label(card)} {remove_no}번의 id 가 비어 있습니다")
        desc = target.get("short") or _norm_line_up_text(target.get("text", ""))[:40]
        if not go:
            print(f"미리보기 — 다음 차례에서 뺄 항목 ({label(card)}, {remove_no}번 [{tid}]): {desc}")
            print(f"실행: python foreman.py next {who} --remove {remove_no} --go")
            return
        call("POST", "/api/action", {"action": "line_up_remove", "key": key, "hwnd": card.get("hwnd", 0), "id": tid})
        after, after_card, note = _wait_next_state(
            seq0, key or who,
            lambda c: all(str(r.get("tid") or "") != tid for r in (c.get("line_up") or [])),
        )
        if after_card and all(str(r.get("tid") or "") != tid for r in (after_card.get("line_up") or [])):
            print(f"뺌 확인: {label(after_card)} · {remove_no}번 [{tid}]")
            return
        why = note or "상태 다시 읽기에서 삭제가 확인되지 않았습니다"
        sys.exit(f"빼기 확인 실패 ({label(card)} · {remove_no}번 [{tid}]): {why}")

    if any(_norm_line_up_text(r.get("text", "")) == _norm_line_up_text(add_text) for r in rows):   # 넣기 전에 — 뒤에 보면 '넣음'으로 잘못 읽음
        sys.exit(f"{label(card)} 의 다음 차례에 같은 일이 이미 있습니다")

    if not go:
        print(f"미리보기 — 다음 차례에 넣을 대상: {label(card)} (key={key}, 현재 {len(rows)}개)")
        print(add_text)
        print("※ 넣은 글은 매니저가 나중에 저절로 보냅니다 — 선생님이 승인한 글만 --go 로 넣으세요.")
        src = f"--file {file_arg}" if file_arg is not None else "--text \"…\""
        print(f"실행: python foreman.py next {who} {src} --go")
        return

    want = _norm_line_up_text(add_text)

    def _has_added(c: dict) -> bool:
        for r in c.get("line_up") or []:
            full = _norm_line_up_text(r.get("text", ""))
            short_t = _norm_line_up_text(r.get("short", ""))
            if full and full == want:
                return True
            if not full and short_t and short_t == want[:len(short_t)]:
                return True
        return False

    call("POST", "/api/action", {"action": "line_up_add", "key": key, "hwnd": card.get("hwnd", 0), "text": add_text})
    after, after_card, note = _wait_next_state(seq0, key or who, _has_added)
    if after_card and _has_added(after_card):
        hit = next(
            r for r in (after_card.get("line_up") or [])
            if (_norm_line_up_text(r.get("text", "")) == want)
            or (not r.get("text") and _norm_line_up_text(r.get("short", "")) == want[:len(_norm_line_up_text(r.get("short", "")))])
        )
        desc = hit.get("short") or want[:40]
        print(f"넣음 확인: {label(after_card)} · {hit.get('no')}번째 [{hit.get('tid', '')}] {desc}")
        return
    after_rows = list((after_card or {}).get("line_up") or [])
    if note:
        why = note
    elif len(after_rows) >= 3:
        why = "계정마다 3개까지 줄 세울 수 있음"
    else:
        why = "상태 다시 읽기에서 들어간 것이 확인되지 않았습니다(매니저가 아직 처리하지 않았거나 거절했을 수 있음)"
    sys.exit(f"넣기 확인 실패 ({label(card)}): {why}")


AFTER_USAGE = (
    "사용법: python foreman.py after <앞 작업자> [--text 글 | --remove 번호] [--go]\n"
    "  (옵션 없음)       그 작업자 뒤에 걸어 둔 잇기를 보여 줌\n"
    "  --text 글         그 작업자의 다음 답이 끝나면 맡길 글(예: \"163 검토해 줘\", 계정을 안 쓰면 쉬는 계정)\n"
    "  --remove 번호     걸어 둔 잇기 빼기(글은 적어 둔 일로 남음)\n"
    "  --go              실제 걸기·빼기 실행(없으면 미리보기만)\n"
    "주의: 걸어 둔 글은 매니저가 나중에 저절로 보냅니다 — 선생님이 승인한 글만 --go 로 거세요."
)


def _chains_of(state: dict, key: str) -> list[dict]:
    return [r for r in state.get("chains") or [] if isinstance(r, dict) and str(r.get("after") or "") == key]


def cmd_after(args: list[str]) -> None:
    """앞 작업자의 다음 답이 끝나면 이어 맡길 일 보기·미리보기·걸기·빼기(ISSUE-198)."""
    if "--help" in args or "-h" in args:
        print(AFTER_USAGE)
        return
    who, go = "", False
    opts: dict[str, str] = {}
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--go":
            go = True
        elif arg in ("--text", "--remove"):
            if i + 1 >= len(args):
                sys.exit(f"{arg} 뒤에 값이 필요합니다\n{AFTER_USAGE}")
            opts[arg] = args[i + 1]
            i += 1
        elif arg.startswith("-") or who:
            sys.exit(f"알 수 없는 after 인자: {arg}\n{AFTER_USAGE}")
        else:
            who = arg
        i += 1
    if not who:
        sys.exit(f"앞 작업자 이름을 주세요\n{AFTER_USAGE}")
    if len(opts) > 1:
        sys.exit(f"--text·--remove 중 하나만 주세요\n{AFTER_USAGE}")
    if go and not opts:
        sys.exit(f"--go 는 --text·--remove 와 함께 씁니다\n{AFTER_USAGE}")
    text = opts.get("--text", "").strip()
    if "--text" in opts and not text:
        sys.exit("빈 글은 걸 수 없습니다")
    if len(text) > NEXT_MAX_TEXT:
        sys.exit(f"글이 너무 깁니다({len(text)}자) — {NEXT_MAX_TEXT}자까지")

    state = call("GET", "/api/state")
    card = find_card(state, who)
    if not card:
        sys.exit(f"'{who}' 를 현황판에서 못 찾았습니다")
    if "chains" not in state:
        sys.exit("켜져 있는 매니저가 아직 잇기를 모릅니다 — 새 판으로 다시 켜진 뒤 해 주세요")
    key = str(card.get("key") or "")
    rows = _chains_of(state, key)
    seq0 = max((n.get("seq", 0) for n in state.get("log", [])), default=0)

    if not opts:
        print(f"{label(card)} 뒤에 걸어 둔 잇기 {len(rows)}개")
        for no, r in enumerate(rows, 1):
            wait = " (쉬는 계정 기다림)" if r.get("ready") else ""
            print(f"  {no}번 [{r.get('id', '')}] {_norm_line_up_text(r.get('text', ''))[:60]}{wait}")
        return

    if "--remove" in opts:
        no = opts["--remove"]
        if not no.isdigit() or not 1 <= int(no) <= len(rows):
            sys.exit(f"{label(card)} 뒤의 잇기에 {no}번이 없습니다(현재 {len(rows)}개)")
        tid = str(rows[int(no) - 1].get("id") or "")
        desc = _norm_line_up_text(rows[int(no) - 1].get("text", ""))[:60]
        if not go:
            print(f"미리보기 — 뺄 잇기 ({label(card)} 뒤, {no}번 [{tid}]): {desc}")
            print(f"실행: python foreman.py after {who} --remove {no} --go")
            return
        body = {"action": "chain_remove", "key": key, "id": tid}

        def done(st: dict) -> bool:
            return all(str(r.get("id") or "") != tid for r in _chains_of(st, key))
        verb = "빼기"
    else:
        want = _norm_line_up_text(text)

        def done(st: dict) -> bool:
            return any(_norm_line_up_text(r.get("text", "")) == want for r in _chains_of(st, key))
        if done(state):   # 걸기 전에 — 뒤에 보면 '걸림'으로 잘못 읽음
            sys.exit(f"{label(card)} 뒤에 같은 잇기가 이미 있습니다")
        if not go:
            print(f"미리보기 — {label(card)} 의 다음 답이 끝나면 맡길 글 (key={key}, 현재 {len(rows)}개)")
            print(text)
            print("※ 걸어 둔 글은 매니저가 나중에 저절로 보냅니다 — 선생님이 승인한 글만 --go 로 거세요.")
            print(f'실행: python foreman.py after {who} --text "…" --go')
            return
        body, desc, verb = {"action": "chain_add", "key": key, "text": text}, want[:60], "걸기"

    call("POST", "/api/action", body)
    deadline = time.time() + NEXT_WAIT_SECONDS
    while True:
        after = call("GET", "/api/state")
        if done(after):
            print(f"{verb} 확인: {label(card)} 뒤 · {desc}")
            return
        notes = [str(n.get("text") or "") for n in after.get("log", [])
                 if n.get("seq", 0) > seq0 and "잇기" in str(n.get("text") or "")]
        if time.time() >= deadline:
            sys.exit(f"{verb} 확인 실패 ({label(card)}): {notes[-1] if notes else '상태 다시 읽기에서 확인되지 않았습니다'}")
        time.sleep(0.5)


def cmd_open(args: list[str]) -> None:
    """닫힌 계정을 열고(매니저 '열기') 마지막으로 연 대화로 옮긴다(매니저 '그 대화로') — 읽으려고. 글은 보내지 않는다."""
    if not args:
        sys.exit("작업자 이름을 주세요: python foreman.py open 160 [대화주소] — 주소를 주면 최근 대화 말고 그 대화로")
    who = args[0]
    card = find_card(call("GET", "/api/state"), who)
    if not card:
        sys.exit(f"'{who}' 를 현황판에서 못 찾았습니다")
    url = next((a for a in args[1:] if a.startswith("https://claude.ai/chat/")), "")   # 그 대화로(ISSUE-052)
    opened, why = open_card(card, url, force="--force" in args)
    if not opened:
        sys.exit(f"✋ {label(card)}: {why}")
    if why:
        print(f"⚠ {why} — 지금 창의 대화를 그대로 읽습니다")
    card = opened
    print(f"열림: {label(card)} — 「{card.get('chat_title') or ''}」 {card.get('chat_url') or ''}")
    print(f"읽기: python foreman.py chat {card.get('name') or who}")


def refresh_head(text: str) -> str:
    """기존 drafts.md 맨 위 안내문(첫 '## ' 앞)을 지금 판 DRAFTS_HEAD 로 — 옛 안내문이 남아 새 기준이 안 보이던 것(ISSUE-003)."""
    if not text.startswith("# 작업반장 답 초안"):
        return text
    m = _SECTION.search(text)
    return DRAFTS_HEAD + ("\n" + text[m.start():] if m else "")


def cmd_plan(args: list[str]) -> None:
    """그룹 작전판 경로를 보이고, 없으면 빈 틀을 만든다."""
    if not args:
        print(f"작전판 폴더: {plans_dir()}")
        for p in sorted(plans_dir().glob("*.md")) if plans_dir().is_dir() else []:
            print(f"- {p.stem}")
        return
    path = plan_path(args[0])
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(PLAN_TEMPLATE.format(group=args[0]), encoding="utf-8")
        print(f"빈 작전판을 만들었습니다: {path}")
    else:
        print(path.read_text(encoding="utf-8"))
        print(f"\n({path})")


# 총괄 메모 = 총괄(Claude Code) → 작업반장 쪽지(ISSUE-022). 선생님이 두 창 사이에서 답을 복사해 옮기지 않게.
# 거꾸로(작업반장 → 총괄)는 agy_log.py 가 Antigravity 대화를 읽는다.
NOTE_UNREAD, NOTE_READ = "— 안 읽음", "— 읽음"


def notes_path() -> Path:
    return plans_dir() / "총괄_메모.md"


def unread_notes(text: str) -> list[str]:
    """안 읽은 쪽지 덩어리들('## 시각 — 안 읽음' 부터 다음 '## ' 앞까지)."""
    blocks = re.split(r"(?m)^(?=## )", text)
    return [b.strip() for b in blocks if b.startswith("## ") and b.splitlines()[0].rstrip().endswith(NOTE_UNREAD)]


def cmd_note(args: list[str]) -> None:
    """총괄이 작업반장에게 남기는 말. 글은 인자로 또는 표준 입력으로(여러 줄)."""
    body = " ".join(a for a in args if not a.startswith("--")).strip() or sys.stdin.read().strip()
    if not body:
        sys.exit('글을 주세요: python foreman.py note "…"  (여러 줄은 표준 입력으로)')
    path = notes_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text(encoding="utf-8") if path.is_file() else "# 총괄 메모 (Claude Code → 작업반장)\n"
    path.write_text(old.rstrip("\n") + f"\n\n## {datetime.now():%Y-%m-%d %H:%M} {NOTE_UNREAD}\n{body}\n", encoding="utf-8")
    print(f"남김: {path}")


def cmd_inbox(args: list[str]) -> None:
    """안 읽은 총괄 메모를 보인다. --done 이면 모두 읽음으로(읽고 한 일을 마친 뒤)."""
    path = notes_path()
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    notes = unread_notes(text)
    if "--done" in args:
        if notes:
            stamp = f"{NOTE_READ} {datetime.now():%m-%d %H:%M}"
            text = re.sub(rf"(?m)^(## .*) {re.escape(NOTE_UNREAD)}[ \t]*$", lambda m: f"{m.group(1)} {stamp}", text)
            path.write_text(text, encoding="utf-8")
        print(f"읽음으로 바꿈: {len(notes)}개")
        return
    print("\n\n".join(notes) if notes else "안 읽은 총괄 메모 없음")


def cmd_knowhow(args: list[str]) -> None:
    """그룹 요령(작업반장 몫 노하우, ISSUE-018): 그룹을 주면 보이고(없으면 빈 틀), 안 주면 있는 것과 공통 KNOWHOW.md 경로."""
    if not args:
        d = knowhow_path("x").parent
        print(f"그룹 요령 폴더: {d}")
        for p in sorted(d.glob("*.md")) if d.is_dir() else []:
            print(f"- {p.stem}")
        print(f"도구 공통 요령: {Path(__file__).resolve().parent / 'KNOWHOW.md'}")
        return
    path = knowhow_path(args[0])
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(KNOWHOW_TEMPLATE.format(group=args[0]), encoding="utf-8")
        print(f"빈 그룹 요령을 만들었습니다: {path}")
    else:
        print(path.read_text(encoding="utf-8"))
        print(f"\n({path})")


def cmd_report(args: list[str]) -> None:
    """바퀴 보고: 그룹을 주면 새 보고 양식을 만들어 경로를 보이고, --last 면 마지막 보고를 보인다."""
    names = [a for a in args if not a.startswith("--")]
    if not names:
        sys.exit("그룹을 주세요: python foreman.py report 홈페이지 [--last]")
    group = names[0]
    if "--check" in args:
        p = latest_report(group)
        if not p:
            sys.exit(f"{group} 보고가 아직 없습니다")
        cmd_check(group, p)
        return
    if "--last" in args:
        p = latest_report(group)
        print(p.read_text(encoding="utf-8") + f"\n({p})" if p else f"{group} 보고가 아직 없습니다 ({reports_dir()})")
        return
    now = datetime.now()
    path = reports_dir() / f"{_BAD_NAME.sub('_', group)}-{now:%Y%m%d-%H%M}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        previous = latest_report(group)
        since = report_time(previous)
        sent_summary = ""
        try:
            sent_summary = report_sent_summary(group, since, call("GET", "/api/state"))
        except Exception:  # 매니저에 못 붙으면 보고를 만든 뒤 사람이 채울 수 있게 둔다
            pass
        template = REPORT_TEMPLATE.format(group=group, now=now)
        if "--answers" in args:
            template = template.replace("## 한 일\n", f"## 한 일\n{ANSWERS_ONLY}\n", 1)
        if sent_summary:
            template = template.replace("- 보냄: (작업자 — 요지)", sent_summary)
        path.write_text(template, encoding="utf-8")
    print(f"보고 양식: {path}\n칸을 채운 뒤 `report {group} --check` 로 점검(⚠ 가 없을 때까지 고침) → 선생님께 그룹별 한 줄 + 이 경로.")


# 보고 점검(ISSUE-032): 총괄이 메모로 하나하나 짚지 않아도, 바퀴 끝에 작업반장이 스스로 걸러 고치게.
_DEFER = re.compile(r"PC\s*(확인|실행)|직접 확인|보고만|응답.{0,8}멈|멈춘|멈춤 상태|다음 바퀴(에서|에)? ?확인|확인 필요")
_EXCUSE = re.compile(r"까닭|막힘|막혀|못 함|권한 없|선생님 몫|선생님께|사용량|풀림|초기화|일하는 중|답하는 중")
_HANDS = re.compile(r"손으로|실물|출력|만지|학생 화면|진짜 학생|막힘|막혀|못 함|권한")
_FAIL = re.compile(r"실패|안 됨|안됨|못 찾|못 엶|못 넣|오류|막힘")


def report_parts(text: str) -> dict[str, list[str]]:
    """보고 → {절 제목 앞 낱말들: 내용 줄(빈 '-'·'- [ ]' 뺌)}."""
    parts, cur = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].split(" (")[0].strip()
            parts[cur] = []
        elif cur and line.strip() not in ("", "-", "- [ ]") and not line.startswith(">"):
            parts[cur].append(line.rstrip())
    return parts


def report_time(path: Path | None) -> datetime | None:
    m = re.search(r"-(\d{8}-\d{4})\.md$", str(path or ""))
    return datetime.strptime(m.group(1), "%Y%m%d-%H%M") if m else None


def check_report(text: str, since: datetime | None, knowhow_mtime: datetime | None, common_mtime: datetime | None,
                 drafts: list[dict], unread: int = 0, prev_answers: list[str] | None = None,
                 recruits: list[dict] | None = None) -> list[str]:
    """보고에서 '작업반장이 할 수 있었던 일을 미룸'·'옮겼다고 했는데 안 옮김' 같은 것을 찾는다. ⚠ 줄 목록(없으면 통과)."""
    parts, out = report_parts(text), []

    class _P(dict):
        def get(self, sec, default=None):   # 절 제목 앞부분으로 찾음('배운 것 → 옮긴 곳' 등)
            return next((v for k, v in parts.items() if k.startswith(sec)), default)
    P = _P()
    if unread:
        out.append(f"⚠ 안 읽은 총괄 메모 {unread}개 — `inbox` 를 읽고 하고 `inbox --done`.")
    for sec in ("남은 일", "도구 문제"):
        for line in P.get(sec, []):
            if _DEFER.search(line) and not _EXCUSE.search(line):
                out.append(f"⚠ [{sec}] 작업반장이 이번 바퀴에 할 수 있는 일 같음(원칙 2) — 하고 '한 일'로 옮기거나, 못 한 까닭(막힘)을 그 줄에: {line.strip()[:90]}")
    for line in P.get("선생님 체크리스트", []):
        if not line.strip().startswith(("- 없음", "- [ ] 없음")) and not _HANDS.search(line):
            out.append(f"⚠ [체크리스트] 손으로만 되는 것인가?(원칙 3) 화면이면 `look`(학생 `--account 1427`), 명령이면 직접 돌리고 지우기: {line.strip()[:90]}")
    learned = " ".join(P.get("배운 것", []))
    if since:
        if "knowhow" in learned and not (knowhow_mtime and knowhow_mtime >= since):
            out.append("⚠ [배운 것] 그룹 요령에 옮겼다고 했는데 이번 바퀴에 `knowhow` 파일이 안 바뀜 — 실제로 고쳐 쓰기.")
        if "KNOWHOW" in learned and not (common_mtime and common_mtime >= since):
            out.append("⚠ [배운 것] KNOWHOW.md 에 옮겼다고 했는데 이번 바퀴에 안 바뀜 — 실제로 고쳐 쓰기(커밋).")
    tools = " ".join(P.get("도구 문제", []))
    if re.match(r"-?\s*없음", learned.strip() or "- 없음") and _FAIL.search(tools):
        out.append("⚠ [배운 것] '없음'인데 도구 문제에 실패가 있음 — 다음에 쓸 요령 한 줄을 그룹 요령·KNOWHOW 에.")
    judged = [d for d in drafts if d["why"].startswith("선생님 판단")]
    for line in P.get("선생님 판단", []):
        m = re.match(r"-\s*`?([^`:]+?)`?\s*:", line)
        name = m.group(1).strip() if m else ""
        # 줄 앞이 drafts 칸 이름(작업자)이거나, 그 낱말이 '선생님 판단' 칸 까닭에 있으면 맞음 —
        # 전에는 이름만 봐서 '- T101 D-10: …' 이 걸렸고, 작업반장이 까닭을 고치며 세 번 돌았음(12-15, ISSUE-049)
        if name and not line.strip().startswith("- 없음") and not any(
                d["title"].startswith(name) or name in d["why"] for d in judged):
            out.append(f"⚠ [선생님 판단] `{name}` 에 맞는 drafts 칸(까닭 '선생님 판단: …')이 없음 — `questions` 에 안 나와 "
                       f"선생님·총괄이 못 봄. drafts 에 그 칸을 만들거나, 보고 줄을 `- <작업자>: …` 로.")
    seen_recruits: set[tuple[str, str]] = set()
    for rec in recruits or []:
        steps = rec.get("steps") or {}
        marks = [v[0] for v in steps.values() if isinstance(v, (list, tuple)) and v]
        if any(m in ("👀", "✗") for m in marks):
            num = str(rec.get("number") or "").strip()
            grp = str(rec.get("group") or "").strip()
            if num and (num, grp) not in seen_recruits and not re.search(rf"(?<!\d){re.escape(num)}(?!\d)", text):
                seen_recruits.add((num, grp))
                out.append(f"⚠ recruit {num}({grp}) 👀/✗ 남음 — 보고 '선생님 할 일'이나 '남은 일'에 적을 것")
    if prev_answers:
        out.append("ℹ 지난 보고 '상위 답' — 각각 했으면 '한 일'에, 못 했으면 '남은 일'에 적었나 확인:")
        out += [f"   {a.strip()[:110]}" for a in prev_answers]
    return out


def unmarked_sent(drafts: list[dict]) -> list[str]:
    """승인 [x] 인데 '보냄' 줄이 없고 sent.log 에는 같은 글이 있는 칸 — drafts.md 를 통째로 다시 써서 보냄 표시가 지워진 것(ISSUE-037)."""
    return [f"⚠ [drafts] `{d['title']}` 는 sent.log 에 이미 보낸 글인데 '- 보냄:' 줄이 없음 — drafts.md 를 통째로 다시 써서 지운 듯. "
            f"sent.log 시각으로 `- 보냄:` 줄을 되살리고, 앞으로 drafts.md 는 칸 안 줄만 고친다."
            for d in drafts if d["approved"] and not d["sent"] and d["text"].strip()
            and _recently_sent(d["title"], d["text"], hours=24 * 7)]


def sent_since(since: datetime | None) -> dict[str, bool]:
    """sent.log 에서 since 이후(없으면 최근 3시간) 블록의 작업자 이름 → 성공 여부(한 번이라도 ✉ 성공이면 True, ISSUE-038)."""
    path = data_dir(SKILL) / "sent.log"
    if not path.is_file():
        return {}
    cutoff = since or (datetime.now() - timedelta(hours=3))
    out: dict[str, bool] = {}
    raw = path.read_text(encoding="utf-8", errors="replace").strip()
    for block in re.split(r"\n{2,}(?=\[\d{4}-\d\d-\d\d \d\d:\d\d\] )", raw):
        lines = block.lstrip().splitlines()
        if not lines:
            continue
        m = re.match(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d)\]\s+(.+)$", lines[0])
        if not m:
            continue
        try:
            ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if ts < cutoff:
            continue
        name = re.sub(rf"\s+(?:https?://\S+|{re.escape(NEW_CHAT)})\s*$", "", m.group(2)).strip()
        if not name:
            continue
        arrow = next((ln for ln in reversed(lines) if ln.startswith("→")), "")
        res = arrow[1:].strip() if arrow else ""
        ok = res.startswith("✉") and "보내지 못했습니다" not in res
        out[name] = out.get(name, False) or ok
    return out


def _split_commas(text: str) -> list[str]:
    """괄호 밖의 쉼표로만 나눈다('170(확인, 커밋), 171(계속)' 같은 항목 처리)."""
    items, cur, depth = [], [], 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        elif ch == "," and depth == 0:
            items.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    items.append("".join(cur))
    return items


def check_sent_claims(text: str, sent: dict[str, bool]) -> list[str]:
    """'한 일' 절의 '보냄:' 주장을 sent.log 결과(sent_since)와 대조한다(ISSUE-038)."""
    done = next((v for k, v in report_parts(text).items() if k.startswith("한 일")), [])
    out, seen = [], set()
    for line in done:
        m = re.match(r"^(?:-\s*)?보냄\s*:\s*(.*)$", line.strip())
        if not m:
            continue
        rhs = m.group(1).strip()
        if not rhs or rhs == "-" or rhs.startswith("없음"):
            continue
        for item in _split_commas(rhs):
            name = re.split(r"[(\u2014]", item, maxsplit=1)[0].strip().strip("`").strip()
            if not name or name == "없음" or name in seen:
                continue
            seen.add(name)
            if name not in sent:
                out.append(f"⚠ [보냄] `{name}` 을 보냈다고 적었는데 이번 바퀴 sent.log 에 없음 — "
                           f"`send` 로 보냈는지 확인하고, 안 갔으면 보내거나 보고를 고친다.")
            elif not sent[name]:
                out.append(f"⚠ [보냄] `{name}` 은 sent.log 에 보내기 실패·확인 못 함으로 남음 — "
                           f"채팅을 보고 '한 일'을 고친다.")
    return out


def cmd_check(group: str, path: Path) -> None:
    prev = [p for p in sorted(reports_dir().glob(_BAD_NAME.sub("_", group) + "-*.md")) if p != path]
    since = report_time(prev[-1]) if prev else None
    mt = lambda p: datetime.fromtimestamp(p.stat().st_mtime) if p.is_file() else None
    dp = drafts_path()
    notes = notes_path()
    text = path.read_text(encoding="utf-8")
    answers = report_parts(prev[-1].read_text(encoding="utf-8")).get("상위 답", []) if prev else []
    drafts = parse_drafts(dp.read_text(encoding="utf-8")) if dp.is_file() else []
    recruits: list[dict] = []
    try:
        import recruit as rc
        recruits = [r for r in rc.read_recruits(since) if r.get("group") == group]
    except Exception:  # noqa: BLE001 — 보조 정보라 실패해도 점검은 계속
        recruits = []
    found = check_report(text, since, mt(knowhow_path(group)),
                         mt(Path(__file__).resolve().parent / "KNOWHOW.md"), drafts,
                         len(unread_notes(notes.read_text(encoding="utf-8"))) if notes.is_file() else 0, answers,
                         recruits=recruits)
    found = check_sent_claims(text, sent_since(since)) + unmarked_sent(drafts) + found
    entries = sent_entries_since(since)
    state = None
    try:
        state = only_groups(call("GET", "/api/state"), [group])
    except Exception:  # ManagerOff 등 — sent.log 검사는 계속하고 idle 검사만 건너뜀
        state = None
    cards = {str(c.get("name")): g.get("name", "") for g in (state or {}).get("groups", [])
             for c in g.get("cards") or []}
    scoped_entries = [e for e in entries if not cards or cards.get(e["name"]) in (None, group)]
    for e in scoped_entries:
        if no_ask(e["text"]):
            found.append(f"⚠ [할 일 없는 글] {e['time']} {e['name']}: {short(e['text'], 60)} — 이런 글은 보내지 않는다(원칙 1·2)")
    readonly_count = sum(1 for e in scoped_entries if re.search(r"읽기\s*전용|읽기만|읽고만|수정하지\s*말|고치지\s*말|건드리지\s*말|파일·MR·댓글은 수정하지", e["text"]))
    if readonly_count:
        found.append(f"ℹ 이번 바퀴 읽기만 맡긴 글 {readonly_count}건")
    if state is None:
        found.append("ℹ 현황판에 못 붙어 노는 작업자 검사는 건너뜀")
    else:
        now = datetime.now()
        sent_now = {w: st for w, st in recent_sent(dp.read_text(encoding="utf-8") if dp.is_file() else "", now,
                                                    minutes=24 * 60).items()
                    if not since or (_sent_time(st, now) or now) >= since}
        try:
            _, seen = _json_file("wait_seen.json")
        except OSError as exc:
            print(f"⚠ 읽은 표시를 읽지 못했어요: {exc}")
            seen = {}
        try:
            _, spent = _json_file("wait_spent.json")
        except OSError as exc:
            print(f"⚠ 기다린 시간을 읽지 못했어요: {exc}")
            spent = {}
        found += round_followups(state, sent_now, seen, spent)
        idle = idle_section(state, _recent(state))
        group_idle = next((line for line in idle if line.startswith(f"### {group} — 놀고 있는 ")), "")
        assigned = assigned_count(scoped_entries)
        m = re.search(r"놀고 있는 (\d+):\s*(.*)", group_idle)
        # 맡길 일이 보이는데 쉬게 둔 때만 까닭을 묻는다. '답만' 바퀴는 새 일을 안 맡기는 것이 맞다(ISSUE-066)
        start = idle.index(group_idle) + 1 if group_idle else 0
        section = idle[start:next((i for i in range(start, len(idle)) if idle[i].startswith("### ")), len(idle))]
        has_work = any(ln.startswith(("- 맡길 일 ", "- 곁일", "- 올릴 만한 제안")) for ln in section)
        if m and assigned == 0 and has_work and ANSWERS_ONLY not in text:
            # 무조건 맡기라는 것은 아니다(선생님 12-15) — 보고에 「쉬게 둠: 이름 — 까닭」이 있으면 통과
            rest_lines = [ln for ln in text.splitlines() if "쉬게 둠" in ln]
            names = [re.match(r"[^\s(]+", x.strip()).group(0) for x in m.group(2).split(",") if x.strip()]
            unexplained = [n for n in names if not any(n in ln for ln in rest_lines)]
            if unexplained:
                found.append(f"⚠ [노는 작업자] 바퀴 끝에 쉬는 작업자 {', '.join(unexplained)} 인데 이번 바퀴 새로 맡긴 일 0건 — 적절한 「대기」나 올릴 수 있는 「제안」(작전판 '스스로 정해도 되는 것')이 있으면 맡기고, 쉬게 둘 까닭이 있으면 '남은 일'에 「쉬게 둠: 이름 — 까닭」(원칙 2, 선생님 12-15 '무조건은 아님')")
    warns = [x for x in found if x.startswith("⚠")]
    print(f"보고 점검: {path.name}")
    print("\n".join(found) if found else "")
    print(f"→ ⚠ {len(warns)}개 — 고치고 다시 `report {group} --check`." if warns else "→ ⚠ 없음, 통과. 선생님께 그룹별 한 줄 + 경로.")


DRAFTS_USAGE = (
    "사용법: python foreman.py drafts [--group 그룹] [--new] [작업자 …]\n"
    "       python foreman.py drafts <작업자> [--new] [--subject 글] [--why 글] [--new-why 글]\n"
    "                              [--text 글 | --text-file 경로 | --text -] [--file 경로] [--skill skills/이름] [--approve]\n"
    "  --help, -h         이 도움말만 표시(초안 파일·매니저를 읽거나 쓰지 않음)\n"
    "  --group 그룹       지정한 그룹에서 초안 칸을 찾음(여러 번 가능)\n"
    "  --new              새 대화로 맡길 초안 칸을 만듦\n"
    "  --subject 글       칸의 '- 제목:' 채우기(없으면 '- 승인:' 앞에 추가)\n"
    "  --why 글           칸의 '- 까닭:' 채우기\n"
    "  --new-why 글       칸의 '- 새 대화인 까닭:' 채우기\n"
    "  --text 글          보낼 글 채우기('-' 면 표준 입력을 UTF-8 로 읽음)\n"
    "  --text-file 경로   UTF-8 파일에서 보낼 글 읽기\n"
    "  --file 경로        '- 첨부:' 채우기(절대 경로, 여러 번 주면 '; '로 이음)\n"
    "  --skill skills/이름 '- 스킬:' 채우기 — send 가 글 맨 앞에 그 SKILL.md 를 먼저 읽으라는 한 줄을 붙임(`skills <그룹>` 으로 목록)\n"
    "  --approve          '- 승인: [x]' 표시('선생님 판단' 칸은 거절)\n"
    "       python foreman.py drafts --unsent                아직 안 보낸 칸 목록(번호·승인 여부)\n"
    "       python foreman.py drafts --drop <번호|작업자> [--why 글]  안 보낸 칸 하나 지우기(지운 글은 drafts-dropped.md 에)"
)


def _read_stdin_utf8() -> str:
    buf = getattr(sys.stdin, "buffer", None)
    return buf.read().decode("utf-8") if buf is not None else sys.stdin.read()


def _set_draft_field(section: str, name: str, value: str) -> str:
    pat = rf"^- {re.escape(name)}:[ \t]*.*$"
    if re.search(pat, section, re.M):
        return re.sub(pat, lambda _m: f"- {name}: {value}", section, count=1, flags=re.M)
    if re.search(r"^- 승인:", section, re.M):
        return re.sub(r"^(- 승인:)", lambda m: f"- {name}: {value}\n{m.group(1)}", section, count=1, flags=re.M)
    return section.rstrip("\n") + f"\n- {name}: {value}\n"


def _fill_draft_block(text: str, draft: dict, *, subject: str | None = None, why: str | None = None,
                      new_why: str | None = None, body: str | None = None, files: list[str] | None = None,
                      approve: bool = False, skill: str | None = None) -> str:
    start = draft["start"]
    nxt = _SECTION.search(text, start + 1)
    end = nxt.start() if nxt else len(text)
    section = text[start:end]
    if subject is not None:
        section = _set_draft_field(section, "제목", subject)
    if skill is not None:
        section = _set_draft_field(section, "스킬", skill)
    if new_why is not None:
        section = _set_draft_field(section, "새 대화인 까닭", new_why)
    if why is not None:
        section = _set_draft_field(section, "까닭", why)
    if files:
        section = _set_draft_field(section, "첨부", "; ".join(files))
    if approve:
        if re.search(r"^- 승인:.*$", section, re.M):
            section = re.sub(r"^- 승인:.*$", f"- 승인: {approved_mark()}", section, count=1, flags=re.M)
        else:
            section = _set_draft_field(section, "승인", approved_mark())
    if body is not None:
        fenced = f"```글\n{body or PLACEHOLDER}\n```"
        if _FENCE.search(section):
            section = _FENCE.sub(lambda _m: fenced, section, count=1)
        else:
            section = section.rstrip("\n") + "\n\n" + fenced + "\n"
    return text[:start] + section + text[end:]


APPROVED_HOURS = 3            # 이름 없는 send 는 이 안에 승인한 글(이번 바퀴)만 보낸다(ISSUE-065)
DECISION_HOURS = 24           # 선생님 결정 답은 사용량이 풀리기를 기다렸다 가기도 해 하루까지


def approved_mark(now: datetime | None = None) -> str:
    return f"[x] {now or datetime.now():%Y-%m-%d %H:%M}"


def stale_approval(draft: dict, now: datetime | None = None) -> str:
    """이름 없는 send 가 보내면 안 되는 까닭('' = 이번 바퀴에 승인한 글). 시각을 모르면 오래된 것으로 본다."""
    try:
        at = datetime.strptime(draft["approved_at"], "%Y-%m-%d %H:%M")
    except ValueError:
        return "언제 승인했는지 모름"
    hours = ((now or datetime.now()) - at).total_seconds() / 3600
    limit = DECISION_HOURS if is_decision_reply(draft) else APPROVED_HOURS
    return f"승인한 지 {hours:.0f}시간 지남" if hours > limit else ""


def unsent_drafts(text: str) -> list[dict]:
    return [d for d in parse_drafts(text) if not d["sent"]]


def unsent_lines(text: str) -> list[str]:
    """안 보낸 칸 목록. 번호는 --drop 에 쓴다(위에서부터 1)."""
    def mark(d: dict) -> str:
        if not d["approved"]:
            return "[승인 안 됨]"
        old = stale_approval(d)
        return f"[승인됨 · {old} — 이름을 불러야 보냄]" if old else "[승인됨 — 이름 없는 send 가 보냄]"
    return [f"{i}. {mark(d)} {d['title']} · "
            f"{short(d['subject'] or d['why'] or d['status_line'], 60)} — {short(d['text'], 60) or '(빈 칸)'}"
            for i, d in enumerate(unsent_drafts(text), 1)]


def drop_draft(text: str, which: str) -> tuple[str, str]:
    """안 보낸 칸 하나를 뺀 글과 뺀 칸. 이미 보낸 칸은 기록이라 못 지운다(ISSUE-063)."""
    rows = unsent_drafts(text)
    if which.isdigit() and 1 <= int(which) <= len(rows):
        hits = [rows[int(which) - 1]]
    else:
        hits = [d for d in rows if which in (d["title"], d["title"].split(" (")[0], d["key"])]
    if not hits:
        raise ValueError(f"안 보낸 칸이 없음: {which} — `drafts --unsent` 로 번호를 보세요(이미 보낸 칸은 못 지움)")
    if len(hits) > 1:
        raise ValueError(f"{which} 의 안 보낸 칸이 {len(hits)}개 — `drafts --unsent` 의 번호로 하나만 고르세요")
    start = hits[0]["start"]
    nxt = _SECTION.search(text, start + 1)
    end = nxt.start() if nxt else len(text)
    return text[:start] + text[end:], text[start:end]


def _drafts_tidy(args: list[str]) -> None:
    """--unsent · --drop: 매니저 없이 drafts.md 만 본다."""
    path = drafts_path()
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if "--drop" not in args:
        print("\n".join(unsent_lines(text)) or "안 보낸 칸 없음")
        return
    rest = args[args.index("--drop") + 1:]
    why = ""
    if "--why" in rest:
        i = rest.index("--why")
        why, rest = " ".join(rest[i + 1:i + 2]), rest[:i] + rest[i + 2:]
    if len(rest) != 1 or args.index("--drop"):
        sys.exit(f"--drop 뒤에 번호나 작업자 하나만 주세요.\n{DRAFTS_USAGE}")
    try:
        def _do_drop(current: str) -> tuple[str, str]:
            return drop_draft(current, rest[0])

        left, gone = update_drafts(_do_drop, path)
    except ValueError as exc:
        sys.exit(str(exc))
    with open(path.with_name("drafts-dropped.md"), "a", encoding="utf-8") as f:   # 되살릴 수 있게 먼저 남긴다
        f.write(f"<!-- 지움 {datetime.now():%Y-%m-%d %H:%M} {why} -->\n{gone.rstrip()}\n\n")
    print(f"지움: {gone.splitlines()[0][3:]}{' — ' + why if why else ''} (지운 글은 drafts-dropped.md)")
    print("\n".join(["남은 안 보낸 칸:", *unsent_lines(left)]) if unsent_drafts(left) else "안 보낸 칸 없음")


def cmd_drafts(args: list[str]) -> None:
    # Help and option errors must be handled before drafts.md or the manager is read.
    if "--help" in args or "-h" in args:
        print(DRAFTS_USAGE)
        return
    if "--drop" in args or "--unsent" in args:
        _drafts_tidy(args)
        return
    groups: list[str] = []
    names: list[str] = []
    new = False
    approve = False
    subject = why = new_why = text_arg = text_file = skill_arg = None
    files: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--new":
            new = True
            i += 1
        elif arg == "--approve":
            approve = True
            i += 1
        elif arg == "--group":
            if i + 1 >= len(args) or args[i + 1].startswith("-"):
                sys.exit(f"--group 뒤에 그룹 이름이 필요합니다.\n{DRAFTS_USAGE}")
            groups.append(args[i + 1])
            i += 2
        elif arg in ("--subject", "--why", "--new-why", "--text", "--text-file", "--file", "--skill"):
            if i + 1 >= len(args):
                sys.exit(f"{arg} 뒤에 값이 필요합니다.\n{DRAFTS_USAGE}")
            val = args[i + 1]
            if arg == "--subject":
                subject = val
            elif arg == "--why":
                why = val
            elif arg == "--new-why":
                new_why = val
            elif arg == "--text":
                text_arg = val
            elif arg == "--text-file":
                text_file = val
            elif arg == "--file":
                files.append(val)
            elif arg == "--skill":
                skill_arg = val
            i += 2
        elif arg.startswith("-"):
            sys.exit(f"알 수 없는 drafts 옵션: {arg}\n{DRAFTS_USAGE}")
        else:
            names.append(arg)
            i += 1
    if text_arg is not None and text_file is not None:
        sys.exit(f"--text 와 --text-file 은 함께 쓸 수 없습니다.\n{DRAFTS_USAGE}")
    has_fill = any(x is not None for x in (subject, why, new_why, text_arg, text_file, skill_arg)) or bool(files) or approve
    if skill_arg is not None and skill_ref_bad(skill_arg):
        sys.exit(skill_ref_bad(skill_arg))
    if has_fill and len(names) != 1:
        sys.exit(f"채우기 옵션은 작업자 이름 하나만 주세요.\n{DRAFTS_USAGE}")
    if new and not names:
        sys.exit("새 채팅 칸은 작업자 이름을 주세요: python foreman.py drafts 165 --new")
    body: str | None = None
    if text_arg == "-":
        body = _read_stdin_utf8().replace("\r\n", "\n").strip()
    elif text_arg is not None:
        body = text_arg.replace("\r\n", "\n").strip()
    elif text_file is not None:
        tf = Path(text_file)
        if not tf.is_file():
            sys.exit(f"글 파일을 못 찾음: {text_file}")
        body = tf.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    path = drafts_path()
    raw_state = call("GET", "/api/state")
    state = only_groups(raw_state, groups)
    if not has_fill:
        _, added = update_drafts(lambda cur: add_drafts(refresh_head(cur) if cur else "", state, names, new=new), path)
        print(f"초안 파일: {path}")
        print("더한 칸: " + (", ".join(added) if added else "없음(살펴볼 작업자의 칸이 이미 있음)"))
        return
    who = names[0]
    card = find_card(state, who)
    if not card:
        sys.exit(f"{who}: 현황판에서 못 찾음")
    target_url = NEW_CHAT if new else chat_of(card)[0]
    key = card.get("key") or ""

    def _same_worker_draft(d: dict) -> bool:
        if d["sent"] or d["url"] != target_url:
            return False
        if key and d["key"]:
            return d["key"] == key
        return d["title"] in (who, label(card), card.get("name"))

    def _apply_fill(cur: str) -> tuple[str, dict]:
        base = refresh_head(cur) if cur else ""
        matches = [d for d in parse_drafts(base) if _same_worker_draft(d)]
        if matches:
            text = base or DRAFTS_HEAD
            target = matches[-1]
        else:
            text, _ = add_drafts(base, state, [who], new=new)
            target = [d for d in parse_drafts(text) if _same_worker_draft(d)][-1]
        effective_why = why if why is not None else target["why"]
        if approve and effective_why.startswith("선생님 판단"):
            raise ValueError(f"{target['title']}: 까닭이 '선생님 판단' 인 칸은 --approve 할 수 없습니다 — "
                             f"선생님이 답하면 `python foreman.py judge {target['title']} --said \"선생님: 응\"`")
        text = _fill_draft_block(text, target, subject=subject, why=why, new_why=new_why,
                                 body=body, files=files or None, approve=approve, skill=skill_arg)
        updated = [d for d in parse_drafts(text) if _same_worker_draft(d)][-1]
        return text, updated

    try:
        _, updated = update_drafts(_apply_fill, path)
    except ValueError as exc:
        sys.exit(str(exc))
    dry_why = check_send(updated, mark_teacher(card), allow_closed=True, state=raw_state)
    print(f"초안 파일: {path}")
    if note := scene_note(updated["text"]):
        print(note)
    if dry_why:
        print(f"✋ {updated['title']}: 안 보냄 — {dry_why}")
    else:
        closed = not card.get("hwnd")
        print(f"(시험) {updated['title']}: {'창을 열고 ' if closed else ''}보낼 수 있음 — {short(updated['text'], 80)}")


def pending_questions(text: str) -> list[dict]:
    """선생님께 여쭐 칸: 까닭이 '선생님 판단' 이고 아직 승인·보냄이 없는 초안(ISSUE-012)."""
    return [d for d in parse_drafts(text) if d["why"].startswith("선생님 판단") and not d["approved"] and not d["sent"]]


def approve_draft(text: str, draft: dict, new_text: str = "", said: str = "") -> str:
    """그 칸을 '승인: [x]' 로(said 가 있으면 '근거' 줄도), new_text 가 있으면 보낼 글을 바꾼다."""
    start = draft["start"]
    nxt = _SECTION.search(text, start + 1)
    end = nxt.start() if nxt else len(text)
    approved = f"- 승인: {approved_mark()}" + (f"\n- 근거: {said.strip()}" if said.strip() else "")
    section = re.sub(r"^- 승인:.*$", lambda m: approved, text[start:end], count=1, flags=re.M)
    if new_text:
        section = _FENCE.sub(lambda m: "```글\n" + new_text.strip() + "\n```", section, count=1)
    return text[:start] + section + text[end:]


def cmd_questions(args: list[str]) -> None:
    """선생님께 대화로 여쭐 질문 — 번호·추천 글과, 답을 받으면 칠 명령."""
    path = drafts_path()
    qs = pending_questions(path.read_text(encoding="utf-8")) if path.is_file() else []
    if not qs:
        print("여쭐 것 없음")
        return
    print("선생님께 이대로 여쭙는다(대화창에 그대로 옮겨도 됨):\n")
    for i, d in enumerate(qs, 1):
        asked = judge_question(d["why"])
        print(f"{i}. {d['title']} — {asked}\n   보낼 글(추천): {short(d['text'], 200) or '(글 없음 — 선생님 말씀대로 써서 --text 로)'}\n")
    print("답을 받으면: '응'·'추천대로' → python foreman.py judge <작업자> --said \"선생님: 응\"")
    print("            고쳐서/다른 안 → python foreman.py judge <작업자> --said \"선생님: (하신 말)\" --text \"그 말씀대로 고친 글\"")
    print("            '안 돼'·'나중에' → 아무것도 안 보냄(그 칸 그대로)")


def cmd_judge(args: list[str]) -> None:
    """선생님이 대화로 답한 '선생님 판단' 칸 하나를 승인하고 그것만 보낸다(작전판 결정 기록에 저절로 쌓임)."""
    names = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--text", "--said"))]
    new_text = args[args.index("--text") + 1] if "--text" in args and args.index("--text") + 1 < len(args) else ""
    said = args[args.index("--said") + 1].strip() if "--said" in args and args.index("--said") + 1 < len(args) else ""
    if not names:
        sys.exit("작업자를 주세요: python foreman.py judge 165 --said \"선생님: 응\" [--text \"고친 글\"]")
    if not said:   # 누가 승인했는지 흐려서 총괄의 '추천'이 승인으로 읽힌 일(ISSUE-015)
        sys.exit("--said 로 근거를 적어 주세요 — 선생님이 하신 말 그대로(예: --said \"선생님: 응\") "
                 "또는 상위 답에 적힌 선생님 결정(예: --said \"상위 답 12-10 선생님 결정\"). 총괄의 '추천'은 근거가 아님 — 선생님께 여쭐 것")
    path = drafts_path()

    def _approve_question(cur: str) -> tuple[str, dict]:
        hit = [d for d in pending_questions(cur) if d["title"] == names[0]]
        if not hit:
            raise LookupError(f"{names[0]}: 여쭐 칸이 없습니다 — python foreman.py questions 로 확인")
        if not (new_text or hit[0]["text"]):
            raise ValueError(f"{names[0]}: 보낼 글이 비어 있습니다 — --text 로 선생님 말씀대로 써 주세요")
        return approve_draft(cur, hit[0], new_text, said), hit[0]

    try:
        update_drafts(_approve_question, path)
    except (LookupError, ValueError) as exc:
        sys.exit(str(exc))
    print(f"{names[0]}: 승인함(근거: {said})" + (" (글 고침)" if new_text else ""))
    cmd_send([names[0], "--judged"] + (["--dry-run"] if "--dry-run" in args else []))


_SENT_HEAD = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d)\] (.*)$", re.M)
SHORT_TEXT = 40   # '계속' 같은 짧은 글은 같은 글을 또 보낼 일이 있어 3시간만, 긴 지시는 7일 동안 같은 글을 막음

SEND_FLAGS = {"--dry-run", "--judged", "--resend"}
SEND_USAGE = "사용법: python foreman.py send [--dry-run] [--judged] [--resend] [작업자 …]\n" \
             "  --help, -h      이 도움말만 표시(전송하지 않음)\n" \
             "  --dry-run       실제 전송 없이 보낼 수 있는 초안만 확인\n" \
             "  --judged        선생님 판단 칸 중 승인된 초안도 전송\n" \
             "  --resend        sent.log 에 같은 글이 있어도 다시 전송"


def _recently_sent(title: str, text: str, hours: float | None = None) -> bool:
    """sent.log 에 같은 작업자·같은 글이 hours 안에 있나 — '확인 못 함'으로 보냄 표시가 안 남아도 다시 안 보내게(ISSUE-036).
    drafts.md 의 '보냄' 줄이 손 편집으로 지워져도 긴 글은 7일 동안 다시 안 나간다(ISSUE-037).
    한 기록은 '[시각] 이름 주소 / 글(빈 줄이 있을 수 있음) / → 결과' — 글 전체가 같아야 같은 글(ISSUE-041)."""
    path = data_dir(SKILL) / "sent.log"
    if not path.is_file():
        return False
    if hours is None:
        hours = 3 if len(text.strip()) < SHORT_TEXT else 24 * 7
    since = datetime.now() - timedelta(hours=hours)
    log = path.read_text(encoding="utf-8", errors="replace")
    heads = list(_SENT_HEAD.finditer(log))
    for i, m in enumerate(heads):
        head = m.group(2)
        if not head.startswith(title + " "):   # 이름에 빈칸이 있을 수 있음('Edge · 개인')
            continue
        url = head[len(title) + 1:].strip()
        if url and url != NEW_CHAT and not url.startswith("http"):   # 'Edge' 가 'Edge · 개인' 기록에 걸리지 않게
            continue
        body = log[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(log)]
        msg, arrow, _result = body.rpartition("\n→ ")
        # 매니저가 글을 넣기 전에 멈춤(ISSUE-108), 쓰시는 중이라 시작도 안 함(ISSUE-083) = 안 감
        if arrow and ("글은 안 넣음" in _result or "계속 사용 중이라 하지 않았습니다" in _result):
            continue
        if arrow and msg.strip() == text.strip():
            try:
                if datetime.strptime(m.group(1), "%Y-%m-%d %H:%M") >= since:
                    return True
            except ValueError:
                pass
    return False


def judge_question(why: str) -> str:
    """까닭 '선생님 판단: …'·'선생님 판단 — …'·'선생님 판단(…) — …' 에서 앞머리만 뗀 질문.
    전에는 첫 '-' 까지 뗐어서 'T101 D-10 입장 기준' 이 '10 입장 기준' 으로 보였음(12-15, ISSUE-049)."""
    return re.sub(r"^선생님 판단\s*(?:\([^)]*\))?\s*(?:[:：]|—|–|-\s)\s*", "", why or "")


def is_decision_reply(draft: dict) -> bool:
    """선생님 판단에 답하는 기존 대화 초안인가(ISSUE-053)."""
    return draft["why"].startswith("선생님 판단") and draft["url"] != NEW_CHAT


def _unlock_soon(card: dict, now: datetime | None = None) -> bool:
    """사용량 대기 풀림 시각까지 1시간 안이면 True(ISSUE-054)."""
    m = re.search(r"(내일 |\d\d/\d\d )?(\d\d):(\d\d)\s*(?:풀림|까지)", f"{card.get('kind_note') or ''} {card.get('pause') or ''}")
    if not m or (m.group(1) or "").strip().count("/"):   # 날짜가 적힌 것은 모레 뒤
        return False
    hh, mm = int(m.group(2)), int(m.group(3))
    if not (0 <= hh < 24 and 0 <= mm < 60):
        return False
    now = now or datetime.now()
    unlock = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if m.group(1) or unlock < now - timedelta(hours=12):
        unlock += timedelta(days=1)
    return -300 <= (unlock - now).total_seconds() <= 3600


def _print_send_block(d: dict, card: dict | None, why: str) -> None:
    print(f"✋ {d['title']}: 안 보냄 — {why}")
    if card and "사용량 대기" in why and (
        is_decision_reply(d) or (d["why"].startswith("선생님 결정") and d["url"] != NEW_CHAT)
    ):
        if _unlock_soon(card):
            print("→ 곧 풀림 — 기다려도 됨")
        else:
            who = card.get("name") or d["title"]
            print(f'→ 기다리지 않으려면 쉬는 작업자에게: python foreman.py drafts <이름> --new --new-why "이어받기: {who} 사용량 대기" --text-file … --approve')


def _mark_handover_source(text: str, state: dict, src_who: str, new_worker: str, handover_draft: dict) -> str:
    """이어받기 전송 뒤 원래 작업자의 승인된 미발송 '선생님 판단' 칸에 이어받음 표시를 남긴다(ISSUE-054)."""
    src_card = find_card(state, src_who)
    src_key = src_card.get("key") if src_card else ""
    src_names = {src_who} | ({src_card.get("name"), label(src_card)} if src_card else set())
    cands = [
        x for x in parse_drafts(text)
        if x["approved"] and not x["sent"] and x["why"].startswith("선생님 판단")
        and ((src_key and x["key"] == src_key) or x["title"] in src_names)
    ]
    if len(cands) > 1:
        h_ids = task_ids(" ".join(handover_draft.get(k, "") for k in ("subject", "text", "why", "new_why")))
        matched = [x for x in cands if task_ids(x["why"] + " " + x["text"]) & h_ids] if h_ids else []
        if matched:
            cands = matched
    note = f"이어받음 → {new_worker} ({datetime.now():%Y-%m-%d %H:%M})"
    for orig in sorted(cands, key=lambda x: x["start"], reverse=True):
        text = mark_sent(text, orig, note)
    return text


def cmd_send(args: list[str]) -> None:
    # send 는 외부 UI에 실제 글을 입력한다. 도움말/알 수 없는 옵션은
    # drafts 나 매니저를 읽기 전에 거부해 오타가 전체 승인 초안 전송으로
    # 해석되지 않게 한다(ISSUE-040).
    if "--help" in args or "-h" in args:
        print(SEND_USAGE)
        return
    unknown = [a for a in args if a.startswith("-") and a not in SEND_FLAGS]
    if unknown:
        sys.exit(f"알 수 없는 send 옵션: {', '.join(unknown)}\n{SEND_USAGE}")
    dry = "--dry-run" in args
    only = [a for a in args if not a.startswith("--")]   # 이름을 주면 그 칸만
    path = drafts_path()
    if not path.is_file():
        sys.exit("초안 파일이 없습니다 — python foreman.py drafts 먼저")
    text = path.read_text(encoding="utf-8")
    all_drafts = parse_drafts(text)
    if only:
        matched = {}
        for who in only:
            exact = [d for d in all_drafts if d["title"].casefold() == who.casefold()]
            if not exact:
                head = _name_head(who)
                exact = [d for d in all_drafts if head and _name_head(d["title"]) == head]
            names = list(dict.fromkeys(d["title"] for d in exact))
            if len(names) > 1:
                print(f"✋ {who}: 여러 칸이 맞아 보내지 않음 — " + ", ".join(names))
                continue
            if exact:
                matched[exact[0]["title"]] = exact[0]
            else:
                near = [d["title"] for d in all_drafts if who.casefold() in d["title"].casefold()
                        or _name_head(who) in _name_head(d["title"])]
                print(f"✋ {who}: 칸을 못 찾음" + (" — 비슷한 칸: " + ", ".join(near[:8]) if near else ""))
        selected = set(matched)
        todo = [d for d in all_drafts if d["title"] in selected and d["approved"] and not d["sent"]]
    else:
        todo = [d for d in all_drafts if d["approved"] and not d["sent"]]
    if not todo:
        print("보낼 것 없음(승인 [x] 이고 '보냄' 줄이 없는 초안이 없음)")
        return
    state = call("GET", "/api/state")
    # 선생님 답을 기존 대화로 먼저 전달한다. 이후 새 대화 초안은 다음 send 호출로 넘긴다.
    priority = sorted(todo, key=lambda d: (not is_decision_reply(d), -d["start"]))
    decision_by_worker = {}
    for d in todo:
        if is_decision_reply(d):
            decision_by_worker.setdefault(d["key"] or d["title"], d)
    seen_cards = set()   # 한 번에 작업자마다 하나만(ISSUE-036)
    for queued in priority:
        # 앞쪽 초안을 먼저 보내도 보냄 표시 삽입으로 뒤쪽 칸의 위치가 바뀌므로 매번 최신 파일에서 다시 찾는다.
        # 같은 제목·글이 여럿이면 안 보낸 칸을 먼저 고르고, 건너뛸 때는 늘 까닭을 찍는다(ISSUE-070).
        if path.is_file():
            text = path.read_text(encoding="utf-8")
        d = pick_matching_draft(parse_drafts(text), queued)
        if not d:
            print(f"⏭ {queued['title']}: 건너뜀 — drafts.md 에서 초안을 못 찾음(중간에 지워졌거나 바뀜)")
            continue
        if d["sent"]:
            print(f"⏭ {d['title']}: 건너뜀 — 이미 보낸 칸({d['sent_at'] or '시각 모름'})")
            continue
        if not d["approved"]:   # 앞 칸을 보내는 동안 푼 승인은 따른다(ISSUE-079)
            print(f"✋ {d['title']}: 안 보냄 — 그사이 승인 [x] 가 풀림. 보내려면 다시 승인하고 send")
            continue
        old = "" if only else stale_approval(d)
        if old:   # 끝난 일의 옛 승인 글이 이름 없는 send 에 딸려 나가지 않게(ISSUE-065)
            print(f"✋ {d['title']}: 안 보냄 — {old}. 아직 필요한 일이면 send \"{d['title']}\", 끝난 일이면 drafts --drop \"{d['title']}\"")
            continue
        judged = "--judged" in args
        card = find_card(state, d["key"] or d["title"])
        if not judged:
            mark_teacher(card)
        pending_decision = decision_by_worker.get(d["key"] or d["title"])
        if d["url"] == NEW_CHAT and pending_decision:
            ids = sorted(task_ids(pending_decision["why"] + " " + pending_decision["text"]))
            first = f"{ids[0]} 결정 먼저" if ids else "결정 답 먼저"
            print(f"✋ {d['title']}: 안 보냄 — {first} (결정 답을 기존 대화로 먼저 보내고, 그다음 새 대화를 맡기세요)")
            continue
        if card and card.get("key") in seen_cards:
            print(f"✋ {d['title']}: 안 보냄 — 같은 작업자에게 보낼 초안이 이번에 이미 하나 있음(맨 아래 것만). 남은 칸은 지우거나 다음에")
            continue
        if "--resend" not in args and (_recently_sent(d["title"], outgoing_text(d)) or _recently_sent(d["title"], d["text"])):
            print(f"✋ {d['title']}: 안 보냄 — 같은 글을 이미 보냈음(sent.log, 짧은 글 3시간·긴 글 7일 — 확인 못 했어도 갔을 수 있음). 채팅을 보고 정말 안 갔으면 --resend")
            if card:
                seen_cards.add(card.get("key"))   # 옛 초안이 대신 나가지 않게(ISSUE-041)
            continue
        why = check_send(d, card, judged=judged, allow_closed=True, state=state)
        if (why.startswith("대화가 초안 때와 다름") and d["url"].startswith("https://claude.ai/chat/") and not dry
                and card and card.get("status") not in ("답하는 중", "보낸 뒤 대기")):   # 다른 대화에서 일하는 중이면 안 옮김
            # 열린 창이 다른 대화를 보고 있으면 초안의 대화로 옮겨 보낸다 — 화면 조작(컴퓨터 유스)으로 옮기지 않게(ISSUE-052)
            moved, mwhy = open_card(card, d["url"], title=draft_chat_title(d))
            card = moved or card
            why = mwhy or check_send(d, card, judged=judged, allow_closed=True, state=state)
            state = call("GET", "/api/state")
        if why:
            _print_send_block(d, card, why)
            continue
        closed = not card.get("hwnd")
        if dry:
            seen_cards.add(card.get("key"))   # 시험도 실제처럼 작업자마다 하나
            if note := scene_note(d["text"]):
                print(note)
            print(f"(시험) {d['title']}: {'창을 열고 ' if closed else ''}보낼 수 있음 — {short(d['text'], 80)}")
            continue
        new = d["url"] == NEW_CHAT
        if closed:   # 닫힌 작업자도 열고 보낸다 — 닫혔다고 건너뛰지 않게(ISSUE-027)
            card, why = open_card(card, "" if new else d["url"], goto=not new, title=draft_chat_title(d))
            why = why or (check_send(d, card if judged else mark_teacher(card), judged=judged, state=state) if card else "")
            if not card or why:
                _print_send_block(d, card, why)
                continue
            state = call("GET", "/api/state")
        seen_cards.add(card.get("key"))
        if note := scene_note(d["text"]):
            print(note)
        seq0 = max([n.get("seq", 0) for n in state.get("log", [])] or [0])
        if new:   # 그룹 프로젝트에 새 대화를 열어 첫 메시지(매니저 run_assign, ISSUE-029)
            call("POST", "/api/action", {"action": "new_chat", "key": card["key"], "hwnd": card["hwnd"],
                                         "text": outgoing_text(d), "title": d.get("subject", "")} | ({"files": d["files"]} if d.get("files") else {}))
        else:
            call("POST", "/api/action", {"action": "reply", "key": card["key"], "hwnd": card["hwnd"],
                                         "url": d["url"], "text": outgoing_text(d)} | ({"files": d["files"]} if d.get("files") else {}))
        # 매니저는 손을 뗄 때까지 최대 60초 기다린 뒤 보낸다 — 그보다 짧게 기다리면 보낸 것을 '확인 못 함'으로 보고
        # 다시 보내 두 번 갈 수 있다(ISSUE-021). 입력 시간까지 넉넉히(새 대화는 프로젝트를 찾아가니 더).
        result = wait_result(int(card["hwnd"]), seq0, (180 if new else 100) + 60 * bool(d.get("files")))   # 첨부 올리기 몫
        if new and "첫 메시지를 보냈습니다" in result:
            result = "✉ " + result
        with open(data_dir(SKILL) / "sent.log", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M}] {d['title']} {d['url']}\n{outgoing_text(d)}\n→ {result}\n\n")
        waiting = result.startswith("⏳")   # 매니저가 맡아 둠 — 보낸 것으로 적고, 결과는 settle_waiting 이 고쳐 적는다(ISSUE-068)
        if not waiting and (not result.startswith("✉") or "보내지 못했습니다" in result):   # 전송 미확인·실패 시 '- 보냄:'·결정 기록을 남기지 않아 재전송 가능(ISSUE-019)
            if "글은 안 넣음" in result:   # 화면 조작 실패 — 계정 문제로 보고 다른 작업자로 돌리지 말 것(12-15 164, ISSUE-108)
                print(f"⚠ {d['title']}: {result} — 그 작업자에게 아무것도 안 감. '로그인 화면'이라는 말이 없으면 로그인 문제 아님: "
                      f"1분 뒤 같은 초안으로 다시 send {d['title']}")
                continue
            print(f"⚠ {d['title']}: {result} (보냄 표시·결정 기록 보류 — 채팅 확인 후 재전송 가능)")
            continue
        note = f"{datetime.now():%m-%d %H:%M} — {result}"
        src_who = handover_source(d.get("new_why", "")) if new else ""

        def _mark_latest(cur: str) -> tuple[str, bool]:
            # 기다리는 동안 다른 명령이 적은 칸을 덮어쓰지 않도록 쓰기 직전에 최신 파일을 다시 읽고 내 칸만 고친다(ISSUE-070 ①).
            fresh = pick_matching_draft(parse_drafts(cur), d, prefer_unsent=True)
            if not fresh or fresh["sent"]:
                return cur, False
            nxt = mark_sent(cur, fresh, note)
            if src_who:
                nxt = _mark_handover_source(nxt, state, src_who, card.get("name") or fresh["title"], fresh)
            return nxt, True

        text, marked = update_drafts(_mark_latest, path)
        if not marked:
            print(f"⏭ {d['title']}: 보냄 줄을 적지 않음 — 기다리는 사이 같은 칸이 지워졌거나 이미 보냄으로 바뀜")
        task_number = _shared_work_number(d)
        hint = _work_done_hint(d["title"], task_number) if task_number else ""
        print(f"⏳ {d['title']}: {result[2:]}. 다시 보내지 않는다 — 갔는지는 다음 명령(wait·brief 등)이 저절로 적음" if waiting
              else f"✉ {d['title']}: {result}")
        if hint:
            print(hint)
        if src_who and not waiting:
            source_card = find_card(state, src_who)
            handover_number = _shared_work_number(d, source_card)
            if handover_number and not (source_card or {}).get("work_closed"):
                _auto_done_handover(src_who, handover_number, d["title"])
        if d["why"].startswith("선생님 판단") and card.get("group"):   # 승인해 보낸 판단은 그 그룹 작전판에 쌓음(ISSUE-004)
            plan = read_plan(card["group"])
            if plan:
                asked = judge_question(d["why"])   # f-string 밖에서 — 3.11 은 식 안 \ 금지
                line = f"- {datetime.now():%m-%d} {d['title']}: {short(asked, 120)} → 답: {short(d['text'], 120)}" + (f" (근거: {d['said']})" if d.get("said") else "")
                plan_path(card["group"]).write_text(note_decision(plan, line), encoding="utf-8")
                print(f"  📋 {card['group']} 작전판 결정 기록에 더함")


# ---------- wait: 보낸 뒤 답을 기다렸다가 다시 (ISSUE-028) ----------

BUSY_STATUS = ("답하는 중", "보낸 뒤 대기")
WAIT_POLL = 20          # 매니저가 20초마다 창을 읽는다
WAIT_SETTLE = 90        # 보낸 직후엔 아직 '끝남'으로 보일 수 있어, 바쁜 걸 한 번도 못 봤으면 이만큼은 기다림
SENT_WINDOW_MIN = 180   # 이 안에 보낸 것만 '이번 바퀴'로 본다
WAIT_ROUND_MIN = 30     # 바퀴를 끝내기 전에 일하는 작업자를 이만큼까지 기다린다(선생님 12-15 '가', ISSUE-051)


def _json_file(name: str) -> tuple[Path, dict]:
    path = data_dir(SKILL) / name
    end = time.monotonic() + 3
    while True:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return path, {}
        except ValueError:
            if time.monotonic() < end:
                time.sleep(0.005 + (time.monotonic() % 0.02))
                continue
            broken = path.with_name(f"{path.name}.broken-{time.strftime('%Y%m%d-%H%M%S')}")
            try:
                os.replace(path, broken)
            except OSError as exc:
                raise OSError(f"{name} 보존 실패") from exc
            return path, {}
        except OSError as exc:
            if time.monotonic() >= end:
                raise OSError(f"{name} 읽기 실패") from exc
            time.sleep(0.005 + (time.monotonic() % 0.02))
            continue
        if isinstance(value, dict):
            return path, value
        broken = path.with_name(f"{path.name}.broken-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            os.replace(path, broken)
        except OSError as exc:
            raise OSError(f"{name} 보존 실패") from exc
        return path, {}


def _locked_json(name: str, update=None) -> dict:
    try:
        import msvcrt
    except ImportError:
        msvcrt = None
    path = data_dir(SKILL) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    with lock_path.open("a+b") as lock:
        end = time.monotonic() + 3
        while True:
            try:
                lock.seek(0, os.SEEK_END)
                if lock.tell() == 0:
                    lock.write(b"0"); lock.flush()
                lock.seek(0)
                if msvcrt:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.monotonic() >= end:
                    raise OSError(f"{name} 잠금 실패") from exc
                time.sleep(0.01 + (time.monotonic() % 0.02))
        try:
            _, data = _json_file(name)
            if update is None:
                return data
            before = json.dumps(data, ensure_ascii=False, sort_keys=True)
            update(data)
            if json.dumps(data, ensure_ascii=False, sort_keys=True) == before:
                return data
            fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
            tmp = Path(temp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(data, ensure_ascii=False, indent=1))
                end = time.monotonic() + 3
                while True:
                    try:
                        os.replace(tmp, path); break
                    except PermissionError:
                        if time.monotonic() >= end:
                            raise
                        time.sleep(0.01 + (time.monotonic() % 0.02))
            finally:
                tmp.unlink(missing_ok=True)
            return data
        finally:
            lock.seek(0)
            if msvcrt:
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def mark_seen(who: str, stamp: str) -> None:
    """이번 바퀴에 보낸 작업자의 답을 읽었다고 적음(wait 가 끝난 것을 알렸거나 chat 으로 읽음)."""
    def update(seen):
        if seen.get(who) != stamp:
            seen[who] = stamp
    try:
        _locked_json("wait_seen.json", update)
    except OSError as exc:
        print(f"⚠ 읽은 표시를 저장하지 못했어요: {exc}")


def add_waited(who: str, stamp: str, minutes: float) -> None:
    """이번 보냄(stamp)을 두고 그 작업자를 기다린 시간을 더함 — wait --max 1 을 여러 번 해도 합쳐 셈."""
    def update(spent):
        row = spent.get(who) if (spent.get(who) or {}).get("stamp") == stamp else {"stamp": stamp, "min": 0.0}
        row["min"] = round(row["min"] + minutes, 1)
        spent[who] = row
    try:
        _locked_json("wait_spent.json", update)
    except OSError as exc:
        print(f"⚠ 기다린 시간을 저장하지 못했어요: {exc}")


def round_followups(state: dict, sent: dict[str, str], seen: dict, spent: dict) -> list[str]:
    """바퀴 끝 점검(ISSUE-051): 이번 바퀴에 맡긴 작업자 가운데 ① 아직 일하는데 WAIT_ROUND_MIN 분을 안 기다림
    ② 답을 끝냈는데 wait·chat 으로 안 읽음. 사용량 대기로 멈춘 작업자는 뺌(기다려도 안 끝남)."""
    out = []
    for who, stamp in sent.items():
        c = find_card(state, who)
        if not c:
            continue
        name = c.get("name") or who
        waited = (spent.get(who) or {}).get("min", 0.0) if (spent.get(who) or {}).get("stamp") == stamp else 0.0
        if is_busy(c):
            if waited < WAIT_ROUND_MIN:
                out.append(f"⚠ [기다림] {name} 이(가) 아직 일하는 중(이번 보냄 {stamp} 뒤 {waited:g}분 기다림) — 끝내기 전에 "
                           f"`wait {name} --max {WAIT_ROUND_MIN - waited:g}`(기다리는 동안 사용량은 거의 안 듦). "
                           f"{WAIT_ROUND_MIN}분을 채워도 일하면 '남은 일'에 '일하는 중'으로 적고 끝")
        elif kind_of(c) in ("done", "ask") and c.get("hwnd") and seen.get(who) != stamp:
            out.append(f"⚠ [결과 안 봄] {name} 이(가) 답을 끝냈는데 이번 바퀴에 안 읽음 — `chat {name}` 으로 읽고 다음 일·답"
                       "(막혔으면 네가 PC 에서 할 수 있는 일인지 먼저, 원칙 2)")
    return out


def is_busy(c: dict | None) -> bool:
    return bool(c and c.get("hwnd")) and (c.get("status") in BUSY_STATUS or kind_of(c) == "run")


def _sent_time(stamp: str, now: datetime) -> datetime | None:
    m = re.match(r"(\d\d)-(\d\d) (\d\d):(\d\d)", stamp or "")
    if not m:
        return None
    t = datetime(now.year, *(int(x) for x in m.groups()))
    return t.replace(year=now.year - 1) if t > now + timedelta(days=1) else t


def recent_sent(text: str, now: datetime, minutes: int = SENT_WINDOW_MIN) -> dict[str, str]:
    """drafts.md 에서 최근에 보낸 작업자 → 마지막으로 보낸 시각('12-11 17:08')."""
    out: dict[str, tuple[datetime, str]] = {}
    for d in parse_drafts(text):
        t = _sent_time(d.get("sent_at", ""), now)
        who = d["key"] or d["title"]
        if t and now - t <= timedelta(minutes=minutes) and (who not in out or t > out[who][0]):
            out[who] = (t, d["sent_at"])
    return {who: stamp for who, (_, stamp) in out.items()}


def wait_targets(sent: dict[str, str], seen: dict[str, str]) -> list[str]:
    """기다릴 작업자: 최근에 보냈고, 그 뒤로 '끝남'을 이미 알린 적이 없는 것(같은 답을 두 번 안 알리게)."""
    return [who for who, stamp in sent.items() if seen.get(who) != stamp]


def finished_line(c: dict) -> str:
    _, icon, title = KIND.get(kind_of(c), (9, "•", ""))
    note = format_kind_note(c)
    if not c.get("hwnd"):
        return f"- {icon} {label(c)} (닫힘) — {note or '창이 닫힘(사용량 대기로 자동 닫기일 수 있음)'}"
    last = short(c.get("last") or "", 160)
    return f"- {icon} {label(c)} — {note or title} · 「{c.get('chat_title') or ''}」" + (f"\n  끝: {last}" if last else "")


def _head(status: str) -> str:
    return (status or "").split()[0] if (status or "").split() else ""


def _idle_name(c: dict) -> str:
    tag = str(card_role(c).get("tag") or "").strip()
    base = f"{label(c)} {tag}" if tag else label(c)
    suffix = ("(풀림 — 멈춘 일이 끝났으면 새 대화, 아니면 이어서)" if kind_of(c) == "stopped"
              else "" if c.get("hwnd") else "(닫힘)")
    return base + suffix


EYE_WORDS = (
    "디자인", "모양", "색깔", "색상", "화면 배치", "고르기", "골라", "안 두",
    "시안", "로그인", "허용", "권한", "실기기", "태블릿", "직접 보", "선생님과",
)


def eye_word_hits(text: str) -> list[str]:
    """글에 '선생님과 같이 볼 일(👀)' 성격의 낱말이 있으면 걸린 낱말을 돌려준다(대소문자·띄어쓰기 차이 허용)."""
    raw = (text or "").lower()
    compact = re.sub(r"\s+", "", raw)
    return [w for w in EYE_WORDS if w.lower() in raw or re.sub(r"\s+", "", w.lower()) in compact]


def _idle_topic_hint(text: str, pool: list[dict]) -> str:
    """일 글(text)에 topics 낱말이 가장 많이 겹치는 놀고 있는 계정 하나를 골라 추천 꼬리를 만든다. 주 담당이 없으면 예비(backup)."""
    low = (text or "").lower()
    for field, word in (("topics", "전문"), ("backup", "예비")):
        best_c, best_hits = None, []
        for c in pool:
            topics = [str(t).strip() for t in (card_role(c).get(field) or []) if str(t).strip()]
            hits = [t for t in topics if t.lower() in low]
            if len(hits) > len(best_hits):
                best_c, best_hits = c, hits
        if best_c:
            return f" → {label(best_c)}({word}: {', '.join(best_hits)})"
    return ""


def idle_section(state: dict, recent: dict[str, str] | None = None) -> list[str]:
    """그룹마다 놀고 있는 작업자(사용량 대기 아님·일하는 중 아님·질문 아님)와 맡길 만한 일(ISSUE-029).
    맡길 일 = 작업표에서 아무도 안 맡은 '대기'(👀 제외), 곁일 = 아무도 안 맡은 '검토'. 순서·막힘 판단은 작업반장이 작전판대로.
    recent(이름 → 까닭): 마지막 활동이 5시간 안인 계정 — 선생님이 시킨 일이 있거나 한도가 덜 참, 놀고 있음에서 뺌(ISSUE-043·044)."""
    out = []
    recent = recent or {}
    for g in state.get("groups") or []:
        if not plan_path(g.get("name", "")).is_file():   # 작전판 없는 그룹(미분류·선생님이 직접 쓰는 계정)은 맡기지 않음
            continue
        # 멈췄다가 사용량이 다시 찬 계정(⏸ '풀림 — 열고 이어서')도 노는 계정 — 전엔 빠져 12-15 166 이 1시간 넘게 놂(ISSUE-050)
        free = [c for c in g.get("cards") or [] if not is_busy(c) and not open_blocker(c) and (
                kind_of({**c, "group": g.get("name")}) in ("done", "idle")
                or (kind_of(c) == "stopped" and not c.get("pause")))]
        held = [c for c in free if str(c.get("name")) in recent]
        free = [c for c in free if c not in held]
        if held:
            out.append(f"### {g.get('name', '')} — 5시간 안에 활동해 뺀 {len(held)}: "
                       + ", ".join(f"{label(c)}({short(recent[str(c.get('name'))], 60)})" for c in held))
        rows = (g.get("board") or {}).get("open") or []
        todo = [r for r in rows if _head(r.get("status", "")) == "대기" and not r.get("worker") and "👀" not in (r.get("text") or "")]
        if not free:
            if todo:
                out.append(f"- 빈 계정 없음, 대기 {len(todo)} — 미분류 데려오기: python foreman.py recruit {g.get('name', '')} --dry-run")
            continue
        side = [r for r in rows if _head(r.get("status", "")) == "검토" and not r.get("worker") and "👀" not in (r.get("text") or "")]
        together = [r for r in rows if "👀" in (r.get("text") or "") and not r.get("worker")]
        reviewers = [c for c in free if (card_role(c).get("role") or "") == "검토·합치기"]
        todo_pool = [c for c in free if not (side and (card_role(c).get("role") or "") == "검토·합치기")]
        out.append(f"### {g.get('name', '')} — 놀고 있는 {len(free)}: " + ", ".join(_idle_name(c) for c in free))
        for r in todo[:5]:
            r_text = r.get("text", "")
            hint = _idle_topic_hint(r_text, todo_pool)
            eye = eye_word_hits(r_text) if "🤖" not in r_text else []
            eye_hint = f" · 👀 같아 보임({', '.join(eye)}) — 함께 볼 일이면 TASKS 줄에 👀" if eye else ""
            out.append(f"- 맡길 일 {r.get('id', '')} [{r.get('status', '')}] {short(r_text, 100)}{hint}{eye_hint}")
        for r in side[:3]:
            rev_hint = f" → 🔍 {label(reviewers[0])}" if reviewers else ""
            out.append(f"- 곁일(검토) {r.get('id', '')} {short(r.get('text', ''), 100)}{rev_hint}")
        for r in together[:5]:
            out.append(f"- 👀 선생님과 같이 볼 일 {r.get('id', '')} {short(r.get('text', ''), 100)}")
        if together:
            out.append("  ↳ 혼자 맡기지 말고 준비(읽을 문서·안)만 해 두어 '선생님 할 일'에 올릴 것(ISSUE-057)")
        props = [r for r in rows if _head(r.get("status", "")) == "제안" and not r.get("worker") and "👀" not in (r.get("text") or "")]
        for r in ([] if todo else props[:3]):
            out.append(f"- 올릴 만한 제안 {r.get('id', '')} {short(r.get('text', ''), 100)}")
        if not (todo or side):
            n = ((g.get("board") or {}).get("counts") or {}).get("제안", 0)
            out.append("- 맡길 일이 없음 — 쉬게 두면 된다(까닭은 안 적어도 됨, ISSUE-066)"
                       + (f". 「제안」 {n}건 가운데 작전판 '스스로 정해도 되는 것'에 맞는 것이 있으면 「대기」로 올려 맡겨도 된다" if n else ""))
    return out


def _recent(state: dict) -> dict[str, str]:
    """5시간 안 활동 계정(handoff.recent_activity_names)과 선생님이 직접 쓰시는 창 — 매니저 파일을 못 읽으면 빈 것으로(idle 은 계속 돈다)."""
    out: dict[str, str] = {}
    try:
        import handoff
        out = handoff.recent_activity_names(state)
    except Exception as exc:   # noqa: BLE001 — 보조 정보라 실패해도 idle 은 보여 준다
        print(f"(5시간 기준 확인 못 함: {short(str(exc), 80)})")
    for c in cards(state):   # 손으로 치신 대화는 매니저 기록에 없다(ISSUE-066)
        if (mark_teacher(c) or {}).get("teacher"):
            out[str(c.get("name"))] = f"🧑‍🏫 선생님이 직접 쓰심 {c['teacher']}"
    return out


def _handoff(name: str):
    def run(args: list[str]) -> None:
        import handoff
        getattr(handoff, "cmd_" + name)(args)
    return run


def _recruit(args: list[str]) -> None:
    import recruit
    recruit.cmd_recruit(args)


def cmd_idle(args: list[str]) -> None:
    """놀고 있는 작업자와 맡길 만한 일 — 새 대화로 맡기려면 drafts <이름> --new → 글 → send(ISSUE-029)."""
    groups, _ = group_args(args)
    state = only_groups(call("GET", "/api/state"), groups)
    lines = idle_section(state, _recent(state))
    print("## 놀고 있는 작업자 — 사용량이 남았는데 쉬는 계정(토큰이 그냥 다시 차는 중)\n" + "\n".join(lines)
          + "\n\n맡기기: 앞 대화 맥락을 쓰는 후속이면 python foreman.py drafts <이름>(그 대화에 이어서), "
            "다른 일이면 drafts <이름> --new('새 대화인 까닭' 채움) → 글(일 하나, 끝에 [상태] 줄 부탁) → 승인 → send"
          if lines else "놀고 있는 작업자 없음 — 모두 일하는 중이거나 사용량 대기")


def cmd_wait(args: list[str]) -> None:
    """보낸 작업자 중 하나라도 답을 끝낼 때까지(최대 --max 분) 기다렸다가, 끝난 것과 아직 일하는 것을 보인다."""
    groups, rest = group_args(args)
    mx = float(rest[rest.index("--max") + 1]) if "--max" in rest and rest.index("--max") + 1 < len(rest) else 15.0
    names = [a for i, a in enumerate(rest) if not a.startswith("--") and (i == 0 or rest[i - 1] != "--max")]
    try:
        seen = _locked_json("wait_seen.json")
    except OSError as exc:
        print(f"⚠ 읽은 표시를 읽지 못했어요: {exc}")
        seen = {}
    sent = recent_sent(drafts_path().read_text(encoding="utf-8") if drafts_path().is_file() else "", datetime.now())
    who_list = names or wait_targets(sent, seen)
    state = only_groups(call("GET", "/api/state"), groups)
    targets = {w: find_card(state, w) for w in who_list}
    targets = {w: c for w, c in targets.items() if c}
    if not targets:
        print("기다릴 작업자 없음 — 이번 바퀴에 보내고 아직 안 살펴본 작업자가 없습니다. 바퀴 보고(report)로 마무리.")
        return
    print(f"기다림: {', '.join(label(c) for c in targets.values())} — 하나라도 끝나면 알림(최대 {mx:g}분)")
    start = time.time()
    seen_busy = {w: is_busy(c) for w, c in targets.items()}
    unsent = settle_waiting(state)   # 아직 매니저가 들고 있는 글 — 앞 대화의 답을 '끝남'으로 보지 않게(ISSUE-068)
    last_git_check: dict[str, tuple[float, bool | None]] = {}
    stuck_notes: dict[str, str] = {}
    blocked_notes: dict[str, str] = {}   # 로그인 풀림·사람 확인처럼 매니저가 까닭까지 아는 막힘 — 못 가리는 '멈춤' 과 다름
    still_notes: dict[str, str] = {}

    def _classify_stuck(cur_state: dict) -> dict[str, str]:
        """막힘/그대로 후보를 가려 진짜 못 가리는 것만 stuck 으로 돌려준다(ISSUE-072 ③)."""
        rows_by_who: dict[str, dict] = {}
        for w, c in targets.items():
            matched = _stuck_for_cards(cur_state, {w: c})
            if matched:
                rows_by_who[w] = matched[0]
        found: dict[str, str] = {}
        now_ts = time.time()
        for w, c in targets.items():
            row = rows_by_who.get(w)
            raw_note = format_kind_note(c)
            looks_still = bool(row) or is_still_note(c.get("kind_note"))
            if not looks_still:
                continue
            if row and str(row.get("kind") or "멈춤") != "멈춤":
                blocked_notes[w] = f"{row['kind']} — {row.get('why') or ''}"
                found[w] = blocked_notes[w]
                continue
            blocked_notes.pop(w, None)
            if card_streaming_busy(c):
                still_notes[w] = f"{label(c)}: {raw_note or STILL_PLAIN} (답하는 중 신호 있어 계속 기다림)"
                continue
            checked = last_git_check.get(w)
            if checked is None or now_ts - checked[0] >= 60:
                sent_dt = _sent_time(sent.get(w, ""), datetime.now()) if w in sent else None
                check_since = min(start, sent_dt.timestamp()) if sent_dt else start - 15 * 60
                has_commit = _worker_branch_has_new_commit(c, cur_state, check_since)
                last_git_check[w] = (now_ts, has_commit)
            else:
                has_commit = checked[1]
            if has_commit is True:
                still_notes[w] = f"{label(c)}: 원격 가지에 새 커밋 있음 — 일하는 중으로 봄"
                continue
            if row:
                detail = str(row.get("why") or "").strip()
                kind_txt = str(row.get("kind") or "").strip()
                found[w] = f"{STILL_PLAIN}" + (f" ({kind_txt}: {detail})" if kind_txt or detail else "")
            else:
                found[w] = raw_note or STILL_PLAIN
        return found

    stuck_notes = _classify_stuck(state)
    done: list[str] = []
    while True:
        elapsed = time.time() - start
        done = [w for w, c in targets.items() if w not in unsent and not is_busy(c) and (seen_busy[w] or elapsed >= WAIT_SETTLE)]
        still_waiting = [w for w in targets if w not in done and w not in stuck_notes]
        if done or elapsed >= mx * 60 or not still_waiting:
            break
        time.sleep(WAIT_POLL)
        state = only_groups(call("GET", "/api/state"), groups)
        for w in targets:
            targets[w] = find_card(state, w) or targets[w]
            seen_busy[w] = seen_busy[w] or is_busy(targets[w])
        unsent = settle_waiting(state)
        stuck_notes = _classify_stuck(state)
    working = [w for w in targets if w not in done and w not in stuck_notes]
    for w in targets:
        if w in sent:
            add_waited(w, sent[w], elapsed / 60)
    if done:
        print(f"\n## 끝난 작업자 ({int(elapsed // 60)}분 기다림) — 답을 읽고 다시 쓸 차례")
        for w in done:
            print(finished_line(targets[w]))
            if w in sent:
                mark_seen(w, sent[w])   # 파일을 다시 읽어 씀 — 기다리는 사이 chat 이 적은 것을 덮지 않게
        names_done = " ".join(str(targets[w].get("name") or w) for w in done)
        print(f"\n다음: chat <이름>(필요하면) → python foreman.py drafts {names_done} → 글 쓰기·승인 → send → 다시 wait")
    elif working:
        print(f"\n⌛ {mx:g}분 동안 끝난 작업자가 없습니다 — 보낸 뒤 합쳐 {WAIT_ROUND_MIN}분까지는 다시 `wait`"
              f"(기다리는 동안 사용량은 거의 안 듦), 넘으면 바퀴 보고(report)에 '일하는 중'으로 적고 마무리.")
    if working:
        print("아직 일하는 중: " + ", ".join(label(targets[w]) for w in working) + " — 이들만 남으면 다시 `wait`")
    for title, rows in (("막힘 — 기다리던 작업자", {w: m for w, m in stuck_notes.items() if w in blocked_notes}),
                        (f"{STILL_PLAIN} — 기다리던 작업자", {w: m for w, m in stuck_notes.items() if w not in blocked_notes})):
        if rows:
            print(f"\n## 🧱 {title}")
            for w, msg in rows.items():
                print(f"- {label(targets[w])}: {msg}")
    for w, msg in still_notes.items():
        if w not in done and w not in stuck_notes:
            print(f"- 참고: {msg}")
    if not done and not working and stuck_notes:
        return
    state = only_groups(call("GET", "/api/state"), groups)
    idle = idle_section(state, _recent(state))
    if idle:   # 기다리는 동안 노는 계정이 없게 — 새 대화로 맡길 차례(ISSUE-029)
        print("\n## 놀고 있는 작업자 — 맡길 차례(앞 대화에 이을 일이면 drafts <이름>, 다른 일이면 --new)\n" + "\n".join(idle))


def cmd_look(args: list[str]) -> None:
    """대리 확인: 9222 Chrome 내 탭에서 태블릿 흉내로 화면을 열어 사진·글·오류를 남김(ISSUE-008)."""
    import look as lk
    urls = [a for i, a in enumerate(args) if not a.startswith("--")
            and (i == 0 or args[i - 1] not in ("--click", "--wait", "--account", "--find"))]
    account = args[args.index("--account") + 1] if "--account" in args else ""
    if not urls:
        sys.exit("주소를 주세요: python foreman.py look https://…/classroom/teacher.html [--teacher] [--phone] [--click 글자] [--find 글자]")
    device = "phone" if "--phone" in args else "desktop" if "--desktop" in args else "tablet"
    clicks = [args[i + 1] for i, a in enumerate(args) if a == "--click" and i + 1 < len(args)]
    finds = [args[i + 1] for i, a in enumerate(args) if a == "--find" and i + 1 < len(args)]
    wait = float(args[args.index("--wait") + 1]) if "--wait" in args else 2.0
    try:
        # 계정마다 탭 하나 — 홈페이지 로그인은 탭마다(sessionStorage)라 탭이 남아 있으면 다음에도 로그인돼 있음
        tab = data_dir(SKILL) / (f"look_tab-{account}.txt" if account else "look_tab.txt")
        r = lk.look(urls[0], device, teacher="--teacher" in args or bool(account), clicks=clicks, write="--write" in args,
                    wait=wait, out_dir=data_dir(SKILL, "looks"), tab_file=tab, account=account,
                    finds=finds, student=bool(account) and "--teacher" not in args)
    except ModuleNotFoundError as exc:   # 처음 쓰는 PC — 지금 이 파이썬에 깔 명령을 그대로 보여 줌(ISSUE-060)
        if exc.name != "websockets":
            raise
        sys.exit(f'✋ websockets 가 없습니다 — "{sys.executable}" -m pip install websockets 를 한 번 하고 다시')
    except (lk.NoChrome, ValueError) as exc:
        sys.exit(f"✋ {exc}")
    print(lk.report(r))


def main(argv: list[str]) -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    load_env()
    commands = {"brief": cmd_brief, "where": cmd_where, "chat": cmd_chat, "open": cmd_open, "plan": cmd_plan, "drafts": cmd_drafts, "send": cmd_send, "done": cmd_done,
                "next": cmd_next, "after": cmd_after,
                "look": cmd_look, "report": cmd_report, "knowhow": cmd_knowhow, "note": cmd_note, "inbox": cmd_inbox,
                "questions": cmd_questions, "judge": cmd_judge, "skills": cmd_skills, "wait": cmd_wait,
                "idle": cmd_idle, "pick": _handoff("pick"), "track": _handoff("track"), "finish": _handoff("finish"),
                "recruit": _recruit}
    asked_help = bool(argv) and (argv[0] in ("--help", "-h", "help") or
                                 (argv[0] not in ("send", "drafts", "next") and any(a in ("--help", "-h") for a in argv[1:])))
    if asked_help:   # 도움말은 성공(0) — 전엔 1 로 끝나 작업반장 기록에 실패로 찍혔고, 'chat --help' 는 '--help' 를 작업자 이름으로 읽음(12-15)
        print(__doc__)
        return
    if not argv or argv[0] not in commands:
        print(__doc__)
        sys.exit(1)
    try:
        if argv[0] in ("brief", "drafts", "send", "report", "idle") and not any(a in ("--help", "-h") for a in argv):
            settle_waiting()
        commands[argv[0]](argv[1:])
    except ManagerOff as exc:
        sys.exit(f"⚠ {exc}")


if __name__ == "__main__":
    main(sys.argv[1:])
