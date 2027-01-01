import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import intake  # noqa: E402

SAMPLE = """```markdown
---
date: 2026-11-27
source: gemini
---
# 2026-11-27 하루 기록

## 조각
### [할일] 체육대회 물품 확인
- 내용: 다음 주 화요일까지 물품 확인
- 날짜·기한: 2026-12-01 (다음 주 화요일)
- 민감: 아니오

### [일정] 교육청 출장
- 날짜·기한: 2026-12-03
- 종류: 출장
- 민감: 아니오

### [수업] 짧은 안내가 3학년 집중을 살렸다
- 내용: 안내를 두 문장으로 줄이니
  아이들이 바로 움직였다
- 과목·차시: 국어
- 성격: 후기
- 공명: "말을 줄이니까 애들이 살더라"
- 민감: 아니오

### [수업] 분수 막대 미리 나눠 두기
- 성격: 요령
- 민감: 아니오

### [생각] 기록은 말로 남겨야 오래 간다
- domain: 생산성
- 공명: 없음
- 민감: 아니오

### [독서] 가르칠 수 있는 용기
- 책: 가르칠 수 있는 용기
- 내용: 교사의 내면이 수업이다
- 민감: 아니오

### [학생] 김가나 발표
- 내용: 김가나가 처음 손을 들었다
- 민감: 예

### [일기] 저녁 산책
- 감정: 🤔 😀
- 민감: 아니오

## 확인 필요
- 없음

## 원문
오늘은 ...
```"""


class FakeSheet:
    def __init__(self, rows=()):
        self.data = [dict(r) for r in rows]

    def rows(self):
        return list(self.data)

    def append(self, rows):
        self.data += rows


class FakeNotion:
    def __init__(self):
        self.books = []

    def add_book(self, book, review, day):
        if book in self.books:
            return "이미 있음"
        self.books.append(book)
        return "새 행"


def test_parse_fields_and_continuation():
    doc = intake.parse(SAMPLE)
    assert doc.date == "2026-11-27" and len(doc.pieces) == 8
    lesson = doc.pieces[2]
    assert lesson.get("내용") == "안내를 두 문장으로 줄이니 아이들이 바로 움직였다"
    assert doc.pieces[6].sensitive and not doc.pieces[0].sensitive


def test_plan_routes():
    acts = intake.plan(intake.parse(SAMPLE))
    dest = [(a.piece.kind, a.dest) for a in acts]
    assert dest == [("할일", "sheet"), ("일정", "sheet"), ("수업", "vault-note"), ("수업", "candidate"),
                    ("생각", "vault-note"), ("독서", "notion-reading"), ("학생", "candidate"), ("일기", "daily")]
    assert acts[0].data == {"date": "2026-12-01", "cat": "개인", "text": "체육대회 물품 확인"}
    assert acts[1].data["cat"] == "출장"
    assert acts[2].where == "10_NOTE/수업/짧은 안내가 3학년 집중을 살렸다.md"


def test_table_hides_sensitive_titles():
    doc = intake.parse(SAMPLE)
    out = intake.table(doc, intake.plan(doc))
    assert "김가나" not in out and "민감 조각 7" in out


def test_apply_writes_everything_once(tmp_path):
    doc = intake.parse(SAMPLE)
    acts = intake.plan(doc)
    sheet, notion = FakeSheet(), FakeNotion()
    now = datetime(2026, 11, 27, 21, 0)
    sent, screen, fails = intake.apply(doc, acts, tmp_path, sheet, notion, now=now)
    assert fails == 0
    assert [r["구분"] for r in sheet.data] == ["개인", "출장"] and sheet.data[0]["출처"] == "하루기록"
    assert notion.books == ["가르칠 수 있는 용기"]
    note = (tmp_path / "10_NOTE/수업/짧은 안내가 3학년 집중을 살렸다.md").read_text(encoding="utf-8")
    assert "type: 후기" in note and "topic: [국어]" in note and "## 공명" in note and "[[daily/2026-11-27]]" in note
    idea = (tmp_path / "00_Inbox/기록은 말로 남겨야 오래 간다.md").read_text(encoding="utf-8")
    assert "domain: 생산성" in idea and "## 공명" not in idea
    daily = (tmp_path / "daily/2026-11-27.md").read_text(encoding="utf-8")
    assert daily.startswith("---\ntype: 일지\n") and "민감: true" in daily and "## 보낸 곳" in daily
    assert "\n감정: [🤔, 😀]\n" in daily and "- [일기]" not in daily
    assert "```" not in daily
    assert not any("김가나" in s for s in screen)

    # 다시 돌려도 두 번 넣지 않는다
    _, screen2, fails2 = intake.apply(doc, acts, tmp_path, sheet, notion, now=now)
    assert fails2 == 0 and len(sheet.data) == 2 and notion.books == ["가르칠 수 있는 용기"]
    assert "이미 넣은 기록" in screen2[0]
    assert (tmp_path / "daily/2026-11-27.md").read_text(encoding="utf-8") == daily


def test_second_record_same_day_appends(tmp_path):
    doc = intake.parse(SAMPLE)
    intake.apply(doc, intake.plan(doc), tmp_path, FakeSheet(), FakeNotion(), now=datetime(2026, 11, 27, 9))
    doc2 = intake.parse(SAMPLE.replace("오늘은 ...", "저녁에 하나 더"))
    _, screen, _ = intake.apply(doc2, intake.plan(doc2), tmp_path, FakeSheet(), FakeNotion(),
                                now=datetime(2026, 11, 27, 22, 5))
    daily = (tmp_path / "daily/2026-11-27.md").read_text(encoding="utf-8")
    assert "# 추가 기록 (22:05)" in daily and daily.count("<!-- intake:") == 2
    assert "같은 이름 노트가 있어 건너뜀" in "\n".join(screen)


