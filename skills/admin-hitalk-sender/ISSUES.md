# admin-hitalk-sender 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.
> 새 항목은 해당 절의 맨 위에 추가하고, 해결되면 '🟢 해결됨'으로 옮긴다. 양식은 맨 아래 주석 참고.

## 🔵 진행 중

### ISSUE-001: 하이톡 한 분께 보내기 — 실제 화면에서 확인할 것 (2026-12-29)
- **상태**: 🔵 진행 중 (한 줄 글은 2026-12-31 실제로 17분께 보내 확인. 여러 줄 글·학생 방 제목·전송 실패 표시·화면 밖 방은 아직)
- **증상**: 나이스에서 되돌아온 신청을 회수하며 학부모께 바로 알리고 싶음. 여러 명 보내기의 `click_student` 는 이름이 들어 있기만 하면 누르고, 보낸 것을 화면에서 확인하지 않음
- **원인**: 점수 안내처럼 한꺼번에 보내는 용도로 만든 것
- **해결/조치**: `send_one.py` 가 9222 → 설정 포트 순서로 이미 열린 하이톡 탭을 찾음. `rooms()`·`header()` 는 인자 없이 호출. 새 목록은 잎 `li` 행에서 번호 줄을 건너뛴 첫 줄을 제목으로 쓰며 미리보기의 학생 이름은 제목 후보로 세지 않음. 머리글은 목록 밖의 보이는 방 제목 모양 후보 하나만 쓰고, 없으면 옛 선택자의 첫 줄 글로 돌아감. 9222 attach 의 `SystemExit` 도 잡아 다음 포트를 보고, 하이톡 탭 둘 이상이면 멈춤. 연결 실패를 포트별로 기록하고 attach 표준출력은 버림. 보내기 직전 받는 분·글 확인, 중복 방지·쓰던 글 보존·꺼진 단추 차단 유지. 저장소 맨 위 시험 86개 통과. 실제 화면 발송은 하지 않아 상태는 🔵 진행 중
- **실제 모양(2026-12-29 학교 PC)**: 목록 `이름 학부모(별명)` · 머리글 `이름 학부모 (별명)` · 같은 학생에 별명이 다른 학부모 둘이 있음 · 글 칸 contenteditable DIV(`input` 이벤트만으론 '보내기'가 안 켜지고 `execCommand('insertText')` 로 켜짐) · 같은 짧은 문구가 대화에 이미 있을 수 있음
- **검토에서 나온 것(176, PR #339)**: 첫 판은 textarea·별명 없는 가짜 화면에만 맞아, 실제 모양에서는 늘 `unsure` 였고 보내도 DIV 칸의 글이 함께 세어져 `unknown` 이었음 → 별명을 떼고 판단, 칸의 글은 빼고 셈, 꺼진 단추는 누르기 전에 `blocked`
- **확인 필요(교사 PC)**: ① 학생 방 제목에도 `(별명)` 이 붙는지(`학생` 글자 없이 `이름(별명)` 이면 지금은 늘 멈춤) ② 여러 줄을 `insertLineBreak` 로 넣은 것이 그대로 보내지는지(실제로는 한 줄만 확인됨) ③ 보낸 글이 화면 글에 잡히는지, 전송 실패 표시의 모양 ④ 목록이 화면 밖 방을 안 그리는지 ⑤ 화면이 가려진 채 뒤에서 누르기가 되는지
- **실제 화면 점검(2026-12-30, 9222 크롬, 발송 없이 멈춤)**: `send_one.py fill` 이 `code: "no_chrome"` 으로 막힘(`config.json` `remote_port` 9223 vs 로그인 크롬 9222, 포트 인자 없음). 같은 9222 하이톡 탭(Tailwind 화면)에서 읽기 전용 확인: `.profile-info-wrap`·`.name`·`.chatting-top-wrap`·`.chatting-opponent-info p` **모두 0개**. `ul li` 23개 중 2개는 하위 `li` 를 품은 감싸개, 잎 `li` 첫 줄은 번호(둘째 줄이 `이름 학부모(별명)`). 머리글은 `p.min-w-0.shrink.truncate.font-bold.text-leading-b1.text-text-default`(`이름 학부모 (별명)`). 검색칸 `input[placeholder="이름, #태그 검색"]` 1개, 글 칸 `contenteditable=true` `DIV` 1개(`textarea` 0개), `보내기` 단추 1개(빈칸일 때 `disabled: true`, `aria-disabled: null`). 같은 날 승인받은 한 줄(73자)은 도구 없이 9222 탭에서 `execCommand('insertText')` → 보내기 한 번으로 보냈고, 대화에 시각과 함께 한 번 보이고 칸이 비는 것을 확인함(전송 표시 ③ 은 한 줄 글에서 확인)
- **실제 발송 시도 및 수정(2026-12-31, 9222 크롬)**: 1차 시도는 `send_one.py fill` 이 `{"ok": false, "status": "blocked", "code": "no_tab", "message": "하이톡 크롬 확인 실패 — 9222: 하이톡 탭 핸들을 찾지 못함; 9223: 연결할 수 없음. 로그인된 크롬에서 하이톡 탭 하나를 열어 주세요."}` 로 중단(점검 시점 탭 `visible`, `hasFocus: True`, 검색칸 `placeholder="대화방 검색"`). 원인: ① `ul li` 19개 중 9개는 첫 줄이 숫자 아닌 두 어절이고 둘째 줄이 `이름 학부모(별명)` 이라 줄 위치 짐작이 깨짐 ② `driver.window_handles` 가 `CDwindow-` 접두어 없는 원시 targetId 를 돌려줌. 조치: 제목 요소 `span.font-bold.text-text-default` 하나일 때만 읽고 못 정한 행에 이름이 있으면 `unsure`(`UnknownTitle`), 검색칸은 정확한 문구(`대화방 검색`·`이름, #태그 검색`) 하나만 사용, 탭 핸들은 접두어 유무 모두 허용. 시험: `python -m pytest -q tests/test_send_one.py` 100개 통과(전 86개). 2차 시도(기존 9222 탭, `visibilityState: hidden`, `hasFocus: True`): 읽기 전용 `Screen.rooms()` 결과 행 19개·`학부모` 모양 19개·`UnknownTitle` 0개(`.profile-info-wrap` 0개). `fill` 은 정상 완료(`state.json` 생성, 머리글·글 칸 일치)하고 가려진 탭에서도 CDP 화면 사진 저장 성공. 그러나 `send --confirm SEND_HITALK` 은 `{"ok": false, "status": "blocked", "code": "button_off", "message": "'보내기' 단추가 꺼져 있어 보내지 않았습니다. 하이톡의 글 쓰는 칸을 확인해 주세요."}` 로 막힘(`sent_log.jsonl` 에 `sending`→`aborted` 기록). 글 칸(`DIV[contenteditable="true"]`)에 글은 다 들어갔으나(`onInput`·`onKeyDown`·`onPaste` 핸들러) `보내기` 단추 React `disabled` 가 `true` 로 남음. 실제 발송·`sent` 판정·전송 실패 표시는 미확인
- **검색칸 React 비우기 수정·16분 순차 발송(2026-12-31 15시, 9222 크롬)**: `Screen.search()` 의 `box.clear()` 가 React 검색칸의 앞 이름을 비우지 못하는 문제를 `hitalk_sender.py` `clear_search` 와 같은 Ctrl+A(`"\ue009a"`) → Delete(`"\ue017"`) 로 바꾸고, 입력 뒤 칸의 값이 찾는 이름과 정확히 같을 때만 진행(다르면 `False` → `no_search`)하도록 수정. 시험: `%LOCALAPPDATA%\Programs\Python\Python311\python.exe -m pytest -q tests/test_send_one.py` **110개 통과**(기존 107 + 새 3, 기존 검색칸 가짜 요소는 `placeholder`·`value` 구분 및 `clear()` 무동작 `SearchInput` 으로 보강). 실제 발송(승인된 16분, 앞 검색어가 남아 있던 상태부터 순차 진행): **16분 중 16분 `sent`**(막힘·재시도·`unknown` 0건, 건당 글 파일↔명단·점수 대조 → `fill` → 머리글·글 칸 재확인 → `send` → 대화 1회 표시·실패 표시 없음·화면 사진 저장 → 5초 대기, 완료 후 검색칸 비움 확인). `sent_log.jsonl` `sent` 수와 화면 사진 수 일치(이전 1건 포함 전체 17건). 확인 필요 ①·②·전송 실패 표시·④ 는 아직 미확인
- **가려진 탭 원인 확인·수정·첫 실제 발송(2026-12-31 14시, 9222 크롬)**: 진단 결과 입력 컴포넌트(`lg`)의 `보내기` 단추는 `disabled: !Ge`(`Ge = (!R || !!q) && !b && !ae`)이며, `b` 는 상위 `Sg` 의 STOMP 연결 상태 `Ns.connectionStatus !== "connected"` 다. 14:04 점검 시점에는 `Emulation.setFocusEmulationEnabled` 를 켜기 전부터 `visibilityState: hidden` 인 채 단추가 이미 켜져(`disabled: false`) 있었고, 같은 방에서 지우고 `INSERT_JS`(`execCommand('insertText')`)로 다시 넣어도 CDP·Selenium 모두 `isTrusted: true` `input` 이벤트가 발생해 0.2초 내 단추가 켜졌다. 따라서 13:58:50~13:59:01 의 `button_off` 는 `execCommand` 미전달이 아니라 가려진 탭에서 `stomp` 연결 상태(`connectionStatus`)가 일시적으로 `"connected"` 가 아니었거나 상태 반영이 지연된 것으로 짐작된다(당시 `connectionStatus` 값은 미기록). 조치: ① `open_screen()` 의 `wake_tab()` 에서 `Emulation.setFocusEmulationEnabled({enabled: true})` 와 `Page.setWebLifecycleState({state: "active"})` 를 호출(앞으로 꺼내지 않음, 각 호출은 `suppress(Exception)`) ② `fill()` 에서 글을 넣은 뒤 `WAIT_HEADER` 안에 `screen.send_control()` 이 켜지는지 확인(`button_off` 만 재시도)하고, 안 켜지면 같은 방·우리 글일 때만 칸을 비우고 `state.json` 을 지운 뒤 `Blocked` 를 올려 `filled` 라고 하지 않게 수정. 별도 관찰: 검색칸에 앞 검색어가 남아 있을 때 Selenium `box.clear()` 가 React 입력값을 비우지 못해 `code: "none"` 으로 막힘(이번에는 탭 내부에서 `select()`+`execCommand('delete')` 로 비운 뒤 진행, `Screen.search()` 는 범위 밖이라 그대로 둠). 시험: `python -m pytest -q tests/test_send_one.py` **107개 통과**(기존 100 + 새 7, 기존 기대값 변경 없음). 실제 발송(승인된 1건, 가려진 탭): `fill` → `ok: true, status: "filled"`, `send --confirm SEND_HITALK` → `ok: true, status: "sent"`(`sent_log.jsonl`: `sending`→`sent`). 화면 확인: 대화에 글이 시각(`14:08`)·안읽음(`1`)과 함께 1번 보임(목록 미리보기 포함 전체 2번), 실패 표시 없음, 글 칸 비어 있음(단추 꺼짐), CDP 화면 사진 저장 완료. 확인 필요 ⑤(가려진 채 보내기)는 한 줄 글에서 확인됨(①·②·전송 실패 표시·④ 는 미확인)
- **가짜 화면 확인(2026-12-30)**: `python -m pytest -q tests/test_send_one.py` — 86 passed. 원래 73개와 새 13개(별명 없는 방 머리글은 총괄 검토에서 더함)를 저장소 맨 위 파일 하나에 합침. 처음에는 `rooms(name)`·`header(room)` 호출 때문에 원래 시험 61개가 실패했고 크롬 안내 글 기대값 1개가 달랐음. 인자 없는 호출을 복구하고 기존 크롬 안내 글은 보존했으므로 원래 시험 기대값 변경 없음. 미리보기에 이름이 있는 자기 방은 `sent`, 다른 집 방 미리보기는 선택·차단에 영향 없음, 번호 없는 행, 9222 attach `SystemExit` 후 9223, 9222 탭 둘에서 중단, 9222 탭 없음 후 9223, 양쪽 탭 없음, attach 출력과 JSON 한 줄을 확인. origin/main `send_one.py` 로 되돌려 돌린 결과 10 failed, 75 passed. 실제 하이톡 연결·발송은 확인하지 않음
- **종류**: 엉뚱한 대상에 보내기 막기
- **관련 파일**: `send_one.py`, `tests/test_send_one.py`
- → 노하우: SKILL.md '고칠 때'

## 📌 백로그

_없음_

## 🟢 해결됨

_없음_

<!--
항목 양식 (복사해서 사용)

### ISSUE-001: 한 줄 제목 (YYYY-MM-DD)
- **상태**: 🔵 진행 중 | 📌 백로그 | 🟢 해결 (YYYY-MM-DD)
- **증상**: 무엇이 어떻게 안 됐나 (오류 메시지 그대로)
- **원인**: 확인된 원인
- **해결/조치**: 무엇을 바꿨나, 재발 방지
- **관련 파일**: `script.py`, 커밋 해시
-->
