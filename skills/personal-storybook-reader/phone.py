"""노트9 에 앱을 손 안 대고 새로 까는 도구.

처음 한 번:   phone.py link            USB 로 연결한 폰을 와이파이로도 부를 수 있게 하고 주소를 적어 둔다.
그 뒤로 늘:   phone.py install [apk]   덮어 설치하고 버전을 확인한다(표지·녹음은 남는다). 꽂혀 있으면 USB 로, 아니면 와이파이로.
              phone.py log             앱 기록 최근 것.
폰을 껐다 켜면 와이파이 연결이 풀린다 → USB 로 꽂고 link 를 다시 한 번.

이름을 기다리는 표지: phone.py covers               폰에서 가져와 번호 붙인 한 장(sheet.jpg)과 '번호 → id'(pending.json)를 만든다.
                      phone.py name <id> <제목>    녹음 목록에 있는 제목을 적어 준다. 등록은 앱이 한다.
원본 여러 권 사진:   phone.py sheets              폰에서 원본을 집 PC 로 가져온다(폰에는 그대로 둔다).
표지 자르기 살피기:  phone.py shots               찍은 원본·귀퉁이를 가져온다. 아이·방이 찍힐 수 있어 선생님께 여쭌 뒤에.
                      phone.py put [--send] [사진] AI 가 적은 사진.json 표지를 잘라 put.jpg 로 보고, --send 때만 폰에 넣는다.
"""
import difflib
import hashlib
import io
import json
import math
import os
import pathlib
import re
import socket
import subprocess
import sys
import unicodedata

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

PACKAGE = "com.mystorybook.reader"
PORT = 5555
APK = pathlib.Path(__file__).parent / "android/app/build/outputs/apk/debug/app-debug.apk"


