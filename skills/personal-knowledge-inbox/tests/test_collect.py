import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect  # noqa: E402
import skill_env  # noqa: E402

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
    monkeypatch.setattr(skill_env, "data_dir", lambda name=None: tmp_path / "data" / (name or "personal-knowledge-inbox"))
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__KAKAO_DIR", str(kakao))
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__DOWNLOADS", str(down))
    monkeypatch.delenv("PERSONAL_KNOWLEDGE_INBOX__DROP", raising=False)
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUDIO", "clova")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUDIO_DIR", "")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX", "0")   # 넣기는 아래 시험에서 따로
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__VAULT_HANDOFF", "0")   # 시험이 진짜 작업자에게 보내지 않게
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__RECORDER_DIR", str(tmp_path / "recorder"))   # 진짜 녹음 폴더를 안 봄
    monkeypatch.setattr(collect, "gpu_ready", lambda: False)   # 그래픽카드 있는 PC 에서도 진짜로 받아쓰지 않게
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
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=lambda log=None: (_ for _ in ()).throw(RuntimeError("크롬 없음")))
    rec = [i for i in st["items"] if i["kind"] == "녹음"]
    assert len(rec) == 1 and rec[0]["status"] == "클로바 대기"   # 통화 녹음은 뺌, 클로바를 못 열면 기다림

    (env["down"] / "음성 261204_141043.txt").write_text(CLOVA, encoding="utf-8")
    (env["down"] / "메모.txt").write_text("그냥 글", encoding="utf-8")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=lambda log=None: (_ for _ in ()).throw(RuntimeError("크롬 없음")))
    rec = [i for i in st["items"] if i["kind"] == "녹음"]
    assert len(rec) == 1, "받아쓴 글이 기다리던 녹음 줄에 붙어야 함"
    assert rec[0]["status"] == "대기" and rec[0]["title"] == "질문을 설계하면 수업이 깊어진다"
    assert rec[0]["domain"] == "수업"

    collect.prep(st, ask=lambda f, p: pytest.fail("다시 요약하면 안 됨"), log=lambda m: None, clova=lambda log=None: pytest.fail("열 일 없음"))

    done = collect.apply_items(st, [rec[0]["no"]], env["vault"], today="2026-12-06")
    note = (env["vault"] / "00_Inbox" / done[0]).read_text(encoding="utf-8")
    assert note.startswith("---\ndomain: 수업\nengine: concept\ntopic: [질문 설계]\ntype: 리소스\n출처: 클로바노트 강의 녹음 (2026-12-04, 음성 261204_141043)")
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
    assert "domain: 사고" in note and '태그: ["생각"]' in note and "# 질문이 사고를 만든다" in note
    assert "출처: Google Keep (" in note and "판정: 승격" in note and '판정이유: "이어짐"' in note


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


class FakeClova:
    """클로바 노트 대역: 올린 녹음은 두 번째 조회 때 받아쓰기가 끝난다."""
    def __init__(self, notes=(), fail=False):
        self.notes, self.uploads, self.calls, self.closed, self.fail = list(notes), [], {}, False, fail

    def __call__(self, log=None):
        return self

    def recent_notes(self):
        return self.notes

    def status(self, n):
        return (n.get("recognitionStatus") or {}).get("status", "")

    def upload(self, path):
        self.uploads.append(Path(path).name)
        return "N-new"

    def transcript(self, note_id):
        self.calls[note_id] = self.calls.get(note_id, 0) + 1
        if self.fail:
            return "FAIL", ""
        if self.calls[note_id] < 2 and note_id == "N-new":
            return "PROCESSING", ""
        return "DONE", "# 음성\n[00:11] 참석자 1: 질문을 바꾸면 수업이 바뀝니다.\n"

    def close(self):
        self.closed = True


def test_block_lines():
    import clova
    lines = clova.block_lines([{"start": 11090, "sttLabel": "1", "text": " 안녕 "}, {"start": 3_725_000, "text": "끝"},
                               {"start": 0, "text": ""}])
    assert lines == ["[00:11] 참석자 1: 안녕", "[1:02:05] 끝"]


def test_clova_launch_catches_only_its_process_before_popen(monkeypatch, tmp_path):
    import clova
    events = []
    class Catch:
        def __init__(self, match):
            events.append("catch")
            self.match = match
        def wait(self, _seconds):
            assert self.match(20) is False
            assert self.match(21) is True
    class Quiet:
        qv = object()
        win32gui = type("Gui", (), {"EnumWindows": staticmethod(lambda *_a: None)})   # 팝업 숨기기가 창을 훑는다
        def catch(self, match, _seconds): return Catch(match)
    class Tab:
        def call(self, *_a, **_k): pass
        def wait_ready(self, **_k): pass
        def js(self, *_a, **_k): return "https://clovanote.naver.com/w/test"
    class Process: pid = 21
    monkeypatch.setattr(clova, "_quiet_window", Quiet)
    monkeypatch.setattr(clova.Clova, "_hwnd", lambda *_a: 0)
    monkeypatch.setattr(clova, "_window_pid", lambda hwnd: hwnd)
    monkeypatch.setattr(clova, "_up", lambda _port: True if events.count("popen") else False)
    monkeypatch.setattr(clova, "chrome_exe", lambda: "chrome.exe")
    def popen(_args):
        events.append("popen")
        return Process()
    monkeypatch.setattr(clova.subprocess, "Popen", popen)
    monkeypatch.setattr(clova.cdp_tab, "list_tabs", lambda: [])
    monkeypatch.setattr(clova.cdp_tab.Tab, "new", lambda *_a, **_k: type("Target", (), {"target_id": "new"})())
    monkeypatch.setattr(clova, "_Tab", lambda _id, **_k: Tab())
    monkeypatch.setattr(clova.Clova, "_grab_headers", lambda _self: None)
    c = clova.Clova(tmp_path / "profile")
    c.open()
    assert events == ["catch", "popen"]


