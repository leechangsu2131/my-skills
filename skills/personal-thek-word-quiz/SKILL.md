---
name: personal-thek-word-quiz
description: >-
  The-K 매거진 월말고사(wordQuiz.php) 이벤트 페이지를 브라우저에서 열고 퀴즈를 풀어 응모 화면까지
  진행할 때 사용합니다. "더케이 매거진", "월말고사", "wordQuiz.php" 관련 요청에 반응합니다.
metadata:
  category: 개인·생활
  status: 운영
  version: v0.1.0
  summary: The-K 매거진 월말고사(wordQuiz.php) 이벤트를 브라우저로 열고 퀴즈를 풀어 응모 폼까지 진행합니다.
---

# The-K 매거진 월말고사 (`personal-thek-word-quiz`)

`https://www.thekmagazine.co.kr/data/theK_YYMM/wordQuiz.php` 형식의 The-K 매거진 월말고사 이벤트 페이지를 `aside` 브라우저로 열고, 퀴즈를 순서대로 풀어 개인정보·응모 영역(`.hidden_block`)까지 진행합니다.

## 언제 쓰나
- 사용자가 `thekmagazine.co.kr/.../wordQuiz.php` 이벤트 참여 또는 월말고사 풀이를 요청할 때
- 퀴즈 풀이나 브라우저 자동 조작이 아닌 단순 기사 요약 요청에는 쓰지 않음

## 준비
- `aside` CLI (`aside-browser` 스킬, 필요 시 `aside guide`로 명령어 확인)
- 사용자가 성명·휴대전화 번호를 제공하지 않았다면 임의로 입력하지 않고, 응모 폼이 열린 뒤 사용자가 직접 입력하도록 둡니다.

## 사용법

1. **이벤트 페이지 열기**
   - 사용자가 지정한 URL(예: `https://www.thekmagazine.co.kr/data/theK_2612/wordQuiz.php`)을 `aside exec`로 사용자에게 보이는 브라우저 창에서 엽니다.

2. **퀴즈 문항 및 정답 확인**
   - `<form name="mailpost2" id="mailpost2">` 안의 문항(`[data-quiz-idx="0"]`, `[data-quiz-idx="1"]`, ...)과 힌트 링크(예: `./02.php`)를 확인합니다.
   - 페이지 스크립트에 `answerArr`가 있으면 이를 참고하고, 없으면 힌트 기사에서 정답을 찾습니다.

3. **퀴즈 시작 및 타일 클릭**
   - 시작 오버레이 `[data-pop-type="start"]`를 클릭해 60초 타이머를 시작합니다.
   - 각 `[data-quiz-idx]` 안에서 정답 글자 순서대로 `.quiz_btns input[value="<글자>"]`를 클릭합니다.
   - 마지막 문항까지 완료하면 `success()`가 호출되어 `.hidden_block` 응모 영역이 나타납니다.
   - 60초 초과(`[data-pop-type="timeout"]`) 시 2초 뒤 `reset()`되므로 다시 시작해 순서대로 입력합니다.

4. **응모 정보 입력 (사용자 요청 시에만)**
   - 사용자가 명시적으로 요청하고 값을 제공한 경우에만 `#txtName2`(성명), `#txtTel2`(휴대전화 번호, `-` 제외), `#sn6_1`(개인정보 수집·이용 동의 `Y`)를 입력합니다.

5. **CAPTCHA 및 최종 제출 핸드오버 (필수 중단점)**
   - `#captcha_img`와 `input[name="captcha"]`(자동등록방지)가 보이면 즉시 멈춥니다.
   - 사용자에게 브라우저에서 성명·연락처·동의 여부 확인, 자동등록방지 숫자 입력, **정보 제출하기**(`.mailtr2`) 클릭을 직접 진행하도록 안내합니다.

## 입력 / 출력
- 입력: 이벤트 URL(선택: 성명, 휴대전화 번호, 개인정보 동의 여부)
- 출력: 퀴즈 완료 후 응모 폼(`.hidden_block`)이 열린 브라우저 화면

## 주의
- **자동등록방지(CAPTCHA)는 절대 풀거나 우회하지 않으며**, 최종 **정보 제출하기** 버튼도 자동으로 누르지 않습니다.
- 개인정보(성명, 전화번호)는 저장소에 기록하거나 커밋하지 않습니다.

## 문서
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
