# Gemini·ChatGPT 웹 자동화 요령 (CDP — Gemini 9223 · ChatGPT 9224)

> [KNOWHOW.md](../KNOWHOW.md) 에서 뺀 긴 요령. 이 주제를 고칠 때만 읽는다. 한 줄 = 규칙 + (→ [ISSUES.md](../ISSUES.md) 번호). 고쳐 쓴다.

## Gemini
- 답 대기 중 `/sign_in`·`/login`·`/auth/` 주소가 10초 넘게 이어지면 로그인 풀림으로 끝내고 `ai_web.py login <사이트>` 안내; 짧은 전환은 기다린다. 질문·답이 아닌 화면 문구에서 사람 확인·계정 정지를 읽으면 5초 안에 사이트별 멈춤 기록을 남기고 끝낸다. 답을 못 받은 보낸 질문은 해시만 저장해 같은 날 재전송을 막으며, 원인을 확인한 뒤 `--again` 으로 풀 수 있다 (→ 275·277)
- 초안·보낸 질문·답의 오류 문구가 화면 전체 판정을 속임 → `body.innerText`에 입력/대화 글까지 섞임 → 눈에 보이는 글에서 입력칸·질문·답을 빼 오류·로그인 판정하고(본문 복제는 숨은 스크립트까지 읽으니 쓰지 않기) 짧은 답 전체가 오류일 때만 별도 판정, 전송 전 입력 글 앞뒤 60자 확인 (→ 274)
- Gemini: Chrome 136+ 자동화는 `%LOCALAPPDATA%\my-skills\chrome-gemini`·9223 포트, `/json/new` 는 PUT. `/u/N/app` 이 `/u/N/` 으로 튕기면 첫 동의(`Gemini와 채팅하기`→`Gemini 사용`→`확인`) 미완료. 첨부는 `+`(`업로드 및 도구`) 뒤 `userGesture=True` 로 `input[type=file].click()` 해야 `Page.fileChooserOpened` 발생(`gem-menu-item` 만으로는 안 뜸) → `DOM.setFileInputFiles`. 그림 첨부는 `uploader-file-preview`·`첨부파일 삭제` 개수로 확인(화면·포커스 조작 금지). 계정 더하기는 `AddSession` 다중 로그인 → `/u/N/app`, 짝은 `chrome-gemini-accounts.json`(같은 폴더). 처음 판독이 1초 만에 '계정 없음'이면 그 venv 에 `websocket-client` 가 있는지부터. (→ 114)
- 며칠 뒤 "Gemini에 로그인되어 있지 않습니다." 면 `gemini_web.py login --account <앞부분>` 을 계정마다 — 계정 선택 화면 줄은 `div[role=link][data-identifier]` 라 단추 찾기로는 안 눌림. (→ 170)

## ChatGPT
- ChatGPT(`chatgpt_web.py`): `%LOCALAPPDATA%\my-skills\chrome-chatgpt`·9224 포트. `USERPROFILE`이 덮어써지면 Chrome 136+이 디버깅 포트를 거부하므로 `HOMEDRIVE+HOMEPATH`로 복원해 띄움. `chatgpt.com`은 비로그인에도 입력칸이 떠 `/api/auth/session`·로그인 단추로 판별(`about:blank` 로딩 중 오판 금지) Nate IMAP은 `(BODY.PEEK[])`로 코드 수신, 로그인 후 `Browser.close`로 쿠키 저장. 그림은 `/images/`(`새 이미지 설명`)에서 기준선 `img`·`blur(`·`stop-button` 제외 후 `fetch(..., {credentials:'include'})`로 원본 저장. (→ 115)
- Claude 웹 질문은 `claude_web.py ask --profile <Chrome 프로필> --prompt-file <글> --out <답>`: 평소 Chrome 본 PID를 먼저 `quiet_windows` 에 주고 새 창을 뒤에 두며 열기·입력 시간과 원래 창 복귀 여부를 기록한다. `N개 메시지 중 M번째` 묶음 중 마지막 것의 글 조각은 중복·질문 낱말도 보존하고, 묶음이 없을 때만 `화면 전체` 표시로 글을 전부 저장한다. 답이 바뀔 때마다 `--out` 에 `미완성`·`아직 끝나지 않음`으로 기록하고 끝나면 표시를 뺀다. 끝 = 멈춤 단추가 없고 글이 60초 그대로(단추가 다시 보이거나 못 읽으면 처음부터 센다). 조사 중 단추 없이 60초 넘게 멈추는 화면은 아직 본 적이 없어 확인 필요. `--think max` 는 적을 때만, `--project` 는 주소·ID 만 받고 그 화면이 아니면 보내기 전에 멈춘다 (→ 288). 보낸 뒤 입력칸이 비고 `/chat/` 주소가 됐음을 확인 못 하면 다시 보내지 않으며, `--trial`은 넣고 지운 뒤 자기가 연 창만 닫는다 (→ 276)

## ChatGPT 그림 일괄
- ChatGPT 그림 일괄: **무료 계정은 하루 약 3장**. 한도 글(`이미지 0장을 더 생성할 수 있습니다`·`사용량이 재설정되는`·`0 images remaining`·`limit resets`)은 지시문 오판을 막으려 입력칸 둘레·알림 영역에서만 찾아 코드 4, `/c/…` 대화가 안 생기면 30초 안에 끝. `/images/` 에 깔린 **견본 그림(꽃·벌, `promptworks`)** 을 결과로 잡던 함정 → `/c/…` 전환 뒤 `assistant`·`generated-image-preview`·`generated-image-gallery` 안 그림만 + `chatgpt-image-history.json` 같은 바이트 차단. 정상 결과 1.5~1.9MB·약 1734×907·30초대. `--accounts a,b|memo` 순환·재설정 시각 `chatgpt-quota.json`, 계정 전환은 `chatgpt.com`/`openai.com` 쿠키 지우고 재로그인(`다시 만나 반갑습니다` 모달). 메모 계정 중 IMAP 되는 것은 Nate 하나(네이버·교육넷·핫메일은 웹메일 필요). 출력은 `PYTHONIOENCODING=utf-8`. 작업자가 사용량이 다 돼 끊기면 **커밋 안 된 변경이 worktree 에 남음** → 다음 지시문 첫 줄 "`git diff` 부터 읽고 이어서", 단계마다 커밋. **262 학교 구글 계정**: 9224 에 구글 먼저 로그인 → `login --google --account <메일>`(기억 창은 `다른 계정으로 로그인`, 구글 고르기는 `[data-identifier]`) 계정당 약 4장. (→ 115·116·117)
