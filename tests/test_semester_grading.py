"""classmanage-semester-grading 순수 함수 시험(네트워크·나이스·실제 학생 자료 없음). 이름은 모두 가짜."""
import argparse
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "skills" / "classmanage-semester-grading" / "scripts"))

import check  # noqa: E402
import common  # noqa: E402
import find_materials  # noqa: E402
import neis_grading  # noqa: E402
import plan  # noqa: E402

ROSTER = ["가나다", "라마바", "사아"]


def test_names_in_matches_only_whole_roster_names():
    assert common.names_in("가나다, 라마바", ROSTER) == ["가나다", "라마바"]
    assert common.names_in('["사아", "없는이"]', ROSTER) == ["사아"]
    assert common.names_in("3번 가나다 학생", ROSTER) == ["가나다"]
    assert common.names_in("나다", ROSTER) == []          # 세 글자 이름 일부만으로 잡지 않음
    assert common.names_in(None, ROSTER) == []


def test_term_range_and_current_term():
    from datetime import date
    assert common.term_range("2026-2") == ("2026-08-01", "2027-02-28")
    assert common.term_range("2026-1") == ("2026-03-01", "2026-07-31")
    assert common.current_term(date(2026, 12, 2)) == "2026-2"
    assert common.current_term(date(2027, 1, 5)) == "2026-2"
    assert common.current_term(date(2027, 4, 1)) == "2027-1"


def test_parse_blocks_formats_and_skips_teacher_notes():
    md = """# 제목
## 작성 기준
- 이 줄은 무시
---
## 행동특성 및 종합의견 ✅ 입력 완료
**1. 가나다**
성실하게 생활함.
과제를 끝까지 해냄.

**2. 라마바(전입학)** 바로 옆에 쓴 글임.

## 교사 참고 (공식 기록 외)
**1. 가나다**
나이스로 가면 안 되는 메모
"""
    b = common.parse_blocks(md)
    assert [(x["no"], x["name"], x["text"]) for x in b] == [
        (1, "가나다", "성실하게 생활함. 과제를 끝까지 해냄."), (2, "라마바", "바로 옆에 쓴 글임.")]
    assert b[0]["section"] == "행동특성 및 종합의견"


def test_parse_blocks_tables_and_keep_rows():
    md = """# 1학기 교과학습발달상황 — 음악
## 작성 기준
- 무시
---
| 번호 | 성명 | 평어 |
| --- | --- | --- |
| 1 | 가나다 | 노래를 바른 자세로 부름. |
## 국어
| 번호 | 성명 | 수정 여부 | 수정 평어 |
| --- | --- | --- | --- |
| 1 | 가나다 | 유지 | |
| 2 | 라마바 | **수정** | 고친 글임. |
"""
    b = common.parse_blocks(md)
    assert common.subject_in(b[0]["section"], b[0]["path"]) == "음악"
    assert b[1]["keep"] and b[1]["name"] == "가나다"
    assert b[2]["text"] == "고친 글임." and b[2]["section"] == "국어"


def test_subject_in_ignores_gwahak_inside_gyogwahakseup():
    assert common.subject_in("2026 교과학습발달상황 — 미술") == "미술"
    assert common.subject_in("국어·수학 평어") is None
    assert common.subject_in("수학") == "수학"


def test_neis_size_counts_hangul_as_three_bytes():
    assert common.neis_size("가a 1.") == (5, 7)


def test_parse_level_tables_new_and_old_format():
    md = """## 수학
| 번호 | 학생 | [4수01-06] 나눗셈 | [4수03-14] 들이 |
|---|---|---|---|
| 1 | 가나다 | 잘함 | 매우잘함(추정) |
| 2 | 라마바 | 확인필요 | 노력 요함 |

## 도덕
| 학생 | 2단원: 성실 [4도01-03] | 비고 |
| --- | --- | --- |
| 사아 | 매우 잘함 | 메모 |
"""
    rows = plan.parse_level_tables(md)
    got = {(r["subject"], r["code"], r["student"]): (r["level"], r["inferred"]) for r in rows}
    assert got == {("수학", "4수01-06", "가나다"): ("잘함", False), ("수학", "4수03-14", "가나다"): ("매우잘함", True),
                   ("수학", "4수01-06", "라마바"): ("확인필요", False), ("수학", "4수03-14", "라마바"): ("노력요함", False),
                   ("도덕", "4도01-03", "사아"): ("매우잘함", False)}


