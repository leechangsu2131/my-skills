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
- **깨우는 쪽**: MC-G500 에 WoL 메뉴가 있는지 미확인(검색으로 안 나옴). 가장 확실한 길은 **스마트 플러그 + AC BACK Always On**(플러그 껐다 켜면 PC 켜짐). 다른 길: 집 안 늘 켜진 기기(라즈베리 파이·남는 안드로이드)에서 매직 패킷.
- 절전: 작업반장이 도는 동안은 **끔**(`powercfg /change standby-timeout-ac 0` — 자면 매니저 자동 승인·작업반장·원격 세션이 다 멈춤). 일 없는 날만 켠다. 대기 상태에서 깨우기가 종료 상태보다 잘 된다.

## 2. 부팅 뒤 사람 손이 가는 것 없애기
- **자동 로그인**: `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\PasswordLess\Device` `DevicePasswordLessBuildVersion=0`(관리자)으로 옵션을 보이게 한 뒤 `netplwiz` → "사용자 이름과 암호를 입력해야…" 해제 → Microsoft 계정 비밀번호(PIN 아님) 입력. 비밀번호는 어디에도 적지 않는다.
- **OZ 웹런처 확인 창**: 공용 시작프로그램의 `OZWLBridge.lnk` 를 `C:\ProgramData\startup_disabled\` 로 옮김. 나이스 출력 등에서 문제가 생기면 `C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup\` 로 되돌린다.
- **시작프로그램**(`HKCU\...\CurrentVersion\Run`): `ChromeProfileManager`(`util-chrome-profiles\실행.bat` — 로그인 때 `python` = C:\Python313, PySide6 있음), `ChatGPTDesktop`(`explorer.exe shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App`), `Antigravity`, `ClaudeRemoteControl`(아래).

## 3. Claude Code 원격 제어 (VS Code 없이)
- `%USERPROFILE%\.claude\start-remote-control.bat` — `Documents\GitHub` 에서 `claude remote-control --name home-pc --permission-mode auto`. VS Code 확장에 든 최신 `claude.exe` 를 찾아 쓰고, 없으면 `~\.local\bin\claude.exe`. **bat 안에 한글을 쓰지 않는다**(cmd 가 UTF-8 한글을 명령으로 읽어 깨짐).
- 처음 한 번: 그 폴더에서 `claude` 를 한 번 실행해 '폴더 신뢰'에 Yes(자동 권한 검사가 Claude 가 대신 바꾸는 것을 막음). `remote-control` 은 2.1.139 이상 필요 — `claude update` 가 파일 잠김(EBUSY)으로 실패하면 VS Code 를 닫고 다시.
- 창이 없는(hidden) 실행에서는 바로 꺼진다 → Run 에는 `start "claude-rc" /min` 으로 최소화 콘솔.
- 폰: Claude 앱 → Code 탭(또는 claude.ai/code). PC 가 자면 세션이 끊길 수 있다.

## 4. Claude Code → ChatGPT·안티그래비티에 일 넘기기
- ChatGPT 데스크톱(OpenAI.Codex 앱)에 Codex CLI 가 들어 있다: 경로 `(Get-Process codex).Path`(버전마다 바뀜, `C:\Program Files\WindowsApps\OpenAI.Codex_*\app\resources\codex.exe`). `codex exec --skip-git-repo-check "…"` 로 지금 로그인된 ChatGPT 계정이 일한다(0.177.1 확인).
- 계정: ChatGPT 무료 계정 여럿(한 달 단위, 넉넉) → 무거운 일. 안티그래비티 여럿(한 주 단위, 적음) → 짧은 일·예비. 계정별로 크롬 프로필과 짝, 다시 쓸 시각은 크롬 프로필 매니저가 적음. 작업반장 이름은 `chatgpt-desk-<n>`·`ag-<n>`(`util-worker-foreman` SKILL.md '폰에서 부를 때').

## 5. 남은 일 (2026-12-12)
- [ ] 재부팅 한 번: 자동 로그인 → 시작프로그램 → 폰 Code 탭에 `home-pc` 가 보이는지
- [ ] 켜는 방법 정하기: 스마트 플러그(+AC BACK) 또는 MC-G500 WoL 메뉴 확인
- [ ] Chrome 원격 데스크톱 설치(PC·폰)
- [ ] Claude Code 가 ChatGPT 계정을 돌려 가며 일을 넘기는 도구(제안)
