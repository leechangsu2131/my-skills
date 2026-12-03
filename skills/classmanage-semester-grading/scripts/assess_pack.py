"""수행평가 결과가 없는 항목을 HTML 평가(HomePage 단원평가)로 만들기 위한 작업 꾸러미.

  python assess_pack.py [--term 2026-2] [--no-convert] [--no-zip]

평가계획.json 에서 건너뛰지 않은 항목 중 단원평가·교사 결과가 모자란 항목을 골라
  <작업 폴더>/수행평가_HTML/
    00_현황.md                 항목별: 새로 만들 것 / 이미 있는 HTML(응시만) / 실기(관찰)
    01_에이전트_프롬프트.md      HomePage `unit-test-html-builder-light` 를 쓰는 에이전트에게 그대로 주는 지시
    <시험id>/항목.md             성취기준·평가 요소·방법·학교 단계 기준·시기
    <시험id>/원본/               CD 에서 복사한 평가지(hwp·pdf)
    <시험id>/pdf/                한글로 만든 PDF(문항 모양·그림을 보는 기준 — 한글 직접 변환이 품질이 가장 좋음)
    <시험id>/hwpx/               한글로 바꾼 hwpx(빌더 입력 형식 — 그림 꺼내기·글)
    <시험id>/글/                 평가지에서 뽑은 글(.txt)
    수행평가_HTML_<날짜>.zip      위 전부를 묶은 것 — claude.ai "깃랩" 프로젝트 새 대화에 첨부
한글 변환(pdf·hwpx)은 한글 자동화 보안 모듈이 등록된 PC 에서만 한다(아니면 파일마다 '접근 허용' 창). 한글을 한 번 띄워 전부 바꾼다.
를 만든다. 항목별 평가지·시험 id 는 평가계획.json 의 `materials`·`html_test` 를 따른다(고친 것이 그대로 반영).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from common import read_json, resolve_term, setting, term_label, work_dir

KIND_REAL = ("실기",)


def hwp_security_module() -> str | None:
    """한글 자동화 보안 모듈(FilePathCheckerModule)이 이 PC 레지스트리에 등록돼 있으면 그 경로. 읽기만 한다.
    등록이 없으면 한글이 파일을 열 때마다 '접근 허용' 확인 창을 띄운다 → 그때는 변환하지 않는다."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HNC\HwpAutomation\Modules") as k:
            path = winreg.QueryValueEx(k, "FilePathCheckerModule")[0]
        return path if Path(path).exists() else None
    except OSError:
        return None


HANGUL_PS = r"""
$jobs = Get-Content -Raw -Encoding UTF8 $args[0] | ConvertFrom-Json
$h = New-Object -ComObject HWPFrame.HwpObject
try {
  $null = $h.RegisterModule('FilePathCheckDLL', 'FilePathCheckerModule')
  $h.XHwpWindows.Item(0).Visible = $false
  foreach ($j in $jobs) {
    if ($h.Open($j.src, '', 'forceopen:true')) {
      foreach ($o in $j.outs) { $null = $h.SaveAs($o.dst, $o.fmt, '') }
      $null = $h.Clear(1)
    }
  }
} finally { $null = $h.Clear(1); $h.Quit() }
"""


def hangul_convert(jobs: list[tuple[Path, list[tuple[Path, str]]]]) -> None:
    """한글을 한 번 띄워 [(원본, [(대상, 'HWPX'|'PDF'), …]), …] 을 모두 바꾼다. 창은 숨긴다."""
    import json
    import tempfile
    if not jobs:
        return
    with tempfile.TemporaryDirectory() as tmp:
        js = Path(tmp) / "jobs.json"
        js.write_text(json.dumps([{"src": str(s), "outs": [{"dst": str(d), "fmt": f} for d, f in outs]} for s, outs in jobs],
                                 ensure_ascii=False), encoding="utf-8")
        ps1 = Path(tmp) / "convert.ps1"
        ps1.write_text(HANGUL_PS, encoding="utf-8-sig")  # PowerShell 5.1 은 BOM 이 있어야 UTF-8 로 읽음
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1), str(js)],
                       capture_output=True, timeout=60 + 30 * len(jobs))


