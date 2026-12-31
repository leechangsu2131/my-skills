"""시험이 진짜 데이터 폴더(state.json·전사 기록)를 고치지 않게 늘 임시 폴더로 돌린다.

2026-12-31 에 prep() 을 부르는 시험이 진짜 state.json 을 덮어써, 처리한 녹음이 노션·볼트에 한 번 더 들어갔다.
"""
import pytest


@pytest.fixture(autouse=True)
def _never_real_data(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_SKILLS_DATA_DIR", str(tmp_path / "my-skills-data"))