def test_sheet_failure_does_not_stop_rest(tmp_path):
    doc = intake.parse(SAMPLE)

    def broken():
        raise RuntimeError("인터넷 없음")

    _, screen, fails = intake.apply(doc, intake.plan(doc), tmp_path, broken, FakeNotion(), now=datetime(2026, 11, 27))
    assert fails == 2 and (tmp_path / "daily/2026-11-27.md").exists()
    assert "실패: 인터넷 없음" in "\n".join(screen)


def test_collect_downloads(tmp_path):
    dl, inbox, arch = tmp_path / "Downloads", tmp_path / "inbox", tmp_path / "gemini"
    dl.mkdir()
    (dl / "하루기록-2026-11-28.md").write_text("---\ndate: 2026-11-28\n---\n", encoding="utf-8")
    (dl / "gemini-2026-11-28-대화.json").write_text("{}", encoding="utf-8")
    (dl / "다른파일.md").write_text("x", encoding="utf-8")
    (inbox / "done").mkdir(parents=True)
    (inbox / "done" / "2026-11-28.md").write_text("앞서 넣은 것", encoding="utf-8")  # 같은 날 두 번째
    moved = intake.collect_downloads(dl, inbox, arch)
    assert moved == ["2026-11-28-2.md", "gemini-2026-11-28-대화.json"]
    assert (inbox / "2026-11-28-2.md").exists() and (dl / "다른파일.md").exists()
    assert intake.collect_downloads(tmp_path / "없는폴더", inbox, arch) == []


def test_bookmarklet_one_line():
    url = intake.bookmarklet()
    assert url.startswith("javascript:(function") and "\n" not in url and "/*" not in url
    assert "#" not in url and "%23" in url  # 즐겨찾기 주소에서 # 은 잘림
    assert url.isascii() and "\\ud558\\ub8e8" in url  # '하루' — 한글은 \uXXXX 로(복사하다 깨지지 않게)


def test_convert_old_gemini_chat(tmp_path):
    import json
    src = tmp_path / "gemini-2026-11-28-하루.json"
    src.write_text(json.dumps({"title": "하루", "exported": "2026-11-28T05:00:00Z", "turns": [
        {"user": "어제 국어 시간에 시화를 찾았다", "model": "좋네요"}, {"user": "", "model": "x"}]}, ensure_ascii=False),
        encoding="utf-8")
    seen = {}

    def fake_ask(f, prompt):
        seen["text"], seen["prompt"] = f.read_text(encoding="utf-8"), prompt
        return "정리했어요\n```markdown\n---\ndate: 2026-11-27\nsource: gemini\n---\n# 하루\n\n## 조각\n### [수업] 시화 찾기\n- 민감: 아니오\n\n## 원문\n어제…\n```"

    out = intake.convert(src, tmp_path / "inbox", tmp_path / "gemini", ask=fake_ask)
    assert out.name == "2026-11-27.md" and intake.parse(out.read_text(encoding="utf-8")).pieces[0].kind == "수업"
    assert "어제 국어 시간에 시화를 찾았다" in seen["text"] and "좋네요" not in seen["text"]  # 제미나이 답은 빼고
    assert "2026-11-28 로 두고" in seen["prompt"] and "[갈래]" in seen["prompt"]
    assert (tmp_path / "gemini" / src.name).exists() and src.exists()  # 교사 폴더 원본은 그대로


IDEAS = """---
date: 2026-11-28
---
## 조각
### [개선] 수업 비서에 다음 교시 준비물 알림
- 대상: 수업 비서
- 내용: 쉬는 시간에 다음 교시 준비물을 띄워 주면 좋겠다
- 민감: 아니오

### [개선] 카톡 아침 알림에 날씨도
- 내용: 일정 시트 알림에 우산 챙기기
- 민감: 아니오

### [개선] 뭔가 불편했던 것
- 내용: 김가나 일 처리할 때 불편
- 민감: 예
"""


def test_improvement_ideas_go_to_list(tmp_path, capsys):
    doc = intake.parse(IDEAS)
    acts = intake.plan(doc)
    assert [a.data["target"] for a in acts] == ["teacherlesson-assistant", "school-todo-kakao", "(대상 확인 필요)"]
    ideas = tmp_path / "ideas.json"
    _, screen, fails = intake.apply(doc, acts, tmp_path, FakeSheet(), FakeNotion(), now=datetime(2026, 11, 28), ideas=ideas)
    assert fails == 0 and "아이디어 목록에 적음" in screen[1]
    daily = (tmp_path / "daily/2026-11-28.md").read_text(encoding="utf-8")
    assert "[개선] 수업 비서에 다음 교시 준비물 알림 → 개선 아이디어 → teacherlesson-assistant ISSUES 후보" in daily
    # 다시 넣어도 두 번 적지 않음
    intake.apply(doc, acts, tmp_path, FakeSheet(), FakeNotion(), now=datetime(2026, 11, 28), ideas=ideas)
    assert intake.show_ideas(ideas) == 0
    out = capsys.readouterr().out
    assert out.count("| 새것 |") == 3 and "김가나" not in out
    intake.show_ideas(ideas, done="1,2")
    capsys.readouterr()
    intake.show_ideas(ideas)
    assert capsys.readouterr().out.count("| 새것 |") == 1


def test_collect_from_drop_folder_keeps_originals(tmp_path):
    drop, inbox, arch = tmp_path / "노트", tmp_path / "inbox", tmp_path / "gemini"
    drop.mkdir()
    (drop / "gemini-2026-11-28-a.json").write_text("{}", encoding="utf-8")
    assert intake.collect_downloads(drop, inbox, arch, keep=True) == ["gemini-2026-11-28-a.json"]
    assert (drop / "gemini-2026-11-28-a.json").exists()
    assert intake.collect_downloads(drop, inbox, arch, keep=True) == []  # 두 번 가져오지 않음


