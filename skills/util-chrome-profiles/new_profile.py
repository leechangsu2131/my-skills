"""새 크롬 프로필 만들기 — 번호 하나로 '프로필 → 구글 로그인 → 계정 사진(번호 그림) → 안티그래비티 등록'까지.

python new_profile.py 177 178 [--photo-dir 폴더] [--skip-photo] [--skip-agy] [--keep-starter]
python new_profile.py 167 174 --startup-only        # 이미 있는 프로필에 시작 페이지만
python new_profile.py --folder "Profile 23" --startup-url https://claude.ai/new   # 폴더로(매니저 메뉴가 부름)
python new_profile.py setup 180 181 --group 홈페이지 [--dry-run] [--steps login,settings,project,connect,group]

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
- setup: 이미 만든 프로필에 claude.ai 로그인 → 그룹 프로젝트·지침 → 매니저 그룹 이동 → 커넥터 화면 열기까지.
화면 흐름·주의는 KNOWHOW.md '새 프로필 만들기'.
"""
from __future__ import annotations

import argparse
import ctypes
import http.client
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "_shared"))
import config_path  # noqa: E402
import dashboard  # noqa: E402
import skill_env  # noqa: E402
import uia_fast  # noqa: E402

SKILL = "util-chrome-profiles"
DELEGATE = HERE.parent / "util-ai-delegate" / "delegate.py"
USER_DATA = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data"
PHONE = ("전화번호", "휴대전화 번호 확인", "Verify your phone", "2단계 인증", "본인 확인")
def phone_wall(ctrls, urls, words=None) -> bool:
    """전화번호·본인 확인 화면인가 — claude.ai 화면은 아님(지침 글에 '전화번호'가 들어 있어 12-19 180 프로젝트에서 잘못 멈춤, ISSUE-155)."""
    if any("claude.ai" in (u or "") for u in urls):
        return False
    return has_text(ctrls, words or PHONE)


PHONE_ONLY = ("전화번호", "휴대전화 번호 확인", "Verify your phone", "본인 확인")
WRONG_PW = ("잘못된 비밀번호", "Wrong password", "비밀번호가 잘못")
SETUP_STEPS = ("login", "settings", "project", "connect", "push", "group")   # push 는 깃허브 그룹만
# 새 계정마다 켜 둘 기능(선생님 12-19 "꼭 필요하다 이것들 다 승인되어있어야 한다", ISSUE-155) — 설정 → 기능 화면 토글 이름
REQUIRED_CAPABILITIES = ("파일 생성 및 편집", "파일 생성 중 인터넷 사용", "모든 조직의 API 키 및 로그인 허용")
CLAUDE_CAPABILITIES_URL = "https://claude.ai/settings/capabilities"
GROUP_CONNECTORS = {
    "홈페이지": ["GitLab", "Vercel", "Supabase"],
    "투자": ["GitLab", "Google Drive", "Google Docs", "Google Sheets"],
    "깃허브": ["GitHub"],
    "옵시디언": ["GitLab", "Google Sheets", "Notion"],
}
GROUP_ENV_KEYS = {
    "깃허브": "GITHUB",
    "홈페이지": "HOMEPAGE",
    "투자": "INVEST",
    "옵시디언": "OBSIDIAN",
}
CONNECTOR_LOGIN_ALIAS = {"Google Docs": "Google Drive", "Google Sheets": "Google Drive"}
# 그룹 전용 로그인이 .env 에 없으면 같은 구글 계정을 쓰는 다른 키를 빌린다(비밀값을 두 번 적지 않게, 선생님 12-23)
CONNECTOR_LOGIN_BORROW = {
    ("홈페이지", "GitLab"): "LOGIN_INVEST_GITLAB",
    ("홈페이지", "Vercel"): "LOGIN_INVEST_GITLAB",
    ("홈페이지", "Supabase"): "LOGIN_GITHUB",
    ("투자", "Google Sheets"): "LOGIN_INVEST_GOOGLEDRIVE",
    ("옵시디언", "GitLab"): "LOGIN_GITHUB",
    ("옵시디언", "Google Sheets"): "LOGIN_GITHUB",
    ("옵시디언", "Notion"): "LOGIN_GITHUB",
}
# 로그인·승인 화면이 같은 틀인 서비스(선생님 12-23 "버셀 모른다 했는데 비슷함") — 사이트 주소, 그 화면에서 누를 로그인 단추
CONNECTOR_SITES = {
    "Notion": (("notion.so", "notion.com"), ("continue with google", "google로 계속", "google 계정으로 계속", "google")),
    "Vercel": (("vercel.com",), ("continue with google", "google로 계속")),
    "Supabase": (("supabase.com",), ("continue with github", "github로 계속")),
}
SITE_APPROVE = ("승인", "허용", "액세스 허용", "계속하기", "계속", "continue", "allow", "allow access", "approve", "accept")   # 'Authorize …' 는 앞글자로
SITE_UNKNOWN_WAIT = 25.0
BACK_WAIT = 20.0
NO_PERMISSION_SCREEN = ("GitHub",)   # 깃허브는 도구 권한 화면이 원래 없음(선생님 12-23)
CONNECTOR_PERMISSION_TARGET = "항상 허용"
CLAUDE_NEW_URL = "https://claude.ai/new"
CLAUDE_PROJECTS_URL = "https://claude.ai/projects"
CLAUDE_CONNECTORS_URL = "https://claude.ai/settings/plugins"
CLAUDE_PLUGINS_YOURS_URL = "https://claude.ai/new#settings/plugins/yours"
DP_WAIT_SECONDS = 120
GROUP_CONFIRM_WAIT = 4.0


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


EDGE_PREFIX = "edge:"   # 매니저 프로필 키와 같게 — 'edge:Profile 1' 은 Edge, 'Profile 5' 는 Chrome


def is_edge(folder: str) -> bool:
    return (folder or "").startswith(EDGE_PREFIX)


def bare_folder(folder: str) -> str:
    return folder[len(EDGE_PREFIX):] if is_edge(folder) else folder


def edge_exe() -> str:
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base and (Path(base) / "Microsoft/Edge/Application/msedge.exe").is_file():
            return str(Path(base) / "Microsoft/Edge/Application/msedge.exe")
    raise Stop("msedge.exe 를 못 찾음")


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


def edge_info_cache() -> dict:
    try:
        path = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "User Data" / "Local State"
        return json.loads(path.read_text(encoding="utf-8"))["profile"]["info_cache"]
    except (OSError, ValueError, KeyError):
        return {}


