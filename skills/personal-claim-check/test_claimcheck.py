import argparse

import pandas as pd
import pytest

import claimcheck as cc


def test_captions_grouped_by_minute():
    ev = [{"tStartMs": 0, "segs": [{"utf8": "하나"}]}, {"tStartMs": 5000, "segs": [{"utf8": "\n"}]},
          {"tStartMs": 61000, "segs": [{"utf8": "둘"}]}]
    assert cc.json3_to_text(ev) == "[0] 하나 \n[1] 둘\n"
    assert cc.json3_to_text([]) == ""


def frame(v):
    return pd.DataFrame({"x": v}, index=pd.date_range("2020-01-01", periods=len(v)))


def test_after_groups_and_forward_return():
    f = frame([100, 80, 80, 100, 100, 100, 50, 100.0])
    on, fwd, worst, first = cc.count_after(f, "x", "c <= peak(c)*0.9", 1, 2)
    assert int(on.sum()) == 3 and len(first) == 2          # 이틀 연속은 한 번
    assert fwd[first[0]] == 0 and fwd[first[1]] == 100
    assert pd.isna(fwd.iloc[-1])                            # 아직 안 지난 날은 세지 않음


def test_worst_looks_only_ahead():
    f = frame([100, 90, 95, 70, 120.0])
    _, _, worst, _ = cc.count_after(f, "x", "c < 95", 2, 5)
    assert round(worst.iloc[1], 1) == -22.2                 # 90 → 앞으로 이틀 안 최저 70
    assert worst.iloc[3] == 0                               # 그 뒤로 오르기만 함


def test_report_pages_and_find():
    text = cc.mark_pages(["표지\nCONFIDENTIAL\n", "둘째 쪽\nprice   war here\n"])
    assert text.count("=== p") == 2
    assert cc.find_in_pages(text, "price +war") == [(2, "price war here")]
    assert cc.find_in_pages(text, "confidential")[0][0] == 1


def test_slide_file_name_matches_first_frame_even_when_a_time_fails(tmp_path, capsys):
    """화면 하나를 못 읽으면 다음 묶음 이름의 시각이 밀리던 것 (ISSUE-012)."""
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    vid = "abcdefghijk"
    (tmp_path / "video").mkdir()
    w = cv2.VideoWriter(str(tmp_path / "video" / f"{vid}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 5, (160, 90))
    for i in range(50):  # 10초
        w.write(np.full((90, 160, 3), i * 5, np.uint8))
    w.release()
    times = ["0:01", "0:59", "0:02", "0:03", "0:04", "0:05"]
    assert cc.cmd_slides(argparse.Namespace(out=str(tmp_path), id=vid, times=times)) == 0
    assert "화면 없음 0:59" in capsys.readouterr().out
    assert sorted(p.name for p in (tmp_path / "slides").iterdir()) == [f"{vid}_0-01.jpg", f"{vid}_0-05.jpg"]


def test_other_column_uses_latest_value_on_or_before_each_day():
    """다른 시장이 쉬는 날이 달라도 그날까지의 가장 최근 값을 본다 (ISSUE-012)."""
    f = pd.DataFrame({"x": [1.0, 1.0, None, 1.0], "v": [10.0, 10.0, 30.0, None]}, index=pd.date_range("2020-01-01", periods=4))
    on, *_ = cc.count_after(f, "x", "col('v') > 20", 1, 5)
    assert list(on) == [False, False, True]  # 1/4 에 보는 v 는 1/3 의 30


def test_signal_on_last_day_prints_no_nan(tmp_path, capsys):
    csv = tmp_path / "p.csv"
    pd.DataFrame({"x": [100, 100, 80.0]}, index=pd.date_range("2020-01-01", periods=3)).to_csv(csv)
    assert cc.cmd_after(argparse.Namespace(csv=str(csv), col="x", when="c < 90", days=1, gap=5, show=5)) == 0
    out = capsys.readouterr().out
    assert "2020-01-03  뒤 아직  그사이 더 빠진 폭 -" in out and "nan" not in out
