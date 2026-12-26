"""claude.ai 데이터 내보내기를 chat_text DB에 넣는다 (ISSUE-074)."""
from __future__ import annotations

import argparse
import json
import sqlite3
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import chat_text

KST = timezone(timedelta(hours=9))


def emit(**data):
    print(json.dumps(data, ensure_ascii=True, separators=(",", ":")), flush=True)


def stamp(value):
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(KST).isoformat(timespec="seconds")
    except (ValueError, TypeError):
        return ""


def pick(obj, names, default=None):
    if not isinstance(obj, dict):
        return default
    folded = {str(key).casefold(): value for key, value in obj.items()}
    for name in names:
        if name.casefold() in folded:
            return folded[name.casefold()]
    return default


def top_records(data, keys):
    """최상위 목록만 본다. 메시지·도구 내용은 검색하지 않는다."""
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        for key in keys:
            value = pick(data, [key])
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


def message_text(msg):
    content = pick(msg, ["content"])
    pieces = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and str(pick(block, ["type"], "")).casefold() == "text":
                value = pick(block, ["text"])
                if isinstance(value, str) and value.strip():
                    pieces.append(value.strip())
    if pieces:
        return "\n".join(pieces)
    raw = pick(msg, ["text"])
    if not isinstance(raw, str):
        return ""
    placeholder = "This block is not supported on your current device yet."
    cleaned = raw.replace(placeholder, "").strip()
    cleaned = cleaned.replace("```\n\n```", "").replace("```\r\n\r\n```", "").strip()
    return cleaned


def _json_bytes(name, raw):
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{Path(name).name} 파일의 JSON을 읽지 못했습니다.") from exc


def load_payload(path):
    path = Path(path)
    if path.suffix.casefold() == ".zip":
        try:
            with zipfile.ZipFile(path) as archive:
                names = [name for name in archive.namelist() if not name.endswith("/")]
                conversation_names = [name for name in names if Path(name).name.casefold().startswith("conversations") and Path(name).suffix.casefold() == ".json"]
                user_names = [name for name in names if Path(name).name.casefold().startswith(("users", "user")) and Path(name).suffix.casefold() == ".json"]
                fallback_names = [] if conversation_names else [name for name in names if Path(name).suffix.casefold() == ".json" and name not in user_names]
                wanted = conversation_names + user_names + fallback_names
                loaded = []
                for name in wanted:
                    try:
                        loaded.append((name, _json_bytes(name, archive.read(name))))
                    except ValueError:
                        if name in conversation_names:
                            raise
        except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
            raise ValueError("ZIP 파일이 깨졌거나 암호가 걸려 있습니다.") from exc
    else:
        try:
            loaded = [(path.name, _json_bytes(path.name, path.read_bytes()))]
        except OSError as exc:
            raise ValueError("JSON 파일을 읽을 수 없습니다.") from exc

    conv_files = [(name, data) for name, data in loaded if Path(name).name.casefold().startswith("conversations")]
    if not conv_files:
        conv_files = [(name, data) for name, data in loaded
                      if not Path(name).name.casefold().startswith(("users", "user"))]
    conversations = []
    schemas = []
    for _, data in conv_files:
        if isinstance(data, dict):
            schemas.extend(str(key) for key in data.keys())
        conversations.extend(top_records(data, ("conversations", "chats", "items")))

    users = []
    for name, data in loaded:
        base = Path(name).name.casefold()
        if base.startswith(("users", "user")) and base.endswith(".json"):
            if isinstance(data, dict) and pick(data, ["email_address", "email"]):
                users.append(data)
            else:
                users.extend(top_records(data, ("users", "items")))
    emails = sorted({str(pick(user, ["email_address", "email"], "")).strip().casefold()
                     for user in users if pick(user, ["email_address", "email"], "")})
    unique = []
    seen = set()
    for conversation in conversations:
        cid = str(pick(conversation, ["uuid", "id", "conversation_id"], "") or "").strip()
        if cid and cid not in seen:
            seen.add(cid)
            unique.append(conversation)
    if not unique:
        names = ", ".join(sorted(set(schemas))[:12]) or "없음"
        raise ValueError(f"대화 목록을 찾지 못했습니다. 확인한 최상위 칸: {names}")
    return unique, emails


def normalize_conversation(conversation):
    cid = str(pick(conversation, ["uuid", "id", "conversation_id"], "") or "").strip()
    if not cid:
        return None
    messages = []
    raw_messages = pick(conversation, ["chat_messages", "messages", "conversation_messages"], [])
    for message in raw_messages if isinstance(raw_messages, list) else []:
        sender = str(pick(message, ["sender", "role", "author"], "") or "").casefold()
        who = "나" if sender in ("human", "user") else "Claude" if sender in ("assistant", "claude") else ""
        text = message_text(message)
        if who and text:
            messages.append((who, text, stamp(pick(message, ["created_at", "createdat", "timestamp"]))))
    return {"uuid": cid, "url": f"https://claude.ai/chat/{cid}",
            "title": str(pick(conversation, ["name", "title"], "") or "").strip(),
            "updated": stamp(pick(conversation, ["updated_at", "updatedat"])), "messages": messages}


