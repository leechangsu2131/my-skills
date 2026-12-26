"""phone.py covers·name 시험. 폰은 가짜(FakePhone)이고 adb 를 부르지 않는다."""
import hashlib
import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import phone  # noqa: E402


def jpeg(color):
    out = io.BytesIO()
    Image.new("RGB", (300, 400), color).save(out, "JPEG")
    return out.getvalue()


def cover_id(data):
    return hashlib.sha256(data).hexdigest()[:16]


class FakePhone:
    """앱 안 files/ 를 흉내 낸다. 부른 adb 인자는 calls 에 남긴다."""

    def __init__(self):
        self.files, self.calls, self.cut_at = {}, [], None

    def adb(self, *args, serial=None, timeout=60, data=None, raw=False):
        self.calls.append(args)
        assert serial == "fake"
        if args[0] == "exec-out":
            assert raw and args[1:3] == ("run-as", phone.PACKAGE)
            command, path, *rest = args[3:]
            if command == "sh":   # 그냥 ls 는 여러 칸으로 온다
                command, path, *rest = rest[0].split()
                assert rest == ["2>&1", "|", "cat"]
            else:
                assert command == "cat" and not rest
            if command == "cat":
                return self.files[path]
            inside = [p[len(path) + 1:] for p in self.files if p.startswith(path + "/")]
            return "\n".join(inside).encode() if inside else f"ls: {path}: No such file or directory\n".encode()
        if args[:2] == ("shell", "-T"):
            self.files[args[2].split("cat > ")[1].rstrip("'")] = data[:self.cut_at]
            return ""
        command, *paths = args[3:]
        if command == "mv":
            self.files[paths[1]] = self.files.pop(paths[0])
        elif command == "rm":
            self.files.pop(paths[-1], None)
        return ""


@pytest.fixture
def fake(tmp_path, monkeypatch):
    device = FakePhone()
    monkeypatch.setattr(phone, "adb", device.adb)
    monkeypatch.setattr(phone, "phone", lambda: "fake")

    def data_dir(skill, *sub):
        path = tmp_path.joinpath(skill, *sub)
        path.mkdir(parents=True, exist_ok=True)
        return path

    monkeypatch.setattr(phone, "data_dir", data_dir)
    device.folder = tmp_path / "personal-storybook-reader" / "pending"
    for name in ["그림책 구름 빵.m4a", "사과가 쿵.m4a", "음성 001.m4a", "123.m4a", "통화 녹음 학생A.m4a", "메모.txt", "달님 안녕.m4a.part"]:
        device.files[f"files/recordings/{name}"] = b"x"
    return device


def add_pending(device, color, listed=True):
    data = jpeg(color)
    cover = cover_id(data)
    device.files[f"files/pending/{cover}.jpg"] = data
    if listed:
        old = device.files.get("files/pending/order.txt", b"")
        device.files["files/pending/order.txt"] = old + f"{cover}\n".encode()
    return cover


def test_covers_pulls_in_shooting_order_and_lists_titles(fake, capsys):
    first, second = add_pending(fake, "red"), add_pending(fake, "blue")
    late = add_pending(fake, "green", listed=False)
    fake.files["files/covers/covers.tsv"] = "aaaa\t사과가 쿵\n".encode()
    fake.files["files/covers/aaaa.jpg"] = b"x"
    fake.folder.mkdir(parents=True)
    (fake.folder / "0000000000000000.jpg").write_bytes(b"old")

    phone.main(["covers"])

    assert json.loads((fake.folder / "pending.json").read_text(encoding="utf-8")) == {"1": first, "2": second, "3": late}
    assert (fake.folder / f"{first}.jpg").read_bytes() == fake.files[f"files/pending/{first}.jpg"]
    assert not (fake.folder / "0000000000000000.jpg").exists()
    with Image.open(fake.folder / "sheet.jpg") as sheet:
        assert sheet.size == (720, 960)
    out = capsys.readouterr().out
    assert "표지가 없는 녹음 1권" in out and "구름 빵" in out
    for hidden in ["사과가 쿵", "음성 001", "통화", "메모", "달님"]:
        assert hidden not in out


def test_covers_skips_broken_picture(fake, capsys):
    cover = add_pending(fake, "red")
    fake.files[f"files/pending/{cover}.jpg"] = fake.files[f"files/pending/{cover}.jpg"][:50]
    phone.main(["covers"])
    assert "건너뜀" in capsys.readouterr().out
    assert not (fake.folder / "sheet.jpg").exists()


def test_covers_when_nothing_is_waiting(fake, capsys):
    phone.main(["covers"])
    assert "가져온 표지 없음" in capsys.readouterr().out


def test_name_writes_title_through_temp_file(fake):
    cover = add_pending(fake, "red")
    phone.main(["name", cover, "구름빵"])
    assert fake.files[f"files/pending/{cover}.title"] == "구름 빵\n".encode()
    assert f"files/pending/{cover}.title.tmp" not in fake.files
    # 한글은 adb 명령 줄에 들어가지 않는다
    assert all(part.isascii() for call in fake.calls for part in call)


def test_name_accepts_title_split_by_the_shell(fake):
    cover = add_pending(fake, "red")
    phone.main(["name", cover, "사과가", "쿵"])
    assert fake.files[f"files/pending/{cover}.title"] == "사과가 쿵\n".encode()


def test_name_rejects_title_without_recording(fake):
    cover = add_pending(fake, "red")
    with pytest.raises(SystemExit) as stop:
        phone.main(["name", cover, "구름 떡"])
    assert "녹음 목록에 없는 제목" in str(stop.value) and "구름 빵" in str(stop.value)
    assert not any(path.endswith((".title", ".tmp")) for path in fake.files)


def test_name_leaves_no_title_when_cut_off(fake):
    cover = add_pending(fake, "red")
    fake.cut_at = 4
    with pytest.raises(SystemExit):
        phone.main(["name", cover, "구름빵"])
    assert not any(path.endswith((".title", ".tmp")) for path in fake.files)


@pytest.mark.parametrize("cover", ["1", "x; rm -rf files", "0123456789abcdef"])
def test_name_rejects_bad_or_missing_id(fake, cover):
    with pytest.raises(SystemExit):
        phone.main(["name", cover, "구름빵"])
    assert not any(call[:2] == ("shell", "-T") for call in fake.calls)


def test_raw_adb_keeps_bytes(tmp_path, monkeypatch):
    seen = {}

    def run(command, **options):
        seen.update(options, command=command)
        return type("Done", (), {"returncode": 0, "stdout": b"\xff\xd8\r\n ", "stderr": b""})()

    monkeypatch.setenv("ANDROID_HOME", str(tmp_path))
    monkeypatch.setattr(phone.subprocess, "run", run)
    assert phone.adb("exec-out", "x", serial="s", raw=True) == b"\xff\xd8\r\n "
    assert seen["command"][1:] == ["-s", "s", "exec-out", "x"]


def test_errors_do_not_show_phone_address(tmp_path, monkeypatch):
    def run(command, **options):
        return type("Done", (), {"returncode": 1, "stdout": b"", "stderr": b"error: device '10.0.0.9:5555' not found"})()

    monkeypatch.setenv("ANDROID_HOME", str(tmp_path))
    monkeypatch.setattr(phone.subprocess, "run", run)
    with pytest.raises(SystemExit) as stop:
        phone.adb("exec-out", "x", serial="10.0.0.9:5555", raw=True)
    assert "10.0.0.9" not in str(stop.value) and "not found" in str(stop.value)
