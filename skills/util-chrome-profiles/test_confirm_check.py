from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import confirm_check as cc


def test_four_verdicts_and_since_filter(tmp_path: Path):
    auto_log = tmp_path / "automation.log"
    auto_log.write_text(
        "\n".join([
            "[2026-12-17 09:00:00] ② 계속 일괄 진행",
            "  실패 165 (262a165@sc.gyo6.net) — 입력칸에 못 넣음",
            "",
            "[2026-12-18 10:00:00] ② 계속 일괄 진행",
            "  실패 165 (262a165@sc.gyo6.net) — 누를 단추 없음(입력 안 함)",
            "",
            "[2026-12-18 11:00:00] 완료로 적기",
            "  저장소: my-skills (깃허브)",
            "  오류: push rejected very long error message that exceeds forty characters limit",
            "",
            "[2026-12-19 08:00:00] 작업 탭 계산 느림",
            "  120.5ms (그룹 4개)",
        ]),
        encoding="utf-8",
    )

    results = {r.issue: r for r in cc.run_checks(tmp_path, issues=[125, 138, 120, 137])}

    # 125: since 이전의 '입력칸에 못 넣음'은 무시하고 이후 '누를 단추 없음(입력 안 함)'만 확인됨
    r125 = results[125]
    assert r125.status == cc.STATUS_OK
    assert r125.ok_count == 1
    assert r125.bad_count == 0
    assert r125.last_time == "2026-12-18 10:00:00"
    assert "@" not in r125.last_sample
    assert len(r125.last_sample) <= cc.SAMPLE_LIMIT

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

    # 137: ok 가 비어 있어 신호 미정 (경고 횟수는 함께 기록)
    r137 = results[137]
    assert r137.status == cc.STATUS_UNDEF
    assert r137.bad_count == 1
    assert r137.last_bad_time == "2026-12-19 08:00:00"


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
        "[2026-12-19 10:00:00] UI 멈춤\n  scan_done 199.9ms\n\n"
        "[2026-12-19 10:01:00] UI 멈춤\n  monitor 200.1ms\n",
        encoding="utf-8",
    )

    result = cc.run_checks(tmp_path, issues=[152])[0]
    assert result.status == cc.STATUS_UNDEF  # ok 패턴 없이 200ms 초과만 세는 신호
    assert result.bad_count == 1
    assert "monitor 200.1ms" in result.last_bad_sample

    log.write_text("[2026-12-19 10:02:00] UI 멈춤\n  scan_done 199.9ms\n", encoding="utf-8")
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
        97, 101, 103, 104, 108, 119, 120, 121, 122, 125,
        126, 127, 128, 129, 130, 131, 132, 133, 134, 136,
        137, 138, 139, 140, 141, 142, 143, 144, 147, 148, 152,
    }
    assert expected.issubset(set(cc.SIGNALS))
    for issue, spec in cc.SIGNALS.items():
        if not spec["ok"]:
            assert str(spec["what"]).startswith("화면 확인:"), f"ISSUE-{issue} missing 화면 확인:"
