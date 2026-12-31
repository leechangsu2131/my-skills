---
name: hitalk-score-sender
description: Send individualized HiTalk messages from HiClass using a Google Sheet roster and a reusable text template. Use when working in HiTalk to send parents or students personalized messages such as score notices, learning-support invitations, counseling follow-ups, participation requests, or other small-batch classroom notices. This skill fits especially well when only a subset of students should receive a message and the wording should be previewed before sending.
metadata:
  category: 학교 행정
  status: 운영
  summary: Google Sheets 명단과 템플릿으로 학생·학부모별 HiTalk 메시지를 작성한다. 미리보기·리허설 후 발송할 수 있다.
---

# HiTalk Individual Sender

Use this skill when the user wants to send a custom HiTalk message to selected students or parents through HiClass.

The existing toolchain in this folder already supports:

- Reading recipients from Google Sheets through `gws`
- Reusing shared service-account credentials from nearby teacher tools when available
- Previewing messages with `--dry-run`
- Safe input rehearsal with `--rehearsal`
- Real sending through Selenium after the user logs into HiTalk
- Reusing long message templates from `.txt` files
- Filling placeholders not only for score fields, but also for arbitrary sheet headers such as `[담임교사]`, `[평가명]`, `[역할명]`
- Filtering recipients by a marker column such as `보충지도=y`

> **점수처럼 학생마다 글이 다른 것은 아래 '한 분께 보내기'(`send_one.py`)를 되풀이한다.** 여러 명 보내기(`hitalk_sender.py`)는 이름 일부만 같아도 방을 누르고 보낸 것을 화면에서 확인하지 않아, 다른 집에 점수가 갈 수 있다 (→ ISSUE-001)

## Prefer This Workflow

1. Confirm the recipient set first.
If the user says "몇몇 학생" or "일부 학생", narrow `config.json` `range` to just those rows, or ask the user to prepare a small dedicated sheet/range.

2. Put long text into a template file.
For long parent messages, prefer a `.txt` template file in this folder over a one-line CLI string.

3. Preview before sending.
Run `python hitalk_sender.py --dry-run` first and inspect `preview.txt`.

4. Rehearse before real delivery.
Run `python hitalk_sender.py --rehearsal` to verify search, chat focus, and input clearing without sending.

5. Send only after the preview wording is approved.

## Main Files

- `hitalk_sender.py`: CLI sender
- `hitalk_sender_gui.py`: GUI wrapper
- `config.json`: sheet/range/message defaults
- `custom_message_template.txt`: basic score-message example
- `learning_guidance_invitation_template.txt`: example for 학습지도 권유/보충프로그램 안내

## Sheet Setup

At minimum, the sheet needs a student name column.

Typical examples:

- Score notice: `번호 | 이름 | 점수`
- Learning-support invitation: `이름 | 담임교사 | 평가명 | 역할명`
- Rich custom message: `이름 | 점수 | 담임교사 | 평가명 | 역할명 | 강조점`

Notes:

- `name_column` should point to the student-name column.
- `score_column` can stay as-is if score exists, but messages can still work even when a row has no score.
- Any additional header can be used directly in the template as `[헤더명]`.
- If you only want some students, set `recipient_filter_column` and optionally `recipient_filter_values`.
- Example: `recipient_filter_column = "보충지도"` and `recipient_filter_values = "y"` sends only rows marked with `y`.
- If `recipient_filter_values` is left blank, any non-empty value in that column is treated as selected.

## Template Placeholders

Built-in placeholders:

- `[학생]`, `{student_name}`, `{name}`
- `[과목]`, `{subject}`
- `[점수]`, `{score}`
- `[코멘트]`, `{comment}`
- Korean particles are auto-resolved for patterns like `[학생]이/가`, `[학생]은/는`, `[학생]는/이는`, `[학생]을/를`, `[학생]과/와`, `[학생]으로/로`

Sheet-header placeholders:

- If the sheet header is `담임교사`, use `[담임교사]` or `{담임교사}`
- If the sheet header is `역할명`, use `[역할명]` or `{역할명}`
- Headers are also exposed as normalized snake_case keys, so `또래 교사 역할` can also be used as `{또래_교사_역할}`

## Recommended Commands

```powershell
python hitalk_sender_gui.py
python hitalk_sender.py --dry-run
python hitalk_sender.py --student 학생A --custom-message "안녕하세요, [학생] 학생 안내입니다." --dry-run
python hitalk_sender.py --roster-file "G:\내 드라이브\my-skills-개인자료\학생명단_연락처.csv" --student 학생A --dry-run
python hitalk_sender.py --message-file learning_guidance_invitation_template.txt --dry-run
python hitalk_sender.py --rehearsal
python hitalk_sender.py
```

## gws Authentication

This skill reads Google Sheets through `gws`, so even read-only preview requires Google authentication.

Recommended setup:

1. Install `gws`
```powershell
npm install -g @googleworkspace/cli
```

2. Create or download a Desktop OAuth client JSON from Google Cloud Console

3. Save it as:
`C:\Users\user\.config\gws\client_secret.json`

4. Run:
```powershell
gws auth login
```

`gws auth setup` is optional convenience automation. It needs `gcloud` installed, so manual `client_secret.json` setup is often simpler on Windows.

## Agent Guidance

When the user provides message text directly:

1. Save it into a descriptive template file in this folder.
2. Keep the user wording unless they ask for a rewrite.
3. Replace only obviously reusable parts with placeholders such as `[학생]`, `[담임교사]`, `[평가명]`.
4. Use dry-run output to show the filled preview before any send step.

When the user asks for score messages, repeat `send_one.py` per student ('점수를 한 분씩 보내는 순서'), not the score-based multi-sender.

