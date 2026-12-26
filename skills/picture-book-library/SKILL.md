---
name: picture-book-library
description: 초등 그림책 수업 자료와 개인 서재(책 카드 166권)를 관리한다. 수업에 맞는 책 추천, 책 카드 만들기·고치기, 검색 화면·색인 갱신. 카드는 옵시디언 볼트, PPT 원본은 원드라이브에 있다.
metadata:
  category: 수업·교사 도구
  status: 운영
  summary: 볼트의 책 카드와 원드라이브 수업 자료를 합쳐 책을 추천하고 검색 화면·색인·작업자용 자료 목록을 새로 만든다.
---

# 📚 picture-book-library

원본(PPT·표지)은 클라우드, 관리는 글로 된 카드로 한다. 그래서 원드라이브를 못 보는 웹 작업자도 책을 고르고 카드를 고칠 수 있다.

> 이 서재의 표지·ISBN·내용 데이터는 가족용 그림책 리더 [`personal-storybook-reader`](../personal-storybook-reader/SKILL.md)(구형 폰 표지 인식·낭독)가 **읽기만** 해서 재활용한다. 그 스킬은 이 카드를 고치지 않는다.

## 어디에 무엇이
| 무엇 | 어디 | 누가 고치나 |
|---|---|---|
| 책 카드 | 옵시디언 볼트 `40_자료/그림책/*.md` | 작업자·선생님 (**여기가 원본**) |
| 카드 규칙·까닭·다음 할 일 | 볼트 `40_자료/자료 index.md` | 총괄·작업자 |
| PPT·PDF·활동지·표지 | 학교 원드라이브 `8. 그림책과 서재` | 선생님 |
| `그림책_목록.html`·`.csv`, `그림책_색인.md` (원드라이브), `40_자료/수업자료 목록.md` (볼트) | 저절로 만듦 | 손으로 고치지 않음 |

옛 카드(전 `서재/books/`)는 원드라이브 `_archive/옛카드_books_2026-12-24/` 에 있고 고치지 않는다.

## 할 일
1. **책 추천**: 카드의 `선생님 메모`·`내용`·`학년`을 근거로 고른다. `topics`·`subjects`는 넓게 붙은 값이라 이것만으로 고르지 않는다.
2. **카드 만들기·고치기**: 볼트 `자료 index.md` 의 규칙대로. 볼트에 올리는 절차는 볼트 `WORKER_START.md`. `내용`·`학년`은 예스24 책 소개(ISBN 이 같은 것)를 넣어 제미나이 웹에 맡긴다(`docs/knowhow/specialists.md`).
3. **목록 갱신**: 볼트를 내려받은 뒤 아래를 돌린다. 볼트의 `수업자료 목록.md`가 바뀌면 볼트에 커밋한다.

```powershell
python skills/picture-book-library/scripts/sync_library.py --dry-run   # 무엇이 바뀌는지만
python skills/picture-book-library/scripts/sync_library.py
```

자리가 다른 PC는 중앙 `.env` 의 `PICTURE_BOOK_LIBRARY__LIBRARY_DIR`, `PERSONAL_OBSIDANSYSTEM_MAIN__VAULT` 로 알려 준다. 볼트는 그 경로가 이 PC 에 없으면 옵시디언에 등록된 볼트에서 저절로 찾는다.

## 고칠 때
- 시험: `python -m pytest -q skills/picture-book-library/tests`
- 첫 갱신 전의 목록은 원드라이브 `_archive/목록_2026-12-24/`에 있다.
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
