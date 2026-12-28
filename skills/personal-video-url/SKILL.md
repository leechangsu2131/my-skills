---
name: personal-video-url
description: >-
  Collects media URLs exposed as frame URLs by the native player on krcls.kr
  using the user's already-authenticated Chrome session, or extracts video
  titles, URLs, and metadata from a specific YouTube channel via YouTube Data
  API v3 or yt-dlp. Use when the user asks to save lesson media addresses locally or
  collect video URLs/titles from a YouTube channel; does not download video files.
metadata:
  category: 개인·생활
  status: 운영
  summary: '`krcls.kr` 강의 미디어 URL 수집과 YouTube Data API v3 또는 yt-dlp 기반 특정 유튜브 채널 영상 목록 추출(CSV/Markdown/JSON)을 지원한다. 영상은 다운로드하지 않는다.'
---

# 강의 미디어 URL 수집

> 유튜브 영상 하나를 찾아 무언가를 하려는 말이면 먼저 [personal-youtube-desk](../personal-youtube-desk/SKILL.md)(찾기·대본·화면 자막). 여기는 **연수원 강의 주소**와 **채널 전체 목록**을 모을 때.

사용자가 수강 권한을 가진 `krcls.kr` 강의의 미디어 URL을 기존 Chrome 세션에서 확인해 로컬 CSV와 Markdown 목록으로 저장한다. `personal-video-note`와 나란히 쓰는 보조 스킬이며 영상 파일은 다운로드하지 않는다.

## 동작 방식과 경계

- 사용자가 직접 로그인한 Chrome에서 이미 원격 디버깅 포트 9222를 활성화했고, 대상 강의 목록을 열어 둔 경우에만 로컬 CDP에 연결한다. Chrome을 새로 띄우거나 기존 세션을 종료하지 않는다. 로그인 정보, 쿠키, 스토리지, 네트워크 요청은 읽지 않는다.
- `scripts/collect_lesson_media_urls.py`는 강의 목록의 보이는 제목·차시·진도를 읽고, 요청한 차시의 재생 버튼을 누른다. CDP 프레임 트리에서 `.mp4`, `.webm`, `.m3u8`, `.mpd`로 끝나는 프레임 주소를 찾고, 플레이어의 영상 요소를 일시정지한 뒤 플레이어 모달을 닫는다. 주소를 찾기 위해 네트워크 감청이나 사이트 API를 사용하지 않는다.
- 이 방식은 해당 사이트에서 확인된 플레이어 구조에 맞춘 것이다. 미디어 확장자로 끝나는 프레임 주소를 찾지 못하면 URL을 추측하지 말고 중단한다. 현재 열려 있는 플레이어가 그 차시의 미디어인지 확인되지 않아도 중단한다.
- 사용자가 요청한 강좌와 차시 범위만 연다. 범위가 넓거나 불명확하면 강좌 목록에서 차시·제목·진도를 먼저 확인해 대상 목록을 보여주고 범위를 확정한다.
- 결과 CSV에는 확인한 URL 원문을 기록한다. 사용자는 이 작업에서 URL 자체를 민감정보로 보지 않는다고 명시했다. URL을 임의로 자르거나 쿼리 문자열을 제거하지 않으며, 사용자가 요청하면 채팅에도 원문을 표시할 수 있다. 결과는 사용자가 지정한 로컬 폴더에 저장한다.
- 플레이어를 연 뒤 진도가 바뀌면 그 차시까지 저장하고 즉시 멈춘다. 변화를 사용자에게 알린 뒤 사용자가 계속하라고 명시한 경우에만 `--continue-after-progress-change`를 사용한다. 진도나 출석을 되돌리거나 다른 동작으로 보정하지 않는다.

## 실행 절차

1. 기존 로그인 Chrome의 CDP 포트 9222에 `krcls.kr` 강의 목록 페이지가 열려 있는지 확인한다. 대상 탭이 없거나 포트에 연결되지 않으면 사용자에게 Chrome에서 직접 목록 페이지를 열도록 안내한다. 연결 실패를 우회하려고 새 브라우저나 프로필을 만들지 않는다.
2. 정확한 강좌 제목과 요청한 차시 범위를 확인한다. 강좌 제목은 목록에 보이는 텍스트와 정확히 일치해야 한다.
3. 첫 실행은 요청 범위에서 진도 0%인 차시 하나를 시험한다. 플레이어를 일시정지하고 모달을 닫은 다음 진도를 다시 확인한다. 진도가 바뀌었거나 확인할 수 없으면 나머지 차시는 열지 않는다.
4. 진도가 유지되면 사용자가 요청한 나머지 범위를 처리한다. 진도 0%가 아닌 차시도 사용자가 그 차시를 명시적으로 요청한 경우 수집할 수 있으며, 실행 전·후 진도를 기록한다.
5. 스크립트를 실행한다. 사용자가 현재 작업 폴더에 결과를 원하면 `--output-dir ".\output"`을 사용한다. 그 외에는 사용자가 지정한 로컬 폴더를 사용한다.

```powershell
py -3 .\personal-video-url\scripts\collect_lesson_media_urls.py `
  --course "강좌 목록에 보이는 정확한 제목" `
  --output-dir ".\output" `
  --start 1 `
  --end 3 `
  --port 9222 `
  --host krcls.kr
```

6. 진도 변화가 발생한 뒤 사용자가 계속하라고 명시한 경우에만 명령에 `--continue-after-progress-change`를 추가한다.
7. 실행 후 `lesson_media_urls.csv`와 `lesson_media_urls.md`를 확인한다. CSV에 차시와 URL 원문이 있고, Markdown에 차시·제목·상태·진도 전후가 있는지 검증한다.

