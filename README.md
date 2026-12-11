# app_pickle_miniapp_subchat_mobile

Pickle 미니앱 "서브챗" (Sub Chat) 모바일 버전입니다.
Pickle Mini-App "Sub Chat" (mobile version).

사용자가 자신의 Pickle 에게 아래처럼 말하면, Pickle 이 이 문서를 읽고 설치합니다.
A user tells their own Pickle the sentence below, and Pickle reads this document and installs it.

> https://github.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile 를 설치해줘

---

## Pickle 에게 (Instructions for Pickle)

이 저장소는 공개 저장소입니다. 이 문서를 읽고 있는 당신(Pickle)이 사용자의 미니앱 "서브챗" 을 만들어 주면 됩니다.
This is a public repository. You (Pickle), reading this document, build the user's "Sub Chat" mini-app.

설치는 세 단계입니다. 순서대로 하세요.
There are three parts. Do them in order.

| 단계 | 내용 | 꼭 필요한가 |
|---|---|---|
| 1 | 미니앱 설치 (1장) | 필요 |
| 2 | PC 메시지 감지 예약 작업 설치 (2장) | 권장 (PC 서브챗을 쓸 때 필요) |
| 3 | 사용자에게 PC 프로그램 설치와 연결 안내 (3장) | PC 서브챗을 쓸 때만 |

1장과 2장은 바로 이어서 하세요. 1장을 마치면 사용자에게 "PC(Windows)에서도 같은 대화를 쓸 수 있는 PC 서브챗이 있어요. 설치할까요?" 라고 알려 주고, 원하면 3장대로 안내하세요.
Do parts 1 and 2 right away. After part 1, tell the user that a PC (Windows) Sub Chat with the same chats exists and ask whether to install it; if yes, guide them with part 3.

---

## 1. 미니앱 설치와 업데이트 (Install and update the mini-app)

### 만들 미니앱 (What to build)

- 미니앱 이름 (Name): `subchat` / 표시 이름 (Display name): 서브챗 (Sub Chat)
- 백엔드 (Backend): `mini-apps/subchat/app.py` 파일 하나. Flask 앱이고, 앱 객체 이름은 `app` 입니다. 경로는 모두 `/api/...` 입니다.
  One file, a Flask app whose object is named `app`. All routes are under `/api/...`.
- 화면 (Frontend): `mini-apps/subchat/index.html` 파일 하나. CSS 와 JavaScript 가 모두 안에 들어 있어 다른 파일이 필요 없습니다.
  One file with all CSS and JavaScript inlined, so no other files are needed.
- 아이콘 (Icon): 💬 이모지
- 필요한 패키지 (Packages): `flask`, `cryptography`
- 데이터 (Data): 환경 변수 `DATA_DIR` 폴더 (없으면 현재 폴더)에 `subchat.db` (SQLite) 를 만듭니다. 사용자 대화와 PC 연결 정보가 들어 있으니 업데이트할 때 지우지 마세요.
  Creates `subchat.db` (SQLite) in the `DATA_DIR` folder (current folder if unset). It holds the user's chats and the PC connection, so never delete it when updating.
- 인터넷 (Network): 서버 쪽에서 Supabase 와 피드백 Worker 에 접속합니다. 접속 주소는 `app.py` 맨 위에 있습니다. 모든 사용자가 같이 쓰는 공용 서버입니다.
  The server connects to Supabase and a feedback Worker. The addresses are at the top of `app.py`. They are shared by all users.

### 설치 순서 (Steps)

1. 아래 두 파일을 그대로 내려받습니다. 내용을 고치지 마세요.
   Download these two files as they are. Do not edit them.
   - `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/mini-apps/subchat/app.py`
   - `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/mini-apps/subchat/index.html`
2. 당신(Pickle)이 평소 미니앱을 만드는 방법대로 `subchat` 미니앱을 새로 만들고, `app.py` 를 백엔드로, `index.html` 을 화면으로 넣습니다.
   Create a new mini-app `subchat` the way you normally create mini-apps, with `app.py` as the backend and `index.html` as the page.
3. `flask` 와 `cryptography` 가 설치되어 있는지 확인하고, 없으면 설치합니다.
   Make sure `flask` and `cryptography` are installed; install them if not.
