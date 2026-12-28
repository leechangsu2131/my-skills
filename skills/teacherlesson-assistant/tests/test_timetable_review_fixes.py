"""② 검토 지적 사항(1~7) 및 불변식 시험.

진짜 Supabase·진짜 OneDrive·네트워크에는 절대 쓰지 않는다(메모리 표 + tmp_path).
현실 진도표와 닮은 모양:
- 슬롯 없는 옛 차시가 sort_order 맨 앞에 있음
- 봄(4월)에 남은 planned 슬롯이 있음
- 같은 차시에 done(6/1)과 planned(6/2)가 함께 있음
- 12월 예정 차시가 5개 이상 있음
- 이번 학기에 밀려난 날짜 없는 planned(source=manual_subject_change)가 있음
- 남은 차시가 없는 과목(수학·도덕)이 있음
"""
import copy
import json
import pathlib
import sys
from datetime import date

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import supabase_schedule as sm  # noqa: E402
import timetable as tt  # noqa: E402

TODAY = date(2026, 12, 28)

SUBJECTS = [
    {"id": "sub-k", "name": "국어", "sort_order": 1},
    {"id": "sub-s", "name": "사회", "sort_order": 2},
    {"id": "sub-m", "name": "음악", "sort_order": 3},
    {"id": "sub-a", "name": "미술", "sort_order": 4},
    {"id": "sub-ma", "name": "수학", "sort_order": 5},
    {"id": "sub-e", "name": "도덕", "sort_order": 6},
]

