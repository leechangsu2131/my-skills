"""한 건 맡기기(ISSUE-044) — 선생님 요청 하나를 해 본 계정에 맡기고, 끝을 지켜보고, 시험·합치기·배포 확인까지.

    python foreman.py pick <낱말 …> [--group 홈페이지] [--all]
        해 본 계정 찾기 — 공유 대화 기록(제목·프로젝트)에서 낱말을 찾고, 마지막 활동이 5시간 안인 계정은 뒤로(선생님 기준 12-14).
        점수가 같으면 주간 한도가 48시간 안에 초기화되는 계정을 남은 양 많은 순으로 앞에(줄 끝 '주간 …').
    python foreman.py track <그룹> <T번호> [--worker 이름] [--max 분] [--every 초]
        끝났는지 지켜보기 — 채팅 말고 저장소(작업 가지 커밋·MR·TASKS 상태)와 작업자 사용량을 본다.
        바뀔 때마다 한 줄씩 찍고 'MR 올라옴 / 합쳐짐 / 소진으로 멈춤 / 답은 끝났는데 MR 없음 / 시간 다 됨'에서 끝난다.
    python foreman.py finish <그룹> <MR번호> [--worker 이름] [--site 주소] [--page 파일 …] [--no-merge] [--no-record]
        마무리 — 공통 시험(390·820px 가로 넘침·스크립트 오류·새 페이지 허브 링크) → 통과하면 작업자에게 '합치기만'
        → 합쳐질 때까지 기다림 → 운영 주소 파일 = main 비교·CI 상태 → TASKS 「선생님(⏳ 실기기)」·일지 「합침」.

판단이 필요한 것(자료 정리, 정답 흐름 시험, 돌려보낼지)은 총괄 몫이다. 이 파일은 손으로 하던 반복만 맡는다.
매니저와는 HTTP(현황판)와 매니저가 남긴 파일(공유 config.json·pauses.json, 이 PC automation.log)을 읽기만 한다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import foreman as fm

sys.path.append(str(Path(__file__).resolve().parents[1] / "util-chrome-profiles"))
import weekly_usage  # noqa: E402  주간 사용량 읽기(ISSUE-080)

MANAGER = "util-chrome-profiles"
ACTIVE_HOURS = 5          # 선생님 기준(12-14): 마지막 활동이 5시간 안이면 선생님이 시킨 일이 있거나 한도가 덜 찬 계정
REPOS_ROOT = Path(__file__).resolve().parents[3]   # …/repos (my-skills 의 부모) — group_repos 의 상대 이름 기준
WORKER_LOG_NAME = "claude-code"
HUBS = ("index.html", "education.html", "etc.html")


# ---------- 매니저 파일 읽기 ----------

def manager_shared_dir(env: dict | None = None) -> Path:
    """매니저 공유 폴더(config.json·pauses.json) — 매니저 config_path.shared_data_dir 과 같은 순서."""
    env = os.environ if env is None else env
    onedrive = next((env[n] for n in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer") if env.get(n)), "")
    shared = Path(onedrive) / "95. 개인" / "my-skills-data" / MANAGER if onedrive else None
    if env.get("MY_SKILLS_DATA_DIR"):
        own = Path(os.path.expandvars(env["MY_SKILLS_DATA_DIR"])) / MANAGER
        # 안티그래비티 셸은 이 값을 '내 문서' 자료로 잡는데, 거기 설정은 없거나 11월 말에 멈춘 옛것이라 저장소가 '없음' 으로
        # 나왔다(ISSUE-063). 매니저는 쓰는 설정을 늘 새로 적으므로 더 최근에 고친 쪽을 본다.
        def stamp(folder: Path | None) -> float:
            try:
                return (folder / "config.json").stat().st_mtime if folder else 0.0
            except OSError:
                return 0.0
        if stamp(own) >= stamp(shared):
            return own
    return shared or fm.data_dir(MANAGER)


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _ts(text: str) -> datetime | None:
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime((text or "")[:len(datetime.now().strftime(fmt))], fmt)
        except ValueError:
            continue
    return None


_LOG_HEAD = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d):\d\d\] (.+)$")
_ACTIVE_HEADS = ("계속 일괄 진행", "맡기기", "현황판 답 보내기", "소진으로 연 창 단추", "소진으로 닫은 것 열고 이어서")
_EMAIL = re.compile(r"\(([^()\s]+@[^()\s]+)\)")


def log_activity(text: str) -> dict[str, tuple[datetime, str]]:
    """automation.log → 이메일 → (마지막으로 그 계정에 무언가 보낸·누른 시각, 무엇). '계속'·'다시 시도'·맡기기·답 보내기."""
    out: dict[str, tuple[datetime, str]] = {}
    head, when = "", None
    for line in text.splitlines():
        m = _LOG_HEAD.match(line)
        if m:
            when, head = _ts(m.group(1)), m.group(2)
            continue
        if not when or not any(h in head for h in _ACTIVE_HEADS):
            continue
        e = _EMAIL.search(line)
        if e and ("성공" in line or "누름" in line):
            if e.group(1) not in out or out[e.group(1)][0] <= when:
                out[e.group(1)] = (when, head.lstrip("②③ ").strip())
    return out


def sid_email(sid: str) -> str:
    return (sid or "").rsplit(":", 1)[-1]


def account_status(card: dict, history: dict, pause: dict | None, log_act: dict, now: datetime) -> dict:
    """한 계정의 맡길 수 있음 판단. 사용량 대기 → 막힘, 마지막 활동(5시간 안) → 뒤로, 그 밖은 맡길 수 있음.
    한도가 다시 찬 시각(pause resume)을 알면 그보다 앞의 활동은 세지 않는다 — 그때 새로 찼으니까."""
    resume = _ts((pause or {}).get("resume", ""))
    if resume and resume > now:
        return {"state": "paused", "why": f"사용량 대기 {resume:%H:%M}까지", "last": None}
    if fm.is_busy(card):
        return {"state": "busy", "why": "지금 답하는 중", "last": None}
    signals: list[tuple[datetime, str]] = []
    act = log_act.get(sid_email(card.get("sid", "")))
    if act:
        signals.append((act[0], f"매니저 {act[1]}"))
    firsts: dict[str, int] = {}
    for chat in (history or {}).values():
        firsts[chat.get("first", "")] = firsts.get(chat.get("first", ""), 0) + 1
    for chat in (history or {}).values():
        first = _ts(chat.get("first", ""))
        if first and firsts.get(chat.get("first", ""), 0) == 1:   # 같은 시각에 여럿 = 프로젝트 목록을 처음 읽은 것(옛 대화) — 새 대화 아님
            signals.append((first, f"새 대화 '{fm.short(chat.get('title', ''), 30)}'"))
        if chat.get("status") == "답하는 중" and _ts(chat.get("seen", "")):
            signals.append((_ts(chat["seen"]), f"답하는 중 '{fm.short(chat.get('title', ''), 30)}'"))
    signals = [s for s in signals if s[0] <= now and (not resume or s[0] >= resume)]
    last = max(signals, default=None)
    if last and now - last[0] < timedelta(hours=ACTIVE_HOURS):
        return {"state": "recent", "why": f"마지막 활동 {last[0]:%m-%d %H:%M}({last[1]}) — 5시간 안", "last": last[0]}
    return {"state": "free", "why": f"마지막 활동 {last[0]:%m-%d %H:%M}" if last else "최근 활동 기록 없음",
            "last": last[0] if last else None}


def experience(history: dict, words: list[str]) -> tuple[int, list[str]]:
    """대화 제목·프로젝트에 낱말이 든 대화 수와 제목 몇 개(최근 것부터)."""
    keys = [w.lower() for w in words if w.strip()]
    hits = []
    for chat in (history or {}).values():
        hay = f"{chat.get('title', '')} {chat.get('project', '')}".lower()
        if keys and any(k in hay for k in keys):
            hits.append((chat.get("seen") or chat.get("first") or "", chat.get("title", "")))
    hits.sort(reverse=True)
    return len(hits), [t for _, t in hits[:3]]


def recent_activity_names(state: dict, now: datetime | None = None) -> dict[str, str]:
    """작업자 이름 → '5시간 안 활동' 까닭 — idle 이 이 계정을 '놀고 있음'에서 빼게(ISSUE-043 할 일)."""
    now = now or datetime.now()
    cfg = _load_json(manager_shared_dir() / "config.json")
    pauses = _load_json(manager_shared_dir() / "pauses.json")
    log_path = fm.data_dir(MANAGER) / "automation.log"
    log_act = log_activity(log_path.read_text(encoding="utf-8", errors="replace")) if log_path.is_file() else {}
    out = {}
    for c in fm.cards(state):
        st = account_status(c, (cfg.get("chat_history") or {}).get(c.get("sid", ""), {}), pauses.get(c.get("sid", "")), log_act, now)
        if st["state"] == "recent":
            out[str(c.get("name"))] = st["why"]
    return out


# ---------- pick ----------

_REVIEW_WORDS = ("검토", "합치기", "리뷰")


def _is_review_word(word: str) -> bool:
    w = word.strip().lower()
    return any(rw in w for rw in _REVIEW_WORDS) or bool(re.search(r"(?<![a-z])mr(?![a-z])", w))


def role_bonus(card: dict, cfg: dict, words: list[str]) -> tuple[int, list[str]]:
    """역할 점수(주 담당 topics 낱말마다 +2, 예비 backup 낱말마다 +1, 검토·합치기 낱말에 해당 역할 +3)와 why 설명 목록(ISSUE-056)."""
    role = fm.card_role(card, cfg)
    if not role:
        return 0, []
    topics = [str(t).strip() for t in (role.get("topics") or []) if str(t).strip()]
    backup = [str(t).strip() for t in (role.get("backup") or []) if str(t).strip()]
    keys: list[str] = []
    for w in words:
        wl = w.strip().lower()
        if wl and wl not in keys:
            keys.append(wl)
    bonus = 0
    matched_topics: list[str] = []
    matched_backup: list[str] = []
    for k in keys:
        hits = [t for t in topics if k in t.lower() or t.lower() in k]
        if hits:
            bonus += 2
            for t in hits:
                if t not in matched_topics:
                    matched_topics.append(t)
            continue
        spare = [t for t in backup if k in t.lower() or t.lower() in k]
        if spare:
            bonus += 1
            matched_backup += [t for t in spare if t not in matched_backup]
    notes: list[str] = []
    if matched_topics:
        notes.append(f"전문: {', '.join(matched_topics)}")
    if matched_backup:
        notes.append(f"예비: {', '.join(matched_backup)}")
    if (role.get("role") or "") == "검토·합치기" and any(_is_review_word(k) for k in keys):
        bonus += 3
        notes.append("역할: 검토·합치기")
    return bonus, notes


def rank_accounts(state: dict, cfg: dict, pauses: dict, log_act: dict, words: list[str], now: datetime,
                  groups: list[str] | None = None, include_unsorted: bool = False,
                  weekly: dict | None = None) -> list[dict]:
    rows = []
    for g in state.get("groups") or []:
        gname = g.get("name", "")
        if groups and gname not in groups:
            continue
        if gname == "미분류" and not include_unsorted:   # 선생님이 직접 쓰는 계정 — 맡기지 않음
            continue
        for c in g.get("cards") or []:
            sid = c.get("sid", "")
            hist = (cfg.get("chat_history") or {}).get(sid, {})
            st = account_status(c, hist, pauses.get(sid), log_act, now)
            exp_score, titles = experience(hist, words)
            role_hit, role_notes = role_bonus(c, cfg, words)
            why = st["why"] + (f" · {' · '.join(role_notes)}" if role_notes else "")
            week = weekly_usage.view((weekly or {}).get(sid), now)
            rows.append({
                "name": c.get("name") or c.get("key"), "group": gname,
                "score": exp_score + role_hit, "exp_score": exp_score, "role_hit": role_hit,
                "titles": titles, **{**st, "why": why},
                "week": weekly_usage.label(week), "week_left": weekly_usage.left_if_soon(week, now),
            })
    order = {"free": 0, "recent": 1, "busy": 2, "paused": 3}
    # 점수가 같으면 48시간 안에 초기화되는(곧 사라질) 계정을 남은 양 많은 순으로 앞에. 모르는 계정은 안 올린다
    rows.sort(key=lambda r: (order[r["state"]], -r["score"], r["week_left"] is None, -(r["week_left"] or 0),
                             r["last"] or datetime.min))
    return rows


def match_repo_skills(group: str, words: list[str], cfg: dict, limit: int = 2) -> list[dict]:
    """그룹 저장소 스킬 목록(`repo_skills`)에서 낱말이 이름·description 에 드는 것을 점수 순 최대 limit 개."""
    keys: list[str] = []
    for w in words:
        wl = w.strip().lower()
        if wl and wl not in keys:
            keys.append(wl)
    if not group or not keys:
        return []
    try:
        repo = group_repo(group, cfg)
    except SystemExit:
        return []
    skills, _ = fm.repo_skills(repo)
    scored: list[tuple[int, int, dict]] = []
    for s in skills:
        name_hay = f"{s['dir'].rsplit('/', 1)[-1]} {s.get('name', '')}".lower()
        desc_hay = (s.get("description") or "").lower()
        word_hits = 0
        name_hits = 0
        for k in keys:
            in_name = k in name_hay
            in_desc = k in desc_hay
            if in_name or in_desc:
                word_hits += 1
                if in_name:
                    name_hits += 1
        if word_hits:
            scored.append((word_hits, name_hits, s))
    scored.sort(key=lambda item: (-item[0], -item[1], item[2]["dir"]))
    return [item[2] for item in scored[:limit]]


def cmd_pick(args: list[str]) -> None:
    groups, rest = fm.group_args(args)
    words = [a for a in rest if not a.startswith("--")]
    now = datetime.now()
    cfg = _load_json(manager_shared_dir() / "config.json")
    pauses = _load_json(manager_shared_dir() / "pauses.json")
    log_path = fm.data_dir(MANAGER) / "automation.log"
    log_act = log_activity(log_path.read_text(encoding="utf-8", errors="replace")) if log_path.is_file() else {}
    weekly = weekly_usage.load(manager_shared_dir() / weekly_usage.FILE_NAME)
    rows = rank_accounts(fm.call("GET", "/api/state"), cfg, pauses, log_act, words, now, groups, "--all" in rest, weekly)
    title = {"free": "✅ 맡길 수 있음", "recent": "⏳ 5시간 안에 활동 — 선생님 일이 있거나 한도가 덜 참(되도록 피함)",
             "busy": "🔄 지금 일하는 중", "paused": "⏸ 사용량 대기"}
    print(f"## pick — 낱말: {', '.join(words) or '(없음 — 경험 순위 없이)'} · {now:%m-%d %H:%M} 기준")
    for state in ("free", "recent", "busy", "paused"):
        part = [r for r in rows if r["state"] == state]
        if not part:
            continue
        print(f"\n### {title[state]} ({len(part)})")
        for r in part[: (12 if state in ("free", "recent") else 30)]:
            exp_n = r.get("exp_score", r["score"])
            exp = f"경험 {exp_n}: " + " / ".join(f"'{fm.short(t, 28)}'" for t in r["titles"]) if exp_n else "경험 없음"
            role_s = f" · 역할 +{r['role_hit']}" if r.get("role_hit") else ""
            print((f"- {r['name']} ({r['group']}) — {exp}{role_s} · {r['why']}" if state in ("free", "recent")
                   else f"- {r['name']} ({r['group']}) — {r['why']}") + f" · {r['week']}")
    order = {"free": 0, "recent": 1, "busy": 2, "paused": 3}
    exp_rows = [r for r in rows if r.get("exp_score", 0) > 0]
    exp_top = (min(exp_rows, key=lambda r: (-r["exp_score"], order[r["state"]], -r["score"], r["last"] or datetime.min))
               if exp_rows else None)
    need_knack = bool(exp_top and exp_top["state"] != "free")
    best = next((r for r in rows if r["state"] == "free" and (r["score"] or not words or need_knack)), None)
    if best:
        print(f"\n추천: {best['name']} → python foreman.py drafts {best['name']} --new (원하는 프로젝트가 아니면 먼저 open 으로 그 프로젝트 대화에)"
              " → 글: 읽을 문서 하나·작은 단계마다 가지에 저장·끝나면 MR·[상태] 한 줄 → send → track")
    elif need_knack:
        print("\n추천: 맡길 수 있는 계정 없음")
    if need_knack and exp_top:
        state_icon = {"recent": "⏳", "busy": "🔄", "paused": "⏸"}.get(exp_top["state"], "")
        seen_title = fm.short(exp_top["titles"][0], 28) if exp_top.get("titles") else ""
        print(f"이 일은 {exp_top['name']} 이 해 봤음(대화 '{seen_title}') — 지금 {state_icon} {exp_top['why']}")
        target_group = groups[0] if len(groups) == 1 else (best["group"] if best else exp_top["group"])
        matched = match_repo_skills(target_group, words, cfg)
        rec_name = best["name"] if best else "<추천>"
        if matched:
            for s in matched:
                desc = fm.short(s.get("description") or s.get("name") or "", 60)
                print(f"  맞는 스킬({desc}): python foreman.py drafts {rec_name} --new --skill {s['dir']} --subject \"…\"")
        else:
            print("  맞는 저장소 스킬 없음 — 맡김 글에 '해 본 계정·대화 제목' 한 줄을 넣고, 끝나면 finish 가 요령을 스킬로 남기게")
    if fm.eye_word_hits(" ".join(words)):
        print("👀 같아 보임 — 혼자 맡기기보다 '선생님 할 일'에 같이 볼 것으로")


# ---------- 저장소·GitLab/GitHub ----------

def git(repo: Path, *args: str, check: bool = True, timeout: int = 120) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[:300]}")
    return r.stdout


def group_repo(group: str, cfg: dict | None = None) -> Path:
    path = manager_shared_dir() / "config.json"
    if cfg is None and not path.is_file():
        sys.exit(f"매니저 설정 파일을 못 찾음: {path} — 저장소가 등록 안 된 것이 아니라 이 셸의 자료 폴더(MY_SKILLS_DATA_DIR·OneDrive)가 다른 곳을 봄")
    cfg = cfg if cfg is not None else _load_json(path)
    raw = (cfg.get("group_repos") or {}).get(group, "")
    for cand in [c.strip() for c in raw.split(";") if c.strip()]:
        p = Path(os.path.expandvars(cand))
        p = p if p.is_absolute() else REPOS_ROOT / p
        if (p / ".git").exists():
            return p
    sys.exit(f"그룹 '{group}' 의 저장소를 이 PC 에서 못 찾음(매니저 group_repos: {raw or '없음'})")


def parse_remote(url: str) -> tuple[str, str]:
    """origin 주소 → ('gitlab'|'github', 'owner/name'). SSH 별칭(gitlab.com-homepage:…)도 받는다."""
    url = url.strip()
    m = re.match(r"^(?:https?://|ssh://)?(?:[^@/]+@)?([^/:]+)[:/](.+?)(?:\.git)?/?$", url)
    if not m:
        raise ValueError(f"원격 주소를 못 읽음: {url}")
    host, path = m.group(1).lower(), m.group(2)
    kind = "gitlab" if "gitlab" in host else "github" if "github" in host else ""
    if not kind:
        raise ValueError(f"GitLab·GitHub 가 아닌 원격: {url}")
    return kind, path


_GH_TOKEN: list[str] = []


def gh_token() -> str:
    """GitHub 요청 한도(로그인 없이 시간당 60번)를 피하려고 이 PC 의 gh 로그인 토큰을 한 번 읽어 둔다. 없으면 ''."""
    if not _GH_TOKEN:
        tok = os.environ.get("GITHUB_TOKEN", "")
        if not tok and shutil.which("gh"):
            try:
                tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20).stdout.strip()
            except (OSError, subprocess.TimeoutExpired):
                tok = ""
        _GH_TOKEN.append(tok)
    return _GH_TOKEN[0]


def gitlab_token() -> str:
    """GitLab API 토큰은 환경에서만 읽고 출력·기록하지 않는다."""
    return os.environ.get("GITLAB_TOKEN", "")


def _api_base(kind: str, path: str) -> str:
    return (f"https://gitlab.com/api/v4/projects/{urllib.parse.quote(path, safe='')}" if kind == "gitlab"
            else f"https://api.github.com/repos/{path}")


def _api_headers(kind: str) -> dict[str, str]:
    headers = {"User-Agent": "my-skills-foreman"}
    if kind == "gitlab" and gitlab_token():
        headers["PRIVATE-TOKEN"] = gitlab_token()
    elif kind == "github" and gh_token():
        headers["Authorization"] = "Bearer " + gh_token()
    return headers


def _http_error(exc: urllib.error.HTTPError) -> RuntimeError:
    try:
        payload = json.loads(exc.read().decode("utf-8", errors="replace"))
        message = payload.get("message", "") if isinstance(payload, dict) else ""
        if isinstance(message, list):
            message = "; ".join(map(str, message))
    except (ValueError, OSError):
        message = ""
    safe_message = str(message).replace(gitlab_token(), "[숨김]") if gitlab_token() else str(message)
    return RuntimeError(f"HTTP {exc.code}" + (f": {fm.short(safe_message, 300)}" if safe_message else ""))


def _open_json(req: urllib.request.Request) -> object:
    """요청 하나. 429(요청 많음)면 Retry-After(없으면 30초)만큼 쉬고 세 번까지 다시(12-15 홈페이지 합치기 중 겪음)."""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return json.loads(raw.decode("utf-8")) if raw else {}
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 3:
                _sleep(float((exc.headers or {}).get("Retry-After") or 30))
                continue
            raise _http_error(exc) from None
    return {}


def api_get(kind: str, path: str, rest: str) -> object:
    return _open_json(urllib.request.Request(_api_base(kind, path) + rest, headers=_api_headers(kind)))


def api_send(kind: str, path: str, method: str, rest: str, data: dict | None) -> object:
    body = json.dumps(data).encode("utf-8") if data is not None else None
    headers = _api_headers(kind)
    if body is not None:
        headers["Content-Type"] = "application/json"
    return _open_json(urllib.request.Request(_api_base(kind, path) + rest, data=body, headers=headers, method=method))


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _merge_status(mr: dict) -> str:
    return str(mr.get("detailed_merge_status") or mr.get("mergeable") or "unchecked")


def _merge_block(status: str) -> str:
    todo = {
        "ci_must_pass": "CI 통과를 기다린 뒤 finish 다시",
        "ci_still_running": "CI 가 아직 돈다 — 끝난 뒤 finish 다시",
        "not_approved": "필요한 승인을 받은 뒤 finish 다시",
        "draft_status": "초안을 해제한 뒤 finish 다시",
        "discussions_not_resolved": "열린 토론을 해결한 뒤 finish 다시",
        "not_open": "열린 MR 이 아니다 — 상태를 확인",
        "jira_association_missing": "필요한 Jira 연결을 확인한 뒤 finish 다시",
        "unchecked": "GitLab 이 병합 가능 상태를 아직 계산하지 못함 — 잠시 뒤 finish 다시",
        "checking": "GitLab 이 병합 가능 상태를 확인 중 — 잠시 뒤 finish 다시",
        "preparing": "GitLab 이 병합을 준비 중 — 잠시 뒤 finish 다시",
        "approvals_syncing": "승인 상태를 동기화 중 — 잠시 뒤 finish 다시",
        "rebase_in_progress": "rebase 가 진행 중 — 끝난 뒤 finish 다시",
    }
    return todo.get(status, f"상태 {status} — GitLab 에서 조건을 확인한 뒤 finish 다시")


PENDING = {"unchecked", "checking", "preparing", "approvals_syncing", "rebase_in_progress"}
TAKE_MAIN = {"docs/TASKS.md"}            # 작업 가지는 표를 고치지 않는다(WORKER_GUIDE) → main 판
KEEP_BOTH = {"ISSUE_LOG.md"}             # 맨 위에 서로 기록을 더해 생긴 충돌 → 둘 다 살림(12-15 !69)


def _auto_fixable(f: str) -> bool:
    return f in TAKE_MAIN or f in KEEP_BOTH or f.startswith("docs/worklog/")


def _wait_status(path: str, iid: int, seconds: float = 90) -> dict:
    """다시 계산은 한 번만 부탁하고(매번 부탁하면 429), 그 뒤로는 그냥 읽으며 기다린다."""
    cur = api_get("gitlab", path, f"/merge_requests/{iid}?with_merge_status_recheck=true")
    end = time.monotonic() + seconds
    while _merge_status(cur) in PENDING and time.monotonic() < end:
        _sleep(5)
        cur = api_get("gitlab", path, f"/merge_requests/{iid}")
    return cur


def _put_merge(path: str, iid: int, sha: str) -> dict:
    api_send("gitlab", path, "PUT", f"/merge_requests/{iid}/merge",
             {"sha": sha, "should_remove_source_branch": True, "squash": False})
    return get_mr("gitlab", path, iid)


def _merge_mr(repo: Path, path: str, mr: dict, fixed: bool = False) -> dict:
    """GITLAB_TOKEN 으로 합친다. sha 는 시험한 가지 머리(그사이 누가 올렸으면 GitLab 이 거절)."""
    iid = mr["iid"]
    cur = _wait_status(path, iid)
    status = _merge_status(cur)
    if status == "mergeable":
        return _put_merge(path, iid, mr["sha"])
    if status in {"conflict", "has_conflicts"} or cur.get("has_conflicts"):
        branch = mr.get("branch") or ""
        files = conflict_files(repo, branch)
        if fixed or not files or not all(_auto_fixable(f) for f in files):
            listing = ", ".join(files) if files else "충돌 파일을 확인하지 못함"
            raise RuntimeError(f"충돌 파일: {listing} — 작업자에게 충돌 해결을 돌려보내세요")
        new_sha = fix_log_conflicts(repo, branch, _tid_from_mr(mr), files)
        return _merge_mr(repo, path, {**mr, "sha": new_sha}, fixed=True)
    if status == "need_rebase" and not fixed:
        api_send("gitlab", path, "PUT", f"/merge_requests/{iid}/rebase", None)
        _sleep(5)
        cur = _wait_status(path, iid)
        if _merge_status(cur) == "mergeable":
            return _put_merge(path, iid, cur.get("sha") or mr["sha"])
        status = _merge_status(cur)
    raise RuntimeError(_merge_block(status))


def _tid_from_mr(mr: dict) -> str:
    m = re.search(r"task/(T\d+)", mr.get("branch") or "") or re.search(r"\b(T\d+)\b", mr.get("title", ""))
    return m.group(1) if m else "unknown"


def conflict_files(repo: Path, branch: str) -> list[str]:
    """임시 작업 폴더(origin/main)에서 가지를 합쳐 보아 충돌 파일 목록."""
    tmp = Path(tempfile.mkdtemp(prefix="finish-conflict-"))
    try:
        git(repo, "fetch", "-q", "origin", "main", branch)
        git(repo, "worktree", "add", "--detach", str(tmp), "origin/main")
        git(tmp, "merge", "--no-commit", "--no-ff", f"origin/{branch}", check=False)
        return sorted(git(tmp, "diff", "--name-only", "--diff-filter=U", check=False).splitlines())
    finally:
        subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(tmp)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def keep_both(text: str) -> str:
    """충돌 표시 줄만 지워 양쪽 기록을 모두 남긴다(줄 끝 \r 은 그대로)."""
    marks = ("<<<<<<< ", ">>>>>>> ")
    return "\n".join(ln for ln in text.split("\n") if not (ln.startswith(marks) or ln.rstrip("\r") == "======="))


def fix_log_conflicts(repo: Path, branch: str, tid: str, files: list[str]) -> str:
    """가지에 최신 main 을 합치고 기록 파일 충돌만 푼다 — TASKS 는 main 판, 기록은 둘 다. 강제 아닌 push. 새 머리 sha."""
    tmp = Path(tempfile.mkdtemp(prefix="finish-logs-"))
    try:
        git(repo, "fetch", "-q", "origin", "main", branch)
        git(repo, "worktree", "add", "--detach", str(tmp), f"origin/{branch}")
        git(tmp, "-c", "merge.conflictStyle=merge", "merge", "--no-ff", "--no-commit", "origin/main", check=False)
        for f in files:
            if f in TAKE_MAIN:
                git(tmp, "checkout", "--theirs", "--", f)   # 가지에서 main 을 합치는 중 → theirs = main
            else:
                p = tmp / f
                p.write_bytes(keep_both(p.read_bytes().decode("utf-8")).encode("utf-8"))
            git(tmp, "add", f)
        left = git(tmp, "diff", "--name-only", "--diff-filter=U", check=False).strip()
        if left:
            raise RuntimeError(f"충돌이 남음: {left} — 작업자에게 돌려보내세요")
        git(tmp, "commit", "-q", "-m", f"[claude-code] {tid} 최신 main 합침 — 기록 충돌만 풂(TASKS 는 main 판, 기록은 둘 다)")
        git(tmp, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        return git(tmp, "rev-parse", "HEAD").strip()
    finally:
        subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(tmp)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def merge_gitlab(repo: Path, path: str, mr: dict) -> dict:
    return _merge_mr(repo, path, mr)


def find_mrs(kind: str, path: str, branch: str) -> list[dict]:
    """가지의 MR/PR → [{'iid','state','sha','url','title'}] (state: opened|merged|closed)."""
    try:
        if kind == "gitlab":
            rows = api_get(kind, path, "/merge_requests?state=all&source_branch=" + urllib.parse.quote(branch))
            return [{"iid": r["iid"], "state": r["state"], "sha": r.get("sha"), "url": r.get("web_url"), "title": r.get("title")}
                    for r in rows]
        owner = path.split("/")[0]
        rows = api_get(kind, path, f"/pulls?state=all&head={owner}:{urllib.parse.quote(branch)}")
        return [{"iid": r["number"], "state": "merged" if r.get("merged_at") else ("opened" if r["state"] == "open" else "closed"),
                 "sha": r["head"]["sha"], "url": r.get("html_url"), "title": r.get("title")} for r in rows]
    except (OSError, ValueError, KeyError):
        return []


def get_mr(kind: str, path: str, iid: int) -> dict:
    if kind == "gitlab":
        r = api_get(kind, path, f"/merge_requests/{iid}")
        return {"iid": iid, "state": r["state"], "sha": r.get("sha"), "branch": r.get("source_branch"), "url": r.get("web_url"),
                "title": r.get("title", ""), "body": r.get("description") or "",
                "merge_sha": r.get("merge_commit_sha"), "mergeable": r.get("detailed_merge_status")}
    r = api_get(kind, path, f"/pulls/{iid}")
    return {"iid": iid, "state": "merged" if r.get("merged_at") else ("opened" if r["state"] == "open" else "closed"),
            "sha": r["head"]["sha"], "branch": r["head"]["ref"], "url": r.get("html_url"), "title": r.get("title", ""),
            "body": r.get("body") or "", "merge_sha": r.get("merge_commit_sha"), "mergeable": r.get("mergeable_state")}


def tasks_status(text: str, tid: str) -> str:
    """TASKS.md 표에서 그 번호 줄의 마지막 칸(상태)."""
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) > 2 and cells[0] == tid:
            return re.sub(r"^[A-Z]{1,2} · ", "", cells[-1])   # my-skills '등급 · 상태' 의 등급은 뗌
    return ""


def set_tasks_status(text: str, tid: str, status: str) -> str:
    lines = text.split("\n")
    for i, line in enumerate(lines):
        cells = line.strip().strip("|").split("|")
        if len(cells) > 2 and cells[0].strip() == tid:
            old = cells[-1].strip()
            prefix = old.split(" · ", 1)[0] + " · " if re.match(r"^[A-Z]{1,2} · ", old) else ""   # my-skills '등급 · 상태'
            lines[i] = line[: line.rstrip().rstrip("|").rstrip().rfind("|") + 1] + f" {prefix}{status} |"
            return "\n".join(lines)
    raise ValueError(f"TASKS 에 {tid} 줄이 없음")


def _head(status: str) -> str:
    return re.split(r"[(\s]", status or "", maxsplit=1)[0]


def search_mrs(kind: str, path: str, tid: str) -> list[dict]:
    """가지가 없을 때(합친 뒤 지워짐) 제목에 그 번호가 든 MR — GitLab 만."""
    if kind != "gitlab":
        return []
    try:
        rows = api_get(kind, path, "/merge_requests?state=all&in=title&search=" + urllib.parse.quote(tid))
    except (OSError, ValueError):
        return []
    return [{"iid": r["iid"], "state": r["state"], "sha": r.get("sha"), "url": r.get("web_url"), "title": r.get("title")}
            for r in rows if re.search(rf"\b{re.escape(tid)}\b", r.get("title") or "")]


def task_branches(repo: Path, tid: str) -> dict[str, str]:
    out = {}
    for line in git(repo, "ls-remote", "--heads", "origin", timeout=60).splitlines():
        sha, _, ref = line.partition("\t")
        name = ref.removeprefix("refs/heads/")
        if name == f"task/{tid}" or name.startswith(f"task/{tid}-"):
            out[name] = sha
    return out


def worker_of_title(title: str) -> str:
    """'[claude-web-167] …' → '167', '[claude-web-한멜] …' → '한멜'(카드 이름 끝과 맞춰 찾음)."""
    m = re.match(r"\s*\[([^\]]+)\]", title or "")
    return re.sub(r"^claude-(web|code)-", "", m.group(1)) if m else ""


def card_by_worker(state: dict, who: str) -> dict | None:
    if not who:
        return None
    exact = fm.find_card(state, who)
    if exact:
        return exact
    return next((c for c in fm.cards(state) if str(c.get("name", "")).replace(" ", "").endswith(who)), None)


# ---------- track ----------

def _say(text: str) -> None:
    print(f"[{datetime.now():%H:%M}] {text}", flush=True)


def cmd_track(args: list[str]) -> None:
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--worker", "--max", "--every"))]
    if len(pos) < 2:
        sys.exit("사용법: python foreman.py track <그룹> <T번호> [--worker 이름] [--max 분] [--every 초]")
    group, tid = pos[0], pos[1].upper()
    opt = lambda k, d: args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else d   # noqa: E731
    who, mx, every = opt("--worker", ""), float(opt("--max", "120")), max(20, int(opt("--every", "40")))
    repo = group_repo(group)
    kind, path = parse_remote(git(repo, "remote", "get-url", "origin"))
    _say(f"지켜봄: {group} {tid} ({path}) {('· 작업자 ' + who) if who else ''} — 최대 {mx:g}분, {every}초마다")
    start, seen_sha, seen_mr, seen_status, seen_kind, done_since = time.time(), {}, {}, None, None, None
    while True:
        try:
            branches = task_branches(repo, tid)
            for b, sha in branches.items():
                if seen_sha.get(b) != sha:
                    git(repo, "fetch", "-q", "origin", f"+refs/heads/{b}:refs/remotes/origin/{b}", timeout=120)
                    rng = f"{seen_sha[b]}..{sha}" if b in seen_sha else f"origin/main..{sha}"
                    subjects = git(repo, "log", "--format=%h %s", rng, check=False).strip().splitlines()
                    _say(f"가지 {b}: 커밋 {len(subjects)}개 — " + " · ".join(fm.short(s, 70) for s in subjects[:4]))
                    seen_sha[b] = sha
            mrs = [mr for b in branches for mr in find_mrs(kind, path, b)] or search_mrs(kind, path, tid)
            for mr in mrs:   # 합친 뒤엔 가지가 지워져 가지로 못 찾음 → 제목의 번호로
                if seen_mr.get(mr["iid"]) != mr["state"]:
                    seen_mr[mr["iid"]] = mr["state"]
                    _say(f"MR !{mr['iid']} {mr['state']} — {fm.short(mr['title'] or '', 60)} {mr['url']}")
            git(repo, "fetch", "-q", "origin", "main", timeout=120)
            status = tasks_status(git(repo, "show", "origin/main:docs/TASKS.md", check=False), tid)
            if status != seen_status:
                _say(f"TASKS {tid}: {status or '(줄 없음)'}")
                seen_status = status
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            _say(f"⚠ 저장소 읽기 실패(다음에 다시): {fm.short(str(exc), 120)}")
            status = seen_status or ""
        card = None
        if who:
            try:
                card = card_by_worker(fm.call("GET", "/api/state"), who)
            except fm.ManagerOff:
                card = None
            k = (fm.kind_of(card) if card else "") + (f" {card.get('pause')}" if card and card.get("pause") else "")
            if card and k != seen_kind:
                _say(f"작업자 {card.get('name')}: {card.get('kind_note') or fm.kind_of(card)} {card.get('pause') or ''}".rstrip())
                seen_kind = k
        if _head(status) in ("완료", "선생님") and "merged" not in seen_mr.values():
            _say(f"끝: TASKS {tid} 가 이미 「{_head(status)}」 — 할 것 없음")
            return
        states = set(seen_mr.values())
        if "merged" in states:
            _say("끝: 합쳐짐 → python foreman.py finish " + f"{group} {max(i for i, s in seen_mr.items() if s == 'merged')} --no-merge (배포 확인·기록)")
            return
        # 깃허브 작업자는 TASKS 를 「검토」로 안 바꾼다 — PR 이 열렸고 답이 끝났으면 끝(ISSUE-081)
        answered = bool(card) and not fm.is_busy(card) and fm.kind_of(card) in ("done", "ask")
        if "opened" in states and (status.startswith("검토") or not status or answered):
            iid = max(i for i, s in seen_mr.items() if s == "opened")
            _say(f"끝: MR !{iid} 올라옴 → python foreman.py finish {group} {iid}" + (f" --worker {who}" if who else ""))
            return
        if card and card.get("pause"):
            _say(f"끝: 작업자 소진으로 멈춤({card.get('pause')}) — 가지에 저장된 데서 이어받기: python foreman.py pick … --group {group}")
            return
        if card and not fm.is_busy(card) and fm.kind_of(card) in ("done", "ask"):
            done_since = done_since or time.time()
            if time.time() - done_since > 600:
                _say(f"끝: 작업자는 답을 끝냈는데 10분째 MR 없음 — python foreman.py chat {card.get('name')} 로 답 확인")
                return
        else:
            done_since = None
        if time.time() - start > mx * 60:
            _say(f"끝: {mx:g}분 다 됨 — 아직 진행 중. 다시 track 하거나 chat 으로 확인")
            return
        time.sleep(every)


# ---------- finish ----------

def changed_files(repo: Path, branch_sha: str) -> list[tuple[str, str]]:
    out = git(repo, "diff", "--name-status", f"origin/main...{branch_sha}")
    return [(ln.split("\t")[0][0], ln.split("\t")[-1]) for ln in out.splitlines() if "\t" in ln]


def mr_changes(kind: str, path: str, iid: int) -> list[tuple[str, str]]:
    """GitLab MR changes API 로 바뀐 파일 목록을 얻는다(로컬 diff 가 비었을 때 대비)."""
    if kind != "gitlab":
        return []
    try:
        data = api_get(kind, path, f"/merge_requests/{iid}/changes")
    except (OSError, ValueError, RuntimeError):
        return []
    rows = data.get("changes") if isinstance(data, dict) else []
    out = []
    for c in rows or []:
        p = c.get("new_path") or c.get("old_path") or ""
        if not p:
            continue
        st = "D" if c.get("deleted_file") else ("A" if c.get("new_file") else "M")
        out.append((st, p))
    return out


def is_test_or_doc(path: str) -> bool:
    """시험·문서 파일인지(모두 이 종류면 실기기·운영 주소 확인을 건너뛰고 완료 처리)."""
    p = path.replace("\\", "/").lstrip("./")
    parts = p.split("/")
    return any(d in ("tests", "e2e", "docs") for d in parts[:-1]) or parts[-1].endswith((".test.js", "_test.js", ".md"))


def site_of(group: str) -> str:
    text = fm.read_knowhow(group) + "\n" + fm.read_plan(group)
    m = re.search(r"https://[\w.-]+\.vercel\.app", text) or re.search(r"https://[\w.-]+\.(?:gitlab|github)\.io", text)
    return m.group(0) if m else ""


SMOKE_JS = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


def smoke_test(root: Path, pages: list[str], shots: Path) -> list[str]:
    """정적 서버로 열어 390·820px 에서 가로 넘침·스크립트 오류를 본다. 문제 목록을 돌려준다(빈 목록 = 통과)."""
    from playwright.sync_api import sync_playwright
    port = 8790 + os.getpid() % 100
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port)], cwd=str(root),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    problems: list[str] = []
    try:
        time.sleep(1.5)
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for page_name in pages:
                for width in (390, 820):
                    ctx = b.new_context(viewport={"width": width, "height": 800}, has_touch=True)
                    p = ctx.new_page()
                    errs: list[str] = []
                    p.on("pageerror", lambda e: errs.append(str(e)))
                    p.on("console", lambda m: errs.append(m.text) if m.type == "error" and "favicon" not in m.text
                         and "Failed to load resource" not in m.text else None)
                    p.goto(f"http://localhost:{port}/{urllib.parse.quote(page_name)}", wait_until="load")
                    p.wait_for_timeout(1500)
                    over = p.evaluate(SMOKE_JS)
                    p.screenshot(path=str(shots / f"{Path(page_name).stem}-{width}.png"), full_page=True)
                    if over > 1:
                        problems.append(f"{page_name} {width}px 가로 넘침 {over}px")
                    if errs:
                        problems.append(f"{page_name} {width}px 스크립트 오류: {fm.short(errs[0], 120)}")
                    ctx.close()
            b.close()
    finally:
        srv.terminate()
    return problems


_OVER = re.compile(r"^(.*가로 넘침) (\d+)px$")


def already_there(problems: list[str], base: list[str]) -> tuple[list[str], list[str]]:
    """(이 MR 이 만든 문제, main 에도 있던 문제). 넘침은 main 보다 커졌을 때만, 오류는 처음 보는 글일 때만 새 것(ISSUE-064)."""
    over = {m.group(1): int(m.group(2)) for m in map(_OVER.match, base) if m}
    same = {re.sub(r"\d+", "", b) for b in base if not _OVER.match(b)}
    fresh, old = [], []
    for p in problems:
        m = _OVER.match(p)
        known = int(m.group(2)) <= over.get(m.group(1), 0) + 1 if m else re.sub(r"\d+", "", p) in same
        (old if known else fresh).append(p)
    return fresh, old


def main_problems(repo: Path, problems: list[str], pages: list[str], shots: Path) -> list[str]:
    """걸린 화면만 origin/main 판으로 같은 시험. 새 화면(main 에 없음)은 견줄 것이 없어 빼고, 못 돌리면 빈 목록 = 모두 새 문제로 본다."""
    hit = [p for p in pages if any(x.startswith(p + " ") for x in problems)]
    hit = [p for p in hit if git(repo, "ls-tree", "--name-only", "origin/main", "--", p, check=False).strip()]
    if not hit:
        return []
    tmp = Path(tempfile.mkdtemp(prefix="finish-main-"))
    try:
        git(repo, "worktree", "add", "--detach", str(tmp), "origin/main")
        (shots / "main").mkdir(parents=True, exist_ok=True)
        return smoke_test(tmp, hit, shots / "main")
    except Exception as exc:  # noqa: BLE001 — 견주기를 못 해도 원래처럼 막기만 하면 된다
        print(f"⚠ main 과 견주지 못함: {fm.short(str(exc), 120)}")
        return []
    finally:
        subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(tmp)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def hub_links(root: Path, new_pages: list[str]) -> list[str]:
    missing = []
    hubs = " ".join((root / h).read_text(encoding="utf-8", errors="replace") for h in HUBS if (root / h).is_file())
    for page in new_pages:
        if f'href="{page}' not in hubs and f"href='{page}" not in hubs:
            missing.append(f"{page} 를 가리키는 허브 링크 없음({', '.join(HUBS)})")
    return missing


MERGE_TEXT = """GITLAB_TOKEN 이 없어 작업자가 합치기를 진행합니다. claude-code 가 PC 에서 MR !{iid} 공통 시험을 돌렸고 통과했습니다({detail}).
**합치기만** 부탁해요: MR !{iid} 를 합치기 기능으로 `sha={sha}`, `squash=false`, `should_remove_source_branch=true`.
다른 것은 읽지 말고 고치지 마세요 — TASKS·일지 정리와 배포 확인은 claude-code 가 합니다.

