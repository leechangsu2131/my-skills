---
name: personal-obsidansystem-main
description: Google Drive 안의 Obsidian 볼트(개인 PKM 메모)를 운용지침에 맞게 저장·분류·정리할 때 쓴다. 인박스·루트에 쌓인 메모 분류, 노트 속성(domain·engine·topic·type) 일괄 수정, 볼트를 묶음(md)으로 만들어 NotebookLM·Gemini에 올리기, Gemini·NotebookLM 추천표를 볼트에 반영, NotebookLM 소스를 md로 받아 볼트에 넣기, Google Keep 메모를 가져와 승격 후보 고르기. '옵시디언', '볼트', '메모 정리', '인박스 정리', 'PKM', '노트북LM 묶음', '병합본', '구글 킵', 'Keep 메모' 같은 말이 나오면 쓴다.
metadata:
  category: 개인·생활
  status: 운영
  version: v0.3.0
  summary: Obsidian 볼트 메모를 운용지침에 맞게 분류·정리한다. 속성 일괄 수정 GUI, 볼트 묶음(md) 생성 → NotebookLM/Gemini 분석 → 추천표 검증·반영 파이프라인, NotebookLM 소스 추출 연계, Google Keep 메모 가져오기를 담았다.
---

# personal-obsidansystem-main

Google Drive에 있는 Obsidian 볼트를 볼트 안 운용지침(`PKM_Rules/PKM_운용지침_v*.md`)에 맞게 정리하는 도구 모음이다.
예전에는 저장소 밖 `GitHub\obsidansystem` 폴더에 따로 있던 파이프라인을 2026-11-20에 이 스킬로 옮겨 왔다.

## 언제 쓰나
- 인박스(`00_Inbox`)나 볼트 맨 위에 흩어진 메모를 분류·이동하고 속성을 달 때
- 볼트 전체를 NotebookLM·Gemini에 올려 분석시키고, 받은 추천표를 볼트에 반영할 때
- 노트 속성(frontmatter)을 한 화면에서 확인·일괄 수정할 때
- NotebookLM에서 모은 자료(유튜브·웹 소스)를 md로 받아 볼트에 넣을 때

## 역할 나누기 (중요)
| 일 | 누가 | 이유 |
|---|---|---|
| 새 메모 분류·이동(인박스, 루트 노트 수십 개) | **Claude가 직접** | 새 메모 몇 개와 운용지침만 읽으면 된다. 표로 제안 → 사용자 승인 → 반영 |
| 볼트 전체 질문·노트 사이 연결 찾기 | **NotebookLM** | 수백 개 노트를 통째로 이해하는 일은 NotebookLM이 잘한다. Claude가 볼트 전체를 읽지 않는다 |
| 수백 개 재분류 | 파이프라인(아래) + NotebookLM/Gemini | 대량 작업 |
| "그 메모 어디 있지?" | Claude (낱말 검색) | 전체를 읽을 필요 없음 |

