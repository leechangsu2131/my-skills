"""sync_library.py 시험 — 임시 폴더만 쓴다(원드라이브·실제 볼트 안 건드림)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sync_library as s  # noqa: E402

CARD = """---
type: 자료카드
종류: 그림책            # 설명
title: "용: 이야기"
author: 가
publisher: "나"
topics: [용기, 우정]
subjects: [국어]
보유: 예
학년: "3~4 (AI)"
내용: "용이 친구를 찾는 이야기 (AI)"
자료: {material}
cover:
---
## 선생님 메모
두 번째 장면에서 반응이 좋았다.

## 수업 활용
(아직 없음)
"""


@pytest.fixture
def place(tmp_path):
    root, vault = tmp_path / "lib", tmp_path / "vault"
    (root / "그림책").mkdir(parents=True)
    (vault / "40_자료" / "그림책").mkdir(parents=True)
    (root / "그림책" / "용.pptx").write_bytes(b"x")
    (root / "그림책" / "새 책.pdf").write_bytes(b"x")
    old = [{"title": "용", "path": "그림책/용.pptx", "slides": 12, "thumb": "data:x", "kind": "그림책"},
           {"title": "여름빛", "path": "", "note": "여러 느낌", "kind": "그림책", "ext": "", "slides": None}]
    (root / "그림책_목록.html").write_text(f"<a>const DATA = {json.dumps(old, ensure_ascii=False)};</a>", encoding="utf-8")
    (vault / "40_자료" / "그림책" / "용 이야기.md").write_text(CARD.format(material='"그림책/용.pptx"'), encoding="utf-8")
    return root, vault


def test_card_merges_material_and_keeps_slides(place):
    items = {i["title"]: i for i in s.sync(*place)}
    card = items["용: 이야기"]
    assert (card["kind"], card["slides"], card["owned"], card["ext"]) == ("그림책", 12, True, "PPTX")
    assert card["memo"].startswith("두 번째") and card["use"] == ""
    assert set(items) == {"용: 이야기", "새 책", "여름빛"}


def test_index_is_written_and_new_file_listed_for_workers(place):
    root, vault = place
    s.sync(root, vault)
    index = (root / "그림책_색인.md").read_text(encoding="utf-8")
    listing = (vault / "40_자료" / "수업자료 목록.md").read_text(encoding="utf-8")
    assert "- 내용: 용이 친구를" in index and "- 학년" not in index.split("## 새 책")[1]
    assert "새 책 (PDF)" in listing and "여름빛" in listing and "용: 이야기" not in listing


def test_second_run_changes_nothing_and_dry_run_writes_nothing(place, capsys):
    root, vault = place
    s.sync(root, vault, dry=True)
    assert not (root / "그림책_색인.md").exists()
    s.sync(root, vault)
    capsys.readouterr()
    s.sync(root, vault)
    assert "바뀜" not in capsys.readouterr().out


def test_missing_material_is_reported_not_linked(place, capsys):
    root, vault = place
    (vault / "40_자료" / "그림책" / "용 이야기.md").write_text(CARD.format(material='"그림책/없음.pptx"'), encoding="utf-8")
    card = next(i for i in s.sync(root, vault) if i["card"])
    assert card["path"] == "" and "자료를 못 찾음" in capsys.readouterr().out


def test_stops_without_cards_and_keeps_old_list(place):
    root, vault = place
    before = (root / "그림책_목록.html").read_bytes()
    (vault / "40_자료" / "그림책" / "용 이야기.md").unlink()
    with pytest.raises(SystemExit):
        s.sync(root, vault)
    assert (root / "그림책_목록.html").read_bytes() == before


def test_vault_root_uses_obsidian_when_env_is_other_pc(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    (vault / "40_자료" / "그림책").mkdir(parents=True)
    (tmp_path / "obsidian").mkdir()
    (tmp_path / "obsidian" / "obsidian.json").write_text(
        json.dumps({"vaults": {"a": {"path": str(vault), "open": True}}}), encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(s.skill_env, "env_values", lambda *_: {"VAULT": str(tmp_path / "다른 PC")})
    assert s.vault_root() == vault
    monkeypatch.setattr(s.skill_env, "env_values", lambda *_: {"VAULT": str(tmp_path)})
    assert s.vault_root() == tmp_path
