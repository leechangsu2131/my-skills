import pandas as pd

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
