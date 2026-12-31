from pathlib import Path


def test_destructive_temp_clear_script_is_absent():
    skill_dir = Path(__file__).resolve().parents[1]
    assert not (skill_dir / "temp_clear.py").exists()
