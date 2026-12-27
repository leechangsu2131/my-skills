import json
from types import SimpleNamespace

import pc_tidy as tidy


NOW = 2_000_000.0
TOOL = r'C:\Program Files\Google\Chrome\Application\chrome.exe --remote-debugging-port=9222 --user-data-dir="C:\Users\me\AppData\Local\my-skills\chrome-9222" --profile-directory=Default'


def proc(pid=10, name="chrome.exe", cmd=TOOL, age=3, window=False, ppid=0,
         mb=200, cpu_delta=0, connections=None, cpu=0):
    return tidy.Process(pid, NOW - age * 3600, name, cmd, ppid, mb, cpu,
                        cpu_delta, window, connections or [])


def decide(monkeypatch, p, tabs):
    class Reply:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self): return json.dumps(tabs).encode("utf-8")

    monkeypatch.setattr(tidy.urllib.request, "urlopen", lambda *_args, **_kwargs: Reply())
    usage = tidy.Usage()
    return tidy.judge(tidy.Snapshot([p]), NOW, usage, {})


def test_tool_chrome_port_and_user_data_both_required(monkeypatch):
    no_folder = proc(cmd="chrome.exe --remote-debugging-port=9222", window=False)
    no_port = proc(cmd=r"chrome.exe --user-data-dir=C:\tools\only-folder", window=False)
    assert decide(monkeypatch, no_folder, []) == []
    assert decide(monkeypatch, no_port, []) == []


def test_tool_chrome_zero_tabs_auto_but_live_tab_asks(monkeypatch):
    got = decide(monkeypatch, proc(), [])
    assert len(got) == 1 and got[0].kind == "auto" and got[0].action == "cdp"
    got = decide(monkeypatch, proc(window=True), [{"type": "page"}])
    assert len(got) == 1 and got[0].kind == "ask" and got[0].name == "업무포털용 크롬(9222)"


def test_unreachable_tabs_and_local_established_connection_stay(monkeypatch):
    assert decide(monkeypatch, proc(), None) == []
    p = proc(connections=[("127.0.0.1", 9222, "ESTABLISHED")])
    assert decide(monkeypatch, p, []) == []


def test_regular_chrome_never_listed_in_mixed_path_forms(monkeypatch):
    folders = ['"C:/Users/me/AppData/Local/Google/Chrome/User Data"',
               r'c:\users\me\appdata\local\google\chrome\user data',
               'C:/Users/me/AppData/Local/Google/Chrome/User Data/']
    for folder in folders:
        p = proc(cmd=f'chrome.exe --remote-debugging-port=9222 --user-data-dir={folder}')
        assert decide(monkeypatch, p, []) == []


def test_gradle_client_recognizes_only_real_clients():
    daemon = proc(name="java.exe", cmd="java -cp C:\\cache\\.gradle\\daemon.jar org.gradle.launcher.daemon.bootstrap.GradleDaemon")
    kotlin = proc(name="java.exe", cmd="java -cp C:\\.gradle\\kotlin.jar org.jetbrains.kotlin.daemon.KotlinCompileDaemon")
    wrapper = proc(name="java.exe", cmd="java -cp gradle-wrapper.jar org.gradle.wrapper.GradleWrapperMain")
    main = proc(name="java.exe", cmd="java org.gradle.launcher.GradleMain build")
    assert not tidy._gradle_client(daemon)
    assert not tidy._gradle_client(kotlin)
    assert tidy._gradle_client(wrapper)
    assert tidy._gradle_client(main)


def test_gradle_idle_daemons_are_kept_while_client_runs():
    daemon = proc(name="java.exe", cmd="java org.gradle.launcher.daemon.bootstrap.GradleDaemon", age=1, cpu_delta=0)
    client = proc(name="java.exe", cmd="java org.gradle.wrapper.GradleWrapperMain", age=1)
    assert tidy.judge(tidy.Snapshot([daemon, client]), NOW, tidy.Usage(), {}) == []


def test_pytest_parent_and_reused_parent_and_service_java():
    parent = proc(1, "python.exe", "python.exe worker.py", age=3, cpu_delta=0)
    child = proc(2, "python.exe", "python.exe -m pytest", age=3, ppid=1, cpu_delta=0)
    assert tidy.judge(tidy.Snapshot([parent, child]), NOW, tidy.Usage(), {}) == []
    reused = proc(1, "python.exe", "python.exe worker.py", age=1)
    orphan = proc(2, "python.exe", "python.exe -m pytest", age=3, ppid=1, cpu_delta=0)
    got = tidy.judge(tidy.Snapshot([reused, orphan]), NOW, tidy.Usage(), {})
    assert len(got) == 1 and got[0].pids == ((2, orphan.created),)
    service = proc(3, "services.exe", "services.exe", age=9)
    daemon = proc(4, "java.exe", "java org.gradle.launcher.daemon.bootstrap.GradleDaemon", age=1, ppid=3)
    assert tidy.judge(tidy.Snapshot([service, daemon]), NOW, tidy.Usage(), {}) == []


