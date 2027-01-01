---
name: admin-gbetalk
description: Archive received GBTalk notes to local Markdown with resumable checkpoints, save a note the teacher is reading to the school-todo-kakao 일정DB with one hotkey (quick_save.py), wait for a colleague's "done" reply to a note the teacher sent and hand the follow-up to Claude Code after one click (reply_watch.py), send a note with attachments to a colleague (send_note.py - fill, check the picture, then send), read / save files from / post to a GBTalk chat room (chat_room.py), and send SMS through the GBTalk web SMS page (msg.gbe.kr) with an explicit confirmation. Use when collecting notes from the GBTalk Message Manager, when the user wants to keep a specific note as a to-do/schedule, when the user says they sent a note and something should happen once the other person replies ("했다고 연락오면 해줘"), when the user asks to send a note (쪽지 보내줘, 제출해줘) or to read, save files from, or post to a chat room (대화방, 3학년 대화), or when the user asks to send a text message (문자) to parents/teachers. Notes, chat posts and SMS go out only when the user asked for that sending.
metadata:
  category: 학교 행정
  status: 운영
  summary: 지비톡(경북교육청 업무 메신저)에서 받은 쪽지를 날짜·발신자와 함께 로컬 Markdown으로 보관·요약하고, 보고 있는 쪽지를 단축키 하나로 카톡 아침 알림 일정DB에 한 줄로 남기며(quick_save.py), 보낸 쪽지에 "했어요" 회신이 오면 알려 주고 확인 한 번으로 다음 일을 Claude Code 에 맡기며(reply_watch.py), 지비톡 문자(SMS) 창을 9222 Chrome에서 열어 문자를 채우고 확인 후 발송한다. 첨부 있는 쪽지 보내기(send_note.py)와 대화방 읽기·받은 파일 저장·올리기(chat_room.py)도 마우스를 안 뺏고 하며, 채운 화면을 확인한 뒤에만 보낸다.
---

## 쪽지 빠른 저장 — `quick_save.py` (보다가 "이건 남겨야지" 할 때)

지비톡 쪽지를 읽다가 남길 것만 그 자리에서 일정DB(school-todo-kakao 의 카톡 아침 알림 시트)에 넣는다. 몰아서 정리하지 않는다.

1. 켜 두기: **수업 비서(`실행_수업비서.bat`)를 켜거나, NEIS 확장(teacherlesson-from-neis)이 깔린 Chrome 을 켜면 함께 켜진다**(교사 요청). Chrome 쪽은 PC 마다 한 번 `python quick_save.py --register-native-host`(빼기 `--unregister-native-host`). 어느 쪽이 먼저 켜도 하나만 돈다. 따로 켜려면 `pythonw quick_save.py`(처음엔 `python` 으로 켜서 오류를 본다), 윈도우 켤 때 자동으로는 `--install-startup`. 끄기: `--stop`.
2. 지비톡 **받은 쪽지읽기** 창이나 **쪽지관리함**에서 쪽지를 보다가 **Ctrl+Alt+J** → 확인 창에 `날짜 / 구분 / 내용` 이 채워짐(Gemini 가 1초쯤에 한 줄로 줄임) → 고칠 곳만 고치고 **Enter**(저장) / **Esc**(취소).
3. 일정DB 에 `출처=지비톡`, `대상=전체`, 상태 빈칸으로 들어가 다음 아침 카톡부터 나온다. 같은 키(날짜+내용 앞 10글자)가 있으면 넣지 않는다.
4. 지비톡 창이 앞에 없으면 **클립보드 글**을 쓴다 — 공문·메일도 복사해 두고 같은 단축키.

