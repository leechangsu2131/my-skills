"""vault_weekly.py 시험 — 가짜 볼트로만 검증(공개 저장소라 실제 볼트 제목·내용 없음)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR))

import vault_weekly as vw  # noqa: E402


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _set_mtime_days_ago(path: Path, today: date, days_ago: int) -> None:
    import time
    dt = today - timedelta(days=days_ago)
    ts = time.mktime((dt.year, dt.month, dt.day, 12, 0, 0, 0, 0, -1))
    os.utime(path, (ts, ts))


def _make_base_vault(root: Path, today: date) -> Path:
    _write(root / "PKM_Rules" / "PKM_운용지침_v16.md", "# 운용지침 v16\n최신 판\n")
    _write(root / "PKM_Rules" / "PKM_운용지침_v15.md", "# 운용지침 v15\n이전 판\n")
    _write(root / "PKM_Rules" / "AGENTS.md", "# AGENTS\n운용지침 v16 참조\n")
    _write(root / "PKM_Rules" / "보조규칙.md", "# 보조\n여기는 운용지침 v15 를 가리킨다.\n")
    _write(root / "CLAUDE.md", "# CLAUDE\nPKM_Rules 참조\n")
    return root


# ────────────────────────── 링크 판정 (옵시디언 방식) ──────────────────────────

def test_link_resolution_obsidian_cases(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    # 1) 별명(aliases)
    _write(v / "10_NOTE" / "주제" / "알파노트.md", "---\naliases: [별명하나, \"별명 둘\"]\n---\n본문\n")
    # 2) 첨부 파일
    img = v / "asset" / "sample.png"
    img.parent.mkdir(parents=True, exist_ok=True)
    img.write_bytes(b"\x89PNG\r\n")
    # 3) NFC/NFD 한글 파일명
    nfd_name = unicodedata.normalize("NFD", "가나다노트.md")
    _write(v / "10_NOTE" / "주제" / nfd_name, "본문\n")
    # 4) 다양한 링크 문법을 가진 기준 노트
    nfc_target = unicodedata.normalize("NFC", "가나다노트")
    _write(
        v / "20_THINKING" / "연결노트.md",
        "\n".join([
            "[[별명하나]]",
            "[[별명 둘|보이는 말]]",
            "![[sample.png]]",
            "[[알파노트#소제목|표시]]",
            "[[#자기제목]]",
            f"[[{nfc_target}]]",
            "| 항목 | 설명 |",
            "| --- | --- |",
            "| 1 | [[알파노트\\|표안의별칭]] |",
            "```md",
            "[[코드블록안의없는노트]]",
            "```",
            "~~~",
            "[[틸드블록안의없는노트]]",
            "~~~",
            "인라인 코드 `[[인라인없는노트]]` 예시",
            "%% [[주석안의없는노트]] %%",
            "진짜 깨진 링크 [[정말없는노트]] 하나",
        ]),
    )
    # 5) template/ 와 reports/ 의 예시 링크는 무시
    _write(v / "template" / "양식.md", "[[템플릿예시없는노트]]\n[[알파노트]]\n")
    _write(v / "reports" / "옛보고서.md", "[[보고서예시없는노트]]\n")
    # 6) 코드블록 안에서만 가리켜지는 외톨이 노트
    _write(v / "10_NOTE" / "주제" / "외톨이노트.md", "```\n[[자기링크]]\n```\n")
    _write(v / "30_SYSTEM" / "메모.md", "```dataview\n[[외톨이노트]]\n```\n")
    # 7) Clippings & knowledge/sources
    _write(v / "Clippings" / "반영됨.md", "clip A\n")
    _write(v / "Clippings" / "미반영.md", "clip B\n")
    _write(v / "knowledge" / "index.md", "[[sources/소스연결]] [[sources/소스동료만]] [[sources/소스고립]]\n")
    _write(v / "knowledge" / "log.md", "[[sources/소스고립]]\n")
    _write(v / "knowledge" / "concepts" / "개념노트.md", "[[sources/소스연결]]\n")
    _write(v / "knowledge" / "sources" / "소스연결.md", "원본: Clippings/반영됨.md\n연결: [[소스동료만]]\n")
    _write(v / "knowledge" / "sources" / "소스동료만.md", "바깥 링크: [[연결노트]]\n")
    _write(v / "knowledge" / "sources" / "소스고립.md", "외부 연결 없음\n")
    # 8) 00_Inbox 오래된 것 vs 최근 것
    old_inbox = _write(v / "00_Inbox" / "오래된인박스.md", "내용\n")
    new_inbox = _write(v / "00_Inbox" / "최근인박스.md", "내용\n")
    _set_mtime_days_ago(old_inbox, date(2027, 1, 3), 20)
    _set_mtime_days_ago(new_inbox, date(2027, 1, 3), 5)

    idx = vw.VaultIndex(v)
    audit = vw.run_audit(idx, date(2027, 1, 3))

    broken_targets = [b["target"] for b in audit["broken_links"]]
    assert broken_targets == ["정말없는노트"]
    assert audit["counts"]["active"] == 5
    assert "10_NOTE/주제/외톨이노트.md" in audit["orphans"]
    assert "10_NOTE/주제/알파노트.md" not in audit["orphans"]
    assert "10_NOTE/주제/가나다노트.md" not in audit["orphans"]
    assert audit["un_ingested_clippings"] == ["Clippings/미반영.md"]
    assert audit["disconnected_sources"] == [
        "knowledge/sources/소스고립.md",
        "knowledge/sources/소스동료만.md",
    ]
    assert [r["key"] for r in audit["old_rule_refs"]] == ["PKM_Rules/보조규칙.md"]
    assert [s["path"] for s in audit["stale_inbox"]] == ["00_Inbox/오래된인박스.md"]


def test_code_block_info_string_with_backtick_does_not_swallow_links(tmp_path: Path):
    text = "앞줄 `code` ```아님\n[[실제링크]]\n"
    cleaned = vw.strip_code_and_comments(text)
    assert vw.extract_wikilinks(cleaned) == ["실제링크"]


# ────────────────────────── ISO 주 · 해 바뀜 · 늦게 돈 때 ──────────────────────────

def test_year_boundary_iso_week_2026_w53():
    # 2026-12-28 ~ 2027-01-03 은 ISO 2026-W53
    assert vw.format_week_id(*vw.target_week_for_date(date(2027, 1, 3))) == "2026-W53"
    # PC 가 꺼져 월요일(2027-01-04)·수요일(2027-01-06)에 늦게 돌아도 같은 2026-W53
    assert vw.format_week_id(*vw.target_week_for_date(date(2027, 1, 4))) == "2026-W53"
    assert vw.format_week_id(*vw.target_week_for_date(date(2027, 1, 6))) == "2026-W53"
    # 다음 일요일(2027-01-10)이면 2027-W01
    assert vw.format_week_id(*vw.target_week_for_date(date(2027, 1, 10))) == "2027-W01"
    dates = vw.week_dates(2026, 53)
    assert dates[0] == date(2026, 12, 28)
    assert dates[-1] == date(2027, 1, 3)
    assert len(dates) == 7


# ────────────────────────── 첫 주 · 지난주 견주기 ──────────────────────────

def test_first_week_and_week_over_week_diff(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    data_base = tmp_path / "data"
    _write(v / "10_NOTE" / "주제" / "기본노트.md", "[[없는링크1]]\n")
    _write(v / "10_NOTE" / "주제" / "연결자.md", "[[기본노트]]\n")

    pushed = []

    def fake_pub(vault, rel_path, content, msg):
        pushed.append((rel_path, content))
        return "pushed"

    # 첫 주: 2026-W52
    r1 = vw.run_weekly(
        vault=v,
        week="2026-W52",
        today=date(2026, 12, 27),
        data_base=data_base,
        ask_fn=lambda f, p, w: json.dumps({"repeated": [], "promotions": [], "resurfaced": []}),
        publish_fn=fake_pub,
    )
    assert r1["status"] == "pushed"
    assert r1["diff"]["first_week"] is True
    assert "첫 점검(기준 기록)" in pushed[0][1]
    assert "## 2. 노트로 올려 볼 만한 것" not in pushed[0][1]

    # 변화 없는 둘째 주: 2026-W53
    r2 = vw.run_weekly(
        vault=v,
        week="2026-W53",
        today=date(2027, 1, 3),
        data_base=data_base,
        ask_fn=lambda f, p, w: json.dumps({"repeated": [], "promotions": [], "resurfaced": []}),
        publish_fn=fake_pub,
    )
    assert r2["diff"]["first_week"] is False
    assert "지난주와 같음(외톨이 1개)" in pushed[1][1]

    # 셋째 주(2027-W01): 새 깨진 링크와 새 외톨이 추가
    _write(v / "10_NOTE" / "주제" / "새외톨이.md", "[[새깨진링크]]\n")
    r3 = vw.run_weekly(
        vault=v,
        week="2027-W01",
        today=date(2027, 1, 10),
        data_base=data_base,
        ask_fn=lambda f, p, w: json.dumps({"repeated": [], "promotions": [], "resurfaced": []}),
        publish_fn=fake_pub,
    )
    assert "새로 깨진 링크 1개" in pushed[2][1]
    assert "새로 외톨이 노트 1개" in pushed[2][1]
    assert "1. " in pushed[2][1] and "2. " in pushed[2][1]
    assert pushed[2][0] == "daily/주간/2027-W01.md"


# ────────────────────────── 일기 없는 주 · 민감 · 비밀값 가림 ──────────────────────────

def test_no_diary_week_and_sensitive_flag_and_scrub(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    data_base = tmp_path / "data"
    # 일기가 아예 없는 주
    r_empty = vw.run_weekly(
        vault=v,
        week="2026-W53",
        today=date(2027, 1, 3),
        dry_run=True,
        data_base=data_base,
        ask_fn=lambda f, p, w: json.dumps({"repeated": [], "promotions": [], "resurfaced": []}),
    )
    txt_empty = r_empty["report_path"].read_text(encoding="utf-8")
    assert "이번 주 daily 일기가 없습니다." in txt_empty
    assert "민감: true" not in txt_empty

    # 민감 일기 + 비밀값 포함 + 민감 옛 노트(3번 제외 대상)
    fake_tok = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
    _write(
        v / "daily" / "2026-12-28.md",
        f"---\ntype: 일지\n민감: true\n---\n오늘 기록 테스트. 토큰 {fake_tok}\n",
    )
    sens_old = _write(v / "10_NOTE" / "자기" / "민감옛노트.md", "---\n민감: true\n---\n사적인 이야기\n")
    ok_old = _write(v / "10_NOTE" / "자기" / "일반옛노트.md", "---\n민감: false\n---\n기록 습관 이야기\n")
    _set_mtime_days_ago(sens_old, date(2027, 1, 3), 100)
    _set_mtime_days_ago(ok_old, date(2027, 1, 3), 100)

    seen_input = []

    def fake_ask(file_path, prompt, work):
        seen_input.append(file_path.read_text(encoding="utf-8"))
        return json.dumps({
            "repeated": [{"text": "기록을 남겼다", "dates": ["2026-12-28"]}],
            "promotions": [{"text": "올릴 만한 생각", "dates": ["2026-12-28"]}],
            "resurfaced": [
                {"note": "민감옛노트", "question": "절대 나오면 안 됨"},
                {"note": "일반옛노트", "question": "다시 이어 볼까요?"},
            ],
        })

    r_sens = vw.run_weekly(
        vault=v,
        week="2026-W53",
        today=date(2027, 1, 3),
        dry_run=True,
        data_base=data_base,
        ask_fn=fake_ask,
    )
    # 비밀값은 Gemini 입력 전에 가려진다
    assert fake_tok not in seen_input[0]
    assert "[비밀값 가림]" in seen_input[0]
    # 민감 옛 노트는 후보 목록 자체에 들지 않는다
    assert "민감옛노트" not in seen_input[0]
    report = r_sens["report_path"].read_text(encoding="utf-8")
    assert "민감: true" in report
    sec3 = report.split("## 3. 다시 꺼내 본 옛 메모", 1)[1].split("## 4. 볼트 점검", 1)[0]
    assert "민감옛노트" not in sec3
    assert "[[일반옛노트]] — 다시 이어 볼까요?" in sec3
    assert "## 2. 노트로 올려 볼 만한 것" in report


# ────────────────────────── 90일 재노출 금지 ──────────────────────────

def test_old_note_cooldown_90_days(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    n1 = _write(v / "10_NOTE" / "주제" / "최근노출.md", "본문1\n")
    n2 = _write(v / "10_NOTE" / "주제" / "오래전노출.md", "본문2\n")
    _set_mtime_days_ago(n1, date(2027, 1, 3), 200)
    _set_mtime_days_ago(n2, date(2027, 1, 3), 200)

    idx = vw.VaultIndex(v)
    shown = {
        "10_NOTE/주제/최근노출.md": (date(2027, 1, 3) - timedelta(days=30)).isoformat(),
        "10_NOTE/주제/오래전노출.md": (date(2027, 1, 3) - timedelta(days=91)).isoformat(),
    }
    cands = vw.select_old_note_candidates(idx, [], shown, date(2027, 1, 3))
    names = [c["name"] for c in cands]
    assert "최근노출" not in names
    assert "오래전노출" in names


# ────────────────────────── AI 실패 · 없는 노트/날짜 걸러내기 ──────────────────────────

def test_ai_failure_falls_back_to_audit_only(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    _write(v / "daily" / "2026-12-28.md", "---\ntype: 일지\n---\n내용\n")
    data_base = tmp_path / "data"

    def broken_ask(f, p, w):
        raise RuntimeError("Gemini 실패 — 시간 초과")

    r = vw.run_weekly(
        vault=v,
        week="2026-W53",
        today=date(2027, 1, 3),
        dry_run=True,
        data_base=data_base,
        ask_fn=broken_ask,
    )
    txt = r["report_path"].read_text(encoding="utf-8")
    assert "AI 정리를 건너뛰었습니다" in txt
    assert "## 4. 볼트 점검" in txt


def test_verify_ai_drops_hallucinated_notes_and_wrong_dates(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    n = _write(v / "10_NOTE" / "주제" / "진짜노트.md", "내용\n")
    _set_mtime_days_ago(n, date(2027, 1, 3), 100)
    idx = vw.VaultIndex(v)
    cands = vw.select_old_note_candidates(idx, [], {}, date(2027, 1, 3))

    raw = {
        "repeated": [
            {"text": "정상 줄", "dates": ["2026-12-28"]},
            {"text": "다른 주 날짜", "dates": ["2026-12-20"]},
            {"text": "본문에 [[없는노트]] 포함", "dates": ["2026-12-28"]},
            {"text": "본문에 [[2026-12-20]] 포함", "dates": ["2026-12-28"]},
        ],
        "promotions": [
            {"text": "잘못된 승격", "dates": ["2026-12-29"]},  # 그 날 일기 없음
        ],
        "resurfaced": [
            {"note": "없는옛노트", "question": "물음1?"},
            {"note": "진짜노트", "question": "물음2?"},
        ],
    }
    res = vw.verify_ai_output(raw, idx, {"2026-12-28"}, cands, {}, date(2027, 1, 3))
    assert [x["text"] for x in res["repeated"]] == ["정상 줄"]
    assert res["promotions"] == []
    assert [x["name"] for x in res["resurfaced"]] == ["진짜노트"]
    assert res["dropped"] == 5


# ────────────────────────── 기존 파일 보존 · worktree 발행 · 예약 XML ──────────────────────────

def test_existing_weekly_file_is_never_overwritten(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    existing = _write(v / "daily" / "주간" / "2026-W53.md", "선생님이 직접 쓴 글\n")
    called = []

    r = vw.run_weekly(
        vault=v,
        week="2026-W53",
        today=date(2027, 1, 3),
        data_base=tmp_path / "data",
        publish_fn=lambda *a: called.append(a) or "pushed",
    )
    assert r["status"] == "exists_local"
    assert called == []
    assert existing.read_text(encoding="utf-8") == "선생님이 직접 쓴 글\n"


def test_publish_to_vault_uses_temp_worktree_and_leaves_main_untouched(tmp_path: Path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True)
    vault = tmp_path / "vault"
    subprocess.run(["git", "clone", str(origin), str(vault)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(vault), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(vault), "config", "user.name", "Test"], check=True)
    _write(vault / "README.md", "init\n")
    subprocess.run(["git", "-C", str(vault), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(vault), "commit", "-m", "init"], check=True)
    subprocess.run(["git", "-C", str(vault), "push", "-u", "origin", "main"], check=True, capture_output=True)

    # 선생님이 볼트 작업 폴더에서 다른 가지를 보고 있어도 건드리지 않는다
    subprocess.run(["git", "-C", str(vault), "checkout", "-b", "user-branch"], check=True, capture_output=True)
    head_before = subprocess.run(["git", "-C", str(vault), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

    status = vw.publish_to_vault(vault, "daily/주간/2026-W53.md", "# test\n", "weekly: 2026-W53")
    assert status == "pushed"

    # 볼트 작업 폴더의 브랜치·HEAD 그대로, worktree 정리됨
    branch_after = subprocess.run(["git", "-C", str(vault), "branch", "--show-current"], check=True, capture_output=True, text=True).stdout.strip()
    head_after = subprocess.run(["git", "-C", str(vault), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    wt_list = subprocess.run(["git", "-C", str(vault), "worktree", "list"], check=True, capture_output=True, text=True).stdout.strip().splitlines()
    assert branch_after == "user-branch"
    assert head_after == head_before
    assert len(wt_list) == 1

    # origin/main 에는 새 파일이 있음
    show = subprocess.run(["git", "-C", str(origin), "show", "main:daily/주간/2026-W53.md"], check=True, capture_output=True, text=True, encoding="utf-8")
    assert show.stdout == "# test\n"

    # 같은 주 다시 올리려 하면 덮지 않고 exists_remote
    status2 = vw.publish_to_vault(vault, "daily/주간/2026-W53.md", "# overwrite\n", "weekly: retry")
    assert status2 == "exists_remote"
    show2 = subprocess.run(["git", "-C", str(origin), "show", "main:daily/주간/2026-W53.md"], check=True, capture_output=True, text=True, encoding="utf-8")
    assert show2.stdout == "# test\n"


def test_schedule_xml_sunday_start_when_available_pythonw(capsys):
    xml = vw.build_schedule_xml(Path(r"C:\Python313\pythonw.exe"), Path(r"C:\repo\my-skills\skills\personal-obsidansystem-main\vault_weekly.py"))
    assert "<Sunday />" in xml
    assert "T21:40:00" in xml
    assert "<StartWhenAvailable>true</StartWhenAvailable>" in xml
    assert "<RestartOnFailure>" in xml
    assert "<Interval>PT30M</Interval>" in xml
    assert "<Count>3</Count>" in xml
    assert "pythonw.exe" in xml
    assert "run --quiet" in xml
    assert vw.schedule_task(print_only=True) == 0
    out = capsys.readouterr().out
    assert r"my-skills\볼트 주간 점검" in out
    assert "wt-t308" not in out


# ────────────────────────── 검토 회귀 시험 (1~5번) ──────────────────────────

def test_weekly_note_does_not_pollute_next_week_counts(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    _write(v / "10_NOTE" / "주제" / "외톨이.md", "본문\n")
    _write(v / "10_NOTE" / "주제" / "옛메모.md", "본문\n")
    _write(v / "Clippings" / "클립미반영.md", "clip\n")
    _write(v / "knowledge" / "sources" / "미연결소스.md", "source\n")
    _write(v / "10_NOTE" / "주제" / "깨진링크노트.md", "[[정말없는대상]]\n")
    _write(v / "daily" / "2026-12-28.md", "---\ntype: 일지\n---\n일기\n")

    before = vw.run_audit(vw.VaultIndex(v), date(2026, 12, 27))

    # 지난주 주간 점검 장이 외톨이·옛 메모·클리핑·미연결 source·깨진 링크를 모두 링크하고 있어도
    _write(
        v / "daily" / "주간" / "2026-W52.md",
        "\n".join([
            "---",
            "type: 주간점검",
            "---",
            "- [[외톨이]] [[옛메모]] [[클립미반영]] [[미연결소스]] [[깨진링크노트]]",
            "- `[[정말없는대상]]` `[[주간안의새깨진]]`",
            f"- {vw._inline_code('[[백틱`포함깨진]]')}",
        ]),
    )

    idx_after = vw.VaultIndex(v)
    after = vw.run_audit(idx_after, date(2027, 1, 3))
    dailies, _ = vw.collect_week_dailies(idx_after, vw.week_dates(2026, 53))

    assert after["counts"] == before["counts"]
    assert "10_NOTE/주제/외톨이.md" in after["orphans"]
    assert "10_NOTE/주제/옛메모.md" in after["orphans"]
    assert after["un_ingested_clippings"] == ["Clippings/클립미반영.md"]
    assert after["disconnected_sources"] == ["knowledge/sources/미연결소스.md"]
    assert [b["target"] for b in after["broken_links"]] == ["정말없는대상"]
    assert [d["date"] for d in dailies] == ["2026-12-28"]
    assert not any(r.startswith("daily/주간/") for r in idx_after.active_notes())

    # 주간 점검 장의 깨진 링크 글(백틱 포함 포함)은 옵시디언 본문 파서 기준으로 링크로 잡히지 않아야 함
    weekly_body = vw.strip_code_and_comments(idx_after.md_body["daily/주간/2026-W52.md"])
    assert vw.extract_wikilinks(weekly_body) == ["외톨이", "옛메모", "클립미반영", "미연결소스", "깨진링크노트"]


def test_source_connected_via_concept_or_active_incoming_only(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    _write(v / "10_NOTE" / "주제" / "정본.md", "[[sources/정본연결]]\n")
    _write(v / "knowledge" / "concepts" / "개념.md", "[[sources/개념연결]]\n")
    _write(v / "knowledge" / "sources" / "정본연결.md", "a\n")
    _write(v / "knowledge" / "sources" / "개념연결.md", "b\n")
    _write(v / "knowledge" / "sources" / "바깥만가리킴.md", "[[정본]] [[sources/동료만]]\n")
    _write(v / "knowledge" / "sources" / "동료만.md", "[[sources/바깥만가리킴]]\n")

    audit = vw.run_audit(vw.VaultIndex(v), date(2027, 1, 3))
    assert audit["disconnected_sources"] == [
        "knowledge/sources/동료만.md",
        "knowledge/sources/바깥만가리킴.md",
    ]


def test_publish_retries_on_concurrent_push_and_respects_exists_remote(tmp_path: Path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True)
    vault = tmp_path / "vault"
    other = tmp_path / "other"
    subprocess.run(["git", "clone", str(origin), str(vault)], check=True, capture_output=True)
    subprocess.run(["git", "clone", str(origin), str(other)], check=True, capture_output=True)
    for repo in (vault, other):
        subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    _write(vault / "README.md", "init\n")
    subprocess.run(["git", "-C", str(vault), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(vault), "commit", "-m", "init"], check=True)
    subprocess.run(["git", "-C", str(vault), "push", "-u", "origin", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(other), "pull", "origin", "main"], check=True, capture_output=True)

    orig_run_quiet = vw._run_quiet
    injected = {"done": False}

    def run_with_race(cmd, cwd=None, timeout=60):
        if "push" in cmd and not injected["done"]:
            injected["done"] = True
            _write(other / "concurrent.md", "other worker\n")
            subprocess.run(["git", "-C", str(other), "add", "concurrent.md"], check=True)
            subprocess.run(["git", "-C", str(other), "commit", "-m", "concurrent"], check=True)
            subprocess.run(["git", "-C", str(other), "push", "origin", "main"], check=True, capture_output=True)
        return orig_run_quiet(cmd, cwd=cwd, timeout=timeout)

    orig_attr = vw._run_quiet
    vw._run_quiet = run_with_race
    try:
        status = vw.publish_to_vault(vault, "daily/주간/2026-W52.md", "# w52\n", "weekly: W52", retry_wait=0)
    finally:
        vw._run_quiet = orig_attr
    assert status == "pushed"
    assert injected["done"] is True
    show = subprocess.run(["git", "-C", str(origin), "show", "main:daily/주간/2026-W52.md"], check=True, capture_output=True, text=True, encoding="utf-8")
    assert show.stdout == "# w52\n"
    show_other = subprocess.run(["git", "-C", str(origin), "show", "main:concurrent.md"], check=True, capture_output=True, text=True, encoding="utf-8")
    assert show_other.stdout == "other worker\n"

    # 재시도 직전 다른 작업자가 같은 주간 파일을 먼저 올렸으면 exists_remote 로 끝내고 덮지 않음
    injected2 = {"done": False}

    def run_with_same_file_race(cmd, cwd=None, timeout=60):
        if "push" in cmd and not injected2["done"]:
            injected2["done"] = True
            subprocess.run(["git", "-C", str(other), "pull", "origin", "main"], check=True, capture_output=True)
            _write(other / "daily" / "주간" / "2026-W53.md", "# winner\n")
            subprocess.run(["git", "-C", str(other), "add", "--", "daily/주간/2026-W53.md"], check=True)
            subprocess.run(["git", "-C", str(other), "commit", "-m", "winner"], check=True)
            subprocess.run(["git", "-C", str(other), "push", "origin", "main"], check=True, capture_output=True)
        return orig_run_quiet(cmd, cwd=cwd, timeout=timeout)

    vw._run_quiet = run_with_same_file_race
    try:
        status2 = vw.publish_to_vault(vault, "daily/주간/2026-W53.md", "# loser\n", "weekly: W53", retry_wait=0)
    finally:
        vw._run_quiet = orig_attr
    assert status2 == "exists_remote"
    show_win = subprocess.run(["git", "-C", str(origin), "show", "main:daily/주간/2026-W53.md"], check=True, capture_output=True, text=True, encoding="utf-8")
    assert show_win.stdout == "# winner\n"


def test_failed_publish_does_not_mutate_state_or_snapshot(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    old = _write(v / "10_NOTE" / "주제" / "옛노트.md", "내용\n")
    _set_mtime_days_ago(old, date(2027, 1, 3), 100)
    data_base = tmp_path / "data"

    def fail_pub(*_args):
        raise RuntimeError("네트워크 끊김")

    with pytest.raises(RuntimeError, match="네트워크 끊김"):
        vw.run_weekly(
            vault=v,
            week="2026-W53",
            today=date(2027, 1, 3),
            data_base=data_base,
            ask_fn=lambda f, p, w: json.dumps({
                "repeated": [],
                "promotions": [],
                "resurfaced": [{"note": "옛노트", "question": "다시 볼까요?"}],
            }),
            publish_fn=fail_pub,
        )

    assert not (data_base / "weekly" / "state.json").exists()
    assert not (data_base / "weekly" / "snapshots" / "2026-W53.json").exists()


def test_run_quiet_disables_git_prompts_and_hides_window(monkeypatch):
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["env"] = kwargs["env"]
        captured["creationflags"] = kwargs["creationflags"]
        captured["stdin"] = kwargs["stdin"]
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    vw._run_quiet(["git", "status"])
    assert captured["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert captured["env"]["GCM_INTERACTIVE"] == "never"
    assert captured["stdin"] is subprocess.DEVNULL
    assert captured["creationflags"] == vw.CREATE_NO_WINDOW


def test_main_headless_pythonw_returns_nonzero_on_failure(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    monkeypatch.setattr(vw, "weekly_data_dir", lambda base=None: tmp_path / "weekly")

    def boom(**_kw):
        raise RuntimeError("push 거절")

    monkeypatch.setattr(vw, "run_weekly", boom)
    rc = vw.main(["run", "--quiet", "--vault", str(tmp_path)])
    assert rc == 1
    log_text = (tmp_path / "weekly" / "log.txt").read_text(encoding="utf-8")
    assert "push 거절" in log_text


def test_git_first_added_dates_handles_korean_filename(tmp_path: Path):
    v = tmp_path / "vault"
    v.mkdir()
    subprocess.run(["git", "init", str(v)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(v), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(v), "config", "user.name", "Test"], check=True)
    _write(v / "00_Inbox" / "한글인박스메모.md", "내용\n")
    subprocess.run(["git", "-C", str(v), "add", "--", "00_Inbox/한글인박스메모.md"], check=True)
    env = {**os.environ, "GIT_AUTHOR_DATE": "2026-12-01T10:00:00+09:00", "GIT_COMMITTER_DATE": "2026-12-01T10:00:00+09:00"}
    subprocess.run(["git", "-C", str(v), "commit", "-m", "add korean"], check=True, env=env)

    got = vw.git_first_added_dates(v, ("00_Inbox",))
    assert got.get("00_Inbox/한글인박스메모.md") == date(2026, 12, 1)


def test_second_week_shows_changes_first_and_summary_line(tmp_path: Path):
    v = _make_base_vault(tmp_path / "vault", date(2027, 1, 3))
    data_base = tmp_path / "data"
    _write(v / "10_NOTE" / "주제" / "기본노트.md", "[[옛깨진링크]]\n")
    _write(v / "10_NOTE" / "주제" / "연결자.md", "[[기본노트]]\n")
    pushed = []

    def fake_pub(vault, rel_path, content, msg):
        pushed.append(content)
        return "pushed"

    vw.run_weekly(
        vault=v, week="2026-W52", today=date(2026, 12, 27), data_base=data_base,
        ask_fn=lambda f, p, w: json.dumps({"repeated": [], "promotions": [], "resurfaced": []}),
        publish_fn=fake_pub,
    )
    _write(v / "10_NOTE" / "주제" / "새외톨이.md", "[[새깨진링크]]\n")
    _write(v / "Clippings" / "새클리핑.md", "clip\n")
    vw.run_weekly(
        vault=v, week="2026-W53", today=date(2027, 1, 3), data_base=data_base,
        ask_fn=lambda f, p, w: json.dumps({"repeated": [], "promotions": [], "resurfaced": []}),
        publish_fn=fake_pub,
    )
    w2 = pushed[1]
    assert "1. 새로 깨진 링크 1개" in w2
    assert "2. 새로 외톨이 노트 1개" in w2
    assert "3. 새로 위키 미반영 Clippings 1개" in w2
    assert "나머지(전체): 활성 3 · 깨진 링크 2 · 외톨이 2" in w2
    assert w2.index("새로 깨진 링크") < w2.index("나머지(전체):")


def test_publish_commits_without_git_author_config(tmp_path: Path, monkeypatch):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True)
    seed = tmp_path / "seed"
    subprocess.run(["git", "clone", str(origin), str(seed)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(seed), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(seed), "config", "user.name", "Test"], check=True)
    _write(seed / "README.md", "init\n")
    subprocess.run(["git", "-C", str(seed), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(seed), "commit", "-m", "init"], check=True)
    subprocess.run(["git", "-C", str(seed), "push", "-u", "origin", "main"], check=True, capture_output=True)

    # user.name / user.email 이 없는 볼트·전역 환경에서도 임시 커밋이 성공해야 한다
    vault = tmp_path / "vault"
    subprocess.run(["git", "clone", str(origin), str(vault)], check=True, capture_output=True)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty.gitconfig"))
    monkeypatch.delenv("GIT_AUTHOR_NAME", raising=False)
    monkeypatch.delenv("GIT_AUTHOR_EMAIL", raising=False)
    monkeypatch.delenv("GIT_COMMITTER_NAME", raising=False)
    monkeypatch.delenv("GIT_COMMITTER_EMAIL", raising=False)

    status = vw.publish_to_vault(vault, "daily/주간/2026-W52.md", "# ok\n", "weekly: W52", retry_wait=0)
    assert status == "pushed"
    show = subprocess.run(["git", "-C", str(origin), "show", "main:daily/주간/2026-W52.md"], check=True, capture_output=True, text=True, encoding="utf-8")
    assert show.stdout == "# ok\n"
    # 볼트 로컬 설정은 건드리지 않는다
    assert subprocess.run(["git", "-C", str(vault), "config", "--local", "--get", "user.name"], capture_output=True).returncode != 0
