"""② 교시의 과목 바꾸기·두 교시 맞바꾸기·미리보기·백업·되돌리기 시험.

진짜 Supabase·진짜 OneDrive 폴더에는 절대 쓰지 않는다(모두 tmp_path + 메모리 표).
핵심 불변식: 어떤 변경을 하든 **모든 과목의 예정(planned) 차시의 수와 순서가 그대로**다.
"""
import copy
import http.client
import json
import pathlib
import sys
import threading
from datetime import date
from http.server import ThreadingHTTPServer

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import assistant_server as app  # noqa: E402
import supabase_schedule as sm  # noqa: E402
import timetable as tt  # noqa: E402

SUBJECTS = [
    {"id": "sub-s", "name": "사회", "sort_order": 1},
    {"id": "sub-m", "name": "음악", "sort_order": 2},
    {"id": "sub-k", "name": "국어", "sort_order": 3},
]
LESSONS = [
    {"id": "s1", "legacy_lesson_id": "soc-1", "subject_id": "sub-s", "lesson_number": 1, "title": "통신수단의 변화", "sort_order": 1},
    {"id": "s2", "legacy_lesson_id": "soc-2", "subject_id": "sub-s", "lesson_number": 2, "title": "통신수단을 올바르게", "sort_order": 2},
    {"id": "s3", "legacy_lesson_id": "soc-3", "subject_id": "sub-s", "lesson_number": 3, "title": "생각을 펼쳐요", "sort_order": 3},
    {"id": "m1", "legacy_lesson_id": "mus-1", "subject_id": "sub-m", "lesson_number": 1, "title": "함께 연주하는 겨울 노래", "sort_order": 1},
    {"id": "m2", "legacy_lesson_id": "mus-2", "subject_id": "sub-m", "lesson_number": 2, "title": "리듬 합주", "sort_order": 2},
    {"id": "k1", "legacy_lesson_id": "kor-1", "subject_id": "sub-k", "lesson_number": 1, "title": "글 고쳐 쓰기", "sort_order": 1},
    {"id": "k2", "legacy_lesson_id": "kor-2", "subject_id": "sub-k", "lesson_number": 2, "title": "발표하기", "sort_order": 2},
]


def _slot(sid, day, period, lid, status="planned"):
    return {"id": sid, "lesson_id": lid, "slot_date": day, "slot_period": period,
            "slot_order": 1, "status": status, "source": "", "memo": ""}


def _base_slots():
    return [
        _slot("sl-k1", "2026-12-28", 1, "k1"),
        _slot("sl-k2", "2026-12-28", 2, "k2"),
        _slot("sl-s1", "2026-12-29", 4, "s1"),
        _slot("sl-s2", "2026-12-29", 5, "s2"),
        _slot("sl-s3", "2026-12-30", 3, "s3"),
        _slot("sl-m1", "2026-12-30", 5, "m1"),
        _slot("sl-m2", "2026-12-31", 4, "m2"),
    ]