def _chat_id(url):
    return str(url).split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]


def manifest_urls(path):
    """요즘 내보내기는 받을 주소 목록(json)이 먼저 온다. 그 안의 대화 파일 주소만. 목록이 아니면 None."""
    path = Path(path)
    if path.suffix.casefold() != ".json" or path.stat().st_size > 1_000_000:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError:
        return None
    files = data.get("data_files") if isinstance(data, dict) else None
    if not isinstance(files, list):
        return None
    urls = [str(item.get("export_url") or "") for item in files
            if isinstance(item, dict) and item.get("category") == "conversations"]
    return [url for url in urls if url.startswith("https://claude.ai/export/")]


def _resolve_sid(chats, emails, sid, known_sids, conn, known_chats=None):
    if sid:
        return sid
    if len(emails) == 1:
        email = emails[0]
        stored = {row[0] for row in conn.execute("SELECT DISTINCT sid FROM chats")}
        matches = {value for value in (*known_sids, *stored)
                   if str(value).casefold().removeprefix("edge:").removeprefix("acct:") == email}
        if len(matches) == 1:
            return next(iter(matches))
        if not matches:
            return "acct:" + email
        return ""
    if len(emails) > 1:
        return ""
    ids = {conversation["uuid"] for conversation in chats}
    owners = {owner for owner, urls in (known_chats or {}).items() if ids & {_chat_id(url) for url in urls}}
    for conversation in chats:
        for (owner,) in conn.execute("SELECT DISTINCT sid FROM chats WHERE url=?", (conversation["url"],)):
            owners.add(owner)
    return next(iter(owners)) if len(owners) == 1 else ""


def import_file(source, db_path, sid=None, known_sids=(), known_chats=None):
    if not db_path:
        raise ValueError("DB 경로가 없습니다.")
    raw, emails = load_payload(source)
    chats = [item for conversation in raw if (item := normalize_conversation(conversation))]
    conn = chat_text._connect(Path(db_path))
    try:
        account_sid = _resolve_sid(chats, emails, sid, known_sids, conn, known_chats)
        if not account_sid:
            return {"status": "needs_account", "accounts": sorted(set(known_sids)), "chats": 0, "messages": 0,
                    "titles": [item["title"][:40] for item in chats[:3] if item["title"]]}
        now = datetime.now(KST).isoformat(timespec="seconds")
        chat_count = message_count = 0
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT OR IGNORE INTO metadata(name,value) VALUES('first_day',?)",
                     (datetime.now(KST).date().isoformat(),))
        for conversation in chats:
            url = conversation["url"]
            updated = conversation["updated"] or "9999"
            conn.execute("DELETE FROM messages WHERE sid=? AND url=? AND source='export' AND coalesce(nullif(created_at,''),seen)<=?",
                         (account_sid, url, updated))
            if conversation["updated"]:
                conn.execute("DELETE FROM messages WHERE sid=? AND url=? AND source='screen' AND coalesce(nullif(created_at,''),seen)<=?",
                             (account_sid, url, conversation["updated"]))
            conn.execute("INSERT INTO chats(sid,url,title,seen) VALUES(?,?,?,?) ON CONFLICT(sid,url) DO UPDATE SET title=CASE WHEN excluded.title<>'' THEN excluded.title ELSE chats.title END,seen=excluded.seen",
                         (account_sid, url, conversation["title"], conversation["updated"] or now))
            for who, text, created_at in conversation["messages"]:
                norm = chat_text.normalize(text)
                conn.execute("INSERT INTO messages(sid,url,who,text,norm,ident,prefix,has_full,when_text,seen,created_at,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                             (account_sid, url, who, text, norm, norm, norm[:80], 1, "", now, created_at, "export"))
                message_count += 1
            chat_count += 1
        conn.commit()
        return {"status": "ok", "sid": account_sid, "chats": chat_count, "messages": message_count}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("file")
    parser.add_argument("--db", required=True)
    parser.add_argument("--sid")
    parser.add_argument("--known-sid", action="append", default=[])
    parser.add_argument("--known-chats", help="매니저가 아는 대화 {계정: [주소]} json 파일")
    args = parser.parse_args(argv)
    try:
        known_chats = json.loads(Path(args.known_chats).read_text(encoding="utf-8")) if args.known_chats else None
        emit(**import_file(args.file, args.db, args.sid, args.known_sid, known_chats))
    except Exception as exc:
        emit(status="error", reason=str(exc)[:180])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
