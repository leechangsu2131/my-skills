"""켤 때 없는 부품 깔기(deps.py) — 진짜 pip 는 부르지 않는다."""
import json
import pathlib
import sys

import pytest

SK = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SK))
import deps  # noqa: E402


class Fake:
    def __init__(self, tmp_path):
        self.req = tmp_path / "requirements.txt"
        self.req.write_text("requests>=2.31\n# 주석\nqrcode>=7.4   # 휴대폰\nPillow>=10\n", encoding="utf-8")
        self.data = tmp_path / "data"
        self.have, self.calls, self.bad = {"requests", "PIL"}, [], set()
        self.takes, self.clock, self.now, self.output, self.online = 1.0, 0.0, 0.0, "ok", True

    def run(self, args, timeout):
        lines = args[args.index("15") + 1:]
        self.calls.append((args, lines, timeout))
        if self.takes > timeout:
            self.clock += timeout
            return None, self.output
        self.clock += self.takes
        if self.bad & set(lines):
            return 1, self.output
        self.have |= {deps.import_name_for(deps._name(x)) for x in lines}
        return 0, self.output

    def ensure(self):
        return deps.ensure(self.data, self.req, run=self.run, clock=lambda: self.clock, now=lambda: self.now, online=lambda: self.online,
                           find_spec=lambda n: object() if n in self.have else None)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.delenv(deps.NO_PIP, raising=False)
    return Fake(tmp_path)


def test_every_requirement_is_found_on_this_pc():
    assert deps.missing() == []
    names = deps.parse_requirement_names(deps.REQUIREMENTS.read_text(encoding="utf-8"))
    assert {"psutil", "gspread", "Pillow"} <= set(names) and {n.lower() for n in names} <= set(deps.BROKEN)


def test_nothing_missing_is_silent(fake, capsys):
    fake.have.add("qrcode")
    assert fake.ensure() == [] and not fake.calls and capsys.readouterr().out == "" and not fake.data.exists()


def test_installs_only_missing_with_this_python(fake, capsys):
    assert fake.ensure() == []
    args, lines, timeout = fake.calls[0]
    assert args[:4] == [sys.executable, "-m", "pip", "install"] and lines == ["qrcode>=7.4"] and timeout == deps.LIMIT_S
    assert capsys.readouterr().out == "부품을 까는 중이에요(처음 한 번, 1~2분): qrcode\n"
    assert not (fake.data / "deps.json").exists()


def test_one_by_one_after_failure(fake, capsys):
    fake.have, fake.bad = {"requests"}, {"qrcode>=7.4"}
    assert fake.ensure() == ["qrcode>=7.4"]
    assert [c[1] for c in fake.calls] == [["qrcode>=7.4", "Pillow>=10"], ["qrcode>=7.4"], ["Pillow>=10"]]
    assert "못 깐 부품: qrcode — 휴대폰 사진이 안 될 수 있어요" in capsys.readouterr().out


def test_waits_six_hours_after_failure(fake, capsys):
    fake.bad = {"qrcode>=7.4"}
    fake.ensure(); fake.calls.clear(); capsys.readouterr()
    fake.now = 6 * 3600 - 1
    assert fake.ensure() == ["qrcode>=7.4"] and not fake.calls
    out = capsys.readouterr().out
    assert "못 깐 부품: qrcode" in out and "까는 중" not in out
    fake.have.discard("PIL")                       # 새로 없어진 것이 있으면 바로
    fake.ensure(); assert fake.calls
    fake.calls.clear(); fake.now += 6 * 3600       # 시간이 지나면 다시
    fake.ensure(); assert fake.calls


def test_retries_at_once_when_internet_comes_back(fake):
    fake.bad.add("qrcode>=7.4"); fake.online = False
    fake.ensure(); fake.calls.clear()
    fake.now = 60; fake.ensure(); assert not fake.calls      # 아직 인터넷이 없으면 기다리지 않고 켬
    fake.online = True; fake.bad.clear()
    assert fake.ensure() == [] and fake.calls                # 연결되면 6시간 안이라도 바로


def test_other_python_retries_at_once(fake):
    fake.bad = {"qrcode>=7.4"}
    fake.ensure(); fake.calls.clear()
    record = json.loads((fake.data / "deps.json").read_text(encoding="utf-8"))
    record["python"] = "other"
    (fake.data / "deps.json").write_text(json.dumps(record), encoding="utf-8")
    fake.ensure(); assert fake.calls


def test_time_limit_stops(fake):
    fake.have, fake.takes = {"requests"}, 1000.0
    assert fake.ensure() == ["qrcode>=7.4", "Pillow>=10"]
    assert len(fake.calls) == 1 and "(시간 넘김)" in (fake.data / "deps.log").read_text(encoding="utf-8")


def test_real_run_stops_at_timeout():
    assert deps._run([sys.executable, "-c", "print('hi')"], 30)[0] == 0
    assert deps._run([sys.executable, "-c", "import time; time.sleep(60)"], 0.5)[0] is None


def test_env_stops_pip(fake, monkeypatch, capsys):
    monkeypatch.setenv(deps.NO_PIP, "1")
    assert fake.ensure() == ["qrcode>=7.4"] and not fake.calls and not fake.data.exists()
    assert "못 깐 부품: qrcode" in capsys.readouterr().out


def test_log_hides_password(fake):
    fake.output = "Looking in indexes: https://user:p@ss@host/simple\nproxy http://id:secret@10.0.0.1:8080"
    fake.ensure()
    log = (fake.data / "deps.log").read_text(encoding="utf-8")
    assert "secret" not in log and "ss@" not in log and "user" not in log and "***@host/simple" in log


def test_any_error_does_not_stop_the_assistant(fake):
    def boom(args, timeout):
        raise RuntimeError("x")

    fake.run = boom
    assert fake.ensure() == []


@pytest.mark.parametrize("held, want", [(True, ["ensure", "take_over"]), (False, ["take_over"])])
def test_main_installs_only_when_lock_held(monkeypatch, held, want):
    import assistant_server as app
    import takeover
    order = []

    class Lock:
        def __init__(self, port, timeout):
            assert timeout == deps.LIMIT_S + 30
            self.held = held

        def release(self):
            pass

    monkeypatch.setattr(app.sys, "argv", ["assistant_server.py", "--supervise"])
    monkeypatch.setattr(app, "load_config", lambda: {"port": 1})
    monkeypatch.setattr(deps, "ensure", lambda data: order.append("ensure"))
    monkeypatch.setattr(takeover, "take_over", lambda *a: order.append("take_over") or "keep")
    monkeypatch.setattr(takeover, "StartLock", Lock)
    app.main()
    assert order == want
