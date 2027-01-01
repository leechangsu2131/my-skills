"""Gemini 파일 추가 단추가 늦게 나타나도 붙인다(ISSUE-292). 가짜 탭·가짜 시계."""
from pathlib import Path

import pytest

import gemini_web as g


class Tab:
    """파일 추가 단추가 shows_at 초 뒤에 나타나는 화면."""

    def __init__(self, clock, shows_at):
        self.clock, self.shows_at, self.sent = clock, shows_at, None

    def call(self, method, params=None):
        if method == "DOM.setFileInputFiles":
            self.sent = params["files"]
        return {}

    def js(self, code, user_gesture=False):
        if "파일 첨부" in code:
            return self.clock[0] >= self.shows_at
        if "input[type=file]" in code:
            return "input"
        if "uploader-file-preview" in code:
            return 1
        return ""

    def wait_event(self, method, timeout=10):
        return {"backendNodeId": 7}


@pytest.fixture
def clock(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(g.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(g.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(g, "_save_debug", lambda tab, stage: None)
    return now


def test_button_appearing_after_two_seconds_is_used(clock):
    tab = Tab(clock, shows_at=2)
    g._attach_files(tab, [Path("script.txt")])
    assert tab.sent == ["script.txt"] and 2 <= clock[0] < 3


def test_button_never_appearing_raises_same_error_after_ten_seconds(clock):
    tab = Tab(clock, shows_at=float("inf"))
    with pytest.raises(g.GeminiWebError, match="^Gemini 파일 추가 단추를 찾지 못했습니다.$"):
        g._attach_files(tab, [Path("script.txt")])
    assert tab.sent is None and 10 <= clock[0] < 11
