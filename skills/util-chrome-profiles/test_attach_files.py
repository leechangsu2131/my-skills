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
    new = ("이 세션에 저장소를 추가하려고 합니다 Owner\xa0 leechangsu2131 Repo\xa0 my-skills Access\xa0 push 거부 한 번 허용")   # 12-24 새 문구(ISSUE-157)
    assert cp.permission_prompt(new) == (cp.REPO_ADD, "leechangsu2131/my-skills push")
    assert cp.permission_prompt("저장소를 추가하려고 했는데 권한이 없었습니다. 허용해 주세요.") is None
    assert cp.permission_choice(cp.REPO_ADD, "leechangsu2131/my-skills push") == "once"
    assert cp.permission_choice(cp.REPO_ADD, "someone/else push") == "ask"
    assert cp.permission_choice(cp.REPO_ADD, "leechangsu2131/my-skills admin") == "ask"
    # 보통 커넥터 요청은 그대로
    assert cp.permission_prompt("Claude가 gitlab 에서 List merge requests 을(를) 사용하려고 합니다") == ("gitlab", "List merge requests")


def test_chip_matches_renamed_by_claude():
    """ISSUE-107: claude.ai 가 붙인 파일 이름을 바꿈 — 괄호 빠짐, 사진 앞에 숫자. 12-15 한멜 8개 중 7개를 '안 됨'으로 봄."""
    assert cp.chip_matches("1797297606277_클래스툴_활용_20261109_3-2_09.jpg", "클래스툴_활용_20261109_3-2_09.jpg")
    assert cp.chip_matches("1797297606276_AIEP 활동결과 캡쳐3.png", "AIEP 활동결과 캡쳐3.png")
    assert cp.chip_matches("화천초등학교-9568 첨부 경상북도교육청 창의인재과 붙임3_서식22026 경북AI배움터 선도교사 예산집행내역.xlsx",
                           "(화천초등학교-9568 (첨부) 경상북도교육청 창의인재과) 붙임3_(서식2)2026 경북AI배움터 선도교사 예산집행내역.xlsx")
    assert not cp.chip_matches("클래스툴_활용_20261109_3-2_09.jpg", "클래스툴_활용_20261109_3-2_08.jpg")
    assert not cp.chip_matches("다른_클래스툴_활용.jpg", "클래스툴_활용.jpg")   # 앞에 붙은 게 숫자가 아니면 다른 파일
    assert not cp.chip_matches("아무거나", "")
