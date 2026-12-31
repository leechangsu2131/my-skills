"""하이톡 한 분께 보내기(send_one.py) — 가짜 화면 시험. 실제 하이톡·크롬·selenium 을 쓰지 않는다."""
import json
import pathlib
import sys

import pytest

SKILL_DIR = pathlib.Path(__file__).resolve().parents[1] / "skills" / "admin-hitalk-sender"
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

import send_one as so  # noqa: E402

BODY = "안녕하세요.\n신청서 내용을 확인해 주시기 바랍니다."


@pytest.fixture(autouse=True)
def quiet(tmp_path, monkeypatch):
    monkeypatch.setattr(so, "folder", lambda: tmp_path)
    for name in ("WAIT_HEADER", "WAIT_SENT", "SETTLE", "POLL"):
        monkeypatch.setattr(so, name, 0)
    return tmp_path


class FakeScreen:
    """방 제목 목록과 방마다의 글 칸·보낸 말을 가진 가짜 하이톡."""

    def __init__(self, *titles, head=None, delivers=True):
        self.titles = list(titles)
        self.head = head or {}          # 눌렀을 때 다르게 뜨는 머리글
        self.delivers = delivers
        self.current = None
        self.drafts, self.sent, self.presses = {}, [], 0
        self.searchable = True

    def search(self, name):
        return self.searchable

    def rooms(self):
        return [(t, i) for i, t in enumerate(self.titles)]

    def open(self, i):
        self.current = i

    def header(self):
        if self.current is None:
            return ""
        return self.head.get(self.current, self.titles[self.current])

    def draft(self):
        return self.drafts.get(self.current, "")

    def type(self, text):
        self.drafts[self.current] = text

    def clear_draft(self):
        self.drafts[self.current] = ""

    def clear_search(self):
        pass

    def send_control(self):
        def press():
            self.presses += 1
            if self.delivers:
                self.sent.append((self.titles[self.current], self.draft()))
                self.clear_draft()
        return press

    def shown(self, body):
        return sum(text == body for _, text in self.sent)


def blocked(fn, *args):
    with pytest.raises(so.Blocked) as e:
        fn(*args)
    return e.value.code


# ── 받는 분 고르기 ──

@pytest.mark.parametrize("title", ["학생A 학부모", "학생A학부모", "학생A 학부모님", "학생A(어머니)",
                                   "학생A 아버지", "학생A 학생 학부모", "학생A [보호자]"])
def test_parent_room_is_chosen(title):
    screen = FakeScreen("학생A 학생", title)
    out = so.fill(screen, "학생A", BODY)
    assert (out["status"], out["to"]) == ("filled", title)
    assert screen.drafts == {1: BODY} and screen.presses == 0


@pytest.mark.parametrize("titles,code", [
    (["김민서 학부모"], "partial"),                    # 이름 일부만 같음
    (["남궁김민 학부모"], "partial"),
    (["김민 학부모", "김민 학부모"], "many"),          # 같은 이름 둘
    (["김민 어머니", "김민 아버지"], "many"),
    (["김민"], "student_only"),                        # 학생 방뿐
    (["김민 학생", "김민서 학부모"], "student_only"),
    (["김민 학부모", "김민 학부모 (2반)"], "unsure"),  # 모양을 모르는 같은 이름 방
    (["3반 김민 모임"], "unsure"),
    (["김민 학부모(별명1)", "김민 학부모(별명2)"], "many"),   # 같은 학생, 별명이 다른 두 분
    (["김민 학부모(별명)", "김민 학부모(별명)"], "many"),
    (["김민서 학부모(별명)"], "partial"),
    (["김민 학부모(별명1), 학생B 학부모(별명2)"], "unsure"),   # 다른 학부모도 있는 방
    (["김민 학부모(별명) 외 (3)"], "unsure"),
    (["김민(별명)"], "unsure"),                        # 학생 방인지 학부모 방인지 모름
    ([], "none"),
])
def test_doubtful_recipient_is_not_written_to(titles, code):
    screen = FakeScreen(*titles)
    assert blocked(so.fill, screen, "김민", BODY) == code
    assert screen.current is None and screen.drafts == {} and screen.presses == 0
    assert blocked(so.send, screen, so.CONFIRM) == "not_filled"


def test_longer_name_room_next_to_exact_one_is_ignored():
    assert so.fill(FakeScreen("김민서 학부모", "김민 학부모"), "김민", BODY)["to"] == "김민 학부모"


def test_late_search_result_is_caught():
    class Late(FakeScreen):
        def rooms(self):
            found = super().rooms()
            if "학생A 학부모" not in self.titles[1:]:
                self.titles.append("학생A 학부모")
            return found
    assert blocked(so.fill, Late("학생A 학부모"), "학생A", BODY) == "many"


