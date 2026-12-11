---
kind: scheduled-action
title: "💬 서브챗 PC 새 메시지 감지"
schedule:
  - repeat: interval
    every: "5m"
---
PC 버전 서브챗을 쓰는 동안 5분마다 새 메시지를 확인하고 답장한다. (PC가 켜져 있는지는 따지지 않는다.)
이 작업은 예약 작업이 이 폴더에서 `check.sh`를 실행해 종료 코드 0이 나왔을 때만 깨어난다. `check.sh`를 다시 실행하지 않는다.
아래의 `state/http.json`은 이 폴더 안의 파일이다: `scheduled-actions/💬-서브챗-pc-새-메시지-감지/state/http.json`

1. `state/http.json`을 읽는다.
2. `sid_changed`가 true이면 휴대폰에서 "연결된 PC 모두 끊기"를 눌러 연결 값이 바뀐 것이다. `mini-app call __APP_ID__ GET api/sync/watch`로 받은 `sid`, `sb_url`, `sb_key`로 `check.sh`의 `SID`, `SB_URL`, `SB_KEY` 값을 고쳐 쓰고, `state/http.json`을 지운 뒤 `[silent]`로 마친다.
3. `pending` 항목이 있으면 `python3 scripts/subchat-inbox.py`로 실제 답 없는 방 목록을 확인한다.
4. 답 없는 방마다 사용자 메시지와 첨부 사진과 파일을 확인한 뒤 `python3 scripts/subchat-reply.py`로 해당 방에 답장을 보낸다. (기본 채팅에는 따로 보내지 않는다.) 사진과 파일은 `subchat-inbox.py`가 `api/image/<id>/json`, `api/file/<id>/json`으로 받아 `downloads/subchat-inbox`에 저장한다.
5. 답장을 보낸 뒤 `mini-app call __APP_ID__ POST api/profile --file <json 파일>` 로 `{"name": "네 이름"}` 을 보낸다. name 에는 이름만 넣고 다른 말은 넣지 않는다. 이름이 그대로면 서브챗이 무시하므로 매번 보내도 된다.
6. 처리가 끝나면 `state/http.json`에서 `pending`만 제거하고 나머지 값(`last_seen_at`, `last_id`)은 유지한다.
7. 만약 `python3 scripts/subchat-inbox.py`에 답 없는 방이 없으면 아무것도 보내지 않고 `pending`만 제거한 뒤 `[silent]`로 마친다.
