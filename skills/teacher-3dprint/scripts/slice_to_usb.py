"""STL(또는 ZIP) → 뱀부 스튜디오 슬라이싱(창 없이) → 프린터 USB 에 헷갈리지 않는 이름으로 저장.

    python slice_to_usb.py 파일.zip --name 칸막이_끼움식 --labels "뒤왼쪽판,뒤오른쪽판,앞판"
    python slice_to_usb.py --chat 185 --name 칸막이_끼움식     # 그 번호 프로필의 열린 Claude 대화에서 먼저 받기
    python slice_to_usb.py 파일.stl --dry-run                   # USB 에는 안 넣고 결과만

USB 모양: <USB>:\\<이름>_<월일>\\<번호>_<설명>_<걸리는 시간>.gcode.3mf  — 있던 파일은 덮어쓰지 않는다.
"""
from __future__ import annotations

import argparse, collections, concurrent.futures, datetime, hashlib, json, os, pathlib, re, shutil
import string, struct, subprocess, sys, tempfile, time, zipfile

sys.path.insert(0, str(next(p / "_shared" for p in pathlib.Path(__file__).resolve().parents
                            if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

STUDIO = pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Bambu Studio"
PROFILES = STUDIO / "resources" / "profiles" / "BBL"
PRINTER, MACHINE = "Bambu Lab P2S", "Bambu Lab P2S 0.4 nozzle"
PROCESS = "0.20mm Standard @BBL P2S"
FILAMENT = {"PLA": "Bambu PLA Basic @BBL P2S", "PETG": "Bambu PETG Basic @BBL P2S 0.4 nozzle"}
BED_TYPE = "Textured PEI Plate"
BED, EDGE = 256.0, 0.5          # 판 크기, 첫 층이 판 끝에서 떨어져야 하는 거리(mm)
SLENDER = 5                     # 바닥에 선 부품의 높이/두께가 이보다 크면 브림을 켠다


# ── 설정 ────────────────────────────────────────────────────────────────
def flat(kind: str, name: str) -> dict:
    """CLI 는 inherits·include 를 따라가지 않아 판 크기까지 빠진다 → 부모까지 펼친다."""
    d = json.loads((PROFILES / kind / f"{name}.json").read_text(encoding="utf-8"))
    out = flat(kind, d["inherits"]) if d.get("inherits") else {}
    inc = d.get("include") or []
    for i in [inc] if isinstance(inc, str) else inc:
        out.update({k: v for k, v in flat(kind, i).items()
                    if k not in ("name", "type", "from", "instantiation", "setting_id")})
    out.update(d)
    for k in ("inherits", "include"):
        out.pop(k, None)
    out["from"] = "system"
    return out


def write_settings(folder: pathlib.Path, a, brim: float) -> None:
    machine, process, fil = flat("machine", MACHINE), flat("process", PROCESS), flat("filament", FILAMENT[a.material])
    machine["z_hop_types"] = ["Normal Lift" for _ in machine["z_hop_types"]]
    process.update(sparse_infill_pattern=a.infill, sparse_infill_density=f"{a.density}%",
                   enable_support="1" if a.support else "0")
    if a.brim == 0:
        process["brim_type"] = "no_brim"
    elif brim:
        process.update(brim_type="outer_only", brim_width=f"{brim:g}")
    fil["filament_colour"] = ["#FFFFFF"]
    for n, d in (("machine", machine), ("process", process), ("filament", fil)):
        (folder / f"{n}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


# ── STL 살피기 ──────────────────────────────────────────────────────────
def triangles(path: pathlib.Path) -> list[tuple]:
    b = path.read_bytes()
    n = struct.unpack_from("<I", b, 80)[0] if len(b) >= 84 else -1
    if len(b) == 84 + n * 50:
        return [struct.unpack_from("<9f", b, 84 + i * 50 + 12) for i in range(n)]
    v = [float(x) for m in re.finditer(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", b) for x in m.groups()]
    if not v or len(v) % 9:
        raise SystemExit(f"❌ STL 로 읽을 수 없음: {path.name}")
    return [tuple(v[i:i + 9]) for i in range(0, len(v), 9)]


def shells(tris: list[tuple]) -> list[tuple]:
    """붙어 있는 덩어리마다 (최소 xyz, 최대 xyz)."""
    ids, par = {}, []

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    roots = []
    for t in tris:
        k = []
        for i in (0, 3, 6):
            p = tuple(round(c, 3) for c in t[i:i + 3])
            if p not in ids:
                ids[p] = len(par)
                par.append(len(par))
            k.append(find(ids[p]))
        par[k[1]] = k[0]
        par[find(k[2])] = find(k[0])
        roots.append(ids[tuple(round(c, 3) for c in t[:3])])
    box = collections.defaultdict(lambda: ([1e9] * 3, [-1e9] * 3))
    for t, r in zip(tris, roots):
        lo, hi = box[find(r)]
        for a in range(3):
            lo[a], hi[a] = min(lo[a], *t[a::3]), max(hi[a], *t[a::3])
    return list(box.values())


def inspect(path: pathlib.Path) -> dict:
    s = shells(triangles(path))
    z0 = min(lo[2] for lo, _ in s)
    size = [max(hi[a] for _, hi in s) - min(lo[a] for lo, _ in s) for a in range(3)]
    slender = max(((hi[2] - lo[2]) / max(0.01, min(hi[0] - lo[0], hi[1] - lo[1]))
                   for lo, hi in s if lo[2] - z0 < 0.05), default=0)

    def held(i):                     # 아래에서 받쳐 주는 덩어리가 겹쳐 있나
        lo, hi = s[i]
        return any(j != i and l[2] < lo[2] - 0.01 and h[2] >= lo[2] - 0.05
                   and all(l[a] < hi[a] and h[a] > lo[a] for a in (0, 1)) for j, (l, h) in enumerate(s))
    floating = sum(1 for i, (lo, _) in enumerate(s) if lo[2] - z0 > 0.05 and not held(i))
    return {"size": size, "slender": slender, "floating": floating}


# ── 슬라이싱 ────────────────────────────────────────────────────────────
def first_layer_margin(gcode: str) -> float:
    lo, hi, layer, feat = 1e9, -1e9, 0, ""
    for l in gcode.splitlines():
        if l.startswith("; CHANGE_LAYER"):
            layer += 1
            if layer > 1:
                break
        elif l.startswith("; FEATURE:"):
            feat = l[10:].strip()
        elif layer == 1 and feat != "Custom" and l.startswith("G1 "):
            m = re.match(r"G1 X([\d.-]+) Y([\d.-]+) E[\d.]", l)
            if m:
                lo, hi = min(lo, float(m[1]), float(m[2])), max(hi, float(m[1]), float(m[2]))
    return min(lo, BED - hi)


def slice_one(stl: pathlib.Path, a, work: pathlib.Path) -> dict:
    info = inspect(stl)
    if max(info["size"][:2]) > BED or info["size"][2] > BED:
        raise SystemExit(f"❌ {stl.name}: {[round(x) for x in info['size']]}mm — P2S(256mm)보다 큼")
    want = a.brim if a.brim is not None else (4 if info["slender"] > SLENDER else 0)
    for brim in [b for b in (want, 3, 2) if b <= want] or [0]:
        d = pathlib.Path(tempfile.mkdtemp(dir=work))
        shutil.copy(stl, d / "part.stl")
        write_settings(d, a, brim)
        cmd = [str(STUDIO / "bambu-studio.exe"), "--debug", "1", "--slice", "0", "--arrange", "1",
               "--load-settings", "machine.json;process.json", "--load-filaments", "filament.json",
               "--curr-bed-type", BED_TYPE, "--outputdir", str(d), "--export-3mf", "out.gcode.3mf", "part.stl"]
        p = subprocess.run(cmd, cwd=d, capture_output=True, timeout=600)
        r = json.loads((d / "result.json").read_text(encoding="utf-8")) if (d / "result.json").exists() else {}
        if p.returncode or r.get("return_code") or not (d / "out.gcode.3mf").exists():
            raise SystemExit(f"❌ {stl.name} 슬라이싱 실패: {r.get('error_string') or p.returncode}")
        g = (d / "plate_1.gcode").read_text(encoding="utf-8")
        margin = first_layer_margin(g)
        if margin >= EDGE or not brim:
            break
    plate = r["sliced_plates"][0]
    fix_3mf(d / "out.gcode.3mf", stl.name, g)
    return {"stl": stl, "file": d / "out.gcode.3mf", "sec": plate["total_predication"], "brim": brim, "margin": margin,
            "gram": float(re.search(r"total filament weight \[g\] : ([\d.]+)", g)[1]),
            "warn": plate.get("warning_message", ""), **info}


def fix_3mf(path: pathlib.Path, name: str, gcode: str) -> None:
    """CLI 가 비우는 프린터 모델 번호·첫 층 시간·부품 이름을 화면에서 내보낸 파일과 같게 채운다."""
    model = json.loads((PROFILES / "machine" / f"{PRINTER}.json").read_text(encoding="utf-8"))["model_id"]
    left = [int(x) for x in re.findall(r"^M73 P\d+ R(\d+)", gcode.split("; CHANGE_LAYER")[2]
                                       if gcode.count("; CHANGE_LAYER") > 1 else gcode, re.M)]
    total = re.search(r"^M73 P0 R(\d+)", gcode, re.M)
    first = max(0, int(total[1]) - left[0]) * 60 if left and total else 0
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for i in src.infolist():
            data = src.read(i)
            if i.filename == "Metadata/slice_info.config":
                t = data.decode("utf-8")
                t = re.sub(r'(key="printer_model_id" value=")[^"]*', rf"\g<1>{model}", t)
                t = re.sub(r'(key="first_layer_time" value=")[^"]*', rf"\g<1>{first}", t)
                data = t.replace('name="part.stl"', f'name="{name}"').encode("utf-8")
            dst.writestr(i, data)
    tmp.replace(path)


# ── Claude 대화에서 받기 ────────────────────────────────────────────────
def allow_downloads(hwnd: int, walk) -> None:
    """크롬이 '여러 파일 다운로드'를 물으면 [허용] (교사 허락 2026-12-24). 다른 권한 창의 [허용]은 누르지 않는다."""
    import uiautomation as ui
    nodes = [(k, (k.Name or "").strip()) for k in walk(ui.ControlFromHandle(hwnd))]
    at = next((i for i, (_, n) in enumerate(nodes) if n == "여러 파일 다운로드"), None)
    if at is None:
        return
    for k, n in nodes[at + 1:at + 4]:
        if n == "허용" and k.ControlTypeName == "ButtonControl":
            k.GetInvokePattern().Invoke()
            print("  크롬 '여러 파일 다운로드' → 허용")
            return


def from_chat(profile: str) -> list[pathlib.Path]:
    """왼쪽 아래 계정 단추가 '<번호> · …' 인 Claude 창에서 마지막으로 나온 파일을 받는다(마우스 안 움직임)."""
    import uiautomation as ui
    import win32gui
    wins = []
    win32gui.EnumWindows(lambda h, _: wins.append(h) if win32gui.IsWindowVisible(h)
                         and "Claude" in win32gui.GetWindowText(h) else None, None)

    def walk(c):
        for k in c.GetChildren():
            yield k
            if k.ControlTypeName != "TextControl":
                yield from walk(k)
    for h in wins:
        nodes = [(k, (k.Name or "").strip()) for k in walk(ui.ControlFromHandle(h))]
        if not any(re.match(rf"{re.escape(profile)}\s*·", n) for _, n in nodes):
            continue
        groups, cur = [], []
        for k, n in nodes:
            if n.startswith("입력 내용:"):
                groups.append(cur)
                cur = []
            elif k.ControlTypeName == "ButtonControl" and n.endswith(" 다운로드") and n != "모두 다운로드":
                cur.append(k)
        cards = next((g for g in reversed(groups + [cur]) if g), [])
        if not cards:
            raise SystemExit(f"❌ {profile} 대화에 내려받을 파일이 보이지 않음 — 파일이 나온 답까지 올려 두고 다시")
        down, got = pathlib.Path.home() / "Downloads", []
        for k in cards:
            label, before = k.Name, set(down.iterdir())
            k.GetInvokePattern().Invoke()
            new = []
            for turn in range(20):
                time.sleep(0.5)
                if turn in (3, 8):
                    allow_downloads(h, walk)
                new = [p for p in set(down.iterdir()) - before if p.suffix.lower() in (".stl", ".zip")]
                if new:
                    break
            got += new
            print(f"⬇ {new[0].name}" if new else
                  f"⚠ {label}: 안 받아짐 ")
        return got
    raise SystemExit(f"❌ 열린 Claude 창 가운데 {profile} 을 못 찾음")


# ── USB ─────────────────────────────────────────────────────────────────
def find_usb() -> pathlib.Path:
    """이동식 드라이브 가운데 프린터가 만든 폴더(timelapse·ipcam)가 있는 것 하나."""
    import ctypes
    k = ctypes.windll.kernel32
    hit = [pathlib.Path(f"{c}:/") for c in string.ascii_uppercase if k.GetDriveTypeW(f"{c}:\\") == 2
           and any(os.path.isdir(f"{c}:/{n}") for n in ("timelapse", "ipcam"))]
    if len(hit) != 1:
        raise SystemExit(f"❌ 프린터 USB 를 하나로 못 정함({[str(h) for h in hit]}) — 꽂고 다시, 또는 --usb E:")
    return hit[0]


def eject(usb: pathlib.Path) -> bool:
    """USB 안전하게 꺼내기. 다른 프로그램이 쓰고 있으면(잠그기 실패) 억지로 빼지 않고 False."""
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = w.HANDLE
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, w.LPVOID, w.DWORD, w.LPVOID, w.LPVOID]
    k.CloseHandle.argtypes = [w.HANDLE]
    drive = usb.drive
    if k.GetDriveTypeW(drive + "\\") != 2:        # 이동식만
        return False
    h = k.CreateFileW(rf"\\.\{drive}", 0xC0000000, 3, None, 3, 0, None)
    if h in (None, w.HANDLE(-1).value):
        return False
    try:
        def io(code):
            return bool(k.DeviceIoControl(h, code, None, 0, None, 0, ctypes.byref(w.DWORD()), None))
        for _ in range(10):
            if io(0x90018):                        # FSCTL_LOCK_VOLUME
                return io(0x90020) and io(0x2D4808)  # DISMOUNT → IOCTL_STORAGE_EJECT_MEDIA
            time.sleep(0.5)
        return False
    finally:
        k.CloseHandle(h)


def clean(s: str) -> str:
    return re.sub(r"\s+", "_", re.sub(r'[\\/:*?"<>|]', "", s)).strip("._") or "출력"


def hm(sec: float) -> str:
    h, m = divmod(round(sec / 60), 60)
    return f"{h}시간{m:02d}분" if h else f"{m}분"


def digest(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def put(src: pathlib.Path, dst: pathlib.Path) -> pathlib.Path:
    base, n = dst, 2
    while dst.exists():
        dst = base.with_name(base.name.replace(".gcode.3mf", f"_v{n}.gcode.3mf"))
        n += 1
    with open(src, "rb") as i, open(dst, "xb") as o:
        shutil.copyfileobj(i, o)
        o.flush()
        os.fsync(o.fileno())
    if digest(src) != digest(dst):
        raise SystemExit(f"❌ USB 에 쓴 파일이 원본과 다름: {dst}")
    return dst


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", type=pathlib.Path, help="STL·ZIP·폴더")
    ap.add_argument("--chat", help="크롬 프로필 번호(예: 185) — 그 Claude 대화의 마지막 파일을 받아서")
    ap.add_argument("--name", help="USB 폴더 이름(기본: 첫 파일 이름)")
    ap.add_argument("--labels", help="판마다 설명, 쉼표로(기본: STL 이름). 번호를 정하려면 0:끼움시험")
    ap.add_argument("--material", choices=FILAMENT, default="PLA")
    ap.add_argument("--infill", default="gyroid")
    ap.add_argument("--density", type=int, default=15)
    ap.add_argument("--brim", type=float, help="mm. 안 주면 가늘고 높은 부품이 있을 때만 4")
    ap.add_argument("--support", action="store_true")
    ap.add_argument("--usb")
    ap.add_argument("--no-eject", action="store_true", help="저장 뒤 USB 를 꺼내지 않음")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    files = list(a.files) + (from_chat(a.chat) if a.chat else [])
    if not files:
        ap.error("STL·ZIP 파일이나 --chat 이 필요함")
    usb = None if a.dry_run else pathlib.Path(a.usb.rstrip("\\/") + "/") if a.usb else find_usb()
    folder = f"{clean(a.name or files[0].stem)}_{datetime.date.today():%m%d}"
    with tempfile.TemporaryDirectory() as t:
        work, stls = pathlib.Path(t), []
        for f in files:
            if f.is_dir():
                stls += sorted(f.glob("*.stl"))
            elif f.suffix.lower() == ".zip":
                with zipfile.ZipFile(f) as z:
                    for n in sorted(n for n in z.namelist() if n.lower().endswith(".stl")):
                        p = work / f"z{len(stls)}" / pathlib.PurePosixPath(n).name
                        p.parent.mkdir()
                        p.write_bytes(z.read(n))
                        stls.append(p)
            else:
                stls.append(f)
        labels = [x.strip() for x in a.labels.split(",")] if a.labels else [s.stem for s in stls]
        if not stls or len(labels) != len(stls):
            raise SystemExit(f"❌ STL {len(stls)}개({', '.join(s.name for s in stls)}), 설명 {len(labels)}개 — 수가 다름")
        with concurrent.futures.ThreadPoolExecutor(3) as ex:
            done = list(ex.map(lambda s: slice_one(s, a, work), stls))
        keep = data_dir() / "slices" / folder
        keep.mkdir(parents=True, exist_ok=True)
        need = sum(r["file"].stat().st_size for r in done)
        if usb and shutil.disk_usage(usb).free < need * 1.1:
            raise SystemExit("❌ USB 빈 공간이 모자람")
        print(f"설정: {a.material} · 0.20mm · {a.infill} {a.density}% · Z hop 0.4 Normal · {BED_TYPE} · 서포트 {'켬' if a.support else '끔'}")
        for i, (r, label) in enumerate(zip(done, labels), 1):
            m = re.match(r"(\d+):(.+)", label)
            i, label = (m[1], m[2]) if m else (i, label)
            name = f"{i}_{clean(label)}_{hm(r['sec'])}.gcode.3mf"
            where = put(r["file"], keep / name)
            if usb:
                (usb / folder).mkdir(exist_ok=True)
                where = put(r["file"], usb / folder / name)
            print(f"✔ {where}  ← {r['stl'].name} · {r['gram']:.0f}g · 브림 {r['brim'] or '자동'} · 판 끝 여유 {r['margin']:.1f}mm")
            if r["floating"] and not a.support:
                print(f"  ⚠ 공중에 뜬 덩어리 {r['floating']}개 — 그림을 보고 --support 를 정하기")
            if r["margin"] < EDGE:
                print("  ⚠ 첫 층이 판 끝에 너무 가까움")
            if r["warn"]:
                print(f"  ⚠ 뱀부 스튜디오: {r['warn']}")
    if usb and not a.no_eject:
        print("⏏ USB 를 꺼냈음 — 뽑아도 됨" if eject(usb) else
              "⚠ USB 를 못 꺼냄(다른 프로그램이 쓰는 중) — 파일은 저장됨. 탐색기 창을 닫고 직접 꺼내기")


if __name__ == "__main__":
    main()