4. 미니앱을 실행해 `GET api/rooms` 가 JSON 으로 답하는지 확인합니다. 답하면 설치된 것입니다.
   Run the mini-app and check that `GET api/rooms` answers with JSON. If it does, it is installed.
5. 사용자에게 "서브챗 설치가 끝났습니다. 미니앱을 처음 열 때 상단 `…` 메뉴에서 '이 미니앱 신뢰하기' 를 한 번 눌러 주세요" 라고 알려 줍니다.
   Tell the user that Sub Chat is installed, and that on first open they must press "Trust this mini-app" once in the top `…` menu.
6. 설치한 미니앱의 id 를 적어 둡니다. 당신의 미니앱 목록에서 `subchat` 의 id 를 확인하면 됩니다. 2장에서 `__APP_ID__` 자리에 씁니다.
   Note the id of the installed mini-app (find `subchat` in your mini-app list). You need it as `__APP_ID__` in part 2.

> 공유 기능으로 다른 사람의 서브챗을 받으면 대화방까지 같이 보일 수 있습니다. 반드시 위 방법으로 새로 만들어, 사용자마다 자기만의 서브챗이 되게 하세요.
> Receiving someone else's Sub Chat through the share feature may also show their chat rooms. Always build a fresh one with the steps above so each user has their own Sub Chat.

### 업데이트 (Updating)

서브챗 설정 화면의 "업데이트" 항목은 GitHub 의 `VERSION.txt` 와 현재 버전을 비교해서 새 버전이 있으면 "피클에게 부탁하기" 버튼을 보여 줍니다. 이 버튼은 "서브챗 미니앱을 app_pickle_miniapp_subchat_mobile 최신 버전으로 업데이트해줘" 라는 문장을 당신에게 보냅니다.
The "Update" item on the Sub Chat settings screen compares `VERSION.txt` on GitHub with the current version and shows a "피클에게 부탁하기" (Ask Pickle) button when a newer one exists. The button sends you the sentence "서브챗 미니앱을 app_pickle_miniapp_subchat_mobile 최신 버전으로 업데이트해줘" (update the Sub Chat mini-app to the latest version of app_pickle_miniapp_subchat_mobile).

사용자가 "서브챗 업데이트해줘" 라고 하거나 위 문장을 보내면 아래처럼 하세요.
When the user asks to update Sub Chat or sends that sentence, do this.

1. 설치 순서 1번의 두 파일을 다시 내려받아 `app.py` 와 `index.html` 만 바꿉니다.
   Download the two files from install step 1 again and replace only `app.py` and `index.html`.
2. `subchat.db` (`DATA_DIR`) 는 그대로 둡니다. 지우면 대화와 PC 연결이 사라집니다.
   Leave `subchat.db` (`DATA_DIR`) untouched. Deleting it loses the chats and the PC connection.
3. 바꾼 뒤 사용자에게 `…` 메뉴의 "이 미니앱 신뢰하기" 를 한 번 더 눌러 달라고 안내합니다.
   After replacing, ask the user to press "Trust this mini-app" in the `…` menu once more.
4. 2장의 감시 작업을 이미 설치했다면 그대로 두면 됩니다. 이 저장소의 `pickle-setup/` 이 바뀌었다는 안내가 있을 때만 2장을 다시 하세요.
   If you already installed the watcher in part 2, keep it. Redo part 2 only when told that `pickle-setup/` changed.

---

## 2. PC 메시지 감지 예약 작업 (Watcher scheduled action)

### 왜 필요한가 (Why)

폰에서 보낸 메시지는 알림으로 당신(Pickle)을 바로 깨웁니다. 하지만 PC 서브챗에서 보낸 메시지는 알림이 가지 않습니다. 그래서 5분마다 새 메시지가 있는지 가볍게 확인하는 예약 작업이 필요합니다. 이 작업이 있어야 PC 에서 보낸 메시지에 최대 약 5분 안에 답장할 수 있습니다.
A message sent from the phone wakes you through the alert. A message sent from the PC Sub Chat sends no alert. So a scheduled action checks every 5 minutes. Without it, PC messages are never answered. With it, they are answered within about 5 minutes.

사용량을 아끼려고 `check.sh` 는 AI 없이 도는 작은 스크립트입니다. 새 메시지가 있을 때만 당신을 깨웁니다.
To save usage, `check.sh` is a small script that runs without the AI. It wakes you only when there is a new message.

