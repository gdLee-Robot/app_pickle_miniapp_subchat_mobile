import base64
import binascii
import contextlib
import functools
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import quote
from flask import Flask, Response, jsonify, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
DATA_DIR = os.environ.get("DATA_DIR", ".")
DB_PATH = os.path.join(DATA_DIR, "subchat.db")

SUPABASE_URL = "https://rrdfmviqokwjmqclgbkq.supabase.co"
SUPABASE_KEY = "sb_publishable_j_Fp6ahLh9RKVs-4VwLGXQ_fAQtGm_o"
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
SID_PREFIX = "v2_"
LEGACY_SHARED = {"pklvmq7b"}  # old v1 default shared by every install: never copy or delete its rows
PULL_OVERLAP_MS = 300000
PAGE_SIZE = 500
PC_ID_RE = re.compile(r"^[0-9a-f]{12}$")
MAX_PAGES = 20
FLUSH_INTERVAL = 20
MAX_IMG_BYTES = 5 * 1024 * 1024
MAX_FILE_BYTES = 150 * 1024
APP_VERSION = "1.2.8"
VERSION_URL = "https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/VERSION.txt"
UPDATE_CACHE_SEC = 86400
FEEDBACK_URL = "https://pickle-subchat-feedback.gdlee1855.workers.dev"

_last_pull_ts = 0.0
_pull_lock = threading.Lock()
_seq_lock = threading.Lock()
_mig_lock = threading.Lock()
_mig_thread = None
_outbox_lock = threading.Lock()
_flusher_lock = threading.Lock()
_flusher_started = False
_mig_retry_at = 0.0
_schema_lock = threading.Lock()
_schema_done = set()


def _log(msg):
    app.logger.warning("subchat: %s", msg)


def _int(v, default=0):
    try:
        return int(v)
    except Exception:
        return default


# ---------------------------------------------------------------- database
def _ensure_schema(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS rooms ("
        "id TEXT PRIMARY KEY, title TEXT NOT NULL, topic TEXT DEFAULT '', "
        "at INTEGER NOT NULL, pinned INTEGER DEFAULT 0, rev INTEGER DEFAULT 0)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS messages ("
        "id TEXT PRIMARY KEY, room_id TEXT NOT NULL, seq INTEGER NOT NULL, "
        "r TEXT NOT NULL, t TEXT DEFAULT '', at INTEGER NOT NULL, "
        "imgs TEXT DEFAULT '[]', react TEXT DEFAULT '', file TEXT DEFAULT '')"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_msg_room_seq ON messages (room_id, seq, at)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS images ("
        "id TEXT PRIMARY KEY, room_id TEXT DEFAULT '', mime TEXT NOT NULL, "
        "data BLOB NOT NULL, size INTEGER NOT NULL, created_at INTEGER NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS files ("
        "id TEXT PRIMARY KEY, room_id TEXT DEFAULT '', name TEXT DEFAULT '', "
        "mime TEXT DEFAULT '', data BLOB NOT NULL, size INTEGER NOT NULL, created_at INTEGER NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS reads ("
        "user_id TEXT NOT NULL, room_id TEXT NOT NULL, read_at INTEGER NOT NULL, "
        "PRIMARY KEY (user_id, room_id))"
    )
    # PC read markers: user-independent (the phone's X-User differs from 'owner'); also created on old DBs
    conn.execute("CREATE TABLE IF NOT EXISTS pc_reads (room_id TEXT PRIMARY KEY, read_at INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS typing (room_id TEXT PRIMARY KEY, until INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS pcs (pc_id TEXT PRIMARY KEY, name TEXT DEFAULT '', last_seen INTEGER DEFAULT 0, seen_at INTEGER DEFAULT 0, off INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE IF NOT EXISTS tombstones (id TEXT PRIMARY KEY, kind TEXT, at INTEGER)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS outbox ("
        "row_id TEXT PRIMARY KEY, row_json TEXT, tries INTEGER, next_at INTEGER)"
    )
    for table, col, ddl in (
        ("rooms", "rev", "INTEGER DEFAULT 0"),
        ("messages", "file", "TEXT DEFAULT ''"),
        ("pcs", "seen_at", "INTEGER DEFAULT 0"),
        ("pcs", "off", "INTEGER DEFAULT 0"),
    ):
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with _schema_lock:
            if DB_PATH not in _schema_done:
                conn.execute("PRAGMA journal_mode=WAL")
                _ensure_schema(conn)
                conn.commit()
                _schema_done.add(DB_PATH)
    except Exception:
        conn.close()
        raise
    return conn


@contextlib.contextmanager
def db():
    conn = get_db()
    try:
        yield conn
    finally:
        conn.close()


def _get_meta(conn, key, default=""):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def _set_meta(conn, key, value):
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )


def _bump(conn, room_id):
    conn.execute("UPDATE rooms SET rev = COALESCE(rev, 0) + 1 WHERE id = ?", (room_id,))


def _tomb(conn, kind, tid):
    conn.execute(
        "INSERT OR REPLACE INTO tombstones (id, kind, at) VALUES (?, ?, ?)",
        (tid, kind, int(time.time() * 1000)),
    )


def _dead(conn, tid):
    return conn.execute("SELECT 1 FROM tombstones WHERE id = ?", (tid,)).fetchone() is not None


# ------------------------------------------------------------ codes/crypto (protocol v2, section 2)
def norm_code(s):
    return "".join(ch for ch in str(s or "").lower() if ch not in " -\t\r\n")


def valid_code(s):
    return re.fullmatch(r"[abcdefghjkmnpqrstuvwxyz23456789]{32}", str(s or "")) is not None


def display_code(code):
    return "-".join(code[i : i + 4] for i in range(0, len(code), 4))


def gen_code(n=32):
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(n))


def sid_of(code):
    return SID_PREFIX + hashlib.sha256(("pickle-subchat-sid:" + code).encode()).hexdigest()[:40]


@functools.lru_cache(maxsize=8)
def key_of(code):
    return hashlib.pbkdf2_hmac("sha256", code.encode(), b"pickle-subchat-v2", 100000, 32)


def crypto_ok():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        return True
    except Exception:
        return False


def _seal_k(key, row_id, plaintext_str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, plaintext_str.encode(), row_id.encode())
    return "enc2:" + base64.b64encode(iv + ct).decode()


def _open_k(key, row_id, data):
    try:
        s = str(data)
        if not s.startswith("enc2:"):
            return None
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        raw = base64.b64decode(s[5:], validate=True)
        if len(raw) < 28:
            return None
        return AESGCM(key).decrypt(raw[:12], raw[12:], row_id.encode()).decode()
    except Exception:
        return None


def seal(code, row_id, plaintext_str):
    return _seal_k(key_of(code), row_id, plaintext_str)


def open_(code, row_id, data):
    return _open_k(key_of(code), row_id, data)


# v1 (enc1:, no AAD, plain code as sync_code): used ONLY by the migration
@functools.lru_cache(maxsize=4)
def _v1_key(code):
    return hashlib.pbkdf2_hmac("sha256", str(code).encode(), b"pickle-subchat-v1", 60000, 32)


def open_v1(code, data):
    try:
        if data is None:
            return None
        s = str(data)
        if not s.startswith("enc1:"):
            return s  # legacy plain row
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        raw = base64.b64decode(s[5:])
        return AESGCM(_v1_key(code)).decrypt(raw[:12], raw[12:], None).decode()
    except Exception:
        return None


# ------------------------------------------------------------------ Supabase transport
def _sb_headers(sid, extra=None):
    h = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "x-sync-id": sid,
    }
    if extra:
        h.update(extra)
    return h


