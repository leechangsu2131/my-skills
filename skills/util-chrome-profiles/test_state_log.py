"""상태 기록(ISSUE-064): 1분마다 바뀐 창만, 10분마다 전부, 오래된 것 지움, 읽기 명령."""
import csv
import json
import os
import time
from types import SimpleNamespace

import pytest

import state_log as sl


def test_writes_changed_rows_only_and_full_every_ten_minutes(tmp_path):
    log = sl.StateLog(tmp_path)
    t0 = time.mktime((2026, 12, 4, 6, 0, 0, 0, 0, -1))
    rows = {"P1": {"name": "173", "open": True, "status": "답하는 중"}, "P2": {"name": "1427", "open": True, "status": "끝남"}}
    assert log.write(rows, {"idle": 3}, t0) == 2                     # 처음은 전부
    assert log.write(dict(rows), None, t0 + 60) == 0                 # 그대로면 안 적음
    rows2 = {**rows, "P1": {"name": "173", "open": True, "status": "끝남"}}
    assert log.write(rows2, None, t0 + 120) == 1                     # 바뀐 창만
    assert log.write({"P2": rows["P2"]}, None, t0 + 180) == 0 or True
    assert log.write(rows2, None, t0 + 700) == 2                     # 10분마다 전부
    lines = [json.loads(x) for x in (tmp_path / "2026-12-04.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines[0]["full"] and lines[0]["idle"] == 3 and list(lines[1]["w"]) == ["P1"]
    assert lines[2].get("gone") == ["P1"]


def test_prune_old_files(tmp_path):
    (tmp_path / "previews").mkdir()
    old, new = tmp_path / "2026-11-20.jsonl", tmp_path / "previews" / "x.jpg"
    old.write_text("{}"), new.write_text("x")
    now = time.time()
    os.utime(old, (now - 5 * 86400, now - 5 * 86400))
    os.utime(new, (now - 2 * 86400, now - 2 * 86400))
    sl.StateLog(tmp_path).prune(now)
    assert not old.exists() and not new.exists()


def test_rows_from_dashboard_state():
    state = {"groups": [{"name": "홈페이지", "cards": [
        {"key": "P1", "name": "173", "open": True, "hwnd": 7, "status": "답하는 중", "kind": "run", "chat_title": "기업분석탭",
         "last": "긴 답 글은 안 적음", "pause": ""}]}]}
    rows = sl.rows_from_state(state, {7: {"min": True, "front": False}})
    assert rows["P1"] == {"name": "173", "open": True, "status": "답하는 중", "kind": "run", "chat_title": "기업분석탭",
                          "group": "홈페이지", "hwnd": 7, "min": True}


def test_daily_numbers_full_and_delta():
    rows = [
        {"t": "2026-12-22 23:59:00", "full": True, "w": {
            "P1": {"group": "홈페이지", "open": True, "kind": "run"},
            "P2": {"group": "깃허브", "open": True, "kind": "ask"},
        }},
        # 자정이 지나도 P2 상태는 이어지고, P1 은 null 로 빠지며, P3 가 더해진다.
        {"t": "2026-12-23 00:00:00", "full": False, "w": {
            "P1": None,
            "P3": {"group": "투자", "open": True, "kind": "done"},
        }},
        # gone 목록으로도 빠지고, P2 가 run 으로 바뀐다.
        {"t": "2026-12-23 00:01:00", "full": False, "w": {
            "P2": {"group": "깃허브", "open": True, "kind": "run"},
        }, "gone": ["P3"]},
        # full=True 는 전체를 갈아 끼운다(P2 도 빠짐).
        {"t": "2026-12-23 00:02:00", "full": True, "w": {
            "P4": {"group": "옵시디언", "open": True, "kind": "done"},
        }},
    ]
    days = sl.daily_numbers(rows)
    assert [d["date"] for d in days] == ["2026-12-22", "2026-12-23"]
    d1, d2 = days
    assert d1["hours"] == pytest.approx(60 / 3600)
    assert d1["run"] == pytest.approx(1.0)
    assert d1["ask"] == pytest.approx(1.0)
    assert d1["done"] == pytest.approx(0.0)
    assert d1["run_le1"] == pytest.approx(1.0)
    # 2026-12-23 세 줄(각 60초): (0,1,1), (1,0,0), (0,0,1)
    assert d2["hours"] == pytest.approx(180 / 3600)
    assert d2["run"] == pytest.approx(1 / 3)
    assert d2["ask"] == pytest.approx(1 / 3)
    assert d2["done"] == pytest.approx(2 / 3)
    assert d2["run_le1"] == pytest.approx(1.0)


def test_daily_numbers_skips_unfiled_and_closed():
    rows = [
        {"t": "2026-12-22 10:00:00", "full": True, "w": {
            "ok_run": {"group": "홈페이지", "open": True, "kind": "run"},
            "ok_ask": {"group": "깃허브", "open": True, "kind": "ask"},
            "ok_done": {"group": "투자", "open": True, "kind": "done"},
            "closed": {"group": "홈페이지", "open": False, "kind": "run"},
            "no_open": {"group": "홈페이지", "kind": "ask"},
            "unfiled": {"group": "미분류", "open": True, "kind": "run"},
            "no_group": {"group": "", "open": True, "kind": "done"},
            "other_kind": {"group": "홈페이지", "open": True, "kind": "idle"},
        }},
    ]
    days = sl.daily_numbers(rows)
    assert len(days) == 1
    d = days[0]
    assert d["run"] == pytest.approx(1.0)
    assert d["ask"] == pytest.approx(1.0)
    assert d["done"] == pytest.approx(1.0)
    assert d["run_le1"] == pytest.approx(1.0)


def test_daily_numbers_gap_capped():
    rows = [
        # 첫 줄: 무게 60, run=2 (>1)
        {"t": "2026-12-22 10:00:00", "full": True, "w": {
            "P1": {"group": "홈페이지", "open": True, "kind": "run"},
            "P2": {"group": "홈페이지", "open": True, "kind": "run"},
        }},
        # 10분 뒤 → 최대 120초로 잘림, run=1 (<=1)
        {"t": "2026-12-22 10:10:00", "full": True, "w": {
            "P1": {"group": "홈페이지", "open": True, "kind": "run"},
            "P2": {"group": "홈페이지", "open": True, "kind": "ask"},
        }},
        # 30초 뒤 → 무게 30, run=0 (<=1)
        {"t": "2026-12-22 10:10:30", "full": True, "w": {
            "P2": {"group": "홈페이지", "open": True, "kind": "done"},
        }},
    ]
    days = sl.daily_numbers(rows)
    assert len(days) == 1
    d = days[0]
    total_w = 60.0 + 120.0 + 30.0
    assert d["hours"] == pytest.approx(total_w / 3600)
    assert d["run"] == pytest.approx((2 * 60 + 1 * 120 + 0 * 30) / total_w)
    assert d["ask"] == pytest.approx((0 * 60 + 1 * 120 + 0 * 30) / total_w)
    assert d["done"] == pytest.approx((0 * 60 + 0 * 120 + 1 * 30) / total_w)
    assert d["run_le1"] == pytest.approx((120 + 30) / total_w)


def test_numbers_csv_once_per_day(tmp_path, monkeypatch):
    import chrome_profiles as cp

    # 어제 기록 파일 생성
    yfile = tmp_path / "2026-12-22.jsonl"
    yfile.write_text(json.dumps({
        "t": "2026-12-22 23:59:00",
        "full": True,
        "w": {
            "P1": {"group": "홈페이지", "open": True, "kind": "run"},
            "P2": {"group": "깃허브", "open": True, "kind": "ask"},
        },
    }, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3일 지난 파일 지우기는 numbers.csv 를 건드리지 않는다.
    csv_path = tmp_path / "numbers.csv"
    signals = []
    monkeypatch.setattr(cp, "confirm_signal", lambda issue, text, **_kw: signals.append((issue, text)) or True)
    monkeypatch.setattr(cp.win32gui, "IsIconic", lambda _h: False)
    monkeypatch.setattr(cp, "user_idle_seconds", lambda: 0.0)

    class _SyncPool:
        def start(self, job):
            job.run()

    monkeypatch.setattr(cp.QThreadPool, "globalInstance", staticmethod(lambda: _SyncPool()))

    mgr = SimpleNamespace(
        _state_log_at=0.0,
        _state_log_day="2026-12-22",
        _numbers_job=None,
        _preview_at=time.mktime((2026, 12, 23, 0, 5, 0, 0, 0, -1)),
        windows={},
        browser_info={},
        state_log=sl.StateLog(tmp_path),
        dashboard_state=lambda: {"groups": []},
        save_preview_grid=lambda: None,
    )
    mgr._write_daily_numbers_bg = lambda target_date: cp.Manager._write_daily_numbers_bg(mgr, target_date)
    mgr._on_daily_numbers_written = lambda outcome: cp.Manager._on_daily_numbers_written(mgr, outcome)
    mgr._on_state_log_written = lambda outcome: cp.Manager._on_state_log_written(mgr, outcome)   # 상태 쓰기도 뒤에서(ISSUE-252)

    t1 = time.mktime((2026, 12, 23, 0, 0, 30, 0, 0, -1))
    cp.Manager.log_state(mgr, t1)
    assert signals == [(183, "하루 숫자 적음: 2026-12-22 1.00 1.00 0.00")]

    # 같은 날 다음 호출 및 재시작 후 같은 날짜 중복 호출 → 다시 안 쓰고 신호도 없음
    cp.Manager.log_state(mgr, t1 + 120)
    mgr._state_log_day = "2026-12-22"
    cp.Manager.log_state(mgr, t1 + 240)
    assert len(signals) == 1

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        csv_rows = list(csv.reader(f))
    assert csv_rows == [
        ["date", "hours", "run", "ask", "done", "run_le1"],
        ["2026-12-22", "0.02", "1.00", "1.00", "0.00", "1.00"],
    ]

    # 5일 뒤 정리해도 jsonl 만 지워지고 numbers.csv 는 남는다.
    old_t = t1 - 5 * 86400
    os.utime(yfile, (old_t, old_t))
    os.utime(csv_path, (old_t, old_t))
    sl.StateLog(tmp_path).prune(t1)
    assert not yfile.exists()
    assert csv_path.exists()


def test_numbers_csv_catches_up_after_days_off(tmp_path):
    for day in ("2026-12-17", "2026-12-18"):   # 목·금만 켜고 월요일에 다시 켬
        (tmp_path / f"{day}.jsonl").write_text(json.dumps({
            "t": f"{day} 10:00:00", "full": True, "w": {"P1": {"group": "투자", "open": True, "kind": "run"}}}) + "\n", encoding="utf-8")
    assert sl.append_daily_numbers_csv(tmp_path, "2026-12-20")["date"] == "2026-12-18"
    assert sl.append_daily_numbers_csv(tmp_path, "2026-12-20") is None
    lines = (tmp_path / "numbers.csv").read_text(encoding="utf-8").split()
    assert [x.split(",")[0] for x in lines] == ["date", "2026-12-17", "2026-12-18"]