- 시험: `python quick_save.py --once --dry-run` (복사해 둔 글로 창만, 시트에 안 씀 → `data_dir()/quick_save/dry-run.jsonl`).
- 기록: 저장한 줄과 원문은 `data_dir()/quick_save/saved.jsonl`, 시트에 못 쓴 줄은 `pending.jsonl` 에 모였다가 다음 저장 때 함께 들어간다. 단계·오류는 `events.log`.
- 설정(중앙 .env, 모두 선택): `ADMIN_GBETALK__QUICK_SAVE_HOTKEY`(기본 `ctrl+alt+j`), `ADMIN_GBETALK__QUICK_SAVE_MODEL`(기본 `gemini-flash-lite-latest`), `ADMIN_GBETALK__QUICK_SAVE_AI=off`(쪽지 본문을 Gemini 로 보내지 않고 간단 규칙으로만 채움). 시트는 school-todo-kakao 와 같은 `DB_SHEET_ID`·`GOOGLE_SERVICE_ACCOUNT_FILE`.

## 회신 기다리기 — `reply_watch.py` ("했다고 연락 오면 해 줘")

선생님이 지비톡 쪽지를 보낸 뒤 "했다고 연락 오면 이어서 해 줘" 할 때. 쪽지 보내기는 이 도구가 하지 않는다(선생님이 보내거나 `send_note.py`).

1. 등록: `python reply_watch.py add --to <이름> --task "<답이 오면 Claude 가 할 일>"` (보낸 글을 알면 `--sent "<보낸 쪽지 글 일부>"` — 가장 확실). 등록하면 감시가 뒤에서 켜지고, 기다릴 것이 다 끝나면(기본 3일, `--days`) 저절로 꺼진다. 수업 비서 bat 이 `run --if-watches` 로 다시 켠다(PC 를 껐다 켜도 이어짐).
2. 감시: 5초마다 '받은 쪽지읽기'·'쪽지관리함' 창의 본문을 **읽기만** 한다(키 입력 없음). 회신이면 본문 아래 '원본메시지'에 보낸 글이 붙어 `--sent` 와 맞춰 보고, 창이 보이면 머리글을 윈도우 OCR 로 읽어 `--to` 와 맞춘다. 등록할 때 열려 있던 쪽지는 건너뛴다.
3. 답에 '했·완료·입력·넣었·마쳤·끝·됐·되었·처리'(`--done` 으로 바꿈)가 있으면 오른쪽에 확인 창: **맡기기(Enter)** / 나중에 / 이 쪽지 아님. 그런 말이 없으면 "회신 왔어요" 알림만 하고 계속 기다린다.
4. 맡기기 = 할 일과 쪽지 원문(회신이면 선생님이 보낸 글까지)을 지시 파일(`runs/`)로 쓰고 **등록한 Claude 대화창이 이어서 한다**(Claude 안에서 `add` 하면 기본 `--hand session`). 그래서 **Claude 는 등록한 뒤 바로 Monitor 로 `events.log` 를 지켜본다**(`add` 가 경로를 출력, '답 찾음'·'맡김(대화창)' 줄) — 그 줄이 오면 지시 파일을 읽고 이어서, 끝나면 `close <번호>`. 대화창이 닫혀 있었으면 선생님이 "지비톡 회신 이어서" → `list` 의 '대화창에 넘김' 줄부터. 나이스 저장처럼 바깥에 영향을 주는 일은 평소처럼 먼저 묻는다. `--hand terminal` 은 새 터미널 Claude(맥락 없음·터미널 첫 설정 필요), `--cmd` 는 명령 실행.

- 확인: `list`(기다리는 것·감시 켜짐·넘겨받고 안 끝낸 것), `close <번호>`, `scan`(지금 열린 쪽지 창을 읽고 판단만 출력), `act <번호>`('나중에' 한 것 맡기기), `cancel <번호>`, `stop`.
- 기록: `data_dir()/reply_watch/` — `watches.json`, `events.log`(단계), `matches.jsonl`(찾은 회신 원문), `runs/`(Claude 에게 건넨 지시 파일).

## 쪽지 보내기 — `send_note.py`

채우기와 보내기가 나뉘어 있다. 마우스·키보드·클립보드를 쓰지 않아 선생님이 다른 일을 하는 중에도 된다(지비톡 메인 창은 켜져 있어야 함).

