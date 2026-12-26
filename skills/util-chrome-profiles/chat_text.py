"""화면에서 읽은 Claude 대화 글을 로컬에 모으고 찾는다 (ISSUE-074)."""
from __future__ import annotations

import queue
import sqlite3
import threading
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from data_paths import data_dir

SKILL = "util-chrome-profiles"
DB_PATH = data_dir(SKILL) / "chat_text.sqlite3"
_queue: queue.Queue = queue.Queue()
_writer: threading.Thread | None = None
_guard = threading.Lock()
_pending = 0
_on_save = None
_on_error = None
_last_saved_signal = 0.0
_idle = threading.Event()
_idle.set()


def set_callbacks(on_save=None, on_error=None) -> None:
    global _on_save, _on_error
    _on_save, _on_error = on_save, on_error


def normalize(text: str) -> str:
    return "".join(str(text or "").casefold().split())


def size_label(size: int) -> str:
    return "0.1MB 안 됨" if size < 100_000 else f"{size / 1_000_000:.1f}MB"


def read_row(chat: dict, sid: str, title: str = "") -> dict | None:
    """메시지 신원은 화면 text, 표시·검색 글은 있으면 full을 쓴다."""
    url = str(chat.get("url") or "")
    if "/chat/" not in url:
        return None
    messages = []
    source = chat.get("messages") or []
    for i, msg in enumerate(source):
        if chat.get("streaming") and i == len(source) - 1 and msg.get("who") == "Claude":
            continue
        ident = str(msg.get("text") or "").strip()
        full = str(msg.get("full") or "").strip() if msg.get("who") == "Claude" else ""
        shown = full or ident
        if msg.get("who") in ("나", "Claude") and shown:
            messages.append({"who": msg["who"], "text": shown, "ident": ident or shown,
                             "full": bool(full), "when": msg.get("when", "")})
    return {"sid": sid, "url": url, "title": title, "messages": messages} if messages else None


def fingerprint(row: dict) -> int:
    return hash((row.get("sid"), row.get("url"), row.get("title"),
                 tuple((m.get("who"), normalize(m.get("ident") or m.get("text") or ""),
                        len(m.get("text") or ""), (m.get("text") or "")[-80:], m.get("full"), m.get("when"))
                       for m in row.get("messages", []))))