@pytest.mark.parametrize("start,jumps,want", [(99, None, ["tab"]),   # 깨어 있으면 안 깨움
                                              (99, True, ["tab", "activate", "front", "draw", "tab"]),
                                              (99, False, ["tab", "activate", "draw", "tab"]),
                                              (10, False, ["tab", "activate", "tab"])])   # 사람이 그 창을 쓰는 중
def test_clova_wakes_tab_before_attach_without_taking_front(monkeypatch, tmp_path, start, jumps, want):
    import clova
    events = []
    class Gui:
        def GetForegroundWindow(self): return 10 if jumps and events[-1][0] == "activate" else start
        def SetWindowPos(self, *_a): pass
    class Quiet:
        qv = object()
        win32gui = type("Gui", (), {"EnumWindows": staticmethod(lambda *_a: None)})   # 팝업 숨기기가 창을 훑는다
        win32gui = Gui()
        win32con = type("Con", (), {"SWP_NOACTIVATE": 0x10, "SWP_NOZORDER": 0x4})()
        def _chrome_hwnds(self): return [10]
        def draw(self, hwnd): events.append(("draw", hwnd))
        def bring_front(self, hwnd): events.append(("front", hwnd))
    class Response:
        def read(self): return b""
    class Tab:
        def __init__(self, target, **_k):
            events.append(("tab", target))
            if jumps is not None and sum(e[0] == "tab" for e in events) == 1:
                raise TimeoutError("timed out in 6.0s")
        def call(self, *_a, **_k): pass
        def wait_ready(self, **_k): pass
        def js(self, *_a, **_k): return "https://clovanote.naver.com/w/test"
    monkeypatch.setattr(clova, "_quiet_window", Quiet)
    monkeypatch.setattr(clova, "_port_pid", lambda _port: 10)
    monkeypatch.setattr(clova, "_window_pid", lambda hwnd: hwnd)
    monkeypatch.setattr(clova, "_up", lambda _port: True)
    monkeypatch.setattr(clova.cdp_tab, "list_tabs", lambda: [{"id": "note-tab", "url": "https://clovanote.naver.com/w/test"}])
    monkeypatch.setattr(clova.urllib.request, "urlopen", lambda url, **_k: (events.append(("activate", url)) or Response()))
    monkeypatch.setattr(clova, "_Tab", Tab)
    monkeypatch.setattr(clova.Clova, "_grab_headers", lambda _self: None)
    clova.Clova(tmp_path / "profile").open()
    assert [e[0] for e in events] == want
    assert all(e[1].endswith("/json/activate/note-tab") for e in events if e[0] == "activate")


def test_clova_login_reveals_only_for_need_login(monkeypatch, capsys):
    import clova
    class C:
        def __init__(self): self.revealed = False; self.launched = None
        def reveal(self): self.revealed = True
    c = C()
    def need_login(**_kwargs):
        e = clova.NeedLogin("로그인 이유")
        e.clova = c
        raise e
    monkeypatch.setattr(collect, "open_clova", need_login)
    assert collect.main(["clova-login"]) == 0
    assert c.revealed and "로그인 이유" in capsys.readouterr().out


def test_clova_login_closes_a_new_chrome_after_success(monkeypatch):
    class C:
        launched = object()
        def __init__(self): self.closed = False
        def remaining(self): return 5, "2027-01-01"
        def recent_notes(self): return []
        def close(self): self.closed = True
    c = C()
    monkeypatch.setattr(collect, "open_clova", lambda **_kwargs: c)
    assert collect.main(["clova-login"]) == 0
    assert c.closed


def test_clova_open_without_quiet_window(monkeypatch, tmp_path):
    import clova
    class Tab:
        def call(self, *_a, **_k): pass
        def wait_ready(self, **_k): pass
        def js(self, *_a, **_k): return "https://clovanote.naver.com/w/test"
    monkeypatch.setattr(clova, "_quiet_window", lambda: None)
    monkeypatch.setattr(clova, "_up", lambda _port: True)
    monkeypatch.setattr(clova.cdp_tab, "list_tabs", lambda: [])
    monkeypatch.setattr(clova.cdp_tab.Tab, "new", lambda *_a, **_k: type("Target", (), {"target_id": "new"})())
    monkeypatch.setattr(clova, "_Tab", lambda _id, **_k: Tab())
    monkeypatch.setattr(clova.Clova, "_grab_headers", lambda _self: None)
    assert clova.Clova(tmp_path / "profile").open().ws == "test"


def test_clova_upload_then_fetch(env, monkeypatch):
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    (env["kakao"] / "음성 261204_141043.m4a").write_bytes(b"x")
    fake = FakeClova()
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=fake)
    it = st["items"][0]
    assert fake.uploads == ["음성 261204_141043.m4a"] and fake.closed
    assert it["status"] == "대기" and it["note_id"] == "N-new" and it["title"] == "질문을 설계하면 수업이 깊어진다"
    assert "참석자 1" in Path(it["transcript"]).read_text(encoding="utf-8")


