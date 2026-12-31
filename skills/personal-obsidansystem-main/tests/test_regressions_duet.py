"""듀엣 회귀 시험: 이름 충돌·덮어쓰기·CLI 실패·백업 선택."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apply_gemini_recommendations as agr  # noqa: E402
import pkm_batch_apply as batch  # noqa: E402
import pkm_core  # noqa: E402


def test_absorb_excludes_source_and_requires_unique_target(tmp_path):
    vault = tmp_path / "vault"
    source = vault / "00_Inbox" / "compound.md"
    target = vault / "invest" / "compound.md"
    source.parent.mkdir(parents=True); target.parent.mkdir(parents=True)
    source.write_text("inbox body", encoding="utf-8")
    target.write_text("invest note", encoding="utf-8")
    result = agr.absorb_into_target(vault, source, "compound", "compound", False)
    assert result.status == "absorbed"
    assert "inbox body" in target.read_text(encoding="utf-8")
    assert not source.exists()


def test_absorb_ambiguous_target_stops_without_deleting_source(tmp_path):
    vault = tmp_path / "vault"; source = vault / "00_Inbox" / "source.md"
    source.parent.mkdir(parents=True); source.write_text("source body", encoding="utf-8")
    for folder in ("A", "B"):
        p = vault / folder / "target.md"; p.parent.mkdir(); p.write_text(folder, encoding="utf-8")
    result = agr.absorb_into_target(vault, source, "target", "source", False)
    assert result.status == "ambiguous"
    assert source.read_text(encoding="utf-8") == "source body"


def test_absorb_ignores_trash_candidate_and_uses_live_note(tmp_path):
    vault = tmp_path / "vault"; source = vault / "00_Inbox" / "source.md"
    trash = vault / ".trash" / "target.md"; target = vault / "10_NOTE" / "target.md"
    source.parent.mkdir(parents=True); trash.parent.mkdir(parents=True); target.parent.mkdir(parents=True)
    source.write_text("source body", encoding="utf-8")
    trash.write_text("trash body", encoding="utf-8"); target.write_text("live body", encoding="utf-8")
    result = agr.absorb_into_target(vault, source, "target", "source", False)
    assert result.status == "absorbed"
    assert "source body" in target.read_text(encoding="utf-8")
    assert trash.read_text(encoding="utf-8") == "trash body"


def test_batch_move_will_not_overwrite_existing_destination(tmp_path):
    vault = tmp_path / "vault"; vault.mkdir()
    src = vault / "A" / "note.md"; dest = vault / "B" / "note.md"
    dest.parent.mkdir(); dest.write_text("existing", encoding="utf-8")
    src.parent.mkdir(); src.write_text("source", encoding="utf-8")
    result = batch.apply_note(vault, {"stem": "note", "target_folder": "B", "frontmatter": {"domain": "test"}}, {}, False)
    assert result["status"] == "ERROR_DEST_EXISTS"
    assert dest.read_text(encoding="utf-8") == "existing"


def test_restore_backup_ignores_prefix_sibling(tmp_path, monkeypatch):
    vault = tmp_path / "vault"; vault.mkdir(); note = vault / "invest.md"; note.write_text("current", encoding="utf-8")
    backup = tmp_path / "backup"; backup.mkdir(); monkeypatch.setattr(pkm_core, "DEFAULT_BACKUP_ROOT", backup)
    (backup / "invest_20261230_120000.md.bak").write_text("invest backup", encoding="utf-8")
    (backup / "invest_log_20261231_120000.md.bak").write_text("other note", encoding="utf-8")
    pkm_core.restore_backup(note, vault)
    assert note.read_text(encoding="utf-8") == "invest backup"


def test_recommendation_writes_properties_to_file_without_cli(tmp_path, monkeypatch):
    vault = tmp_path / "vault"; note = vault / "inbox" / "source.md"
    note.parent.mkdir(parents=True); note.write_text("body", encoding="utf-8")
    monkeypatch.setattr(agr, "backup_file", lambda *_a: None)
    rec = agr.Recommendation("bundle", "inbox/source.md", "source", "", "test", "", "", "", "", "유지", "high", "", "fp")
    result = agr.apply_recommendation(vault, rec, False)
    assert result.status == "applied"
    text = note.read_text(encoding="utf-8")
    assert "domain: test" in text and "body" in text


def _moving_recommendation():
    return agr.Recommendation("bundle", "inbox/source.md", "source", "", "test", "", "", "", "", "", "high", "", "move-fp")


def _moving_vault(tmp_path, monkeypatch):
    vault = tmp_path / "vault"; source = vault / "inbox" / "source.md"
    source.parent.mkdir(parents=True); source.write_text("original body", encoding="utf-8")
    monkeypatch.setattr(agr, "infer_destination_dir", lambda *_a: vault / "10_NOTE")
    monkeypatch.setattr(agr, "backup_file", lambda *_a: None)
    links = []
    monkeypatch.setattr(agr, "update_links_for_note_change", lambda *_a: links.append("updated") or {"updated_files": 1})
    return vault, source, vault / "10_NOTE" / "source.md", links


def test_move_cli_missing_falls_back_to_verified_file_move_and_updates_links(tmp_path, monkeypatch):
    vault, source, destination, links = _moving_vault(tmp_path, monkeypatch)
    monkeypatch.setattr(agr.subprocess, "run", lambda *_a, **_k: (_ for _ in ()).throw(FileNotFoundError("obsidian missing")))
    result = agr.apply_recommendation(vault, _moving_recommendation(), False)
    assert result.status == "applied"
    assert not source.exists() and destination.exists()
    assert "original body" in destination.read_text(encoding="utf-8")
    assert links == ["updated"]


def test_move_cli_zero_without_move_falls_back_to_file_move(tmp_path, monkeypatch):
    vault, source, destination, links = _moving_vault(tmp_path, monkeypatch)
    monkeypatch.setattr(agr.subprocess, "run", lambda *_a, **_k: SimpleNamespace(returncode=0))
    result = agr.apply_recommendation(vault, _moving_recommendation(), False)
    assert result.status == "applied"
    assert not source.exists() and destination.exists()
    assert links == ["updated"]


def test_move_fallback_write_failure_keeps_original_and_skips_link_update(tmp_path, monkeypatch):
    vault, source, destination, links = _moving_vault(tmp_path, monkeypatch)
    monkeypatch.setattr(agr.subprocess, "run", lambda *_a, **_k: (_ for _ in ()).throw(FileNotFoundError("obsidian missing")))
    real_open = Path.open
    class PartialWriter:
        def __init__(self, path, *args, **kwargs): self.fp = real_open(path, *args, **kwargs)
        def __enter__(self): return self
        def __exit__(self, *_exc): self.fp.close()
        def write(self, content):
            self.fp.write(content[:8])
            raise OSError("disk full")
    def fail_during_destination_write(path, *args, **kwargs):
        if path == destination:
            return PartialWriter(path, *args, **kwargs)
        return real_open(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", fail_during_destination_write)
    result = agr.apply_recommendation(vault, _moving_recommendation(), False)
    assert result.status == "move_failed"
    assert source.read_text(encoding="utf-8") == "original body"
    assert not destination.exists() and links == []
    assert result.status not in agr.STATE_PROCESSED_STATUSES