LESSONS = [
    # 국어: 슬롯 없는 옛 차시가 맨 앞, 12월 예정 5개
    {"id": "k-old", "legacy_lesson_id": "kor-old", "subject_id": "sub-k", "lesson_number": 1, "title": "독서 단원 1차시", "sort_order": 1},
    {"id": "k0", "legacy_lesson_id": "kor-0", "subject_id": "sub-k", "lesson_number": 1, "title": "국어 완료", "sort_order": 9},
    {"id": "k1", "legacy_lesson_id": "kor-1", "subject_id": "sub-k", "lesson_number": 2, "title": "국어 12월 1", "sort_order": 10},
    {"id": "k2", "legacy_lesson_id": "kor-2", "subject_id": "sub-k", "lesson_number": 3, "title": "국어 12월 2", "sort_order": 11},
    {"id": "k3", "legacy_lesson_id": "kor-3", "subject_id": "sub-k", "lesson_number": 4, "title": "국어 12월 3", "sort_order": 12},
    {"id": "k4", "legacy_lesson_id": "kor-4", "subject_id": "sub-k", "lesson_number": 5, "title": "국어 12월 4", "sort_order": 13},
    {"id": "k5", "legacy_lesson_id": "kor-5", "subject_id": "sub-k", "lesson_number": 6, "title": "국어 12월 5", "sort_order": 14},
    # 사회: 슬롯 없는 도입 차시가 맨 앞, 12월 예정 5개(0566~0570)
    {"id": "s-old", "legacy_lesson_id": "soc-old", "subject_id": "sub-s", "lesson_number": 1, "title": "단원 도입", "sort_order": 1},
    {"id": "s1", "legacy_lesson_id": "0566", "subject_id": "sub-s", "lesson_number": 2, "title": "사회 0566", "sort_order": 10},
    {"id": "s2", "legacy_lesson_id": "0567", "subject_id": "sub-s", "lesson_number": 3, "title": "사회 0567", "sort_order": 11},
    {"id": "s3", "legacy_lesson_id": "0568", "subject_id": "sub-s", "lesson_number": 4, "title": "사회 0568", "sort_order": 12},
    {"id": "s4", "legacy_lesson_id": "0569", "subject_id": "sub-s", "lesson_number": 5, "title": "사회 0569", "sort_order": 13},
    {"id": "s5", "legacy_lesson_id": "0570", "subject_id": "sub-s", "lesson_number": 6, "title": "사회 0570", "sort_order": 14},
    # 음악: 봄(4/3)에 남은 planned 가 앞, 12월 예정 5개
    {"id": "m-spr", "legacy_lesson_id": "mus-spr", "subject_id": "sub-m", "lesson_number": 1, "title": "봄 노래", "sort_order": 1},
    {"id": "m1", "legacy_lesson_id": "mus-1", "subject_id": "sub-m", "lesson_number": 2, "title": "음악 12월 1", "sort_order": 10},
    {"id": "m2", "legacy_lesson_id": "mus-2", "subject_id": "sub-m", "lesson_number": 3, "title": "음악 12월 2", "sort_order": 11},
    {"id": "m3", "legacy_lesson_id": "mus-3", "subject_id": "sub-m", "lesson_number": 4, "title": "음악 12월 3", "sort_order": 12},
    {"id": "m4", "legacy_lesson_id": "mus-4", "subject_id": "sub-m", "lesson_number": 5, "title": "음악 12월 4", "sort_order": 13},
    {"id": "m5", "legacy_lesson_id": "mus-5", "subject_id": "sub-m", "lesson_number": 6, "title": "음악 12월 5", "sort_order": 14},
    # 미술: 같은 차시에 done(6/1)과 planned(6/2)가 함께 있음 + 12월 예정 5개
    {"id": "a-dup", "legacy_lesson_id": "art-dup", "subject_id": "sub-a", "lesson_number": 1, "title": "봄 그리기", "sort_order": 1},
    {"id": "a1", "legacy_lesson_id": "art-1", "subject_id": "sub-a", "lesson_number": 2, "title": "미술 12월 1", "sort_order": 10},
    {"id": "a2", "legacy_lesson_id": "art-2", "subject_id": "sub-a", "lesson_number": 3, "title": "미술 12월 2", "sort_order": 11},
    {"id": "a3", "legacy_lesson_id": "art-3", "subject_id": "sub-a", "lesson_number": 4, "title": "미술 12월 3", "sort_order": 12},
    {"id": "a4", "legacy_lesson_id": "art-4", "subject_id": "sub-a", "lesson_number": 5, "title": "미술 12월 4", "sort_order": 13},
    {"id": "a5", "legacy_lesson_id": "art-5", "subject_id": "sub-a", "lesson_number": 6, "title": "미술 12월 5", "sort_order": 14},
    # 수학: 모두 완료됨 (남은 차시 없음)
    {"id": "ma1", "legacy_lesson_id": "math-1", "subject_id": "sub-ma", "lesson_number": 1, "title": "수학 완료", "sort_order": 1},
    # 도덕: 이번 학기에 밀려난 날짜 없는 planned 1개만 남음
    {"id": "e1", "legacy_lesson_id": "eth-1", "subject_id": "sub-e", "lesson_number": 1, "title": "도덕 완료", "sort_order": 1},
    {"id": "e2", "legacy_lesson_id": "eth-2", "subject_id": "sub-e", "lesson_number": 2, "title": "도덕 밀려난 차시", "sort_order": 2},
]


def _slot(sid, day, period, lid, status="planned", source=""):
    return {"id": sid, "lesson_id": lid, "slot_date": day, "slot_period": period,
            "slot_order": 1, "status": status, "source": source, "memo": ""}


