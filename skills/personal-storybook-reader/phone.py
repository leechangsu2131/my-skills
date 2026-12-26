"""노트9 에 앱을 손 안 대고 새로 까는 도구.

처음 한 번:   phone.py link            USB 로 연결한 폰을 와이파이로도 부를 수 있게 하고 주소를 적어 둔다.
그 뒤로 늘:   phone.py install [apk]   덮어 설치하고 버전을 확인한다(표지·녹음은 남는다). 꽂혀 있으면 USB 로, 아니면 와이파이로.
              phone.py log             앱 기록 최근 것.
폰을 껐다 켜면 와이파이 연결이 풀린다 → USB 로 꽂고 link 를 다시 한 번.
"""
import json
import os
import pathlib
import re
import socket
import subprocess
import sys

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

PACKAGE = "com.mystorybook.reader"
PORT = 5555
APK = pathlib.Path(__file__).parent / "android/app/build/outputs/apk/debug/app-debug.apk"


def adb(*args, serial=None, timeout=60):
    exe = pathlib.Path(os.environ.get("ANDROID_HOME") or pathlib.Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk") / "platform-tools/adb.exe"
    done = subprocess.run([str(exe), *(["-s", serial] if serial else []), *args], capture_output=True, timeout=timeout)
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


def main(argv):
    command = argv[0] if argv else ""
    if command == "link":
        link()
    elif command == "install":
        install(pathlib.Path(argv[1]) if len(argv) > 1 else APK)
    elif command == "log":
        print(adb("logcat", "-d", "-t", "200", "-s", "Storybook", "AndroidRuntime:E", serial=phone()))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
