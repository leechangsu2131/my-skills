---
name: personal-claim-check
description: >-
  투자 영상·분석가의 말이나 종목·기업에 대한 주장을 원자료 숫자로 확인할 때 쓴다. "이 말이 맞나", "검증해 줘", "비판적으로 봐 줘",
  "통했는지 세어 봐", "종목 자료 찾아 줘", "그 보고서 원문 찾아 줘" 같은 요청에 반응한다. 주장을 셀 수 있는 문장으로 바꾸고, 원자료를 받아 직접 세고,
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
