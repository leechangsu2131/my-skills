from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
FEATURE_METHOD = "sift-homography-grid-v5"
FEATURE_VERSION = 5
MIN_MATCHES = 15
MIN_WIN_RATIO = 1.5
MIN_COVERAGE_CELLS = 5
sys.path.insert(0, str(ROOT.parent / "_shared"))
import skill_env


def norm_title(value: str) -> str:
    value = re.sub(r"^그림책\s+", "", str(value).strip())
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())


def title_display(value: str) -> str:
    return re.sub(r"^그림책 ", "", str(value).strip())


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def audio_dirs():
    raw = skill_env.env_values("personal-knowledge-inbox").get("AUDIO_DIR", "")
    return [Path(x.strip().strip('"')) for x in raw.split(";") if x.strip()]


def library_cards():
    values = skill_env.env_values("picture-book-library")
    library = Path(values["LIBRARY_DIR"]) if values.get("LIBRARY_DIR") else Path.home() / "OneDrive - gyo6.net" / "8. 그림책과 서재"
    value = skill_env.env_values("personal-obsidansystem-main").get("VAULT")
    vault = Path(value) if value else skill_env.documents_dir() / "GitHub" / "leechangsu"
    if not vault.is_dir():
        try:
            config = json.loads((Path(os.environ.get("APPDATA", "")) / "obsidian" / "obsidian.json").read_text(encoding="utf-8"))
            options = sorted(config.get("vaults", {}).values(), key=lambda v: (not v.get("open"), -v.get("ts", 0)))
            vault = next((Path(v["path"]) for v in options if v.get("path") and (Path(v["path"]) / "40_자료" / "그림책").is_dir()), vault)
        except (OSError, ValueError, KeyError):
            pass
    cards = []
    folder = vault / "40_자료" / "그림책"
    if folder.is_dir():
        for path in sorted(folder.glob("*.md")):
            try:
                text = path.read_text(encoding="utf-8-sig")
            except OSError:
                continue
            match = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
            if not match:
                continue
            meta = {}
            for line in match.group(1).splitlines():
                if ":" in line and not line.lstrip().startswith("#"):
                    key, raw = line.split(":", 1)
                    meta[key.strip()] = raw.strip().strip("\"'")
            if meta.get("type") == "자료카드":
                cards.append({"title": title_display(meta.get("title") or path.stem), "cover": meta.get("cover", "")})
    return cards, library


def books_data():
    data = skill_env.data_dir("personal-storybook-reader")
    override = read_json(data / "books_override.json", {"exclude": [], "include": []})
    included = {norm_title(t) for t in override.get("include", [])}
    books, excluded, missing = {}, [], []
    for folder in audio_dirs():
        if not folder.is_dir():
            missing.append(str(folder))
            continue
        for path in folder.iterdir():
            if not path.is_file() or path.suffix.lower() not in {".m4a", ".mp3", ".wav", ".aac", ".mp4"}:
                continue
            title = title_display(path.stem)
            reason = None
            size = path.stat().st_size
            if not re.match(r"^그림책 ", path.stem) and norm_title(title) not in included:
                if re.match(r"^음성\s*\d", title): reason = "음성 + 숫자 녹음"
                elif path.stem.casefold().startswith(("통화 녹음", "통화녹음")): reason = "통화 녹음"
                elif re.fullmatch(r"\d+", title): reason = "숫자뿐인 이름"
                elif size > 30 * 1024 * 1024: reason = f"30 MB 초과 ({size / 1048576:.1f} MB)"
            if reason:
                excluded.append({"title": title, "path": str(path), "reason": reason})
                continue
            key = norm_title(title)
            rec = {"path": str(path), "mtime": path.stat().st_mtime, "size": size}
            row = books.setdefault(key, {"title": title, "recordings": [], "audio": None, "covers": []})
            row["recordings"].append(rec)
            if row["audio"] is None or rec["mtime"] > row["audio"]["mtime"]:
                row["audio"] = rec
    cards, library = library_cards()
    for card in cards:
        row = books.setdefault(norm_title(card["title"]), {"title": card["title"], "recordings": [], "audio": None, "covers": []})
        cover = card["cover"]
        if cover:
            path = library / Path(cover.replace("/", os.sep))
            if path.is_file(): row["covers"].append(str(path))
    for reg in read_json(data / "registered.json", []):
        row = books.setdefault(norm_title(reg["title"]), {"title": reg["title"], "recordings": [], "audio": None, "covers": []})
        if Path(reg["path"]).is_file(): row["covers"].append(reg["path"])
    for title in override.get("include", []):
        books.setdefault(norm_title(title), {"title": title_display(title), "recordings": [], "audio": None, "covers": []})
    for title in override.get("exclude", []):
        key = norm_title(title)
        if key in books:
            excluded.append({"title": books[key]["title"], "path": "books_override.json", "reason": "사람이 제외함"})
            del books[key]
    result = sorted(books.values(), key=lambda b: norm_title(b["title"]))
    for book in result:
        book["recordings"].sort(key=lambda r: r["mtime"], reverse=True)
        book["covers"] = sorted(set(book["covers"]))
    return result, excluded, missing


