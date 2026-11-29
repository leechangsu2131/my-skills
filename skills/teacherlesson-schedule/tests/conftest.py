import pytest


@pytest.fixture(autouse=True)
def _temp_data_dir(tmp_path, monkeypatch):
    """시험이 교사의 실제 데이터 폴더(실행 기록 등)에 쓰거나 옛 기록 파일을 읽지 않게."""
    monkeypatch.setenv("MY_SKILLS_DATA_DIR", str(tmp_path / "data"))
    try:
        import server
    except ImportError:  # flask·PyMuPDF 가 없으면 서버 시험 자체가 돌지 않음
        return
    monkeypatch.setattr(server, "LEGACY_LOG_FILE", str(tmp_path / "no-legacy.json"), raising=False)
