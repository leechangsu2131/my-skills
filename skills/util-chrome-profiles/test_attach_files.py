"""파일 첨부(ISSUE-105) — 현황판 요청의 files 거르기. 실제 클립보드·창은 건드리지 않는다."""
import chrome_profiles as cp


def test_req_files_filters_and_caps():
    assert cp._req_files({}) == []
    assert cp._req_files({"files": "C:/a.pdf"}) == []            # 목록이 아니면 버림
    assert cp._req_files({"files": ["C:/a.pdf", 3, " ", "C:/b.pdf"]}) == ["C:/a.pdf", "C:/b.pdf"]
    assert len(cp._req_files({"files": [f"C:/{i}.pdf" for i in range(15)]})) == 10


def test_attach_files_reports_missing_without_touching_window(tmp_path):
    assert cp.attach_files(0, None, [str(tmp_path / "없음.pdf")]).startswith("파일이 없음")


def test_repo_add_prompt_allowed_once_only_for_teacher_repos():
    """ISSUE-106: '이 세션에 리포지토리를 추가하려고 합니다' 창(거부 / 한 번 허용) — 12-14 176 이 여기서 멈춤."""
    text = ("T123 시작합니다. Claude가 이 세션에 리포지토리를 추가하려고 합니다 요청 입력 Owner\xa0leechangsu2131 "
            "Repo\xa0my-skills Access\xa0push 거부 한 번 허용")
    assert cp.permission_prompt(text) == (cp.REPO_ADD, "leechangsu2131/my-skills push")
    assert cp.permission_choice(cp.REPO_ADD, "leechangsu2131/my-skills push") == "once"
    assert cp.permission_choice(cp.REPO_ADD, "someone/else push") == "ask"
    assert cp.permission_choice(cp.REPO_ADD, "leechangsu2131/my-skills admin") == "ask"
    # 보통 커넥터 요청은 그대로
    assert cp.permission_prompt("Claude가 gitlab 에서 List merge requests 을(를) 사용하려고 합니다") == ("gitlab", "List merge requests")
