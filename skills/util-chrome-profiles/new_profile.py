"""새 크롬 프로필 만들기 — 번호 하나로 '프로필 → 구글 로그인 → 계정 사진(번호 그림) → 안티그래비티 등록'까지.

python new_profile.py 177 178 [--photo-dir 폴더] [--skip-photo] [--skip-agy] [--keep-starter]
python new_profile.py 167 174 --startup-only        # 이미 있는 프로필에 시작 페이지만
python new_profile.py --folder "Profile 23" --startup-url https://claude.ai/new   # 폴더로(매니저 메뉴가 부름)

- 계정: google.env(admin-google-profile-picture 와 같은 파일)의 별칭 '학생<번호>' 줄 — 이메일·비밀번호.
  값은 출력하지 않는다. 비밀번호는 접근성 SetValue 로만 넣는다(키보드로 치면 다른 창에 들어갈 수 있음).
- 프로필: 로그인 안 된 '시작용' 프로필에서 'Chrome에 로그인'을 하면, 학교(관리) 계정이라 Chrome 이
  '새 직장 프로필'을 따로 만든다 — 이름이 기존 160~176 과 같은 '262aNNN (sc.gyo6.net)'. 시작용 프로필은
  끝에 지운다(--keep-starter 면 남겨 다음에 다시 씀).
- 사진: 그 프로필에서 myaccount '개인 정보 → 프로필 사진 → 기기에서 업로드' 로 <사진 폴더>\\<번호>.png.
  크롬 프로필 아이콘은 구글 계정 사진을 따라간다(몇 분 걸림).
- 시작 페이지: 설정 '시작 시 설정 → 특정 페이지 열기'에 https://claude.ai/new (--startup-url 로 바꿈, --skip-startup).
- 안티그래비티: util-ai-delegate `add agy <아이디> --email` 을 부른다(로그인 단추는 그쪽 login_clicker 가 누름).
- 크롬 프로필 매니저는 새 프로필을 다음에 켤 때 '미분류'에 보여 준다.
화면 흐름·주의는 KNOWHOW.md '새 프로필 만들기'.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "_shared"))
import skill_env  # noqa: E402

SKILL = "util-chrome-profiles"
DELEGATE = HERE.parent / "util-ai-delegate" / "delegate.py"
USER_DATA = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data"
PHONE = ("전화번호", "휴대전화 번호 확인", "Verify your phone", "2단계 인증", "본인 확인")
WRONG_PW = ("잘못된 비밀번호", "Wrong password", "비밀번호가 잘못")


class Stop(Exception):
    """사람이 봐야 하는 화면·시간 초과 — 그 계정만 멈추고 다음 계정으로."""


def _ensure_uia():
    """uiautomation·pywin32 가 없는 Python 이면 util-ai-delegate 가 찾는 Python 으로 다시 띄운다."""
    try:
        import uiautomation  # noqa: F401
        from win32com.propsys import propsys  # noqa: F401
        return
    except ImportError:
        pass
    sys.path.insert(0, str(DELEGATE.parent))
    import delegate
    py = delegate._uia_python(delegate._env_values())
    if not py:
        raise SystemExit("uiautomation 이 든 Python 을 못 찾음 — `pip install uiautomation pywin32` "
                         "또는 .env UTIL_AI_DELEGATE__UIA_PYTHON")
    raise SystemExit(subprocess.call([py, str(Path(__file__).resolve()), *sys.argv[1:]]))


# ---------------------------------------------------------------- 계정·경로

def google_env_path() -> Path | None:
    """admin-google-profile-picture 와 같은 순서: GOOGLE_WALLPAPER_ENV → 중앙 .env 옆 google.env."""
    given = os.environ.get("GOOGLE_WALLPAPER_ENV") or skill_env.env_values().get("GOOGLE_WALLPAPER_ENV")
    if given:
        return Path(os.path.expandvars(given))
    central = skill_env.central_env_path()
    return central.parent / "google.env" if central else None


def account(num: str, path: Path | None = None) -> tuple[str, str]:
    """google.env 에서 별칭 '학생<번호>'(또는 '<번호>')의 (이메일, 비밀번호)."""
    path = path or google_env_path()
    if not path or not path.is_file():
        raise Stop("google.env 를 못 찾음(.env GOOGLE_WALLPAPER_ENV 또는 '96. 인증\\google.env')")
    vals = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            vals[key.strip()] = value.strip().strip('"').strip("'")
    for key, alias in vals.items():
        m = re.fullmatch(r"GOOGLE_WALLPAPER_ACCOUNT_(\d+)_ALIAS", key)
        if m and alias in (f"학생{num}", str(num)):
            email = vals.get(f"GOOGLE_WALLPAPER_ACCOUNT_{m.group(1)}_EMAIL", "")
            password = vals.get(f"GOOGLE_WALLPAPER_ACCOUNT_{m.group(1)}_PASSWORD", "")
            if not email:
                break
            return email, password
    added = add_like_others(num, path, vals)
    if added:
        return added
    raise Stop(f"google.env 에 '학생{num}' 계정이 없음")


def school_pattern(vals: dict) -> tuple[str, str, str] | None:
    """google.env 의 '학생N' 줄들이 모두 '<앞글자>N@<도메인>' 꼴이고 비밀번호가 하나면 (앞글자, 도메인, 비밀번호).
    학교가 번호로 만든 계정(262a179…)은 줄이 없어도 이 꼴로 있다(선생님 12-18 "262a179부터 있잖아")."""
    patterns, passwords = set(), set()
    for key, alias in vals.items():
        m = re.fullmatch(r"GOOGLE_WALLPAPER_ACCOUNT_(\d+)_ALIAS", key)
        n = re.fullmatch(r"학생(\d+)", alias or "")
        if not m or not n:
            continue
        email = vals.get(f"GOOGLE_WALLPAPER_ACCOUNT_{m.group(1)}_EMAIL", "")
        local, _, domain = email.partition("@")
        if not domain or not local.endswith(n.group(1)):
            return None
        patterns.add((local[: -len(n.group(1))], domain))
        passwords.add(vals.get(f"GOOGLE_WALLPAPER_ACCOUNT_{m.group(1)}_PASSWORD", ""))
    if len(patterns) != 1 or len(passwords) != 1 or "" in passwords:
        return None
    (prefix, domain), = patterns
    return prefix, domain, passwords.pop()


def add_like_others(num: str, path: Path, vals: dict) -> tuple[str, str] | None:
    """'학생<번호>' 줄이 없으면 다른 학생 계정과 같은 꼴로 google.env 끝에 더한다(앞뒤 내용은 그대로, 값은 출력 안 함).
    꼴이 하나로 안 맞으면(손으로 만든 계정 등) 아무것도 안 하고 None — 그때는 사람이 줄을 적는다."""
    if not str(num).isdigit():
        return None
    found = school_pattern(vals)
    if not found:
        return None
    prefix, domain, password = found
    email = f"{prefix}{num}@{domain}"
    index = max([int(m.group(1)) for k in vals if (m := re.fullmatch(r"GOOGLE_WALLPAPER_ACCOUNT_(\d+)_ALIAS", k))] or [0]) + 1
    text = path.read_text(encoding="utf-8-sig")
    lines = [f"GOOGLE_WALLPAPER_ACCOUNT_{index}_ALIAS=학생{num}",
             f"GOOGLE_WALLPAPER_ACCOUNT_{index}_EMAIL={email}",
             f"GOOGLE_WALLPAPER_ACCOUNT_{index}_PASSWORD={password}"]
    path.write_text(text + ("" if text.endswith("\n") else "\n") + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"google.env 에 '학생{num}' 줄을 다른 학생 계정과 같은 꼴로 더함(값은 안 보임)")
    return email, password


def photo_dir(given: str | None) -> Path:
    value = given or skill_env.env_values(SKILL).get("PHOTO_DIR")   # .env UTIL_CHROME_PROFILES__PHOTO_DIR(앞머리는 빠져 옴)
    return Path(os.path.expandvars(value)) if value else Path.home() / "Downloads" / "profile_numbers"


def chrome_exe() -> str:
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base and (Path(base) / "Google/Chrome/Application/chrome.exe").is_file():
            return str(Path(base) / "Google/Chrome/Application/chrome.exe")
    raise Stop("chrome.exe 를 못 찾음")


def info_cache() -> dict:
    try:
        return json.loads((USER_DATA / "Local State").read_text(encoding="utf-8"))["profile"]["info_cache"]
    except (OSError, ValueError, KeyError):
        return {}


def folder_for(email: str, cache: dict | None = None) -> str | None:
    """그 이메일로 Chrome 에 로그인된 프로필 폴더(예: 'Profile 31')."""
    for folder, info in (cache if cache is not None else info_cache()).items():
        if (info.get("user_name") or "").lower() == email.lower():
            return folder
    return None


def next_free_folder(cache: dict) -> str:
    n = max([int(m.group(1)) for f in list(cache) + [p.name for p in USER_DATA.glob("Profile *")]
             if (m := re.fullmatch(r"Profile (\d+)", f))] + [0]) + 1
    return f"Profile {n}"


def state_file() -> Path:
    return skill_env.data_dir(SKILL) / "new_profile.json"   # PC 마다 따로(시작용 프로필 폴더는 PC 마다 다름)


def load_state() -> dict:
    try:
        return json.loads(state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    state_file().write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def launch(folder: str, url: str | None = None) -> None:
    args = [chrome_exe(), f"--profile-directory={folder}", "--no-first-run", "--new-window"]
    subprocess.Popen(args + ([url] if url else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------------------------------------------------------------- 화면(UI Automation)

def aumid_for(folder: str) -> str:
    """Chrome 이 창마다 붙이는 앱 ID — 기본 프로필 'Chrome', 나머지 'Chrome.UserData.<폴더명 영문·숫자·점>'."""
    return "Chrome" if folder == "Default" else "Chrome.UserData." + re.sub(r"[^A-Za-z0-9.]", "", folder)


def _aumid(hwnd) -> str:
    try:
        from win32com.propsys import propsys, pscon
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        return str(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or "")
    except Exception:
        return ""


def windows(folder: str) -> list:
    import uiautomation as auto
    want = aumid_for(folder)
    found = []
    for w in auto.GetRootControl().GetChildren():
        try:   # 읽는 사이 닫힌 창은 COMError — 그 창만 건너뜀(12-18 186 에서 전체가 멈춤)
            if w.ClassName.startswith("Chrome_WidgetWin") and _aumid(w.NativeWindowHandle) == want:
                found.append(w)
        except Exception:
            continue
    return found


FRONTED: dict = {}


def _bring_front(hwnd) -> None:
    """뒤에 있거나 최소화된 창은 Chrome 이 페이지를 안 그려 접근성에 안 보인다 → 앞으로(login_clicker 와 같은 방법)."""
    u = ctypes.windll.user32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)
    me = ctypes.windll.kernel32.GetCurrentThreadId()
    fg = u.GetForegroundWindow()
    fg_thread = u.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(fg_thread and fg_thread != me and u.AttachThreadInput(me, fg_thread, True))
    try:
        u.BringWindowToTop(hwnd)
        u.SetForegroundWindow(hwnd)
    finally:
        if attached:
            u.AttachThreadInput(me, fg_thread, False)


def _url(doc) -> str:
    import uiautomation as auto
    try:
        vp = doc.GetPattern(auto.PatternId.ValuePattern)
        return (vp.Value if vp else "") or ""
    except Exception:
        return ""


def snapshot(folder: str) -> list[tuple]:
    """[(창, 컨트롤 목록, 문서 주소 목록)] — 페이지가 안 그려졌으면 창을 앞으로 가져와 다시 읽는다."""
    import uiautomation as auto
    out = []
    for w in windows(folder):
        ctrls = [c for c, _ in auto.WalkControl(w, maxDepth=40)]
        urls = [_url(c) for c in ctrls if c.ControlTypeName == "DocumentControl"]
        if not any(u.startswith(("http", "chrome://")) for u in urls) \
                and time.time() - FRONTED.get(w.NativeWindowHandle, 0) > 8:
            FRONTED[w.NativeWindowHandle] = time.time()
            _bring_front(w.NativeWindowHandle)
            time.sleep(1.5)
            ctrls = [c for c, _ in auto.WalkControl(w, maxDepth=40)]
            urls = [_url(c) for c in ctrls if c.ControlTypeName == "DocumentControl"]
        out.append((w, ctrls, urls))
    return out


def named(ctrls, name: str, ctype: str = "ButtonControl"):
    return next((c for c in ctrls if c.ControlTypeName == ctype and (c.Name or "").strip() == name), None)


def has_text(ctrls, words) -> bool:
    text = " ".join(c.Name or "" for c in ctrls)
    return any(w.lower() in text.lower() for w in words)


def press(c, why: str) -> bool:
    import uiautomation as auto
    try:
        pattern = c.GetPattern(auto.PatternId.InvokePattern)
        if pattern:
            pattern.Invoke()
        else:
            c.Click(simulateMove=False, waitTime=0.3)
    except Exception as exc:
        if "-2147220991" not in str(exc):   # 눌리고 페이지가 바뀌며 나는 COM 오류는 성공(login_clicker 와 같음)
            print(f"  누르기 실패: {why} ({type(exc).__name__})", flush=True)
            return False
    print(f"  눌렀음: {why}", flush=True)
    return True


def set_value(box, text: str) -> None:
    import uiautomation as auto
    box.GetPattern(auto.PatternId.ValuePattern).SetValue(text)


def select_radio(c) -> None:
    import uiautomation as auto
    pattern = c.GetPattern(auto.PatternId.SelectionItemPattern)
    if pattern:
        pattern.Select()
    else:
        c.Click(simulateMove=False)


def close_windows(folder: str) -> None:
    WM_CLOSE = 0x0010
    for w in windows(folder):
        ctypes.windll.user32.PostMessageW(w.NativeWindowHandle, WM_CLOSE, 0, 0)


# ---------------------------------------------------------------- 1. 프로필 + 크롬 로그인

def starter_folder(state: dict, cache: dict) -> str:
    """로그인 안 된 시작용 프로필 — 이전에 쓴 것이 그대로면 다시 쓰고, 아니면 다음 빈 번호."""
    old = state.get("starter")
    if old and old in cache and not cache[old].get("user_name"):
        return old
    return next_free_folder(cache)


def sign_in(email: str, password: str, state: dict, seconds: int = 300) -> str:
    """시작용 프로필에서 Chrome 로그인 → 관리 계정 '새 직장 프로필' → 새 프로필 폴더 이름."""
    cache = info_cache()
    found = folder_for(email, cache)
    if found:
        print(f"  이미 있음: {found}", flush=True)
        return found
    starter = starter_folder(state, cache)
    state["starter"] = starter
    save_state(state)
    print(f"  시작용 프로필 {starter} 에서 로그인", flush=True)
    launch(starter)
    done_once: dict[str, float] = {}

    def once(key: str, gap: float = 10) -> bool:   # 같은 동작을 너무 자주 하지 않게
        if time.time() - done_once.get(key, 0) < gap:
            return False
        done_once[key] = time.time()
        return True

    end = time.time() + seconds
    while time.time() < end:
        made = folder_for(email)
        if made and made != starter:
            print(f"  새 직장 프로필: {made}", flush=True)
            close_windows(starter)
            return made
        try:
            snap = snapshot(starter)
        except Exception:   # 화면이 바뀌는 중(COM 오류) — 다음 번에 다시 본다
            time.sleep(1)
            continue
        acted = False
        for w, ctrls, urls in snap:
            page = " ".join(urls)
            if has_text(ctrls, PHONE):
                raise Stop("전화번호·본인 확인 화면 — 사람이 넘겨야 함")
            if "managed-user-profile-notice" in page:
                # 1) '이 프로필이 관리됩니다' → 계속  2) '기존 데이터 처리' → 새 직장 프로필(기본) → 확인
                radio = named(ctrls, "기존 데이터 없이 새 직장 프로필 만들기", "RadioButtonControl")
                if radio:
                    select_radio(radio)
                    btn = named(ctrls, "확인")
                    if btn and once("확인"):
                        acted = press(btn, "새 직장 프로필 만들기 → 확인")
                elif named(ctrls, "계속") and once("계속"):
                    acted = press(named(ctrls, "계속"), "관리 프로필 안내 → 계속")
            elif "accounts.google.com" in page and "challenge/pwd" in page:
                if has_text(ctrls, WRONG_PW):
                    raise Stop("비밀번호가 틀렸다고 나옴 — 계정 잠김 막으려 멈춤(google.env 확인)")
                box = next((c for c in ctrls if c.ControlTypeName == "EditControl" and "비밀번호" in (c.Name or "")), None)
                nxt = named(ctrls, "다음")
                if box and nxt and password and once("pw", 20):
                    set_value(box, password)
                    acted = press(nxt, "비밀번호 넣고 다음")
                elif not password:
                    raise Stop("google.env 에 비밀번호가 없음")
            elif "accounts.google.com" in page:
                box = next((c for c in ctrls if c.ControlTypeName == "EditControl" and "이메일" in (c.Name or "")), None)
                pick = next((c for c in ctrls if c.ControlTypeName in ("HyperlinkControl", "ButtonControl", "ListItemControl")
                             and email.lower() in (c.Name or "").lower()), None)
                if box and named(ctrls, "다음") and once("email", 20):
                    set_value(box, email)
                    acted = press(named(ctrls, "다음"), "이메일 넣고 다음")
                elif pick and once("pick"):
                    acted = press(pick, "계정 고르기")
                elif named(ctrls, "다른 계정 사용") and once("other"):
                    acted = press(named(ctrls, "다른 계정 사용"), "다른 계정 사용")
            else:
                bubble = named(ctrls, "Chrome에 로그인")
                if bubble and once("bubble"):
                    acted = press(bubble, "Chrome에 로그인")
                elif once("avatar", 12):
                    avatar_names = ("Chrome에 로그인하시겠습니까?", info_cache().get(starter, {}).get("name") or "사용자 이름 1")
                    avatar = next((c for c in ctrls if c.ControlTypeName == "ButtonControl"
                                   and (c.Name or "").strip() in avatar_names), None)
                    if avatar:
                        acted = press(avatar, "프로필 단추")
            if acted:
                break
        time.sleep(2 if acted else 1.5)
    raise Stop(f"{seconds}초 안에 새 프로필이 안 생김")


def finish_new_profile(folder: str, seconds: int = 25) -> None:
    """새 프로필 첫 창의 '방문 기록 동기화' 안내는 '나중에'(Chrome 로그인·관리는 그대로)."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            for w, ctrls, urls in snapshot(folder):
                if any("history-sync-optin" in u for u in urls) and named(ctrls, "나중에"):
                    press(named(ctrls, "나중에"), "방문 기록 동기화 → 나중에")
                    return
        except Exception:
            pass
        time.sleep(1.5)