def _sb_page(sid, ts, rid, timeout=8):
    # PostgREST needs reserved chars (, . : ( )) double-quoted inside logic trees; ids contain ':'
    qid = str(rid).replace("\\", "\\\\").replace('"', '\\"')
    or_val = f'(updated_at.gt.{int(ts)},and(updated_at.eq.{int(ts)},id.gt."{qid}"))'
    url = (
        f"{SUPABASE_URL}/rest/v1/sync_store?sync_code=eq.{quote(sid, safe='')}"
        f"&select=id,sync_code,kind,data,updated_at&or={quote(or_val, safe='')}"
        f"&order=updated_at.asc,id.asc&limit={PAGE_SIZE}"
    )
    req = urllib.request.Request(url, headers=_sb_headers(sid), method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _sb_all(sid):
    out = []
    ts, rid = -1, ""
    while True:
        rows = _sb_page(sid, ts, rid, timeout=20)
        out.extend(rows)
        if len(rows) < PAGE_SIZE:
            return out
        ts, rid = _int(rows[-1].get("updated_at")), rows[-1]["id"]


def _sb_delete_sid(sid, strict=False, ids=None):
    """Delete all rows of sid, or only `ids` (chunks of id=in.("a","b"), every id double-quoted)."""
    base = f"{SUPABASE_URL}/rest/v1/sync_store?sync_code=eq.{quote(sid, safe='')}"
    urls = [base]
    if ids is not None:
        qs = ['"' + str(x).replace("\\", "\\\\").replace('"', '\\"') + '"' for x in ids]
        urls = [base + "&id=in.(" + quote(",".join(qs[i : i + 50]), safe="") + ")" for i in range(0, len(qs), 50)]
    try:
        for url in urls:
            req = urllib.request.Request(
                url, headers=_sb_headers(sid, {"Prefer": "return=minimal"}), method="DELETE"
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                resp.read()
    except Exception as e:
        _log(f"delete of old rows failed: {e}")
        if strict:
            raise


def _post_rows(rows, ignore_dup=False):
    prefer = ("resolution=ignore-duplicates" if ignore_dup else "resolution=merge-duplicates") + ",return=minimal"
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/sync_store?on_conflict=id",
        data=json.dumps(rows, ensure_ascii=False).encode("utf-8"),
        headers=_sb_headers(rows[0]["sync_code"], {"Prefer": prefer}),
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def _try_send(rows, ignore_dup=False):
    try:
        _post_rows(rows, ignore_dup)
        return "ok"
    except urllib.error.HTTPError as e:
        res = "reject" if e.code < 500 else "retry"
        _log(f"supabase write HTTP {e.code} ({res})")
    except Exception as e:
        res = "retry"
        _log(f"supabase write failed ({res}): {e}")
    return res


# ------------------------------------------------------------------ outbox (section 7)
def _outbox_put(row):
    with db() as c:
        verb = "INSERT OR IGNORE" if row.get("_ign") else "INSERT OR REPLACE"  # push_all never beats a newer queued row
        c.execute(
            f"{verb} INTO outbox (row_id, row_json, tries, next_at) VALUES (?, ?, 0, 0)",
            (row["id"], json.dumps(row, ensure_ascii=False)),
        )
        c.commit()
    _ensure_flusher()


def _outbox_del(ids):
    with db() as c:
        c.executemany("DELETE FROM outbox WHERE row_id = ?", [(i,) for i in ids])
        c.commit()


def _sb_upsert_sync(rows, ignore_dup=False):
    """rows are already sealed. Network error or 5xx -> outbox; 4xx -> logged only."""
    if not rows:
        return "ok"
    res = _try_send(rows, ignore_dup)
    if res == "retry":
        for r in rows:
            _outbox_put(dict(r, _ign=True) if ignore_dup else r)
        return "queued"
    if res == "ok" and not ignore_dup:
        _outbox_del([r["id"] for r in rows])  # a queued older version must not overwrite this one later
    return "ok" if res == "ok" else "rejected"


def flush_outbox():
    if not _outbox_lock.acquire(blocking=False):
        return
    try:
        now = int(time.time())
        with db() as c:
            items = c.execute(
                "SELECT row_id, row_json, tries FROM outbox WHERE next_at <= ? ORDER BY next_at, row_id LIMIT 60",
                (now,),
            ).fetchall()
            if not items:
                return
            code = _get_meta(c, "sync_code_v2")
            results = {}  # row_id -> "ok" | "reject" | "retry"
            groups = {}
            for it in items:
                try:
                    row = json.loads(it["row_json"])
                    ign = bool(row.pop("_ign", False))
                    if row.pop("plain", False):
                        if not (valid_code(code) and sid_of(code) == row["sync_code"]):
                            raise ValueError("plain row belongs to another code")
                        row["data"] = seal(code, row["id"], row["data"])
                except Exception as e:
                    _log(f"outbox row cannot be sealed: {e}")
                    results[it["row_id"]] = "retry"
                    continue
                groups.setdefault((row["sync_code"], ign), []).append(row)
            for (_sc, ign), rows in groups.items():
                for i in range(0, len(rows), 10):
                    chunk = rows[i : i + 10]
                    res = _try_send(chunk, ign)
                    if res == "reject" and len(chunk) > 1:
                        for r in chunk:
                            results[r["id"]] = _try_send([r], ign)
                    else:
                        for r in chunk:
                            results[r["id"]] = res
            for it in items:
                res = results.get(it["row_id"], "retry")
                if res == "retry":
                    c.execute(
                        "UPDATE outbox SET tries = tries + 1, next_at = ? WHERE row_id = ? AND row_json = ?",
                        (now + min(300, 5 * 2 ** min(it["tries"], 6)), it["row_id"], it["row_json"]),
                    )
                else:
                    c.execute(
                        "DELETE FROM outbox WHERE row_id = ? AND row_json = ?",
                        (it["row_id"], it["row_json"]),
                    )
            c.commit()
    except Exception as e:
        _log(f"flush_outbox error: {e}")
    finally:
        _outbox_lock.release()


def _flush_loop():
    while True:
        time.sleep(FLUSH_INTERVAL)
        flush_outbox()
        try:
            with db() as conn:
                _pair_maintenance(conn, block=False)  # drop a stale pairing even without requests
        except Exception as e:
            _log(f"pair timer failed: {e}")


def _ensure_flusher():
    global _flusher_started
    with _flusher_lock:
        if _flusher_started:
            return
        _flusher_started = True
        threading.Thread(target=_flush_loop, daemon=True).start()


def push_rows(code, specs, ignore_dup=False):
    """specs: [(kind, suffix, obj, updated_at)]. Seals every row; a row that cannot be sealed is
    queued unsealed (flagged plain) and sealed at flush time, never sent as plaintext."""
    sid = sid_of(code)
    ready = []
    for kind, suffix, obj, ts in specs:
        rid = f"{kind}:{sid}:{suffix}"
        plain = json.dumps(obj, ensure_ascii=False)
        row = {"id": rid, "sync_code": sid, "kind": kind, "updated_at": int(ts)}
        try:
            row["data"] = seal(code, rid, plain)
            ready.append(row)
        except Exception as e:
            _log(f"seal failed for {rid}: {e}")
            row["data"] = plain
            row["plain"] = True
            if ignore_dup:
                row["_ign"] = True
            _outbox_put(row)
    res = _sb_upsert_sync(ready, ignore_dup)
    return "queued" if len(ready) < len(specs) and res == "ok" else res  # "ok" | "queued" | "rejected"


def _now_ms():
    return int(time.time() * 1000)


# ------------------------------------------------------------------ code lifecycle / migration (section 6)
def _migrate(old_code, v1, new_code):
    """Copy every row of old_code into new_code (re-sealed). Returns {"ok", "skipped"}."""
    try:
        if not crypto_ok():
            raise RuntimeError("cryptography missing")
        old_sid = old_code if v1 else sid_of(old_code)
        new_sid = sid_of(new_code)
        rows = _sb_all(old_sid)
        out = []
        failed = 0
        for r in rows:
            rid = str(r.get("id") or "")
            parts = rid.split(":", 2)
            if parts[0] in ("hb", "kick"):  # transient PC signals: not copied, or revoked PCs would reappear
                continue
            plain = open_v1(old_code, r.get("data")) if v1 else open_(old_code, rid, r.get("data"))
            if plain is None or len(parts) < 3 or parts[1] != old_sid:
                failed += 1
                continue
            nid = f"{parts[0]}:{new_sid}:{parts[2]}"
            out.append(
                {
                    "id": nid,
                    "sync_code": new_sid,
                    "kind": parts[0],
                    "data": seal(new_code, nid, plain),
                    "updated_at": _int(r.get("updated_at")),
                }
            )
        for i in range(0, len(out), 10):
            _post_rows(out[i : i + 10], ignore_dup=True)
        if out and len(_sb_all(new_sid)) < len(out):
            return {"ok": False, "skipped": 0}
        if failed == 0 and rows:
            _sb_delete_sid(old_sid, ids=[str(r.get("id")) for r in rows])
        return {"ok": True, "skipped": failed}
    except Exception as e:
        _log(f"migration failed: {e}")
        return {"ok": False, "skipped": 0}


def _finish_switch(conn, new_code, skipped, clear_legacy=False, drop_outbox=False):
    global _last_pull_ts
    _set_meta(conn, "sync_code_v2", new_code)
    conn.execute("DELETE FROM meta WHERE key = 'mig_pending_v2'")
    conn.execute("DELETE FROM meta WHERE key LIKE 'rdpush:%'")  # rd rows are rebuilt under the new code
    _set_meta(conn, "mig_skipped", skipped)
    _set_meta(conn, "last_pull_at", 0)
    _set_meta(conn, "pull_open_fail", 0)
    _set_meta(conn, "initial_push_done", 0)  # push_all re-publishes local state under the new code
    if clear_legacy:
        _set_meta(conn, "sync_code", "")
    if drop_outbox:
        conn.execute("DELETE FROM outbox")
        conn.execute("DELETE FROM pcs")  # new secret: every PC must pair again
    conn.commit()
    _last_pull_ts = 0.0


def get_sync_code(conn):
    global _mig_retry_at, _mig_thread
    code = _get_meta(conn, "sync_code_v2")
    if valid_code(code):
        return code
    with _mig_lock:
        code = _get_meta(conn, "sync_code_v2")
        if valid_code(code):
            return code
        pending = _get_meta(conn, "mig_pending_v2")
        if not valid_code(pending):
            pending = gen_code()
            _set_meta(conn, "mig_pending_v2", pending)
            conn.commit()
        legacy = _get_meta(conn, "sync_code")
        if not legacy or legacy in LEGACY_SHARED:
            _finish_switch(conn, pending, 0, clear_legacy=True)
            return pending
        if time.time() >= _mig_retry_at:
            # copying may take long; requests continue under the pending code meanwhile
            _mig_retry_at = float("inf")
            _mig_thread = threading.Thread(target=_migrate_legacy_bg, args=(legacy, pending), daemon=True)
            _mig_thread.start()
        return pending


def _migrate_legacy_bg(legacy, pending):
    global _mig_retry_at
    res = _migrate(legacy, True, pending)
    with _mig_lock, db() as conn:
        if res["ok"] and _get_meta(conn, "mig_pending_v2") == pending:
            _finish_switch(conn, pending, res["skipped"], clear_legacy=res["skipped"] == 0)
            _mig_retry_at = 0.0
        else:
            _mig_retry_at = time.time() + 30


def _sync_state(conn):
    return {
        "pair_active": get_sync_code(conn) != "" and bool(_pair_load(conn)),
        "last_pull_at": _int(_get_meta(conn, "last_pull_at", "0")),
        "mig_skipped": _int(_get_meta(conn, "mig_skipped", "0")),
        "pull_open_fail": _int(_get_meta(conn, "pull_open_fail", "0")),
        "crypto_ok": crypto_ok(),
        "outbox": conn.execute("SELECT COUNT(*) AS c FROM outbox").fetchone()["c"],
    }


# ------------------------------------------------------------------ shared row helpers
_MIME_RE = re.compile(r"^[A-Za-z0-9][\w.+-]*/[\w.+-]+$")


INLINE_MIMES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/heic"}


def _serve_blob(raw, mime, name, inline):
    """Only passive image types are shown inline; anything else is a nosniff octet-stream download."""
    mime = _safe_mime(mime).lower()
    ok = mime in INLINE_MIMES
    headers = {"X-Content-Type-Options": "nosniff"}
    if inline and ok:
        headers["Cache-Control"] = "public, max-age=31536000"
    else:
        headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(name or "file", safe="")
    return Response(raw, mimetype=mime if ok else "application/octet-stream", headers=headers)


def _safe_mime(m, default="application/octet-stream"):
    m = str(m or "")
    return m if _MIME_RE.match(m) else default


def _b64_decode(s, cap):
    """-> (raw, err) with err in (None, 'invalid', 'too_large')."""
    s = re.sub(r"\s+", "", str(s or ""))
    if len(s) > cap * 4 // 3 + 8:
        return None, "too_large"
    try:
        raw = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        return None, "invalid"
    if len(raw) > cap:
        return None, "too_large"
    return raw, None


def _clean_file(f):
    if not isinstance(f, dict) or not f.get("id"):
        return None
    return {
        "id": str(f["id"]),
        "name": str(f.get("name") or "")[:200],
        "size": _int(f.get("size")),
        "mime": str(f.get("mime") or "application/octet-stream")[:100],
    }


def _file_json(f):
    f = _clean_file(f)
    return json.dumps(f, ensure_ascii=False) if f else ""


def _loads(s, default):
    try:
        v = json.loads(s) if s else default
        return v if isinstance(v, type(default)) else default
    except Exception:
        return default


def _msg_obj(m):
    obj = {
        "id": m["id"],
        "room_id": m["room_id"],
        "seq": m["seq"],
        "r": m["r"],
        "t": m["t"] or "",
        "at": m["at"],
        "imgs": _loads(m["imgs"], []),
        "react": m["react"] or "",
    }
    f = _loads(m["file"], {})
    if f:
        obj["file"] = f
    return obj


_MSG_COLS = "id, room_id, seq, r, t, at, imgs, react, file"


def _room_obj(rm):
    return {
        "id": rm["id"],
        "title": rm["title"],
        "topic": rm["topic"] or "",
        "at": rm["at"],
        "pinned": bool(rm["pinned"]),
    }


def _remove_attachment(conn, kind, aid):
    """Delete an image/file locally and strip it from messages; bumps affected rooms."""
    table = "images" if kind == "img" else "files"
    rooms = set()
    r = conn.execute(f"SELECT room_id FROM {table} WHERE id = ?", (aid,)).fetchone()
    if r and r["room_id"]:
        rooms.add(r["room_id"])
    conn.execute(f"DELETE FROM {table} WHERE id = ?", (aid,))
    col = "imgs" if kind == "img" else "file"
    for m in conn.execute(
        f"SELECT id, room_id, {col} AS v FROM messages WHERE {col} LIKE ?", (f"%{aid}%",)
    ).fetchall():
        if kind == "img":
            arr = _loads(m["v"], [])
            if aid not in arr:
                continue
            new = json.dumps([x for x in arr if x != aid], ensure_ascii=False)
        else:
            if _loads(m["v"], {}).get("id") != aid:
                continue
            new = ""
        conn.execute(f"UPDATE messages SET {col} = ? WHERE id = ?", (new, m["id"]))
        rooms.add(m["room_id"])
    for rid in rooms:
        _bump(conn, rid)


# ------------------------------------------------------------------ pull (section 5)
def _apply_hb(conn, suffix, d, ts, now_ms):
    """PC heartbeat -> pcs table. A PC without pc_id (1.2.0) is the legacy entry pc_id ''."""
    if d.get("client") != "pc":
        return
    pc_id = d.get("pc_id")
    if pc_id is None:
        pc_id = ""
    elif not isinstance(pc_id, str) or not PC_ID_RE.match(pc_id) or suffix not in ("pc", f"pc:{pc_id}"):
        return
    if pc_id and _dead(conn, f"pc:{pc_id}"):  # kicked ids are dead for good (the PC makes a new id)
        return
    if pc_id and suffix == "pc":  # a new PC wrote the legacy row: the unknown-PC entry is obsolete
        conn.execute("DELETE FROM pcs WHERE pc_id = ''")
    name = d.get("name")
    name = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", name).strip()[:40] if isinstance(name, str) else ""
    conn.execute(
        "INSERT INTO pcs (pc_id, name, last_seen, seen_at, off) VALUES (?, ?, ?, ?, ?) ON CONFLICT(pc_id) DO UPDATE SET "
        "name = CASE WHEN excluded.last_seen >= pcs.last_seen THEN excluded.name ELSE pcs.name END, "
        "seen_at = CASE WHEN excluded.last_seen > pcs.last_seen THEN excluded.seen_at ELSE pcs.seen_at END, "  # phone clock
        "off = CASE WHEN excluded.last_seen > pcs.last_seen THEN excluded.off ELSE pcs.off END, "  # PC quit signal
        "last_seen = MAX(pcs.last_seen, excluded.last_seen)",
        (pc_id, name, ts, now_ms, 1 if d.get("off") is True else 0),
    )


def _apply_row(conn, code, sid, row, now_ms):
    """Apply one remote row idempotently. Returns False if the row could not be opened/parsed."""
    rid = str(row.get("id") or "")
    parts = rid.split(":", 2)
    if len(parts) < 3 or parts[1] != sid:
        return False
    plain = open_(code, rid, row.get("data"))
    if plain is None:
        return False
    try:
        d = json.loads(plain)
    except Exception:
        return False
    if not isinstance(d, dict):
        return False
    kind, suffix = parts[0], parts[2]
    ts = _int(row.get("updated_at"))
    if kind == "hb":
        _apply_hb(conn, suffix, d, ts, now_ms)
        return True
    if kind == "kick":  # a command for PCs only, never applied by the phone
        return True
    if kind == "rd":  # PC read marker (12.1): only ever raises read_at
        rm = str(d.get("room_id") or "")
        if d.get("client") == "pc" and rm and suffix == f"{rm}:pc" and not _dead(conn, rm):
            conn.execute(
                "INSERT INTO pc_reads (room_id, read_at) VALUES (?, ?) "
                "ON CONFLICT(room_id) DO UPDATE SET read_at = MAX(read_at, excluded.read_at)",
                (rm, min(max(_int(d.get("at")), 0), 2**62)),  # clamp: sqlite INTEGER is 64-bit
            )
        return True
    if kind == "del":
        dk, tid = d.get("kind"), str(d.get("id") or "")
        if dk not in ("room", "msg", "img", "file") or not tid or suffix != f"{dk}:{tid}":
            return True
        _tomb(conn, dk, tid)
        if dk == "msg":
            m = conn.execute("SELECT room_id FROM messages WHERE id = ?", (tid,)).fetchone()
            if m:
                conn.execute("DELETE FROM messages WHERE id = ?", (tid,))
                _bump(conn, m["room_id"])
        elif dk == "room":
            for t in ("messages", "images", "files"):
                conn.execute(f"DELETE FROM {t} WHERE room_id = ?", (tid,))
            for t in ("reads", "pc_reads", "typing"):
                conn.execute(f"DELETE FROM {t} WHERE room_id = ?", (tid,))
            conn.execute("DELETE FROM rooms WHERE id = ?", (tid,))
        else:
            _remove_attachment(conn, dk, tid)
        return True
    if str(d.get("id") or "") != suffix:
        return kind not in ("room", "msg", "img", "file")
    if kind == "room" and d.get("title"):
        if _dead(conn, suffix):
            return True
        ex = conn.execute("SELECT title, topic, pinned FROM rooms WHERE id = ?", (suffix,)).fetchone()
        title, topic, pinned = str(d["title"]), str(d.get("topic") or ""), 1 if d.get("pinned") else 0
        if not ex:
            conn.execute(
                "INSERT INTO rooms (id, title, topic, at, pinned) VALUES (?, ?, ?, ?, ?)",
                (suffix, title, topic, _int(d.get("at"), ts), pinned),
            )
            _bump(conn, suffix)
        else:
            conn.execute(
                "UPDATE rooms SET title = ?, topic = ?, pinned = ?, at = MAX(at, ?) WHERE id = ?",
                (title, topic, pinned, _int(d.get("at")), suffix),
            )
            if (ex["title"], ex["topic"] or "", ex["pinned"] or 0) != (title, topic, pinned):
                _bump(conn, suffix)
    elif kind == "msg" and d.get("room_id"):
        room_id = str(d["room_id"])
        if _dead(conn, suffix) or _dead(conn, room_id):
            return True
        imgs = json.dumps(d["imgs"] if isinstance(d.get("imgs"), list) else [], ensure_ascii=False)
        fj = _file_json(d.get("file"))
        t, react = str(d.get("t") or ""), str(d.get("react") or "")
        ex = conn.execute("SELECT t, react, imgs, file FROM messages WHERE id = ?", (suffix,)).fetchone()
        if ex:  # row is the current state: overwrite content, keep local seq
            if (ex["t"] or "", ex["react"] or "", ex["imgs"] or "[]", ex["file"] or "") != (t, react, imgs, fj):
                conn.execute(
                    "UPDATE messages SET t = ?, react = ?, imgs = ?, file = ? WHERE id = ?",
                    (t, react, imgs, fj, suffix),
                )
                _bump(conn, room_id)
        else:
            r = d.get("r") if d.get("r") in ("u", "a") else "u"
            mat = _int(d.get("at"), ts)
            seq = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS m FROM messages WHERE room_id = ?", (room_id,)
            ).fetchone()["m"] + 1
            conn.execute(
                "INSERT OR IGNORE INTO messages (id, room_id, seq, r, t, at, imgs, react, file) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (suffix, room_id, seq, r, t, mat, imgs, react, fj),
            )
            conn.execute("UPDATE rooms SET at = MAX(at, ?) WHERE id = ?", (mat, room_id))
            if r == "u" and (now_ms - mat) < 90000:
                conn.execute(
                    "INSERT INTO typing (room_id, until) VALUES (?, ?) "
                    "ON CONFLICT(room_id) DO UPDATE SET until = excluded.until",
                    (room_id, mat + 90000),
                )
            elif r == "a":
                conn.execute("DELETE FROM typing WHERE room_id = ?", (room_id,))
            _bump(conn, room_id)
    elif kind in ("img", "file") and d.get("b64"):
        if _dead(conn, suffix):
            return True
        table = "images" if kind == "img" else "files"
        if conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (suffix,)).fetchone():
            return True
        raw, err = _b64_decode(d["b64"], MAX_IMG_BYTES if kind == "img" else MAX_FILE_BYTES)
        if err:
            return True  # unusable payload: skipped, not an open failure
        room_id = str(d.get("room_id") or "")
        at = _int(d.get("at"), ts)
        if kind == "img":
            conn.execute(
                "INSERT OR IGNORE INTO images (id, room_id, mime, data, size, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (suffix, room_id, _safe_mime(d.get("mime"), "image/jpeg"), raw, len(raw), at),
            )
        else:
            conn.execute(
                "INSERT OR IGNORE INTO files (id, room_id, name, mime, data, size, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (suffix, room_id, str(d.get("name") or "")[:200], _safe_mime(d.get("mime")), raw, len(raw), at),
            )
        if room_id:
            _bump(conn, room_id)
    return True


