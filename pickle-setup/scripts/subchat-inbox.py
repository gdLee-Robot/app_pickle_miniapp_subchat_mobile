#!/usr/bin/env python3
"""서브챗 백엔드 DB에서 답이 없는 방을 찾고, 첨부된 사진을 파일로 꺼낸다.

사용법: python3 scripts/subchat-inbox.py
"""
import base64
import json
import os
import subprocess

APP = "__APP_ID__"
OUT_DIR = "downloads/subchat-inbox"


def call(method, path):
    out = subprocess.run(["mini-app", "call", APP, method, path], capture_output=True, text=True).stdout
    start = out.index('{"ok"')
    res = json.loads(out[start:out.rindex("}") + 1])
    return res


def download_image(room_id, msg_id, idx, img_id):
    res = call("GET", f"api/image/{img_id}")
    data = res.get("data") or {}
    if data.get("status") != 200:
        return None
    os.makedirs(OUT_DIR, exist_ok=True)
    body = data.get("body")
    body_b64 = data.get("body_base64")
    path = os.path.join(OUT_DIR, f"{room_id}_{msg_id}_{idx}.jpg")
    if isinstance(body_b64, str):
        with open(path, "wb") as f:
            f.write(base64.b64decode(body_b64))
        return path
    if isinstance(body, str):
        with open(path, "wb") as f:
            f.write(body.encode("latin1", errors="ignore"))
        return path
    return None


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
        summary = " / ".join(texts) if texts else "사진"
        print(f"r:{rid}\t{title}\t{summary}")
        for m in msgs:
            for idx, img_id in enumerate(m.get("imgs") or []):
                p = download_image(rid, m["id"], idx, img_id)
                if p:
                    print(f"  IMAGE: {p}")


if __name__ == "__main__":
    main()
