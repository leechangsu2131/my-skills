from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import confirm_check as cc


def test_issue_146_name_signal(tmp_path: Path):
    (tmp_path / "automation.log").write_text(
        "[2026-12-26 09:00:00] 대화 이름에 작업 이름 붙임: T148 받은노트 정리 (ISSUE-146)\n",
        encoding="utf-8",
    )
    result = cc.run_checks(tmp_path, issues=[146])[0]
    assert result.status == cc.STATUS_OK and result.ok_count == 1


def test_issue_261_signal(tmp_path: Path):
    (tmp_path / "automation.log").write_text(
        "[2026-12-26 09:00:00] 확인 신호 — 메모리가 모자라 부탁 남은 창도 닫음: 2개 — 할 일은 세로줄에 (ISSUE-261)\n",
        encoding="utf-8",
    )
    result = cc.run_checks(tmp_path, issues=[261])[0]
    assert result.status == cc.STATUS_OK and result.ok_count == 1 and result.bad_count == 0
    assert cc.SIGNALS[261]["since"] == "2026-12-26"


def test_issue_262_dated_weekly_limit_signal(tmp_path: Path):
    (tmp_path / "automation.log").write_text(
        "[2026-12-26 09:00:00] 확인 신호 — 날짜가 적힌 한도 알아봄: 계정1 — 12/30 10:00까지 (ISSUE-262)\n",
        encoding="utf-8",
    )
    result = cc.run_checks(tmp_path, issues=[262])[0]
    assert result.status == cc.STATUS_OK and result.ok_count == 1 and result.bad_count == 0
    assert cc.SIGNALS[262]["since"] == "2026-12-26"


def test_four_verdicts_and_since_filter(tmp_path: Path, monkeypatch):
    monkeypatch.setitem(cc.SIGNALS[157], "since", "2026-12-20")   # 표의 시작 날짜는 고칠 때마다 옮겨지니 시험 자료에 맞춰 고정
    auto_log = tmp_path / "automation.log"
    auto_log.write_text(
        "\n".join([
            "[2026-12-17 09:00:00] ② 계속 일괄 진행",
            "  실패 165 (262a165@sc.gyo6.net) — 입력칸에 못 넣음",
            "",
            "[2026-12-18 10:00:00] ② 계속 일괄 진행",
            "  실패 165 (262a165@sc.gyo6.net) — 누를 단추 없음(입력 안 함)",
            "",
            "[2026-12-20 10:00:00] ② 계속 일괄 진행",
            "  성공 계정A — '다음' 보냄 · 답 시작 확인 (ISSUE-156)",
            "",
            "[2026-12-20 10:02:00] 권한 요청 — 문구 못 읽음 (ISSUE-157)",
            "  165 — Claude wants to access GitHub | 단추: 허용",
            "",
            "[2026-12-20 10:03:00] 권한 요청 자동 허용 — 165 gitlab · Get file contents → 항상 허용",
            "",
            "[2026-12-18 11:00:00] 완료로 적기",
            "  저장소: my-skills (깃허브)",
            "  오류: push rejected very long error message that exceeds forty characters limit",
            "",
            "[2026-12-25 08:00:00] 작업 탭 계산 느림",
            "  320.5ms (그룹 4개)",
        ]),
        encoding="utf-8",
    )

    results = {r.issue: r for r in cc.run_checks(tmp_path, issues=[125, 138, 120, 137, 156, 157])}

    # 125: 실패 줄은 성공으로 세지 않고, 이후 단추 누름 신호도 없어 확인되지 않음
    r125 = results[125]
    assert r125.status == cc.STATUS_NONE
    assert r125.ok_count == 0
    assert r125.bad_count == 0

    r156 = results[156]
    assert r156.status == cc.STATUS_OK and r156.ok_count == 1
    r157 = results[157]
    assert r157.status == cc.STATUS_OK and r157.ok_count == 1 and r157.bad_count == 0
    assert r157.recovered_count == 1
    assert "스스로 다시 해서 됨 1" in cc.format_count(r157)

    # 138: 오류 판정 + 마지막 오류 줄 40자 이내
    r138 = results[138]
    assert r138.status == cc.STATUS_BAD
    assert r138.bad_count == 1
    assert r138.last_bad_time == "2026-12-18 11:00:00"
    assert "오류:" in r138.last_bad_sample
    assert len(r138.last_bad_sample) <= cc.SAMPLE_LIMIT

    # 120: 로그에 해당 신호 없음
    r120 = results[120]
    assert r120.status == cc.STATUS_NONE
    assert r120.ok_count == 0
    assert r120.bad_count == 0

    # ok 가 비어 있는 항목은 신호 미정 (경고 횟수는 함께 기록)
    undef_res = cc.evaluate_issue(
        999,
        {"what": "화면 확인: 시험", "ok": [], "bad": [r"^작업 탭 계산 느림\b"], "since": "2026-12-18"},
        cc.load_entries(tmp_path),
    )
    assert undef_res.status == cc.STATUS_UNDEF
    assert undef_res.bad_count == 1
    assert undef_res.last_bad_time == "2026-12-25 08:00:00"

    # 137: 이제 ok 정규식이 있어 '작업 탭 계산 느림' 경고는 오류 판정
    r137 = results[137]
    assert r137.status == cc.STATUS_BAD
    assert r137.bad_count == 1
    assert r137.last_bad_time == "2026-12-25 08:00:00"