def pull_from_supabase(conn, force=False, wait=0):
    global _last_pull_ts
    if not force and (time.time() - _last_pull_ts) < 1.5:
        return
    if not _pull_lock.acquire(timeout=wait):  # wait > 0: bounded wait for a running pull
        return
    try:
        _last_pull_ts = time.time()
        _ensure_flusher()
        flush_outbox()
        _pair_maintenance(conn, block=False)
        code = get_sync_code(conn)
        sid = sid_of(code)
        last = _int(_get_meta(conn, "last_pull_at", "0"))
        max_ts = last
        cur_ts, cur_id = max(0, last - PULL_OVERLAP_MS), ""
        fails = 0
        got_page = False
        for _ in range(MAX_PAGES):
            try:
                rows = _sb_page(sid, cur_ts, cur_id)
            except Exception as e:
                _log(f"pull failed: {e}")
                break
            got_page = True
            if not rows:
                break
            now_ms = _now_ms()
            with _seq_lock:
                for row in rows:
                    max_ts = max(max_ts, _int(row.get("updated_at")))
                    if not _apply_row(conn, code, sid, row, now_ms):
                        fails += 1
                if max_ts > last:
                    _set_meta(conn, "last_pull_at", max_ts)
                conn.commit()
            cur_ts, cur_id = _int(rows[-1].get("updated_at")), str(rows[-1].get("id") or "")
            if len(rows) < PAGE_SIZE:
                break
        if got_page:
            _set_meta(conn, "pull_open_fail", fails)
            conn.commit()
            if fails:
                _log(f"{fails} rows could not be opened (check the pairing code)")
    finally:
        _pull_lock.release()