def test_level_from_rate_uses_cuts():
    lv = ["매우잘함", "잘함", "노력요함"]
    assert plan.level_from_rate(95, lv) == "매우잘함"
    assert plan.level_from_rate(70, lv) == "잘함"
    assert plan.level_from_rate(69.9, lv) == "노력요함"


def test_decide_priority_manual_then_test_then_estimate():
    ev = {"test_results": {"가나다": {"t1": {"graded": True, "topics": {"A": {"score": 9, "points": 10}, "B": {"score": 0, "points": 10}}}}},
          "records": {"라마바": [{"subject": "수학", "tone": "긍정✅", "text": "나눗셈 잘함", "title": ""}] * 3}}
    item = {"subject": "수학", "levels": ["매우잘함", "잘함", "노력요함"], "evidence": [{"test": "t1", "topics": ["A"]}],
            "manual": {"사아": "잘함"}, "keywords": []}
    assert plan.decide(item, "사아", ev)["kind"] == "교사"
    d = plan.decide(item, "가나다", ev)
    assert (d["level"], d["kind"]) == ("매우잘함", "측정")
    d = plan.decide(item, "라마바", ev)
    assert (d["level"], d["kind"]) == ("매우잘함", "추정")
    assert plan.decide({**item, "manual": {}}, "없는이", {"test_results": {}, "records": {}})["level"] == "확인필요"


def test_classify_cd_file_names():
    c = find_materials.classify
    assert c(r"수학 2학기\…\3-2-5\평가 자료\3-2-5_9차시_수행 평가.hwp") | {} == {
        "subject": "수학", "grade": 3, "semester": 2, "unit": 5, "lesson": 9, "kind": "수행평가", "variant": ""}
    s = c(r"사회\ebook\…\[사회]3-1-2-1주제_과정중심평가.hwp")
    assert (s["subject"], s["semester"], s["unit"], s["lesson"], s["kind"]) == ("사회", 1, 2, 1, "과정중심평가")
    k = c(r"국어 2학기\…\평가자료_지3-2-4_294쪽.hwp")
    assert (k["subject"], k["semester"], k["unit"], k["kind"]) == ("국어", 2, 4, "평가자료")
    d = c(r"초등학교 도덕 3\contents\ch4\data\평가 기준안\도덕3_4_평가 기준안.pdf")
    assert (d["subject"], d["unit"], d["kind"]) == ("도덕", 4, "채점기준")
    u = c(r"수학 2학기\…\3-2-5_12차시_단원 평가(심화).hwp")
    assert (u["kind"], u["variant"]) == ("단원평가", "심화")


def test_hwp_para_text_skips_controls():
    import struct
    raw = struct.pack("<3H", ord("가"), 13, ord("나")) + struct.pack("<8H", 11, 0, 0, 0, 0, 0, 0, 11) + struct.pack("<H", ord("다"))
    assert find_materials._para_text(raw) == "가 나다"


def test_check_text_flags(tmp_path):
    p = tmp_path / "행동특성.md"
    p.write_text("""## 행동특성 및 종합의견
**1. 가나다**
라마바와 함께 학원 숙제를 하였다.

**2. 라마바**
배려심이 깊음(추정).
""", encoding="utf-8")
    roster = [{"no": 1, "name": "가나다"}, {"no": 2, "name": "라마바"}, {"no": 3, "name": "사아"}]
    out = "\n".join(check.check_text(p, "behavior", roster))
    assert "3번" in out and "학생 이름" in out and "사교육" in out and "명사형" in out and "남은 표시" in out


def test_check_school_rules(tmp_path):
    p = tmp_path / "교과평어.md"
    p.write_text("""## 수학
**1. 가나다**
(몇십)÷(몇)을 계산하였음. 문제를 해결함. 설명을 잘함. 친구를 도움

**2. 라마바**
나눗셈의 몫과 나머지를 구하고 TV 속 자료를 그림그래프로 나타냄.
""", encoding="utf-8")
    roster = [{"no": 1, "name": "가나다"}, {"no": 2, "name": "라마바"}]
    out = check.check_text(p, "comments", roster)
    one = [x for x in out if "1번" in x]
    assert any("과거형" in x for x in one) and any("특수문자" in x for x in one)
    assert any("4문장" in x for x in one) and any("마침표" in x for x in one)
    assert not [x for x in out if "2번" in x]          # TV 는 허용, 2번은 문제 없음


