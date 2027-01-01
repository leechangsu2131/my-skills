import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import job_steps as js


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def repo(tmp_path):
    bare, work = tmp_path / "remote.git", tmp_path / "repo"
    subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
    subprocess.run(["git", "init", str(work)], check=True, capture_output=True)
    git(work, "config", "user.email", "test@example.invalid"); git(work, "config", "user.name", "Test")
    (work / "app.py").write_text("print('before')\n", encoding="utf-8")
    (work / "docs").mkdir(); (work / "docs/TASKS.md").write_text("| T113 | test | 열림 |\n", encoding="utf-8")
    git(work, "add", "."); git(work, "commit", "-m", "main"); git(work, "branch", "-M", "main")
    git(work, "remote", "add", "origin", str(bare)); git(work, "push", "-u", "origin", "main")
    return work


def minimal(tmp_path, work):
    obj = object.__new__(js.Runner)
    obj.folder = tmp_path; obj.repo = work; obj.dry_run = False
    obj.state_path = tmp_path / "state.json"; obj.log_path = tmp_path / "log.md"; obj.state = {"jobs": {}}
    obj.clock = __import__("time").time; obj.sleep = lambda _: None
    return obj


def test_send_state_is_saved_before_commands(tmp_path):
    (tmp_path / "T113.md").write_text("prompt", encoding="utf-8")
    obj = minimal(tmp_path, tmp_path); calls=[]
    def command(args):
        calls.append(args)
        assert json.loads(obj.state_path.read_text(encoding="utf-8"))["jobs"]["T113"]["status"] == "보내는 중"
        return subprocess.CompletedProcess(args, 0, "✉ 보냄" if args[0] == "send" else "", "")
    obj.command = command; job={"tid":"T113","worker":"165","subject":"s","prompt_file":"T113.md"}
    assert obj.send_once(job,obj.job_state(job)) and [c[0] for c in calls] == ["drafts","send"]


def test_retry_file_has_reason_and_same_mr_instruction(tmp_path):
    (tmp_path / "T113.md").write_text("prompt", encoding="utf-8"); obj=minimal(tmp_path,tmp_path)
    obj.command=lambda args:subprocess.CompletedProcess(args,0,"✉ 보냄" if args[0]=="send" else "","")
    job={"tid":"T113","worker":"165","subject":"s","prompt_file":"T113.md"}; state=obj.job_state(job); state["retries"]=1
    assert obj.send_once(job,state,"시험 출력 끝: AssertionError")
    body=(tmp_path/"T113-다시1.md").read_text(encoding="utf-8")
    assert "AssertionError" in body and "같은 MR" in body and "합치기는 총괄이" in body


def test_send_without_marker_is_not_recorded_as_sent(tmp_path):
    (tmp_path / "T113.md").write_text("prompt", encoding="utf-8"); obj=minimal(tmp_path,tmp_path)
    obj.command=lambda args:subprocess.CompletedProcess(args,0,"보낼 것 없음","")
    job={"tid":"T113","worker":"165","subject":"s","prompt_file":"T113.md"}
    assert not obj.send_once(job,obj.job_state(job)) and obj.state["jobs"]["T113"]["status"]=="보내는 중"


def test_tasks_status_uses_head_and_empty_is_safe():
    obj=object.__new__(js.Runner); obj.task_evidence=lambda job:({},"진행(claude-web-165 12-27 18:00)")
    obj.ho=type("HO",(),{"search_mrs":staticmethod(lambda *a:[])}) ; obj.kind="github"; obj.remote_path="x/y"
    assert obj.preflight({"tid":"T113"})=="TASKS 상태: 진행(claude-web-165 12-27 18:00)"
    obj.task_evidence=lambda job:({},""); assert obj.preflight({"tid":"T113"})==""


def test_new_test_file_is_copied_to_main_and_environment_failure_is_env(tmp_path):
    work=repo(tmp_path); obj=minimal(tmp_path,work)
    git(work,"checkout","-b","task/T113-new"); (work/"app.py").write_text("print('after')\n",encoding="utf-8")
    (work/"new_test.py").write_text("from pathlib import Path\nassert Path('app.py').read_text() == \"print('after')\\n\"\n",encoding="utf-8")
    git(work,"add","."); git(work,"commit","-m","new test"); git(work,"push","-u","origin","task/T113-new")
    sha=git(work,"rev-parse","HEAD")
    got=obj.run_tests({"test":[sys.executable,"new_test.py"],"test_files":["new_test.py"],"fails_on_main":True},sha,"task/T113-new")
    assert got[0]=="ok"
    env=obj.run_tests({"test":[sys.executable,"-c","import absent_jobsteps_package"],"test_files":["new_test.py"],"fails_on_main":True},sha,"task/T113-new")
    assert env[0]=="env"


