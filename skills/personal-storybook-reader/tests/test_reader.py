import os
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reader


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    inbox = tmp_path / "audio"
    inbox.mkdir()
    monkeypatch.setattr(reader.skill_env, "data_dir", lambda *a, **k: data)
    monkeypatch.setattr(reader, "audio_dirs", lambda: [inbox])
    monkeypatch.setattr(reader, "library_cards", lambda: ([], tmp_path / "library"))
    return data, inbox


def make_cover(path, seed=2):
    rng = np.random.default_rng(seed)
    image = rng.integers(0, 256, (260, 190, 3), dtype=np.uint8)
    image = cv2.GaussianBlur(image, (3, 3), .5)
    cv2.putText(image, f"BOOK {seed}", (12, 120), cv2.FONT_HERSHEY_SIMPLEX, .8, (255, 255, 255), 2)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    encoded.tofile(str(path))
    return image


def test_title_merge_filters_and_override(sandbox):
    data, inbox = sandbox
    for name, size in [("달각달각 옆으로 걷는 게.m4a", 10), ("달각달각 옆으로 걷는게.m4a", 10), ("골고루 냠냠.m4a", 10), ("골고루 맛있게 냠냠.m4a", 10), ("음성 260115_140717.m4a", 10), ("통화녹음 테스트.m4a", 10), ("1221.m4a", 10), ("회의.m4a", 31 * 1024 * 1024), ("그림책 1221.m4a", 10)]:
        (inbox / name).write_bytes(b"x" * size)
    (data / "books_override.json").write_text('{"exclude":["골고루 냠냠"],"include":["새 책"]}', encoding="utf-8")
    books, excluded, _ = reader.books_data()
    names = [x["title"] for x in books]
    assert sum(reader.norm_title(x) == reader.norm_title("달각달각 옆으로 걷는 게") for x in names) == 1
    assert "골고루 맛있게 냠냠" in names and "골고루 냠냠" not in names
    assert "1221" in names  # 그림책 접두사는 필터를 면제
    assert "새 책" in names
    assert len(excluded) == 5


def test_register_tilted_unknown_flat_corrupt_and_korean_path(sandbox, tmp_path):
    data, _ = sandbox
    korean = tmp_path / "".join(chr(x) for x in (54620,44544,32,49324,51652))
    korean.mkdir()
    source = korean / "cover.png"
    cover = make_cover(source)
    source_before = (source.read_bytes(), source.stat().st_mtime_ns)
    title = "".join(chr(x) for x in (50500,44592,52293))
    assert reader.register_cover(source, title, new=True)[0]
    assert (source.read_bytes(), source.stat().st_mtime_ns) == source_before
    index = reader.build_index()
    transform = cv2.getRotationMatrix2D((95, 130), 17, .78)
    tilted = cv2.warpAffine(cover, transform, (190, 260))
    result = reader.identify_image(tilted, index)
    assert reader.decide(result, .1, .01) == title
    unknown = make_cover(tmp_path / "unknown.png", 9)
    assert reader.decide(reader.identify_image(unknown, index), .30, .10) is None
    flat = np.full((260, 190, 3), 140, np.uint8)
    assert reader.decide(reader.identify_image(flat, index), .1, .01) is None
    with pytest.raises(ValueError, match="사진을 읽을 수 없습니다"):
        reader.load_image(tmp_path / "broken.png")


def test_exif_rotation_is_applied(tmp_path):
    image = Image.new("RGB", (20, 40), (30, 80, 120))
    exif = Image.Exif()
    exif[274] = 6
    path = tmp_path / "회전.jpg"
    image.save(path, exif=exif)
    assert reader.load_image(path).shape[:2] == (20, 40)


def test_changed_cover_only_rebuilds_changed_entry(sandbox, tmp_path):
    data, _ = sandbox
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    make_cover(first, 11)
    make_cover(second, 12)
    reader.register_cover(first, "first book", new=True)
    reader.register_cover(second, "second book", new=True)
    index = reader.build_index()
    import hashlib
    hashes = {e["title"]: hashlib.sha256((data / "index" / e["file"]).read_bytes()).hexdigest() for e in index["entries"]}
    registered_copy = Path(next(e["path"] for e in index["entries"] if e["title"] == "first book"))
    make_cover(registered_copy, 13)
    os.utime(registered_copy, (time.time() + 3, time.time() + 3))
    changed = reader.build_index()
    for entry in changed["entries"]:
        if entry["title"] == "second book":
            assert hashlib.sha256((data / "index" / entry["file"]).read_bytes()).hexdigest() == hashes["second book"]
        else:
            assert hashlib.sha256((data / "index" / entry["file"]).read_bytes()).hexdigest() != hashes["first book"]


def test_missing_audio_folder_and_sources_are_untouched(sandbox, monkeypatch, tmp_path):
    _, inbox = sandbox
    audio = inbox / "그림책 달님안녕.m4a"
    audio.write_bytes(b"recording-do-not-change")
    before = (audio.read_bytes(), audio.stat().st_mtime_ns)
    monkeypatch.setattr(reader, "audio_dirs", lambda: [tmp_path / "없는 폴더"])
    books, _, missing = reader.books_data()
    assert books == [] and missing
    assert (audio.read_bytes(), audio.stat().st_mtime_ns) == before