# ---------------------------------------------------------------- 2. 구글 계정 사진

def _file_dialog(folder: str):
    """그 프로필 창이 띄운 파일 열기 대화상자(#32770)."""
    for w in windows(folder):
        for c in w.GetChildren():
            if c.ClassName == "#32770":
                return c
    return None


def _fill_file_dialog(dlg, path: Path) -> None:
    import uiautomation as auto
    ctrls = [c for c, _ in auto.WalkControl(dlg, maxDepth=8)]
    box = next(c for c in ctrls if c.ControlTypeName == "EditControl" and c.AutomationId == "1148")   # 파일 이름(N):
    set_value(box, str(path))
    ok = next((c for c in ctrls if c.ControlTypeName == "ButtonControl" and c.AutomationId == "1"), None)
    if ok:
        press(ok, "파일 열기")
    else:   # 이 PC 의 열기 단추는 나눔 단추(AutomationId 없음)라 칸에서 Enter (12-15)
        box.SetFocus()
        auto.SendKeys("{Enter}", waitTime=0.2)
        print("  눌렀음: 파일 열기(Enter)", flush=True)


def set_photo(folder: str, path: Path, seconds: int = 180) -> None:
    if not path.is_file():
        raise Stop(f"사진 파일이 없음: {path.name}")
    import uiautomation as auto
    launch(folder, "https://myaccount.google.com/personal-info")
    last: dict[str, float] = {}

    def once(key, gap=10):
        if time.time() - last.get(key, 0) < gap:
            return False
        last[key] = time.time()
        return True

    end = time.time() + seconds
    while time.time() < end:
        acted = False
        try:
            dlg = _file_dialog(folder)
            if dlg and once("file", 15):
                _fill_file_dialog(dlg, path)
                time.sleep(3)
                continue
            for w, ctrls, urls in snapshot(folder):
                doc = next((c for c in ctrls if c.ControlTypeName == "DocumentControl"
                            and _url(c).startswith("https://myaccount.google.com")), None)
                if not doc:
                    continue
                inner = [c for c, _ in auto.WalkControl(doc, maxDepth=40)]
                if has_text(inner, ("프로필 사진 업데이트됨",)):
                    print("  계정 사진 저장됨", flush=True)
                    close_windows(folder)
                    return
                if has_text(inner, PHONE):
                    raise Stop("본인 확인 화면 — 사람이 넘겨야 함")
                for name, why in (("프로필 사진으로 저장", "프로필 사진으로 저장"),
                                  ("기기에서 업로드", "기기에서 업로드")):
                    btn = named(inner, name)
                    if btn and once(name):
                        acted = press(btn, why)
                        break
                if not acted and has_text(inner, ("자르기 및 회전",)) and named(inner, "다음") and once("crop"):
                    acted = press(named(inner, "다음"), "자르기 → 다음")
                if not acted and named(inner, "프로필 사진") and once("open", 15):
                    acted = press(named(inner, "프로필 사진"), "프로필 사진 열기")
                if acted:
                    break
        except Stop:
            raise
        except Exception:
            pass
        time.sleep(2 if acted else 1.5)
    raise Stop(f"{seconds}초 안에 계정 사진 저장을 못 봄")


