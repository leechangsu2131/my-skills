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


def test_missing_number_is_added_like_other_school_accounts(tmp_path):
    """12-18: 학교 번호 계정(학생179…)은 줄이 없어도 다른 학생 줄과 같은 꼴로 더한다."""
    env = tmp_path / "google.env"
    env.write_text("GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=학생177\nGOOGLE_WALLPAPER_ACCOUNT_1_EMAIL=x177@school.example\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD=pw\nGOOGLE_WALLPAPER_ACCOUNT_2_ALIAS=학생178\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_2_EMAIL=x178@school.example\nGOOGLE_WALLPAPER_ACCOUNT_2_PASSWORD=pw\n",
                   encoding="utf-8")
    assert n.account("179", env) == ("x179@school.example", "pw")
    assert "GOOGLE_WALLPAPER_ACCOUNT_3_ALIAS=학생179" in env.read_text(encoding="utf-8")
    assert n.account("179", env) == ("x179@school.example", "pw")      # 두 번째는 더하지 않고 읽음
    assert env.read_text(encoding="utf-8").count("학생179") == 1


def test_no_guess_when_accounts_differ(tmp_path):
    env = tmp_path / "google.env"
    env.write_text("GOOGLE_WALLPAPER_ACCOUNT_1_ALIAS=학생177\nGOOGLE_WALLPAPER_ACCOUNT_1_EMAIL=x177@school.example\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_1_PASSWORD=pw\nGOOGLE_WALLPAPER_ACCOUNT_2_ALIAS=학생178\n"
                   "GOOGLE_WALLPAPER_ACCOUNT_2_EMAIL=x178@school.example\nGOOGLE_WALLPAPER_ACCOUNT_2_PASSWORD=other\n",
                   encoding="utf-8")
    import pytest
    with pytest.raises(n.Stop):
        n.account("179", env)
    assert "학생179" not in env.read_text(encoding="utf-8")


def test_startup_urls_reads_secure_preferences_first(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(n, "USER_DATA", tmp_path)
    d = tmp_path / "Profile 9"
    d.mkdir()
    (d / "Preferences").write_text(json.dumps({"session": {"restore_on_startup": 4, "startup_urls": ["https://x"]}}), encoding="utf-8")
    (d / "Secure Preferences").write_text(json.dumps({"session": {"restore_on_startup": 4, "startup_urls": ["https://claude.ai/new"]}}), encoding="utf-8")
    assert n.startup_urls("Profile 9") == ["https://claude.ai/new"]
    (d / "Secure Preferences").write_text(json.dumps({"session": {"restore_on_startup": 1}}), encoding="utf-8")
    assert n.startup_urls("Profile 9") is None       # '중단한 위치에서 계속'
    (d / "Secure Preferences").write_text("{}", encoding="utf-8")
    assert n.startup_urls("Profile 9") == ["https://x"]
    assert n.startup_urls("Profile 99") is None
