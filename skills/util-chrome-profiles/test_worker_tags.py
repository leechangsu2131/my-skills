"""작업자 이름표·저장소 현황 해석(화면 없이)."""
import time

import chrome_profiles as cp


def test_worker_name_in():
    assert cp.worker_name_in("[claude-web-163]  ← 이 대괄호 안이 내 작업자 이름이다") == "claude-web-163"
    assert cp.worker_name_in("[claude-web-lee2131@hanmail]") == "claude-web-lee2131@hanmail"
    assert cp.worker_name_in("# 프로젝트 지침: 볼트") is None
    assert cp.worker_name_in("[ 띄어쓰기 있음 ]") is None


def test_worker_name_from_page():
    page = "프로젝트\n깃랩 관리\n지침\n[claude-web-165] ← 이름\n메모리\n나만"
    assert cp.worker_name_from_page(page) == "claude-web-165"
    assert cp.worker_name_from_page("지침\n# 프로젝트 지침: 이창수") is None
    assert cp.worker_name_from_page("대화\n[claude-web-1] 인용") is None   # '지침' 카드 바로 아래가 아니면 안 잡음


def test_parse_worklog_and_short():
    md = ("# 작업 현황\n\n**작업자 일지 마지막 줄 (main)**\n"
          "- ag-1: 2026-11-29 22:51 그만둠 (브랜치 task/x → main)\n"
          "- claude-web-한멜: claude-web-한멜: 2026-11-29 16:23 PR 올림 — S8 guide\n"
          "- claude-web-173: 2026-11-29 21:41 T118 PR 올림 — 쉬는 시간\n"
          "- codex: 2026-11-26 16:10 막힘 — 확인 필요\n\n**다른 절**\n- x: y\n")
    got = cp.parse_worklog(md)
    assert set(got) == {"ag-1", "claude-web-한멜", "claude-web-173", "codex"}
    assert got["claude-web-한멜"].startswith("2026-11-29 16:23 PR 올림")
    assert cp.short_repo(got["codex"]) == "막힘 11-26 16:10"
    today = time.strftime("%Y-%m-%d")
    assert cp.short_repo(f"{today} 09:05 T1 PR 올림") == "PR 올림 09:05"
    assert cp.short_repo("메모만") == "일지"
