import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import youtube_likes as y

A, B, C = "aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(y, "folder", lambda: tmp_path)
    (tmp_path / "caps").mkdir()
    return tmp_path


def test_rows_split_length_and_skip_buttons():
    url = "https://www.youtube.com/watch?v={}&list=LL&index=1"
    links = [(url.format(A), "hidden 모두 재생"), (url.format(A), "11분 38초"), (url.format(A), "집에서 부품 놓기 11분 38초"),
             (url.format(B), "2027년 전망"), ("https://www.youtube.com/watch?v=" + C, "목록 밖 영상")]
    rows = y.rows_from(links, ["집에서 부품 놓기 11분 38초", "집에서 부품 놓기", "채널이름"])
    assert rows == [{"id": A, "title": "집에서 부품 놓기", "length": "11분 38초", "channel": "채널이름"},
                    {"id": B, "title": "2027년 전망", "length": "", "channel": ""}]


def test_merge_puts_new_first_and_keeps_first_seen():
    old = [{"id": A, "title": "가", "seen": "2026-12-01"}, {"id": B, "title": "나", "seen": "2026-12-01"}]
    out = y.merge(old, [{"id": C, "title": "다"}, {"id": A, "title": "가"}], "2026-12-24")
    assert [(r["id"], r["seen"]) for r in out] == [(C, "2026-12-24"), (A, "2026-12-01"), (B, "2026-12-01")]


def test_vault_ids_reads_all_link_shapes(tmp_path):
    (tmp_path / "노트.md").write_text(f"https://youtu.be/{A}?si=1 https://www.youtube.com/watch?app=m&v={B} youtube.com/shorts/{C}", encoding="utf-8")
    assert y.vault_ids(tmp_path) == {A, B, C}


def test_sorted_rows_takes_chosen_kind_without_low(box, monkeypatch):
    monkeypatch.setattr(y, "new_rows", lambda: [{"id": A, "title": "가"}, {"id": B, "title": "나"}, {"id": C, "title": "다"}])
    (box / "sort1.out").write_text(f"인사말\n{A}\tDIY\t상\t까닭\n{B}\tDIY\t하\t까닭\n{C}\t투자\t중\t까닭\n", encoding="utf-8")
    assert [r["id"] for r in y.sorted_rows(["DIY"])] == [A]


def test_caption_drops_repeats_and_marks_minutes():
    vtt = ("WEBVTT\nKind: captions\n\n00:00:01.000 --> 00:00:03.000\n안녕<00:00:02.000><c> 하세요</c>\n\n"
           "00:00:03.000 --> 00:00:04.000\n안녕 하세요\n\n00:01:05.000 --> 00:01:06.000\n다음")
    assert y.caption_text(vtt) == "[00:00:01] 안녕 하세요 \n[00:01:05] 다음"


def test_briefs_split_and_mark_missing_caption(box):
    (box / "caps" / f"{A}.info.json").write_text(json.dumps({"channel": "채널"}), encoding="utf-8")
    made = y.write_briefs([{"id": A, "title": "가"}] * 7, "DIY", short=False)
    assert [p.name for p in made] == ["DIY1.md", "DIY2.md"]
    text = made[0].read_text(encoding="utf-8")
    assert "채널: 채널" in text and "자막(): 없음" in text and "### [id]" in text


def test_note_links_times_and_refuses_missing(box):
    (box / "DIY1.out").write_text(f"### [{A}] 제목 [가]\n- 한 줄: 설명 [00:01:05]\n[util-ai-delegate] engine=agy\n", encoding="utf-8")
    (box / "AI1.out").write_text(f"- [{B}] 짧은 제목 — 무엇: 설명 [00:00:00]\n", encoding="utf-8")
    text = y.note_body({"첫 절": [A, B]}, y.answers())
    assert "### 제목 (가)" in text and f"[00:01:05](https://www.youtube.com/watch?v={A}&t=65s)" in text
    assert f"- **[짧은 제목](https://www.youtube.com/watch?v={B})**" in text and "util-ai-delegate" not in text
    with pytest.raises(SystemExit):
        y.note_body({"첫 절": [C]}, y.answers())


def test_sorted_rows_can_split_by_value(box, monkeypatch):
    monkeypatch.setattr(y, "new_rows", lambda: [{"id": A, "title": "가"}, {"id": B, "title": "나"}])
    (box / "sort1.out").write_text(f"{A}\t투자\t상\t까닭\n{B}\t투자\t중\t까닭\n", encoding="utf-8")
    assert [r["id"] for r in y.sorted_rows(["투자"], "상")] == [A]
    assert [r["id"] for r in y.sorted_rows(["투자"], "중")] == [B]


def test_invest_brief_asks_for_assumption_and_disproof_not_things_to_build(box):
    made = y.write_briefs([{"id": A, "title": "가"}] * 4, "투자상", short=False, invest=True)
    text = made[0].read_text(encoding="utf-8")
    assert [p.name for p in made] == ["투자상1.md", "투자상2.md"]
    assert "숨은 가정" in text and "틀렸다고 볼 신호" in text and "나오는 장비" not in text


def test_new_rows_uses_open_vault_when_env_path_is_another_pc(box, tmp_path, monkeypatch):
    import collect
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "노트.md").write_text(f"https://youtu.be/{A}", encoding="utf-8")
    monkeypatch.setattr(collect, "vault_path", lambda: vault)
    monkeypatch.setattr(y, "load_likes", lambda: [{"id": A}, {"id": B}])
    assert [r["id"] for r in y.new_rows()] == [B]


def test_diy_brief_asks_for_every_method_with_result(box):
    made = y.write_briefs([{"id": A, "title": "가"}] * 4, "DIY", short=False, diy=True)
    text = made[0].read_text(encoding="utf-8")
    assert len(made) == 2 and "- 방법:" in text and "❌" in text and "- 핵심:" not in text
    assert "까닭은 영상에 나올 때만" in text


def test_diy_method_lines_survive_into_note(box):
    body = f"### [{A}] 너트 심기\n- 한 줄: 요령\n- 방법:\n  - **조금 남기고 누르기** → 평평하다 [00:04:21]\n    1. 달군다\n  - ❌ 끝까지 밀기\n"
    (y.folder() / "DIY9.out").write_text(body, encoding="utf-8")
    got = y.answers()[A]
    assert got[0] and "1. 달군다" in got[2] and "❌ 끝까지 밀기" in got[2]
    note = y.note_body({"절": [A]}, {A: got})
    assert "&t=261s" in note
    assert "- 한 줄: 요령\n\n> [!note]- 방법" in note and "\n>     1. 달군다\n" in note   # 한 줄 소개만 보이고 나머지는 접힘
