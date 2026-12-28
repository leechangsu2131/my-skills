import json
import config_merge as cm


def _groups(**members):
    return [{"name": name, "profiles": list(sids)} for name, sids in members.items()]


def test_stale_ours_keeps_disk_group_moves():
    base = _groups(미분류=["a", "b"], 깃허브=[])
    disk = _groups(미분류=["a"], 깃허브=["b"])       # 다른 PC 가 b 를 옮김
    ours = _groups(미분류=["a", "b"], 깃허브=[])     # 이 PC 는 그대로
    assert cm.merge_groups(base, ours, disk) == disk


def test_both_sides_move_different_accounts():
    base = _groups(미분류=["a", "b"], 깃허브=[])
    disk = _groups(미분류=["a"], 깃허브=["b"])
    ours = _groups(미분류=["b"], 깃허브=["a"])
    assert cm.merge_groups(base, ours, disk) == _groups(미분류=[], 깃허브=["a", "b"])


def test_new_local_account_follows_group_from_other_pc():
    base = _groups(미분류=[], 투자=[])
    disk = _groups(미분류=[], 투자=["n"])
    ours = _groups(미분류=["n"], 투자=[])            # 이 PC 에 새로 보여 미분류에 들어갔을 뿐
    assert cm.merge_groups(base, ours, disk) == disk


def test_group_rename_and_new_group_from_disk():
    base = _groups(미분류=["a"], 옛이름=["b"])
    disk = _groups(미분류=["a"], 옛이름=["b"], 새그룹=["c"])
    ours = _groups(미분류=["a"], 새이름=["b"])
    assert cm.merge_groups(base, ours, disk) == _groups(미분류=["a"], 새이름=["b"], 새그룹=["c"])


def test_deleted_group_members_go_to_ungrouped():
    base = _groups(미분류=[], 지울것=["a"])
    disk = _groups(미분류=[], 지울것=["a", "z"])     # 다른 PC 가 그 사이 z 를 넣음
    ours = _groups(미분류=["a"])
    assert cm.merge_groups(base, ours, disk) == _groups(미분류=["a", "z"])


def test_merge_values_keeps_untouched_keys_from_disk():
    base = {"tags": {"a": ["x"]}, "idle_sec": 30}
    disk = {"tags": {"a": ["x"], "b": ["y"]}, "idle_sec": 45, "new": 1}
    ours = {"tags": {"a": ["x2"]}, "idle_sec": 30}
    assert cm.merge_values(base, ours, disk) == {"tags": {"a": ["x2"], "b": ["y"]}, "idle_sec": 45, "new": 1}


def test_group_project_is_merged_per_account_and_field():
    base = {"group_project": {"a": {"group": "깃허브", "id": "old", "title": "깃허브"}}}
    ours = {"group_project": {"a": {"group": "홈페이지", "id": "new", "title": "홈페이지"}}}
    disk = {"group_project": {"a": {"group": "깃허브", "id": "old", "title": "깃허브"},
                               "b": {"group": "투자", "id": "b-id", "title": "투자"}}}
    assert cm.merge_config(base, ours, disk)["group_project"] == {
        "a": {"group": "홈페이지", "id": "new", "title": "홈페이지"},
        "b": {"group": "투자", "id": "b-id", "title": "투자"}}


def test_merge_values_deletion():
    base = {"tags": {"a": ["x"], "b": ["y"]}}
    disk = {"tags": {"a": ["x"], "b": ["y"]}}
    ours = {"tags": {"a": ["x"]}}
    assert cm.merge_values(base, ours, disk) == {"tags": {"a": ["x"]}}


def test_merge_config_unreadable_disk_uses_ours():
    assert cm.merge_config({}, {"groups": []}, None) == {"groups": []}


