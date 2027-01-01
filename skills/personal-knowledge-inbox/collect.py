"""지식 모으기: 녹음(클로바 노트 받아쓰기)·Google Keep 새 메모를 모아 요약 초안을 만들어 볼트 00_Inbox 에 넣는다(거르기·옮기기는 인박스에서 LLM 이).

    python collect.py prep              # 모으기 + 받아쓴 글 요약 + Keep 판정 → 00_Inbox (예약 실행용)
    python collect.py plan              # 승인 표 (아무것도 안 바꿈)
    python collect.py apply 1 3         # (AUTO_INBOX=0 일 때) 고른 번호를 볼트 00_Inbox 로
    python collect.py drop 2            # 넣지 않음(버림)으로 표시
    python collect.py whisper [번호]    # 클로바 노트 대신 이 PC 에서 받아쓰기(faster-whisper)
    python collect.py take 4            # 휴대폰 앱에서 만든 클로바 노트를 가져와 요약
    python collect.py clova-login       # 클로바 노트 전용 크롬 열기(처음 한 번 네이버 로그인)
    python collect.py bookmarklet       # Keep 내보내기 북마클릿 주소를 클립보드로
    python collect.py schedule [--time 21:00]   # 매일 prep 예약(Windows 작업 스케줄러)

찾는 곳
- 녹음: 카톡 받은 파일 폴더(.env PERSONAL_KNOWLEDGE_INBOX__KAKAO_DIR, 기본 <내 문서>/카카오톡 받은 파일)
  + .env PERSONAL_KNOWLEDGE_INBOX__AUDIO_DIR(휴대폰이 녹음을 자동으로 올리는 구글 드라이브 폴더, ; 로 여럿).
  '통화 녹음…'·'그림책 …'(아기 책 읽어 준 녹음) 은 빼고, 처음 실행한 날 7일 전보다 오래된 파일도 뺀다. AUDIO_DIR 폴더는 처음 본 날 이미 있던 녹음을
  건너뛴다(휴대폰 동기화가 옛 녹음을 한꺼번에 올려도 클로바 한도를 쓰지 않게). 같은 이름·크기 녹음은 한 번만.
  AUDIO_DIR 폴더 안 `_처리됨.txt`(이름|크기 줄)를 여러 PC 가 함께 써서, 다른 PC 가 이미 맡은 녹음은 건너뛴다.
- Windows 녹음기: <내 문서>/소리 녹음(영어 윈도우는 Sound Recordings, 다르면 .env PERSONAL_KNOWLEDGE_INBOX__RECORDER_DIR).
  '녹음 (2)' 같은 이름이 되풀이되므로 시각을 붙인 사본(데이터 폴더 recorder/)으로 올린다. 300KB 미만은 뺀다.
- 수업 비서 녹음: teacherlesson-assistant 데이터 폴더 sessions/<날짜>/*.webm (이 PC 에서 녹음한 것). 그 스킬의
  audio_export 로 MP3 를 만들어 같은 흐름에 태운다(.env PERSONAL_KNOWLEDGE_INBOX__LESSONS=0 이면 끔). 짧은 조각(300KB 미만)은 뺀다.
- 선생님 혼자 그날 일·일기·만든 것을 말한 녹음(kind: 하루기록)은 00_Inbox 대신 personal-daily-intake inbox 에
  하루 기록 md 로 넣는다(그 스킬의 제미나이 지침 그대로) → '하루 기록 저장해줘' 때 갈래별로 나뉨.
- 클로바 노트 받아쓰기(.txt/.docx)·Keep 북마클릿 파일(keep-*.json): 다운로드 폴더와 .env PERSONAL_KNOWLEDGE_INBOX__DROP 폴더.
  원본은 옮기지 않고 데이터 폴더 sources/ 에 복사만 한다.
결과물(받아쓴 글, 초안, 상태)은 모두 data_dir()(<내 문서>/my-skills-data/personal-knowledge-inbox/)에만 둔다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent
SKILLS = SKILL_DIR.parent
sys.path.insert(0, str(next(p / "_shared" for p in SKILL_DIR.parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, documents_dir, env_values, load_env  # noqa: E402

AUDIO_EXT = {".m4a", ".mp3", ".wav", ".aac", ".amr", ".ogg", ".flac", ".webm"}
TEXT_EXT = {".txt", ".docx"}
SKIP_AUDIO_PREFIX = ("통화 녹음", "통화녹음", "Call recording",
                     "그림책 ")   # 아기에게 읽어 준 책 — personal-storybook-reader 가 쓴다
SPEAKER_LINE = re.compile(r"^\S.{0,24}?\s\d{1,2}:\d{2}(?::\d{2})?\s*$")   # 클로바 노트: '참석자 1 00:15'

NOTE_PROMPT = """너는 교사의 옵시디언 볼트에 넣을 노트 초안을 만든다. 파일 @{file} 은 녹음을 받아쓴 글이다(받아쓰기 오류가 있을 수 있다). 원래 녹음 파일 이름: {name}
아래 형식의 md 한 장으로만 답하라. 코드 상자로 감싸지 마라. 글에 없는 내용은 지어내지 마라.

---
kind: 연수 | 강의 | 회의 | 수업 | 하루기록 | 기타   (선생님 혼자 그날 일·일기·생각·만든 것(DIY)을 말한 녹음이면 하루기록. 파일 이름이나 녹음 첫마디에 '일기'·'하루'·'DIY'·'수업'·'연수'·'회의' 같은 갈래 말이 있으면 그것을 따른다)
domain: 수업 | 학급 | 투자 | 자기 | 관계 | DIY | 생산성 | 사회 | 사고   (판별 순서: 수업 활동·교과 → 학급 운영·상담 → 돈 → 손으로 만드는 실물 → AI·PKM·자동화 → 의사소통·갈등 → 역사·정치·사회 → 생각·판단 → 나머지는 자기. 하나만)
engine: concept
topic: [구체적 대상 1~3개]
type: 리소스
민감: false   (학생·학부모 이름이나 가족·건강 같은 사적인 내용이 나오면 true)
---
# (여기에 제목: "주어 + 핵심 주장" 한 문장만. 앞에 갈래·"제목" 같은 꼬리표를 붙이지 마라. 예: 질문을 바꾸면 수업이 깊어진다)

## 한 줄 요약

## 핵심 내용
(5~10개 글머리표. 강의의 주장·근거·예시를 구체적으로)

## 바로 써먹을 것
(수업·업무·생활에 옮길 점. 회의면 정해진 일·맡은 사람·기한)

## 기억할 말
(인상적인 말 2~5개를 > 인용으로, 받아쓴 글 그대로)

