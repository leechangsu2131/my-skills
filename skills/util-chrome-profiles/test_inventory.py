"""가진 스킬·프로젝트 목록(ISSUE-254) — tmp_path 의 진짜 git 저장소로. 드라이브·네트워크는 안 쓴다."""
import json
import subprocess
import zipfile

import pytest

import inventory as inv

FRONT = {
    "teacher-plain": "---\nname: plain\ndescription: 한 줄 설명으로 퀴즈를 만든다. 둘째 문장.\n---\n본문",
    "personal-fold": "---\nname: fold\ndescription: >-\n  여러 줄로 적은 설명의\n  첫 문장이다.\nmetadata:\n  category: education\n---\n",
    "util-dq": '---\nname: "dq"\ndescription: "따옴표 \\"안\\" 의 설명을 그대로 읽는다."\n---\n',
    "admin-sq": "---\nname: 'sq'\ndescription: '작은따옴표 ''안'' 의 설명을 읽는다.'\nmetadata:\n  category: 학교 행정\n---\n",
    "homepage-broken": "---\nname: broken\ndescription: 닫는 줄이 없다\n",
}


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "-c", "core.autocrlf=false", *args], check=True, capture_output=True)


def _write(repo, path, text):
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


def _publish(repo, message="c", what="-A"):
    _git(repo, "add", what)
    _git(repo, "commit", "-m", message)
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "my-skills"
    root.mkdir()
    _git(root, "init")
    for folder, text in FRONT.items():
        _write(root, f"skills/{folder}/SKILL.md", text)
    _write(root, "skills/teacher-plain/references/a.md", "참고")
    _write(root, ".gitignore", ".env\n")
    _publish(root)
    _write(root, "skills/teacher-plain/.env", "SECRET=1")       # 작업 폴더에만
    _write(root, "skills/teacher-plain/result.txt", "결과물")
    return root


def _by_folder(repo):
    return {r["dir"].split("/")[1]: r for r in inv.skills({"my-skills": repo})}


def test_korean_summary_is_shown_and_searchable():
    text = ("---\nname: util-x\ndescription: Clips long videos into short ones for class.\nmetadata:\n"
            "  summary: >-\n    긴 영상을 수업용으로 짧게 자른다.\n    자막도 만든다.\n  category: 공통\n---\n")
    row = inv._row("r", ".", "util-x", text)
    assert row["what"] == "긴 영상을 수업용으로 짧게 자른다."
    assert row["desc"].startswith("Clips") and row["category"] == "공통"
    assert inv.find("자막", [row], ("name", "what", "desc", "summary")) == [row]


def test_reads_four_front_matter_shapes_and_keeps_broken_line(repo):
    rows = _by_folder(repo)
    assert set(rows) == set(FRONT)
    assert (rows["teacher-plain"]["name"], rows["teacher-plain"]["what"]) == ("plain", "한 줄 설명으로 퀴즈를 만든다.")
    assert rows["personal-fold"]["desc"] == "여러 줄로 적은 설명의 첫 문장이다."
    assert rows["util-dq"]["name"] == "dq" and rows["util-dq"]["desc"] == '따옴표 "안" 의 설명을 그대로 읽는다.'
    assert rows["admin-sq"]["name"] == "sq" and rows["admin-sq"]["desc"] == "작은따옴표 '안' 의 설명을 읽는다."
    assert (rows["homepage-broken"]["name"], rows["homepage-broken"]["desc"]) == ("homepage-broken", "")
    assert [rows[f]["category"] for f in ("teacher-plain", "personal-fold", "admin-sq", "homepage-broken")] == \
        ["수업·교사 도구", "개인·생활", "학교 행정", "홈페이지"]
    assert rows["teacher-plain"]["id"] == "my-skills/teacher-plain" and rows["teacher-plain"]["path"] == repo


def test_published_change_is_reread(repo):
    _by_folder(repo)
    _write(repo, "skills/util-dq/SKILL.md", "---\nname: dq2\n---\n")
    _publish(repo)
    assert _by_folder(repo)["util-dq"]["name"] == "dq2"


CFG = {
    "project_ids": {"s": {"수업": "p1", "수업 자료": "p1", "보고": "p2", "가" * 41: "p3", "새 채팅": "p4",
                          "Plugins": "p5", "수납장 만들기": "p6"}},
    "chat_history": {"s": {
        "u1": {"title": "가", "project": "수업 자료", "seen": "2026-12-20"},
        "u2": {"title": "수납장 만들기", "project": "", "seen": "2026-12-21"},
        "u3": {"title": "나", "project": "보고", "seen": "2026-12-24"}}},
}