끝에 합친 커밋 번호와 `[상태]` 한 줄만."""


def merge_draft(card: dict, iid: int, sha: str, detail: str, title: str) -> str:
    return (f"\n## {card.get('name')}\n- 프로필: {card.get('key', '')}\n- 대화: {fm.chat_of(card)[0] or fm.NEW_CHAT}\n"
            f"- 상태: finish 가 만듦\n- 까닭: 총괄 finish — MR !{iid}({fm.short(title, 40)}) 공통 시험 통과, 교사 PC 에 GITLAB_TOKEN 이 없어 합치기만 부탁\n"
            f"- 승인: {fm.approved_mark()}\n\n```글\n{MERGE_TEXT.format(iid=iid, sha=sha, detail=detail)}\n```\n")


def record(repo: Path, tid: str, status: str, log_lines: list[str]) -> str:
    """임시 작업 폴더(origin/main)에서 TASKS 상태와 claude-code 일지만 고쳐 [skip ci] 로 main 에 올린다."""
    tmp = Path(tempfile.mkdtemp(prefix="finish-"))
    try:
        git(repo, "worktree", "add", "--detach", str(tmp), "origin/main")
        for attempt in range(2):
            tasks = tmp / "docs" / "TASKS.md"
            tasks.write_text(set_tasks_status(tasks.read_text(encoding="utf-8"), tid, status), encoding="utf-8")
            log = tmp / "docs" / "worklog" / f"{WORKER_LOG_NAME}-{tid}.md"
            log.parent.mkdir(parents=True, exist_ok=True)
            head = "" if log.is_file() else f"# 작업 일지 — {WORKER_LOG_NAME} {tid}\n"
            with open(log, "a", encoding="utf-8") as f:
                f.write(head + "".join(line + "\n" for line in log_lines))
            git(tmp, "add", "docs/TASKS.md", str(log.relative_to(tmp)).replace("\\", "/"))
            git(tmp, "commit", "-q", "-m", f"[{WORKER_LOG_NAME}] {tid} 합침·배포 확인 [skip ci]")
            r = subprocess.run(["git", "-C", str(tmp), "push", "-q", "origin", "HEAD:main"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120)
            if r.returncode == 0:
                return git(tmp, "log", "-1", "--format=%h").strip()
            git(tmp, "fetch", "-q", "origin", "main")
            git(tmp, "reset", "-q", "--hard", "origin/main")   # 남이 먼저 올림 → 최신 main 에서 다시(내 임시 폴더만)
        raise RuntimeError("main 에 올리기 두 번 거절됨")
    finally:
        subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(tmp)], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def wait_merged(kind: str, path: str, iid: int, minutes: float) -> dict:
    end = time.time() + minutes * 60
    while True:
        mr = get_mr(kind, path, iid)
        if mr["state"] != "opened" or time.time() > end:
            return mr
        time.sleep(30)


def live_matches(repo: Path, site: str, files: list[str]) -> list[str]:
    """운영 주소의 파일이 origin/main 과 바이트로 같은지. 다른 파일 목록."""
    bad = []
    for f in files:
        want = subprocess.run(["git", "-C", str(repo), "show", f"origin/main:{f}"], capture_output=True).stdout
        try:
            req = urllib.request.Request(f"{site.rstrip('/')}/{urllib.parse.quote(f)}", headers={"Cache-Control": "no-cache"})
            got = urllib.request.urlopen(req, timeout=30).read()
        except OSError as exc:
            bad.append(f"{f}: 못 받음({exc})")
            continue
        if got != want:
            bad.append(f"{f}: 운영본이 main 과 다름")
    return bad


def repo_has_skills(repo: Path) -> bool:
    """그 저장소 origin/main 에 작업자 스킬(skills/<이름>/SKILL.md)이 있나 — 없는 그룹은 finish 가 예전과 같다(T128)."""
    out = git(repo, "ls-tree", "-r", "--name-only", "origin/main", "--", "skills", check=False)
    return any(re.fullmatch(r"skills/[^/]+/SKILL\.md", x) for x in out.splitlines())


def skill_note(has_skills: bool, tid: str = "") -> str:
    """finish 끝 안내 한 줄 — 이 일에서 배운 요령을 그 스킬 파일에 덧붙이게 작업자에게 말하라는 것(스킬 없는 그룹은 빈 글)."""
    if not has_skills:
        return ""
    who = f"{tid} 일" if tid else "이 일"
    return (f"➡ {who}에서 배운 요령(막힌 곳·확인 방법)이 있으면 작업자에게 그 스킬 파일(skills/<이름>/SKILL.md '고칠 때' 또는 KNOWHOW.md)에 "
            f"덧붙이라고 한 줄 전하기 — 다음 작업자가 `스킬:` 줄로 읽고 시작한다")


def _same_worker(entry_name: str, worker: str) -> bool:
    if not worker:
        return False
    base = re.sub(r"\s*\([^)]*\)\s*$", "", entry_name or "").strip()
    return worker in (entry_name, base) or bool(re.search(rf"(?:^|[·\s-]){re.escape(worker)}$", base))


def assigned_skill(worker: str, tid: str = "") -> str:
    """sent.log·drafts.md 에서 그 작업자(가능하면 tid 일치)의 마지막 칸 스킬 경로(`skills/<이름>/SKILL.md`)를 찾는다."""
    if not worker:
        return ""
    dp = fm.drafts_path()
    drafts = fm.parse_drafts(dp.read_text(encoding="utf-8", errors="replace")) if dp.is_file() else []
    d_hits = [d for d in drafts if _same_worker(d["title"], worker) and (d["text"].strip() or d["skill"].strip())]
    l_hits = [b for b in fm.parse_sent_blocks() if b["ok"] and _same_worker(b["name"], worker)]
    if tid:
        d_tid = [d for d in d_hits if tid in fm.task_ids(" ".join((d["subject"], d["why"], d["status_line"], d["text"])))]
        l_tid = [b for b in l_hits if tid in fm.task_ids(b["text"])]
        if d_tid or l_tid:
            for d in reversed(d_tid):
                sk = (d.get("skill") or "").strip().strip("`")
                if sk and not fm.skill_ref_bad(sk):
                    return fm.skill_md_path(sk)
            for b in reversed(l_tid):
                if b["skills"]:
                    return fm.skill_md_path(b["skills"][0])
            return ""
    if d_hits:
        sk = (d_hits[-1].get("skill") or "").strip().strip("`")
        if sk and not fm.skill_ref_bad(sk):
            return fm.skill_md_path(sk)
    if l_hits and l_hits[-1]["skills"]:
        return fm.skill_md_path(l_hits[-1]["skills"][0])
    return ""


def finish_skill_note(tid: str = "", worker: str = "", skill_path: str = "") -> str:
    """finish 끝 요령 안내 한 줄 — 스킬로 맡긴 일이면 drafts 명령, 스킬 없이 맡긴 일이면 새 스킬 제안을 보여 준다."""
    who_label = f"{tid} 일" if tid else "이번 일"
    if skill_path:
        rec = worker or "<작업자>"
        return (f'➡ 요령 남기기({skill_path}): python foreman.py drafts {rec} '
                f'--text "{who_label}에서 배운 요령(막힌 곳·확인 방법)을 {skill_path} 에 한두 줄 덧붙여 주세요."')
    return f"➡ {who_label}은 스킬 없이 맡김 — 이 일 요령을 `skills/<새 이름>/SKILL.md` 로 만들어 달라고 할지 — 같은 종류 일이 또 오면"


def _teacher_check_note(body: str) -> tuple[bool, str]:
    """MR 설명의 '선생님 확인: …' 보고 줄을 읽는다 → (있나, '없음'이 아닌 볼 것 60자)."""
    for raw in (body or "").splitlines():
        line = re.sub(r"^[\s>*-]+", "", raw).replace("**", "").replace("__", "").strip()
        m = re.match(r"^선생님\s*확인\s*[:：]\s*(.+)$", line)
        if m:
            val = re.sub(r"\s*\|\s*", " ", m.group(1)).strip().strip("`")
            val = re.sub(r"\s+", " ", val)
            if re.fullmatch(r"['\"<]*없음['\">.]*", val):
                return True, ""
            return True, val if len(val) <= 60 else val[:59] + "…"
    return False, ""


def cmd_finish(args: list[str]) -> None:
    vals = ("--worker", "--site", "--page", "--tid")
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in vals)]
    if len(pos) < 2:
        sys.exit("사용법: python foreman.py finish <그룹> <MR번호> [--worker 이름] [--site 주소] [--page 파일 …] [--tid T번호(가지 이름의 번호가 틀릴 때)] [--no-merge] [--no-record]")
    group, iid = pos[0], int(pos[1].lstrip("!#"))
    pages_opt = [args[i + 1] for i, a in enumerate(args) if a == "--page" and i + 1 < len(args)]
    opt = lambda k: args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else ""   # noqa: E731
    repo = group_repo(group)
    kind, path = parse_remote(git(repo, "remote", "get-url", "origin"))
    mr = get_mr(kind, path, iid)
    tid = opt("--tid") or (re.search(r"task/(T\d+)", mr.get("branch") or "") or re.search(r"\b(T\d+)\b", mr["title"]) or [None, ""])[1]
    print(f"## finish — {group} MR !{iid} {mr['state']} · {mr['title']} · {tid or '번호 모름'}\n{mr['url']}")
    git(repo, "fetch", "-q", "origin", "main")
    detail = ""
    files: list[tuple[str, str]] = []
    if mr["state"] == "opened":
        git(repo, "fetch", "-q", "origin", f"+refs/heads/{mr['branch']}:refs/remotes/origin/{mr['branch']}")
        files = changed_files(repo, mr["sha"])
        pages = pages_opt or [f for s, f in files if f.endswith(".html") and s != "D" and not f.startswith("docs/")]
        new_pages = [f for s, f in files if s == "A" and f.endswith(".html") and "/" not in f]
        if tid and any(f == "docs/TASKS.md" for _, f in files):
            print("⚠ 가지가 docs/TASKS.md 를 고침 — 안내서상 금지, 충돌하면 합칠 때 main 판으로 맞춤")
        tasks_now = tasks_status(git(repo, "show", "origin/main:docs/TASKS.md", check=False), tid) if tid else ""
        if tid and not tasks_now.startswith("검토"):
            print(f"⚠ TASKS {tid} 상태가 「검토」가 아님: {tasks_now or '(줄 없음)'} — 진행 중인 가지는 합치지 않는다(안내서 9번). 멈춤.")
            return
        tmp = Path(tempfile.mkdtemp(prefix="finish-test-"))
        shots = fm.data_dir(fm.SKILL, "finish", f"{group}-{iid}")
        try:
            git(repo, "worktree", "add", "--detach", str(tmp), mr["sha"])
            problems = smoke_test(tmp, pages, shots) if pages else []
            problems += hub_links(tmp, new_pages)
        finally:
            subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(tmp)], capture_output=True)
            shutil.rmtree(tmp, ignore_errors=True)
        old: list[str] = []
        if problems:
            problems, old = already_there(problems, main_problems(repo, problems, pages, shots))
        detail = (f"{len(pages)}쪽 × 390·820px 가로 넘침·스크립트 오류 " + (f"새로 생긴 것 없음(main 에도 있던 것 {len(old)}건)" if old else "없음")
                  + (", 새 페이지 허브 링크 있음" if new_pages else ""))
        print(f"공통 시험: {', '.join(pages) or '(화면 파일 없음)'} — 사진 {shots}")
        if old:
            print("ℹ main 에도 있던 흠 — 합치기는 막지 않음, 「제안」으로 적을 것:\n" + "\n".join("  - " + p for p in old))
        if problems:
            print("❌ 걸림 — 합치지 않음. 고쳐서 다시(돌려보내기는 안내서 9번):\n" + "\n".join("  - " + p for p in problems))
            return
        print("✅ 공통 시험 통과 (" + detail + ") — 정답 흐름 같은 그 페이지만의 시험은 총괄이 따로 본다")
        if "--no-merge" in args:
            return
        if kind == "gitlab" and gitlab_token():
            try:
                mr = merge_gitlab(repo, path, mr)
            except RuntimeError as exc:
                sys.exit(str(exc))
        if kind == "github" and shutil.which("gh"):   # GitHub 는 이 PC 의 gh 로그인으로 직접 합침(교사 PC 총괄, my-skills 규칙)
            r = subprocess.run(["gh", "pr", "merge", str(iid), "--repo", path, "--merge", "--match-head-commit", mr["sha"],
                                "--delete-branch"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            if r.returncode:
                sys.exit(f"gh 로 합치지 못함: {fm.short(r.stderr.strip(), 200)}")
            mr = get_mr(kind, path, iid)
        if mr["state"] == "opened" and not (kind == "gitlab" and gitlab_token()):
            state = fm.call("GET", "/api/state")
            card = card_by_worker(state, opt("--worker") or worker_of_title(mr["title"]))
            if not card:
                sys.exit("합쳐 줄 작업자를 못 찾음 — --worker 이름(GitLab 커넥터 있는 claude.ai 계정)")
            if card.get("pause"):
                sys.exit(f"{card.get('name')} 은 사용량 대기({card.get('pause')}) — 같은 그룹의 다른 작업자를 --worker 로")
            dp = fm.drafts_path()
            extra = merge_draft(card, iid, mr["sha"], detail, mr["title"])
            fm.update_drafts(lambda cur: (cur or fm.DRAFTS_HEAD) + extra, dp)
            fm.cmd_send([str(card.get("name"))])
            print("합쳐지길 기다림(최대 20분)…", flush=True)
            mr = wait_merged(kind, path, iid, 20)
        if mr["state"] != "merged":
            sys.exit(f"⌛ 아직 {mr['state']} — 작업자 답을 chat 으로 보고 다시 finish {group} {iid} --no-merge")
    if mr["state"] != "merged":
        sys.exit(f"MR !{iid} 은 {mr['state']} — 합쳐진 것만 배포 확인")
    print(f"✅ 합쳐짐 — 합친 커밋 {str(mr.get('merge_sha') or '')[:8]}")
    git(repo, "fetch", "-q", "origin", "main")
    if not files and mr.get("merge_sha"):
        diff_out = git(repo, "diff", "--name-status", f"{mr['merge_sha']}^1", mr["merge_sha"], check=False)
        files = [(ln[0], ln.split("\t")[-1]) for ln in diff_out.splitlines() if "\t" in ln]
    if not files:
        files = mr_changes(kind, path, iid)
    test_only = bool(files) and all(is_test_or_doc(f) for _, f in files)
    site = opt("--site") or site_of(group)
    served = [] if test_only else [f for s, f in files if s != "D" and not f.startswith("docs/") and f.split(".")[-1] in ("html", "js", "css", "json")]
    deploy = "시험 전용 — 실기기 확인 없음" if test_only else "운영 주소 모름(--site)"
    if site and served:
        for _ in range(10):   # Vercel 빌드에 1~3분
            bad = live_matches(repo, site, served)
            if not bad:
                break
            time.sleep(30)
        deploy = f"운영({site}) 파일 {len(served)}개 = main" if not bad else "⚠ " + "; ".join(bad)
    ci = ""
    if kind == "gitlab":
        try:
            pipe = api_get(kind, path, "/pipelines?ref=main&per_page=1")[0]
            ci = f"main 파이프라인 {pipe['status']}"
            if pipe["status"] == "failed":
                reasons = {j.get("failure_reason") for j in api_get(kind, path, f"/pipelines/{pipe['id']}/jobs") if j.get("status") == "failed"}
                ci += f"({', '.join(r for r in reasons if r)})" + (" — CI 분 소진, 코드 탓 아님(GitLab Pages 는 옛 화면)" if "ci_quota_exceeded" in reasons else "")
        except (OSError, ValueError, KeyError, IndexError):
            ci = "CI 상태 못 읽음"
    print(f"배포: {deploy} · {ci}")
    if "--no-record" in args or not tid:
        return
    now = datetime.now()
    sha7 = str(mr.get("merge_sha") or "")[:7]
    detail_txt = detail or "합친 뒤 확인"
    # 선생님 확인은 꼭 필요할 때만(교사 결정 2026-12-18): MR 제목·설명에 '선생님 확인'·👀 이 있거나 --teacher,
    # 또는 배포를 확인하지 못했을 때(운영 주소 모름·운영이 main 과 다름·CI 실패). 아니면 합친 사람이 바로 완료.
    mr_body = mr.get("body") or ""
    _, check_note = _teacher_check_note(mr_body)
    mr_text = f"{mr.get('title') or ''}\n" + re.sub(r"(?m)^[^\n]*선생님\s*확인\s*[:：][^\n]*$", "", mr_body)
    asked = "--teacher" in args or "선생님 확인" in mr_text or "👀" in mr_text
    ci_bad = "failed" in ci and "CI 분 소진" not in ci
    verified = deploy.startswith("운영(") and not ci_bad
    if test_only and not asked:
        status = f"완료({now:%m-%d} 합침 MR !{iid} → {sha7}, 시험 전용 — 실기기 확인 없음. 공통 시험 🧪 {detail_txt})"
        tail_log = f"- {now:%Y-%m-%d %H:%M} {tid} 마무리 — {deploy} · {ci}"
        tag = "완료"
    elif verified and not asked:
        status = f"완료({now:%m-%d} 합침 MR !{iid} → {sha7}, {deploy}. 공통 시험 🧪 {detail_txt})"
        tail_log = f"- {now:%Y-%m-%d %H:%M} {tid} 배포 확인 — {deploy} · {ci}"
        tag = "완료"
    else:
        why = "MR 에 선생님 확인 표시" if asked else "배포를 확인 못 함"
        status = f"선생님({now:%m-%d} 합침 MR !{iid} → {sha7}, {deploy}. 공통 시험 🧪 {detail_txt}. 선생님 실기기 확인 ⏳ — {why})"
        tail_log = f"- {now:%Y-%m-%d %H:%M} {tid} 배포 확인 — {deploy} · {ci}. 남은 것: 선생님 실기기 확인 ⏳"
        tag = "선생님"
    if tag == "완료" and check_note:
        status += f" — 볼 것: {check_note}"
    lines = [f"- {now:%Y-%m-%d %H:%M} {tid} 합침 (MR !{iid}, 가지 마지막 커밋 {str(mr.get('sha') or '')[:8]}, 합친 커밋 {str(mr.get('merge_sha') or '')[:8]}) — finish",
             tail_log]
    try:
        print(f"기록: TASKS {tid} 「{tag}」·일지 — main 커밋 {record(repo, tid, status, lines)}")
    except (RuntimeError, ValueError) as exc:
        print(f"⚠ 기록 못 함: {exc} — 손으로 TASKS·일지")
    worker = opt("--worker") or worker_of_title(mr.get("title") or "")
    try:
        skill_used = assigned_skill(worker, tid)
    except (OSError, ValueError):
        skill_used = ""
    note = finish_skill_note(tid, worker, skill_used)
    if note:
        print(note)