def _realistic_slots():
    return [
        # 지난 완료(12/23 3교시)
        _slot("sl-done-1223", "2026-12-23", 3, "k0", status="done"),
        # 봄 남은 planned / done+planned 같은 차시
        _slot("sl-m-spr", "2026-04-03", 2, "m-spr", status="planned"),
        _slot("sl-a-dup-done", "2026-06-01", 3, "a-dup", status="done"),
        _slot("sl-a-dup-plan", "2026-06-02", 3, "a-dup", status="planned"),
        # 수학 완료 / 도덕 완료 + 밀려난 날짜 없음
        _slot("sl-ma1", "2026-12-20", 2, "ma1", status="done"),
        _slot("sl-e1", "2026-12-21", 2, "e1", status="done"),
        _slot("sl-e2-nodate", None, None, "e2", status="planned", source="manual_subject_change"),
        # 국어 12월 예정 5개
        _slot("sl-k1", "2026-12-28", 1, "k1"),
        _slot("sl-k2", "2026-12-30", 1, "k2"),
        _slot("sl-k3", "2027-01-04", 1, "k3"),
        _slot("sl-k4", "2027-01-06", 1, "k4"),
        _slot("sl-k5", "2027-01-08", 1, "k5"),
        # 사회 12월 예정 5개 (0566~0570)
        _slot("sl-s1", "2026-12-29", 4, "s1"),
        _slot("sl-s2", "2026-12-30", 2, "s2"),
        _slot("sl-s3", "2026-12-30", 3, "s3"),
        _slot("sl-s4", "2026-12-31", 2, "s4"),
        _slot("sl-s5", "2027-01-05", 4, "s5"),
        # 음악 12월 예정 5개
        _slot("sl-m1", "2026-12-29", 5, "m1"),
        _slot("sl-m2", "2026-12-31", 4, "m2"),
        _slot("sl-m3", "2027-01-05", 5, "m3"),
        _slot("sl-m4", "2027-01-07", 4, "m4"),
        _slot("sl-m5", "2027-01-08", 5, "m5"),
        # 미술 12월 예정 5개
        _slot("sl-a1", "2026-12-28", 5, "a1"),
        _slot("sl-a2", "2026-12-29", 6, "a2"),
        _slot("sl-a3", "2027-01-04", 5, "a3"),
        _slot("sl-a4", "2027-01-05", 6, "a4"),
        _slot("sl-a5", "2027-01-07", 5, "a5"),
    ]


class MemoryDB:
    SLOTS = sm.SLOTS
    LESSONS = sm.LESSONS
    SUBJECTS = sm.SUBJECTS

    def __init__(self, slots=None, fail_patch_at=None):
        self.slots = copy.deepcopy(slots if slots is not None else _realistic_slots())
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
            raise RuntimeError("쓰기 실패")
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

    def snapshot(self):
        return copy.deepcopy(self.slots)

    def plan_subject_replace(self, slots, body):
        return sm.plan_subject_replace(slots, body)

    def plan_period_swap(self, *args, **kwargs):
        return sm.plan_period_swap(*args, **kwargs)

    def apply_slot_plan(self, slot_ops, new_slots=None):
        return sm.apply_slot_plan(slot_ops, new_slots)

    def undo_slot_plan(self, *args, **kwargs):
        return sm.undo_slot_plan(*args, **kwargs)


def _inversions(seq: list[int]) -> int:
    return sum(1 for i in range(len(seq)) for j in range(i + 1, len(seq)) if seq[i] > seq[j])


def _subject_state(db: MemoryDB, min_date: str):
    """과목별 (전체 예정 차시 ID 집합, min_date 이후 날짜순 sort_order 목록)."""
    by_sub_all: dict[str, set[str]] = {}
    by_sub_dated: dict[str, list[dict]] = {}
    for s in db._slots_joined():
        if s["status"] != "planned" or not s.get("lesson"):
            continue
        name = s["lesson"]["subject"]["name"]
        by_sub_all.setdefault(name, set()).add(s["lesson_id"])
        if s.get("slot_date") and s["slot_date"] >= min_date:
            by_sub_dated.setdefault(name, []).append(s)
    orders = {
        name: [r["lesson"]["sort_order"] for r in sorted(rows, key=sm._slot_key)]
        for name, rows in by_sub_dated.items()
    }
    return by_sub_all, orders


