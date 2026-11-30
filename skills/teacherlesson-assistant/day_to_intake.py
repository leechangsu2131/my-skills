"""방과 후 녹음 → 하루 기록 inbox (T119, ISSUE-055 ④): 그날 '방과 후' 구간을 받아써서 personal-daily-intake 의 inbox 에 덧붙인다.

    python day_to_intake.py                     # 오늘
    python day_to_intake.py --date 2026-11-30
    python day_to_intake.py --no-transcribe     # 이미 받아쓴 글(.transcript.json)만 쓰기

- 읽는 것(데이터 폴더): T116 의 day_split/<날짜>.json 의 '방과 후' 구간, 녹음 day_audio/<날짜>/<파일>
  (받아쓴 글 <녹음>.transcript.json 이 있으면 그대로 쓰고, 없으면 faster-whisper 로 받아써 그 옆에 저장)
- 쓰는 것: personal-daily-intake 데이터 폴더 inbox/<날짜>.md 의 `## 방과 후 녹음` 절. 그날 파일이 있으면 그 뒤에 덧붙이고,
  없으면 앞머리(date)와 함께 새로 만든다. 같은 구간은 표시(<!-- day-to-intake: … -->)로 알아봐 두 번 넣지 않는다.
  이미 처리해 done/ 에 옮겨진 날이면 새 파일(<날짜>-2.md …)로 둔다. **personal-daily-intake 코드는 고치지 않는다**
  (이 파일을 plan → apply 하면 그 스킬이 갈래를 나눈다).
- 받아쓴 글에는 학생 말·이름이 들어갈 수 있다. 이 PC 의 데이터 폴더에만 쓰고, 터미널에는 줄 수만 낸다.
- 영상 구간(day_split 의 "영상")에 걸친 말은 넣지 않는다.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from datetime import date, datetime, timedelta

SKILL_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(next(p / "_shared" for p in SKILL_DIR.parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402
sys.path.insert(0, str(SKILL_DIR))
import day_split  # noqa: E402  (조각 시작 시각 읽기)
import transcribe  # noqa: E402  (받아쓰기·Unavailable)

SKILL = "teacherlesson-assistant"
INTAKE_SKILL = "personal-daily-intake"
KIND = "방과 후"
SECTION = "## 방과 후 녹음"
MARK = "day-to-intake"


class IntakeError(Exception):
    pass


def segment_id(day: str, seg: dict) -> str:
    return f"{day} {seg['시작']}-{seg['끝']}"


def _clock(day: date, text: str) -> datetime:
    h, m, s = (int(x) for x in text.split(":"))
    return datetime(day.year, day.month, day.day) + timedelta(hours=h, minutes=m, seconds=s)


def _in_video(moment: datetime, day: date, ranges) -> bool:
    for a, b in ranges or []:
        begin, end = _clock(day, a), _clock(day, b)
        if end <= begin:  # 자정에서 끝나는 영상("00:00:00")
            end += timedelta(days=1)
        if begin <= moment < end:
            return True
    return False


def load_split(data: pathlib.Path, day: date) -> dict:
    path = data / "day_split" / f"{day.isoformat()}.json"
    try:
        table = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise IntakeError(f"{path.name} 이 없어요 — 먼저 python day_split.py --date {day.isoformat()} 로 나누기 표를 만드세요.") from exc
    except (OSError, ValueError) as exc:
        raise IntakeError(f"{path.name} 을 읽지 못했어요.") from exc
    if not isinstance(table, dict) or not isinstance(table.get("구간"), list):
        raise IntakeError(f"{path.name} 모양이 달라요.")
    return table


def segment_segments(day: date, folder: pathlib.Path, seg: dict, transcriber, notes: list[str]) -> list[dict]:
    """구간이 쓰는 녹음 조각들의 받아쓴 말 → [{"at": datetime, "text": 글}] (시각순). 구간 밖 말·빈 글은 뺀다."""
    lines = []
    for piece in seg.get("조각", []):
        name = piece.get("파일")
        path = folder / name if isinstance(name, str) else None
        if path is None or path.parent != folder or not path.is_file():
            notes.append(f"녹음 조각 {name} 을 찾지 못했어요.")
            continue
        sidecar = path.with_name(path.stem + ".transcript.json")
        segments = None
        if sidecar.is_file():
            try:
                doc = json.loads(sidecar.read_text(encoding="utf-8-sig"))
                segments = doc.get("segments") if isinstance(doc, dict) else None
            except (OSError, ValueError):
                segments = None
        if not isinstance(segments, list):
            if transcriber is None:
                notes.append(f"{name}: 받아쓴 글이 없어 건너뛰었어요(--no-transcribe).")
                continue
            segments = transcriber(path)
            sidecar.write_text(json.dumps({"recording": path.name, "segments": segments}, ensure_ascii=False, indent=1), encoding="utf-8")
        start = day_split.piece_start(day, name)
        if start is None:
            notes.append(f"{name}: 파일 이름에서 시작 시각을 못 읽었어요.")
            continue
        lo, hi = float(piece.get("시작초", 0)), float(piece.get("끝초", 0))
        for item in segments:
            try:
                begin, finish = float(item["start"]), float(item["end"])
            except (KeyError, TypeError, ValueError):
                continue
            text = " ".join(str(item.get("text") or "").split())
            if text and finish > lo and begin < hi:
                lines.append({"at": start + timedelta(seconds=begin), "text": text})
    lines.sort(key=lambda x: x["at"])
    return lines


def render_block(day: date, seg: dict, lines: list[dict], video_skipped: int) -> str:
    key = segment_id(day.isoformat(), seg)
    out = [f"<!-- {MARK}: {key} -->", f"### {seg['시작'][:5]} ~ {seg['끝'][:5]}"]
    if video_skipped:
        out.append(f"(영상이 재생된 때의 말 {video_skipped}줄은 뺐어요.)")
    out += [f"[{line['at']:%H:%M:%S}] {line['text']}" for line in lines] or ["(받아쓴 말이 없어요.)"]
    return "\n".join(out) + "\n"


def target_file(inbox: pathlib.Path, day: str) -> pathlib.Path:
    """그날 inbox 파일. 있으면 그것, done/ 으로 이미 옮겨진 날이면 -2, -3 … 새 파일."""
    plain = inbox / f"{day}.md"
    if plain.exists():
        return plain
    if not (inbox / "done" / plain.name).exists():
        return plain
    n = 2
    while True:
        candidate = inbox / f"{day}-{n}.md"
        if candidate.exists() or not (inbox / "done" / candidate.name).exists():
            return candidate
        n += 1


def _read(path: pathlib.Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:  # 메모장 ANSI(cp949)로 저장한 파일 — 건드리지 않는다
        raise IntakeError(f"{path.name} 은 UTF-8 이 아니라서 읽지 않았어요(파일은 그대로예요). UTF-8 로 다시 저장해 주세요.") from exc


def _same_day_files(inbox: pathlib.Path, stamp: str) -> list[pathlib.Path]:
    pattern = re.compile(rf"{stamp}(-\d+)?\.md")
    found = []
    for folder in (inbox, inbox / "done"):
        if folder.is_dir():
            found += [p for p in sorted(folder.iterdir()) if p.is_file() and pattern.fullmatch(p.name)]
    return found


def _line_text(line: dict) -> str:
    return f"[{line['at']:%H:%M:%S}] {line['text']}"


def append_blocks(inbox: pathlib.Path, day: date, blocks: list[dict]) -> tuple[pathlib.Path, int, int]:
    """blocks = [{"seg":구간, "lines":[...], "video":빠진 줄 수}]. 이미 들어 있는 줄(inbox·done 의 그날 파일 전부)은 빼고,
    새 줄이 있는 구간만 덧붙인다 — 구간 시각이 바뀌어도(표를 다시 만들어도) 같은 말이 두 번 들어가지 않는다.
    돌려주는 값: (파일, 새로 넣은 구간 수, 새로 넣은 줄 수)."""
    stamp = day.isoformat()
    inbox.mkdir(parents=True, exist_ok=True)
    seen = set()
    for path in _same_day_files(inbox, stamp):
        seen.update(line.strip() for line in _read(path).splitlines())
    parts, lines_added = [], 0
    for block in blocks:
        fresh = [x for x in block["lines"] if _line_text(x) not in seen]
        if not fresh:  # 받아쓴 말이 없거나 모두 이미 있음 → 넣지 않는다(나중에 받아쓰면 채워짐)
            continue
        parts.append(render_block(day, block["seg"], fresh, block["video"]))
        lines_added += len(fresh)
    target = target_file(inbox, stamp)
    if not parts:
        return target, 0, 0
    body = "\n".join(parts)
    if target.exists():
        text = _read(target)
        gap = "" if text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
        head = "" if re.search(rf"^{re.escape(SECTION)}\s*$", text, flags=re.M) else f"{SECTION}\n\n"
        new_text = text + gap + head + body
    else:
        new_text = f"---\ndate: {stamp}\nsource: day-recording\n---\n# {stamp} 방과 후 녹음\n\n{SECTION}\n\n{body}"
    tmp = target.with_name(target.name + ".tmp")  # 쓰다 끊겨도 기존 파일이 비지 않게 임시 파일 → 바꾸기
    tmp.write_text(new_text, encoding="utf-8")
    tmp.replace(target)
    return target, len(parts), lines_added


def run(day: date, data: pathlib.Path, intake_data: pathlib.Path, transcriber, notes: list[str] | None = None) -> dict:
    notes = [] if notes is None else notes
    table = load_split(data, day)
    segs = [s for s in table["구간"] if isinstance(s, dict) and s.get("종류") == KIND]
    if not segs:
        raise IntakeError("그날 '방과 후' 구간이 없어요(나누기 표에 방과 후가 없음).")
    folder = data / "day_audio" / day.isoformat()
    blocks = []
    try:
        for seg in segs:
            lines = segment_segments(day, folder, seg, transcriber, notes)
            kept = [x for x in lines if not _in_video(x["at"], day, seg.get("영상"))]
            blocks.append({"seg": seg, "lines": kept, "video": len(lines) - len(kept)})
        target, added, total = append_blocks(intake_data / "inbox", day, blocks)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise IntakeError(f"나누기 표의 방과 후 구간 모양이 달라요({type(exc).__name__}).") from exc
    return {"파일": target, "구간": len(segs), "새로넣은구간": added, "줄수": total, "알림": notes,
            "받아쓴줄": sum(len(b["lines"]) for b in blocks)}  # 영상 빼고 넣을 수 있었던 줄(이미 넣은 줄 포함)


def main(argv=None, transcriber=None, data: pathlib.Path | None = None, intake_data: pathlib.Path | None = None) -> int:
    parser = argparse.ArgumentParser(description="방과 후 녹음을 받아써 하루 기록 inbox 에 덧붙임")
    parser.add_argument("--date", type=date.fromisoformat, default=date.today(), help="YYYY-MM-DD (기본: 오늘)")
    parser.add_argument("--no-transcribe", action="store_true", help="새로 받아쓰지 않고 이미 있는 글만")
    args = parser.parse_args(argv)
    data = data or data_dir(SKILL)
    intake_data = intake_data or data_dir(INTAKE_SKILL)
    try:
        if transcriber is None and not args.no_transcribe:
            transcriber = transcribe.load_transcriber()
        result = run(args.date, data, intake_data, transcriber)
    except transcribe.Unavailable as exc:
        print(f"⚠ {exc}", file=sys.stderr)
        return 1
    except IntakeError as exc:
        print(f"⚠ {exc}", file=sys.stderr)
        return 1
    for note in result["알림"]:
        print(f"알림: {note}")
    if result["새로넣은구간"]:
        print(f"{args.date}: 방과 후 {result['새로넣은구간']}구간·{result['줄수']}줄을 {result['파일'].name} 에 덧붙였어요. 다음: python intake.py plan")
        print("⚠ 이 글은 apply 하면 볼트 daily 노트로 들어가요 — 학생 말·이름이 있으면 apply 전에 파일을 열어 확인하세요.")
    elif result["받아쓴줄"]:
        print(f"{args.date}: 이미 넣은 구간이에요. 새로 덧붙이지 않았어요 ({result['파일'].name}).")
    else:
        print(f"{args.date}: 덧붙일 말이 없어요(받아쓴 글이 없거나, 말이 없거나, 영상 때의 말뿐). 아무것도 넣지 않았어요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