_pull_thread = None
_kick_lock = threading.Lock()


def _bg_pull():
    try:
        with db() as c:
            pull_from_supabase(c)
    except Exception as e:
        _log(f"background pull failed: {e}")


def kick_pull():
    """Start one background pull (no-op while one runs or inside the 1.5 s throttle); never raises."""
    global _pull_thread
    try:
        with _kick_lock:
            if (_pull_thread and _pull_thread.is_alive()) or time.time() - _last_pull_ts < 1.5:
                return
            _pull_thread = threading.Thread(target=_bg_pull, daemon=True)
            _pull_thread.start()
    except Exception as e:
        _log(f"kick_pull failed: {e}")


# ------------------------------------------------------------------ push all
def push_all_to_supabase(conn):
    code = get_sync_code(conn)
    specs = []
    for rm in conn.execute("SELECT id, title, topic, at, pinned FROM rooms").fetchall():
        specs.append(("room", rm["id"], _room_obj(rm), rm["at"] or _now_ms()))
    for m in conn.execute(f"SELECT {_MSG_COLS} FROM messages").fetchall():
        specs.append(("msg", m["id"], _msg_obj(m), m["at"] or _now_ms()))
    for im in conn.execute("SELECT id, room_id, mime, data, created_at FROM images").fetchall():
        obj = {
            "id": im["id"],
            "room_id": im["room_id"] or "",
            "mime": im["mime"],
            "b64": base64.b64encode(bytes(im["data"])).decode("ascii"),
            "at": im["created_at"],
        }
        specs.append(("img", im["id"], obj, im["created_at"] or _now_ms()))
    for f in conn.execute("SELECT id, room_id, name, mime, data, size, created_at FROM files").fetchall():
        obj = {
            "id": f["id"],
            "room_id": f["room_id"] or "",
            "name": f["name"],
            "mime": f["mime"],
            "size": f["size"],
            "b64": base64.b64encode(bytes(f["data"])).decode("ascii"),
            "at": f["created_at"],
        }
        specs.append(("file", f["id"], obj, f["created_at"] or _now_ms()))
    for t in conn.execute("SELECT id, kind, at FROM tombstones").fetchall():  # same shape as _push_del
        if t["kind"] in ("room", "msg", "img", "file"):
            specs.append(("del", f"{t['kind']}:{t['id']}", {"kind": t["kind"], "id": t["id"]}, t["at"] or _now_ms()))
    for i in range(0, len(specs), 10):
        push_rows(code, specs[i : i + 10], ignore_dup=True)  # never overwrite rows already in the cloud
    _set_meta(conn, "initial_push_done", "1")
    conn.commit()
    return len(specs)


def _push_del(code, kind, tid):
    push_rows(code, [("del", f"{kind}:{tid}", {"kind": kind, "id": tid}, _now_ms())])


def _push_msg(code, mid):
    with db() as c:
        m = c.execute(f"SELECT {_MSG_COLS} FROM messages WHERE id = ?", (mid,)).fetchone()
    if m:
        push_rows(code, [("msg", mid, _msg_obj(m), _now_ms())])


def uid():
    return request.headers.get("X-User") or "owner"


# ------------------------------------------------------------------ sync endpoints
@app.get("/api/load")
def load():
    try:
        with db() as conn:
            state = _sync_state(conn)
            _ensure_flusher()
            if _get_meta(conn, "initial_push_done") != "1":
                def _bg():
                    try:
                        with db() as c2:
                            push_all_to_supabase(c2)
                    except Exception as e:
                        _log(f"push_all failed: {e}")
                threading.Thread(target=_bg, daemon=True).start()
            else:
                pull_from_supabase(conn)
        return jsonify(ok=True, **state)
    except Exception as e:
        _log(f"load failed: {e}")
        return jsonify(ok=False, error="load_failed", detail=str(e)[:200]), 500


@app.get("/api/sync/info")
def sync_info():
    with db() as conn:
        return jsonify(ok=True, **_sync_state(conn))


@app.post("/api/sync/push_all")
def sync_push_all():
    try:
        with db() as conn:
            cnt = push_all_to_supabase(conn)
        return jsonify(ok=True, pushed=cnt)
    except Exception as e:
        _log(f"push_all failed: {e}")
        return jsonify(ok=False, error="push_failed", detail=str(e)[:200]), 500


@app.post("/api/sync/new_code")
def sync_new_code():
    try:
        with db() as conn:
            old = get_sync_code(conn)
            with _pull_lock, _mig_lock:
                new = gen_code()
                _set_meta(conn, "mig_pending_v2", new)
                conn.commit()
                flush_outbox()
                res = _migrate(old, False, new)
                if not res["ok"]:
                    return jsonify(ok=False, error="migrate_failed"), 500
                _finish_switch(conn, new, res["skipped"], drop_outbox=True)
                _post_rvk(old)  # after _migrate deleted the old rows, so the rvk row survives
            return jsonify(ok=True, **_sync_state(conn))
    except Exception as e:
        _log(f"new_code failed: {e}")
        return jsonify(ok=False, error="new_code_failed", detail=str(e)[:200]), 500


def valid_pickle_name(v):
    """Returns the stripped name, or None when it is not a plain 1..30 char name."""
    if not isinstance(v, str):
        return None
    v = v.strip()
    if not 1 <= len(v) <= 30 or any(unicodedata.category(ch).startswith("C") or ch in ".?!。？！．" for ch in v):
        return None
    if v in ("네 이름", "이름"):  # the request's placeholder sent back literally
        return None
    return v


