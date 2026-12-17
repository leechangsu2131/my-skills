"""홈페이지 페이지 <title> 바로 뒤에 og 태그를 넣는다. 사용: add_og.py <페이지=그림이름> ..."""
import re, sys, html
from pathlib import Path
BASE = "https://homepage-one-khaki-31.vercel.app"
for arg in sys.argv[1:]:
    page, slug = arg.split("=")
    p = Path(page); s = p.read_text(encoding="utf-8")
    assert 'property="og:image"' not in s, f"{page}: 이미 있음"
    assert Path(f"og/{slug}.jpg").is_file(), f"og/{slug}.jpg 없음"
    m = re.findall(r"<title>(.*?)</title>", s, re.S)
    assert len(m) == 1, f"{page}: title {len(m)}개"
    title = html.unescape(m[0].strip())
    t = html.escape(title, quote=True)
    tags = (f'\n<meta property="og:type" content="website">'
            f'\n<meta property="og:title" content="{t}">'
            f'\n<meta property="og:image" content="{BASE}/og/{slug}.jpg">'
            f'\n<meta property="og:image:width" content="1200">'
            f'\n<meta property="og:image:height" content="630">'
            f'\n<meta name="twitter:card" content="summary_large_image">')
    end = s.index("</title>") + len("</title>")
    s = s[:end] + tags + s[end:]
    p.write_text(s, encoding="utf-8", newline="")
    print(f"{page}: {title} -> og/{slug}.jpg")
