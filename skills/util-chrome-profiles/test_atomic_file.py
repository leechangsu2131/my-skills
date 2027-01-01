"""ISSUE-201 — OneDrive 폴더에는 임시 파일을 만들지 않고(한 번에 140ms) 밖에서 써서 한 번에 바꿔 끼운다."""
import os
from pathlib import Path

import pytest

import atomic_file as af
import config_merge


@pytest.fixture
def places(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    cloud = tmp_path / "OneDrive - school" / "data"
    cloud.mkdir(parents=True)
    moved, real = [], os.replace
    monkeypatch.setattr(af.os, "replace", lambda a, b: (moved.append(Path(a)), real(a, b))[1])
    return tmp_path, cloud, moved


def test_onedrive_file_is_staged_outside(places):
    root, cloud, moved = places
    target = cloud / "config.json"
    target.write_text("옛것", encoding="utf-8")
    af.write_text(target, "새것")
    assert target.read_text(encoding="utf-8") == "새것"
    assert not af.in_onedrive(moved[0].relative_to(root)) and [p.name for p in cloud.iterdir()] == ["config.json"]
    assert list((root / "Local" / "my-skills" / "staging").iterdir()) == []


def test_other_folder_keeps_the_old_way(places):
    root, _cloud, moved = places
    af.write_text(root / "local" / "a.json", "글")   # 폴더가 없어도 만든다
    assert (root / "local" / "a.json").read_text(encoding="utf-8") == "글" and moved[0].parent == root / "local"
    assert not (root / "Local" / "my-skills").exists() or os.path.samefile(root / "local", root / "Local")


def test_falls_back_when_it_cannot_move_across(places, monkeypatch):
    root, cloud, _moved = places
    real, tried = os.replace, []

    def replace(a, b):
        tried.append(Path(a))
        if len(tried) == 1:
            raise OSError(17, "다른 드라이브")
        return real(a, b)
    monkeypatch.setattr(af.os, "replace", replace)
    af.write_text(cloud / "config.json", "글")
    assert (cloud / "config.json").read_text(encoding="utf-8") == "글" and tried[1].parent == cloud
    assert list((root / "Local" / "my-skills" / "staging").iterdir()) == []


def test_failed_write_leaves_the_old_file(places, monkeypatch):
    _root, cloud, _moved = places
    target = cloud / "config.json"
    target.write_text("옛것", encoding="utf-8")

    def boom(_a, _b):
        raise PermissionError("잠김")
    monkeypatch.setattr(af.os, "replace", boom)
    with pytest.raises(PermissionError):   # 부른 쪽이 알게 — 예전과 같다
        af.write_text(target, "새것")
    assert target.read_text(encoding="utf-8") == "옛것"


def test_same_directory_fallback_uses_unique_tmp_names_and_cleans_them(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    monkeypatch.setattr(af, "_staging", lambda _path: None)
    names = []
    real = os.replace

    def capture(source, destination):
        names.append(Path(source).name)
        return real(source, destination)

    monkeypatch.setattr(af.os, "replace", capture)
    af.write_text(target, "one")
    af.write_text(target, "two")
    assert len(set(names)) == 2
    assert target.read_text(encoding="utf-8") == "two"
    assert list(tmp_path.iterdir()) == [target]


def test_conflict_stamps_match_each_file(tmp_path):
    cfg = tmp_path / "config.json"
    for name in ("config.json", "config-PC-2.json", "Config-pc.json", "config-PC.txt", "pending-PC.json", "writer-PC-2.json"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    (tmp_path / "config-folder.json").mkdir()
    found = config_merge.conflict_stamps(cfg)
    assert sorted(p.name for p, _ in found) == ["Config-pc.json", "config-PC-2.json"]
    assert all(m == p.stat().st_mtime for p, m in found) and config_merge.conflict_copies(cfg) == [p for p, _ in found]
    assert config_merge.conflict_stamps(tmp_path / "없음" / "config.json") == []
