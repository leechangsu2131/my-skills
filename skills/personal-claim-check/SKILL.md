---
name: personal-claim-check
description: >-
  투자 영상·분석가의 말이나 종목·기업에 대한 주장을 원자료 숫자로 확인할 때 쓴다. "이 말이 맞나", "검증해 줘", "비판적으로 봐 줘",
  "통했는지 세어 봐", "종목 자료 찾아 줘", "그 보고서 원문 찾아 줘", "KB 새 보고서 받아 와" 같은 요청에 반응한다. 주장을 셀 수 있는 문장으로 바꾸고, 원자료를 받아 직접 세고,
  맞다·틀리다·모른다로 가른다. 예측이나 매매 권유는 만들지 않는다.
metadata:
  category: 개인·생활
  status: 개발
  version: v0.1.0
  summary: 투자 영상·분석가의 말과 종목 이야기를 원자료로 확인한다. 자막·화면·가격·경제 자료를 받고 "이런 때 그 뒤에 어떻게 됐나"를 세며, 반중력·클로드 웹에 나눠 맡길 지시문이 들어 있다.
---

# 주장 확인 (영상·분석가 / 종목·기업)

> 유튜브 영상 하나를 찾아 무언가를 하려는 말이면 먼저 [personal-youtube-desk](../personal-youtube-desk/SKILL.md)(찾기·대본·화면 자막). 여기는 그 말이 **맞는지 셀 때**.

그럴듯한 말을 듣고 고개를 끄덕이는 대신, **셀 수 있는 문장으로 바꿔 원자료로 세어 본다.** 입구는 둘이고 뼈대는 하나다.

## 언제 쓰나
- 영상·분석가의 말이 맞는지, 말한 규칙이 그 뒤에 통했는지 볼 때
- 종목·기업 이야기(보고서·기사·영상)의 숫자를 공시와 맞춰 볼 때
- 쓰지 않는 때: 강의 하나를 노트로 만들기 → [personal-video-note](../personal-video-note/SKILL.md), 투자시트 갱신·기록 → 투자 저장소 `invest-sheet`

## 뼈대 (두 입구 공통)
1. **주장을 옮겨 적는다.** 누가, 언제, 어디서(몇 분·몇 쪽) 한 말인지 붙인다.
2. **셀 수 있게 바꾼다.** "금리를 올리면 집값이 내린다" → "단기금리가 1년 새 0.5%p 넘게 오른 뒤 1년 집값은?" 못 바꾸면 '셀 수 없는 말'로 따로 둔다.
3. **반대가 되려면 무엇이 보여야 하는지 먼저 적는다.** 세고 나서 기준을 바꾸지 않는다.
4. **원자료를 받는다.** 어디서 받고 어디가 막히는지는 [references/data-sources.md](references/data-sources.md).
5. **센다.** 늘 '아무 날이나 샀을 때'와 견준다. 시작점을 바꿔도 같은지 본다.
6. **맞다 · 틀리다 · 모른다**로 가른다. 횟수가 열 번이 안 되면 '늘 그렇다'고 쓰지 않는다.
7. **배울 것과 버릴 것**을 적고, 우리 체계에 넣을 후보는 두셋만. 고르는 것은 선생님이다.

## 입구 1: 영상·분석가
- **한 편으로 끝내지 않는다.** 시기가 다른 영상 8\~12편(오를 때·내릴 때·최근)을 고른다. 되풀이되는 것만 그 사람의 틀이다.
- 자막은 전문을 읽는다. 숫자가 나오는 대목은 **화면도 본다** — 말과 화면이 어긋날 때가 많다.
- 꼭 볼 것: 바뀐 말(같은 결론에 까닭만 바뀌나), 지난 규칙이 그 뒤에 통했나, 본인이 든 예가 반례는 아닌가, 유료 강의·책·보유 종목 같은 이해관계.
- 결과 모양은 투자 저장소 `docs/투자_사고_노트.md` 1-1절을 따른다. 예측 표·적중 기록은 만들지 않는다.

### "지금은 ○○년 같다"는 말이면
시대를 견주는 말(거시환경)은 세기 전에 물음 여섯을 대 본다: **돈의 규칙은(중앙은행과 정부는 무엇을 지키고, 이번에 무엇을 할 수 있나)? 물가는? 빚은(얼마나 많고, 누가 무엇으로 갚아야 하나)? 나라 사이는? 새 기술은? 시장은 얼마나 비싸고, 이익은 평소보다 많은가?** (→ ISSUE-006)
- 요인마다 그때와 지금을 나란히 적고, 말한 사람이 **빠뜨린 요인**과 **말하지 않은 닮은 점**을 찾는다. 한 점수로 합치거나 닮은 시대 하나를 뽑지 않는다.
- 다른 점마다 "그래서 결론이 어떻게 바뀌나"를 한 줄 적는다. 견줄 때는 한 때가 아니라 둘 넘게 놓는다.
- 높이만 보지 말고 오르는 중인지 내리는 중인지도 본다. 말한 해의 숫자를 따로 본다(시대 평균에 묻힘).
- 시장 값은 쉴러 PE 하나로 본다(PER·버핏 지수·배당률은 거의 같은 말이라 증거를 늘려 세지 않는다). 금리에 견준 값, 지난 10년 상승, 기업 이익/GDP 는 따로 본다. 사고팔 때를 알리는 신호로 쓰지 않는다.
- 이 물음은 빠진 것을 찾는 데 쓴다. 말이 맞는지는 위 뼈대대로 따로 센다.