def _connect(path: Path | None = None) -> sqlite3.Connection:
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=2.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY, sid TEXT NOT NULL, url TEXT NOT NULL, who TEXT NOT NULL,
        text TEXT NOT NULL, norm TEXT NOT NULL, ident TEXT NOT NULL, prefix TEXT NOT NULL,
        has_full INTEGER NOT NULL DEFAULT 0, when_text TEXT NOT NULL DEFAULT '', seen TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'screen')""")

    columns = {row[1] for row in conn.execute("PRAGMA table_info(messages)")}
    if 'created_at' not in columns:
        conn.execute("ALTER TABLE messages ADD COLUMN created_at TEXT NOT NULL DEFAULT ''")
    if 'source' not in columns:
        conn.execute("ALTER TABLE messages ADD COLUMN source TEXT NOT NULL DEFAULT 'screen'")
    conn.execute("CREATE INDEX IF NOT EXISTS messages_chat ON messages(url,sid)")
    conn.execute("CREATE INDEX IF NOT EXISTS messages_prefix ON messages(url,sid,who,prefix)")
    conn.execute("""CREATE TABLE IF NOT EXISTS chats (
        sid TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL DEFAULT '', seen TEXT NOT NULL,
        PRIMARY KEY(sid,url))""")
    conn.execute("CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("INSERT OR IGNORE INTO metadata(name,value) VALUES('first_day',?)", (date.today().isoformat(),))
    conn.commit()
    return conn


def _upsert(conn: sqlite3.Connection, rows: list[dict]) -> None:
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    for row in rows:
        sid, url = str(row.get("sid") or ""), str(row.get("url") or "")
        if not sid or not url:
            continue
        title = str(row.get("title") or "").strip()
        conn.execute("""INSERT INTO chats(sid,url,title,seen) VALUES(?,?,?,?)
            ON CONFLICT(sid,url) DO UPDATE SET title=CASE WHEN excluded.title<>'' THEN excluded.title ELSE chats.title END,
            seen=excluded.seen""", (sid, url, title, now))
        for msg in row.get("messages", []):
            who, text = str(msg.get("who") or ""), str(msg.get("text") or "").strip()
            ident = normalize(msg.get("ident") or text)
            norm = normalize(text)
            if who not in ("나", "Claude") or not norm or not ident:
                continue
            prefix = ident[:80]
            candidates = conn.execute("""SELECT id,ident,text,has_full FROM messages
                WHERE sid=? AND url=? AND who=? AND
                (prefix=? OR ? LIKE prefix || '%' OR prefix LIKE ? || '%')""",
                                      (sid, url, who, prefix, prefix, prefix)).fetchall()
            merged = False
            for mid, old_ident, old_text, old_full in candidates:
                if old_ident.startswith(ident) or ident.startswith(old_ident):
                    incoming_full = bool(msg.get("full"))
                    if (incoming_full and not old_full) or (incoming_full == bool(old_full) and len(text) > len(old_text)):
                        conn.execute("UPDATE messages SET text=?,norm=?,ident=?,prefix=?,has_full=?,when_text=?,seen=?,created_at=CASE WHEN ?<>'' THEN ? ELSE created_at END,source=CASE WHEN source='export' THEN source ELSE 'screen' END WHERE id=?",
                                     (text, norm, ident, prefix, int(incoming_full), str(msg.get("when") or ""), now, str(msg.get("created_at") or ""), str(msg.get("created_at") or ""), mid))
                    else:
                        conn.execute("UPDATE messages SET seen=? WHERE id=?", (now, mid))
                    merged = True
                    break
            if not merged:
                conn.execute("""INSERT INTO messages(sid,url,who,text,norm,ident,prefix,has_full,when_text,seen,created_at,source)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                             (sid, url, who, text, norm, ident, prefix, int(bool(msg.get("full"))),
                              str(msg.get("when") or ""), now, now, "screen"))
    conn.commit()


def save_batch(rows: list[dict], path: Path | None = None) -> None:
    if not rows:
        return
    conn = _connect(Path(path or DB_PATH))
    try:
        _upsert(conn, rows)
    finally:
        conn.close()


def _read_after_schema_check(path: Path, needed: str) -> sqlite3.Connection:
    uri = f"file:{quote(path.resolve().as_posix())}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=2.0)
    try:
        conn.execute(needed).fetchone()
        return conn
    except sqlite3.OperationalError as exc:
        conn.close()
        if "no such column" not in str(exc).lower():
            raise
    repair = _connect(path)
    repair.close()
    conn = sqlite3.connect(uri, uri=True, timeout=2.0)
    conn.execute(needed).fetchone()
    return conn


def _quarantine(path: Path) -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = path.with_name(f"{path.stem}.broken-{stamp}{path.suffix}")
    for suffix in ("", "-wal", "-shm"):
        source = Path(str(path) + suffix)
        if source.exists():
            target = Path(str(base) + suffix)
            source.replace(target)


def _write_batch(rows: list[dict]) -> bool:
    path = Path(DB_PATH)
    last = None
    if path.exists() and path.stat().st_size:
        with path.open("rb") as source:
            valid_header = source.read(16) == b"SQLite format 3\x00"
        if not valid_header:
            _quarantine(path)
    for attempt in range(4):
        try:
            save_batch(rows, path)
            return True
        except sqlite3.OperationalError as exc:
            last = exc
            if "locked" in str(exc).lower() and attempt < 3:
                time.sleep(0.25 * (2 ** attempt))
                continue
            if "malformed" in str(exc).lower() or "not a database" in str(exc).lower():
                try:
                    _quarantine(path)
                    save_batch(rows, path)
                    return True
                except Exception as repair_exc:
                    last = repair_exc
            break
        except Exception as exc:
            last = exc
            break
    # 화면 지문은 매 실패마다 되돌려 다음 읽기에서 다시 시도한다.
    if _on_error:
        try:
            _on_error(last, rows)
        except Exception:
            pass
    return False


