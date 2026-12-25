---
name: admin-meeting-board
description: 학교 회의를 폰으로 녹음하면서 의견·결정·할 일(누가/언제까지)을 AI 가 실시간으로 뽑아 TV·전자칠판에 띄우는 회의판. 폰 하나로 녹음과 확인을 다 하고, 결정과 할 일은 진행자가 올리기를 눌러야 TV 에 나간다. '회의판', '회의 정리해줘', '회의 녹음하면서 화면에 띄우기', '교직원 회의 할 일 정리', '회의 내용 TV 에 띄우기', '회의판 고쳐줘' 같은 요청에 쓴다. 이미 끝난 녹음 파일을 요약하는 일은 personal-knowledge-inbox.
metadata:
  category: 학교 행정
  status: 개발
  version: v0.1.0
  summary: 폰이 회의를 듣고 30초쯤마다 의견·결정·할 일로 정리해 TV 에 띄우는 웹페이지와 서버 함수. 결정·할 일은 진행자가 확인한 것만 나가고, 끝나면 정한 것과 할 일을 모아 보여 준다.
---

# 회의판 (admin-meeting-board)

> 받아쓰기를 고치기 전에 [docs/knowhow/transcription.md](../../docs/knowhow/transcription.md) §2·§3 을 읽는다.

회의에서 나온 말이 날아가지 않게, 폰이 들으면서 TV 에 **나온 의견 | 결정 | 할 일** 세 칸을 채운다.

## 쓰는 법
1. **폰**: https://homepage-one-khaki-31.vercel.app/meeting → 회의 이름과 안건(한 줄에 하나) → 회의 시작(처음 한 번 교사 로그인) → 녹음 시작. 폰은 책상 가운데에 눕혀 둔다.
2. **TV**: 같은 주소 → '이 기기를 TV 화면으로 쓰기' → 폰에 보이는 숫자 6자리. 폰과 TV 를 선으로 잇거나 화면 공유할 필요가 없다. 번호로는 보기만 되고 24시간 뒤 닫힌다.
3. **회의 중**: 의견은 저절로 TV 에 뜬다. 결정·할 일은 폰의 '확인할 것'에서 올리기·고치기·버리기. 안건이 끝나면 함께 확인하고 '다음 안건'.
4. **끝**: 더 보기 → 회의 끝내기. TV 에 정한 것과 할 일이 모두 나온다. 폰에서 글로 복사하거나 녹음 파일을 저장한다.

- 진행자가 "정리하면 강당 예약은 김 선생님이 수요일까지"처럼 한 번 되풀이하면 가장 정확하다.
- 폰이 둘이면 더 보기 → '다른 폰에 확인 맡기기' 주소를 보낸다(그 주소로는 고칠 수 있으니 맡을 사람에게만).
- 시작할 때 "AI로 정리하려고 녹음합니다"라고 알린다. 학생 이야기가 나오면 '녹음 잠깐 멈춤'.
- 회의 중 폰은 방해 금지 + 충전기. 화면을 켜 두고 다른 앱으로 가지 않는다. 끊기면 빨간 알림과 진동이 온다.

## 무엇이 어디에 남나
- 소리: 20~35초 조각으로 구글 Gemini 에 보내 글로 바꾸고 서버에는 남기지 않는다. 원본은 그 폰 브라우저 안에만 있다('녹음 파일 저장'으로 꺼냄).
- 글·항목: 홈페이지 Supabase 의 `mt_meetings`·`mt_chunks`·`mt_items`. 서버 함수만 읽고 쓴다. 저절로 지워지지 않는다.

## 파일
| 파일 | 하는 일 |
|---|---|
| `web/index.html`, `web/recorder.js` | 폰 화면, 녹음·자르기·다시 보내기 |
| `web/tv.html` | TV 화면(오래된 TV 브라우저용 옛 문법) |
| `web/config.js` | 서버 주소 |
| `server/function.ts` | Supabase 함수 `meeting-board`(받아쓰기 → 정리 → 저장) |
| `server/schema.sql` | 표 3개 |
| `dev_server.mjs` | 이 PC 에서 통째로 돌려 보기: `node dev_server.mjs` → http://localhost:8790/ |

## 올리기
원본은 이 폴더다. **SQL → 함수(`verify_jwt=false`) → 화면** 순서. 화면은 `web/` 네 파일을 HomePage 저장소 `meeting/` 에 그대로 복사한다. SQL 실행과 함수 배포는 매번 교사에게 묻는다(HomePage `WORKER_START.md`). 주소는 `https://homepage-one-khaki-31.vercel.app/meeting/` — 교사 로그인 뒤 돌아오기가 Vercel 주소에만 열려 있어 GitLab 주소로는 회의를 만들 수 없다. 함수 비밀값 `GT_ALLOW_ORIGIN`·`GEMINI_API_KEY` 는 홈페이지 것을 같이 쓴다.

## 고칠 때
- 고친 뒤 셋을 함께 돌린다(1분): `node --test tests/test_function.mjs`, `node tests/e2e.mjs real <회의.wav> <사진 폴더>`, `node tests/e2e.mjs fault <회의.wav> <사진 폴더>`. 회의.wav 는 Windows 한국어 음성(Heami)으로 만든 가짜 회의면 된다.
- 받아쓰기 지시문·모델을 바꾸면 `node tests/quiet.mjs` 로 조용할 때 지어내지 않는지 꼭 본다 (→ ISSUE-002)
- 받아쓰기와 정리를 한 번의 요청으로 합치지 않는다 (→ ISSUE-001)
- 받아쓰기 요청에 회의 이름·안건을 넣지 않는다. 잘못 들은 낱말은 정리 단계가 안건을 보고 고친다 (→ ISSUE-002)
- 무료 키는 몰아서 부르면 429·503 이 난다. 폰이 조각을 갖고 있다가 다시 보내므로 화면에는 '다시 보내는 중'만 보인다.

## 문서
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 남은 일
