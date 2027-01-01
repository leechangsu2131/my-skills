"""코멧에 묻고 답을 받는 도구 (ISSUE-289). 화면 모양은 2026-12-30 실제 화면에서 본 것."""
import pytest

import comet_web as c
from comet_web import Node as N

REAL_RECORD_FAILED = c.web_stop.record_failed
REAL_RECORD_SUCCESS = c.web_stop.record_success
REAL_REPEAT_BLOCKED = c.web_stop.repeat_blocked


def text(name):
    return N("Text", name)


def link(name, href):
    return N("Hyperlink", name, href=href, kids=[text(name)])


def para(*kids):
    return N("Group", cls="my-2 [&+p]:mt-4", kids=list(kids))


def cell(*kids):
    return N("DataItem", "칸 이름은 안 씀" if kids else "", kids=list(kids))


TABLE = N("Table", kids=[
    N("DataItem", kids=[cell(text("돈을 댄 쪽")), cell(text("몫"))]),
    N("DataItem", kids=[cell(text("연금")), cell(text("42 "), N("Group", "보고서 제목", kids=[link("신뢰할 수 있는 도메인 federalreserve", "https://fed.gov/a.htm?x=1&utm_source=p")]))]),
    N("DataItem", kids=[cell(text("합계")), cell()]),
])
ANSWER = N("Group", kids=[
    para(text("첫 문단. "), text("사용 한도에 도달했다는 말이 든 답")),
    N("Text", "1. 제목", cls="font-semibold leading-tight", kids=[text("1. 제목")]),
    TABLE,
    N("List", kids=[N("ListItem", "이름", kids=[text("• "), para(text("주소: "), link("원문", "https://example.com/x"))]),
                    N("ListItem", "이름", kids=[text("2. "), para(text("둘째"))])]),
])


def page(question="첫 줄 질문\n둘째 줄", answer=ANSWER, done=True, busy=False, extra=()):
    thread = [N("Button", "쿼리 복사"), para(*[text(x) for x in question.splitlines()]),
              N("Group", kids=[N("Button", "완료됨 56초", kids=[text("완료됨")])]), answer]
    if done:
        thread += [N("Button", "복사"), N("Group", kids=[N("Button", "2개 출처")])]
    side = N("List", kids=[N("ListItem", "지난 질문: 로그인", kids=[link("지난 질문", "https://www.perplexity.ai/session/old"), text("로그인")])])
    return N("Page", kids=[side, N("Group", kids=thread), *([N("Button", "응답 중지(Esc)")] if busy else []), *extra])


SOURCES = N("Window", kids=[N("Button", "출처"), N("Group", kids=[
    N("Hyperlink", "긴 이름", href="https://fed.gov/a.htm?utm_source=p", kids=[text("federalreserve"), text("보고서 제목")]),
    N("Hyperlink", "긴 이름", href="https://fed.gov/b.htm", kids=[text("federalreserve"), text("둘째 보고서")])])])


class Fake:
    launch_seconds = 0.1

    def __init__(self, pages, error=None):
        self.pages, self.error = list(pages), error
        self.launched, self.closed, self.pressed = [], 0, 0

    def launch(self, url):
        self.launched.append(url)
        if self.error:
            raise self.error
        return 7

    def url(self, hwnd):
        return "https://www.perplexity.ai/session/abc"

    def page(self, hwnd):
        item = self.pages.pop(0) if len(self.pages) > 1 else self.pages[0]
        if isinstance(item, Exception):
            raise item
        return item

    def press(self, hwnd, node):
        self.pressed += 1
        self.pages = [page(extra=[SOURCES])]
        return True

    def close(self, hwnd):
        self.closed += 1


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    log = {"failed": [], "ok": [], "human": []}
    monkeypatch.setattr(c.time, "sleep", lambda s: None)
    monkeypatch.setattr(c.web_stop, "blocked", lambda site: None)
    monkeypatch.setattr(c.web_stop, "repeat_blocked", lambda site, prompt: prompt in log["failed"])
    monkeypatch.setattr(c.web_stop, "record_failed", lambda site, prompt: log["failed"].append(prompt))
    monkeypatch.setattr(c.web_stop, "record_success", lambda site, prompt: (log["ok"].append(prompt), log["failed"].remove(prompt) if prompt in log["failed"] else None))
    monkeypatch.setattr(c.web_stop, "human_check", lambda site: log["human"].append(site))
    return log