def test_link_sid_and_apply_links():
    assert cm.link_sid("edge:Profile 1", " Lee@Example.com ") == "edge:acct:lee@example.com"
    assert cm.link_sid("Profile 2", "acct:Me@x.kr") == "acct:me@x.kr"
    assert cm.link_sid("Profile 2", "두 단어") is None
    profiles = {
        "edge:Profile 1": {"sid": "edge:Profile 1"},
        "edge:Profile 2": {"sid": "edge:acct:taken@x.kr"},
        "edge:Profile 3": {"sid": "edge:Profile 3"},
    }
    cm.apply_links(profiles, {"edge:Profile 1": "new@x.kr", "edge:Profile 3": "taken@x.kr"})
    assert profiles["edge:Profile 1"]["sid"] == "edge:acct:new@x.kr"
    assert profiles["edge:Profile 3"]["sid"] == "edge:Profile 3"   # 이미 쓰는 계정이면 붙이지 않음
    assert profiles["edge:Profile 1"]["own_sid"] == "edge:Profile 1"


def test_apply_links_shared_account_links_for_signed_in():
    """로그인한 프로필은 공유 account_links {로그인 sid: Claude 이메일} 를 따르고, 이 PC 연결(폴더 키)은 무시한다."""
    profiles = {"edge:Default": {"sid": "edge:acct:ms@outlook.com"},
                "edge:Profile 5": {"sid": "edge:acct:other@x.kr"}}
    changed = cm.apply_links(profiles, {"edge:Profile 5": "local@x.kr"},
                             {"edge:acct:ms@outlook.com": "real@x.kr"})
    assert profiles["edge:Default"]["sid"] == "edge:acct:real@x.kr"
    assert profiles["edge:Default"]["own_sid"] == "edge:acct:ms@outlook.com"
    assert profiles["edge:Profile 5"]["sid"] == "edge:acct:other@x.kr"
    assert changed == {"edge:Default": ("edge:acct:ms@outlook.com", "edge:acct:real@x.kr")}
    # 다른 PC 가 연결을 지우면 로그인 이메일로 돌아간다
    assert cm.apply_links(profiles, {}, {}) == {"edge:Default": ("edge:acct:real@x.kr", "edge:acct:ms@outlook.com")}
    # 이 PC 다른 프로필이 이미 쓰는 계정이면 붙이지 않는다
    assert cm.apply_links(profiles, {}, {"edge:acct:ms@outlook.com": "other@x.kr"}) == {}


def test_links_file_roundtrip(tmp_path):
    path = tmp_path / "sub" / "profile_links.json"
    assert cm.load_links(path) == {}
    cm.save_links(path, {"edge:Profile 1": "a@b.c"})
    assert cm.load_links(path) == {"edge:Profile 1": "a@b.c"}


def test_closed_states_survive_onedrive_revert():
    """ISSUE-065: OneDrive 가 옛 파일을 되돌려도(disk 에 키가 없음) 소진 기록은 지워지지 않는다. 늦은 쪽이 이긴다."""
    from datetime import datetime, timedelta
    t0 = datetime.now() - timedelta(hours=3)
    rec = {"state": "interrupted", "at": t0.isoformat(timespec="minutes")}
    base = {"closed_states": {"acct:a": rec}}
    ours = {"closed_states": {"acct:a": rec}}           # 이 PC 는 그대로
    disk = {"closed_states": {}}                         # 되돌려진 옛 파일
    assert cm.merge_config(base, ours, disk)["closed_states"] == {"acct:a": rec}
    opened = dict(rec, opened=(t0 + timedelta(minutes=21)).isoformat(timespec="minutes"))   # 다른 PC 가 다시 열었음 → 늦은 표시가 이김
    assert cm.merge_config(base, ours, {"closed_states": {"acct:a": opened}})["closed_states"]["acct:a"] == opened
    again = {"state": "done", "at": (t0 + timedelta(minutes=81)).isoformat(timespec="minutes")}   # 그 뒤 다시 소진으로 닫음 → 새 기록이 이김
    assert cm.merge_closed_states({"acct:a": opened}, {"acct:a": again})["acct:a"] == again


