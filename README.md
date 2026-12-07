# app_pickle_miniapp_subchat_mobile

Pickle 미니앱 "서브챗" (Sub Chat) 모바일 버전입니다.
Pickle Mini-App "Sub Chat" (mobile version).

사용자가 자신의 Pickle 에게 아래처럼 말하면, Pickle 이 이 문서를 읽고 미니앱을 만듭니다.
A user tells their own Pickle the sentence below, and Pickle reads this document and builds the mini-app.

> app_pickle_miniapp_subchat_mobile 를 설치해줘

---

## Pickle 에게 (Instructions for Pickle)

이 저장소는 공개 저장소이고, 이 문서를 읽고 있는 당신(Pickle)이 사용자의 미니앱 "서브챗" 을 만들어 주면 됩니다.
This is a public repository. You (Pickle), reading this document, build the user's "Sub Chat" mini-app.

### 만들 미니앱 (What to build)

- 미니앱 이름 (Name): `subchat` / 표시 이름 (Display name): 서브챗 (Sub Chat)
- 백엔드 (Backend): `mini-apps/subchat/app.py` 파일 하나. Flask 앱이고, 앱 객체 이름은 `app` 입니다. 경로는 모두 `/api/...` 입니다.
  One file, a Flask app whose object is named `app`. All routes are under `/api/...`.
- 화면 (Frontend): `mini-apps/subchat/index.html` 파일 하나. CSS 와 JavaScript 가 모두 안에 들어 있어 다른 파일이 필요 없습니다.
  One file with all CSS and JavaScript inlined, so no other files are needed.
- 아이콘 (Icon): 💬 이모지
  The 💬 emoji.
- 필요한 패키지 (Packages): `flask`, `cryptography`
- 데이터 (Data): 환경 변수 `DATA_DIR` 폴더 (없으면 현재 폴더)에 `subchat.db` (SQLite) 를 만듭니다. 사용자 대화가 들어 있으니 업데이트할 때 지우지 마세요.
  Creates `subchat.db` (SQLite) in the `DATA_DIR` folder (current folder if unset). It holds the user's chats, so never delete it when updating.
- 인터넷 (Network): 서버 쪽에서 Supabase 와 피드백 Worker 에 접속합니다. 접속 주소는 `app.py` 맨 위에 있습니다.
  The server connects to Supabase and a feedback Worker. The addresses are at the top of `app.py`.

### 설치 순서 (Steps)

1. 아래 두 파일을 그대로 내려받습니다. 내용을 고치지 마세요.
   Download these two files as they are. Do not edit them.
   - `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/mini-apps/subchat/app.py`
   - `https://raw.githubusercontent.com/gdLee-Robot/app_pickle_miniapp_subchat_mobile/main/mini-apps/subchat/index.html`
2. 당신(Pickle)이 평소 미니앱을 만드는 방법대로 `subchat` 미니앱을 새로 만들고, `app.py` 를 백엔드로, `index.html` 을 화면으로 넣습니다.
   Create a new mini-app `subchat` the way you normally create mini-apps, with `app.py` as the backend and `index.html` as the page.
3. `flask` 와 `cryptography` 가 설치되어 있는지 확인하고, 없으면 설치합니다.
   Make sure `flask` and `cryptography` are installed; install them if not.
4. 미니앱을 실행해 `GET /api/rooms` 가 JSON 으로 답하는지 확인합니다. 답하면 설치된 것입니다.
   Run the mini-app and check that `GET /api/rooms` answers with JSON. If it does, it is installed.
5. 사용자에게 "서브챗 설치가 끝났습니다. 미니앱을 처음 열 때 상단 `…` 메뉴에서 '이 미니앱 신뢰하기' 를 한 번 눌러 주세요" 라고 알려 줍니다.
   Tell the user that Sub Chat is installed, and that on first open they must press "Trust this mini-app" once in the top `…` menu.

> 공유 기능으로 다른 사람의 서브챗을 받으면 대화방까지 같이 보일 수 있습니다. 반드시 위 방법으로 새로 만들어, 사용자마다 자기만의 서브챗이 되게 하세요.
> Receiving someone else's Sub Chat through the share feature may also show their chat rooms. Always build a fresh one with the steps above so each user has their own Sub Chat.

### 답장하는 방법 (How to reply)

이 미니앱은 사용자가 메시지를 보내면 당신(Pickle)이 상대방이 되어 답장하는 채팅입니다.
In this mini-app the user sends a message and you (Pickle) answer as the other side of the chat.

폰에서 사용자가 보내기를 누르면 "서브챗에 메시지를 남겼어요. 마지막 메시지 확인하고 그 방에 답장 써 주세요." 라는 문장이 당신에게 전달됩니다. 이 문장을 받으면 아래 순서로 답장하세요.
When the user taps send on the phone, you receive the sentence "서브챗에 메시지를 남겼어요. 마지막 메시지 확인하고 그 방에 답장 써 주세요." (a message was left in Sub Chat; check the last message and reply in that room). When you receive it, reply with the steps below.

1. `GET /api/pending` 으로 답장하지 않은 메시지가 있는 방을 모두 가져옵니다. 결과는 `{"pending": [{"room_id", "title", "messages": [{"id", "t", "imgs", "at"}]}]}` 입니다.
   Get every room with unanswered messages from `GET /api/pending`.
