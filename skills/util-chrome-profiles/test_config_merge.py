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
