# util-ai-delegate 이슈 로그

> 이 스킬에서 생긴 문제와 해결 과정, 진행 중인 일, 할 일을 기록한다.

## 🔵 진행 중

### ISSUE-001: 교사 PC에서 실제 CLI 로그인·전환 확인 (2026-12-12)
- **상태**: 🔵 진행 중
- **한 일**: 기본 계정으로 Codex `PONG`(4.4초)·Antigravity `PONG`(8.2초)·`accounts` 확인 (Claude Code, 12-12).
- **남은 일**: 두 번째 계정 `add codex a2` / `add agy a2` 로그인 → 일부러 다른 계정으로 `run --account a2` → 사용량 막힘 때 다음 계정으로 넘어가는지. Antigravity 가짜 홈 방식이 실제로 계정을 나누는지가 가장 불확실.
- **관련 파일**: `delegate.py`, `test_delegate.py`
- → 노하우: `SKILL.md` '고칠 때'

## 📌 백로그

_없음_

## 🟢 해결됨

### ISSUE-003: 크롬 프로필 매니저 막힘 기록이 틀려 멀쩡한 계정을 건너뜀 (2026-12-12, 교사 지적)
- **증상**: 262a168 이 매니저 기록상 12-30 까지 막힘이라 건너뛰었지만 앱에는 '1개월 69% 남음, 12-29'. 교사가 기록을 잘못 적은 것.
- **해결**: 매니저 `quota_pauses` 로는 막지 않는다. Codex 는 실행 뒤 그 계정 `sessions\…\rollout-*.jsonl` 의 `rate_limits.primary`(used_percent·window 43200분=30일·resets_at)를 읽어 `accounts` 에 '남은 %·다시 참'으로 보이고, 100% 면 그 시각까지 건너뛴다. 그래서 `--ephemeral` 을 뺐다(기록이 있어야 읽음).
- → 노하우: `SKILL.md` '고칠 때'

### ISSUE-002: 첫 실제 호출에서 실행 파일 못 찾음·멈춤 (2026-12-12, Claude Code 검토)
- **원인**: ① `WindowsApps` 폴더는 일반 권한으로 목록이 안 보여 glob 이 비어 `codex` → 종료 코드 127 (glob 패턴에 빈칸 오타도). ② stdin 이 열린 채라 `codex exec` 가 표준 입력을 기다리며 5분 넘게 멈춤. ③ 답 글에 '429' 같은 말이 있으면 성공도 막힘으로 판정할 수 있었음. ④ 기본 시간 600초는 긴 일에 짧음.
- **해결**: Appx 설치 위치·실행 중 프로세스로 찾기, 입력 없으면 stdin DEVNULL, 정상 종료+답이면 성공, 기본 1800초.
- → 노하우: `SKILL.md` '고칠 때'
