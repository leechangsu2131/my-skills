"""Find likely picture-book page-turn points without exporting audio or words."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import av
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import reader

VERSION = 2
DEFAULT_MODEL = "small"
PHRASES = ("넘기면", "넘겨", "다음장", "다음쪽", "다음페이지")
MARK_METHOD = "explicit-cue-v1"
_MODELS = {}
_DLL_HANDLES = []


def _key(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def _audio(path: Path, rate: int = 16000) -> tuple[np.ndarray, int]:
    chunks = []
    with av.open(str(path)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError("녹음에 소리 트랙이 없습니다")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1).astype(np.float32) / 32768.0)
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1).astype(np.float32) / 32768.0)
    samples = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    return samples, rate


def _quiet_gaps(samples: np.ndarray, rate: int, thresholds=(1.5, 2.0, 2.5)) -> dict[float, list[float]]:
    """Return quiet-interval centers using a per-recording relative RMS floor."""
    frame_n = max(1, round(rate * .02))
    count = len(samples) // frame_n
    if count < 2:
        return {threshold: [] for threshold in thresholds}
    frames = samples[:count * frame_n].reshape(count, frame_n)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    # Estimate the recording's floor from its quieter quarter, then leave headroom
    # so soft speech is less likely to be mistaken for silence.
    floor = float(np.quantile(rms, .20))
    cutoff = max(0.004, min(0.025, floor * 2.8))
    quiet = rms <= cutoff
    spans = []
    start = None
    for i, yes in enumerate(quiet):
        if yes and start is None:
            start = i
        if not yes and start is not None:
            if i - start >= 8:
                spans.append((start * .02, i * .02))
            start = None
    if start is not None and count - start >= 8:
        spans.append((start * .02, count * .02))
    return {threshold: [round((a + b) / 2, 3) for a, b in spans if b - a >= threshold] for threshold in thresholds}


def _transcribe(path: Path, model_name: str = DEFAULT_MODEL):
    from faster_whisper import WhisperModel

    # Find CUDA runtime DLLs from the installed user/site packages, without
    # embedding a machine-specific path. CPU remains the fallback.
    additions = []
    try:
        import site
        for base in site.getsitepackages() + [site.getusersitepackages()]:
            for pattern in ("nvidia/cublas/bin", "nvidia/cudnn/bin"):
                for candidate in Path(base).glob(pattern):
                    if candidate.is_dir():
                        additions.append(str(candidate))
    except (OSError, TypeError):
        pass
    if additions and hasattr(os, "add_dll_directory"):
        for item in additions:
            if item not in os.environ.get("PATH", "").split(os.pathsep):
                os.environ["PATH"] = item + os.pathsep + os.environ.get("PATH", "")
            try:
                _DLL_HANDLES.append(os.add_dll_directory(item))
            except OSError:
                pass
    model = _MODELS.get(model_name)
    if model is None:
        try:
            model = WhisperModel(model_name, device="cuda", compute_type="float16", local_files_only=True)
        except Exception:
            model = WhisperModel(model_name, device="cpu", compute_type="int8", local_files_only=True)
        _MODELS[model_name] = model
    segments, _ = model.transcribe(str(path), word_timestamps=True, vad_filter=True)
    # Only the caller's in-memory analysis sees these objects. Never serialize or print them.
    return [word for segment in segments for word in (segment.words or [])]


def _word_analysis(words) -> tuple[list[float], list[float]]:
    phrase_times, sentence_ends = [], []
    rolling = []
    for word in words:
        token = _key(word.word)
        if token:
            previous = "".join(x[0] for x in rolling)
            rolling.append((token, float(word.end)))
            rolling = rolling[-4:]
            joined = "".join(x[0] for x in rolling)
            if any(phrase in joined and phrase not in previous for phrase in PHRASES):
                phrase_times.append(float(word.end))
        if re.search(r"[.!?。！？]", word.word or ""):
            sentence_ends.append(float(word.end))
    phrase_times = _dedupe(phrase_times, .8)
    # The cue itself must not make a sentence boundary available to the
    # silence-only check. Keep punctuation boundaries from other words.
    sentence_ends = [t for t in sentence_ends if not _near_any(t, phrase_times, .75)]
    return phrase_times, _dedupe(sentence_ends, 1.0)


def _dedupe(values, distance):
    result = []
    for value in sorted(values):
        if not result or value - result[-1] > distance:
            result.append(value)
    return result


def _near_any(value: float, points, tolerance: float) -> bool:
    return any(abs(value - point) <= tolerance for point in points)


def _candidates(gaps, sentence_ends, phrase_times, threshold: float, allow_speech=True):
    # A long pause is useful only when text places it at a sentence boundary.
    # If there is no boundary evidence, leave the book unknown instead of
    # treating a mid-sentence pause as a page turn.
    found = [t for t in gaps.get(threshold, []) if _near_any(t, sentence_ends, 2.0)]
    if allow_speech:
        found += [t for t in phrase_times if not _near_any(t, found, .8)]
    return _dedupe(found, 1.0)


def _stamp(path: Path) -> str:
    st = path.stat()
    return f"{st.st_size}:{st.st_mtime_ns}"


def _mark_path(marks: Path, recording: dict) -> Path:
    return marks / (Path(recording["path"]).stem + ".tsv")


def _write_mark(path: Path, duration_ms: int, candidates):
    path.write_text("v1\t" + str(duration_ms) + "\t추정\n" + "".join(f"{round(t * 1000)}\n" for t in candidates), encoding="utf-8")


def find_books(titles=(), model_name=DEFAULT_MODEL, force=False):
    books, _, _ = reader.books_data()
    chosen = {reader.norm_title(x) for x in titles}
    if chosen:
        books = [b for b in books if reader.norm_title(b["title"]) in chosen]
    marks = reader.skill_env.data_dir("personal-storybook-reader") / "marks"
    marks.mkdir(parents=True, exist_ok=True)
    manifest_path = marks / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    old = manifest.get("entries", {}) if manifest.get("version") == VERSION else {}
    entries = dict(old)
    report = []
    for book in books:
        recordings = book.get("recordings", [])
        if not recordings:
            continue
        for rec in recordings:
            path = Path(rec["path"])
            stamp = _stamp(path)
            key = str(path)
            target = _mark_path(marks, rec)
            prev = old.get(key, {})
            if not force and prev.get("stamp") == stamp and prev.get("method") == MARK_METHOD and target.is_file():
                report.append((book["title"], prev.get("count", 0), "건너뜀"))
                continue
            cached = old.get(key, {})
            samples, rate = _audio(path)
            if cached.get("stamp") == stamp and "truth_ms" in cached and "sentence_end_ms" in cached:
                phrase_times = [t / 1000 for t in cached["truth_ms"]]
                sentence_ends = [t / 1000 for t in cached["sentence_end_ms"]]
            else:
                words = _transcribe(path, model_name)
                phrase_times, sentence_ends = _word_analysis(words)
            # Quiet-only evaluation found too many false alarms and no useful
            # sentence-gated hits. Leave unverified books empty; explicit cues
            # are the only marks emitted until another method proves reliable.
            candidates = _dedupe(phrase_times, .8)
            _write_mark(target, round(len(samples) * 1000 / rate), candidates)
            entries[key] = {
                "title": book["title"], "stamp": stamp, "method": MARK_METHOD,
                "count": len(candidates), "truth_ms": [round(t * 1000) for t in phrase_times],
                "sentence_end_ms": [round(t * 1000) for t in sentence_ends],
            }
            manifest_path.write_text(json.dumps({"version": VERSION, "entries": entries}, ensure_ascii=False, indent=2), encoding="utf-8")
            report.append((book["title"], len(candidates), "완료"))
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps({"version": VERSION, "entries": entries}, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def check_books(model_name=DEFAULT_MODEL, thresholds=(1.5, 2.0, 2.5), methods=("quiet", "sentence")):
    books, _, _ = reader.books_data()
    books = [b for b in books if b.get("audio")]
    marks = reader.skill_env.data_dir("personal-storybook-reader") / "marks"
    manifest_path = marks / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {"version": VERSION, "entries": {}}
    entries = manifest.get("entries", {}) if manifest.get("version") == VERSION else {}
    results = {method: {t: {"hit": 0, "miss": 0, "false": 0, "truth_books": 0, "unknown": 0} for t in thresholds} for method in methods}
    for book in books:
        book_truth = False
        for rec in book["recordings"]:
            path = Path(rec["path"])
            stamp = _stamp(path)
            cached = entries.get(str(path), {})
            if cached.get("stamp") == stamp and "truth_ms" in cached and "sentence_end_ms" in cached:
                truths = [t / 1000 for t in cached["truth_ms"]]
                sentence_ends = [t / 1000 for t in cached["sentence_end_ms"]]
                samples, rate = _audio(path)
                gaps = _quiet_gaps(samples, rate, thresholds)
            else:
                samples, rate = _audio(path)
                gaps = _quiet_gaps(samples, rate, thresholds)
                words = _transcribe(path, model_name)
                truths, sentence_ends = _word_analysis(words)
                entries[str(path)] = {
                    "title": book["title"], "stamp": stamp,
                    "truth_ms": [round(t * 1000) for t in truths],
                    "sentence_end_ms": [round(t * 1000) for t in sentence_ends],
                }
                manifest_path.write_text(json.dumps({"version": VERSION, "entries": entries}, ensure_ascii=False, indent=2), encoding="utf-8")
            book_truth = book_truth or bool(truths)
            for method in methods:
                for t in thresholds:
                    # Cue times are never candidates in this check. `quiet`
                    # shows the raw silence baseline; `sentence` adds the
                    # sentence-boundary constraint used by find.
                    guesses = gaps[t] if method == "quiet" else _candidates(gaps, sentence_ends, [], t, allow_speech=False)
                    matched = set()
                    hit = 0
                    for truth in truths:
                        nearby = [i for i, guess in enumerate(guesses) if i not in matched and abs(guess - truth) <= 1.5]
                        if nearby:
                            matched.add(nearby[0]); hit += 1
                    results[method][t]["hit"] += hit
                    results[method][t]["miss"] += len(truths) - hit
                    results[method][t]["false"] += len(guesses) - len(matched)
        for method in methods:
            for t in thresholds:
                results[method][t]["truth_books"] += int(book_truth)
                results[method][t]["unknown"] += int(not book_truth)
    return results


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("find"); p.add_argument("titles", nargs="*"); p.add_argument("--model", default=DEFAULT_MODEL); p.add_argument("--force", action="store_true")
    p = sub.add_parser("check"); p.add_argument("--model", default=DEFAULT_MODEL); p.add_argument("--thresholds", default="1.5,2,2.5"); p.add_argument("--methods", default="quiet,sentence")
    args = parser.parse_args(argv)
    try:
        if args.command == "find":
            for title, count, status in find_books(args.titles, args.model, args.force):
                print(f"{title}\t{count}\t{status}")
        else:
            methods = tuple(x.strip() for x in args.methods.split(",") if x.strip())
            if any(x not in {"quiet", "sentence"} for x in methods):
                raise ValueError("방법은 quiet 또는 sentence만 쓸 수 있습니다")
            for method, rows in check_books(args.model, tuple(float(x) for x in args.thresholds.split(",")), methods).items():
                for threshold, row in rows.items():
                    print(f"방법 {method}\t문턱 {threshold:.1f}초\t정답책 {row['truth_books']}\t맞힘 {row['hit']}\t놓침 {row['miss']}\t헛짚음 {row['false']}\t모름 {row['unknown']}")
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"처리 실패: {type(exc).__name__}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