1. 받는 사람 정하기: 받은 쪽지·업무분장표·비상연락망에서 이름과 학교를 확인한다("2-3으로 제출" = 2학년 3반 담임).
2. `python send_note.py fill --to <이름> --school <학교> --body-file 글.txt [--attach 파일 ...]` → 채우고 멈춤. `data_dir()/send_note/before_send.png` 를 **눈으로 보고** 받는 사람(학교까지)·글·첨부를 확인한다. "학교 이름이 흐리게 읽혔습니다"가 나오면 특히.
3. 선생님이 보내라고 한 것이면 `python send_note.py send --confirm SEND_NOTE`. 그 사이 글·받는 사람이 바뀌었으면 멈춘다. 보낸 뒤 '보낸쪽지' 맨 위를 읽어 확인한다(`after_send.png`). 안 보낼 거면 `cancel`.

- 여러 명은 `--to` 를 여러 번(같은 학교). `.env` 에 `ADMIN_GBETALK__SCHOOL` 을 넣으면 `--school` 을 안 써도 된다.
- 기록: `data_dir()/send_note/sent_log.jsonl`(글·파일 경로 — 이 PC 에만).

## 대화방 — `chat_room.py`

그 대화방 창이 열려 있어야 한다(가려져도 됨, 최소화는 안 됨). `--room` 은 창 제목 `[ ]` 안 방 이름의 일부(예: `3학년`).

- 읽기: `python chat_room.py read --room 3학년 [--pages 6]` → 최근 대화를 이어 붙인 그림 `data_dir()/send_note/chat_NN.png`. 대화 글은 그림이라 글자로 안 나온다 → Claude 가 그림을 본다.
- 받은 파일 저장: `python chat_room.py save --room 3학년 [--pages 1]` → 아직 [저장] 안 한 파일을 모두 `문서\GBee TALK\Talk 받은 파일` 에.
- 올리기: `python chat_room.py post --room 3학년 --body-file 글.txt [--attach 파일 ...]` → 방·참여자·글만 보여 주고 멈춤. `--confirm SEND_CHAT` 을 붙이면 파일 → 글 순서로 올리고 `after_chat.png` 를 남긴다. **참여자가 모두 봐도 되는 내용인지** 먼저 본다. 글·파일 전송 뒤 오류가 나면 이미 올라갔을 수 있으므로 다시 실행하지 말고 대화방과 `sent_log.jsonl`을 확인한다.
- 여럿이 함께 만든 자료는 대화방에 최종본을 올려 확인을 받은 뒤 쪽지로 제출한다.

## 문자(SMS) 보내기 — `gbetalk_sms.py`

쪽지 보관과 별개 기능. 문자는 **실제로 바깥에 나가는 동작**이라 기본은 [전송] 직전에 멈추고, `--confirm SEND_SMS`일 때만 보낸다.

1. 처음 한 번(또는 "토큰 만료" 메시지가 나올 때): `python gbetalk_sms.py capture` 실행 후 사용자가 지비톡 퀵메뉴 **[문자]**를 누른다. 지비톡은 평소 Chrome을 `https://msg.gbe.kr/ssa/<토큰>`으로 여는데, 이 주소를 잡아 `data_dir()/sms/sms_url.txt`에 저장한다(토큰은 저장소·출력에 남기지 않음). 같은 주소를 9222 Chrome에서 열면 로그인된 문자 창이 뜬다(2026-11-23 확인).
2. `python gbetalk_sms.py send --to 010...,010... --text "내용" [--from 발신번호]` → 내용·발신번호·받는 번호를 채우고 화면을 `data_dir()/sms/sms_before_send.png`로 저장한 뒤 멈춘다. 사용자에게 받는 사람 수·발신번호·내용을 보여 주고 확인받는다.
3. 확인 후 같은 명령에 `--confirm SEND_SMS` → [전송], "문자 전송 완료!!" 확인, `sent_log.jsonl` 기록.

