# admin-gbetalk 고칠 때

- `NameError: name 'folder' is not defined` → 전송 완료·확인 창 안내가 정의되지 않은 `folder()`를 부름 → `sn.folder()`로 고치고, 올린 뒤 오류가 나면 다시 실행하기 전에 대화방과 `sent_log.jsonl`을 확인한다 (ISSUE-002).
# admin-gbetalk 고칠 때

- 글·파일을 보낸 뒤 기록이나 화면 저장이 실패하면 `이미 올라갔습니다. 다시 올리지 마세요`와 실패 까닭을 알린다. 기록은 화면 저장보다 먼저 하고, 파일 여러 개 중 멈추면 이미 올라간 파일 이름을 포함한다 (ISSUE-003).
