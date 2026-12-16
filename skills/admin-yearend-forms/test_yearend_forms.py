# -*- coding: utf-8 -*-
"""가짜 값으로만 시험한다(나이스·실제 서식 없이).  python -m pytest test_yearend_forms.py"""
import datetime as dt
import json
import zipfile

import fill_hwpx
import neis_me

SEC = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">
<hp:p><hp:run><hp:tbl rowCnt="1" colCnt="2"><hp:tr>
<hp:tc><hp:subList><hp:p><hp:run charPrIDRef="3"><hp:t>이름</hp:t></hp:run><hp:linesegarray/></hp:p></hp:subList><hp:cellAddr colAddr="0" rowAddr="0"/><hp:cellSpan colSpan="1" rowSpan="1"/></hp:tc>
<hp:tc><hp:subList><hp:p><hp:run charPrIDRef="3"/></hp:p></hp:subList><hp:cellAddr colAddr="1" rowAddr="0"/><hp:cellSpan colSpan="1" rowSpan="1"/></hp:tc>
</hp:tr></hp:tbl></hp:run></hp:p>
<hp:p><hp:run><hp:t>교사    (서명/인)</hp:t></hp:run></hp:p>
</hs:sec>"""


def make_hwpx(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("Contents/section0.xml", SEC)


def test_fill_cells_and_body(tmp_path, monkeypatch):
    monkeypatch.setattr(fill_hwpx, "data_dir", lambda *_: tmp_path)
    (tmp_path / "내정보.json").write_text(json.dumps({"성명": "홍길동"}, ensure_ascii=False), encoding="utf-8")
    src, out, form = tmp_path / "a.hwpx", tmp_path / "b.hwpx", tmp_path / "f.json"
    make_hwpx(src)
    form.write_text(json.dumps({"cells": {"0,0,1": "{성명}\n{차량}"}, "body": {"교사    (서명/인)": "교사 {성명} (서명/인)"}},
                               ensure_ascii=False), encoding="utf-8")
    fill_hwpx.cmd_fill(str(src), str(form), str(out), None)
    z = zipfile.ZipFile(out)
    assert z.infolist()[0].filename == "mimetype" and z.infolist()[0].compress_type == zipfile.ZIP_STORED
    xml = z.read("Contents/section0.xml").decode("utf-8")
    assert "<hp:t>홍길동</hp:t>" in xml and "【차량】" in xml   # 모르는 값은 지어내지 않고 【 】
    assert "교사 홍길동 (서명/인)" in xml


def test_resolve_nested_and_missing():
    v = {"희망학년": {"1": "3학년"}, "빈": ""}
    assert fill_hwpx.resolve("{희망학년.1}/{희망학년.2}/{빈}", v) == "3학년/【희망학년.2】/【빈】"


def test_career_extend_to_base_date():
    today = dt.date(2026, 12, 16)
    assert neis_me.span(dt.date(2015, 3, 1), today) == (141, 16)            # 11년 9월 16일(오늘 포함)
    assert neis_me.extend_career("11년 9월 16일", dt.date(2027, 3, 1), today) == "12년 0월"
    assert neis_me.extend_career("11년 9월 16일", today + dt.timedelta(days=1), today) == "11년 9월"
    assert neis_me.extend_career("", dt.date(2027, 3, 1), today) is None


def test_short_qual_and_school_years():
    assert neis_me.short_qual("초등학교 정교사(1급)") == "초1정"
    rows = [
        {"appoEnfcYmd": "20250303", "appoEndYmd": "20260228", "appoNm": "보직교사", "tchScNm": "교사(초등교과전담)", "instNm": "가나초등학교"},
        {"appoEnfcYmd": "20240229", "appoEndYmd": "20260228", "appoNm": "교육청내(부처내)전보", "tchScNm": "교사(초등학급담임)", "instNm": "가나초등학교"},
    ]
    y = neis_me.school_years(rows)
    assert y["2025"]["보직교사"] and y["2025"]["구분"] == "전담" and y["2024"]["학교"] == "가나초등학교"


def test_school_year_and_training_sum():
    assert neis_me.school_year_range(dt.date(2027, 3, 1)) == ("20260301", "20270228")
    rows = [{"traiBgngYmd": "20260325", "traiCrseNm": "가", "traiHr": "1140"},
            {"traiBgngYmd": "20260410", "traiCrseNm": "나", "traiHr": "1137"},
            {"traiBgngYmd": "20250410", "traiCrseNm": "작년", "traiHr": "600"}]
    s = neis_me.training_summary(rows, "20260301", "20270228")
    assert s["건수"] == 2 and s["시간"] == "37시간 57분"