def test_notion_status_lists_missing_dbs():
    def call(path, body):
        if path == "users/me":
            return {"name": "book manage"}
        return {"results": [{"title": [{"plain_text": "독서 DB"}]}, {"title": [{"plain_text": "2026 업무일지"}]}], "has_more": False}

    bot, rows = intake.notion_status(call)
    assert bot == "book manage"
    assert {k: t for k, _, t in rows} == {"독서": "독서 DB", "업무": "2026 업무일지", "습관": None}


class RecNotion(intake.Notion):
    """Notion API 대신 부른 것을 적어 두는 가짜."""

    def __init__(self, existing=()):
        super().__init__("t", "read", {"work": "W", "habit": "H", "project": "P"})
        self.calls, self.existing = [], set(existing)

    def _call(self, path, body=None, method=None):
        self.calls.append((method or "POST", path, body))
        if path == "databases/W" and method == "GET":
            return {"properties": {"프로젝트 DB": {"type": "relation"}}}
        if path == "databases/H" and method == "GET":
            return {"properties": {"🏃‍♀️ 운동": {"type": "checkbox"}, "📖 독서": {"type": "checkbox"}, "Date": {"type": "date"}}}
        if path == "databases/P/query":
            return {"results": [{"id": "p1", "properties": {"업무": {"title": [{"plain_text": "운동회 준비"}]},
                                                             "프로젝트": {"select": {"name": "운동회"}}}}]}
        if path.endswith("/query"):
            return {"results": [{"id": "row1"}] if path in self.existing else []}
        return {}


def test_notion_writers():
    p = intake.Piece("업무", "운동회 자리 배치 불만", {"내용": "운동회 때 자리가…"})
    nt = RecNotion()
    assert nt.add_work(p, "2026-11-27") == "새 행 (프로젝트 '운동회')"  # 프로젝트 이름(select)으로 맞음
    page = [c for c in nt.calls if c[1] == "pages"][-1][2]
    assert page["parent"]["database_id"] == "W" and page["properties"]["프로젝트 DB"] == {"relation": [{"id": "p1"}]}
    assert "원문: Obsidian daily/2026-11-27.md" in str(page["children"])

    h = intake.Piece("습관", "저녁 운동", {"습관": "운동"})
    assert nt.add_habit(h, "2026-11-27") == "새 줄에 체크: 🏃‍♀️ 운동"
    nt2 = RecNotion(existing={"databases/H/query"})
    assert nt2.add_habit(h, "2026-11-27") == "그날 줄에 체크: 🏃‍♀️ 운동"
    assert nt2.calls[-1][:2] == ("PATCH", "pages/row1")
    assert nt.add_habit(intake.Piece("습관", "산책", {}), "2026-11-27").startswith("체크할 습관 칸을 못 찾음")
    assert RecNotion(existing={"databases/W/query"}).add_work(p, "2026-11-27") == "이미 있음"


# ---- 북마클릿: 가짜 화면(node)으로 코드 상자에 단추 글자가 섞여도 정리본만 내려받는지 (ISSUE-005) ----
import json as _json
import shutil as _shutil
import subprocess as _subprocess

import pytest as _pytest

_HARNESS = r"""
const fs = require('fs');
const code = fs.readFileSync(process.argv[2], 'utf8');
const box = JSON.parse(process.argv[3]);
const saved = [];
const el = (text, kids) => ({ innerText: text, querySelector: () => null, querySelectorAll: s => (kids || []) });
global.alert = () => {};
global.URL = { createObjectURL: b => b, revokeObjectURL: () => {} };
global.Blob = function (parts) { this.text = parts.join(''); };
global.setTimeout = fn => fn();
global.location = { href: 'https://example.invalid/x' };
global.document = {
  title: '하루 - Gemini', body: { appendChild: () => {} },
  createElement: () => { const a = { click() { saved.push([a.download, a.href.text]); }, remove() {} }; return a; },
  querySelectorAll: sel => sel === 'user-query' ? [el('오늘 한 일')] :
    sel === 'model-response' ? [{ innerText: '답', querySelector: () => null, querySelectorAll: () => [el(box)] }] : [],
};
eval(code);
console.log(JSON.stringify(saved));
"""


