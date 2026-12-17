"""new_profile.py 의 화면 없는 부분 — 계정 찾기·다음 폴더 번호·창 앱 ID."""
import pytest

import new_profile as n


def _env(tmp_path, text):
    p = tmp_path / "google.env"
    p.write_text(text, encoding="utf-8")
    return p


def test_account_by_student_alias(tmp_path):
    p = _env(tmp_path, "# 주석\nGOOGLE_WALLPAPER_ACCOUNT_01_ALIAS=학생176\nGOOGLE_WALLPAPER_ACCOUNT_01_EMAIL=a@x.net\n"
                       "GOOGLE_WALLPAPER_ACCOUNT_01_PASSWORD=p1\nGOOGLE_WALLPAPER_ACCOUNT_02_ALIAS=학생177\n"
                       "GOOGLE_WALLPAPER_ACCOUNT_02_EMAIL=\"b@x.net\"\nGOOGLE_WALLPAPER_ACCOUNT_02_PASSWORD=p2\n")
    assert n.account("177", p) == ("b@x.net", "p2")
    assert n.account("176", p) == ("a@x.net", "p1")


def test_account_plain_number_alias_and_missing(tmp_path):
    p = _env(tmp_path, "GOOGLE_WALLPAPER_ACCOUNT_03_ALIAS=1427\nGOOGLE_WALLPAPER_ACCOUNT_03_EMAIL=c@x.net\n")
    assert n.account("1427", p) == ("c@x.net", "")
    with pytest.raises(n.Stop):
        n.account("999", p)


def test_next_free_folder_skips_used_numbers(tmp_path, monkeypatch):
    monkeypatch.setattr(n, "USER_DATA", tmp_path)
    (tmp_path / "Profile 33").mkdir()   # Local State 에서 빠졌어도 폴더가 남아 있으면 피한다
    cache = {"Default": {}, "Profile 9": {}, "Profile 32": {}}
    assert n.next_free_folder(cache) == "Profile 34"
    assert n.next_free_folder({}) == "Profile 34"


def test_aumid_for():
    assert n.aumid_for("Default") == "Chrome"
    assert n.aumid_for("Profile 31") == "Chrome.UserData.Profile31"


def test_folder_for_ignores_case():
    cache = {"Profile 31": {"user_name": "X@Y.net"}, "Profile 30": {"user_name": ""}}
    assert n.folder_for("x@y.net", cache) == "Profile 31"
    assert n.folder_for("z@y.net", cache) is None
