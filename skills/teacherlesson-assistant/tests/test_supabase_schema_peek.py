"""supabase_schema_peek — 구조 설명에서 표·열 '이름'만 다룬다. 가짜 구조 설명만 쓴다(접속·학생 정보 없음)."""
import contextlib
import io
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import supabase_schema_peek as sp

SPEC = {"definitions": {
    "students": {"properties": {"id": {}, "class_no": {}, "number": {}, "name": {}}},
    "lesson_slots": {"properties": {"id": {}, "slot_date": {}}},
    "반_명단": {"properties": {"번호": {}, "이름": {}}},
}}


def test_extract_tables_returns_only_names():
    t = sp.extract_tables(SPEC)
    assert t["students"] == ["class_no", "id", "name", "number"]
    assert sorted(t) == ["lesson_slots", "students", "반_명단"]


def test_extract_tables_also_reads_openapi3_shape():
    spec = {"components": {"schemas": {"x": {"properties": {"a": {}}}}}}
    assert sp.extract_tables(spec) == {"x": ["a"]}


def test_pick_tables_by_table_or_column_words():
    t = sp.extract_tables(SPEC)
    assert sorted(sp.pick_tables(t)) == ["students", "반_명단"]            # 진도 표는 빠진다
    assert list(sp.pick_tables(t, ("slot_date",))) == ["lesson_slots"]    # 열 이름으로도 찾음
    assert sp.pick_tables(t, ("없는낱말",)) == {}


def test_column_hints():
    h = sp.column_hints(["id", "class", "number", "name", "note", "username2"])
    assert h["이름 같은 열"] == ["name"] and h["번호 같은 열"] == ["number"] and h["반·학년 같은 열"] == ["class"]
    assert sp.column_hints(["class_no", "student_name"])["번호 같은 열"] == ["class_no"]   # 낱말 단위로 맞춤
    assert sp.column_hints(["번호", "이름"])["이름 같은 열"] == ["이름"]


def run_main(spec, *argv):
    out = io.StringIO()
    with patch.object(sp, "fetch_spec", return_value=spec), contextlib.redirect_stdout(out):
        sp.main(list(argv))
    return out.getvalue()


def test_main_prints_names_only_and_notice():
    text = run_main(SPEC)
    assert "■ students" in text and "이름 같은 열: name" in text
    assert "lesson_slots" not in text
    assert "행 데이터는 읽지 않았어요" in text


def test_main_all_and_find_and_empty():
    assert "lesson_slots" in run_main(SPEC, "--all")
    assert "■ lesson_slots" in run_main(SPEC, "--find", "slot")
    assert "표가 없어요" in run_main({"definitions": {}})


def test_fetch_spec_refuses_without_settings(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    with patch("skill_env.load_env", return_value=None):
        try:
            sp.fetch_spec()
        except SystemExit as e:
            assert "SUPABASE_URL" in str(e)
        else:
            raise AssertionError("설정이 없으면 멈춰야 한다")


def test_no_row_data_endpoint_is_ever_requested():
    """구조 설명(/rest/v1/) 한 곳만 요청하고 어떤 표도 직접 조회하지 않는다."""
    import requests
    calls = []

    class R:
        ok = True
        def json(self): return SPEC

    with patch.object(requests, "get", side_effect=lambda u, **k: calls.append(u) or R()), \
            patch.dict("os.environ", {"SUPABASE_URL": "https://example.invalid", "SUPABASE_SERVICE_ROLE_KEY": "fake"}), \
            patch("skill_env.load_env", return_value=None):
        sp.fetch_spec()
    assert calls == ["https://example.invalid/rest/v1/"]
