# 저장 영상 점검 실행기

작업자 절차와 단계 합격 검사는 `audit.py`가 맡는다. 실행기는 저장소를 고치지 않고 산출물은 결과 폴더에만 쓴다.

```powershell
python skills/personal-youtube-desk/audit.py run "<선생님 말 그대로>" [--top N] [--exclude 178,188] [--out <폴더>] [--worker <작업자>]
python skills/personal-youtube-desk/audit.py run --out <폴더>
python skills/personal-youtube-desk/audit.py check --out <폴더>
```

`check`는 파일만 검사한다. 멈추면 같은 `run --out` 명령을 다시 쓴다. 제외 작업자 번호는 쉼표로 이어 쓰며 `run.json`에 저장되어 이어하기에도 적용된다. 한 편씩(`--top 1`) 돌리는 쪽이 클로드 웹 판단이 낫다(짐작 — 여러 편은 안 견줘 봄; → ISSUE-003). 결과 파일은 `1-목록.md`, `parts/`, `2-뽑은것.md`, `후보.txt`, `3-대조.md`, `4-붙임.txt`, `4-초안.txt`, `4-클로드웹.md`, `5-제안.md`, `6-배운것.md`다. 대본과 영상은 결과 폴더 또는 영상요약 폴더에만 두고 깃에 올리지 않는다. 반중력에는 절대 경로로 읽을 파일과 쓸 파일 하나를 지시한다.

## 막힌 모습 → 까닭 → 할 일

| 막힌 모습 | 까닭 | 할 일 |
|---|---|---|
| `yt.py all` 이 한 편에 4분, 화면 자막은 429 | 제미나이 무료 한도 | 여러 편이면 `get` + `screen --sheets-only` 로 먼저 받고(5편 5분), 이름·숫자·표가 나온 장면만 직접 읽는다 |
| `gemini_web.py ask` 가 사용량 한도 오류 | 제미나이 웹 계정 한도 | `2-뽑은것.md` 에 `빠진 것 찾기: 생략(까닭)`을 남기고 다음 단계로 간다 |
| 있는 것을 '못 찾음'으로 적음 | PowerShell 의 `git grep … skills/util-*/` 가 `skills/` 안을 거의 못 찾음, 찾는 곳을 `util-*`·`personal-*` 로 좁힘 | 저장소 전체를 Python `rglob` 으로 찾는다. `admin-*`·`.agents/workflows/` 도 넣는다 |
| 클로드 웹에 보낼 글이 잘리거나 안 나감 | 매니저 글 한도 4,000자에 머리말이 더 붙음 | `len()` 으로 재서 3,300자 안쪽. 있음·일부도 보내고 넘쳐서 뺀 개수를 적는다 |
| 클로드 웹 답에서 '버린 것' 표가 비어 있음 | `foreman.py chat` 이 표 안의 글을 못 읽음 | 보낼 글에 “표를 쓰지 말고 줄 목록으로” 를 넣는다 |
| 도중에 다른 계정으로 바뀜 | 사용량을 다 씀 | 결과 폴더의 파일과 `foreman.py drafts --unsent` 부터 보고 남은 단계만. 보낸 글을 또 보내지 않는다 |
| 제안에 겪은 적 없는 '예방' 항목이 섞임 | 셋을 채우려 함 | 제안은 최대 셋. 영상에 없는 항목은 까닭을 적고 버린다 |