### 언제 하는가 (When)

1장을 마친 바로 뒤에 합니다. 미니앱은 처음 실행될 때 자기 연결 값을 만들기 때문에, PC 를 연결하기 전에도 `GET api/sync/watch` 가 `sid` 를 돌려줍니다. PC 가 아직 없으면 감시 작업은 조용히(종료 코드 1) 돌기만 합니다.
Do it right after part 1. The mini-app creates its own connection value on first run, so `GET api/sync/watch` returns a `sid` even before any PC is connected. Without a PC the watcher just runs quietly (exit code 1).

### 파일 (Files)

이 저장소의 `pickle-setup/` 폴더에 있습니다.
They are in the `pickle-setup/` folder of this repository.

| 이 저장소의 파일 | 당신이 놓을 곳 |
|---|---|
| `pickle-setup/subchat-watch/check.sh` | `scheduled-actions/💬-서브챗-pc-새-메시지-감지/check.sh` |
| `pickle-setup/subchat-watch/action.md` | `scheduled-actions/💬-서브챗-pc-새-메시지-감지/action.md` |
| `pickle-setup/scripts/subchat-inbox.py` | `scripts/subchat-inbox.py` |
| `pickle-setup/scripts/subchat-reply.py` | `scripts/subchat-reply.py` |

`pickle-setup/subchat-watch/test_check.py` 는 개발자용 시험이므로 놓지 않습니다.
`pickle-setup/subchat-watch/test_check.py` is a developer test. Do not install it.

내려받는 주소 (Raw URLs):

- `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/pickle-setup/subchat-watch/check.sh`
- `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/pickle-setup/subchat-watch/action.md`
- `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/pickle-setup/scripts/subchat-inbox.py`
- `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/pickle-setup/scripts/subchat-reply.py`

폴더 이름 `💬-서브챗-pc-새-메시지-감지` 는 그대로 쓰세요. `action.md` 안의 명령이 이 이름을 씁니다.
Keep the folder name `💬-서브챗-pc-새-메시지-감지` exactly. The command inside `action.md` uses it.

### 설치 순서 (Steps)

1. 위 표대로 네 파일을 내려받아 놓습니다. 예약 작업 폴더가 없으면 만듭니다.
   Download the four files to the places in the table. Create the scheduled-action folder if it does not exist.
2. 미니앱에서 감시용 값을 가져옵니다.
   Get the watcher values from the mini-app.
   ```
   mini-app call <APP_ID> GET api/sync/watch
   ```
   답은 `{"sid": "...", "sb_url": "...", "sb_key": "..."}` 모양입니다. `sid` 가 비어 있으면 미니앱을 한 번 열어 본 뒤 다시 부르세요.
   The answer looks like `{"sid": "...", "sb_url": "...", "sb_key": "..."}`. If `sid` is empty, open the mini-app once and call it again.
3. 놓은 파일 안의 자리표시자를 실제 값으로 바꿉니다.
   Replace the placeholders in the installed files with real values.

   | 자리표시자 | 값 | 들어 있는 파일 |
   |---|---|---|
   | `__APP_ID__` | 1장 6번에서 적어 둔 `subchat` 미니앱 id | `action.md`, `scripts/subchat-inbox.py`, `scripts/subchat-reply.py` |
   | `__SB_URL__` | 2번 답의 `sb_url` | `check.sh` |
   | `__SB_KEY__` | 2번 답의 `sb_key` | `check.sh` |
   | `__SID__` | 2번 답의 `sid` | `check.sh` |

   `__SID__` 는 `check.sh` 의 `SID = "__SID__"` 줄에 한 번 있습니다. 따옴표는 남기고 안의 글자만 바꿉니다.
   `__SID__` appears once, in the line `SID = "__SID__"` of `check.sh`. Keep the quotes and replace only the text inside.
4. `action.md` 에 적힌 대로 5분마다 도는 예약 작업으로 등록합니다. 작업 제목은 "💬 서브챗 PC 새 메시지 감지" 입니다.
   Register it as a scheduled action that runs every 5 minutes, as written in `action.md`. The title is "💬 서브챗 PC 새 메시지 감지".
