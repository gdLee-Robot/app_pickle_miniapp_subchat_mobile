#!/usr/bin/env python3
"""서브챗 백엔드 DB에서 답이 없는 방을 찾고, 첨부된 사진과 파일을 꺼낸다.

사용법: python3 scripts/subchat-inbox.py
"""
import base64
import json
import os
import subprocess

APP = "__APP_ID__"
OUT_DIR = "downloads/subchat-inbox"
CHUNK = 96 * 1024  # raw bytes per request; must be <= the server's JSON_CHUNK_MAX


def call(method, path):
    out = subprocess.run(["mini-app", "call", APP, method, path], capture_output=True, text=True).stdout
    start = out.index('{"ok"')
    res = json.loads(out[start:out.rindex("}") + 1])
    # mini-app call은 응답이 크면(예: 이미지/파일 96KB 조각의 base64 JSON) stdout에 본문을 생략하고
    # data.saved_to 파일에 전체 JSON을 저장한다. saved_to가 있으면 그 파일을 읽어 실제 body를 복원한다.
    saved = (res.get("data") or {}).get("saved_to") if isinstance(res.get("data"), dict) else None
    if isinstance(saved, str) and saved:
        try:
            if os.path.getsize(saved) <= 8 * 1024 * 1024:
                with open(saved, encoding="utf-8") as f:
                    return json.load(f)
        except (OSError, ValueError):
            pass  # fall back to the original res
    return res


def fetch_bytes(kind, item_id):
    """GET api/<kind>/<id>/json in CHUNK-sized slices (reply cap) -> (bytes, name, mime) or None."""
    buf, name, mime, size = b"", "", "", None
    while size is None or len(buf) < size:
        data = call("GET", f"api/{kind}/{item_id}/json?offset={len(buf)}&limit={CHUNK}").get("data") or {}
        if data.get("status") != 200:
            return None
        try:
            body = json.loads(data.get("body") or "{}")
            part, size = base64.b64decode(body["b64"]), int(body["size"])
        except (ValueError, KeyError):
            return None
        if not part and len(buf) < size:  # no progress -> avoid endless loop
            return None
        buf += part
        name, mime = body.get("name") or name, body.get("mime") or mime
    return buf, name, mime


def safe(s, limit=80):
    """alnum and ._- only; long names keep their extension."""
    s = "".join(c if c.isalnum() or c in "._-" else "_" for c in os.path.basename(str(s))) or "file"
    if len(s) > limit:
        stem, ext = os.path.splitext(s)
        s = stem[: limit - len(ext[:12])] + ext[:12]
    return s


EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp", "image/heic": ".heic"}


def save(name, raw):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    assert os.path.abspath(path).startswith(os.path.abspath(OUT_DIR) + os.sep), path
    with open(path, "wb") as f:
        f.write(raw)
    return path


def download_image(room_id, msg_id, idx, img_id):
    got = fetch_bytes("image", img_id)
    if not got:
        return None
    return save(f"{safe(room_id, 40)}_{safe(msg_id, 40)}_{idx}{EXT.get(got[2], '.bin')}", got[0])


def download_file(room_id, msg_id, file_id):
    got = fetch_bytes("file", file_id)
    if not got:
        return None
    return save(f"{safe(room_id, 40)}_{safe(msg_id, 40)}_{safe(got[1])}", got[0])


def main():
    res = call("GET", "api/pending")
    data = res.get("data") or {}
    if data.get("status") != 200:
        raise SystemExit(f"api/pending 실패: {res}")
    pending = json.loads(data.get("body") or "{}").get("pending") or []
    if not pending:
        print("답 없는 방 없음")
        return
    for item in pending:
        rid = item["room_id"]
        title = item.get("title") or ""
        msgs = item.get("messages") or []
        texts = [(m.get("t") or "").strip()[:120].replace("\n", " ") for m in msgs if (m.get("t") or "").strip()]
        only_file = not texts and any((m.get("file") or {}).get("id") for m in msgs) and not any(m.get("imgs") for m in msgs)
        summary = " / ".join(texts) if texts else ("파일" if only_file else "사진")
        print(f"r:{rid}\t{title}\t{summary}")
        for m in msgs:
            for idx, img_id in enumerate(m.get("imgs") or []):
                try:
                    p = download_image(rid, m["id"], idx, img_id)
                except Exception:
                    p = None
                print(f"  IMAGE: {p}" if p else f"  IMAGE 실패: {img_id}")
            f = m.get("file") or {}
            if f.get("id"):
                try:
                    p = download_file(rid, m["id"], f["id"])
                except Exception:
                    p = None
                print(f"  FILE: {p}" if p else f"  FILE 실패: {f['id']}")


if __name__ == "__main__":
    main()