## 내 생각
-
"""

KEEP_PROMPT = """파일 @{file} 은 교사의 Google Keep 새 메모들이다(## 번호. 제목 으로 나뉨).
옵시디언 볼트에는 '통찰'만 올린다. 승격 조건: ① 왜 중요한지 한 문장으로 말할 수 있다 ② 다른 생각·노트와 이어질 만하다.
할 일·장보기·전화번호·링크만 있는 메모는 버림, 애매하면 보류.
메모마다 한 줄씩, 아래 표 형식으로만 답하라(머리줄 포함, 다른 말 없이).

| 번호 | 판정 | 제안 제목 | domain | 이유 |
|---|---|---|---|---|
| 1 | 승격 또는 보류 또는 버림 | "주어 + 핵심 주장" 제목 | 수업·학급·투자·자기·관계·DIY·생산성·사회·사고 중 하나 | 한 줄 |
"""


# ──────────────────────────── 상태 ────────────────────────────

CLOVA_MAX_MINUTES = 180     # 파일 하나 한도(화면 안내 "파일 길이: 180분")
MAX_CLOVA_ACCOUNTS = 4


def state_path() -> Path:
    return data_dir() / "state.json"


def load_state(path: Path | None = None) -> dict:
    path = path or state_path()
    st = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    st.setdefault("baseline", (datetime.now() - timedelta(days=7)).isoformat(timespec="seconds"))
    st.setdefault("files", {})        # 파일 열쇠 → 처리 결과
    st.setdefault("keep_hashes", {})  # 메모 내용 열쇠 → 처음 본 날
    st.setdefault("items", [])        # 승인 표 줄
    return st


def save_state(st: dict, path: Path | None = None) -> None:
    path = path or state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def file_key(p: Path) -> str:
    s = p.stat()
    return f"{p.name}|{s.st_size}|{int(s.st_mtime)}"


def next_no(st: dict) -> int:
    return max((it["no"] for it in st["items"]), default=0) + 1


def add_item(st: dict, **kw) -> dict:
    it = {"no": next_no(st), "status": "대기", "added": datetime.now().isoformat(timespec="seconds"), **kw}
    st["items"].append(it)
    return it


# ──────────────────────────── 찾기 ────────────────────────────

def cfg(key: str, default: str = "") -> str:
    """이 스킬 설정. 중앙 .env 의 PERSONAL_KNOWLEDGE_INBOX__KEY 는 load_env 뒤 KEY 로 들어온다(skill_env 규칙)."""
    return (os.environ.get(f"PERSONAL_KNOWLEDGE_INBOX__{key}") or os.environ.get(key) or default).strip()


def env_dir(key: str) -> Path | None:
    raw = cfg(key)
    return Path(raw).expanduser() if raw else None


def kakao_dir() -> Path:
    return env_dir("KAKAO_DIR") or documents_dir() / "카카오톡 받은 파일"


def downloads_dir() -> Path:
    """.env 값 → Windows 에 설정된 '다운로드' 폴더(D:\\Downloads 처럼 옮겼을 수 있음) → <홈>/Downloads."""
    if env_dir("DOWNLOADS"):
        return env_dir("DOWNLOADS")
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            p = Path(os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]))
        if p.is_dir():
            return p
    except (ImportError, OSError):
        pass
    return Path.home() / "Downloads"


def drop_dirs() -> list[Path]:
    dirs = [downloads_dir()]
    if env_dir("DROP"):
        dirs.append(env_dir("DROP"))
    return [d for d in dirs if d.is_dir()]


def audio_dirs() -> list[Path]:
    """(카톡 받은 파일 폴더, [.env AUDIO_DIR 폴더들])."""
    extra = [Path(os.path.expandvars(x.strip())).expanduser() for x in cfg("AUDIO_DIR").split(";") if x.strip()]
    return [kakao_dir()] + extra


def recorder_dir() -> Path | None:
    """Windows 녹음기가 저장하는 폴더(없으면 None)."""
    names = [env_dir("RECORDER_DIR")] if env_dir("RECORDER_DIR") else [documents_dir() / n for n in ("소리 녹음", "Sound Recordings", "Sound recordings")]
    return next((d for d in names if d.is_dir()), None)


def new_recorder(st: dict, now: float | None = None, log=print) -> list[Path]:
    """Windows 녹음기 새 녹음. 녹음 중(30초 안에 바뀜)은 다음에, 처리한 뒤 이름만 바꾼 것(크기·시각 같음)은 뺀다."""
    folder = recorder_dir()
    if not folder:
        return []
    since = datetime.fromisoformat(st["baseline"]).timestamp()
    now = time.time() if now is None else now
    seen = {k.split("|", 1)[1] for k in st["files"] if "|" in k}
    out = []
    for p in sorted(folder.iterdir()):
        if (p.suffix.lower() not in AUDIO_EXT or p.stat().st_mtime < since
                or file_key(p).split("|", 1)[1] in seen):
            continue
        if now - p.stat().st_mtime < 30:
            log(f"아직 녹음 중이거나 방금 끝남 — 30초 뒤 다시: {p.name}")
        elif p.stat().st_size < LESSON_MIN_BYTES:
            st["files"][file_key(p)] = "짧음"
        else:
            out.append(p)
    return out


def recorder_copy(p: Path) -> Path:
    """시각을 붙인 사본 — 녹음기는 지운 이름('녹음 (2)')을 또 써서, 그대로 올리면 클로바의 옛 노트를 가져온다."""
    out = data_dir() / "recorder" / f"{p.stem} {datetime.fromtimestamp(p.stat().st_mtime):%y%m%d_%H%M%S}{p.suffix}"
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p, out)
    return out


LEDGER = "_처리됨.txt"   # AUDIO_DIR 폴더 안 — 여러 PC 가 함께 보는 '맡은 녹음' 목록(이름|크기)


def ledger_keys(folder: Path) -> set[str]:
    try:
        return {line.strip() for line in (folder / LEDGER).read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return set()


def ledger_add(folder: Path, paths: list[Path]) -> None:
    if paths:
        with open(folder / LEDGER, "a", encoding="utf-8") as f:
            f.writelines(f"{p.name}|{p.stat().st_size}\n" for p in paths)


def mark_existing_audio(folder: Path, st: dict) -> int:
    """AUDIO_DIR 폴더를 처음 보면 이미 있던 녹음은 '본 것'으로 — 동기화 앱이 옛 녹음을 한꺼번에 올려도 처리하지 않게.
    다른 PC 가 이미 그 폴더를 맡고 있으면(_처리됨.txt 가 있음) 그 목록만 따른다(그 사이 새 녹음을 놓치지 않게)."""
    seen = st.setdefault("audio_dirs_seen", [])
    if str(folder) in seen or not folder.is_dir():
        return 0
    seen.append(str(folder))
    if (folder / LEDGER).exists():
        return 0
    old = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXT]
    for p in old:
        st["files"].setdefault(file_key(p), "기존")
    ledger_add(folder, old)
    if not old:
        (folder / LEDGER).touch()
    return len(old)


def same_audio_item(p: Path, st: dict) -> dict | None:
    """카톡·드라이브 두 곳으로 같은 녹음이 와도 한 번만 — 이름과 크기가 같은 녹음 줄."""
    size = p.stat().st_size
    return next((it for it in st["items"] if it["kind"] == "녹음" and it.get("source") == p.name
                 and it.get("size") == size), None)


def recorded_on(p: Path, dirs: list[Path]) -> str:
    """녹음한 날 = 파일 시각. 카톡 사본은 받은 시각이라, 같은 이름·크기가 다른 녹음 폴더(드라이브 원본)에 있으면 더 이른 쪽."""
    times = [p.stat().st_mtime]
    for d in dirs:
        q = d / p.name
        try:
            if q != p and q.is_file() and q.stat().st_size == p.stat().st_size:
                times.append(q.stat().st_mtime)
        except OSError:
            pass
    return datetime.fromtimestamp(min(times)).strftime("%Y-%m-%d")


def new_audio(folder: Path, st: dict, shared: bool = False) -> list[Path]:
    """shared(AUDIO_DIR)면 날짜 대신 그 폴더의 _처리됨.txt 로 거른다(휴대폰 동기화 앱이 파일 시각을 어떻게 남기든)."""
    if not folder.is_dir():
        return []
    since = datetime.fromisoformat(st["baseline"]).timestamp()
    taken = ledger_keys(folder) if shared else set()
    out = []
    for p in sorted(folder.iterdir()):
        if (p.suffix.lower() in AUDIO_EXT and not p.name.startswith(SKIP_AUDIO_PREFIX)
                and (shared or p.stat().st_mtime >= since) and file_key(p) not in st["files"]
                and f"{p.name}|{p.stat().st_size}" not in taken):
            out.append(p)
    return out


LESSON_EXT = {".webm", ".mp4", ".m4a", ".mp3", ".wav"}
LESSON_MIN_BYTES = 300_000   # 몇십 초짜리 조각은 뺀다


def lesson_dir() -> Path:
    return data_dir().parent / "teacherlesson-assistant" / "sessions"


def new_lessons(st: dict, now: float | None = None) -> list[Path]:
    """수업 비서가 이 PC 에 저장한 수업 녹음(sessions/<날짜>/) 중 아직 안 본 것. 녹음 중(30초 안에 바뀜)은 다음에."""
    root = lesson_dir()
    if cfg("LESSONS", "1") == "0" or not root.is_dir():
        return []
    since = datetime.fromisoformat(st["baseline"]).timestamp()
    now = time.time() if now is None else now
    out = []
    for day in sorted(d for d in root.iterdir() if d.is_dir()):
        for p in sorted(day.iterdir()):
            if (not p.is_file() or p.suffix.lower() not in LESSON_EXT or file_key(p) in st["files"]
                    or p.stat().st_mtime < since or now - p.stat().st_mtime < 30):
                continue
            if p.stat().st_size < LESSON_MIN_BYTES:
                st["files"][file_key(p)] = "짧음"
                continue
            out.append(p)
    return out


def lesson_mp3(src: Path) -> Path:
    """수업 비서의 audio_export 로 클로바에 올릴 MP3(원본 옆 export/)."""
    sys.path.insert(0, str(SKILLS / "teacherlesson-assistant"))
    import audio_export
    conf = {}
    try:
        conf = json.loads((data_dir().parent / "teacherlesson-assistant" / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return audio_export.convert(src, "mp3", ffmpeg=audio_export.find_ffmpeg(conf))


def read_text_file(p: Path) -> str:
    if p.suffix.lower() == ".docx":
        with zipfile.ZipFile(p) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "replace")
        paras = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)
        lines = ["".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", x)) for x in paras]
        text = "\n".join(lines)
        for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
            text = text.replace(a, b)
        return text
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def looks_like_clova(text: str) -> bool:
    """클로바 노트 받아쓰기: '참석자 1 00:15' 처럼 말한 사람+시각만 있는 줄이 여러 번 나온다."""
    return sum(1 for line in text.splitlines()[:400] if SPEAKER_LINE.match(line.strip())) >= 3


def new_drops(dirs: list[Path], st: dict) -> tuple[list[Path], list[Path]]:
    """(클로바 받아쓰기, Keep 파일) — 아직 안 본 것만."""
    clova, keep = [], []
    since = datetime.fromisoformat(st["baseline"]).timestamp()
    for d in dirs:
        for p in sorted(d.iterdir()):
            if not p.is_file() or p.stat().st_mtime < since or file_key(p) in st["files"]:
                continue
            low = p.name.lower()
            if low.startswith("keep-") and low.endswith(".json"):
                keep.append(p)
            elif low.startswith("takeout") and low.endswith(".zip"):
                keep.append(p)
            elif p.suffix.lower() in TEXT_EXT and p.stat().st_size < 5_000_000:
                try:
                    if looks_like_clova(read_text_file(p)):
                        clova.append(p)
                except (OSError, zipfile.BadZipFile, KeyError):
                    pass
    return clova, keep


def norm_stem(name: str) -> str:
    return re.sub(r"[\s_\-()\[\].]+", "", Path(name).stem).lower()


def match_audio(transcript: Path, st: dict) -> dict | None:
    """받아쓴 글 이름이 이미 표에 있는 녹음 이름을 담고 있으면 그 녹음 줄(상태는 묻지 않음 — 같은 녹음을 두 번 요약하지 않게)."""
    t = norm_stem(transcript.name)
    for it in st["items"]:
        if it["kind"] == "녹음" and it["status"] != "버림" and norm_stem(it["source"]) and norm_stem(it["source"]) in t:
            return it
    return None


def copy_source(p: Path) -> Path:
    dest = data_dir() / "sources" / p.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size != p.stat().st_size:
        dest = dest.with_name(f"{dest.stem}-{datetime.now():%H%M%S}{dest.suffix}")
    shutil.copy2(p, dest)
    return dest


# ──────────────────────────── Keep ────────────────────────────

def keep_hash(title: str, body: str) -> str:
    """같은 메모를 테이크아웃·북마클릿 어느 쪽으로 받아도 같은 열쇠가 나오게 — 체크 표시·링크 줄·공백을 뺀 앞 120자."""
    lines = [re.sub(r"^\s*-\s*\[[ xX]\]\s*", "", l) for l in body.splitlines()
             if not re.match(r"^\s*-\s*(링크|첨부):", l)]
    text = re.sub(r"\s+", "", (title or "") + "".join(lines)).lower()[:120]
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


COMPOSER = re.compile(r"^(메모 작성|Take a note)\s*…?$")   # Keep 화면 맨 위 입력 칸(메모 아님)

SECRET_PATTERNS = [
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}"), re.compile(r"\bAKIA[0-9A-Z]{16}\b"), re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"),            # JWT(Supabase 키 등)
    re.compile(r"(?i)((?:키|key|토큰|token|secret|시크릿|비밀번호|비번|암호|password|passwd|pw)\s*[:=：]\s*)(\S{6,})"),  # '키: 값'
    re.compile(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b"),          # 긴 무작위 글자
]


def scrub_secrets(text: str) -> tuple[str, int]:
    """비밀값처럼 보이는 것을 [비밀값 가림] 으로 — Gemini 로 보내거나 볼트에 넣기 전에."""
    n = 0
    for pat in SECRET_PATTERNS:
        def rep(m):
            nonlocal n
            n += 1
            return (m.group(1) if m.re.groups else "") + "[비밀값 가림]"
        text = pat.sub(rep, text)
    return text, n


def keep_notes_from_web(data: dict) -> list[dict]:
    out = []
    for n in data.get("notes") or []:
        body = (n.get("text") or "").strip()
        items = [f"- [{'x' if i.get('checked') else ' '}] {i.get('text', '').strip()}" for i in n.get("items") or []]
        if not items and COMPOSER.match(body) and not n.get("title"):
            continue
        body = "\n".join([body] + items if body else items).strip()
        out.append({"title": (n.get("title") or "").strip(), "body": body, "labels": n.get("labels") or [],
                    "truncated": body.rstrip().endswith("…")})
    return out


def keep_notes_from_takeout(zpath: Path) -> list[dict]:
    sys.path.insert(0, str(SKILLS / "personal-obsidansystem-main"))
    from keep_import import iter_keep_json, note_body
    out = []
    for _name, n in iter_keep_json(zpath):
        if not isinstance(n, dict) or n.get("isTrashed") or n.get("isArchived"):
            continue
        out.append({"title": (n.get("title") or "").strip(), "body": note_body(n),
                    "labels": [l.get("name", "") for l in n.get("labels") or [] if l.get("name")]})
    return out


def backfill_keep_hashes(st: dict) -> int:
    """예전에 keep_import.py 로 가져온 메모(keep/*/notes/*.md)를 '이미 본 것'으로 — 처음 한 번만."""
    if st.get("keep_backfilled"):
        return 0
    base = data_dir().parent / "personal-obsidansystem-main" / "keep"
    n = 0
    for md in base.glob("*/notes/*.md"):
        text = md.read_text(encoding="utf-8")
        body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S).strip()
        title = ""
        m = re.match(r"# (.+)\n", body)
        if m:
            title, body = m.group(1).strip(), body[m.end():].strip()
        st["keep_hashes"].setdefault(keep_hash(title, body), md.parent.parent.name[:8])
        n += 1
    st["keep_backfilled"] = True
    return n


def parse_keep_table(answer: str) -> dict[int, dict]:
    rows = {}
    for line in answer.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 5 and cells[0].isdigit():
            verdict = next((v for v in ("승격", "보류", "버림") if v in cells[1]), "보류")
            rows[int(cells[0])] = {"verdict": verdict, "title": cells[2].strip('"'), "domain": cells[3], "reason": cells[4]}
    return rows


# ──────────────────────────── 초안 ────────────────────────────

def split_frontmatter(md: str) -> tuple[dict, str]:
    m = re.match(r"\s*---\s*\n(.*?)\n---\s*\n?", md, re.S)
    if not m:
        return {}, md
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = re.sub(r"\s+\(.*\)\s*$", "", v.strip())
    return fm, md[m.end():]


def clean_answer(answer: str) -> str:
    text = re.sub(r"^```(?:markdown|md)?\s*\n|\n```\s*$", "", answer.strip())
    i = text.find("---")
    return text[i:].strip() + "\n" if i != -1 else text.strip() + "\n"


TITLE_TAG = re.compile(r"^(?:제목|[^\s—:]{1,6}(?: [^\s—:]{1,6})?)\s*[—:]\s+")   # '수업 — …', '제목: …' 같은 앞 꼬리표


def strip_title_tag(title: str) -> str:
    rest = TITLE_TAG.sub("", title, count=1).strip().strip('"')
    return rest if len(rest) >= 8 else title


def blank_my_thought(md: str) -> str:
    """'내 생각'은 선생님 자리 — AI 가 채워 와도 비운다(ISSUE-015)."""
    return re.sub(r"^## 내 생각[^\n]*\n.*?(?=^## |\Z)", "## 내 생각\n-\n", md, flags=re.M | re.S)


def draft_title(md: str) -> str:
    _fm, body = split_frontmatter(md)
    m = re.search(r"^#\s+(.+)$", body, re.M)
    return strip_title_tag(m.group(1).strip()) if m else "제목 없음"


def gemini(file: Path, prompt: str, ask=None) -> str:
    if ask is not None:
        return ask(file, prompt)
    sys.path.insert(0, str(SKILLS / "util-notebooklm"))
    from nlm import gemini_ask  # Gemini CLI (무료 키, 붐비면 다른 flash 모델로)
    return gemini_ask(file, prompt, work=data_dir() / "gemini_work", model_timeout=300)[0]


def summarize(transcript: Path, it: dict, ask=None) -> None:
    md = clean_answer(gemini(transcript, NOTE_PROMPT.replace("{name}", it.get("hint") or it.get("source") or transcript.name), ask))
    fm, _ = split_frontmatter(md)
    if not fm or "# " not in md:
        raise RuntimeError("요약 형식이 아님")
    draft = data_dir() / "drafts" / f"{it['no']:04d}.md"
    draft.parent.mkdir(parents=True, exist_ok=True)
    md = re.sub(r"^#\s+(.+)$", lambda m: "# " + strip_title_tag(m.group(1).strip()), md, count=1, flags=re.M)
    draft.write_text(blank_my_thought(md), encoding="utf-8")
    it.update(draft=str(draft), title=draft_title(md), domain=fm.get("domain", ""), note_kind=fm.get("kind", ""),
              sensitive=fm.get("민감", "").lower() == "true", status="대기")


def daily_inbox() -> Path:
    return data_dir().parent / "personal-daily-intake" / "inbox"


def send_daily(it: dict, ask=None, log=print) -> Path | None:
    """하루기록 녹음 → personal-daily-intake inbox 에 하루 기록 md(그 스킬 gem_prompt.md 지침 그대로).
    실패하면 None — 녹음 줄은 '대기'로 남아 평소처럼 00_Inbox 요약 노트가 된다(잃지 않음)."""
    sys.path.insert(0, str(SKILLS / "personal-daily-intake"))
    try:
        import intake  # 지침·md 읽기·나눠 넣기(route)는 그 스킬 것을 그대로 씀
        day = recorded_date(it)
        prompt = (intake.gem_instructions() + "\n\n[이번 일] 파일 @{file} 은 선생님이 혼자 말한 녹음을 받아쓴 글이다"
                  f"(받아쓰기 오류가 있을 수 있다). 녹음한 날은 {day} 이다 — 오늘 날짜를 묻지 말고 이 날을 기준으로 하라. "
                  "위 형식의 md 한 장으로만 답하라. '원문' 절에는 받아쓴 글을 그대로 옮긴다.")
        md = intake.extract_md(gemini(Path(it["transcript"]), prompt, ask))
        doc = intake.parse(md, day)
        if not doc.pieces:
            raise RuntimeError("조각을 하나도 못 받음")
    except (Exception, SystemExit) as exc:  # noqa: BLE001 — 날짜·형식 문제: 00_Inbox 요약으로 대신
        it["error"] = f"하루 기록으로 못 바꿈: {str(exc)[:150]}"
        log(f"  하루 기록으로 못 바꿔 00_Inbox 요약으로 넣음({it['source']}): {str(exc)[:100]}")
        return None
    inbox = daily_inbox()
    inbox.mkdir(parents=True, exist_ok=True)
    out, n = inbox / f"{doc.date}.md", 2
    while out.exists() or (inbox / "done" / out.name).exists():
        out, n = inbox / f"{doc.date}-{n}.md", n + 1
    out.write_text(md, encoding="utf-8")
    it.update(status="하루기록 보냄", daily=str(out))
    it.pop("error", None)
    log(f"  하루 기록 inbox 로: {out.name} (조각 {len(doc.pieces)}개)")
    if cfg("DAILY_ROUTE", "1") != "0":  # 나눠 넣기: 볼트 몫은 옵시디언 작업자, 시트·Notion·아이디어는 바로(그 스킬 route)
        try:
            intake.load_env(skill="personal-daily-intake")  # 그 스킬 키(NOTION_* 등) — 이미 있는 값은 안 덮음
            fails = intake.route(out, source="녹음", log=log)
            if (out.parent / "done" / out.name).exists():
                it["daily"] = str(out.parent / "done" / out.name)
            it["daily_route"] = f"실패 {fails}건" if fails else "나눠 넣음"
        except (Exception, SystemExit) as exc:  # noqa: BLE001 — md 는 inbox 에 남아 손으로 route·apply 가능
            it["daily_route"] = "못 함"
            log(f"  나눠 넣기 못 함 — {out.name} 는 inbox 에 남김(python intake.py route): {str(exc)[:120]}")
    return out


def gpu_ready() -> bool:
    """이 PC 그래픽카드로 받아쓸 수 있나 — 카드와 CUDA 라이브러리(pip nvidia-cublas-cu12·nvidia-cudnn-cu12)가 둘 다 있을 때."""
    import site
    dlls = [d for s in (*site.getsitepackages(), site.getusersitepackages()) for d in Path(s).glob("nvidia/*/bin")]
    if not any((d / "cublas64_12.dll").is_file() for d in dlls):
        return False
    for d in dlls:   # ctranslate2 는 PATH 에서 찾는다
        if str(d) not in os.environ["PATH"]:
            os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"
    try:
        import ctranslate2
        import faster_whisper  # noqa: F401
        return ctranslate2.get_cuda_device_count() > 0
    except (ImportError, OSError, RuntimeError):
        return False


def gpu_segments(audio: Path, transcribe) -> list[dict]:
    """큰 모델(large-v3)로 — 고쳐 쓰기 사전은 수업 비서 것."""
    from faster_whisper import WhisperModel
    hints, fixes = transcribe.load_words()
    model = WhisperModel(cfg("WHISPER_GPU_MODEL", "large-v3"), device="cuda", compute_type="int8_float16")
    segs, _ = model.transcribe(str(audio), language="ko", vad_filter=True, condition_on_previous_text=False,  # 같은 말 되풀이 막기
                               initial_prompt=transcribe.build_hint(hints) or None)
    return [{"start": s.start, "text": transcribe.apply_fixes(s.text.strip(), fixes)} for s in segs]


def whisper_text(audio: Path) -> Path:
    sys.path.insert(0, str(SKILLS / "teacherlesson-assistant"))
    import transcribe  # 수업 비서와 같은 엔진·고쳐 쓰기 사전
    segs = gpu_segments(audio, transcribe) if gpu_ready() else transcribe.load_transcriber(cfg("WHISPER_MODEL", "small"))(audio)
    if not segs:
        raise RuntimeError("알아들은 말이 없음")
    out = data_dir() / "transcripts" / (audio.stem + ".txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(f"[{transcribe.fmt_time(s['start'])}] {s['text']}" for s in segs) + "\n", encoding="utf-8")
    return out


# ──────────────────────────── 명령 ────────────────────────────

def open_clova(log=print, account: int = 1):
    shared_dir = str(SKILLS / "util-transcribe")
    sys.path.insert(0, shared_dir)
    try:
        import clova as clova_mod  # 크롬·websockets 는 필요할 때만
    finally:
        sys.path.remove(shared_dir)
    profile = data_dir() / ("chrome_clova" if account == 1 else f"chrome_clova_{account}")
    c = clova_mod.Clova(profile, log, login=naver_login(account), port=clova_mod.PORTS[account - 1])
    try:
        return c.open()
    except clova_mod.NeedLogin as e:
        e.clova = c
        raise


def naver_login(account: int = 1) -> tuple[str, str] | None:
    """클로바 자동 로그인용 — 중앙 .env 계정 모음의 NAVER_<번호>_ID·NAVER_<번호>_PW (없으면 None).
    옛 이름 NAVER_ID·NAVER_ID_2 도 읽는다 — .env 가 옛 사본으로 되돌아간 적 있음(12-25, ISSUE-013)."""
    old = "" if account == 1 else f"_{account}"
    user = cfg(f"NAVER_{account}_ID") or cfg(f"NAVER_ID{old}")
    pw = cfg(f"NAVER_{account}_PW") or cfg(f"NAVER_PW{old}")
    return (user, pw) if user and pw else None


def clova_accounts() -> list[int]:
    """쓸 네이버 계정 번호를 쓰는 차례로 — .env PERSONAL_KNOWLEDGE_INBOX__NAVER=1,2,3 (없으면 1번만).

    첫 계정은 아이디·비밀번호가 없어도 쓴다(사람이 로그인해 둔 것일 수 있음). 나머지는 둘 다 있을 때만.
    """
    nums = [int(x) for x in re.findall(r"\d+", cfg("NAVER", "1")) if 1 <= int(x) <= MAX_CLOVA_ACCOUNTS] or [1]
    nums = list(dict.fromkeys(nums))
    return nums[:1] + [n for n in nums[1:] if naver_login(n)]


def audio_minutes(p: Path) -> float | None:
    """녹음 길이(분). ffprobe 가 없거나 못 읽으면 None(길이를 모르는 채로 올려 본다)."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return float(r.stdout.strip()) / 60
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def too_long(it: dict) -> bool:
    return (it.get("minutes") or 0) > CLOVA_MAX_MINUTES


def clova_step(st: dict, log=print, factory=None, app_notes: bool = False, wait_minutes: float = 30) -> None:
    """클로바 노트: 새 녹음 올리기 → 받아쓰기 끝난 것 가져오기. app_notes 면 휴대폰 앱에서 만든 새 노트도 표에 올린다.

    계정이 여럿이면 차례로: 앞 계정에 남은 시간이 모자란 녹음만 다음 계정으로 넘긴다(넘길 것이 없으면 그 크롬은 안 뜸).
    올린 계정은 it["account"] 에 남겨 받아쓴 글도 그 계정에서 가져온다.
    """
    recs = [it for it in st["items"] if it["kind"] == "녹음"]
    for it in recs:
        if it["status"] == "클로바 대기" and it.get("path") and Path(it["path"]).is_file() and "minutes" not in it:
            it["minutes"] = audio_minutes(Path(it["path"]))
            if too_long(it):   # 올려도 시간만 끌다 실패한다(2026-12-24, 186분짜리로 15분) → 크롬도 안 띄움
                it["error"] = f"{it['minutes']:.0f}분 — 클로바 한 번 한도({CLOVA_MAX_MINUTES}분)를 넘음, 잘라서 올려야 함"
                log(f"  안 올림({it['source']}): {it['error']}")
    openers = {1: factory} if callable(factory) else factory or {
        n: (lambda log, n=n: open_clova(log, n)) for n in clova_accounts()}
    available = set(openers)
    for it in recs:
        if (it["status"] == "클로바 변환 중" and it.get("account", 1) not in available
                or it["status"] == "클로바 대기" and it.get("account") is not None and it["account"] not in available):
            it["error"] = f"기록된 계정{it.get('account', 1)}번이 현재 계정 목록에 없어요. PERSONAL_KNOWLEDGE_INBOX__NAVER 설정을 확인해 주세요."
            log(f"클로바 노트 대기({it['source']}): {it['error']}")
    first = next(iter(openers))
    for n, opener in openers.items():
        waiting = [it for it in recs if it["status"] == "클로바 대기" and not too_long(it)
                   and (it.get("account") is None or it["account"] in available)]
        mine = [it for it in recs if it["status"] == "클로바 변환 중" and it.get("account", 1) == n]
        if waiting or mine or (app_notes and n == first):
            _clova_account(st, n, opener, waiting, mine, log, app_notes and n == first, wait_minutes)


def _clova_account(st: dict, n: int, opener, waiting: list[dict], mine: list[dict], log, app_notes: bool,
                   wait_minutes: float) -> None:
    """계정 하나에서 올리기·가져오기."""
    who = f"계정{n}"
    try:
        c = opener(log)
    except Exception as exc:  # noqa: BLE001 — 로그인 필요·크롬 없음: 다음 계정으로, 없으면 다음에 다시
        for it in waiting + mine:
            it["error"] = f"{who}: {str(exc)[:200]}"
        log(f"클로바 노트를 못 열었어요({who}): {str(exc)[:150]}")
        return
    try:
        notes = c.recent_notes()
        # 이름이 같은 노트가 여럿이면 소리가 든 노트를 고른다(길이 0 인 빈 노트가 가리지 않게)
        by_name = {norm_stem(x.get("noteName", "")): x for x in sorted(notes, key=lambda x: bool(x.get("audioDuration")))}
        try:
            left, refill = c.remaining()
        except Exception:  # noqa: BLE001 — 남은 시간을 못 읽으면 예전처럼 그냥 올려 본다
            left, refill = None, ""
        uploaded = False
        tf_path = SKILLS / "util-transcribe" / "transcribe_file.py"
        import importlib.util
        tf_spec = importlib.util.spec_from_file_location("my_skills_util_transcribe_file", tf_path)
        tf = importlib.util.module_from_spec(tf_spec); tf_spec.loader.exec_module(tf)
        for it in waiting:
            same = by_name.get(norm_stem(it["source"]))
            if it.get("path") and Path(it["path"]).is_file():
                saved_id, saved_account = tf.lookup(Path(it["path"]))
                if saved_id:
                    if saved_account is not None and saved_account != n:
                        continue
                    same = next((x for x in notes if x.get("noteId") == saved_id), {"noteId": saved_id, "audioDuration": 1})
            need = it.get("minutes")
            # 올리다 실패하면 클로바에 0분짜리 빈 노트가 남는다(2026-12-24) → '이미 올림'으로 보지 않고 한 번만 다시 올림
            same_state = c.status(same) if same else ""
            if same and same_state in {"FAIL", "ERROR"}:
                if it.get("failed_retry_used"):
                    it["error"] = f"{who} 올리기·전사가 두 번 실패했어요 — python collect.py whisper 로 받아쓰세요"
                    log(f"  {it['source']}: {it['error']}")
                    continue
                it["failed_retry_used"] = True
                same = None
            if same and it.get("upload_tries") and not same.get("audioDuration") and same_state in {"FAIL", "ERROR"}:
                if it["upload_tries"] > 1:
                    it["error"] = f"{who} 올리기가 두 번 실패해 빈 노트만 남음 — python collect.py whisper 로 받아쓰기"
                    log(f"  {it['source']}: {it['error']}")
                    continue
                log(f"  앞서 올리다 실패한 빈 노트가 있어 다시 올려요({who}): {it['source']}")
                same = None
            if same:  # 휴대폰에서 올렸거나 이미 올라간 녹음 — 다시 올리지 않음
                it["note_id"] = same["noteId"]
            elif it.get("path") and Path(it["path"]).is_file():
                if left is not None and (need or 1) > left:
                    it["error"] = f"{who} 남은 시간 {left:.0f}분이라 모자람({refill or '다음 달'} 다시 채워짐)"
                    log(f"  {it['source']}: {it['error']}")
                    continue
                try:
                    it["upload_tries"] = it.get("upload_tries", 0) + 1
                    save_state(st)  # 올리다 PC 가 꺼져도 다음 실행이 알 수 있게 먼저 적음
                    it["note_id"] = tf.upload_only(Path(it["path"]), client=c, account=n)
                    it.pop("upload_tries")
                    uploaded = True
                    if left is not None:
                        left -= need or 0
                    log(f"  클로바 노트에 올림({who}): {it['source']}")
                except Exception as exc:  # noqa: BLE001
                    it["error"] = f"올리기 실패({who}): {str(exc)[:200]}"
                    log(f"  올리기 실패({who}, {it['source']}): {str(exc)[:120]}")
                    continue
            else:
                continue
            it.update(status="클로바 변환 중", account=n)
            it.pop("error", None)
            mine.append(it)
        if app_notes:
            known = {it.get("note_id") for it in st["items"]}
            since = st["baseline"][:10]
            for x in notes:
                if (x.get("noteId") not in known and (x.get("createdDate") or "")[:10] >= since
                        and (x.get("audioDuration") or 0) > 60_000 and c.status(x) == "DONE"):
                    add_item(st, kind="녹음", source=x.get("noteName", ""), title=x.get("noteName", ""), status="앱 노트",
                             note_id=x["noteId"])
                    log(f"  휴대폰 앱 노트: {x.get('noteName', '')}")
        end = time.time() + (wait_minutes * 60 if uploaded else 0)
        while True:
            for it in mine:
                if it["status"] != "클로바 변환 중":
                    continue
                state, text = (tf.transcript_with_client(Path(it["path"]), it["note_id"], client=c, account=n)
                               if it.get("path") and Path(it["path"]).is_file() else c.transcript(it["note_id"]))
                if state == "DONE":
                    out = data_dir() / "transcripts" / f"{safe_name(Path(it['source']).stem)}.txt"
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(text, encoding="utf-8")
                    it.update(transcript=str(out), status="요약 대기", engine="clova")
                    log(f"  받아쓴 글 가져옴: {it['source']}")
                elif state == "FAIL":
                    it.update(status="클로바 실패", error="클로바 노트 받아쓰기 실패 — python collect.py whisper 로")
            save_state(st)
            if time.time() >= end or not any(it["status"] == "클로바 변환 중" for it in mine):
                break
            time.sleep(30)
    finally:
        c.close()


def prep(st: dict, ask=None, log=print, clova=None, app_notes: bool = False) -> None:
    meeting_minutes_on = cfg("MEETING_MINUTES", "0").lower() in {"1", "true", "yes", "on"}
    engine = cfg("AUDIO", "clova").lower()
    kakao, *extra = audio_dirs()
    for d in extra:
        if not d.is_dir():
            log(f"녹음 폴더가 없어요(AUDIO_DIR): {d}")
        elif (n := mark_existing_audio(d, st)):
            log(f"녹음 폴더 처음 봄 — 이미 있던 녹음 {n}개는 건너뜀: {d}")
    found = [(p, None) for p in new_audio(kakao, st)] + [(p, d) for d in extra for p in new_audio(d, st, shared=True)]
    for a, shared_dir in found:
        if shared_dir:  # 다른 PC 가 같은 녹음을 맡지 않게 먼저 적어 둠
            ledger_add(shared_dir, [a])
        same = same_audio_item(a, st)
        if same:  # 카톡·드라이브 두 곳으로 같은 녹음
            st["files"][file_key(a)] = same["no"]
            continue
        it = add_item(st, kind="녹음", source=a.name, path=str(a), title=a.stem, status="클로바 대기",
                      size=a.stat().st_size, recorded=recorded_on(a, [kakao, *extra]))
        if meeting_minutes_on:
            it["minutes_eligible"] = True
        st["files"][file_key(a)] = it["no"]
        log(f"새 녹음: {a.name}")
        if engine == "whisper":
            run_whisper(st, it, ask, log)
    for src in new_recorder(st, log=log):
        copy = recorder_copy(src)
        it = add_item(st, kind="녹음", source=copy.name, path=str(copy), title=src.stem, status="클로바 대기",
                      size=copy.stat().st_size, recorded=datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y-%m-%d"))
        if meeting_minutes_on:
            it["minutes_eligible"] = True
        st["files"][file_key(src)] = it["no"]
        log(f"새 녹음(Windows 녹음기): {src.name}")
        if engine == "whisper":
            run_whisper(st, it, ask, log)
    for src in new_lessons(st):
        try:
            mp3 = lesson_mp3(src)
        except Exception as exc:  # noqa: BLE001 — ffmpeg 없음 등: 다음에 다시
            log(f"수업 녹음 변환 실패({src.name}): {str(exc)[:120]}")
            continue
        it = add_item(st, kind="녹음", source=mp3.name, path=str(mp3), title=src.stem, status="클로바 대기",
                      size=mp3.stat().st_size, recorded=src.parent.name, hint=f"수업 비서 수업 녹음 — {src.stem}")
        st["files"][file_key(src)] = it["no"]
        log(f"새 수업 녹음: {src.parent.name}/{src.name}")
        if engine == "whisper":
            run_whisper(st, it, ask, log)
    if engine == "clova":
        clova_step(st, log, factory=clova, app_notes=app_notes)
        stuck = [it for it in st["items"] if it["kind"] == "녹음" and it["status"] == "클로바 대기" and it.get("error")
                 and it.get("path") and Path(it["path"]).is_file()]
        if stuck and gpu_ready():   # 로그인 막힘·남은 시간 모자람·180분 넘음 → 선생님을 기다리지 않고 이 PC 그래픽카드로
            for it in stuck:
                run_whisper(st, it, ask, log)
                save_state(st)

    texts, keeps = new_drops(drop_dirs(), st)
    for t in texts:
        it = match_audio(t, st)
        st["files"][file_key(t)] = it["no"] if it else None
        if it and it.get("transcript"):  # 이미 받아쓴 글이 있는 녹음(클로바에서 자동으로 가져옴 등)
            continue
        src = copy_source(t)
        is_new = it is None
        it = it or add_item(st, kind="녹음", source=t.name, title=t.stem)
        if is_new and meeting_minutes_on:
            it["minutes_eligible"] = True
        it.update(transcript=str(src), status="요약 대기")
        st["files"][file_key(t)] = it["no"]
        log(f"클로바 받아쓰기: {t.name}")

    for it in st["items"]:
        if it["kind"] == "녹음" and it["status"] in ("요약 대기", "요약 실패") and it.get("transcript"):
            try:
                summarize(Path(it["transcript"]), it, ask)
                log(f"  요약 초안: {it['title']}")
                if it.get("note_kind") == "하루기록":
                    send_daily(it, ask, log)
            except Exception as exc:  # noqa: BLE001 — 하나가 실패해도 나머지는 계속
                it["status"], it["error"] = "요약 실패", str(exc)[:300]
                log(f"  요약 실패({it['source']}): {str(exc)[:120]}")
        save_state(st)

    if keeps:
        backfill_keep_hashes(st)
    for k in keeps:
        notes = keep_notes_from_takeout(k) if k.suffix.lower() == ".zip" else keep_notes_from_web(
            json.loads(k.read_text(encoding="utf-8")))
        st["files"][file_key(k)] = "keep"
        fresh = []
        for n in notes:
            h = keep_hash(n["title"], n["body"])
            if (n["title"] or n["body"]) and h not in st["keep_hashes"]:
                st["keep_hashes"][h] = datetime.now().strftime("%Y%m%d")
                fresh.append(n)
        log(f"Keep {k.name}: 메모 {len(notes)}개 중 새 메모 {len(fresh)}개")
        if fresh:
            judge_keep(st, fresh, ask, log)
        save_state(st)

    auto_inbox(st, log)  # 준비된 것은 모두 00_Inbox 로 — 거르기·옮기기는 인박스에서

    # 회의록 작업은 볼트·하루기록·Keep 작업이 모두 끝난 뒤 시도한다.
    if meeting_minutes_on:
        save_state(st)
        for it in st["items"]:
            if (it.get("kind") != "녹음" or it.get("hint") or not it.get("minutes_eligible")
                    or it.get("note_kind") != "회의" or it.get("minutes_status") == "완료"
                    or it.get("minutes_status") == "중단"):
                continue
            if int(it.get("minutes_attempts", 0)) >= 3:
                it["minutes_status"] = "중단"
                continue
            try:
                if not it.get("transcript") or not Path(it["transcript"]).is_file():
                    raise FileNotFoundError("회의 전사본을 찾을 수 없어요.")
                audio = Path(it.get("path", ""))
                source_hash = hashlib.sha256(audio.read_bytes()).hexdigest() if audio.is_file() else None
                minutes_mod = _load_minutes_module()
                folder = minutes_mod.run(Path(it["transcript"]), source_hash=source_hash)
                it["minutes_status"] = "완료"
                it["minutes_path"] = str(folder)
                it.pop("minutes_error", None)
                try:
                    _update_meeting_index(minutes_mod, folder, it)
                except (OSError, UnicodeError) as index_error:
                    # 목록 파일 문제는 완료된 정리 작업을 다시 돌릴 이유가 아니다.
                    log(f"  회의 목록 갱신 실패(정리는 완료): {str(index_error)[:120]}")
                log(f"  회의 정리 완료: {folder.name}")
            except Exception as exc:  # noqa: BLE001 — 회의 정리 실패가 prep 결과를 되돌리지 않게
                it["minutes_attempts"] = int(it.get("minutes_attempts", 0)) + 1
                it["minutes_error"] = str(exc)[:500]
                it["minutes_status"] = "중단" if it["minutes_attempts"] >= 3 else "다음 실행 재시도"
                try:
                    minutes_mod = _load_minutes_module()
                    folder = Path(it.get("minutes_path") or (minutes_mod._shared_minutes_root() / "minutes" /
                                   f"{it.get('recorded','날짜 확인 필요')}-{it.get('title','회의')}"))
                    _update_meeting_index(minutes_mod, folder, it, failure=it["minutes_error"],
                                          stopped=it["minutes_status"] == "중단")
                except Exception:
                    pass
                log(f"  회의 정리 실패({it.get('source','')}), {it['minutes_attempts']}/3: {str(exc)[:120]}")
            finally:
                save_state(st)


def _load_minutes_module():
    import importlib.util
    path = SKILLS / "admin-meeting-board" / "minutes.py"
    spec = importlib.util.spec_from_file_location("inbox_meeting_minutes", path)
    if not spec or not spec.loader:
        raise RuntimeError("회의 정리 기능을 불러오지 못했어요.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _update_meeting_index(minutes_mod, folder: Path, item: dict, failure: str = "", stopped: bool = False) -> None:
    root = minutes_mod._shared_minutes_root()
    if not root:
        return
    index = root / "회의 목록.md"
    entries: dict[str, tuple[str, str]] = {}
    if index.is_file():
        raw = index.read_bytes()
        for encoding in ("utf-8-sig", "cp949"):
            try:
                previous = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            previous = ""
        for line in previous.splitlines():
            match = re.match(r"- \[(.*?)\] (.*?) — (.*?) — (.*)$", line)
            if match:
                day, title, status, summary = match.groups()
                entries[title] = (day, line)
    minutes_root = root / "minutes"
    folders = [p for p in minutes_root.iterdir() if p.is_dir()] if minutes_root.is_dir() else []
    if folder.is_dir() and folder not in folders:
        folders.append(folder)
    folders.sort(key=lambda p: p.resolve() == folder.resolve())
    for found in folders:
        hash_file = found / "source.sha256"
        digest = hash_file.read_text(encoding="utf-8").strip() if hash_file.is_file() else ""
        key = digest if re.fullmatch(r"[0-9a-f]{64}", digest) else found.name
        entries.pop(found.name, None)
        decision_file = found / "결정할 것.md"
        counts = {"모인 것": 0, "고를 것": 0, "확인할 것": 0, "말없이 넘어간 것": 0}
        section = ""
        table_header_seen = False
        if decision_file.is_file():
            raw = decision_file.read_bytes()
            try:
                decision_text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                decision_text = raw.decode("cp949", "replace")
            decision_lines = decision_text.splitlines()
            has_silent_headings = any(row.startswith("### ") for row in decision_lines)
            has_disagreement_headings = any(re.match(r"\*\*[^*]+\*\*", row) for row in decision_lines)
            has_consensus_table = any(row.startswith("|") for row in decision_lines)
            for line in decision_lines:
                if line.startswith("## "):
                    section = line[3:].strip()
                    table_header_seen = False
                elif line.startswith("|"):
                    if re.match(r"\|[-:\s|]+\|$", line):
                        continue
                    if section.startswith("뜻이 모인 것"):
                        if not table_header_seen:
                            table_header_seen = True
                            continue
                        if line.strip("| ").split("|")[0].strip().rstrip(".") != "없음":
                            counts["모인 것"] += 1
                elif line.startswith("- ") or re.match(r"^\d+\. ", line):
                    content = line[2:] if line.startswith("- ") else re.sub(r"^\d+\. ", "", line)
                    if content.strip().rstrip(".") == "없음":
                        continue
                    if section.startswith("뜻이 모인 것") and not has_consensus_table:
                        counts["모인 것"] += 1
                    elif section.startswith("의견이 갈린 것") and not has_disagreement_headings:
                        counts["고를 것"] += 1
                    elif section.startswith(("이야기만 나오고 안이 없는 것", "먼저 확인하면 결정이 쉬워지는 것")):
                        counts["확인할 것"] += 1
                    elif section.startswith("말없이 넘어간 것") and not has_silent_headings:
                        counts["말없이 넘어간 것"] += 1
                elif line.startswith("### ") and section.startswith("말없이 넘어간 것"):
                    counts["말없이 넘어간 것"] += 1
                elif re.match(r"\*\*[^*]+\*\*", line) and section.startswith("의견이 갈린 것"):
                    counts["고를 것"] += 1
        if found.resolve() == folder.resolve() and failure:
            status = f"멈춤 ({failure})" if stopped else "다음 21:00 에 이어서"
        elif (found / "정리본.md").is_file() and decision_file.is_file():
            status = "완료"
        else:
            status = "다음 21:00 에 이어서"
        day = found.name[:10] if re.match(r"20\d{2}-\d{2}-\d{2}", found.name) else str(item.get("recorded") or "날짜 확인 필요")
        summary = (f"모인 것 {counts['모인 것']} · 고를 것 {counts['고를 것']} · "
                   f"확인할 것 {counts['확인할 것']} · 말없이 넘어간 것 {counts['말없이 넘어간 것']}")
        entries[key] = (day, f"- [{day}] {found.name} — {status} — {summary}")
    rows = [value[1] for _, value in sorted(entries.items(), key=lambda pair: pair[1][0], reverse=True)]
    index.write_text("# 회의 목록\n\n" + "\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")


def judge_keep(st: dict, notes: list[dict], ask=None, log=print) -> None:
    folder = data_dir() / "keep" / datetime.now().strftime("%Y%m%d_%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    for n in notes:  # 비밀값은 Gemini 에도, 초안에도 남기지 않는다
        n["body"], found = scrub_secrets(n["body"])
        n["title"], found_t = scrub_secrets(n["title"])
        n["secret"] = bool(found or found_t)
    merged = "\n\n---\n\n".join(f"## {i}. {n['title'] or '(제목 없음)'}\n{n['body']}" for i, n in enumerate(notes, 1))
    bundle = folder / "_새메모.md"
    bundle.write_text(merged + "\n", encoding="utf-8")
    try:
        rows = parse_keep_table(gemini(bundle, KEEP_PROMPT, ask))
    except Exception as exc:  # noqa: BLE001
        rows = {}
        log(f"  Keep 판정 실패 — 판정 없이 표에 올림: {str(exc)[:120]}")
    for i, n in enumerate(notes, 1):
        r = rows.get(i, {"verdict": "보류", "title": "", "domain": "", "reason": "판정 없음"})
        if n.get("secret"):
            r = {**r, "verdict": "버림", "reason": "비밀값 있음 — 볼트에 넣지 않음. Keep 에서 지우고 키를 새로 발급"}
        elif n.get("truncated"):
            r = {**r, "reason": (r.get("reason") or "") + " (목록에서 잘린 글 — 전문은 Keep 에서)"}
        draft = folder / f"{i:03d}.md"
        draft.write_text((f"# {n['title']}\n\n" if n["title"] else "") + n["body"] + "\n", encoding="utf-8")
        add_item(st, kind="Keep", source=(n["title"] or n["body"][:30]).replace("\n", " "), draft=str(draft),
                 title=r["title"] or n["title"] or n["body"][:30].replace("\n", " "), domain=r["domain"],
                 verdict=r["verdict"], reason=r["reason"], labels=n["labels"], secret=n.get("secret", False),
                 truncated=n.get("truncated", False))


def run_whisper(st: dict, it: dict, ask=None, log=print) -> None:
    log(f"  이 PC 에서 받아쓰는 중: {it['source']} (긴 녹음은 수십 분)")
    try:
        it.update(transcript=str(whisper_text(Path(it["path"]))), status="요약 대기", engine="whisper")
        it.pop("error", None)
        log(f"  이 PC 받아쓰기 끝: {it['source']}")
    except Exception as exc:  # noqa: BLE001
        it["status"], it["error"] = "클로바 대기", f"받아쓰기 실패: {str(exc)[:200]}"
        log(f"  받아쓰기 실패: {str(exc)[:120]}")


def plan_table(st: dict) -> str:
    rows = ["| 번호 | 종류 | 상태 | 제목 | domain | 제안·메모 |", "|---|---|---|---|---|---|"]
    for it in st["items"]:
        if it["status"] in ("반영", "버림", "하루기록 보냄", "작업자에게 맡김"):
            continue
        title = "(민감 — 제목 숨김)" if it.get("sensitive") else it.get("title", "")
        note = it.get("verdict", "") + (f" — {it['reason']}" if it.get("reason") else "")
        if it["kind"] == "녹음":
            note = {"클로바 대기": it.get("error", "")[:60] or "다음 준비 때 클로바 노트에 올림",
                    "클로바 변환 중": "클로바 노트에서 받아쓰는 중",
                    "클로바 실패": it.get("error", "")[:60],
                    "앱 노트": "휴대폰 앱 노트 — take 번호 로 가져오기",
                    "요약 실패": it.get("error", "")[:60],
                    "대기": f"{it.get('note_kind', '')} 요약 초안"}.get(it["status"], "")
        rows.append(f"| {it['no']} | {it['kind']} | {it['status']} | {title[:50]} | {it.get('domain', '')} | {note} |")
    return "\n".join(rows) if len(rows) > 2 else "새로 들어온 것이 없어요."


def obsidian_open_vault() -> Path | None:
    """이 PC 의 Obsidian 이 연 볼트(%APPDATA%/obsidian/obsidian.json) — PC 마다 볼트 자리가 달라 .env 값이 없을 때."""
    try:
        vaults = json.loads((Path(os.environ.get("APPDATA", "")) / "obsidian" / "obsidian.json").read_text(encoding="utf-8"))["vaults"]
    except (OSError, ValueError, KeyError):
        return None
    paths = [Path(v["path"]) for v in sorted(vaults.values(), key=lambda v: (not v.get("open"), -v.get("ts", 0)))
             if v.get("path") and (Path(v["path"]) / "00_Inbox").is_dir()]
    return paths[0] if paths else None


def vault_path() -> Path:
    raw = (os.environ.get("PERSONAL_OBSIDANSYSTEM_MAIN__VAULT") or env_values("personal-obsidansystem-main").get("VAULT", "")).strip()
    raw = os.path.expandvars(raw)
    if raw and Path(raw).is_dir():
        return Path(raw)
    found = obsidian_open_vault()
    if found:
        return found
    raise SystemExit("볼트 경로가 없어요 — 중앙 .env 의 PERSONAL_OBSIDANSYSTEM_MAIN__VAULT 를 확인하세요.")


def safe_name(title: str) -> str:
    s = re.sub(r'[\\/:*?"<>|#^\[\]\r\n\t]+', " ", title).strip()
    return re.sub(r"\s+", " ", s)[:80].strip() or "제목없음"


def yaml_q(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def recorded_date(it: dict) -> str:
    """'음성 261204_141043' → 2026-12-04, 없으면 녹음 파일 시각(recorded, 드라이브 원본 우선), 그도 없으면 표에 들어온 날."""
    m = re.search(r"(?<!\d)(\d{2})(\d{2})(\d{2})_\d{6}", it.get("source", ""))
    if m:
        return f"20{m.group(1)}-{m.group(2)}-{m.group(3)}"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", it.get("recorded") or ""):
        return it["recorded"]
    return (it.get("added") or "")[:10]


def verdict_lines(it: dict) -> list[str]:
    """인박스에서 거를 LLM 이 참고할 Gemini 판정."""
    out = []
    if it.get("verdict"):
        out.append(f"판정: {it['verdict']}")
    if it.get("reason"):
        out.append(f"판정이유: {yaml_q(it['reason'])}")
    if it.get("truncated"):
        out.append("잘림: true")
    return out


def keep_note_md(it: dict, body: str) -> str:
    fm = ["---", f"domain: {it.get('domain') or '자기'}", "engine: concept", "type: idea",
          f"출처: Google Keep ({(it.get('added') or '')[:10]})"]
    if it.get("labels"):
        fm.append("태그: [" + ", ".join(yaml_q(l) for l in it["labels"]) + "]")
    fm += verdict_lines(it)
    return "\n".join(fm + ["---", "", f"# {it['title']}", ""]) + re.sub(r"\A# .+\n+", "", body)


def note_md(it: dict) -> str:
    """볼트에 넣을 노트 한 장(녹음 요약 또는 Keep 메모)."""
    body = Path(it["draft"]).read_text(encoding="utf-8")
    if it["kind"] == "Keep":
        return keep_note_md(it, body)
    fm, rest = split_frontmatter(body)
    keep_keys = ["domain", "engine", "topic", "type"] + (["민감"] if fm.get("민감", "").lower() == "true" else [])
    lines = [f"{k}: {fm[k]}" for k in keep_keys if fm.get(k)]
    lines += [f"출처: {'이 PC 받아쓰기' if it.get('engine') == 'whisper' else '클로바노트'} {fm.get('kind', '녹음')} 녹음 ({recorded_date(it)}, {Path(it['source']).stem})"]
    lines += verdict_lines(it)
    return "---\n" + "\n".join(lines) + "\n---\n" + rest


HANDOFF = """옵시디언 볼트(GitLab home-group5760246/obsidian-vault)에 녹음 요약 노트 {n}개를 넣어 주세요. 먼저 볼트 CLAUDE.md → PKM_Rules/작업자_가이드.md 를 읽고 그 규칙대로 합니다.

붙인 파일은 선생님이 녹음한 것을 받아써 AI 가 요약한 노트 초안입니다: {names}
받아쓰기라 틀린 낱말이 있을 수 있습니다 — 뜻이 의심되면 지어내 고치지 말고 '선생님 확인'에 적어 주세요.

할 일 (새 파일만 — 기존 노트는 고치지 않음):
1. 초안마다 새 노트 하나. 폴더·머리말(domain·engine·type·topic)은 볼트 규칙에 맞게 고르고, 본문·`출처`·`민감` 은 그대로 둔다. '내 생각' 절은 선생님 자리라 비워 둔다.
2. 볼트에서 이어지는 노트를 낱말로 찾아 한두 개만 `연결:` 로 잇는다. 거의 같은 노트가 이미 있으면 새로 만들지 말고 합칠 후보로 알린다.
3. 넣을 값이 없어 보이는 것은 버리지 말고 `00_Inbox` 에 두고 까닭을 한 줄 적는다.

새 파일만이니 가이드 규칙 4 대로 main 에 바로 올려도 됩니다. 결과는 `reports/작업관리/worklog/claude-web-{worker}.md` 와 TASKS 새 번호로 남기고, 끝에 `[상태] 하는 일 / 끝낸 것 / 다음 / 막힘` 한 줄을 붙여 주세요."""


def handoff_notes(st: dict, log=print, send=None) -> int:
    """요약이 끝난 녹음 노트를 옵시디언 작업자에게 한 대화로 맡긴다(교사 12-25). 수업 비서 녹음(hint)은 예전처럼 00_Inbox.
    못 맡기면 0 — 줄이 '대기'로 남아 곧이어 00_Inbox 로 들어간다(잃지 않음). VAULT_HANDOFF=0 이면 끔."""
    if cfg("VAULT_HANDOFF", "1") == "0":
        return 0
    ready = [it for it in st["items"] if it["kind"] == "녹음" and it["status"] == "대기" and it.get("draft") and not it.get("hint")]
    if not ready:
        return 0
    folder = data_dir() / "handoff"
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for it in ready:
        f = folder / f"{it['no']:04d} {safe_name(it['title'])}.md"
        f.write_text(note_md(it), encoding="utf-8")
        files.append(f)
    names = ", ".join(f"`{f.name}`" for f in files)
    try:
        if send is None:
            sys.path.insert(0, str(SKILLS / "personal-daily-intake"))
            from intake import send_vault_job as send  # 작업자 고르기·보내기는 그 스킬 것을 그대로
        who = send(folder / f"{ready[0]['no']:04d}.txt", lambda worker: HANDOFF.format(n=len(files), names=names, worker=worker),
                   f"옵시디언 볼트에 녹음 노트 {len(files)}개 추가", "총괄이 맡김 — 녹음 요약 노트 넣기(볼트는 옵시디언 작업자)",
                   "새 녹음 노트 — 앞 대화와 다른 일", files, ("노트", "볼트"))
    except (Exception, SystemExit) as exc:  # noqa: BLE001 — 매니저 꺼짐·빈 작업자 없음
        log(f"  작업자에게 못 맡김({str(exc)[:120]}) — 00_Inbox 에 직접 넣음")
        return 0
    for it in ready:
        it.update(status="작업자에게 맡김", worker=who)
        log(f"  ✉ 녹음 노트 → 옵시디언 작업자 {who}: {it['title']}")
    return len(ready)


def apply_items(st: dict, numbers: list[int], vault: Path, today: str | None = None) -> list[str]:
    inbox = vault / "00_Inbox"
    inbox.mkdir(exist_ok=True)
    done = []
    today = today or datetime.now().strftime("%Y-%m-%d")
    for it in st["items"]:
        if it["no"] not in numbers or it["status"] != "대기" or not it.get("draft"):
            continue
        if it.get("secret"):  # 운용지침: 볼트에 비밀값을 적지 않는다
            continue
        md = note_md(it)
        out, n = inbox / f"{safe_name(it['title'])}.md", 2
        while out.exists():
            out, n = inbox / f"{safe_name(it['title'])} {n}.md", n + 1
        out.write_text(md, encoding="utf-8")
        it.update(status="반영", vault_note=out.name)
        done.append(out.name)
    return done


def auto_inbox(st: dict, log=print, vault: Path | None = None) -> list[str]:
    """준비가 끝난 것을 모두 볼트 00_Inbox 로(거르기·옮기기는 인박스에서 LLM 이). 비밀값 메모만 넣지 않는다.
    .env PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX=0 이면 예전처럼 표에서 고른 것만(apply)."""
    if cfg("AUTO_INBOX", "1") == "0":
        return []
    for it in st["items"]:
        if it["status"] == "대기" and it.get("secret"):
            it["status"] = "버림"
            log(f"  비밀값 메모는 넣지 않음({it['no']}번) — Keep 에서 지우고 키를 새로 발급하세요")
    handoff_notes(st, log)
    try:
        vault = vault or vault_path()
    except SystemExit as exc:
        log(str(exc))
        return []
    done = apply_items(st, [it["no"] for it in st["items"] if it["status"] == "대기"], vault)
    for name in done:
        log(f"  00_Inbox 에 넣음: {name}")
    return done


def bookmarklet() -> str:
    js = (SKILL_DIR / "keep_bookmarklet.js").read_text(encoding="utf-8")
    js = re.sub(r"/\*.*?\*/", " ", js, flags=re.S)
    js = " ".join(line.strip() for line in js.splitlines() if line.strip())
    js = "".join(c if ord(c) < 128 else "".join(
        f"\\u{int.from_bytes(c.encode('utf-16-be')[i:i + 2], 'big'):04x}" for i in range(0, len(c.encode("utf-16-be")), 2))
        for c in js)
    return "javascript:" + js.replace("%", "%25").replace("#", "%23")


def schedule(times: str) -> int:
    """매일 prep 예약. '12:30,16:00' 처럼 여러 시각이면 작업을 하나씩(이름 끝에 시각)."""
    py = sys.executable.replace("python.exe", "pythonw.exe") if sys.executable.endswith("python.exe") else sys.executable
    many = [t.strip() for t in times.split(",") if t.strip()]
    rc = 0
    for t in many:
        name = r"my-skills\지식 모으기" + (f" {t.replace(':', '')}" if len(many) > 1 else "")
        cmd = ["schtasks", "/Create", "/F", "/SC", "DAILY", "/ST", t, "/TN", name,
               "/TR", f'"{py}" "{Path(__file__).resolve()}" prep --quiet']
        rc = rc or subprocess.run(cmd).returncode
    return rc


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    load_env()
    ap = argparse.ArgumentParser(description="지식 모으기 — 녹음·Keep → 요약 초안 → 승인 → 볼트 00_Inbox")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("--quiet", action="store_true", help="예약 실행용 — 화면 대신 log.txt 에")
    sub.add_parser("plan")
    for name in ("apply", "drop"):
        sub.add_parser(name).add_argument("numbers", nargs="+", type=int)
    sub.add_parser("whisper").add_argument("numbers", nargs="*", type=int)
    sub.add_parser("take").add_argument("numbers", nargs="+", type=int)
    sub.add_parser("clova-login").add_argument("account", nargs="?", type=int, default=1, choices=range(1, MAX_CLOVA_ACCOUNTS + 1),
                                              help="네이버 계정 번호(.env NAVER_2_ID 면 2)")
    sub.add_parser("bookmarklet")
    sub.add_parser("schedule").add_argument("--time", default="21:00", help="여러 시각은 쉼표로: 12:30,16:00")
    args = ap.parse_args(argv)

    if args.cmd == "bookmarklet":
        url = bookmarklet()
        subprocess.run("clip", input=url.encode("utf-16-le"), shell=True, check=False)
        print(f"Keep 북마클릿 주소를 클립보드에 넣었어요({len(url)}자). 즐겨찾기를 새로 만들고 URL 칸에 붙여 넣으세요.")
        return 0
    if args.cmd == "schedule":
        return schedule(args.time)
    if args.cmd == "clova-login":
        import clova as clova_mod  # The compatibility module exports the shared implementation.
        try:
            c = open_clova(account=args.account)
            left, refill = c.remaining()
            print(f"계정{args.account} 로그인돼 있어요. 최근 노트 {len(c.recent_notes())}개, 남은 받아쓰기 {left:.0f}분({refill} 다시 채워짐).")
            c.close()
        except clova_mod.NeedLogin as e:
            e.clova.reveal()
            print(f"{e}\n열린 크롬 창에서 네이버에 로그인해 주세요('로그인 상태 유지' 체크). 끝나면 창은 닫아도 돼요.")
        return 0

    st = load_state()
    if args.cmd == "prep":
        logf = data_dir() / "log.txt"
        def log(msg):
            if args.quiet:
                with open(logf, "a", encoding="utf-8") as f:
                    f.write(f"{datetime.now():%Y-%m-%d %H:%M} {msg}\n")
            else:
                print(msg)
        prep(st, log=log, app_notes=not args.quiet)  # 휴대폰 앱 노트 찾기는 사람이 돌릴 때만(밤에 크롬을 괜히 띄우지 않게)
        save_state(st)
        if not args.quiet:
            print("\n" + plan_table(st))
    elif args.cmd == "plan":
        print(plan_table(st))
    elif args.cmd == "apply":
        done = apply_items(st, args.numbers, vault_path())
        save_state(st)
        print("볼트 00_Inbox 에 넣음:", ", ".join(done) or "없음(번호·상태 확인)")
    elif args.cmd == "drop":
        for it in st["items"]:
            if it["no"] in args.numbers:
                it["status"] = "버림"
        save_state(st)
        print("버림으로 표시:", args.numbers)
    elif args.cmd == "whisper":
        for it in st["items"]:
            if (it["kind"] == "녹음" and it["status"] in ("클로바 대기", "클로바 실패") and it.get("path")
                    and (not args.numbers or it["no"] in args.numbers)):
                run_whisper(st, it)
                save_state(st)
        prep(st)  # 받아쓴 글을 바로 요약
        save_state(st)
        print("\n" + plan_table(st))
    elif args.cmd == "take":
        for it in st["items"]:
            if it["no"] in args.numbers and it["status"] == "앱 노트":
                it["status"] = "클로바 변환 중"
        prep(st)
        save_state(st)
        print("\n" + plan_table(st))
    return 0


if __name__ == "__main__":
    sys.exit(main())