- 화면 구조: 내용 `#message`, 발신번호 `select#sndNumber`, 받는 번호 직접입력 `#quickAddr` + `setQuickAddrToRcvList()`, 받는 사람 목록 `#rcvList .chkItem`, 전송 `#btnRegistMessage`(→ `transactionBeforeRegistMessage` → `registMessage`, 결과 `#progressbar-label`).
- 140byte가 넘으면 LMS로 자동 전환된다. 링크(URL)는 스미싱 예방을 위해 넣지 않는 것이 안내 사항이다.
- 받는 번호는 학부모·교직원 개인정보다. 명단은 `data_dir()`에만 두고 저장소·커밋 메시지에 쓰지 않는다.

# GBTalk note archive

Use this skill to collect received notes from the GBTalk **쪽지관리함** into local monthly Markdown. The archive is local; this workflow does not send, forward, or reply to messages.

## Collection workflow

1. Read `ISSUES.md` for the current archive boundary, read relevant entries in [references/troubleshooting.md](references/troubleshooting.md) for known failures, and read [references/keyboard-macro-methodology.md](references/keyboard-macro-methodology.md) for the reusable procedure before any UI capture or resume. Use the running GBTalk main window and open **쪽지 → 쪽지관리함**. Do not choose among same-titled individual `받은 쪽지읽기` windows.
2. Use the Computer Use skill for all Windows app interactions. Select the unique `쪽지관리함` window from the current app inventory, then explicitly select **받은쪽지함** in the left navigation and verify the header says **쪽지함 받은쪽지함**. The generic **쪽지함** list can contain sent as well as received notes.
3. For a fresh pass, focus the selected row under `UltariList` and use `Home` to select the newest row. Before `Home` or `↓`, verify both that focus is on a row beneath `UltariList` and that the screenshot's highlighted row/header/body agree with the UIA row/body. A focused UIA element alone is not enough when the screen disagrees. During discovery, follow the separate one-key probe procedure in `references/keyboard-macro-methodology.md`; do not test a new route inside a capture batch. Refresh the state after every move and wait until the row and body agree; a first response was stale once. Do not assume a selection survived search, tab closure, or other view changes.
4. Read received date and sender from the selected row/header. Do not infer received time from a forwarded message header inside the body; those timestamps can differ. Prefer an exact UIA header value; if the UIA tree does not expose the date, read the visible header with OCR after confirming the selected row/body pair is stable. Do not open another message window or move the selection just to get the date. Read the full body from its UIA value when available. Otherwise click the body edit control identified in the latest tree, verify that it has focus, then use `Ctrl+A`, `Ctrl+C` and compare the clipboard to the UIA body. To restore list focus, use only a route already observed to work in the current window state. Do not click a UIA row index merely because it was returned: a recent index-10 click selected a different visible row. After any focus action, refresh and compare the highlighted row, header, body, and UIA values before sending a navigation key.
5. Keep the loop non-destructive: never send `Delete`, `Enter`, or `Space` to an uncertain focus. `Tab` from the body reached its scrollbar and then the **삭제** button in a test; do not send a fixed Tab sequence. `capture_macro.mjs` may click a list element during preflight when focus is missing. Invoke it only after the current selected row and screen/UIA state agree and the focus-recovery route has been verified; a successful click return does not prove it selected the intended row. A repeated adjacent row/body pair is ambiguous, so stop and inspect rather than silently skipping or duplicating it. Non-adjacent identical bodies are retained as separate notes.
6. For fast raw staging, use `scripts/capture_macro.mjs` with the Computer Use `sky` client. It fingerprints the selected row and body and writes synced JSONL/checkpoint data in batches of at most 30. `Home`/`↓` are the primary navigation; it reads the body through UIA and reads the date from UIA when available, using OCR only when the date is not exposed. A move is valid only when both fingerprints change together and the same pair is observed again. If the selected row is exactly `취소된 메시지입니다.`, use that placeholder rather than a stale preview value. If its pair matches multiple baseline messages, only `captureOlderThanKnown`'s `confirmedDistinctCandidate` may allow it through after visible date/sender, every baseline match, and the adjacent saved cursor are verified; that confirmation is persisted and checked again during resume. It does not save screenshots or message attachments. New raw rows include `received_date` only; sender/title still require review, so do not pass them to `archive-batch` until metadata has been reconciled. For final monthly storage, map `received_date` and `title` in a CSV and use `scripts/build_archive_input.py` to validate the raw rows and create the Markdown archive; `gbtalk_summary.py archive-batch` expects timestamped `received_at` values.
7. Inspect each 30-note batch before starting the next: confirm sequential JSONL rows, body hashes, checkpoint prefix hash, and no adjacent row-fingerprint repeats. On restart, validate the saved prefix and inspect `next_row` and `replay_cursor` separately. A `paused-ui-sync-error` with a saved `replay_cursor` may have advanced the live selection after that cursor; do not assume the helper will safely rescan from `Home`. Continue only when the live screen/UIA pair matches the recorded cursor or a documented recovery path. If they disagree, stop UI input and record the state in `ISSUES.md` and the methodology reference before changing the recovery code. If the user needs the computer or stops UI input, continue independent offline work from the existing raw files and recorded screenshots; do not repeat verified capture rows. A two-minute unattended run remains a speed target, not a promise. Computer Use input brings the manager to the foreground, so background use is not guaranteed.
8. For an offline capture whose row metadata has already been checked in a CSV, use `scripts/build_archive_input.py <raw.jsonl> <metadata.csv> <verified.jsonl> --month YYYY-MM`. The CSV needs sequence and title; it may also provide `received_date` (date only) or `received_at` (timestamp). If both date columns are absent or a row's date is blank, the builder uses that raw row's existing `received_date`/`received_at`. It verifies a contiguous metadata prefix, each raw body hash, selected-month membership, and newest-to-oldest order. Other months in the same mapped range are filtered out after the full date order is checked. `--markdown-output <new-file.md>` can render a standalone archive and refuses to overwrite an existing Markdown file. Add `--range-manifest <file.json>` to record the verified range's newest and oldest date, sender, body preview, fingerprints, and JSONL hash. Keep a received-only snapshot separate when an older monthly archive's source scope or message bodies do not match; do not feed the entire capture into append-only `archive-batch` in that case.
9. For new mail after a trusted inbox capture, use `captureNewUntilKnown` from `scripts/capture_macro.mjs` with the trusted raw, verified JSONL, and range manifest plus a separate output folder. It starts at `Home`, saves at most 30 new rows, and stops before an exact row-plus-body fingerprint match from the baseline. Treat that match as a boundary candidate: compare the selected row's visible date/sender with the range metadata before declaring completion, since an identical message can recur. A row-only or body-only match is ambiguous and stops without saving that item. Continue only from `paused-batch-complete`; do not call the capture complete until status is `paused-existing-boundary` and the candidate metadata matches. Use a fresh output folder for a later incremental run after a boundary has already been reached.
10. To backfill before a saved range, use `captureOlderThanKnown` with the same pinned raw/verified/manifest trio and a separate output folder. The first run only locates `manifest.oldest` and returns `paused-oldest-anchor-candidate`; it writes no bodies. Compare the visible date and sender with the manifest, then rerun with `confirmedAnchor: { received_at, sender }`. If the current selection still matches the saved candidate's row/body fingerprints, continue there without scanning `Home` again; otherwise rescan and verify the anchor. For later batches, resume directly when the current selection matches the checkpoint's unique `next_row`; otherwise re-find the anchor and revalidate the saved prefix. It captures older rows in batches of at most 30 and skips unique row/body pairs already present in the raw baseline after the verified anchor. If the helper returns `paused-anchor-not-found`, check the saved count and the actual list end; do not repeat the same Home scan with a higher row limit unless the app's older-page/load-more route has been verified. Only `paused-oldest-reached` means the list end was reached. Ambiguous, missing, reordered, or baseline-overlap states stop for review.
11. After matching metadata, use `build_archive_input.py ... --prepend-to <received-only-monthly.md>` for newer entries or `--append-to <received-only-monthly.md>` for older entries. Both require strict date separation from the existing archive (same-day date-only entries cannot be ordered) and reject exact duplicates; they replace the archive atomically after validation. The builder can select a month from a range spanning several months, so make a separate verified output and merge for each month. Do not use these merge modes on an archive that mixes sent and received notes.
12. To fill dates in an existing raw capture, keep the raw JSONL read-only. Use `scripts/apply_date_backfill.py <raw.jsonl> <new-dated.jsonl>` with every applicable `--verified-metadata <metadata.jsonl>` and `--date-map <map.json>`. It validates source-file hashes, row/body fingerprints, date formats, conflicts, and complete coverage; it refuses an incomplete result and never overwrites an existing output. Keep the dated copy and its maps together. `out/date-completeness-audit-20261027.json` records the before/after counts for the 2026-10-27 backfill.
13. To add sender metadata, keep existing raw JSONL read-only and use `scripts/apply_sender_backfill.py <source.jsonl> <new-output.jsonl> --verified-metadata <metadata.jsonl> [--manual-map <map.json>]`. It joins by row hash, body hash, and message date, rejects conflicts or ambiguous matches, and marks unresolved rows `sender_capture_status: missing`. Bind manual rows to the source file SHA-256 plus sequence/date/row/body fingerprints and a visible-review status. Live capture functions require a `senderReader`; build it with `createVerifiedSenderReader(records)` from manually reviewed, fingerprint-bound entries. Treat Korean OCR as an unverified candidate: compare it with the visible sender header/list label before saving. If the selected message or search-return screen is inconsistent, stop and reobserve; never infer sender from quoted body text. See [`references/troubleshooting.md`](references/troubleshooting.md), [`references/keyboard-macro-methodology.md`](references/keyboard-macro-methodology.md), and `out/sender-backfill-20261028/sender-completeness-audit.json`.
14. To create date-partitioned sender status copies for August–October, run `scripts/build_sender_month_slices.py <october-sender-jsonl> <older-sender-jsonl> <new-output-dir> [--new-october-jsonl <live-capture.jsonl>]`. The builder verifies each body's SHA-256, required date/row fingerprints, source-local sequences, and cross-source duplicate fingerprints. It preserves sender evidence, sets missing senders to `null`/`missing`, and writes one JSONL per month plus source/output hashes and sender counts in `sender-month-slices-audit.json`. It refuses to overwrite an existing output directory. The optional live capture is ordered first within each date; because these inputs contain dates but not message times, do not claim exact time order for messages on the same date.
15. To render those verified month slices as user-readable Markdown, run `scripts/render_sender_month_markdown.py <month-slice-dir> <destination-dir>`. It validates each source hash, date, row/body fingerprint, sender count, and date order before writing `YYYY-MM.md` plus an index. Missing sender values remain explicitly marked. It refuses to overwrite any target Markdown file.