def adb(*args, serial=None, timeout=60, data=None, raw=False):
    """raw 면 표준 출력 바이트를 그대로(그림·파일 받기), adb 가 실패하면 끝낸다. data 는 폰 쪽에 넘길 내용."""
    exe = pathlib.Path(os.environ.get("ANDROID_HOME") or pathlib.Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk") / "platform-tools/adb.exe"
    try:
        done = subprocess.run([str(exe), *(["-s", serial] if serial else []), *args], capture_output=True, timeout=timeout, input=data)
    except subprocess.TimeoutExpired:   # 그대로 두면 오류 글에 폰 주소가 찍힌다
        sys.exit("폰이 대답하지 않음 → 켜져 있고 같은 와이파이인지 보고 다시")
    if raw:
        if done.returncode != 0:
            why = done.stderr.decode("utf-8", "replace").strip()
            sys.exit("폰에서 읽지 못함: " + (why.replace(serial, "폰") if serial else why)[-300:])
        return done.stdout
    return (done.stdout + done.stderr).decode("utf-8", "replace").strip()


def memo():
    return data_dir("personal-storybook-reader") / "phone.json"


def serial_of(address):
    return adb("shell", "getprop", "ro.serialno", serial=address, timeout=15)


def usb_devices(listing):
    """`adb devices` 출력에서 USB 로 꽂힌 폰만. (번호, 상태)"""
    rows = re.findall(r"^(\S+)\t(\S+)", listing, re.M)
    return [(name, state) for name, state in rows if ":" not in name and not name.startswith("emulator-")]


def link():
    found = usb_devices(adb("devices"))
    if not found:
        sys.exit("USB 로 연결된 폰이 없음 → 폰: 설정 → 개발자 옵션 → USB 디버깅 켜기, 데이터 되는 케이블인지 보기")
    if len(found) > 1:
        sys.exit("폰이 여러 대 꽂혀 있음 → 노트9 만 남기기")
    name, state = found[0]
    if state != "device":
        sys.exit("폰 화면에서 '이 컴퓨터에서 항상 허용' 을 켜고 허용을 눌러 주세요")
    address = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", adb("shell", "ip", "-f", "inet", "addr", "show", "wlan0", serial=name))
    if not address:
        sys.exit("폰이 와이파이에 연결되어 있지 않음")
    serial = serial_of(name)
    print(adb("tcpip", str(PORT), serial=name))
    adb("wait-for-device", serial=name, timeout=30)
    where = f"{address[1]}:{PORT}"
    print(adb("connect", where))
    if serial_of(where) != serial:
        adb("disconnect", where)
        adb("usb", serial=name)   # 쓰지 못할 문은 열어 두지 않는다
        sys.exit(f"와이파이로는 연결되지 않음 → 폰({address[1]})과 PC 가 같은 공유기인지 보기. 꽂아 둔 채 phone.py install 은 됨")
    memo().write_text(json.dumps({"address": where, "serial": serial}), encoding="utf-8")
    print("연결됨 — 이제 케이블을 빼도 됩니다")


def opened(host, wait):
    try:
        with socket.create_connection((host, PORT), wait):
            return True
    except OSError:
        return False


def phone():
    """꽂혀 있으면 그 폰, 아니면 적어 둔 폰. 공유기가 주소를 바꿨으면 이웃 기기 가운데 같은 번호의 폰을 찾는다."""
    plugged = [name for name, state in usb_devices(adb("devices")) if state == "device"]
    if len(plugged) == 1:
        return plugged[0]
    if not memo().is_file():
        sys.exit("아직 연결한 적 없음 → USB 로 꽂고 phone.py link")
    saved = json.loads(memo().read_text(encoding="utf-8"))
    home = saved["address"].rsplit(".", 1)[0]
    near = re.findall(r"\d+\.\d+\.\d+\.\d+", subprocess.run(["arp", "-a"], capture_output=True).stdout.decode("ascii", "replace"))
    hosts = [saved["address"].split(":")[0]] + [h for h in near if h.startswith(home + ".") and not h.endswith(".255")]
    for host in dict.fromkeys(hosts):
        if not opened(host, 5 if host == hosts[0] else 1):   # 화면이 꺼진 폰은 0.4초 넘게 걸리기도 한다
            continue
        where = f"{host}:{PORT}"
        adb("connect", where)
        if serial_of(where) == saved["serial"]:
            memo().write_text(json.dumps({**saved, "address": where}), encoding="utf-8")
            return where
        adb("disconnect", where)
    sys.exit("폰을 찾지 못함 → 켜져 있고 같은 와이파이인지 보기. 껐다 켰으면 USB 로 꽂고 phone.py link")


def version(where):
    found = re.search(r"versionName=(\S+)", adb("shell", "dumpsys", "package", PACKAGE, serial=where))
    return found[1] if found else "없음"


def install(apk):
    if not apk.is_file():
        sys.exit(f"설치 파일이 없음: {apk}")
    where = phone()
    before = version(where)
    result = adb("install", "-r", str(apk), serial=where, timeout=300)
    if "Success" not in result:
        sys.exit("설치 실패: " + result[-400:])
    # 아이콘을 누른 것과 같되 남은 화면을 치우고 연다(0x10008000 = NEW_TASK|CLEAR_TASK). 설치해도 '파일 고르기' 화면은 남아서, 치우지 않으면 앱 대신 그것이 뜬다
    adb("shell", "am", "start", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER", "-f", "0x10008000", "-n", f"{PACKAGE}/.MainActivity", serial=where)
    print(f"설치됨: {before} → {version(where)}")


ID = re.compile(r"[0-9a-f]{16}")


def read(where, *command):
    """앱 안에서 명령을 돌리고 출력 바이트를 그대로 받는다. exec-out 이라야 그림이 깨지지 않는다."""
    out = adb("exec-out", "run-as", PACKAGE, *command, serial=where, raw=True)
    if out.startswith(b"run-as:"):
        sys.exit("앱 안을 열지 못함 → 집 PC 에서 만든(debug) 앱이 깔려 있는지 보기: " + out.decode("utf-8", "replace").strip())
    return out


def names(where, folder):
    """앱 안 폴더의 파일 이름. 아직 없는 폴더면 빈 목록."""
    # ls 를 바로 부르면 여러 칸으로 나누고 빈칸 앞에 역슬래시도 붙인다(노트9 도 그렇다) → 통로(|)로 받으면 한 줄에 하나씩 온다.
    # adb 는 낱말마다 따옴표로 감싸 보낸다 → | 는 sh -c 의 한 덩어리 안에 둔다
    lines = read(where, "sh", "-c", f"ls {folder} 2>&1 | cat").decode("utf-8", "replace").splitlines()
    if lines and lines[0].startswith("ls:"):
        if "No such file" in lines[0]:
            return []
        sys.exit("폰에서 읽지 못함: " + lines[0])
    return [line for line in lines if line]


def pending_ids(where):
    """앱의 PendingCovers.list() 와 같은 차례(order.txt, 거기 없는 것은 뒤에)."""
    files = names(where, "files/pending")
    present = [n[:-4] for n in files if n.endswith(".jpg") and ID.fullmatch(n[:-4])]
    order = read(where, "cat", "files/pending/order.txt").decode("utf-8", "replace").split() if "order.txt" in files else []
    listed = [i for i in dict.fromkeys(order) if i in present]
    return listed + sorted(set(present) - set(listed)), files


def recordings(where):
    """앱 안 녹음의 책 제목. {견줄 열쇠: 제목}. 이름 규칙은 reader.py 것(크기 제한은 앱이 가져올 때 이미 걸렀다)."""
    from reader import norm_title, title_display
    titles = {}
    for name in names(where, "files/recordings"):
        path = pathlib.PurePosixPath(unicodedata.normalize("NFC", name))
        if path.suffix.lower() not in {".m4a", ".mp3", ".wav", ".aac", ".mp4"}:
            continue
        stem = path.stem
        if not stem.startswith("그림책 ") and (re.match(r"음성\s*\d", stem) or stem.startswith(("통화 녹음", "통화녹음")) or re.fullmatch(r"\d+", stem)):
            continue
        if norm_title(stem):
            titles.setdefault(norm_title(stem), title_display(stem))
    return titles


def covered(where):
    """표지를 이미 등록한 책의 열쇠."""
    from reader import norm_title
    photos = set(names(where, "files/covers"))
    if "covers.tsv" not in photos:
        return set()
    rows = [line.split("\t", 1) for line in read(where, "cat", "files/covers/covers.tsv").decode("utf-8", "replace").splitlines()]
    return {norm_title(row[1]) for row in rows if len(row) == 2 and f"{row[0]}.jpg" in photos}


def make_sheet(photos, out):
    """[(번호, jpeg)] 를 번호 붙인 한 장으로."""
    from PIL import Image, ImageDraw, ImageOps
    width, height = 360, 480
    columns = min(8, math.ceil(math.sqrt(len(photos))))
    sheet = Image.new("RGB", (columns * width, math.ceil(len(photos) / columns) * height), (60, 60, 60))
    for index, (number, jpeg) in enumerate(photos):
        x, y = index % columns * width, index // columns * height
        with Image.open(io.BytesIO(jpeg)) as image:
            small = ImageOps.contain(ImageOps.exif_transpose(image).convert("RGB"), (width - 12, height - 12))
        sheet.paste(small, (x + (width - small.width) // 2, y + (height - small.height) // 2))
        label = Image.new("RGB", (6 * len(str(number)) + 8, 15), "white")
        ImageDraw.Draw(label).text((4, 2), str(number), fill="black")
        sheet.paste(label.resize((label.width * 4, label.height * 4), Image.NEAREST), (x + 6, y + 6))
    sheet.save(out, quality=90)


def covers():
    where = phone()
    ids, files = pending_ids(where)
    folder = data_dir("personal-storybook-reader", "pending")
    # 지난번에 가져온 것은 치운다. 폰에서 이미 등록·버린 것이 남아 있으면 헷갈린다.
    for old in folder.iterdir():
        if old.name in {"sheet.jpg", "pending.json"} or (old.suffix == ".jpg" and ID.fullmatch(old.stem)):
            old.unlink()
    photos, numbers = [], {}
    for cover in ids:
        jpeg = read(where, "cat", f"files/pending/{cover}.jpg")
        if hashlib.sha256(jpeg).hexdigest()[:16] != cover:   # id 가 그림 내용이라 깨졌는지 알 수 있다
            print(f"건너뜀: {cover} — 그림이 다 오지 않았음(다시 해 보기)")
            continue
        (folder / f"{cover}.jpg").write_bytes(jpeg)
        number = len(photos) + 1
        photos.append((number, jpeg))
        numbers[str(number)] = cover
        named = " (이름 적어 둠, 아직 등록 안 됨)" if f"{cover}.title" in files else ""
        print(f"{number}  {cover}{named}")
    if photos:
        make_sheet(photos, folder / "sheet.jpg")
        (folder / "pending.json").write_text(json.dumps(numbers, indent=2), encoding="utf-8")
        print(f"이름을 기다리는 표지 {len(photos)}장 → {folder / 'sheet.jpg'}")
    else:
        print("가져온 표지 없음")
    done = covered(where)
    missing = sorted(title for key, title in recordings(where).items() if key not in done)
    print(f"\n표지가 없는 녹음 {len(missing)}권")
    for title in missing:
        print(f"  {title}")


SHEET_PHOTO = re.compile(r"([0-9]{8}-[0-9]{6}-[0-9]{3})_r(0|90|180|270)\.jpg\Z")


def sheets():
    """원본 사진을 가져와 이름에 적힌 방향으로 세워 저장한다."""
    from PIL import Image

    where = phone()
    folder = data_dir("personal-storybook-reader", "sheets")
    imported = existing = skipped = 0
    for name in names(where, "files/sheets"):
        match = SHEET_PHOTO.fullmatch(name)
        if not match:
            continue
        target = folder / name
        if target.exists():
            existing += 1
            continue
        remote = f"files/sheets/{name}"
        size = read(where, "wc", "-c", remote).split()   # 폰은 '크기 파일이름' 으로 답한다
        try:
            expected = int(size[0])
        except (IndexError, ValueError):
            print(f"건너뜀: {name} — 폰 크기를 읽지 못함")
            skipped += 1
            continue
        raw = read(where, "cat", remote)
        if len(raw) != expected:
            print(f"건너뜀: {name} — 받은 {len(raw)}B, 폰 {expected}B")
            skipped += 1
            continue
        rotation = int(match.group(2))
        temp = target.with_name(target.name + ".tmp")
        try:
            with Image.open(io.BytesIO(raw)) as image:
                turn = {0: None, 90: Image.Transpose.ROTATE_270,
                        180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}[rotation]
                upright = image.copy() if turn is None else image.transpose(turn)
                upright.save(temp, "JPEG", quality=95, exif=b"")
                upright.close()
            temp.replace(target)
        except Exception as error:
            temp.unlink(missing_ok=True)
            print(f"건너뜀: {name} — JPEG 를 읽지 못함 ({type(error).__name__})")
            skipped += 1
            continue
        imported += 1
    unread = sorted(name for name in folder.glob("*.jpg") if SHEET_PHOTO.fullmatch(name.name) and not name.with_suffix(".json").is_file())
    print(f"새로 가져옴 {imported}개 · 이미 있었음 {existing}개 · 건너뜀 {skipped}개 → {folder}")
    if unread:
        print(f"아직 안 읽은 사진 {len(unread)}장")
        for name in unread:
            print(f"  {name.name}")


SHOT = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9]{3}\.(jpg|txt)\Z")


def shots():
    """표지를 찍은 원본과 귀퉁이(files/shots, 앱이 40장까지 둠)를 가져온다. 저절로 자르기를 고칠 때만."""
    where = phone()
    folder = data_dir("personal-storybook-reader", "shots")
    new = 0
    for name in names(where, "files/shots"):
        if not SHOT.fullmatch(name) or (folder / name).exists():
            continue
        remote = f"files/shots/{name}"
        size = read(where, "wc", "-c", remote).split()
        raw = read(where, "cat", remote)
        if not size or str(len(raw)).encode() != size[0]:
            print(f"건너뜀: {name} — 크기가 다름")
            continue
        temp = folder / (name + ".tmp")
        temp.write_bytes(raw)
        temp.replace(folder / name)
        new += 1
    print(f"새로 가져옴 {new}개 → {folder}")


def atomic_phone_file(where, path, data):
    """내용을 임시 파일에 보내 확인하고 원래 이름으로 바꾼다."""
    temp = path + ".tmp"
    try:
        # 윈도우 adb 의 shell -T 는 0x1A 바이트에서 끊는다 → exec-in 은 바이트 그대로
        adb("exec-in", f"run-as {PACKAGE} sh -c 'cat > {temp}'", serial=where, data=data)
        if read(where, "cat", temp) != data:
            adb("shell", "run-as", PACKAGE, "rm", "-f", temp, serial=where)
            print(f"보내다 끊김: {path} — 임시 파일 바이트가 다름; 다시 실행")
            return False
        failed = adb("shell", "run-as", PACKAGE, "mv", temp, path, serial=where)
        if failed:
            print(f"보내다 끊김: {path} — 이름 바꾸기 실패: {failed.replace(where, '폰')[-200:]}")
            return False
        return True
    except SystemExit as error:
        print(f"보내다 끊김: {path} — {error}")
        return False


def perspective(jpeg, corners):
    """세워진 순서의 비율 귀퉁이로 표지를 펴서 JPEG 바이트를 만든다."""
    import cv2
    import numpy as np

    image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None or not isinstance(corners, list) or len(corners) != 4:
        raise ValueError("귀퉁이 4개가 필요함")
    height, width = image.shape[:2]
    points = np.asarray(corners, dtype=np.float32)
    if points.shape != (4, 2) or not np.isfinite(points).all():
        raise ValueError("귀퉁이 모양이 아님")
    if (points < -0.02).any() or (points > 1.02).any():
        raise ValueError("귀퉁이가 사진 밖")
    points = np.clip(points, 0, 1) * np.array([width - 1, height - 1], dtype=np.float32)
    crosses = []
    for i in range(4):
        a, b, c = points[i], points[(i + 1) % 4], points[(i + 2) % 4]
        first, second = b - a, c - b
        crosses.append(float(first[0] * second[1] - first[1] * second[0]))
    if not all(value > 1e-3 for value in crosses):
        raise ValueError("귀퉁이가 볼록한 시계 방향이 아님")
    area = abs(float(cv2.contourArea(points)))
    if area < width * height * 0.01:
        raise ValueError("표지가 사진의 1%보다 작음")
    tl, tr, br, bl = points
    out_width = max(1, round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))))
    out_height = max(1, round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))))
    scale = min(1.0, 1200 / max(out_width, out_height))
    out_width, out_height = max(1, round(out_width * scale)), max(1, round(out_height * scale))
    destination = np.array([[0, 0], [out_width - 1, 0], [out_width - 1, out_height - 1], [0, out_height - 1]], dtype=np.float32)
    warped = cv2.warpPerspective(image, cv2.getPerspectiveTransform(points, destination), (out_width, out_height))
    ok, encoded = cv2.imencode(".jpg", warped, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("JPEG 로 만들지 못함")
    return encoded.tobytes()


def put(argv):
    from reader import norm_title

    send = "--send" in argv
    selected = [arg for arg in argv if arg != "--send"]
    if len(selected) > 1:
        sys.exit("사진 이름은 하나만 줄 수 있음")
    folder = data_dir("personal-storybook-reader", "sheets")
    photos = sorted(p for p in folder.glob("*.jpg") if SHEET_PHOTO.fullmatch(p.name) and p.with_suffix(".json").is_file())
    if selected:
        wanted = selected[0]
        photos = [p for p in photos if p.name == wanted or p.stem == wanted]
        if not photos:
            sys.exit(f"읽은 사진을 못 찾음: {wanted}")
    if not photos:
        print("읽은 사진 없음")
        return

    where = phone()
    recordings_by_key = recordings(where)
    covered_keys = covered(where)
    pending_titles = set()
    ids, files = pending_ids(where)
    pending_image_ids = {f"{cover}.jpg" for cover in ids}
    for cover in ids:
        title_file = f"files/pending/{cover}.title"
        if f"{cover}.title" in files:
            try:
                pending_titles.add(norm_title(read(where, "cat", title_file).decode("utf-8")))
            except (UnicodeDecodeError, SystemExit):
                pass
    import cv2
    rendered, staged = [], []
    for photo in photos:
        source = photo.read_bytes()
        try:
            entries = json.loads(photo.with_suffix(".json").read_text(encoding="utf-8"))
            if not isinstance(entries, list):
                raise ValueError("JSON 은 목록이어야 함")
        except (OSError, json.JSONDecodeError, ValueError) as error:
            print(f"{photo.name}: 귀퉁이 이상 — JSON 을 읽지 못함 ({error})")
            continue
        for entry in entries:
            title = str(entry.get("title", "")).strip() if isinstance(entry, dict) else ""
            try:
                crop = perspective(source, entry.get("corners") if isinstance(entry, dict) else None)
            except (ValueError, TypeError, cv2.error) as error:
                print(f"{title or '(제목 없음)'} · 귀퉁이 이상 ({error})")
                continue
            number = len(rendered) + 1
            rendered.append((number, crop))
            key = norm_title(title)
            if not title or key not in recordings_by_key:
                close = difflib.get_close_matches(key, list(recordings_by_key), n=3, cutoff=0.4) if key else []
                status = "녹음 없음" + (" (비슷한 제목: " + ", ".join(recordings_by_key[k] for k in close) + ")" if close else "")
            elif key in covered_keys:
                status = "표지 있음"
            elif key in pending_titles:
                status = "이미 기다림"
            else:
                status = "넣음 예정"
                pending_titles.add(key)
            print(f"{number}  {title or '(제목 없음)'} · {status}")
            staged.append((title, key, crop, status))
    if rendered:
        make_sheet(rendered, folder / "put.jpg")
    if not send:
        return
    adb("shell", "run-as", PACKAGE, "mkdir", "-p", "files/pending", serial=where)
    for title, key, crop, status in staged:
        if status != "넣음 예정":
            continue
        cover = hashlib.sha256(crop).hexdigest()[:16]
        image_path = f"files/pending/{cover}.jpg"
        if f"{cover}.jpg" not in pending_image_ids and not atomic_phone_file(where, image_path, crop):
            continue
        if atomic_phone_file(where, f"files/pending/{cover}.title", (recordings_by_key[key] + "\n").encode("utf-8")):
            print(f"{title} · 폰에 넣음")


def name_cover(cover, title):
    from reader import norm_title
    if not ID.fullmatch(cover):
        sys.exit("id 모양이 아님 → phone.py covers 가 보여 준 16자리를 쓰기(번호가 아님)")
    where = phone()
    titles = recordings(where)
    key = norm_title(title)
    if key not in titles:
        close = difflib.get_close_matches(key, titles, n=3, cutoff=0.4)
        sys.exit(f"녹음 목록에 없는 제목: {title}" + (" → 비슷한 것: " + ", ".join(titles[k] for k in close) if close else ""))
    if f"{cover}.jpg" not in names(where, "files/pending"):
        sys.exit("폰에 그 표지가 없음(이미 등록했거나 버림) → phone.py covers 로 다시 보기")
    data = (titles[key] + "\n").encode("utf-8")
    if not atomic_phone_file(where, f"files/pending/{cover}.title", data):
        sys.exit("폰에 다 쓰이지 않았음 → 다시 해 보기")
    print(f"적어 둠: {cover} → {titles[key]} (앱이 등록하면 covers 목록에서 빠짐)")


def main(argv):
    command = argv[0] if argv else ""
    if command == "link":
        link()
    elif command == "install":
        install(pathlib.Path(argv[1]) if len(argv) > 1 else APK)
    elif command == "log":
        print(adb("logcat", "-d", "-t", "200", "-s", "Storybook", "AndroidRuntime:E", serial=phone()))
    elif command == "covers":
        covers()
    elif command == "sheets":
        sheets()
    elif command == "shots":
        shots()
    elif command == "put":
        put(argv[1:])
    elif command == "name" and len(argv) > 2:
        name_cover(argv[1], " ".join(argv[2:]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
