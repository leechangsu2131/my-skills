# 고칠 때

## §1 CDP 파일 올리기

- `btn.click()`(JS)으로는 `Page.fileChooserOpened` 가 오지 않는다. `Page.setInterceptFileChooserDialog(enabled=True)` 를 켜고 백그라운드 탭(`visibilityState=hidden`)에서 `Page.captureScreenshot` 으로 한 프레임을 그린 뒤, 모달이 자리 잡도록 0.5초쯤 기다려 좌표를 다시 읽고 CDP 클릭(`Input.dispatchMouseEvent`)을 보내야 `Page.fileChooserOpened` 가 오며, 그 `backendNodeId` 에 `DOM.setFileInputFiles` 로 지정한다 (끝나면 `enabled=False`) (→ ISSUE-006).
- 백그라운드 탭에서 `input.title-input` 에 JS 로 값을 넣으면 새로고침 뒤 되돌아간다. `Page.captureScreenshot` 뒤 CDP 클릭 → 전체 선택 → `Input.insertText` → `Enter` 로 넣고 `document.title` 반영까지 확인한다 (→ ISSUE-006).
- 파일을 읽는 동안 노트북 제목이 자동으로 바뀔 수 있으므로 소스 읽힘 완료 뒤 제목을 다시 확인하되, 배경 탭 `captureScreenshot` 시간 초과(`WebSocketTimeoutException`)를 피하려고 `Page.reload` 로 서버 제목을 먼저 읽고 정말 다를 때만 `_set_title` 을 부른다 (→ ISSUE-006).
- 홈 카드 글에는 날짜·소스 수·아이콘 글자가 함께 붙는다. 카드 전체 글이 아니라 제목 칸(`.project-button-title` 또는 `aria-labelledby` 의 `-title`)만 견주고, 같은 제목이 둘 이상이거나 `--create` 없이 못 찾으면 멈춘다 (→ ISSUE-006).
- 숨은 대화창이나 '중지'가 들어간 aria-label 을 진행 상태로 세지 않는다. 파일별 표시와 실제 진행 표시가 모두 끝났는지 확인한다 (→ ISSUE-006).
- 새 자료는 원본 이름과 구분되는 해시 이름으로 올리고, 기록된 정확한 소스 이름이 하나일 때만 지운다. 주제에서 빠진 자료도 현재 묶음 업로드를 마친 뒤 같은 이름 확인으로 정리한다 (→ ISSUE-006).
- 끼워 부르는 도구는 `stdout`·`stderr`를 UTF-8로 맞추고, 상위 프로세스도 UTF-8로 읽는다. 한글 이름이 깨지면 기존 자료를 못 알아봐 다시 올리거나 지우지 못한다 (→ ISSUE-006).
- 자료가 많으면 지울 카드가 화면 밖이라 삭제 메뉴를 못 찾는다. 누르기 전에 `scrollIntoView` 한다 (→ ISSUE-006).
- 소스 삭제는 `--delete-source <정확한 이름>` 으로 한다. 읽는 중 표시가 없고 이름이 정확히 하나일 때만 삭제 메뉴를 열며, 삭제 뒤 이름이 0개인지 확인한다. 이름이 없으면 재실행 가능한 완료로 보고, 둘 이상이면 멈춘다. 재생목록 업로더는 새 해시 이름이 읽힘 확인된 뒤 `올림.json` 에 지울 옛 이름을 먼저 기록하고 이 명령을 호출한다 (→ ISSUE-006).
- 새 대화 단추는 없고 '노트북 구성' → '채팅 기록 삭제'뿐이다. 화면의 물음이 모두 이 도구가 보낸 것일 때만 지우고, 아니면 멈춘다. 답 완료는 글 길이만 보지 말고 진행 표시가 꺼지고 보내기 단추가 다시 켜진 상태에서 본문이 안정됐는지 확인한다 (→ ISSUE-006).
- 실제 질의 DOM은 입력 `textarea.query-box-input`, 질문 `.from-user-container .message-text-content`, 답 `.to-user-message-inner-content .message-text-content`, 인용 `button.citation-marker` 이다. 인용 단추의 `span[aria-label]` 은 `2: 소스 이름` 모양이며 단추 글자 숫자는 `[2]` 로 본문에 넣고, 원문 미리보기를 못 읽었으면 null 로 둔다 (→ ISSUE-006).
- 화면에서 돌 글에 `\n` 이 있으면 `r"""` 로 쓰고 `node --check` 로 본다 (→ ISSUE-006).
- 화면은 물음의 `1)`·`-` 를 목록으로 바꿔 보여 주니 목록 표시를 빼고 견준다 (→ ISSUE-006).
- 웹 도구가 안 되면 탭 목록을 찾지 말고 명령을 한 번 돌려 오류를 본다 (→ ISSUE-006).
- 영상 이름은 답이 아니라 인용이 있는 대본으로 정한다. 인용을 시각 표시·소제목 경계에 걸쳐도 영상 전체를 이은 본문에서 찾고, 그 위치의 시각 구간으로 견준다.
- 긴 영상에서 모두 뽑으라면 소제목마다 하나씩만 준다 — 틀을 바꿔 두 번 묻는다(25개 중 9 → 19).
