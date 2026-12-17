---
name: util-pc-checkup
description: "교사 PC 점검 보고서를 만든다. 'PC 점검', '디스크가 꽉 찼어', '저장소 용량 정리', '시작 프로그램 확인', '오래된 node_modules' 같은 요청에 쓴다. 보고만 하며 저장소·시작 프로그램은 지우거나 끄지 않는다."
metadata:
  category: 공통 유틸
  status: 개발
  version: v0.1.0
  summary: 저장소 크기·안 올린 커밋, git 임시 조각, 시작 프로그램, 드라이브 남은 공간을 표로 보고한다.
---

# util-pc-checkup — PC 점검

PC 에서 공간을 차지하는 것과 시작 프로그램을 표로 보여 준다.

## 언제 쓰나
- 디스크 공간·시작 프로그램·오래된 저장소를 확인할 때
- 저장소 삭제·시작 프로그램 끄기는 하지 않는다. 교사가 보고서에서 고른 것만 따로 처리한다.

## 준비
- Python 3.10 이상, git. 따로 설치할 패키지 없음.

## 사용법
`PC점검.bat` 더블클릭 또는:

```powershell
python pc_checkup.py                 # 기본 폴더 점검(지우지 않음)
python pc_checkup.py D:\repos        # 살펴볼 폴더 바꾸기
python pc_checkup.py --clean         # %TEMP% 의 7일 넘은 파일만 지우기
```

## 입력 / 출력
- 입력: 기본은 `%USERPROFILE%\.gemini\antigravity\scratch\repos` 와 `Documents\GitHub`
- 출력: `내 문서\my-skills-data\util-pc-checkup\reports\pc_checkup_<날짜>.md`
- 같은 폴더 위의 `startup_items.json` 은 새로 생긴 시작 항목을 찾는 비교용

## 주의
- `--clean` 은 파일을 실제로 지운다. AI 는 교사에게 확인받기 전에 스스로 돌리지 않는다.
- 보고서에는 PC 의 폴더 경로가 들어가므로 저장소에 올리지 않는다.
- 시작 프로그램의 명령 인자는 적지 않는다(토큰이 섞일 수 있음).
- 켜짐/꺼짐은 윈도우 `StartupApproved` 값으로 추정한다(공식 문서가 없는 형식).

## 문서
- [ISSUES.md](ISSUES.md)