def test_answer_becomes_markdown_with_table_and_real_addresses():
    md = c.answer_md(ANSWER)
    assert "## 1. 제목" in md
    assert "| 돈을 댄 쪽 | 몫 |\n| --- | --- |\n| 연금 | 42 [federalreserve](https://fed.gov/a.htm?x=1) |\n| 합계 |  |" in md
    assert "- 주소: [원문](https://example.com/x)\n2. 둘째" in md
    assert "utm_" not in md and "신뢰할 수 있는 도메인" not in md


def test_only_text_between_question_and_copy_button_is_the_answer(tmp_path, quiet):
    out = tmp_path / "답.md"
    msg = c.run("첫 줄 질문\n둘째 줄", str(out), native=Fake([page()]))
    saved = out.read_text(encoding="utf-8")
    assert "지난 질문" not in saved and "완료됨" not in saved and "첫 줄 질문" not in saved
    assert "https://www.perplexity.ai/session/abc" in saved and "보고서 제목 — https://fed.gov/a.htm" in saved
    assert "표 1개 · 출처 2개" in msg and quiet["failed"] == []


def test_does_not_finish_while_answering_or_while_text_changes(tmp_path):
    half = N("Group", kids=[para(text("쓰는 중"))])
    fake = Fake([page(answer=half, done=False, busy=True), page(answer=half, busy=True), page(answer=half), page(), page()])
    out = tmp_path / "답.md"
    c.run("첫 줄 질문", str(out), native=fake)
    assert "쓰는 중" not in out.read_text(encoding="utf-8")


def test_screen_error_while_drawing_is_read_again_without_resending(tmp_path):
    fake = Fake([c.CometWebError("COM"), page(), page()])
    c.run("첫 줄 질문", str(tmp_path / "답.md"), native=fake)
    assert len(fake.launched) == 1


def test_question_goes_in_address_whole_and_too_long_is_not_sent(tmp_path, quiet):
    fake = Fake([page()])
    c.run("첫 줄 질문\n둘째 줄 & 100%", str(tmp_path / "답.md"), native=fake)
    query = c.urllib.parse.parse_qs(c.urllib.parse.urlsplit(fake.launched[0]).query)
    assert query["q"] == ["첫 줄 질문\n둘째 줄 & 100%"]
    long = Fake([page()])
    with pytest.raises(c.NotSent, match="너무 깁니다"):
        c.run("가" * 2000, str(tmp_path / "답.md"), native=long)
    assert long.launched == [] and quiet["failed"] == []


def test_timeout_keeps_question_from_being_sent_twice(tmp_path, quiet):
    fake = Fake([page(done=False, busy=True)])
    with pytest.raises(c.CometWebError, match="read --url https://www.perplexity.ai/session/abc"):
        c.run("첫 줄 질문", str(tmp_path / "답.md"), timeout=0.01, native=fake)
    assert quiet["failed"] == ["첫 줄 질문"] and fake.closed == 1
    with pytest.raises(c.NotSent, match="이미 보냈는데"):
        c.run("첫 줄 질문", str(tmp_path / "답.md"), native=fake)
    assert len(fake.launched) == 1


def test_open_comet_that_cannot_be_read_is_not_counted_as_sent(tmp_path, quiet):
    with pytest.raises(c.NotSent, match="닫고"):
        c.run("첫 줄 질문", str(tmp_path / "답.md"), native=Fake([page()], c.NotSent("코멧 창을 모두 닫고 다시")))
    assert quiet["failed"] == []


