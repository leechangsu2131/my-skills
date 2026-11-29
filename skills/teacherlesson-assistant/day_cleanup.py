"""쉬는 시간·점심 녹음 지울 후보 (T118, ISSUE-055 ③): 7일 넘은 쉬는 시간·점심 구간을 '지울 후보'로 보여 준다.

    python day_cleanup.py                 # 후보만 보여 줌 (아무것도 지우지 않음)
    python day_cleanup.py --keep KEY      # 이 구간은 지우지 않고 보관
    python day_cleanup.py --delete        # 후보를 보여 주고, '지우기' 라고 쳐야 지움
    python day_cleanup.py --delete --yes  # 묻지 않고 지움 (화면의 확인창을 거친 뒤 서버가 쓴다)

- 읽는 것(데이터 폴더): T116 의 day_split/<날짜>.json, 보관 표시 day_split/keep.json, 지움 표시 day_split/deleted.json,
  녹음 옆의 받아쓴 글 <녹음>.transcript.json (있으면 구간의 첫 줄을 요약으로)
- **스스로 지우지 않는다.** 지우는 것은 --delete(또는 화면의 '지우기' 확인)를 줄 때만이고, 지울 목록을 먼저 보여 준다.
- 파일 하나를 통째로 지우는 것은 그 파일이 쓰인 **모든** 구간이 지울 구간이고 파일 앞에서 끝까지 구간이 빈틈없이
  이어질 때뿐이다. 수업 구간이나 보관한 구간과 같은 파일이면 파일은 두고 그 구간만 '지움' 표시(deleted.json)한다.
- 받아쓴 글(.transcript.*)은 지우지 않는다(내보내기 사본 export/<이름>.mp3·m4a 는 녹음과 함께 지운다). 지우기 직전에 ffmpeg 로 실제 길이를 다시 재서 표에 없는 뒷소리가 있거나 길이를 못 재면 파일은 두고 구간만 표시한다. 구간 키는 "날짜 시작-끝" (예: 2026-11-20 10:15:00-10:25:00).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from datetime import date, timedelta

SKILL_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(next(p / "_shared" for p in SKILL_DIR.parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402
sys.path.insert(0, str(SKILL_DIR))
import audio_export  # noqa: E402  (ffmpeg 찾기·내보내기 사본 자리)
import day_split  # noqa: E402  (녹음 길이 다시 재기·소리 파일 확장자)

SKILL = "teacherlesson-assistant"
KINDS = ("쉬는 시간", "점심")
KEEP_DAYS = 7  # 이보다 오래된(7일 넘은) 날의 구간만 후보
SPLIT_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")
GAP_SECONDS = 1.0  # 파일 안에서 구간 사이·파일 끝이 이보다 벌어지면 '구간 밖 소리가 있음'으로 본다(표의 초는 반올림 값)
SUMMARY_CHARS = 40


class CleanupError(Exception):
    pass


def _read_json(path: pathlib.Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        raise CleanupError(f"{path.name} 을 읽지 못했어요.") from exc


def _write_json(path: pathlib.Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def segment_key(day: str, seg: dict) -> str:
    return f"{day} {seg['시작']}-{seg['끝']}"


def _key_set(path: pathlib.Path, field: str) -> set[str]:
    data = _read_json(path, {})
    items = data.get(field, []) if isinstance(data, dict) else None
    if not isinstance(items, list):  # 모양이 틀린 표시 파일: 보관 표시를 잃지 않도록 멈춘다
        raise CleanupError(f"{path.name} 모양이 달라요(\"{field}\" 목록이 필요해요).")
    return {k for k in items if isinstance(k, str)}


def load_marks(data: pathlib.Path) -> tuple[set[str], set[str]]:
    """(보관 표시, 지움 표시)."""
    folder = data / "day_split"
    return _key_set(folder / "keep.json", "keep"), _key_set(folder / "deleted.json", "deleted")


def add_keep(data: pathlib.Path, key: str) -> None:
    keep, _ = load_marks(data)
    keep.add(key)
    _write_json(data / "day_split" / "keep.json", {"keep": sorted(keep)})


def remove_keep(data: pathlib.Path, key: str) -> None:
    keep, _ = load_marks(data)
    keep.discard(key)
    _write_json(data / "day_split" / "keep.json", {"keep": sorted(keep)})


def _mark_deleted(data: pathlib.Path, keys) -> None:
    _, deleted = load_marks(data)
    _write_json(data / "day_split" / "deleted.json", {"deleted": sorted(deleted | set(keys))})


def split_days(data: pathlib.Path) -> list[tuple[date, dict]]:
    """day_split/<날짜>.json(T116 표)을 날짜순으로. 못 읽는 것은 뺀다."""
    folder = data / "day_split"
    out = []
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        match = SPLIT_NAME.match(path.name)
        if not match:
            continue
        try:
            day = date.fromisoformat(match.group(1))
            table = _read_json(path, None)
        except (ValueError, CleanupError):
            continue
        if isinstance(table, dict) and isinstance(table.get("구간"), list):
            out.append((day, table))
    return out


def _pieces(seg: dict) -> list[dict]:
    return [p for p in seg.get("조각", []) if isinstance(p, dict) and isinstance(p.get("파일"), str)]


def summary_of(data: pathlib.Path, day: date, seg: dict) -> str:
    """구간 안 받아쓴 글의 첫 줄(없으면 빈 글). 받아쓴 글에는 학생 말이 있을 수 있어 화면·터미널에만 쓰고 파일로 옮기지 않는다."""
    folder = data / "day_audio" / day.isoformat()
    for piece in _pieces(seg):
        sidecar = folder / (pathlib.PurePath(piece["파일"]).stem + ".transcript.json")
        try:
            doc = _read_json(sidecar, None) if sidecar.is_file() else None
        except CleanupError:
            continue  # 받아쓴 글을 못 읽어도 목록은 보여 준다(요약만 빠짐)
        segments = doc.get("segments") if isinstance(doc, dict) else None
        for item in segments if isinstance(segments, list) else []:
            try:
                begin, finish = float(item.get("start", 0)), float(item.get("end", 0))
            except (TypeError, ValueError, AttributeError):
                continue
            text = " ".join(str(item.get("text") or "").split())
            if text and finish > piece.get("시작초", 0) and begin < piece.get("끝초", 0):
                return text if len(text) <= SUMMARY_CHARS else text[:SUMMARY_CHARS] + "…"
    return ""


def _file_plan(table: dict, gone_keys: set[str], day: str) -> tuple[list[str], list[str]]:
    """(통째로 지워도 되는 파일, 지우면 안 되는 파일). gone_keys = 이번에 지울 구간 + 이미 지움 표시한 구간."""
    usage: dict[str, list[tuple[float, float, bool]]] = {}
    for seg in table["구간"]:
        free = segment_key(day, seg) in gone_keys
        for piece in _pieces(seg):
            usage.setdefault(piece["파일"], []).append((float(piece.get("시작초", 0)), float(piece.get("끝초", 0)), free))
    whole, kept = [], []
    for name, spans in usage.items():
        reached, ok = 0.0, all(free for _, _, free in spans)
        for begin, finish, _ in sorted(spans):
            if begin - reached > GAP_SECONDS:  # 구간에 안 든 소리가 있음 → 파일째 지우지 않음
                ok = False
            reached = max(reached, finish)
        (whole if ok else kept).append(name)
    return sorted(whole), sorted(kept)


def candidates(data: pathlib.Path, today: date | None = None, days: int = KEEP_DAYS) -> list[dict]:
    """7일 넘은 쉬는 시간·점심 구간 가운데 보관·지움 표시가 없는 것. 파일 처리 계획도 붙인다."""
    today = today or date.today()
    keep, deleted = load_marks(data)
    out = []
    for day, table in split_days(data):
        if (today - day).days <= days:
            continue
        stamp = day.isoformat()
        try:  # 한 날짜 표가 이상해도 다른 날짜는 보여 준다
            picked = [seg for seg in table["구간"]
                      if seg.get("종류") in KINDS and segment_key(stamp, seg) not in keep | deleted]
            gone = deleted | {segment_key(stamp, seg) for seg in picked}
            whole, kept = _file_plan(table, gone, stamp) if picked else ([], [])
            for seg in picked:
                mine = {p["파일"] for p in _pieces(seg)}
                out.append({"key": segment_key(stamp, seg), "날짜": stamp, "종류": seg["종류"], "시작": seg["시작"], "끝": seg["끝"],
                            "근거": seg.get("근거", ""), "길이초": seg.get("길이초", 0), "요약": summary_of(data, day, seg),
                            "지울파일": sorted(mine & set(whole)), "표시만": sorted(mine & set(kept))})
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
    return out


def real_length(data: pathlib.Path):
    """지우기 직전에 녹음 길이를 다시 재는 함수(ffmpeg). ffmpeg 가 없으면 None 만 돌려줘 파일째 지우지 않는다."""
    try:
        cfg = _read_json(data / "config.json", {})
    except CleanupError:
        cfg = {}
    ffmpeg = audio_export.find_ffmpeg(cfg if isinstance(cfg, dict) else {})
    return (lambda path: day_split.probe_seconds(ffmpeg, path)) if ffmpeg else (lambda path: None)


def _last_second(table: dict, name: str) -> float:
    return max((float(p.get("끝초", 0)) for seg in table["구간"] for p in _pieces(seg) if p["파일"] == name), default=0.0)


def delete_candidates(data: pathlib.Path, keys, today: date | None = None, days: int = KEEP_DAYS, length=None) -> dict:
    """keys 로 고른 구간을 지운다. 지금 후보인 것만 받고(그 밖의 키·경로는 무시), 고른 구간만으로 파일 계획을 다시 세운다.

    파일을 통째로 지우기 직전에 length(path) 로 실제 길이를 다시 재서, 표 끝보다 길면(표에 없는 뒷소리) 지우지 않는다.
    length 가 없으면 ffmpeg 로 잰다. 길이를 못 재면 그 파일은 두고 구간만 표시한다.
    돌려주는 값: {"지운파일": [...], "표시한구간": [...], "건너뜀": [...], "남긴파일": [...]}
    """
    wanted = {k for k in keys if isinstance(k, str)}
    current = [c for c in candidates(data, today, days) if c["key"] in wanted]
    skipped = sorted(wanted - {c["key"] for c in current})
    _, already = load_marks(data)
    tables = {day.isoformat(): table for day, table in split_days(data)}
    measure = length or real_length(data)
    removed: list[str] = []
    left: list[str] = []
    failed_keys: set[str] = set()
    for day in sorted({c["날짜"] for c in current}):
        chosen = {c["key"] for c in current if c["날짜"] == day}
        table = tables[day]
        whole, _ = _file_plan(table, already | chosen, day)  # 안 고른 후보 구간이 쓰는 파일은 남는다
        mine = {p["파일"] for c in current if c["날짜"] == day for p in _pieces(_segment(table, c["key"], day))}
        folder = data / "day_audio" / day
        for name in sorted(mine):
            target = folder / name
            if name not in whole:
                left.append(f"{day}/{name}")
                continue
            if (target.parent != folder or target.suffix.lower() not in day_split.AUDIO_EXTS
                    or target.is_symlink() or not target.is_file()):
                continue  # 경로가 섞였거나 소리 파일이 아니거나 이미 없는 파일
            seconds = measure(target)
            if not seconds or seconds - _last_second(table, name) > GAP_SECONDS:
                left.append(f"{day}/{name}")  # 길이를 못 쟀거나 표 끝 뒤에 소리가 더 있음
                continue
            try:
                target.unlink()
                (folder / "export" / (target.stem + ".mp3")).unlink(missing_ok=True)  # 내보내기 사본(T99)
                (folder / "export" / (target.stem + ".m4a")).unlink(missing_ok=True)
            except OSError as exc:  # 다른 프로그램이 열고 있는 등 — 이 구간은 표시하지 않아 다음에 다시 나온다
                failed_keys.update(c["key"] for c in current if c["날짜"] == day and name in c["지울파일"])
                skipped.append(f"{day}/{name} ({type(exc).__name__})")
                continue
            removed.append(f"{day}/{name}")
    marked = [c["key"] for c in current if c["key"] not in failed_keys]
    if marked:
        _mark_deleted(data, marked)
    return {"지운파일": removed, "표시한구간": marked, "건너뜀": skipped, "남긴파일": sorted(set(left))}


def _segment(table: dict, key: str, day: str) -> dict:
    return next(seg for seg in table["구간"] if segment_key(day, seg) == key)


def to_text(items: list[dict]) -> str:
    if not items:
        return "지울 후보가 없어요 (7일 넘은 쉬는 시간·점심 구간이 없거나 모두 보관·정리됨)."
    lines = [f"지울 후보 {len(items)}개:"]
    for c in items:
        extra = f" — {c['요약']}" if c["요약"] else ""
        lines.append(f"- {c['날짜']} {c['종류']}({c.get('근거', '')}) {c['시작']}~{c['끝']} ({c['길이초'] // 60}분) 파일 지움 {len(c['지울파일'])}개 · 표시만 {len(c['표시만'])}개{extra}")
    return "\n".join(lines)


def main(argv=None, today: date | None = None, ask=input, data: pathlib.Path | None = None, length=None) -> int:
    parser = argparse.ArgumentParser(description="쉬는 시간·점심 녹음 지울 후보 (기본: 보여 주기만)")
    parser.add_argument("--keep", metavar="KEY", help="이 구간은 보관(후보에서 뺌)")
    parser.add_argument("--unkeep", metavar="KEY", help="보관 표시를 풂")
    parser.add_argument("--delete", action="store_true", help="후보를 지움 (목록을 보여 주고 '지우기' 확인)")
    parser.add_argument("--yes", action="store_true", help="--delete 의 확인을 건너뜀")
    args = parser.parse_args(argv)
    data = data or data_dir(SKILL)
    try:
        if args.keep:
            add_keep(data, args.keep)
            print(f"보관: {args.keep}")
            return 0
        if args.unkeep:
            remove_keep(data, args.unkeep)
            print(f"보관 풂: {args.unkeep}")
            return 0
        items = candidates(data, today)
        print(to_text(items))
        if not args.delete or not items:
            return 0
        if not args.yes and ask("위 구간을 지우려면 '지우기' 라고 쓰세요: ").strip() != "지우기":
            print("지우지 않았어요.")
            return 0
        result = delete_candidates(data, [c["key"] for c in items], today, length=length)
        print(f"지운 파일 {len(result['지운파일'])}개 · 지움 표시한 구간 {len(result['표시한구간'])}개 · 두거나 못 지운 것 {len(result['남긴파일']) + len(result['건너뜀'])}개")
        return 0
    except CleanupError as exc:
        print(f"⚠ {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