def test_issue_156_retries_only_resolve_same_account_within_two_minutes():
    entries = [
        cc.LogEntry("automation.log", "2026-12-26 17:10:37", "② 계속 일괄 진행\n실패 168 — 입력칸에 못 넣음"),
        cc.LogEntry("automation.log", "2026-12-26 17:10:43", "② 계속 일괄 진행\n성공 168 — 보냄 · 답 시작 확인 (ISSUE-156)"),
        cc.LogEntry("automation.log", "2026-12-26 17:11:00", "② 계속 일괄 진행\n실패 169 — 입력칸에 못 넣음"),
        cc.LogEntry("automation.log", "2026-12-26 17:11:10", "② 계속 일괄 진행\n성공 168 — 보냄 · 답 시작 확인 (ISSUE-156)"),
        cc.LogEntry("automation.log", "2026-12-26 17:12:00", "② 계속 일괄 진행\n실패 170 — 입력칸에 못 넣음"),
        cc.LogEntry("automation.log", "2026-12-26 17:14:01", "② 계속 일괄 진행\n성공 170 — 보냄 · 답 시작 확인 (ISSUE-156)"),
    ]
    result = cc.evaluate_issue(156, cc.SIGNALS[156], entries)
    assert result.status == cc.STATUS_BAD
    assert result.recovered_count == 1
    assert result.bad_count == 2
    assert result.ok_after_bad == 1   # 170 은 2분을 넘겨 됨 — 오류로 세되 그 뒤로 된 것은 보임


