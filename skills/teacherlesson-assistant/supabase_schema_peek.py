"""Supabase 의 표·열 '이름'만 보여 준다(행 데이터는 읽지도 출력하지도 않는다).

용도: 학생 명단(반·번호·이름) 표가 어느 표·어느 열인지 찾기(ISSUE-038 ①). 교사 PC 에서 한 번 실행:
    python supabase_schema_peek.py              # 명단 같아 보이는 표만
    python supabase_schema_peek.py --all        # 모든 표
    python supabase_schema_peek.py --find 학생 반   # 찾을 낱말을 직접 지정

접속 정보는 중앙 .env(SUPABASE_URL·SUPABASE_SERVICE_ROLE_KEY)에서 읽고, 화면·파일에 출력하지 않는다.
읽는 곳은 PostgREST 의 구조 설명(GET /rest/v1/) 하나뿐이다.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))

DEFAULT_WORDS = ("student", "pupil", "roster", "class", "member", "학생", "명단", "반")
NAME_HINTS = ("name", "이름", "성명")
NUMBER_HINTS = ("number", "num", "no", "번호", "번")
CLASS_HINTS = ("class", "grade", "반", "학년")


def extract_tables(spec: dict) -> dict[str, list[str]]:
    """PostgREST 구조 설명(OpenAPI)에서 {표 이름: [열 이름, ...]} 만 뽑는다."""
    defs = spec.get("definitions") or (spec.get("components") or {}).get("schemas") or {}
    return {t: sorted((d or {}).get("properties", {})) for t, d in defs.items()}


def pick_tables(tables: dict[str, list[str]], words=DEFAULT_WORDS) -> dict[str, list[str]]:
    """표 이름이나 열 이름에 찾는 낱말이 들어 있는 표만 고른다(대소문자 무시)."""
    ws = [w.lower() for w in words]
    return {t: c for t, c in tables.items() if any(w in t.lower() or any(w in x.lower() for x in c) for w in ws)}


def _hit(col: str, hint: str) -> bool:
    """영어 힌트는 낱말 단위로만 맞춘다('no' 가 'note' 에 걸리지 않게), 한글 힌트는 포함 여부."""
    if not hint.isascii():
        return hint in col
    return any(t == hint or (len(hint) >= 3 and t.startswith(hint)) for t in re.split(r"[^a-z0-9]+", col.lower()))


def column_hints(cols: list[str]) -> dict[str, list[str]]:
    pick = lambda hints: [c for c in cols if any(_hit(c, h) for h in hints)]
    return {"이름 같은 열": pick(NAME_HINTS), "번호 같은 열": pick(NUMBER_HINTS), "반·학년 같은 열": pick(CLASS_HINTS)}


def fetch_spec() -> dict:
    from skill_env import load_env
    load_env()
    url = (os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not url or not key:
        raise SystemExit("중앙 .env 에 SUPABASE_URL 과 SUPABASE_SERVICE_ROLE_KEY 가 필요합니다.")
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        pass
    import requests
    r = requests.get(f"{url}/rest/v1/", headers={"apikey": key, "Authorization": f"Bearer {key}"}, timeout=30)
    if not r.ok:
        raise SystemExit(f"구조 설명을 못 읽었어요 (상태 {r.status_code}). 키 권한이나 주소를 확인하세요.")
    return r.json()


def render(tables: dict[str, list[str]]) -> str:
    if not tables:
        return "찾는 낱말이 든 표가 없어요. --all 로 모든 표를 보거나 --find 로 낱말을 바꿔 보세요."
    out = []
    for t in sorted(tables):
        cols = tables[t]
        out.append(f"■ {t}  ({len(cols)}열)\n   열: {', '.join(cols)}")
        for label, found in column_hints(cols).items():
            if found:
                out.append(f"   {label}: {', '.join(found)}")
    return "\n".join(out)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Supabase 표·열 이름만 보기(행 데이터는 읽지 않음)")
    ap.add_argument("--all", action="store_true", help="모든 표 보기")
    ap.add_argument("--find", nargs="+", metavar="낱말", help="표·열 이름에서 찾을 낱말")
    a = ap.parse_args(argv)
    tables = extract_tables(fetch_spec())
    if not a.all:
        tables = pick_tables(tables, tuple(a.find) if a.find else DEFAULT_WORDS)
    print(render(tables))
    print("\n(표·열 이름만 보여 줬어요. 학생 이름 같은 행 데이터는 읽지 않았어요.)")


if __name__ == "__main__":
    main()