def load_image(path):
    try:
        with Image.open(path) as image:
            rgb = np.array(ImageOps.exif_transpose(image).convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception as exc:
        raise ValueError(f"사진을 읽을 수 없습니다: {path} ({exc})") from exc


def feature_size(image):
    """특징점을 뽑을 때 쓰는 크기 [너비, 높이]. 일치점 좌표와 같은 자로 재야 하므로 원본 크기 대신 이것을 적어 둔다."""
    h, w = image.shape[:2]
    scale = min(1, 1000 / max(h, w))
    return [round(w * scale), round(h * scale)]


def features(image, nfeatures=600):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    size = feature_size(gray)
    if size != [gray.shape[1], gray.shape[0]]:
        gray = cv2.resize(gray, size)
    return cv2.SIFT_create(nfeatures=nfeatures, contrastThreshold=.02).detectAndCompute(gray, None)


def color_signature(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [12, 4], [0, 180, 0, 256])
    return cv2.normalize(hist, hist).reshape(-1)


def build_index(force=False):
    data = skill_env.data_dir("personal-storybook-reader")
    folder = data / "index"
    folder.mkdir(parents=True, exist_ok=True)
    books, _, _ = books_data()
    wanted = [(book["title"], cover) for book in books for cover in book["covers"]]
    manifest = read_json(folder / "manifest.json", {})
    old = manifest.get("entries", []) if manifest.get("method") == FEATURE_METHOD and manifest.get("version") == FEATURE_VERSION else []
    old_by_path = {x["path"]: x for x in old}
    entries = []
    for title, path in wanted:
        try:
            stat = Path(path).stat()
            stamp = f"{stat.st_size}:{stat.st_mtime_ns}"
        except OSError:
            continue
        prev = old_by_path.get(path, {})
        if not force and prev.get("stamp") == stamp and prev.get("hist") is not None and (folder / prev.get("file", "missing")).is_file():
            entries.append({**prev, "title": title})
            continue
        try:
            image = load_image(path)
        except ValueError as exc:
            print(f"표지 건너뜀: {path} ({exc})", file=sys.stderr)
            continue
        signature = color_signature(image).tolist()
        keypoints, desc = features(image)
        if desc is None or len(keypoints) < 8:
            continue
        name = hashlib.sha1(path.encode("utf-8")).hexdigest() + ".npz"
        np.savez_compressed(folder / name, desc=desc, xy=np.float32([k.pt for k in keypoints]))
        entries.append({"title": title, "path": path, "stamp": stamp, "file": name, "hist": signature, "size": feature_size(image)})
    live = {x["file"] for x in entries}
    for path in folder.glob("*.npz"):
        if path.name not in live: path.unlink(missing_ok=True)
    (folder / "manifest.json").write_text(json.dumps({"method": FEATURE_METHOD, "version": FEATURE_VERSION, "entries": entries}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"method": FEATURE_METHOD, "version": FEATURE_VERSION, "entries": entries, "dir": str(folder)}


def identify_image(image, index):
    start = time.perf_counter()
    query = cv2.resize(image, None, fx=.7, fy=.7, interpolation=cv2.INTER_AREA) if max(image.shape[:2]) > 1000 else image
    kp, desc = features(query, 1200)
    by_title = {}
    all_entries = index.get("entries", [])
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    for entry in all_entries:
        try:
            target, xy = entry.get("desc"), entry.get("xy")
            if target is None or xy is None:
                with np.load(Path(index["dir"]) / entry["file"]) as saved:
                    target, xy = saved["desc"].copy(), saved["xy"].copy()
        except (OSError, KeyError, ValueError):
            continue
        if desc is None or len(desc) < 8: continue
        pairs = matcher.knnMatch(target, desc, k=2)
        good = [a for a, b in pairs if a.distance < .75 * b.distance]
        score, inliers, coverage, spread_y, spread_x = 0, 0, 0, 0, 0
        if len(good) >= 6:
            src = np.float32([xy[m.queryIdx] for m in good]).reshape(-1, 1, 2)
            dst = np.float32([kp[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
            H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
            if mask is not None and H is not None:
                inliers = int(mask.sum())
                iw, ih = entry.get("size", [int(np.max(xy[:,0]))+1, int(np.max(xy[:,1]))+1])
                q = cv2.perspectiveTransform(np.float32([[[0,0],[iw,0],[iw,ih],[0,ih]]]), H)[0]
                if cv2.isContourConvex(q) and abs(cv2.contourArea(q)) > 8000 and np.linalg.det(H[:2,:2]) > 0:
                    points = src[mask.ravel().astype(bool)].reshape(-1, 2)
                    cells = {(min(3, max(0, int(x / max(1, iw) * 4))), min(3, max(0, int(y / max(1, ih) * 4)))) for x, y in points}
                    coverage = len(cells)
                    rows={cell[1] for cell in cells}
                    spread_y=float(np.ptp(points[:,1])) if len(points)>1 else 0
                    spread_x=float(np.ptp(points[:,0])) if len(points)>1 else 0
                    score = inliers
        key = norm_title(entry["title"])
        if key not in by_title or score > by_title[key]["score"]:
            by_title[key] = {"title": entry["title"], "score": score, "inliers": inliers, "coverage": coverage, "spread_y": spread_y, "spread_x": spread_x, "size": entry.get("size", [1,1])}
    candidates = sorted(by_title.values(), key=lambda x: x["score"], reverse=True)[:3]
    ratio = candidates[0]["score"] / max(1, candidates[1]["score"] if len(candidates) > 1 else 0) if candidates else 0
    return {"match": candidates[0] if candidates else None, "candidates": candidates, "margin": ratio, "elapsed_ms": (time.perf_counter() - start) * 1000}


def decide(result, threshold=MIN_MATCHES, margin=MIN_WIN_RATIO):
    top = result.get("match")
    second = result["candidates"][1]["score"] if len(result["candidates"]) > 1 else 0
    w,h=top.get("size",[1,1]) if top else (1,1)
    spatial=top and top.get("coverage",0)>=MIN_COVERAGE_CELLS and top.get("spread_y",0)>=h*.25 and top.get("spread_x",0)>=w*.20
    if not top or top["score"] < threshold or not spatial or top["score"] / max(1, second) < margin: return None
    return top["title"]


_INDEX_CACHE = {}


def load_index():
    built = build_index()
    cache_key = (built["dir"], tuple((e["path"], e["stamp"], e["file"]) for e in built["entries"]))
    if cache_key not in _INDEX_CACHE:
        loaded = []
        for entry in built["entries"]:
            with np.load(Path(built["dir"]) / entry["file"]) as saved:
                loaded.append({**entry, "desc": saved["desc"].copy(), "xy": saved["xy"].copy()})
        _INDEX_CACHE.clear()
        _INDEX_CACHE[cache_key] = {**built, "entries": loaded}
    return _INDEX_CACHE[cache_key]


def registered():
    return read_json(skill_env.data_dir("personal-storybook-reader") / "registered.json", [])


def register_cover(source, title, new=False):
    books, _, _ = books_data()
    key = norm_title(title)
    if not new and key not in {norm_title(b["title"]) for b in books}:
        return False, [t for _, t in sorted(((SequenceMatcher(None, key, norm_title(b["title"])).ratio(), b["title"]) for b in books), reverse=True)[:3]]
    image = load_image(source)
    kp, desc = features(image)
    if desc is None or len(kp) < 8: raise ValueError("표지에 구별할 그림이나 글자가 너무 적습니다.")
    data = skill_env.data_dir("personal-storybook-reader")
    destdir = data / "covers"
    destdir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(Path(source).read_bytes()).hexdigest()[:16]
    suffix = Path(source).suffix.lower() or ".jpg"
    dest = destdir / (digest + suffix)
    rows = registered()
    # 같은 사진이 두 제목에 있으면 둘 다 '모름'이 된다 — 제목을 고쳐 적은 것으로 보고 새 제목으로 옮긴다.
    moved = [row for row in rows if Path(row["path"]).resolve() == dest.resolve() and norm_title(row["title"]) != key]
    if moved:
        print("같은 사진을 옮김: " + ", ".join(row["title"] for row in moved) + f" → {title_display(title)}")
        rows = [row for row in rows if row not in moved]
    if not dest.exists(): shutil.copy2(source, dest)
    row = {"title": title_display(title), "path": str(dest)}
    if row not in rows: rows.append(row)
    (data / "registered.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    build_index()
    return True, []


def remove_title(title):
    data = skill_env.data_dir("personal-storybook-reader")
    rows = registered()
    removed = [x for x in rows if norm_title(x["title"]) == norm_title(title)]
    (data / "registered.json").write_text(json.dumps([x for x in rows if x not in removed], ensure_ascii=False, indent=2), encoding="utf-8")
    for row in removed:
        path = Path(row["path"])
        still_used = any(Path(other["path"]).resolve() == path.resolve() for other in rows if other not in removed)
        if path.parent.resolve() == (data / "covers").resolve() and not still_used: path.unlink(missing_ok=True)
    build_index()
    return len(removed)


def command_books(args):
    books, excluded, missing = books_data()
    if args.json:
        print(json.dumps({"books": books, "excluded": excluded, "missing_audio_dirs": missing}, ensure_ascii=False))
        return
    for b in books:
        print(f"{b['title']} | 녹음 {'있음' if b['audio'] else '없음'} | 표지 {'있음' if b['covers'] else '없음'}")
        for rec in b["recordings"][1:]: print(f"  이전 녹음: {rec['path']}")
    for row in excluded: print(f"제외: {row['title']} — {row['reason']} ({row['path']})")
    for path in missing: print(f"없음: 녹음 폴더를 찾지 못함 — {path}")
    print(f"요약: 책 {len(books)}권, 녹음 있음 {sum(bool(b['audio']) for b in books)}권, 표지 있음 {sum(bool(b['covers']) for b in books)}권, 제외 녹음 {len(excluded)}개")


def command_register(args):
    if args.list:
        for row in registered(): print(f"{row['title']} | {row['path']}")
        print(f"등록 표지 {len(registered())}장")
    elif args.remove:
        print(f"삭제한 등록 표지 {remove_title(args.remove)}장")
    else:
        ok, suggestions = register_cover(args.photo, args.title, args.new)
        if not ok: print("책 목록에 제목이 없습니다. 비슷한 제목: " + (", ".join(suggestions) or "없음") + " — 새 책이면 --new 사용")
        else: print(f"표지 등록 완료: {title_display(args.title)}")
        if not ok: return 2
    return 0


def command_check(args):
    index = load_index()
    found = cover_pairs(index)
    for n, first, second in sorted(found, reverse=True):
        print(f"{first} ↔ {second} | 일치점 {n}")
    if not found: print("같은 표지로 의심되는 짝이 없습니다.")
    return 0


def cover_pairs(index):
    entries = index["entries"]
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    found = []
    for i, left in enumerate(entries):
        for right in entries[i + 1:]:
            if norm_title(left["title"]) == norm_title(right["title"]):
                continue
            if left["desc"] is None or right["desc"] is None or min(len(left["desc"]), len(right["desc"])) < 4:
                continue
            pairs = matcher.knnMatch(left["desc"], right["desc"], k=2)
            good = [a for a, b in pairs if a.distance < .75 * b.distance]
            n = 0
            if len(good) >= MIN_MATCHES:
                a = np.float32([left["xy"][m.queryIdx] for m in good]).reshape(-1,1,2)
                b = np.float32([right["xy"][m.trainIdx] for m in good]).reshape(-1,1,2)
                H, mask = cv2.findHomography(a, b, cv2.RANSAC, 4.)
                if mask is not None and H is not None:
                    n = int(mask.sum())
                    points = a[mask.ravel().astype(bool)].reshape(-1,2)
                    lw,lh=left.get("size",[1,1]); rw,rh=right.get("size",[1,1])
                    cells_left={(min(3,int(x/max(1,lw)*4)),min(3,int(y/max(1,lh)*4))) for x,y in points}
                    points2=b[mask.ravel().astype(bool)].reshape(-1,2)
                    cells_right={(min(3,int(x/max(1,rw)*4)),min(3,int(y/max(1,rh)*4))) for x,y in points2}
                    if min(len(cells_left),len(cells_right))<MIN_COVERAGE_CELLS: n=0
            if n >= 50:
                found.append((n, left["title"], right["title"]))
    return found


def command_identify(args):
    index = load_index()
    result = identify_image(load_image(args.photo), index)
    title = decide(result)
    books, _, _ = books_data()
    book = next((b for b in books if title and norm_title(b["title"]) == norm_title(title)), None)
    output = {"status": "match" if title else "unknown", "title": title, "score": result["match"]["score"] if result["match"] else 0, "margin": result["margin"], "elapsed_ms": result["elapsed_ms"], "audio_path": book["audio"]["path"] if book and book["audio"] else None, "candidates": result["candidates"]}
    if args.json: print(json.dumps(output, ensure_ascii=False))
    else:
        print("찾음: " + title if title else "모름")
        print(f"점수 {output['score']:.3f}, 1·2등 차이 {output['margin']:.3f}, 걸린 시간 {output['elapsed_ms']:.1f} ms")
        if output["audio_path"]: print(f"녹음: {output['audio_path']}")
        if not title: print("후보: " + (", ".join(c["title"] for c in output["candidates"]) or "없음"))


def command_evaluate(args):
    cv2.setNumThreads(1)
    index = load_index()
    covers = [(e, load_image(e["path"])) for e in index["entries"]]
    if args.limit:
        covers = covers[:args.limit]
    if not covers:
        print("평가할 표지가 없습니다.")
        return

    def synthetic(image, rng):
        h, w = image.shape[:2]
        W,H=900,1200
        bg=cv2.GaussianBlur(cv2.resize(rng.integers(30,225,(60,45,3),dtype=np.uint8),(W,H)),(9,9),0)
        scale=min(W*.68/w,H*.68/h)*rng.uniform(.75,1.05)
        angle=np.deg2rad(rng.uniform(-25,25)); rot=np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
        q=np.float32([[-w,-h],[w,-h],[w,h],[-w,h]])*scale/2
        q=q*(1+rng.uniform(-.12,.12,(4,1))); q=(q@rot.T+[W/2+rng.uniform(-50,50),H/2+rng.uniform(-50,50)]).astype(np.float32)
        source=np.float32([[0,0],[w,0],[w,h],[0,h]])
        masked=image.copy()
        if rng.random()<.6:
            ow,oh=int(w*.39),int(h*.39); x=int(rng.integers(0,max(1,w-ow))); y=int(rng.choice([0,h-oh])); masked[y:y+oh,x:x+ow]=(120,160,210)
        transform=cv2.getPerspectiveTransform(source,q)
        card=cv2.warpPerspective(masked,transform,(W,H),flags=cv2.INTER_CUBIC)
        m=cv2.warpPerspective(np.full((h,w),255,np.uint8),transform,(W,H)); bg[m>127]=card[m>127]
        bg=np.clip(bg*rng.uniform(.65,1.25)*rng.uniform(.93,1.07,3)+rng.uniform(-15,15),0,255).astype(np.uint8)
        bg=cv2.GaussianBlur(bg,(0,0),rng.uniform(.4,1.6))
        return cv2.imdecode(cv2.imencode('.jpg',bg,[1,int(rng.integers(45,90))])[1],1)

    class Dummy: pass
    rng=np.random.default_rng(args.seed)
    order=rng.permutation(len(covers))
    known_jobs=[]; unknown_jobs=[]
    known_n=min(80,len(order)); unknown_n=min(60,max(0,len(order)-known_n))
    for n,i in enumerate(order[:known_n]):
        entry,image=covers[int(i)]
        shot=synthetic(image,np.random.default_rng([args.seed,n]))
        known_jobs.append((entry["title"],shot,None))
    for n,i in enumerate(order[known_n:known_n+unknown_n]):
        entry,image=covers[int(i)]
        shot=synthetic(image,np.random.default_rng([args.seed+1,n]))
        unknown_jobs.append((entry["title"],shot,norm_title(entry["title"])))
    jobs=known_jobs+unknown_jobs
    global _EVALUATE_INDEX
    _EVALUATE_INDEX=index
    with ProcessPoolExecutor(max_workers=min(6,os.cpu_count() or 1),initializer=_worker_init,initargs=(index,)) as pool:
        results=list(pool.map(_evaluate_one,jobs,chunksize=2))
    known_results=results[:len(known_jobs)]; unknown_results=results[len(known_jobs):]
    hit=wrong=unknown_ok=0; errors=[]
    for (expected,_,_),result in zip(known_jobs,known_results):
        got=decide(result)
        if got is None: continue
        if norm_title(got)==norm_title(expected): hit+=1
        else: wrong+=1; errors.append(f"{expected} → {got} ({result['match']['score']}, 비율 {result['margin']:.2f})")
    duplicates=cover_pairs(index)
    duplicate_count=0
    for (_,_,held),result in zip(unknown_jobs,unknown_results):
        got=decide(result)
        if got is None: unknown_ok+=1
        else:
            pair=next((p for p in duplicates if held in {norm_title(p[1]),norm_title(p[2])} and norm_title(got) in {norm_title(p[1]),norm_title(p[2])}),None)
            if pair:
                duplicate_count+=1
                errors.append(f"같은 표지 별도: 모르는 {held} → {got} ({pair[0]} 일치점)")
            else: errors.append(f"모르는 {held} → {got} ({result['match']['score']}, 비율 {result['margin']:.2f})")
    count=len(known_jobs); un=len(unknown_jobs)-duplicate_count
    print(f"문턱: 일치점 {MIN_MATCHES}, 1·2등 비율 {MIN_WIN_RATIO:.1f}, 전체 표지 {len(covers)}, 아는 사진 {count}, 모르는 사진 {un}")
    print(f"아는 책: 맞힘 {hit}/{count} ({hit/max(1,count):.1%}), 틀림 {wrong}/{count} ({wrong/max(1,count):.1%}), 모름 {count-hit-wrong}/{count} ({(count-hit-wrong)/max(1,count):.1%})")
    latencies=[x["elapsed_ms"] for x in known_results]
    unknown_rate=f"{unknown_ok/un:.1%}" if un else "측정 없음"
    print(f"모르는 책: 모름 {unknown_ok}/{un} ({unknown_rate}); 같은 표지 별도 {duplicate_count}; 단일 사진 평균 {np.mean(latencies):.0f} ms, 최대 {max(latencies):.0f} ms")
    for line in errors: print("틀림: "+line)
    if args.tune:
        recommendations=[]
        for points in (10,12,15,18,20,24):
            for ratio in (1.5,2.0,2.5,3.0,4.0,6.0):
                hits=sum(norm_title(decide(r,points,ratio) or "")==norm_title(t) for (t,_,_),r in zip(known_jobs,known_results))
                wrongs=sum((got:=decide(r,points,ratio)) is not None and norm_title(got)!=norm_title(t) for (t,_,_),r in zip(known_jobs,known_results))
                unknown_none=sum(decide(r,points,ratio) is None for r in unknown_results)
                recommendations.append((wrongs,-hits,-unknown_none,points,ratio,hits,unknown_none))
        best=min(recommendations)
        print(f"추천 문턱(이 씨앗 결과에만): 일치점 {best[3]}, 1·2등 비율 {best[4]:.1f}; 맞힘 {best[5]}/{count}, 모르는 책 모름 {best[6]}/{un}. 상수는 바꾸지 않았습니다.")


def _worker_init(index):
    global _EVALUATE_INDEX
    cv2.setNumThreads(1)
    _EVALUATE_INDEX=index


def _evaluate_one(job):
    title,image,omit=job
    index=_EVALUATE_INDEX
    if omit is not None:
        index={**index,"entries":[e for e in index["entries"] if norm_title(e["title"])!=omit]}
    return identify_image(image,index)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("books"); p.add_argument("--json", action="store_true"); p.set_defaults(run=command_books)
    p = sub.add_parser("register"); p.add_argument("photo", nargs="?"); p.add_argument("--title"); p.add_argument("--new", action="store_true"); p.add_argument("--list", action="store_true"); p.add_argument("--remove"); p.set_defaults(run=command_register)
    p = sub.add_parser("identify"); p.add_argument("photo"); p.add_argument("--json", action="store_true"); p.set_defaults(run=command_identify)
    p = sub.add_parser("evaluate"); p.add_argument("--limit", type=int); p.add_argument("--seed", type=int, default=0); p.add_argument("--tune", action="store_true"); p.set_defaults(run=command_evaluate)
    p = sub.add_parser("check"); p.set_defaults(run=command_check)
    args = parser.parse_args()
    if args.command == "register" and not (args.list or args.remove) and (not args.photo or not args.title):
        parser.error("register는 사진 경로와 --title이 필요합니다")
    try: return args.run(args) or 0
    except (ValueError, OSError) as exc: print(str(exc), file=sys.stderr); return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