@pytest.mark.parametrize("words,kind,closed", [
    ("Verify you are human", "사람 확인", 0), ("로그인", "로그인이 풀렸", 0), ("검색 한도에 도달했습니다", "사용 한도", 1)])
def test_stops_on_person_check_login_and_limit(tmp_path, quiet, words, kind, closed):
    fake = Fake([page(done=False, extra=[text(words)])])
    with pytest.raises(c.CometWebError, match=kind):
        c.run("첫 줄 질문", str(tmp_path / "답.md"), native=fake)
    assert fake.closed == closed   # 사람이 할 일이 있으면 그 창을 남긴다
    assert bool(quiet["human"]) == (kind == "사람 확인")


def test_words_in_answer_or_sidebar_do_not_stop():
    assert c.screen_stop(page()) is None


def test_other_question_on_screen_is_not_saved(tmp_path):
    out = tmp_path / "답.md"
    with pytest.raises(c.CometWebError, match="보낸 글과 다릅니다"):
        c.run("전혀 다른 물음", str(out), native=Fake([page()]))
    assert not out.exists()


def test_answer_stays_when_sources_cannot_be_opened(tmp_path, quiet):
    fake = Fake([page()])
    fake.press = lambda hwnd, node: False
    out = tmp_path / "답.md"
    c.run("첫 줄 질문", str(out), native=fake)
    saved = out.read_text(encoding="utf-8")
    assert "주의: 손이 계속 바빠" in saved and "| 연금 |" in saved and quiet["failed"] == []


def test_reading_old_chat_records_nothing_and_sends_nothing(tmp_path, quiet):
    fake = Fake([page()])
    c.run("", str(tmp_path / "답.md"), url="https://www.perplexity.ai/session/abc", native=fake)
    assert fake.launched == ["https://www.perplexity.ai/session/abc"] and quiet["ok"] == []
    assert c.main(["read", "--url", "https://example.com/", "--out", str(tmp_path / "x.md")]) == 1


def test_limit_word_in_half_written_answer_does_not_stop_but_a_dead_answer_does(tmp_path):
    assert c.screen_stop(page(done=False)) is None
    fake = Fake([page(answer=para(text("오늘 검색 한도에 도달했습니다")), done=False)])
    with pytest.raises(c.LimitReached, match="멈췄습니다.*한도에 도달"):
        c.run("첫 줄 질문", str(tmp_path / "답.md"), native=fake)


def test_confirmed_limit_clears_real_repeat_lock_before_next_account(tmp_path):
    path = tmp_path / "web-stops.json"
    REAL_RECORD_FAILED("comet", "확인된 한도 질문", file=path)
    assert REAL_REPEAT_BLOCKED("comet", "확인된 한도 질문", file=path)
    REAL_RECORD_SUCCESS("comet", "확인된 한도 질문", file=path)
    assert not REAL_REPEAT_BLOCKED("comet", "확인된 한도 질문", file=path)


def test_refresh_one_profile_preserves_other_profiles_state(tmp_path, monkeypatch):
    profiles = [{"folder": "Default", "base": "changsu"}, {"folder": "Profile 2", "base": "soyeon"}]
    monkeypatch.setattr(c, "comet_profiles", lambda: profiles)
    old_hash = c.email_hash("old account")
    path = tmp_path / "accounts.json"
    c.write_account_state({"accounts": {"changsu-1": {"profile": "Default", "email_sha256": old_hash,
        "last_used": "yesterday", "cooldown_until": None}}, "threads": {}, "limits": {}}, path)
    class Managed:
        launched = []
        def launch(self, _url, profile_directory=None):
            self.launched.append(profile_directory); return 1
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return "fake current", [("fake second", None)]
        def close(self, _hwnd): pass
    native = Managed()
    aliases = c.refresh_accounts(native, path, only_profile="Profile 2")
    assert native.launched == ["Profile 2"]
    assert {x["alias"] for x in aliases} == {"soyeon-1", "soyeon-2"}
    saved = c.read_account_state(path)["accounts"]
    assert saved["changsu-1"]["last_used"] == "yesterday"