## Claude 행동 지침
- 볼트 경로는 중앙 `.env`의 `PERSONAL_OBSIDANSYSTEM_MAIN__VAULT`에 있다. 코드·문서·커밋에 실제 경로를 쓰지 않는다(공개 저장소, 경로에 사용자 이름이 들어 있다).
- 분류 전에 볼트의 `PKM_Rules/PKM_운용지침_v*.md`에서 **필요한 절만** 찾아 읽는다(속성 스키마, Domain 판별, 폴더 구조, 노트 제목 원칙, 00_INBOX 처리 원칙). 지침 전체나 볼트 전체를 통째로 읽지 않는다.
- 인박스 노트에 `판정`·`판정이유`(·`잘림: true`)가 있으면 `personal-knowledge-inbox` 가 넣은 녹음 요약·Keep 메모다. 판정은 Gemini 제안 — 참고만 하고, `판정: 버림` 은 '지우기' 후보로 표에 올린다. 옮길 때 `판정`·`판정이유`·`잘림` 칸은 지운다.
- 인박스 정리 순서: ① 대상 메모 목록 → ② `파일 | 제안 제목 | domain | engine | topic | type | 옮길 폴더 | 이유` 표로 제안 → ③ **사용자 승인 후에만** 이동·속성 기록. 승인 없이 파일을 옮기거나 지우지 않는다.
- 파일을 옮길 때는 링크가 깨지지 않게 `pkm_core.update_links_for_note_change`를 쓰거나 Obsidian CLI `move`를 쓴다(그냥 파일 이동 금지).
- 볼트는 GitLab 비공개 저장소다. 볼트 폴더에서 바로 커밋하거나 브랜치를 바꾸지 않고, `git worktree` 로 따로 연 폴더에서 고친 뒤 지운다. 새 파일만이면 main 에 바로 올리고, 기존 노트를 고치거나 옮기면 승인 뒤 MR 로 합친다(`git push -o merge_request.create`, 합치기는 GitLab 커넥터). 작업 번호는 올리기 직전에 `TASKS.md` 를 다시 받아 정한다(→ ISSUE-007). 그래도 겹치면 `origin/main` 을 합쳐 두 줄을 다 남기고 내 번호만 다음 것으로 바꾼다(→ ISSUE-008).
- 일괄 수정 도구는 자동 백업(`<내 문서>\backupvault`)이 켜져 있는지 확인하고, 먼저 `--dry-run`으로 돌린다.
- **상황 자료**(회의·상담 준비)는 볼트 `WORKER_START.md` '상황을 말하면 관련 기록 꺼내 주기' 순서로 만든다. 쓰기 전에 그 상황 이름으로 볼트와 Claude 문서(「듀엣: …」)를 찾아, 선생님이 이미 말한 주제와 초안부터 모은다(→ ISSUE-007).
- 회의 준비 자료에는 이름에 그 상황이 없는 최근 회의 녹음 요약(`출처: 클로바노트 회의 녹음`)도 찾아 넣는다(→ ISSUE-009).
- `md_merger.py`·`orchestrator.py merge` 는 `daily`·`knowledge`·`reports`·`Clippings`·`40_자료` 를 기본으로 뺀다. 일기까지 물을 노트북이면 그 폴더를 입력으로 따로 묶는다(→ ISSUE-009).
- **흩어진 생각을 엮을 때**는 조각이 아니라 하루 기록 원문을 처음부터 순서대로 읽어 줄기를 찾고, 새 허브 노트(`type: index`) 하나에 내 생각·겪은 일·이론을 자리별로 매단다. 선생님이 쓰는 이론 낱말의 뜻이 원래 뜻과 다르면 둘을 나눠 적고, 그 뜻에 더 가까운 이론 이름도 찾아 준다(→ ISSUE-007).
- **이론·논문 정리본을 볼트에 넣을 때**: 원문 PDF 는 클라우드에 두고 정리본만 `knowledge/sources` 에 본문 그대로 넣는다(앞머리 속성과 '관련 개념'·'원본' 절만 더함, `index.md`·`log.md` 함께). 허브 노트에는 이론마다 쉬운 말 한 줄 + 쪽수 + 한계(회사 이야기인지, 조사인지 생각의 틀인지) + 링크. 정리본도 AI 가 만든 것이므로 **허브 노트에 쓰는 문장은 PDF 의 그 쪽과 맞춰 본다**(글자가 없는 스캔본은 그 쪽을 그림으로 떠서 읽음). 맞춰 보지 않은 정리본은 그렇다고 적는다. 여러 개면 하나를 먼저 넣어 보여 드리고 나머지를 잇는다(→ ISSUE-008).
- 볼트 전체를 낱말로 찾을 때는 Grep 이나 파이썬 한 번으로 읽는다. 파일마다 명령을 띄우는 셸 반복문은 2분을 넘긴다.
- 결과물(묶음, 응답, CSV, 상태 파일)에는 노트 내용이 들어 있으므로 `data_dir()`(`<내 문서>\my-skills-data\personal-obsidansystem-main\`)에만 둔다.

## Keep 메모 가져오기
운용지침 "데이터 흐름 원칙"에 따라 Keep 같은 원시 기록은 **볼트에 통째로 옮기지 않는다.** 승격 조건 두 가지(① 왜 중요한지 한 문장으로 말할 수 있다 ② 기존 노트와 연결된다)를 갖춘 것만 `00_Inbox`로 올린다.

1. 사용자가 [Google Takeout](https://takeout.google.com)에서 **Keep만 선택**해 내보내고 zip을 받는다(Keep은 개인 계정용 공식 API가 없다).
2. `python keep_import.py <takeout.zip>` 실행. 볼트는 건드리지 않고 `data_dir()\keep\<시각>\`에 메모별 md, `_전체.md`, `_목록.csv`를 만든다. 휴지통 메모는 빼고, 보관 메모는 `--include-archived`일 때만 넣는다. 다음부터는 `--only-new`로 새 메모만 뽑는다.
3. 분류(Claude): **`_목록.csv`(제목·첫 줄·라벨·날짜)부터 보고** 후보를 고른다. 후보 메모만 열어 읽는다. 메모가 수백 개라 내용 판단이 필요하면 `_전체.md`를 NotebookLM에 올려 묶어 보게 한다.
4. 사용자에게 `승격 | 보류 | 버림` 표(승격은 연결할 기존 노트와 이유 한 줄)를 보여 준다. 승인받은 것만 `00_Inbox`로 복사하고, 그다음에는 평소 인박스 정리 순서를 따른다.
5. 할 일·장보기 같은 체크리스트 메모는 승격하지 않는다(Obsidian에는 통찰만).

## 준비
- Python 3.10+, `pip install pyyaml` (나머지는 표준 라이브러리)
- 중앙 `.env`: `PERSONAL_OBSIDANSYSTEM_MAIN__VAULT=<볼트 경로>` (`.env.example` 참고)
- (선택) Obsidian CLI — 있으면 노트 이동에 쓴다. CLI가 없거나 이동되지 않으면 새 파일을 덮어쓰지 않고 직접 써서 다시 읽어 확인한 뒤 원본을 지우고 링크를 고친다. 쓰기에 실패하면 원본을 둔 채 다시 시도할 수 있는 상태로 기록한다. 대상 파일이 이미 있거나 이름 같은 흡수 대상이 여러 개면 멈춘다. 흡수 후보에서 `.trash`·백업·설정 폴더는 뺀다.

## 사용법
```powershell
# 속성 일괄 확인·수정 GUI
python pkm_manager.py

# 대량 정리 파이프라인 (NotebookLM/Gemini 왕복)
python orchestrator.py merge "<볼트 경로>" --target 45      # 1. 묶음(md) 생성 → data_dir\notebooklm_bundle
python orchestrator.py batch-prompt "<볼트 경로>" --copy    # 2. 30개 단위 분석 프롬프트 (클립보드)
python orchestrator.py parse <응답.md>                       # 3. 응답 표 검증 → CSV
python apply_gemini_recommendations.py "<볼트 경로>" <추천.csv> --dry-run   # 4. 미리보기 후 반영

# YAML 지시서로 배치 적용 (병합·새 노트 생성 포함)
python pkm_batch_apply.py <spec.yaml> --dry-run

# 이미 올린 볼트 노트북에 물을 때 (util-notebooklm 폴더에서)
# 묶음 파일명이 아닌 실제 출처를 받으려면 물음 끝에 "묶음 파일 이름이 아니라 원래 노트 이름을 적어 달라"를 넣는다.
python nlm.py nb open "옵시디언 볼트" --q "찾을 내용"
# 자동 질의: python nb_ask.py --title "<노트북 이름>" --account-env UTIL_NOTEBOOKLM__ACCOUNT --question-file <물음.txt> --out <폴더>

# 주간 점검 한 장 만들기 (daily/주간/YYYY-Www.md, 임시 worktree 로 발행)
python vault_weekly.py run --dry-run              # 볼트·저장소 안 건드리고 데이터 폴더에만 저장
python vault_weekly.py run                        # 직전 주(일요일이면 이번 주) 점검 → origin/main 발행
python vault_weekly.py schedule --print           # 매주 일요일 21:40 예약 XML·명령 확인(등록 안 함)
```

추천표 흡수는 원본 노트를 후보에서 빼고, 대상 이름이 여러 폴더에서 겹치면 멈춘다. YAML 배치 이동도 같은 이름의 대상 파일이 있으면 덮어쓰지 않고 `ERROR_DEST_EXISTS`로 멈춘다. 백업 복원은 `이름_YYYYMMDD_HHMMSS.md.bak` 형식만 고른다. `vault_weekly.py`는 기존 노트를 고치거나 옮기거나 지우지 않으며, `민감: true` 일기를 재료로 읽으면 만든 장에도 `민감: true`를 단다(3번 옛 메모 후보에서는 제외, 나온 메모는 90일 동안 다시 꺼내지 않음). 전체 점검 목록과 지난주 스냅샷은 `data_dir()\weekly\`에만 둔다.

## 볼트 노트북 올린 날
선생님이 말씀하실 때만 다시 올린다(저절로 맞추지 않음, 교사 결정 2027-01-02). 올린 날 뒤에 쓴 노트는 노트북에 없으니, 노트북 답을 전할 때 올린 날을 함께 말한다. 올리면 아래에 한 줄 더하고 `nlm.py nb add` 의 설명에도 날짜를 고친다. 올리는 순서는 ISSUE-016.

| 올린 날 | 소스 | 노트 | 뺀 것 |
|---|---|---|---|
| 2027-01-02 | 45 | 1,079 | `40_자료`·`reports`·`Clippings`, 비밀번호 꼴이 든 노트 1개 |

## 문서
- [docs/파이프라인_사용법.md](docs/파이프라인_사용법.md) — 묶음 → NotebookLM → 파싱 → 반영 전체 흐름
- [docs/Gemini_추천표_적용.md](docs/Gemini_추천표_적용.md) — 추천표 열 구성, 처리 제안별 동작
- [docs/YAML_배치_적용.md](docs/YAML_배치_적용.md) — `pkm_batch_apply.py` 지시서 형식
- [docs/경로_재배치.md](docs/경로_재배치.md) — `rehome_notes_by_path.py`
- [docs/NotebookLM_소스_추출.md](docs/NotebookLM_소스_추출.md) — 북마클릿으로 NotebookLM 소스를 md로 받아 볼트·Claude에 쓰기
- [PKM_도구_사용설명서.md](PKM_도구_사용설명서.md) — 속성 관리 GUI
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