def tools_dir() -> Path | None:
    """단원평가 빌더 도구(unit-test-light) 사본 위치. 설정 UNIT_TEST_TOOLS, 없으면 구글드라이브 Skill 폴더."""
    import os
    env = setting("UNIT_TEST_TOOLS")
    cands = [Path(os.path.expandvars(env))] if env else []
    cands += [Path(r"G:\내 드라이브\Skill\unit-test-light")]
    return next((c for c in cands if (c / "build.py").exists() and (c / "templates" / "student.html").exists()), None)


def make_zip(out: Path, names: list[str]) -> Path:
    import zipfile
    from datetime import date
    z = out / f"수행평가_HTML_{date.today():%Y%m%d}.zip"
    tools = tools_dir()
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in ("00_현황.md", "01_에이전트_프롬프트.md"):
            zf.write(out / f, f)
        if tools:  # 빌더 도구도 함께 — 어느 claude.ai 대화에서나 쓸 수 있게
            for f in sorted(tools.rglob("*")):
                if f.is_file() and f.name != "config.json":
                    zf.write(f, "unit-test-light/" + f.relative_to(tools).as_posix())
        for name in names:
            for f in sorted((out / name).rglob("*")):
                if f.is_file():
                    zf.write(f, f.relative_to(out).as_posix())
    return z