@pytest.fixture
def env(tmp_path, monkeypatch):
    db = MemoryDB()
    monkeypatch.setattr(sm, "_today", lambda: TODAY)
    monkeypatch.setattr(sm, "_get", db._get)
    monkeypatch.setattr(sm, "_patch", db._patch)
    monkeypatch.setattr(sm, "_post", db._post)
    monkeypatch.setattr(sm, "_slots_joined", db._slots_joined)
    changes_path = tmp_path / "timetable" / "changes.json"
    backup_dir = tmp_path / "schedule_backups"
    neis_path = tmp_path / "neis_week.json"
    plan_dir = tmp_path / "replan"
    plan_dir.mkdir()
    neis_path.write_text(json.dumps({
        "updatedAt": "2026-12-17T05:20:26.646Z",
        "records": [
            {"date": "2026-12-29", "period": "4", "subject": "사회", "content": "통신"},
            {"date": "2026-12-31", "period": "5", "subject": "자율·자치활동", "content": "학급회의"},
            {"date": "2026-12-28", "period": "2", "subject": "체육", "content": "줄넘기"},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    return db, {
        "changes_path": changes_path,
        "backup_folder": backup_dir,
        "neis_path": neis_path,
        "plan_folder": plan_dir,
        "use_default_sources": False,
    }


def _pv_and_apply(body, db, paths):
    pv = tt.preview_change(
        body, db,
        changes_path=paths["changes_path"], neis_path=paths["neis_path"],
        plan_folder=paths["plan_folder"], use_default_sources=False,
    )
    assert pv["status"] == "success", pv
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    return pv, res


# ── 1. 자동 차시 선택 ──

def test_auto_pick_skips_slotless_spring_and_done_dup_and_respects_date_period(env):
    db, paths = env
    # 기본(오늘 12/28 0교시 이후)
    items = tt.available_subjects(db, neis_path=paths["neis_path"], use_default_sources=False)
    by_name = {i["name"]: i for i in items}
    assert by_name["국어"]["first_planned"]["record_key"] == "kor-1"   # 슬롯 없는 kor-old 건너뜀
    assert by_name["사회"]["first_planned"]["record_key"] == "0566"    # 슬롯 없는 soc-old 건너뜀
    assert by_name["음악"]["first_planned"]["record_key"] == "mus-1"   # 봄 4/3 건너뜀
    assert by_name["미술"]["first_planned"]["record_key"] == "art-1"   # done+planned(6/2) 건너뜀
    assert by_name["도덕"]["first_planned"]["record_key"] == "eth-2"   # 밀려난 날짜 없는 planned
    assert by_name["수학"]["first_planned"] is None                    # 남은 차시 없음
    assert "남은 차시가 없어요" in by_name["수학"]["auto_message"]

    # 12/29 4교시 기준으로 고르면 국어는 12/28 1교시가 아니라 12/30 1교시(kor-2)를 고른다
    items_later = tt.available_subjects(
        db, neis_path=paths["neis_path"], use_default_sources=False,
        target_date="2026-12-29", target_period=4,
    )
    by_later = {i["name"]: i for i in items_later}
    assert by_later["국어"]["first_planned"]["record_key"] == "kor-2"


def test_auto_pick_subject_with_no_remaining_falls_back_to_subject_only_change(env):
    """남은 차시가 없는 과목(수학)은 자동으로 차시를 고르지 않고 과목만 바꾸기(changes.json)가 된다."""
    db, paths = env
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "수학", "new_title": "수학 보충"}
    pv, res = _pv_and_apply(body, db, paths)
    assert pv["selected_lesson"] is None
    assert "남은 차시가 없어요" in pv.get("notice", "")
    assert res["status"] == "success"
    ch = tt.load_changes(paths["changes_path"])
    assert any(c["date"] == "2026-12-29" and c["period"] == 4 and c["subject"] == "수학" for c in ch)


def test_auto_pick_prefers_december_slot_over_spring_dup_on_same_lesson(env):
    """같은 차시에 봄 planned 와 12월 planned 가 모두 있을 때 12월 슬롯을 움직인다."""
    db, paths = env
    # k1 에 봄 중복 planned 를 하나 더 넣는다
    db.slots.append(_slot("sl-k1-spring", "2026-04-02", 1, "k1", status="planned"))
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "국어"}
    pv, res = _pv_and_apply(body, db, paths)
    assert res["status"] == "success"
    # k1 은 12/28 1교시에 그대로 있고 12/30 1교시 k2 가 12/29 4교시로 와야 한다
    assert pv["selected_lesson"]["record_key"] == "kor-2"
    k_after = sorted(
        [s for s in db._slots_joined() if s["status"] == "planned" and sm._slot_subject(s) == "국어" and s["slot_date"] and s["slot_date"] >= "2026-12-28"],
        key=sm._slot_key,
    )
    assert [s["lesson_id"] for s in k_after] == ["k1", "k2", "k3", "k4", "k5"]


# ── 2. 맞바꾸기 차시 순서 유지 ──

def test_swap_keeps_lesson_order_with_non_db_subject(env):
    """12/29 4교시 사회 ↔ 12/31 5교시 자율 → 사회가 0566, 0567, 0568, 0569, 0570 순서 그대로."""
    db, paths = env
    body = {"mode": "swap", "date_a": "2026-12-29", "period_a": 4, "date_b": "2026-12-31", "period_b": 5}
    _, res = _pv_and_apply(body, db, paths)
    assert res["status"] == "success"
    soc = sorted(
        [s for s in db._slots_joined() if s["status"] == "planned" and sm._slot_subject(s) == "사회" and s["slot_date"]],
        key=sm._slot_key,
    )
    assert [s["lesson"]["legacy_lesson_id"] for s in soc] == ["0566", "0567", "0568", "0569", "0570"]
    assert (soc[0]["slot_date"], soc[0]["slot_period"]) == ("2026-12-30", 2)
    assert (soc[3]["slot_date"], soc[3]["slot_period"]) == ("2026-12-31", 5)


def test_swap_keeps_lesson_order_with_two_db_subjects(env):
    """12/29 4교시 사회 ↔ 12/30 1교시 국어 → 두 과목 모두 차시 순서가 그대로."""
    db, paths = env
    body = {"mode": "swap", "date_a": "2026-12-29", "period_a": 4, "date_b": "2026-12-30", "period_b": 1}
    _, res = _pv_and_apply(body, db, paths)
    assert res["status"] == "success"
    soc = sorted(
        [s for s in db._slots_joined() if s["status"] == "planned" and sm._slot_subject(s) == "사회" and s["slot_date"]],
        key=sm._slot_key,
    )
    kor = sorted(
        [s for s in db._slots_joined() if s["status"] == "planned" and sm._slot_subject(s) == "국어" and s["slot_date"]],
        key=sm._slot_key,
    )
    assert [s["lesson"]["legacy_lesson_id"] for s in soc] == ["0566", "0567", "0568", "0569", "0570"]
    assert [s["lesson"]["legacy_lesson_id"] for s in kor] == ["kor-1", "kor-2", "kor-3", "kor-4", "kor-5"]


# ── 3. 완료(done) 칸 바꾸기·맞바꾸기 차단 ──

def test_done_period_blocked_in_replace_and_swap(env):
    db, paths = env
    # slot_id 없이 12/23 3교시(완료) 바꾸기 → 막아야 함
    pv = tt.preview_change(
        {"mode": "replace", "target_date": "2026-12-23", "target_period": 3, "new_subject": "국어"},
        db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
        plan_folder=paths["plan_folder"], use_default_sources=False,
    )
    assert pv["status"] == "error" and "완료" in pv["message"]

    # 맞바꾸기에서도 완료 칸이 하나라도 섞이면 막아야 함
    pv_swap = tt.preview_change(
        {"mode": "swap", "date_a": "2026-12-23", "period_a": 3, "date_b": "2026-12-24", "period_b": 2},
        db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
        plan_folder=paths["plan_folder"], use_default_sources=False,
    )
    assert pv_swap["status"] == "error" and "완료" in pv_swap["message"]


# ── 4. 깨진 changes.json 보호 ──

def test_broken_changes_json_blocks_write_but_display_continues(env):
    db, paths = env
    paths["changes_path"].parent.mkdir(parents=True, exist_ok=True)
    paths["changes_path"].write_text("{broken json", encoding="utf-8")
    before_slots = db.snapshot()

    # 화면 표시용은 빈 목록으로 넘어감
    assert tt.load_changes(paths["changes_path"]) == []

    # 쓰기 전 읽기는 멈추고 기존 파일을 덮어쓰지 않음
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육"}
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    res = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res["status"] == "error"
    assert paths["changes_path"].read_text(encoding="utf-8") == "{broken json"
    assert db.slots == before_slots


# ── 5. 되돌리기 충돌 검사·선택적 되돌리기·중간 실패 복구·중복 되돌리기 방지 ──

def test_undo_detects_slot_conflict_and_writes_nothing(env):
    db, paths = env
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육"}
    _, res = _pv_and_apply(body, db, paths)
    assert res["status"] == "success"

    # 그 사이 다른 PC 가 s1 을 바꿈
    s1 = next(s for s in db.slots if s["id"] == "sl-s1")
    s1["memo"] = "다른 PC 메모"
    snapshot_now = db.snapshot()
    writes_before = db.writes

    undo = tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert undo["status"] == "error" and "진도표가 바뀌었어요" in undo["message"]
    assert db.slots == snapshot_now and db.writes == writes_before


def test_undo_keeps_unrelated_changes_json_entries(env):
    db, paths = env
    # A: 12/29 4교시 사회 → 체육
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육"}
    _, res = _pv_and_apply(body, db, paths)
    # 그 사이 다른 PC 가 12/31 3교시 기록을 추가함
    cur = tt.load_changes_strict(paths["changes_path"])
    cur.append({"id": "other-pc", "date": "2026-12-31", "period": 3, "subject": "동아리", "title": "독서"})
    tt.write_changes_atomic(cur, paths["changes_path"])

    undo = tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert undo["status"] == "success"
    after = tt.load_changes_strict(paths["changes_path"])
    assert not any(c["date"] == "2026-12-29" and c["period"] == 4 for c in after)
    assert any(c["id"] == "other-pc" and c["subject"] == "동아리" for c in after)


def test_undo_mid_failure_restores_after_and_blocks_double_undo(env):
    db, paths = env
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육"}
    _, res = _pv_and_apply(body, db, paths)
    after_apply = db.snapshot()

    # 두 번째 patch 에서 실패하게 함 → 첫 번째로 되돌린 슬롯을 다시 after 로 맞춰야 함
    db.patch_count = 0
    db.fail_patch_at = 2
    undo_fail = tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert undo_fail["status"] == "error"
    assert db.slots == after_apply

    # 이제 정상 되돌리기
    db.fail_patch_at = None
    undo_ok = tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert undo_ok["status"] == "success"

    # 두 번째 되돌리기는 막아야 함
    undo_again = tt.undo_change(res["backup_id"], db, changes_path=paths["changes_path"], backup_folder=paths["backup_folder"])
    assert undo_again["status"] == "error" and "이미 되돌린" in undo_again["message"]


# ── 6. 미리보기 지문(plan_hash) 검사 ──

def test_apply_requires_matching_plan_hash(env):
    db, paths = env
    body = {"mode": "replace", "target_date": "2026-12-29", "target_period": 4,
            "subject": "사회", "new_subject": "체육"}
    # 해시 없음
    res_no = tt.apply_change(body, db, **paths)
    assert res_no["status"] == "error" and "미리보기를 다시" in res_no["message"]
    assert db.writes == 0

    # 미리보기 후 진도표가 바뀜
    pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                           plan_folder=paths["plan_folder"], use_default_sources=False)
    assert pv.get("plan_hash")
    s1 = next(s for s in db.slots if s["id"] == "sl-s1")
    s1["memo"] = "중간 변경"
    res_stale = tt.apply_change({**body, "plan_hash": pv["plan_hash"]}, db, **paths)
    assert res_stale["status"] == "error" and "미리보기를 다시" in res_stale["message"]
    assert db.writes == 0


# ── 7. 빈 칸과 맞바꾸면 떠난 자리가 비움으로 기록되고 진도표가 이긴다 ──

def test_swap_with_empty_marks_origin_blank_and_db_always_wins(env):
    db, paths = env
    # 12/29 4교시 사회(나이스에도 사회) ↔ 12/31 3교시 빈 칸
    body = {"mode": "swap", "date_a": "2026-12-29", "period_a": 4, "date_b": "2026-12-31", "period_b": 3}
    _, res = _pv_and_apply(body, db, paths)
    assert res["status"] == "success"

    # 진도표에는 12/29 4교시가 없음 → fill_range 로 보면 나이스 '사회'가 가려져 빈 칸이어야 함
    filled, _ = tt.fill_range(
        date(2026, 12, 29), date(2026, 12, 29), {},
        changes_path=paths["changes_path"], neis_path=paths["neis_path"],
        plan_folder=paths["plan_folder"], use_default_sources=False,
    )
    assert not any(r["period"] == 4 for r in filled["2026-12-29"])

    # 하지만 진도표에 수업이 들어오면 언제나 진도표가 이긴다
    filled_db, _ = tt.fill_range(
        date(2026, 12, 29), date(2026, 12, 29),
        {"2026-12-29": [{"period": 4, "subject": "국어", "title": "새 수업", "record_key": "x"}]},
        changes_path=paths["changes_path"], neis_path=paths["neis_path"],
        plan_folder=paths["plan_folder"], use_default_sources=False,
    )
    hit = next(r for r in filled_db["2026-12-29"] if r["period"] == 4)
    assert hit["subject"] == "국어" and hit["record_key"] == "x"


# ── 불변식 시험 ──

def test_invariants_across_many_replace_and_swap_combinations(env):
    db_base, paths = env
    orig_slots = db_base.snapshot()
    _, orig_orders = _subject_state(db_base, "2026-12-28")
    orig_inv = {k: _inversions(v) for k, v in orig_orders.items()}

    # 바꾸기 조합
    replace_cases = [
        ("2026-12-29", 4, "국어"),
        ("2026-12-29", 4, "음악"),
        ("2026-12-29", 4, "미술"),
        ("2026-12-29", 4, "체육"),
        ("2026-12-29", 4, "수학"),
        ("2026-12-29", 4, "도덕"),
        ("2026-12-28", 2, "사회"),
        ("2026-12-28", 2, "국어"),
        ("2026-12-30", 1, "사회"),
        ("2026-12-31", 4, "사회"),
    ]
    for d, p, new_sub in replace_cases:
        db = MemoryDB(orig_slots)
        # patch globals to this fresh db
        sm._get = db._get
        sm._patch = db._patch
        sm._post = db._post
        sm._slots_joined = db._slots_joined
        before_all, _ = _subject_state(db, "2026-12-28")
        body = {"mode": "replace", "target_date": d, "target_period": p, "new_subject": new_sub}
        pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                               plan_folder=paths["plan_folder"], use_default_sources=False)
        if pv["status"] != "success":
            continue
        plan = pv["plan"]
        sm.apply_slot_plan(plan.get("slot_ops", []), plan.get("new_slots", []))
        after_all, after_orders = _subject_state(db, "2026-12-28")
        # ⓐ 예정 차시 모음 그대로
        assert after_all == before_all, f"replace {d} {p}->{new_sub}: planned set changed"
        # ⓑ 날짜 순서 = 차시 순서 (기존보다 나빠지지 않음)
        for sub, seq in after_orders.items():
            assert _inversions(seq) <= orig_inv.get(sub, 0), f"replace {d} {p}->{new_sub}: {sub} order inverted {seq}"

    # 맞바꾸기 조합
    swap_cases = [
        ("2026-12-29", 4, "2026-12-31", 5),
        ("2026-12-29", 4, "2026-12-30", 1),
        ("2026-12-28", 1, "2026-12-31", 4),
        ("2026-12-29", 4, "2026-12-31", 3),
        ("2026-12-28", 5, "2026-12-30", 2),
        ("2026-12-29", 5, "2026-12-30", 3),
    ]
    for da, pa, db_, pb in swap_cases:
        db = MemoryDB(orig_slots)
        sm._get = db._get
        sm._patch = db._patch
        sm._post = db._post
        sm._slots_joined = db._slots_joined
        before_all, _ = _subject_state(db, "2026-12-28")
        body = {"mode": "swap", "date_a": da, "period_a": pa, "date_b": db_, "period_b": pb}
        pv = tt.preview_change(body, db, changes_path=paths["changes_path"], neis_path=paths["neis_path"],
                               plan_folder=paths["plan_folder"], use_default_sources=False)
        assert pv["status"] == "success", pv
        plan = pv["plan"]
        sm.apply_slot_plan(plan.get("slot_ops", []), plan.get("new_slots", []))
        after_all, after_orders = _subject_state(db, "2026-12-28")
        assert after_all == before_all, f"swap {da}/{pa}<->{db_}/{pb}: planned set changed"
        for sub, seq in after_orders.items():
            assert _inversions(seq) <= orig_inv.get(sub, 0), f"swap {da}/{pa}<->{db_}/{pb}: {sub} order inverted {seq}"