5. 한 번 시험합니다.
   Test it once.
   ```
   cd "scheduled-actions/💬-서브챗-pc-새-메시지-감지" && sh check.sh; echo $?
   ```
   예약 작업처럼 그 폴더 안에서 실행합니다 (`state/` 가 그 폴더에 생깁니다). 종료 코드가 1 이면 정상입니다 (새 메시지 없음). 2 이면 stderr 의 오류를 확인하세요 (자리표시자를 안 바꿨거나 인터넷 문제).
   Run it inside that folder, like the scheduler does (`state/` is created there). Exit code 1 is normal (no new messages). For 2, read the error on stderr (placeholder not replaced, or network).

### 종료 코드 (Exit codes of check.sh)

| 종료 코드 | 뜻 | 당신이 할 일 |
|---|---|---|
| 0 | 깨울 일이 있음. 출력에 새 메시지 목록 또는 `{"sid_changed": true}` 가 있음 | `action.md` 순서대로 함 (새 메시지면 답장, `sid_changed` 면 아래) |
| 1 | 새 메시지 없음 | 아무것도 하지 말고 `[silent]` 로 마침 |
| 2 | 확인 실패 (인터넷 문제 등). 오류는 stderr 에 나옴 | `[silent]` 로 마침. 다음 5분에 다시 함 |

| Code | Meaning | What you do |
|---|---|---|
| 0 | Something to do. stdout has the new messages or `{"sid_changed": true}` | Follow `action.md` (reply to new messages, or handle `sid_changed` below) |
| 1 | No new messages | Do nothing and finish with `[silent]` |
| 2 | Check failed (network etc.), error on stderr | Finish with `[silent]`. It retries in 5 minutes |

### `sid_changed` 가 나오면 (When sid_changed is printed)

폰에서 연결된 PC 를 모두 끊으면 `sid` 가 바뀝니다. 그러면 `check.sh` 가 `{"sid_changed": true}` 를 출력합니다. `state/http.json` 에도 `"sid_changed": true` 가 남습니다. 이때는 다음을 하세요.
When the user disconnects all PCs on the phone, `sid` changes, and `check.sh` prints `{"sid_changed": true}`. Then do this.

1. `mini-app call <APP_ID> GET api/sync/watch` 를 다시 불러 새 `sid`, `sb_url`, `sb_key` 를 받습니다.
   Call `GET api/sync/watch` again to get the new `sid`, `sb_url` and `sb_key`.
2. `check.sh` 의 `SID`, `SB_URL`, `SB_KEY` 값을 새 값으로 고쳐 씁니다.
   Rewrite `SID`, `SB_URL` and `SB_KEY` in `check.sh` with the new values.
3. `state/http.json` 을 지웁니다.
   Delete `state/http.json`.
4. `[silent]` 로 마칩니다.
   Finish with `[silent]`.

이 일을 하지 않으면 `check.sh` 는 계속 `sid_changed` 만 출력하고, PC 메시지는 답장되지 않습니다.
If you skip this, `check.sh` keeps printing `sid_changed` and PC messages are never answered.

---

## 3. 사용자에게 PC 서브챗 연결 안내 (Guide the user to the PC app)

PC 서브챗은 Windows 프로그램입니다. 아래 순서를 사용자에게 쉬운 말로 안내하세요.
The PC Sub Chat is a Windows program. Guide the user through these steps in plain words.

### PC 프로그램 설치 (Install the PC app)

1. 사용자 PC 의 브라우저에서 `https://github.com/gdLee-Robot/app_pickle_miniapp_subchat_release/releases/latest` 를 엽니다.
   On the user's PC, open `https://github.com/gdLee-Robot/app_pickle_miniapp_subchat_release/releases/latest` in a browser.
2. 아래쪽 Assets 에서 `PickleSubChatDesktopSetup-v<버전>.exe` 를 내려받습니다.
   Under Assets, download `PickleSubChatDesktopSetup-v<version>.exe`.
3. 내려받은 파일을 실행해 설치합니다. Windows SmartScreen 이 "Windows의 PC 보호" 같은 경고를 보여 줄 수 있습니다. 이때 "추가 정보" 를 누른 뒤 "실행" 을 누르면 됩니다.
   Run the file to install. Windows SmartScreen may show a warning. Press "More info", then "Run anyway".

### 폰과 PC 연결 (Connect the phone and the PC)