def find_profile(text: str, chrome: dict | None = None, edge: dict | None = None) -> tuple[str, str]:
    """매니저 키('Profile 5'·'edge:Profile 1')나 표시 이름(정확히 같을 때만) → (매니저 키, 표시 이름). 없거나 여럿이면 Stop."""
    want = (text or "").strip()
    table = {**{f: str(i.get("name") or f) for f, i in (info_cache() if chrome is None else chrome).items()},
             **{EDGE_PREFIX + f: str(i.get("name") or f) for f, i in (edge_info_cache() if edge is None else edge).items()}}
    if want in table:
        return want, table[want]
    hits = [k for k, name in table.items() if name.strip() == want]
    if len(hits) != 1:
        raise Stop(f"프로필 '{want}' 을(를) {'여러 개 찾음' if hits else '못 찾음'} — 매니저 키(예: Profile 5, edge:Profile 1)로 적어 주세요")
    return hits[0], table[hits[0]]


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
    exe = edge_exe() if is_edge(folder) else chrome_exe()
    args = [exe, f"--profile-directory={bare_folder(folder)}", "--no-first-run", "--new-window"]
    subprocess.Popen(args + ([url] if url else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------------------------------------------------------------- 화면(UI Automation)

def aumid_for(folder: str) -> str:
    """Chrome 이 창마다 붙이는 앱 ID — 기본 프로필 'Chrome', 나머지 'Chrome.UserData.<폴더명 영문·숫자·점>'."""
    base, name = ("MSEdge" if is_edge(folder) else "Chrome"), bare_folder(folder)
    return base if name == "Default" else f"{base}.UserData." + re.sub(r"[^A-Za-z0-9.]", "", name)


def _aumid(hwnd) -> str:
    """창의 원래 앱 ID — 매니저가 작업표시줄 묶음으로 바꿔 둔 창(MySkills.Group.*)은 보관해 둔 원래 값(ISSUE-155)."""
    try:
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        u.GetPropW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        u.GetPropW.restype = ctypes.c_void_p
        k.GlobalGetAtomNameW.argtypes = [ctypes.c_ushort, ctypes.c_wchar_p, ctypes.c_int]
        k.GlobalGetAtomNameW.restype = ctypes.c_uint
        atom = u.GetPropW(int(hwnd), "MySkills.OrigAppId")
        if atom:
            buf = ctypes.create_unicode_buffer(512)
            if k.GlobalGetAtomNameW(int(atom), buf, len(buf)) and buf.value:
                return buf.value
    except Exception:
        pass
    try:
        from win32com.propsys import propsys, pscon
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        return str(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or "")
    except Exception:
        return ""


def windows(folder: str) -> list:
    want = aumid_for(folder)
    return uia_fast.chrome_windows(lambda hwnd: _aumid(hwnd) == want)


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


PROFILE_SWITCH_PAGE = "chrome://signin-dice-web-intercept"


def split_profile_switch(ctrls) -> tuple[list, object]:
    """크롬 말풍선 '기존 Chrome 프로필로 전환하시겠습니까?'를 뺀 컨트롤과 그 말풍선의 [취소](없으면 None).
    그 [계속]을 구글 동의로 알고 누르면 이 창이 닫히고 다른 계정 창으로 넘어간다(12-23 190)."""
    kept, cancel, inside = [], None, set()
    for c in ctrls:   # 위→아래 순이라 부모가 늘 먼저 나옴
        if id(getattr(c, "parent", None)) in inside or getattr(c, "url", "").startswith(PROFILE_SWITCH_PAGE):
            inside.add(id(c))
            if c.ControlTypeName == "ButtonControl" and (c.Name or "").strip() in ("취소", "Cancel"):
                cancel = c
        else:
            kept.append(c)
    return kept, cancel


def snapshot(folder: str, tries: int = 4) -> list[tuple]:
    """[(창, 컨트롤 목록, 문서 주소 목록)]. 페이지가 바뀌는 중에 읽으면 COMError — 실패가 아니라 잠깐 뒤 다시 읽을 신호(ISSUE-155)."""
    for i in range(tries):
        try:
            return _snapshot_once(folder)
        except Exception as exc:   # noqa: BLE001 — COMError 등 읽는 사이 바뀐 화면
            if i == tries - 1:
                raise
            time.sleep(0.8 + 0.4 * i)
    return []


def _snapshot_once(folder: str) -> list[tuple]:
    """페이지가 안 그려졌으면 창을 앞으로 가져와 다시 읽는다."""
    out = []
    for w in windows(folder):
        ctrls = uia_fast.read_controls(w)   # 한 번에 읽기 — 컨트롤마다 묻던 것보다 약 100배 빠름(ISSUE-200)
        urls = [c.url for c in ctrls if c.ControlTypeName == "DocumentControl"]
        if not any(u.startswith(("http", "chrome://")) for u in urls) \
                and time.time() - FRONTED.get(w.NativeWindowHandle, 0) > 8:
            FRONTED[w.NativeWindowHandle] = time.time()
            _bring_front(w.NativeWindowHandle)
            end = time.time() + 1.5
            while time.time() < end:   # 그려지는 대로 바로
                time.sleep(0.2)
                ctrls = uia_fast.read_controls(w)
                urls = [c.url for c in ctrls if c.ControlTypeName == "DocumentControl"]
                if any(u.startswith(("http", "chrome://", "edge://")) for u in urls):
                    break
        ctrls, cancel = split_profile_switch(ctrls)
        if cancel is not None:
            press(cancel, "크롬 '다른 프로필로 전환' 말풍선 취소")
            urls = [c.url for c in ctrls if c.ControlTypeName == "DocumentControl"]
        out.append((w, ctrls, urls))
    return out


def wait_for(folder: str, check, seconds: float = 8.0, every: float = 0.25):
    """check(창, 컨트롤, 주소) 가 참이 되면 그 값을 바로 돌려준다. 정해진 시간을 쉬는 대신 — 빠르고, 늦게 뜨는 화면도 기다린다."""
    end = time.time() + seconds
    while True:
        try:
            for w, ctrls, urls in snapshot(folder):
                got = check(w, ctrls, urls)
                if got:
                    return got
        except Stop:
            raise
        except Exception:   # 읽는 사이 페이지가 바뀜
            pass
        if time.time() >= end:
            return None
        time.sleep(every)


def named(ctrls, name: str, ctype: str = "ButtonControl"):
    return next((c for c in ctrls if c.ControlTypeName == ctype and (c.Name or "").strip() == name), None)


def _safe_name(c) -> str:
    """읽는 사이 페이지가 바뀐 컨트롤은 COMError — 빈 이름으로(ISSUE-155 181)."""
    try:
        return c.Name or ""
    except Exception:
        return ""


def has_text(ctrls, words) -> bool:
    text = " ".join(_safe_name(c) for c in ctrls)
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
            if phone_wall(ctrls, urls):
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


# ---------------------------------------------------------------- 5. 새 계정 첫 설정 (setup, ISSUE-124)

def _redact(text: str, email: str = "", password: str = "",
            extra: list[tuple[str, str]] | None = None) -> str:
    """출력·오류 메시지에 이메일·비밀번호(그룹 계정 포함)가 절대 남지 않게 가린다."""
    out = str(text or "")
    pairs = [(email, password), *(extra or [])]
    for em, pw in pairs:
        if pw:
            out = out.replace(pw, "***")
        if em:
            out = re.sub(re.escape(em), "<계정>", out, flags=re.IGNORECASE)
    return out


def connector_env_key(connector: str) -> str:
    """커넥터 이름을 .env 키 조각으로 바꾼다(대문자·영숫자만, 예: 'Google Drive' → 'GOOGLEDRIVE')."""
    return re.sub(r"[^A-Za-z0-9]", "", connector or "").upper()


def group_login(group: str, connector: str) -> tuple[str, str] | None:
    """중앙 .env 에서 그룹별 커넥터 로그인 계정(이메일, 비밀번호)을 찾는다.
    1순위 UTIL_CHROME_PROFILES__LOGIN_<그룹키>_<커넥터키>_EMAIL/_PASSWORD,
    2순위 UTIL_CHROME_PROFILES__LOGIN_<그룹키>_EMAIL/_PASSWORD. 없으면 None."""
    gkey = GROUP_ENV_KEYS.get(group)
    if not gkey:
        return None
    ckey = connector_env_key(connector)
    vals = skill_env.env_values(SKILL) or {}
    alias = connector_env_key(CONNECTOR_LOGIN_ALIAS.get(connector, ""))
    bases = [f"LOGIN_{gkey}_{ckey}"] if ckey else []
    if alias and alias != ckey:
        bases.append(f"LOGIN_{gkey}_{alias}")
    bases.append(f"LOGIN_{gkey}")
    if (group, connector) in CONNECTOR_LOGIN_BORROW:
        bases.append(CONNECTOR_LOGIN_BORROW[(group, connector)])
    for base in bases:
        email = (vals.get(f"{base}_EMAIL") or vals.get(f"UTIL_CHROME_PROFILES__{base}_EMAIL") or "").strip()
        if email:
            password = vals.get(f"{base}_PASSWORD") or vals.get(f"UTIL_CHROME_PROFILES__{base}_PASSWORD") or ""
            return email, password
    return None


def group_connectors(group: str) -> list[str]:
    return list(GROUP_CONNECTORS.get(group, []))


def parse_steps(text: str) -> list[str]:
    out: list[str] = []
    for part in (text or "").split(","):
        step = part.strip().lower()
        if not step:
            continue
        if step not in SETUP_STEPS:
            raise ValueError(f"알 수 없는 단계: {step} (가능: {', '.join(SETUP_STEPS)})")
        if step not in out:
            out.append(step)
    if not out:
        raise ValueError("최소 한 단계를 지정해야 합니다")
    return out


def ordered_setup_steps(group: str, steps: list[str]) -> list[str]:
    """그룹 옮기기는 늘 맨 끝 — 지침·연결이 됐을 때만 그 그룹에 넣는다(ISSUE-124·200)."""
    chosen = list(steps)
    if "group" in chosen:
        chosen.remove("group")
        chosen.append("group")
    if group != "깃허브":
        chosen = [s for s in chosen if s != "push"]
    return chosen


def read_shared_config(cfg_path: Path | None = None) -> dict:
    """공유 config.json 을 읽기만 한다(절대 쓰지 않음)."""
    path = cfg_path or config_path.config_path(skill_env.data_dir(SKILL))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def group_prompt_config(group: str, cfg: dict | None = None) -> tuple[str, str]:
    """(대상 프로젝트 이름, 저장된 프로젝트 지침) — ISSUE-012 그룹별 설정."""
    data = read_shared_config() if cfg is None else cfg
    entry = (data.get("group_prompts") or {}).get(group) or {}
    if not isinstance(entry, dict):
        return "", ""
    return (entry.get("project_name") or "").strip(), (entry.get("instructions") or "").strip()


def same_text(a: str, b: str) -> bool:
    """줄바꿈·줄 끝 공백·앞뒤 빈 줄 차이는 같은 글로 본다(ISSUE-007)."""
    norm = lambda t: "\n".join(ln.rstrip() for ln in (t or "").replace("\r\n", "\n").split("\n")).strip()
    return norm(a) == norm(b)


def compose_setup_instructions(current: str, body: str, num: str) -> str:
    """ISSUE-007 '[이름]' 첫 줄 규칙으로 지침을 만든다.
    기존 지침 첫 줄이 '[' 로 시작하면 그 줄을 유지하고 본문 첫 '[이름]' 줄은 뺀다.
    새 프로젝트 등 기존 첫 줄이 '[' 가 아니면 본문 첫 '[...]' 를 '[claude-web-<번호>]' 로 바꾸거나 앞에 붙인다."""
    cur_norm = (current or "").replace("\r\n", "\n").strip("\n")
    cur_lines = cur_norm.split("\n") if cur_norm else []
    body_norm = (body or "").replace("\r\n", "\n").strip("\n")
    body_lines = body_norm.split("\n") if body_norm else [""]
    body_first = body_lines[0].strip()
    if cur_lines and cur_lines[0].lstrip().startswith("["):
        kept = cur_lines[0].rstrip()
        rest_lines = body_lines[1:] if body_first.startswith("[") else body_lines
        rest = "\n".join(rest_lines).strip("\n")
        return kept + ("\n\n" + rest if rest else "") + "\n"
    if body_first.startswith("["):
        first = re.sub(r"^\s*\[[^\]]*\]", f"[claude-web-{num}]", body_lines[0].rstrip(), count=1)
        rest = "\n".join(body_lines[1:]).strip("\n")
        return first + ("\n\n" + rest if rest else "") + "\n"
    return f"[claude-web-{num}]\n\n{body_norm}\n"


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def _bare_url(url: str) -> str:
    return unquote((url or "").split("://", 1)[-1].split("?", 1)[0]).rstrip("/").lower()


def _get_clipboard() -> str | None:
    try:
        import win32clipboard
        win32clipboard.OpenClipboard()
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
    except Exception:
        pass
    return None


def _set_clipboard(text: str) -> None:
    import win32clipboard
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()


def _field_value(c) -> str:
    import uiautomation as auto
    try:
        vp = c.GetPattern(auto.PatternId.ValuePattern)
        return ((vp.Value if vp else "") or "").replace("\r\n", "\n")
    except Exception:
        return ""


def _paste_checked(hwnd: int, field, text: str, tries: int = 3, wait: float = 4.0) -> bool:
    """글칸을 text 로 바꾸고 정말 그 글이 들어갔을 때만 True. 복사해 둔 글은 확인한 뒤에 되돌린다 —
    0.3초 만에 되돌렸더니 느린 화면이 옛 글을 붙여 프로젝트 이름이 엉뚱해졌다(12-24 198, ISSUE-200)."""
    import uiautomation as auto
    old_clip = _get_clipboard()
    try:
        for _ in range(tries):
            _bring_front(hwnd)
            field.SetFocus()
            time.sleep(0.2)
            if ctypes.windll.user32.GetForegroundWindow() != hwnd:   # 선생님이 쓰시는 다른 창에 치지 않게
                time.sleep(0.5)
                continue
            _set_clipboard(text)
            auto.SendKeys("{Ctrl}a", waitTime=0.1)
            auto.SendKeys("{Ctrl}v", waitTime=0.3)
            end = time.time() + wait
            while True:
                if same_text(_field_value(field), text):
                    return True
                if time.time() >= end:
                    break
                time.sleep(0.2)
        return False
    finally:
        if old_clip is not None:
            try:
                _set_clipboard(old_clip)
            except Exception:
                pass


def _read_stable_field(field, timeout: float = 4.0) -> str:
    """편집 창이 막 열려 글이 불러와지는 중일 수 있어 두 번 같은 값이 나올 때까지 읽는다(ISSUE-007)."""
    last = _field_value(field)
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(0.35)
        now = _field_value(field)
        if now == last and (now or time.time() > end - timeout / 2):
            return now
        last = now
    return last


def _address_box(ctrls):
    for name in ("주소창 및 검색창", "Address and search bar"):
        box = named(ctrls, name, "EditControl")
        if box:
            return box
    return next((c for c in ctrls if c.ControlTypeName == "EditControl"
                 and any(k in (c.Name or "").lower() for k in ("주소", "address"))), None)


def _goto_url(folder: str, url: str, seconds: int = 20, exact: bool = False) -> list[tuple]:
    """해당 프로필 창을 url 로 이동하고 snapshot 을 돌려준다. exact=True 면 그 아래 주소(…/plugins/id/…)는 '도착'으로 안 봄."""
    import uiautomation as auto
    want = _bare_url(url)
    wins = windows(folder)
    if not wins:
        launch(folder, url)
    else:
        snap = snapshot(folder)
        if any(any(_bare_url(u) == want or (not exact and _bare_url(u).startswith(want + "/")) for u in urls) for _, _, urls in snap):
            return snap
        w, ctrls, _ = snap[0]
        box = _address_box(ctrls)
        if box:
            _bring_front(w.NativeWindowHandle)
            box.SetFocus()
            set_value(box, url)
            time.sleep(0.3)
            auto.SendKeys("{Delete}{Enter}", waitTime=0.3)   # Delete = 크롬이 이어 붙인 자동 완성 지우기(…/plugins → …/plugins/id/깃랩, ISSUE-200)
        else:
            launch(folder, url)
    started = time.time()
    end = started + seconds
    last_snap: list[tuple] = []
    while time.time() < end:
        try:
            last_snap = snapshot(folder)
        except Exception:
            time.sleep(0.3)
            continue
        for _, _, urls in last_snap:
            if any((_bare_url(u) == want if exact else want in _bare_url(u)) or "/login" in u or "accounts.google.com" in u for u in urls):
                return last_snap
            # 다른 주소로 넘어가는 화면(설정 → #settings/…)도 있어 claude.ai 면 4초까지만 기다림 — 바로 돌려주면 옛 화면을 읽는다
            if time.time() - started > 4 and any("claude.ai" in u for u in urls):
                return last_snap
        time.sleep(0.25)
    return last_snap


def _named_any(ctrls, names: tuple[str, ...], ctypes_list: tuple[str, ...] = ("ButtonControl",)):
    want = {n.strip().lower() for n in names}
    for c in ctrls:
        if c.ControlTypeName in ctypes_list and (c.Name or "").strip().lower() in want:
            return c
    return None


def _contains_any(ctrls, words: tuple[str, ...], ctypes_list: tuple[str, ...] = ("ButtonControl", "HyperlinkControl")):
    for c in ctrls:
        if c.ControlTypeName not in ctypes_list:
            continue
        nm = (c.Name or "").strip().lower()
        if any(w.lower() in nm for w in words):
            return c
    return None


def is_claude_logged_in(ctrls, urls: list[str]) -> bool:
    """claude.ai 로그인 완료 상태인지 판정한다."""
    page = " ".join(urls).lower()
    if "claude.ai" not in page:
        return False
    if any(bad in page for bad in ("claude.ai/login", "claude.ai/oauth", "claude.ai/onboarding", "accounts.google.com", "auth.anthropic.com")):
        return False
    login_btns = ("google 계정으로 계속", "google로 계속", "continue with google", "이메일로 계속", "continue with email")
    if _contains_any(ctrls, login_btns):
        return False
    if any(p in page for p in ("claude.ai/projects", "claude.ai/project/", "claude.ai/chat/", "claude.ai/settings", "claude.ai/recents")):
        return True
    has_editor = any(c.ControlTypeName == "EditControl"
                     and (c.Name or "").strip() not in ("주소창 및 검색창", "Address and search bar")
                     for c in ctrls)
    has_nav = bool(_contains_any(ctrls, ("새 채팅", "new chat", "프로젝트", "projects"),
                                 ("ButtonControl", "HyperlinkControl", "TextControl")))
    return has_editor or has_nav


def pick_google_account_ctrl(ctrls, email: str):
    """구글 계정 고르기: [data-identifier] (HyperlinkControl) 를 바깥 li(ListItemControl) 보다 먼저 고른다(ISSUE-117)."""
    target = email.lower()
    order = {"HyperlinkControl": 0, "ButtonControl": 1, "ListItemControl": 2}
    matches = []
    for c in ctrls:
        if c.ControlTypeName not in order:
            continue
        hay = f"{c.Name or ''} {getattr(c, 'AutomationId', '') or ''}".lower()
        if target in hay:
            matches.append((order[c.ControlTypeName], c))
    if not matches:
        return None
    matches.sort(key=lambda x: x[0])
    return matches[0][1]


def choose_google_account_action(ctrls, email: str):
    """구글 계정 고르기 화면: 그룹/대상 계정이 목록에 있으면 ('pick', ctrl), 없으면 ('other', ctrl), 없으면 ('none', None)."""
    pick = pick_google_account_ctrl(ctrls, email)
    if pick is not None:
        return "pick", pick
    other = _named_any(ctrls, ("다른 계정 사용", "Use another account"),
                       ("ButtonControl", "HyperlinkControl", "ListItemControl"))
    if other is not None:
        return "other", other
    return "none", None


def _handle_google_pwd(ctrls, password: str, once, wrong_pw_msg: str, missing_pw_msg: str) -> bool:
    """구글 challenge/pwd 화면에서 비밀번호를 넣고 '다음'을 누른다(step_login·커넥터 로그인 공용)."""
    if has_text(ctrls, WRONG_PW):
        raise Stop(wrong_pw_msg)
    box = next((c for c in ctrls if c.ControlTypeName == "EditControl"
                and any(k in (c.Name or "") for k in ("비밀번호", "Password"))), None)
    nxt = _named_any(ctrls, ("다음", "Next"))
    if box and nxt and password and once("pw", 20):
        set_value(box, password)
        return press(nxt, "비밀번호 넣고 다음")
    if not password:
        raise Stop(missing_pw_msg)
    return False


# claude.ai 새 계정 첫 화면들에서 고를 것(차례대로 먼저): 팀 참여 대신 개인 계정 → 개인용 → 무료 → 건너뛰기(ISSUE-155)
ONBOARD_CHOICES = ("개인 계정으로 계속하기", "Continue with a personal account", "Continue with personal account",
                   "개인용", "Personal", "For myself",
                   "Claude 무료로 사용하기", "Use Claude for free", "Stay on Free",   # 요금제 화면은 늘 무료(구매 단추는 안 누름)
                   "건너뛰기", "Skip", "나중에 설정", "나중에", "Maybe later", "Set up later")   # 데스크톱 앱 받기·직무 고르기 등
NAME_BOX = ("이름이 무엇인가요", "What should we call you", "What's your name")   # 이름 칸 — 매니저 이름과 같게 번호를 넣음
def onboard_choice(ctrls):
    """ONBOARD_CHOICES 단추 — 이름이 같거나 '<고를 것> <설명>' 꼴(12-19 181: '개인용 자신만의 프로젝트를 …')."""
    for want in ONBOARD_CHOICES:
        for c in ctrls:
            if c.ControlTypeName != "ButtonControl":
                continue
            nm = (c.Name or "").strip()
            if nm == want or nm.startswith(want + " "):
                return c
    return None


TERMS_PAGE = ("계정을 만들어 볼까요", "만 19세 이상", "Let's create your account", "18 years of age")


OPTIONAL_TERMS = ("프로모션", "(선택)", "promotional", "marketing", "(optional)")


def terms_checkboxes(ctrls) -> list[tuple]:
    """약관 화면 체크 칸 → [(칸, 설명, 필수인가)]. 칸 이름이 비면 뒤따르는 글(다음 칸 전까지)을 설명으로."""
    out, cur, label = [], None, []
    for c in ctrls:
        if c.ControlTypeName == "CheckBoxControl":
            if cur is not None:
                out.append((cur, " ".join(label).strip()))
            cur, label = c, [(c.Name or "").strip()]
        elif cur is not None and c.ControlTypeName in ("TextControl", "HyperlinkControl") and len(label) < 12:
            label.append((c.Name or "").strip())
        elif cur is not None and c.ControlTypeName == "ButtonControl":
            out.append((cur, " ".join(label).strip()))
            cur, label = None, []
    if cur is not None:
        out.append((cur, " ".join(label).strip()))
    return [(c, lab, not any(k in lab.lower() for k in OPTIONAL_TERMS)) for c, lab in out]


def _is_checked(c) -> bool | None:
    try:
        import uiautomation as auto
        tp = c.GetPattern(auto.PatternId.TogglePattern)
        return None if tp is None else tp.ToggleState == 1
    except Exception:
        return None


def accept_terms(ctrls) -> bool | None:
    """필수 칸만 체크하고(프로모션 등 선택 칸은 그대로) [계정 만들기]. 칸을 못 읽으면 None."""
    boxes = terms_checkboxes(ctrls)
    if not boxes or not any(req for _, _, req in boxes):
        return None
    acted = False
    for c, lab, req in boxes:
        if req and _is_checked(c) is not True:
            acted = press(c, f"약관 체크: {lab[:30]}") or acted
    if acted:
        return True
    make = _named_any(ctrls, ("계정 만들기", "Create account", "Continue", "계속"))
    return bool(make and press(make, "계정 만들기"))


def fedcm_account_button(ctrls, email: str):
    """'Google로 계속하기' 뒤 Chrome 이 페이지 밖에 띄우는 구글 계정 창(FedCM) — 그 계정 단추(ISSUE-155).
    모양 둘: 'google.com(으)로 claude.ai 계속하기' 목록의 '<이름> <이메일>' 단추, 한 줄 '<이름> 계정으로 계속, <이메일>' 단추."""
    if not email or not has_text(ctrls, ("google.com(으)로", "google.com의 계정으로", "with google.com", "google.com account")):
        return None
    want = email.lower()
    for c in ctrls:
        if c.ControlTypeName == "ButtonControl" and want in (c.Name or "").lower():
            return c
    return None


def stays_logged_in(folder: str, seconds: float = 2.5) -> bool:
    """로그인된 화면이 seconds 동안 그대로인가 — 가입 전 계정은 /new 가 잠깐 떴다가 /onboarding 으로 넘어간다(12-23 191)."""
    end = time.time() + seconds
    while True:
        try:
            snap = snapshot(folder)
        except Exception:
            return False
        if not any(is_claude_logged_in(ctrls, urls) for _, ctrls, urls in snap):
            return False
        if time.time() >= end:
            return True
        time.sleep(0.4)


def step_login(num: str, folder: str, email: str, password: str, seconds: int = 180) -> tuple[str, str]:
    """해당 프로필 창에서 claude.ai 로그인. 이미 로그인됐으면 ⏭."""
    snap = _goto_url(folder, CLAUDE_NEW_URL)
    settle_end = time.time() + 4.0
    while time.time() < settle_end:
        for _, ctrls, urls in snap:
            if phone_wall(ctrls, urls):
                raise Stop("전화번호·본인 확인 화면 — 사람이 넘겨야 함")
            if is_claude_logged_in(ctrls, urls) and stays_logged_in(folder):
                return "⏭", "이미 claude.ai 로그인됨"
            if any("claude.ai/login" in u or "accounts.google.com" in u for u in urls) or _contains_any(
                    ctrls, ("google 계정으로 계속", "google로 계속", "continue with google")):
                settle_end = 0
                break
        if settle_end:
            time.sleep(0.8)
            try:
                snap = snapshot(folder)
            except Exception:
                pass

    if not email:
        raise Stop("👀 이 프로필에서 claude.ai 에 한 번 로그인해 주세요 — 비밀번호를 모르는 계정")
    acted_login = False
    done_once: dict[str, float] = {}

    def once(key: str, gap: float = 8.0) -> bool:
        if time.time() - done_once.get(key, 0) < gap:
            return False
        done_once[key] = time.time()
        return True

    end = time.time() + seconds
    while time.time() < end:
        try:
            snap = snapshot(folder)
        except Exception:
            time.sleep(1)
            continue
        acted = False
        for _, ctrls, urls in snap:
            page = " ".join(urls).lower()
            if phone_wall(ctrls, urls):
                raise Stop("전화번호·본인 확인 화면 — 사람이 넘겨야 함")
            if is_claude_logged_in(ctrls, urls) and stays_logged_in(folder):
                return ("✔", "claude.ai 로그인 완료") if acted_login else ("⏭", "이미 claude.ai 로그인됨")
            if "accounts.google.com" in page and "challenge/pwd" in page:
                if _handle_google_pwd(ctrls, password, once,
                                      "비밀번호가 틀렸다고 나옴 — 계정 잠김 막으려 멈춤(google.env 확인)",
                                      "google.env 에 비밀번호가 없음"):
                    acted = True
                    acted_login = True
            elif "accounts.google.com" in page:
                consent = _named_any(ctrls, ("계속", "Continue", "허용", "Allow", "확인", "Confirm"))
                pick_action, pick_ctrl = choose_google_account_action(ctrls, email)
                box = next((c for c in ctrls if c.ControlTypeName == "EditControl"
                            and any(k in (c.Name or "") for k in ("이메일", "Email"))), None)
                nxt = _named_any(ctrls, ("다음", "Next"))
                if consent and once("consent"):
                    acted = press(consent, "구글 동의 계속")
                    acted_login = True
                elif pick_action == "pick" and once("pick"):
                    acted = press(pick_ctrl, "구글 계정 고르기([data-identifier])")
                    acted_login = True
                elif box and nxt and once("email", 20):
                    set_value(box, email)
                    acted = press(nxt, "이메일 넣고 다음")
                    acted_login = True
                elif pick_action == "other" and once("other"):
                    acted = press(pick_ctrl, "다른 계정 사용")
                    acted_login = True
            else:
                if "onboarding" in page and has_text(ctrls, TERMS_PAGE) and once("terms", 5):
                    acted = accept_terms(ctrls)   # 선생님 12-19 "클릭하고 넘기는 것까지 하자" — 필수만 체크, 프로모션(선택)은 안 함
                    if acted is None:
                        raise Stop("👀 Claude 새 계정 약관 화면의 체크 칸을 못 읽음 — 선생님이 체크하고 [계정 만들기] 뒤 다시(ISSUE-155)")
                    acted_login = True
                    break
                fedcm = fedcm_account_button(ctrls, email)
                if fedcm and once("fedcm", 6):
                    acted = press(fedcm, "Chrome 구글 계정 창에서 계정 고르기(FedCM)")
                    acted_login = True
                    break
                gbtn = _contains_any(ctrls, ("google 계정으로 계속", "google로 계속", "continue with google"))
                if gbtn and once("gbtn", 20):
                    acted = press(gbtn, "Google 로 계속")
                    acted_login = True
                elif "onboarding" in page and once("name", 10) and (name_box := next(
                        (c for c in ctrls if c.ControlTypeName == "EditControl"
                         and any(k in (c.Name or "") for k in NAME_BOX) and not _field_value(c).strip()), None)):
                    set_value(name_box, num)
                    print(f"  이름 칸에 '{num}' 넣음", flush=True)
                    acted = True
                elif (acted_login or "onboarding" in page) and once("onboard", 6):
                    # 같은 학교 도메인 팀 참여 권유('팀에 참여하기')는 남의 팀 — 늘 개인 계정·개인용·무료로(ISSUE-155)
                    cbtn = onboard_choice(ctrls) or _named_any(
                        ctrls, ("동의하고 계속", "Agree & Continue", "시작하기", "Get started",
                                "계속", "Continue", "이해했습니다", "확인"))
                    if cbtn:
                        acted = press(cbtn, "claude.ai 동의·계속")
            if acted:
                break
        time.sleep(0.5 if acted else 0.3)
    raise Stop(f"{seconds}초 안에 claude.ai 로그인이 안 끝남")


def _href(c) -> str:
    """컨트롤의 링크 주소(가짜 시험 객체 href/Value 도 읽음)."""
    val = getattr(c, "href", None) or getattr(c, "Value", None)
    if val:
        return str(val)
    try:
        return _url(c)
    except Exception:
        return ""


def find_project_link(ctrls, project_name: str):
    """목록·왼쪽 '고정됨' 에서 같은 이름 프로젝트 HyperlinkControl 을 찾는다(정확 일치 우선, ISSUE-155)."""
    want = _squash(project_name)
    if not want:
        return None
    exact_url, first_line_url, pinned_exact = [], [], []
    in_pinned = False
    pinned_headers = {"고정됨", "pinned"}
    end_headers = {"최근", "recents", "채팅", "chats", "프로젝트", "projects"}
    for c in ctrls:
        ctype = c.ControlTypeName
        raw = (c.Name or "").strip()
        sq = _squash(raw)
        if ctype in ("TextControl", "GroupControl", "HeaderControl", "ButtonControl"):
            if sq in pinned_headers:
                in_pinned = True
                continue
            if in_pinned and sq in end_headers:
                in_pinned = False
        if ctype != "HyperlinkControl":
            continue
        val = _href(c)
        if "/project/" in val:
            if sq == want:
                exact_url.append(c)
            elif raw and _squash(raw.splitlines()[0]) == want:
                first_line_url.append(c)
        elif in_pinned and sq == want:
            pinned_exact.append(c)
    if exact_url:
        return exact_url[0]
    if first_line_url:
        return first_line_url[0]
    if pinned_exact:
        return pinned_exact[0]
    return None


def choose_project_action(ctrls, project_name: str) -> tuple[str, str]:
    """목록·고정됨에 같은 이름 프로젝트가 있으면 ('open', href), 없으면 ('create', '')."""
    link = find_project_link(ctrls, project_name)
    if link is None:
        return "create", ""
    href = _href(link)
    if href and not href.startswith("http"):
        href = "https://claude.ai" + href
    return "open", href


def _dismiss_upgrade_popup(ctrls) -> bool:
    """업그레이드 권유 등 방해 팝업을 닫는다('프로젝트 지침 설정'·'프로젝트 생성' 창은 건드리지 않음)."""
    if (named(ctrls, "프로젝트 지침 설정", "EditControl")
            or _named_any(ctrls, ("프로젝트 생성", "Create project", "Create a project"), ("WindowControl",))
            or _named_any(ctrls, ("프로젝트 만들기", "Create project"))):
        return False
    # 무료 계정은 옆 띠에 늘 '업그레이드' 단추가 있고, '닫기'는 Chrome 탭 닫기와 이름이 같다 —
    # 전엔 페이지 전체에서 찾아 탭을 닫아 버렸다(12-19 180, ISSUE-155). 업그레이드 글자가 든 창(WindowControl) 안에서만 찾는다.
    for win in ctrls:
        if win.ControlTypeName != "WindowControl" or not any(k in (win.Name or "") for k in ("업그레이드", "Upgrade", "플랜", "Plan")):
            continue
        try:
            import uiautomation as auto
            inner = [c for c, _ in auto.WalkControl(win, maxDepth=15)]
        except Exception:
            continue
        btn = _named_any(inner, ("닫기", "나중에", "Close", "Not now", "Maybe later"))
        if btn:
            return press(btn, "업그레이드 팝업 닫기")
    return False


def project_open_or_create(folder: str, project_name: str, seconds: int = 30) -> str:
    """claude.ai/projects 에서 project_name 을 열어 'opened', 없으면 만들어 'created'(12-19 화면 기록 반영)."""
    import uiautomation as auto
    snap = _goto_url(folder, CLAUDE_PROJECTS_URL, seconds=seconds)
    end = time.time() + seconds
    creating = False
    while time.time() < end:
        try:
            snap = snapshot(folder)
        except Exception:
            time.sleep(0.8)
            continue
        for w, ctrls, urls in snap:
            if phone_wall(ctrls, urls):
                raise Stop("전화번호·본인 확인 화면 — 사람이 넘겨야 함")
            # 만든 직후에는 Window:프로젝트 지침 설정 창이 곧바로 뜬다(12-19 기록 3)
            if any("claude.ai/project/" in u for u in urls) and (
                _named_any(ctrls, ("지침 편집", "Edit instructions"))
                or _named_any(ctrls, ("프로젝트 지침 설정", "Set project instructions"), ("EditControl",))
            ):
                return "created" if creating else "opened"
            if _dismiss_upgrade_popup(ctrls):
                time.sleep(0.5)
                break
            if not creating:
                action, found_url = choose_project_action(ctrls, project_name)
                if action == "open":
                    if found_url:
                        _goto_url(folder, found_url, seconds=15)
                        continue
                    link = find_project_link(ctrls, project_name)
                    if link:
                        press(link, f"프로젝트 열기: {project_name}")
                        time.sleep(0.6)
                        break
                new_btn = _named_any(ctrls, ("새 프로젝트", "+ 새 프로젝트", "프로젝트 생성", "New project", "Create project"),
                                     ("ButtonControl", "HyperlinkControl"))
                if new_btn:
                    press(new_btn, "새 프로젝트")
                    creating = True
                    time.sleep(0.8)
                    break
            else:
                # 12-19 기록 2: Window:프로젝트 생성 — Edit:무엇을 작업 중이신가요?(이름), Button:추가
                create_win = _named_any(ctrls, ("프로젝트 생성", "Create project", "Create a project"), ("WindowControl",))
                scope = [c for c, _ in auto.WalkControl(create_win, maxDepth=15)] if create_win else ctrls
                box = _named_any(scope, ("무엇을 작업 중이신가요?", "What are you working on?"), ("EditControl",))
                if not box:
                    box = next((c for c in scope if c.ControlTypeName == "EditControl"
                                and (c.Name or "").strip() not in ("주소창 및 검색창", "Address and search bar")
                                and not any(k in (c.Name or "").lower() for k in ("목표", "goal", "objective", "검색", "search"))),
                               None)
                submit = _named_any(scope, ("프로젝트 생성", "추가", "Add", "프로젝트 만들기", "Create project", "만들기", "Create"))   # 12-19 180 실제: 프로젝트 생성
                if box and submit:
                    if not same_text(_field_value(box), project_name) and not _paste_checked(w.NativeWindowHandle, box, project_name):
                        raise Stop(f"프로젝트 이름 칸에 '{project_name}' 이 안 들어감 — 만들지 않고 멈춤")
                    if submit.IsEnabled:
                        press(submit, "프로젝트 생성 → 추가")
                        time.sleep(0.8)
                        break
        time.sleep(0.3)
    raise Stop(f"프로젝트 '{project_name}' 열기/만들기 시간 초과")


def project_read_instructions(folder: str, seconds: int = 10) -> str:
    """'지침 편집'을 열어 현재 지침 글을 읽는다."""
    end = time.time() + seconds
    while time.time() < end:
        for _, ctrls, _ in snapshot(folder):
            field = _named_any(ctrls, ("프로젝트 지침 설정", "Set project instructions"), ("EditControl",))
            if field:
                return _read_stable_field(field)
            if _dismiss_upgrade_popup(ctrls):
                continue
            edit_btn = _named_any(ctrls, ("지침 편집", "Edit instructions"))
            if edit_btn:
                press(edit_btn, "지침 편집")
                break
        time.sleep(0.5)
    raise Stop("'지침 편집' 글칸을 못 엶")


def project_paste_instructions(folder: str, text: str) -> None:
    """편집 창 글칸에 전체 선택(Ctrl+A) → 붙여넣기(Ctrl+V) 후 들어갔는지 확인한다(ISSUE-007)."""
    snap = snapshot(folder)
    target_w, field = None, None
    for w, ctrls, _ in snap:
        f = _named_any(ctrls, ("프로젝트 지침 설정", "Set project instructions"), ("EditControl",))
        if f:
            target_w, field = w, f
            break
    if not field or not target_w:
        raise Stop("지침 입력칸이 열려 있지 않음")
    if _paste_checked(target_w.NativeWindowHandle, field, text):
        return
    raise Stop("지침 글칸 붙여넣기 확인 실패")


def project_save_instructions(folder: str, seconds: int = 10) -> None:
    """'지침 저장' 을 누르고 편집 창이 닫힐 때까지 기다린다."""
    save_btn = wait_for(folder, lambda _w, ctrls, _u: next(
        (b for b in [_named_any(ctrls, ("지침 저장", "Save instructions"))] if b and b.IsEnabled), None), 5)
    if not save_btn:
        raise Stop("'지침 저장' 단추를 못 찾음")
    press(save_btn, "지침 저장")
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(0.3)
        if not any(_named_any(ctrls, ("프로젝트 지침 설정", "Set project instructions"), ("EditControl",))
                   for _, ctrls, _ in snapshot(folder)):
            return
    raise Stop("'지침 저장' 뒤 편집 창이 안 닫힘")


def project_close_instructions(folder: str) -> None:
    for _, ctrls, _ in snapshot(folder):
        if _named_any(ctrls, ("프로젝트 지침 설정", "Set project instructions"), ("EditControl",)):
            cancel = _named_any(ctrls, ("취소", "Cancel"))
            if cancel:
                press(cancel, "지침 편집 취소")
            return


def project_reload_and_read(folder: str, seconds: int = 20) -> str | None:
    """페이지를 새로 고친(F5) 뒤 다시 '지침 편집'을 열어 저장된 지침을 읽는다(ISSUE-007)."""
    import uiautomation as auto
    wins = windows(folder)
    if not wins:
        return None
    _bring_front(wins[0].NativeWindowHandle)
    auto.SendKeys("{F5}", waitTime=0.5)
    gone = time.time() + 5.0
    while time.time() < gone and any(_named_any(ctrls, ("지침 편집", "Edit instructions"))
                                    for _, ctrls, _ in snapshot(folder)):
        time.sleep(0.2)
    end = time.time() + seconds
    while time.time() < end:
        if any(_named_any(ctrls, ("지침 편집", "Edit instructions")) for _, ctrls, _ in snapshot(folder)):
            val = project_read_instructions(folder)
            project_close_instructions(folder)
            return val
        time.sleep(0.5)
    return None


def step_project(num: str, folder: str, group: str, cfg: dict | None = None) -> tuple[str, str]:
    """그룹에 저장된 프로젝트 이름·지침으로 프로젝트를 만들거나 지침을 맞춰 저장·확인한다."""
    project_name, raw_body = group_prompt_config(group, cfg)
    if not raw_body:
        return "✗", "그룹 지침이 비어 있음 — 매니저 그룹별 설정에서 먼저"
    target_project = project_name or group
    how = project_open_or_create(folder, target_project)
    current = project_read_instructions(folder)
    target_text = compose_setup_instructions(current, raw_body, num)
    if same_text(current, target_text):
        project_close_instructions(folder)
        return "⏭", f"이미 '{target_project}' 프로젝트·지침이 맞춰져 있음"
    project_paste_instructions(folder, target_text)
    project_save_instructions(folder)
    saved = project_reload_and_read(folder)
    if saved is None or not same_text(saved, target_text):
        return "✗", "저장 뒤 새로 고쳐 다시 읽은 지침이 다름"
    verb = "만들고 지침 저장·확인" if how == "created" else "지침 저장·확인"
    return "✔", f"프로젝트 '{target_project}' {verb}"


def _read_dashboard_info(info_path: Path | None = None) -> dict | None:
    path = info_path or dashboard.INFO_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data.get("port") and data.get("token") else None
    except (OSError, ValueError):
        return None


def _in_manager_group(state: dict, group: str, folder: str, sid: str) -> bool:
    for grp in state.get("groups") or []:
        if grp.get("name") == group:
            keys = {c.get("key") for c in grp.get("cards") or []}
            if folder in keys or sid in keys:
                return True
    return False


def _in_config_group(cfg: dict, group: str, folder: str, sid: str) -> bool:
    for grp in cfg.get("groups") or []:
        if isinstance(grp, dict) and grp.get("name") == group:
            profiles = set(grp.get("profiles") or [])
            if folder in profiles or sid in profiles:
                return True
    return False


def step_group(num: str, folder: str, email: str, group: str,
               cfg: dict | None = None, info_path: Path | None = None,
               confirm_wait: float | None = None) -> tuple[str, str]:
    """켜진 매니저의 명령 큐(현황판 /api/action)로 그룹 이동. 매니저가 꺼져 있으면 👀."""
    sid = f"acct:{email.lower()}" if email else folder
    info = _read_dashboard_info(info_path)
    if info:
        try:
            state = dashboard._call(info, "GET", "/api/state")
            if _in_manager_group(state, group, folder, sid):
                return "⏭", f"이미 '{group}' 그룹에 있음"
            seq0 = max([n.get("seq", 0) for n in state.get("log", [])] or [0])
            dashboard._call(info, "POST", "/api/action",
                            {"action": "move_group", "key": folder, "group": group, "hwnd": 0})
            wait = GROUP_CONFIRM_WAIT if confirm_wait is None else confirm_wait
            end = time.time() + wait
            while time.time() < end:
                time.sleep(0.3)
                st2 = dashboard._call(info, "GET", "/api/state")
                if _in_manager_group(st2, group, folder, sid):
                    return "✔", f"'{group}' 그룹으로 옮김"
                notes = [n for n in st2.get("log", []) if n.get("seq", 0) > seq0 and n.get("done")]
                if notes:
                    msg = notes[-1].get("text", "")
                    if "찾지 못했습니다" in msg:
                        return "✗", "매니저가 프로필을 찾지 못함"
                    return "✔", f"'{group}' 그룹으로 옮김"
            return "✔", f"매니저에 '{group}' 그룹 이동 요청 보냄"
        except (OSError, http.client.HTTPException, SystemExit):
            pass
    shared = read_shared_config() if cfg is None else cfg
    if _in_config_group(shared, group, folder, sid):
        return "⏭", f"이미 '{group}' 그룹에 있음"
    return "👀", "매니저를 켜고 다시"


_CONNECTOR_ALIASES = {
    "Google Drive": ("google drive", "구글 드라이브"),
    "Google Docs": ("google docs", "구글 문서", "구글 닥스"),
    "Google Sheets": ("google sheets", "구글 스프레드시트", "구글 시트"),
}


def _connector_add_btn_names(connector: str) -> set[str]:
    aliases = _CONNECTOR_ALIASES.get(connector, (connector.lower(),))
    out: set[str] = set()
    for a in aliases:
        out.add(f"{a} 추가")
        out.add(f"add {a}")
        out.add(f"claude에 {a} 추가")
    return out


def _find_connector_add_btn(ctrls, connector: str):
    want = _connector_add_btn_names(connector)
    for c in ctrls:
        if c.ControlTypeName == "ButtonControl" and (c.Name or "").strip().lower() in want:
            return c
    return None


def _is_plugins_screen(ctrls, urls: list[str] | None = None) -> bool:
    page = " ".join(urls or []).lower()
    if "settings/plugins" in page or "plugins/id/" in page:
        return True
    if _named_any(ctrls, ("내 플러그인 필터링",), ("EditControl",)):
        return True
    if _named_any(ctrls, ("플러그인 더 찾아서 추가하기",), ("HyperlinkControl", "ButtonControl")):
        return True
    if any(c.ControlTypeName == "ButtonControl" and "인증됨" in (c.Name or "") for c in ctrls):
        return True
    return False


def connectors_missing(ctrls, needed: list[str]) -> list[str]:
    """플러그인/커넥터 화면 컨트롤에서 이미 연결된 것이 확인되지 않은 항목 목록(12-19 기록 반영).
    - '<커넥터> 추가' 단추가 있으면 연결 안 됨('GitHub 추가 옵션'과 정확 일치로 구분).
    - '“인증됨”'/'추가 옵션'/'연결됨'/'연결 해제'/'구성'이 있거나, 플러그인 화면 목록에 있고 추가 단추가 없으면 연결됨."""
    connected_words = ("연결됨", "connected", "연결 해제", "disconnect", "구성", "configure")
    # '추가 옵션'은 왼쪽 띠 프로젝트·채팅 메뉴에도, '인증됨'은 Anthropic 인증 배지라 연결 전에도 있어 뺌(ISSUE-155)
    not_connected_words = ("연결 안 됨", "not connected", "disconnected")
    known_aliases = {
        *(a for aliases in _CONNECTOR_ALIASES.values() for a in aliases),
        *(c.lower() for cs in GROUP_CONNECTORS.values() for c in cs),
        *(c.lower() for c in needed),
    }
    in_plugins = _is_plugins_screen(ctrls)
    missing: list[str] = []
    names = [(c.ControlTypeName, (c.Name or "").strip()) for c in ctrls]
    for conn in needed:
        if _find_connector_add_btn(ctrls, conn) is not None:
            missing.append(conn)
            continue
        aliases = _CONNECTOR_ALIASES.get(conn, (conn.lower(),))
        other_aliases = [a for a in known_aliases if a not in aliases]
        is_connected = False
        for i, (_, nm) in enumerate(names):
            low = nm.lower()
            if not any(a in low for a in aliases):
                continue
            chunk = [names[i]]
            for ct, n in names[i + 1:i + 10]:
                if any(a in n.lower() for a in other_aliases):
                    break
                chunk.append((ct, n))
            window = " ".join(n.lower() for _, n in chunk)
            has_not = any(w in window for w in not_connected_words)
            has_yes = any(w in window for w in connected_words) or any(
                n.lower() == f"{conn.lower()} 추가 옵션" for _, n in chunk)
            has_connect_btn = any(
                ct == "ButtonControl" and (n.lower() in ("연결", "connect")
                                           or n.lower() in _connector_add_btn_names(conn))
                for ct, n in chunk
            )
            if (has_yes or in_plugins) and not has_not and not has_connect_btn:
                is_connected = True
                break
        if not is_connected:
            missing.append(conn)
    return missing


def _open_plugins_page(folder: str, num: str, seconds: int = 20) -> list[tuple]:
    """설정 플러그인 화면을 연다: 주소 두 곳을 먼저 시도하고, 안 뜨면 프로필 단추 → 설정 → 플러그인."""
    for url in (CLAUDE_CONNECTORS_URL, CLAUDE_PLUGINS_YOURS_URL):
        snap = _goto_url(folder, url, seconds=min(seconds, 12))
        wait_end = time.time() + 3.0
        while time.time() < wait_end:
            for _, ctrls, urls in snap:
                if _is_plugins_screen(ctrls, urls):
                    return snap
            time.sleep(0.6)
            try:
                snap = snapshot(folder)
            except Exception:
                break
    # 주소로 바로 안 열렸으면 프로필 단추 → 설정 → 왼쪽 '플러그인' (12-19 기록 5~6)
    done_once: dict[str, float] = {}

    def once(key: str, gap: float = 6.0) -> bool:
        if time.time() - done_once.get(key, 0) < gap:
            return False
        done_once[key] = time.time()
        return True

    end = time.time() + seconds
    snap = snapshot(folder)
    while time.time() < end:
        for _, ctrls, urls in snap:
            if _is_plugins_screen(ctrls, urls):
                return snap
            plugin_nav = _named_any(ctrls, ("플러그인", "Plugins"),
                                    ("ButtonControl", "HyperlinkControl", "ListItemControl", "TabItemControl"))
            if plugin_nav and once("plugin_nav"):
                press(plugin_nav, "설정 → 플러그인")
                break
            settings_btn = _named_any(ctrls, ("설정", "Settings"),
                                      ("ButtonControl", "MenuItemControl", "HyperlinkControl"))
            if settings_btn and once("settings"):
                press(settings_btn, "프로필 메뉴 → 설정")
                break
            profile_btn = next(
                (c for c in ctrls if c.ControlTypeName == "ButtonControl"
                 and (" · " in (c.Name or "") or (c.Name or "").strip().startswith(f"{num} ·"))),
                None,
            )
            if profile_btn and once("profile"):
                press(profile_btn, "프로필 단추")
                break
        time.sleep(0.8)
        try:
            snap = snapshot(folder)
        except Exception:
            pass
    return snap


def _is_dp_challenge(ctrls, urls: list[str]) -> bool:
    page = " ".join(urls).lower()
    if "challenge/dp" in page:
        return True
    return has_text(ctrls, ("이 기기에서 다시 요청하지 않음", "don't ask again on this device"))


def _check_dont_ask_again(ctrls) -> bool:
    """2단계 승인 화면의 '이 기기에서 다시 요청하지 않음' 체크박스가 꺼져 있으면 켠다."""
    import uiautomation as auto
    cb = _contains_any(ctrls, ("이 기기에서 다시 요청하지 않음", "don't ask again on this device"),
                       ("CheckBoxControl",))
    if not cb:
        return False
    try:
        tp = cb.GetPattern(auto.PatternId.TogglePattern)
        if tp:
            if tp.ToggleState == 0:
                tp.Toggle()
                print("  체크했음: 이 기기에서 다시 요청하지 않음", flush=True)
                return True
            return False
    except Exception:
        pass
    try:
        cb.Click(simulateMove=False, waitTime=0.2)
        print("  체크했음: 이 기기에서 다시 요청하지 않음", flush=True)
        return True
    except Exception:
        return False


LOADING = ("로딩 중", "Loading")   # 덜 그려진 화면은 [추가 옵션]만 보여 연결된 것처럼 보임
SETUP_LEFT = ("설정 완료", "설정 완료하기", "Finish setup", "Complete setup")


def _is_connector_connected_here(ctrls, urls: list[str], connector: str) -> bool:
    """플러그인 상세(plugins/id/...) 또는 목록 화면에서 해당 커넥터가 연결됨인지 확인한다."""
    if _find_connector_add_btn(ctrls, connector) is not None:
        return False
    page = " ".join(urls).lower()
    if "plugins/id/" in page:
        # 상세 화면: 연결 전엔 오른쪽 위 [추가], 연결 뒤엔 '“인증됨” 정보'·'<커넥터> 추가 옵션'.
        # 왼쪽 띠의 '깃허브 추가 옵션'·'… 채팅 추가 옵션' 때문에 '추가 옵션' 글자만으로는 안 됨(12-19 181 잘못 ✔, ISSUE-155)
        if _named_any(ctrls, ("추가", "Add")) or _named_any(
                ctrls, SETUP_LEFT) or any(_safe_name(c).strip() in ("연결되지 않음", "Not connected", *LOADING) for c in ctrls):   # 추가만 되고 로그인 전(12-23 샤한 GitLab)
            return False
        # '“인증됨” 정보'는 이름 옆 Anthropic 인증 배지라 연결 전에도 있음 — 연결 뒤에만 생기는 '<커넥터> 추가 옵션' 으로(179·180·181 확인)
        return any(c.ControlTypeName == "ButtonControl" and
                   (c.Name or "").strip().lower() in {
                       f"{connector.lower()} 추가 옵션", f"more options for {connector.lower()}"
                   } for c in ctrls)
    return not connectors_missing(ctrls, [connector])


def _site_of(url: str) -> str:
    return (url or "").split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].lower()


def on_connector_site(urls, connector: str) -> bool:
    hosts = CONNECTOR_SITES.get(connector, ((), ()))[0]
    return any(_site_of(u) == h or _site_of(u).endswith("." + h) for u in urls for h in hosts)


def site_action(ctrls, connector: str, email: str) -> tuple[str, object]:
    """서비스 화면에서 할 일: ('approve'|'login', 단추) · ('wrong', None)=다른 계정으로 로그인돼 있음 · ('', None)=모르는 화면."""
    hosts, login_names = CONNECTOR_SITES[connector]
    buttons = [(c, _safe_name(c).strip().lower()) for c in ctrls
               if c.ControlTypeName in ("ButtonControl", "HyperlinkControl")]
    login = next((c for c, nm in buttons if nm in login_names), None)
    if login:
        return "login", login
    approve = next((c for c, nm in buttons if c.ControlTypeName == "ButtonControl"
                    and (nm in SITE_APPROVE or nm.startswith("authorize"))), None)
    if approve:
        shown = {m.lower() for c in ctrls for m in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", _safe_name(c))}
        shown = {m for m in shown if not m.endswith(hosts)}   # 고객센터 주소는 뺌
        mine = email.lower()   # .env 에는 '@…' 없이 앞부분만 적혀 있기도 함
        if connector != "Supabase" and shown and not any(m == mine or m.split("@")[0] == mine for m in shown):
            return "wrong", None
        return "approve", approve
    return "", None


def oauth_login_flow(folder: str, connector: str, group_email: str, group_pw: str, seconds: int = 180) -> None:
    """커넥터 OAuth 로그인 흐름(GitHub 기준, 다른 서비스도 같은 틀):
    github.com/login → Continue with Google → 구글 계정 고르기(없으면 다른 계정 사용) →
    이메일·다음 → 비밀번호·다음 → challenge/dp(2단계 승인, 최대 120초) → Authorize → 플러그인 화면 복귀 확인."""
    done_once: dict[str, float] = {}

    def once(key: str, gap: float = 8.0) -> bool:
        if time.time() - done_once.get(key, 0) < gap:
            return False
        done_once[key] = time.time()
        return True

    dp_started: float | None = None
    dp_printed = False
    bot_seen: float | None = None
    site_seen: float | None = None
    back_seen: float | None = None
    gone_since: float | None = None
    end = time.time() + seconds
    while True:
        now = time.time()
        if dp_started is not None:
            if now - dp_started >= DP_WAIT_SECONDS:
                raise Stop("👀 구글 2단계 승인을 기다리다 시간 넘음 — 폰 승인 뒤 --steps connect 로 다시")
        elif now >= end:
            break
        try:
            snap = snapshot(folder)
        except Exception:
            time.sleep(1.0)
            continue
        if snap:
            gone_since = None
        else:   # 창이 닫힘(12-23 190 구글 시트 동의 중) — 끝까지 기다리지 않음
            gone_since = gone_since or time.time()
            if time.time() - gone_since > 6:
                raise Stop(f"{connector} 연결 중 창이 닫힘 — --steps connect 로 다시")
        acted = False
        try:
            for _w, ctrls, urls in snap:
                page = " ".join(urls).lower()
                # 1) 2단계 인증(폰 승인) — PHONE 보다 먼저 체크해야 challenge/dp 에서 바로 멈추지 않음
                if "accounts.google.com" in page and _is_dp_challenge(ctrls, urls):
                    # 폰 승인 화면 자체에 'Google에서 본인 확인을 진행합니다' 글이 있음 — 여기선 멈추지 않고 승인을 기다림(12-19 180)
                    _check_dont_ask_again(ctrls)
                    if not dp_printed:
                        print("👀 폰에서 구글 2단계 승인", flush=True)
                        dp_printed = True
                        dp_started = time.time()
                    break
                if phone_wall(ctrls, urls, PHONE_ONLY):
                    raise Stop("전화번호·본인 확인 화면 — 사람이 넘겨야 함")
                # 2) 리디렉션 중(SetSID)
                if "accounts/setsid" in page:
                    break
                # 3) 돌아옴 — 플러그인 상세/목록에서 연결됨 확인(기록 9)
                if "claude.ai" in page and ("plugins/id/" in page or "settings/plugins" in page):
                    if _is_connector_connected_here(ctrls, urls, connector):
                        return
                    done = setup_done_button(ctrls, connector)   # 'gitlab 설정 완료하기' 창의 '연결됨' + [완료](12-23 샤한)
                    if done:
                        press(done, f"{connector} 연결됨 → 완료")
                        return
                    back_seen = back_seen or time.time()
                    if time.time() - back_seen > BACK_WAIT:   # 돌아왔는데 그대로 — 3분 기다리지 않고 결과 확인으로
                        return
                else:
                    back_seen = None
                # 노션·버셀·수파베이스 — 같은 틀(ISSUE-200)
                if on_connector_site(urls, connector):
                    what, btn = site_action(ctrls, connector, group_email)
                    if what == "wrong":
                        raise Stop(f"👀 {connector} 에 다른 계정이 로그인돼 있음 — 로그아웃 뒤 --steps connect 로 다시")
                    if btn is not None:
                        site_seen = None
                        if once(f"site_{what}", 10):
                            acted = press(btn, f"{connector} {'로그인' if what == 'login' else '승인'}")
                        break
                    site_seen = site_seen or time.time()
                    if time.time() - site_seen > SITE_UNKNOWN_WAIT:
                        near = "·".join(_safe_name(c) for c in ctrls if c.ControlTypeName == "ButtonControl"
                                        and _safe_name(c).strip())[-240:]
                        raise Stop(f"👀 {connector} 에서 처음 보는 화면 — 단추: {near}")
                    break
                # 4) GitHub 로그인 / 승인 화면(기록 7)
                if "gitlab.com/users/sign_in" in page:
                    cookie = _named_any(ctrls, ("모든 쿠키 허용", "Accept all cookies"))
                    if cookie and once("gitlab_cookie", 30):
                        acted = press(cookie, "GitLab 쿠키 허용")
                        break
                    google = gitlab_google_button(ctrls)
                    if google and once("gitlab_google", 30):
                        acted = press(google, "GitLab Google 로그인")
                        break
                    names = " ".join(_safe_name(c) for c in ctrls).lower() + " " + _safe_name(_w).lower()
                    if gitlab_bot_screen(names):
                        bot_seen = bot_seen or time.time()
                        if time.time() - bot_seen > GITLAB_BOT_WAIT:
                            raise Stop("👀 GitLab 봇 확인 — 사람이 체크 뒤 --steps connect 로 다시")
                        break
                    bot_seen = None
                if "gitlab.com/oauth/authorize" in page:
                    auth_btn = gitlab_authorize_button(ctrls, urls)
                    if auth_btn and once("gitlab_authorize", 10):
                        acted = press(auth_btn, f"{connector} 승인")
                        break
                if "github.com" in page:
                    if "login" in page:
                        gbtn = _contains_any(ctrls, ("continue with google", "google로 계속", "google 계정으로 계속"))
                        if gbtn and once("gh_google", 15):
                            acted = press(gbtn, "GitHub → Continue with Google")
                            break
                    auth_btn = next(
                        (c for c in ctrls if c.ControlTypeName == "ButtonControl"
                         and ((c.Name or "").strip().lower() == "승인"
                              or (c.Name or "").strip().lower().startswith("authorize"))),
                        None,
                    )
                    if auth_btn and once("gh_auth", 10):
                        acted = press(auth_btn, f"{connector} 승인(Authorize)")
                        break
                # 5) 구글 로그인·계정 고르기·동의(기록 8)
                if "accounts.google.com" in page:
                    if "challenge/pwd" in page:
                        if _handle_google_pwd(
                            ctrls, group_pw, once,
                            "비밀번호가 틀렸다고 나옴 — 계정 잠김 막으려 멈춤(.env 그룹 계정 확인)",
                            ".env 에 그룹 계정 비밀번호가 없음",
                        ):
                            acted = True
                        break
                    consent = _named_any(ctrls, ("계속", "Continue", "허용", "Allow", "확인", "Confirm"))
                    pick_action, pick_ctrl = choose_google_account_action(ctrls, group_email)
                    box = next((c for c in ctrls if c.ControlTypeName == "EditControl"
                                and any(k in (c.Name or "") for k in ("이메일", "Email"))), None)
                    nxt = _named_any(ctrls, ("다음", "Next"))
                    if consent and once("consent", 2.0):
                        acted = press(consent, f"구글 동의 '{_safe_name(consent)}'")
                    elif pick_action == "pick" and once("pick"):
                        acted = press(pick_ctrl, "구글 계정 고르기(그룹 계정)")
                    elif box and nxt and once("email", 20):
                        set_value(box, group_email)
                        acted = press(nxt, "그룹 이메일 넣고 다음")
                    elif pick_action == "other" and once("other"):
                        acted = press(pick_ctrl, "다른 계정 사용")
                    if acted:
                        break
                # 6) 혹시 Chrome 자체 계정 창(FedCM)이 뜨면 그룹 계정으로 고름
                if "claude.ai" in page:
                    fedcm = fedcm_account_button(ctrls, group_email)
                    if fedcm and once("fedcm", 6):
                        acted = press(fedcm, "Chrome 구글 계정 창에서 그룹 계정 고르기(FedCM)")
                        break
        except Stop:
            raise
        except Exception:   # 누른 뒤 페이지가 바뀌는 중 COMError — 잠깐 뒤 다시 읽음(ISSUE-155 181)
            time.sleep(1.0)
            continue
        time.sleep(0.5 if acted else 0.3)
    raise Stop(f"{connector} 연결이 {seconds}초 안에 안 끝남 — --steps connect 로 다시")


def toggle_on(c) -> bool | None:
    """설정 화면 토글(Button + TogglePattern)이 켜졌는지. 읽을 수 없으면 None."""
    try:
        import uiautomation as auto
        tp = c.GetPattern(auto.PatternId.TogglePattern)
        return None if tp is None else tp.ToggleState == 1
    except Exception:
        return None


def capability_toggles(ctrls, names=REQUIRED_CAPABILITIES) -> dict:
    """이름 → 토글 컨트롤(없으면 빠짐). 같은 이름 토글은 첫 것."""
    found = {}
    for c in ctrls:
        nm = (c.Name or "").strip()
        if c.ControlTypeName == "ButtonControl" and nm in names and nm not in found:
            found[nm] = c
    return found


CAPABILITY_ALLOW = ("그래도 허용", "Allow anyway", "허용", "Allow", "켜기", "Turn on", "Enable")   # 실제 창: "모든 조직의 API 키와 로그인을 허용하시겠습니까?" 취소 / 그래도 허용


def step_settings(num: str, folder: str, seconds: int = 45) -> tuple[str, str]:
    """설정 → 기능에서 REQUIRED_CAPABILITIES 를 모두 켠다(이미 켜졌으면 ⏭).
    '모든 조직의 API 키 및 로그인 허용'은 켜면 '허용' 확인 창이 한 번 뜸 — 그 창이 뒤 토글을 가리므로 먼저 누른다(선생님 12-19)."""
    _goto_url(folder, CLAUDE_CAPABILITIES_URL, seconds=20)
    turned, end = [], time.time() + seconds
    while time.time() < end:
        try:
            ctrls = [c for _, cs, _ in snapshot(folder) for c in cs]
        except Exception:
            time.sleep(1)
            continue
        if turned:
            allow = _named_any(ctrls, CAPABILITY_ALLOW)
            if allow:
                press(allow, f"'{turned[-1]}' 허용 창")
                time.sleep(1.5)
                continue
        found = capability_toggles(ctrls)
        if len(found) < len(REQUIRED_CAPABILITIES):
            time.sleep(1)
            continue
        off = [nm for nm, c in found.items() if toggle_on(c) is False]
        unknown = [nm for nm, c in found.items() if toggle_on(c) is None]
        if unknown:
            return "✗", f"켜짐을 못 읽음: {'·'.join(unknown)}"
        if not off:
            return ("✔", f"켬: {'·'.join(turned)}") if turned else ("⏭", "필요한 기능 이미 모두 켜짐")
        nm = off[0]
        if turned.count(nm) >= 2:
            return "✗", f"'{nm}' 를 눌러도 안 켜짐"
        press(found[nm], f"기능 켜기: {nm}")
        turned.append(nm)
        time.sleep(1.5)
    left = [nm for nm in REQUIRED_CAPABILITIES if nm not in turned]
    return "✗", f"{seconds}초 안에 기능 화면을 다 못 봄 — 누른 것: {'·'.join(turned) or '없음'}, 남은 것: {'·'.join(left) or '확인 못 함'}"


# 플러그인 상세 주소 — 계정이 달라도 같음(12-19 179·180 확인). 모르는 커넥터는 플러그인 검색으로 찾음
PLUGIN_DETAIL_URLS = {
    "GitHub": "https://claude.ai/plugins/id/plugin_016cHrqRTP4zWpxPu3GQHxz5",
    "GitLab": "https://claude.ai/plugins/id/a60281a2-2c8a-40ae-bcd9-a9bff910e026%40anthropic-plugin-directory",
    "Google Drive": "https://claude.ai/plugins/id/plugin_01PoHZZkGN1CnSkTGNn7178Z",
    "Google Docs": "https://claude.ai/plugins/id/plugin_01F7zEuKbSuoefSykF28qRRZ",
    "Google Sheets": "https://claude.ai/plugins/id/plugin_014xGHFzSzMLsgS2uFmEjqT3",   # 12-23 샤한
    "Notion": "https://claude.ai/plugins/id/plugin_01E5qTAcHfq3r1UJ8Zxgzjae",
}


DETAIL_SEEN: dict[str, str] = {}   # 검색으로 찾은 상세 화면 주소 — 권한 화면도 이 주소로


def _detail_ready(connector: str):
    def check(_w, ctrls, urls):
        page = " ".join(urls).lower()
        return "plugins/id/" in page and not any(_safe_name(c).strip() in LOADING for c in ctrls) and bool(
            _is_connector_connected_here(ctrls, urls, connector) or _find_connector_add_btn(ctrls, connector)
            or _named_any(ctrls, ("추가", "Add", "연결", "Connect")))
    return check


def _open_plugin_detail(folder: str, connector: str, seconds: int = 20) -> list[tuple]:
    """그 커넥터의 플러그인 상세 화면을 연다 — 아는 주소면 바로, 아니면 claude.ai/plugins 검색 → '<이름> 기본 제공 연동'."""
    import uiautomation as auto
    url = PLUGIN_DETAIL_URLS.get(connector) or DETAIL_SEEN.get(connector)
    if url:
        _goto_url(folder, url, seconds=seconds)
        wait_for(folder, _detail_ready(connector), 8)
        return snapshot(folder)
    _goto_url(folder, "https://claude.ai/plugins", seconds=seconds, exact=True)
    item = None
    box = wait_for(folder, lambda _w, ctrls, _u: _named_any(ctrls, ("검색", "Search"), ("ComboBoxControl", "EditControl")), 8)
    if box:
        _bring_front(windows(folder)[0].NativeWindowHandle)
        box.Click(simulateMove=False)
        time.sleep(0.3)
        auto.SendKeys("{Ctrl}a", waitTime=0.1)
        auto.SendKeys(connector, waitTime=0.2)
        item = wait_for(folder, lambda _w, ctrls, _u: next(
            (c for c in ctrls if c.ControlTypeName == "ListItemControl"
             and (c.Name or "").replace("\xa0", " ").startswith(   # 'Google Sheets Skills - …' 같은 남의 것은 아님
                 (f"{connector} 커넥터 제작", f"{connector} 기본 제공", f"{connector} Connector by", f"{connector} Built-in"))), None), 6)
        if item:
            item.Click(simulateMove=False)
            wait_for(folder, _detail_ready(connector), 8)
    snap = snapshot(folder)
    found = next((u for _, _, urls in snap for u in urls if "claude.ai/plugins/id/" in u), "") if item else ""
    if not found or any(_bare_url(found) == _bare_url(u) for c, u in PLUGIN_DETAIL_URLS.items() if c != connector):
        near = "·".join(_safe_name(c) for _, ctrls, _ in snap for c in ctrls if c.ControlTypeName == "ListItemControl")[:300]
        raise Stop(f"플러그인 검색에서 {connector} 를 못 찾음 — 목록: {near}")   # 남의 [추가]를 누르지 않게 여기서 멈춤
    if found:
        DETAIL_SEEN[connector] = found.split("?")[0].split("#")[0]
        print(f"  {connector} 상세 화면 주소: {DETAIL_SEEN[connector]}", flush=True)
    return snap


GITLAB_BOT_WAIT = 30.0
GITLAB_BOT_WORDS = ("잠시만 기다리십시오", "just a moment", "사람인지 확인", "verify you are human")


def gitlab_bot_screen(text: str) -> bool:
    """GitLab 로그인 앞 봇 확인(Cloudflare) 화면 글인지(ISSUE-169 — 182 기록 제목 '잠시만 기다리십시오…')."""
    low = (text or "").lower()
    return any(w in low for w in GITLAB_BOT_WORDS)


def gitlab_google_button(ctrls):
    """GitLab 로그인 화면의 '구글 구글'(영문 'Google') 단추 — 사용자 이름 칸에 구글 이메일을 넣으면 안 됨(선생님 두 번 실패)."""
    for c in ctrls:
        if c.ControlTypeName != "ButtonControl":
            continue
        nm = _safe_name(c).strip().lower()
        if nm in ("구글 구글", "구글", "google google", "google"):
            return c
    return None


def gitlab_authorize_button(ctrls, urls):
    """gitlab.com/oauth/authorize 에서만 '[검증되지 않은 동적 애플리케이션] 승인 Claude' 같은 승인 단추(취소 제외)."""
    if "gitlab.com/oauth/authorize" not in " ".join(urls or []).lower():
        return None
    for c in ctrls:
        if c.ControlTypeName != "ButtonControl":
            continue
        nm = _safe_name(c)
        low = nm.lower()
        if ("승인" in nm or "authorize" in low) and "취소" not in nm and "cancel" not in low:
            return c
    return None


def _norm_title(text: str) -> str:
    return " ".join((text or "").replace("\xa0", " ").split()).lower()


def _descendants(ctrl, depth: int = 25) -> list:
    """창 컨트롤의 자손(실제 UIA 도 가짜 시험 객체도 GetChildren 으로)."""
    out: list = []
    if depth <= 0:
        return out
    try:
        kids = ctrl.GetChildren()
    except Exception:
        return out
    for k in kids or []:
        out.append(k)
        out.extend(_descendants(k, depth - 1))
    return out


def _window_ctrls(ctrls, title_prefix: str):
    """이름이 title_prefix 로 시작하는(대소문자·\xa0 무시) 대화 창(WindowControl)의 자손만. 창이 없으면 None.
    흔한 단추 이름('추가'·'계속')을 페이지 전체에서 찾지 않기 위함(ui-automation §1-1)."""
    want = _norm_title(title_prefix)
    for c in ctrls:
        if c.ControlTypeName == "WindowControl" and _norm_title(_safe_name(c)).startswith(want):
            return _descendants(c)
    return None


def _exact_button(ctrls, names: tuple[str, ...]):
    want = {n.lower() for n in names}
    for c in ctrls or []:
        if c.ControlTypeName == "ButtonControl" and _safe_name(c).strip().lower() in want:
            return c
    return None


def connector_setup_action(ctrls, connector: str):
    """'<이름> 설정 완료하기' / '커스텀 커넥터 추가' 창에서 다음에 누를 단추 (이름표, 컨트롤) 또는 None.
    182 GitLab 기록: [추가…] → '커스텀 커넥터 추가 2단계 중 1단계' [계속] → '… 2단계 중 2단계' [추가] → '설정 완료하기' [연결]."""
    custom = _window_ctrls(ctrls, "커스텀 커넥터 추가")
    if custom is not None:
        btn = _exact_button(custom, ("계속", "Continue"))
        if btn:
            return "custom_continue", btn
        btn = _exact_button(custom, ("추가", "Add"))
        if btn:
            return "custom_add", btn
        return "custom_unknown", None
    setup = _window_ctrls(ctrls, f"{connector} 설정 완료하기")
    if setup is None:
        return None
    if any(_safe_name(c).strip().startswith(("연결 중", "Connecting")) for c in setup):
        return "connecting", None
    btn = _exact_button(setup, ("연결", "Connect"))
    if btn:
        return "connect", btn
    btn = _exact_button(setup, ("추가…", "추가...", "Add…", "Add..."))
    if btn:
        return "setup_add", btn
    return "setup_unknown", None


def setup_done_button(ctrls, connector: str):
    """'<이름> 설정 완료하기' 창에 '연결됨'이 뜬 뒤의 [완료] 단추. 아직이면 None."""
    win = _window_ctrls(ctrls, f"{connector} 설정 완료하기")
    if not win or not any(_safe_name(c).strip() in ("연결됨", "Connected") for c in win):
        return None
    return _exact_button(win, ("완료", "Done"))


def finish_connector_setup(folder: str, connector: str, seconds: int = 30) -> bool:
    """커넥터 [추가] 뒤 뜨는 설정 창 단계를 끝까지 누른다. 창이 안 뜨면(다른 커넥터) False, [연결]까지 갔으면 True."""
    done: dict[str, float] = {}
    end = time.time() + seconds
    seen_any = False
    while time.time() < end:
        try:
            snap = snapshot(folder)
        except Exception:
            time.sleep(1.0)
            continue
        ctrls = [c for _, cs, _ in snap for c in cs]
        found = connector_setup_action(ctrls, connector)
        if found is None and not seen_any and any(
                h in u for _, _, urls in snap for u in urls for h in ("accounts.google.com", "github.com", "gitlab.com")):
            return False              # 설정 창 없이 바로 로그인 화면으로 넘어감
        if found is None:
            if not seen_any and time.time() > end - seconds + 4:
                return False          # 4초 안에 설정 창이 안 뜸 — 이 커넥터엔 없는 단계
            time.sleep(0.8)
            continue
        seen_any = True
        what, btn = found
        if what == "connecting":
            return True
        if what.endswith("_unknown"):
            win = _window_ctrls(ctrls, "커스텀 커넥터 추가") or _window_ctrls(ctrls, f"{connector} 설정 완료하기") or []
            if time.time() > end - 3:
                near = "·".join(_safe_name(c) for c in win if c.ControlTypeName == "ButtonControl")[:200]
                raise Stop(f"{connector} 설정 창에서 누를 단추를 못 찾음 — 창 안 단추: {near}")
            time.sleep(0.8)
            continue
        if time.time() - done.get(what, 0) >= 4.0:
            done[what] = time.time()
            press(btn, f"{connector} 설정 창 {_safe_name(btn)}")
            if what == "connect":
                time.sleep(1.5)
                return True
        time.sleep(1.0)
    raise Stop(f"{connector} 설정 창 단계가 {seconds}초 안에 안 끝남 — --steps connect 로 다시")


def _same_ctrl(a, b) -> bool:
    """두 UIA 컨트롤이 같은지 — 다시 얻은 객체는 파이썬 객체가 달라 RuntimeId 로 비교."""
    if a is None or b is None:
        return False
    if a is b:
        return True
    try:
        return tuple(a.GetRuntimeId()) == tuple(b.GetRuntimeId())
    except Exception:
        return False


def pick_group_permission_radio(before, after, target: str = "항상 허용"):
    """권한 그룹 단추를 누른 뒤 뜬 메뉴의 target 라디오. 도구 한 줄 라디오(3개)와 섞여도 그룹 메뉴(사용자 지정 포함)를 고른다.
    1순위: '사용자 지정' 과 같은 부모 아래의 target, 2순위: 누르기 전엔 없던 target."""
    def radios(cs):
        return [c for c in cs if c.ControlTypeName == "RadioButtonControl"]
    after_r = radios(after)
    custom = next((c for c in after_r if _safe_name(c).strip() in ("사용자 지정", "Custom")), None)
    if custom is not None:
        try:
            parent = custom.GetParentControl()
        except Exception:
            parent = None
        if parent is not None:
            for c in after_r:
                if _safe_name(c).strip() == target:
                    try:
                        if _same_ctrl(c.GetParentControl(), parent):
                            return c
                    except Exception:
                        pass
    before_ids = {id(c) for c in radios(before)}
    before_keys = set()
    for c in radios(before):
        try:
            before_keys.add(tuple(c.GetRuntimeId()))
        except Exception:
            pass
    for c in after_r:
        if _safe_name(c).strip() != target or id(c) in before_ids:
            continue
        try:
            if tuple(c.GetRuntimeId()) in before_keys:
                continue
        except Exception:
            pass
        return c
    return None


def _permission_current(name: str, group: str) -> str | None:
    prefix = f"{group}: 모든 도구에 대한 권한"
    value = (name or "").strip()
    if prefix.lower() not in value.lower():
        return None
    return value.split(",", 1)[0].strip()


def _click_in_view(ctrl) -> None:
    """화면 밖(스크롤 아래)이면 안으로 끌어온 뒤 누른다 — 도구가 많은 GitLab·Notion 은 둘째 묶음이 y=3000 아래(ISSUE-200)."""
    import uiautomation as auto
    try:
        if ctrl.IsOffscreen:
            ctrl.GetPattern(auto.PatternId.ScrollItemPattern).ScrollIntoView()
            time.sleep(0.4)
    except Exception:
        pass
    if ctrl.IsOffscreen:
        raise Stop(f"'{_safe_name(ctrl)}' 가 화면 밖이라 못 누름")
    ctrl.Click(simulateMove=False)


PERMISSION_WORDS = ": 모든 도구에 대한 권한"


def permission_groups(ctrls) -> dict:
    """권한 화면의 묶음 이름('읽기 전용 도구' 등) → 고르는 컨트롤. 계정에 따라 단추거나 펼침 목록이다(12-23 Edge 애플)."""
    out = {}
    for c in ctrls:
        name = _safe_name(c).strip()
        if c.ControlTypeName in ("ButtonControl", "ComboBoxControl") and name.endswith(PERMISSION_WORDS) and "," in name:
            out.setdefault(name.split(",", 1)[1][:-len(PERMISSION_WORDS)].strip(), c)
    return out


def pick_permission_option(before, after, group: str, target: str = CONNECTOR_PERMISSION_TARGET):
    """묶음을 누른 뒤 뜬 메뉴에서 target — 펼침 목록이면 그 묶음 이름의 목록(List) 안 항목, 아니면 라디오."""
    for c in after:
        if c.ControlTypeName == "ListControl" and _permission_current(_safe_name(c), group) is not None:
            return next((x for x in _descendants(c) if x.ControlTypeName == "ListItemControl"
                         and _safe_name(x).strip() == target), None)
    return pick_group_permission_radio(before, after, target)


def set_connector_permissions(folder: str, connector: str) -> tuple[str, str]:
    """권한 화면의 모든 묶음을 '항상 허용'으로. 다 됐는지는 화면을 다시 읽어 판단한다."""
    url = PLUGIN_DETAIL_URLS.get(connector) or DETAIL_SEEN.get(connector)
    if not url or connector in NO_PERMISSION_SCREEN:
        return "⏭", "권한 화면 없음"
    _goto_url(folder, url + "/permissions", seconds=20)

    def read():
        return [c for _, cs, _ in snapshot(folder) for c in cs]

    if not wait_for(folder, lambda _w, ctrls, _u: permission_groups(ctrls), 10):
        return "✗", "권한 그룹을 찾지 못함: " + "·".join(_safe_name(c) for c in read()
                if c.ControlTypeName in ("ButtonControl", "RadioButtonControl", "ComboBoxControl"))[-240:]
    missed = 0
    for _ in range(8):   # 묶음마다 한 번 + 여유
        ctrls = read()
        todo = [(g, c) for g, c in permission_groups(ctrls).items()
                if _permission_current(_safe_name(c), g) != CONNECTOR_PERMISSION_TARGET]
        if not todo:
            break
        group, ctrl = todo[0]
        _bring_front(windows(folder)[0].NativeWindowHandle)
        _click_in_view(ctrl)
        option = wait_for(folder, lambda _w, after, _u: pick_permission_option(ctrls, after, group), 3)
        if option is None:
            missed += 1
            if missed < 3:   # 화면이 자리 잡는 중이면 누른 자리가 밀린다 — 다시 읽고 다시
                continue
            return "✗", f"{group} 메뉴에서 '{CONNECTOR_PERMISSION_TARGET}' 를 못 고름"
        _click_in_view(option)
        wait_for(folder, lambda _w, after, _u: _permission_current(
            _safe_name(permission_groups(after).get(group)), group) == CONNECTOR_PERMISSION_TARGET, 3)
    left = [g for g, c in permission_groups(read()).items()
            if _permission_current(_safe_name(c), g) != CONNECTOR_PERMISSION_TARGET]
    if left:
        return "✗", f"아직 '{CONNECTOR_PERMISSION_TARGET}' 아님: {'·'.join(left)}"
    print(f"확인 신호 — 커넥터 연결·권한 항상 허용: {connector} (ISSUE-169)")
    return "✔", CONNECTOR_PERMISSION_TARGET


def step_connect(num: str, folder: str, group: str, seconds: int = 20) -> tuple[str, str]:
    """커넥터마다 상세 화면으로 바로 가서 연결 확인 → 안 됐으면 .env 그룹 계정으로 로그인 → 권한 '항상 허용'. 계정이 없으면 👀.
    '설정 → 플러그인' 목록은 안 씀 — 추가만 된 것도 이름이 보여 연결됨으로 잘못 봤고, 주소가 계정 화면으로 넘어감(ISSUE-200)."""
    needed = group_connectors(group)
    if not needed:
        return "⏭", "이 그룹에 연결할 커넥터 없음"
    new, manual, bad = [], [], []
    for conn in needed:
        snap = _open_plugin_detail(folder, conn, seconds=seconds)
        if any(phone_wall(ctrls, urls, PHONE_ONLY) for _, ctrls, urls in snap):
            raise Stop("전화번호·본인 확인 화면 — 사람이 넘겨야 함")
        if not any(_is_connector_connected_here(ctrls, urls, conn) for _, ctrls, urls in snap):
            creds = group_login(group, conn)
            ctrls = [c for _, cs, _ in snap for c in cs]
            # 연결 전 Drive 상세엔 [추가]·[연결]이 함께 있고 [연결]이 맞음(182 기록)
            btn = (_named_any(ctrls, SETUP_LEFT) or _named_any(ctrls, ("연결", "Connect"))
                   or _find_connector_add_btn(ctrls, conn) or _named_any(ctrls, ("추가", "Add")))
            if not creds or not btn:
                manual.append(conn)
                continue
            press(btn, f"{conn} {_safe_name(btn)}")
            time.sleep(0.6)
            try:
                # GitLab: [추가] 뒤 '설정 완료하기' → '커스텀 커넥터 추가' 2단계 → [연결] (182 기록). 그 창이 없는 커넥터는 그냥 지나감
                finish_connector_setup(folder, conn)
                oauth_login_flow(folder, conn, *creds)
            except Stop as exc:
                raise Stop(_redact(str(exc), *creds))
            snap = _open_plugin_detail(folder, conn, seconds=seconds)   # 결과를 새로 열어 다시 확인(기록 9)
            if not any(_is_connector_connected_here(cs, urls, conn) for _, cs, urls in snap):
                raise Stop(f"{conn} 연결 결과가 확인되지 않음 — --steps connect 로 다시")
            new.append(conn)
        mark, why = set_connector_permissions(folder, conn)
        if mark not in ("✔", "⏭"):
            bad.append(f"{conn}: {why}")
    if manual:
        gkey = GROUP_ENV_KEYS.get(group, "<그룹키>")
        return ("👀", f"{'·'.join(manual)} 를 그룹 계정으로 연결해 주세요 — "
                      f".env UTIL_CHROME_PROFILES__LOGIN_{gkey}_EMAIL/PASSWORD 를 넣으면 자동")
    what = f"{'·'.join(new)} 연결 확인" if new else "이미 모든 커넥터 연결됨"
    return ("✗" if bad else "✔"), f"{what} · 권한 {len(needed) - len(bad)}/{len(needed)}" + (f" — {'; '.join(bad)}" if bad else "")


PUSH_FALLBACK_GROUP = "옵시디언"   # 푸시가 안 되는 계정이 갈 곳(선생님 12-23)
PUSH_DENIED = "푸시 권한 없음"
PUSH_ASK_FIRST = "연결된 깃허브 레포지토리 확인해 봐"   # 선생님이 늘 하시는 말 그대로 — 이래야 깃허브 연결을 써 보고 허용 창이 뜬다
PUSH_QUESTION = ("그 레포지토리에 푸시(쓰기)할 수 있어? 명령창뿐 아니라 깃허브 연결로도 되는지 보고, 파일은 바꾸지 마. "
                 "마지막 줄에 '푸시: 됨' 또는 '푸시: 안 됨' 가운데 하나만 적어 줘.")


def push_verdict(text: str) -> bool | None:
    """대화 답에서 푸시가 되는지. 마지막 '푸시: 됨/안 됨' 줄로만 본다 — 없거나 애매하면 None(그룹을 옮기지 않음)."""
    marks = re.findall(r"푸시\s*:\s*[*'‘’\"“”`]*\s*(안\s*됨|됨)", text or "")
    return None if not marks else marks[-1] == "됨"


REPO_ATTACH = "세션에 저장소를 추가"   # 허용 창 제목 일부 — [거부]·[한 번 허용] 뿐이고 '항상 허용'이 없다(12-24 195)
OWN_REPO = "my-skills"


def repo_attach_button(ctrls):
    """대화의 '이 세션에 저장소를 추가' 허용 창이 우리 저장소를 물을 때만 [한 번 허용]. 다른 저장소·다른 요청이면 None."""
    ask = next((i for i, c in enumerate(ctrls) if REPO_ATTACH in (c.Name or "") and c.ControlTypeName in ("GroupControl", "ButtonControl")), None)
    if ask is None:
        return None
    names = [(c.Name or "").strip() for c in ctrls[ask:]]
    if "Repo" not in names:
        return None
    at = names.index("Repo")
    repo = next((t for t in names[at + 1:] if t and t != "Repo"), "")
    return _named_any(ctrls[ask:], ("한 번 허용", "Allow once"), ("ButtonControl",)) if repo == OWN_REPO else None


def _ask_in_chat(cp, folder: str, hwnd: int, text: str, seconds: int) -> tuple[str | None, bool]:
    """대화에 묻고 끝난 답을 돌려준다(못 보냈거나 시간이 넘으면 None). 허용 창이 뜨면 '항상 허용'(저장소 추가는 '한 번 허용'). (답, 허용 창이 떴나)"""
    _bring_front(hwnd)
    end, box = time.time() + 10, None
    while box is None and time.time() < end:
        box = cp.find_input(hwnd)
        if box is None:
            time.sleep(0.3)
    if box is None or not cp.type_and_send(hwnd, box[0], text):
        return None, False
    end, allowed, last = time.time() + seconds, False, None
    while time.time() < end:
        time.sleep(1.0)
        try:
            ctrls = [c for _, cs, _ in snapshot(folder) for c in cs]
            allow = _named_any(ctrls, cp.ALLOW_ALWAYS_NAMES, ("ButtonControl",)) or repo_attach_button(ctrls)
            if allow:
                press(allow, f"대화의 허용 창 — {allow.Name}")
                allowed, last = True, None
                continue
            data = cp.read_messages(hwnd) or {}
        except Exception:   # 답이 쓰이는 중 화면이 바뀜
            continue
        msgs = data.get("messages") or []
        if data.get("streaming") or not msgs or msgs[-1]["who"] != "Claude":   # 맨 끝이 내 질문이면 아직 답 전
            last = None
            continue
        if msgs[-1]["text"] == last:   # 두 번 읽어 같으면 끝난 답
            return last, allowed
        last = msgs[-1]["text"]
    return None, allowed


def step_push(num: str, folder: str, group: str, cfg: dict | None = None, seconds: int = 240) -> tuple[str, str]:
    """그 계정 프로젝트의 새 대화에서 ① 연결된 레포지토리를 확인해 보라 하고 ② 푸시되는지 묻는다(선생님 12-23)."""
    import chrome_profiles as cp   # 매니저의 입력칸 찾기·보내기·메시지 읽기를 그대로 씀
    project_open_or_create(folder, group_prompt_config(group, cfg)[0] or group)
    hwnd = windows(folder)[0].NativeWindowHandle
    allowed = False
    for text in (PUSH_ASK_FIRST, PUSH_QUESTION):
        answer, asked = _ask_in_chat(cp, folder, hwnd, text, seconds)
        allowed = allowed or asked
        if answer is None:
            return "👀", "푸시 되는지 답을 못 받음 — 그 계정 대화창을 봐 주세요"
    verdict = push_verdict(answer)
    if verdict is None:
        return "👀", "푸시 되는지 답이 분명하지 않음 — 그 계정 대화창을 봐 주세요"
    print(f"확인 신호 — 깃허브 푸시 확인: {num} {'됨' if verdict else '안 됨'}"
          f"{' · 허용 창 뜸' if allowed else ''} (ISSUE-200)", flush=True)
    return ("✔", "푸시 됨" + (" · 허용 창 허용" if allowed else "")) if verdict else ("⏭", PUSH_DENIED)


def push_denied(row: dict[str, tuple[str, str]]) -> bool:
    return row.get("push", ("", ""))[1] == PUSH_DENIED


def format_dry_run_table(numbers: list[str], group: str, steps: list[str], cfg: dict | None = None) -> str:
    """--dry-run 단계표를 만든다(모르는 그룹은 연결 칸 없음, 이메일·비밀번호 출력 안 함)."""
    project_name, instructions = group_prompt_config(group, cfg)
    connectors = group_connectors(group)
    ordered_steps = ordered_setup_steps(group, steps)
    show_steps = [s for s in ordered_steps if not (s == "connect" and not connectors)]
    proj_desc = f"{project_name or group} 지침" + (" (비어 있음)" if not instructions else "")
    conn_labels = [f"{c}({'자동' if group_login(group, c) else '👀'})" for c in connectors]
    col_labels = {
        "login": "로그인(login)",
        "settings": "기능(settings)",
        "project": "프로젝트(project)",
        "group": "그룹(group)",
        "connect": "연결(connect)",
        "push": "푸시 확인(push)",
    }
    row_vals = {
        "push": f"대화로 물어봄 · 안 되면 {PUSH_FALLBACK_GROUP}",
        "login": "claude.ai 로그인",
        "settings": "·".join(REQUIRED_CAPABILITIES),
        "project": proj_desc,
        "group": group,
        "connect": ", ".join(conn_labels),
    }
    lines = [f"[미리 보기 --dry-run] 그룹: {group} | 단계: {', '.join(show_steps)}"
             + (f" | 커넥터: {', '.join(conn_labels)}" if conn_labels else "")]
    header = " | ".join(["번호", *(col_labels[s] for s in show_steps)])
    lines.append(header)
    lines.append("-" * len(header))
    for num in numbers:
        lines.append(" | ".join([str(num), *(row_vals[s] for s in show_steps)]))
    return "\n".join(lines)


def format_setup_table(numbers: list[str], group: str, steps: list[str],
                       results: dict[str, dict[str, tuple[str, str]]]) -> str:
    """번호 × 단계 결과(✔ / ✗(이유) / ⏭(이미 됨) / 👀(선생님 손)) 표."""
    lines = [f"[결과 표] 그룹: {group}"]
    lines.append(" | ".join(["번호", *steps]))
    lines.append("-" * 40)
    for num in numbers:
        row = results.get(num, {})
        cells = []
        for s in steps:
            mark, detail = row.get(s, ("-", "건너뜀"))
            if mark == "✔":
                cells.append("✔")
            elif mark in ("✗", "👀", "⏭"):
                cells.append(f"{mark}({detail})" if detail else mark)
            else:
                cells.append(mark)
        lines.append(" | ".join([str(num), *cells]))
    return "\n".join(lines)


GROUP_KEPT = "지침·연결이 안 끝나 그룹은 그대로 둠"


def _mark_failed(row: dict[str, tuple[str, str]], group: str, steps: list[str], reason: str) -> str:
    """멈춘 단계에 ✗ 를 적고 그 이름을 돌려준다. 깃허브에서 연결까지 못 갔으면 그룹 칸도 채운다."""
    failed = next((s for s in steps if s not in row), steps[0])
    row[failed] = ("✗", reason)
    if failed != "group" and "group" in steps and "group" not in row:
        row["group"] = ("⏭", f"{GROUP_KEPT} — {failed} 에서 멈춤: {reason}")
    return failed


def setup_one(num: str, group: str, steps: list[str], cfg: dict | None = None,
              info_path: Path | None = None, profile: str = "") -> dict[str, tuple[str, str]]:
    """번호 하나에 대해 선택한 단계를 차례대로 실행한다(창은 열어 둠)."""
    steps = ordered_setup_steps(group, steps)
    print(f"[{num}] 시작 (그룹: {group})", flush=True)
    row: dict[str, tuple[str, str]] = {}
    email, password = "", ""
    extra_secrets: list[tuple[str, str]] = [
        creds for c in group_connectors(group) if (creds := group_login(group, c))
    ]
    try:
        if profile:   # 번호 없는 계정·Edge — 이미 로그인된 프로필을 그대로 씀(ISSUE-200)
            folder = profile
        else:
            email, password = account(num)
            folder = folder_for(email)
        if not folder:
            raise Stop("이 계정으로 로그인된 Chrome 프로필이 없음 — 먼저 `new_profile.py <번호>` 실행")
        for s in steps:
            began = time.time()
            if s == "login":
                res = step_login(num, folder, email, password)
            elif s == "settings":
                res = step_settings(num, folder)
            elif s == "project":
                res = step_project(num, folder, group, cfg=cfg)
            elif s == "group":
                bad = next((row[k] for k in ("project", "connect", "push") if k in row
                            and (row[k][0] not in ("✔", "⏭") or row[k][1] == PUSH_DENIED)), None)
                if bad:   # 지침·연결이 안 된 채 그룹만 옮기지 않는다(선생님 12-23 "보낼때 그룹만 보내는게 아니라")
                    res = ("⏭", f"{GROUP_KEPT} — {bad[1]}")
                else:
                    res = step_group(num, folder, email, group, cfg=cfg, info_path=info_path)
            elif s == "connect":
                res = step_connect(num, folder, group)
            elif s == "push":
                if row.get("connect", ("✔",))[0] not in ("✔", "⏭"):
                    res = ("👀", "깃허브 연결이 안 끝나 푸시를 확인 못 함")
                else:
                    res = step_push(num, folder, group, cfg=cfg)
            else:
                res = ("✗", f"알 수 없는 단계: {s}")
            row[s] = (
                _redact(res[0], email, password, extra_secrets),
                _redact(res[1], email, password, extra_secrets),
            )
            print(f"[{num}] {s}: {row[s][0]} {row[s][1]} ({time.time() - began:.0f}초)", flush=True)
    except Stop as exc:
        reason = _redact(str(exc), email, password, extra_secrets)
        failed_step = _mark_failed(row, group, steps, reason)
        print(f"[{num}] 멈춤({failed_step}): {reason}", flush=True)
    except Exception as exc:
        reason = _redact(f"{type(exc).__name__}: {exc}", email, password, extra_secrets)
        failed_step = _mark_failed(row, group, steps, reason)
        print(f"[{num}] 오류({failed_step}): {reason}", flush=True)
    return row


def setup_or_fallback(num: str, group: str, steps: list[str], **kw) -> dict[str, tuple[str, str]]:
    """깃허브인데 푸시 권한이 없다고 확인되면 옵시디언 지침·연결·그룹으로 이어서(선생님 12-23). 답이 애매하면 안 옮김."""
    row = setup_one(num, group, steps, **kw)
    if group == "깃허브" and "group" in steps and push_denied(row):
        print(f"[{num}] {PUSH_DENIED} → {PUSH_FALLBACK_GROUP} 으로 설정", flush=True)
        row.update(setup_one(num, PUSH_FALLBACK_GROUP, ["project", "connect", "group"], **kw))
    return row


def main_setup(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="new_profile.py setup",
                                 description="이미 만든 Chrome 프로필에 claude.ai 로그인·프로젝트 지침·그룹·커넥터 설정")
    ap.add_argument("numbers", nargs="*", help="google.env 별칭 '학생<번호>'의 번호(예: 180 181)")
    ap.add_argument("--profile", action="append", default=[],
                    help="번호 없는 계정: 매니저 키나 표시 이름(예: 'Profile 5', 'edge:Profile 1'). 여러 번 씀")
    ap.add_argument("--name", default="", help="--profile 하나의 작업자 이름 — 지침 첫 줄 [claude-web-<이름>]")
    ap.add_argument("--group", required=True, help="매니저 그룹 이름(예: 홈페이지, 투자, 깃허브, 옵시디언)")
    ap.add_argument("--dry-run", action="store_true", help="실행 없이 단계표만 출력")
    ap.add_argument("--steps", default=",".join(SETUP_STEPS), help="돌릴 단계(쉼표 구분: login,settings,project,connect,group)")
    args = ap.parse_args(argv)
    try:
        steps = parse_steps(args.steps)
    except ValueError as exc:
        ap.error(str(exc))
    if not args.numbers and not args.profile:
        ap.error("번호나 --profile 을 주세요")
    if args.name and len(args.profile) != 1:
        ap.error("--name 은 --profile 하나와 함께 씁니다")
    targets = {num: "" for num in args.numbers}
    try:
        for text in args.profile:
            key, shown = find_profile(text)
            targets[args.name or re.sub(r"\s+", "", shown)] = key
    except Stop as exc:
        ap.error(str(exc))
    names = list(targets)
    if args.dry_run:
        print(format_dry_run_table(names, args.group, steps), flush=True)
        return 0
    if any(s in steps for s in ("login", "project", "connect")):
        _ensure_uia()
        print("※ 주의: 창을 하나씩 앞으로 가져오며 조작합니다. 선생님이 PC 를 안 쓰실 때만 돌리세요.", flush=True)
    steps = ordered_setup_steps(args.group, steps)
    results = {num: setup_or_fallback(num, args.group, steps, **({"profile": key} if key else {}))
               for num, key in targets.items()}
    print("\n" + format_setup_table(names, args.group, steps, results), flush=True)
    has_fail = any(mark == "✗" for row in results.values() for mark, _ in row.values())
    return 1 if has_fail else 0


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
    argv_list = sys.argv[1:] if argv is None else list(argv)
    if argv_list and argv_list[0] == "setup":
        return main_setup(argv_list[1:])
    ap = argparse.ArgumentParser(description="번호로 크롬 프로필 만들기(로그인·계정 사진·안티그래비티 등록). 첫 설정은 `setup` 참고")
    ap.add_argument("numbers", nargs="*", help="google.env 별칭 '학생<번호>'의 번호(예: 177 178)")
    ap.add_argument("--folder", action="append", default=[], help="이미 있는 프로필 폴더(예: 'Profile 23')에 시작 페이지만 — 여러 번 씀")
    ap.add_argument("--photo-dir", help="번호 그림 폴더(<번호>.png). 기본: .env UTIL_CHROME_PROFILES__PHOTO_DIR → 다운로드\\profile_numbers")
    ap.add_argument("--skip-photo", action="store_true")
    ap.add_argument("--skip-agy", action="store_true")
    ap.add_argument("--keep-starter", action="store_true", help="시작용 프로필을 지우지 않고 다음에 다시 씀")
    ap.add_argument("--startup-url", default="https://claude.ai/new", help="Chrome 시작 페이지(기본 claude.ai/new, 여러 개면 쉼표)")
    ap.add_argument("--skip-startup", action="store_true")
    ap.add_argument("--startup-only", action="store_true", help="이미 있는 프로필에 시작 페이지만 넣음")
    args = ap.parse_args(argv_list)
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