# ---------------------------------------------------------------- 3. 안티그래비티 등록

def agy_registered(email: str) -> bool:
    try:
        sys.path.insert(0, str(DELEGATE.parent))
        import delegate
        return any(e.get("email", "").lower() == email.lower() and e.get("status") != "login"
                   for e in delegate._state().get("agy", {}).values())
    except Exception:
        return False


def register_agy(email: str) -> int:
    if agy_registered(email):
        print("  안티그래비티: 이미 등록됨", flush=True)
        return 0
    name = re.sub(r"[^A-Za-z0-9_.-]", "", email.split("@")[0]) or "acct"   # delegate add-all 과 같은 이름
    print(f"  안티그래비티 등록: {name}", flush=True)
    return subprocess.call([sys.executable, str(DELEGATE), "add", "agy", name, "--email", email])


# ---------------------------------------------------------------- 3-1. 시작 페이지(claude.ai)

def startup_urls(folder: str, user_data: Path | None = None) -> list[str] | None:
    """'특정 페이지 열기'(restore_on_startup=4)의 주소 목록, 아니면 None. 값은 Secure Preferences 에 있다
    (보호된 설정이라 Preferences 를 고쳐도 Chrome 이 되돌림 — 설정 화면으로만 바꾼다, ISSUE-135)."""
    for name in ("Secure Preferences", "Preferences"):
        try:
            session = json.loads(((user_data or USER_DATA) / folder / name).read_text(encoding="utf-8")).get("session") or {}
        except (OSError, ValueError):
            continue
        if "restore_on_startup" in session:
            return list(session.get("startup_urls") or []) if session.get("restore_on_startup") == 4 else None
    return None