def test_ends_nominal():
    assert check.ends_nominal("성실하게 참여함.")
    assert check.ends_nominal("우수한 모습을 보임")
    assert not check.ends_nominal("성실하게 참여하였다.")


def test_text_targets_and_diff_for_creative(tmp_path):
    p = tmp_path / "창체.md"
    p.write_text("""## 창의적 체험활동
### 가. 자율·자치활동 및 동아리활동
**1. 가나다** [확인]
자율 글임.

**2. 라마바**
확인 안 한 글임.
### 나. 진로활동
**1. 가나다** [확인]
진로 글임.
""", encoding="utf-8")
    pending = []
    t = neis_grading.text_targets("creative", p, pending)
    assert t == {("20", "가나다"): "자율 글임.", ("14", "가나다"): "진로 글임."}
    assert [n for _s, n in pending] == [2]          # [확인] 없는 글은 입력 대상에서 빠짐
    rows = [{"_i": 0, "stuFlnm": "가나다(전입학)", "clsNo": 1, "actScCd": "20", "speclActSpablMteCn": "자율 글임."},
            {"_i": 1, "stuFlnm": "가나다", "clsNo": 1, "actScCd": "14", "speclActSpablMteCn": "옛 글"}]
    changes, too_long = neis_grading.diff_grid("creative", rows, t, None)
    assert [(c["i"], c["text"]) for c in changes] == [(1, "진로 글임.")] and not too_long


def test_diff_refuses_too_long_text():
    rows = [{"_i": 0, "stuFlnm": "가나다", "clsNo": 1, "gnrlzOpiCn": ""}]
    changes, too_long = neis_grading.diff_grid("behavior", rows, {("", "가나다"): "가" * 501}, "")
    assert not changes and too_long


def test_when_date_reads_plan_timing():
    from datetime import date
    assert plan.when_date("10월 4주", "2026-2") == date(2026, 10, 22)
    assert plan.when_date("10월1주", "2026-2") == date(2026, 10, 1)
    assert plan.when_date("11월", "2026-2") == date(2026, 11, 1)
    assert plan.when_date("2월 1주", "2026-2") == date(2027, 2, 1)
    assert plan.when_date("", "2026-2") is None


def test_confirm_mark_parsing():
    b = common.parse_blocks("## 국어\n**1. 가나다** [확인]\n글임.\n\n**2. 라마바 [확인]** 옆 글임.\n\n**3. 사아**\n확인 전 글임.\n")
    assert [(x["no"], x["name"], x["confirmed"], x["text"]) for x in b] == [
        (1, "가나다", True, "글임."), (2, "라마바", True, "옆 글임."), (3, "사아", False, "확인 전 글임.")]


def test_parse_test_id_allows_named_unit():
    import collect
    assert collect.parse_test_id("kor-3-2-media-perf")["unit"] == "media"
    assert collect.parse_test_id("math-3-2-5-perf")["unit"] == 5
    assert collect.parse_test_id("test-ping")["grade"] is None


def test_decide_uses_grader_topic_levels():
    lv = ["매우잘함", "잘함", "노력요함"]
    item = {"subject": "국어", "levels": lv, "evidence": [{"test": "kor-3-2-5-perf", "topics": []}], "manual": {}, "keywords": []}
    res = {"graded": True, "topics": {"낱말 분류": {"score": 3, "points": 10, "level": "잘함", "from_results": True}}}
    d = plan.decide(item, "가나다", {"test_results": {"가나다": {"kor-3-2-5-perf": res}}, "records": {}})
    assert (d["level"], d["kind"]) == ("잘함", "측정")           # 점수(30%)보다 채점자가 적은 단계가 우선
    res["topics"]["낱말 분류"]["teacher_set"] = True
    assert plan.decide(item, "가나다", {"test_results": {"가나다": {"kor-3-2-5-perf": res}}, "records": {}})["kind"] == "교사"