## 실패 시

- 포트 9222 연결이 안 되거나 대상 강좌 제목을 찾지 못하면 중단하고 오류 원인을 알린다.
- 차시 행이나 재생 버튼을 찾지 못하거나 미디어 프레임 주소가 나타나지 않으면 해당 차시 URL을 추측하지 않는다. 실패한 항목을 확인된 값으로 기록하지 않는다.
- 재생 모달을 닫을 수 없으면 다른 차시를 열지 않고 사용자에게 수동 정리를 안내한다.
- 실행이 진도 변화를 감지하면 자동으로 후속 차시를 열지 않는다. 사용자가 변화를 확인하고 계속 요청한 경우에만 재개한다.

URL을 모았다는 사실만으로 다운로드 권한이 추가되지는 않는다. 영상은 사이트가 공식적으로 제공하는 다운로드 기능으로만 저장하고, 로컬 영상이 있으면 `personal-video-note` 스킬을 사용한다.

---

# 유튜브 채널 영상 목록 수집 (YouTube Data API v3 또는 yt-dlp)

특정 유튜브 채널의 제목과 URL을 CSV·Markdown·JSON으로 저장한다. YouTube Data API v3 키가 있으면 업로드일·재생시간·조회수도 가져온다. 키가 없거나 API 호출이 거부되면 기존 YouTube 자동화 스킬과 같은 `yt-dlp` 공개 채널 목록 방식으로 자동 전환한다. 이 대체 목록에서는 YouTube가 제공하지 않는 업로드일·조회수가 비어 있을 수 있다.

## 대화에서 표로 보여 주기

- 사용자가 특정 채널 영상 목록을 요청하면 이 스크립트를 사용한다. 채널 주소가 함께 있으면 추가 질문 없이 `--channel`에 넣는다.
- 표만 요청한 경우 불필요한 파일 형식은 만들지 않도록 `--format md`로 실행한다. Markdown 출력에는 순번, 구분(영상·Shorts·라이브), 제목, 업로드일, 재생시간, 조회수, 영상 URL이 표로 들어간다. 대체 수집에서 제공되지 않는 값은 `—`로 표시된다.
- 실행 후 생성된 `.md` 파일의 표를 답변에 그대로 보여 준다. 사용자가 파일 저장도 원하면 요청한 형식(CSV·Markdown·JSON)을 함께 생성하고 경로를 알려 준다.
- 목록이 길면 전체 결과 파일을 제공하고, 채팅에는 앞부분과 전체 건수를 함께 보여 주어 생략 범위를 분명히 한다.
- 채널 주소가 없거나 어떤 채널인지 특정할 수 없을 때만 주소나 채널명을 묻는다. API 키가 없거나 API 권한이 거부되면 자동으로 `yt-dlp` 공개 목록을 사용한다.

## 사전 준비

- API 키 경로에서는 중앙 `.env`(`%OneDriveCommercial%\96. 인증\.env`)의 `PERSONAL_VIDEO_URL__YOUTUBE_API_KEY`, `YOUTUBE_API_KEY`, `GOOGLE_CLOUD_API_KEY`, `GOOGLE_API_KEY` 순으로 사용한다. Gemini API 키나 서비스 계정 비공개 키는 YouTube API 키 대체값으로 사용하지 않는다.
- 재사용하는 API 키의 Google Cloud 프로젝트에서 YouTube Data API v3가 사용 설정되어 있어야 하며, 키의 API 제한에도 YouTube Data API v3가 허용되어 있어야 한다. 키가 없거나 권한이 막히면 공개 채널 목록 수집으로 전환한다.
- YouTube Data API 경로는 표준 라이브러리(`urllib`)만 사용한다. 대체 경로는 다른 YouTube 스킬과 같은 `yt-dlp` Python 패키지가 필요하다. 해당 모듈이 없으면 `python -m pip install yt-dlp` 후 다시 실행한다.

## 실행 방법

```powershell
py -3 .\personal-video-url\scripts\collect_youtube_channel_urls.py `
  --channel "https://www.youtube.com/@채널핸들" `
  --limit 50 `
  --format csv,md,json
```

### 주요 옵션

| 옵션 | 설명 | 기본값 |
|---|---|---|
| `--channel` | 채널 URL(`@핸들`, `/channel/UC...`, `/user/...`, `/c/...`), `@핸들`, 또는 `UC...` 채널 ID | 필수 |
| `--format` | 저장 형식 (`csv`, `md`, `json` 중 쉼표 구분) | `csv,md,json` |
| `--output-dir` | 저장 폴더 | `내 문서\my-skills-data\personal-video-url\youtube` |
| `--prefix` | 출력 파일명 접두어 | `youtube_channel_videos` |
| `--limit` | 조건에 맞는 최신 N개만 추출 | 전체 |
| `--since` / `--until` | 업로드일 범위 (`YYYY-MM-DD`, 양끝 포함). 날짜를 제공하는 API 경로에서 정확히 적용 | 제한 없음 |
| `--keyword` | 제목 키워드 필터 (여러 번 지정 가능, 대소문자 무시) | 제한 없음 |
| `--include-shorts` | Shorts 포함 (기본은 60초 이하 또는 `#shorts` 제외) | 제외 |
| `--include-live` | 라이브/예정/라이브 다시보기 포함 | 제외 |
| `--short-max-seconds` | Shorts 판별 최대 길이(초) | `60` |
