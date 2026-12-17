import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pc_checkup as pc  # noqa: E402

NOW = time.time()


def age(path, days):
    t = NOW - days * pc.DAY
    os.utime(path, (t, t))


def make_repo(base, days=200):
    repo = base / "old-repo"
    repo.mkdir(parents=True)
    env = {**os.environ, "GIT_AUTHOR_DATE": f"{int(NOW - days * pc.DAY)} +0900",
           "GIT_COMMITTER_DATE": f"{int(NOW - days * pc.DAY)} +0900"}
    (repo / "a.txt").write_text("a", encoding="utf-8")
    for args in (["init", "-q"], ["add", "a.txt"],
                 ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, env=env)
    age(repo / "a.txt", days)
    return repo


def run(tmp_path, *args, items=None, **kw):
    report = pc.main([str(tmp_path / "repos"), *args], out_dir=tmp_path / "out",
                     temp_dir=tmp_path / "temp", reader=lambda: items, now=NOW, **kw)
    return report.read_text(encoding="utf-8")


def test_old_big_repo_and_pack_junk(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "BIG", 10)
    repo = make_repo(tmp_path / "repos")
    (repo / ".git" / "objects" / "pack" / "tmp_pack_abc").write_bytes(b"x" * 2048)
    text = run(tmp_path)
    assert "⚠ 오래되고 큼" in text
    assert "원격 없음" in text
    assert f"| {repo} | 2.0 KB |" in text


def test_recent_repo_is_not_marked(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "BIG", 10)
    make_repo(tmp_path / "repos", days=1)
    assert "⚠ 오래되고 큼" not in run(tmp_path)


def test_startup_missing_and_new(tmp_path):
    exe = tmp_path / "ok app.exe"
    exe.write_text("", encoding="utf-8")
    items = [{"source": "HKCU Run", "name": "ok", "command": f'"{exe}" --key SECRETVALUE', "enabled": True},
             {"source": "HKCU Run", "name": "gone", "command": str(tmp_path / "gone.exe") + " /s",
              "enabled": False}]
    first = run(tmp_path, items=items[:1])
    assert "🆕" not in first and "SECRETVALUE" not in first
    second = run(tmp_path, items=items)
    assert "⚠ 파일 없음 🆕 | HKCU Run | gone | 꺼짐" in second
    assert "|  | HKCU Run | ok | 켜짐" in second


def test_unreadable_startup_keeps_previous_list(tmp_path):
    run(tmp_path, items=[{"source": "s", "name": "n", "command": "", "enabled": True}])
    run(tmp_path, items=None)
    assert "s|n" in (tmp_path / "out" / "startup_items.json").read_text(encoding="utf-8")


def test_temp_is_deleted_only_with_clean(tmp_path):
    temp = tmp_path / "temp"
    temp.mkdir()
    old, new = temp / "old.tmp", temp / "new.tmp"
    for f, days in ((old, 30), (new, 1)):
        f.write_text("x", encoding="utf-8")
        age(f, days)
    repo = make_repo(tmp_path / "repos")
    before = sorted(p for p in tmp_path.rglob("*") if "out" not in p.parts)
    assert "1개" in run(tmp_path)
    assert sorted(p for p in tmp_path.rglob("*") if "out" not in p.parts) == before
    run(tmp_path, "--clean")
    assert not old.exists() and new.exists() and (repo / "a.txt").exists()


def test_temp_link_is_not_followed(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("x", encoding="utf-8")
    age(outside / "keep.txt", 30)
    (tmp_path / "temp").mkdir()
    try:
        os.symlink(outside, tmp_path / "temp" / "link", target_is_directory=True)
    except OSError:
        return
    run(tmp_path, "--clean")
    assert (outside / "keep.txt").exists()


def test_old_node_modules(tmp_path):
    project = tmp_path / "repos" / "p"
    deps = project / "node_modules"
    deps.mkdir(parents=True)
    (project / "package.json").write_text("{}", encoding="utf-8")
    age(project / "package.json", 200)
    age(deps, 200)
    assert str(deps) in run(tmp_path)


def test_startup_approved_flag():
    assert pc.approved_enabled(b"\x02\x00") is True
    assert pc.approved_enabled(b"\x03\x00") is False
    assert pc.approved_enabled(None) is None