def test_clova_reuses_same_name_note_and_lists_app_notes(env):
    (env["kakao"] / "음성 261204_141043.m4a").write_bytes(b"x")
    done = {"recognitionStatus": {"status": "DONE"}, "audioDuration": 5_000_000, "createdDate": "2099-01-01T00:00"}
    fake = FakeClova(notes=[{"noteId": "N-old", "noteName": "음성 261204_141043", **done},
                            {"noteId": "N-app", "noteName": "새로운 노트", **done},
                            {"noteId": "N-short", "noteName": "새로운 노트", **done, "audioDuration": 3000}])
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=fake, app_notes=True)
    assert fake.uploads == [], "같은 이름 노트가 있으면 다시 올리지 않음"
    rec, app = st["items"]
    assert rec["note_id"] == "N-old" and rec["status"] == "대기"
    assert app["note_id"] == "N-app" and app["status"] == "앱 노트"   # 가져오기 전까지는 받아쓴 글을 읽지 않음
    assert "N-app" not in fake.calls and len(st["items"]) == 2


def test_clova_login_problem_keeps_waiting(env):
    (env["kakao"] / "음성.m4a").write_bytes(b"x")
    st = collect.load_state(env["data"] / "state.json")

    def boom(log=None):
        raise RuntimeError("로그인 필요")
    collect.prep(st, log=lambda m: None, clova=boom)
    assert st["items"][0]["status"] == "클로바 대기" and "로그인" in st["items"][0]["error"]


def test_clova_fail_marks_item(env, monkeypatch):
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    (env["kakao"] / "음성.m4a").write_bytes(b"x")
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, log=lambda m: None, clova=FakeClova(fail=True))
    assert st["items"][0]["status"] == "클로바 실패"


def test_scrub_secrets():
    fake_pat = "github_pat_" + "A1" * 20
    text, n = collect.scrub_secrets(f"토큰 {fake_pat}\n서비스롤키: abcdefgh12345\n그냥 메모 2026년\nhttps://www.reddit.com")
    assert fake_pat not in text and "abcdefgh12345" not in text and n == 2
    assert "서비스롤키: [비밀값 가림]" in text and "그냥 메모 2026년" in text and "reddit.com" in text


def test_keep_web_skips_composer_and_blocks_secrets(env):
    data = {"notes": [{"title": "", "text": "메모 작성…", "items": [], "labels": []},
                      {"title": "", "text": "토큰 github_pat_" + "B2" * 20, "items": [], "labels": []},
                      {"title": "", "text": "긴 생각이 이어지다가 …", "items": [], "labels": []}]}
    (env["down"] / "keep-2026-12-06_1230.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    sent = []

    def ask(f, p):
        sent.append(Path(f).read_text(encoding="utf-8"))
        return "| 1 | 승격 | 토큰 메모 | 생산성 | 이유 |\n| 2 | 승격 | 긴 생각 | 자기 | 이유 |"
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=ask, log=lambda m: None)
    keep = [i for i in st["items"] if i["kind"] == "Keep"]
    assert len(keep) == 2, "입력 칸은 메모가 아님"
    assert "github_pat_B2" not in sent[0]
    assert keep[0]["secret"] and keep[0]["verdict"] == "버림"
    assert keep[1]["truncated"] and "잘린 글" in keep[1]["reason"]
    assert "github_pat_B2" not in Path(keep[0]["draft"]).read_text(encoding="utf-8")
    assert collect.apply_items(st, [keep[0]["no"]], env["vault"]) == [], "비밀값 메모는 볼트에 넣지 않음"


def test_downloads_env_override(env, tmp_path, monkeypatch):
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__DOWNLOADS", str(tmp_path))
    assert collect.downloads_dir() == tmp_path


def test_manual_txt_of_already_fetched_recording_is_not_summarized_again(env):
    st = collect.load_state(env["data"] / "state.json")
    collect.add_item(st, kind="녹음", source="음성 261204_141043.m4a", title="t", transcript="x", status="대기")
    (env["down"] / "음성 261204_141043.txt").write_text(CLOVA, encoding="utf-8")
    collect.prep(st, ask=lambda f, p: pytest.fail("다시 요약하면 안 됨"), log=lambda m: None,
                 clova=lambda log=None: pytest.fail("열 일 없음"))
    assert len(st["items"]) == 1


def test_auto_inbox_puts_everything_but_secrets(env, monkeypatch):
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX", "1")
    monkeypatch.setenv("PERSONAL_OBSIDANSYSTEM_MAIN__VAULT", str(env["vault"]))
    data = {"notes": [{"title": "", "text": "질문이 사고를 만든다", "items": [], "labels": []},
                      {"title": "", "text": "장보기 우유", "items": [], "labels": []},
                      {"title": "", "text": "토큰 github_pat_" + "C3" * 20, "items": [], "labels": []}]}
    (env["down"] / "keep-2026-12-06_2100.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: "| 1 | 승격 | 질문이 사고를 만든다 | 사고 | 이어짐 |\n| 2 | 버림 | 장보기 | 자기 | 할 일 |",
                 log=lambda m: None)
    names = sorted(x.name for x in (env["vault"] / "00_Inbox").iterdir())
    assert len(names) == 2, "버림 제안도 인박스에(거르기는 인박스에서), 비밀값 메모만 빠짐"
    texts = "".join((env["vault"] / "00_Inbox" / n).read_text(encoding="utf-8") for n in names)
    assert "github_pat_C3" not in texts and "판정: 버림" in texts
    assert [i["status"] for i in st["items"]] == ["반영", "반영", "버림"]