def _push_prof(code, name):
    push_rows(code, [("prof", "pickle", {"name": name, "at": _now_ms()}, _now_ms())])


@app.post("/api/profile")
def set_profile():
    body = request.get_json(silent=True)
    name = valid_pickle_name(body.get("name") if isinstance(body, dict) else None)
    if name is None:
        return jsonify(ok=False, error="invalid_name"), 400
    with db() as conn:
        if name == _get_meta(conn, "pickle_name"):
            return jsonify(ok=True, changed=False)
        _set_meta(conn, "pickle_name", name)
        conn.commit()
        code = get_sync_code(conn)
    try:
        _push_prof(code, name)
    except Exception as e:  # the name is saved; pairing "done" pushes it again
        _log(f"prof push failed: {e}")
    return jsonify(ok=True, changed=True)


def _pcs_view(conn):
    rows = conn.execute("SELECT pc_id, name, last_seen, seen_at, off FROM pcs ORDER BY seen_at DESC, last_seen DESC")
    return [{"pc_id": r["pc_id"], "name": r["name"], "last_seen": r["last_seen"], "seen_at": r["seen_at"],
             "off": bool(r["off"]), "legacy": not r["pc_id"]} for r in rows]


@app.get("/api/pcs")
def list_pcs():
    with db() as conn:
        try:
            pull_from_supabase(conn)
        except Exception as e:
            _log(f"pcs pull failed: {e}")
        return jsonify(pcs=_pcs_view(conn), now=_now_ms(), pickle_name=_get_meta(conn, "pickle_name") or None)


@app.post("/api/pcs/kick")
def kick_pc():
    pc_id = (request.get_json(silent=True) or {}).get("pc_id")
    if not isinstance(pc_id, str) or not PC_ID_RE.match(pc_id):
        return jsonify(ok=False, error="bad_pc_id"), 400
    with db() as conn:
        if not conn.execute("SELECT 1 FROM pcs WHERE pc_id = ?", (pc_id,)).fetchone():
            return jsonify(ok=False, error="unknown_pc"), 404
        code = get_sync_code(conn)
        now = _now_ms()
        if push_rows(code, [("kick", pc_id, {"pc_id": pc_id, "at": now}, now)]) == "rejected":
            return jsonify(ok=False, error="kick_rejected"), 502
        _tomb(conn, "pc", f"pc:{pc_id}")
        conn.execute("DELETE FROM pcs WHERE pc_id = ?", (pc_id,))
        conn.commit()
        _sb_delete_sid(sid_of(code), ids=[f"hb:{sid_of(code)}:pc:{pc_id}"])
    return jsonify(ok=True)


@app.get("/api/sync/watch")
def sync_watch():
    # for the Pickle watcher script: sid and the publishable key only, never the secret
    with db() as conn:
        code = get_sync_code(conn)
        return jsonify(sid=sid_of(code) if code else "", sb_url=SUPABASE_URL, sb_key=SUPABASE_KEY)


def _post_rvk(old):
    rid = f"rvk:{sid_of(old)}:0"
    row = {"id": rid, "sync_code": sid_of(old), "kind": "rvk", "updated_at": _now_ms(),
           "data": seal(old, rid, json.dumps({"at": _now_ms()}))}
    _sb_upsert_sync([row])  # already sealed, so a network failure just queues it


# ------------------------------------------------------------------ pairing (protocol v2, section 10)
PAIR_ROTATE_S = 60
PAIR_WAIT_S = 60
PAIR_REJECT_HOLD_S = 10
PAIR_STALE_S = 30
PAIR_LATE_S = 90
_pair_lock = threading.Lock()
_pair_started = set()


@functools.lru_cache(maxsize=8)
def pair_key(t):
    return hashlib.pbkdf2_hmac("sha256", t.encode(), b"pickle-subchat-pair", 100000, 32)


def pair_sid(t):  # derived from the slow key, so a sid alone gives no cheap way to test guesses of t
    return "p2_" + hashlib.sha256(pair_key(t)).hexdigest()[:40]


def _pair_row(t, kind, suffix, obj):
    ps = pair_sid(t)
    rid = f"{kind}:{ps}:{suffix}"
    return {"id": rid, "sync_code": ps, "kind": kind, "updated_at": _now_ms(),
            "data": _seal_k(pair_key(t), rid, json.dumps(obj))}


def _pair_load(conn):
    return _loads(_get_meta(conn, "pair_state"), {})


def _pair_save(conn, st):
    _set_meta(conn, "pair_state", json.dumps(st) if st else "")
    conn.commit()


def _pair_cleanup_get(conn):
    out = []
    for e in _loads(_get_meta(conn, "pair_cleanup"), []):
        e = {"ps": e, "due": 0} if isinstance(e, str) else e
        if isinstance(e, dict) and e.get("ps"):
            out.append({"ps": str(e["ps"]), "due": float(e.get("due") or 0)})
    return out


def _pair_cleanup_set(conn, lst):
    _set_meta(conn, "pair_cleanup", json.dumps(lst))
    conn.commit()


def _pair_drop(conn, ps):
    """Delete a pair sid's rows now and again ~90 s later (late pack/orphan preq); a failed delete retries at each pull."""
    now = time.time()
    extra = []
    try:
        _sb_delete_sid(ps, strict=True)
    except Exception:
        extra = [{"ps": ps, "due": now}]
    _pair_cleanup_set(conn, _pair_cleanup_get(conn) + extra + [{"ps": ps, "due": now + PAIR_LATE_S}])


def _pair_maintenance(conn, block=True):
    """Retry failed deletions; drop a pairing nobody polled for 30 s (also covers a restart)."""
    if not _pair_lock.acquire(blocking=block):
        return
    try:
        now = time.time()
        lst = _pair_cleanup_get(conn)
        left = []
        for e in lst:
            if e["due"] <= now:
                try:
                    _sb_delete_sid(e["ps"], strict=True)
                    continue
                except Exception:
                    pass
            left.append(e)
        if left != lst:
            _pair_cleanup_set(conn, left)
        st = _pair_load(conn)
        if st and time.time() - st.get("polled_at", st.get("started_at", 0)) > PAIR_STALE_S:
            _pair_drop(conn, pair_sid(st["t"]))
            _pair_save(conn, {})
    except Exception as e:
        _log(f"pair maintenance failed: {e}")
    finally:
        _pair_lock.release()


@app.before_request
def _pair_boot():
    if DB_PATH in _pair_started:
        return
    _pair_started.add(DB_PATH)
    with db() as conn:
        _pair_maintenance(conn)


def _pair_issue(conn, old_t=""):
    """New temp code: post its pready first, then delete the previous code's rows."""
    t = gen_code(8)
    _post_rows([_pair_row(t, "pready", "0", {"exp": _now_ms() + PAIR_ROTATE_S * 1000})])
    if old_t:
        _pair_drop(conn, pair_sid(old_t))
    now = time.time()
    _pair_save(conn, {"t": t, "state": "waiting", "started_at": now, "polled_at": now})
    return t


def _pair_end(conn, st, reason):
    _pair_drop(conn, pair_sid(st["t"]))
    _pair_save(conn, {})
    return {"state": "ended", "reason": reason}


def _pair_view(st):
    out = {"state": st.get("state")}
    if out["state"] == "waiting":
        out["code"] = st["t"]
        out["expires_in"] = max(0, int(st["started_at"] + PAIR_ROTATE_S - time.time()))
    elif out["state"] == "request":
        out["name"] = st.get("name", "")
    return out


def _pub_ok(p):
    try:
        return len(base64.b64decode(str(p), validate=True)) == 32
    except Exception:
        return False


def _pair_step(conn):
    st = _pair_load(conn)
    if not st:
        return {"state": "idle"}
    now = time.time()
    t = st["t"]
    ps, key = pair_sid(t), pair_key(t)
    if now - st.get("polled_at", st.get("started_at", 0)) > PAIR_STALE_S:
        _pair_drop(conn, ps)
        _pair_save(conn, {})
        return {"state": "idle"}
    st["polled_at"] = now
    _pair_save(conn, st)
    try:
        rows = _sb_all(ps)
    except Exception as e:
        _log(f"pair status read failed: {e}")
        return dict(_pair_view(st), network=True)
    preqs, packs = {}, set()
    for r in rows:
        rid = str(r.get("id") or "")
        parts = rid.split(":", 2)
        plain = _open_k(key, rid, r.get("data")) if len(parts) == 3 and parts[1] == ps else None
        if plain is None:
            continue
        d = _loads(plain, {})
        if parts[0] == "preq" and d.get("nonce") == parts[2] and _pub_ok(d.get("pub")):
            preqs[parts[2]] = {"name": str(d.get("name") or "")[:40], "nonce": parts[2], "pub": d["pub"]}
        elif parts[0] == "pack":
            packs.add(parts[2])
    if len(preqs) >= 2 and st.get("state") in ("waiting", "request"):
        return _pair_end(conn, st, "multi")
    s = st.get("state")
    if s == "waiting":
        if preqs:
            (p,) = preqs.values()
            st.update(state="request", name=p["name"], nonce=p["nonce"], pub=p["pub"], at=now)
            _pair_save(conn, st)
        elif now >= st["started_at"] + PAIR_ROTATE_S:
            try:
                _pair_issue(conn, t)
            except Exception as e:
                _log(f"pair rotation failed: {e}")
                return dict(_pair_view(st), network=True)
            return _pair_view(_pair_load(conn))
    elif s == "request":
        if now - st["at"] > PAIR_WAIT_S:
            return _pair_end(conn, st, "timeout")
    elif s == "approved":
        if st["nonce"] in packs:
            name = _get_meta(conn, "pickle_name")
            if name:
                try:
                    _push_prof(get_sync_code(conn), name)  # a newly paired PC or new sid needs the name too
                except Exception as e:
                    _log(f"prof push failed: {e}")
            return _pair_end(conn, st, "done")
        if now - st["answered_at"] > PAIR_WAIT_S:
            return _pair_end(conn, st, "unconfirmed")
    elif s == "rejecting":
        if now - st["answered_at"] >= PAIR_REJECT_HOLD_S:
            return _pair_end(conn, st, "rejected")
    return _pair_view(st)