def test_old_opened_marks_dropped_and_old_copies_ignored(tmp_path):
    from datetime import datetime
    now = datetime(2026, 12, 20, 12, 0)
    old = {"state": "done", "at": "2026-12-01T05:00", "opened": "2026-12-01T06:00"}
    live_old = {"state": "done", "at": "2026-12-01T05:00"}
    assert cm.merge_closed_states({"a": old, "b": live_old}, now=now) == {"b": live_old}   # 오래된 '다시 열림'만 버림
    cfg = tmp_path / "config.json"
    cfg.write_text("{}", encoding="utf-8")
    (tmp_path / "config-pc-2.json").write_text(json.dumps({"closed_states": {
        "x": {"state": "done", "at": "2026-12-01T05:00"},          # 3일 넘은 사본 기록은 안 주움
        "y": {"state": "asking", "at": "2026-12-19T05:00"}}}), encoding="utf-8")
    (tmp_path / "config.json.before-x.bak").write_text("{}", encoding="utf-8")
    copies = cm.conflict_copies(cfg)
    assert [p.name for p in copies] == ["config-pc-2.json"]
    merged, changed = cm.absorb_conflict_closed({}, copies, now=now)
    assert set(merged) == {"y"} and changed == ["y"]


def test_recent_copies_skips_files_too_old_to_matter(tmp_path):
    """켤 때 오래된 충돌 사본까지 모두 읽어 멈추던 것(ISSUE-266)."""
    from datetime import datetime, timedelta
    now = datetime(2026, 12, 27, 6, 0)
    stamps = [(tmp_path / f"config-pc-{days}.json", (now - timedelta(days=days)).timestamp()) for days in (0, 3, 5, 30)]
    assert [p.name for p in cm.recent_copies(stamps, now)] == ["config-pc-0.json", "config-pc-3.json"]


def test_changed_paths_ignores_base_only_changes():
    before_base = {"closed_states": {"a": {"state": "open"}}, "other": 1}
    before_ours = {"closed_states": {"a": {"state": "done"}}, "other": 1}
    later_base = {"closed_states": {"a": {"state": "open"}}, "other": 2}
    later_ours = {"closed_states": {"a": {"state": "done"}}, "other": 2}
    assert cm.changed_paths(before_base, before_ours) == cm.changed_paths(later_base, later_ours)


def test_group_reorder_only_keeps_new_order_and_other_pc_profile_additions():
    base = {"groups": _groups(미분류=["a"], 깃허브=["b"], 홈페이지=["c"])}
    ours = {"groups": _groups(깃허브=["b"], 홈페이지=["c"], 미분류=["a"])}
    disk = {"groups": _groups(미분류=["a"], 깃허브=["b", "d"], 홈페이지=["c"])}

    merged = cm.merge_config(base, ours, disk)
    assert merged["groups"] == _groups(깃허브=["b", "d"], 홈페이지=["c"], 미분류=["a"])
    assert cm.changed_paths(base, ours) != {}

    # 이 PC 는 순서를 안 바꿨으면 다른 PC 가 바꾼 순서를 따른다
    assert cm.merge_groups(base["groups"], base["groups"], ours["groups"]) == ours["groups"]


def test_work_closed_records_from_both_pcs_and_undo_marker_survive():
    base = {"work_closed": {}}
    ours = {"work_closed": {"a\nu1": {"sid": "a", "url": "u1", "number": "T40-1", "mark": "2026-12-29T03:00:00", "active": True}}}
    disk = {"work_closed": {"b\nu2": {"sid": "b", "url": "u2", "number": "T40-7", "mark": "2026-12-29T03:01:00", "active": True}}}
    merged = cm.merge_config(base, ours, disk)
    assert set(merged["work_closed"]) == {"a\nu1", "b\nu2"}
    undo = {"work_closed": {"a\nu1": {**ours["work_closed"]["a\nu1"], "mark": "2026-12-29T03:02:00", "active": False}}}
    assert cm.merge_config(base, undo, ours)["work_closed"]["a\nu1"]["active"] is False