def test_drive_audio_dir_skips_old_and_dedupes_kakao(env, tmp_path, monkeypatch):
    drive = tmp_path / "drive"
    drive.mkdir()
    (drive / "옛 녹음.m4a").write_bytes(b"old")          # 동기화 앱이 한꺼번에 올린 옛 녹음
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUDIO_DIR", str(drive))
    no_clova = lambda log=None: (_ for _ in ()).throw(RuntimeError("크롬 없음"))
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=no_clova)
    assert [i for i in st["items"] if i["kind"] == "녹음"] == [], "처음 본 폴더의 기존 녹음은 건너뜀"

    (drive / "일기 1222.m4a").write_bytes(b"new")
    (env["kakao"] / "일기 1222.m4a").write_bytes(b"new")   # 같은 녹음을 카톡으로도
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=no_clova)
    rec = [i for i in st["items"] if i["kind"] == "녹음"]
    assert [i["source"] for i in rec] == ["일기 1222.m4a"] and rec[0]["status"] == "클로바 대기"


DAILY = """```markdown
---
date: 2026-12-22
---
## 조각
### [일기] 겨울 준비
- 내용: 오늘 창고 정리를 했다
### [생각] 짧은 안내가 집중을 살린다
- 내용: 안내를 짧게 했더니 잘 들었다
- domain: 수업

## 원문
오늘 창고 정리를 했다
```"""


def test_daily_recording_goes_to_daily_intake_inbox(env, monkeypatch):
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX", "1")
    monkeypatch.setenv("PERSONAL_OBSIDANSYSTEM_MAIN__VAULT", str(env["vault"]))
    st = collect.load_state(env["data"] / "state.json")
    t = env["data"] / "t.txt"
    t.write_text("일기. 오늘 창고 정리를 했다", encoding="utf-8")
    collect.add_item(st, kind="녹음", source="음성 261222_090000.m4a", title="t", transcript=str(t), status="요약 대기")
    monkeypatch.syspath_prepend(str(collect.SKILLS / "personal-daily-intake"))
    import intake
    routed = []
    monkeypatch.setattr(intake, "route", lambda md, source, log: routed.append((md.name, source)) or 0)
    monkeypatch.setattr(intake, "load_env", lambda **k: None)   # 실제 .env 를 올리면 다른 시험에 AUDIO_DIR 따위가 샘
    asked = []
    def ask(f, p):
        asked.append(p)
        return NOTE.replace("kind: 강의", "kind: 하루기록") if len(asked) == 1 else DAILY
    collect.prep(st, ask=ask, log=lambda m: None, clova=lambda log=None: pytest.fail("열 일 없음"))
    assert "음성 261222_090000.m4a" in asked[0], "녹음 이름(첫마디·갈래 힌트)을 요약 지침에 넣음"
    assert "2026-12-22" in asked[1]
    out = env["data"].parent / "personal-daily-intake" / "inbox" / "2026-12-22.md"
    assert out.is_file() and "[일기] 겨울 준비" in out.read_text(encoding="utf-8")
    assert st["items"][0]["status"] == "하루기록 보냄"
    assert routed == [("2026-12-22.md", "녹음")] and st["items"][0]["daily_route"] == "나눠 넣음", "바로 나눠 넣기(route)"
    assert not (env["vault"] / "00_Inbox").exists() or not list((env["vault"] / "00_Inbox").iterdir()), "00_Inbox 엔 안 넣음"


def test_daily_conversion_failure_falls_back_to_inbox_note(env, monkeypatch):
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX", "1")
    monkeypatch.setenv("PERSONAL_OBSIDANSYSTEM_MAIN__VAULT", str(env["vault"]))
    st = collect.load_state(env["data"] / "state.json")
    t = env["data"] / "t.txt"
    t.write_text("일기", encoding="utf-8")
    collect.add_item(st, kind="녹음", source="일기.m4a", title="t", transcript=str(t), status="요약 대기")
    answers = iter([NOTE.replace("kind: 강의", "kind: 하루기록"), "형식 아님"])
    collect.prep(st, ask=lambda f, p: next(answers), log=lambda m: None, clova=lambda log=None: pytest.fail("열 일 없음"))
    assert st["items"][0]["status"] == "반영", "하루 기록으로 못 바꾸면 요약 노트로라도 00_Inbox 에"


def test_shared_ledger_stops_other_pc(env, tmp_path, monkeypatch):
    drive = tmp_path / "drive"
    drive.mkdir()
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUDIO_DIR", str(drive))
    no_clova = lambda log=None: (_ for _ in ()).throw(RuntimeError("크롬 없음"))
    pc1 = collect.load_state(env["data"] / "state.json")
    collect.prep(pc1, ask=lambda f, p: NOTE, log=lambda m: None, clova=no_clova)   # 빈 폴더를 처음 봄
    (drive / "회의 1222.m4a").write_bytes(b"abc")
    collect.prep(pc1, ask=lambda f, p: NOTE, log=lambda m: None, clova=no_clova)
    assert [i["source"] for i in pc1["items"]] == ["회의 1222.m4a"]
    assert "회의 1222.m4a|3" in (drive / collect.LEDGER).read_text(encoding="utf-8")

    (drive / "일기 1223.m4a").write_bytes(b"abcd")      # PC2 가 처음 보기 전에 새로 올라온 녹음
    pc2 = collect.load_state(env["data"] / "state2.json")
    collect.prep(pc2, ask=lambda f, p: NOTE, log=lambda m: None, clova=no_clova)
    assert [i["source"] for i in pc2["items"]] == ["일기 1223.m4a"], "PC1 이 맡은 것은 건너뛰고, 새 것은 놓치지 않음"