@app.post("/api/pair/start")
def pair_start():
    if not crypto_ok():
        return jsonify(ok=False, error="crypto_missing"), 500
    with _pair_lock, db() as conn:
        try:
            t = _pair_issue(conn, _pair_load(conn).get("t", ""))
        except Exception as e:
            _log(f"pair start failed: {e}")
            return jsonify(ok=False, error="network"), 502
    return jsonify(ok=True, code=t, expires_in=PAIR_ROTATE_S)


@app.get("/api/pair/status")
def pair_status():
    with _pair_lock, db() as conn:
        return jsonify(ok=True, **_pair_step(conn))


@app.post("/api/pair/answer")
def pair_answer():
    approve = bool((request.get_json(silent=True) or {}).get("approve"))
    with _pair_lock, db() as conn:
        st = _pair_load(conn)
        if st.get("state") != "request" or time.time() - st["at"] > PAIR_WAIT_S:
            return jsonify(ok=False, error="no_request"), 409
        t, nonce, ps = st["t"], st["nonce"], pair_sid(st["t"])
        try:
            if approve:
                from cryptography.hazmat.primitives import hashes, serialization
                from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                from cryptography.hazmat.primitives.kdf.hkdf import HKDF

                priv = X25519PrivateKey.generate()
                shared = priv.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(st["pub"])))
                k = HKDF(algorithm=hashes.SHA256(), length=32, salt=ps.encode(), info=b"pickle-subchat-pair-v1").derive(shared)
                iv = os.urandom(12)
                box = base64.b64encode(iv + AESGCM(k).encrypt(iv, get_sync_code(conn).encode(), nonce.encode())).decode()
                eph = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
                obj = {"ok": True, "eph": base64.b64encode(eph).decode(), "box": box}
            else:
                obj = {"ok": False}
            _post_rows([_pair_row(t, "pres", nonce, obj)])
        except Exception as e:
            _log(f"pair answer failed: {e}")
            return jsonify(ok=False, error="answer_failed"), 502
        st.update(state="approved" if approve else "rejecting", answered_at=time.time())
        _pair_save(conn, st)
    return jsonify(ok=True)


@app.post("/api/pair/cancel")
def pair_cancel():
    with _pair_lock, db() as conn:
        st = _pair_load(conn)
        if st:
            _pair_drop(conn, pair_sid(st["t"]))
            _pair_save(conn, {})
    return jsonify(ok=True)


# ------------------------------------------------------------------ rooms
@app.get("/api/rooms")
def list_rooms():
    user = uid()
    with db() as conn:
        pull_from_supabase(conn)
        rows = conn.execute(
            "SELECT id, title, topic, at, pinned, COALESCE(rev, 0) AS rev FROM rooms ORDER BY pinned DESC, at DESC"
        ).fetchall()
        out = []
        for row in rows:
            rid = row["id"]
            last = conn.execute(
                "SELECT r, t, imgs, file, at FROM messages WHERE room_id = ? ORDER BY seq DESC, at DESC LIMIT 1",
                (rid,),
            ).fetchone()
            rd = conn.execute(
                "SELECT read_at FROM reads WHERE user_id = ? AND room_id = ?", (user, rid)
            ).fetchone()
            pc = conn.execute("SELECT read_at FROM pc_reads WHERE room_id = ?", (rid,)).fetchone()
            read_at = max(rd["read_at"] if rd else 0, pc["read_at"] if pc else 0)
            unread_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM messages WHERE room_id = ? AND r = 'a' AND at > ?",
                (rid, read_at),
            ).fetchone()
            last_text, last_r, last_at = "", "", row["at"]
            if last:
                last_r, last_at = last["r"], last["at"]
                if last["t"]:
                    last_text = last["t"]
                elif _loads(last["imgs"], []):
                    last_text = "사진"
                elif _loads(last["file"], {}):
                    last_text = "파일"
            out.append(
                {
                    "id": rid,
                    "title": row["title"],
                    "topic": row["topic"] or "",
                    "at": row["at"],
                    "pinned": bool(row["pinned"]),
                    "rev": row["rev"],
                    "last_text": last_text[:120],
                    "last_r": last_r,
                    "last_at": last_at,
                    "unread": unread_row["cnt"] if unread_row else 0,
                }
            )
    return jsonify(rooms=out)


@app.post("/api/rooms")
def upsert_room():
    data = request.get_json(silent=True) or {}
    rid = str(data.get("id") or "").strip()
    title = str(data.get("title") or "").strip()
    if not rid or not title:
        return jsonify(ok=False, error="missing_fields"), 400
    topic = str(data.get("topic") or "").strip()
    pinned = 1 if data.get("pinned") else 0
    now = _int(data.get("at"), _now_ms())
    with db() as conn:
        code = get_sync_code(conn)
        if conn.execute("SELECT id FROM rooms WHERE id = ?", (rid,)).fetchone():
            conn.execute(
                "UPDATE rooms SET title = ?, topic = ?, pinned = ? WHERE id = ?",
                (title, topic, pinned, rid),
            )
            _bump(conn, rid)
        else:
            conn.execute(
                "INSERT INTO rooms (id, title, topic, at, pinned) VALUES (?, ?, ?, ?, ?)",
                (rid, title, topic, now, pinned),
            )
        conn.commit()
    push_rows(
        code,
        [("room", rid, {"id": rid, "title": title, "topic": topic, "at": now, "pinned": bool(pinned)}, _now_ms())],
    )
    return jsonify(ok=True, id=rid)


@app.delete("/api/rooms/<room_id>")
def delete_room(room_id):
    with db() as conn:
        code = get_sync_code(conn)
        for t in ("messages", "images", "files", "reads", "pc_reads", "typing"):
            conn.execute(f"DELETE FROM {t} WHERE room_id = ?", (room_id,))
        conn.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
        _tomb(conn, "room", room_id)
        conn.commit()
    _push_del(code, "room", room_id)
    return jsonify(ok=True)


@app.delete("/api/message/<msg_id>")
def delete_message(msg_id):
    with db() as conn:
        code = get_sync_code(conn)
        row = conn.execute("SELECT room_id FROM messages WHERE id = ?", (msg_id,)).fetchone()
        if not row:
            return jsonify(ok=False, error="not_found"), 404
        conn.execute("DELETE FROM messages WHERE id = ?", (msg_id,))
        _tomb(conn, "msg", msg_id)
        _bump(conn, row["room_id"])
        conn.commit()
    _push_del(code, "msg", msg_id)
    return jsonify(ok=True)


_rd_last = {}  # room_id -> time of the last queued rd post (min 2 s apart)


@app.get("/api/room/<room_id>")
def get_room(room_id):
    t0 = time.time()
    try:
        return _get_room(room_id)
    finally:
        if time.time() - t0 > 0.8:
            _log(f"get_room slow: {int((time.time() - t0) * 1000)} ms")


def _get_room(room_id):
    after_seq = _int(request.args.get("after_seq"), -1)
    user = uid()
    now = _now_ms()
    q = "SELECT id, title, topic, at, pinned, COALESCE(rev, 0) AS rev FROM rooms WHERE id = ?"
    with db() as conn:
        rm = conn.execute(q, (room_id,)).fetchone()
        if rm:
            kick_pull()
        else:  # maybe only in the cloud so far: let a running pull finish, pull once more, then give up
            t = _pull_thread
            if t and t.is_alive():
                t.join(5)
            pull_from_supabase(conn, force=True, wait=5)
            rm = conn.execute(q, (room_id,)).fetchone()
        if not rm:
            return jsonify(ok=False, error="not_found"), 404
        sql = "SELECT id, seq, r, t, at, imgs, react, file FROM messages WHERE room_id = ?"
        args = [room_id]
        if after_seq >= 0:
            sql += " AND seq > ?"
            args.append(after_seq)
        rows = conn.execute(sql + " ORDER BY seq ASC, at ASC", args).fetchall()
        tp = conn.execute("SELECT until FROM typing WHERE room_id = ?", (room_id,)).fetchone()
        is_typing = bool(tp and tp["until"] > now)
        top = max([m["at"] for m in rows if m["r"] == "a"] or [0])  # read up to the newest reply shown, not the phone clock
        try:
            conn.execute(
                "INSERT INTO reads (user_id, room_id, read_at) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, room_id) DO UPDATE SET read_at = MAX(read_at, excluded.read_at)",
                (user, room_id, top),
            )
            conn.commit()
        except sqlite3.OperationalError as e:  # a background pull holds the write lock: skip, the next open retries
            _log(f"reads update skipped: {e}")
        code = get_sync_code(conn)
        sent = _int(_get_meta(conn, f"rdpush:{room_id}", "0"))
    # tell the PC how far Pickle's replies were read (message time, not phone clock); outbox only, never blocks
    if top > sent and time.time() - _rd_last.get(room_id, 0) >= 2:
        _rd_last[room_id] = time.time()
        sid = sid_of(code)
        rid = f"rd:{sid}:{room_id}:mobile"
        try:
            plain = json.dumps({"room_id": room_id, "client": "mobile", "at": top}, ensure_ascii=False)
            _outbox_put({"id": rid, "sync_code": sid, "kind": "rd", "updated_at": now, "data": seal(code, rid, plain)})
        except Exception as e:
            _log(f"rd queue failed: {e}")
        else:
            with db() as conn:  # remembered even if the write is later rejected: no retry loop
                _set_meta(conn, f"rdpush:{room_id}", top)
                conn.commit()
    msgs = []
    for m in rows:
        item = {"id": m["id"], "seq": m["seq"], "r": m["r"], "t": m["t"] or "", "at": m["at"]}
        imgs = _loads(m["imgs"], [])
        if imgs:
            item["imgs"] = imgs
        if m["react"]:
            item["react"] = m["react"]
        f = _loads(m["file"], {})
        if f:
            item["file"] = f
        msgs.append(item)
    room = _room_obj(rm)
    room["rev"] = rm["rev"]
    return jsonify(ok=True, room=room, rev=rm["rev"], msgs=msgs, typing=is_typing)