def _run_writer() -> None:
    global _pending, _last_saved_signal
    while True:
        item = _queue.get()
        if item is None:
            return
        batch = [item]
        stop = False
        while len(batch) < 200:
            try:
                nxt = _queue.get_nowait()
            except queue.Empty:
                break
            if nxt is None:
                stop = True
                break
            batch.append(nxt)
        saved = _write_batch(batch)
        with _guard:
            _pending = max(0, _pending - len(batch))
            if _pending == 0:
                _idle.set()
        now = time.monotonic()
        if saved and _on_save and now - _last_saved_signal >= 3600:
            _last_saved_signal = now
            try:
                _on_save(stats())
            except Exception:
                pass
        if stop:
            return


def enqueue(row: dict) -> None:
    global _writer, _pending
    with _guard:
        if _writer is None or not _writer.is_alive():
            _writer = threading.Thread(target=_run_writer, name="chat-text-writer", daemon=True)
            _writer.start()
        _pending += 1
        _idle.clear()
        _queue.put(row)


def flush(timeout: float = 1.0) -> bool:
    if _writer is None:
        return True
    deadline = time.monotonic() + max(0, timeout)
    while True:
        with _guard:
            if _pending == 0:
                return True
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not _idle.wait(remaining):
            return False


def search(query: str, path: Path | None = None) -> list[dict]:
    words = [normalize(w) for w in str(query or "").split() if normalize(w)]
    path = Path(path or DB_PATH)
    if not words or not path.exists():
        return []
    conn = _read_after_schema_check(path, "SELECT created_at FROM messages LIMIT 1")
    try:
        clauses, params = [], []
        for word in words:
            clauses.append("norm LIKE ? ESCAPE '\\'")
            escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params.append(f"%{escaped}%")
        where = " AND ".join(clauses)
        sql = ("WITH matches AS (SELECT sid,url,count(*) AS match_count FROM messages WHERE " + where + " GROUP BY sid,url), "
               "latest AS (SELECT m.*,row_number() OVER(PARTITION BY sid,url ORDER BY coalesce(nullif(created_at,''),seen) DESC,id DESC) AS rn "
               "FROM messages m JOIN matches h USING(sid,url) WHERE " + where + ") "
               "SELECT m.sid,m.url,m.who,m.text,coalesce(nullif(m.created_at,''),m.seen),c.title,m.when_text,h.match_count "
               "FROM matches h JOIN latest m USING(sid,url) JOIN chats c USING(sid,url) WHERE m.rn=1 "
               "ORDER BY coalesce(nullif(m.created_at,''),m.seen) DESC,m.id DESC")
        return [dict(sid=sid, url=url, who=who, text=text, seen=seen, title=title, when=when, match_count=count)
                for sid, url, who, text, seen, title, when, count in conn.execute(sql, params + params)]
    finally:
        conn.close()


def stats(path: Path | None = None) -> dict:
    path = Path(path or DB_PATH)
    if not path.exists():
        return {"chats": 0, "messages": 0, "first_day": date.today().isoformat(), "bytes": 0, "imported_accounts": 0}
    conn = _read_after_schema_check(path, "SELECT source FROM messages LIMIT 1")
    try:
        chats = conn.execute("SELECT count(*) FROM chats").fetchone()[0]
        count = conn.execute("SELECT count(*) FROM messages").fetchone()[0]
        day = conn.execute("SELECT value FROM metadata WHERE name='first_day'").fetchone()[0]
        size = sum(Path(str(path) + suffix).stat().st_size for suffix in ("", "-wal") if Path(str(path) + suffix).exists())
        accounts = conn.execute("SELECT count(DISTINCT sid) FROM messages WHERE source='export'").fetchone()[0]
        return {"chats": chats, "messages": count, "first_day": day, "bytes": size, "imported_accounts": accounts}
    finally:
        conn.close()