def _ctrls(w) -> tuple[list, list[str]]:
    import uiautomation as auto
    ctrls = [c for c, _ in auto.WalkControl(w, maxDepth=40)]
    return ctrls, [_url(c) for c in ctrls if c.ControlTypeName == "DocumentControl"]


def set_startup(folder: str, url: str, seconds: int = 60) -> None:
    """설정 > 시작 시 설정 > '특정 페이지 또는 페이지 모음 열기' + '새 페이지 추가'(url).
    새 창 하나를 열어 그 창에서만 하고 닫는다(켜져 있던 창은 그대로). chrome:// 주소는 명령줄로 안 열려
    주소창에 넣고 Enter. 라디오는 접근성 Select/Invoke 가 안 먹어 Click(마우스가 잠깐 움직임)."""
    have = startup_urls(folder)
    if have is not None and url in have:
        print("  시작 페이지: 이미 있음", flush=True)
        return
    import uiautomation as auto
    before = {w.NativeWindowHandle for w in windows(folder)}
    launch(folder)
    end = time.time() + seconds
    w = None
    while time.time() < end and not w:
        time.sleep(1)
        w = next((x for x in windows(folder) if x.NativeWindowHandle not in before), None)
    if not w:
        raise Stop("시작 페이지: 새 창이 안 뜸")
    try:
        step = "주소"
        while time.time() < end:
            time.sleep(1.2)
            try:
                ctrls, urls = _ctrls(w)
            except Exception:
                continue
            if step == "주소":
                box = named(ctrls, "주소창 및 검색창", "EditControl")
                if any("chrome://settings/onStartup" in u for u in urls):
                    step = "라디오"
                elif box:
                    _bring_front(w.NativeWindowHandle)
                    box.SetFocus()
                    set_value(box, "chrome://settings/onStartup")
                    time.sleep(0.3)
                    auto.SendKeys("{Enter}", waitTime=0.5)
                continue
            if step == "라디오":   # '새 페이지 추가' 대화상자가 뜨면 뒤 라디오는 접근성 목록에서 숨는다
                radio = named(ctrls, "특정 페이지 또는 페이지 모음 열기", "RadioButtonControl")
                sel = radio.GetPattern(auto.PatternId.SelectionItemPattern) if radio else None
                if not radio:
                    continue
                if sel and sel.IsSelected:
                    step = "추가"
                else:
                    _bring_front(w.NativeWindowHandle)
                    radio.Click(simulateMove=False, waitTime=0.5)
                    print("  눌렀음: 특정 페이지 또는 페이지 모음 열기", flush=True)
                continue
            if named(ctrls, url, "TextControl"):
                print(f"  시작 페이지: {url}", flush=True)
                return
            box = next((c for c in ctrls if c.ControlTypeName == "EditControl" and c.AutomationId == "input"
                        and (c.Name or "") == "사이트 URL"), None)
            add = next((c for c in ctrls if c.ControlTypeName == "ButtonControl" and c.AutomationId == "actionButton"), None)
            if box and add:
                _bring_front(w.NativeWindowHandle)   # 칸에 포커스가 없으면 SetValue 해도 '추가'가 안 켜짐(12-18)
                box.SetFocus()
                set_value(box, url)
                time.sleep(0.6)
                if not add.IsEnabled and ctypes.windll.user32.GetForegroundWindow() == w.NativeWindowHandle:
                    set_value(box, "")
                    auto.SendKeys(url, interval=0.02, waitTime=0.5)   # 그래도 안 켜지면 직접 침(주소는 영문만)
                if add.IsEnabled:
                    press(add, "새 페이지 추가 → 추가")
                    time.sleep(1)
            else:
                link = next((c for c in ctrls if c.ControlTypeName == "HyperlinkControl" and (c.Name or "").strip() == "새 페이지 추가"), None)
                if link:
                    press(link, "새 페이지 추가")
        raise Stop(f"시작 페이지: {seconds}초 안에 못 넣음({step})")
    finally:
        ctypes.windll.user32.PostMessageW(w.NativeWindowHandle, 0x0010, 0, 0)   # 연 창만 닫는다