def test_usage_active_clock_seen_and_atomic_save(tmp_path):
    usage = tidy.Usage(tmp_path / "usage.json")
    usage.note("Editor.EXE", 100, active=True)
    usage.note("other.exe", 160, active=True)
    assert usage.clock == 30
    assert usage.seen("fresh.exe") == 30
    usage.save()
    value = json.loads(usage.path.read_text(encoding="utf-8"))
    assert set(value["saved_at"]) == {"editor.exe", "fresh.exe", "other.exe"}
    assert "windows" not in value
    old = tidy.Usage(usage.path)
    old.load()
    assert old.clock == 30 and old.saved_at.keys() == usage.saved_at.keys()
    old.path.write_text('{"clock": 20, "last": {"old.exe": 1}}', encoding="utf-8")
    old.load()
    assert old.clock == 0 and old.last == {} and old.saved_at == {}


def test_set_pref_uses_data_dir_and_atomic_replace(monkeypatch, tmp_path):
    monkeypatch.setattr(tidy, "data_dir", lambda _name: tmp_path)
    tidy.set_pref("tool:chrome-9222", "always")
    assert tidy.load_prefs() == {"tool:chrome-9222": "always"}
    assert not (tmp_path / "tidy_prefs.json.tmp").exists()


def test_ask_requires_four_hour_age_and_always_requires_short():
    p = proc(name="editor.exe", cmd="editor.exe", age=5, window=True, mb=200)
    usage = tidy.Usage()
    usage.clock = 5 * 3600
    usage.last[p.name] = 0
    assert tidy.judge(tidy.Snapshot([proc(name="editor.exe", cmd="editor.exe", age=1, window=True)]), NOW, usage, {}) == []
    assert tidy.judge(tidy.Snapshot([p]), NOW, usage, {"editor.exe": "always"}) == []
    got = tidy.judge(tidy.Snapshot([p]), NOW, usage, {"editor.exe": "always"}, short=True)
    assert len(got) == 1 and got[0].kind == "auto" and got[0].name == "editor"


def test_always_window_needs_low_memory_one_hour_idle_and_not_foreground(monkeypatch):
    p = proc(name="editor.exe", cmd="editor.exe", age=.2, window=True, mb=200)
    usage = tidy.Usage()
    usage.clock = 3601
    usage.last[p.name] = 0
    monkeypatch.setattr(usage, "foreground_exe", lambda: "other.exe")
    got = tidy.judge(tidy.Snapshot([p]), NOW, usage, {"editor.exe": "always"}, short=True)
    assert len(got) == 1 and got[0].kind == "auto"
    monkeypatch.setattr(usage, "foreground_exe", lambda: "editor.exe")
    assert tidy.judge(tidy.Snapshot([p]), NOW, usage, {"editor.exe": "always"}, short=True) == []
    assert tidy.judge(tidy.Snapshot([p]), NOW, usage, {"editor.exe": "always"}, short=False) == []


class FakeProcess:
    def __init__(self, pid, name, cmdline, created, ppid=0, memory=200 * 1048576, cpu=0, children=None):
        self.pid, self._name, self._cmdline = pid, name, cmdline
        self._created, self._ppid, self._memory = created, ppid, memory
        self._cpu, self._children = cpu, children or []

    def name(self): return self._name
    def cmdline(self): return self._cmdline.split()
    def create_time(self): return self._created
    def exe(self): return self._name
    def ppid(self): return self._ppid
    def children(self, recursive=True): return self._children
    def memory_info(self): return SimpleNamespace(private=self._memory, rss=self._memory)
    def cpu_times(self): return SimpleNamespace(user=self._cpu, system=0)
    def oneshot(self): return self
    def __enter__(self): return self
    def __exit__(self, *_): pass


class FakePsutil:
    Error = OSError
    CONN_ESTABLISHED = "ESTABLISHED"

    def __init__(self, processes):
        self.processes = {item.pid: item for item in processes}

    def process_iter(self): return list(self.processes.values())
    def Process(self, pid): return self.processes[pid]
    def net_connections(self, kind="inet"): return []
    def pid_exists(self, pid): return pid in self.processes