def test_neis_previous_prefers_first_nonempty_read(tmp_path, monkeypatch):
    import json
    from collections import defaultdict
    import collect
    monkeypatch.setattr(collect, "work_dir", lambda term, sub: tmp_path)
    (tmp_path / "20261203_100000_read_behavior.json").write_text(json.dumps({"": []}), encoding="utf-8")  # 조회 전 빈 화면
    (tmp_path / "20261203_100100_read_behavior.json").write_text(json.dumps(
        {"": [{"stuFlnm": "가나다(전입학)", "gnrlzOpiCn": "나이스 글"}, {"stuFlnm": "남의반", "gnrlzOpiCn": "x"}]}), encoding="utf-8")
    (tmp_path / "20261220_100000_read_behavior.json").write_text(json.dumps(
        {"": [{"stuFlnm": "가나다", "gnrlzOpiCn": "2학기 넣은 뒤"}]}), encoding="utf-8")
    (tmp_path / "20261203_100200_read_creative.json").write_text(json.dumps(
        {"": [{"stuFlnm": "라마바", "actScCd": "20", "speclActSpablMteCn": "자율"}, {"stuFlnm": "라마바", "actScCd": "15", "speclActSpablMteCn": "방과후"}]}),
        encoding="utf-8")
    prev = defaultdict(dict, {"가나다": {"행동특성": "파일 글"}})
    used = collect.neis_previous("2026-2", ROSTER, prev)
    assert prev["가나다"]["행동특성"] == "나이스 글"                 # 파일보다 나이스, 가장 먼저 읽은 것(빈 것 빼고)
    assert prev["라마바"] == {"창체_자율동아리": "자율"}             # 모르는 영역(15)은 넣지 않음
    assert "남의반" not in prev and len(used) == 2

def test_prep_marks_from_files(tmp_path):
    keys = ("hours", "items", "read", "att", "att_close")
    pick = lambda d: {k: d[k] for k in keys}
    assert pick(plan.prep_marks(tmp_path)) == dict.fromkeys(keys, " ")
    assert plan.prep_marks(tmp_path)["att_seen"] is False
    (tmp_path / "나이스_평가항목.json").write_text("{}", encoding="utf-8")
    (tmp_path / "나이스_백업").mkdir()
    for k in ("comments", "behavior", "creative"):
        (tmp_path / "나이스_백업" / f"20261203_1_read_{k}.json").write_text("{}", encoding="utf-8")
    (tmp_path / "학교_일정.md").write_text("- [ ] 무엇\n- [x] 2학기 학급시간표 시수 편차 0 — 확인\n", encoding="utf-8")
    (tmp_path / "출결_대조.md").write_text("| 2000.08 | 5 | 5 | ✅ | 1 |\n| 2000.09 | 20 | 0 | ❌ | 0 |\n\n- **넣을 날: 3일**\n", encoding="utf-8")
    m = plan.prep_marks(tmp_path)
    assert pick(m) == {"hours": "x", "items": "x", "read": "x", "att": " ", "att_close": " "} and m["att_seen"]
    (tmp_path / "출결_대조.md").write_text("| 2000.08 | 5 | 5 | ✅ | 1 |\n| 2999.09 | 20 | 0 | ❌ | 0 |\n\n- **넣을 날: 0일**\n", encoding="utf-8")
    assert pick(plan.prep_marks(tmp_path))["att"] == "x" and plan.prep_marks(tmp_path)["att_close"] == "x"