# ---------------------------------------------------------------- 4. 시작용 프로필 지우기

def _picker():
    """Chrome 프로필 관리 창(chrome://profile-picker/) — (창, 컨트롤 목록)."""
    import uiautomation as auto
    for w in auto.GetRootControl().GetChildren():
        if not w.ClassName.startswith("Chrome_WidgetWin"):
            continue
        ctrls = [c for c, _ in auto.WalkControl(w, maxDepth=40)]
        if any(_url(c).startswith("chrome://profile-picker") for c in ctrls if c.ControlTypeName == "DocumentControl"):
            return w, ctrls
    return None, []


def remove_starter(state: dict, seconds: int = 120) -> bool:
    """시작용 프로필을 Chrome '프로필 관리'에서 지운다(폴더를 직접 지우면 켜진 Chrome 과 꼬인다).
    chrome://profile-picker 는 명령줄로 안 열린다(새 탭만 뜸, 12-15) → 시작용 창의 프로필 단추 → 'Chrome 프로필 관리'.
    관리 창: '<이름>의 작업 메뉴 더보기' → 메뉴 '삭제' → '프로필과 데이터를 삭제하시겠습니까?'(이름 확인) → '삭제'."""
    starter = state.get("starter")
    cache = info_cache()
    if not starter or starter not in cache:
        return True
    if cache[starter].get("user_name"):   # 로그인된 프로필은 절대 지우지 않는다
        print(f"  {starter} 는 로그인돼 있어 시작용이 아님 — 안 지움", flush=True)
        state.pop("starter", None)
        save_state(state)
        return False
    name = cache[starter].get("name") or ""
    if not name or sum(1 for i in cache.values() if i.get("name") == name) != 1:
        print(f"  이름 '{name}' 인 프로필이 하나가 아니라 안 지움 — Chrome '프로필 관리'에서 직접", flush=True)
        return False
    last: dict[str, float] = {}

    def once(key, gap=8):
        if time.time() - last.get(key, 0) < gap:
            return False
        last[key] = time.time()
        return True

    end = time.time() + seconds
    deleted = False
    while time.time() < end:
        if starter not in info_cache():   # Local State 는 몇 초 늦게 고쳐진다
            print(f"  시작용 프로필 {starter} 지움", flush=True)
            state.pop("starter", None)
            save_state(state)
            w, _ = _picker()
            if w:
                ctypes.windll.user32.PostMessageW(w.NativeWindowHandle, 0x0010, 0, 0)
            return True
        try:
            w, ctrls = _picker()
            if w and not deleted:
                if has_text(ctrls, ("프로필과 데이터를 삭제하시겠습니까?",)):
                    if named(ctrls, name, "TextControl") and named(ctrls, "삭제") and once("confirm"):
                        deleted = press(named(ctrls, "삭제"), f"'{name}' 삭제 확인")
                elif named(ctrls, "삭제", "MenuItemControl") and once("menuitem"):
                    press(named(ctrls, "삭제", "MenuItemControl"), "메뉴 → 삭제")
                elif once("menu"):
                    cards = [c for c in ctrls if c.ControlTypeName == "ButtonControl"
                             and (c.Name or "").strip() == f"{name}의 작업 메뉴 더보기"]
                    if len(cards) == 1:
                        press(cards[0], f"'{name}' 작업 메뉴")
            elif not w and once("open", 15):
                if not windows(starter):
                    launch(starter)
                    time.sleep(3)
                for _, sctrls, _ in snapshot(starter):
                    menu = named(sctrls, "Chrome 프로필 관리")
                    if menu:
                        press(menu, "Chrome 프로필 관리")
                        break
                    avatar = next((c for c in sctrls if c.ControlTypeName == "ButtonControl"
                                   and (c.Name or "").strip() in (name, "Chrome에 로그인하시겠습니까?")), None)
                    if avatar:
                        press(avatar, "프로필 단추")
                        time.sleep(2)
                        last.pop("open", None)
                        break
        except Exception:
            pass
        time.sleep(1.5)
    print(f"  시작용 프로필 {starter} 을 못 지움 — Chrome '프로필 관리'에서 '{name}' 을 지우세요", flush=True)
    return False


