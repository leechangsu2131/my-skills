# 고칠 때

## §1 CDP 파일 올리기

- `btn.click()`(JS)으로는 `Page.fileChooserOpened` 가 오지 않는다. `Page.setInterceptFileChooserDialog(enabled=True)` 를 켜고 백그라운드 탭(`visibilityState=hidden`)에서 `Page.captureScreenshot` 으로 한 프레임을 그린 뒤, 모달이 자리 잡도록 0.5초쯤 기다려 좌표를 다시 읽고 CDP 클릭(`Input.dispatchMouseEvent`)을 보내야 `Page.fileChooserOpened` 가 오며, 그 `backendNodeId` 에 `DOM.setFileInputFiles` 로 지정한다 (끝나면 `enabled=False`) (→ ISSUE-006).
- 백그라운드 탭에서 `input.title-input` 에 JS 로 값을 넣으면 새로고침 뒤 되돌아간다. `Page.captureScreenshot` 뒤 CDP 클릭 → 전체 선택 → `Input.insertText` → `Enter` 로 넣고 `document.title` 반영까지 확인한다 (→ ISSUE-006).
- 파일을 읽는 동안 노트북 제목이 자동으로 바뀔 수 있으므로 소스 읽힘 완료 뒤 제목을 다시 읽어 확인한다 (→ ISSUE-006).
- 홈 카드 글에는 날짜·소스 수·아이콘 글자가 함께 붙는다. 카드 전체 글이 아니라 제목 칸(`.project-button-title` 또는 `aria-labelledby` 의 `-title`)만 견주고, 같은 제목이 둘 이상이거나 `--create` 없이 못 찾으면 멈춘다 (→ ISSUE-006).
- 숨은 대화창이나 '중지'가 들어간 aria-label 을 진행 상태로 세지 않는다. 파일별 표시와 실제 진행 표시가 모두 끝났는지 확인한다 (→ ISSUE-006).
- 옛 카드 판별은 업로드 전에 해당 카드의 고유 `data-source-id` 또는 `id`를 기록하고, 업로드 뒤 그 ID에 해당하는 카드만 고른다. 고유 ID가 없거나 중복이면 이름 같은 카드의 앞뒤 순서를 짐작하지 말고 둘 다 남긴다. 삭제 전후 새 카드 본문 전체가 올릴 파일과 같은지 읽을 수 있어야 하며, 확인이 안 되면 옛 소스는 지우지 않는다 (→ ISSUE-006).
- 소스 삭제는 `--delete-source <정확한 이름>` 으로 한다. 읽는 중 표시가 없고 이름이 정확히 하나일 때만 삭제 메뉴를 열며, 삭제 뒤 이름이 0개인지 확인한다. 이름이 없으면 재실행 가능한 완료로 보고, 둘 이상이면 멈춘다. 재생목록 업로더는 새 해시 이름이 읽힘 확인된 뒤 `올림.json` 에 지울 옛 이름을 먼저 기록하고 이 명령을 호출한다 (→ ISSUE-006).