When the user asks for 학습지도 권유, 보충프로그램 안내, 상담 안내, 또래교사 역할 안내, or similar parent communication, prefer a custom template file and lean on header placeholders rather than rewriting the automation.

## Safety Checks

- Make sure only one HiTalk tab is open.
- Do not skip `--dry-run`.
- Use `--rehearsal` before real send when selectors or template content changed.
- Keep recipient scope tight when the request mentions only a few students.

## 한 분께 보내기 (`send_one.py`)

한 학생의 학부모에게 글 하나를 보낼 때. 채우고 멈춘 뒤, 받는 분과 글을 선생님이 보고 확인해야 보낸다.

```powershell
python send_one.py fill --student 학생A --body-file 글.txt
python send_one.py send --confirm SEND_HITALK
python send_one.py cancel
```

- 결과는 JSON 한 줄: `filled` · `sent` · `unknown`(보냈는지 확인 못 함) · `cancelled` · `blocked`(`message` 에 까닭).
- 받는 분은 이름이 똑같은 학부모 방이 정확히 하나일 때만. 이름 일부만 같음, 둘 이상, 학생 방뿐, 머리글이 다름이면 보내지 않는다.
- `unknown` 이면 하이톡에서 확인한다. 저절로 다시 보내지 않는다. 같은 글을 다시 보내기로 했을 때만 `fill --again`.
- 기록은 `data_dir("admin-hitalk-sender")/send_one` 에만.
- 여러 분께 차례로 보낼 때: 두 건을 동시에 돌리지 않고 한 분씩 `글↔명단·점수 대조 → fill → 머리글·글 칸 재확인 → send → 대화 1회 표시·화면 사진 저장 → 5초 대기` 순서로 진행한다.
- 도중에 멈추면 `sent_log.jsonl` 과 대화 화면을 먼저 보고 이미 간 분은 건너뛰며, `--again` 없이 이어 간다. 끝나면 검색칸을 비워 두고 `sent` 수와 사진 수를 맞춰 본다.

### 점수를 한 분씩 보내는 순서 (2026-12-31 쑥쑥1, 18분 보냄)

1. 선생님께 한 번에 여쭙는다: 어느 시험, 문구, 뺄 학생. **점수가 낮거나 기준에 못 미쳤다고 빼지 않는다** — 선생님이 빼라고 하신 학생만 빼고 모두 보낸다(선생님 2026-12-31). 뺄지 여쭐 때는 번호만 말고 이름과 까닭을 함께 말씀드린다.
2. 명단의 번호·이름을 다른 명단과 대조하고, 글은 채점표와 명단에서 **프로그램으로** 학생마다 한 파일씩 만든다(줄바꿈 없는 한 줄).
3. 9222 크롬에 로그인된 하이톡 탭 하나. **한 분께 먼저** 보내고 화면 사진으로 받는 분·글·전송을 확인한다.
4. 나머지 인원을 말씀드려 승인받은 뒤 차례로 보낸다(한 분에 30초 안팎). `unknown`·전송 실패·로그인 화면이면 전체를 멈춘다.
5. 끝나면 `sent_log.jsonl` 의 이름·글·점수를 채점표와 다시 맞추고, 사진을 모아 본다.

## 고칠 때

- 한 분께 보내기에는 `click_student` 를 쓰지 않는다 — 이름 일부만 같아도 누른다. `send_one.py` `pick_room` (→ ISSUE-001)
- 방 제목은 `이름 학부모(별명)`, 머리글은 `이름 학부모 (별명)`. 글 칸은 contenteditable DIV (→ ISSUE-001)
- DIV 칸: 값만 바꾸면 '보내기'가 안 켜진다 → `execCommand` 로 한 줄씩 + `insertLineBreak`. 칸의 글은 `document.body.innerText` 에 섞이므로 '보냄' 확인에서 뺀다 (→ ISSUE-001)
- 가짜 화면은 실제 모양(별명·DIV 칸·꺼지는 단추)으로. 늘 `blocked` 면 조건을 느슨하게 하기 전에 실제 글자를 먼저 본다 (→ ISSUE-001)
- `send_one.py` 는 9222를 먼저, `config.json` `remote_port`를 다음으로 찾고 이미 열린 하이톡 탭만 고른다. 잎 `li` 행에서 `span.font-bold.text-text-default` 제목 요소가 하나일 때만 그 요소를 읽는다. 요소가 없거나 여럿이면 제목을 짐작하지 않고, 그 행 어디에든 찾는 이름이 있으면 `unsure` 로 멈춘다. 목록의 마지막 대화 미리보기는 제목으로 쓰지 않는다. 시험은 저장소 맨 위 `tests/` 에도 있다. 고치기 전에 `grep -rl <파일이름> tests skills` 로 찾아 먼저 돌린다. `python -m pytest -q tests/test_send_one.py` . (→ ISSUE-001)
- 가려진 탭에서 `보내기` 단추가 꺼지면 STOMP 연결 상태(`connectionStatus`)나 지연된 갱신을 먼저 의심한다 → `open_screen()` 이 `Emulation.setFocusEmulationEnabled`·`Page.setWebLifecycleState(active)` 로 깨우고(탭을 앞으로 꺼내지 않음), `fill()` 이 단추 켜짐까지 본 뒤 안 켜지면 넣은 글을 되돌린다. React 검색칸은 Selenium `clear()` 로 앞 검색어가 안 비워지므로 `Screen.search()` 에서 Ctrl+A(`"\ue009a"`) → Delete(`"\ue017"`) 로 비우고 입력 뒤 값이 찾는 이름과 똑같은지 확인(다르면 `False` → `no_search`)한다 (→ ISSUE-001)