def test_lesson_recordings_from_assistant(env, monkeypatch):
    day = env["data"].parent / "teacherlesson-assistant" / "sessions" / "2026-12-22"
    day.mkdir(parents=True)
    long_rec, short = day / "4교시_국어_110129.webm", day / "4교시_국어_103708.webm"
    long_rec.write_bytes(b"x" * 400_000)
    short.write_bytes(b"x" * 1000)
    (day / "4교시_국어_110129.webm.state.json").write_text("{}", encoding="utf-8")
    import time as _t
    hour_ago = _t.time() - 3600   # 녹음이 끝난 지 30초가 넘음
    os.utime(long_rec, (hour_ago, hour_ago))
    os.utime(short, (hour_ago, hour_ago))
    st = collect.load_state(env["data"] / "state.json")
    st["baseline"] = "2020-01-01T00:00:00"

    def fake_mp3(src):
        out = src.parent / "export" / (src.stem + ".mp3")
        out.parent.mkdir(exist_ok=True)
        out.write_bytes(b"mp3")
        return out
    monkeypatch.setattr(collect, "lesson_mp3", fake_mp3)
    asked = []
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=lambda log=None: (_ for _ in ()).throw(RuntimeError("x")))
    rec = [i for i in st["items"] if i["kind"] == "녹음"]
    assert [i["source"] for i in rec] == ["4교시_국어_110129.mp3"], "짧은 조각·state.json 은 뺌"
    assert rec[0]["hint"].startswith("수업 비서 수업 녹음") and collect.recorded_date(rec[0]) == "2026-12-22"
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=lambda log=None: (_ for _ in ()).throw(RuntimeError("x")))
    assert len([i for i in st["items"] if i["kind"] == "녹음"]) == 1, "두 번 넣지 않음"


def test_vault_falls_back_to_obsidian_open_vault(tmp_path, monkeypatch):
    v = tmp_path / "vault"
    (v / "00_Inbox").mkdir(parents=True)
    (tmp_path / "obsidian").mkdir()
    (tmp_path / "obsidian" / "obsidian.json").write_text(json.dumps({"vaults": {"a": {"path": str(v), "open": True}}}), encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("PERSONAL_OBSIDANSYSTEM_MAIN__VAULT", str(tmp_path / "다른 PC 경로"))
    assert collect.vault_path() == v


def test_recorded_on_prefers_drive_original_time(tmp_path):
    kakao, drive = tmp_path / "k", tmp_path / "d"
    kakao.mkdir(); drive.mkdir()
    (kakao / "1221.m4a").write_bytes(b"abc")
    (drive / "1221.m4a").write_bytes(b"abc")
    import time as _t
    from datetime import datetime as _dt
    day_before = _t.time() - 86400
    os.utime(drive / "1221.m4a", (day_before, day_before))
    assert collect.recorded_on(kakao / "1221.m4a", [kakao, drive]) == _dt.fromtimestamp(day_before).strftime("%Y-%m-%d")


def test_auto_login_rests_after_failure(tmp_path, monkeypatch):
    import clova
    monkeypatch.setattr(clova.naver_login, "central_env_path", lambda: tmp_path / ".env")
    clova.naver_login.start("id", "pw")
    c = clova.Clova(tmp_path / "chrome_clova", log=lambda m: None, login=("id", "pw"))
    with pytest.raises(clova.NeedLogin, match="쉬는 중"):
        c._auto_login()   # 화면(self.t)을 건드리기 전에 멈춤 — 거듭 시도하지 않음


@pytest.mark.parametrize("after,ok,why", [("https://clovanote.naver.com/w/abc/home", True, ""),
                                          ("https://nid.naver.com/user2/help/idSafetyRelease", False, "아이디가 보호조치됨")])
def test_auto_login_presses_once_and_records(tmp_path, monkeypatch, after, ok, why):
    import clova
    g = clova.naver_login
    monkeypatch.setattr(g, "central_env_path", lambda: tmp_path / ".env")
    monkeypatch.setattr(clova.time, "sleep", lambda s: None)
    sent = []

    class Tab:
        def call(self, m, params=None): sent.append((m, (params or {}).get("type")))
        def wait_ready(self, **kw): pass
        def js(self, code, **kw):
            if "getBoundingClientRect" in code: return [5, 5]
            if code == "location.href": return after
            return "회원님의 아이디를 보호하고 있습니다." if "innerText.slice" in code else True
    c = clova.Clova(tmp_path / "chrome_clova", log=lambda m: None, login=("id", "pw"))
    c.t = Tab()
    if ok:
        assert c._auto_login() == after
    else:
        with pytest.raises(clova.NeedLogin, match="보호조치"):
            c._auto_login()
        with pytest.raises(clova.NeedLogin, match="쉬는 중"):
            c._auto_login()
    assert sent.count(("Input.dispatchMouseEvent", "mousePressed")) == 1
    row = g._tries("id", "pw")[-1]
    assert (row["ok"], row["why"]) == (ok, why)


def _clear_naver(monkeypatch):
    for k in ["NAVER", "NAVER_ID", "NAVER_PW"] + [f"NAVER_{n}_{x}" for n in range(1, 5) for x in ("ID", "PW")] + [
            f"NAVER_{x}_{n}" for n in range(2, 5) for x in ("ID", "PW")]:
        monkeypatch.delenv(k, raising=False)
        monkeypatch.delenv(f"PERSONAL_KNOWLEDGE_INBOX__{k}", raising=False)


def test_naver_login_from_env(monkeypatch):
    _clear_naver(monkeypatch)
    monkeypatch.setenv("NAVER_1_ID", "someone")
    assert collect.naver_login() is None
    monkeypatch.setenv("NAVER_1_PW", "x")
    assert collect.naver_login() == ("someone", "x")


def test_naver_login_reads_old_names(monkeypatch):
    """.env 가 옛 사본으로 되돌아가도 로그인된다(ISSUE-013)."""
    _clear_naver(monkeypatch)
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__NAVER_ID", "old")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__NAVER_PW", "x")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__NAVER_ID_2", "two")
    assert collect.naver_login() == ("old", "x")
    assert collect.naver_login(2) is None, "비밀번호가 비면 안 씀"


