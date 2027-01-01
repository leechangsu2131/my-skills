---
name: personal-knowledge-inbox
description: 갤럭시가 구글 드라이브 '녹음함'에 자동으로 올린 녹음과 카톡 '나에게 보내기'로 받은 녹음(연수·강의·회의·수업·하루 기록)과 Google Keep에 쌓인 메모를 모아, 녹음은 클로바 노트에 자동으로 올려 받아쓴 글로 요약 노트 초안을 만들고(혼자 말한 일기·하루 기록·DIY 는 personal-daily-intake inbox 로) Keep 새 메모는 승격·보류·버림 판정을 붙여 옵시디언 볼트 00_Inbox에 넣는다(매일 밤 자동). 거르기·옮기기는 그 뒤 인박스 정리에서. 유튜브 '좋아요' 새 영상도 갈래별로 요약해 볼트 노트로 만든다. '지식 정리해줘', '녹음했어', '녹음 정리', '클로바 노트', '킵 메모 정리', 'Keep 새 메모', '모아 둔 것 정리', '지식 모으기', '녹음함', '유튜브 좋아요 정리', '투자 영상 내 답' 같은 요청에 쓴다.
metadata:
  category: 개인·생활
  status: 개발
  version: v0.10.0
  summary: 드라이브 녹음함·카톡 받은 녹음을 전용 크롬으로 클로바 노트에 올려 받아쓴 글을 가져오고, Keep 북마클릿 파일과 함께 Gemini CLI로 요약 초안·승격 판정을 만들어 볼트 00_Inbox에 넣는다(매일 밤 자동, 비밀값 메모 제외). 하루 기록 녹음은 personal-daily-intake 로 넘겨 바로 나눠 넣는다(볼트 몫은 옵시디언 작업자). 거르기·옮기기는 인박스 정리에서.
---

# personal-knowledge-inbox — 지식 모으기

녹음 전사 흐름을 바꾸기 전에는 공용 기준 [음성·영상 전사 노하우](../../docs/knowhow/transcription.md)의 §0·참고 구현을 먼저 확인한다.

여기저기 쌓인 원재료(녹음, Keep 메모)를 한곳으로 모아 **준비는 자동, 볼트에 넣기는 승인 뒤**에 한다.
하루 일을 말로 정리하는 것은 `personal-daily-intake`, 볼트 전체 재분류는 `personal-obsidansystem-main`이 맡는다.

