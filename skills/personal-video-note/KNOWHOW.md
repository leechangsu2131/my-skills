# personal-video-note 노하우

> `SKILL.md`·`README.md`를 고치거나 대용량 강의를 처리할 때 참고하는 작업 요령집.

## 1. 긴 영상·고프레임(60fps) 처리 (ISSUE-006)
- `lecturecapture`의 슬라이드 추출은 GPU 디코더가 아닌 CPU OpenCV(`cv2.VideoCapture.read()`) 순차 디코딩을 쓴다. 60fps·수 시간 영상(100만+ 프레임)은 기본 `--interval 0.75`로 실행 시 수십 분~수 시간 걸리거나 정체될 수 있다.
- **권장**: 긴 강의는 `--interval 1.5` 이상으로 간격을 늘리고, 중간 프레임은 `cap.grab()`으로 건너뛰며 필요한 시점만 `cap.retrieve()`하거나 시간 구간별로 병렬 분할 처리한다.
- `detect_duplicates_by_pixels()`는 $O(N^2)$ 비교이므로 슬라이드가 수천 장이면 수십 분이 걸린다. 대량 슬라이드는 `dHash` 거리 사전 필터링 후 픽셀 비교를 수행한다.

## 2. YouTube 자막 우선 활용과 하단 자막 크롭
- 로컬 `.mp4`가 있더라도 원본 YouTube URL을 알면 `yt-dlp --skip-download --write-subs --write-auto-subs --sub-langs "ko.*"`로 자막을 먼저 받아 `--subtitle`에 넘긴다. 긴 강의의 Whisper 전사 시간을 크게 줄일 수 있다.
- 화면 하단에 자막이 박힌 영상은 `--crop`으로 자막 줄을 제외해 자막 변경마다 슬라이드가 쪼개지는 것을 막는다.
- YouTube 자동 자막은 전문 용어(예: `HAL`→`할`, `UART`→`유아트`, `volatile`→`볼라타일`) 오인식이 많으므로 문맥상 확정 가능한 용어만 정규화하고 불확실하면 `[확인 필요]`로 남긴다.

## 3. 대량 슬라이드 요약과 앵커 연결 (ISSUE-005)
- `notes.py`는 모든 슬라이드에 `summary.md#slide_XXXX` 링크를 생성한다. 단원별 대표 슬라이드 요약 아래에 전체 슬라이드 타임라인 인덱스(`<a id="slide_0001"></a>`)를 함께 생성하면 깨지는 링크 없이 `note.md`와 연결된다.
- 수 시간 분량(1만 줄 이상) 자막은 단원 전환 문구(`이번 시간에는` 등)로 장을 나눈 뒤 병렬로 요약해 통합한다.

## 4. Windows 한글 경로 이미지 입출력 (ISSUE-001)
- Windows에서 `cv2.imread` / `cv2.imwrite`는 한글 경로를 열거나 저장하지 못한다.
- 보조 스크립트를 쓸 때도 반드시 `np.fromfile` + `cv2.imdecode`, `cv2.imencode` + `Path.write_bytes`를 사용한다.