@pytest.mark.parametrize("header", ["학생B 학부모", "학생A", "학생AB 학부모", ""])
def test_different_header_after_click(header):
    screen = FakeScreen("학생A 학부모", head={0: header})
    assert blocked(so.fill, screen, "학생A", BODY) == "header"
    assert screen.drafts == {}


def test_no_search_box_means_login_message():
    screen = FakeScreen("학생A 학부모")
    screen.searchable = False
    assert blocked(so.fill, screen, "학생A", BODY) == "no_search"


@pytest.mark.parametrize("name,body,code", [("  ", BODY, "no_student"), ("학생A", " \n\n ", "no_body")])
def test_empty_input(name, body, code):
    assert blocked(so.fill, FakeScreen("학생A 학부모"), name, body) == code


# ── 쓰던 글·채운 뒤 바뀜 ──

def test_teachers_draft_is_kept():
    screen = FakeScreen("학생A 학부모")
    screen.drafts[0] = "쓰던 글"
    assert blocked(so.fill, screen, "학생A", BODY) == "draft_exists"
    assert screen.drafts[0] == "쓰던 글"


def test_fill_twice_does_not_type_twice():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    screen.type = lambda text: pytest.fail("두 번 썼음")
    assert so.fill(screen, "학생A", BODY)["status"] == "filled"


def test_crlf_and_tab_never_reach_the_box():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", "첫 줄\r\n둘째\t줄\r\n")
    assert screen.drafts[0] == "첫 줄\n둘째 줄"


def test_wrongly_typed_text_is_cleared():
    class Broken(FakeScreen):
        def type(self, text):
            super().type(text[:3])
    screen = Broken("학생A 학부모")
    assert blocked(so.fill, screen, "학생A", BODY) == "body_differs"
    assert screen.drafts[0] == "" and screen.presses == 0


def test_room_switched_after_fill():
    screen = FakeScreen("학생A 학부모", "학생B 학부모")
    so.fill(screen, "학생A", BODY)
    screen.current = 1
    screen.drafts[1] = BODY                     # 글이 따라와도 보내지 않는다
    assert blocked(so.send, screen, so.CONFIRM) == "room_changed"
    assert screen.presses == 0


def test_room_switched_just_before_press():
    class Switches(FakeScreen):
        def shown(self, body):
            self.current = 1
            return 0
    screen = Switches("학생A 학부모", "학생B 학부모")
    so.fill(screen, "학생A", BODY)
    assert blocked(so.send, screen, so.CONFIRM) == "room_changed"
    assert screen.presses == 0


def test_second_same_named_room_appears_after_fill():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    screen.titles.append("학생A 학부모")
    assert blocked(so.send, screen, so.CONFIRM) == "room_list"
    assert screen.presses == 0


@pytest.mark.parametrize("changed", ["", "다른 글", BODY + " 덧붙임"])
def test_text_changed_after_fill(changed):
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    screen.drafts[0] = changed
    assert blocked(so.send, screen, so.CONFIRM) == "body_changed"
    assert screen.presses == 0


def test_failed_fill_drops_earlier_fill():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    assert blocked(so.fill, screen, "학생B", BODY) == "none"
    assert blocked(so.send, screen, so.CONFIRM) == "not_filled"
    assert screen.presses == 0


# ── 보내기 ──

@pytest.mark.parametrize("confirm", ["", "yes", "SEND_NOTE"])
def test_without_confirm_nothing_is_pressed(confirm):
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    screen.send_control = lambda: pytest.fail("보내는 단추를 찾음")
    assert blocked(so.send, screen, confirm) == "no_confirm"
    assert screen.presses == 0


def test_sent_once_and_never_again(quiet):
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    out = so.send(screen, so.CONFIRM)
    assert (out["ok"], out["status"]) == (True, "sent")
    assert screen.sent == [("학생A 학부모", BODY)]
    assert blocked(so.send, screen, so.CONFIRM) == "not_filled"
    assert blocked(so.fill, screen, "학생A", BODY) == "already_sent"
    assert screen.presses == 1
    assert [json.loads(x)["status"] for x in (quiet / "sent_log.jsonl").read_text("utf-8").splitlines()] == ["sending", "sent"]


def test_unconfirmed_is_not_called_sent_and_not_retried():
    screen = FakeScreen("학생A 학부모", delivers=False)
    so.fill(screen, "학생A", BODY)
    out = so.send(screen, so.CONFIRM)
    assert (out["ok"], out["status"]) == (False, "unknown")
    assert "확인 못 함" in out["message"] and screen.presses == 1
    assert blocked(so.send, screen, so.CONFIRM) == "not_filled"
    assert blocked(so.fill, screen, "학생A", BODY) == "maybe_sent"
    assert screen.presses == 1


