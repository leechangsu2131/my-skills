import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect  # noqa: E402

CLOVA = """음성 261204_141043
2026.12.04 Fri PM 2:10 ・ 95분

참석자 1 00:00
오늘은 질문 설계에 대해 이야기하겠습니다.

참석자 2 00:15
네 좋습니다.

참석자 1 01:02
질문을 바꾸면 수업이 바뀝니다.
"""

NOTE = """```markdown
---
kind: 강의
domain: 수업 (판별)
engine: concept
topic: [질문 설계]
type: 리소스
민감: false
---
# 질문을 설계하면 수업이 깊어진다

## 한 줄 요약
요약
```"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    data = tmp_path / "data" / "personal-knowledge-inbox"
    data.mkdir(parents=True)
    kakao, down, vault = tmp_path / "kakao", tmp_path / "down", tmp_path / "vault"
    for d in (kakao, down, vault):
        d.mkdir()
    monkeypatch.setattr(collect, "data_dir", lambda: data)
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__KAKAO_DIR", str(kakao))
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__DOWNLOADS", str(down))
    monkeypatch.delenv("PERSONAL_KNOWLEDGE_INBOX__DROP", raising=False)
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUDIO", "clova")
    return {"data": data, "kakao": kakao, "down": down, "vault": vault}


def test_looks_like_clova():
    assert collect.looks_like_clova(CLOVA)
    assert not collect.looks_like_clova("장보기\n우유\n계란 2:30\n")


def test_docx_read(tmp_path):
    p = tmp_path / "a.docx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("word/document.xml", '<w:document><w:body><w:p><w:r><w:t>참석자 1 00:00</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t xml:space="preserve">A &amp; B</w:t></w:r></w:p></w:body></w:document>')
    assert collect.read_text_file(p) == "참석자 1 00:00\nA & B"


def test_keep_hash_same_for_takeout_and_web():
    takeout = collect.keep_hash("장보기", "- [ ] 우유\n- [x] 계란\n- 링크: [x](http://a)")
    web = collect.keep_hash("장보기", "우유\n계란")
    assert takeout == web


def test_parse_keep_table():
    rows = collect.parse_keep_table("| 번호 | 판정 | 제안 제목 | domain | 이유 |\n|---|---|---|---|---|\n"
                                    '| 1 | 승격 | "질문이 사고를 만든다" | 사고 | 이어짐 |\n| 2 | 버림 | - | 자기 | 할 일 |')
    assert rows[1] == {"verdict": "승격", "title": "질문이 사고를 만든다", "domain": "사고", "reason": "이어짐"}
    assert rows[2]["verdict"] == "버림"


def test_prep_clova_flow_and_apply(env):
    audio = env["kakao"] / "음성 261204_141043.m4a"
    audio.write_bytes(b"x")
    (env["kakao"] / "통화 녹음 누구_1.m4a").write_bytes(b"x")
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None)
    rec = [i for i in st["items"] if i["kind"] == "녹음"]
    assert len(rec) == 1 and rec[0]["status"] == "클로바 대기"   # 통화 녹음은 뺌

    (env["down"] / "음성 261204_141043.txt").write_text(CLOVA, encoding="utf-8")
    (env["down"] / "메모.txt").write_text("그냥 글", encoding="utf-8")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None)
    rec = [i for i in st["items"] if i["kind"] == "녹음"]
    assert len(rec) == 1, "받아쓴 글이 기다리던 녹음 줄에 붙어야 함"
    assert rec[0]["status"] == "대기" and rec[0]["title"] == "질문을 설계하면 수업이 깊어진다"
    assert rec[0]["domain"] == "수업"

    collect.prep(st, ask=lambda f, p: pytest.fail("다시 요약하면 안 됨"), log=lambda m: None)

    done = collect.apply_items(st, [rec[0]["no"]], env["vault"], today="2026-12-06")
    note = (env["vault"] / "00_Inbox" / done[0]).read_text(encoding="utf-8")
    assert note.startswith("---\ndomain: 수업\nengine: concept\ntopic: [질문 설계]\ntype: 리소스\nsource: 강의 녹음")
    assert "kind:" not in note and "# 질문을 설계하면" in note
    assert collect.apply_items(st, [rec[0]["no"]], env["vault"]) == []   # 두 번 넣지 않음


def test_keep_web_new_only(env, tmp_path, monkeypatch):
    old = env["data"].parent / "personal-obsidansystem-main" / "keep" / "20261121_061024" / "notes"
    old.mkdir(parents=True)
    (old / "0001.md").write_text("---\nsource: google-keep\n---\n\n# 옛 메모\n\n예전에 본 것\n", encoding="utf-8")
    data = {"notes": [{"title": "옛 메모", "text": "예전에 본 것", "items": [], "labels": []},
                      {"title": "", "text": "질문이 사고를 만든다", "items": [], "labels": ["생각"]},
                      {"title": "장보기", "text": "", "items": [{"text": "우유", "checked": False}], "labels": []}]}
    (env["down"] / "keep-2026-12-06_2100.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    seen_prompts = []

    def ask(f, p):
        seen_prompts.append(Path(f).read_text(encoding="utf-8"))
        return "| 1 | 승격 | 질문이 사고를 만든다 | 사고 | 이어짐 |\n| 2 | 버림 | 장보기 | 자기 | 할 일 |"
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=ask, log=lambda m: None)
    keep = [i for i in st["items"] if i["kind"] == "Keep"]
    assert [i["verdict"] for i in keep] == ["승격", "버림"]
    assert "옛 메모" not in seen_prompts[0]
    done = collect.apply_items(st, [keep[0]["no"]], env["vault"])
    note = (env["vault"] / "00_Inbox" / done[0]).read_text(encoding="utf-8")
    assert "domain: 사고" in note and 'labels: ["생각"]' in note and "# 질문이 사고를 만든다" in note


def test_failed_summary_kept_for_retry(env):
    (env["down"] / "강의.txt").write_text(CLOVA, encoding="utf-8")
    st = collect.load_state(env["data"] / "state.json")

    def boom(f, p):
        raise RuntimeError("quota")
    collect.prep(st, ask=boom, log=lambda m: None)
    assert st["items"][0]["status"] == "요약 실패"
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None)
    assert st["items"][0]["status"] == "대기"


def test_plan_hides_sensitive_title(env):
    st = collect.load_state(env["data"] / "state.json")
    collect.add_item(st, kind="녹음", source="a", title="비밀 회의", sensitive=True)
    assert "비밀 회의" not in collect.plan_table(st)


def test_bookmarklet_is_one_ascii_line():
    url = collect.bookmarklet()
    assert url.startswith("javascript:(function") and url.isascii() and "\n" not in url and "#" not in url


@pytest.mark.skipif(not __import__("shutil").which("node"), reason="node 없음")
def test_bookmarklet_parses_in_node():
    js = (Path(collect.__file__).parent / "keep_bookmarklet.js").read_text(encoding="utf-8")
    r = subprocess.run(["node", "--check", "-"], input=js, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