def test_attendance_compare():
    # 2026-11: 1일·8일 일요일, 7일 토요휴업(2), 2일 개학식 같은 수업 행사(0)
    months = {(2026, 11): {"ev": [["07", "2"], ["02", "0"]], "fin": {},
                           "mon": [{"no": "1", "d": {"3": "♡"}}, {"no": "2", "d": {"4": "♥"}}, {"no": "3", "d": {"9": "△"}}]}}
    reqs = [
        {"form": "결석신고서", "no": 1, "type": "질병결석", "begin": "20261102", "end": "20261103", "atrz": "완결", "proc": "접수", "whole_day": True},
        {"form": "교외체험학습", "no": 2, "type": "가족동반여행", "begin": "20261104", "end": "20261109", "atrz": "완결", "proc": "접수", "whole_day": True},
        {"form": "결석신고서", "no": 3, "type": "질병결석", "begin": "20261110", "end": "20261110", "atrz": "상신(진행)", "proc": "접수", "whole_day": True},
    ]
    rows, todo, extra = neis_grading.att_compare(months, reqs, "20261105", include_pending=False)
    assert [(t["no"], t["date"], t["code"]) for t in todo] == [(1, "2026-11-02", "01"), (2, "2026-11-05", "04")]  # 1번 3일은 이미 ♡
    st = {r["no"]: r["state"] for r in rows}
    assert "11/4 다른 표시 ♥" in st[2] and "11/6 아직(오늘 뒤)" in st[2] and not any("11/7" in s or "11/8" in s for s in st[2])
    assert st[3] == ["11/10 아직(오늘 뒤)"]
    assert extra == [(3, "2026-11-09", "△")]  # 신청서 없는 표시
    _, todo2, _ = neis_grading.att_compare(months, reqs, "20261130", include_pending=True)
    assert (3, "2026-11-10") in {(t["no"], t["date"]) for t in todo2}

def test_creative_targets_keep_line_breaks(tmp_path):
    p = tmp_path / "창체.md"
    p.write_text("### 가. 자율·자치활동 및 동아리활동\n**1. 가나다** [확인]\n자율 글임.\n(독서동아리(3-2)) 동아리 글임.\n", encoding="utf-8")
    assert neis_grading.text_targets("creative", p) == {("20", "가나다"): "자율 글임.\n(독서동아리(3-2)) 동아리 글임."}
    q = tmp_path / "행동특성.md"
    q.write_text("## 행동특성 및 종합의견\n**1. 가나다** [확인]\n줄을 나눠\n쓴 글임.\n", encoding="utf-8")
    assert neis_grading.text_targets("behavior", q) == {("", "가나다"): "줄을 나눠 쓴 글임."}   # 행발·평어는 그대로 합침

def test_sentences_ignore_dots_inside_dates():
    t = "2학기 학급 학생회 회장(2026.08.25.-2027.02.28.)으로서 안내함. 둘째 문장임.\n(동아리) 셋째임."
    sents = [s.strip() for s in check._SENT.findall(t) if s.strip()]
    assert len(sents) == 3 and all(check.ends_nominal(s) for s in sents)

def test_item_cuts_override_default():
    lv = ["매우잘함", "잘함", "노력요함"]
    res = {"graded": True, "topics": {"t": {"score": 62, "points": 100}}}
    ev = {"test_results": {"가나다": {"math-3-2-2-basic1": res}}, "records": {}}
    item = {"subject": "수학", "levels": lv, "evidence": [{"test": "math-3-2-2-basic1", "topics": []}], "manual": {}, "keywords": []}
    assert plan.decide(item, "가나다", ev)["level"] == "노력요함"        # 기본 90·70
    item["cuts"] = [85, 60]
    d = plan.decide(item, "가나다", ev)
    assert d["level"] == "잘함" and "경계 [85, 60]" in d["basis"]


def _rec(text, shared=False, tone="관찰필요"):
    return {"date": "2026-10-01", "subject": "", "field": "생활", "tone": tone, "text": text, "title": "", "shared": shared}


def test_dossier_keeps_shared_records_apart():
    """ISSUE-005: 여러 학생 기록은 이 학생의 긍정도 집계·과목 묶음에 섞지 않고 따로 경고와 함께 둔다."""
    import collect
    ev = {"test_results": {}, "tests": {}, "observations": {}, "previous": {},
          "records": {"가나다": [_rec("혼자 적힌 일", tone="긍정"), _rec("둘이 적힌 일", shared=True)]},
          "records_before": {"가나다": [_rec("1학기 함께 적힌 일", shared=True)]}}
    md = collect.dossier("2026-2", {"name": "가나다", "no": 1}, ev)
    own, together = md.split("### 여러 학생이 함께 나오는 기록 (1건)")
    assert "(2건, 그중 여러 학생 함께 1건)" in own and "긍정 1)" in own and "관찰필요" not in own.split("### (과목 없음·생활)")[1].splitlines()[0]
    assert "혼자 적힌 일" in own and "둘이 적힌 일" not in own
    assert "누구의 행동인지" in together and "둘이 적힌 일" in together
    assert "1학기 함께 적힌 일 (여러 학생 함께 — 누구의 행동인지 확인)" in together


