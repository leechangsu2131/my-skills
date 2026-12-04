"""ISSUE-066: 공유 설정은 한 번에 한 PC 만 저장."""
import writer_lock as wl


def test_decide():
    w = {"pc": "A", "config_hash": "h1"}
    assert wl.decide(None, False, "B", 999, "x", 0) == "take"          # writer.json 없음 — 처음
    assert wl.decide(None, True, "B", 0, "x", 0) == "reader"           # 있는데 못 읽음(쓰는 중)
    assert wl.decide(w, True, "A", 999, "x", 0) == "writer"
    assert wl.decide(w, True, "B", 999, "h1", 0) == "reader"           # B 앞에 사람이 없음
    assert wl.decide(w, True, "B", 5, "h1", 0) == "take"               # 사람이 B 를 씀 + A 마지막 저장이 내려옴
    assert wl.decide(w, True, "B", 5, "old", 10) == "wait"             # 아직 안 내려옴
    assert wl.decide(w, True, "B", 5, "old", wl.SYNC_WAIT_SEC) == "take"   # 3분 기다려도 안 오면 넘겨받음


def test_writer_file_roundtrip(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text("{}", encoding="utf-8")
    path = wl.writer_path(cfg)
    assert path.name == "writer.json" and wl.read_writer(path) is None
    wl.write_writer(path, "PC", wl.file_hash(cfg))
    data = wl.read_writer(path)
    assert data["pc"] == "PC" and data["config_hash"] == wl.file_hash(cfg) != ""
    assert wl.file_hash(tmp_path / "없음.json") == ""