# ----------------------------------------------------------------

def startup_list(text: str) -> list[str]:
    return [u.strip() for u in (text or "").split(",") if u.strip()]


def startup_folder(folder: str, urls: list[str]) -> bool:
    """이미 있는 프로필 폴더에 시작 페이지만(매니저 '시작 페이지 일괄 설정'이 부름, ISSUE-135)."""
    print(f"[{folder}]", flush=True)
    try:
        for url in urls:
            set_startup(folder, url)
        return True
    except Stop as exc:
        print(f"[{folder}] 멈춤: {exc}", flush=True)
        return False


def make_one(num: str, args, state: dict) -> bool:
    print(f"[{num}]", flush=True)
    try:
        email, password = account(num)
        if args.startup_only:
            folder = folder_for(email)
            if not folder:
                raise Stop("이 계정으로 로그인된 프로필이 없음")
            for url in startup_list(args.startup_url):
                set_startup(folder, url)
            print(f"[{num}] 끝 — {folder}", flush=True)
            return True
        folder = sign_in(email, password, state)
        finish_new_profile(folder)
        if not args.skip_photo:
            set_photo(folder, photo_dir(args.photo_dir) / f"{num}.png")
        if not args.skip_startup:
            for url in startup_list(args.startup_url):
                set_startup(folder, url)
        if not args.skip_agy:
            code = register_agy(email)
            if code != 0:
                print(f"  안티그래비티 등록 실패(종료 {code}) — 다시: python {DELEGATE.name} add agy … 또는 add-all agy", flush=True)
                return False
        print(f"[{num}] 끝 — {folder}", flush=True)
        return True
    except Stop as exc:
        print(f"[{num}] 멈춤: {exc}", flush=True)
        if state.get("starter"):   # 멈춘 화면(비밀번호 틀림 등)이 남으면 다음 번호가 그걸 읽고 바로 멈춤(12-18 198)
            try:
                close_windows(state["starter"])
            except Exception:
                pass
        return False


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="번호로 크롬 프로필 만들기(로그인·계정 사진·안티그래비티 등록)")
    ap.add_argument("numbers", nargs="*", help="google.env 별칭 '학생<번호>'의 번호(예: 177 178)")
    ap.add_argument("--folder", action="append", default=[], help="이미 있는 프로필 폴더(예: 'Profile 23')에 시작 페이지만 — 여러 번 씀")
    ap.add_argument("--photo-dir", help="번호 그림 폴더(<번호>.png). 기본: .env UTIL_CHROME_PROFILES__PHOTO_DIR → 다운로드\\profile_numbers")
    ap.add_argument("--skip-photo", action="store_true")
    ap.add_argument("--skip-agy", action="store_true")
    ap.add_argument("--keep-starter", action="store_true", help="시작용 프로필을 지우지 않고 다음에 다시 씀")
    ap.add_argument("--startup-url", default="https://claude.ai/new", help="Chrome 시작 페이지(기본 claude.ai/new, 여러 개면 쉼표)")
    ap.add_argument("--skip-startup", action="store_true")
    ap.add_argument("--startup-only", action="store_true", help="이미 있는 프로필에 시작 페이지만 넣음")
    args = ap.parse_args(argv)
    if not args.numbers and not args.folder:
        ap.error("번호나 --folder 가 필요함")
    _ensure_uia()
    if args.folder:
        done = {f: startup_folder(f, startup_list(args.startup_url)) for f in args.folder}
        print("결과: " + ", ".join(f"{f} {'성공' if ok else '멈춤'}" for f, ok in done.items()), flush=True)
        if not args.numbers:
            return 0 if all(done.values()) else 1
    state = load_state()
    results = {num: make_one(num, args, state) for num in args.numbers}
    if not args.keep_starter and not args.startup_only:
        remove_starter(load_state())
    print("결과: " + ", ".join(f"{n} {'성공' if ok else '멈춤'}" for n, ok in results.items()), flush=True)
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
