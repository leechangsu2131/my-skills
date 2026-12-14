"""파일 첨부(ISSUE-105) — 현황판 요청의 files 거르기. 실제 클립보드·창은 건드리지 않는다."""
import chrome_profiles as cp


def test_req_files_filters_and_caps():
    assert cp._req_files({}) == []
    assert cp._req_files({"files": "C:/a.pdf"}) == []            # 목록이 아니면 버림
    assert cp._req_files({"files": ["C:/a.pdf", 3, " ", "C:/b.pdf"]}) == ["C:/a.pdf", "C:/b.pdf"]
    assert len(cp._req_files({"files": [f"C:/{i}.pdf" for i in range(15)]})) == 10


def test_attach_files_reports_missing_without_touching_window(tmp_path):
    assert cp.attach_files(0, None, [str(tmp_path / "없음.pdf")]).startswith("파일이 없음")
