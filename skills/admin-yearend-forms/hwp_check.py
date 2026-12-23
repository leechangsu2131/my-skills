# -*- coding: utf-8 -*-
"""hwpx 를 한글로 숨겨 열어 실제 쪽수를 재고 PDF·쪽 그림을 만든다. 원본은 바꾸지 않는다.

    python hwp_check.py <파일.hwpx> [결과폴더]   → 쪽수, <이름>.pdf, <이름>_쪽.png, 남은 【 】 목록

결과폴더 기본은 data_dir()/hwp_check. 한글 자동화 보안 모듈(FilePathCheckerModule)이 레지스트리에
없으면 '접근 허용' 창이 뜨므로 시작하지 않는다(util-school-print ISSUES 참고).
"""
from __future__ import annotations

import pathlib
import re
import shutil
import sys
import tempfile
import winreg
import zipfile

_HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(next(p / "_shared" for p in _HERE.parents if (p / "_shared" / "skill_env.py").is_file())))
from skill_env import data_dir  # noqa: E402

MODULE = "FilePathCheckerModule"


def left_marks(path: pathlib.Path) -> list[str]:
    """본문에 남은 【 】 — 내기 전에 0 개여야 한다."""
    with zipfile.ZipFile(path) as z:
        xml = "".join(z.read(n).decode("utf-8") for n in z.namelist() if re.search(r"section\d+\.xml$", n))
    return re.findall(r"【[^】]*】", re.sub(r"<[^>]+>", "", xml))


def module_ready() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HNC\HwpAutomation\Modules") as k:
            return pathlib.Path(winreg.QueryValueEx(k, MODULE)[0]).is_file()
    except OSError:
        return False


def to_pdf(src: pathlib.Path, pdf: pathlib.Path) -> int:
    import win32com.client
    hwp = win32com.client.DispatchEx("HWPFrame.HwpObject")
    try:
        hwp.RegisterModule("FilePathCheckDLL", MODULE)
        if not hwp.Open(str(src), "HWPX", "forceopen:true"):
            raise RuntimeError("한글이 파일을 열지 못함")
        pages = hwp.PageCount
        hwp.SaveAs(str(pdf), "PDF", "")
        return pages
    finally:
        hwp.Clear(1)
        hwp.Quit()


def sheet(pdf: pathlib.Path, png: pathlib.Path, dpi: int = 95) -> None:
    import fitz
    from PIL import Image
    ims = []
    with fitz.open(pdf) as d:
        for p in d:
            x = p.get_pixmap(dpi=dpi)
            ims.append(Image.frombytes("RGB", (x.width, x.height), x.samples))
    w, h = max(i.width for i in ims) + 8, max(i.height for i in ims) + 8
    out = Image.new("RGB", (w * min(3, len(ims)), h * ((len(ims) + 2) // 3)), "gray")
    for k, im in enumerate(ims):
        out.paste(im, (k % 3 * w, k // 3 * h))
    out.save(png)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv:
        print(__doc__)
        return 2
    src = pathlib.Path(argv[0]).resolve()
    out = pathlib.Path(argv[1]).resolve() if len(argv) > 1 else data_dir() / "hwp_check"
    marks = left_marks(src)
    print(f"남은 【 】 {len(marks)}개", *marks, sep="\n  ")
    if not module_ready():
        print("한글 보안 모듈이 등록돼 있지 않아 쪽수는 재지 않음")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    pdf = out / f"{src.stem}.pdf"
    with tempfile.TemporaryDirectory() as tmp:
        copy = pathlib.Path(tmp) / "doc.hwpx"
        shutil.copyfile(src, copy)
        print("쪽수", to_pdf(copy, pdf))
    sheet(pdf, out / f"{src.stem}_쪽.png")
    print("결과", out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
