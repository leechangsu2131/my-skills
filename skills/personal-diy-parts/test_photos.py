"""python -m pytest -q skills/personal-diy-parts/test_photos.py   (진짜 사진은 쓰지 않는다)"""
import json
import pathlib
import subprocess
import sys

import pytest
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import photos  # noqa: E402


@pytest.fixture
def folder(tmp_path):
    Image.new("RGB", (800, 600), "gray").save(tmp_path / "KakaoTalk_20261226_1.jpg")
    Image.new("RGB", (600, 800), "navy").save(tmp_path / "KakaoTalk_20261226_2.jpg")
    (tmp_path / "KakaoTalk_20261226_1 (1).jpg").write_bytes((tmp_path / "KakaoTalk_20261226_1.jpg").read_bytes())
    return tmp_path


def test_pick_drops_same_photo(folder):
    assert [p.name for p in photos.pick(folder, "20261226")] == ["KakaoTalk_20261226_1.jpg", "KakaoTalk_20261226_2.jpg"]


def test_label_cards_and_tags(folder, tmp_path):
    photos.korean_font(20)  # 글꼴이 없으면 여기서 멈춘다
    card = {"사진": "KakaoTalk_20261226_1.jpg", "큰글": "12V 1A", "작은글": "극성 재기"}
    spec = {
        "표": {"칸": [card, {**card, "돌리기": 90}, card, card]},
        "상자": {"사진": str(folder / "KakaoTalk_20261226_2.jpg"), "이름표": [["센서", 0.5, 0.5]]},
    }
    made = photos.label(spec, folder, tmp_path)
    assert [p.name for p in made] == ["표.jpg", "상자.jpg"]
    assert Image.open(made[0]).size == (photos.CARD * 3, photos.CARD * 2)  # 네 칸이면 두 줄
    tagged = Image.open(made[1])
    assert tagged.size == (600, 800)
    r, g, b = tagged.getpixel((294, 420))  # 이름표의 노란 바탕
    assert r > 200 and g > 180 and b < 140


def test_command_line(folder, tmp_path):
    spec = tmp_path / "이름표.json"
    spec.write_text(json.dumps({"한장": {"사진": "KakaoTalk_20261226_1.jpg", "이름표": [["LED", 0.1, 0.1]]}}, ensure_ascii=False), encoding="utf-8")
    env = {**__import__("os").environ, "MY_SKILLS_DATA_DIR": str(tmp_path / "out")}

    def run(*args):
        cmd = [sys.executable, str(pathlib.Path(photos.__file__)), *args, "--dir", str(folder), "--date", "20261226"]
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)

    done = run("label", str(spec))
    assert done.returncode == 0, done.stderr
    assert pathlib.Path(done.stdout.strip()).is_file()
    assert run("zoom", "1", "0.1", "0.1", "0.5", "0.5").returncode == 0
    assert run("zoom", "9", "0.1", "0.1", "0.5", "0.5").returncode != 0
