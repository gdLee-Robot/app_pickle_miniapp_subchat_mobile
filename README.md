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
5. 사용자에게 "서브챗 설치가 끝났습니다" 라고 알려 줍니다.
   Tell the user that Sub Chat is installed.

### 하지 말 것 (Do not)

- `app.py`, `index.html` 의 내용을 사용자별로 고치지 마세요. 모든 사용자가 같은 파일을 씁니다.
  Do not modify `app.py` or `index.html` per user. Every user runs the same files.
- `mini-apps/subchat-src/`, `scripts/`, `test_app.py` 는 개발자용입니다. 미니앱에 넣지 마세요.
  `mini-apps/subchat-src/`, `scripts/` and `test_app.py` are for developers. Do not put them in the mini-app.

### 업데이트 (Updating)

사용자가 "서브챗 업데이트해줘" 라고 하면 위 1번의 두 파일을 다시 내려받아 `app.py` 와 `index.html` 만 바꿉니다. `subchat.db` 는 그대로 둡니다.
When the user asks to update Sub Chat, download the two files from step 1 again and replace only `app.py` and `index.html`. Leave `subchat.db` untouched.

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
