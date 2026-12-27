# 웹 AI별 맡기는 법

총괄이 일을 맡길 창과 명령을 빨리 고르는 안내(2026-12-27 확인).
자세한 기준은 [specialists.md](specialists.md), [duet.md](duet.md), [웹 AI 자동화 요령](../../skills/util-chrome-profiles/references/knowhow-web-ai.md)이 원본이다.
표의 `ai_web.py`·`gemini_web.py`·`claude_web.py`·`chatgpt_web.py` 앞에는 `C:\Python313\python.exe skills/util-chrome-profiles/` 를, `delegate.py` 앞에는 `python skills/util-ai-delegate/` 를 붙인다.

## 모두에게 지킬 것
- 같은 질문을 다시 보내지 않는다. 까닭을 모른 채 `--again` 을 붙이지 않는다.
- 사람 확인·정지 화면이면 즉시 멈추고 선생님께 알린다. 숫자는 받은 뒤 원문으로 확인한다.
- 질문은 UTF-8 파일에 써 `--prompt-file <질문 파일>` 로 보낸다.

## 한눈 표

| AI | 맡길 일 | 명령(짧게) | 한 번에 얼마 | 막히는 모습 | 하지 말 것 |
|---|---|---|---|---|---|
| 클로드 웹 | 저장소를 봐야 하는 그림 있는 한 장, 큰 종목 깊이 묻기(옛 사례·회사 말 변화) | `claude_web.py ask --profile <프로필> --prompt-file <질문> --out <답>` | 모름 | 보낸 뒤 읽기 중 COM 오류, 도착 여부 모름. 새 기능 안내 창이 모델 단추를 가리면 도구가 그 안내만 닫고 다시 찾음 | 오류 뒤 같은 질문 재전송 |
| 챗GPT 웹 | 큰 종목 깊이 묻기(연도별 표), 화면 디자인 시안 그림 | `ai_web.py ask chatgpt --prompt-file <질문> --out <답> --timeout 2400` / 그림은 `chatgpt_web.py image --prompt-file <질문> --out <그림>` | 약 5분 | 첫 줄에 ‘웹 검색 못 켬’ | 검색 여부 단정, 시작 숫자를 그대로 확정 |
| 제미나이 웹 | 짧은 글·분류 여러 건, 저장소가 필요 없는 그림 있는 한 장, 큰 종목 깊이 묻기(최근 소식) | `gemini_web.py ask --account <계정> --prompt-file <질문> --out <답>`; 깊이 묻기는 `--think max` | 짧은 글 8건에 10~20초 | `--think max`는 구글 검색이 꺼져 검색 발췌문만 보고 답함 | 최신 숫자를 발췌문만으로 확정 |
| 딥시크 | 같은 질문의 대조 관점, 큰 종목 깊이 묻기(정지 해제 뒤) | `ai_web.py ask deepseek --prompt-file <질문> --out <답>` (2027-01-03 14:24 뒤에만) | 모름 | 사람 확인 뒤 계정 정지 | 어느 계정으로든 기한 전 전송 |
| 그록 | 그록만 가능한 짧은 X 반응 | `ai_web.py ask grok --prompt-file <질문> --out <답>` | 시간 모름; 질문 400자 안쪽 | 무료 한도에 빨리 걸림 | 긴 질문·한도 뒤 기다리기 |
| 반중력 | 정해진 숫자 다섯의 원문 확인 | `delegate.py run --engine agy --once --prompt-file <질문>`; 지시문에 ‘하위 에이전트 금지’ | 5분에 숫자 다섯 | 넓은 조사에서 몫 소진·결과 없음 | 넓은 조사 맡기기 |
| 듀엣 | 드라이브·노션·메일 조사와 초안 | `C:\Python313\python.exe tools/duet_send.py <지시서.md>` | 매주 500달러 크레딧 ([기한·안내](duet.md)) | 일부 장만 먼저 기록됨 | 완료 전 결과 읽기 |

## AI마다 더 볼 것
- **클로드 웹**: 오류 나면 claude.ai 대화 목록부터 확인한다. 같은 COM 오류는 [ui-automation.md](ui-automation.md) ‘다시 읽을 신호’ 참고.
- **챗GPT 웹**: 첫 줄에 ‘웹 검색 못 켬’이라고 남아도 답에 출처가 달릴 수 있다. 검색했는지 알 수 없으니 숫자는 원문과 맞춘다.
- **딥시크**: 중국 모델이라 좋은 대조군(선생님 말씀). 창수 프로필에서 구글 로그인을 누르면 퀴즈가 뜬다. 풀린 뒤 선생님이 직접 풀고 질문은 한 번만 보낸다. 실패하면 재전송하지 말고 알린다.
- **반중력**: 넓은 조사를 금하는 까닭은 [delegation.md](delegation.md) §2.
- **듀엣**: 문서에 ‘쓰는 중’이 하나도 없는지 확인한다. 가려진 탭에서는 입력칸을 못 찾고, 중간 정지 뒤 탭이 복구되지 않으니 끝까지 둔다.