def needs_html(item: dict, levels: list[dict], n: int) -> bool:
    got = sum(1 for r in levels if r["subject"] == item["subject"] and r["code"] == item["code"] and r["kind"] in ("측정", "교사"))
    return got < n * 0.8


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--term")
    ap.add_argument("--no-convert", action="store_true", help="한글 변환(pdf·hwpx) 생략")
    ap.add_argument("--no-zip", action="store_true", help="zip 으로 묶지 않음")
    args = ap.parse_args()
    term = resolve_term(args.term)
    if not args.no_convert and not hwp_security_module():
        print("[변환 생략] 한글 보안 모듈이 등록되지 않아 pdf·hwpx 로 바꾸지 않습니다(바꾸면 파일마다 '접근 허용' 창이 뜸).\n"
              "  hwp 원본과 뽑은 글만 넣습니다 — 에이전트는 LibreOffice+H2Orestart 로 hwp 도 엽니다. 등록 방법은 SKILL.md '한글 변환'.")
        args.no_convert = True
    w = work_dir(term)
    plan = read_json(w / "평가계획.json")
    ev = read_json(w / "evidence.json", {}) or {}
    levels = read_json(w / "levels.json", []) or []
    if not plan:
        raise SystemExit("평가계획.json 이 없습니다 — plan.py init 먼저")
    from find_materials import default_root, extract_text
    root = default_root()
    n = len(ev.get("roster", []))
    out = w / "수행평가_HTML"
    out.mkdir(exist_ok=True)
    tests = ev.get("tests", {})

    rows, new = [], []
    for it in (i for i in plan["items"] if not i.get("skip") and needs_html(i, levels, n)):
        test = it.get("html_test") or ""
        real = any(k in (it.get("method") or "") for k in KIND_REAL) and not it.get("materials")
        if test and test in tests:
            t = tests[test]
            kind = f"이미 있음 — 학생 응시만(제출 {t['submitted']}·채점 {t['graded']})"
        elif test:
            kind = "새로 만들기"
            new.append(it)
        elif real or it["subject"] in ("음악", "미술", "체육"):
            kind = "실기 — 관찰 결과를 단계배정표에(감상 부분만 HTML 가능)"
        else:
            kind = "평가지 찾기 필요(materials·html_test 를 평가계획.json 에)"
        rows.append((it, test, kind))

    jobs = []
    for it in new:
        d = out / it["html_test"]
        (d / "원본").mkdir(parents=True, exist_ok=True)
        (d / "글").mkdir(exist_ok=True)
        if not args.no_convert:
            (d / "hwpx").mkdir(exist_ok=True)
            (d / "pdf").mkdir(exist_ok=True)
        for rel in it.get("materials") or []:
            src = root / rel
            if not src.exists():
                print(f"  ⚠ 없음: {rel}")
                continue
            shutil.copy2(src, d / "원본" / src.name)
            try:
                (d / "글" / (src.stem + ".txt")).write_text(extract_text(src), encoding="utf-8")
            except SystemExit as e:
                print(f"  ⚠ 글 뽑기 못 함({src.name}): {e}")
            if args.no_convert:
                continue
            if src.suffix.lower() in (".hwp", ".hwpx"):
                outs = [(d / "pdf" / (src.stem + ".pdf"), "PDF")]
                if src.suffix.lower() == ".hwp":
                    outs.append((d / "hwpx" / (src.stem + ".hwpx"), "HWPX"))
                jobs.append((src, outs))
            elif src.suffix.lower() == ".pdf":
                shutil.copy2(src, d / "pdf" / src.name)
        L = [f"# {it['standard']}", "", f"- 과목: {it['subject']} · 영역: {it.get('area', '')} · 시기: {it.get('when', '')} · 단원: {it.get('unit', '')}",
             f"- 시험 id: `{it['html_test']}`", f"- 평가 요소(문항 topic 으로 그대로 씀): **{it.get('element', '')}**",
             f"- 수업·평가 방법: {it.get('method', '')}", "", "## 학교 평가계획의 단계 기준(나이스와 같음)", ""]
        L += [f"- **{k}**: {v}" for k, v in (it.get("level_texts") or {}).items()]
        if it.get("note"):
            L += ["", "## 교사·Claude 메모(꼭 읽기)", "", it["note"].strip()]
        L += ["", "## 자료", ""] + [f"- {Path(m).name}" for m in it.get("materials") or []]
        (d / "항목.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    if jobs:
        print(f"[한글 변환] 파일 {len(jobs)}개 → pdf·hwpx (한글을 한 번 띄워 숨긴 채로)")
        hangul_convert(jobs)
        for src, outs in jobs:
            for dst, fmt in outs:
                ok = dst.exists() and dst.stat().st_size > 0
                print(f"  {'✓' if ok else '✗'} {fmt.lower():<4} {src.name}")
    S = [f"# {term_label(term)} 수행평가 HTML 현황", "",
         "> **에이전트에게 맡기는 법**: claude.ai 프로젝트 \"깃랩\"(단원평가 도구가 있는 곳)에서 새 대화 → `수행평가_HTML_<날짜>.zip` 첨부 → "
         "아래 '맡기기' 표의 첫 메시지를 그대로 보낸다. **대화 하나 = 시험 하나**(교사 결정 2026-12-03).", "",
         "> 단원평가·교사 결과가 아직 없는 항목. '새로 만들기' 는 `01_에이전트_프롬프트.md` 와 그 폴더를 에이전트에게 준다.", "",
         "| 과목 | 성취기준 | 평가 요소 | 시기 | 할 일 | 시험 id |", "|---|---|---|---|---|---|"]
    for it, test, kind in rows:
        S.append(f"| {it['subject']} | {it['code']} | {it.get('element', '')} | {it.get('when', '')} | {kind} | {test} |")
    if new:   # 맡길 때 대화 이름을 정해 두면 현황판 카드·맡김표에서 어느 일인지 바로 보인다(util-chrome-profiles ISSUE-046)
        S += ["", "## 맡기기 — 대화 하나 = 시험 하나", "",
              "1. 현황판 그룹(예: 홈페이지) 오른쪽 클릭 → `맡김표 항목…` 에 아래 '맡김표 항목' 줄을 붙여 넣는다(한 번만). "
              "저장소 작업표에 맡은 일이 없으면 ❗, 두 번 맡으면 ⚠ 로 '내가 할 일'에 뜬다.",
              "2. ❗ 인 시험만, 빈 창에서 새 대화 → zip 첨부 → 첫 메시지 → 현황판 카드 ✎ 로 대화 이름을 아래대로.", "",
              "| 시험 id | 대화 이름 | 첫 메시지 |", "|---|---|---|"]
        for it in new:
            S.append(f"| {it['html_test']} | {chat_name(it)} | {first_message(it)} |")
        S += ["", "맡김표 항목:", "", "```"] + [it["html_test"] for it in new] + ["```"]
    (out / "00_현황.md").write_text("\n".join(S) + "\n", encoding="utf-8")
    (out / "01_에이전트_프롬프트.md").write_text(prompt(term, new), encoding="utf-8")
    print(f"[완료] {out} — 새로 만들기 {len(new)}개, 전체 {len(rows)}개")
    if new and not args.no_zip:
        z = make_zip(out, [i["html_test"] for i in new])
        print(f"[zip] {z.name} ({z.stat().st_size / 1024 / 1024:.1f}MB)" + ("" if tools_dir() else " — 빌더 도구 사본을 찾지 못해 도구는 빠짐(설정 UNIT_TEST_TOOLS)"))


def chat_name(it: dict) -> str:
    """맡긴 대화 이름: 시험 id 를 넣어 현황판 맡김표·저장소 작업표와 한눈에 맞춰 보게."""
    return f"수행평가 {it['html_test']} {it['subject']}"


def first_message(it: dict) -> str:
    return (f"zip 안 01_에이전트_프롬프트.md 대로, 이 대화는 `{it['html_test']}` 하나만. "
            "시작 전에 저장소 docs/TASKS.md 에서 이 시험 id 를 찾아 이미 맡은 일이 있으면 만들지 말고 알려 줘.")


def prompt(term: str, items: list[dict]) -> str:
    lst = "\n".join(f"| `{i['html_test']}` | {i['subject']} | {i['code']} | {i.get('element', '')} | {i.get('when', '')} | "
                    f"{', '.join(Path(m).name for m in i.get('materials') or [])} |" for i in items)
    return f"""# 수행평가 HTML 만들기 — 에이전트에게 주는 지시 ({term_label(term)})

당신은 화천초 3학년 2반 담임교사를 돕는다. 학기말 성적(나이스 교과평가, 3단계: 매우잘함/잘함/노력요함) 입력에 필요한데 아직 결과가 없는 수행평가를,
학급 홈페이지의 **HTML 단원평가**로 만들어 학생이 태블릿으로 풀게 하려 한다. 도구와 절차는 스킬 `unit-test-html-builder-light`
(학생용 HTML + 오답노트 + Supabase 문항 기준표)를 그대로 따른다 — 특히 "시험지 HTML 먼저 → 교사 OK → Supabase" 순서를 지킨다.

## 0. 도구
- **빌더 도구는 이 zip 의 `unit-test-light/` 폴더에 들어 있다**(claude.ai 프로젝트 "깃랩 웹페이지 관리" 문서의 사본 + 배포본의 서술형 칸 제목 `labels`·글자 칸 `kb:"text"` 기능을 합친 판, `README_사본.md` 참고). 작업 폴더에 풀어 그대로 쓴다: `KNOWHOW.md` 를 먼저 읽고 `tests/<시험id>.json` 을 만든 뒤 `python3 build.py --review --time 40`.
- `config.json` 은 들어 있지 않다(공개 키도 대화에 적지 않으려고). Supabase 단계에서 `config.example.json` 을 복사해 채우거나 교사에게 받는다. 확인용(`--review`) 빌드는 config 없이 된다.
- 그림이 든 기존 예시 시험(math-3-2-4-basic4 등)은 `assets/` 가 없어 다시 빌드되지 않는다 — 새 시험만 `tests/` 에 두고 빌드한다.
- 배포(홈페이지 `tests/`)할 때의 후처리(공개 스위치 `release-gate.js`, 파비콘, 로그인 정보 채우기, 교실 연결 로더)는 `README_사본.md` 대로 배포본을 보고 붙인다.

## 만들 시험
| 시험 id | 과목 | 성취기준 | 평가 요소 | 평가 시기 | 첨부 자료 |
|---|---|---|---|---|---|
{lst}

이 지시문은 zip 에 함께 들어 있다. zip 을 풀면 시험 id 마다 폴더가 있다:
- `항목.md` — 성취기준·평가 요소·방법·**학교 단계 기준**
- `pdf/` — **한글 프로그램으로 직접 만든 PDF**. 문항 배치·그림·표는 이것을 눈으로 보는 것이 기준이다(LibreOffice 렌더링보다 정확하므로 렌더링은 하지 않아도 된다).
- `hwpx/` — 같은 평가지의 hwpx. 문항 그림은 `BinData/` 에서 꺼내고, 글은 `Contents/section*.xml` 에서 읽는다.
- `글/` — 뽑은 글(.txt), `원본/` — CD 원본(hwp·pdf)
hwpx 가 없는 평가지(원본이 pdf)는 pdf 를 보고, 그림이 필요하면 pdf 쪽을 잘라 쓴다.

## 일 나누기 — 대화 하나 = 시험 하나 (교사 결정 2026-12-03)
- 이 대화에서 만드는 시험은 **교사가 첫 메시지에 적은 시험 id 하나뿐**이다. 아래 표의 다른 시험은 다른 대화가 맡는다.
- 시작하기 전에 저장소 `docs/TASKS.md` 에서 그 시험 id 를 찾는다. 이미 안 끝난 일(완료가 아닌 번호)이 있으면 새로 만들지 말고 그 번호·상태를 교사에게 알린다. 없으면 작업표 규칙대로 번호를 만들어 잡는다(할 일 칸에 시험 id 를 백틱으로 — 교사의 현황판이 그것으로 맡은 사람을 찾는다).
- 다 끝나면 **다음 시험을 제안하지 않는다**. 인계 메모(시험 id·작업 번호·배포 주소·남은 일)만 남긴다. 멈춰 있는 다른 번호를 이어받는 것은 교사가 시킬 때만.

## 이번 시험만의 규칙(스킬 규칙에 더해)
1. 이것은 **수행평가**다. 첨부 평가지가 학생용 시험지가 아니라 지도서의 '평가 내용·도달 기대 수준·평가 기준' 쪽인 경우(국어 평가자료, 도덕 평가 기준안)가 있다. 그때는 그 평가 내용과 교과서 활동에 맞춰 **문항을 새로 짓되**, 지은 문항은 확인용 빌드에서 교사에게 분명히 표시한다.
2. 모든 문항의 `topic` 은 `항목.md` 의 **평가 요소 문장을 그대로** 쓴다(한 시험 = 평가 요소 하나). 성적 처리 프로그램이 topic 으로 나이스 성취기준을 찾는다.
3. 학생 한 명의 **단계(매우잘함/잘함/노력요함)를 학교 단계 기준으로 판정할 수 있게** 문항을 짠다: 기초 확인 문항 + 적용 문항 + 서술형(`written`, `rubric` 에 학교 단계 기준을 그대로 옮김) 1~2개. 배점 합 100, 40분 이내, 문항 6~10개.
4. 3학년 수준의 쉬운 말, 특수문자 대신 한글(예: ÷ 는 수학 문항 표기에만), 그림이 필요한 문항은 평가지 hwpx 에서 꺼내 쓴다.
5. 학생 이름·번호는 시험지에 넣지 않는다(응시 화면에서 학생이 입력). 정답은 학생용 HTML 에 넣지 않는다(빌더가 제거 — grep 확인).
6. 채점을 맡을 때(LLM_GUIDE): `unit_test_item_results` 에 더해 **`unit_test_topic_results` 에 학생별 `level`(매우잘함/잘함/노력요함)** 을 학교 단계 기준으로 적고, `level_override` 는 비워 교사가 고치게 한다. 서술형 판정 근거는 `note` 에 "AI 판정, 교사 확인 필요".
7. 확인용 빌드를 보낼 때 시험마다: 지은 문항 표시, 단계 판정에 쓰일 문항, 교사가 볼 점 3가지.

## 끝나면 알려 줄 것
시험 id 별로: 만든 파일, 문항 수·배점, 지은 문항 여부, Supabase 등록 여부(`unit_test_items`·`unit_test_release`), 교사가 할 일(응시 안내, 공개 스위치는 교사가 말할 때만).
"""


if __name__ == "__main__":
    main()