def _guide_tree(tmp_path):
    for rel in ("사회 3-2/지도서 1단원.pdf", "사회 3-2/auto_split/x.pdf", "사회 3-2/메모.txt", "사회 3-1/지도서.pdf",
                "수학 3-2/지도서.pdf"):
        p = tmp_path / "지도서" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    return tmp_path / "지도서"


def test_find_guides_filters_by_subject_and_semester(tmp_path):
    root = _guide_tree(tmp_path)
    got = find_materials.find_guides(root, "사회", 2)
    assert [pathlib.Path(g).relative_to(root).as_posix() for g in got] == ["사회 3-2/지도서 1단원.pdf"]
    assert len(find_materials.find_guides(root, "사회")) == 2
    assert find_materials.find_guides(tmp_path / "없음", "사회") == []


def test_find_command_shows_guides_even_without_cd_folder(tmp_path, monkeypatch, capsys):
    root = _guide_tree(tmp_path)
    monkeypatch.setattr(find_materials, "index_path", lambda: tmp_path / "cd_index.json")
    argv = ["find_materials.py", "find", "--root", str(tmp_path / "cd없음"), "--guide-root", str(root),
            "--subject", "사회", "--sem", "2", "--unit", "1"]
    monkeypatch.setattr(sys, "argv", argv)
    find_materials.main()
    out = capsys.readouterr().out
    assert "지도서 1단원.pdf" in out and "단원·차시로는 거르지 않음" in out and "CD 폴더가 없습니다" in out



def test_shared_records_do_not_drive_estimate():
    """ISSUE-005: 목격·피해 학생일 수 있는 여러 학생 기록만으로 '노력요함(추정)' 이 되면 안 된다."""
    item = {"subject": "수학", "levels": ["매우잘함", "잘함", "노력요함"]}
    rec = dict(_rec("둘이 적힌 일", shared=True), subject="수학")
    d = plan.decide(item, "가나다", {"test_results": {}, "records": {"가나다": [rec, rec]}})
    assert d["level"] == "확인필요" and "여러 학생 함께 2건은 뺌" in d["basis"]
    good = dict(_rec("혼자 적힌 일", tone="긍정"), subject="수학")
    d = plan.decide(item, "가나다", {"test_results": {}, "records": {"가나다": [good, good, rec, rec]}})
    assert d["level"] == "매우잘함" and d["kind"] == "추정" and "긍정 2·관찰필요 0" in d["basis"]


def test_brief_and_review_sheet_warn_on_shared_records(tmp_path, monkeypatch):
    rec = dict(_rec("둘이 적힌 일", shared=True), subject="수학")
    solo = dict(_rec("혼자 적힌 일"), subject="수학")
    common.write_json(tmp_path / "평가계획.json", {"items": [{"subject": "수학", "code": "c1", "standard": "[c1] 기준"}]})
    common.write_json(tmp_path / "evidence.json", {"roster": [{"no": 1, "name": "가나다"}], "test_results": {}, "tests": {},
                                                   "observations": {}, "records": {"가나다": [rec, solo]}})
    monkeypatch.setattr(plan, "work_dir", lambda term: tmp_path)
    monkeypatch.setattr(check, "work_dir", lambda term: tmp_path)
    plan.cmd_brief(argparse.Namespace(subjects=None), "2026-2")
    draft = tmp_path / "교과평어.md"
    draft.write_text("## 수학\n\n**1. 가나다**\n덧셈을 잘함.\n", encoding="utf-8")
    sheet = check.review_sheet(draft, "comments", "2026-2", [{"no": 1, "name": "가나다"}])
    for md in (tmp_path / "평어자료" / "수학.md", sheet):
        lines = md.read_text(encoding="utf-8").splitlines()
        assert "누구의 행동인지" in next(x for x in lines if "둘이 적힌 일" in x)
        assert "누구의 행동인지" not in next(x for x in lines if "혼자 적힌 일" in x)


