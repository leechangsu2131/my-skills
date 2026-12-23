> **교사 PC 총괄이 직접 맡긴 일.** `AGENTS.md`·`docs/WORKER_GUIDE.md` 절차(claim_task·가지·PR)는 해당 없음 — 읽지 않는다. 커밋·푸시하지 않는다. 지금 폴더(git worktree)에서만 고친다. 파일은 UTF-8(BOM 없이), 한글을 `\uXXXX`·`???` 로 쓰지 않는다. `rg` 없음 — `git grep -n`. `chrome_profiles.py` 는 18,000줄이니 80줄씩만 읽는다.
> 큰 일(ISSUE-185: 한 줄로 일 지정하기 — 쓰고 Enter 두 번. 전체 그림은 `docs/plans/one-side-bar/ga3-cp185-assign-line.md`)을 네 조각으로 나눈 것 가운데 **아래 한 조각만** 한다. 앞 조각은 이미 커밋되어 있다. `git status`·`git diff` 에 남은 것이 있으면 이 조각을 하다 만 것이니 이어서 한다.
> **아래 '끝 조건'의 명령이 통과할 때까지 멈추지 않는다.** "아직 못 했다"는 중간 보고로 끝내지 않는다. 화면 스레드에서 `time.sleep`·바깥 명령 금지. 실제 창·진짜 설정·실제 예약 작업을 건드리는 시험 금지(대역으로).
> 작업 자리: `skills/util-chrome-profiles/`