def _recorder(tmp_path, name: str, data: bytes, ago: int = 3600) -> Path:
    import time as _t
    d = tmp_path / "recorder"
    d.mkdir(exist_ok=True)
    p = d / name
    p.write_bytes(data)
    os.utime(p, (_t.time() - ago,) * 2)
    return p


def test_windows_recorder_reused_name(env, tmp_path):
    no_clova = lambda log=None: (_ for _ in ()).throw(RuntimeError("크롬 없음"))
    run = lambda: collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=no_clova)
    st = collect.load_state(env["data"] / "state.json")
    p = _recorder(tmp_path, "녹음 (2).m4a", b"a" * 400_000)
    _recorder(tmp_path, "녹음.m4a", b"a" * 1000)                       # 3초짜리
    _recorder(tmp_path, "옛것.m4a", b"b" * 400_000, ago=90 * 86400)    # 기준일보다 앞
    _recorder(tmp_path, "녹음 (3).m4a", b"c" * 400_000, ago=0)         # 아직 녹음 중
    run()
    assert len(st["items"]) == 1 and st["items"][0]["source"].startswith("녹음 (2) 2")
    assert Path(st["items"][0]["path"]).is_file()
    p.rename(p.with_name("연수.m4a"))                                   # 처리한 뒤 이름만 바꿈
    run()
    assert len(st["items"]) == 1
    _recorder(tmp_path, "녹음 (2).m4a", b"d" * 500_000, ago=60)        # 같은 이름으로 새 녹음
    run()
    assert len({i["source"] for i in st["items"]}) == 2, "클로바에서 옛 노트와 섞이지 않게 이름이 달라야 함"


def test_clova_login_blocked_falls_to_gpu(env, monkeypatch):
    (env["kakao"] / "연수.m4a").write_bytes(b"x")
    monkeypatch.setattr(collect, "gpu_ready", lambda: True)
    out = env["data"] / "연수.txt"
    out.write_text("[00:00] 질문 설계", encoding="utf-8")
    monkeypatch.setattr(collect, "whisper_text", lambda p: out)
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=lambda log=None: (_ for _ in ()).throw(RuntimeError("2단계 인증")))
    it = st["items"][0]
    assert it["status"] == "대기" and it["engine"] == "whisper" and "error" not in it
    assert "출처: 이 PC 받아쓰기 강의 녹음" in collect.note_md(it)


def _ready(st, env, **kw):
    d = env["data"] / f"d{len(st['items'])}.md"
    d.write_text(collect.clean_answer(NOTE), encoding="utf-8")
    return collect.add_item(st, kind="녹음", source="녹음 (2) 261225_063206.m4a", title="질문을 설계하면 수업이 깊어진다",
                            draft=str(d), recorded="2026-12-25", **kw)


def test_recording_note_goes_to_vault_worker(env, monkeypatch):
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX", "1")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__VAULT_HANDOFF", "1")
    monkeypatch.syspath_prepend(str(collect.SKILLS / "personal-daily-intake"))
    import intake
    sent = []
    monkeypatch.setattr(intake, "send_vault_job", lambda txt, text, *a: sent.append((text("160"), a[3])) or "160")
    st = {"items": []}
    _ready(st, env)
    _ready(st, env, hint="수업 비서 수업 녹음")
    names = collect.auto_inbox(st, log=lambda m: None, vault=env["vault"])
    assert [i["status"] for i in st["items"]] == ["작업자에게 맡김", "반영"] and len(names) == 1, "수업 녹음은 예전처럼 인박스"
    text, files = sent[0]
    assert "claude-web-160.md" in text and files[0].name in text
    assert "(2026-12-25, 녹음 (2) 261225_063206)" in files[0].read_text(encoding="utf-8")


def test_recording_note_falls_back_to_inbox(env, monkeypatch):
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__AUTO_INBOX", "1")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__VAULT_HANDOFF", "1")
    monkeypatch.syspath_prepend(str(collect.SKILLS / "personal-daily-intake"))
    import intake
    monkeypatch.setattr(intake, "send_vault_job", lambda *a: (_ for _ in ()).throw(RuntimeError("매니저 꺼짐")))
    st = {"items": []}
    _ready(st, env)
    assert len(collect.auto_inbox(st, log=lambda m: None, vault=env["vault"])) == 1
    assert st["items"][0]["status"] == "반영"


def test_my_thought_is_always_blank():
    head = "# 제목\n\n## 기억할 말\n> 말\n\n"
    assert collect.blank_my_thought(head + "## 내 생각\n- 과정이 인상적이다.\n---\n") == head + "## 내 생각\n-\n"
    assert collect.blank_my_thought(head + "## 내 생각\n- 좋다\n\n## 연결\n- [[가]]\n") == head + "## 내 생각\n-\n## 연결\n- [[가]]\n"
    assert collect.blank_my_thought(head) == head