def test_events_jsonl_and_error_log_reading(tmp_path: Path):
    diag = tmp_path / "diagnostics"
    diag.mkdir()
    (diag / "events.1.jsonl").write_text(
        json.dumps({"time": "2026-12-18T08:00:00+09:00", "event": "sample_ok", "component": "test"}, ensure_ascii=False)
        + "\n{broken json\n",
        encoding="utf-8",
    )
    (diag / "events.jsonl").write_text(
        json.dumps({"time": "2026-12-19T09:15:30+09:00", "event": "sample_ok", "result": "ok"}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "error.log").write_text(
        "[2026-12-19 09:20:00]\nRuntimeError: sample_boom user@example.com\n",
        encoding="utf-8",
    )

    custom = {
        901: {"what": "events ok", "ok": [r"^sample_ok\b"], "bad": [], "since": "2026-12-18"},
        902: {"what": "error log bad", "ok": [r"^sample_ok\b"], "bad": [r"sample_boom"], "since": "2026-12-19"},
    }
    res = {r.issue: r for r in cc.run_checks(tmp_path, signals=custom)}
    assert res[901].status == cc.STATUS_OK
    assert res[901].ok_count == 2
    assert res[901].last_time == "2026-12-19 09:15:30"

    assert res[902].status == cc.STATUS_BAD
    assert res[902].bad_count == 1
    assert res[902].last_bad_time == "2026-12-19 09:20:00"
    assert "user@example.com" not in res[902].last_bad_sample


def test_issue_152_flags_only_slow_scan_and_monitor_callbacks(tmp_path: Path):
    log = tmp_path / "automation.log"
    log.write_text(
        "[2026-12-25 10:00:00] UI 멈춤\n  scan_done 199.9ms\n\n"
        "[2026-12-25 10:01:00] UI 멈춤\n  monitor 200.1ms\n",
        encoding="utf-8",
    )

    result = cc.run_checks(tmp_path, issues=[152])[0]
    assert result.status == cc.STATUS_UNDEF  # ok 패턴 없이 200ms 초과만 세는 신호
    assert result.bad_count == 1
    assert "monitor 200.1ms" in result.last_bad_sample

    log.write_text("[2026-12-25 10:02:00] UI 멈춤\n  scan_done 199.9ms\n", encoding="utf-8")
    result = cc.run_checks(tmp_path, issues=[152])[0]
    assert result.status == cc.STATUS_UNDEF
    assert result.bad_count == 0


def test_cli_json_and_issue_and_signals_coverage(tmp_path: Path, capsys):
    (tmp_path / "automation.log").write_text(
        "[2026-12-19 07:00:00] 페이지 복원 작은 창 → 복구\n  164\n",
        encoding="utf-8",
    )

    rc = cc.main(["--data-dir", str(tmp_path), "--issue", "ISSUE-108", "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"][cc.STATUS_OK] == 1
    assert len(data["results"]) == 1
    assert data["results"][0]["issue"] == 108
    assert data["results"][0]["status"] == cc.STATUS_OK

    rc_md = cc.main(["--data-dir", str(tmp_path), "--issue", "108", "--md"])
    assert rc_md == 0
    md_out = capsys.readouterr().out
    assert "| ISSUE-108 |" in md_out
    assert "확인됨" in md_out

    expected = {
        97, 101, 103, 104, 108, 119, 120, 121, 122, 125, 156, 157,
        167,
        126, 127, 128, 129, 130, 131, 132, 133, 134, 136,
        137, 138, 139, 140, 141, 142, 143, 144, 147, 148, 152,
    }
    assert expected.issubset(set(cc.SIGNALS))
    for issue, spec in cc.SIGNALS.items():
        if not spec["ok"]:
            assert str(spec["what"]).startswith("화면 확인:"), f"ISSUE-{issue} missing 화면 확인:"


def test_all_previous_undef_signals_defined():
    was_undef = [
        97, 101, 103, 119, 122, 126, 127, 128, 129, 130,
        131, 132, 133, 134, 136, 137, 139, 140, 141, 143,
        144, 147, 148,
    ]
    for issue in was_undef:
        spec = cc.SIGNALS[issue]
        assert str(spec["what"]).startswith("화면 확인:"), f"ISSUE-{issue} lost 화면 확인:"
        assert spec["ok"], f"ISSUE-{issue} ok regex empty"
        assert any(f"ISSUE-{issue}" in str(p) for p in spec["ok"])


def test_issue_167_accepts_successful_continue_button_lines_only(tmp_path: Path):
    log = tmp_path / "automation.log"
    log.write_text(
        "[2026-12-20 11:00:00] 소진으로 연 창 단추\n  창 — '재시도: 사용량 제한에 도달했습니다.' 누름\n\n"
        "[2026-12-20 11:01:00] ② 계속 일괄 진행\n  성공 창 — '계속' 누름\n\n"
        "[2026-12-20 11:02:00] 소진으로 연 창 단추\n  창 — 누를 단추 없음(그대로 둠)\n",
        encoding="utf-8",
    )
    result = cc.run_checks(tmp_path, issues=[167])[0]
    assert result.status == cc.STATUS_OK
    assert result.ok_count == 2
    assert result.bad_count == 0


def test_issue_179_and_156_timeout_signals(tmp_path: Path):
    log = tmp_path / "automation.log"
    log.write_text(
        "[2026-12-22 08:00:00] 소진 이어서 — 164: 열림 2초 · 읽힘 4초 · 누름/입력 5초 → 단추 누름 (ISSUE-179)\n\n"
        "[2026-12-22 08:00:01] 확인 신호 — 소진 이어서 한 창 5초 (ISSUE-179)\n\n"
        "[2026-12-22 08:00:02] 소진 이어서 — 165: 열림 2초 · 읽힘 4초 · 누름/입력 4초 → 이어 갈 것 없음 (ISSUE-179)\n\n"
        "[2026-12-22 08:00:03] 소진으로 연 창 이어서 못 함 (ISSUE-156)\n  166 — 기한 지남(창이 안 뜨거나 대화를 못 읽음)\n\n"
        "[2026-12-22 08:00:04] 소진 이어서 — 166: 열림 2초 · 읽힘 - · 누름/입력 - → 기한 지남 (ISSUE-179)\n\n"
        "[2026-12-22 08:00:05] 소진 이어서 끝 — 성공 1 · 이어 갈 것 없음 1 · 못 함 1 · 전체 182초 (ISSUE-179)\n",
        encoding="utf-8",
    )
    res_179, res_156 = cc.run_checks(tmp_path, issues=[179, 156])
    assert res_179.ok_count == 2
    assert res_179.bad_count == 3
    assert res_156.bad_count == 2


def test_wake_read_line_is_not_a_timeout_failure(tmp_path: Path):
    """ISSUE-240 — 단추를 눌러 끝난 창에도 '깨워 읽기 … 기한 지남'이 적혀 44번이 실패로 세어졌다."""
    (tmp_path / "automation.log").write_text(
        "[2026-12-25 08:00:04] 소진 이어서 — 161: 열림 2초 · 읽힘 4초 · 누름/입력 7초 → 단추 누름 (ISSUE-179)\n\n"
        "[2026-12-25 08:00:04] 소진으로 연 창 깨워 읽기 (ISSUE-179)\n  161 — 기한 지남\n", encoding="utf-8")
    r179, r156 = cc.run_checks(tmp_path, issues=[179, 156])
    assert (r179.ok_count, r179.bad_count, r156.bad_count) == (1, 0, 0)


def test_confirm_signal_dedup_cooldown_and_email_masking(monkeypatch):
    import chrome_profiles as cp

    logged: list[str] = []
    cp.reset_confirm_signals()
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append(title))

    assert cp.confirm_signal(132, "띠: 그룹 1·줄 2·user@sc.gyo6.net", now=0.0) is True
    assert logged == ["확인 신호 — 띠: 그룹 1·줄 2·user (ISSUE-132)"]
    # 같은 글이면 10분 지나도 안 씀
    assert cp.confirm_signal(132, "띠: 그룹 1·줄 2·user@sc.gyo6.net", now=700.0) is False
    # 다른 글이라도 같은 이슈 10분 안이면 안 씀
    assert cp.confirm_signal(132, "띠: 그룹 2·줄 5", now=120.0) is False
    # 다른 이슈는 바로 씀
    assert cp.confirm_signal(144, "매니저 앞으로", now=120.0) is True
    # 10분 지나고 다른 글이면 다시 씀
    assert cp.confirm_signal(132, "띠: 그룹 2·줄 5", now=601.0) is True
    assert len(logged) == 3
    cp.reset_confirm_signals()


def test_representative_signals_sidebar_hotkey_taskbar(monkeypatch, qapp, tmp_path: Path):
    import chrome_profiles as cp
    import side_bar as sb
    import taskbar_id

    logged: list[str] = []
    cp.reset_confirm_signals()
    monkeypatch.setattr(cp, "automation_log", lambda title, lines: logged.append(title))

    # 1) 띠(SideBar.refresh) -> ISSUE-128·132·134·136
    class FakeMgr:
        cfg = {"hotkeys": {}}
        def recent_dashboard_state(self):
            return {
                "groups": [{"name": "깃허브", "cards": [
                    {"key": "edge:P1", "name": "Edge (한멜)", "worker": "Edge (한멜)", "kind": "stopped", "pause": "11:40 풀림", "open": False, "closed": {"title": "T1"}},
                ]}],
                "todo": [],
            }
        def side_bar_icon(self, _key): return None
        def side_bar_activate(self, _card): pass
        def open_dashboard(self): pass
        confirm_signal = staticmethod(cp.confirm_signal)

    bar = sb.SideBar(FakeMgr())
    try:
        bar.refresh()
    finally:
        bar.close()

    # 2) 단축키(ISSUE-122 창 자리, ISSUE-144 매니저 앞으로)
    class FakeSlotMgr:
        cfg = {"slot_grid": "4x2"}
        show_manager = lambda self: None
        switch_app_focus = cp.Manager.switch_app_focus
        on_hotkey = cp.Manager.on_hotkey

    slot_mgr = FakeSlotMgr()
    monkeypatch.setattr(cp.window_slots, "move_foreground_to_slot", lambda slot, grid: True)
    slot_mgr.on_hotkey(cp.HOTKEY_IDS["slot_3"])
    slot_mgr.on_hotkey(cp.HOTKEY_IDS["app_switch"])

    # 3) 작업표시줄 묶기(ISSUE-148)
    class FakeSettings:
        def __init__(self): self.data = {"edge_mode": "same"}
        def value(self, k, default=None, type=None): return self.data.get(k, default)
        def setValue(self, k, v): self.data[k] = v

    class FakeCheck:
        def isChecked(self): return True

    class FakeTaskbarMgr:
        def __init__(self):
            self.windows = {101: {"folder": "P1", "key": "P1"}, 202: {"folder": None, "key": "@Other"}}
            self.aumids = {"Chrome.P1": "P1"}
            self.profile_info = {"P1": {"exe": "chrome.exe", "folder": "P1"}}
            self.cfg = {"groups": [{"name": "깃허브"}]}
            self._taskbar_group_settings = FakeSettings()
            self._taskbar_grouped = set()
            self.taskbar_group_box = FakeCheck()
        def is_claude_excluded(self, _k): return False
        def group_of_key(self, _k): return "깃허브"
        def group_profile_keys(self, _g): return ["P1"]
        taskbar_edge_mode = cp.Manager.taskbar_edge_mode
        _log_taskbar_group_signal = cp.Manager._log_taskbar_group_signal
        attach_taskbar_group = cp.Manager.attach_taskbar_group
        toggle_taskbar_grouping = cp.Manager.toggle_taskbar_grouping

    monkeypatch.setattr(cp, "window_aumid", lambda h: "Chrome.P1" if h == 101 else "Other.App")
    monkeypatch.setattr(cp, "data_dir", lambda _s: tmp_path)
    monkeypatch.setattr(taskbar_id, "make_icon", lambda *a, **kw: None)
    monkeypatch.setattr(taskbar_id, "mark_group", lambda *a, **kw: True)
    monkeypatch.setattr(taskbar_id, "mark_other", lambda *a, **kw: True)
    FakeTaskbarMgr().toggle_taskbar_grouping(True)

    # 생성된 모든 로그 줄이 confirm_check.py 에서 '확인됨'으로 판정되는지 확인
    (tmp_path / "automation.log").write_text(
        "\n".join(f"[2026-12-19 11:30:00] {line}" for line in logged),
        encoding="utf-8",
    )
    results = {r.issue: r for r in cc.run_checks(tmp_path, issues=[122, 128, 132, 134, 136, 144, 148])}
    for issue in (122, 128, 132, 134, 136, 144, 148):
        assert results[issue].status == cc.STATUS_OK, f"ISSUE-{issue}: {results[issue]} | logged={logged}"
    cp.reset_confirm_signals()


def test_issue_183_signals(tmp_path: Path):
    log = tmp_path / "automation.log"
    log.write_text(
        "[2026-12-23 09:00:00] 확인 신호 — 실패 알림 띠에 뜸: 이어서 187 (ISSUE-183)\n\n"
        "[2026-12-23 09:01:00] 확인 신호 — 하루 숫자 적음: 2026-12-22 1.00 1.00 0.00 (ISSUE-183)\n",
        encoding="utf-8",
    )
    res = cc.run_checks(tmp_path, issues=[183])[0]
    assert res.status == cc.STATUS_OK
    assert res.ok_count == 2
    assert res.bad_count == 0
    assert cc.SIGNALS[183]["since"] == "2026-12-23"
    assert cc.SIGNALS[183]["bad"] == []


def test_issue_184_signals(tmp_path: Path):
    log = tmp_path / "automation.log"
    log.write_text(
        "[2026-12-23 09:10:00] 확인 신호 — 띠에서 답 보냄: 161 누른 뒤 4초 (ISSUE-184)\n",
        encoding="utf-8",
    )
    res = cc.run_checks(tmp_path, issues=[184])[0]
    assert res.status == cc.STATUS_OK
    assert res.ok_count == 1
    assert res.bad_count == 0
    assert cc.SIGNALS[184]["since"] == "2026-12-23"
    assert cc.SIGNALS[184]["bad"] == []


def test_issue_185_signal(tmp_path: Path):
    log = tmp_path / "automation.log"
    log.write_text(
        "[2026-12-23 10:20:00] 확인 신호 — 한 줄로 맡김: 182 · 누른 뒤 5초 (ISSUE-185)\n",
        encoding="utf-8",
    )
    res = cc.run_checks(tmp_path, issues=[185])[0]
    assert res.status == cc.STATUS_OK
    assert res.ok_count == 1
    assert res.bad_count == 0
    assert cc.SIGNALS[185]["since"] == "2026-12-23"
    assert cc.SIGNALS[185]["bad"] == []


def test_issue_186_signal(tmp_path: Path):
    (tmp_path / "automation.log").write_text(
        "[2026-12-23 10:20:00] 확인 신호 — 다음 차례 보냄: 182 · 남은 1 (ISSUE-186)\n"
        "[2026-12-23 10:21:00] 확인 신호 — 지시서 끝남: 작업 12분 (ISSUE-186)\n", encoding="utf-8")
    result = cc.run_checks(tmp_path, issues=[186])[0]
    assert result.status == cc.STATUS_OK and result.ok_count == 2 and result.bad_count == 0
    assert cc.SIGNALS[186]["since"] == "2026-12-23"


def test_since_can_have_a_time_and_201_judges_saves():
    """ISSUE-201 — 고친 판이 켜진 시각부터만 본다(같은 날 앞 기록은 고치기 전)."""
    def entry(time, text):
        return cc.LogEntry(source="automation.log", time=time, text=text)
    spec = cc.SIGNALS[201]
    old = entry("2026-12-24 12:35:20", "scan_done 단계\n  모아 저장 304.9ms (ISSUE-181)")
    good = entry("2026-12-25 08:55:00", "확인 신호 — 모아 저장 빠름: 12ms (ISSUE-201)")
    slow = entry("2026-12-25 08:56:00", "scan_done 단계\n  모아 저장 264.8ms (ISSUE-181)")
    assert cc.evaluate_issue(201, spec, [old]).status == cc.STATUS_NONE
    assert cc.evaluate_issue(201, spec, [old, good]).status == cc.STATUS_OK
    assert cc.evaluate_issue(201, spec, [old, good, slow]).status == cc.STATUS_BAD
    assert cc.evaluate_issue(201, {**spec, "ok": []}, [old, slow]).bad_count == 1