# ------------------------------------------------------------------ messages
@app.post("/api/message")
def post_message():
    data = request.get_json(silent=True) or {}
    room_id = str(data.get("room_id") or "").strip()
    mid = str(data.get("id") or "").strip()
    r = "a" if str(data.get("r") or "u").strip() == "a" else "u"
    t = str(data.get("t") or "")
    at = _int(data.get("at"), _now_ms())
    imgs = data.get("imgs") if isinstance(data.get("imgs"), list) else []
    fj = _file_json(data.get("file"))
    if not room_id or not mid:
        return jsonify(ok=False, error="missing_fields"), 400
    with db() as conn:
        code = get_sync_code(conn)
        with _seq_lock:
            ex = conn.execute("SELECT seq FROM messages WHERE id = ?", (mid,)).fetchone()
            if ex:  # duplicate send (retry): keep the stored message, no re-push
                return jsonify(ok=True, id=mid, seq=ex["seq"])
            seq = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS m FROM messages WHERE room_id = ?", (room_id,)
            ).fetchone()["m"] + 1
            conn.execute(
                "INSERT INTO messages (id, room_id, seq, r, t, at, imgs, react, file) VALUES (?, ?, ?, ?, ?, ?, ?, '', ?)",
                (mid, room_id, seq, r, t, at, json.dumps(imgs, ensure_ascii=False), fj),
            )
            conn.execute("UPDATE rooms SET at = ? WHERE id = ?", (at, room_id))
            _bump(conn, room_id)
            if r == "u":
                conn.execute(
                    "INSERT INTO typing (room_id, until) VALUES (?, ?) "
                    "ON CONFLICT(room_id) DO UPDATE SET until = excluded.until",
                    (room_id, at + 90000),
                )
            conn.commit()
    _push_msg(code, mid)
    return jsonify(ok=True, id=mid, seq=seq)


@app.post("/api/reply")
def post_reply():
    data = request.get_json(silent=True) or {}
    room_id = str(data.get("room_id") or "").strip()
    mid = str(data.get("id") or "").strip()
    text = str(data.get("text") or "").strip()
    imgs = data.get("imgs") if isinstance(data.get("imgs"), list) else []
    at = _int(data.get("at"), _now_ms())
    if not room_id or not mid or (not text and not imgs):
        return jsonify(ok=False, error="missing_fields"), 400
    with db() as conn:
        code = get_sync_code(conn)
        with _seq_lock:
            ex = conn.execute("SELECT seq FROM messages WHERE id = ?", (mid,)).fetchone()
            if ex:
                seq = ex["seq"]
                conn.execute(
                    "UPDATE messages SET r = 'a', t = ?, at = ?, imgs = ? WHERE id = ?",
                    (text, at, json.dumps(imgs, ensure_ascii=False), mid),
                )
            else:
                seq = conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) AS m FROM messages WHERE room_id = ?", (room_id,)
                ).fetchone()["m"] + 1
                conn.execute(
                    "INSERT INTO messages (id, room_id, seq, r, t, at, imgs, react, file) VALUES (?, ?, ?, 'a', ?, ?, ?, '', '')",
                    (mid, room_id, seq, text, at, json.dumps(imgs, ensure_ascii=False)),
                )
            conn.execute("UPDATE rooms SET at = ? WHERE id = ?", (at, room_id))
            _bump(conn, room_id)
            conn.execute("DELETE FROM typing WHERE room_id = ?", (room_id,))
            conn.commit()
    _push_msg(code, mid)
    return jsonify(ok=True, id=mid, seq=seq)


@app.post("/api/typing")
def set_typing():
    data = request.get_json(silent=True) or {}
    room_id = str(data.get("room_id") or "").strip()
    seconds = _int(data.get("seconds"), 45)
    if not room_id:
        return jsonify(ok=False), 400
    now = _now_ms()
    with db() as conn:
        if seconds <= 0:
            conn.execute("DELETE FROM typing WHERE room_id = ?", (room_id,))
        else:
            conn.execute(
                "INSERT INTO typing (room_id, until) VALUES (?, ?) "
                "ON CONFLICT(room_id) DO UPDATE SET until = excluded.until",
                (room_id, now + seconds * 1000),
            )
        conn.commit()
    return jsonify(ok=True)


@app.post("/api/react")
def react_message():
    data = request.get_json(silent=True) or {}
    mid = str(data.get("id") or "").strip()
    react = str(data.get("react") or "")
    if not mid:
        return jsonify(ok=False), 400
    with db() as conn:
        code = get_sync_code(conn)
        m = conn.execute("SELECT room_id FROM messages WHERE id = ?", (mid,)).fetchone()
        conn.execute("UPDATE messages SET react = ? WHERE id = ?", (react, mid))
        if m:
            _bump(conn, m["room_id"])
        conn.commit()
    if m:
        _push_msg(code, mid)
    return jsonify(ok=True)


# ------------------------------------------------------------------ images
@app.post("/api/image")
def upload_image():
    data = request.get_json(silent=True) or {}
    img_id = str(data.get("id") or "").strip()
    room_id = str(data.get("room_id") or "").strip()
    data_url = str(data.get("data_url") or "")
    if not img_id or not data_url.startswith("data:image/"):
        return jsonify(ok=False, error="invalid_image"), 400
    m = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", data_url, re.DOTALL)
    if not m:
        return jsonify(ok=False, error="invalid_data_url"), 400
    mime = m.group(1)
    raw, err = _b64_decode(m.group(2), MAX_IMG_BYTES)
    if err == "too_large":
        return jsonify(ok=False, error="too_large"), 413
    if err:
        return jsonify(ok=False, error="invalid_base64"), 400
    now = _int(data.get("at"), _now_ms())
    with db() as conn:
        code = get_sync_code(conn)
        conn.execute(
            "INSERT OR REPLACE INTO images (id, room_id, mime, data, size, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (img_id, room_id, mime, raw, len(raw), now),
        )
        conn.commit()
    push_rows(
        code,
        [
            (
                "img",
                img_id,
                {"id": img_id, "room_id": room_id, "mime": mime, "b64": base64.b64encode(raw).decode("ascii"), "at": now},
                _now_ms(),
            )
        ],
    )
    return jsonify(ok=True, id=img_id, size=len(raw))


@app.get("/api/image/<img_id>")
def get_image(img_id):
    with db() as conn:
        row = conn.execute("SELECT mime, data FROM images WHERE id = ?", (img_id,)).fetchone()
    if not row:
        return Response("not found", status=404)
    return _serve_blob(bytes(row["data"]), row["mime"], "image", True)


@app.get("/api/media")
def list_media():
    with db() as conn:
        rows = conn.execute(
            "SELECT i.id, i.room_id, i.size, i.created_at, COALESCE(r.title, '') AS room_title "
            "FROM images i LEFT JOIN rooms r ON i.room_id = r.id ORDER BY i.created_at DESC"
        ).fetchall()
    return jsonify(
        items=[
            {
                "id": r["id"],
                "room_id": r["room_id"],
                "room_title": r["room_title"],
                "size": r["size"],
                "at": r["created_at"],
            }
            for r in rows
        ]
    )


@app.delete("/api/image/<img_id>")
def delete_image(img_id):
    with db() as conn:
        code = get_sync_code(conn)
        _remove_attachment(conn, "img", img_id)
        _tomb(conn, "img", img_id)
        conn.commit()
    _push_del(code, "img", img_id)
    return jsonify(ok=True)


# ------------------------------------------------------------------ files (kind "file")
@app.post("/api/file")
def upload_file():
    data = request.get_json(silent=True) or {}
    fid = str(data.get("id") or "").strip()
    room_id = str(data.get("room_id") or "").strip()
    name = str(data.get("name") or "")[:200]
    data_url = str(data.get("data_url") or "")
    m = re.match(r"^data:([^;,]*)(?:;[^;,]*)*;base64,(.*)$", data_url, re.DOTALL)
    if not fid or not m:
        return jsonify(ok=False, error="invalid_file"), 400
    mime = _safe_mime(m.group(1) or data.get("mime"))
    raw, err = _b64_decode(m.group(2), MAX_FILE_BYTES)
    if err == "too_large":
        return jsonify(ok=False, error="too_large"), 413
    if err:
        return jsonify(ok=False, error="invalid_base64"), 400
    now = _int(data.get("at"), _now_ms())
    with db() as conn:
        code = get_sync_code(conn)
        conn.execute(
            "INSERT OR REPLACE INTO files (id, room_id, name, mime, data, size, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (fid, room_id, name, mime, raw, len(raw), now),
        )
        conn.commit()
    push_rows(
        code,
        [
            (
                "file",
                fid,
                {
                    "id": fid,
                    "room_id": room_id,
                    "name": name,
                    "mime": mime,
                    "size": len(raw),
                    "b64": base64.b64encode(raw).decode("ascii"),
                    "at": now,
                },
                _now_ms(),
            )
        ],
    )
    return jsonify(ok=True, id=fid, size=len(raw))


