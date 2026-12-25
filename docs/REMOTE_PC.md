# 밖에서 PC 켜고 폰으로 일 시키기 (교사 PC 원격 운영)

> 2026-12-12 Claude Code 가 교사와 함께 설정. 다시 할 때(새 PC·재설치·고장) 이 순서대로. 방침: 편의·속도 우선, 보안은 시스템이 잡힌 뒤.

## 이 PC 정보
| 항목 | 값 |
|---|---|
| 메인보드 | Gigabyte B550M AORUS ELITE, BIOS FC (2023-06) |
| 유선 랜 | Realtek PCIe GbE, MAC `74-56-3C-99-F6-73` |
| 인터넷 | LG헬로비전, 공유기 기가 AP **MC-G500** (관리 화면 `http://192.168.200.254`, PC 는 192.168.200.101 DHCP) |
| 절전 | 대기(S3)·최대 절전 지원. S0(모던 스탠바이) 없음 |

## 흐름
폰으로 켜기 → 자동 로그인 → 시작프로그램(크롬 프로필 매니저·ChatGPT 데스크톱·안티그래비티·Claude 원격 제어) → 폰 Claude 앱 **Code 탭**에서 Claude Code(총괄)에게 말하기 → 긴 일은 Claude Code 가 `codex exec` 로 ChatGPT 에 넘기고 결과만 읽기 → 그 밖의 화면 일은 Chrome 원격 데스크톱.

## 1. 켜기 (Wake-on-LAN)
- **BIOS 들어가기**: 바탕화면 `바이오스 진입(재시작).lnk`(관리자 실행 체크됨) 더블클릭 = `shutdown -r -fw -t 1`. 직접 칠 때는 관리자 명령 프롬프트에서 `shutdown -r -fw -t 1`(취소 `shutdown -a`, `-t 60` = 1분 뒤). 부팅 중 Del 키 연타보다 쉽다.
- **BIOS(Gigabyte)**: Settings → Platform Power → **ErP = Disabled**(켜져 있으면 끈 상태에서 랜카드 전원이 끊김), Wake on LAN = Enabled(있으면). 스마트 플러그 방식이면 **AC BACK = Always On**. `LAN PXE`(Boot Option ROM)는 네트워크 부팅이라 WoL 과 무관 — 꺼 둔다.
- **Windows**(관리자, 확인 2026-12-12): 랜카드 고급 속성 '매직 패킷 웨이크 온'·'웨이크 온 랜 종료' = 사용, `powercfg /devicequery wake_armed` 에 Realtek 있음, **빠른 시작 끔**(`HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power` `HiberbootEnabled=0`). 우클릭 'PowerShell 에서 실행'은 관리자가 아니라 HKLM 이 안 바뀐다 — 확인 창이 안 뜨면 적용 안 된 것.
- **깨우는 쪽**(12-26, N704 없이): 폰의 깨우기 앱 → 집 공인 주소(공개 저장소라 여기 안 적음 — `내 문서\my-skills-data\remote-pc\폰으로-깨우기.md`) UDP **40009** → MC-G500 포트포워드(고급 설정 → NAT/라우터 관리) → `192.168.200.101:9`. 집 와이파이에서는 `192.168.200.255:9`. MAC 은 위 표.
  - 이 공유기에는 PC 주소 고정(DHCP 예약)·ARP 고정·WoL 메뉴가 없다. **안 깨면 볼 차례**: ① 집 와이파이에서 되나(되면 PC 는 멀쩡) ② PC 주소가 아직 192.168.200.101 인가 ③ 공인 주소가 바뀌었나 ④ 잠든 지 오래라 공유기가 PC 를 잊었나(막 재웠을 땐 되고 한참 뒤 안 되면 이것 — 집에 늘 켜진 기기에서 보내거나 스마트 플러그).
  - 깨어나면 매니저가 폰이 깨운 것인지 보고 원격을 켠다. 60분 안 쓰면 다시 잠들게 둔다(util-chrome-profiles ISSUE-253).
  - 예비: ipTIME N704 를 뒤에 물리기(WoL·DDNS 있음), **스마트 플러그 + AC BACK Always On**. 공유기 비밀번호는 `.env` 의 `UTIL_ROUTER__…`.
