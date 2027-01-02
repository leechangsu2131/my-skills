"""시험이 진짜 자료 폴더(아이디어 목록·학급 기록·못 넣은 것)를 읽거나 고치지 않게 늘 임시 폴더로 돌린다."""
import pytest


@pytest.fixture(autouse=True)
def _never_real_data(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_SKILLS_DATA_DIR", str(tmp_path / "my-skills-data"))
