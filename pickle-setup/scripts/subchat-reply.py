#!/usr/bin/env python3
"""서브챗 방에 새로고침 없이 백엔드(api/reply)로 답(글 또는 사진)을 보낸다.

사용법: python3 scripts/subchat-reply.py <room-key> <text-file> [--img <image-path> ...]
"""
import argparse
import base64
import json
import mimetypes
import os
import random
import string
import subprocess
import time

APP = "__APP_ID__"


def call(method, path, payload):
    os.makedirs("tmp", exist_ok=True)
    pfile = "tmp/subchat-call.json"
    with open(pfile, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    out = subprocess.run(
        ["mini-app", "call", APP, method, path, "--file", pfile],
        capture_output=True,
        text=True,
    ).stdout
    start = out.index('{"ok"')
    return json.loads(out[start:out.rindex("}") + 1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("room_key")
    parser.add_argument("text_file")
    parser.add_argument("--img", action="append", default=[])
    args = parser.parse_args()

    room_id = args.room_key[2:] if args.room_key.startswith("r:") else args.room_key
    text = open(args.text_file, encoding="utf-8").read().strip()
    now = int(time.time() * 1000)

    img_ids = []
    for path in args.img:
        mime, _ = mimetypes.guess_type(path)
        if not mime or not mime.startswith("image/"):
            mime = "image/jpeg"
        raw = open(path, "rb").read()
        data_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
        rand = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
        img_id = f"im:{now:x}{rand}"
        res_img = call("POST", "api/image", {"id": img_id, "room_id": room_id, "data_url": data_url, "at": now})
        if not res_img.get("ok") or (res_img.get("data") or {}).get("status") != 200:
            raise SystemExit(f"이미지 업로드 실패: {res_img}")
        img_ids.append(img_id)

    rand = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
    mid = f"g{now:x}{rand}"
    res = call(
        "POST",
        "api/reply",
        {"room_id": room_id, "id": mid, "text": text, "imgs": img_ids, "at": now},
    )
    status = (res.get("data") or {}).get("status")
    body = (res.get("data") or {}).get("body")
    if res.get("ok") and status == 200:
        print(f"전송 확인 ({mid}, imgs={len(img_ids)})")
    else:
        raise SystemExit(f"전송 실패: status={status} body={body}")


if __name__ == "__main__":
    main()