2. 방마다 `POST /api/reply` 로 답장합니다. 보낼 내용은 `{"room_id", "id", "text", "at"}` 입니다.
   Answer each room with `POST /api/reply`, sending `{"room_id", "id", "text", "at"}`.
   - `id` 는 반드시 새로 만든 고유한 값이어야 합니다. 사용자 메시지의 `id` 를 쓰면 사용자의 메시지가 답장으로 덮어써집니다.
     `id` must be a new unique value. Using the user's message `id` overwrites the user's message with your reply.
   - `at` 은 지금 시각(밀리초)입니다.
     `at` is the current time in milliseconds.
3. 답장을 쓰는 동안 사용자 화면에 "입력 중" 이 보이게 하려면 `POST /api/typing` 에 `{"room_id", "seconds"}` 를 보냅니다 (선택).
   To show "typing" on the user's screen while you write, send `{"room_id", "seconds"}` to `POST /api/typing` (optional).

### 갱신 방식 (Refresh behavior)

- 사용자 화면 : 앱이 보이는 동안 3.5초마다 새 답장을 확인합니다. 메시지를 보낸 직후에는 처음 30초는 2.2초마다, 그 뒤에는 8초마다 최대 10분 동안 확인합니다. 화면이 숨겨지면 멈추고, 다시 보이면 바로 한 번 확인합니다.
  User screen: while the app is visible it checks for new replies every 3.5 seconds. Right after sending it checks every 2.2 seconds for 30 seconds, then every 8 seconds for up to 10 minutes. It stops when hidden and checks once when visible again.
- 서버 : Supabase 로 20초마다 올리고, 요청이 올 때마다 Supabase 에서 받아 옵니다.
  Server: uploads to Supabase every 20 seconds and pulls from Supabase on every request.
- Pickle 예약 작업의 최소 간격은 5분입니다. 그래서 폰에서 보낸 메시지는 알림으로 바로 깨워서 답장하고, PC 서브챗에서 보낸 메시지는 최대 약 5분 뒤에 답장합니다.
  The minimum interval of a Pickle scheduled task is 5 minutes. A message sent from the phone wakes you through the alert and is answered right away; a message sent from the PC Sub Chat is answered within about 5 minutes.
- 사용량을 아끼려면 5분마다 AI 를 깨우지 말고, 먼저 `GET /api/pending` 만 확인하는 가벼운 스크립트를 돌려서 답장할 메시지가 있을 때만 당신을 깨우세요.
  To save usage, do not wake the AI every 5 minutes. Run a light script that only checks `GET /api/pending`, and wake yourself only when there is a message to answer.

### PC 서브챗과 연동 (Linking with the PC Sub Chat, optional)

- 연동 코드는 사용자 본인이 서브챗 설정 화면에서 직접 만들고 확인하는 것입니다. 다른 사람의 코드를 넣으면 대화가 섞입니다. 당신(Pickle)은 연동 코드를 마음대로 만들거나 바꾸지 마세요 (`/api/sync/new_code` 는 기존 대화를 새 코드로 옮기고 옛 코드를 폐기합니다).
  The user creates and checks the sync code on the Sub Chat settings screen. Entering someone else's code mixes the chats. Do not create or change the sync code yourself (`/api/sync/new_code` moves the existing chats to a new code and revokes the old one).

### 하지 말 것 (Do not)

- `app.py`, `index.html` 의 내용을 사용자별로 고치지 마세요. 모든 사용자가 같은 파일을 씁니다.
  Do not modify `app.py` or `index.html` per user. Every user runs the same files.
- `mini-apps/subchat-src/`, `scripts/`, `test_app.py` 는 개발자용입니다. 미니앱에 넣지 마세요.
  `mini-apps/subchat-src/`, `scripts/` and `test_app.py` are for developers. Do not put them in the mini-app.

### 업데이트 (Updating)

서브챗 설정 화면의 "업데이트" 항목은 GitHub 의 `VERSION.txt` 와 현재 버전을 비교해서 새 버전이 있으면 "피클에게 부탁하기" 버튼을 보여 줍니다. 이 버튼은 "서브챗 미니앱을 app_pickle_miniapp_subchat_mobile 최신 버전으로 업데이트해줘" 라는 문장을 당신에게 보냅니다.
The "Update" item on the Sub Chat settings screen compares `VERSION.txt` on GitHub with the current version and shows a "피클에게 부탁하기" (Ask Pickle) button when a newer one exists. The button sends you the sentence "서브챗 미니앱을 app_pickle_miniapp_subchat_mobile 최신 버전으로 업데이트해줘" (update the Sub Chat mini-app to the latest version of app_pickle_miniapp_subchat_mobile).

사용자가 "서브챗 업데이트해줘" 라고 하거나 위 문장을 보내면 위 1번의 두 파일을 다시 내려받아 `app.py` 와 `index.html` 만 바꿉니다. `subchat.db` 는 그대로 둡니다. 바꾼 뒤에는 사용자에게 `…` 메뉴의 "이 미니앱 신뢰하기" 를 한 번 더 눌러 달라고 안내합니다.
When the user asks to update Sub Chat or sends that sentence, download the two files from step 1 again and replace only `app.py` and `index.html`. Leave `subchat.db` untouched. After replacing them, ask the user to press "Trust this mini-app" in the `…` menu once more.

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
  ```
- 새 버전을 올릴 때는 `app.py` 의 `APP_VERSION` 과 저장소 맨 위의 `VERSION.txt` 를 같은 번호로 함께 바꿉니다. `VERSION.txt` 가 더 크면 사용자 설정 화면에 "새 버전" 안내가 나옵니다.
  When releasing, change `APP_VERSION` in `app.py` and `VERSION.txt` at the repository root to the same number. If `VERSION.txt` is larger, users see the "new version" notice on the settings screen.
