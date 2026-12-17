# -*- coding: utf-8 -*-
"""학생·학부모 상담 건수를 슈파베이스 학급 기록(`class-manage`)에서 센다 — 다면평가 '학생(학부모) 상담실적' 칸.

  python counsel_count.py                 # 기준일 = 다음 3월 1일 → 그 앞 학년도(3/1~2월 말)
  python counsel_count.py --base 2027-03-01

선생님 기준(2026-12-17): 슈파베이스에 적힌 학생 일이 상담, 학부모와 주고받은 일은 학부모 상담.
다만 다 쓰지 않고 **정량평가표 만점 건수(--target, 2026 기준안 20건 이상)에 딱 맞춰** 고른다.
- 빼는 것: 학생이 낸 과제(출처 '학생직접제출'), 수업 중 관찰(분야 학습·수업·교과·작품 …), 학기초 부모님 종이 기록('(부모님 제공)').
- 학부모 상담 = 학부모·보호자와 연락·통화·문자·면담한 기록 — 먼저 다 넣는다.
  "가정 연락 필요", "사전 연락 없이"처럼 연락을 안 한 말은 세지 않는다.
- 학생 상담 = 모자란 만큼 고른다: '상담·면담' → 갈등·다툼·중재·거짓말 등 사안 지도 → 일반 지도, 내용 긴 것부터, 달마다 돌아가며.
- 읽기만 한다. 화면에는 건수·날짜·분야만 찍는다. 고른 목록(제목에 학생 이름이 있음)은 data_dir 파일에만, 내용은 옮기지 않는다.
- 결과는 data_dir()/내정보.json 의 '상담_올해' 칸(neis_me.py 가 만든 파일에 덧붙임).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir, env_values, load_env  # noqa: E402

SKILL = "admin-yearend-forms"
TABLE = "class-manage"
NAME_COL = "🧑‍🎓 이름"
STUDENT_SUBMIT = "학생직접제출"

PARENT_GIVEN = re.compile(r"\(\s*부모님")                       # 학기초 부모님이 써 주신 정보
NOT_DONE = re.compile(r"(사전\s*)?연락\s*없[이는]?|연락[^.\n]{0,12}필요")   # 연락을 안 했거나 해야 한다는 말
PARENT = re.compile(r"학부모|어머님|아버님|어머니|아버지|보호자|가정")
CONTACT = re.compile(r"연락|통화|전화|문자|상담|면담|소통|들었")
HOME_CALL = re.compile(r"전화|문자|통화")                          # 교사가 학생과 전화하지는 않으니 이것만으로도 가정 연락


def school_year(base: dt.date) -> tuple[str, str]:
    """기준일 앞 학년도: 2027-03-01 → ('2026-03-01', '2027-03-01')(끝은 미만)."""
    y = base.year - 1 if (base.month, base.day) <= (3, 1) else base.year
    return f"{y}-03-01", f"{y + 1}-03-01"


def parent_kind(rec: dict) -> str | None:
    """'제공'(학기초 부모님 제공) · '연락'(학부모와 주고받음) · None."""
    text = f"{rec.get('기록제목') or ''}\n{rec.get('내용') or ''}"
    if PARENT_GIVEN.search(text):
        return "제공"
    t = NOT_DONE.sub(" ", text)
    if HOME_CALL.search(t) or (PARENT.search(t) and CONTACT.search(t)):
        return "연락"
    return None


CLASS_FIELD = re.compile(r"학습|수업|교과|학업|작품|독서")              # 수업 중 관찰 — 상담 아님(선생님 12-17)
RANK = [(3, re.compile(r"상담|면담")),
        (2, re.compile(r"갈등|다툼|다툰|중재|화해|위협|따돌|거짓|조작|비하|격분|반성")),
        (1, re.compile(r"지도|훈계|확인|약속|이야기|대화"))]


def counsel_rank(rec: dict) -> int:
    """골라 쓸 학생 상담 후보 순위(0 = 후보 아님). 수업 관찰·부모님 제공 기록은 0."""
    text = f"{rec.get('기록제목') or ''}\n{rec.get('내용') or ''}"
    if CLASS_FIELD.search(str(rec.get("분야") or "")) or PARENT_GIVEN.search(text):
        return 0
    return next((n for n, p in RANK if p.search(text)), 0)


def pick(rows: list[dict], k: int) -> list[dict]:
    """순위 높은 것 → 내용 긴 것, 같은 달에 몰리지 않게 달마다 돌아가며 k 건."""
    if k <= 0:
        return []
    cand = sorted((r for r in rows if counsel_rank(r)), key=lambda r: (-counsel_rank(r), -len(r.get("내용") or ""), str(r["날짜"])))
    by_month: dict[str, list[dict]] = {}
    for r in cand:
        by_month.setdefault(str(r["날짜"])[:7], []).append(r)
    out: list[dict] = []
    for rank in (3, 2, 1):   # 높은 순위를 다 쓴 뒤 다음 순위로, 순위 안에서는 달마다 한 건씩
        queues = [[r for r in v if counsel_rank(r) == rank] for _, v in sorted(by_month.items())]
        while len(out) < k and any(queues):
            for q in queues:
                if q and len(out) < k:
                    out.append(q.pop(0))
    return sorted(out, key=lambda r: str(r["날짜"]))


def names(rec: dict) -> list[str]:
    v = rec.get(NAME_COL)
    if isinstance(v, list):
        return [str(x) for x in v if x]
    return [x for x in re.split(r"[,\s/]+", str(v or "")) if x and x != "None"]


def summarize(rows: list[dict], frm: str, to: str, target: int = 20) -> dict:
    """target = 정량평가표 만점 건수(2026 기준안: 학생(학부모) 상담실적 20건 이상 10점, 미만 9.5점).
    학부모 연락 기록을 먼저 넣고, 모자란 만큼 학생 상담을 골라 딱 target 건을 맞춘다(많이 쓰지 않음 — 선생님 12-17)."""
    cur = [r for r in rows if frm <= str(r.get("날짜") or "")[:10] < to and r.get("출처") != STUDENT_SUBMIT]
    parent = sorted((r for r in cur if parent_kind(r) == "연락"), key=lambda r: str(r["날짜"]))
    student = pick([r for r in cur if parent_kind(r) is None], target - len(parent))

    def item(r: dict, kind: str) -> dict:
        return {"날짜": str(r["날짜"])[:10], "구분": kind, "분야": r.get("분야") or "", "제목": r.get("기록제목") or "",
                "학생수": len(names(r)), "id": r.get("id")}
    return {
        "기간": f"{frm}~{to} 전날",
        "목표": target,
        "학생상담": len(student),
        "학부모상담": len(parent),
        "합계": len(student) + len(parent),
        "학생상담_후보": sum(1 for r in cur if parent_kind(r) is None and counsel_rank(r)),
        "뺀것": {"학생직접제출": sum(1 for r in rows if frm <= str(r.get("날짜") or "")[:10] < to and r.get("출처") == STUDENT_SUBMIT),
                "수업관찰": sum(1 for r in cur if CLASS_FIELD.search(str(r.get("분야") or ""))),
                "부모님제공(종이)": sum(1 for r in cur if parent_kind(r) == "제공")},
        "목록": sorted([item(r, "학부모") for r in parent] + [item(r, "학생") for r in student], key=lambda x: x["날짜"]),
    }


def read_table() -> list[dict]:
    load_env()
    v = env_values(SKILL)
    url = (os.environ.get("SUPABASE_URL") or v.get("SUPABASE_URL") or v.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or v.get("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        raise SystemExit("중앙 .env 에 SUPABASE_URL 과 SUPABASE_SERVICE_ROLE_KEY 가 필요합니다.")
    try:  # 학교망 인증서(가로채기 프록시) 대비
        import truststore  # type: ignore
        truststore.inject_into_ssl()
    except Exception:
        pass
    out, off = [], 0
    while True:
        q = urllib.parse.urlencode({"select": "*", "limit": "1000", "offset": str(off)}, safe="*")
        req = urllib.request.Request(f"{url}/rest/v1/{urllib.parse.quote(TABLE)}?{q}", headers={"apikey": key, "Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            rows = json.loads(r.read().decode("utf-8"))
        out += rows
        if len(rows) < 1000:
            return out
        off += 1000


def main() -> None:
    today = dt.date.today()
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=f"{today.year + (1 if today.month >= 3 else 0)}-03-01", help="기준일(그 앞 학년도를 셈)")
    ap.add_argument("--target", type=int, default=20, help="만점 건수(학교 정량평가 기준안 — 2026: 20건 이상)")
    a = ap.parse_args()
    frm, to = school_year(dt.date.fromisoformat(a.base))
    s = summarize(read_table(), frm, to, a.target)
    path = data_dir(SKILL) / "내정보.json"
    me = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    me["상담_올해"] = s
    path.write_text(json.dumps(me, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{s['기간']}: 목표 {s['목표']}건 → 학생 상담 {s['학생상담']} + 학부모 상담 {s['학부모상담']} = {s['합계']}건 "
          f"(학생 상담 후보 {s['학생상담_후보']}건, 뺀 것 {s['뺀것']}) → {path.name} '상담_올해'")
    for x in s["목록"]:   # 날짜·구분·분야만 — 제목에 이름이 있어 화면에는 안 찍는다(목록은 파일에)
        print(f"  {x['날짜']} {x['구분']} {x['분야']} (학생 {x['학생수']}명)")


if __name__ == "__main__":
    main()