def test_fetch_branch_has_no_destination_ref(tmp_path, monkeypatch):
    work=repo(tmp_path); obj=minimal(tmp_path,work); calls=[]; original=js.git
    monkeypatch.setattr(js,"git",lambda path,*args,**kw:(calls.append(args),original(path,*args,**kw))[1])
    obj.run_tests({"test":[sys.executable,"app.py"]},git(work,"rev-parse","HEAD"),"task/T113-x")
    assert ("fetch","origin","refs/heads/task/T113-x") in calls


def test_worker_reply_uses_real_who_text_and_message_time():
    obj=object.__new__(js.Runner); obj.clock=lambda:datetime.now().timestamp(); obj.repo=Path(".")
    obj.ho=type("HO",(),{"card_by_worker":staticmethod(lambda *a:{"hwnd":7})})
    obj.fm=type("FM",(),{"is_busy":staticmethod(lambda c:False),"message_time":staticmethod(js.fm.message_time),"call":staticmethod(lambda *a:{"messages":[{"who":"Claude","text":"끝났습니다 오후 5:26"}]})})
    reply_at=js.fm.message_time("끝났습니다 오후 5:26",datetime.now().astimezone())
    sent=(reply_at-timedelta(minutes=6)).isoformat()
    assert obj.worker_done_after_send({"worker":"165"},{"last_send":sent},{})


def test_closed_chat_uses_thirty_minute_unread_fallback():
    obj=object.__new__(js.Runner); obj.clock=lambda:2000; obj.repo=Path(".")
    obj.ho=type("HO",(),{"card_by_worker":staticmethod(lambda *a:{"hwnd":0,"pause":""})})
    obj.fm=type("FM",(),{"is_busy":staticmethod(lambda c:False)})(); obj.task_evidence=lambda j:({},"")
    state={"last_send":datetime.fromtimestamp(0,timezone.utc).isoformat()}
    assert obj.worker_done_after_send({"worker":"165"},state,{}) and state["answer_unread"]


def test_teacher_card_missing_and_usage_pause_are_safe(tmp_path):
    assert js.fm.mark_teacher(None) is None
    obj=object.__new__(js.Runner); obj.fm=type("FM",(),{"is_busy":staticmethod(lambda c:False),"mark_teacher":staticmethod(lambda c:c)})
    obj.ho=type("HO",(),{"card_by_worker":staticmethod(lambda *a:{"pause":"⏸ 18:00까지 (12분)"})})
    obj.manager_state=lambda:{}; obj.dry_run=False; obj.state={"jobs":{}}; obj.state_path=tmp_path/"state.json"; obj.log_path=tmp_path/"log.md"; obj.save=lambda:None
    obj.preflight_done=True
    state={"status":"보냄","sends":1,"retries":0,"attempts":[],"stage_seconds":{},"last_send":js.stamp(),"preflight_done":True}; obj.job_state=lambda j:state
    obj.task_evidence=lambda j:({},"진행")
    obj.run_job({"tid":"T113","worker":"165"})
    assert state["status"]=="쉼" and "18:00" in state["reason"]


def test_missing_branch_with_progress_waits_and_teacher_window_waits(tmp_path):
    obj=object.__new__(js.Runner); obj.clock=__import__("time").time; obj.state={"jobs":{}}; obj.state_path=tmp_path/"state.json"; obj.log_path=tmp_path/"log.md"; obj.save=lambda:None; obj.dry_run=False
    obj.job_state=lambda j:{"status":"보냄","last_send":js.stamp(),"sends":1,"retries":0,"attempts":[],"stage_seconds":{},"preflight_done":True}
    state=obj.job_state({}); obj.job_state=lambda j:state
    obj.manager_state=lambda:{}; obj.fm=type("FM",(),{"is_busy":staticmethod(lambda c:False),"mark_teacher":staticmethod(lambda c:c)})
    obj.preflight_done=True
    obj.ho=type("HO",(),{"card_by_worker":staticmethod(lambda *a:{"hwnd":0,"teacher":True})})
    obj.task_evidence=lambda j:({},"진행(claude-web-165 12-27 18:00)")
    obj.run_job({"tid":"T113","worker":"165"}); assert state["status"]=="보냄"


def test_manager_failures_are_logged_and_429_expands_gap(tmp_path):
    obj=minimal(tmp_path,tmp_path); obj.state={"jobs":{}}; job={"tid":"T113"}
    assert obj.note_429(job,RuntimeError("HTTP 429")) and obj.state["gap_multiplier"]==2
    obj.fm=type("FM",(),{"mark_teacher":staticmethod(lambda c:c),"is_busy":staticmethod(lambda c:False)})(); obj.ho=type("HO",(),{"card_by_worker":staticmethod(lambda *a:None)})
    obj.manager_state=lambda:(_ for _ in ()).throw(RuntimeError("manager off")); obj.dry_run=False; obj.preflight=lambda j:""; obj.save=lambda:None
    state={"status":"","sends":0,"retries":0,"attempts":[],"stage_seconds":{}}; obj.job_state=lambda j:state
    obj.run_job({"tid":"T113","worker":"165"}); assert "매니저 확인 오류" in (tmp_path/"log.md").read_text(encoding="utf-8")