class MemoryDB:
    SLOTS = sm.SLOTS
    LESSONS = sm.LESSONS
    SUBJECTS = sm.SUBJECTS

    def __init__(self, slots=None, fail_patch_at=None):
        self.slots = copy.deepcopy(slots if slots is not None else _base_slots())
        self.lessons = {l["id"]: dict(l) for l in LESSONS}
        self.subjects = {s["id"]: dict(s) for s in SUBJECTS}
        self.fail_patch_at = fail_patch_at
        self.patch_count = 0
        self.writes = 0

    def _slots_joined(self):
        out = []
        for s in self.slots:
            row = dict(s)
            lesson = self.lessons.get(s["lesson_id"])
            if lesson:
                sub = self.subjects[lesson["subject_id"]]
                row["lesson"] = {**lesson, "subject": {"id": sub["id"], "name": sub["name"]}}
            else:
                row["lesson"] = None
            out.append(row)
        return sorted(out, key=sm._slot_key)

    def _get(self, table, **params):
        def eq(name):
            v = params.get(name)
            return None if v is None else v.removeprefix("eq.")
        if table == self.SUBJECTS:
            rows = list(self.subjects.values())
            if eq("id"):
                rows = [r for r in rows if r["id"] == eq("id")]
            if eq("name"):
                rows = [r for r in rows if r["name"] == eq("name")]
            return sorted(rows, key=lambda r: r.get("sort_order", 0))
        if table == self.LESSONS:
            rows = list(self.lessons.values())
            if eq("subject_id"):
                rows = [r for r in rows if r["subject_id"] == eq("subject_id")]
            if eq("legacy_lesson_id"):
                rows = [r for r in rows if r["legacy_lesson_id"] == eq("legacy_lesson_id")]
            return sorted(rows, key=lambda r: r.get("sort_order", 0))
        if table == self.SLOTS:
            return list(self.slots)
        raise AssertionError(table)

    def _patch(self, table, row_id, values):
        self.patch_count += 1
        if self.fail_patch_at and self.patch_count == self.fail_patch_at:
            raise RuntimeError("네트워크 끊김")
        row = next(r for r in self.slots if r["id"] == row_id)
        row.update(values)
        self.writes += 1
        return [row]

    def _post(self, table, values):
        row = dict(values)
        row.setdefault("id", f"new-{len(self.slots) + 1}")
        self.slots.append(row)
        self.writes += 1
        return [row]

    def planned_signature(self):
        """과목별 예정(planned) 차시의 수와 순서(진도표 sort_order 기준) — 절대 바뀌면 안 되는 불변식."""
        by_sub = {}
        for row in self._slots_joined():
            if row["status"] == "planned" and row.get("lesson"):
                name = row["lesson"]["subject"]["name"]
                by_sub.setdefault(name, []).append(row["lesson_id"])
        return {k: sorted(v, key=lambda lid: self.lessons[lid]["sort_order"]) for k, v in by_sub.items()}

    def snapshot(self):
        return copy.deepcopy(self.slots)

    def plan_subject_replace(self, slots, body):
        return sm.plan_subject_replace(slots, body)

    def plan_period_swap(self, *args, **kwargs):
        return sm.plan_period_swap(*args, **kwargs)

    def apply_slot_plan(self, slot_ops, new_slots=None):
        return sm.apply_slot_plan(slot_ops, new_slots)

    def undo_slot_plan(self, slot_ops, added_slot_ids=None, **kwargs):
        return sm.undo_slot_plan(slot_ops, added_slot_ids, **kwargs)