def test_current_account_is_not_selected_again(tmp_path, monkeypatch):
    email = "fake current"
    item = {"alias": "changsu-1", "folder": "Default", "hash": c.email_hash(email), "email": email}
    path = tmp_path / "accounts.json"
    c.write_account_state({"accounts": {"changsu-1": {"profile": "Default", "email_sha256": item["hash"],
        "last_used": None, "cooldown_until": None}}, "threads": {}, "limits": {}}, path)
    class Managed:
        initial_windows = set()
        selected = []
        def launch(self, _url, profile_directory=None): return 7
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return email, []
        def close(self, _hwnd): pass
    native = Managed()
    monkeypatch.setattr(c, "comet_profiles", lambda: [{"folder": "Default", "base": "changsu"}])
    monkeypatch.setattr(c, "refresh_accounts", lambda *a, **k: [item])
    monkeypatch.setattr(c, "run", lambda *_a, **_k: "코멧: 답 저장\n대화: https://www.perplexity.ai/session/same")
    c.ask_account("현재 계정 질문", str(tmp_path / "answer.md"), native=native, state_path=path)
    assert native.selected == []


def test_read_unknown_url_tries_current_account_once(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "comet_profiles", lambda: [{"folder": "Default", "base": "changsu"}])
    class Current:
        def __init__(self): self.launches = []; self.closed = 0
        def launch(self, url): self.launches.append(url); return 4
        def account_menu(self, hwnd): return "fake current", []
        def window_profile(self, hwnd): return "Default"
        def close(self, hwnd): self.closed += 1
    native = Current()
    monkeypatch.setattr(c, "run", lambda *a, **k: "현재 계정에서 읽음")
    result = c.read_account("https://www.perplexity.ai/session/unknown", str(tmp_path / "out.md"), 60,
                            native=native, state_path=tmp_path / "empty.json")
    assert result == "현재 계정에서 읽음"
    assert native.launches == ["https://www.perplexity.ai/session/unknown"] and native.closed == 1


@pytest.mark.parametrize("target_is_current,person_profiles,expected_switches", [
    (True, [], []),
    (False, [], ["fake target", "fake current"]),
])
def test_read_known_thread_uses_menu_email_and_restores_profile_account(
        tmp_path, monkeypatch, target_is_current, person_profiles, expected_switches):
    current, target = "fake current", "fake target"
    wanted = target
    path = tmp_path / "accounts.json"
    c.write_account_state({"accounts": {
        "soyeon-1": {"profile": "Profile 2", "email_sha256": c.email_hash(wanted)},
    }, "threads": {"https://www.perplexity.ai/session/known": {"alias": "soyeon-1"}}}, path)

    class Managed:
        initial_windows = {10} if person_profiles else set()
        selected = []
        account = wanted if target_is_current else current
        def launch(self, _url, profile_directory=None): assert profile_directory == "Profile 2"; return 20
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return self.account, [(target, None)]
        def window_profile(self, hwnd): assert hwnd == 10; return person_profiles[0]
        def select_account(self, _hwnd, email): self.selected.append(email); self.account = email
        def close(self, _hwnd): pass

    native = Managed()
    monkeypatch.setattr(c, "run", lambda *_a, **_k: "읽은 대화")
    result = c.read_account("https://www.perplexity.ai/session/known", str(tmp_path / "out.md"), 60,
                            native=native, state_path=path)
    assert result == "읽은 대화"
    assert native.selected == expected_switches
    assert native.account == (wanted if target_is_current else current)


