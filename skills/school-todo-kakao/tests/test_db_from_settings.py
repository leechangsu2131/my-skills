"""SheetsDb.from_settings — 설정 사전으로 일정 시트를 열기 (ISSUE-008).

수업 비서가 환경변수를 잠깐 바꾸지 않고 열 수 있게 한다. 진짜 시트·키는 쓰지 않고 gspread 를 가짜로 바꾼다.
"""
import json

import gspread
import pytest

from schooltodo import db as dbmod
from schooltodo.db import SheetsDb

FAKE_INFO = {"client_email": "bot@example.invalid", "private_key": "not-a-real-key"}
ENV_KEYS = [
    "GOOGLE_SERVICE_ACCOUNT_JSON",
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    "DB_SHEET_ID",
    "DB_TAB",
    "INBOX_TAB",
]


class FakeWs:
    def __init__(self, title):
        self.title = title

    def get_all_values(self):
        return []


class FakeSheet:
    def __init__(self, tabs):
        self.tabs = tabs

    def worksheet(self, name):
        if name not in self.tabs:
            raise gspread.exceptions.WorksheetNotFound(name)
        return FakeWs(name)


class FakeClient:
    def __init__(self, sheets, opened):
        self.sheets, self.opened = sheets, opened

    def open_by_key(self, key):
        self.opened.append(key)
        if key not in self.sheets:
            raise gspread.exceptions.SpreadsheetNotFound(key)
        return self.sheets[key]


@pytest.fixture
def world(monkeypatch):
    """환경변수를 비우고, gspread 가 부르는 곳을 가짜로 바꾼다. opened·infos 에 불린 값이 쌓인다."""
    for k in ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    w = type("World", (), {})()
    w.opened, w.infos = [], []
    w.sheets = {"SHEET1": FakeSheet(["일정DB", "빠른입력", "내입력", "다른탭"])}

    def service_account_from_dict(info):
        w.infos.append(info)
        return FakeClient(w.sheets, w.opened)

    monkeypatch.setattr(gspread, "service_account_from_dict", service_account_from_dict)
    return w


def settings(**extra):
    base = {"GOOGLE_SERVICE_ACCOUNT_JSON": json.dumps(FAKE_INFO), "DB_SHEET_ID": "SHEET1"}
    base.update(extra)
    return base


def test_opens_from_the_dict_alone_and_leaves_environ_untouched(world, monkeypatch):
    import os

    before = dict(os.environ)
    db = SheetsDb.from_settings(settings())
    assert world.opened == ["SHEET1"] and world.infos == [FAKE_INFO]
    assert db._ws.title == "일정DB"  # DB_TAB 기본값
    assert dict(os.environ) == before  # 읽기만 했고 쓰지 않았다


def test_dict_wins_over_environ_and_environ_is_not_read(world, monkeypatch):
    monkeypatch.setenv("DB_SHEET_ID", "ENV_SHEET")
    monkeypatch.setenv("DB_TAB", "다른탭")
    world.sheets["ENV_SHEET"] = FakeSheet(["다른탭"])
    db = SheetsDb.from_settings(settings())
    assert world.opened == ["SHEET1"]
    assert db._ws.title == "일정DB"  # 환경변수의 DB_TAB 은 보지 않음


def test_custom_tab_names_come_from_the_dict(world, monkeypatch):
    monkeypatch.setenv("INBOX_TAB", "다른탭")  # 환경변수는 무시되어야 함
    db = SheetsDb.from_settings(settings(DB_TAB="다른탭", INBOX_TAB="내입력"))
    assert db._ws.title == "다른탭"
    assert db.inbox()._ws.title == "내입력"


def test_inbox_defaults_to_quick_input_tab(world):
    assert SheetsDb.from_settings(settings()).inbox()._ws.title == "빠른입력"


def test_missing_sheet_id_asks_for_that_name(world):
    s = settings()
    del s["DB_SHEET_ID"]
    with pytest.raises(SystemExit, match="DB_SHEET_ID가 필요합니다"):
        SheetsDb.from_settings(s)


def test_missing_key_setting_asks_for_the_file_name(world):
    with pytest.raises(SystemExit, match="GOOGLE_SERVICE_ACCOUNT_FILE"):
        SheetsDb.from_settings({"DB_SHEET_ID": "SHEET1"})


def test_blank_values_count_as_missing(world):
    with pytest.raises(SystemExit, match="DB_SHEET_ID가 필요합니다"):
        SheetsDb.from_settings(settings(DB_SHEET_ID="   "))
    assert world.opened == []  # 시트를 열어 보지도 않음


def test_relative_key_file_is_found_in_env_dir(world, tmp_path):
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "sa.json").write_text(json.dumps(FAKE_INFO), encoding="utf-8")
    s = {"GOOGLE_SERVICE_ACCOUNT_FILE": "keys/sa.json", "DB_SHEET_ID": "SHEET1"}
    SheetsDb.from_settings(s, env_dir=tmp_path)
    assert world.infos == [FAKE_INFO]


def test_missing_key_file_is_a_plain_message(world, tmp_path):
    s = {"GOOGLE_SERVICE_ACCOUNT_FILE": str(tmp_path / "없는키.json"), "DB_SHEET_ID": "SHEET1"}
    with pytest.raises(SystemExit, match="찾을 수 없습니다"):
        SheetsDb.from_settings(s)


def test_unknown_sheet_and_missing_tab_messages(world):
    with pytest.raises(SystemExit, match="해당하는 시트가 없습니다"):
        SheetsDb.from_settings(settings(DB_SHEET_ID="NOPE"))
    with pytest.raises(SystemExit, match="'없는탭' 탭이 없습니다"):
        SheetsDb.from_settings(settings(DB_TAB="없는탭"))


def test_permission_error_names_the_service_account(world, monkeypatch):
    def boom(key):
        raise PermissionError

    monkeypatch.setattr(FakeClient, "open_by_key", lambda self, key: boom(key))
    with pytest.raises(SystemExit, match="bot@example.invalid"):
        SheetsDb.from_settings(settings())


def test_from_env_still_reads_environ(world, monkeypatch):
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", json.dumps(FAKE_INFO))
    monkeypatch.setenv("DB_SHEET_ID", "SHEET1")
    monkeypatch.setenv("DB_TAB", "다른탭")
    assert SheetsDb.from_env()._ws.title == "다른탭"


def test_from_env_reads_inbox_tab_when_inbox_is_called_not_when_opened(world, monkeypatch):
    """수업 비서는 inbox() 를 부를 때 INBOX_TAB 을 잠깐 둔다 — 예전 동작 그대로여야 한다."""
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", json.dumps(FAKE_INFO))
    monkeypatch.setenv("DB_SHEET_ID", "SHEET1")
    db = SheetsDb.from_env()
    monkeypatch.setenv("INBOX_TAB", "내입력")  # 연 다음에 생김
    assert db.inbox()._ws.title == "내입력"


def test_module_still_exports_need():
    assert callable(dbmod.need)