@pytest.fixture
def env(tmp_path, monkeypatch):
    db = MemoryDB()
    monkeypatch.setattr(sm, "_get", db._get)
    monkeypatch.setattr(sm, "_patch", db._patch)
    monkeypatch.setattr(sm, "_post", db._post)
    monkeypatch.setattr(sm, "_slots_joined", db._slots_joined)
    monkeypatch.setattr(sm, "_today", lambda: date(2026, 12, 28))  # 가짜 진도의 첫날 — 실제 날짜와 상관없이 같은 결과
    changes_path = tmp_path / "timetable" / "changes.json"
    backup_dir = tmp_path / "schedule_backups"
    neis_path = tmp_path / "neis_week.json"
    plan_dir = tmp_path / "replan"
    plan_dir.mkdir()
    neis_path.write_text(json.dumps({
        "updatedAt": "2026-12-17T05:20:26.646Z",
        "records": [
            {"date": "2026-12-29", "period": "1", "subject": "체육", "content": "줄넘기"},
            {"date": "2026-12-29", "period": "4", "subject": "사회", "content": "통신"},
            {"date": "2026-12-28", "period": "3", "subject": "자율·자치활동", "content": "안전"},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    return db, {"changes_path": changes_path, "backup_folder": backup_dir,
                "neis_path": neis_path, "plan_folder": plan_dir, "use_default_sources": False}


def test_replace_db_subject_with_no_lesson_subject_and_undo(env):
    """12/29(화) 4교시 사회 → 체육: 사회 차시 수·순서 그대로 밀리고, 화면에는 체육이 보이며, 되돌리면 원상복구."""
    db, paths = env
    before_sig = db.planned_signature()
    before_slots = db.snapshot()
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육", "slot_id": "sl-s1", "new_title": "피구"}

    # 미리보기는 아무것도 쓰지 않는다
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    assert pv["status"] == "success" and db.writes == 0 and not paths["changes_path"].exists()
    assert "12/29(화) 4교시 사회 → 체육" in pv["summary"]
    assert "12/29(화) 5교시" in pv["summary"]

    # 적용
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "success" and res["backup_id"].startswith("before_timetable_")
    assert db.planned_signature() == before_sig
    assert db.slots[2]["slot_date"] == "2026-12-29" and db.slots[2]["slot_period"] == 5   # s1
    assert db.slots[3]["slot_date"] == "2026-12-30" and db.slots[3]["slot_period"] == 3   # s2
    assert db.slots[4]["slot_date"] is None and db.slots[4]["status"] == "planned"        # s3

    # timetable.fill_range 로 보면 12/29 4교시는 체육으로 나온다
    db_by_day = {"2026-12-29": [{"period": 5, "subject": "사회", "title": "통신수단의 변화", "record_key": "soc-1"}]}
    filled, _ = tt.fill_range(date(2026, 12, 29), date(2026, 12, 29), db_by_day,
                              changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                              plan_folder=paths["plan_folder"], use_default_sources=False)
    by_p = {r["period"]: r for r in filled["2026-12-29"]}
    assert by_p[4]["subject"] == "체육" and by_p[4]["from"] == "변경" and by_p[4]["title"] == "피구"
    assert by_p[5]["subject"] == "사회"

    # 되돌리기
    undo = tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert undo["status"] == "success"
    assert db.slots == before_slots
    assert tt.load_changes(paths["changes_path"]) == []


def test_replace_db_with_db_auto_picks_first_and_never_auto_completes_earlier(env):
    """과목 하나만 골라도 아직 안 한 첫 차시가 자동 선택되고, 앞 미완료 차시는 완료로 안 바뀐다."""
    db, paths = env
    before_sig = db.planned_signature()
    # 음악 m2 를 먼저 골라도 m1 이 완료로 바뀌면 안 됨
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "음악", "target_record_key": "mus-2", "slot_id": "sl-s1"}
    pv0 = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                            plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv0["plan_hash"]}, db, **paths)
    assert res["status"] == "success"
    assert db.planned_signature() == before_sig
    m1 = next(s for s in db.slots if s["id"] == "sl-m1")
    assert m1["status"] == "planned"   # 저절로 완료되지 않음!

    # 되돌린 뒤 차시 지정 없이 과목('음악')만 골라 본다 → m1 자동 선택
    tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    pv = tt.preview_change({"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
                            "subject": "사회", "new_subject": "음악"}, db,
                           changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    assert pv["selected_lesson"]["record_key"] == "mus-1"


def test_replace_plan_or_neis_cell_with_db_subject(env):
    """차시 없는 칸(12/28 3교시 자율)을 진도표 과목(음악)으로 바꾸고 되돌리기."""
    db, paths = env
    before_sig = db.planned_signature()
    before_slots = db.snapshot()
    body = {"mode": "replace", "target_date": "2026-12-28", "target_period": 3,
            "subject": "자율", "new_subject": "음악"}
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "success"
    assert db.planned_signature() == before_sig
    m1 = next(s for s in db.slots if s["id"] == "sl-m1")
    m2 = next(s for s in db.slots if s["id"] == "sl-m2")
    assert (m1["slot_date"], m1["slot_period"]) == ("2026-12-28", 3)
    assert (m2["slot_date"], m2["slot_period"]) == ("2026-12-30", 5)   # m1 빈자리로 당겨 옴
    tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert db.slots == before_slots


def test_replace_with_lesson_without_slot_and_undo(env):
    """행 없는 차시(m3)를 배정하고 되돌리면 날짜 없음으로 비워진다."""
    db, paths = env
    db.lessons["m3"] = {"id": "m3", "legacy_lesson_id": "mus-3", "subject_id": "sub-m",
                        "lesson_number": 3, "title": "새 차시", "sort_order": 3}
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "음악", "target_record_key": "mus-3"}
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "success"
    created = next(s for s in db.slots if s["lesson_id"] == "m3")
    assert (created["slot_date"], created["slot_period"]) == ("2026-12-29", 4)
    tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert (created["slot_date"], created["slot_period"]) == (None, None)


def test_swap_db_with_db_and_undo(env):
    db, paths = env
    before_sig = db.planned_signature()
    before_slots = db.snapshot()
    body = {"mode": "swap", "date_a": "2026-12-29", "period_a": 4, "date_b": "2026-12-30", "period_b": 5}
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "success"
    assert "12/29(화) 4교시 사회 ↔ 12/30(수) 5교시 음악" in res["summary"]
    assert db.planned_signature() == before_sig
    s1 = next(s for s in db.slots if s["id"] == "sl-s1")
    s2 = next(s for s in db.slots if s["id"] == "sl-s2")
    s3 = next(s for s in db.slots if s["id"] == "sl-s3")
    m1 = next(s for s in db.slots if s["id"] == "sl-m1")
    # 자리만 맞바꾼 뒤 사회는 원래 차시 순서(s1 → s2 → s3)를 유지한다
    assert (s1["slot_date"], s1["slot_period"]) == ("2026-12-29", 5)
    assert (s2["slot_date"], s2["slot_period"]) == ("2026-12-30", 3)
    assert (s3["slot_date"], s3["slot_period"]) == ("2026-12-30", 5)
    assert (m1["slot_date"], m1["slot_period"]) == ("2026-12-29", 4)
    tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert db.slots == before_slots


def test_swap_db_with_neis_cell_and_undo(env):
    db, paths = env
    before_sig = db.planned_signature()
    before_slots = db.snapshot()
    body = {"mode": "swap", "date_a": "2026-12-29", "period_a": 4, "date_b": "2026-12-29", "period_b": 1}
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "success"
    assert db.planned_signature() == before_sig
    s1 = next(s for s in db.slots if s["id"] == "sl-s1")
    assert (s1["slot_date"], s1["slot_period"]) == ("2026-12-29", 1)
    assert any(c["date"] == "2026-12-29" and c["period"] == 4 and c["subject"] == "체육"
               for c in tt.load_changes(paths["changes_path"]))
    tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert db.slots == before_slots
    assert tt.load_changes(paths["changes_path"]) == []


def test_swap_rejects_different_week_and_same_period(env):
    db, paths = env
    res_week = tt.preview_change({"mode": "swap", "date_a": "2026-12-29", "period_a": 4,
                                  "date_b": "2027-01-05", "period_b": 4}, db,
                                 changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                                 plan_folder=paths["plan_folder"], use_default_sources=False)
    assert res_week["status"] == "error" and "같은 주" in res_week["message"]
    res_same = tt.preview_change({"mode": "swap", "date_a": "2026-12-29", "period_a": 4,
                                  "date_b": "2026-12-29", "period_b": 4}, db,
                                 changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                                 plan_folder=paths["plan_folder"], use_default_sources=False)
    assert res_same["status"] == "error"


def test_mid_patch_failure_rolls_back_all_slots(env):
    db, paths = env
    before_slots = db.snapshot()
    db.fail_patch_at = 2
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육"}
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "error" and "backup_id" in res
    assert "원래대로 되돌렸어요" in res["message"]
    assert db.slots == before_slots
    assert not paths["changes_path"].exists()


def test_changes_write_failure_rolls_back_db_slots(env, monkeypatch):
    db, paths = env
    before_slots = db.snapshot()

    def boom(*a, **kw):
        raise OSError("디스크 가득")

    monkeypatch.setattr(tt, "write_changes_atomic", boom)
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육"}
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "error" and "backup_id" in res
    assert "디스크 가득" in res["message"]
    assert db.slots == before_slots


def test_undo_rejects_path_traversal(env):
    db, paths = env
    res = tt.undo_change("../secret.json", db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert res["status"] == "error" and "올바르지 않아요" in res["message"]


def test_available_subjects_includes_no_lesson_subjects(env):
    db, paths = env
    items = tt.available_subjects(db, neis_path=paths["neis_path"], use_default_sources=False)
    by_name = {i["name"]: i for i in items}
    assert by_name["사회"]["has_lessons"] is True
    assert by_name["사회"]["first_planned"]["record_key"] == "soc-1"
    for name in ("체육", "자율", "동아리", "진로", "영어"):
        assert name in by_name
        assert by_name[name]["has_lessons"] is False


def test_http_endpoints_preview_apply_undo(env, monkeypatch):
    db, paths = env
    monkeypatch.setattr(app, "load_config", lambda: {"schedule_backend": "supabase"})
    monkeypatch.setattr(tt, "changes_file", lambda: paths["changes_path"])
    monkeypatch.setattr(tt, "backup_dir", lambda: paths["backup_folder"])
    srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def req(method, path, body=None):
            conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=3)
            data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
            conn.request(method, path, data, {"Content-Type": "application/json"} if body is not None else {})
            res = conn.getresponse()
            return res.status, json.loads(res.read().decode("utf-8"))

        st, subs = req("GET", "/api/timetable/subjects")
        assert st == 200 and any(i["name"] == "체육" for i in subs["items"])

        st, pv = req("POST", "/api/timetable/preview", {"mode": "replace", "target_date": "2026-12-29",
                                                        "target_period": 4, "subject": "사회", "new_subject": "체육"})
        assert st == 200 and pv["status"] == "success" and "plan" not in pv and pv.get("plan_hash")

        st, ap = req("POST", "/api/timetable/apply", {"mode": "replace", "target_date": "2026-12-29",
                                                      "target_period": 4, "subject": "사회", "new_subject": "체육",
                                                      "plan_hash": pv["plan_hash"]})
        assert st == 200 and ap["status"] == "success" and ap["backup_id"]

        st, un = req("POST", "/api/timetable/undo", {"backup_id": ap["backup_id"]})
        assert st == 200 and un["status"] == "success"
    finally:
        srv.shutdown()
        srv.server_close()
