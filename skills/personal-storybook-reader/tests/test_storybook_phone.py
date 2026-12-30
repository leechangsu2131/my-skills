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
            elif command == "wc":
                assert path == "-c" and len(rest) == 1
                return f"{len(self.files[rest[0]])} {rest[0]}\n".encode()
            else:
                assert command == "cat" and not rest
            if command == "cat":
                return self.files[path]
            inside = [p[len(path) + 1:] for p in self.files if p.startswith(path + "/")]
            return "\n".join(inside).encode() if inside else f"ls: {path}: No such file or directory\n".encode()
        if args[0] == "exec-in":   # shell -T 로 보내면 그림이 끊기므로 받지 않는다
            self.files[args[1].split("cat > ")[1].rstrip("'")] = data[:self.cut_at]
            return ""
        assert args[:2] == ("shell", "run-as"), args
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


def sheet_jpeg():
    image = Image.new("RGB", (20, 10), "white")
    for box, color in [((0, 0, 9, 4), "red"), ((10, 0, 19, 4), "green"),
                       ((0, 5, 9, 9), "blue"), ((10, 5, 19, 9), "yellow")]:
        image.paste(color, box)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=100)
    return out.getvalue()


def test_sheets_imports_originals_and_second_run_only_gets_new_ones(fake, capsys):
    first = "20261227-120000-001_r0.jpg"
    second = "20261227-120001-002_r180.jpg"
    fake.files[f"files/sheets/{first}"] = sheet_jpeg()
    phone.main(["sheets"])
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    assert (folder / first).exists()
    fake.files[f"files/sheets/{second}"] = sheet_jpeg()
    phone.main(["sheets"])
    result = capsys.readouterr().out
    assert "새로 가져옴 1개 · 이미 있었음 1개 · 건너뜀 0개" in result
    assert (folder / second).exists()
    assert f"files/sheets/{first}" in fake.files and f"files/sheets/{second}" in fake.files


def test_sheets_skips_short_transfer(fake, capsys):
    name = "20261227-120000-001_r0.jpg"
    fake.files[f"files/sheets/{name}"] = sheet_jpeg()
    fake.cut_at = 12
    original = fake.adb

    def short_read(*args, **kwargs):
        result = original(*args, **kwargs)
        if args[:4] == ("exec-out", "run-as", phone.PACKAGE, "cat"):
            return result[:fake.cut_at]
        return result

    fake.adb = short_read
    fake.calls.clear()
    phone.adb = short_read
    phone.main(["sheets"])
    output = capsys.readouterr().out
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    assert "건너뜀" in output and "받은 12B" in output
    assert not (folder / name).exists()


def test_shots_pulls_originals_and_corners_once(fake, capsys):
    fake.files["files/shots/20261230-120000-000.jpg"] = jpeg("red")
    fake.files["files/shots/20261230-120000-000.txt"] = b"title=a\nhow=x\nauto=-\nused=-\n"
    fake.files["files/shots/other.bin"] = b"x"
    phone.main(["shots"])
    folder = Path(phone.data_dir("personal-storybook-reader", "shots"))
    assert sorted(p.name for p in folder.iterdir()) == ["20261230-120000-000.jpg", "20261230-120000-000.txt"]
    assert (folder / "20261230-120000-000.jpg").read_bytes() == fake.files["files/shots/20261230-120000-000.jpg"]
    assert "새로 가져옴 2개" in capsys.readouterr().out
    phone.main(["shots"])
    assert "새로 가져옴 0개" in capsys.readouterr().out


def test_sheets_rotates_r90_clockwise_and_removes_exif(fake):
    from PIL import ImageDraw

    image = Image.new("RGB", (20, 10), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 9, 4), fill="red")
    draw.rectangle((10, 0, 19, 4), fill="green")
    draw.rectangle((0, 5, 9, 9), fill="blue")
    draw.rectangle((10, 5, 19, 9), fill="yellow")
    raw = io.BytesIO()
    image.save(raw, "JPEG", quality=100, exif=Image.Exif())
    name = "20261227-120000-001_r90.jpg"
    fake.files[f"files/sheets/{name}"] = raw.getvalue()
    phone.main(["sheets"])
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    with Image.open(folder / name) as upright:
        assert upright.size == (10, 20)
        assert upright.getpixel((2, 2))[2] > 150  # source lower-left -> output upper-left
        assert upright.getpixel((7, 2))[0] > 150  # source upper-left -> output upper-right
        assert upright.getpixel((2, 17))[0] > 150  # source lower-right -> output lower-left
        assert upright.getpixel((7, 17))[1] > 100  # source upper-right -> output lower-right
        assert 274 not in upright.getexif()


