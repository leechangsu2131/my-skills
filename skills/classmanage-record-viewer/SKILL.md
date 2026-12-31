---
name: classmanage-record-viewer
description: 여러 학생이 포함된 수업 기록을 학생별로 나눠 필터링해 보는 웹 앱이다.
metadata:
  category: 학생 기록·평가
  status: 운영
  version: v0.1.0
  summary: 여러 학생이 포함된 수업 기록을 학생별로 나눠 필터링해 보는 웹 앱이다.
---

# classmanage-record-viewer

여러 학생이 포함된 수업 기록을 학생별로 나눠 필터링해 보는 웹 앱이다.
화면은 고유 `id` 순서를 보조 기준으로 기록을 1,000건씩 나눠 읽으며, 페이지 조회가 실패하면 일부 자료를 전체 목록처럼 보여 주지 않는다.

> 이 SKILL.md 는 2026-11-18 문서 정리 때 기존 문서를 바탕으로 만든 요약이다. 실행 방법과 세부 내용은 아래 문서를 본다.

## 문서

- [AGENTS.md](AGENTS.md)
- [CLAUDE.md](CLAUDE.md)
- [README.md](README.md)
- [ISSUES.md](ISSUES.md) — 문제·해결 기록, 진행 중인 일

## 고칠 때

- Supabase 목록은 날짜와 고유 키로 정렬해 페이지 조회한다. 중간 오류면 부분 목록을 정상 결과로 쓰지 않는다. (→ ISSUE-002)