- 절전: 작업반장이 도는 동안은 **끔**(`powercfg /change standby-timeout-ac 0` — 자면 매니저 자동 승인·작업반장·원격 세션이 다 멈춤). 일 없는 날만 켠다. 대기 상태에서 깨우기가 종료 상태보다 잘 된다.

## 2. 부팅 뒤 사람 손이 가는 것 없애기
- **자동 로그인**: `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device` `DevicePasswordLessBuildVersion=0`(관리자)으로 옵션을 보이게 한 뒤 `netplwiz` → "사용자 이름과 암호를 입력해야…" 해제 → Microsoft 계정 비밀번호(PIN 아님) 입력. 비밀번호는 어디에도 적지 않는다.
- **OZ 웹런처 확인 창**: 공용 시작프로그램의 `OZWLBridge.lnk` 를 `C:\ProgramData\startup_disabled\` 로 옮김. 나이스 출력 등에서 문제가 생기면 `C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup\` 로 되돌린다.
- **시작프로그램**(`HKCU\...\CurrentVersion\Run`): `ChromeProfileManager`(`util-chrome-profiles\실행.bat` — 로그인 때 `python` = C:\Python313, PySide6 있음), `ChatGPTDesktop`(`explorer.exe shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App`), `Antigravity`, `ClaudeRemoteControl`(아래).

## 3. Claude Code 원격 제어 (VS Code 없이)
> **VS Code 에서 하던 대화를 폰에서 잇기**(선생님이 주로 쓰는 길, 12-24): PC 마다 한 번 크롬 매니저 세로줄 `📱 VS Code 대화 폰에 잇기 켜기` 를 누른다(= `~/.claude/settings.json` 의 `remoteControlAtStartup: true`). 이미 열린 대화는 입력칸에 `/remote-control`. 폰 Claude 앱 → Code 탭. VS Code 를 닫거나 PC 가 잠들면 끊긴다 — 나가기 전 세로줄 `📱 폰 연결` 을 눌러 `안 잠듦` 으로(까만 창은 안 뜸). 아래는 VS Code 없이 새 대화를 여는 길.

- `%USERPROFILE%\.claude\start-remote-control.bat` — `Documents\GitHub` 에서 `claude remote-control --name home-pc --permission-mode auto`. VS Code 확장에 든 최신 `claude.exe` 를 찾아 쓰고, 없으면 `~\.local\bin\claude.exe`. **bat 안에 한글을 쓰지 않는다**(cmd 가 UTF-8 한글을 명령으로 읽어 깨짐).
- 처음 한 번: 그 폴더에서 `claude` 를 한 번 실행해 '폴더 신뢰'에 Yes(자동 권한 검사가 Claude 가 대신 바꾸는 것을 막음). `remote-control` 은 2.1.139 이상 필요 — `claude update` 가 파일 잠김(EBUSY)으로 실패하면 VS Code 를 닫고 다시.
- 세로줄 `📱 원격 켜기` 는 `Documents\GitHub` 가 아니라 `my-skills` 가 든 폴더에서 켜므로 그 폴더도 처음 한 번 신뢰를 묻는다. 처음 쓰는 PC 는 `Enable Remote Control? (y/n)` 도 묻는다. 답할 때까지 폰에 안 뜬다(util-chrome-profiles ISSUE-216).
- 창이 없는(hidden) 실행에서는 바로 꺼진다 → Run 에는 `start "claude-rc" /min` 으로 최소화 콘솔.
- 폰: Claude 앱 → Code 탭(또는 claude.ai/code). PC 가 자면 세션이 끊길 수 있다.
- **나가기 전**: 크롬 프로필 매니저 세로줄의 `📱 원격 켜기`(12-23, util-chrome-profiles ISSUE-197) — 원격을 켜고 켜 둔 동안만 절전을 막는다. 절전 설정(30분)은 그대로 둔다(선생님: PC 도 쉬어야 함).

## 4. Claude Code → ChatGPT·안티그래비티에 일 넘기기
- ChatGPT 데스크톱(OpenAI.Codex 앱)에 Codex CLI 가 들어 있다: 경로 `(Get-Process codex).Path`(버전마다 바뀜, `C:\Program Files\WindowsApps\OpenAI.Codex_*\app\resources\codex.exe`). `codex exec --skip-git-repo-check "…"` 로 지금 로그인된 ChatGPT 계정이 일한다(0.177.1 확인).
- 계정: ChatGPT 무료 계정 여럿(한 달 단위, 넉넉) → 무거운 일. 안티그래비티 여럿(한 주 단위, 적음) → 짧은 일·예비. 계정별로 크롬 프로필과 짝, 다시 쓸 시각은 크롬 프로필 매니저가 적음. 작업반장 이름은 `chatgpt-desk-<n>`·`ag-<n>`(`util-worker-foreman` SKILL.md '폰에서 부를 때').
- **도구**: `skills/util-ai-delegate`(12-12). `delegate.py run "…"`(계정 자동 선택: **안티그래비티 먼저**(주 단위라 안 쓰면 버려짐) → 막히면 ChatGPT, 사용량 막히면 다음 계정), `accounts`(남은 %·다시 참), `add-all codex`(크롬 프로필 계정을 차례로 로그인·시험, 매니저 x 표시는 건너뜀). 로그인은 `login_clicker.py`가 그 계정의 크롬 프로필 창에서 대신 누르고, 구글 비밀번호는 `.env`에서 넣는다.
- **외출 중**: 선생님이 `python skills/util-ai-delegate/away_loop.py 12`를 켜고 나간다. 한 시간마다 작업반장 전체 한 바퀴가 돌고 기록은 `내 문서\my-skills-data\util-ai-delegate\away\`에 남는다. 돌아와서 "away 기록 정리해 줘"라고 하면 된다.
- **권한**: Claude Code가 무인 위임 실행·폴더 신뢰·자기 권한 설정을 바꾸려 하면 자동 검사가 막는다. 막혀야 맞는 일이라 우회하지 않는다. 선생님이 `~/.claude/settings.json`에 직접 적었다(12-12): `permissions.allow`에 delegate·away_loop·login_clicker 실행 3줄, `autoMode.allow`에 `"$defaults"`와 이 도구의 `--full` 무인 실행 및 `Documents\GitHub` 폴더 신뢰를 허락하는 문장 2개. 새 PC에서도 같은 내용을 선생님이 넣는다.

## 5. 남은 일 (2026-12-12 저녁 기준)
- [x] ChatGPT 계정을 돌려 가며 일을 넘기는 도구: `util-ai-delegate`
- [x] 외출 중 작업반장 반복 첫 시험(1바퀴 성공, 2바퀴 도중 꺼짐 → ISSUE-004)
- [x] `.env`에 구글 비밀번호(`UTIL_AI_DELEGATE__GOOGLE_PW`, 학교 계정 공통) → 안티그래비티 161·171·172·174, ChatGPT 176·a0105·hansoyeon080·iloveyou0828·tlsgks 등록(12-12~13). 174 ChatGPT 는 전화번호 확인이라 ×. 개인 지메일 ChatGPT 창은 자동화에 페이지가 안 보여 교사가 직접 누름.
- [x] ChatGPT changsu423 로그인(12-13, 직접 누름)
- [x] 공유기 포트 전달(12-26, N704 없이)
- [ ] 폰으로 실제로 깨워 보기: 막 재운 뒤 한 번, 30분 넘게 잔 뒤 한 번
- [ ] 안티그래비티 계정 나누기 시험(`add agy`)
- [ ] 재부팅 한 번: 자동 로그인 → 시작프로그램 → 폰 Code 탭에 `home-pc`가 보이는지
- [ ] Chrome 원격 데스크톱 설치(PC·폰), 스마트 플러그(+AC BACK)

## 6. 지나온 길 (2026-12-12, 하루 기록)
다시 할 때 같은 곳에서 헤매지 않도록 시행착오를 적는다.
1. **시작**: ChatGPT 답(WoL → 원격 데스크톱 → 도구별 원격)을 바탕으로, Claude Code를 '부장'으로 두고 ChatGPT·안티그래비티에 일을 넘기는 구조로 정했다.
2. **절전·WoL**: git bash에서 `powercfg /change`가 경로로 바뀌어 실패해서 PowerShell로 했다. 관리자 창은 '우클릭 → PowerShell에서 실행'으로는 안 열렸고 `Start-Process -Verb RunAs`로 열었다. 랜카드 WoL은 이미 켜져 있었다. BIOS의 `LAN PXE`는 WoL이 아니었다. BIOS 들어가기가 힘들어 `shutdown -r -fw -t 1` 바로 가기를 만들었다.
3. **부팅 뒤 손 없애기**: 윈도우 비밀번호 창은 `DevicePasswordLessBuildVersion=0` → netplwiz로 없앴다. OZ 웹런처 확인 창은 시작프로그램에서 뺐다. 크롬 프로필 매니저를 시작프로그램에 넣을 때 다른 venv의 pythonw를 가리켜 `실행.bat`으로 바꿨다.
4. **원격 제어**: 단독 claude 2.1.76은 `remote-control`이 없어 업데이트했다(→ 2.1.346). bat 안의 한글이 cmd에서 깨져 영어로 바꿨다. '폴더 신뢰'는 Claude가 대신 못 하고 선생님이 눌렀다.
5. **ChatGPT에 맡기기**: 위임 도구 초안을 ChatGPT(Codex)가 쓰고 Claude가 검토·수정했다. 고친 것은 ① 실행 파일 못 찾음(WindowsApps 목록 권한) ② stdin이 열려 5분 넘게 멈춤 ③ 답에 '429'가 있으면 실패로 오판 ④ 시간 600초 부족.
6. **계정 돌리기**: 기기 코드 로그인은 계정마다 ChatGPT 보안 설정이 필요해 막혔다. 그래서 브라우저 로그인 링크를 그 계정의 크롬 프로필로 열고, 버튼은 `login_clicker.py`가 대신 누른다. 클릭은 백그라운드 창에서도 되는 InvokePattern을 쓴다. 다른 프로필의 묵은 탭을 누르는 일을 막으려고 프로필별 창 ID로 거른다. 구글 비밀번호 화면은 `.env`로 넘는다. 사용량은 매니저 기록이 틀릴 수 있어(168: 기록 0% → 실제 69%) Codex 실행 기록의 `rate_limits`를 읽는다. 전화번호를 묻는 계정(173)은 매니저에 x 표시한다. 162는 전화번호 창이 떠도 동작했다.
7. **공유기**: MC-G500은 WoL이 없어서 N704를 뒤에 물리는 쪽으로 정했다(스마트 플러그 오기 전 임시).
8. **외출 중 반복**: Claude가 무인 `--full` 반복을 켜려 하자 자동 검사가 막았다. 선생님이 직접 켰고, 권한 설정(4절 '권한')도 선생님이 넣었다. 1바퀴 9분 동안 그룹 5개 보고와 여쭐 것 3개가 나왔다. 2바퀴는 도중에 꺼졌다 → 로그를 바퀴 시작 때 쓰게 고쳤다.
9. **안티그래비티 먼저**: 선생님 결정으로 안티그래비티(주 단위)를 먼저 쓰게 바꿨다. `agy login --no-browser`로 그 계정 프로필에서 로그인하고, 구글 '앱 확인' 화면은 '로그인' 단추로 넘긴다. 콜백 화면의 글자 코드(`4/0…`)를 agy에 넣는다. 네 번의 시행착오(ISSUE-005) 끝에 262a160이 사람 손 없이 로그인됐다.