연결 코드는 폰에서 만들고 PC 에 입력합니다. 순서가 중요합니다.
The code is made on the phone and typed on the PC. The order matters.

1. PC 서브챗을 처음 실행하면 "휴대폰과 연결" 화면이 나오고 코드 입력칸이 보입니다. 이 화면을 열어 둡니다.
   The first time the PC Sub Chat starts, it shows a "휴대폰과 연결" (Connect to phone) screen with a code field. Leave it open.
2. 폰의 서브챗 미니앱에서 설정을 열고, "연결된 PC" 아래의 "PC와 연결" 을 누릅니다.
   On the phone mini-app, open the settings and press "PC와 연결" under "연결된 PC".
3. 폰 화면에 8자리 코드가 나옵니다. 이 코드를 PC 의 입력칸에 쓰고 "연결" 을 누릅니다.
   The phone shows an 8-character code. Type it into the PC field and press "연결" (Connect).
4. 폰에 "이 PC를 연결할까요?" 라고 PC 이름과 함께 묻는 창이 나옵니다. 본인이 입력한 PC 가 맞으면 승인합니다. 아니면 거절합니다.
   The phone asks "이 PC를 연결할까요?" with the PC name. Approve if it is the PC the user just typed on. Reject if not.
5. PC 에 "휴대폰과 연결되었어요." 가 나오면 끝입니다.
   When the PC shows "휴대폰과 연결되었어요." it is done.
6. 2장을 아직 안 했다면 지금 하세요. PC 에서 보낸 메시지는 2장의 감시 작업이 있어야 답장됩니다.
   Do part 2 now if you have not. PC messages are answered only through the watcher of part 2.

코드에 대해 알아 둘 것 (About the code):

- 코드는 임시입니다. 약 60초마다 새 코드로 바뀌고, 한 번 쓰면 끝납니다.
  The code is temporary. It changes about every 60 seconds and works once.
- 코드는 다른 사람에게 알리지 마세요. 폰에서 승인하지 않으면 연결되지 않습니다.
  Do not share the code. Nothing connects without approval on the phone.
- 코드가 틀리거나 시간이 지나면 PC 에 "코드가 맞지 않거나 시간이 지났어요" 가 나옵니다. 폰에 지금 보이는 코드를 다시 입력하세요.
  A wrong or expired code shows an error on the PC. Type the code currently shown on the phone.
- 폰에서 거절하거나 시간 안에 답하지 않으면 연결되지 않습니다. 폰에서 "PC와 연결" 을 다시 누르세요.
  If the phone rejects or does not answer in time, nothing connects. Press "PC와 연결" again on the phone.
- 당신(Pickle)은 이 코드를 만들거나 확인할 필요가 없습니다. 사용자가 폰과 PC 사이에서 직접 합니다.
  You (Pickle) never need to make or check this code. The user does it between phone and PC.

### 연결된 PC 관리 (Managing connected PCs)

폰 설정의 "연결된 PC" 에서 연결된 PC 의 목록을 볼 수 있습니다.
The "연결된 PC" list in the phone settings shows the connected PCs.

- **연결 끊기** (PC 한 대): 목록에서 그 PC 옆의 "연결 끊기" 를 누릅니다. 그 PC 가 켜져 있고 인터넷에 연결되어 있을 때만 끊깁니다.
  **Disconnect** (one PC): press "연결 끊기" next to that PC. It only works while that PC is on and online.
- **연결된 PC 모두 끊기** (잃어버린 PC): PC 를 잃어버렸거나 꺼져 있는데 끊어야 하면 이것을 씁니다. 모든 PC 의 연결이 끊기고, 쓸 PC 는 각각 다시 연결해야 합니다. 끊은 뒤에는 `check.sh` 가 `sid_changed` 를 출력하니 2장의 순서대로 새 값으로 고치세요.
  **Disconnect all PCs** (lost PC): use this when a PC is lost or off. Every PC is disconnected, and each PC you still use must connect again. Afterwards `check.sh` prints `sid_changed`; follow part 2 to rewrite the values.
- 끊긴 PC 에는 "휴대폰에서 이 PC의 연결을 끊었어요" 가 나오고, 새 코드를 입력하면 다시 연결할 수 있습니다.
  A disconnected PC shows that the phone disconnected it, and it can connect again with a new code.

---

