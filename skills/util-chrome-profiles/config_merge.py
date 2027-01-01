"""여러 PC 가 함께 쓰는 config.json 을 저장할 때 '이 PC 가 바꾼 것만' 반영한다(ISSUE-033).

매니저는 켤 때 읽은 설정을 메모리에 들고 있다가 저장한다. 예전에는 메모리 값으로 파일 전체를 덮어써서,
오래 켜 둔 다른 PC 가 저장하면 이 PC 에서 바꾼 그룹 배치가 사라졌다.

이제 세 가지를 비교한다(3-way merge).
- base: 이 PC 가 마지막으로 읽었거나 쓴 파일 내용
- ours: 지금 이 PC 메모리 값(cfg_to_file 결과)
- disk: 저장 직전에 다시 읽은 파일 내용
ours 가 base 와 같으면 이 PC 는 그 값을 바꾸지 않았으므로 disk 를 따른다. 다르면 이 PC 값을 쓴다.
그룹은 '계정(sid) → 그룹 이름' 배치로 바꿔 계정마다 비교한다.

로그인 안 한 프로필의 '이 PC 폴더 → 계정 아이디' 연결(profile_links.json)도 여기서 다룬다.
연결은 PC 마다 다르므로 OneDrive 가 아니라 이 PC 데이터 폴더에 둔다.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import shared_json

UNGROUPED = "미분류"
_MISSING = object()


# ───────────────────────── 3-way 병합 ─────────────────────────
def merge_values(base, ours, disk):
    """dict 는 키마다, 그 밖의 값은 통째로 비교한다. _MISSING 은 '없음'."""
    if ours == base:
        return disk
    if isinstance(ours, dict) and isinstance(disk, dict):
        base_d = base if isinstance(base, dict) else {}
        out = {}
        for key in list(ours) + [k for k in disk if k not in ours] + [k for k in base_d if k not in ours and k not in disk]:
            value = merge_values(base_d.get(key, _MISSING), ours.get(key, _MISSING), disk.get(key, _MISSING))
            if value is not _MISSING:
                out[key] = value
        return out
    if base is _MISSING and ours is not _MISSING and disk is not _MISSING and disk != ours:
        return ours   # 두 PC 가 같은 항목을 새로 만듦: 지금 저장하는 쪽이 이긴다
    if ours is _MISSING and disk is not _MISSING and disk != base:
        return disk   # 이 PC 는 지웠지만 다른 PC 가 그 사이 바꿈: 바뀐 값을 살린다
    return ours


def _assignments(groups) -> tuple[list[str], dict[str, str]]:
    names, where = [], {}
    for group in groups if isinstance(groups, list) else []:
        if not isinstance(group, dict) or not isinstance(group.get("name"), str):
            continue
        if group["name"] not in names:
            names.append(group["name"])
        for sid in group.get("profiles") or []:
            if isinstance(sid, str):
                where.setdefault(sid, group["name"])
    return names, where


def merge_groups(base, ours, disk) -> list[dict]:
    """그룹 목록과 계정 배치를 따로 병합한다."""
    base_names, base_at = _assignments(base)
    our_names, our_at = _assignments(ours)
    disk_names, disk_at = _assignments(disk)
    if our_names == base_names:
        names = list(disk_names)
    else:   # 이 PC 가 그룹을 만들거나 지우거나 이름·순서를 바꿈. 다른 PC 가 지운 그룹은 빼고, 새로 만든 그룹은 붙인다
        names = [n for n in our_names if n in disk_names or n not in base_names]
        names += [n for n in disk_names if n not in base_names and n not in names]
    if not names:
        names = [UNGROUPED]
    chosen: dict[str, str] = {}
    order = list(our_at) + list(disk_at) + list(base_at)   # 그룹 안 순서: 이 PC 순서 먼저
    for sid in order:
        if sid in chosen:
            continue
        b, o, d = base_at.get(sid), our_at.get(sid), disk_at.get(sid)
        if o == b:
            pick = d
        elif b is None and o == UNGROUPED and d is not None:
            pick = d   # 이 PC 에 새로 보인 계정을 미분류에 넣었을 뿐: 다른 PC 가 정한 그룹을 따른다
        elif o is None and d != b:
            pick = d   # 이 PC 는 뺐지만 다른 PC 가 그 사이 다른 그룹으로 옮김
        else:
            pick = o
        if pick is None:
            continue
        if pick not in names:   # 그룹이 지워졌거나 이름이 바뀜
            pick = UNGROUPED
            if UNGROUPED not in names:
                names.insert(0, UNGROUPED)
        chosen[sid] = pick
    lists = [{g["name"]: g.get("profiles") or [] for g in src if isinstance(g, dict) and "name" in g}
             for src in (ours, disk, base) if isinstance(src, list)]
    members = {name: [] for name in names}
    for name in names:   # 그룹 안 순서: 이 PC 목록 → 공유본 목록 → 예전 목록
        for src in lists:
            for sid in src.get(name, []):
                if chosen.get(sid) == name and sid not in members[name]:
                    members[name].append(sid)
    for sid in order:   # 지워지거나 이름이 바뀐 그룹에서 옮겨 온 계정
        if sid in chosen and sid not in members[chosen[sid]]:
            members[chosen[sid]].append(sid)
    return [{"name": name, "profiles": members[name]} for name in names]


# ───────────────────────── 소진으로 닫은 기록: 늦은 쪽이 이긴다 (ISSUE-065) ─────────────────────────
# OneDrive 는 두 PC(또는 한 PC 의 잦은 저장)가 부딪히면 새 내용을 config-<PC>-N.json 사본으로 빼고 옛 내용을 되돌려 놓는다.
# 3-way 병합은 그걸 '다른 PC 가 지웠다'로 받아들여 소진 기록이 사라졌다. 그래서 closed_states 는
# - 지우지 않고 다시 열었을 때 'opened' 시각을 적어 두고(closed_state 는 이걸 '기록 없음'으로 본다)
# - 합칠 때 base 를 보지 않고 ours·disk·사본을 모두 모아 계정마다 시각(at·opened 중 늦은 것)이 늦은 쪽을 고른다.
# 키가 빠진 쪽은 '지움'이 아니라 '모름'이라, 되돌려진 파일이 와도 켜진 매니저가 다시 채워 넣는다.
CLOSED_KEEP_DAYS = 14       # 'opened' 표시를 이만큼 지나면 지운다
CONFLICT_ABSORB_DAYS = 3    # 충돌 사본에서는 이만큼 안의 기록만 주워 온다(표시를 지운 뒤 옛 기록이 되살아나지 않게)


def closed_stamp(record) -> str:
    """기록의 마지막 시각(ISO 분 단위 글자라 글자 비교로 순서가 맞다)."""
    if not isinstance(record, dict):
        return ""
    return max(str(record.get(k) or "") for k in ("at", "opened", "tried"))   # tried: 열고 이어서를 시도한 때(ISSUE-077)


def merge_closed_states(*sources, now: datetime | None = None) -> dict:
    """계정마다 시각이 늦은 기록을 고른다. 같으면 앞쪽 source. 오래된 'opened' 표시는 버린다."""
    out: dict = {}
    for src in sources:
        if not isinstance(src, dict):
            continue
        for sid, record in src.items():
            if isinstance(record, dict) and (sid not in out or closed_stamp(record) > closed_stamp(out[sid])):
                out[sid] = record
    cutoff = ((now or datetime.now()) - timedelta(days=CLOSED_KEEP_DAYS)).isoformat(timespec="minutes")
    return {sid: r for sid, r in out.items() if not (r.get("opened") and closed_stamp(r) < cutoff)}


def conflict_copies(path: Path) -> list[Path]:
    """OneDrive 충돌 사본: config.json 옆의 config-<PC 이름>[-번호].json."""
    return [p for p, _mtime in conflict_stamps(path)]


def conflict_stamps(path: Path) -> list[tuple[Path, float]]:
    """충돌 사본과 고친 시각. 폴더를 한 번만 읽는다 — 5초마다 부르는데 사본마다 따로 물으면 수십 개라 50~190ms 멈췄다(ISSUE-201)."""
    path = Path(path)
    head, tail = f"{path.stem}-".lower(), path.suffix.lower()
    try:
        with os.scandir(path.parent) as entries:
            return sorted((Path(e.path), e.stat().st_mtime) for e in entries
                          if e.name.lower().startswith(head) and e.name.lower().endswith(tail) and e.is_file())
    except OSError:
        return []


def recent_copies(stamps: list[tuple[Path, float]], now: datetime | None = None) -> list[Path]:
    """주워 올 기록(CONFLICT_ABSORB_DAYS 안)이 있을 수 있는 사본만. 오래된 것까지 다 읽으면 켤 때마다 0.5초 멈췄다(39개, ISSUE-266).
    PC 끼리 시계가 다를 수 있어 하루 더 본다."""
    cutoff = ((now or datetime.now()) - timedelta(days=CONFLICT_ABSORB_DAYS + 1)).timestamp()
    return [path for path, mtime in stamps if mtime >= cutoff]


def absorb_conflict_closed(closed: dict | None, copies, now: datetime | None = None) -> tuple[dict, list[str]]:
    """충돌 사본에만 남은 최근 소진 기록·'opened' 표시를 합친다. (합친 closed_states, 바뀐 sid 목록)."""
    now = now or datetime.now()
    cutoff = (now - timedelta(days=CONFLICT_ABSORB_DAYS)).isoformat(timespec="minutes")
    closed = closed if isinstance(closed, dict) else {}
    found: dict = {}
    for copy_path in copies:
        data = read_json(copy_path)
        records = data.get("closed_states") if isinstance(data, dict) else None
        if isinstance(records, dict):
            found = merge_closed_states(found, {s: r for s, r in records.items()
                                                if isinstance(r, dict) and closed_stamp(r) >= cutoff}, now=now)
    merged = merge_closed_states(closed, found, now=now)
    return merged, [sid for sid in merged if merged[sid] != closed.get(sid)]


def changed_paths(base: dict | None, ours: dict) -> dict[str, tuple[bool, object]]:
    """Return changed paths and their values (present=False represents deletion)."""
    base = base if isinstance(base, dict) else {}
    ours = ours if isinstance(ours, dict) else {}
    changes: dict[str, tuple[bool, object]] = {}

    def walk(old, new, prefix=""):
        if isinstance(old, dict) and isinstance(new, dict):
            for key in sorted(set(old) | set(new), key=str):
                path = f"{prefix}.{key}" if prefix else str(key)
                if key not in new:
                    changes[path] = (False, None)
                elif key not in old:
                    changes[path] = (True, new[key])
                else:
                    walk(old[key], new[key], path)
        elif old != new:
            changes[prefix] = (True, new)

    walk(base, ours)
    return changes


def merge_config(base: dict | None, ours: dict, disk: dict | None) -> dict:
    """파일에 쓸 최종 설정. disk 를 읽지 못했으면 ours 를 그대로 쓴다."""
    if not isinstance(disk, dict):
        return ours
    base = base if isinstance(base, dict) else {}
    merged = merge_values(base, ours, disk)
    if not isinstance(merged, dict):
        merged = dict(ours)
    merged["groups"] = merge_groups(base.get("groups"), ours.get("groups"), disk.get("groups"))
    if isinstance(ours.get("closed_states"), dict) or isinstance(disk.get("closed_states"), dict):
        merged["closed_states"] = merge_closed_states(ours.get("closed_states"), disk.get("closed_states"))
    if isinstance(ours.get("work_closed"), dict) or isinstance(disk.get("work_closed"), dict):
        import closed_work
        merged["work_closed"] = closed_work.merge(ours.get("work_closed"), disk.get("work_closed"))
    _keep_chat_tasks(merged, ours, disk)
    for key in ("id_version",):
        if key in ours:
            merged[key] = ours[key]
    return merged


def _keep_chat_tasks(merged: dict, ours: dict, disk: dict) -> None:
    """대화에 적은 작업 번호(chat_history tasks)는 목록이라 한쪽이 이긴다 — 두 PC 것을 합쳐 둔다(ISSUE-145)."""
    history = merged.get("chat_history")
    if not isinstance(history, dict):
        return
    for sid, account in history.items():
        for url, rec in (list(account.items()) if isinstance(account, dict) else ()):
            mine, theirs = (list((((side.get("chat_history") or {}).get(sid) or {}).get(url) or {}).get("tasks") or [])
                            for side in (ours, disk))
            both = [t for t in theirs if t not in mine] + mine
            if both and isinstance(rec, dict) and rec.get("tasks") != both[-6:]:
                account[url] = {**rec, "tasks": both[-6:]}


def read_json(path: Path):
    """읽지 못하면(없음·쓰는 중·깨짐) None."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ───────────────────────── 로그인 안 한 프로필 ↔ 계정 아이디 ─────────────────────────