def test_sheets_ignores_names_outside_the_app_pattern(fake, capsys):
    fake.files["files/sheets/random.jpg"] = sheet_jpeg()
    fake.files["files/sheets/20261227-120000-001_r45.jpg"] = sheet_jpeg()
    phone.main(["sheets"])
    assert "새로 가져옴 0개 · 이미 있었음 0개 · 건너뜀 0개" in capsys.readouterr().out
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    assert list(folder.iterdir()) == []


def put_photo(folder, name="20261227-120000-001_r0.jpg", entries=None):
    image = Image.new("RGB", (200, 120), "white")
    # 누운 책: 세워진 왼쪽 위, 오른쪽 위, 오른쪽 아래, 왼쪽 아래 순서
    image.paste("red", (120, 12, 180, 60))
    image.paste("green", (120, 60, 180, 108))
    image.paste("blue", (20, 60, 80, 108))
    image.paste("yellow", (20, 12, 80, 60))
    path = folder / name
    image.save(path, "JPEG", quality=100)
    if entries is None:
        entries = [{"title": "구름 빵", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]}]
    path.with_suffix(".json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    return path


def test_put_view_only_uprights_crop_and_lists_statuses(fake, capsys):
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    photo = put_photo(folder)
    original_keys = set(fake.files)
    phone.main(["put"])
    result = capsys.readouterr().out
    assert "구름 빵 · 넣음 예정" in result
    assert set(fake.files) == original_keys
    with Image.open(folder / "put.jpg") as sheet:
        assert sheet.size == (360, 480)
    # 첫째 모서리는 source 오른쪽 위, 이어서 source 오른쪽 아래/왼쪽 아래/왼쪽 위
    with Image.open(io.BytesIO(phone.perspective(photo.read_bytes(), [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]))) as upright:
        assert upright.size == (95, 100)
        assert upright.getpixel((8, 8))[0] > 150
        assert upright.getpixel((88, 8))[1] > 100
        assert upright.getpixel((88, 88))[2] > 150
        assert upright.getpixel((8, 88))[0] > 150


def test_put_send_is_idempotent_and_reports_existing_and_missing(fake, capsys):
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    put_photo(folder, entries=[
        {"title": "구름 빵", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]},
        {"title": "구름빵", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]},
        {"title": "없는 책", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]},
    ])
    phone.main(["put", "--send"])
    first = capsys.readouterr().out
    assert "구름 빵 · 폰에 넣음" in first
    assert "구름빵 · 이미 기다림" in first
    assert "없는 책 · 녹음 없음" in first
    jpgs = [name for name in fake.files if name.startswith("files/pending/") and name.endswith(".jpg")]
    assert len(jpgs) == 1
    phone.main(["put", "--send"])
    second = capsys.readouterr().out
    assert "구름 빵 · 이미 기다림" in second
    assert len([name for name in fake.files if name.startswith("files/pending/") and name.endswith(".jpg")]) == 1


def test_put_reports_covered_and_unread_sheets(fake, capsys):
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    put_photo(folder, entries=[
        {"title": "구름 빵", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]},
        {"title": "사과가 쿵", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]},
    ])
    fake.files["files/covers/covers.tsv"] = "abcd\t사과가 쿵\n".encode()
    fake.files["files/covers/abcd.jpg"] = b"cover"
    phone.main(["put"])
    assert "사과가 쿵 · 표지 있음" in capsys.readouterr().out

    image_only = folder / "20261227-120001-002_r0.jpg"
    Image.new("RGB", (20, 10), "white").save(image_only, "JPEG")
    phone.main(["sheets"])
    result = capsys.readouterr().out
    assert "아직 안 읽은 사진 1장" in result
    assert "20261227-120001-002_r0.jpg" in result


@pytest.mark.parametrize("corners", [
    [[.1, .1], [.9, .1], [.9, .9]],
    [[.1, .1], [.1, .9], [.9, .9], [.9, .1]],  # 거울 방향
    [[.1, .1], [.11, .1], [.11, .11], [.1, .11]],  # 1% 미만
])
def test_put_rejects_bad_corners(fake, capsys, corners):
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    put_photo(folder, entries=[{"title": "구름 빵", "corners": corners}])
    phone.main(["put"])
    assert "구름 빵 · 귀퉁이 이상" in capsys.readouterr().out
    assert not (folder / "put.jpg").exists()


def test_put_continues_after_interrupted_transfer(fake, capsys):
    folder = Path(phone.data_dir("personal-storybook-reader", "sheets"))
    put_photo(folder, entries=[
        {"title": "구름 빵", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]},
        {"title": "사과가 쿵", "corners": [[.6, .1], [.6, .9], [.1, .9], [.1, .1]]},
    ])
    fake.cut_at = 4
    phone.main(["put", "--send"])
    result = capsys.readouterr().out
    assert "보내다 끊김" in result
    assert "사과가 쿵" in result
    assert not any(name.endswith(".tmp") for name in fake.files)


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
    assert not any(call[0] == "exec-in" for call in fake.calls)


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
