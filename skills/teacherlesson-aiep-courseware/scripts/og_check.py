"""링크 미리보기처럼 HTML 을 받아 og 태그를 읽고 그림을 받아 본다. 사용: og_check.py <기준주소> <페이지=그림> ..."""
import sys, urllib.request, urllib.parse, struct
from html.parser import HTMLParser
class P(HTMLParser):
    def __init__(s): super().__init__(); s.m = {}; s.t = None; s.in_t = False
    def handle_starttag(s, tag, a):
        a = dict(a)
        if tag == "meta" and "property" in a: s.m[a["property"]] = a.get("content")
        if tag == "title": s.in_t = True
    def handle_data(s, d):
        if s.in_t: s.t = (s.t or "") + d
    def handle_endtag(s, tag):
        if tag == "title": s.in_t = False
base = sys.argv[1].rstrip("/"); ok = 0; args = sys.argv[2:]
for a in args:
    page, slug = a.split("=")
    h = urllib.request.urlopen(base + "/" + urllib.parse.quote(page)).read().decode("utf-8")
    p = P(); p.feed(h)
    img = p.m.get("og:image", "")
    local = base + "/og/" + slug + ".jpg"
    r = urllib.request.urlopen(local); data = r.read()
    w = h2 = None
    i = 2
    while i < len(data):  # JPEG SOF 에서 크기 읽기
        if data[i] != 0xFF: break
        mk = data[i+1]; ln = struct.unpack(">H", data[i+2:i+4])[0]
        if mk in (0xC0, 0xC2): h2, w = struct.unpack(">HH", data[i+5:i+9]); break
        i += 2 + ln
    good = img.endswith("/og/" + slug + ".jpg") and p.m.get("og:title") == p.t.strip() and r.headers.get_content_type() == "image/jpeg" and (w, h2) == (1200, 630)
    print("OK  " if good else "FAIL", page, "|", p.m.get("og:title"), "|", img, "|", w, h2, len(data)//1024, "KB")
    ok += good
print(f"통과 {ok}/{len(args)}"); sys.exit(0 if ok == len(args) else 1)