def link_sid(key: str, account: str) -> str | None:
    """사용자가 적은 아이디 → 설정에 쓸 sid. Edge 프로필이면 'edge:' 를 붙인다."""
    account = (account or "").strip().lower()
    for head in ("edge:", "acct:"):
        if account.startswith(head):
            account = account[len(head):].strip()
    if not account or any(ch.isspace() for ch in account):
        return None
    return f"{'edge:' if key.startswith('edge:') else ''}acct:{account}"


def load_links(path: Path, *, seconds: float = 3) -> dict[str, str]:
    data, status = shared_json.read(path, {}, seconds=seconds, valid=lambda v: isinstance(v, dict))
    if status == "failed":
        raise OSError(f"프로필 연결을 읽지 못함: {path}")
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str) and v}


def save_links(path: Path, links: dict[str, str]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    shared_json.write(path, json.dumps(links, ensure_ascii=False, indent=2))


def apply_links(profiles: dict[str, dict], links: dict[str, str],
                account_links: dict[str, str] | None = None) -> dict[str, tuple[str, str]]:
    """프로필마다 설정에 쓸 sid 를 정한다. 원래 sid(브라우저 로그인 이메일, 없으면 폴더 키)는 own_sid 에 남긴다.
    - 로그인한 프로필: 공유 설정 account_links {로그인 sid: Claude 계정 이메일} — 모든 PC 가 같은 값을 따른다(ISSUE-043).
    - 로그인 안 한 프로필: 폴더 이름은 PC 마다 달라 이 PC 의 links {폴더 키: 아이디} 만 쓴다(ISSUE-033).
    이 PC 의 다른 프로필이 이미 쓰는 sid 면 헷갈리지 않게 원래 sid 로 둔다. 바뀐 것 {키: (전, 후)} 를 돌려준다."""
    account_links = account_links if isinstance(account_links, dict) else {}
    want = {}
    for key, info in profiles.items():
        own = info.setdefault("own_sid", info["sid"])
        account = links.get(key) if own == key else account_links.get(own)
        want[key] = (link_sid(key, account) if isinstance(account, str) and account else None) or own
    assigned = {key: info["own_sid"] for key, info in profiles.items()}
    for key in profiles:
        if want[key] != assigned[key] and want[key] not in {s for k, s in assigned.items() if k != key}:
            assigned[key] = want[key]
    changed = {}
    for key, info in profiles.items():
        if info["sid"] != assigned[key]:
            changed[key] = (info["sid"], assigned[key])
            info["sid"] = assigned[key]
    return changed
