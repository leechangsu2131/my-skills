import json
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


def test_existing_shared_config_merges_local_only_settings_and_keeps_local_copy(tmp_path):
    local = tmp_path / "local"
    shared = tmp_path / "OneDrive" / "95. 개인" / "my-skills-data" / "util-chrome-profiles"
    local.mkdir()
    shared.mkdir(parents=True)
    local_config = '{"groups":[{"name":"수업","profiles":["acct:a@example.com","acct:b@example.com"]}],"quota_pauses":{"codex":{"acct:a@example.com":"2030-02-01T12:00"}},"old_only":true}'
    (local / "config.json").write_text(local_config, encoding="utf-8")
    shared_config = '{"groups":[{"name":"수업","profiles":["acct:a@example.com"]},{"name":"개인","profiles":[]}],"quota_pauses":{"codex":{"acct:a@example.com":"2030-01-01T12:00"}},"shared_only":true}'
    (shared / "config.json").write_text(shared_config, encoding="utf-8")

    path = config_path(local, {"OneDrive": str(tmp_path / "OneDrive")})

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["groups"] == [
        {"name": "수업", "profiles": ["acct:a@example.com", "acct:b@example.com"]},
        {"name": "개인", "profiles": []},
    ]
    assert data["quota_pauses"]["codex"]["acct:a@example.com"] == "2030-01-01T12:00"  # shared wins conflicts
    assert data["old_only"] is True and data["shared_only"] is True
    assert (local / "config.json").read_text(encoding="utf-8") == local_config


def test_local_merge_is_once_per_pc_and_does_not_resurrect_removed_values(tmp_path):
    local = tmp_path / "local"
    local.mkdir()
    shared_dir = tmp_path / "OneDrive" / "95. 개인" / "my-skills-data" / "util-chrome-profiles"
    shared_dir.mkdir(parents=True)
    (local / "pauses.json").write_text('{"local-account":{"resume":"2030-01-01T12:00"}}', encoding="utf-8")
    shared = shared_dir / "pauses.json"
    shared.write_text('{"shared-account":{"resume":"2030-02-01T12:00"}}', encoding="utf-8")
    env = {"OneDrive": str(tmp_path / "OneDrive")}

    shared_file_path("pauses.json", local, env)
    assert set(json.loads(shared.read_text(encoding="utf-8"))) == {"local-account", "shared-account"}
    shared.write_text('{"shared-account":{"resume":"2030-02-01T12:00"}}', encoding="utf-8")
    shared_file_path("pauses.json", local, env)
    assert set(json.loads(shared.read_text(encoding="utf-8"))) == {"shared-account"}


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


def test_windows_uppercase_env_keys_resolve_onedrive(tmp_path):
    local = tmp_path / "local"
    onedrive = tmp_path / "OneDrive - gyo6.net"
    assert shared_data_dir(local, {"ONEDRIVECOMMERCIAL": str(onedrive)}) == onedrive / "95. 개인" / "my-skills-data" / "util-chrome-profiles"
    assert shared_data_dir(local, {"ONEDRIVE": str(onedrive)}) == onedrive / "95. 개인" / "my-skills-data" / "util-chrome-profiles"
