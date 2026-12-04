"""시수 편차 확인(--hours-only)과 출장 승인요청 전 행 선택 시험 — 가짜 자료·가짜 화면만, 나이스·크롬은 쓰지 않는다."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import neis_business_trip as trip  # noqa: E402
import neis_collect_semester_timetable as tt  # noqa: E402


def rows(**values):
    return [{"cn": "기준시수", "sbjtCdA_1": "10"}, {"cn": "편차", "__rowIndex": 1, **values}]


def test_all_zero_is_exit_0():
    report = tt.hours_deviation(rows(sbjtCdA_1="0", sbjtCdA_2=0.0))
    assert report == {"subjects": 2, "nonzero": {}, "unreadable": []}
    assert tt.print_hours(report) == 0


def test_nonzero_and_blank_are_reported(capsys):
    report = tt.hours_deviation(rows(sbjtCdA_1="-2", sbjtCdA_2="", sbjtCdA_3=None, sbjtCdA_4="1"))
    assert report["nonzero"] == {"sbjtCdA_1": -2, "sbjtCdA_4": 1}
    assert report["unreadable"] == ["sbjtCdA_2", "sbjtCdA_3"]
    assert tt.print_hours(report) == 2
    assert "편차 -2: sbjtCdA_1" in capsys.readouterr().out


@pytest.mark.parametrize("data", [[], [{"cn": "기준시수"}], [{"cn": "편차"}],
                                  [{"cn": "편차", "sbjtCdA_1": "0"}] * 2])
def test_missing_or_ambiguous_row_is_an_error(data):
    with pytest.raises(ValueError):
        tt.hours_deviation(data)


class Driver:
    window_handles = ["AAA", "BBB"]

    def __init__(self):
        self.current = None
        self.current_url = "https://example.invalid/neis"
        outer = self

        class Switch:
            def window(self, handle):
                outer.current = handle

            def default_content(self):
                pass
        self.switch_to = Switch()

    def execute_script(self, _):
        return True


def test_tab_id_selects_only_that_tab():
    driver = Driver()
    assert tt.switch_to_neis_cpr_window(driver, "BBB") and driver.current == "BBB"
    driver = Driver()
    assert not tt.switch_to_neis_cpr_window(driver, "ZZZ") and driver.current is None


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
@pytest.mark.parametrize("grid, ok", [("good", True), ("stuck", False), ("none", False)])
def test_apply_selects_first_row_before_clicking(grid, ok):
    script = """
const log = [];
let sel = -1;
const grids = {good: {selectRows: r => { sel = r[0]; log.push('select'); }, getSelectedRowIndex: () => sel},
               stuck: {selectRows: () => {}, getSelectedRowIndex: () => -1}, none: null};
const popup = {app: {id: 'edu/ga/srv/mym/mm/srv_mymmm03_p00'},
  lookup: id => id === 'btnAply' ? {click: () => log.push('click')} : grids[%s]};
global.cpr = {core: {Platform: {INSTANCE: {getAllRunningAppInstances: () => [popup]}}}};
global.window = {cpr: global.cpr};
const result = new Function(%s)();
console.log(JSON.stringify({result, log}));
""" % (json.dumps(grid), json.dumps(trip.JS_CLICK_APPLY_SAVE))
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True,
                                    encoding="utf-8", check=True).stdout)
    assert out["result"]["success"] is ok
    assert out["log"] == (["select", "click"] if ok else [])