## 입구 2: 종목·기업
- 주장마다 **공시 → 회사 발표 → 기사** 순서로 내려가며 찾는다. 기사 숫자는 공시와 맞춰 본다.
- 볼 숫자: 매출·영업이익·잉여현금흐름·투자 지출·주식 수·빚, 기준일. 분기와 연간, 회계연도를 섞지 않는다.
- 여기까지는 **자료 찾기와 확인**이다. 기업가치 평가(다모다란 방식)는 순서가 따로 있다 → [references/valuation-cards.md](references/valuation-cards.md)(비교군 카드로 선생님이 고르심). 10년 뒤 매출·이익률처럼 크게 흔드는 칸은 여러 AI 와 시나리오로 → [references/future-scenarios.md](references/future-scenarios.md)
- 회사의 해마다 매출·이익률·투자수익률은 `python company_history.py MSFT --from 2008`, 두 해 견주기는 `--span 2015 2025`.

## 보고서 원문 찾기
영상·기사에서 들은 보고서는 [references/report-hunting.md](references/report-hunting.md) 차례대로: 단서 → 정식 이름 → **장 제목으로 다시 검색** → 진짜인지 맞춰 보기 → 필요한 장만 읽기.

## 준비
- `pip install yfinance opencv-python pandas pypdf`, 보고서는 `pdftotext`(Git for Windows 에 들어 있음), 영상은 `yt-dlp` 와 node
- 영상 받기가 403 이면 `python claimcheck.py setup` (최신 yt-dlp 를 데이터 폴더에 따로 둠)
- 비밀값은 쓰지 않는다. 받은 자료는 `내 문서\영상요약\<이름>\` 이나 `내 문서\my-skills-data\personal-claim-check\` 에 둔다.

## 사용법
```powershell
python claimcheck.py list "https://www.youtube.com/@채널/videos" --grep "금리|부동산"
python claimcheck.py captions "C:\Users\lee21\Documents\영상요약\이름" 영상ID 영상ID
python claimcheck.py slides   "C:\Users\lee21\Documents\영상요약\이름" 영상ID 1:20 3:15 5:20 14:30
python claimcheck.py prices   prices.csv ^GSPC ^VIX KRW=X
python claimcheck.py fred     fred QKRN628BIS IRSTCI01KRM156N
# S&P 500 이 고점에서 10% 넘게 빠진 뒤 1년
python claimcheck.py after    prices.csv --col ^GSPC --when "c <= peak(c)*0.9" --days 252
# 보고서 PDF 를 쪽 번호 붙은 글로, 필요한 쪽만 찾기
python claimcheck.py report   "결과폴더" "https://…/report.pdf" --grep "moat|margin"
```

**KB증권 새 보고서**("KB 새 보고서 받아 와"): 차례대로 받기 → 새것 묶기 → 올리기.
1. 받기: `C:\Python313\python.exe -X utf8 kb_reports.py get --days 30 --limit 300` (목록은 문서 번호로 중복을 거르고 이미 받은 PDF 는 건너뜀).
2. 새것 묶기: `C:\Python313\python.exe -X utf8 kb_reports.py bundle --since-last`. 2026-12-30 묶음까지 이미 올린 것으로 보고, 그 날짜 뒤 보고서만 `갈래_YYYY-MM-DD.md` 로 만든다. 묶음 기준은 데이터 폴더 `bundle_state.json` 에 기록한다. 기본으로 `시황코멘트` 갈래의 모닝·장마감 코멘트와 날짜형 `KB데일리`는 빼며, 뺀 제목·날짜·갈래·이유는 `번들_제외목록.csv` 에 쓴다. `--include-daily` 는 날짜별 KB 데일리를 넣을 때만 쓴다. 소스 하나가 45만 낱말에 닿으면 갈래 안에서 번호를 붙여 나눈다. 원본 PDF 는 건드리지 않는다.
3. 올리기: 먼저 `C:\Python313\python.exe -X utf8 ..\util-notebooklm\nb_upload.py --title "KB 리서치 2026-12" --account-env UTIL_NOTEBOOKLM__ACCOUNT [--account <주소>] --check` 로 계정·노트북·기존 소스 4개·공유 `제한됨`을 읽기 확인한다. 중앙 `.env` 에 계정 주소가 없을 때만 `--account <주소>` 를 실행 인자로 준다. 새 묶음 파일을 같은 명령의 `--check` 뒤에 붙이지 않고, 다음 실행에서 `--check` 를 빼고 파일 경로로 넘긴다. 예: `... nb_upload.py --title "KB 리서치 2026-12" --account-env UTIL_NOTEBOOKLM__ACCOUNT "내 문서\my-skills-data\personal-claim-check\KB리서치\산업_기업_2026-12-31.md"`. 파일명 중복·계정 불일치·공유가 제한됨이 아니면 멈춘다. 보고서는 저작물이라 선생님 개인의 비공개 NotebookLM 에서만 다루고 공유 링크를 만들거나 다른 곳에 올리지 않는다.

**새 공개 보고서 받아 와**: `C:\Python313\python.exe -X utf8 open_reports.py get --days 30 --limit 60` → `… bundle --days 30`. 목록만은 `list --days 30`. PDF와 글 묶음, `목록.csv` 는 `내 문서\my-skills-data\personal-claim-check\공개보고서` 에 둔다. `report-hunting.md` 표의 자동 수집 가능 여부를 먼저 따른다. 막힌 곳은 건너뛰고 계속한다. 한국은행은 RSS·원문 링크만 모으고 PDF는 직접 링크에서 연다. 국제금융센터·한경·네이버·미래에셋·금융연구원은 손으로 본다. 내려받은 자료는 혼자 읽고, 저장소나 볼트에는 두지 않는다.

## 입력 / 출력
- 입력: 영상 주소·분석가 이름, 또는 종목과 확인할 주장
- 출력: 자막 전문(`<ID>.txt`), 화면 묶음(`slides/`), 가격·경제 자료(csv), 센 결과(화면), 확인 표

## 나눠 맡기기
| 누가 | 무엇을 | 지시문 |
|---|---|---|
| 반중력 | 영상 고르기·자막·화면·가격 자료 받기, 정해 준 식으로 세기 | [references/handoff.md](references/handoff.md) 1 |
| 클로드 웹 | 자막 전문을 읽고 되풀이된 틀·바뀐 말·셀 수 있는 주장 뽑기 | [references/handoff.md](references/handoff.md) 2 |
| 총괄(교사 PC Claude Code) | **무엇을 셀지 정하기**, 검산, 노트와 규칙에 넣기 | — |

맡긴 결과는 그대로 옮기지 않는다. 숫자 셋을 골라 원자료와 다시 맞춰 보고, 하나라도 틀리면 전부 다시 센다.

## 주의
- 사고팔라고 권하지 않는다. 시트에 쓰거나 규칙을 바꾸는 일은 선생님이 확정한 뒤에만.
- 투자 저장소는 공개다. 사람·채널 이름 대신 '분석가 X', 금액·가족 이야기는 넣지 않는다.
- 자막 전문·영상은 저작물이라 깃에 올리지 않는다.

## 고칠 때
- 자동 자막은 숫자를 자주 틀린다. 금액·비율은 화면이나 원자료로 확인하고 쓴다. (→ ISSUE-001)
- 상관은 '같은 때'만 보지 말고 늦춰서도 본다. 집값과 금리는 1년 넘게 늦었다. (→ ISSUE-001)
- 조건이 켜진 날을 다 세면 한 번의 폭락이 수십 번으로 불어난다. '처음 켜진 날만'을 함께 본다. (→ ISSUE-001)
- 원화 수익과 달러 수익을 섞지 않는다. 배당을 넣은 값(수정 종가)인지 적는다. (→ ISSUE-001)
- 연구 숫자는 옮긴 글이 아니라 원문까지 가 본다. 못 갔으면 '옮긴 글로 확인'이라고 적는다. (→ ISSUE-001)
- 공시 항목 이름은 회사마다 다르다. 빚·리스가 빠지면 투자수익률이 세 배로 부푼다. 카드에 쓸 숫자는 따로 계산한 것과 견준다. (→ ISSUE-003)
- 달마다 세면 한 시기가 열두 번 세어진다. 1년 간격으로 겹치지 않게도 세어 본다(금리와 코스피는 -4% 가 +2% 로 바뀜). (→ ISSUE-002)
- 결과의 까닭을 짐작으로 붙이지 않는다. 해마다 나눠 보고 적는다(2008·2020 탓이라 썼다가 2003·2024 였음). (→ ISSUE-002)
- 보험 노릇(달러·금·채권)은 달마다 평균만 보지 말고 **큰 하락마다 고점~저점으로** 하나씩 센다. 달로 세면 34번 중 28번 맞아 보이지만, 가장 최근이고 가장 컸던 하락에서 어긋난 것이 가려진다. (→ ISSUE-002)
- PDF 를 통째로 글로 바꿔 `\f` 로 나누면 쪽 번호가 밀린다. 한 쪽씩 뽑는다. (→ ISSUE-004)

## 문서
- [references/valuation-cards.md](references/valuation-cards.md) — 기업 평가를 비교군 카드로 고르는 흐름
- [references/future-scenarios.md](references/future-scenarios.md) — 미래 시나리오를 여러 AI 와 그리고 종합하는 흐름
- [references/report-hunting.md](references/report-hunting.md) — 보고서 원문 찾는 차례
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
