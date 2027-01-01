# 고칠 때

## §1 CDP 파일 올리기

- `btn.click()`(JS)으로는 `Page.fileChooserOpened` 가 오지 않는다. `Page.setInterceptFileChooserDialog(enabled=True)` 를 켜고 백그라운드 탭(`visibilityState=hidden`)에서 `Page.captureScreenshot` 으로 한 프레임을 그린 뒤, 모달이 자리 잡도록 0.5초쯤 기다려 좌표를 다시 읽고 CDP 클릭(`Input.dispatchMouseEvent`)을 보내야 `Page.fileChooserOpened` 가 오며, 그 `backendNodeId` 에 `DOM.setFileInputFiles` 로 지정한다 (끝나면 `enabled=False`) (→ ISSUE-006).
- 백그라운드 탭에서 `input.title-input` 에 JS 로 값을 넣으면 새로고침 뒤 되돌아간다. `Page.captureScreenshot` 뒤 CDP 클릭 → 전체 선택 → `Input.insertText` → `Enter` 로 넣고 `document.title` 반영까지 확인한다 (→ ISSUE-006).
- 파일을 읽는 동안 노트북 제목이 자동으로 바뀔 수 있으므로 소스 읽힘 완료 뒤 제목을 다시 읽어 확인한다 (→ ISSUE-006).
- 홈 카드 글에는 날짜·소스 수·아이콘 글자가 함께 붙는다. 카드 전체 글이 아니라 제목 칸(`.project-button-title` 또는 `aria-labelledby` 의 `-title`)만 견주고, 같은 제목이 둘 이상이거나 `--create` 없이 못 찾으면 멈춘다 (→ ISSUE-006).
- 숨은 대화창이나 '중지'가 들어간 aria-label 을 진행 상태로 세지 않는다. 파일별 표시와 실제 진행 표시가 모두 끝났는지 확인한다 (→ ISSUE-006).
- `--replace` 는 같은 이름의 새 소스가 추가되어 전체 읽힘과 중복 이름을 확인한 뒤에만 정확히 같은 이름의 기존 카드 하나를 제거한다. 새 소스 확인이 모자라거나 삭제 대상을 정확히 못 고르면 옛 소스는 남기고 멈춘다. 확장 프로그램 팝업에도 `삭제` 단추가 있으므로 일반 dialog 탐색만 믿지 말고 파일명이 든 NotebookLM `mat-dialog-container`와 `영구적으로 삭제` 문구를 확인한다. 백그라운드 탭은 `Page.captureScreenshot` 후 다시 좌표를 읽어 CDP 클릭하고, 삭제 확인 뒤 저장 대기 후 새로 읽는다 (→ ISSUE-006).
- 옛 카드 판별은 업로드 전에 해당 카드의 고유 `data-source-id` 또는 `id`를 기록하고, 업로드 뒤 그 ID에 해당하는 카드만 고른다. 고유 ID가 없거나 중복이면 이름 같은 카드의 앞뒤 순서를 짐작하지 말고 둘 다 남긴다. 삭제 전후 새 카드 본문 전체가 올릴 파일과 같은지 읽을 수 있어야 하며, 확인이 안 되면 옛 소스는 지우지 않는다 (→ ISSUE-006).
