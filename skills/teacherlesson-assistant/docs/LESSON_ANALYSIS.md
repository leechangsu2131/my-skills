# 수업 분석 탭

수업 분석 탭은 선택한 차시의 지도서 쪽과 교사가 수업 뒤 혼자 남긴 복기 음성을 Gemini에 보내 분석합니다.

## 사용 방법

1. 전체 작업공간의 **수업 분석** 탭에서 날짜와 차시를 고릅니다.
2. 수업이 끝나고 학생이 없는 상태에서 **복기 녹음 시작**을 눌러 최대 3분간 교사 메모를 녹음합니다.
3. 미리 듣고, 학생 목소리·이름·개인정보가 없는지 확인합니다.
4. 확인 칸을 선택하고 **Gemini 분석**을 누릅니다. 해당 차시 지도서와 복기 음성이 Google Gemini로 전송됩니다.

## 데이터와 개인정보

- 기존 `sessions/` 수업 녹음은 분석에서 읽거나 전송하지 않습니다. 분석 탭의 녹음은 교사 전용 복기 메모로 새로 만듭니다.
- 녹음은 브라우저 메모리에서 WAV로 바꾼 뒤 요청에 실어 보냅니다. PC 데이터 폴더나 데이터베이스에 저장하지 않고, 탭을 바꾸면 녹음과 미리 듣기 주소를 지웁니다.
- 서버는 선택한 `record_key`로 해당 차시의 지도서 쪽만 가져옵니다. 원본 지도서 전체나 다른 차시 자료는 요청에 넣지 않습니다.
- Gemini 키는 중앙 `.env`에서 서버만 읽습니다. 브라우저 응답·주소·로그에는 키를 넣지 않습니다.
- 자료는 Gemini API의 일회성 inline 요청으로 전송하며 Files API에 올리지 않습니다. Google 공식 안내상 inline 자료는 Files API 파일처럼 48시간 보관되지 않습니다. 그래도 분석을 누르면 선택한 자료가 Google로 전송됩니다.
- 전체 요청은 오디오 안내 기준 20 MB 제한보다 작도록 18,000,000바이트로 제한합니다. 복기 음성은 최대 3분·6 MiB, 차시 지도서는 최대 6 MiB입니다. 분석 답은 화면에만 표시하고 저장하지 않습니다.
- 학생 음성·이름·개인 기록이 포함된 자료는 보내지 않습니다. 학생이 있는 시간의 수업 녹음이나 학생 발언이 든 받아쓰기 글은 이 기능에 넣지 마세요.

## 설정

Gemini API 키는 `UTIL_NOTEBOOKLM__GEMINI_API_KEY`, `GEMINI_API_KEY`, `GEMINI_API_KEY_FROM_VAULT_NOTE` 중 중앙 환경 로더가 읽을 수 있는 값 하나를 사용합니다. Gemini 모델은 기본 `gemini-3.8-flash`이며, 필요하면 중앙 환경의 `GEMINI_MODEL`로 바꿀 수 있습니다.

차시 진도표에 지도서 경로와 해당 차시 쪽수가 연결되어 있어야 합니다. 자료가 없거나 범위가 너무 크면 분석 요청을 보내지 않고 오류를 알려 줍니다.

Google 공식 안내: [오디오 입력과 인라인 데이터 제한](https://ai.google.dev/gemini-api/docs/generate-content/audio#pass-audio-data-inline), [파일 입력 방식 비교](https://ai.google.dev/gemini-api/docs/generate-content/file-input-methods#input-method-comparison), [Files API 보관 기간](https://ai.google.dev/gemini-api/docs/generate-content/files#usage-information).