def fake_clock(monkeypatch):
    ticks = iter([1.0, 2.2, 3.0, 4.2, 5.0, 6.2])
    monkeypatch.setattr(tidy.time, "monotonic", lambda: next(ticks, 8.0))
    monkeypatch.setattr(tidy.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(tidy, "_window_pids", lambda: set())


def test_read_snapshot_reads_tool_browser_with_window_and_cpu(monkeypatch):
    fake = FakeProcess(22, "chrome.exe", TOOL, NOW - 3 * 3600, cpu=0.2)
    monkeypatch.setattr(tidy, "psutil", FakePsutil([fake]))
    fake_clock(monkeypatch)
    monkeypatch.setattr(tidy, "_window_pids", lambda: {22})
    snap = tidy.read_snapshot(.1)
    assert len(snap.processes) == 1
    assert snap.processes[0].cmdline.startswith("C:\\Program")
    assert snap.processes[0].window
    assert snap.processes[0].cpu_delta == -1


def test_target_snapshot_includes_children_and_tree_memory(monkeypatch):
    child = FakeProcess(31, "renderer.exe", "renderer", NOW - 100, ppid=30, memory=100 * 1048576)
    parent = FakeProcess(30, "editor.exe", "editor", NOW - 5 * 3600, memory=80 * 1048576, children=[child])
    monkeypatch.setattr(tidy, "psutil", FakePsutil([parent, child]))
    fake_clock(monkeypatch)
    monkeypatch.setattr(tidy, "_window_pids", lambda: {30})
    snap = tidy.read_snapshot(0, target_pid=30)
    assert {p.pid for p in snap.processes} == {30, 31}
    usage = tidy.Usage(); usage.clock = 5 * 3600; usage.last["editor.exe"] = 0
    item = tidy.judge(snap, NOW, usage, {})[0]
    assert item.mb == 180


def test_close_requires_approval_never_and_rechecks_pid(monkeypatch):
    original = proc(window=True, name="editor.exe", cmd="editor.exe", age=5)
    item = tidy.Item("ask", "Editor", ((original.pid, original.created),), 200, 5,
                     "4시간 넘게 사용하지 않음", "window", key="editor.exe")
    assert tidy.close(item, approved=False) == (False, "선택 확인이 없어 남김")
    assert tidy.close(item, prefs={"editor.exe": "never"}, approved=True) == (False, "never 설정이라 남김")
    fake = FakeProcess(10, "editor.exe", "editor.exe", original.created - 100)
    monkeypatch.setattr(tidy, "psutil", FakePsutil([fake]))
    monkeypatch.setattr(tidy, "_window_pids", lambda: {11})
    monkeypatch.setattr(tidy, "_file_description", lambda _path: "")
    assert tidy.close(item, usage=tidy.Usage(), prefs={}, approved=True) == (False, "다시 확인한 정보가 달라 남김")


def test_item_name_and_why_are_separate_and_output_private(monkeypatch, capsys):
    p = proc(name="class.exe", cmd="class.exe --secret person@example.com https://private.test/path", age=5, window=True)
    usage = tidy.Usage(); usage.clock = 5 * 3600; usage.last["class.exe"] = 0
    item = tidy.judge(tidy.Snapshot([p]), NOW, usage, {})[0]
    assert item.name == "class" and item.why == "4시간 넘게 사용하지 않음"
    tidy._display([item])
    out = capsys.readouterr().out
    assert "@" not in out and "http" not in out and "private.test" not in out


def test_main_json_modes_complete_without_real_data_or_closing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(tidy, "data_dir", lambda _name: tmp_path)
    monkeypatch.setattr(tidy, "psutil", FakePsutil([]))
    monkeypatch.setattr(tidy, "_window_pids", lambda: set())
    monkeypatch.setattr(tidy.time, "sleep", lambda _seconds: None)
    for argv in (["--json"], ["--close", "--json"], ["--pick", "tool:chrome-9222", "--json"]):
        assert tidy.main(list(argv)) == 0
        value = json.loads(capsys.readouterr().out)
        assert set(value) == {"items", "windows", "closed", "failed", "error"}
        assert value["items"] == [] and value["closed"] == [] and value["failed"] == []


def run_main_fake(monkeypatch, tmp_path, capsys, processes, argv, *, tabs=None, prefs=None, window_pids=()):
    fake_processes = [FakeProcess(p.pid, p.name, p.cmdline, p.created, p.ppid,
                                  memory=int(p.mb * 1048576), cpu=p.cpu) for p in processes]
    fake = FakePsutil(fake_processes)
    alive = set(fake.processes)
    fake.pid_exists = lambda pid: pid in alive
    for process in fake_processes:
        process.terminate = lambda p=process: alive.discard(p.pid)
    monkeypatch.setattr(tidy, "data_dir", lambda _name: tmp_path)
    monkeypatch.setattr(tidy, "psutil", fake)
    monkeypatch.setattr(tidy, "_window_pids", lambda: set(window_pids))
    monkeypatch.setattr(tidy.time, "sleep", lambda _seconds: None)
    ticks = iter(range(0, 10000, 2))
    monkeypatch.setattr(tidy.time, "monotonic", lambda: next(ticks, 10002))
    monkeypatch.setattr(tidy, "load_prefs", lambda: prefs or {})
    if tabs is not None:
        monkeypatch.setattr(tidy, "_tabs", lambda _port: tabs)
        monkeypatch.setattr(tidy, "_browser_close", lambda _port: alive.discard(processes[0].pid) is None)
    if window_pids:
        monkeypatch.setattr(tidy, "_window_handles_for_pid", lambda pid: {pid})
        monkeypatch.setattr(tidy.ctypes, "windll", SimpleNamespace(user32=SimpleNamespace(
            PostMessageW=lambda hwnd, *_args: alive.discard(hwnd))), raising=False)
    tidy.main(argv)
    return json.loads(capsys.readouterr().out), alive


def test_main_close_reaches_zero_tab_browser_always_browser_parentless_pytest_and_picked_window(
        monkeypatch, tmp_path, capsys):
    browser = proc(name="chrome.exe", cmd=TOOL, age=3, window=True)
    zero, alive = run_main_fake(monkeypatch, tmp_path / "zero", capsys, [browser], ["--close", "--json"],
                                tabs=[], window_pids={browser.pid})
    assert zero["closed"] and not alive, zero

    page_browser = proc(name="chrome.exe", cmd=TOOL, age=3, window=True)
    tool_key = tidy._item_key(page_browser)
    always, alive = run_main_fake(monkeypatch, tmp_path / "always-browser", capsys, [page_browser],
                                  ["--close", "--json"], tabs=[{"type": "page"}], prefs={tool_key: "always"})
    assert always["closed"] and not alive, always

    pytest_proc = proc(name="pytest.exe", cmd="pytest.exe -q", age=3, window=False)
    tested, alive = run_main_fake(monkeypatch, tmp_path / "pytest", capsys, [pytest_proc], ["--close", "--json"])
    assert tested["closed"] and not alive

    editor = proc(name="editor.exe", cmd="editor.exe", age=.2, window=True, mb=200)
    usage_file = tmp_path / "picked" / "app_usage.json"
    usage_file.parent.mkdir(parents=True)
    usage_file.write_text(json.dumps({"clock": 4 * 3600, "last": {"editor.exe": 0},
                                      "saved_at": {"editor.exe": NOW}}), encoding="utf-8")
    picked, alive = run_main_fake(monkeypatch, usage_file.parent, capsys, [editor],
                                  ["--pick", "editor.exe", "--json"], prefs={"editor.exe": "always"},
                                  window_pids={editor.pid})
    assert picked["closed"] and not alive

    always_editor = proc(name="editor.exe", cmd="editor.exe", age=.2, window=True, mb=200)
    short_file = tmp_path / "short" / "app_usage.json"
    short_file.parent.mkdir()
    short_file.write_text(json.dumps({"clock": 3601, "last": {"editor.exe": 0},
                                      "saved_at": {"editor.exe": NOW}}), encoding="utf-8")
    short, alive = run_main_fake(monkeypatch, short_file.parent, capsys, [always_editor],
                                 ["--close", "--short", "--json"], prefs={"editor.exe": "always"},
                                 window_pids={always_editor.pid})
    assert short["closed"] and not alive, short


def test_main_keeps_always_window_when_not_short_or_still_used(monkeypatch, tmp_path, capsys):
    editor = proc(name="editor.exe", cmd="editor.exe", age=.2, window=True, mb=200)
    usage_file = tmp_path / "app_usage.json"
    usage_file.write_text(json.dumps({"clock": 3601, "last": {"editor.exe": 0},
                                      "saved_at": {"editor.exe": NOW}}), encoding="utf-8")
    normal, alive = run_main_fake(monkeypatch, tmp_path, capsys, [editor], ["--close", "--json"],
                                  prefs={"editor.exe": "always"}, window_pids={editor.pid})
    assert not normal["closed"] and alive

    used_file = tmp_path / "used" / "app_usage.json"
    used_file.parent.mkdir()
    used_file.write_text(json.dumps({"clock": 1800, "last": {"editor.exe": 1000},
                                     "saved_at": {"editor.exe": NOW}}), encoding="utf-8")
    used, alive = run_main_fake(monkeypatch, used_file.parent, capsys, [editor],
                                ["--close", "--short", "--json"], prefs={"editor.exe": "always"},
                                window_pids={editor.pid})
    assert not used["closed"] and alive