def _run_bookmarklet(code_box: str) -> list:
    if not _shutil.which("node"):
        _pytest.skip("node 가 없음")
    js = Path(__file__).resolve().parent.parent / "gemini_bookmarklet.js"
    out = _subprocess.run(["node", "-e", _HARNESS, "x", str(js), _json.dumps(code_box)],
                          capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return _json.loads(out.stdout.strip().splitlines()[-1])


def test_bookmarklet_saves_md_even_with_button_text_before_it():
    md = "---\ndate: 2026-11-28\n---\n- 할 일: 시험\n"
    for box in (md, "Markdown\n복사\n" + md, "코드 복사\n\n" + md):
        names = [n for n, _ in _run_bookmarklet(box)]
        assert "하루기록-2026-11-28.md" in names, box
        got = dict(_run_bookmarklet(box))["하루기록-2026-11-28.md"]
        assert got.startswith("---\ndate: 2026-11-28") and "복사" not in got


def test_bookmarklet_skips_md_when_code_box_is_not_a_daily_record():
    names = [n for n, _ in _run_bookmarklet("print('hi')\n--- 그냥 줄\n")]
    assert not any(n.startswith("하루기록-") for n in names)


def test_bookmarklet_json_name_uses_daily_record_date_not_download_day():
    # ISSUE-006: 정리본 date: 가 있으면 대화 json 이름에도 그 날짜(내려받는 오늘이 아님)
    md = "---\ndate: 2026-01-02\n---\n- 할 일: 시험\n"
    names = [n for n, _ in _run_bookmarklet(md)]
    json_names = [n for n in names if n.endswith(".json")]
    assert len(json_names) == 1 and json_names[0].startswith("gemini-2026-01-02-"), names
    assert "하루기록-2026-01-02.md" in names


def test_bookmarklet_json_name_falls_back_to_today_without_daily_record():
    import re
    names = [n for n, _ in _run_bookmarklet("print('hi')\n")]
    json_names = [n for n in names if n.endswith(".json")]
    assert len(json_names) == 1 and re.match(r"gemini-\d{4}-\d{2}-\d{2}-", json_names[0]), names
    assert json_names[0] != "gemini-2026-01-02-"


TWO_TODOS = """---
date: 2026-12-13
---
## 조각
### [할일] 가짜 일 하나
- 날짜·기한: 2026-12-14
### [할일] 가짜 일 둘
- 날짜·기한: {second}
"""


class FlakySheet(FakeSheet):
    fail = True

    def append(self, rows):
        if self.fail:
            raise OSError("연결 끊김")
        super().append(rows)


def test_failed_sheet_write_is_not_recorded_as_sent_and_retry_completes_daily(tmp_path):
    """ISSUE-008: 시트에 못 넣었으면 daily '보낸 곳'에 적지 않고, 다시 apply 해 들어가면 그때 더한다."""
    doc = intake.parse(TWO_TODOS.format(second="2026-12-15"))
    sheet = FlakySheet()
    sent, screen, fails = intake.apply(doc, intake.plan(doc), tmp_path, sheet=sheet, ideas=tmp_path / "i.json")
    daily = tmp_path / "daily" / "2026-12-13.md"
    assert sent == [] and fails == 2 and not any("새 행" in x for x in screen)
    assert "- 없음 (daily 에만)" in daily.read_text(encoding="utf-8")
    sheet.fail = False
    for _ in range(2):  # 두 번째 재실행은 아무것도 더하지 않는다
        intake.apply(doc, intake.plan(doc), tmp_path, sheet=sheet, ideas=tmp_path / "i.json")
    text = daily.read_text(encoding="utf-8")
    assert text.count("[할일] 가짜 일 하나 →") == 1 and text.count("[할일] 가짜 일 둘 →") == 1
    assert "- 없음 (daily 에만)" not in text and text.count("## 보낸 곳") == 1


def test_one_impossible_date_does_not_block_other_sheet_rows(tmp_path):
    """ISSUE-008: 11월 31일 같은 날짜 하나 때문에 다른 할 일까지 빠지지 않는다."""
    doc = intake.parse(TWO_TODOS.format(second="2026-11-31"))
    acts = intake.plan(doc)
    assert "없는 날짜" not in acts[0].where and "없는 날짜" in acts[1].where
    sheet = FlakySheet()
    sheet.fail = False
    sent, screen, fails = intake.apply(doc, acts, tmp_path, sheet=sheet, ideas=tmp_path / "i.json")
    assert [r["내용"] for r in sheet.rows()] == ["가짜 일 하나"] and fails == 1 and len(sent) == 1


# ---------- route: 볼트 몫은 옵시디언 작업자, 나머지는 바로 (ISSUE-009) ----------

def _inbox_md(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    md = inbox / "2026-11-27.md"
    md.write_text(SAMPLE, encoding="utf-8")
    return md


def test_route_hands_vault_part_to_worker(tmp_path):
    md, sheet, nt, got, kids = _inbox_md(tmp_path), FakeSheet(), FakeNotion(), [], []
    vault = tmp_path / "vault"
    fails = intake.route(md, vault=vault, sheet=sheet, notion=nt, log=lambda m: None,
                         handoff=lambda m, d, a, s: got.append((m.name, s)) or "180",
                         classroom=lambda d, stem, log: kids.append(intake.class_text(d)) or 0)
    assert fails == 0 and got == [("2026-11-27.md", "녹음")] and "김가나" in kids[0]
    assert not vault.exists(), "볼트에는 직접 안 씀 — 작업자 몫"
    assert len(sheet.data) == 2 and "가르칠 수 있는 용기" in nt.books, "시트·Notion 은 바로"
    assert not md.exists() and (md.parent / "done" / md.name).is_file()


def test_route_writes_vault_itself_when_no_worker(tmp_path):
    md, vault = _inbox_md(tmp_path), tmp_path / "vault"
    def no_worker(*a):
        raise RuntimeError("현황판 없음")
    intake.route(md, vault=vault, sheet=FakeSheet(), notion=FakeNotion(), log=lambda m: None, handoff=no_worker,
                 classroom=lambda *a, **k: 0)
    assert (vault / "daily" / "2026-11-27.md").is_file(), "못 맡기면 예전처럼 볼트에 직접(잃지 않음)"
    assert (vault / "10_NOTE/수업/짧은 안내가 3학년 집중을 살렸다.md").is_file()


def test_notion_only_until_cutoff(tmp_path):
    doc = intake.parse(SAMPLE.replace("## 확인 필요", "### [업무] 회의 기록\n- 민감: 아니오\n\n## 확인 필요"))
    acts = [a for a in intake.plan(doc) if a.dest.startswith("notion-")]
    nt = FakeNotion()
    nt.add_work = lambda p, day: nt.books.append("업무:" + p.title) or "새 행"
    _, screen, fails = intake.apply(doc, acts, tmp_path, notion=nt, skip={"vault"}, now=datetime(2027, 1, 2))
    assert fails == 0 and nt.books == ["가르칠 수 있는 용기"], "독서 DB 는 계속, 업무는 안 넣음"
    assert any("년까지만" in s for s in screen)
    intake.apply(doc, acts, tmp_path, notion=nt, skip={"vault"}, now=datetime(2026, 12, 31))
    assert "업무:회의 기록" in nt.books, "12-31 까지는 넣음"


def test_handoff_vault_calls_foreman(tmp_path, monkeypatch):
    monkeypatch.setattr(intake, "data_dir", lambda *a: tmp_path)
    md = _inbox_md(tmp_path)
    doc = intake.parse(SAMPLE)
    calls = []
    class R:
        def __init__(self, out):
            self.stdout, self.stderr = out, ""
    def run(cmd, **kw):
        calls.append(cmd[2:])
        return R({"pick": "추천: 186 → python foreman.py drafts 186 --new", "drafts": "칸 채움", "send": "✉ 186: 첫 메시지를 보냈습니다"}[cmd[2]])
    assert intake.handoff_vault(md, doc, intake.plan(doc), run=run) == "186"
    assert [c[0] for c in calls] == ["pick", "drafts", "send"] and "--approve" in calls[1]
    why = calls[1][calls[1].index("--why") + 1]
    assert "선생님" not in why, "새 대화 까닭에 '선생님 결정' 이 있으면 foreman 이 막음(ISSUE-034)"
    text = (tmp_path / "handoff" / "2026-11-27.txt").read_text(encoding="utf-8")
    assert "10_NOTE/수업/짧은 안내가 3학년 집중을 살렸다.md" in text and "claude-web-186.md" in text
    assert "김가나" not in text, "민감 조각 제목은 글에 안 씀"
    monkeypatch.setattr(intake, "data_dir", lambda *a: tmp_path)
    import pytest
    with pytest.raises(RuntimeError):
        intake.handoff_vault(md, doc, [], run=lambda c, **k: R("맡길 수 있음 없음"))


def test_handoff_waiting_send_expert_and_lesson(tmp_path, monkeypatch):
    """⏳(매니저가 들고 있음)는 맡긴 것 — 실패로 보면 볼트에 두 벌(12-24). 전문 작업자 먼저, 전사본은 첨부로."""
    monkeypatch.setattr(intake, "data_dir", lambda *a: tmp_path)
    md, doc, calls = _inbox_md(tmp_path), intake.parse(SAMPLE), []
    lesson = tmp_path / "1교시_국어.txt"
    lesson.write_text("전사", encoding="utf-8")
    class R:
        def __init__(self, out):
            self.stdout, self.stderr = out, ""
    pick = ("### ✅ 맡길 수 있음 (2)\n- 160 (옵시디언) — 경험 8\n- 184 (옵시디언) — 경험 1 · 전문: 하루 기록\n"
            "\n### ⏳ 5시간 안\n- 196 (옵시디언) · 전문: 하루 기록\n\n추천: 160 → python")
    def run(cmd, **kw):
        calls.append(cmd[2:])
        return R({"pick": pick, "drafts": "칸", "send": "⏳ 184: 손을 뗄 때까지 기다리는 중"}[cmd[2]])
    who = intake.handoff_vault(md, doc, intake.plan(doc), run=run, lessons=[lesson], note="발표는 안 시킴")
    assert who.startswith("184(") and str(lesson.resolve()) in calls[1] and str((tmp_path / "handoff" / md.name).resolve()) in calls[1]
    text = (tmp_path / "handoff" / "2026-11-27.txt").read_text(encoding="utf-8")
    assert "수업 반성" in text and "`1교시_국어.txt`" in text and "발표는 안 시킴" in text
    assert "수업 반성" not in intake.handoff_text(doc, [], "a.md", "184")


def test_convert_keeps_my_words_exactly(tmp_path):
    src = tmp_path / "gemini-x.json"
    src.write_text(json.dumps({"exported": "2026-12-24", "turns": [{"user": "이게 뭔가 아닌 거 같은데"}, {"user": "둘째 말"}]}), encoding="utf-8")
    md = "---\ndate: 2026-12-24\n---\n## 조각\n### [생각] 가\n- 내용: 나\n\n## 원문\n이게 뭔가 아닌 q런\n"
    out = intake.convert(src, tmp_path / "inbox", tmp_path / "gemini", ask=lambda f, p: md).read_text(encoding="utf-8")
    assert out.endswith("## 원문\n이게 뭔가 아닌 거 같은데\n\n둘째 말\n") and "q런" not in out


def test_gemini_reads_only_new_words(tmp_path):
    import gemini_chats as g
    H, T = "HeadingControl", "TextControl"
    screen = [(H, "말씀하신 내용 첫 말…"), (T, "첫 말입니다"), (H, "Gemini의 응답"), (T, "답"),
              (H, "말씀하신 내용 둘…"), (T, "둘째 말입니다"), (H, "Gemini의 응답"), (T, "답2")]
    assert g.user_turns(screen) == ["첫 말입니다", "둘째 말입니다"]
    chats = [("n", "새것"), ("u", "이어 쓴 것"), ("bad", "못 읽음"), ("k", "읽은 것"), ("old", "예전")]
    said = {"n": ["가"], "u": ["나", "다"], "k": ["라"], "old": ["마"]}
    known = {"u": [g.mark("나")], "k": [g.mark("라")], "old": None}
    out = g.fresh_chats(chats, lambda c: said.get(c, []), known, log=lambda m: None)
    assert [(c["id"], c["turns"]) for c in out] == [("n", ["가"]), ("u", ["다"])]
    assert "bad" not in known and known["old"] is None, "못 읽은 것은 다음에 다시, 멈춘 뒤 것은 안 읽음"
    talk, git = {"id": "t", "turns": ["아이들이 오늘 유난히 떠들어서 힘들었는데 가만히 보니 내가 바빠서 그랬던 것 같다"]}, {
        "id": "g", "turns": ["PS C:\\\\x> git fetch origin --prune\nFrom https://gitlab.com/a/b\nYour branch is up to date 오류 왜"]}
    pick = lambda answer: [c["id"] for c in intake.pick_talks([git, talk], tmp_path, lambda f, p: answer)]  # noqa: E731
    assert pick("1, 2") == ["t"] and pick("0") == [], "붙여 넣은 명령은 AI 가 골라도 뺀다"
    with pytest.raises(RuntimeError):
        pick("대화 2번입니다")


def test_class_records_only_school_part_and_kept_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(intake, "data_dir", lambda name, *sub: (tmp_path.joinpath(*sub).mkdir(parents=True, exist_ok=True), tmp_path.joinpath(*sub))[1])
    doc = intake.parse("---\ndate: 2026-12-24\n---\n## 조각\n### [학생] 김가나 발표\n- 내용: 김가나가 처음 손을 들고 발표했다\n"
                       "### [일기] 저녁\n- 내용: 가족과 밥\n\n## 원문\n오늘 김가나가 처음 손을 들고 발표를 했다.\n\n집에서 가족과 밥을 먹었다.\n")
    text = intake.class_text(doc)
    assert "오늘 김가나가 처음 손을" in text and "가족과 밥" not in text, "학급 이야기가 나온 문단만"
    def off(*a):
        raise RuntimeError("매니저 꺼짐")
    assert intake.class_records(doc, "2026-12-24", send=off, log=lambda m: None) == 1
    sent = []
    none = intake.parse("---\ndate: 2026-12-25\n---\n## 조각\n### [일기] 저녁\n- 내용: 밥\n")
    assert intake.class_records(none, "2026-12-25", send=lambda t, n: sent.append((n, t)) or "보냄", log=lambda m: None) == 0
    assert sent == [("2026-12-24 학급 기록", text)], "못 보낸 것을 다음에 다시, 학생 일이 없는 날은 안 보냄"
    assert not list((tmp_path / "class_todo").glob("*.txt"))


def test_send_class_finds_project_window():
    class FM:
        posted = []
        def call(self, method, path, body=None):
            if body:
                self.posted.append(body)
            menu = {"projects": [{"name": intake.CLASS_PROJECT}]}
            return {"log": [{"seq": 4}], "groups": [{"cards": [{"key": "a", "hwnd": 1, "menu": {}}, {"key": "b", "hwnd": 2, "name": "B", "menu": menu}]}]}
        def wait_result(self, hwnd, seq, t):
            return "첫 메시지를 보냈습니다" if (hwnd, seq) == (2, 4) else "?"
    fm = FM()
    assert intake.send_class("글", "제목", fm).startswith("B:")
    assert fm.posted[0]["project"] == intake.CLASS_PROJECT and fm.posted[0]["hwnd"] == 2


def test_gemini_answer_falls_back_to_web(tmp_path):
    f = tmp_path / "a.md"
    f.write_text("내가 한 말", encoding="utf-8")
    def full(*a):
        raise RuntimeError("한도")
    got = []
    assert intake.gemini_answer(f, intake.PICK, cli=full, web=lambda t: got.append(t) or "1") == "1"
    assert "{file}" not in got[0] and got[0].endswith("[글]\n내가 한 말")
    assert intake.gemini_answer(f, "지침", cli=lambda a, b: "답", web=None) == "답"


def test_feelings_merge_and_handoff(tmp_path):
    first = intake.parse("---\ndate: 2026-12-27\n---\n## 조각\n### [일기] 아침\n- 감정: 😀\n\n## 원문\n가\n")
    second = intake.parse("---\ndate: 2026-12-27\n---\n## 조각\n### [일기] 저녁\n- 감정: 😤 😀\n- 민감: 예\n\n## 원문\n나\n")
    now = datetime(2026, 12, 27, 21, 0)
    intake.write_daily(tmp_path, first, [], now)
    intake.write_daily(tmp_path, second, [], now)
    head = (tmp_path / "daily/2026-12-27.md").read_text(encoding="utf-8").split("\n---", 1)[0]
    assert "감정: [😀, 😤]" in head and "민감: true" in head and head.count("감정:") == 1
    text = intake.handoff_text(second, [], "a.md", "1")
    assert "감정: [😤, 😀]" in text and "home-group5760246/obsidian-vault" in text


def test_append_keeps_obsidian_style_properties(tmp_path):
    """옵시디언 속성 편집기가 고친 앞머리(여러 줄 목록·false)에 덧붙여도 깨지지 않는다(ISSUE-013)."""
    path = tmp_path / "daily/2026-12-27.md"
    path.parent.mkdir()
    path.write_text("---\ntype: 일지\n감정:\n  - 😀\n  - 뿌듯\n민감: false\nsource: gemini\n---\n본문\n", encoding="utf-8")
    doc = intake.parse("---\ndate: 2026-12-27\n---\n## 조각\n### [일기] 저녁\n- 감정: 😤\n- 민감: 예\n\n## 원문\n나\n")
    intake.write_daily(tmp_path, doc, [], datetime(2026, 12, 27, 21, 0))
    head = path.read_text(encoding="utf-8").split("\n---", 1)[0]
    assert head == "---\ntype: 일지\n감정: [😀, 뿌듯, 😤]\n민감: true\nsource: gemini"


# ---------- route 에서 못 넣은 것은 남겨 두고 다시 (ISSUE-015) ----------

def _route(md, sheet, notion, handoff=lambda *a: "160", **kw):
    return intake.route(md, sheet=sheet, notion=notion, handoff=handoff, log=lambda m: None,
                        classroom=lambda *a, **k: 0, **kw)


def _tickets():
    return sorted((intake.data_dir(intake.SKILL, "route_todo")).glob("*.md"))


def test_route_keeps_failed_sheet_rows_and_retries_next_run(tmp_path):
    """자동 실행에서 시트가 안 되면 md 는 done 으로 가 버려 할 일이 영영 안 들어갔다."""
    md, sheet, nt = _inbox_md(tmp_path), FlakySheet(), FakeNotion()
    assert _route(md, sheet, nt) == 2 and sheet.data == []
    assert not md.exists(), "볼트 몫은 맡겼으니 inbox 에 남기지 않음(다시 맡기면 두 벌)"
    assert len(_tickets()) == 1
    sheet.fail = False
    later = md.parent / "2026-11-28.md"
    later.write_text("---\ndate: 2026-11-28\n---\n## 조각\n### [일기] 저녁\n- 감정: 😀\n", encoding="utf-8")
    assert _route(later, sheet, nt) == 0
    assert [(r["날짜"], r["내용"]) for r in sheet.rows()] == [("2026-12-01", "체육대회 물품 확인"), ("2026-12-03", "교육청 출장")]
    assert nt.books == ["가르칠 수 있는 용기"] and _tickets() == []


def test_failed_item_is_editable_md_and_only_it_is_retried(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    md = inbox / "2026-12-13.md"
    md.write_text(TWO_TODOS.format(second="2026-11-31"), encoding="utf-8")
    sheet = FakeSheet()
    assert _route(md, sheet, FakeNotion()) == 1
    ticket, = _tickets()
    text = ticket.read_text(encoding="utf-8")
    assert "가짜 일 둘" in text and "가짜 일 하나" not in text
    sheet.data.clear()  # 선생님이 첫 줄을 지웠어도 다시 넣지 않는다(못 넣은 것만)
    ticket.write_text(text.replace("2026-11-31", "2026-12-15"), encoding="utf-8")
    assert intake.retry_outside(sheet, FakeNotion(), log=lambda m: None) == 0
    assert [r["내용"] for r in sheet.rows()] == ["가짜 일 둘"] and _tickets() == []


def test_gemini_run_with_nothing_new_still_retries(tmp_path, monkeypatch):
    import gemini_chats as g

    class Page:
        stolen = 0

        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def chats(self):
            return [("a" * 12, "예전")]

        def read(self, cid):
            return []

    sheet = FlakySheet()
    assert _route(_inbox_md(tmp_path), sheet, FakeNotion()) == 2
    sheet.fail = False
    monkeypatch.setattr(g, "QuietGemini", Page)
    monkeypatch.setattr(intake, "open_sheet", lambda: sheet)
    assert intake.gemini(log=lambda m: None) == 0
    assert len(sheet.data) == 2 and _tickets() == []


def test_route_fallback_daily_lists_everything_sent(tmp_path):
    """작업자에게 못 맡겨 볼트에 직접 쓸 때 '보낸 곳'에 새 노트만 남고 시트·Notion 줄이 빠졌다."""
    md, vault = _inbox_md(tmp_path), tmp_path / "vault"

    def no_worker(*a):
        raise RuntimeError("현황판 없음")

    _route(md, FakeSheet(), FakeNotion(), handoff=no_worker, vault=vault)
    sent = (vault / "daily" / "2026-11-27.md").read_text(encoding="utf-8").split("## 보낸 곳")[1]
    for want in ("[할일] 체육대회 물품 확인 →", "[일정] 교육청 출장 →", "[독서] 가르칠 수 있는 용기 →",
                 "[수업] 짧은 안내가 3학년 집중을 살렸다 → [[10_NOTE/수업/"):
        assert want in sent, want
    assert "맡김" not in sent


def test_gemini_rereads_chats_that_failed_even_below_read_ones(monkeypatch):
    """못 읽은 대화는 '다음에 다시'였지만, 그 위가 이미 읽은 대화면 거기서 멈춰 영영 안 읽었다 (ISSUE-016)."""
    import gemini_chats as g
    said = {"n": ["새 말"], "k": ["읽은 말"]}
    known = {"k": [g.mark("읽은 말")], "u": [g.mark("앞말")]}
    chats = [("n", "새것"), ("b", "처음 보는 것"), ("u", "이어 쓴 것"), ("k", "읽은 것")]

    def run():
        return [(c["id"], c["turns"]) for c in g.fresh_chats(chats, lambda c: said.get(c, []), known, log=lambda m: None)]

    assert run() == [("n", ["새 말"])]
    said.update(b=["처음 말"], u=["앞말", "덧붙인 말"])
    known = json.loads(json.dumps(known))  # 상태 파일을 거친 모양
    assert run() == [("b", ["처음 말"]), ("u", ["덧붙인 말"])]
    assert run() == [] and "_retry" not in known

    monkeypatch.setattr(g, "MAX_CHATS", 1)  # 새 대화에 밀려 한도 아래로 가도, 목록에 안 보여도 잊지 않는다
    known = {"_retry": ["z", "gone"]}
    out = g.fresh_chats([("a", "새"), ("z", "밀린 것")], lambda c: [c + " 말"], known, log=lambda m: None)
    assert [c["id"] for c in out] == ["a", "z"] and known["_retry"] == ["gone"]


def test_convert_uses_local_day_of_bookmarklet_export(tmp_path, monkeypatch):
    """북마클릿은 UTC 시각을 적어, 한국에서 아침 9시 전에 내보내면 하루 앞 날짜가 됐다 (ISSUE-017)."""
    if not hasattr(time, "tzset"):
        pytest.skip("시험에서 시간대를 바꿀 수 없는 OS")
    src = tmp_path / "gemini-2027-01-01-a.json"
    src.write_text(json.dumps({"exported": "2026-12-31T23:30:00.000Z", "turns": [{"user": "아침에 말함"}]}), encoding="utf-8")
    md = "---\ndate: 2027-01-01\n---\n## 조각\n### [생각] 가\n- 내용: 나\n"
    prompts = []
    try:
        with monkeypatch.context() as m:
            m.setenv("TZ", "Asia/Seoul")
            time.tzset()
            intake.convert(src, tmp_path / "inbox", tmp_path / "gemini", ask=lambda f, p: prompts.append(p) or md)
            assert "2027-01-01 로 두고" in prompts[0]
            assert intake.local_day("2026-12-24") == "2026-12-24" and intake.local_day("") == ""
    finally:
        time.tzset()


# ---------- Notion 업무·습관이 끝난 뒤 (ISSUE-018) ----------

def test_after_notion_cutoff_table_and_daily_do_not_claim_notion(tmp_path):
    doc = intake.parse(SAMPLE.replace("## 확인 필요", "### [업무] 회의 기록\n- 민감: 아니오\n\n## 확인 필요"))
    acts = intake.plan(doc)
    old, new = intake.table(doc, acts, today=date(2026, 12, 31)), intake.table(doc, acts, today=date(2027, 1, 1))
    assert "Notion 업무일지" in old and "Notion 업무일지" not in new and "daily 에만 (Notion" in new
    assert "Notion 독서 DB" in new
    sent, _, fails = intake.apply(doc, acts, tmp_path, FakeSheet(), FakeNotion(), now=datetime(2027, 1, 1, 9))
    assert fails == 0 and any("[독서]" in x for x in sent) and not any("[업무]" in x for x in sent)
    _, _, fails = intake.apply(doc, [a for a in acts if a.dest == "notion-work"], tmp_path, skip={"notion", "vault"},
                               now=datetime(2027, 1, 1, 9))
    assert fails == 0, "어차피 안 넣는 것을 --skip 실패로 세지 않음"


def test_notion_check_after_cutoff_asks_only_for_reading_db(capsys):
    def call(path, body):
        if path == "users/me":
            return {"name": "book manage"}
        return {"results": [{"title": [{"plain_text": "독서 DB"}]}], "has_more": False}

    assert intake.show_notion(call=call, today=date(2027, 1, 1)) == 0
    out = capsys.readouterr().out
    assert "✅ 독서" in out and "❌" not in out and "daily 에만" in out
    intake.show_notion(call=call, today=date(2026, 12, 31))
    out = capsys.readouterr().out
    assert "❌ 업무" in out and "아직 없어요" not in out


def test_filling_later_record_keeps_earlier_none_line(tmp_path):
    """같은 날 둘째 기록의 빠진 줄을 채울 때 첫 기록의 '없음' 줄까지 지워졌다 (ISSUE-019)."""
    now = datetime(2026, 12, 13, 21, 0)
    first = intake.parse("---\ndate: 2026-12-13\n---\n## 조각\n### [일기] 아침\n- 내용: 산책\n")
    second = intake.parse(TWO_TODOS.format(second="2026-12-15"))
    intake.write_daily(tmp_path, first, [], now)
    intake.write_daily(tmp_path, second, [], now)  # 시트 실패 → 둘째도 '없음'
    intake.write_daily(tmp_path, second, ["- [할일] 가짜 일 하나 → 일정DB (새 행)"], now)
    text = (tmp_path / "daily" / "2026-12-13.md").read_text(encoding="utf-8")
    head, tail = text.split(f"<!-- intake:{first.digest} -->")
    assert "## 보낸 곳\n- 없음 (daily 에만)\n" in head
    assert "## 보낸 곳\n- [할일] 가짜 일 하나 →" in tail and "- 없음" not in tail


def test_vault_job_opens_no_console_window(tmp_path, monkeypatch):
    """예약 실행(pythonw)에서 작업자 호출마다 까만 창이 뜨지 않게 (ISSUE-014)."""
    import subprocess
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    flags = []

    class R:
        def __init__(self, out):
            self.stdout, self.stderr = out, ""

    def run(cmd, **kw):
        flags.append(kw.get("creationflags"))
        return R({"pick": "추천: 186 → x", "drafts": "칸", "send": "✉ 186"}[cmd[2]])

    assert intake.send_vault_job(tmp_path / "a.txt", lambda w: "글", "제목", "까닭", "새 까닭", run=run) == "186"
    assert flags == [0x08000000] * 3


def test_gemini_first_run_reads_only_newest_chat(monkeypatch):
    """첫 실행: 지금 있는 대화는 예전 것으로 두고 맨 위 하나만 — 지난 대화들의 마지막 말까지 끌어오지 않는다 (ISSUE-020)."""
    import gemini_chats as g
    read, picked = [], []

    class Page:
        stolen = 0

        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def chats(self):
            return [(c * 12, c) for c in "abc"]

        def read(self, cid):
            read.append(cid[0])
            return [cid[0] + " 말"]

    monkeypatch.setattr(g, "QuietGemini", Page)
    monkeypatch.setattr(intake, "pick_talks", lambda chats, base, ask: picked.extend(c["title"] for c in chats) or [])
    assert intake.gemini(log=lambda m: None) == 0
    assert read == ["a"] and picked == ["a"]
    state = json.loads((intake.data_dir(intake.SKILL) / "gemini_state.json").read_text(encoding="utf-8"))
    assert state["b" * 12] is None and state["c" * 12] is None and state["a" * 12]