def test_strip_title_tag():
    assert collect.strip_title_tag("제목 — 국어 시간에 사실과 생각을 구분한다") == "국어 시간에 사실과 생각을 구분한다"
    assert collect.strip_title_tag("교육활동 피드백 — 외부 교육과 생존 수영을 돌아보다") == "외부 교육과 생존 수영을 돌아보다"
    assert collect.strip_title_tag("질문을 바꾸면 수업이 깊어진다") == "질문을 바꾸면 수업이 깊어진다"
    assert collect.strip_title_tag("수업 — 짧음") == "수업 — 짧음"


# ── 클로바 계정 여러 개 (ISSUE-012) ──

class QuotaClova(FakeClova):
    def __init__(self, left, name, **kw):
        super().__init__(**kw)
        self.left, self.name, self.opened = left, name, 0

    def __call__(self, log=None):
        self.opened += 1
        return self

    def remaining(self):
        return self.left, "2027-01-08"

    def upload(self, path):
        super().upload(path)
        return f"{self.name}-{Path(path).stem}"


def _two(env, monkeypatch, minutes: dict, left=(50, 300)):
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    monkeypatch.setattr(collect, "audio_minutes", lambda p: minutes[p.name])
    for name in minutes:
        (env["kakao"] / name).write_bytes(name.encode())
    one, two = QuotaClova(left[0], "A"), QuotaClova(left[1], "B")
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova={1: one, 2: two})
    return st, one, two, {it["source"]: it for it in st["items"]}


def test_second_account_takes_what_does_not_fit(env, monkeypatch):
    st, one, two, items = _two(env, monkeypatch, {"가.m4a": 40, "나.m4a": 40})
    assert len(one.uploads) == 1 and len(two.uploads) == 1 and set(one.uploads + two.uploads) == {"가.m4a", "나.m4a"}
    assert {it["account"] for it in items.values()} == {1, 2}
    assert all(it["status"] == "대기" and "error" not in it for it in items.values())
    assert all(k.startswith("A-") for k in one.calls) and all(k.startswith("B-") for k in two.calls), "받아쓴 글은 올린 계정에서"
    assert one.closed and two.closed


def test_second_account_not_opened_when_first_is_enough(env, monkeypatch):
    _, one, two, _ = _two(env, monkeypatch, {"가.m4a": 40})
    assert one.uploads == ["가.m4a"] and two.opened == 0


def test_over_limit_recording_is_not_uploaded(env, monkeypatch):
    _, one, two, items = _two(env, monkeypatch, {"긴.m4a": 186}, left=(500, 500))
    assert one.opened == two.opened == 0, "올릴 수 없는 녹음 때문에 크롬을 띄우지 않음"
    assert items["긴.m4a"]["status"] == "클로바 대기" and "180분" in items["긴.m4a"]["error"]


def test_all_accounts_short_keeps_waiting(env, monkeypatch):
    _, one, two, items = _two(env, monkeypatch, {"가.m4a": 40}, left=(10, 20))
    assert one.uploads == two.uploads == []
    assert items["가.m4a"]["status"] == "클로바 대기" and "2027-01-08" in items["가.m4a"]["error"]


def test_first_account_login_problem_falls_to_second(env, monkeypatch):
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    monkeypatch.setattr(collect, "audio_minutes", lambda p: 40)
    (env["kakao"] / "가.m4a").write_bytes(b"x")

    def boom(log=None):
        raise RuntimeError("로그인 필요")
    two = QuotaClova(300, "B")
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova={1: boom, 2: two})
    assert two.uploads == ["가.m4a"] and st["items"][0]["status"] == "대기" and "error" not in st["items"][0]


def test_clova_accounts_from_env(monkeypatch, tmp_path):
    import clova
    _clear_naver(monkeypatch)
    assert collect.clova_accounts() == [1]
    monkeypatch.setenv("NAVER_2_ID", "둘째")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__NAVER", "1, 2,3")
    assert collect.clova_accounts() == [1], "비밀번호가 비면 안 씀"
    monkeypatch.setenv("NAVER_2_PW", "x")
    assert collect.clova_accounts() == [1, 2] and collect.naver_login(2) == ("둘째", "x")
    monkeypatch.setenv("PERSONAL_KNOWLEDGE_INBOX__NAVER", "2,1")
    monkeypatch.setenv("NAVER_1_ID", "첫째"); monkeypatch.setenv("NAVER_1_PW", "y")
    assert collect.clova_accounts() == [2, 1], "적은 차례대로"
    assert len(set(clova.PORTS)) >= collect.MAX_CLOVA_ACCOUNTS


def test_pending_note_with_missing_recorded_account_keeps_reason():
    st = {"items": [{"kind": "녹음", "source": "음성.m4a", "status": "클로바 대기", "account": 3}]}
    messages = []
    collect.clova_step(st, log=messages.append, factory={1: lambda _log=None: pytest.fail("계정 1로 다시 올리면 안 됨")})
    assert "계정3번이 현재 계정 목록에 없어요" in st["items"][0]["error"]
    assert messages and "계정3번" in messages[0]


def test_kst_day():
    import clova
    assert clova.kst_day("2027-01-07T15:00:00.000Z") == "2027-01-08" and clova.kst_day("") == ""