def _bulk(first, second, now):
    return {"stdntCd": "1", "sbjtNm": "국어", "sbjtCd": "01", "gnrlzOpiCn1": first, "gnrlzOpiCn2": second, "gnrlzOpiCn": now}


def test_bulk_plan_space_is_default_and_never_appends_twice():
    rows = [_bulk("가함.", "나함.", "가함."), _bulk("가함.", "나함.", "가함. 나함."), _bulk("가함.", "", "가함."), _bulk("", "나함.", "")]
    got = neis_grading.bulk_plan(rows)
    assert got["want"] == {0: "가함. 나함.", 1: "가함. 나함.", 2: "가함.", 3: "나함."}
    assert (got["add"], got["merged"], got["rebreak"]) == ([0, 3], [1], [])


def test_bulk_plan_newline_adds_and_rebreaks():
    rows = [_bulk("가함.", "나함.", "가함."), _bulk("가함.", "나함.", "가함. 나함."), _bulk("가함.", "나함.", "가함.\r\n나함."),
            _bulk("가함.", "", "가함."), _bulk("", "나함.", "")]
    got = neis_grading.bulk_plan(rows, newline=True)
    assert got["want"] == {0: "가함.\n나함.", 1: "가함.\n나함.", 2: "가함.\n나함.", 3: "가함.", 4: "나함."}
    assert (got["add"], got["rebreak"], got["odd"], got["twice"]) == ([0, 4], [1], [], [])
    # 저장한 뒤 다시 돌리면 고칠 줄이 없다
    again = neis_grading.bulk_plan([{**r, "gnrlzOpiCn": got["want"][i]} for i, r in enumerate(rows)], newline=True)
    assert again["add"] == again["rebreak"] == []


def test_bulk_plan_leaves_doubled_and_edited_rows_alone():
    rows = [_bulk("가함.", "나함.", "가함. 나함. 나함."), _bulk("가함.", "나함.", "고친 글. 나함.")]
    got = neis_grading.bulk_plan(rows, newline=True)
    assert got["want"] == {0: "가함. 나함. 나함.", 1: "고친 글. 나함."}
    assert (got["twice"], got["odd"], got["add"], got["rebreak"]) == ([0], [1], [], [])


def test_few_records_do_not_count_shared_records_as_own_evidence():
    """ISSUE-005: 여러 학생이 함께 적힌 기록은 이 학생의 근거 건수에 넣지 않고 따로 보여 준다(수집_요약·화면 번호 목록이 같은 기준)."""
    import collect
    roster = [{"no": 1, "name": "가나다"}, {"no": 2, "name": "라마바"}, {"no": 3, "name": "사아자"}]
    records = {"가나다": [_rec("혼자1"), _rec("혼자2")] + [_rec(f"함께{i}", shared=True) for i in range(4)],   # 6건이지만 혼자 적힌 건 2건
               "라마바": [_rec(f"혼자{i}") for i in range(5)],                                            # 5건 모두 혼자 → 충분
               "사아자": []}
    assert collect.few_records(roster, records) == [(1, 2, 4), (3, 0, 0)]
    assert collect.few_label(1, 2, 4) == "1번(2건, 여러 학생 함께 4건 별도)" and collect.few_label(3, 0, 0) == "3번(0건)"
    ev = {"range": ["2026-08-01", "2026-12-20"], "records": records, "test_results": {}, "tests": {}, "units": {}, "previous": {}}
    md = collect.summary("2026-2", ev, roster, 0, 0)
    line = [x for x in md.splitlines() if x.startswith("- 기록이 적은 학생")][0]
    assert "1번(2건, 여러 학생 함께 4건 별도), 3번(0건)" in line and "2번" not in line
    assert "여러 학생이 함께 나오는 기록은 이 학생의 근거로 세지 않음" in line


def test_record_with_a_name_outside_roster_counts_as_shared():
    """ISSUE-005: 명단에 없는 이름(전출생 등)과 함께 적힌 기록도 여러 학생 기록 — 번호·'학생' 토막은 이름으로 안 본다."""
    import collect
    roster = ["가나다", "라마바"]
    cells = {"전출": "가나다, 차카타", "목록": ["가나다", "차카타"], "번호": "1번 가나다", "띄어쓴번호": "1 번 가나다",
             "호칭": "가나다 학생", "반복": "가나다, 가나다", "혼자": "가나다"}

    class Sb:
        def get(self, table, columns):
            return [{"날짜": "2026-10-01", collect.NAME_COL: who, "내용": key} for key, who in cells.items()]

    term, _, unmatched = collect.collect_records(Sb(), roster, "2026-08-01", "2026-12-31", "2026-03-01")
    assert unmatched == 0 and set(term) == {"가나다"}
    assert {r["text"] for r in term["가나다"] if r["shared"]} == {"전출", "목록"}