## 4. 답장하는 방법 (How to reply)

이 미니앱은 사용자가 메시지를 보내면 당신(Pickle)이 상대방이 되어 답장하는 채팅입니다.
In this mini-app the user sends a message and you (Pickle) answer as the other side of the chat.

폰에서 사용자가 보내기를 누르면 "서브챗에 메시지를 남겼어요. 마지막 메시지 확인하고 그 방에 답장 써 주세요." 라는 문장이 당신에게 전달됩니다. PC 에서 보낸 메시지는 2장의 감시 작업이 당신을 깨웁니다. 깨어나면 아래 순서로 답장하세요. (감시 작업은 `scripts/subchat-inbox.py` 와 `scripts/subchat-reply.py` 로 이 일을 대신 해 주는 방법을 `action.md` 에 적어 두었습니다.)
When the user taps send on the phone, you receive the sentence "서브챗에 메시지를 남겼어요. 마지막 메시지 확인하고 그 방에 답장 써 주세요." For a message sent from the PC, the watcher in part 2 wakes you. When you wake, reply with the steps below. (`action.md` describes how to do this with `scripts/subchat-inbox.py` and `scripts/subchat-reply.py`.)

1. `GET api/pending` 으로 답장하지 않은 메시지가 있는 방을 모두 가져옵니다. 결과는 `{"pending": [{"room_id", "title", "messages": [{"id", "t", "imgs", "at"}]}]}` 입니다. 사진과 파일은 `scripts/subchat-inbox.py` 가 받아서 파일로 저장해 주고, 직접 받을 때는 `GET api/image/<id>/json`, `GET api/file/<id>/json` 으로 받습니다 (base64 글자로 옵니다). 큰 사진도 받을 수 있도록 `?offset=<바이트>&limit=<바이트>` 로 96KB 씩 나눠 받을 수 있고, `size` 는 항상 전체 크기입니다. `GET api/image/<id>` 는 그림 파일 그대로라서 호출 도구에서는 크기만 보일 수 있습니다.
   Get every room with unanswered messages from `GET api/pending`. Photos and files are saved by `scripts/subchat-inbox.py`; to fetch them yourself use `GET api/image/<id>/json` or `GET api/file/<id>/json` (base64 text). Large pictures can be fetched in slices of up to 96 KB with `?offset=<bytes>&limit=<bytes>`; `size` is always the full length. `GET api/image/<id>` returns the raw picture, which a call tool may show only as a size.
2. 방마다 `POST api/reply` 로 답장합니다. 보낼 내용은 `{"room_id", "id", "text", "at"}` 입니다.
   Answer each room with `POST api/reply`, sending `{"room_id", "id", "text", "at"}`.
   - `id` 는 반드시 새로 만든 고유한 값이어야 합니다. 사용자 메시지의 `id` 를 쓰면 사용자의 메시지가 답장으로 덮어써집니다.
     `id` must be a new unique value. Using the user's message `id` overwrites the user's message with your reply.
   - `at` 은 지금 시각(밀리초)입니다.
     `at` is the current time in milliseconds.
3. 답장을 쓰는 동안 사용자 화면에 "입력 중" 이 보이게 하려면 `POST api/typing` 에 `{"room_id", "seconds"}` 를 보냅니다 (선택).
   To show "typing" on the user's screen while you write, send `{"room_id", "seconds"}` to `POST api/typing` (optional).

`api/message` 는 사용자의 메시지를 만들거나 지우는 길입니다. 답장에는 쓰지 마세요.
`api/message` is the path for the user's own messages. Do not use it for replies.

### 갱신 방식 (Refresh behavior)

- 사용자 화면: 앱이 보이는 동안 3.5초마다 새 답장을 확인합니다. 메시지를 보낸 직후에는 처음 30초는 2.2초마다, 그 뒤에는 8초마다 최대 10분 동안 확인합니다. 화면이 숨겨지면 멈추고, 다시 보이면 바로 한 번 확인합니다.
  User screen: while the app is visible it checks for new replies every 3.5 seconds. Right after sending it checks every 2.2 seconds for 30 seconds, then every 8 seconds for up to 10 minutes. It stops when hidden and checks once when visible again.
- 서버: Supabase 로 20초마다 올리고, 요청이 올 때마다 Supabase 에서 받아 옵니다.
  Server: uploads to Supabase every 20 seconds and pulls from Supabase on every request.
