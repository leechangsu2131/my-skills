---
name: personal-samguk-art
description: 삼국지 14, 삼국지 전략판, 삼국지 전기판, 코에이(KOEI) 등 삼국지 관련 일러스트레이션과 무장 초상화를 웹에서 검색해 수집·정리하는 스킬. "삼국지 일러스트 찾아줘", "관우 그림 수집해줘", "삼국지 14 초상화 모아줘", "삼국지 전략판/전기판 일러스트 구해줘", "코에이 삼국지 그림 찾아와" 같은 요청이 오면 사용한다.
metadata:
  category: 개인·생활
  status: 개발
  version: v0.1.0
  summary: 삼국지 14·삼국지 전략판·삼국지 전기판·코에이 일러스트를 검색해 로컬 갤러리로 수집한다.
---

# 삼국지 일러스트 수집기 (`personal-samguk-art`)

장수 이름이나 주제, 게임 출처(`삼국지 14`, `삼국지 전략판`, `삼국지 전기판`, `코에이`)를 지정하면 웹 이미지 검색과 Koei Wiki(Fandom) API를 통해 일러스트레이션을 찾아 내려받고, 중복 제거·해상도 검사·HTML 갤러리(`index.html`)까지 한 번에 정리한다.

## 언제 쓰나
- 특정 무장(예: 관우, 제갈량, 조조, 여포)의 **삼국지 14 / 전략판 / 전기판 / 코에이** 일러스트를 찾아 저장할 때
- 여러 무장(`--names "유비,관우,장비"`)의 일러스트를 한꺼번에 모을 때
- `personal-samguk-camp` 등 다른 작업의 참고용 레퍼런스 이미지를 수집할 때
- 반대로 AI로 새 그림을 직접 생성해야 하는 경우에는 사용하지 않는다.

## 준비
- 파이썬 3.10+ (`requests`, `Pillow` 필요)
  ```powershell
  pip install requests Pillow
  ```
- 결과물은 기본적으로 `내 문서\my-skills-data\personal-samguk-art\<검색어>\` 아래에 저장된다 (`data_dir()` 사용, Git 저장소에는 올리지 않음).

## 사용법

```powershell
# 기본: 모든 출처(삼국지 14, 전략판, 전기판, 코에이)에서 관우 일러스트 수집
python scripts/collect_art.py "관우"

# 특정 출처만 지정 (rtk14 | sgz | sgzq | koei | wiki | all | custom)
python scripts/collect_art.py "제갈량" --preset rtk14 --limit 12
python scripts/collect_art.py "조조" --preset sgz --limit 10
python scripts/collect_art.py "여포" --preset sgzq --limit 10

# 여러 장수 한 번에 수집
python scripts/collect_art.py --names "유비,관우,장비,조운" --preset rtk14 --limit 5

# 다운로드 없이 검색 결과 URL만 먼저 확인 (--dry-run)
python scripts/collect_art.py "초선" --dry-run

# 최소 해상도 지정 및 수집 후 갤러리(index.html) 바로 열기
python scripts/collect_art.py "주유" --min-width 400 --min-height 400 --open
```

## 주요 옵션
| 옵션 | 설명 | 기본값 |
|------|------|--------|
| `query` | 검색할 무장 이름 또는 키워드 | - |
| `--names` | 쉼표로 구분한 여러 무장 일괄 수집 | - |
| `--preset` | `all`, `rtk14`(삼국지14), `sgz`(전략판), `sgzq`(전기판), `koei`(코에이), `wiki`(Koei Fandom), `custom`(원문 검색) | `all` |
| `--limit` | 프리셋당 최대 저장 개수 | `8` |
| `--min-width`, `--min-height` | 최소 이미지 해상도(px). 작은 아이콘 제외용 | `256` |
| `--out` | 저장 폴더 직접 지정 | `data_dir()/<검색어>` |
| `--dry-run` | 실제 다운로드 없이 후보 URL만 출력 | `false` |
| `--open` | 완료 후 `index.html` 갤러리 브라우저로 열기 | `false` |

## 출력 구조
```text
내 문서\my-skills-data\personal-samguk-art\<검색어>\
├── index.html       # 수집된 이미지를 한눈에 보는 로컬 갤러리
├── manifest.json    # 원본 URL, 출처 프리셋, 해상도, SHA-256 기록
├── 01_rtk14_...jpg
└── 02_sgz_...png
```

## 주의
- 수집한 게임 일러스트는 **개인 감상·참고·분류 용도**로만 사용하며, 외부 재배포나 상업적 이용, Git 저장소 커밋을 하지 않는다.
- 검색 엔진/위키 부하를 막기 위해 요청 사이에 대기 시간을 둔다.

## 문서
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