@app.get("/api/file/<file_id>")
def get_file(file_id):
    with db() as conn:
        row = conn.execute("SELECT name, mime, data FROM files WHERE id = ?", (file_id,)).fetchone()
    if not row:
        return Response("not found", status=404)
    return _serve_blob(bytes(row["data"]), row["mime"], row["name"], False)


JSON_CHUNK_MAX = 96 * 1024  # raw bytes per reply: ~128KB base64, under the 192KB reply cap


def _blob_json(raw, **meta):
    """No ?limit -> whole blob (old callers). With ?offset&limit -> one slice; `size` is always the full length."""
    if request.args.get("limit") is None:
        part = raw
    else:
        off = max(request.args.get("offset", 0, type=int), 0)
        n = min(max(request.args.get("limit", JSON_CHUNK_MAX, type=int), 1), JSON_CHUNK_MAX)
        part = raw[off:off + n]
    return jsonify(**meta, size=len(raw), b64=base64.b64encode(part).decode())


@app.get("/api/image/<img_id>/json")
def get_image_json(img_id):
    with db() as conn:
        row = conn.execute("SELECT mime, data FROM images WHERE id = ?", (img_id,)).fetchone()
    if not row:
        return jsonify(ok=False, error="not_found"), 404
    return _blob_json(bytes(row["data"]), id=img_id, mime=row["mime"])


@app.get("/api/file/<file_id>/json")
def get_file_json(file_id):
    with db() as conn:
        row = conn.execute("SELECT name, mime, data FROM files WHERE id = ?", (file_id,)).fetchone()
    if not row:
        return jsonify(ok=False, error="not_found"), 404
    return _blob_json(bytes(row["data"]), id=file_id, mime=row["mime"], name=row["name"])


@app.delete("/api/file/<file_id>")
def delete_file(file_id):
    with db() as conn:
        code = get_sync_code(conn)
        _remove_attachment(conn, "file", file_id)
        _tomb(conn, "file", file_id)
        conn.commit()
    _push_del(code, "file", file_id)
    return jsonify(ok=True)


@app.get("/api/storage")
def storage_info():
    with db() as conn:
        img = conn.execute("SELECT COALESCE(SUM(size), 0) AS s, COUNT(*) AS c FROM images").fetchone()
        fil = conn.execute("SELECT COALESCE(SUM(size), 0) AS s, COUNT(*) AS c FROM files").fetchone()
        msg_cnt = conn.execute("SELECT COUNT(*) AS c FROM messages").fetchone()["c"]
        room_cnt = conn.execute("SELECT COUNT(*) AS c FROM rooms").fetchone()["c"]
    db_size = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0
    return jsonify(
        db_bytes=db_size,
        image_bytes=img["s"],
        image_count=img["c"],
        file_bytes=fil["s"],
        file_count=fil["c"],
        message_count=msg_cnt,
        room_count=room_cnt,
    )


# ------------------------------------------------------------------ Pickle AI contract (unchanged shape)
@app.get("/api/pending")
def pending_rooms():
    with db() as conn:
        pull_from_supabase(conn, force=True)
        rooms = conn.execute("SELECT id, title FROM rooms").fetchall()
        out = []
        for rm in rooms:
            rid = rm["id"]
            last = conn.execute(
                "SELECT id, r, t, imgs, at FROM messages WHERE room_id = ? ORDER BY seq DESC, at DESC LIMIT 1",
                (rid,),
            ).fetchone()
            if not last or last["r"] != "u":
                continue
            rows = conn.execute(
                "SELECT id, r, t, imgs, file, at FROM messages WHERE room_id = ? ORDER BY seq DESC, at DESC LIMIT 10",
                (rid,),
            ).fetchall()
            trailing = []
            for row in rows:
                if row["r"] != "u":
                    break
                trailing.append(
                    {"id": row["id"], "t": row["t"] or "", "imgs": _loads(row["imgs"], []),
                     "file": _loads(row["file"], {}), "at": row["at"]}
                )
            trailing.reverse()
            out.append({"room_id": rid, "title": rm["title"], "messages": trailing})
    return jsonify(pending=out)


@app.post("/api/migrate_batch")
def migrate_batch():
    data = request.get_json(silent=True) or {}
    rooms = data.get("rooms") or []
    msgs = data.get("messages") or []
    reads = data.get("reads") or []
    user = uid()
    with db() as conn:
        for rm in rooms:
            conn.execute(
                "INSERT OR IGNORE INTO rooms (id, title, topic, at, pinned) VALUES (?, ?, ?, ?, ?)",
                (rm["id"], rm.get("title") or "방", rm.get("topic") or "", _int(rm.get("at")), 1 if rm.get("pinned") else 0),
            )
        for m in msgs:
            conn.execute(
                "INSERT OR IGNORE INTO messages (id, room_id, seq, r, t, at, imgs, react, file) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '')",
                (
                    m["id"],
                    m["room_id"],
                    _int(m.get("seq")),
                    m.get("r") or "u",
                    m.get("t") or "",
                    _int(m.get("at")),
                    json.dumps(m.get("imgs") or [], ensure_ascii=False),
                    m.get("react") or "",
                ),
            )
        for rd in reads:
            conn.execute(
                "INSERT OR IGNORE INTO reads (user_id, room_id, read_at) VALUES (?, ?, ?)",
                (user, rd["room_id"], _int(rd.get("read_at"))),
            )
        conn.commit()
    return jsonify(ok=True)


# ------------------------------------------------------------------ update check
def _fetch_latest():
    """Latest version string from VERSION_URL, or None on any failure/bad body."""
    try:
        req = urllib.request.Request(VERSION_URL, headers={"User-Agent": "PickleSubChat/" + APP_VERSION})
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read(64)
        line = raw.decode("ascii").splitlines()[0].strip()
        if re.fullmatch(r"\d+\.\d+\.\d+", line):
            return line
        _log("update check: bad version body")
    except Exception as e:
        _log(f"update check failed: {type(e).__name__}")
    return None


@app.get("/api/update/check")
def api_update_check():
    force = request.args.get("force") == "1"
    now = _now_ms()
    fail = jsonify(ok=False, error="check_failed", current=APP_VERSION)

    def good(latest, at):
        newer = tuple(int(x) for x in latest.split(".")) > tuple(int(x) for x in APP_VERSION.split("."))
        return jsonify(ok=True, current=APP_VERSION, latest=latest, newer=newer, checked_at=at)

    with db() as conn:
        latest = _get_meta(conn, "upd_latest")
        at = _int(_get_meta(conn, "upd_at"))
        fail_at = _int(_get_meta(conn, "upd_fail_at"))
    if not force:
        if latest and 0 <= now - at < UPDATE_CACHE_SEC * 1000:
            return good(latest, at)
        if fail_at and 0 <= now - fail_at < 3600 * 1000:
            return fail
    latest = _fetch_latest()  # network outside the db connection
    with db() as conn:
        if latest is None:
            if not force:
                _set_meta(conn, "upd_fail_at", now)
                conn.commit()
            return fail
        _set_meta(conn, "upd_latest", latest)
        _set_meta(conn, "upd_at", now)
        _set_meta(conn, "upd_fail_at", 0)
        conn.commit()
    return good(latest, now)


# ------------------------------------------------------------------ bug report / feedback
_FB_MAGIC = {"image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8\xff"}
_FB_IMG_MAX = 3 * 1024 * 1024


def send_feedback(text, images):
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return {"ok": False, "error": "bad"}
    if not isinstance(images, list) or len(images) > 3:
        return {"ok": False, "error": "bad"}
    blobs = []
    for im in images:
        mime = im.get("mime") if isinstance(im, dict) else None
        if mime not in _FB_MAGIC:
            return {"ok": False, "error": "bad"}
        raw, err = _b64_decode(im.get("b64"), _FB_IMG_MAX)
        if err or not raw or not raw.startswith(_FB_MAGIC[mime]):
            return {"ok": False, "error": "bad"}
        blobs.append((mime, raw))
    ua = "PickleSubChat/" + APP_VERSION  # Cloudflare 403s the default python User-Agent
    try:
        body = json.dumps({"app": "PickleSubChat", "platform": "mobile", "ver": APP_VERSION,
                           "text": text, "images": len(blobs)}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(FEEDBACK_URL + "/feedback", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": ua})
        with urllib.request.urlopen(req, timeout=20) as resp:
            fid = json.loads(resp.read().decode("utf-8"))["id"]
        for n, (mime, raw) in enumerate(blobs):
            req = urllib.request.Request(f"{FEEDBACK_URL}/feedback/img?id={quote(str(fid), safe='')}&n={n}",
                                         data=raw, method="POST",
                                         headers={"Content-Type": mime, "User-Agent": ua})
            with urllib.request.urlopen(req, timeout=20):
                pass
    except Exception as e:  # never log the text itself
        _log(f"feedback failed: {type(e).__name__}")
        return {"ok": False, "error": "network"}
    return {"ok": True}


@app.post("/api/feedback")
def api_feedback():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}
    res = send_feedback(data.get("text"), data.get("images") or [])
    code = 200 if res["ok"] else (400 if res["error"] == "bad" else 502)
    return jsonify(**res), code
