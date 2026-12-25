# 명령으로 쓰는 도구 — 새 프로필·Gemini·ChatGPT 그림·짝 명령 창·대화 파일 받기

> [SKILL.md](../SKILL.md) 의 기능별 설명. 필요한 줄만 찾아 읽는다(`git grep -n <기능 이름>`). 기능이 바뀌면 여기를 고친다.

## 새 프로필 만들기 (`new_profile.py`, 12-15)
```powershell
python new_profile.py 177 178            # 번호 = google.env 별칭 '학생<번호>'
python new_profile.py 179 --skip-agy     # 안티그래비티 등록은 빼고
python new_profile.py setup 180 181 --group 홈페이지 [--dry-run] [--steps login,settings,project,connect,group]
python new_profile.py setup --profile "edge:Profile 1" --name 애플 --group 옵시디언   # 번호 없는 계정·Edge(ISSUE-200)
```
번호마다 사람 손 없이: ① 로그인 안 된 '시작용' 프로필에서 **Chrome에 로그인**(이메일·비밀번호는 `google.env` 에서 접근성으로 넣고 출력 안 함) → 학교 관리 계정이라 Chrome 이 **새 직장 프로필**을 따로 만든다(이름 `262aNNN (sc.gyo6.net)`, 기존 160~176 과 같음) ② myaccount 에서 **구글 계정 사진**을 `<사진 폴더>\<번호>.png` 로 — 크롬 프로필 아이콘이 이 사진을 따라간다. 사진 폴더 기본은 `다운로드\profile_numbers`, 바꾸려면 `--photo-dir` 또는 .env `UTIL_CHROME_PROFILES__PHOTO_DIR` ③ `util-ai-delegate add agy <아이디> --email …` 로 **안티그래비티 등록**(남은 %·매니저 칸까지) ④ 끝나면 시작용 프로필을 Chrome '프로필 관리'에서 지운다(`--keep-starter` 면 남김). 이미 그 계정 프로필이 있으면 ①을 건너뛰고, 이미 등록된 계정은 ③을 건너뛴다. 전화번호·본인 확인·비밀번호 틀림이 뜨면 그 번호만 멈춘다. 매니저에는 다음에 켤 때 '미분류'로 보인다. uiautomation 이 없는 Python 으로 부르면 util-ai-delegate 가 찾는 Python 으로 다시 띄운다. 화면 흐름은 KNOWHOW §3 '새 프로필 만들기'.
- **첫 설정(`setup`, ISSUE-124)**: 이미 만든 프로필을 그룹에 맞게 ① `login`(claude.ai 구글 로그인) ② `project`(매니저 그룹 설정의 프로젝트 만들기·`[claude-web-번호]` 지침 붙여넣기·새로 고쳐 확인) ③ `group`(켜진 매니저 명령 큐로 그룹 이동, 꺼져 있으면 안내) ④ `connect`(그룹별 커넥터 화면 열어 두고 👀 안내, 창은 열어 둠)까지 차례로 돌리고 `✔/✗/⏭/👀` 표를 출력한다. `--dry-run` 으로 단계표를 미리 보고, 이미 된 단계는 `⏭` 로 건너뛰므로 실패한 단계만 다시 돌릴 수 있다.

## Gemini 웹에 그림·PDF 맡기기 (CDP)

`python gemini_web.py login --account 메일앞부분`은 전용 `%LOCALAPPDATA%\my-skills\chrome-gemini` 프로필을 포트 9223으로 열고 `google.env` 계정으로 구글 다중 로그인을 더한다(첫 사용 동의도 자동). 계정 선택은 Gemini 주소의 `/u/<순번>/app`이고 짝은 `chrome-gemini-accounts.json` 에 적힌다. `python gemini_web.py ask --account <메일앞부분|순번> --file <그림/PDF> --prompt-file <UTF-8 지시문> --out <결과>`로 보낸다. 여러 파일은 `--file`을 반복한다. `ask(account, files, prompt)`도 제공한다. `websocket-client`가 필요하다. CDP에서 로그인 화면을 먼저 판별하고, 파일 업로드 메뉴를 누른 뒤 `Page.fileChooserOpened` 이벤트를 받아 파일을 지정한다. 운영체제 파일 창은 열지 않는다. 화면·키보드·마우스·클립보드는 사용하지 않는다.

## ChatGPT 웹으로 그림 만들기 (CDP)

전용 `%LOCALAPPDATA%\my-skills\chrome-chatgpt` 프로필과 포트 `9224`를 쓴다(9222·9223과 분리, 화면·키보드·마우스·클립보드 미사용).

```powershell
python chatgpt_web.py login [--account 메일또는앞부분]
python chatgpt_web.py image --prompt-file 지시문.txt --out out.png [--accounts a,b,c|memo] [--timeout 600]
```