def test_read_known_thread_does_not_switch_profile_in_use(tmp_path):
    path = tmp_path / "accounts.json"
    c.write_account_state({"accounts": {
        "soyeon-1": {"profile": "Profile 2", "email_sha256": c.email_hash("fake target")},
    }, "threads": {"https://www.perplexity.ai/session/known": {"alias": "soyeon-1"}}}, path)
    class Managed:
        initial_windows = {10}
        def launch(self, *_a, **_k): return 20
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return "fake current", [("fake target", None)]
        def window_profile(self, _hwnd): return "Profile 2"
        def select_account(self, *_a): raise AssertionError("선생님 사용 중인 프로필을 바꾸면 안 됨")
        def close(self, _hwnd): pass
    with pytest.raises(c.NotSent, match="사용 중"):
        c.read_account("https://www.perplexity.ai/session/known", str(tmp_path / "out.md"), 60,
                        native=Managed(), state_path=path)


def test_damaged_question_is_not_sent(tmp_path, monkeypatch):
    launched = []
    monkeypatch.setattr(c, "Native", lambda: type("Never", (), {"__init__": lambda self: launched.append(1)})())
    with pytest.raises(c.NotSent, match="질문 파일의 글자가 깨져 있습니다. UTF-8 로 다시 저장해 주세요"):
        c.ask_account("?? ????? ?? ?? ??? ??", str(tmp_path / "out.md"))
    assert launched == []


@pytest.mark.parametrize("chosen,expected_runs", [("", ["fake second"]), ("changsu-1", [])])
def test_missing_menu_account_skips_only_automatic_candidate(tmp_path, monkeypatch, chosen, expected_runs):
    first, second, current = "fake first", "fake second", "fake current"
    aliases = [
        {"alias": "changsu-1", "folder": "Default", "hash": c.email_hash(first), "email": first},
        {"alias": "changsu-2", "folder": "Default", "hash": c.email_hash(second), "email": second},
    ]
    path = tmp_path / "accounts.json"
    c.write_account_state({"accounts": {item["alias"]: {
        "profile": item["folder"], "email_sha256": item["hash"], "last_used": None,
    } for item in aliases}, "threads": {}, "limits": {}}, path)

    class Managed:
        initial_windows = set()
        selected = []
        account = current
        def launch(self, _url, profile_directory=None): return 88
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return self.account, [(second, None)]
        def _collapse_account_menu(self, _hwnd): pass
        def select_account(self, _hwnd, email): self.selected.append(email); self.account = email
        def close(self, _hwnd): pass

    native = Managed()
    monkeypatch.setattr(c, "comet_profiles", lambda: [{"folder": "Default", "base": "changsu"}])
    monkeypatch.setattr(c, "refresh_accounts", lambda *_a, **_k: [aliases[1]])
    runs = []
    def fake_run(*_a, **kwargs):
        runs.append(kwargs["account_email"])
        return "코멧: 답 저장\n대화: https://www.perplexity.ai/session/fallback"
    monkeypatch.setattr(c, "run", fake_run)
    if chosen:
        with pytest.raises(c.NotSent, match="선택한 계정을 화면에서 찾지 못했습니다"):
            c.ask_account("질문", str(tmp_path / "answer.md"), chosen=chosen, native=native, state_path=path)
    else:
        c.ask_account("질문", str(tmp_path / "answer.md"), native=native, state_path=path)
    assert runs == expected_runs
    assert native.account == current


def test_native_press_catches_system_exit_and_uses_must_for_its_idle_window():
    native = object.__new__(c.Native)
    class Duet:
        def idle(self): return 2
        def quietly(self, hwnd, foreground, act, **kwargs):
            assert kwargs["must"] is True
            raise SystemExit("duet protection")
    class Gui:
        def GetForegroundWindow(self): return 12
    class Invoke:
        def Invoke(self, waitTime=0): pass
    class Raw:
        def GetInvokePattern(self): return Invoke()
    native.duet, native.win32gui, native.opened_windows = Duet(), Gui(), {7}
    with pytest.raises(c.CometWebError, match="duet protection"):
        native.press(7, N("Button", raw=Raw()))