def test_projects_merge_same_address_and_mark_doubtful():
    rows = {r["pid"]: r for r in inv.projects(CFG, "s")}
    assert (rows["p1"]["title"], rows["p1"]["aliases"], rows["p1"]["chats"]) == ("수업 자료", ["수업"], 1)
    assert [p for p, r in rows.items() if r["doubt"]] and {p for p, r in rows.items() if r["doubt"]} == {"p3", "p4", "p5", "p6"}
    assert inv.projects(CFG, "s")[0]["pid"] == "p2"
    assert inv.projects(CFG, "없는 계정") == []


def test_find_all_words_names_first():
    items = [{"name": "other", "desc": "퀴즈 만들기"}, {"name": "Quiz 퀴즈", "desc": "만들기"}]
    assert [i["name"] for i in inv.find("퀴즈", items, ("name", "desc"))] == ["Quiz 퀴즈", "other"]
    assert inv.find("quiz 만들기", items, ("name", "desc")) == [items[1]]
    assert inv.find("  ", items, ("name",)) == items


def test_usage_keeps_recent_three():
    sent = [{"dt": f"2026-12-0{i} 10:00", "name": n, "ok": True, "skills": ["skills/x"]}
            for i, n in enumerate("가나다라", 1)]
    sent.append({"dt": "2026-12-09 10:00", "name": "실패", "ok": False, "skills": ["skills/x"]})
    assert inv.usage(sent) == {"skills/x": [("라", "12-04"), ("다", "12-03"), ("나", "12-02")]}


def test_reference_words_or_files():
    a, b = {"repo": "r", "dir": "skills/a"}, {"repo": "o", "dir": "skills/b"}
    assert inv.reference([a], "r") == ("먼저 저장소의 `skills/a/SKILL.md` 를 읽고 그대로 따라 주세요.", [])
    assert inv.reference([b], "r") == ("붙인 `b.zip` 의 SKILL.md 를 먼저 읽고 그대로 따라 주세요.", [b])


def test_pack_holds_only_committed_files(repo, tmp_path):
    zip_path = inv.pack(_by_folder(repo)["teacher-plain"], tmp_path / "out")
    names = zipfile.ZipFile(zip_path).namelist()
    assert zip_path.name == "teacher-plain.zip" and "teacher-plain/SKILL.md" in names
    assert "teacher-plain/references/a.md" in names
    assert not any(".env" in n or "result" in n for n in names)


def test_pack_refuses_unpushed(repo, tmp_path):
    with pytest.raises(ValueError, match=inv.NOT_PUSHED):
        inv.pack({"path": repo, "dir": "skills/util-new"}, tmp_path)


def test_export_skips_unchanged_and_redoes_changed(repo, tmp_path):
    out = tmp_path / "drive"
    first = inv.export(inv.skills({"my-skills": repo}), out)
    assert first == {"new": 5, "same": 0, "failed": []}
    assert inv.export(inv.skills({"my-skills": repo}), out) == {"new": 0, "same": 5, "failed": []}
    _write(repo, "skills/util-dq/SKILL.md", "---\nname: dq\ndescription: 고친 설명이다.\n---\n")
    _publish(repo, what="skills/util-dq/SKILL.md")
    assert inv.export(inv.skills({"my-skills": repo}), out) == {"new": 1, "same": 4, "failed": []}
    text = (out / "스킬 목록.md").read_text(encoding="utf-8")
    assert "원본은 저장소" in text and "teacher-plain.zip" in text
    assert json.loads((out / "목록.json").read_text(encoding="utf-8"))["repos"]


def test_export_goes_on_after_one_failure(repo, tmp_path):
    rows = inv.skills({"my-skills": repo}) + [{"id": "my-skills/util-new", "repo": "my-skills", "path": repo,
                                               "dir": "skills/util-new", "name": "new", "what": "", "category": "그 밖"}]
    result = inv.export(rows, tmp_path / "drive")
    assert result["new"] == 5 and result["failed"] == [("new", inv.NOT_PUSHED)]


def test_drive_folder(monkeypatch):
    monkeypatch.setattr(inv, "_is_dir", lambda p: p == "H:/My Drive")
    assert str(inv.drive_folder()).replace("\\", "/") == "H:/My Drive/스킬 모음"
    monkeypatch.setattr(inv, "_is_dir", lambda p: False)
    assert inv.drive_folder() is None