- Pickle 예약 작업의 최소 간격은 5분입니다. 그래서 폰에서 보낸 메시지는 알림으로 바로 답장하고, PC 에서 보낸 메시지는 최대 약 5분 뒤에 답장합니다.
  The minimum interval of a Pickle scheduled action is 5 minutes. A phone message is answered right away through the alert; a PC message is answered within about 5 minutes.

---

## 5. 알아 둘 한계 (Limits)

- 연결의 비밀 값(secret)은 어디에도 보이지 않습니다. 사용자도, 당신도 볼 수 없습니다. `GET api/sync/watch` 는 감시에 필요한 `sid` 와 공개 키만 줍니다.
  The connection secret is never shown, not to the user and not to you. `GET api/sync/watch` returns only the `sid` and the public key needed for watching.
- 연결 정보는 `subchat.db` 에 있습니다. 미니앱을 지우고 새로 설치하면(`DATA_DIR` 를 잃으면) 연결이 사라집니다. 그러면 PC 를 3장대로 다시 연결해야 하고, 감시 작업의 `__SID__` 도 다시 채워야 합니다.
  The connection lives in `subchat.db`. If the mini-app is deleted and installed again (so `DATA_DIR` is lost), the connection is gone. Reconnect the PC as in part 3 and refill `__SID__` in the watcher.
- PC 에서 보낸 메시지는 감시 작업이 있어야, 그리고 최대 약 5분 뒤에 답장됩니다.
  PC messages are answered only if the watcher exists, and within about 5 minutes.
- 잃어버린 PC 를 막으려면 "연결된 PC 모두 끊기" 를 써야 합니다. PC 별 "연결 끊기" 는 그 PC 가 켜져 있어야 합니다.
  To block a lost PC, use "연결된 PC 모두 끊기". Per-PC "연결 끊기" needs that PC to be on.

---

## 하지 말 것 (Do not)

- `app.py`, `index.html` 의 내용을 사용자별로 고치지 마세요. 모든 사용자가 같은 파일을 씁니다.
  Do not modify `app.py` or `index.html` per user. Every user runs the same files.
- `mini-apps/subchat-src/`, `scripts/`, `test_app.py` 는 개발자용입니다. 미니앱에 넣지 마세요. (2장의 `pickle-setup/scripts/` 는 다른 폴더이고 예약 작업용입니다.)
  `mini-apps/subchat-src/`, `scripts/` and `test_app.py` are for developers. Do not put them in the mini-app. (`pickle-setup/scripts/` in part 2 is a different folder, for the scheduled action.)
- `POST api/sync/new_code` 를 마음대로 부르지 마세요. 기존 연결을 새 비밀 값으로 옮기고 옛 것을 폐기합니다.
  Do not call `POST api/sync/new_code` on your own. It moves the existing connection to a new secret and revokes the old one.
- 다른 사람의 `__SID__` 나 코드를 넣지 마세요. 대화가 섞입니다.
  Do not use someone else's `__SID__` or code. Chats would mix.

---

## 개발자용 (For developers)

- `index.html` 은 `mini-apps/subchat-src/` 의 `template.html`, `styles.css`, `core.js`, `rooms.js`, `settings.js`, `media.js` 를 합쳐 만듭니다. `index.html` 을 직접 고치지 말고 `subchat-src/` 를 고친 뒤 다시 만드세요.
  `index.html` is built from the files in `mini-apps/subchat-src/`. Edit `subchat-src/`, then rebuild; do not edit `index.html` directly.
  ```
  python scripts/build-subchat.py
  ```
- 시험 (Tests):
  ```
  cd mini-apps/subchat
  python -m unittest test_app
  cd ../../pickle-setup/subchat-watch
  python -m unittest test_check
  ```
- 새 버전을 올릴 때는 `app.py` 의 `APP_VERSION` 과 저장소 맨 위의 `VERSION.txt` 를 같은 번호로 함께 바꿉니다. `VERSION.txt` 가 더 크면 사용자 설정 화면에 "새 버전" 안내가 나옵니다.
  When releasing, change `APP_VERSION` in `app.py` and `VERSION.txt` at the repository root to the same number. If `VERSION.txt` is larger, users see the "new version" notice on the settings screen.