def test_empty_box_alone_is_not_proof():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    screen.shown = lambda body: 0               # 칸은 비었지만 대화에 안 보임
    assert so.send(screen, so.CONFIRM)["status"] == "unknown"


def test_press_error_is_unknown():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    def boom():
        raise RuntimeError("click")
    screen.send_control = lambda: boom
    assert so.send(screen, so.CONFIRM)["status"] == "unknown"
    assert blocked(so.fill, screen, "학생A", BODY) == "maybe_sent"


def test_teacher_can_decide_to_send_again():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    so.send(screen, so.CONFIRM)
    so.fill(screen, "학생A", BODY, True)
    assert so.send(screen, so.CONFIRM)["status"] == "sent" and screen.presses == 2


def test_cancel_clears_only_our_text():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    so.cancel(screen)
    assert screen.drafts[0] == ""
    so.fill(screen, "학생A", BODY)
    screen.drafts[0] = "선생님이 고친 글"
    assert "그대로" in so.cancel(screen)["message"]
    assert screen.drafts[0] == "선생님이 고친 글"
    assert blocked(so.send, screen, so.CONFIRM) == "not_filled"


def test_again_then_cancel_keeps_sent_record():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    so.send(screen, so.CONFIRM)
    so.fill(screen, "학생A", BODY, True)
    so.cancel(screen)
    assert blocked(so.fill, screen, "학생A", BODY) == "already_sent"


def test_stop_before_press_keeps_older_sent_record():
    screen = FakeScreen("학생A 학부모", "학생B 학부모")
    so.fill(screen, "학생A", BODY)
    so.send(screen, so.CONFIRM)
    so.fill(screen, "학생A", BODY, True)
    screen.shown = lambda body: setattr(screen, "current", 1) or 0
    assert blocked(so.send, screen, so.CONFIRM) == "room_changed"
    assert blocked(so.fill, screen, "학생A", BODY) == "already_sent"


def test_draft_that_shows_up_late_is_not_erased():
    class Late(FakeScreen):
        def type(self, text):
            super().type("늦게 뜬 쓰던 글" + text)
    screen = Late("학생A 학부모")
    assert blocked(so.fill, screen, "학생A", BODY) == "body_differs"
    assert screen.drafts[0].startswith("늦게 뜬 쓰던 글")