def test_override_include_keeps_matching_audio_and_prefix_needs_space(sandbox):
    data, inbox = sandbox
    audio = inbox / "1221.m4a"
    audio.write_bytes(b"audio")
    (data / "books_override.json").write_text('{"include":["1221"]}', encoding="utf-8")
    books, _, _ = reader.books_data()
    assert next(b for b in books if b["title"] == "1221")["audio"]["path"] == str(audio)
    assert reader.title_display("그림책 달님") == "달님"
    assert reader.title_display("그림책달님") == "그림책달님"


def test_manifest_rebuilds_when_feature_method_changes(sandbox, tmp_path):
    data, _ = sandbox
    cover = tmp_path / "cover.png"
    make_cover(cover, 81)
    reader.register_cover(cover, "판 번호 책", new=True)
    manifest = data / "index" / "manifest.json"
    old = reader.read_json(manifest, {})
    old["method"] = "orb-old"
    old["version"] = 1
    (data / "index" / old["entries"][0]["file"]).write_bytes(b"old ORB descriptor")
    manifest.write_text(__import__("json").dumps(old), encoding="utf-8")
    index = reader.build_index()
    assert index["method"] == reader.FEATURE_METHOD
    assert index["version"] == reader.FEATURE_VERSION
    entry = reader.read_json(manifest, {})["entries"][0]
    with np.load(data / "index" / entry["file"]) as rebuilt:
        assert rebuilt["desc"].shape[1] == 128


def test_same_photo_registered_again_moves_to_new_title(sandbox, tmp_path, capsys):
    photo = tmp_path / "표지.png"
    picture = cv2.resize(np.random.default_rng(3).integers(0, 255, (40, 30, 3), dtype=np.uint8), (300, 400))
    cv2.imencode(".png", picture)[1].tofile(photo)
    assert reader.register_cover(photo, "잘못 적은 제목", new=True)[0]
    assert reader.register_cover(photo, "맞는 제목", new=True)[0]
    assert "잘못 적은 제목 → 맞는 제목" in capsys.readouterr().out
    assert [row["title"] for row in reader.registered()] == ["맞는 제목"]
    assert reader.decide(reader.identify_image(reader.load_image(photo), reader.load_index())) == "맞는 제목"
    assert reader.norm_title("그림책수업 협의") != reader.norm_title("수업 협의")


def test_broken_cover_is_skipped_and_reports(monkeypatch, sandbox, tmp_path, capsys):
    data, _ = sandbox
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not an image")
    monkeypatch.setattr(reader, "books_data", lambda: ([{"title":"깨진 표지 책","covers":[str(broken)]}], [], []))
    index = reader.build_index(force=True)
    assert index["entries"] == []
    assert "표지 건너뜀" in capsys.readouterr().err


def test_decision_uses_shared_thresholds_and_requires_spread():
    assert reader.decide({"match":{"title":"a","score":14,"coverage":8,"spread_x":100,"spread_y":100,"size":[100,200]},"candidates":[]}) is None
    assert reader.decide({"match":{"title":"a","score":20,"coverage":5,"spread_x":30,"spread_y":80,"size":[100,200]},"candidates":[]}) == "a"
    assert reader.decide({"match":{"title":"a","score":30,"coverage":5,"spread_x":30,"spread_y":80,"size":[100,200]},"candidates":[{"score":30},{"score":21}]}) is None


def test_similar_top_strip_is_not_enough_for_identification(sandbox, tmp_path):
    data, _ = sandbox
    known = make_cover(tmp_path / "known.png", 83)
    rng = np.random.default_rng(84)
    other = rng.integers(0, 256, known.shape, dtype=np.uint8)
    other[:known.shape[0] // 4] = known[:known.shape[0] // 4]
    other_path = tmp_path / "other.png"
    Image.fromarray(cv2.cvtColor(other, cv2.COLOR_BGR2RGB)).save(other_path)
    reader.register_cover(other_path, "다른 책", new=True)
    result = reader.identify_image(known, reader.load_index())
    assert reader.decide(result) is None



def test_large_phone_photo_keeps_coordinates_and_size_on_the_same_scale(sandbox, tmp_path):
    # 폰 사진(긴 쪽 1000 초과)은 줄여서 특징점을 뽑는다. 크기를 원본으로 적으면 일치점이 한 칸에 몰린 것으로 보여 늘 '모름'이 됐다.
    small = tmp_path / "small.png"
    cover = make_cover(small, 5)
    big = tmp_path / "phone.png"
    cv2.imencode(".png", cv2.resize(cover, None, fx=12, fy=12, interpolation=cv2.INTER_CUBIC))[1].tofile(str(big))
    assert reader.register_cover(big, "큰 사진", new=True)[0]
    index = reader.build_index()
    assert max(index["entries"][0]["size"]) == 1000
    shot = cv2.resize(cover, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    assert reader.decide(reader.identify_image(shot, index)) == "큰 사진"