def test_account_aliases_are_stable_and_store_only_hashes():
    profiles = [{"folder": "Default", "base": "changsu"}]
    first = c.account_aliases(profiles, {"Default": ["fake account beta", "fake account alpha"]})
    second = c.account_aliases(profiles, {"Default": ["fake account alpha", "fake account beta"]})
    assert [(x["alias"], x["hash"]) for x in first] == [(x["alias"], x["hash"]) for x in second]
    assert all("@" not in x["hash"] for x in first)


def test_aliases_keep_existing_numbers_when_a_new_account_appears():
    profiles = [{"folder": "Default", "base": "changsu"}]
    first = c.account_aliases(profiles, {"Default": ["fake zeta", "fake alpha"]})
    known = {x["alias"]: {"profile": x["folder"], "email_sha256": x["hash"]} for x in first}
    expanded = c.account_aliases(profiles, {"Default": ["fake zeta", "fake alpha", "fake beta"]}, known)
    assert {x["hash"]: x["alias"] for x in first} == {x["hash"]: x["alias"] for x in expanded if x["hash"] in {a["hash"] for a in first}}
    assert sorted(x["alias"] for x in expanded) == ["changsu-1", "changsu-2", "changsu-3"]


def test_soyeon_profile_alias_uses_soyeon_name(monkeypatch):
    assert c.profile_alias_base("소연", "Profile 2") == "soyeon"
    assert c.profile_alias_base("Soryeon", "Profile 2") == "soyeon"


def test_account_selection_skips_cooldown_and_uses_oldest(tmp_path):
    now = c.dt.datetime.now().astimezone()
    aliases = [{"alias": "changsu-1"}, {"alias": "changsu-2"}, {"alias": "soryeon-1"}]
    state = {"accounts": {
        "changsu-1": {"last_used": "2026-12-01T10:00:00+09:00"},
        "changsu-2": {"last_used": "2026-12-02T10:00:00+09:00", "cooldown_until": (now + c.dt.timedelta(hours=1)).isoformat()},
        "soryeon-1": {"last_used": None},
    }}
    assert [x["alias"] for x in c.choose_accounts(aliases, state, now=now)] == ["soryeon-1", "changsu-1"]
    state["accounts"]["soryeon-1"]["cooldown_until"] = (now + c.dt.timedelta(hours=2)).isoformat()
    state["accounts"]["changsu-1"]["cooldown_until"] = (now + c.dt.timedelta(hours=2)).isoformat()
    assert c.choose_accounts(aliases, state, now=now) == []


def test_only_profile_with_a_person_window_is_blocked():
    assert not c.may_switch_profile(["Default"], "Default", "alpha", "beta")
    assert c.may_switch_profile(["Default"], "Profile 2", "alpha", "beta")
    assert not c.may_switch_profile([""], "Profile 2", "alpha", "beta")
    assert c.may_switch_profile(["Profile 2"], "Profile 2", "alpha", "alpha")


def test_ask_account_restores_original_and_persists_no_email(tmp_path, monkeypatch):
    mail_a, mail_b = "fake account alpha", "fake account beta"
    aliases = [
        {"alias": "changsu-1", "folder": "Default", "hash": c.email_hash(mail_a), "email": mail_a},
        {"alias": "changsu-2", "folder": "Default", "hash": c.email_hash(mail_b), "email": mail_b},
    ]
    path = tmp_path / "state.json"
    c.write_account_state({"accounts": {x["alias"]: {"profile": x["folder"], "email_sha256": x["hash"],
        "last_used": None, "cooldown_until": None} for x in aliases}, "threads": {}, "limits": {}}, path)

    class Managed:
        initial_windows = set()
        current = mail_a
        selected = []
        def launch(self, _url, profile_directory=None): return 88
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return self.current, [(mail_a, None), (mail_b, None)]
        def select_account(self, _hwnd, email):
            self.selected.append(email)
            self.current = email
            return True
        def close(self, _hwnd): pass

    native = Managed()
    monkeypatch.setattr(c, "comet_profiles", lambda: [{"folder": "Default", "base": "changsu"}])
    monkeypatch.setattr(c, "refresh_accounts", lambda _n, _p: aliases)
    monkeypatch.setattr(c, "run", lambda *_a, **_k: "코멧: 답 저장\n대화: https://www.perplexity.ai/session/test")
    c.ask_account("짧은 질문", str(tmp_path / "answer.md"), chosen="changsu-2", native=native, state_path=path)
    assert native.selected == [mail_b, mail_a]
    saved = path.read_text(encoding="utf-8")
    assert mail_a not in saved and mail_b not in saved
    assert "email_sha256" in saved and "changsu-2" in saved
    assert mail_a not in saved and mail_b not in saved