- `login`: 로그인 여부를 판별해 출력하고, `--account`가 현재 로그인 계정과 다르면 로그아웃한 뒤 해당 계정으로 로그인한다. 미로그인 시 `util-ai-delegate` 메모 계정(이메일·비밀번호·IMAP 메일 코드) 또는 Google 로그인을 시도한다. 사람 확인이 필요하면 `NEED_LOGIN: <까닭>`을 출력하고 종료 코드 `3`으로 끝낸다(비밀번호·코드 출력 금지).
- `image`: 새 그림 대화(`chatgpt.com/images/` → `/c/...`)에서 지시문을 보내 결과 영역(`assistant`·`generated-image-preview`)에서 새로 만든 원본 그림만 골라 PNG로 저장하고 파일 크기·픽셀을 출력한다(`chatgpt-image-history.json`으로 이전 실행과 같은 주소·해시·10KB 미만 차단). `generate_image(prompt, out, timeout)` 함수도 제공한다.
- `--accounts`: `a,b,c`처럼 쉼표로 계정을 주거나 `memo`(크롬 프로필 매니저 `memo_accounts` 전체)를 주면 한도(코드 `4`)일 때 다음 계정으로 바꿔 재시도한다. 계정별 재설정 시각은 `내 문서\my-skills-data\util-chrome-profiles\chatgpt-quota.json`에 기록해 그 시각 전에는 건너뛴다.
- 한도·오류 구분: 입력칸 둘레·알림 영역의 한도 문구(`이미지 0장을 더 생성할 수 있습니다`·`사용량이 재설정되는`·`0 images remaining`·`limit resets` 등)는 즉시 종료 코드 `4`(재설정 시각 문구 포함), 보내기 뒤 30초 안에 새 대화(`/c/...`·말풍선)가 시작되지 않으면 단축 종료(코드 `2`), 로그인 필요는 `3`, 생성 실패는 `2`와 한 줄 안내를 출력한다.

## Claude 대화에서 만든 파일 찾아 받기 (`chat_files.py`, ISSUE-245)
```powershell
python chat_files.py list 창수 --project "학교 교실 이론"                      # 대화마다 어떤 파일이 있나
python chat_files.py get 창수 조직공정성 --project "학교 교실 이론" --to "<폴더>"   # 찾아 받아 그 폴더에 복사
```
- 그 계정 창이 열려 있고 claude.ai 탭이 앞 탭, 왼쪽 띠에 그 프로젝트가 보여야 한다. 프로젝트의 대화를 최근 순으로 열어 보고, 긴 대화는 '이전 메시지 불러오기'까지 누른다. 찾으면 거기서 멈춘다. 대화를 알면 `--chat <이름 낱말>`.
- 손을 20초 뗐을 때만 누르고 쓰던 창으로 되돌린다(30분 기다림) — PC 를 쓰시는 동안은 '기다리는 중'이 뜨니 뒤에서 돌린다.
- 받은 폴더는 프로필마다 다르다(Chrome 설정에서 읽음). `--to` 에 같은 이름이 있으면 덮어쓰지 않고 '(새로 받음 …)'을 붙인다. `--to` 폴더가 지금도 거기 있는지 먼저 본다(없으면 새로 만든다).
- 매니저의 '대화로 가기'는 `/chat/` 주소만 받는다 → 프로젝트 화면은 링크를 눌러서 간다.

## PowerShell 짝 명령 창 연결 (ISSUE-176)
- 설치: `python shell_pair.py install` 로 PowerShell 5.1·7 프로필(`$PROFILE`)에 `pair`·`p`·`done` 함수를 넣는다(두 번 해도 한 묶음).
- 쓰기: `pair 172` 로 지금 명령 창을 프로필 172와 짝짓고, `p <명령>` 으로 실행하면 출력을 화면에 보이면서 임시 파일에 모아 끝나자마자 매니저에 알림과 출력 끝 4,000자를 보낸다. `done` 은 마지막 명령과 종료 코드만 보낸다.
- 단축키·메뉴: `Ctrl+Alt+1/2/3` 으로 정해 둔 폴더 1~3에서 명령 창을 연다(맨 앞 창이 Chrome·Edge 프로필이면 자동 짝짓기). 매니저 `🛠 도구 ▾ → ⚙ 설정 → 명령 창 폴더 정하기…`, 트리 프로필 우클릭 `짝 명령 창 열기 ▸ 폴더 1~3` 에서도 쓸 수 있다.
- 결과 처리: 설정 `명령 창 결과`(`shell_pair_send`)에서 `보내기`(기본), `넣기만`, `알림만` 을 고른다. 사람이 타이핑 중이거나 답하는 중이면 미뤘다가 보낸다(대화 없음·답하는 중은 최대 5분).
