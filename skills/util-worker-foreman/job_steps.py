#!/usr/bin/env python3
"""작업반장 한 단계: 보내고 저장소 증거로 검토 대기까지 확인한다."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import foreman as fm  # noqa: E402
import handoff as ho  # noqa: E402

RETRY_LIMIT = 2
ALLOWED_EXTRA = ("docs/worklog/", "docs/knowledge/")


def now() -> datetime:
    return datetime.now(timezone.utc)


def stamp() -> str:
    return now().isoformat(timespec="seconds")


def read_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def atomic_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def add_log(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(f"- [{stamp()}] {text}\n")


def git(repo: Path, *args: str, check=True) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], text=True, encoding="utf-8", errors="replace",
                       capture_output=True, timeout=120)
    if check and p.returncode:
        raise RuntimeError(p.stderr.strip() or f"git {args[0]} 실패")
    return p.stdout.strip()


def retry_text(job, reason: str) -> str:
    """다시 시키는 글 — 할 일부터 쓴다. '~하지 마세요'만 있으면 foreman 이 할 일 없는 글로 막는다(ISSUE-046)."""
    if "MR 없음" in reason:
        ask = "「계속」 이어서 해 주세요. 지금 가지에서 남은 것(코드·시험·일지)을 마치고, MR 을 올리고, TASKS 상태를 「검토」로 바꿔 주세요."
    else:
        ask = "아래에서 걸렸습니다. 같은 가지에서 고쳐 같은 MR 에 올리고, 시험을 다시 돌려 결과를 적어 주세요."
    return f"{job['tid']} — {ask}\n\n확인 결과: {reason}\n\n합치기는 총괄이 시험을 돌려 본 뒤에 합니다.\n"


def load_modules():
    return fm, ho


class Runner:
    def __init__(self, folder: Path, dry_run=False, deadline=None, *, manager=None, handoff=None,
                 clock=time.time, sleep=time.sleep, command=None):
        self.folder, self.dry_run, self.deadline = folder, dry_run, deadline
        self.fm, self.ho = manager or fm, handoff or ho
        self.clock, self.sleep = clock, sleep
        self.command = command or self._command
        self.cfg = read_json(folder / "jobs.json", {})
        self.state_path, self.log_path = folder / "state.json", folder / "log.md"
        self.state = read_json(self.state_path, {"jobs": {}})
        self.state.setdefault("jobs", {})
        self.repo = self.ho.group_repo(self.cfg["group"])
        self.kind, self.remote_path = self.ho.parse_remote(git(self.repo, "remote", "get-url", "origin"))

    def save(self):
        atomic_json(self.state_path, self.state)

    def job_state(self, job):
        return self.state["jobs"].setdefault(job["tid"], {"status": "", "sends": 0, "retries": 0,
            "checks": 0, "stage_seconds": {}, "attempts": [], "last_send": ""})

    def finish_status(self, js, status, why=""):
        if js.get("last_observed"):
            try:
                old = js.get("status") or "사전 점검"
                elapsed = max(0.0, (now() - datetime.fromisoformat(js["last_observed"])).total_seconds())
                js.setdefault("stage_seconds", {})[old] = round(js.setdefault("stage_seconds", {}).get(old, 0) + elapsed, 1)
            except ValueError:
                pass
        js["status"], js["reason"], js["updated"] = status, why, stamp()
        if status == "총괄 확인":
            js["checks"] = js.get("checks", 0) + 1
        self.save()
        add_log(self.log_path, f"{js.get('tid','')} {status}" + (f" — {why}" if why else ""))

    def _command(self, args):
        return subprocess.run([sys.executable, str(HERE / "foreman.py"), *args], capture_output=True,
                              text=True, encoding="utf-8", timeout=300)

    def run_command(self, args):
        if self.dry_run:
            return subprocess.CompletedProcess(args, 0, "dry-run", "")
        return self.command(args)

    def manager_state(self):
        return self.fm.call("GET", "/api/state")

    def note_429(self, job, exc):
        if "HTTP 429" not in str(exc):
            return False
        self.state["gap_multiplier"] = max(2, int(self.state.get("gap_multiplier", 1)) * 2)
        self.save()
        add_log(self.log_path, f"{job['tid']} GitLab 429 — 다음 보내기 간격 {self.state['gap_multiplier']}배")
        return True

    def task_evidence(self, job):
        git(self.repo, "fetch", "-q", "origin", "main")
        branches = self.ho.task_branches(self.repo, job["tid"])
        task_text = git(self.repo, "show", "origin/main:docs/TASKS.md", check=False)
        return branches, self.ho.tasks_status(task_text, job["tid"])

    def send_once(self, job, js, retry_reason="", text=""):
        # Never start a new send if a previous attempt may have crossed the manager boundary.
        textfile = (self.folder / job["prompt_file"]).resolve()
        if not textfile.is_file():
            self.finish_status(js, "총괄 확인", f"프롬프트 파일 없음: {job['prompt_file']}")
            return False
        if retry_reason:
            retry_no = int(js.get("retries", 1))
            textfile = self.folder / f"{job['tid']}-다시{retry_no}.md"
            textfile.write_text(text or retry_text(job, retry_reason), encoding="utf-8", newline="\n")
            textfile = textfile.resolve()
        # drafts.md 는 줄 머리 '## ' 를 다음 작업자 칸으로, ``` 를 글의 끝으로 읽는다 → 보낼 글에서는 바꾼다.
        plain = re.sub(r"(?m)^#{1,6} +(.+?)[ \t]*$", r"**\1**", textfile.read_text(encoding="utf-8")).replace("```", "~~~")
        textfile = (self.folder / f"{textfile.stem}-보낼글.md").resolve()
        textfile.write_text(plain, encoding="utf-8", newline="\n")
        args = ["drafts", str(job["worker"])]
        if not retry_reason:
            args += ["--new", "--subject", job["subject"], "--new-why", job["subject"]]
        args += ["--why", retry_reason or job["subject"], "--text-file", str(textfile), "--approve"]
        js["status"] = "보내는 중"
        js["sends"] += 1
        js["last_send"] = stamp()
        self.state["last_send_epoch"] = self.clock()
        js["attempts"].append({"time": js["last_send"], "sha": js.get("sha", "") if retry_reason else "", "reason": retry_reason})
        self.save()  # Must persist before the external send.
        add_log(self.log_path, f"{job['tid']} 보내는 중 ({js['sends']}회)")
        draft = self.run_command(args)
        if draft.returncode:
            self.finish_status(js, "총괄 확인", f"drafts 실패: {draft.stderr.strip()[:240]}")
            return False
        if "✋" in (draft.stdout or ""):   # 보내기 전 점검에서 막힘 — 확실히 안 나갔다
            js["sends"] -= 1
            self.finish_status(js, "총괄 확인", "초안 점검에서 막힘: " + draft.stdout.strip()[-240:])
            return False
        sent = self.run_command(["send", str(job["worker"])])
        if sent.returncode:
            # Keep '보내는 중': the action may have reached the manager despite a lost response.
            js["send_error"] = sent.stderr.strip()[:240]
            self.save()
            add_log(self.log_path, f"{job['tid']} 보내기 응답 불명 — 중복 보내지 않고 확인 대기")
            return False
        if "✉" not in (sent.stdout or "") and "⏳" not in (sent.stdout or ""):
            js["send_error"] = (sent.stdout or sent.stderr or "보낼 것 없음")[-240:]
            self.save()
            add_log(self.log_path, f"{job['tid']} 보내기 확인 표식 없음 — 확인 대기")
            return False
        js["status"] = "보냄"
        js["last_send"] = stamp()
        self.state["last_send_epoch"] = self.clock()
        js["attempts"][-1]["time"] = js["last_send"]
        self.save()
        add_log(self.log_path, f"{job['tid']} 보냄 ({js['sends']}회)")
        return True

    def worker_done_after_send(self, job, js, state):
        card = self.ho.card_by_worker(state, str(job["worker"]))
        if not card or self.fm.is_busy(card) or card.get("pause"):
            return False
        sent_at = datetime.fromisoformat(js["last_send"])
        if card.get("hwnd"):
            try:
                messages = (self.fm.call("GET", f"/api/chat?hwnd={int(card['hwnd'])}").get("messages") or [])
            except (RuntimeError, subprocess.TimeoutExpired, OSError):
                messages = []
            if messages:
                msg = messages[-1]
                if msg.get("who") != "나":
                    at = self.fm.message_time(msg.get("text") or msg.get("full") or "", datetime.now().astimezone())
                    if at is not None:
                        sent_local = sent_at.astimezone(at.tzinfo) if sent_at.tzinfo else sent_at
                        sent_minute = sent_local.replace(second=0, microsecond=0)
                        if at > sent_minute:
                            js["answer_unread"] = False
                            return True
                        if at == sent_minute and self.clock() - sent_at.timestamp() > 180:
                            js["answer_unread"] = False
                            return True
        # Unread or closed chat: allow 30 minutes from the later of send and branch HEAD.
        last = sent_at.timestamp()
        try:
            branches, _ = self.task_evidence(job)
            if branches:
                branch = sorted(branches)[0]
                commit_time = int(git(self.repo, "show", "-s", "--format=%ct", branches[branch]))
                last = max(last, commit_time)
        except (RuntimeError, subprocess.TimeoutExpired, OSError):
            pass
        unread_done = self.clock() - last > 1800
        js["answer_unread"] = unread_done
        return unread_done

    def preflight(self, job):
        branches, status = self.task_evidence(job)
        if branches:
            return "기존 task 가지: " + ", ".join(sorted(branches))
        if ho._head(status) in {"완료", "검토", "진행"}:
            return f"TASKS 상태: {status}"
        mrs = self.ho.search_mrs(self.kind, self.remote_path, job["tid"])
        if any(m.get("state") == "opened" for m in mrs):
            return "열린 MR이 이미 있음"
        return ""

    def inspect_mr(self, job, js, branch, sha):
        mrs = self.ho.find_mrs(self.kind, self.remote_path, branch)
        mr = next((m for m in mrs if m.get("state") == "opened"), None)
        if not mr:
            return "MR 없음"
        if not mr.get("sha"):
            return "MR head sha 없음"
        changes = self.ho.mr_changes(self.kind, self.remote_path, mr["iid"])
        if not changes:
            changes = self.ho.changed_files(self.repo, mr["sha"])
        allowed = set(job.get("allow", []))
        outside = [p for _, p in changes if p not in allowed and p != "docs/TASKS.md" and not p.startswith(ALLOWED_EXTRA)]
        if outside:
            return f"범위 밖 파일: {', '.join(outside)}"
        result = self.run_tests(job, mr["sha"], branch)
        if result[0] != "ok":
            return result[1]
        js.update(status="검토 대기", mr=mr.get("url", ""), sha=mr["sha"], reason="", updated=stamp())
        js["stage_seconds"]["시험"] = js["stage_seconds"].get("시험", 0) + result[2]
        self.save()
        add_log(self.log_path, f"{job['tid']} 검토 대기 — {mr.get('url','')} {mr['sha']}")
        return ""

    def run_tests(self, job, sha, branch=""):
        started = self.clock()
        wt = Path(tempfile.mkdtemp(prefix="jobsteps-mr-"))
        # git worktree requires the target path not to exist.
        wt.rmdir()
        try:
            git(self.repo, "fetch", "origin", "main")
            if branch:
                git(self.repo, "fetch", "origin", f"refs/heads/{branch}")
            git(self.repo, "worktree", "add", "--detach", str(wt), sha)
            for f in job.get("test_files", []):
                if not (wt / f).is_file():
                    return "fail", f"시험 파일 없음: {f}", self.clock() - started
            env = os.environ.copy()
            if env.get("NODE_PATH") is None:
                env["NODE_PATH"] = str(Path(r"C:\Users\lee21\Documents\GitHub\HomePage\e2e\node_modules"))
            p = subprocess.run(job["test"], cwd=wt, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
            if p.returncode:
                missing = re.search(r"MODULE_NOT_FOUND|ModuleNotFoundError|Cannot find module|browser(?: is)? not installed|executable doesn't exist", p.stderr + p.stdout, re.I)
                if missing:
                    return "env", "환경 문제: " + (p.stderr + p.stdout)[-400:].strip(), self.clock() - started
                return "fail", f"시험 실패(exit {p.returncode}): {(p.stderr or p.stdout)[-500:].strip()}", self.clock() - started
            if job.get("fails_on_main"):
                main_wt = wt.parent / (wt.name + "-main")
                git(self.repo, "worktree", "add", "--detach", str(main_wt), "origin/main")
                try:
                    for f in job.get("test_files", []):
                        (main_wt / f).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(wt / f, main_wt / f)
                    base = subprocess.run(job["test"], cwd=main_wt, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
                    if base.returncode and re.search(r"MODULE_NOT_FOUND|ModuleNotFoundError|Cannot find module|browser(?: is)? not installed|executable doesn't exist", base.stderr + base.stdout, re.I):
                        return "env", "환경 문제(main): " + (base.stderr + base.stdout)[-400:].strip(), self.clock() - started
                    if base.returncode == 0:
                        return "fail", "origin/main에서도 시험 통과 — 회귀 시험이 변경을 못 잡음", self.clock() - started
                finally:
                    subprocess.run(["git", "-C", str(self.repo), "worktree", "remove", "--force", str(main_wt)], capture_output=True)
            return "ok", "", self.clock() - started
        except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
            return "env", f"환경 문제: {exc}", self.clock() - started
        finally:
            subprocess.run(["git", "-C", str(self.repo), "worktree", "remove", "--force", str(wt)], capture_output=True)

    def run_job(self, job):
        js = self.job_state(job)
        js["tid"] = job["tid"]
        observed = js.get("last_observed")
        if observed:
            try:
                elapsed = max(0.0, (now() - datetime.fromisoformat(observed)).total_seconds())
                js.setdefault("stage_seconds", {})[js.get("status") or "사전 점검"] = round(
                    js.setdefault("stage_seconds", {}).get(js.get("status") or "사전 점검", 0) + elapsed, 1)
            except ValueError:
                pass
        js["last_observed"] = stamp()
        self.save()
        if js["status"] in {"검토 대기", "총괄 확인"}:
            return
        if self.dry_run:
            js["dry_run"] = True
            return
        if not js.get("preflight_done"):
            try:
                why = self.preflight(job)
            except (RuntimeError, subprocess.TimeoutExpired, OSError) as exc:
                if self.note_429(job, exc):
                    return
                self.finish_status(js, "총괄 확인", f"사전 확인 실패: {exc}")
                return
            if why:
                self.finish_status(js, "총괄 확인", why)
                return
            js["preflight_done"] = True
            self.save()
        if js["status"] in {"", "대기"}:
            try:
                state = self.manager_state()
                card = self.ho.card_by_worker(state, str(job["worker"]))
                marked = self.fm.mark_teacher(card)
                if marked and marked.get("teacher"):
                    return
                if self.fm.is_busy(card) or (card and (str(card.get("pause", "")).startswith("⏸") or "풀림" in str(card.get("kind_note", "")))):
                    return
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                if not self.note_429(job, exc):
                    add_log(self.log_path, f"{job['tid']} 매니저 확인 오류 — 다음에 다시 확인: {exc}")
                return
            self.send_once(job, js)
            return
        if js["status"] in {"보내는 중", "보냄", "쉼"}:
            try:
                state = self.manager_state()
                card = self.ho.card_by_worker(state, str(job["worker"]))
                if card and card.get("pause"):
                    if js.get("status") != "쉼":
                        js["resume_status"] = js["status"]
                        js["status"] = "쉼"
                        js["reason"] = str(card["pause"])
                        self.save()
                        add_log(self.log_path, f"{job['tid']} 쉼 — {card['pause']}")
                    return
                if js["status"] == "쉼":
                    js["status"] = js.pop("resume_status", "보냄")
                    js["reason"] = ""
                    self.save()
                branches, task_status = self.task_evidence(job)
            except (RuntimeError, subprocess.TimeoutExpired, OSError) as exc:
                if not self.note_429(job, exc):
                    add_log(self.log_path, f"{job['tid']} 저장소·매니저 확인 오류 — 다음에 다시 확인: {exc}")
                return
            head = ho._head(task_status)
            done = False
            if head != "검토":
                done = self.worker_done_after_send(job, js, state)
                if not done:
                    return
                if js.get("answer_unread"):
                    self.finish_status(js, "총괄 확인", "답을 못 읽음 — 30분 동안 가지·작업자 답 증거 없음")
                    return
            if not branches:
                if done:   # 고칠 것이 없다고 끝냈거나 질문으로 끝남 — 답은 총괄이 읽는다
                    self.finish_status(js, "총괄 확인", "작업자 답은 끝났는데 가지가 없음 — 답을 읽어 볼 것")
                return
            branch, sha = sorted(branches.items())[0]
            js["branch"], js["sha"] = branch, sha
            if js.get("retries") and js.get("attempts"):
                retry_attempt = js["attempts"][-1]
                if retry_attempt.get("sha") == sha:
                    if not self.worker_done_after_send(job, js, state):
                        return
                    done_at = js.setdefault("retry_reply_seen_at", self.clock())
                    if self.clock() - done_at < 600:
                        return
                else:
                    js.pop("retry_reply_seen_at", None)
            try:
                mrs = self.ho.find_mrs(self.kind, self.remote_path, branch)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                if self.note_429(job, exc):
                    return
                add_log(self.log_path, f"{job['tid']} MR 확인 오류 — 다음에 다시 확인: {exc}")
                return
            if not mrs:
                age = self.clock() - datetime.fromisoformat(js["last_send"]).timestamp()
                if age > 600 and self.worker_done_after_send(job, js, self.manager_state()):
                    self.retry_or_stop(job, js, "작업자 답이 끝났지만 10분 넘게 MR 없음", sha)
                return
            try:
                reason = self.inspect_mr(job, js, branch, sha)
            except (RuntimeError, subprocess.TimeoutExpired, OSError) as exc:
                if not self.note_429(job, exc):
                    add_log(self.log_path, f"{job['tid']} MR·시험 확인 오류 — 다음에 다시 확인: {exc}")
                return
            if reason:
                self.retry_or_stop(job, js, reason, sha)

    def retry_or_stop(self, job, js, reason, sha=""):
        if reason.startswith("환경 문제"):
            self.finish_status(js, "총괄 확인", reason)
            return
        if js["retries"] >= RETRY_LIMIT:
            self.finish_status(js, "총괄 확인", reason + " (재지시 두 번 뒤)")
            return
        if js["attempts"] and js["attempts"][-1].get("sha") == sha and js["attempts"][-1].get("reason") == reason:
            self.finish_status(js, "총괄 확인", reason + " (같은 sha·까닭, 재지시 뒤 확인 대기 완료)")
            return
        js["last_retry_key"] = [sha, reason]
        if js["attempts"]:
            js["attempts"][-1]["sha"] = sha
        js["retries"] += 1
        js["status"] = "대기"
        self.save()
        self.send_once(job, js, reason)

    def run(self):
        if self.dry_run:
            for job in self.cfg.get("jobs", []):
                print(f"{job.get('tid')} {job.get('worker')} {job.get('subject')} (보내지 않음)")
            return 0
        # Round-robin eligible jobs; all calls to drafts/send remain serialized.
        active = list(self.cfg.get("jobs", []))
        last_send = float(self.state.get("last_send_epoch", 0))
        while active:
            if self.deadline and self.clock() >= self.deadline:
                break
            in_flight = sum(self.job_state(j)["status"] in {"보내는 중", "보냄"} for j in active)
            for job in list(active):
                js = self.job_state(job)
                if js["status"] in {"검토 대기", "총괄 확인"}:
                    active.remove(job)
                    continue
                if js["status"] in {"", "대기"} and in_flight >= int(self.cfg.get("parallel", 1)):
                    continue
                was = js["sends"]
                gap = int(self.cfg.get("gap_seconds", 0)) * max(1, int(self.state.get("gap_multiplier", 1)))
                if js["status"] in {"", "대기"} and last_send and self.clock() - last_send < gap:
                    continue
                before = js["status"]
                self.run_job(job)
                if js["sends"] > was:
                    last_send = self.clock()
                    in_flight += 1
                if before != js["status"]:
                    js.setdefault("stage_seconds", {})[js["status"]] = js.setdefault("stage_seconds", {}).get(js["status"], 0)
            if not active or (self.deadline and self.clock() >= self.deadline):
                break
            if not any(self.job_state(j)["status"] in {"검토 대기", "총괄 확인"} for j in active):
                self.sleep(float(self.cfg.get("poll_seconds", 20)))
        self.save()
        statuses = [self.job_state(j)["status"] for j in self.cfg.get("jobs", [])]
        if self.deadline and self.clock() >= self.deadline and any(s not in {"검토 대기", "총괄 확인"} for s in statuses):
            return 3
        if all(s == "검토 대기" for s in statuses):
            return 0
        if all(s in {"검토 대기", "총괄 확인"} for s in statuses):
            return 2
        return 3


def again(folder: Path, tid: str, text: str, **kw) -> int:
    """총괄이 한 건을 같은 대화에 이어 시킨다('총괄 확인'으로 멈춘 것) — 손댄 횟수로 센다. 뒤이어 run 을 부르면 지켜본다."""
    r = Runner(folder, **kw)
    job = next(j for j in r.cfg["jobs"] if j["tid"] == tid)
    js = r.job_state(job)
    js["tid"], js["lead_touches"] = tid, js.get("lead_touches", 0) + 1
    js["retries"] = js.get("retries", 0) or 1
    js.pop("retry_reply_seen_at", None)
    add_log(r.log_path, f"{tid} 총괄이 이어 시킴")
    return 0 if r.send_once(job, js, "총괄이 이어 시킴", text) else 2


def status(folder: Path) -> None:
    data = read_json(folder / "state.json", {"jobs": {}})
    for tid, item in data.get("jobs", {}).items():
        print(f"{tid} {item.get('status', '대기')} | 보냄 {item.get('sends', 0)} | 다시 {item.get('retries', 0)} | {item.get('reason', '')}")


def main(argv=None):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run"); r.add_argument("folder", type=Path); r.add_argument("--dry-run", action="store_true"); r.add_argument("--max", type=float)
    s = sub.add_parser("status"); s.add_argument("folder", type=Path)
    g = sub.add_parser("again"); g.add_argument("folder", type=Path); g.add_argument("tid"); g.add_argument("text")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.action == "again":
        return again(a.folder, a.tid, a.text)
    if a.action == "status":
        status(a.folder); return 0
    deadline = time.time() + a.max * 60 if a.max is not None else None
    return Runner(a.folder, a.dry_run, deadline).run()


if __name__ == "__main__":
    raise SystemExit(main())