def test_ask_account_retries_only_explicit_limit_and_only_once(tmp_path, monkeypatch):
    mail_a, mail_b = "fake account alpha", "fake account beta"
    aliases = [
        {"alias": "changsu-1", "folder": "Default", "hash": c.email_hash(mail_a), "email": mail_a},
        {"alias": "changsu-2", "folder": "Default", "hash": c.email_hash(mail_b), "email": mail_b},
    ]
    path = tmp_path / "state.json"
    c.write_account_state({"accounts": {x["alias"]: {"profile": x["folder"], "email_sha256": x["hash"],
        "last_used": None, "cooldown_until": None} for x in aliases}, "threads": {}, "limits": {}}, path)

    class Managed:
        initial_windows = set()
        current = mail_a
        def launch(self, _url, profile_directory=None): return 88
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return self.current, [(mail_a, None), (mail_b, None)]
        def select_account(self, _hwnd, email): self.current = email; return True
        def close(self, _hwnd): pass

    calls = []
    def fake_run(*_args, **_kwargs):
        calls.append(native.current)
        if len(calls) == 1:
            raise c.LimitReached("사용 한도 안내: 오늘 한도")
        return "코멧: 답 저장\n대화: https://www.perplexity.ai/session/test"
    native = Managed()
    monkeypatch.setattr(c, "comet_profiles", lambda: [{"folder": "Default", "base": "changsu"}])
    monkeypatch.setattr(c, "refresh_accounts", lambda _n, _p: aliases)
    monkeypatch.setattr(c, "run", fake_run)
    c.ask_account("짧은 질문", str(tmp_path / "answer.md"), native=native, state_path=path)
    assert calls == [mail_a, mail_b]
    assert native.current == mail_a
    state = c.read_account_state(path)
    assert state["accounts"]["changsu-1"]["cooldown_until"]
    assert "@" not in str(state["limits"])


def test_timeout_does_not_retry_account(tmp_path, monkeypatch):
    mail_a = "fake account alpha"
    aliases = [{"alias": "changsu-1", "folder": "Default", "hash": c.email_hash(mail_a), "email": mail_a}]
    path = tmp_path / "state.json"
    c.write_account_state({"accounts": {"changsu-1": {"profile": "Default", "email_sha256": c.email_hash(mail_a),
        "last_used": None, "cooldown_until": None}}, "threads": {}, "limits": {}}, path)
    class Managed:
        initial_windows = set()
        current = mail_a
        def launch(self, _url, profile_directory=None): return 88
        def _account_button(self, _hwnd): return True
        def account_menu(self, _hwnd): return self.current, [(mail_a, None)]
        def select_account(self, _hwnd, email): self.current = email; return True
        def close(self, _hwnd): pass
    calls = []
    native = Managed()
    monkeypatch.setattr(c, "comet_profiles", lambda: [{"folder": "Default", "base": "changsu"}])
    monkeypatch.setattr(c, "refresh_accounts", lambda _n, _p: aliases)
    monkeypatch.setattr(c, "run", lambda *_a, **_k: (calls.append(1), (_ for _ in ()).throw(c.CometWebError("시간 초과")))[1])
    with pytest.raises(c.CometWebError, match="시간 초과"):
        c.ask_account("짧은 질문", str(tmp_path / "answer.md"), native=native, state_path=path)
    assert len(calls) == 1 and native.current == mail_a