16. If the Computer Use `sky` client is unavailable, `scripts/capture_pywinauto.py` (run on the Windows PC) reads the selected row's body from UIA `RICHEDIT50W` id 1022 and sends only `Down`, saving a window screenshot per row. The list rows and header are not exposed through pywinauto, so read sender/date/time from those screenshots into a `metadata.csv` before building `raw-bodies.jsonl`. Pass newer verified live captures to `build_sender_month_slices.py --newer-live-jsonl` (newest first).

See `README.md` for commands and archive behavior, and `ISSUES.md` for current verification results and the next implementation steps.

The workflow has fragile app-specific focus and recovery behavior. Before each UI capture or resume, check the matching issue in [references/troubleshooting.md](references/troubleshooting.md) and read [references/keyboard-macro-methodology.md](references/keyboard-macro-methodology.md). When an observed failure changes the safe procedure, update the troubleshooting record and `ISSUES.md`, then reconcile the reusable procedure here so later runs do not repeat a known-bad action.

## Durable failure-learning record

When an observed failure changes the safe procedure, document both what happened and how it was recovered. In references/troubleshooting.md, capture the symptom, attempted action, observed result, confirmed cause (or explicitly unknown cause), recovery, evidence level, reusable rule, current output state, and remaining limitation. Update ISSUES.md with the current checkpoint and next safe action; update this methodology with the reusable procedure. Keep hypotheses separate from observations and never describe a manual visual comparison as a hash verification.