def test_picture_book_recordings_are_not_transcribed(tmp_path):
    """'그림책 <제목>' 은 아기 책 리더 몫 — 드라이브·카톡 어느 쪽으로 와도 받아쓰지 않는다. 비슷한 이름은 그대로 받아쓴다."""
    for name in ("그림책 달님안녕.m4a", "그림책수업 협의.m4a", "수업 그림책 읽기.m4a", "일기.m4a"):
        (tmp_path / name).write_bytes(b"x")
    st = {"baseline": "2000-01-01", "files": {}}
    for shared in (True, False):
        assert [p.name for p in collect.new_audio(tmp_path, st, shared)] == ["그림책수업 협의.m4a", "수업 그림책 읽기.m4a", "일기.m4a"]


# ── 올리다 실패하면 남는 0분짜리 빈 노트 (ISSUE-012) ──

class BrokenClova(FakeClova):
    """올리기가 fails 번 실패하고, 실패할 때마다 같은 이름의 0분짜리 빈 노트가 남는다."""
    def __init__(self, fails, **kw):
        super().__init__(**kw)
        self.fails = fails

    def upload(self, path):
        super().upload(path)
        if self.fails:
            self.fails -= 1
            self.notes.append({"noteId": f"N-empty{self.fails}", "noteName": Path(path).stem, "audioDuration": 0, "recognitionStatus": {"status": "FAIL"}})
            raise RuntimeError("올리기가 끝나지 않았어요")
        return "N-new"


def _broken(env, monkeypatch, fails, runs):
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    monkeypatch.setattr(collect, "gpu_ready", lambda: False)
    (env["kakao"] / "음성.m4a").write_bytes(b"x")
    fake = BrokenClova(fails)
    st = collect.load_state(env["data"] / "state.json")
    for _ in range(runs):
        collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=fake)
    return fake, st["items"][0]


def test_empty_note_from_failed_upload_is_uploaded_again(env, monkeypatch):
    fake, it = _broken(env, monkeypatch, fails=1, runs=2)
    assert len(fake.uploads) == 2 and it["note_id"] == "N-new" and it["status"] == "대기"
    assert "error" not in it and "upload_tries" not in it


def test_upload_failing_twice_stops_making_empty_notes(env, monkeypatch):
    fake, it = _broken(env, monkeypatch, fails=5, runs=4)
    assert len(fake.uploads) == 2 and len(fake.notes) == 2
    assert it["status"] == "클로바 대기" and "두 번 실패" in it["error"] and "note_id" not in it


def test_note_with_audio_wins_over_empty_note_of_same_name(env, monkeypatch):
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    (env["kakao"] / "음성.m4a").write_bytes(b"x")
    fake = FakeClova(notes=[{"noteId": "N-full", "noteName": "음성", "audioDuration": 60_000},
                            {"noteId": "N-empty", "noteName": "음성", "audioDuration": 0}])
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda f, p: NOTE, log=lambda m: None, clova=fake)
    assert fake.uploads == [] and st["items"][0]["note_id"] == "N-full"


def test_processing_zero_duration_note_is_reused_not_reuploaded(env, monkeypatch):
    monkeypatch.setattr(collect.time, "sleep", lambda _s: None)
    monkeypatch.setattr(collect, "audio_minutes", lambda _p: 1)
    (env["kakao"] / "pending.m4a").write_bytes(b"x")
    note = {"noteId": "N-processing", "noteName": "pending", "audioDuration": 0,
            "recognitionStatus": {"status": "PROCESSING"}}
    fake = FakeClova(notes=[note])
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda _f, _p: NOTE, log=lambda _m: None, clova=fake)
    assert fake.uploads == [] and st["items"][0]["note_id"] == "N-processing"


def test_transcribe_hash_record_is_reused_by_collect(env, monkeypatch):
    import importlib.util
    import wave
    audio = env["kakao"] / "shared.wav"
    with wave.open(str(audio), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b"\0\0" * 8000)
    path = collect.SKILLS / "util-transcribe" / "transcribe_file.py"
    spec = importlib.util.spec_from_file_location("test_shared_transcribe", path)
    tf = importlib.util.module_from_spec(spec); spec.loader.exec_module(tf)
    monkeypatch.setattr(tf.skill_env, "data_dir", lambda _name=None: env["data"].parent / "util-transcribe")
    tf.remember(audio, "N-shared", 1)
    fake = FakeClova(notes=[{"noteId": "N-shared", "noteName": "shared", "audioDuration": 60_000}])
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda _f, _p: NOTE, log=lambda _m: None, clova=fake)
    assert fake.uploads == [] and st["items"][0]["note_id"] == "N-shared"


def test_collect_upload_is_written_to_transcribe_hash_record(env, monkeypatch):
    import importlib.util
    import wave
    audio = env["kakao"] / "collect.wav"
    with wave.open(str(audio), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b"\0\0" * 8000)
    monkeypatch.setattr(collect, "audio_minutes", lambda _p: 1)
    path = collect.SKILLS / "util-transcribe" / "transcribe_file.py"
    spec = importlib.util.spec_from_file_location("test_shared_transcribe_reverse", path)
    tf = importlib.util.module_from_spec(spec); spec.loader.exec_module(tf)
    monkeypatch.setattr(tf.skill_env, "data_dir", lambda _name=None: env["data"].parent / "util-transcribe")
    fake = FakeClova()
    st = collect.load_state(env["data"] / "state.json")
    collect.prep(st, ask=lambda _f, _p: NOTE, log=lambda _m: None, clova=fake)
    assert tf.lookup(audio) == ("N-new", 1)
