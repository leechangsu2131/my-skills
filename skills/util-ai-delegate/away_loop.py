"""선생님 외출 중: 작업반장 '전체 한 바퀴'를 ChatGPT(Codex)·Antigravity 계정을 돌려 가며 한 시간마다 맡긴다.

python skills/util-ai-delegate/away_loop.py [바퀴 수=12]
기록: 데이터 폴더 away\\YYYYMMDD-HHMM.log — 바퀴 시작 때 한 줄 먼저 쓰고 끝나면 결과를 덧붙인다(중간에 꺼져도 흔적이 남게).
선생님이 직접 켠다(창을 닫으면 멈춤). 처음 시험: 2026-12-12 (ISSUES.md ISSUE-004).
"""
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from delegate import _paths  # noqa: E402  데이터 폴더 위치를 delegate.py 와 같게

REPO = HERE.parents[1]
DELEGATE = HERE / "delegate.py"
PROMPT = """너는 선생님의 작업반장이다. `my-skills` 폴더의 `.agents/workflows/worker-foreman.md` 를 읽고 그대로 '전체 한 바퀴'를 돌아라(그룹 없이).
지금 선생님은 외출 중이라 몇 시간 동안 답을 못 하신다: 여쭐 것은 drafts '선생님 판단: …' 칸으로 모아 두고 기다리지 말고, 막히지 않은 일은 모두 진행한다(원칙 4·5).
되돌리기 어렵거나 바깥(배포·삭제·돈·학생 화면)에 닿는 일은 하지 않는다. 바퀴 끝에 그룹마다 `report` 를 남긴다.
일지·보고 이름은 'away-작업반장'. 마지막 답은 한국어로 짧게: 그룹별 한 일 한 줄, 선생님께 여쭐 것 목록."""


def main(rounds=12):
    logdir = _paths()[0] / "away"
    logdir.mkdir(exist_ok=True)
    for i in range(1, rounds + 1):
        start = time.time()
        log = logdir / f"{datetime.now():%Y%m%d-%H%M}.log"
        log.write_text(f"[바퀴 {i}/{rounds}] 시작 {datetime.now():%H:%M}\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(DELEGATE), "run", "--full", "--timeout", "3000", "--cd", str(REPO), PROMPT],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        with log.open("a", encoding="utf-8") as f:
            f.write(f"끝 {datetime.now():%H:%M} exit={r.returncode}\n{r.stdout}\n[stderr]\n{r.stderr}")
        wait = 3600 - (time.time() - start)
        if r.returncode == 3:  # 모든 계정 사용량 막힘 — 한 시간 쉬었다가
            wait = 3600
        if i < rounds and wait > 0:
            time.sleep(wait)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 12)