## 고칠 때

- 지비톡 단추는 창에 메시지만 보내도 눌린다: `Button` 칸은 `BM_CLICK`, 그림으로 그린 칸(탭·목록·연필)은 `WM_MOUSEMOVE` 뒤 **0.1초 쉬고** 누름·뗌. 안 쉬면 안 먹는다(→ NOTE-SEND-001).
- 연필 단추 `쪽지쓰기` 는 메인 창의 자식이 아니라 따로 떠 있는 창, 새 쪽지 창 제목은 `쪽지 쓰기`(띄어쓰기 다름)(→ NOTE-SEND-001).
- 칸 번호: 쪽지 창 본문 1022 · 사용자 추가 1005 · 파일첨부 1014 · 전송 1020 · 취소 1021 / 사용자 추가 창 검색 1005 · 확인 1001 · 취소 1002 / 대화방 입력 1356 · 파일 전송 1002 · 전송 1004 / 파일 창 이름 1148(→ NOTE-SEND-001).
- 받는 사람 검색 결과는 그림이라 OCR 로 고른다. '화천초등학교'를 '화전초들학교'로 읽은 적 있음 → 비슷하면 후보로 보되, '초등학교'는 어느 학교나 같으니 **앞의 고유한 이름만** 비교한다(→ NOTE-SEND-001).
- 같은 이름이 여러 학교에 있으면 `fill` 이 '하나로 못 정함' 으로 멈추고, 읽은 줄에 직함(교사(보건) 등)이 함께 나온다. `failed.png` 는 검색 창이 아니라 쪽지 창 그림이라 후보가 안 보인다(→ ISSUES 백로그).
- 도교육청·지원청 사람은 검색 결과에 기관이 아니라 **부서**(예: `유초등교육과`)가 뜬다 → `--school` 에 부서 이름을 준다. `경상북도교육청` 으로는 못 찾고 멈춘다(2026-12-24).
- 대화방 입력 칸의 '대화를 입력해주세요' 는 진짜 글로 들어 있다 → `WM_SETFOCUS` 를 주면 사라지고 `WM_KILLFOCUS` 면 돌아온다(→ NOTE-SEND-001).
- 내가 올린 파일도 원본을 고치면 대화방에 [저장] 이 다시 생긴다 → 받은 파일은 왼쪽 것만 누른다(→ NOTE-SEND-001).
- 대화방 글은 UIA 로 안 읽힌다. 휠 메시지로 굴리며 `PrintWindow` 로 찍어 겹치는 줄을 맞춰 이어 붙인다(→ NOTE-SEND-001).
- 빠른 저장이 "안 된다" → 먼저 켜져 있는지(`data_dir()/quick_save/running.pid`), 그다음 `events.log`(단축키·창·Enter·저장 결과·오류가 한 줄씩). `saved.jsonl` 이 없고 `저장 누름` 줄도 없으면 Enter 가 창에 안 들어간 것(→ ISSUE-QS1).
- 빠른 저장은 지비톡 창에 **키를 하나도 보내지 않는다** — 본문은 앞 창(`@Messenger…` 클래스)의 `RICHEDIT50W` id 1022 를 UIA 값으로 읽기만(0.4초). 보낸 사람·날짜는 그림으로 그려져 UIA 로 안 읽힌다(→ ISSUE-QS1).
- 확인 창이 앞으로 못 오면 Enter 가 지비톡으로 간다 → `AttachThreadInput` 으로 앞으로 가져오고, 실패하면 "이 창을 한 번 클릭" 안내. Alt 누르기 요령 금지(→ ISSUE-QS1).
- Gemini 모델은 가벼운 것: `gemini-3.8-flash` 는 한 줄 요약에 30초, `gemini-flash-lite-latest` 1초. 공용 `GEMINI_MODEL` 은 따르지 않는다(→ ISSUE-QS1).
- 상시 도구는 만든 뒤 **켜서 단축키가 잡혔는지까지 확인하고** 넘긴다. 켜는 곳은 수업 비서 `실행_수업비서.bat`(시작 프로그램보다 교사 선호), 여러 번 켜져도 `--if-not-running` 이라 하나만(→ ISSUE-QS1).
- bat·`start` 줄 시험은 Git Bash 의 `cmd.exe //c "start ..."` 로 하지 않는다 — 따옴표가 깨져 교사 화면에 "'\\'을(를) 찾을 수 없습니다" 오류 창. 시험용 bat 파일을 만들어 PowerShell 에서 `cmd /c 파일.bat`(→ ISSUE-QS1).
- Chrome 확장과 함께 켜기 = 네이티브 메시징: 레지스트리 `HKCU\Software\Google\Chrome\NativeMessagingHosts\kr.myskills.gbetalk_quicksave` → `data_dir()/quick_save/native-host.json` → `quick_save_host.bat`. `--native-host` 에서는 **표준 출력이 Chrome 통로**라 print·경고가 새면 연결이 깨진다(시작할 때 stdout 을 stderr 로 돌림). 입구는 빠른 저장을 분리해서 띄우고 자신은 연결만 쥔다(→ ISSUE-QS1).
- 입구 시험은 Chrome 과 같은 명령 `cmd.exe /d /s /c ""<bat>" chrome-extension://<id>/ --parent-window=0"` + 파이프로. "켜져 있나" 확인에 `OpenMutexW` 를 쓰면 **반드시 `CloseHandle`** — 안 닫으면 껐는데도 켜진 것으로 보여 입구가 안 켜 준다(→ ISSUE-QS1).
- AI 가 준 날짜의 **연도는 믿지 않는다** — "12월 23일" 을 2023 으로 준 적 있음. 지났거나 연도가 ±1 밖이면 월·일만 살려 `resolve_year`(→ ISSUE-QS1).
- Chrome 이 띄운 입구는 Chrome 이 물려받은 PATH 의 아무 파이썬으로 돈다(교사 PC 9222 크롬은 다른 저장소 .venv). 빠른 저장은 등록된 PATH 에서 부품이 불러와지는 pythonw 로 띄운다 — 바꿀 땐 그 venv-PATH 로 흉내 시험(→ ISSUE-QS1).
- Ctrl+Alt+S 는 교사 PC 에서 이미 다른 프로그램이 쓴다. 단축키를 바꿀 땐 `RegisterHotKey` 로 비었는지 먼저 확인(→ ISSUE-QS1).
- 회신 감시는 **받는 쪽 창만 본다** — 지비톡이 새 쪽지를 '받은 쪽지읽기' 창으로 띄우는 설정이라 된다(교사 PC `Client.ini` `DO_NOT_USE_MESSAGE_ALERT=Y`). 쪽지가 창으로 안 뜨면 못 본다(→ ISSUE-RW1).
- 회신 본문 = 답 + `---- 원본메시지 ----` + 보낸 글(보낸 사람 머리글 없음). '했다' 판단은 원본 앞 답 부분만(→ ISSUE-RW1).
- 보낸 사람은 OCR 로만: 창을 `PrintWindow(…, 2)` 로 찍어 위 140px 를 2배 확대, 한국어 OCR 줄 중 y 40~140(제목줄 아래·받는 사람 줄 위). 최소화된 창은 못 찍는다. 이름은 공백 빼고 한 글자 틀려도 맞음(`name_in`). OCR 글은 기록하지 않는다(전화번호가 함께 읽힘)(→ ISSUE-RW1).
- 넘기기는 등록한 Claude 대화창으로(Monitor 로 `events.log`) — 새 터미널 Claude 는 맥락이 없고, 교사 PC 처럼 터미널 Claude 를 안 써 본 곳에선 첫 설정(테마 고르기) 화면에서 멈춘다. 지시는 파일로(명령줄로 여러 줄을 넘기면 깨짐)(→ ISSUE-RW1).
- 회신이 여러 번 오간 쪽지는 원본메시지가 겹겹이 붙고, 원본 부분에는 `발 신 자 : 이름 (전화번호, 학교)` 머리글이 있다 — 전화번호가 들어 있으니 `matches.jsonl`·`runs/` 는 `data_dir()` 밖으로 내지 않는다(→ ISSUE-RW1).