def test_post_send_manager_error_is_logged_for_next_pass(tmp_path):
    obj=object.__new__(js.Runner); obj.clock=__import__("time").time; obj.state={"jobs":{}}; obj.state_path=tmp_path/"state.json"; obj.log_path=tmp_path/"log.md"; obj.save=lambda:None; obj.dry_run=False
    state={"status":"보냄","last_send":js.stamp(),"sends":1,"retries":0,"attempts":[],"stage_seconds":{},"preflight_done":True}; obj.job_state=lambda j:state
    obj.manager_state=lambda:(_ for _ in ()).throw(RuntimeError("manager off"))
    obj.run_job({"tid":"T113","worker":"165"})
    assert state["status"]=="보냄" and "다음에 다시 확인" in (tmp_path/"log.md").read_text(encoding="utf-8")


def test_retry_same_sha_waits_for_finished_answer_and_ten_minutes():
    now=[1000]
    obj=object.__new__(js.Runner); obj.clock=lambda:now[0]; obj.dry_run=False; obj.state={"jobs":{}}; obj.state_path=Path("state.json"); obj.log_path=Path("log.md"); obj.save=lambda:None
    state={"status":"보냄","last_send":datetime.fromtimestamp(900,timezone.utc).isoformat(),"sends":2,"retries":1,"attempts":[{"sha":"same","reason":"bad"}],"stage_seconds":{},"preflight_done":True}
    obj.job_state=lambda j:state; obj.manager_state=lambda:{}; obj.task_evidence=lambda j:({"task/T113-x":"same"},"검토(MR !1)")
    obj.kind="github"; obj.remote_path="x/y"
    obj.ho=type("HO",(),{"card_by_worker":staticmethod(lambda *a:{"hwnd":0,"pause":""}),"find_mrs":staticmethod(lambda *a:[{"state":"opened","sha":"same"}])})
    obj.fm=type("FM",(),{"is_busy":staticmethod(lambda c:False)})(); inspected=[]; finished=[]
    obj.worker_done_after_send=lambda *a:True; obj.inspect_mr=lambda *a:inspected.append(a) or "bad"
    obj.finish_status=lambda *a:finished.append(a)
    job={"tid":"T113","worker":"165"}
    obj.run_job(job); assert not inspected
    now[0]=1599; obj.run_job(job); assert not inspected
    now[0]=1600; obj.run_job(job)
    assert len(inspected)==1 and finished and finished[0][1]=="총괄 확인"


def test_runner_full_retry_flow(tmp_path):
    work=repo(tmp_path); folder=tmp_path/"flow"; folder.mkdir(); (folder/"T113.md").write_text("first prompt",encoding="utf-8")
    test_code="from pathlib import Path\nassert Path('app.py').read_text().startswith(\"print('after')\")\n"
    job={"tid":"T113","worker":"165","subject":"task","prompt_file":"T113.md","allow":["app.py","new_test.py"],"test":[sys.executable,"new_test.py"],"test_files":["new_test.py"],"fails_on_main":True}
    (folder/"jobs.json").write_text(json.dumps({"group":"test","parallel":1,"gap_seconds":0,"poll_seconds":0,"jobs":[job]}),encoding="utf-8")
    stage=[0]
    class Manager:
        is_busy=staticmethod(lambda c:False); mark_teacher=staticmethod(lambda c:c); message_time=staticmethod(js.fm.message_time)
        def call(self,*a): return {"messages":[]}
    class Handoff:
        group_repo=staticmethod(lambda g:work); parse_remote=staticmethod(lambda r:("github","owner/repo")); card_by_worker=staticmethod(lambda *a:{"hwnd":0,"pause":""})
        task_branches=staticmethod(js.ho.task_branches); tasks_status=staticmethod(js.ho.tasks_status); search_mrs=staticmethod(lambda *a:[])
        mr_changes=staticmethod(lambda *a:[("M","app.py"),("A","new_test.py")])
        def find_mrs(self,*a): return [{"state":"opened","sha":git(work,"rev-parse","refs/remotes/origin/task/T113-flow"),"iid":1,"url":"https://example.invalid/mr/1"}]
    def command(args):
        if args[0]=="drafts": return subprocess.CompletedProcess(args,0,"","")
        if args[0]=="send":
            if stage[0]==0:
                git(work,"checkout","-b","task/T113-flow"); (work/"new_test.py").write_text(test_code,encoding="utf-8")
                git(work,"add","new_test.py"); git(work,"commit","-m","first attempt"); git(work,"push","-u","origin","task/T113-flow")
                git(work,"checkout","main"); (work/"docs/TASKS.md").write_text("| T113 | test | 검토(MR !1) |\n",encoding="utf-8"); git(work,"add","docs/TASKS.md"); git(work,"commit","-m","review"); git(work,"push","origin","main"); git(work,"checkout","task/T113-flow"); stage[0]=1
            else:
                assert "같은 MR" in (folder/"T113-다시1.md").read_text(encoding="utf-8")
                (work/"app.py").write_text("print('after')\n# retry update\n",encoding="utf-8"); git(work,"add","app.py")
                subprocess.run(["git","-C",str(work),"commit","-m","retry fix"],capture_output=True)
                git(work,"push","origin","task/T113-flow"); stage[0]=2
            return subprocess.CompletedProcess(args,0,"✉ 보냄","")
        raise AssertionError(args)
    obj=js.Runner(folder,manager=Manager(),handoff=Handoff(),command=command,sleep=lambda _:None)
    assert obj.run()==0
    result=obj.state["jobs"]["T113"]
    assert result["status"]=="검토 대기" and result["retries"]==1 and result["sends"]==2
    assert "시험 실패(exit 1)" in (folder/"T113-다시1.md").read_text(encoding="utf-8")


