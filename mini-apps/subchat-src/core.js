    const PREFIX = 'r:';
    const MSG_PREFIX = 'm:';
    const ACTION_W = 150;
    const PIN_PATH = '<path d="M8 3.5h8l-1.6 6.2 2.6 2.6v1.7H7v-1.7l2.6-2.6z"/><path d="M12 14v6.5"/>';
    const PIN_SVG_ON = '<svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">' + PIN_PATH + '</svg>';
    const PIN_SVG_OFF = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + PIN_PATH + '</svg>';
    const PIN_PREFIX = 'pin:';
    const IMG_PREFIX = 'im:';

    function storeImage(src) {
      const key = IMG_PREFIX + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
      try { localStorage.setItem(key, src); } catch (e) { return null; }
      return key;
    }

    const localImgCache = new Map();

    // 아직 서버에 닿지 않았거나 보내지 못한 내 메시지. 방을 다시 불러와도 지우지 않는다.
    const unsent = new Map();

    function mergeServerMsgs(roomId, serverMsgs) {
      const out = Array.isArray(serverMsgs) ? serverMsgs.slice() : [];
      const ids = new Set(out.map((m) => m && m.id));
      for (const [id, u] of Array.from(unsent.entries())) {
        if (u.room_id !== roomId) continue;
        if (ids.has(id)) { unsent.delete(id); continue; }
        out.push(u.msg);
      }
      return out;
    }

    // 방 열기를 빠르게 하려고 마지막 api/room 응답을 최근 5개 방까지 보관한다 (메모리 + sessionStorage).
    const roomCache = new Map();
    const RC_KEY = 'rc:';
    function rcIndex() {
      try { const a = JSON.parse(sessionStorage.getItem(RC_KEY + 'idx') || '[]'); return Array.isArray(a) ? a : []; } catch (e) { return []; }
    }
    function roomCacheDrop(id) {
      roomCache.delete(id);
      try {
        sessionStorage.removeItem(RC_KEY + id);
        sessionStorage.setItem(RC_KEY + 'idx', JSON.stringify(rcIndex().filter((x) => x !== id)));
      } catch (e) {}
    }
    function roomCachePut(id, data) {
      let s = '';
      try { s = JSON.stringify(data); } catch (e) { return; }
      if (s.length > 300000) { roomCacheDrop(id); return; }
      roomCache.delete(id);
      roomCache.set(id, s);
      while (roomCache.size > 5) roomCache.delete(roomCache.keys().next().value);
      const idx = rcIndex().filter((x) => x !== id);
      idx.push(id);
      while (idx.length > 5) { try { sessionStorage.removeItem(RC_KEY + idx.shift()); } catch (e) {} }
      try {
        sessionStorage.setItem(RC_KEY + id, s);
        sessionStorage.setItem(RC_KEY + 'idx', JSON.stringify(idx));
      } catch (e) {}
    }
    function roomCacheGet(id) {
      try {
        const s = roomCache.get(id) || sessionStorage.getItem(RC_KEY + id);
        const d = s ? JSON.parse(s) : null;
        return d && d.ok && d.room && d.room.id === id && Array.isArray(d.msgs) ? d : null;
      } catch (e) { return null; }
    }

    function applyServerRoom(room, data) {
      room.title = data.room.title;
      room.topic = data.room.topic || '';
      room.at = data.room.at;
      room.pinned = !!data.room.pinned;
      room.msgs = mergeServerMsgs(room.id, data.msgs);
      room.typing = !!data.typing;
      if (data.rev !== undefined) room.rev = data.rev;
    }

    // 지우기 요청. 이미 없는 항목(404)도 성공으로 본다.
    async function apiDelete(url) {
      try {
        const res = await fetch(url, { method: 'DELETE' });
        return res.ok || res.status === 404;
      } catch (e) { return false; }
    }

    function imageSrc(value) {
      if (!value) return '';
      if (value === 'deleted') return '';
      if (localImgCache.has(value)) return localImgCache.get(value);
      if (value.indexOf(IMG_PREFIX) === 0 || value.indexOf('img_') === 0 || value.indexOf('im_') === 0) {
        return 'api/image/' + encodeURIComponent(value);
      }
      return value;
    }

    let dbRoomsCache = null;
    let roomsPending = true; // true until the first api/rooms answer (or failure)

    function pinOf(id) {
      if (dbRoomsCache) {
        const hit = dbRoomsCache.find((r) => r.id === id);
        if (hit) return !!hit.pinned;
      }
      try { return localStorage.getItem(PIN_PREFIX + id) === '1'; } catch (e) { return false; }
    }

    function setPin(id, on) {
      roomCacheDrop(id);
      try {
        if (on) localStorage.setItem(PIN_PREFIX + id, '1');
        else localStorage.removeItem(PIN_PREFIX + id);
      } catch (e) {}
      if (dbRoomsCache) {
        const hit = dbRoomsCache.find((r) => r.id === id);
        if (hit) {
          hit.pinned = !!on;
          fetch('api/rooms', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: hit.id, title: hit.title, topic: hit.topic || '', pinned: !!on, at: hit.at })
          }).catch(() => {});
        }
      }
    }

    function openRoomEdit(roomId) {
      const room = findRoom(roomId || currentId);
      if (!room) return;
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card room-edit';

      const q = document.createElement('div');
      q.className = 'modal-q';
      q.textContent = '방 정보 수정';

      const titleInput = document.createElement('input');
      titleInput.className = 'field';
      titleInput.type = 'text';
      titleInput.maxLength = 24;
      titleInput.placeholder = '방 이름';
      titleInput.value = room.title || '';

      const topicInput = document.createElement('input');
      topicInput.className = 'field';
      topicInput.type = 'text';
      topicInput.maxLength = 60;
      topicInput.placeholder = '주제 한 줄';
      topicInput.value = room.topic || '';

      const pinRow = document.createElement('label');
      pinRow.className = 'pin-row';
      const pinBox = document.createElement('input');
      pinBox.type = 'checkbox';
      pinBox.checked = pinOf(room.id);
      const pinText = document.createElement('span');
      pinText.textContent = '목록 맨 위에 고정';
      pinRow.appendChild(pinBox);
      pinRow.appendChild(pinText);

      const row = document.createElement('div');
      row.className = 'modal-row';
      const cancel = document.createElement('button');
      cancel.className = 'modal-no';
      cancel.type = 'button';
      cancel.textContent = '취소';
      cancel.addEventListener('click', () => wrap.remove());
      const save = document.createElement('button');
      save.className = 'modal-yes';
      save.type = 'button';
      save.textContent = '저장';
      save.addEventListener('click', () => {
        const t = titleInput.value.trim();
        if (!t) { titleInput.focus(); return; }
        const id = roomId || currentId;
        saveRoomMeta(id, { title: t, topic: topicInput.value.trim() });
        setPin(roomId || currentId, pinBox.checked);
        wrap.remove();
        if (roomId && roomId !== currentId) renderList();
        else renderRoom();
      });
      row.appendChild(cancel);
      row.appendChild(save);

      card.appendChild(q);
      card.appendChild(titleInput);
      card.appendChild(topicInput);
      card.appendChild(pinRow);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      titleInput.focus();
    }
    const LAST_ROOM = 'subchat_last_room';
    let currentId = null;
    let activeRoom = null;

    // list screen only: nothing (not stale local metas) until the first api/rooms answer
    function listRooms() {
      return roomsPending ? [] : rooms();
    }

    function rooms() {
      if (dbRoomsCache !== null) {
        return dbRoomsCache.slice().sort((a, b) => {
          if (!!a.pinned !== !!b.pinned) return a.pinned ? -1 : 1;
          return (b.at || 0) - (a.at || 0);
        });
      }
      const out = [];
      try {
        for (let i = 0; i < localStorage.length; i++) {
          const k = localStorage.key(i);
          if (!k || k.indexOf(PREFIX) !== 0) continue;
          let v = null;
          try { v = JSON.parse(localStorage.getItem(k)); } catch (e) { v = null; }
          if (!v || !v.title) continue;
          out.push({
            id: k.slice(PREFIX.length),
            title: v.title,
            topic: v.topic || '',
            at: v.at || 0,
            order: Array.isArray(v.order) ? v.order : [],
            last: v.last || '',
            lastR: v.lastR || '',
            legacy: Array.isArray(v.msgs) ? v.msgs : null
          });
        }
      } catch (e) {}
      out.sort((a, b) => {
        const pa = pinOf(a.id) ? 1 : 0;
        const pb = pinOf(b.id) ? 1 : 0;
        if (pa !== pb) return pb - pa;
        return (b.at || 0) - (a.at || 0);
      });
      return out;
    }

    function msgId() {
      return 'g' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
    }

    let saveFailed = false;

    function saveRoom(room) {
      const order = [];
      let failed = 0;
      for (const m of room.msgs) {
        if (!m.id) m.id = msgId();
        order.push(m.id);
        if (m._saved) continue;
        const body = { r: m.r, t: m.t || '', at: m.at || Date.now() };
        if (m.imgs && m.imgs.length) body.imgs = m.imgs;
        if (m.react) body.react = m.react;
        if (m.file) body.file = m.file;
        try {
          localStorage.setItem(MSG_PREFIX + room.id + ':' + m.id, JSON.stringify(body));
          m._saved = true;
        } catch (e) {
          failed++;
        }
      }
      // 방 목록 색인. 내 쪽에서 방을 훑을 때 이 값을 쓴다.
      try {
        let idx = [];
        try { idx = JSON.parse(localStorage.getItem('rooms:index') || '[]'); } catch (e) { idx = []; }
        if (!Array.isArray(idx)) idx = [];
        if (idx.indexOf(room.id) < 0) idx.push(room.id);
        localStorage.setItem('rooms:index', JSON.stringify(idx));
      } catch (e) {}

      const last = room.msgs.length ? room.msgs[room.msgs.length - 1] : null;
      try {
        localStorage.setItem(PREFIX + room.id, JSON.stringify({
          title: room.title,
          topic: room.topic || '',
          at: room.at || Date.now(),
          order,
          last: last ? (last.t || '사진') : '',
          lastR: last ? last.r : ''
        }));
      } catch (e) {
        failed++;
      }
      if (failed && !saveFailed) {
        saveFailed = true;
        toast('저장하지 못한 메시지가 ' + failed + '개 있습니다. 저장공간을 확인해 주세요.');
        setTimeout(() => { saveFailed = false; }, 4000);
      }
    }

    function saveRoomMeta(id, patch) {
      let meta = {};
      try { meta = JSON.parse(localStorage.getItem(PREFIX + id) || '{}') || {}; } catch (e) { meta = {}; }
      const next = Object.assign({}, meta, patch);
      try { localStorage.setItem(PREFIX + id, JSON.stringify(next)); } catch (e) {}
      roomCacheDrop(id);
      if (activeRoom && activeRoom.id === id) {
        if (patch.title !== undefined) activeRoom.title = patch.title;
        if (patch.topic !== undefined) activeRoom.topic = patch.topic;
      }
      if (dbRoomsCache) {
        const hit = dbRoomsCache.find((r) => r.id === id);
        if (hit) {
          if (patch.title !== undefined) hit.title = patch.title;
          if (patch.topic !== undefined) hit.topic = patch.topic;
          fetch('api/rooms', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: hit.id, title: hit.title, topic: hit.topic || '', pinned: !!hit.pinned, at: hit.at })
          }).catch(() => {});
        }
      }
    }

    function loadRoom(id) {
      const meta = rooms().find((r) => r.id === id);
      if (!meta) return null;
      const msgs = [];
      if (meta.legacy) {
        // 예전 방식으로 한 덩어리로 저장된 방을 메시지별로 옮긴다.
        for (const m of meta.legacy) {
          m.id = m.id || msgId();
          m._saved = false;
          msgs.push(m);
        }
      } else {
        const order = Array.isArray(meta.order) ? meta.order : [];
        for (const mid of order) {
          let raw = null;
          try { raw = localStorage.getItem(MSG_PREFIX + id + ':' + mid); } catch (e) { raw = null; }
          if (!raw) continue;
          let m = null;
          try { m = JSON.parse(raw); } catch (e) { m = null; }
          if (!m) continue;
          m.id = mid;
          m._saved = true;
          msgs.push(m);
        }
      }
      const room = { id: meta.id, title: meta.title, topic: meta.topic, at: meta.at, msgs };
      if (meta.legacy) saveRoom(room);
      return room;
    }

    function removeRoom(id) {
      let meta = null;
      try { meta = JSON.parse(localStorage.getItem(PREFIX + id) || 'null'); } catch (e) { meta = null; }
      if (meta && Array.isArray(meta.order)) {
        for (const mid of meta.order) {
          const key = MSG_PREFIX + id + ':' + mid;
          let m = null;
          try { m = JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { m = null; }
          if (m && Array.isArray(m.imgs)) {
            for (const src of m.imgs) {
              if (src && src.indexOf(IMG_PREFIX) === 0) {
                try { localStorage.removeItem(src); } catch (e) {}
              }
            }
          }
          try { localStorage.removeItem(key); } catch (e) {}
        }
      }
      try { localStorage.removeItem('df:' + id); } catch (e) {}
      try {
        let idx = JSON.parse(localStorage.getItem('rooms:index') || '[]');
        if (Array.isArray(idx)) {
          idx = idx.filter((x) => x !== id);
          localStorage.setItem('rooms:index', JSON.stringify(idx));
        }
      } catch (e) {}
      try { localStorage.removeItem(PREFIX + id); } catch (e) {}
      if (dbRoomsCache) dbRoomsCache = dbRoomsCache.filter((r) => r.id !== id);
      fetch('api/rooms/' + encodeURIComponent(id), { method: 'DELETE' }).catch(() => {});
      try { localStorage.removeItem('pin:' + id); } catch (e) {}
      try { localStorage.removeItem('rd:' + id); } catch (e) {}
      roomCacheDrop(id);
    }

    function findRoom(id) {
      return rooms().find((r) => r.id === id) || null;
    }

    function timeStr(ts) {
      if (!ts) return '';
      const d = new Date(ts);
      const h = d.getHours();
      const m = String(d.getMinutes()).padStart(2, '0');
      const ap = h < 12 ? '오전' : '오후';
      const hh = h % 12 === 0 ? 12 : h % 12;
      return ap + ' ' + hh + ':' + m;
    }

    // room list label: today = time, this year = M/D (weekday), older = YY/M/D
    function listTimeStr(ts) {
      if (!ts) return '';
      const d = new Date(ts);
      const n = new Date();
      if (d.toDateString() === n.toDateString()) return timeStr(ts);
      if (d.getFullYear() === n.getFullYear()) return (d.getMonth() + 1) + '/' + d.getDate() + ' (' + '일월화수목금토'[d.getDay()] + ')';
      return String(d.getFullYear() % 100).padStart(2, '0') + '/' + (d.getMonth() + 1) + '/' + d.getDate();
    }

    function dayStr(ts) {
      if (!ts) return '';
      const d = new Date(ts);
      return (d.getMonth() + 1) + '월 ' + d.getDate() + '일';
    }

    function updateBackFab() {
      const fab = document.getElementById('back-fab');
      if (!fab) return;
      const sheetOpen = !document.getElementById('sheet').classList.contains('hidden');
      const settingsOpen = !document.getElementById('settings-sheet').classList.contains('hidden');
      fab.classList.toggle('in-settings', settingsOpen);
      fab.classList.toggle('show', !!currentId || sheetOpen || settingsOpen);
      const mediaFab = document.getElementById('room-media-fab');
      if (mediaFab) mediaFab.classList.toggle('show', !!currentId && !sheetOpen && !settingsOpen);
      const sbb = document.getElementById('scroll-bottom-btn');
      if (sbb && (!currentId || sheetOpen || settingsOpen)) sbb.classList.remove('show');
    }

    // 위에 뜬 창을 차례로 기억한다. 새 기능은 열 때 openLayer만 부르면 이전 버튼이 알아서 닫는다.
    const layerStack = [];

    function openLayer(name, closeFn) {
      layerStack.push({ name, closeFn });
    }

    function closeTopLayer() {
      const top = layerStack[layerStack.length - 1];
      if (!top) return false;
      let closed = true;
      try { closed = top.closeFn ? top.closeFn() !== false : true; } catch (e) { closed = false; }
      if (layerStack[layerStack.length - 1] === top) layerStack.pop();
      return closed;
    }

    function goBack() {
      if (closeTopLayer()) {
        updateBackFab();
        return;
      }
      const modal = document.querySelector('.modal-backdrop');
      if (modal) {
        modal.remove();
        return;
      }
      const attachEl = document.getElementById('attach-sheet');
      if (attachEl && !attachEl.classList.contains('hidden')) {
        attachEl.classList.add('hidden');
        updateBackFab();
        return;
      }
      const settingsEl = document.getElementById('settings-sheet');
      if (settingsEl && !settingsEl.classList.contains('hidden')) {
        settingsEl.classList.add('hidden');
        updateBackFab();
        return;
      }
      if (!document.getElementById('sheet').classList.contains('hidden')) {
        closeSheet();
        return;
      }
      if (currentId) {
        goList();
      }
    }

    function showScreen(name) {
      document.getElementById('screen-list').classList.toggle('hidden', name !== 'list');
      document.getElementById('screen-room').classList.toggle('hidden', name !== 'room');
      document.getElementById('back').classList.toggle('show', name === 'room');
      document.getElementById('subtitle').classList.toggle('hidden', name === 'room');
      const hs = document.getElementById('home-subrow');
      if (hs) hs.classList.toggle('hidden', name === 'room');
      // 홈에서는 설정과 경고, 방에서는 대화 검색만 보인다
      const gearBtn = document.getElementById('gear');
      const warnBtn = document.getElementById('storage-warn');
      const roomSearchBtn = document.getElementById('room-search-btn');
      if (gearBtn) gearBtn.classList.toggle('hidden', name === 'room');
      if (warnBtn) {
        const alertEl = document.getElementById('storage-alert');
        const warnOn = alertEl ? !alertEl.classList.contains('hidden') : false;
        warnBtn.classList.toggle('hidden', name === 'room' || !warnOn);
      }
      if (roomSearchBtn) roomSearchBtn.classList.toggle('hidden', name !== 'room');

      // 방 안에서는 검색을 감춘다
      const sw = document.getElementById('search-wrap');
      if (sw) {
        sw.classList.toggle('hidden', name === 'room');
        if (name === 'room') {
          sw.classList.remove('open');
          const si = document.getElementById('search-input');
          if (si) si.value = '';
          searchQuery = '';
        }
      }
      // 홈에서는 앱이 이미 미니앱 이름을 보여 주므로 페이지 제목을 겹쳐 두지 않는다.
      const pageTitle = document.getElementById('title');
      pageTitle.classList.toggle('hidden', name === 'list');
      // 홈에서는 방 이름과 주제도 함께 감춘다.
      const topicEl = document.getElementById('room-topic');
      if (topicEl) topicEl.classList.toggle('hidden', name === 'list');
      const titleWrap = document.querySelector('.title-wrap');
      if (titleWrap) titleWrap.classList.toggle('hidden', name === 'list');
      pageTitle.textContent = name === 'room' ? (findRoom(currentId) || {}).title || '서브챗' : '서브챗';
      updateBackFab();
    }

    let searchQuery = '';

