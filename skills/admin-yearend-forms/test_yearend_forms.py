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


def test_fill_reports_overwritten_text(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fill_hwpx, "data_dir", lambda *_: tmp_path)
    src, out, form = tmp_path / "a.hwpx", tmp_path / "b.hwpx", tmp_path / "f.json"
    make_hwpx(src)
    form.write_text(json.dumps({"cells": {"0,0,0": "성명", "0,0,1": "가"}, "body": {"교사    (서명/인)": "교사 (서명/인)"}},
                               ensure_ascii=False), encoding="utf-8")
    fill_hwpx.cmd_fill(str(src), str(form), str(out), None)
    text = capsys.readouterr().out
    assert "바꾼 것 2곳" in text and "0,0,0: 이름 → 성명" in text and "본문: 교사    (서명/인) → 교사 (서명/인)" in text
    assert "0,0,1:" not in text   # 빈 칸에 새로 쓴 것은 덮어쓴 것이 아니다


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


def test_counsel_count_rules():
    import counsel_count as cc
    k = "🧑\u200d🎓 이름"
    rows = [
        {"날짜": "2026-03-06", "출처": "직접메모", k: "가", "기록제목": "차분함 (부모님)", "내용": "차분하다. (부모님 제공)"},
        {"날짜": "2026-04-03", "출처": "직접메모", k: "나", "기록제목": "병지각 (전화 → 문자 연락)", "내용": "전화하였으나 받지 않아 문자로 연락이 옴."},
        {"날짜": "2026-11-05", "출처": "직접메모", k: "가, 나", "기록제목": "친구 갈등", "내용": "어머님이 상담을 요청함. 개별 면담."},
        {"날짜": "2026-03-23", "출처": "음성메모", k: "다", "기록제목": "사전 연락 없는 결석", "내용": "아무런 사전 연락 없이 결석함. 가정 연락 및 사유 확인 필요."},
        {"날짜": "2026-03-04", "출처": "직접메모", k: "다", "기록제목": "알림장 미지참", "내용": "알림장을 가져오지 않음."},
        {"날짜": "2026-03-25", "출처": "음성메모", k: "다", "기록제목": "모둠 갈등", "내용": "상담실에서 상담 후 안정을 찾음."},
        {"날짜": "2026-05-01", "출처": "학생직접제출", k: "가", "기록제목": "과제", "내용": "답"},
        {"날짜": "2027-03-02", "출처": "직접메모", k: "가", "기록제목": "다음 학년도", "내용": "학부모 상담"},
    ]
    assert [cc.parent_kind(r) for r in rows[:6]] == ["제공", "연락", "연락", None, None, None]
    rows.append({"날짜": "2026-04-10", "출처": "직접메모", "분야": "학습능력", k: "가", "기록제목": "수업 관찰", "내용": "분수 지도"})
    rows.append({"날짜": "2026-05-10", "출처": "직접메모", "분야": "생활지도", k: "다", "기록제목": "다툼 중재", "내용": "친구와 다툼, 중재함."})
    rows.append({"날짜": "2026-05-11", "출처": "직접메모", "분야": "생활지도", k: "다", "기록제목": "복도 뜀", "내용": "복도에서 뛰어 지도함."})
    assert [cc.counsel_rank(r) for r in rows[-3:]] == [0, 2, 1] and cc.counsel_rank(rows[0]) == 0   # 수업 관찰·부모님 제공은 후보 아님
    s = cc.summarize(rows, *cc.school_year(dt.date(2027, 3, 1)), target=4)
    # 학부모 연락 2 먼저 → 모자란 2건은 '상담'(03-25) 다음 '다툼 중재'(05-10) — 일반 지도·알림장·과제·다음 학년도는 안 들어감
    assert (s["학부모상담"], s["학생상담"], s["합계"]) == (2, 2, 4)
    assert [x["날짜"] for x in s["목록"]] == ["2026-03-25", "2026-04-03", "2026-05-10", "2026-11-05"]
    assert s["뺀것"] == {"학생직접제출": 1, "수업관찰": 1, "부모님제공(종이)": 1}
    assert cc.summarize(rows, *cc.school_year(dt.date(2027, 3, 1)), target=1)["합계"] == 2   # 학부모가 목표보다 많으면 학생은 0


def test_class_assign_snake_and_plan():
    import class_assign as ca
    assert ca.snake(9, 3) == [0, 1, 2, 2, 1, 0, 0, 1, 2]          # 계획서 예: 1→2→3→3→2→1→1→2→3
    assert ca.snake(4, 3, start=1) == [1, 2, 2, 1]
    assert ca.yymmdd("2017.05.03.") == 170503
    st = [{"번호": i + 1, "성명": f"학생{i}", "생년월일": 170101 + i, "성별": "남" if i % 2 else "여"} for i in range(6)]
    out = ca.plan(st, 3, 0, {"학생0": {"반": "C", "비고": "전출 예정"}})
    assert [s["반"] for s in out if s["성별"] == "남"] == ["A", "B", "C"]
    assert out[0]["반"] == "C" and out[0]["손으로"] and out[0]["비고"] == "전출 예정"


def test_class_assign_form2_notes_and_check(tmp_path):
    """가짜 서식1 두 반 + 담임이 특기사항을 적은 서식2 → 새 반 명부, 대조까지."""
    import openpyxl
    from types import SimpleNamespace as NS
    import class_assign as ca

    def form1(name, cls, rows):
        wb = openpyxl.Workbook(); ws = wb.active
        ws["F3"] = f"( 3 )학년 ( {cls} )반  담임교사 ( 가 ) (서명, 인)"
        for i, row in enumerate(rows):
            for c, v in zip("BCDEFG", row):
                ws[f"{c}{5 + i}"] = v
        wb.save(tmp_path / name); return str(tmp_path / name)

    f1 = form1("1.xlsx", 1, [("김하나", 170101, "여", "A", None, None), ("이두리", 170202, "남", "B", None, None)])
    f2 = form1("2.xlsx", 2, [("박하나", 170303, "여", "A", "쌍둥이", None)])
    blank = openpyxl.Workbook(); blank.save(tmp_path / "blank.xlsx")
    noted = openpyxl.Workbook(); ws = noted.active
    ws["F3"] = "2027학년도 ( 4 )학년 ( B )반"
    for r, row in ((5, ("김하나", 170101, "여", "3-1", "안경", None)), (6, ("이두리", 170202, "남", "3-1", None, "전출 예정"))):
        for c, v in zip("BCDEFG", row):
            ws[f"{c}{r}"] = v
    noted.save(tmp_path / "noted.xlsx")
    st = ca.read_form1(f1)
    assert ca.merge_notes(st, ca.read_form2(str(tmp_path / "noted.xlsx"))) == (2, [(("3-1", "김하나"), "A", "B")])
    assert [s["반"] for s in st] == ["A", "B"]                    # 다르면 서식1 대로
    out = str(tmp_path / "out.xlsx")
    ca.cmd_form2(NS(form=str(tmp_path / "blank.xlsx"), out=out, form1=[f1, f2], grade="4", year="2027", notes=[str(tmp_path / "noted.xlsx")]))
    made = ca.read_form2(out)
    assert ca.compare(ca.read_form1(f1) + ca.read_form1(f2), made) == []
    assert {s["성명"]: s["특기"] for s in made} == {"김하나": "안경", "박하나": "쌍둥이", "이두리": None}
    assert ca.same_given([s for s in made if s["반"] == "A"]) == 1  # 김하나·박하나
    made[0]["반"] = "C"
    assert len(ca.compare(ca.read_form1(f1) + ca.read_form1(f2), made)) == 1
