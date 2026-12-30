"""로컬 녹음을 클로바 노트로 전사한다."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent
SHARED = next(p / "_shared" for p in SKILL_DIR.parents if (p / "_shared" / "skill_env.py").is_file())
sys.path.insert(0, str(SHARED))
import skill_env  # noqa: E402

MAX_MINUTES = 180  # personal-knowledge-inbox 문서의 클로바 화면 안내값
SHORT_END_SECONDS = 30
CLOVA_EXTENSIONS = {".m4a", ".mp3", ".aac", ".amr", ".wav"}  # 2026-12-29 업로드 화면 input[accept]


def _clova_module():
    """기존 구현을 가져온다. 클로바 코드를 복제하지 않는다."""
    path = SKILL_DIR.parent / "personal-knowledge-inbox" / "clova.py"
    spec = importlib.util.spec_from_file_location("my_skills_personal_knowledge_clova", path)
    if not spec or not spec.loader:
        raise RuntimeError(f"클로바 구현을 불러오지 못했어요: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def audio_duration(path: Path) -> float:
    """WAV 기본 지원, 그 밖에는 기존 오디오 도구가 찾은 ffmpeg로 길이를 확인한다."""
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, OSError, EOFError, ZeroDivisionError):
        pass
    try:
        spec = importlib.util.spec_from_file_location("teacherlesson_audio_export", SKILL_DIR.parent / "teacherlesson-assistant" / "audio_export.py")
        if not spec or not spec.loader:
            raise ValueError("길이 측정 도구를 불러오지 못했어요.")
        audio_export = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audio_export)
        ffmpeg = audio_export.find_ffmpeg({})
        if not ffmpeg:
            raise ValueError("녹음 길이를 확인할 ffmpeg가 없어요. WAV 파일인지 확인해 주세요.")
        p = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
        if not match:
            # 브라우저 녹음 WebM은 Duration: N/A로 끝날 수 있다. 패킷 시각으로 길이를 구한다.
            try:
                import av
                with av.open(str(path)) as media:
                    streams = [stream for stream in media.streams if stream.type == "audio"]
                    if not streams:
                        raise ValueError("오디오 트랙이 없어요.")
                    ends = []
                    for packet in media.demux(*streams):
                        if packet.pts is not None and packet.time_base is not None:
                            ends.append(float(packet.pts * packet.time_base) +
                                        float((packet.duration or 0) * packet.time_base))
                    if ends and max(ends) > 0:
                        return max(ends)
            except (ImportError, OSError, ValueError, RuntimeError):
                pass
            raise ValueError("녹음 길이를 확인하지 못했어요. 파일 형식을 확인해 주세요.")
        h, m, s = match.groups()
        return int(h) * 3600 + int(m) * 60 + float(s)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("녹음 길이를 확인하지 못했어요. 파일 형식을 확인해 주세요.") from exc


def _hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def _state_path() -> Path:
    return skill_env.data_dir("util-transcribe") / "notes_by_hash.json"


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        raise RuntimeError(f"전사 이어받기 기록을 읽지 못했어요: {path}")


def _save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _stamp(seconds: float) -> str:
    n = max(0, int(seconds))
    return f"{n // 3600:02d}:{n % 3600 // 60:02d}:{n % 60:02d}"


def _blocks_text(note: dict[str, Any]) -> tuple[str, float]:
    blocks = (note.get("script") or {}).get("blockList") or []
    lines, last = [], 0.0
    for block in blocks:
        words = (block.get("text") or "").strip()
        if not words:
            continue
        sec = float(block.get("start") or 0) / 1000
        block_end = block.get("end")
        last = max(last, float(block_end) / 1000 if block_end is not None else sec)
        speaker = (block.get("sttLabel") or block.get("speakerId") or "알 수 없음").strip()
        lines.append(f"[{_stamp(sec)}] 말한 사람 {speaker}: {words}")
    return "\n".join(lines) + ("\n" if lines else ""), last


def _collect_module():
    # 계정 목록과 기존 전용 크롬 프로필 입구를 personal-knowledge-inbox에서 쓴다.
    inbox_dir = SKILL_DIR.parent / "personal-knowledge-inbox"
    sys.path.insert(0, str(inbox_dir))
    try:
        spec = importlib.util.spec_from_file_location("my_skills_personal_knowledge_collect", inbox_dir / "collect.py")
        if not spec or not spec.loader:
            raise RuntimeError("기존 클로바 로그인 설정을 불러오지 못했어요.")
        collect = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(collect)
        # 따로 불릴 때도 계정 목록·자동 로그인을 쓰게 — 안 읽으면 1번 계정만, 로그인도 못 한다(ISSUE-001)
        collect.load_env(skill="personal-knowledge-inbox")
        return collect
    finally:
        try:
            sys.path.remove(str(inbox_dir))
        except ValueError:
            pass


def _client(account: int = 1):
    inbox_dir = str(SKILL_DIR.parent / "personal-knowledge-inbox")
    sys.path.insert(0, inbox_dir)
    try:
        return _collect_module().open_clova(account=account)
    finally:
        try:
            sys.path.remove(inbox_dir)
        except ValueError:
            pass


def _accounts() -> list[int]:
    return _collect_module().clova_accounts()


def _note_entry(value: Any) -> tuple[str | None, int | None]:
    if isinstance(value, str):  # 이전 기록은 note id만 저장
        return value, None
    if isinstance(value, dict) and isinstance(value.get("note_id"), str):
        account = value.get("account")
        return value["note_id"], account if isinstance(account, int) else None
    return None, None


def _upload_audio(source: Path, digest: str, source_duration: float) -> tuple[Path, str]:
    """클로바 입력이 허용하는 형식으로 준비한다. 변환본은 데이터 폴더 안에 둔다."""
    if source.suffix.lower() in CLOVA_EXTENSIONS:
        return source, "clova"
    if source.suffix.lower() != ".webm":
        raise ValueError(f"클로바가 직접 받지 않는 형식({source.suffix or '확장자 없음'}): {', '.join(sorted(CLOVA_EXTENSIONS))}만 올릴 수 있어요. python collect.py whisper 로 받아쓰세요.")
    spec = importlib.util.spec_from_file_location("teacherlesson_audio_export", SKILL_DIR.parent / "teacherlesson-assistant" / "audio_export.py")
    if not spec or not spec.loader:
        raise ValueError("webm 변환 도구를 불러오지 못했어요. 올리지 않았어요.")
    audio_export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audio_export)
    ffmpeg = audio_export.find_ffmpeg({})
    if not ffmpeg:
        raise ValueError("webm은 클로바가 직접 받지 않으며, 변환 도구도 없어요. 올리지 않았어요.")
    dest = skill_env.data_dir("util-transcribe") / "upload" / f"{digest[:16]}.m4a"
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-v", "error", "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "24000",
           "-c:a", "aac", "-b:a", "96k", "-f", "ipod", str(dest)]
    result = subprocess.run(cmd, capture_output=True, timeout=300,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or not dest.is_file() or not dest.stat().st_size:
        dest.unlink(missing_ok=True)
        raise ValueError("webm을 m4a로 바꾸지 못했어요. 올리지 않았어요.")
    converted_duration = audio_duration(dest)
    if abs(converted_duration - source_duration) > 2:
        dest.unlink(missing_ok=True)
        raise ValueError(f"변환본 길이가 원본과 2초 넘게 달라요({source_duration:.2f}초 → {converted_duration:.2f}초). 올리지 않았어요.")
    return dest, "clova (webm→m4a)"


def lookup(audio: Path) -> tuple[str | None, int | None]:
    """Return the note id and account saved for this audio hash."""
    source = Path(audio).expanduser().resolve()
    return _note_entry(_load_state(_state_path()).get(_hash(source)))


def remember(audio: Path, note_id: str, account: int, *, digest: str | None = None) -> None:
    """Save a note discovered by another workflow in the shared hash ledger."""
    source = Path(audio).expanduser().resolve()
    ledger = _state_path()
    notes = _load_state(ledger)
    notes[digest or _hash(source)] = {"note_id": note_id, "account": account}
    _save_state(ledger, notes)


def upload_only(audio: Path, *, client, account: int) -> str:
    """Upload a recording without waiting for recognition to finish."""
    source = Path(audio).expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"녹음 파일이 없어요: {source}")
    if source.suffix.lower() not in CLOVA_EXTENSIONS | {".webm"}:
        raise ValueError(f"클로바가 직접 받지 않는 형식({source.suffix or '확장자 없음'}): {', '.join(sorted(CLOVA_EXTENSIONS))}만 올릴 수 있어요. python collect.py whisper 로 받아쓰세요.")
    digest = _hash(source)
    ledger = _state_path()
    notes = _load_state(ledger)
    note_id, _saved_account = _note_entry(notes.get(digest))
    if note_id:
        state, _ = client.transcript(note_id)
        if state == "FAIL":
            notes.pop(digest, None)
            _save_state(ledger, notes)
            note_id = None
    if note_id:
        return note_id
    try:
        duration = audio_duration(source)
    except ValueError:
        duration = None  # inbox 기존 경로는 길이 판별 도구가 없어도 클로바에 올릴 수 있었다
    if duration is not None:
        if duration <= 0:
            raise ValueError("녹음 길이가 0초예요.")
        if duration > MAX_MINUTES * 60:
            raise ValueError(f"클로바 파일 길이 한도 180분을 넘어요({duration / 60:.1f}분). 올리지 않았어요.")
    if source.suffix.lower() == ".webm":
        upload_path, _ = _upload_audio(source, digest, duration)
    elif source.suffix.lower() in CLOVA_EXTENSIONS:
        upload_path = source
    else:
        raise ValueError(f"클로바가 직접 받지 않는 형식({source.suffix or '확장자 없음'}): {', '.join(sorted(CLOVA_EXTENSIONS))}만 올릴 수 있어요. python collect.py whisper 로 받아쓰세요.")
    try:
        note_id = client.upload(upload_path)
        notes[digest] = {"note_id": note_id, "account": account}
        _save_state(ledger, notes)
        return note_id
    finally:
        if upload_path != source:
            upload_path.unlink(missing_ok=True)


def transcript_with_client(audio: Path, note_id: str, *, client, account: int) -> tuple[str, str]:
    result = client.transcript(note_id)
    if result[0] != "DONE":
        return result
    source = Path(audio).expanduser().resolve()
    try:
        duration = audio_duration(source)
        info = (client.note(note_id).get("noteInfo") or {})
        note_duration = info.get("audioDuration")
        if duration > 0 and note_duration is not None and abs(duration - float(note_duration) / 1000) <= 2:
            remember(source, note_id, account, digest=_hash(source))
    except (AttributeError, OSError, ValueError, TypeError, RuntimeError):
        pass
    return result


def transcribe(audio, out=None, *, client=None, state_path=None, poll_seconds=5, timeout=1800):
    """전사 후 결과 경로·길이·끝 시각·글자 수·방법을 반환한다."""
    source = Path(audio).expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"녹음 파일이 없어요: {source}")
    if source.suffix.lower() not in CLOVA_EXTENSIONS | {".webm"}:
        raise ValueError(f"클로바가 직접 받지 않는 형식({source.suffix or '확장자 없음'}): {', '.join(sorted(CLOVA_EXTENSIONS))}만 올릴 수 있어요. python collect.py whisper 로 받아쓰세요.")
    if out is not None and Path(out).expanduser().resolve() == source:
        raise ValueError("결과 파일이 원본 녹음과 같아요. 원본을 보존하려고 멈췄어요.")
    duration = audio_duration(source)
    if duration <= 0:
        raise ValueError("녹음 길이가 0초예요.")
    if duration > MAX_MINUTES * 60:
        raise ValueError(f"클로바 파일 길이 한도 180분을 넘어요({duration / 60:.1f}분). 올리지 않았어요.")

    digest = _hash(source)
    ledger = Path(state_path) if state_path else _state_path()
    notes = _load_state(ledger)
    note_id, saved_account = _note_entry(notes.get(digest))
    converted_path = skill_env.data_dir("util-transcribe") / "upload" / f"{digest[:16]}.m4a"
    upload_path, method = (converted_path, "clova (webm→m4a)") if source.suffix.lower() == ".webm" else (source, "clova")
    converted = upload_path != source
    if not note_id:
        upload_path, method = _upload_audio(source, digest, duration)
        converted = upload_path != source

    opened_here = client is None
    c = client
    account = saved_account
    previous = False
    try:
        if c is None and note_id and account is not None:
            c = _client(account)
            previous = True
        elif c is None and note_id:
            failures = []
            # Old records have no account hint. Search every supported profile, including
            # profiles omitted from clova_accounts() because they lack saved credentials.
            candidates = _accounts()
            for candidate in range(1, _collect_module().MAX_CLOVA_ACCOUNTS + 1):
                if candidate not in candidates:
                    candidates.append(candidate)
            for candidate in candidates:
                attempt = None
                try:
                    attempt = _client(candidate)
                    attempt.transcript(note_id)
                    c, account, previous = attempt, candidate, True
                    notes[digest] = {"note_id": note_id, "account": account}
                    _save_state(ledger, notes)
                    break
                except Exception as exc:
                    failures.append(f"{candidate}번: {exc}")
                    if attempt is not None:
                        attempt.close()
            if c is None:
                detail = "; ".join(failures) if failures else "등록된 계정이 없어요"
                raise RuntimeError(f"기존 전사 노트를 계정에서 찾지 못했어요. 다시 올리지 않고 멈춥니다. {detail}")
        elif c is None:
            failures = []
            for candidate in _accounts():
                attempt = None
                try:
                    attempt = _client(candidate)
                    left, refill = attempt.remaining()
                    if left < duration / 60:
                        failures.append(f"{candidate}번: 남은 시간 {left:.1f}분으로 부족해요({refill} 다시 채워짐)")
                        attempt.close()
                        continue
                    c, account = attempt, candidate
                    break
                except Exception as exc:
                    failures.append(f"{candidate}번: {exc}")
                    if attempt is not None:
                        attempt.close()
            if c is None:
                raise RuntimeError("쓸 수 있는 클로바 계정이 없어요. " + ("; ".join(failures) if failures else "계정이 설정되지 않았어요"))
        if not previous:
            left, refill = c.remaining()
            if note_id is None and left < duration / 60:
                raise RuntimeError(f"클로바 남은 시간 {left:.1f}분으로 부족해요({refill} 다시 채워짐). 올리지 않았어요.")
        if note_id:
            print("같은 녹음의 클로바 노트를 찾아 이어받아요.")
        else:
            note_id = c.upload(upload_path)
            notes[digest] = {"note_id": note_id, "account": account}
            _save_state(ledger, notes)
        end = time.monotonic() + timeout
        while True:
            state, _ = c.transcript(note_id)
            if state == "DONE":
                break
            if state == "FAIL":
                raise RuntimeError("클로바 노트 전사가 실패했어요.")
            if time.monotonic() >= end:
                raise RuntimeError("클로바 노트 전사가 아직 끝나지 않았어요. 다시 실행하면 이어받아요.")
            time.sleep(poll_seconds)
        note = c.note(note_id)
        text, last = _blocks_text(note)
        if not text.strip():
            raise RuntimeError("클로바 전사 글이 비어 있어요.")
        output = Path(out).expanduser().resolve() if out else skill_env.data_dir("util-transcribe") / f"{source.stem}-{digest[:10]}.txt"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
        chars = len(text.strip())
        gap = duration - last
        result = {"path": str(output), "duration_seconds": round(duration, 2), "last_seconds": round(last, 2),
                  "characters": chars, "method": method, "status": "확인 필요" if gap > SHORT_END_SECONDS else "통과"}
        if gap > SHORT_END_SECONDS:
            result["reason"] = f"끝 시각이 녹음보다 {gap:.0f}초 짧아요. 끝부분 무음일 수 있어 확인이 필요해요."
        elif not output.is_file() or not chars:
            raise RuntimeError("결과 파일 또는 전사 글이 비어 있어요.")
        if converted:
            upload_path.unlink(missing_ok=True)
        return result
    finally:
        if opened_here and c is not None:
            c.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="녹음 파일을 클로바 노트로 전사")
    parser.add_argument("audio", help="전사할 녹음 파일")
    parser.add_argument("--out", help="결과 글 파일(UTF-8)")
    args = parser.parse_args(argv)
    try:
        result = transcribe(args.audio, args.out)
    except Exception as exc:  # 명령 실행에서 한 줄 실패 원인 제공
        print(f"전사 실패: {exc}", file=sys.stderr)
        return 1
    print(f"전사 {result['status']}: {result['path']} · 길이 {_stamp(result['duration_seconds'])} · 끝 {_stamp(result['last_seconds'])} · {result['characters']}자 · {result['method']}")
    if result.get("reason"):
        print(result["reason"])
    return 0 if result["status"] == "통과" else 2


if __name__ == "__main__":
    raise SystemExit(main())
