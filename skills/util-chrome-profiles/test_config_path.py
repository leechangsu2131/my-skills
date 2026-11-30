from pathlib import Path

from config_path import config_path, shared_data_dir, shared_file_path


def test_uses_onedrive_shared_data_and_migrates_local_config(tmp_path):
    local = tmp_path / "Documents" / "my-skills-data" / "util-chrome-profiles"
    local.mkdir(parents=True)
    legacy = local / "config.json"
    legacy.write_text('{"quota_pauses":{"codex":{"acct:a@example.com":"2030-01-01T12:00"}}}', encoding="utf-8")
    onedrive = tmp_path / "OneDrive"

    path = config_path(local, {"OneDriveCommercial": str(onedrive)})

    assert path == onedrive / "95. 개인" / "my-skills-data" / "util-chrome-profiles" / "config.json"
    assert path.read_text(encoding="utf-8") == legacy.read_text(encoding="utf-8")


def test_existing_shared_config_is_not_overwritten_by_local_copy(tmp_path):
    local = tmp_path / "local"
    shared = tmp_path / "OneDrive" / "95. 개인" / "my-skills-data" / "util-chrome-profiles"
    local.mkdir()
    shared.mkdir(parents=True)
    (local / "config.json").write_text('{"old":true}', encoding="utf-8")
    expected = '{"shared":true}'
    (shared / "config.json").write_text(expected, encoding="utf-8")

    path = config_path(local, {"OneDrive": str(tmp_path / "OneDrive")})

    assert path.read_text(encoding="utf-8") == expected


def test_honors_configured_data_dir_and_falls_back_to_local(tmp_path):
    local = tmp_path / "local"
    configured = tmp_path / "shared-data"
    assert config_path(local, {"MY_SKILLS_DATA_DIR": str(configured)}) == configured / "util-chrome-profiles" / "config.json"
    assert config_path(local, {}) == local / "config.json"


def test_shares_and_migrates_pause_file(tmp_path):
    local = tmp_path / "Documents" / "my-skills-data" / "util-chrome-profiles"
    local.mkdir(parents=True)
    (local / "pauses.json").write_text('{"acct:a@example.com":{"resume":"2030-01-01T12:00"}}', encoding="utf-8")
    onedrive = tmp_path / "OneDrive"

    path = shared_file_path("pauses.json", local, {"OneDriveCommercial": str(onedrive)})

    assert path == shared_data_dir(local, {"OneDriveCommercial": str(onedrive)}) / "pauses.json"
    assert path.read_text(encoding="utf-8") == (local / "pauses.json").read_text(encoding="utf-8")
