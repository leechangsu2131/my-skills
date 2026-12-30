---
name: util-edusearch-main
description: 인디스쿨·수업나누리 등에서 수집한 교육 자료를 내 PC의 로컬 검색 DB로 모아 한 번에 검색하는 개인용 스크래퍼+검색 시스템.
metadata:
  category: 공통 유틸
  status: 운영
  summary: 인디스쿨·수업나누리 등에서 수집한 교육 자료를 내 PC의 로컬 검색 DB로 모아 한 번에 검색하는 개인용 스크래퍼+검색 시스템.
---

# util-edusearch-main

인디스쿨·수업나누리 등에서 수집한 교육 자료를 내 PC의 로컬 검색 DB로 모아 한 번에 검색하는 개인용 스크래퍼+검색 시스템.

> 이 SKILL.md 는 2026-11-18 문서 정리 때 기존 문서를 바탕으로 만든 요약이다. 실행 방법과 세부 내용은 아래 문서를 본다.

## 인디스쿨에서 찾아 받기 (지금 되는 길: Aside)

`indischool_scraper.py` 는 중앙 `.env` 에 `INDISCHOOL_ID/PW` 가 있어야 돌고 첨부는 못 받는다. 첨부까지 필요하면 이 PC 작업자(`delegate.py run --engine agy --full --once`)에게 Aside 로 맡긴다(→ ISSUE-001).

1. **어느 프로필로 로그인돼 있는지 먼저 여쭙는다.** 로그아웃이면 멈추고 로그인만 부탁한다. 다른 사람 계정은 그 일에 허락받은 때만 쓴다.
2. `disconnected` 면 `aside host profiles --host local` → `Aside.exe --profile-directory="<폴더>" --no-startup-window`(창 안 뜸).
3. 검색 주소: `https://indischool.com/search?query=<검색어>&type=post&order_by=latest&page=<n>`. 정확도·최신순을 모두 보고 조회수·날짜·첨부 확장자로 고른다.
4. 첨부 `/files?id=…` 는 확인 화면이다. 새 탭으로 열어 '내려받기'를 누르고, `다운로드` 폴더에 받아진 것을 옮긴다(`saveAs` 는 `Path escapes Project and session roots` 로 막힘).
5. 지시서에 받을 개수(3~5개)와 견줌표(제목·주소·날짜·조회수·짜임)를 적는다. 글쓰기·추천·쪽지는 금지.

## 문서

- [README.md](README.md)
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일