## 흐름
| 단계 | 누가 | 무엇 |
|---|---|---|
| 1. 녹음 | 교사 | 갤럭시 음성 녹음 → **끝**(FolderSync 가 구글 드라이브 `녹음함`에 자동으로 올림, 아래 '준비'). 카톡 '나와의 채팅'으로 보내도 됨(`카카오톡 받은 파일`). 통화 녹음과 `그림책 <제목>` 녹음(아기 책, `personal-storybook-reader` 몫)은 자동으로 뺌 — 그림책 수업·연수 녹음은 `수업 …`·`연수 …` 로 시작하게. 갈래는 파일 이름이나 첫마디("일기", "수업", "DIY", "연수")로 알려 주면 확실 |
| 1-1. PC 녹음 | 교사 | Windows 녹음기로 녹음 → **끝**(`내 문서\소리 녹음` 을 읽음). 바로 정리하려면 반중력·Codex·Claude 에게 "녹음했어"(→ `.agents/workflows/voice-note.md`), 아니면 밤 21:00 에 저절로 |
| 1-2. 수업 녹음 | 자동 | 수업 비서가 이 PC 에 저장한 수업 녹음(`sessions/<날짜>/*.webm`, 300KB 이상)을 그 스킬 `audio_export` 로 MP3 로 바꿔 같은 흐름에 태움(`LESSONS=0` 이면 끔) |
| 2. 받아쓰기 | 자동(클로바 노트) | 전용 크롬(포트 9224, 창수 네이버 로그인)으로 [클로바 노트](https://clovanote.naver.com)에 올리고, 받아쓰기가 끝나면 글을 가져옴(최대 30분 기다림). 같은 이름 노트가 이미 있으면 다시 올리지 않음. 손으로 내려받은 txt/docx 도 받음 |
| 3. Keep | 교사 | keep.google.com 에서 즐겨찾기 **'Keep 내보내기'** 한 번 누름 → `keep-날짜.json` |
| 4. 준비 | 자동(lee21 PC 매일 21:00, 교실 PC 12:30·16:00) | `collect.py prep --quiet` — 1~2단계 + 다운로드 폴더의 Keep 파일 → Gemini CLI로 요약 초안·승격 판정. 예약 작업은 `pythonw`로 실행하며, 클로바 크롬은 화면 밖에서 작게 열고 닫아 화면과 입력 초점을 건드리지 않음 |
| 5. 넣기 | 자동 | `kind: 하루기록`(혼자 말한 일기·하루 일·DIY)은 `personal-daily-intake` inbox 에 하루 기록 md 로(그 스킬의 제미나이 지침 그대로, 못 바꾸면 요약 노트로 00_Inbox) → 곧바로 그 스킬 `route`: 일정은 시트, 업무·일기·습관은 Notion(2026-12-31까지, 독서 DB 는 계속), 개선은 아이디어 목록, 볼트 몫(daily·새 노트·흡수 후보)은 옵시디언 작업자에게 새 대화로(못 맡기면 볼트에 직접). `DAILY_ROUTE=0` 이면 inbox 에만 두고 손으로. 그 밖의 녹음 노트(강의·연수·회의)는 옵시디언 작업자에게 새 대화로 맡겨 알맞은 폴더에(교사 2026-12-25, 못 맡기면 `00_Inbox`, 끄기 `VAULT_HANDOFF=0`). Keep·수업 비서 녹음은 볼트 `00_Inbox` 로(교사 결정 2026-12-06: 인박스에 먼저 넣고 거르기는 그 뒤). Gemini 판정은 노트 머리말 `판정`·`판정이유` 에. 비밀값 메모만 넣지 않음 |
| 6. 거르기·옮기기 | LLM(Claude) → 교사 승인 | 인박스 정리(`personal-obsidansystem-main`): `판정: 버림` 은 지우기 후보, 나머지는 제목·속성·옮길 폴더 표 → 승인 후 이동 |

클로바 노트가 막히면(로그인·남은 시간·180분 넘음) 그래픽카드가 있는 PC 는 **저절로** faster-whisper large-v3 로 받아쓴다(`gpu_ready`, 준비: `pip install --user faster-whisper nvidia-cublas-cu12 "nvidia-cudnn-cu12>=9,<10"`). 카드가 없는 PC 는 `python collect.py whisper` — CPU 로 faster-whisper로 받아쓴다(수업 비서와 같은 엔진·고쳐 쓰기 사전, 95분 녹음이면 수십 분). 늘 이 PC로 하려면 `.env` 에 `PERSONAL_KNOWLEDGE_INBOX__AUDIO=whisper`.

클로바 노트는 개인용 공개 API가 없어, 화면이 쓰는 요청(`clovanote-api.naver.com/v2`)을 전용 크롬 안에서 그대로 부른다(`util-transcribe/clova.py`; legacy `clova.py` forwards imports to the shared implementation). 네이버 로그인이 풀려 있으면 중앙 `.env` 계정 모음의 `NAVER_1_ID`·`NAVER_1_PW` 로 자동 로그인한다('로그인 상태 유지' 켬). 계정이 잠기지 않게 횟수를 묶는다: 한 계정에 하루 2번까지, 막히면 24시간 쉼, 비밀번호를 바꾸면 바로 다시(`skills/_shared/naver_login.py`, 클로바·웹메일·다른 PC 를 함께 셈). 쉬는 동안 급하면 `python collect.py clova-login` 창에서 사람이 로그인한다. 로그인이 안 되면 녹음은 '클로바 대기'로 남고 표에 이유가 나온다. 파일 하나는 180분까지 — 넘으면 올리지 않고 표에 이유가 나온다(잘라서 올림).

**계정 여러 개**: 중앙 `.env` 계정 모음에 `NAVER_<번호>_ID`·`_PW` 를 적고 `PERSONAL_KNOWLEDGE_INBOX__NAVER=1,2,3` 에 쓸 번호를 차례로 적는다(번호는 4까지). 올리기 전에 남은 시간을 읽어, 앞 계정에 모자란 녹음(또는 앞 계정 로그인이 막힌 때)만 다음 계정으로 올리고 받아쓴 글도 그 계정에서 가져온다. 모두 모자라면 '클로바 대기'로 두고 다시 채워지는 날을 적는다.

휴대폰 클로바 노트 앱으로 녹음한 노트는 사람이 `prep` 을 돌릴 때 표에 **'앱 노트'** 로만 올라온다(통화 녹음이 섞여 있어 저절로 가져오지 않음). 가져올 것만 `take <번호>`. 교사는 앱 녹음이 불편해 잘 안 씀(2026-12-22) — 기본 입구는 드라이브 녹음함.

## 유튜브 좋아요 (`youtube_likes.py`, 부탁받을 때만)
1. `read` — 크롬 창 하나가 1분쯤 떴다 닫힘(키보드·마우스 안 씀). 처음이거나 옛것까지면 `--rounds 60`(한 번에 100개).
2. `sort` → 지시서를 `util-ai-delegate` 안티그래비티에 맡겨 `sort1.out` … 로 받음. 갈래별 개수를 표로 보여 주고 어느 갈래를 정리할지 정한다(다 넣지 않음).
3. `caps <갈래…>` → `brief <갈래>`(자세히, 6개씩. DIY 는 3개씩, "이렇게 하면 → 이렇게 된다" 방법을 모두 뽑는 틀, → ISSUE-014) 또는 `--short`(한 줄, 13개씩) → 맡겨서 `.out` 으로 받음.
4. 주제별 묶음 json 과 머리글(지금 하는 일과 이어지는 것 3~5개)을 쓰고 `note` 로 이어 붙임. 볼트 새 노트로(DIY → `10_NOTE/DIY`, AI 자동화 → `10_NOTE/생산성`). 요약한 AI·확인한 범위·날짜를 노트 앞에 적고, 볼트 작업 번호·일지를 남긴다.
- **투자**(→ ISSUE-011): `caps 투자` → `brief 투자 --value 상`(3개씩 자세히) + `brief 투자 --value 중 --short`. 주장·가정·반증 틀로 나온다. 노트는 `10_NOTE/투자`, 머리글에 투자 시스템 규칙·열린 질문과 이어지는 표와 '맞춰 볼 날짜' 표. 사라·팔라는 쓰지 않는다.
- **투자 노트 ↔ 투자 시스템**(`invest_link.py`, → ISSUE-011): 원본은 한 곳에만 둔다(영상·책은 볼트, 규칙·질문·사고 노트는 invest 저장소).
  - 교사가 투자 영상·책을 보고 든 생각을 말하면: ① 볼트 그 영상 아래에 `- 내 답 (날짜): …` 로 교사 말만 적고 ② invest `docs/투자_사고_노트.md` 1절에 후보 항목으로 옮기고(이미 있는 영상이면 그 항목의 '내 판단'만 채움, 분석가 이름은 A·B 식) ③ 볼트 답 끝에 `(→ 투자 사고 노트 G)` 표시. 규칙·시트는 교사가 정하기 전에는 바꾸지 않는다. 답을 지어내지 않는다. 보유 종목 이야기면 `personal-invest-sheet` SKILL.md 4절 I(조건 점검 → 가/나/다 → 기록)를 이어서 한다.
  - 교사가 볼트에 직접 적은 답은 `python invest_link.py answers` 로 찾는다.
  - `python invest_link.py page --vault <볼트 worktree>` — 지금 규칙·열린 질문을 볼트 노트로 다시 만든다. 투자 영상을 정리하기 전과 규칙·질문이 바뀐 뒤에 돌린다(예약 실행은 없음).
- **받은 요약 맞춰 보기**(→ ISSUE-014): 시각·숫자는 자막과 기계로 견주고, 말은 자막을 읽고 본다. 숫자보다 말이 틀린다 — "될 거라고 말함"을 "된다"로, 하지 않은 말을 효과로, 나눠 말한 개수를 엉뚱한 차례에. 3시간 안팎인 영상은 시각·숫자·주요 결과만 찾아보고, 노트 앞머리에 확인한 정도를 나눠 적는다.
- **이미 있는 노트를 새 요약으로 바꿀 때**: `write_briefs` 결과와 답은 `youtube/trial/` 에 둔다(`youtube/` 의 옛 `.out` 을 덮지 않게). 노트의 그 절이 옛 답과 똑같을 때만 갈아 끼우고, 다르면 선생님이 손댄 것이니 여쭌다. 제목은 그대로(링크 보호). 볼트 worktree 의 줄바꿈은 CRLF.
- 볼트에 링크가 있는 영상은 저절로 빠지므로 다음에는 새것만 나온다. 제목만으로 나눈 갈래라 틀릴 수 있다.

## Claude 행동 지침
- "지식 정리해줘" → `python collect.py prep`(새것 모으기 → 00_Inbox, 1~3분) → 이어서 `personal-obsidansystem-main` 의 인박스 정리 순서로 거르기·옮기기 표를 만든다. 판정은 Gemini 제안일 뿐이다: 볼트 기존 노트와 이어지는지 낱말 검색으로 한두 개 확인한다(볼트 전체를 읽지 않는다).
- 인박스에 넣기 전에 고르고 싶으면 중앙 `.env` `PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX=0` → 예전처럼 표에서 `apply <번호들>`·`drop <번호들>`.
- 녹음 요약 초안을 보여 줄 때는 '핵심 내용'만 짧게. 원문(받아쓴 글)은 볼트에 넣지 않는다(운용지침: 원시 기록은 볼트에 통째로 옮기지 않음). 받아쓴 글은 `data_dir()/sources`, `transcripts`에 남는다.
- `kind: 하루기록` 녹음은 자동으로 나눠 넣는다 — 로그의 '✉ 볼트 몫 → 옵시디언 작업자 N' 이면 그 작업자 보고를 `foreman.py chat N` 으로 보고 '선생님 확인'을 전한다.
- Keep 메모의 비밀값(토큰·키·비번)은 Gemini 로 보내기 전에 가려지고, 그 메모는 '버림'으로 고정돼 볼트에 넣을 수 없다. 표에 그런 줄이 나오면 **Keep 에서 지우고 키를 새로 발급**하라고 알린다. 표 화면에도 비밀값을 옮겨 적지 않는다.
- 민감(학생·학부모 이름, 가족·건강)으로 판정된 것은 표에 제목을 내지 않는다. 넣을 때 `민감: true`가 붙는다.
- 받아쓴 글은 무료 Gemini API(Gemini CLI)로 요약한다. 학생이 나오는 수업 녹음도 클로바·Gemini 로 보내도 된다(교사 결정 2026-12-22) — 개인정보 걱정을 보고에 붙이지 않는다.
- Keep 북마클릿이 "메모를 못 찾았어요"라고 하면 다운로드 폴더의 `keep-구조-*.json`(메모 글 없이 화면 뼈대만)을 읽어 `keep_bookmarklet.js` 고르는 규칙을 고친다.

## 준비
- **갤럭시 → 드라이브 녹음함(한 번)**: Play 스토어 **FolderSync**(무료, 광고) → 계정 추가: Google Drive(구글 로그인) → 폴더 쌍 추가:
  왼쪽(로컬) `내장 저장공간/Recordings/Voice Recorder`(삼성 음성 녹음 앱 기본 폴더), 오른쪽(원격) 내 드라이브 `녹음함` — **FolderSync 의 폴더 고르기 화면에서 '새 폴더'로 직접 만든다**(PC 에서 만든 폴더는 `SyncFailedException`·권한 오류, 2026-12-22),
  동기화 방식 **'원격 폴더로'(올리기만)**, 즉시 동기화 켜기(또는 예약 15~30분) · Wi-Fi 만 쓸지 고르기. 폰의 녹음은 지우지 않음.
  PC 쪽은 중앙 `.env` `PERSONAL_KNOWLEDGE_INBOX__AUDIO_DIR=G:\내 드라이브\녹음함`(설정됨 2026-12-22) — 처음 본 날 이미 있던 녹음은 건너뜀.
- 클로바 노트: 전용 크롬 로그인 한 번(`python collect.py clova-login`), `pip install websockets`(이미 설치됨)
- 받아쓰기 요약: Gemini CLI(`util-notebooklm` 설정 그대로 — 중앙 `.env` 의 Gemini 키)
- 볼트 경로: 중앙 `.env` `PERSONAL_OBSIDANSYSTEM_MAIN__VAULT`
- (선택) 이 PC 받아쓰기: `pip install faster-whisper` (Python 3.13 에 설치돼 있음)
- Keep 북마클릿 만들기(한 번): `python collect.py bookmarklet` → 클립보드의 주소를 Chrome 새 즐겨찾기 URL 칸에 붙여 넣기, 이름 'Keep 내보내기'
- 매일 자동 준비(PC 마다 한 번): `python collect.py schedule --time 21:00` — 여러 시각은 `--time 12:30,16:00`(작업 이름 끝에 시각). 여러 PC 가 돌아도 드라이브 녹음은 `녹음함/_처리됨.txt` 로 한 PC 만 맡는다. 볼트는 `.env` 경로가 그 PC 에 없으면 그 PC Obsidian 이 연 볼트(`%APPDATA%\obsidian\obsidian.json`)
- 새 PC 에서 처음: `.env` 계정 모음에 `NAVER_1_ID`·`NAVER_1_PW` 가 있으면 자동, 없으면 `python collect.py clova-login` 으로 뜬 창에서 네이버 로그인 한 번 (작업 스케줄러 `my-skills\지식 모으기`, 결과는 `data_dir()/log.txt`)

## 사용법
```powershell
python collect.py prep              # 모으기 + 요약 초안 + Keep 판정 → 표
python collect.py plan              # 표만
python collect.py apply 3 5         # 고른 번호를 볼트 00_Inbox 로
python collect.py drop 4            # 넣지 않음
python collect.py whisper [번호]    # 클로바 대신 이 PC 받아쓰기
python collect.py take 6            # 휴대폰 앱 노트를 가져와 요약
python collect.py clova-login       # 전용 크롬 열기 — 로그인이 풀렸을 때(둘째 계정은 clova-login 2)
```

## 설정 (`.env`, 모두 선택)
| 키 | 기본 | 뜻 |
|---|---|---|
| `PERSONAL_KNOWLEDGE_INBOX__KAKAO_DIR` | `<내 문서>\카카오톡 받은 파일` | 카톡 PC 가 받은 파일을 두는 곳 |
| `PERSONAL_KNOWLEDGE_INBOX__DOWNLOADS` | Windows 다운로드 폴더 설정 | 클로바 받아쓰기·Keep 파일을 찾는 곳 |
| `PERSONAL_KNOWLEDGE_INBOX__AUDIO_DIR` | 없음 | 녹음을 더 찾을 폴더(휴대폰이 자동으로 올리는 구글 드라이브 폴더, `;` 로 여럿). 처음 본 날 있던 녹음은 건너뜀, 카톡과 같은 이름·크기면 한 번만 |
| `NAVER_1_ID` / `NAVER_1_PW` (~`NAVER_4_…`, 계정 모음) | 없음 | 클로바 노트 로그인이 풀렸을 때 자동 로그인용 네이버 아이디(@ 앞)·비밀번호 |
| `PERSONAL_KNOWLEDGE_INBOX__NAVER` | `1` | 클로바에 쓸 네이버 계정 번호, 쓰는 차례대로(`1,2,3`) |
| `PERSONAL_KNOWLEDGE_INBOX__RECORDER_DIR` | `<내 문서>\소리 녹음` | Windows 녹음기가 저장하는 폴더 |
| `PERSONAL_KNOWLEDGE_INBOX__VAULT_HANDOFF` | `1` | `0` 이면 녹음 노트를 작업자에게 맡기지 않고 `00_Inbox` 로 |
| `PERSONAL_KNOWLEDGE_INBOX__LESSONS` | `1` | `0` 이면 수업 비서 녹음을 가져오지 않음 |
| `PERSONAL_KNOWLEDGE_INBOX__DROP` | 없음 | 한 군데 더(예: 구글 드라이브 폴더 — 휴대폰에서 받아쓴 글을 넣어 두기) |
| `PERSONAL_KNOWLEDGE_INBOX__AUDIO` | `clova` | `whisper` 면 새 녹음을 이 PC 에서 바로 받아씀, 그 밖의 값이면 손으로 내려받은 txt 만 기다림 |
| `PERSONAL_KNOWLEDGE_INBOX__CHROME` | 자동 | chrome.exe 경로(못 찾을 때) |
| `PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX` | `1` | `0` 이면 인박스에 넣기 전에 표에서 고름 |
| `PERSONAL_KNOWLEDGE_INBOX__WHISPER_MODEL` | `small` | faster-whisper 모델 |

## 넣는 모양
- 녹음 → `00_Inbox/<주어+핵심 주장 제목>.md`: `domain`·`engine: concept`·`topic`·`type: 리소스`·`출처: 클로바노트 강의 녹음 (녹음 날, 파일 이름)`, 본문 = 한 줄 요약·핵심 내용·바로 써먹을 것·기억할 말·내 생각(빈칸). 내 생각을 채우면 `type`을 감상문·종합으로 바꿀 수 있다(운용지침 §3).
- Keep → `00_Inbox/<제안 제목>.md`: `domain`(제안)·`engine: concept`·`type: idea`·`출처: Google Keep (가져온 날)`·`태그`(라벨)·`판정`·`판정이유`·`잘림: true`(목록에서 잘린 글), 본문 = 메모 그대로(비밀값은 가림).
- 하루기록 녹음 → `personal-daily-intake` 데이터 폴더 `inbox/<녹음 날>.md`(있으면 `-2`…): 하루 기록 정리본 모양(조각·원문). 이어서 그 스킬 `route`(나눠 넣기)가 돌고 정리본은 `inbox/done` 으로. 녹음 줄의 `daily_route`: 나눠 넣음·실패 N건·못 함.
- 그다음은 평소 인박스 정리(`personal-obsidansystem-main`).

## 문서
- [clova.py](clova.py) — 클로바 노트 전용 크롬 다루기(올리기·상태·받아쓴 글)
- [keep_bookmarklet.js](keep_bookmarklet.js) — Keep 내보내기 북마클릿 원본
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일

## 고칠 때
  - 예약 실행은 `pythonw`와 창 없는 자식 프로세스를 쓰고, Clova 크롬은 처음부터 `--window-position=-32000,-32000` 으로 작게 연다. 로그인 창은 `reveal()`에서 주 화면 작업 영역으로 옮긴다 (→ ISSUE-018).
- 선생님이 채울 빈칸은 Gemini 지시문에 맡기지 말고 저장할 때 코드로 비운다(`blank_my_thought`) (→ ISSUE-015).
- 시험은 `C:\Python313\python.exe -m pytest tests` 로 돌린다. 다른 파이썬이면 `No module named 'websockets'` 로 5개가 실패한다 (→ ISSUE-015).
- 녹음이 안 잡히면: `log.txt` 의 `녹음 폴더가 없어요(AUDIO_DIR)` → 그 PC 의 구글 드라이브 문자(G:)·폴더 이름 확인. `녹음 폴더 처음 봄 — 이미 있던 녹음 N개는 건너뜀` 은 정상(첫 실행만) (→ ISSUE-007).
- Windows 녹음기는 지운 이름(`녹음 (2)`)을 다시 쓴다 → 시각을 붙인 사본으로 올려야 클로바의 같은 이름 옛 노트를 가져오지 않는다. 업로드 실패 기록이 있고 상태가 `FAIL`/`ERROR`인 0분 노트만 한 번 다시 올린다. `PROCESSING` 등 변환 중 노트는 그대로 이어 받고, 모르는 상태는 보수적으로 다시 올리지 않는다 (→ ISSUE-013·012).
- `Library cublas64_12.dll is not found` → 카드는 보이는데 CUDA 라이브러리가 없는 것. 위 pip 두 개를 깔고, `gpu_ready` 가 그 폴더를 PATH 앞에 넣는다(ctranslate2 는 PATH 에서 찾음) (→ ISSUE-013).
- 갈래 판정은 요약 지침(NOTE_PROMPT)의 `kind` 하나로 한다. 녹음 파일 이름을 지침에 넣으니(Gemini CLI 는 파일을 `doc.txt` 로 바꿔 읽음) 이름에 갈래 말을 넣으면 확실 (→ ISSUE-007).
- 회의 정리는 `PERSONAL_KNOWLEDGE_INBOX__MEETING_MINUTES=1`일 때만 prep 맨 끝에서 새 회의 녹음에 실행한다(코드 기본은 꺼짐, 2027-01-01 부터 중앙 `.env` 에서 켜 둠). 별도 `minutes_status`로 재시도하고 세 번 실패하면 멈춘다. 공유 `회의 목록.md`는 결과 폴더를 해시별 한 줄로 보여 준다(→ ISSUE-017).
- FolderSync `dk.tacit.foldersync.exceptions.SyncFailedException`(구글 드라이브 권한) → 원격 폴더를 FolderSync 안에서 새로 만든다(앱은 자기가 만든 폴더만 쓸 수 있는 것으로 보임, 짐작) (→ ISSUE-007).
- `자동 로그인을 쉬는 중` → 횟수 묶기가 걸린 것. 기록은 중앙 `.env` 옆 `naver_login\<아이디>.json`(지우면 바로 다시 함). 자동 로그인을 없애지도, 횟수를 안 세고 누르지도 않는다. 해외 로그인 차단 같은 보안 설정은 누르지 않는다 (→ ISSUE-016).
- 클로바 전용 크롬은 안 보이게 연다(`util-ai-delegate/quiet_window.py`, 점 하나로 가림). 사람이 로그인해야 하는 `clova-login` 때만 앞으로. `TimeoutError: timed out in 20.0s` 로 붙기가 죽으면 탭이 잠든 것 → `_wake` 가 깨운다(늘 깨우면 창이 앞으로 튀어나온다) (→ ISSUE-016).
- 네이버 로그인 화면(2026-12-22 확인): `#id`·`#pw`·상태 유지 `#loginStay`(name=nvlong)·보이는 '로그인' 단추 `#loginBtn_row`(같은 모양 숨은 단추 `loginBtn_column`·`passkeyBtn_*` 도 있음 — 보이는 것만). `로그인 단추를 못 찾음` → 화면이 바뀐 것 (→ ISSUE-009).
- 클로바 계정: 계정마다 프로필(`chrome_clova`, `chrome_clova_2` …)·포트(`clova.PORTS`)가 따로다. 같은 포트를 쓰면 앞 계정 크롬에 붙는다. 남은 시간은 `/workspace/user-info/quota/recognition` 의 `remain`(초) 합 = 화면 '잔여 변환 시간' (→ ISSUE-012).
- 스킬 폴더 밖 시험 스크립트에서는 `load_env(skill="personal-knowledge-inbox")` 로 불러야 한다 — 그냥 부르면 이 스킬 키가 안 올라와 자동 로그인이 말없이 빠진다 (→ ISSUE-012).
- inbox의 Clova 구현은 `util-transcribe/clova.py`가 소유하고, `clova.py`는 옛 import용 전달 모듈이다. `collect` 전사 기록도 `util-transcribe`의 SHA-256 ledger를 공유하므로 시험에서는 `skill_env.data_dir()`를 임시 폴더로 돌린다 (→ util-transcribe ISSUE-001).
- 제목이 `제목 — …`·`수업 — …` 처럼 꼬리표가 붙으면 `strip_title_tag` (Gemini 가 지침의 예시 줄을 따라 씀) (→ ISSUE-007).
- PC 가 여럿: 드라이브 녹음은 `_처리됨.txt`(이름|크기)를 먼저 적고 맡는다. 카톡·수업 녹음은 그 PC 에만 있어 겹치지 않음. 첫 실행 PC 는 7일 전 녹음부터 — 더 옛것이 필요하면 `state.json` `baseline` 을 앞당김 (→ ISSUE-007).
- 하루 기록 바꾸기·나눠 넣기는 `personal-daily-intake` 의 `gem_instructions`·`extract_md`·`parse`·`route` 를 그대로 쓴다(나눠 넣기 고칠 곳은 그 스킬) — 그 스킬 md 형식이 바뀌면 여기 시험(`test_daily_recording_goes_to_daily_intake_inbox`)이 먼저 깨진다.
- 유튜브 자막이 학교에서 `CERTIFICATE_VERIFY_FAILED` 면 `fetch_caps` 의 `no-certifi` 가 빠졌는지 본다. 인증서 확인을 끄는 옵션은 쓰지 않는다 (→ ISSUE-011).
- 유튜브 긴 영상은 `brief` 가 자막 앞·가운데·끝만 넣는다. 요약의 '[확인 필요]'·'중략'은 잘린 곳일 때가 많으니, 노트 머리 표에 올릴 말은 `caption(id, 10**9)` 로 온 자막에서 찾아본다 (→ ISSUE-011).
