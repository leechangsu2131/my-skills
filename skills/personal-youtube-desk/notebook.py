"""재생목록의 자막을 받고 주제별 NotebookLM 소스 파일을 만든다."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import difflib
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))
import yt


OUT_ROOT = yt.data_dir("personal-youtube-desk") / "notebooks"
LONG_SECONDS = 2 * 60 * 60
PAUSE_SECONDS = 2.0
TOPICS = {
    "AI 에이전트·자동화": ("에이전트", "agent", "자동화", "automation", "워크플로", "workflow", "n8n", "make.com"),
    "코딩·개발": ("코딩", "개발", "프로그래밍", "python", "파이썬", "코드", "코딩", "vibe coding", "커서", "cursor", "클로드 코드", "claude code"),
    "생성형 AI·모델": ("gpt", "gemini", "claude", "llm", "모델", "추론", "생성형", "멀티모달", "openai", "anthropic"),
    "지식관리·검색": ("노트북lm", "notebooklm", "rag", "지식관리", "옵시디언", "검색", "벡터", "문서", "vault"),
    "프롬프트·활용법": ("프롬프트", "prompt", "활용법", "사용법", "입문", "가이드", "강의", "튜토리얼"),
    "업무도구·생산성": ("생산성", "업무", "엑셀", "구글", "슬랙", "도구", "툴", "앱", "확장"),
    "AI 산업·뉴스": ("뉴스", "전망", "산업", "시장", "투자", "정책", "저작권", "윤리", "미래"),
    "하드웨어·로컬 AI": ("gpu", "그래픽", "로컬 llm", "ollama", "하드웨어", "서버", "vram", "맥미니", "npu"),
}
INVEST_TOPICS = {
    "매일 시황": ("시황분석", "시황", "모닝브리핑", "마감시황", "장마감"),
    "금리·환율·거시": ("금리", "환율", "연준", "fomc", "매크로", "거시", "달러", "양적 완화", "통화", "인플레", "트럼프", "국가 자본주의", "미국 경제", "중국", "자본", "노동", "경제 공식", "코스피", "코스닥", "인도"),
    "위기와 역사": ("대공황", "imf", "외환위기", "버블", "플라자", "붕괴", "폭락", "위기", "역사", "게임스톱", "숏베팅", "드러켄밀러", "1994", "2000년"),
    "투자 원칙과 심리": ("원칙", "심리", "행동경제학", "인지 오류", "원시인의 뇌", "투자대가", "피터린치", "투자공식", "투자 회고", "성공 투자", "매도", "타이밍", "주도주", "훈련프로그램", "실전투자", "인사이트", "탈출은 지능순", "상승과 하락", "2가지만", "무손실", "프랍트레이더"),
    "자산배분·금·채권·코인": ("자산배분", "리밸런싱", "포트폴리오", "금, 은", "금 투자", "금이 ", "구리", "원자재", "채권", "비트코인", "코인", "부동산", "강남", "몰빵"),
    "기업과 산업": ("기업", "산업", "반도체", "hbm", "삼성전자", "하이닉스", "메모리", "mlcc", "기판", "정유", "화학", "k-energy", "빅테크", "메타", "ms 폭락", "종목", "청바지", "신기술주", "텐배거", "수익 모델", "핵심 섹터", "섹터", "ai 주식"),
    "가치평가와 분석 도구": ("가치평가", "저평가", "valuation", "modeling", "excel", "엑셀", "dart", "전자공시", "대시보드", "자동매매", "조건검색식", "클로드코드", "챗gpt", "프롬프트", "ai를 주식", "ai 활용", "financial modeling"),
    "기타": ("온수기", "태양열", "시골집", "수상한설계"),
}
NOTES_TOPICS = {
    "AI 지식창고(LLM Wiki)": (
        "llm wiki", "llm 위키", "카파시", "카르파티", "karpathy", "mindvault",
        "세컨드 브레인", "제2의 두뇌", "second brain", "llm 지식 기반", "지식 기반",
        "wiki 구축", "흑요석 rag", "obsidian rag", "자체 진화형", "cmds system",
        "나를 복제", "지식창고",
    ),
    "옵시디언 쓰는 법·플러그인": (
        "옵시디언", "옵시디안", "obsidian", "플러그인", "codexian", "마크다운", "데일리 노트",
        "노트북lm 완벽 임베드", "종합선물 세트", "일정 관리 최강자", "노션 버리고",
        "클로드 mcp",
    ),
    "RAG·검색·온톨로지": (
        "온톨로지", "ontology", "rag", "시맨틱 검색", "qmd", "graphiti",
        "지식 그래프", "knowledge graph", "벡터 검색", "검색",
    ),
    "기록·생각·공부법": (
        "gtd", "독서법", "파인만", "기록법", "노트메이킹", "노트테이킹",
        "천재처럼 생각", "시간 관리", "공부법", "기록이 더 중요", "지식관리 워크플로우",
    ),
    "AI 업무 시스템·에이전트": (
        "ai 업무 시스템", "ai 에이전트", "에이전트", "agent", "바이브 코딩",
        "챗봇 만들기", "자동 조사", "클로드 코드 오래 쓰면", "langgraph",
    ),
    "기타": (
        "인포맥스라이브", "시황", "윤지호", "데이터 분석", "생활기록부",
        "한기용", "나침반", "방황을 끝내",
    ),
}
PLAYLIST_TOPICS = {
    "투자": (INVEST_TOPICS, "기타"),
    "노트,지식관리": (NOTES_TOPICS, "기타"),
}


def safe_name(value: str) -> str:
    if "\ufffd" in value or re.search(r"_{2,}$", value):
        raise ValueError("재생목록 이름이 깨졌거나 불완전해 폴더를 만들지 않습니다.")
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .") or "재생목록"


def playlist(name: str) -> tuple[dict, list[dict]]:
    cache = yt.read_list_cache()
    entries = cache.get("lists", {})
    key = next((k for k in entries if yt.name_matches(name, k)), None)
    if not key:
        raise ValueError(f"재생목록 목록이 없습니다. 먼저 yt.py new \"{name}\" 을 실행하세요.")
    return {"name": key, **entries[key]}, entries[key].get("videos", [])


def out_dir(name: str) -> Path:
    path = OUT_ROOT / safe_name(name)
    path.mkdir(parents=True, exist_ok=True)
    return path


def metadata(video: dict) -> tuple[dict, Path]:
    folder = yt.find_existing_folder(video["id"])
    if folder is None:
        folder = yt.video_folder(video["id"], video.get("title") or video["id"])
    info_path = folder / "info.json"
    info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {}
    return info, folder


def cmd_fetch(name: str) -> int:
    item, videos = playlist(name)
    output = out_dir(item["name"])
    no_caption_path = output / "자막없음.json"
    no_caption = json.loads(no_caption_path.read_text(encoding="utf-8")) if no_caption_path.exists() else {}
    got = failed = 0
    for index, video in enumerate(videos, 1):
        info, folder = metadata(video)
        if (folder / "screen.txt").is_file() or (folder / "auto.txt").is_file():
            continue
        if video["id"] in no_caption:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f"yt-{video['id']}-") as temp:
            tempdir = Path(temp)
            if not info:
                try:
                    info, result = yt.ytdlp_info(video["id"], tempdir)
                except subprocess.TimeoutExpired:
                    failed += 1
                    print(f"다음에 다시 시도: {video.get('title', video['id'])} — 영상 정보 받기 시간 초과")
                    time.sleep(PAUSE_SECONDS)
                    continue
                if re.search(r"429|too many requests|rate.?limit", result.stderr + result.stdout, re.I):
                    print(f"429로 멈춤: {index}/{len(videos)}편까지 확인. 다음 fetch에서 이어 받습니다.")
                    return 2
                if result.returncode and not info:
                    message = (result.stderr or result.stdout or "정보를 받지 못함")
                    failed += 1
                    if re.search(r"members?[- ]only|join this channel|멤버 전용|회원 전용", message, re.I):
                        no_caption[video["id"]] = "멤버 전용 영상"
                        no_caption_path.write_text(json.dumps(no_caption, ensure_ascii=False, indent=2), encoding="utf-8")
                        print(f"자막 없음: {video.get('title', video['id'])} — 멤버 전용 영상")
                    else:
                        print(f"다음에 다시 시도: {video.get('title', video['id'])} — 영상 정보 받기 실패")
                    time.sleep(PAUSE_SECONDS)
                    continue
                if not info:
                    failed += 1
                    print(f"다음에 다시 시도: {video.get('title', video['id'])} — 영상 정보를 받지 못함")
                    time.sleep(PAUSE_SECONDS)
                    continue
            if info:
                keep = {key: info.get(key) for key in yt.INFO_KEYS}
                (folder / "info.json").write_text(json.dumps(keep, ensure_ascii=False, indent=2), encoding="utf-8")
            picked = yt.pick_caption_track(info or {})
            if not picked:
                no_caption[video["id"]] = "사람이 올린 한국어·자동 한국어·사람 영어·자동 영어 자막이 없음"
                failed += 1
                print(f"자막 없음: {video.get('title', video['id'])} — {no_caption[video['id']]}")
                no_caption_path.write_text(json.dumps(no_caption, ensure_ascii=False, indent=2), encoding="utf-8")
                time.sleep(PAUSE_SECONDS)
                continue
            lang, is_auto, label = picked
            try:
                result = yt.ytdlp_subtitle(video["id"], tempdir, lang, is_auto)
            except subprocess.TimeoutExpired:
                failed += 1
                print(f"다음에 다시 시도: {video.get('title', video['id'])} — {label} 자막 받기 시간 초과")
                time.sleep(PAUSE_SECONDS)
                continue
            if re.search(r"429|too many requests|rate.?limit", result.stderr + result.stdout, re.I):
                print(f"429로 멈춤: {index}/{len(videos)}편까지 확인. 다음 fetch에서 이어 받습니다.")
                return 2
            files = {p.name[len(video["id"]) + 1:]: str(p) for p in tempdir.iterdir() if p.is_file() and p.name.startswith(video["id"] + ".")}
            chosen = yt.choose_caption(info or {}, files)
            if not chosen:
                failed += 1
                message = result.stderr or result.stdout or ""
                if re.search(r"members?[- ]only|join this channel|멤버 전용|회원 전용", message, re.I):
                    no_caption[video["id"]] = "멤버 전용 영상"
                    no_caption_path.write_text(json.dumps(no_caption, ensure_ascii=False, indent=2), encoding="utf-8")
                    print(f"자막 없음: {video.get('title', video['id'])} — 멤버 전용 영상")
                else:
                    print(f"다음에 다시 시도: {video.get('title', video['id'])} — {label} 자막 받기 실패")
            else:
                path, label = chosen
                raw = Path(path).read_text(encoding="utf-8")
                events = yt.json3_events(json.loads(raw)) if path.endswith(".json3") else yt.vtt_events(raw)
                (folder / "auto.txt").write_text(f"자막 출처: {label}\n" + yt.captions_text(events, info.get("chapters"), dedupe=label.endswith("orig")), encoding="utf-8")
                no_caption.pop(video["id"], None)
                got += 1
                print(f"받음 {index}/{len(videos)}: {video.get('title', video['id'])}")
            no_caption_path.write_text(json.dumps(no_caption, ensure_ascii=False, indent=2), encoding="utf-8")
        time.sleep(PAUSE_SECONDS)
    print(f"대본 받음 {got}편 · 자막 없음/실패 {failed}편 · 전체 {len(videos)}편")
    return 0


def duration_seconds(info: dict, video: dict) -> int:
    if info.get("duration"):
        return int(info["duration"])
    raw = video.get("length", "")
    total = 0
    for value, unit in re.findall(r"(\d+)\s*(시간|분|초)", raw):
        total += int(value) * {"시간": 3600, "분": 60, "초": 1}[unit]
    return total


def topics_for_playlist(playlist_name: str | None = None) -> tuple[dict[str, tuple[str, ...]], str]:
    if playlist_name:
        norm = yt.normalized_name(playlist_name)
        for key, spec in PLAYLIST_TOPICS.items():
            key_norm = yt.normalized_name(key)
            if norm == key_norm or (key_norm and key_norm in norm):
                return spec
    return TOPICS, "생성형 AI·모델"


def topic_for(text: str, playlist_name: str | None = None) -> str:
    topics, default = topics_for_playlist(playlist_name)
    lowered = unicodedata.normalize("NFC", text).casefold()
    scores = {topic: sum(lowered.count(term.casefold()) for term in terms) for topic, terms in topics.items()}
    return max(scores, key=scores.get) if max(scores.values(), default=0) else default


def read_topics(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["id"]: row["주제"] for row in csv.DictReader(stream) if row.get("id") and row.get("주제")}


def stamp_lines(text: str) -> str:
    out = []
    next_mark = 0
    for line in text.splitlines():
        heading = re.match(r"\s*#{1,6}\s*(\d{1,3}:\d{2}(?::\d{2})?)\s*(.*)",line)
        if heading:
            try: seconds=yt.parse_time(heading.group(1))
            except ValueError: out.append(line.strip()); continue
            out.append(f"### {seconds // 3600}:{(seconds // 60) % 60:02d}:{seconds % 60:02d} {heading.group(2).strip()}".rstrip())
            continue
        match = re.match(r"\s*\[(\d{1,3}:\d{2}(?::\d{2})?)\]\s*(.*)", line)
        if not match:
            match = re.match(r"\s*(\d{1,3}:\d{2}(?::\d{2})?)\s+(.*)", line)
        if not match:
            if line.strip():
                out.append(line.strip())
            continue
        try:
            seconds = yt.parse_time(match.group(1))
        except ValueError:
            out.append(line.strip())
            continue
        if seconds >= next_mark:
            out.append(f"[{seconds // 3600}:{(seconds // 60) % 60:02d}:{seconds % 60:02d}] {match.group(2).strip()}")
            next_mark = seconds + 90
        else:
            out.append(match.group(2).strip())
    return "\n".join(x for x in out if x)


def _screen_transcript_complete(path: Path, duration: int) -> bool:
    """screen.txt 는 전체 재생 구간을 덮을 때만 대본으로 쓴다."""
    if not path.is_file(): return False
    marks=[]
    for line in path.read_text(encoding="utf-8",errors="replace").splitlines():
        m=re.match(r"\s*\[(\d{1,2}:\d{2}(?::\d{2})?)\]",line)
        if m:
            try: marks.append(yt.parse_time(m.group(1)))
            except ValueError: pass
    if not marks: return False
    if duration <= 0: return len(marks)>=2 and marks[-1]-marks[0] >= 300
    return marks[0] <= max(90,duration*.1) and marks[-1] >= duration*.85


def render_video(video: dict, info: dict, folder: Path, display_title: str | None = None) -> tuple[str, str]:
    screen, auto = folder / "screen.txt", folder / "auto.txt"
    seconds = duration_seconds(info, video)
    transcript = screen if _screen_transcript_complete(screen,seconds) else auto
    if not transcript.is_file():
        return "", ""
    body = transcript.read_text(encoding="utf-8", errors="replace")
    body = re.sub(r"^자막 출처:.*\n", "", body, count=1)
    body = stamp_lines(body)
    label=(display_title or info.get("title") or video.get("title") or video["id"]).replace("[","(").replace("]",")")
    annotated=[]
    for line in body.splitlines():
        if re.match(r"^\[\d+:\d{2}:\d{2}\]",line):
            line=re.sub(r"^(\[\d+:\d{2}:\d{2})(\])",rf"\1 · 영상: {label}\2",line,count=1)
        elif re.match(r"^### \d+:\d{2}:\d{2}\b",line):
            line += f" · 영상: {label}"
        annotated.append(line)
    body="\n".join(annotated)
    source = "화면 자막(screen.txt)" if transcript == screen else "자동 자막(auto.txt)"
    title = info.get("title") or video.get("title") or video["id"]
    channel = info.get("channel") or video.get("channel") or "확인 안 됨"
    uploaded = info.get("upload_date") or "확인 안 됨"
    if re.fullmatch(r"\d{8}", str(uploaded)):
        uploaded = f"{uploaded[:4]}-{uploaded[4:6]}-{uploaded[6:]}"
    url = info.get("webpage_url") or f"https://www.youtube.com/watch?v={video['id']}"
    body = re.sub(r"(?m)^## (?=\d{1,2}:\d{2}(?::\d{2})?\b)", "### ", body)
    text = f"## {title}\n- 채널: {channel}\n- 올린 날: {uploaded}\n- 주소: {url}\n- 길이: {yt.stamp(seconds) if seconds else video.get('length', '확인 안 됨')}\n- 대본: {source}\n\n{body}\n"
    return text, source


def cmd_build(name: str) -> int:
    item, videos = playlist(name)
    output = out_dir(item["name"])
    topic_path = output / "주제.csv"
    topics = read_topics(topic_path)
    records, long_records = {}, []
    topic_rows = []
    no_caption = json.loads((output / "자막없음.json").read_text(encoding="utf-8")) if (output / "자막없음.json").exists() else {}
    title_labels={}
    for video in videos:
        info,_=metadata(video); full=info.get("title") or video.get("title") or video["id"]
        label=full.split("|",1)[0].strip().replace("[","(").replace("]",")")
        if len(label)>40: label=label[:40].rstrip()
        title_labels[video["id"]]=label or video["id"]
    collisions={}
    for vid,label in title_labels.items(): collisions.setdefault(label.casefold(),[]).append(vid)
    for vid,label in list(title_labels.items()):
        if len(collisions[label.casefold()])>1: title_labels[vid]=f"{label[:34]} · {vid[:5]}"
    for video in videos:
        info, folder = metadata(video)
        title = info.get("title") or video.get("title")
        if video["id"] not in topics:
            topics[video["id"]] = topic_for(f"{title or ''}\n{info.get('description') or ''}", item["name"])
        topic_rows.append((video["id"], title or "", topics[video["id"]]))
        rendered, source = render_video(video, info, folder, title_labels[video["id"]])
        if not rendered:
            continue
        transcript_path = folder / ("screen.txt" if source == "화면 자막(screen.txt)" else "auto.txt")
        raw_transcript = transcript_path.read_text(encoding="utf-8", errors="replace")
        chars = len(re.sub(r"\s+", "", raw_transcript))
        seconds = duration_seconds(info, video)
        # A short screen capture can be an incomplete window rather than a full transcript.
        if seconds >= 600 and chars < max(500, seconds * 3):
            print(f"짧은 대본 의심: {title or video['id']} · {chars}자/{seconds}초 · {transcript_path.name}")
        if (folder / "screen.txt").is_file() and not _screen_transcript_complete(folder / "screen.txt",seconds):
            print(f"부분 화면 자막 제외: {title or video['id']} · 전체 대본으로 보지 않음")
        entry = (video, info, rendered, source)
        if duration_seconds(info, video) >= LONG_SECONDS:
            long_records.append(entry)
        else:
            records.setdefault(topics[video["id"]], []).append(entry)
    with topic_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "제목", "주제"])
        writer.writerows(topic_rows)
    changed = []
    outputs = []
    manifest_path=output/"분할.json"
    try: manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError,ValueError): manifest={}
    for topic,entries in sorted(records.items()):
        if not entries: continue
        base=safe_name(topic); limit=250_000
        sizes={}; counts={}
        # Measure the entries that already have a fixed assignment before placing new videos.
        for entry in entries:
            part=manifest.get(entry[0]["id"])
            if isinstance(part,int) and part>0:
                sizes[part]=sizes.get(part,0)+len(entry[2].encode("utf-8")); counts[part]=counts.get(part,0)+1
        for entry in entries:
            vid=entry[0]["id"]; part=manifest.get(vid)
            if not isinstance(part,int) or part<1:
                chunk_size=len(entry[2].encode("utf-8"))
                part=next((candidate for candidate in sorted(sizes) if sizes[candidate]+chunk_size<=limit),max(sizes,default=0)+1)
                manifest[vid]=part; sizes[part]=sizes.get(part,0)+chunk_size; counts[part]=counts.get(part,0)+1
        for part in sorted(set(manifest[e[0]["id"]] for e in entries)):
            selected=[e for e in entries if manifest[e[0]["id"]]==part]
            file=output/f"{base}{'' if part==1 else f' {part}'}.md"
            body=f"# {topic}{'' if part==1 else f' {part}'}\n\n영상 수: {len(selected)}\n\n"+"\n---\n\n".join(e[2] for e in selected)
            digest=hashlib.sha256(body.encode("utf-8")).hexdigest()
            if not file.exists() or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
                file.write_text(body,encoding="utf-8",newline="\n"); changed.append(file.name)
            outputs.append((file,body))
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    for video, info, rendered, source in long_records:
        file = output / f"긴 영상 - {safe_name(info.get('title') or video.get('title') or video['id'])} {video['id']}.md"
        body = f"# 긴 영상\n\n{rendered}"
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if not file.exists() or hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            file.write_text(body, encoding="utf-8", newline="\n")
            changed.append(file.name)
        outputs.append((file, body))
    if len(outputs)>40:
        raise RuntimeError(f"묶음이 {len(outputs)}개입니다. 노트북 소스 40개 제한을 넘겨 멈춥니다.")
    active_names = [file.name for file, _ in outputs]
    (output / "묶음.json").write_text(json.dumps(active_names, ensure_ascii=False, indent=2), encoding="utf-8")
    uploaded = json.loads((output / "올림.json").read_text(encoding="utf-8")) if (output / "올림.json").exists() else {}
    # NotebookLM keeps each merged source below 500,000 words.
    for file, body in outputs:
        if len(re.findall(r"\b[\w가-힣]+\b", body)) > 450_000:
            raise RuntimeError(f"소스 낱말 한도에 가까워 분할이 필요함: {file.name}")
    guide = [f"# {item['name']} 길잡이", "", f"만든 날: {datetime.now().date().isoformat()}", "", "## 주제별 소스", ""]
    guide += [f"- {file.name}: {len(records.get(file.stem, []))}편" for file, _ in outputs if not file.name.startswith("긴 영상")]
    guide += ["", "## 영상 목록", ""]
    for video in videos:
        info, folder = metadata(video)
        if not (folder / "screen.txt").is_file() and not (folder / "auto.txt").is_file():
            continue
        title = info.get("title") or video.get("title") or video["id"]
        date = info.get("upload_date") or "확인 안 됨"
        guide.append(f"- {title} — {topics[video['id']]} — {date} — https://www.youtube.com/watch?v={video['id']}")
    (output / "길잡이.md").write_text("\n".join(guide) + "\n", encoding="utf-8", newline="\n")
    print(f"묶음 {len(outputs)}개 · 새로 바뀐 묶음 {len(changed)}개 · 올림 확인 {len(uploaded)}개")
    for file, body in outputs:
        print(f"{file.name}\t{len(re.findall(r'\b[\w가-힣]+\b', body))} 낱말")
    return 0


def normalize_quote(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"(?i)\bmore_horiz\b|\barrow_upward\b|\[자막 의심\]", "", text)
    return re.sub(r"[^\w가-힣]+", "", text).casefold()


def _quote_fragments(quote: str) -> list[str]:
    return [part.strip() for part in re.split(r"\.{3,}|…", quote) if normalize_quote(part)]


def _timestamp_seconds(value: str) -> int:
    parts = [int(part) for part in value.split(":")]
    return parts[-1] + parts[-2] * 60 + (parts[-3] * 3600 if len(parts) == 3 else 0)


_OPEN_PARENS = "(（"
_CLOSE_PARENS = ")）"
_QUOTE_CLOSE_CHARS = '”"」』'
_TIMESTAMP_CORE = r"\d{1,3}:\d{2}(?::\d{2})?"
_RANGE_RE = re.compile(rf"\[?({_TIMESTAMP_CORE})\]?\s*[~–\-]\s*\[?({_TIMESTAMP_CORE})\]?")
_STAMP_RE = re.compile(rf"\[({_TIMESTAMP_CORE})\]|(?<![\d:])({_TIMESTAMP_CORE})(?![\d:])")
_NUMBERED_ITEM_RE = re.compile(r"(?<![\d.])\d{1,2}\.\s+(?:영상:\s*)?")


def _match_paren_forward(text: str, start: int) -> tuple[int, int] | None:
    if start < 0 or start >= len(text) or text[start] not in _OPEN_PARENS:
        return None
    depth = 0
    last_close = None
    for index in range(start, len(text)):
        ch = text[index]
        if ch == "\n":
            return (start, last_close + 1) if last_close is not None else None
        if ch in _OPEN_PARENS:
            depth += 1
        elif ch in _CLOSE_PARENS:
            depth -= 1
            last_close = index
            if depth == 0:
                return (start, index + 1)
            # AI 가 제목 속 여는 괄호를 닫지 않고 '[시각])' 로 끝내는 경우(예: '(제목 (성공예감, [0:01:39])')
            before_close = text[max(start, index - 14):index]
            after_close = text[index + 1:index + 12]
            if re.search(rf"{_TIMESTAMP_CORE}\]?$", before_close) and (
                not after_close or after_close[0] == "\n" or re.match(r"^(?:,\s*|\s+)[“\"「『]", after_close)
            ):
                return (start, index + 1)
    return (start, last_close + 1) if last_close is not None else None


def _match_paren_backward(text: str, end: int) -> tuple[int, int] | None:
    if end <= 0 or end > len(text) or text[end - 1] not in _CLOSE_PARENS:
        return None
    depth = 0
    last_open = None
    for index in range(end - 1, -1, -1):
        ch = text[index]
        if ch == "\n":
            return (last_open, end) if last_open is not None else None
        if ch in _CLOSE_PARENS:
            depth += 1
        elif ch in _OPEN_PARENS:
            depth -= 1
            last_open = index
            if depth == 0:
                return (index, end)
    return (last_open, end) if last_open is not None else None


def _suffix_paren_citation(answer: str, quote_end: int) -> str | None:
    """인용 바로 뒤(같은 줄)에 붙은 괄호 인용을 괄호 짝을 맞춰 읽는다."""
    index = quote_end
    if index < len(answer) and answer[index] in _QUOTE_CLOSE_CHARS:
        index += 1
    # 각주([1], [2])와 같은 줄 공백만 건너뛴다.
    skip = re.match(r"(?:[ \t]*\[\d{1,2}\])*[ \t]*", answer[index:])
    index += skip.end() if skip else 0
    span = _match_paren_forward(answer, index)
    return answer[span[0] + 1:span[1] - 1] if span else None


def _prefix_paren_citation(answer: str, quote_start: int) -> str | None:
    """인용 바로 앞에 붙은 괄호 인용을 괄호 짝을 맞춰 읽는다."""
    index = quote_start
    if index > 0 and answer[index - 1] in '“"「『':
        index -= 1
    while index > 0 and answer[index - 1] in " \t:：":
        index -= 1
    span = _match_paren_backward(answer, index)
    return answer[span[0] + 1:span[1] - 1] if span else None


def _extract_timestamps_from_text(text: str) -> list[str]:
    """구간([0:30:03] ~ [0:33:09])을 유지하고 단일 시각을 순서대로 뽑는다."""
    range_spans: list[tuple[int, int]] = []
    items: list[tuple[int, str]] = []
    for match in _RANGE_RE.finditer(text):
        range_spans.append(match.span())
        items.append((match.start(), f"{match.group(1)} ~ {match.group(2)}"))
    for match in _STAMP_RE.finditer(text):
        ms, me = match.span()
        if any(rs <= ms and me <= re_ for rs, re_ in range_spans):
            continue
        items.append((ms, match.group(1) or match.group(2)))
    items.sort(key=lambda pair: pair[0])
    return [value for _, value in items]


def _quote_span(answer: str, quote: str, position: int | None = None) -> tuple[int, int] | None:
    pos = answer.find(quote) if position is None else position
    if pos < 0:
        return None
    return (pos, pos + len(quote))


def _common_prefix_len(a: str, b: str) -> int:
    limit = min(len(a), len(b))
    index = 0
    while index < limit and a[index] == b[index]:
        index += 1
    return index


def _match_title_in_text(text: str, titles: list[str], prefer_last: bool = False, allow_truncated: bool = False) -> str | None:
    """기호를 뺀 글에서 제목 앞부분(12글자, 짧으면 전체)을 찾고, 겹치면 더 길게 견줘 가른다."""
    norm_text = normalize_quote(text)
    if not norm_text:
        return None
    best = None
    for title in titles:
        norm_title = normalize_quote(title)
        if len(norm_title) < 4:
            continue
        prefix = norm_title[:min(12, len(norm_title))]
        start = 0
        while True:
            pos = norm_text.find(prefix, start)
            if pos < 0:
                break
            shared = _common_prefix_len(norm_text[pos:], norm_title)
            score = (1, pos, shared, len(norm_title)) if prefer_last else (1, shared, len(norm_title), -pos)
            if best is None or score > best[0]:
                best = (score, title)
            start = pos + 1
    if best:
        return best[1]
    if allow_truncated:
        # '|', '/' 앞까지만 적은 제목(예: '내가 병목인 이유', '동네 치과의 AX 전환기')도 앞부분이 맞으면 같은 영상으로 본다.
        cand = normalize_quote(re.sub(r"(?:,\s*)?\[?" + _TIMESTAMP_CORE + r"\]?(?:\s*[~–\-]\s*\[?" + _TIMESTAMP_CORE + r"\]?)?\s*$", "", text.strip()))
        if len(cand) >= 6:
            hits = [title for title in titles if normalize_quote(title).startswith(cand)]
            if hits:
                return max(hits, key=lambda title: len(normalize_quote(title)))
    return None


def _match_unique_title_prefix(text: str, titles: list[str]) -> str | None:
    """번호 제목 줄은 8글자 이상인 유일한 앞부분만 허용한다."""
    raw_candidate = re.sub(r"(?:,\s*)?\[?" + _TIMESTAMP_CORE + r"\]?(?:\s*[~–\-]\s*\[?" + _TIMESTAMP_CORE + r"\]?)?\s*$", "", text.strip())
    def title_line_key(value: str) -> str:
        value = unicodedata.normalize("NFC", value).casefold()
        return "".join(ch for ch in value if ch.isalnum() or ch.isspace())
    candidate = title_line_key(raw_candidate)
    if len(raw_candidate) < 8 or not candidate:
        return None
    hits = [title for title in titles if _common_prefix_len(title_line_key(title), candidate) >= 8]
    return hits[0] if len(hits) == 1 else None


def _item_start_before(answer: str, position: int) -> int:
    """같은 번호 항목이 시작되는 위치를 찾는다."""
    matches = list(_NUMBERED_ITEM_RE.finditer(answer[:position]))
    return matches[-1].start() if matches else 0


def _answer_timestamps(answer: str, quote: str, position: int | None = None) -> list[str]:
    """인용 뒤 괄호 → 앞 괄호/같은 줄 앞 시각 → 같은 번호 항목 시각 줄 차례로 그 인용에 붙은 것만 읽는다."""
    span = _quote_span(answer, quote, position)
    if span is None:
        return []
    q_start, q_end = span
    # 1) 인용 바로 뒤 괄호 인용 (제목, [시각]) 또는 같은 줄 바로 뒤 [시각]
    suffix = _suffix_paren_citation(answer, q_end)
    if suffix is not None:
        times = _extract_timestamps_from_text(suffix)
        if times:
            return times
    tail_start = q_end + (1 if q_end < len(answer) and answer[q_end] in _QUOTE_CLOSE_CHARS else 0)
    tail = answer[tail_start:tail_start + 80]
    trailing = re.match(r"(?:[ \t]*\[\d{1,2}\])*[ \t]*(\[?" + _TIMESTAMP_CORE + r"\]?(?:\s*[~–\-]\s*\[?" + _TIMESTAMP_CORE + r"\]?)?)", tail)
    if trailing and not re.match(r"[ \t]*:[ \t]*[“\"「『]", tail[trailing.end():]):
        times = _extract_timestamps_from_text(trailing.group(1))
        if times:
            return times
    # 2) 인용 바로 앞 괄호 인용 (제목, [시각]) "말"
    prefix = _prefix_paren_citation(answer, q_start)
    if prefix is not None:
        times = _extract_timestamps_from_text(prefix)
        if times:
            return times
    # 2b) 같은 줄에서 인용 바로 앞에 붙은 시각 (이전 인용의 닫는 따옴표를 넘지 않는다)
    line_start = answer.rfind("\n", 0, q_start) + 1
    before_on_line = answer[line_start:q_start]
    # 이전 닫는 따옴표 뒤만 봐서 앞 인용의 시각을 가져오지 않는다.
    if before_on_line and before_on_line[-1] in '“"「『':
        before_on_line = before_on_line[:-1]
    last_close = max((before_on_line.rfind(ch) for ch in _QUOTE_CLOSE_CHARS), default=-1)
    if last_close >= 0:
        before_on_line = before_on_line[last_close + 1:]
    times = _extract_timestamps_from_text(before_on_line)
    if times:
        return times
    # 3) 같은 번호 항목(또는 앞 줄들)의 가장 가까운 시각 줄 — 다음 인용으로 넘어가지 않는다.
    item_start = _item_start_before(answer, q_start)
    before_lines = answer[item_start:line_start].splitlines()
    for line in reversed(before_lines):
        # 다른 인용이 이미 붙은 줄([시각]: "...")은 건너뛰고 멈춘다.
        if re.search(r'[“"「『].+[”"」』]', line):
            continue
        found = _extract_timestamps_from_text(line)
        if found:
            return found
    return []


def _cited_video_title(answer: str, quote: str, titles: list[str], subtitles: list[str] | None = None, position: int | None = None) -> str | None:
    """인용 바로 뒤 괄호 → 바로 앞 괄호 → 같은 번호 항목의 제목 줄 차례로 가장 가까운 제목을 찾는다."""
    span = _quote_span(answer, quote, position)
    if span is None:
        return None
    q_start, q_end = span
    sub_list = subtitles or []
    # 1) 인용 바로 뒤 괄호 인용
    suffix = _suffix_paren_citation(answer, q_end)
    if suffix is not None:
        matched = _match_title_in_text(suffix, titles, allow_truncated=True)
        if matched:
            return matched
    # 2) 인용 바로 앞 괄호 인용
    prefix = _prefix_paren_citation(answer, q_start)
    if prefix is not None:
        matched = _match_title_in_text(prefix, titles, allow_truncated=True)
        if matched:
            return matched
    # 3) 같은 번호 항목의 영상 제목 줄 / 번호 제목 줄 (가장 가까운 것부터)
    heading_context = answer[:q_start]
    markers = list(_NUMBERED_ITEM_RE.finditer(heading_context))
    labelled = list(re.finditer(r"(?m)^[\s*(•-]*영상\s*제목\s*[:：]\s*(.+?)\)?\s*$", heading_context))
    if labelled:
        # 가장 가까운 '영상 제목:' 줄이 마지막 번호 제목보다 뒤이거나 같은 항목에 있을 때 먼저 쓴다.
        label_match = labelled[-1]
        clean_label = re.sub(r"\[\d+\]\s*$", "", label_match.group(1).strip())
        named = _match_title_in_text(clean_label, titles, allow_truncated=True)
        if named:
            if not markers or label_match.start() >= markers[-1].start():
                return named
            # 번호 제목이 더 가까우면 번호 제목에 영상이 있을 때 그쪽을 우선한다.
            closer_title = None
            for marker in reversed(markers):
                if marker.start() < label_match.start():
                    break
                heading = heading_context[marker.end():min(len(heading_context), marker.end() + 240)].split("\n", 1)[0]
                clean_heading = re.sub(r"\[\d+\]\s*$", "", heading)
                closer_title = _match_title_in_text(clean_heading, titles, prefer_last=True) or _match_unique_title_prefix(clean_heading, titles)
                if closer_title:
                    return closer_title
            return named
    for index in range(len(markers) - 1, -1, -1):
        marker = markers[index]
        end = markers[index + 1].start() if index + 1 < len(markers) else len(heading_context)
        heading = heading_context[marker.end():min(end, marker.end() + 240)].split("\n", 1)[0]
        clean_heading = re.sub(r"\[\d+\]\s*$", "", heading)
        named = _match_title_in_text(clean_heading, titles, prefer_last=True) or _match_unique_title_prefix(clean_heading, titles)
        if named:
            return named
    # 번호 항목이 없는 짧은 답에서는 '제목' 영상 대본 같은 앞문장이나 '영상: ...' 표기를 본다.
    if not markers:
        matched = _match_title_in_text(heading_context[max(0, q_start - 300):q_start], titles, prefer_last=True)
        if matched:
            return matched
    # 제목이 끝내 없으면 같은 차례로 소제목을 본다.
    if suffix is not None:
        matched = _match_title_in_text(suffix, sub_list)
        if matched:
            return matched
    if prefix is not None:
        matched = _match_title_in_text(prefix, sub_list)
        if matched:
            return matched
    video_lines = list(re.finditer(r"영상:\s*([^\n“\"「『]+)", heading_context[max(0, q_start - 300):q_start]))
    if video_lines:
        matched = _match_title_in_text(video_lines[-1].group(1), titles) or _match_title_in_text(video_lines[-1].group(1), sub_list)
        if matched:
            return matched
    return None


def _parse_time_range(value: str) -> tuple[int, int] | None:
    stripped = value.strip()
    match = _RANGE_RE.fullmatch(stripped)
    if match:
        a, b = _timestamp_seconds(match.group(1)), _timestamp_seconds(match.group(2))
        return (min(a, b), max(a, b))
    if re.fullmatch(_TIMESTAMP_CORE, stripped):
        sec = _timestamp_seconds(stripped)
        return (sec, sec)
    return None


def _time_matches(cited: list[str], actual: str | None, heading: str | None, segments: list[dict]) -> str:
    """그 말이 든 구간(앞뒤 30초)이나 그 구간의 소제목 시각을 대면 맞음. 구간 표기도 허용한다."""
    if not cited or not actual:
        return "모름"
    start = _timestamp_seconds(actual)
    end = min((_timestamp_seconds(seg["time"]) for seg in segments if seg.get("time") and _timestamp_seconds(seg["time"]) > start), default=start + 90)
    heading_sec = _timestamp_seconds(heading) if heading else None
    for value in cited:
        parsed = _parse_time_range(value)
        if not parsed:
            continue
        c_start, c_end = parsed
        if c_start - 30 <= end and start - 30 <= c_end:
            return "맞음"
        if heading_sec is not None and c_start <= heading_sec <= c_end:
            return "맞음"
    return "틀림"


def transcript_quote_checks(answer: str, videos: list[dict], bundle_dir: Path | None = None) -> list[dict]:
    """인용이 걸친 시각·소제목도 이어 붙인 대본에서 찾아 위치로 견준다."""
    quotes = re.findall(r'[“"「『](.+?)[”"」』]', answer, flags=re.S)
    sources = []
    bundled = {}
    if bundle_dir and bundle_dir.is_dir():
        bundle_texts=[(path,path.read_text(encoding="utf-8",errors="replace")) for path in bundle_dir.glob("*.md")]
        for video in videos:
            marker=f"watch?v={video['id']}"
            for path,body in bundle_texts:
                pos=body.find(marker)
                if pos<0: continue
                start=body.rfind("\n## ",0,pos)
                if start<0: start=0
                # 긴 영상은 대본 안의 큰 소제목도 "## " 라, 다음 줄이 채널인 곳만 새 영상으로 본다.
                following=re.compile(r"\n(?:---\n|## [^\n]*\n- 채널:)").search(body,pos)
                section=body[start:following.start() if following else len(body)]
                # 길잡이에도 모든 URL이 있으므로, 실제 대본 섹션만 고른다.
                if "- 대본:" not in section:
                    continue
                bundled[video["id"]]=(section,path.name)
                break
    stamp_re = re.compile(r"^\s*\[(\d{1,3}:\d{2}(?::\d{2})?)(?:\s*·\s*영상:\s*[^\]]+)?\]\s*(.*)$")
    heading_re = re.compile(r"^\s*#{1,6}\s*(\d{1,3}:\d{2}(?::\d{2})?)\s*(.*)$")
    subtitle_re = re.compile(r"^\s*#{1,6}\s+(.+?)\s*$")
    for video in videos:
        info, folder = metadata(video)
        seconds=duration_seconds(info,video)
        file=folder/"screen.txt" if _screen_transcript_complete(folder/"screen.txt",seconds) else folder/"auto.txt"
        bundle_raw=bundled.get(video["id"],(None,None))[0]
        if not bundle_raw and not file.is_file():
            continue
        raw = bundle_raw or file.read_text(encoding="utf-8", errors="replace")
        raw = re.sub(r"^자막 출처:.*\n", "", raw, count=1)
        lines = raw.splitlines()
        title = info.get("title") or video.get("title") or video["id"]
        url = info.get("webpage_url") or f"https://www.youtube.com/watch?v={video['id']}"
        marks=[]; current_time=None; current_subtitle=None; subtitle_time=None; current_lines=[]
        def flush():
            if current_lines:
                marks.append({"time": current_time, "subtitle": current_subtitle, "subtitle_time": subtitle_time, "text": "\n".join(current_lines)})
        for line in lines:
            stamp=stamp_re.match(line); heading=heading_re.match(line); m=stamp or heading
            if m:
                flush(); current_time=m.group(1); current_lines=[]
                if heading:
                    subtitle_text=re.sub(r"\s*·\s*영상:\s*.*$","",m.group(2)).strip()
                    current_subtitle=subtitle_text or None
                if heading: subtitle_time=current_time
                content=(re.sub(r"\s*·\s*영상:\s*.*$","",m.group(2)) if heading else m.group(2)).strip()
                if content and not heading: current_lines.append(content)
            elif subtitle_re.match(line):
                flush(); current_subtitle=subtitle_re.match(line).group(1); current_lines=[]
            elif line.strip() and not line.lstrip().startswith("-"):
                current_lines.append(line.strip())
        flush()
        sources.append((title,video["id"],url,marks))
    # 일부 긴 영상은 묶음에는 있지만 재생목록 화면에서 읽힌 99편 목록에는 없을 수 있다.
    known_ids={row[1] for row in sources}
    for path,body in (bundle_texts if bundle_dir and bundle_dir.is_dir() else []):
        for section in re.split(r"(?m)(?=^## [^\n]*\n- 채널:)",body):
            if "- 대본:" not in section:
                continue
            url_match=re.search(r"(?m)^- 주소: (https?://\S+)",section)
            if not url_match: continue
            url=url_match.group(1); vid_match=re.search(r"[?&]v=([\w-]+)",url)
            if not vid_match or vid_match.group(1) in known_ids: continue
            vid=vid_match.group(1); title_match=re.match(r"^## ([^\r\n]+)",section)
            title=title_match.group(1).strip() if title_match else vid
            marks=[]; current_time=None; current_subtitle=None; subtitle_time=None; current_lines=[]
            def flush_bundle():
                if current_lines:
                    marks.append({"time":current_time,"subtitle":current_subtitle,"subtitle_time":subtitle_time,"text":"\n".join(current_lines)})
            for line in section.splitlines():
                stamp=stamp_re.match(line); heading=heading_re.match(line); m=stamp or heading
                if m:
                    flush_bundle(); current_time=m.group(1); current_lines=[]
                    if heading:
                        subtitle_text=re.sub(r"\s*·\s*영상:\s*.*$","",m.group(2)).strip()
                        current_subtitle=subtitle_text or None; subtitle_time=current_time
                    content=(re.sub(r"\s*·\s*영상:\s*.*$","",m.group(2)) if heading else m.group(2)).strip()
                    if content and not heading: current_lines.append(content)
                elif subtitle_re.match(line):
                    flush_bundle(); current_subtitle=subtitle_re.match(line).group(1); current_lines=[]
                elif line.strip() and not line.lstrip().startswith("-"):
                    current_lines.append(line.strip())
            flush_bundle()
            sources.append((title,vid,url,marks)); known_ids.add(vid)
    # 각 영상의 정규화된 한 줄 본문과 문자 위치별 가장 가까운 시각을 만든다.
    indexed=[]
    for title,vid,url,segments in sources:
        chars=[]; times=[]; subtitles=[]
        for seg in segments:
            raw=unicodedata.normalize("NFC", seg["text"])
            for ch in raw:
                normalized=normalize_quote(ch)
                if not normalized: continue
                for item in normalized:
                    chars.append(item); times.append(seg.get("time")); subtitles.append(seg.get("subtitle"))
        indexed.append((title,vid,url,"".join(chars),times,subtitles,segments))
    results=[]
    all_titles=list(dict.fromkeys(row[0] for row in sources))
    all_subtitles=list(dict.fromkeys(seg.get("subtitle") for row in sources for seg in row[3] if seg.get("subtitle")))
    # 낱말 하나나 영상 제목에 친 따옴표는 대본에서 옮긴 말이 아니다.
    title_keys={normalize_quote(row[0]) for row in sources}
    # 짧아도 문장으로 끝나면(마침표 따위) 옮긴 말로 본다.
    quotes=[q for q in quotes if (len(normalize_quote(q))>=10 or re.search(r'[.?!]\s*$',q)) and not any(normalize_quote(q) in key for key in title_keys)]
    search_from=0
    for quote in quotes:
        fragments = _quote_fragments(quote); needles = [normalize_quote(part) for part in fragments]
        match=None; best=(0,None,None)
        quote_position=answer.find(quote,search_from)
        if quote_position<0:
            quote_position=answer.find(quote)
        if quote_position>=0:
            search_from=quote_position+len(quote)
        cited_times=_answer_timestamps(answer,quote,position=quote_position)
        cited_title=_cited_video_title(answer,quote,all_titles,all_subtitles,position=quote_position)
        for title,vid,url,joined,times,subtitles,segments in indexed:
            found=bool(needles) and all(needle in joined for needle in needles)
            if found:
                pos=joined.find(needles[0])
                tm=times[pos] if pos < len(times) else None
                subtitle=subtitles[pos] if pos < len(subtitles) else None
                segment=next((seg for seg in segments if seg.get("time")==tm and seg.get("subtitle")==subtitle),{})
                title_key=unicodedata.normalize("NFC",title).casefold(); cited_key=unicodedata.normalize("NFC",cited_title or "").casefold()
                sub_key=unicodedata.normalize("NFC",subtitle or "").casefold()
                video_match="모름" if not cited_title else "맞음" if cited_key in title_key or title_key in cited_key else "소제목" if subtitle and cited_key==sub_key else "틀림"
                time_match=_time_matches(cited_times,tm,segment.get("subtitle_time"),segments)
                match={"quote":quote,"status":"있음","similarity":1.0,"video_match":video_match,"cited_video_title":cited_title,"timestamp_match":time_match,
                    "answer_timestamps":cited_times,"answer_timestamp":cited_times,"video_title":title,"subtitle":subtitle,"video_id":vid,"timestamp":tm,"youtube_url":url}
                break
            for needle in needles:
                if not needle: continue
                width=max(6,len(needle)//4)
                for anchor in dict.fromkeys((0,len(needle)//2,max(0,len(needle)-width))):
                    piece=needle[anchor:anchor+width]
                    start_at=joined.find(piece)
                    while piece and start_at>=0:
                        start=max(0,start_at-anchor)
                        candidate=joined[start:start+len(needle)]
                        ratio=difflib.SequenceMatcher(None,needle,candidate,autojunk=False).ratio()
                        if ratio>best[0]: best=(ratio,(title,vid,url),start)
                        start_at=joined.find(piece,start_at+1)
        if match is None and best[0]>=.62:
            title,vid,url=best[1]; pos=best[2]
            row=next((item for item in indexed if item[0]==title and item[1]==vid),None)
            segments=row[6] if row else []
            tm=row[4][pos] if row and pos<len(row[4]) else None
            sub=row[5][pos] if row and pos<len(row[5]) else None
            title_key=unicodedata.normalize("NFC",title).casefold(); cited_key=unicodedata.normalize("NFC",cited_title or "").casefold()
            sub_key=unicodedata.normalize("NFC",sub or "").casefold()
            video_match="모름" if not cited_title else "맞음" if cited_key in title_key or title_key in cited_key else "소제목" if sub and cited_key==sub_key else "틀림"
            match={"quote":quote,"status":"비슷함","similarity":round(best[0],3),"video_match":video_match,"cited_video_title":cited_title,
                    "timestamp_match":_time_matches(cited_times,tm,next((seg.get("subtitle_time") for seg in segments if seg.get("time")==tm and seg.get("subtitle")==sub),None),segments),
                    "answer_timestamps":cited_times,"answer_timestamp":cited_times,"video_title":title,"subtitle":sub,"video_id":vid,"timestamp":tm,"youtube_url":url,
                    "difference":segments[0].get("text") if segments else None}
        elif match is None:
            match={"quote":quote,"status":"없음","similarity":round(best[0],3),"video_match":"모름","cited_video_title":cited_title,"timestamp_match":"모름" if not cited_times else "틀림",
                    "answer_timestamps":cited_times,"answer_timestamp":cited_times,"video_title":None,"timestamp":None,"youtube_url":None}
        results.append(match)
    return results


def cmd_ask(name: str, question_files: list[Path], result_dir: Path | None = None) -> int:
    item, videos = playlist(name)
    expanded=[]
    for source in question_files:
        content=source.read_text(encoding="utf-8-sig")
        try: payload=json.loads(content)
        except json.JSONDecodeError: payload=None
        if isinstance(payload,list):
            for index,row in enumerate(payload,1):
                if not isinstance(row,dict): continue
                question=row.get("물음")
                if isinstance(question,str) and question.strip():
                    stem=str(row.get("이름") or f"{source.stem}-{index}").strip()
                    expanded.append((stem,question))
        else:
            expanded.append((source.stem,content))
    if not expanded: raise RuntimeError("물음 JSON 에서 실행할 물음을 찾지 못했습니다.")
    root = (result_dir.resolve() if result_dir else out_dir(item["name"]) / "답" / datetime.now().strftime("%Y%m%d-%H%M%S"))
    root.mkdir(parents=True, exist_ok=True)
    occupied=[root/f"{stem}.{suffix}" for stem,_ in expanded for suffix in ("md","json") if (root/f"{stem}.{suffix}").exists()]
    if occupied: raise RuntimeError("답 파일이 이미 있어 덮어쓰지 않습니다: "+", ".join(p.name for p in occupied))
    ask_script = SKILL_DIR.parent / "util-notebooklm" / "nb_ask.py"
    # 도구가 보낸 물음만 다음 물음 때 치운다. 결과 폴더가 달라도 알아보게 노트북 폴더에 적어 둔다.
    ledger = out_dir(item["name"]) / "보낸물음"
    ledger.mkdir(parents=True, exist_ok=True)
    targets=[]
    for index,(stem,question) in enumerate(expanded,1):
        print(f"{stem}: 질문 {index}/{len(expanded)} 실행 중",flush=True)
        dest=root/f"_question-{index}.txt"
        dest.write_text(question,encoding="utf-8",newline="\n")
        owned=sorted(ledger.glob("*.txt"))
        (ledger/f"{hashlib.sha256(question.encode('utf-8')).hexdigest()[:16]}.txt").write_text(question,encoding="utf-8",newline="\n")
        run=None
        # 앞 실행이 끊겼어도 같은 물음의 답을 받아 두었으면 다시 묻지 않고 그것을 쓴다.
        kept=root/f"_run-{index}"/f"_question-{index}.json"
        have_answer=kept.is_file() and kept.with_suffix(".md").is_file() and json.loads(kept.read_text(encoding="utf-8")).get("question","").strip()==question.strip()
        if kept.parent.exists() and not have_answer:
            kept.parent.rename(root/f"앞-실행-{index}-{datetime.now().strftime('%H%M%S%f')}")
        for attempt in range(0 if have_answer else 2):
            command=[sys.executable,str(ask_script),"--title",f"유튜브 {item['name']}","--account-env","UTIL_NOTEBOOKLM__ACCOUNT"]
            for prior in owned: command.extend(["--owned-question-file",str(prior)])
            command.extend(["--question-file",str(dest),"--out",str(root/f"_run-{index}")])
            run=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",errors="replace")
            if run.returncode==0: break
            reason=(run.stderr or run.stdout or f"종료 코드 {run.returncode}").strip()
            if attempt == 0: print(f"{stem}: 답을 못 받은 까닭: {reason}\n한 번 더 시도합니다.",flush=True)
        if run is not None and run.returncode:
            print(f"{stem}: 답을 받지 못했습니다. 마지막 오류: {reason}",file=sys.stderr); continue
        raw=json.loads((root/f"_run-{index}"/f"_question-{index}.json").read_text(encoding="utf-8"))
        checks=transcript_quote_checks(raw["answer"],videos,out_dir(item["name"]))
        raw["transcript_checks"]=checks
        (root/f"{stem}.json").write_text(json.dumps(raw,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        md=(root/f"_run-{index}"/f"_question-{index}.md").read_text(encoding="utf-8")
        md=re.sub(r"^# 물음 \d+", f"# {stem}", md, count=1, flags=re.M)
        if checks:
            found=sum(row.get("status") in {"있음","비슷함"} for row in checks)
            wrong_video=sum(row.get("video_match")=="틀림" for row in checks)
            wrong_time=sum(row.get("timestamp_match")=="틀림" for row in checks)
            correct_titles=sum(row.get("video_match")=="맞음" for row in checks)
            md += (f"\n## 대본과 견주기\n\n옮긴 말 {len(checks)}개 · 대본에 있음 {found} · 다른 영상 {wrong_video} · "
                   f"시각 틀림 {wrong_time} · 바른 제목으로 댄 영상 {correct_titles}\n")
            bad=[row for row in checks if row.get("video_match")=="틀림" or row.get("timestamp_match")=="틀림"]
            if bad:
                md += "\n### 잘못된 줄\n"
                for row in bad:
                    cited=row.get("cited_video_title") or "답의 제목을 못 읽음"
                    real=row.get("video_title") or "대본에서 못 찾음"
                    link=row.get("youtube_url") or ""
                    if link and row.get("timestamp"):
                        sec=_timestamp_seconds(row["timestamp"]); link=f"{link}&t={sec}"
                    md += f"- {cited} → {real} ({link})\n"
            md += "\n### 전체 줄\n"
            for row in checks:
                time_text=row.get("timestamp") or "시각 없음"
                link=(row.get("youtube_url") or "")
                if link and row.get("timestamp"):
                    parts=[int(x) for x in row["timestamp"].split(":")]
                    sec=parts[-1]+parts[-2]*60+(parts[-3]*3600 if len(parts)==3 else 0)
                    link=f"{link}&t={sec}s"
                md+=f"- {row['status']} · 영상 {row['video_match']} · 시각 {row.get('timestamp_match','확인 안 됨')} · {row.get('video_title') or '영상 없음'} · 답 시각 {row.get('answer_timestamp') or '없음'} · 대본 시각 {time_text} · {link} — {row['quote']}\n"
        (root/f"{stem}.md").write_text(md,encoding="utf-8",newline="\n")
        targets.extend([stem+".md",stem+".json"])
        # 답을 옮겨 적은 것만 치운다. 못 옮긴 것은 남겨 둔다.
        shutil.rmtree(root/f"_run-{index}"); dest.unlink()
    print(f"결과: {root} · 받은 {len(targets)//2}/{len(expanded)}개 물음")
    return 0 if len(targets)==2*len(expanded) else 1


def _upload_record(value, filename: str) -> dict | None:
    """Read both the legacy filename-to-hash entry and the structured form."""
    if isinstance(value, str):
        return {"hash": value, "source_name": filename, "delete_names": []}
    if isinstance(value, dict) and isinstance(value.get("hash"), str) and isinstance(value.get("source_name"), str):
        return {"hash": value["hash"], "source_name": value["source_name"],
                "delete_names": list(value.get("delete_names", []))}
    return None


def _save_uploads(path: Path, uploaded: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(uploaded, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    temporary.replace(path)


def _source_name(file: Path, digest: str) -> str:
    return f"{file.stem} [{digest[:6]}]{file.suffix}"


def cmd_status(name: str) -> int:
    item, videos = playlist(name)
    output = out_dir(item["name"])
    have = no_caption = 0
    for video in videos:
        _, folder = metadata(video)
        have += int((folder / "screen.txt").is_file() or (folder / "auto.txt").is_file())
    failed = json.loads((output / "자막없음.json").read_text(encoding="utf-8")) if (output / "자막없음.json").exists() else {}
    uploads = json.loads((output / "올림.json").read_text(encoding="utf-8")) if (output / "올림.json").exists() else {}
    names_path = output / "묶음.json"
    names = json.loads(names_path.read_text(encoding="utf-8")) if names_path.exists() else []
    merged = [output / name for name in names if (output / name).is_file()]
    new = []
    for path in merged:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        record = _upload_record(uploads.get(path.name), path.name)
        if not record or record["hash"] != digest or record["delete_names"]:
            new.append(path.name)
    total = item.get("total_count")
    hidden = int(item.get("hidden_count", 0) or 0)
    count_text = f"목록 화면 {total}편 · 읽음 {len(videos)}편" if total is not None else f"목록 {len(videos)}편"
    missing = max(0, int(total) - hidden - len(videos)) if total is not None else 0
    uploaded = sum(1 for path in merged if (record := _upload_record(uploads.get(path.name), path.name))
                   and record["hash"] == hashlib.sha256(path.read_bytes()).hexdigest() and not record["delete_names"])
    print(f"{count_text} · 대본 있음 {have}편 · 자막 없음/실패 {len(failed)}편 · 노트북에 올림 {uploaded}개 · 새로 바뀐 묶음 {len(new)}개")
    if hidden:
        print(f"숨겨진 영상 {hidden}편(삭제·비공개)")
    if missing:
        print(f"목록에서 읽지 못함 {missing}편 · 원인 확인 필요")
    for key, reason in failed.items():
        print(f"자막 없음 {key}: {reason}")
    for file in new:
        print(f"새 묶음: {file}")
    return 0


def _notebook_missing(title: str, returncode: int, stderr: str) -> bool:
    """nb_upload.py --check 가 홈 목록을 실제로 읽고 지정한 제목만 없을 때만 참."""
    if returncode != 2 or not stderr:
        return False
    marker = f"지정한 노트북('{title}')을 찾지 못했습니다. 홈에서 본 제목: "
    for line in stderr.splitlines():
        if marker in line:
            preview = line.split(marker, 1)[1].strip()
            return bool(preview) and preview != "(없음)"
    return False


def cmd_upload(name: str) -> int:
    item, _ = playlist(name)
    output = out_dir(item["name"])
    names_path = output / "묶음.json"
    if not names_path.is_file():
        raise RuntimeError("현재 묶음 목록이 없습니다. 먼저 build를 실행하세요.")
    files = [output / value for value in json.loads(names_path.read_text(encoding="utf-8"))]
    if len(files) > 40:
        raise RuntimeError(f"현재 묶음이 {len(files)}개입니다. 노트북 소스 40개 제한을 넘길 수 없어 멈춥니다.")
    if any(not path.is_file() for path in files):
        raise RuntimeError("현재 묶음 파일이 없습니다. build를 다시 실행하세요.")
    state_path = output / "올림.json"
    uploaded = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    notebook_title = f"유튜브 {item['name']}"
    needs_create = False
    check_command = [sys.executable, str(SKILL_DIR.parent / "util-notebooklm" / "nb_upload.py"),
                     "--title", notebook_title, "--account-env", "UTIL_NOTEBOOKLM__ACCOUNT", "--check"]
    checked = subprocess.run(check_command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if checked.returncode:
        if _notebook_missing(notebook_title, checked.returncode, checked.stderr):
            snapshot = {"sources": 0, "source_names": [], "spinners": 0}
            needs_create = True
        else:
            print(checked.stderr or checked.stdout, file=sys.stderr)
            return checked.returncode
    else:
        try:
            snapshot = json.loads(checked.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("NotebookLM 상태 응답을 읽지 못해 아무것도 올리지 않았습니다.") from exc
    if snapshot.get("spinners", 0):
        raise RuntimeError("NotebookLM에서 소스를 읽는 중이라 아무것도 올리지 않았습니다.")
    existing_names = list(snapshot.get("source_names", []))
    source_count = int(snapshot.get("sources", len(existing_names)))
    uploader = str((SKILL_DIR.parent / "util-notebooklm" / "nb_upload.py").resolve())
    changed = False
    current_names = {path.name for path in files}
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        target_name = _source_name(path, digest)
        prior = _upload_record(uploaded.get(path.name), path.name)
        if prior and prior["hash"] == digest and prior["source_name"] == target_name:
            record = prior
        else:
            old_names = []
            if prior:
                old_names = [prior["source_name"]]
                old_names.extend(prior["delete_names"])
            old_names = list(dict.fromkeys(old for old in old_names if old != target_name))
            record = {"hash": digest, "source_name": target_name, "delete_names": old_names}

        target_count = sum(1 for source in existing_names if source.strip() == target_name)
        if target_count == 1 and prior and prior["hash"] == digest and prior["source_name"] == target_name and not record["delete_names"]:
            continue
        if target_count > 1:
            raise RuntimeError(f"새 소스 이름 {target_name!r}이 {target_count}개 있어 멈춥니다.")
        if target_count == 0:
            # Count the temporary second copy against the notebook's 40-source limit.
            if source_count + 1 > 40:
                raise RuntimeError(f"새 소스를 더하면 일시적으로 소스 40개를 넘습니다(현재 {source_count}개): {target_name}")
            with tempfile.TemporaryDirectory(prefix="youtube-notebook-") as temp_dir:
                temp_file = Path(temp_dir) / target_name
                temp_file.write_bytes(path.read_bytes())
                upload_command = [
                    sys.executable, uploader, "--title", notebook_title,
                    "--account-env", "UTIL_NOTEBOOKLM__ACCOUNT",
                ]
                if needs_create:
                    upload_command.append("--create")
                upload_command.append(str(temp_file))
                result = subprocess.run(upload_command, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode:
                print(result.stderr or result.stdout, file=sys.stderr)
                print("업로드를 멈췄습니다. 성공한 소스는 올림.json에 기록했습니다.")
                return result.returncode
            needs_create = False
            source_count += 1
            existing_names.append(target_name)
            changed = True
            print(result.stdout.strip())

        # Save ownership and pending removals before touching any old source.
        uploaded[path.name] = record
        _save_uploads(state_path, uploaded)
        for old_name in list(record["delete_names"]):
            old_count = sum(1 for source in existing_names if source.strip() == old_name)
            if old_count == 0:
                record["delete_names"].remove(old_name)
                uploaded[path.name] = record
                _save_uploads(state_path, uploaded)
                continue
            if old_count != 1:
                raise RuntimeError(f"기록된 옛 소스 {old_name!r}이 {old_count}개 있어 삭제하지 않았습니다.")
            result = subprocess.run([
                sys.executable, uploader, "--title", f"유튜브 {item['name']}",
                "--account-env", "UTIL_NOTEBOOKLM__ACCOUNT", "--delete-source", old_name,
            ], capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode:
                print(result.stderr or result.stdout, file=sys.stderr)
                print(f"기록된 옛 소스 삭제가 남아 있습니다: {old_name}")
                return result.returncode
            existing_names.remove(old_name)
            source_count -= 1
            changed = True
            record["delete_names"].remove(old_name)
            uploaded[path.name] = record
            _save_uploads(state_path, uploaded)
            print(result.stdout.strip())

    # A topic removed from the current bundle list can still have an owned source.
    # Finish all current uploads first, then remove only exact recorded names.
    for bundle_name in list(uploaded):
        if bundle_name in current_names:
            continue
        record = _upload_record(uploaded[bundle_name], bundle_name)
        if not record:
            continue
        stale_names = list(dict.fromkeys([record["source_name"], *record["delete_names"]]))
        for old_name in stale_names:
            old_count = sum(1 for source in existing_names if source.strip() == old_name)
            if old_count == 0:
                continue
            if old_count != 1:
                raise RuntimeError(f"기록된 옛 소스 {old_name!r}이 {old_count}개 있어 삭제하지 않았습니다.")
            result = subprocess.run([
                sys.executable, uploader, "--title", f"유튜브 {item['name']}",
                "--account-env", "UTIL_NOTEBOOKLM__ACCOUNT", "--delete-source", old_name,
            ], capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode:
                print(result.stderr or result.stdout, file=sys.stderr)
                print(f"주제에서 빠진 소스 삭제가 남아 있습니다: {old_name}")
                return result.returncode
            existing_names.remove(old_name)
            source_count -= 1
            changed = True
            print(result.stdout.strip())
        uploaded.pop(bundle_name)
        _save_uploads(state_path, uploaded)
    if not changed:
        print("올릴 새 묶음이 없습니다.")
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("fetch", "build", "status", "upload"):
        child = sub.add_parser(command)
        child.add_argument("playlist")
    ask_parser=sub.add_parser("ask"); ask_parser.add_argument("playlist"); ask_parser.add_argument("--question-file",action="append",required=True,type=Path); ask_parser.add_argument("--out",type=Path,help="결과 폴더(생략하면 재생목록 노트북 아래 날짜 폴더)")
    args = parser.parse_args(argv)
    try:
        if args.command == "ask": return cmd_ask(args.playlist,args.question_file,args.out)
        return {"fetch": cmd_fetch, "build": cmd_build, "status": cmd_status, "upload": cmd_upload}[args.command](args.playlist)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"멈춤: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
