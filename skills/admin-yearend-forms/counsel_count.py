# -*- coding: utf-8 -*-
"""학생·학부모 상담 건수를 슈파베이스 학급 기록(`class-manage`)에서 센다 — 다면평가 '학생(학부모) 상담실적' 칸.

  python counsel_count.py                 # 기준일 = 다음 3월 1일 → 그 앞 학년도(3/1~2월 말)
  python counsel_count.py --base 2027-03-01

선생님 기준(2026-12-17): 슈파베이스에 적힌 학생 일은 모두 학생 상담, 그중 학부모와 주고받은 일은 학부모 상담.
- 학생 상담 = 교사가 적은 기록(직접메모·음성메모 등). 학생이 낸 과제(출처 '학생직접제출')는 뺀다.
- 학부모 상담 = ① 학기초 '(부모님 제공)' 기록 ② 학부모·보호자와 연락·통화·문자·면담한 기록.
  "가정 연락 필요", "사전 연락 없이"처럼 연락을 안 한 말은 세지 않는다.
- 읽기만 한다. 화면·파일에는 건수와 날짜만 남기고 학생 이름·내용은 남기지 않는다.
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


def names(rec: dict) -> list[str]:
    v = rec.get(NAME_COL)
    if isinstance(v, list):
        return [str(x) for x in v if x]
    return [x for x in re.split(r"[,\s/]+", str(v or "")) if x and x != "None"]


def summarize(rows: list[dict], frm: str, to: str) -> dict:
    cur = [r for r in rows if frm <= str(r.get("날짜") or "")[:10] < to and r.get("출처") != STUDENT_SUBMIT]
    given = sorted(str(r["날짜"])[:10] for r in cur if parent_kind(r) == "제공")
    contact = sorted(str(r["날짜"])[:10] for r in cur if parent_kind(r) == "연락")
    mid = f"{frm[:4]}-08-01"
    return {
        "기간": f"{frm}~{to} 전날",
        "학생상담": len(cur),
        "학생상담_학생수": len({n for r in cur for n in names(r)}),
        "학생상담_학기별": {"1학기": sum(1 for r in cur if str(r["날짜"])[:10] < mid),
                        "여름방학·2학기": sum(1 for r in cur if str(r["날짜"])[:10] >= mid)},
        "학부모상담": len(given) + len(contact),
        "학부모_학기초제공": len(given),
        "학부모_연락": len(contact),
        "학부모_연락_날짜": contact,
        "뺀것": {"학생직접제출": sum(1 for r in rows if frm <= str(r.get("날짜") or "")[:10] < to and r.get("출처") == STUDENT_SUBMIT)},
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
    a = ap.parse_args()
    frm, to = school_year(dt.date.fromisoformat(a.base))
    s = summarize(read_table(), frm, to)
    path = data_dir(SKILL) / "내정보.json"
    me = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    me["상담_올해"] = s
    path.write_text(json.dumps(me, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{s['기간']}: 학생 상담 {s['학생상담']}건(학생 {s['학생상담_학생수']}명, {s['학생상담_학기별']}), "
          f"학부모 상담 {s['학부모상담']}건(학기초 부모님 제공 {s['학부모_학기초제공']} + 연락 {s['학부모_연락']} {s['학부모_연락_날짜']}). "
          f"뺀 것: 학생직접제출 {s['뺀것']['학생직접제출']}건 → {path.name} '상담_올해'")


if __name__ == "__main__":
    main()