def test_same_fill_blocked_for_a_moment_can_be_resumed():
    screen = FakeScreen("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    screen.searchable = False
    assert blocked(so.fill, screen, "학생A", BODY) == "no_search"
    screen.searchable = True
    assert so.fill(screen, "학생A", BODY)["status"] == "filled"


# ── 명령 줄 ──

def run(capsys, args, screen):
    code = so.main(args, screen_factory=lambda: screen)
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    return code, json.loads(lines[0])


def test_command_line_prints_one_json_line(quiet, capsys):
    f = quiet / "글.txt"
    f.write_text(BODY, encoding="utf-8-sig")

    class Chatty(FakeScreen):
        def search(self, name):
            print("가져다 쓰는 함수의 출력", name)
            return True
    screen = Chatty("학생A 학부모")
    code, out = run(capsys, ["fill", "--student", "학생A", "--body-file", str(f)], screen)
    assert (code, out["status"], out["to"], out["body"]) == (0, "filled", "학생A 학부모", BODY)
    code, out = run(capsys, ["send"], screen)
    assert (code, out["code"]) == (1, "no_confirm")
    screen.delivers = False
    code, out = run(capsys, ["send", "--confirm", "SEND_HITALK"], screen)
    assert (code, out["status"]) == (2, "unknown")
    assert not (quiet / "lock").exists()


def test_two_clicks_do_not_run_together(quiet, capsys):
    (quiet / "lock").write_text("")
    code, out = run(capsys, ["cancel"], FakeScreen())
    assert (code, out["code"]) == (1, "busy")


def test_unexpected_error_does_not_leak_text(capsys):
    class Crashes(FakeScreen):
        def clear_draft(self):
            raise RuntimeError("학생A 비밀 글")
    screen = Crashes("학생A 학부모")
    so.fill(screen, "학생A", BODY)
    code, out = run(capsys, ["cancel"], screen)
    assert code == 1 and "비밀 글" not in out["message"]


def test_no_chrome_tells_what_to_do(monkeypatch):
    monkeypatch.setattr(so.hs, "SELENIUM_IMPORT_ERROR", None)

    def refuse(*a, **k):
        raise OSError
    monkeypatch.setattr(so.socket, "create_connection", refuse)
    with pytest.raises(so.Blocked) as e:
        so.open_screen()
    assert e.value.code == "no_chrome" and "launch_chrome_hiclass.bat" in e.value.message


# ── 실제 목록 모양: 「이름 학부모(별명)」, 머리글 「이름 학부모 (별명)」 ──

@pytest.mark.parametrize("title", ["학생A 학부모(별명)", "학생A 어머니(별 명)", "학생A 학부모(별(1))"])
def test_nickname_room(title):
    head = title.replace("(", " (", 1)
    screen = FakeScreen("학생A 학생(별명)", "학생AB 학부모(별명)", "학생B 학부모(학생A)", title, head={3: head})
    assert so.fill(screen, "학생A", BODY)["to"] == title
    assert so.send(screen, so.CONFIRM)["status"] == "sent"


def test_header_with_another_nickname():
    screen = FakeScreen("학생A 학부모(별명1)", head={0: "학생A 학부모 (별명2)"})
    assert blocked(so.fill, screen, "학생A", BODY) == "header"
    assert screen.drafts == {}


def test_other_parent_appears_after_fill():
    screen = FakeScreen("학생A 학부모(별명1)")
    so.fill(screen, "학생A", BODY)
    screen.titles.append("학생A 학부모(별명2)")
    assert blocked(so.send, screen, so.CONFIRM) == "room_list"
    assert screen.presses == 0


# ── 화면 읽기(Screen) — 가짜 driver ──

class El:
    def __init__(self, text="", tag="div", kids=None, shown=True, value=None, in_header=False):
        self.text, self.tag_name, self.kids, self.shown_, self.value = text, tag, kids or {}, shown, value
        self.in_header, self.clicks, self.keys = in_header, 0, []

    def is_displayed(self):
        return self.shown_

    def find_elements(self, by, selector):
        if "chatting-top-wrap" in selector and by == so.XPATH:
            return [self] if self.in_header else []
        return self.kids.get(selector, [])

    def get_attribute(self, name):
        return self.value if name in ("value", "placeholder") else ""

    def click(self):
        self.clicks += 1

    def is_enabled(self):
        return True

    def send_keys(self, key):
        self.keys.append(key)

    def clear(self):
        self.value = ""


class Driver(El):
    page = ""

    def execute_script(self, script, *args):
        return self.page


def test_rooms_use_the_name_box_not_the_last_message():
    a = El("학생A 학부모\n어제 말씀드린", kids={".name": [El("학생A 학부모")]})
    b = El("학생B\n학생B 학부모님 안녕하세요", kids={
        "span.font-bold.text-text-default": [El("학생B")]})
    hidden = El("학생A 학부모", shown=False)
    top = El("학생A 학부모", in_header=True)
    screen = so.Screen(Driver(kids={".profile-info-wrap": [a, b, hidden, top]}))
    assert [t for t, _ in screen.rooms()] == ["학생A 학부모", "학생B"]


def test_today_two_word_lead_uses_the_title_element():
    title = El("학생A 학부모(별명)")
    row = El("7\n오늘 확인\n학생A 학부모(별명)\n지난 대화", kids={
        "span.font-bold.text-text-default": [title]})
    assert so.Screen(Driver(kids={"ul li": [row]})).rooms()[0][0] == "학생A 학부모(별명)"


def test_yesterday_number_lead_uses_the_title_element():
    title = El("학생A 학부모(별명)")
    row = El("7\n학생A 학부모(별명)\n지난 대화", kids={
        "span.font-bold.text-text-default": [title]})
    assert so.Screen(Driver(kids={"ul li": [row]})).rooms()[0][0] == "학생A 학부모(별명)"


def test_mixed_row_shapes_keep_each_element_title():
    rows = [
        El("7\n오늘 확인\n학생A 학부모(별명)\n미리보기", kids={
            "span.font-bold.text-text-default": [El("학생A 학부모(별명)")]}),
        El("8\n학생B 학부모(별명)\n미리보기", kids={
            "span.font-bold.text-text-default": [El("학생B 학부모(별명)")]})]
    assert [t for t, _ in so.Screen(Driver(kids={"ul li": rows})).rooms()] == [
        "학생A 학부모(별명)", "학생B 학부모(별명)"]


def test_name_in_other_room_preview_does_not_affect_title_match():
    title = El("학생B 학부모(별명)")
    row = El("7\n오늘 확인\n학생B 학부모(별명)\n학생A 관련 대화", kids={
        "span.font-bold.text-text-default": [title]})
    rooms = so.Screen(Driver(kids={"ul li": [row]})).rooms()
    assert blocked(so.pick_room, [t for t, _ in rooms], "학생A") == "none"


def test_name_in_row_without_unique_title_element_blocks_as_unsure():
    row = El("7\n오늘 확인\n학생A 학부모(별명)\n미리보기")
    rooms = so.Screen(Driver(kids={"ul li": [row]})).rooms()
    assert blocked(so.pick_room, [t for t, _ in rooms], "학생A") == "unsure"


@pytest.mark.parametrize("line", ["학생A는 오늘", "학생A학부모", "우리학생A"])
def test_untitled_row_blocks_even_when_name_is_glued_to_other_letters(line):
    row = El("7\n" + line)
    rooms = so.Screen(Driver(kids={"ul li": [row]})).rooms()
    assert blocked(so.pick_room, [t for t, _ in rooms], "학생A") == "unsure"


def test_duplicate_exact_parent_rooms_still_block():
    assert blocked(so.pick_room, ["학생A 학부모(별명1)", "학생A 학부모(별명2)"], "학생A") == "many"


def test_partial_name_room_still_blocks():
    assert blocked(so.pick_room, ["학생AB 학부모(별명)"], "학생A") == "partial"


@pytest.mark.parametrize("prefix", ["", "CDwindow-"])
def test_open_screen_accepts_raw_or_prefixed_target_handle(monkeypatch, prefix):
    class Switch:
        def __init__(self): self.selected = None
        def window(self, handle): self.selected = handle
    class Remote:
        current_window_handle = "other"
        window_handles = [prefix + "target123"]
        switch_to = Switch()
        def execute_cdp_cmd(self, *_):
            return {"targetInfos": [{"type": "page", "url": "https://www.hiclass.net/hitalk",
                                     "targetId": "target123"}]}
    driver = Remote()
    monkeypatch.setattr(so.hs, "SELENIUM_IMPORT_ERROR", None)
    monkeypatch.setattr(so.hs, "attach", lambda port: driver)
    class Connection:
        def close(self): pass
    monkeypatch.setattr(so.socket, "create_connection", lambda *_args, **_kw: Connection())
    monkeypatch.setattr(so, "candidate_ports", lambda: [9222])
    assert so.open_screen().d is driver
    assert driver.switch_to.selected == prefix + "target123"


class SearchInput(El):
    """React 검색칸 모양: clear() 로는 값이 안 지워지고 Ctrl+A → Delete 로만 지워진다."""

    def __init__(self, placeholder, value="", stuck=False):
        super().__init__(tag="input", value=value)
        self.placeholder, self.selected, self.stuck, self.cleared = placeholder, False, stuck, 0

    def get_attribute(self, name):
        if name == "placeholder":
            return self.placeholder
        if name == "value":
            return self.value
        return ""

    def clear(self):
        self.cleared += 1

    def send_keys(self, key):
        self.keys.append(key)
        if key == "\ue009a":
            self.selected = True
        elif key == "\ue017":
            if self.selected and not self.stuck:
                self.value = ""
            self.selected = False
        else:
            if self.selected and not self.stuck:
                self.value = key
            else:
                self.value = (self.value or "") + key
            self.selected = False


def test_search_requires_one_exact_visible_hitalk_search_input(monkeypatch):
    monkeypatch.setattr(so.time, "sleep", lambda _: None)
    right = SearchInput("대화방 검색")
    wrong = SearchInput("다른 검색")
    d = Driver(kids={"input[type='text']": [wrong, right]})
    assert so.Screen(d).search("학생A") is True
    assert right.keys == ["\ue009a", "\ue017", "학생A"] and right.value == "학생A"
    assert right.cleared == 0 and wrong.keys == []


def test_search_replaces_previous_react_value_without_clear(monkeypatch):
    monkeypatch.setattr(so.time, "sleep", lambda _: None)
    box = SearchInput("이름, #태그 검색", value="이전학생")
    d = Driver(kids={"input[type='text']": [box]})
    assert so.Screen(d).search("다음학생") is True
    assert box.cleared == 0 and box.value == "다음학생"
    assert box.keys == ["\ue009a", "\ue017", "다음학생"]


def test_search_stops_if_value_does_not_match_name(monkeypatch):
    monkeypatch.setattr(so.time, "sleep", lambda _: None)
    box = SearchInput("대화방 검색", value="이전학생", stuck=True)
    d = Driver(kids={"input[type='text']": [box]})
    assert so.Screen(d).search("다음학생") is False
    assert box.value == "이전학생다음학생"


def test_fill_blocks_as_no_search_when_search_value_mismatches(monkeypatch):
    monkeypatch.setattr(so.time, "sleep", lambda _: None)
    box = SearchInput("대화방 검색", value="이전학생", stuck=True)
    d = Driver(kids={"input[type='text']": [box]})
    assert blocked(so.fill, so.Screen(d), "다음학생", BODY) == "no_search"


def test_search_stops_if_exact_search_input_is_ambiguous():
    a, b = El(tag="input", value="대화방 검색"), El(tag="input", value="대화방 검색")
    assert so.Screen(Driver(kids={"input[type='text']": [a, b]})).search("학생A") is False
    assert a.keys == b.keys == []


def test_header_does_not_guess():
    assert so.Screen(Driver()).header() == ""
    d = Driver(kids={".chatting-opponent-info p": [El("학생A 학부모\n접속 중")]})
    assert so.Screen(d).header() == "학생A 학부모"


def test_send_button_must_be_exactly_one():
    xpath = "//button[contains(., '보내기')]"
    send, files = El("보내기"), El("파일 보내기")
    so.Screen(Driver(kids={xpath: [files, send]})).send_control()()
    assert (send.clicks, files.clicks) == (1, 0)
    with pytest.raises(so.Blocked):
        so.Screen(Driver(kids={xpath: [El("보내기"), El("보내기")]})).send_control()


def test_without_button_enter_goes_to_the_checked_box(monkeypatch):
    box = El(tag="textarea", value="")
    monkeypatch.setattr(so.hs, "find_chat_input", lambda d: box)   # 그 함수는 selenium 이 있어야 돈다
    so.Screen(Driver()).send_control()()
    assert box.keys == ["\ue007"]


def test_shown_leaves_out_list_previews():
    row = El("학생A 학부모\n확인 부탁드립니다")
    d = Driver(kids={".profile-info-wrap": [row]})
    d.page = "학생A 학부모\n확인 부탁드립니다\n확인 부탁\n드립니다"
    assert so.Screen(d).shown("확인 부탁드립니다") == 1


class DivHiTalk(Driver):
    """실제 모양: 글 칸이 DIV 라 그 글이 화면 글(innerText)에 섞이고, 칸이 비면 '보내기'가 꺼진다."""

    def __init__(self, history=(), delivers=True):
        super().__init__()
        self.head, self.box, self.log, self.delivers = El(), El(), list(history), delivers
        row = El("학생A 학부모(별명)\n지난 대화", kids={".name": [El("학생A 학부모(별명)")]})
        row.click = lambda: setattr(self.head, "text", "학생A 학부모 (별명)")
        self.button = El("보내기")
        self.button.is_enabled = lambda: bool(self.box.text.strip())
        self.button.click = self.press
        self.kids = {".profile-info-wrap": [row], ".chatting-opponent-info p": [self.head],
                     "//button[contains(., '보내기')]": [self.button]}

    def press(self):
        if self.delivers:
            self.log.append(self.box.text)
        self.box.text = "\n"          # 비운 뒤에도 빈 줄 하나가 남음

    def execute_script(self, script, *args):
        if script == so.INSERT_JS:
            args[0].text = args[1]
        elif script == so.CLEAR_JS:
            args[0].text = ""
        elif script == "return arguments[0].innerText":
            return args[0].text
        elif "document.body.innerText" in script:
            return "\n".join(["학생A 학부모(별명)", "지난 대화", *self.log, self.box.text, "보내기"])


def div_screen(monkeypatch, **kw):
    d = DivHiTalk(**kw)
    monkeypatch.setattr(so.hs, "find_chat_input", lambda driver: d.box)
    screen = so.Screen(d)
    screen.search = lambda name: True
    screen.clear_search = lambda: None
    return d, screen


@pytest.mark.parametrize("history", [(), (BODY, BODY)])     # 같은 문구가 전에도 두 번 있었음
def test_div_box_delivery_is_confirmed(monkeypatch, history):
    d, screen = div_screen(monkeypatch, history=history)
    so.fill(screen, "학생A", BODY)
    assert so.send(screen, so.CONFIRM)["status"] == "sent"
    assert d.log == [*history, BODY]


def test_div_box_emptied_but_not_delivered(monkeypatch):
    d, screen = div_screen(monkeypatch, history=(BODY,), delivers=False)
    so.fill(screen, "학생A", BODY)
    assert so.send(screen, so.CONFIRM)["status"] == "unknown"


def test_disabled_button_is_blocked_not_unknown(monkeypatch):
    d, screen = div_screen(monkeypatch)
    so.fill(screen, "학생A", BODY)
    d.button.is_enabled = lambda: False
    assert blocked(so.send, screen, so.CONFIRM) == "button_off"
    d.button.is_enabled = lambda: True
    assert so.send(screen, so.CONFIRM)["status"] == "sent"     # 다음에 maybe_sent 로 막히지 않음


# ── 재검토: 이름 없는 방 제목·머리글·크롬 연결 ──

def test_room_title_ignores_name_in_own_preview():
    row = El("17\n학생A 학부모(별명)\n학생A 엄마입니다", kids={
        "span.font-bold.text-text-default": [El("학생A 학부모(별명)")]})
    assert so.Screen(Driver(kids={"ul li": [row]})).rooms()[0][0] == "학생A 학부모(별명)"


def test_own_room_preview_with_name_can_be_sent(monkeypatch):
    d, screen = div_screen(monkeypatch)
    row = d.kids[".profile-info-wrap"][0]
    row.kids = {"span.font-bold.text-text-default": [El("학생A 학부모(별명)")]}
    row.text = "17\n학생A 학부모(별명)\n학생A 엄마입니다"
    so.fill(screen, "학생A", BODY)
    assert so.send(screen, so.CONFIRM)["status"] == "sent"


def test_other_household_preview_with_name_does_not_block_or_select():
    target = El("21\n학생A 학부모(별명A)\n학생A 엄마입니다", kids={
        "span.font-bold.text-text-default": [El("학생A 학부모(별명A)")]})
    other = El("22\n학생B 학부모(별명B)\n학생A 엄마입니다", kids={
        "span.font-bold.text-text-default": [El("학생B 학부모(별명B)")]})
    rooms = so.Screen(Driver(kids={"ul li": [other, target]})).rooms()
    titles = [title for title, _ in rooms]
    assert titles == ["학생B 학부모(별명B)", "학생A 학부모(별명A)"]
    assert titles[so.pick_room(titles, "학생A")] == "학생A 학부모(별명A)"


def test_room_without_number_uses_first_line_as_title():
    row = El("학생A 학부모(별명)\n미리보기", kids={
        "span.font-bold.text-text-default": [El("학생A 학부모(별명)")]})
    assert so.Screen(Driver(kids={"ul li": [row]})).rooms()[0][0] == "학생A 학부모(별명)"


def test_header_uses_one_visible_title_shaped_candidate_without_argument():
    header = El("학생A 학부모 (별명)")
    d = Driver(kids={"p.min-w-0.shrink.truncate.font-bold.text-leading-b1.text-text-default": [header]})
    assert so.Screen(d).header() == "학생A 학부모 (별명)"


def test_header_without_nickname_is_read_on_new_screen():
    header = El("학생A 학부모")
    d = Driver(kids={"p.min-w-0.shrink.truncate.font-bold.text-leading-b1.text-text-default": [header]})
    assert so.Screen(d).header() == "학생A 학부모"


def test_header_ignores_title_shaped_element_inside_ul():
    header = El("학생A 학부모 (별명)", in_header=True)
    header.find_elements = lambda by, selector: [header] if "ancestor-or-self::ul" in selector else []
    d = Driver(kids={"p.min-w-0.shrink.truncate.font-bold.text-leading-b1.text-text-default": [header]})
    assert so.Screen(d).header() == ""


def test_header_two_title_candidates_block():
    d = Driver(kids={"p.min-w-0.shrink.truncate.font-bold.text-leading-b1.text-text-default": [
        El("학생A 학부모 (별명A)"), El("학생B 학부모 (별명B)")]})
    assert blocked(so.Screen(d).header) == "header_candidates"


class AttachDriver:
    def __init__(self, hitalk_count=1):
        self.window_handles = [f"CDwindow-t{i}" for i in range(hitalk_count)]
        self.current_window_handle = "other"
        self.switch_to = type("Switch", (), {"window": lambda self, handle: None})()
        self.hitalk_count = hitalk_count

    def execute_cdp_cmd(self, command, args):
        return {"targetInfos": [
            {"type": "page", "targetId": f"t{i}", "url": "https://app.hitalk.example/"}
            for i in range(self.hitalk_count)
        ]}


class Connected:
    def close(self):
        pass


def open_ports(monkeypatch, attach):
    seen = []
    monkeypatch.setattr(so.hs, "SELENIUM_IMPORT_ERROR", None)
    monkeypatch.setattr(so, "remote_port", lambda: 9223)
    monkeypatch.setattr(so.socket, "create_connection", lambda address, timeout: Connected())
    def attached(port):
        seen.append(port)
        return attach(port)
    monkeypatch.setattr(so.hs, "attach", attached)
    return seen


def test_attach_system_exit_on_9222_continues_to_9223(monkeypatch):
    seen = open_ports(monkeypatch, lambda port: (_ for _ in ()).throw(SystemExit(1)) if port == 9222 else AttachDriver())
    assert so.open_screen().d is not None
    assert seen == [9222, 9223]


def test_two_hitalk_tabs_on_9222_stop_without_trying_9223(monkeypatch):
    seen = open_ports(monkeypatch, lambda port: AttachDriver(2))
    assert blocked(so.open_screen) == "no_tab"
    assert seen == [9222]


def test_no_hitalk_tab_on_9222_continues_to_9223(monkeypatch):
    seen = open_ports(monkeypatch, lambda port: AttachDriver(0) if port == 9222 else AttachDriver())
    assert so.open_screen().d is not None
    assert seen == [9222, 9223]


def test_no_tabs_on_either_port_reports_both(monkeypatch):
    seen = open_ports(monkeypatch, lambda port: AttachDriver(0))
    error = blocked(so.open_screen)
    assert error == "no_tab" and seen == [9222, 9223]


def test_attach_stdout_does_not_mix_with_json(monkeypatch, capsys, quiet):
    open_ports(monkeypatch, lambda port: (print("attach progress"), AttachDriver())[1])
    code = so.main(["cancel"], screen_factory=so.open_screen)
    lines = capsys.readouterr().out.strip().splitlines()
    assert code == 0 and len(lines) == 1 and json.loads(lines[0])["status"] == "cancelled"


# ── 가려진 탭 깨우기·채운 뒤 보내기 단추 확인 ──

def test_open_screen_enables_focus_emulation_and_active_lifecycle(monkeypatch):
    calls = []

    class TrackingSwitch:
        def window(self, handle):
            calls.append(("switch", handle))

    class TrackingDriver:
        current_window_handle = "other"
        window_handles = ["target123"]
        switch_to = TrackingSwitch()

        def execute_cdp_cmd(self, method, params):
            calls.append((method, params))
            if method == "Target.getTargets":
                return {"targetInfos": [{"type": "page", "url": "https://app.hitalk.example/", "targetId": "target123"}]}
            return {}

    monkeypatch.setattr(so.hs, "SELENIUM_IMPORT_ERROR", None)
    monkeypatch.setattr(so.hs, "attach", lambda port: TrackingDriver())
    monkeypatch.setattr(so.socket, "create_connection", lambda *_a, **_k: Connected())
    monkeypatch.setattr(so, "candidate_ports", lambda: [9222])
    so.open_screen()
    assert calls == [
        ("Target.getTargets", {}),
        ("switch", "target123"),
        ("Emulation.setFocusEmulationEnabled", {"enabled": True}),
        ("Page.setWebLifecycleState", {"state": "active"}),
    ]
    assert not any(m in ("Page.bringToFront", "Target.activateTarget") for m, _ in calls)


def test_open_screen_continues_if_wake_cdp_fails(monkeypatch):
    calls = []

    class FlakyDriver(AttachDriver):
        def execute_cdp_cmd(self, method, params):
            calls.append(method)
            if method == "Emulation.setFocusEmulationEnabled":
                raise RuntimeError("unsupported")
            return super().execute_cdp_cmd(method, params)

    open_ports(monkeypatch, lambda port: FlakyDriver())
    assert so.open_screen().d is not None
    assert "Emulation.setFocusEmulationEnabled" in calls
    assert "Page.setWebLifecycleState" in calls


def test_fill_reverts_when_send_button_stays_off(quiet):
    screen = FakeScreen("학생A 학부모")
    screen.send_control = lambda: (_ for _ in ()).throw(so.Blocked("button_off", "꺼짐"))
    assert blocked(so.fill, screen, "학생A", BODY) == "button_off"
    assert screen.drafts[0] == ""
    assert not (quiet / "state.json").exists()
    assert screen.presses == 0


def test_fill_waits_briefly_for_send_button_to_enable(monkeypatch):
    monkeypatch.setattr(so, "WAIT_HEADER", 1.0)
    monkeypatch.setattr(so, "POLL", 0.0)
    screen = FakeScreen("학생A 학부모")
    tries = [0]

    def delayed_control():
        tries[0] += 1
        if tries[0] < 3:
            raise so.Blocked("button_off", "꺼짐")
        return lambda: pytest.fail("채우기는 보내기를 누르면 안 됩니다")

    screen.send_control = delayed_control
    out = so.fill(screen, "학생A", BODY)
    assert out["status"] == "filled" and tries[0] == 3 and screen.drafts[0] == BODY


def test_fill_does_not_clear_other_room_when_button_stays_off():
    screen = FakeScreen("학생A 학부모", "학생B 학부모")

    def switch_and_block():
        screen.current = 1
        screen.drafts[1] = "다른 방 글"
        raise so.Blocked("button_off", "꺼짐")

    screen.send_control = switch_and_block
    assert blocked(so.fill, screen, "학생A", BODY) == "button_off"
    assert screen.drafts[1] == "다른 방 글"
    assert screen.drafts[0] == BODY


def test_fill_reverts_when_send_button_is_ambiguous(quiet):
    screen = FakeScreen("학생A 학부모")
    tries = [0]

    def ambiguous():
        tries[0] += 1
        raise so.Blocked("send_button", "여러 개")

    screen.send_control = ambiguous
    assert blocked(so.fill, screen, "학생A", BODY) == "send_button"
    assert tries[0] == 1 and screen.drafts[0] == "" and not (quiet / "state.json").exists()


def test_div_fill_reverts_on_real_button_off(monkeypatch, quiet):
    d, screen = div_screen(monkeypatch)
    d.button.is_enabled = lambda: False
    assert blocked(so.fill, screen, "학생A", BODY) == "button_off"
    assert d.box.text == ""
    assert not (quiet / "state.json").exists()