def test_finished_answer_without_branch_goes_to_lead(tmp_path):
    obj = object.__new__(js.Runner); obj.clock = __import__("time").time; obj.state = {"jobs": {}}
    obj.state_path = tmp_path / "state.json"; obj.log_path = tmp_path / "log.md"; obj.save = lambda: None; obj.dry_run = False
    sent = js.datetime.fromtimestamp(__import__("time").time() - 300, js.timezone.utc)
    state = {"status": "보냄", "last_send": sent.isoformat(), "sends": 1, "retries": 0, "attempts": [], "stage_seconds": {}, "preflight_done": True}
    obj.job_state = lambda j: state
    obj.manager_state = lambda: {}
    said = js.datetime.now().strftime("%I:%M"); half = "오전" if js.datetime.now().hour < 12 else "오후"
    chat = {"messages": [{"who": "나", "text": "부탁"}, {"who": "Claude", "text": f"재현이 안 됩니다 {half} {int(said[:2])}:{said[3:]}"}]}
    obj.fm = type("FM", (), {"is_busy": staticmethod(lambda c: False), "call": staticmethod(lambda *a: chat), "message_time": staticmethod(js.fm.message_time)})
    obj.ho = type("HO", (), {"card_by_worker": staticmethod(lambda *a: {"hwnd": 1, "pause": ""})})
    obj.task_evidence = lambda j: ({}, "진행(claude-web-165 12-27 18:00)")
    obj.run_job({"tid": "T112", "worker": "165"})
    assert state["status"] == "총괄 확인" and "가지가 없음" in state["reason"]


def test_headings_in_prompt_survive_real_drafts_parser(tmp_path):
    """진짜 drafts.md 읽기로 — 지시서의 '## ' 줄이 다음 작업자 칸으로 읽혀 글이 비었다(2026-12-27 실제 첫 실행)."""
    obj = minimal(tmp_path, tmp_path)
    (tmp_path / "T113.md").write_text("T113 부탁\n\n## 목표\n풀리지 않게\n", encoding="utf-8")
    seen = []

    def command(args):
        if args[0] == "drafts":
            body = Path(args[args.index("--text-file") + 1]).read_text(encoding="utf-8")
            found = js.fm.parse_drafts(f"## 164\n- 대화: 새 채팅\n- 승인: [x]\n\n```글\n{body}\n```\n")
            assert len(found) == 1 and "풀리지 않게" in found[0]["text"]
        seen.append(args[0])
        return subprocess.CompletedProcess(args, 0, "✉ 보냄", "")

    job = {"tid": "T113", "worker": "164", "subject": "s", "prompt_file": "T113.md"}
    state = {"tid": "T113", "sends": 0, "retries": 0, "attempts": [], "status": ""}
    obj.command = command
    assert obj.send_once(job, state)
    obj.command = lambda args: seen.append("막힘") or subprocess.CompletedProcess(args, 0, "✋ 164: 안 보냄 — 비어 있음", "")
    assert not obj.send_once(job, state)
    assert state["status"] == "총괄 확인" and seen == ["drafts", "send", "막힘"]


def test_retry_text_passes_real_no_ask_guard():
    """'~말 것'만 있는 재지시는 foreman 이 할 일 없는 글로 막는다(12-27 T112 실제)."""
    for why in ("작업자 답이 끝났지만 10분 넘게 MR 없음", "시험 실패(exit 1): x", "범위 밖 파일: a.html"):
        assert not js.fm.no_ask(js.retry_text({"tid": "T112"}, why)), why
