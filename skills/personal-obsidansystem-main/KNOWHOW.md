# personal-obsidansystem-main 고칠 때

- 추천표 흡수에서 원본과 같은 이름을 찾거나 대상명이 여러 개면 `ambiguous`로 원본을 남긴다 → `rglob` 첫 결과가 원본 자신이거나 임의의 동명 노트일 수 있음 → 후보에서 원본을 빼고 개수가 1이 아닐 때 중단한다 (ISSUE-010).
- YAML 이동 대상 파일이 이미 있으면 `MOVED_PY` 또는 `FileExistsError` → 기존 노트가 덮일 수 있음 → 백업 전에 `ERROR_DEST_EXISTS`로 끝낸다 (ISSUE-011).
- 이동 CLI가 실패했는데 결과가 `applied`이거나 링크가 그대로임 → 0 종료만으로 이동을 가정하거나 실패 때 원본 경로로 되돌림 → 목적지 파일을 덮지 않고 배타적으로 쓰고 다시 읽어 확인한 뒤 원본 삭제·링크 갱신, 실패면 원본 보존과 `move_failed` 반환 (ISSUE-012, ISSUE-014).
- 백업 복원에서 `투자_일지_20261231_120000.md.bak`가 선택됨 → 이름 접두어만 맞는 백업도 후보가 됨 → `<노트명>_YYYYMMDD_HHMMSS.md.bak` 형식만 고른다 (ISSUE-013).
