#!/bin/sh
# Exit codes: 0 = wake (stdout has the new rows or {"sid_changed":true}), 1 = quiet, 2 = check failed.
# Run it from this action's folder: state/http.json is relative to the current directory.
set -e
python3 - <<'PY'
import json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path

SB_URL = "__SB_URL__"
SB_KEY = "__SB_KEY__"
SID = "__SID__"
STATE = Path("state/http.json")
FIRST_RUN_BACK_MS = 600000


def save(value):
    STATE.parent.mkdir(exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STATE)


def sb_get(path):
    req = urllib.request.Request(
        f"{SB_URL}{path}",
        headers={
            "apikey": SB_KEY,
            "Authorization": f"Bearer {SB_KEY}",
            "x-sync-id": SID,
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.headers.get("Content-Encoding", "identity") != "identity":
            raise ValueError("unsupported encoding")
        return json.loads(resp.read().decode("utf-8"))


try:
    if any(v.startswith("__") for v in (SB_URL, SB_KEY, SID)):
        print("check.sh is not set up: replace __SB_URL__, __SB_KEY__, __SID__", file=sys.stderr)
        sys.exit(2)
    state = (
        json.loads(STATE.read_text(encoding="utf-8"))
        if STATE.exists()
        else {"last_seen_at": int(time.time() * 1000) - FIRST_RUN_BACK_MS, "pending": None}
    )
    if state.get("pending"):
        print(json.dumps(state["pending"], ensure_ascii=False))
        sys.exit(0)

    # the phone revoked this SID: Pickle must fetch the new one (repeats until fixed; independent of last_seen)
    rvk = sb_get("/rest/v1/sync_store?" + urllib.parse.urlencode(
        {"sync_code": f"eq.{SID}", "kind": "eq.rvk", "limit": "1", "select": "id"}))
    if rvk:
        state["sid_changed"] = True
        save(state)
        print(json.dumps({"sid_changed": True}))
        sys.exit(0)

    # keyset cursor (protocol section 5): the id is double-quoted inside or=
    last_seen = int(state.get("last_seen_at") or 0)
    last_id = str(state.get("last_id") or "")
    qid = last_id.replace("\\", "\\\\").replace('"', '\\"')
    q = urllib.parse.urlencode({
        "sync_code": f"eq.{SID}",
        "kind": "eq.msg",
        "or": f'(updated_at.gt.{last_seen},and(updated_at.eq.{last_seen},id.gt."{qid}"))',
        "order": "updated_at.asc,id.asc",
        "limit": "50",
        "select": "id,updated_at",
    })
    rows = sb_get(f"/rest/v1/sync_store?{q}")
    if not rows:
        sys.exit(1)

    max_ts = last_seen
    new_rows = []
    for row in rows:
        ts = int(row.get("updated_at") or 0)
        max_ts = max(max_ts, ts)
        rid = str(row.get("id") or "")
        msg_id = rid.split(":")[-1] if ":" in rid else rid
        # Pickle's own replies (subchat-reply.py) are "g"+hex ms, so they start with "g1"; user ids are "g"+base36 ms
        if msg_id.startswith("g1"):
            continue
        new_rows.append({"id": msg_id, "updated_at": ts})

    state["last_seen_at"] = max_ts
    state["last_id"] = str(rows[-1].get("id") or "")  # rows are ordered, so the last one is the cursor
    if new_rows:
        state["pending"] = new_rows
        save(state)
        print(json.dumps(new_rows, ensure_ascii=False))
        sys.exit(0)

    save(state)
    sys.exit(1)
except Exception as e:
    print(f"check failed: {e}", file=sys.stderr)
    sys.exit(2)
PY