def _fake_neis_chrome(monkeypatch, tmp_path, pages, link=None, loads=True):
    """open_own_tab 시험용 가짜 9222 Chrome. 만든 탭 주소와 닫은 탭을 돌려준다."""
    import common as c
    made, closed, tabs = [], [], list(pages)

    class FakeTab:
        def __init__(self, target, probe=None):
            self.id = target["id"]

        def js(self, body, timeout_ms=0):
            return link if "menuBtn" in body else loads

        def close(self):
            pass

    def browser_cmd(method, params):
        if method == "Target.createTarget":
            made.append(params["url"])
            tabs.append({"type": "page", "id": "new-tab", "url": params["url"]})
            return {"targetId": "new-tab"}
        closed.append(params["targetId"])
        return {}

    monkeypatch.setattr(c, "data_dir", lambda skill: tmp_path)
    monkeypatch.setattr(neis_grading, "targets", lambda: list(tabs))
    monkeypatch.setattr(neis_grading, "Tab", FakeTab)
    monkeypatch.setattr(neis_grading, "browser_cmd", browser_cmd)
    monkeypatch.setattr(neis_grading.time, "sleep", lambda s: None)
    return made, closed


PORTAL = {"type": "page", "id": "portal", "url": "https://gbe.eduptl.kr/bpm_lgn_lg00_001.do"}
ASSIGN = {"type": "page", "id": "assign", "url": "https://assign-gbe.neis.go.kr/jsp/main.jsp"}


def test_open_own_tab_uses_portal_link_first(monkeypatch, tmp_path):
    made, closed = _fake_neis_chrome(monkeypatch, tmp_path, [PORTAL], link="https://gbe.neis.go.kr/cmc_fcm_sso")
    assert neis_grading.open_own_tab().id == "new-tab"
    assert made == ["https://gbe.neis.go.kr/cmc_fcm_sso"] and closed == []


def test_open_own_tab_opens_neis_address_when_portal_has_no_link(monkeypatch, tmp_path):
    made, closed = _fake_neis_chrome(monkeypatch, tmp_path, [PORTAL])
    assert neis_grading.open_own_tab().id == "new-tab"
    assert made == [neis_grading.NEIS_DIRECT] and closed == []
    assert (tmp_path / neis_grading.TAB_FILE).read_text() == "new-tab"


def test_open_own_tab_does_not_borrow_assign_neis_address(monkeypatch, tmp_path):
    made, _ = _fake_neis_chrome(monkeypatch, tmp_path, [PORTAL, ASSIGN])
    neis_grading.open_own_tab()
    assert made == [neis_grading.NEIS_DIRECT]


def test_open_own_tab_without_portal_or_neis_tab_opens_nothing(monkeypatch, tmp_path):
    made, _ = _fake_neis_chrome(monkeypatch, tmp_path, [ASSIGN])
    with pytest.raises(SystemExit, match="업무포털 첫 화면의 나이스 링크도"):
        neis_grading.open_own_tab()
    assert made == []


def test_open_own_tab_closes_direct_tab_that_never_loads(monkeypatch, tmp_path):
    _, closed = _fake_neis_chrome(monkeypatch, tmp_path, [PORTAL], loads=False)
    with pytest.raises(SystemExit, match="나이스가 열리지 않았습니다"):
        neis_grading.open_own_tab()
    assert closed == ["new-tab"]
    assert not (tmp_path / neis_grading.TAB_FILE).exists()


def test_own_tab_id_ignores_saved_assign_tab(monkeypatch, tmp_path):
    _fake_neis_chrome(monkeypatch, tmp_path, [ASSIGN])
    (tmp_path / neis_grading.TAB_FILE).write_text("assign")
    assert neis_grading.own_tab_id() is None
