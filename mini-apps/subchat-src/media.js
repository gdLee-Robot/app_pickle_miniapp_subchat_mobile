    // ---- 저장공간 ----
    const STORAGE_BUDGET = 5 * 1024 * 1024;

    function usageBytes() {
      let total = 0;
      try {
        for (let i = 0; i < localStorage.length; i++) {
          const k = localStorage.key(i) || '';
          const v = localStorage.getItem(k) || '';
          total += (k.length + v.length) * 2;
        }
      } catch (e) {}
      return total;
    }

    function fmtSize(bytes) {
      if (bytes >= 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(2) + 'MB';
      return Math.max(1, Math.round(bytes / 1024)) + 'KB';
    }

    function demoOn() {
      try {
        const v = (localStorage.getItem('demo:storage') || '').replace(/"/g, '');
        return v === '1' || v === 'true';
      } catch (e) { return false; }
    }

    function usageRatio() {
      const used = usageBytes();
      const ratio = used / STORAGE_BUDGET;
      // 미리보기용 표시. 실제 값이 작아도 경고 상태를 보여 준다.
      return demoOn() ? Math.max(ratio, 0.9) : ratio;
    }

    function updateStorageWarn() {
      const dot = document.getElementById('storage-warn');
      const alert = document.getElementById('storage-alert');
      if (dot) dot.classList.add('hidden');
      if (alert) alert.classList.add('hidden');
      refreshStorageRow();
    }

    async function refreshStorageRow() {
      const text = document.getElementById('storage-text');
      const pctEl = document.getElementById('storage-pct');
      const fill = document.getElementById('storage-fill');
      if (!text || !fill) return;
      try {
        const res = await fetch('api/storage', { cache: 'no-store' });
        if (res.ok) {
          const st = await res.json();
          const budget = 50 * 1024 * 1024;
          const used = st.db_bytes || 0;
          const ratio = Math.min(1, used / budget);
          const pct = Math.round(ratio * 100);
          text.textContent = fmtSize(used) + ' / ' + fmtSize(budget) + ' (사진 ' + st.image_count + '장, 메시지 ' + st.message_count + '개)';
          if (pctEl) pctEl.textContent = (used > 0 && pct === 0) ? '1% 미만' : (pct + '%');
          fill.style.width = Math.min(100, Math.max(2, pct)) + '%';
          fill.classList.toggle('warn', ratio >= 0.8);
          return;
        }
      } catch (e) {}
      const used = usageBytes();
      const ratio = Math.min(1, usageRatio());
      const pct = Math.round(ratio * 100);
      text.textContent = fmtSize(used) + ' / ' + fmtSize(STORAGE_BUDGET);
      if (pctEl) pctEl.textContent = pct + '%';
      fill.style.width = Math.max(2, pct) + '%';
    }

    // 빨간 느낌표를 누르면 뜨는 알림. 사용량 자체는 설정 화면에서 본다.
    function showStorageWarning() {
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card';
      const q = document.createElement('div');
      q.className = 'modal-q';
      q.textContent = '저장 공간이 부족합니다';
      const note = document.createElement('div');
      note.className = 'storage-note';
      note.textContent = '사진을 정리하면 공간이 납니다.\n가득 차면 새 메시지가 저장되지 않습니다.';
      const row = document.createElement('div');
      row.className = 'modal-row';
      const go = document.createElement('button');
      go.className = 'modal-no';
      go.type = 'button';
      go.textContent = '사진 정리';
      go.addEventListener('click', () => { wrap.remove(); openMediaList(); });
      const close = document.createElement('button');
      close.className = 'modal-yes';
      close.type = 'button';
      close.textContent = '닫기';
      close.addEventListener('click', () => wrap.remove());
      row.appendChild(go);
      row.appendChild(close);
      card.appendChild(q);
      card.appendChild(note);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      openLayer('storage-warning', () => {
        if (!wrap.isConnected) return false;
        wrap.remove();
        return true;
      });
    }

    function collectMedia() {
      const out = [];
      for (const meta of rooms()) {
        let room = null;
        try { room = loadRoom(meta.id); } catch (e) { room = null; }
        if (!room) continue;
        for (const m of room.msgs) {
          const imgs = m.imgs || [];
          imgs.forEach((src, i) => {
            // 이미 지운 사진(값이 없거나 deleted)은 목록에 올리지 않는다
            const real = imageSrc(src);
            if (!real) return;
            out.push({ room: room.title, at: m.at, msg: m, index: i, src });
          });
        }
      }
      return out;
    }

    function openPhotoViewer(imgRef, msg, opts) {
      const list = [];
      if (opts && Array.isArray(opts.items) && opts.items.length) {
        for (const it of opts.items) {
          if (it && it.src && it.src !== 'deleted') list.push({ ref: it.src, msg: null, roomId: it.roomId || '' });
        }
      } else {
        const roomMsgs = (activeRoom && Array.isArray(activeRoom.msgs)) ? activeRoom.msgs : (msg ? [msg] : []);
        for (const m of roomMsgs) {
          const mImgs = (m.imgs && m.imgs.length) ? m.imgs : (m.img ? [m.img] : []);
          for (const r of mImgs) {
            if (r && r !== 'deleted') list.push({ ref: r, msg: m, roomId: currentId || '' });
          }
        }
      }
      if (!list.length && imgRef) list.push({ ref: imgRef, msg: msg || null, roomId: (opts && opts.roomId) || currentId || '' });
      if (!list.length) return;
      let idx = list.findIndex((e) => e.ref === imgRef && (!msg || e.msg === msg));
      if (idx < 0) idx = list.findIndex((e) => e.ref === imgRef);
      if (idx < 0) idx = 0;
      let currentRef = list[idx].ref;
      let currentMsg = list[idx].msg;
      let currentRoomId = list[idx].roomId || '';

      const wrap = document.createElement('div');
      wrap.className = 'photo-viewer';

      const countEl = document.createElement('div');
      countEl.className = 'photo-viewer-count';
      const roomInfoEl = document.createElement('div');
      roomInfoEl.className = 'photo-viewer-room hidden';
      const roomTitleEl = document.createElement('span');
      roomTitleEl.className = 'photo-viewer-room-title';
      const roomTopicEl = document.createElement('span');
      roomTopicEl.className = 'photo-viewer-room-topic';
      roomInfoEl.appendChild(roomTitleEl);
      roomInfoEl.appendChild(roomTopicEl);
      const totalEl = document.createElement('div');
      totalEl.className = 'photo-viewer-total';

      const closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.className = 'photo-viewer-close';
      closeBtn.setAttribute('aria-label', '닫기');
      closeBtn.textContent = '×';
      closeBtn.addEventListener('click', () => wrap.remove());

      const moreBtn = document.createElement('button');
      moreBtn.type = 'button';
      moreBtn.className = 'photo-viewer-more';
      moreBtn.setAttribute('aria-label', '더보기');
      moreBtn.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="5" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="12" cy="19" r="1.8"/></svg>';

      const menuBox = document.createElement('div');
      menuBox.className = 'photo-viewer-menu hidden';
      const jumpBtn = document.createElement('button');
      jumpBtn.type = 'button';
      jumpBtn.textContent = '대화 내용 보기';
      jumpBtn.addEventListener('click', async (e) => {
        e.stopPropagation();
        menuBox.classList.add('hidden');
        const targetRef = currentRef;
        let targetId = currentMsg && currentMsg.id ? currentMsg.id : '';
        const targetRoom = currentRoomId || currentId || '';
        wrap.remove();
        if (opts && typeof opts.onBeforeJump === 'function') opts.onBeforeJump();
        if (targetRoom && currentId !== targetRoom) {
          await openRoom(targetRoom);
        }
        stickBottom = false;
        if (!targetId && activeRoom && Array.isArray(activeRoom.msgs)) {
          const found = activeRoom.msgs.find((m) => (m.imgs && m.imgs.includes(targetRef)) || m.img === targetRef);
          if (found) targetId = found.id;
        }
        if (!targetId) { toast('원본 대화를 찾지 못했어요'); return; }
        setTimeout(() => {
          const node = document.querySelector('#msgs .msg[data-id="' + CSS.escape(targetId) + '"]');
          if (!node) { toast('원본 대화를 찾지 못했어요'); return; }
          node.scrollIntoView({ behavior: 'smooth', block: 'center' });
          node.classList.add('flash-hit');
          setTimeout(() => node.classList.remove('flash-hit'), 1800);
        }, 120);
      });
      menuBox.appendChild(jumpBtn);

      moreBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        menuBox.classList.toggle('hidden');
      });

      const actionsBox = document.createElement('div');
      actionsBox.className = 'photo-viewer-actions';
      actionsBox.appendChild(moreBtn);
      actionsBox.appendChild(closeBtn);
      actionsBox.appendChild(menuBox);

      const prevBtn = document.createElement('button');
      prevBtn.type = 'button';
      prevBtn.className = 'photo-viewer-nav prev';
      prevBtn.setAttribute('aria-label', '이전 사진');
      prevBtn.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"/></svg>';
      if (list.length <= 1) prevBtn.classList.add('hidden');

      const nextBtn = document.createElement('button');
      nextBtn.type = 'button';
      nextBtn.className = 'photo-viewer-nav next';
      nextBtn.setAttribute('aria-label', '다음 사진');
      nextBtn.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>';
      if (list.length <= 1) nextBtn.classList.add('hidden');

      const frame = document.createElement('div');
      frame.className = 'photo-viewer-frame';
      frame.addEventListener('click', (e) => e.stopPropagation());

      const img = document.createElement('img');
      img.src = imageSrc(currentRef);
      img.alt = '사진 크게 보기';
      img.style.touchAction = 'none';
      img.style.transformOrigin = 'center center';
      img.style.transition = 'transform 80ms ease-out';

      let scale = 1;
      let tx = 0;
      let ty = 0;
      let startDist = 0;
      let startScale = 1;
      let panX = 0;
      let panY = 0;
      let startTx = 0;
      let startTy = 0;
      let panning = false;
      let swipeStartX = 0;
      let swipeStartY = 0;
      let swiping = false;
      let lastTap = 0;

      function applyTransform(instant) {
        img.style.transition = instant ? 'none' : 'transform 140ms ease-out';
        if (scale <= 1) {
          scale = 1;
          tx = 0;
          ty = 0;
        } else {
          const maxX = Math.max(0, (img.offsetWidth * (scale - 1)) / 2);
          const maxY = Math.max(0, (img.offsetHeight * (scale - 1)) / 2);
          tx = Math.max(-maxX, Math.min(maxX, tx));
          ty = Math.max(-maxY, Math.min(maxY, ty));
        }
        img.style.transform = 'translate(' + tx + 'px, ' + ty + 'px) scale(' + scale + ')';
      }

      function syncNav() {
        const curMsg = list[idx] ? list[idx].msg : null;
        const bundleImgs = (curMsg && Array.isArray(curMsg.imgs) && curMsg.imgs.length)
          ? curMsg.imgs.filter((r) => r && r !== 'deleted')
          : [currentRef];
        const bIdx = Math.max(0, bundleImgs.indexOf(currentRef));
        countEl.textContent = (bIdx + 1) + ' / ' + bundleImgs.length;
        countEl.classList.toggle('hidden', bundleImgs.length <= 1);
        if (opts && opts.fromSettings) {
          const rm = findRoom(currentRoomId);
          const rt = (rm && rm.title) ? rm.title : '';
          const rp = (rm && rm.topic) ? rm.topic : '';
          roomTitleEl.textContent = rt;
          roomTopicEl.textContent = rp;
          roomTopicEl.classList.toggle('hidden', !rp);
          roomInfoEl.classList.toggle('hidden', !rt);
        } else {
          roomInfoEl.classList.add('hidden');
        }
        totalEl.textContent = (idx + 1) + ' / ' + list.length;
        totalEl.classList.toggle('hidden', list.length <= 1);
        prevBtn.classList.toggle('hidden', list.length <= 1 || idx <= 0);
        nextBtn.classList.toggle('hidden', list.length <= 1 || idx >= list.length - 1);
      }

      function showAt(nextIdx) {
        if (nextIdx < 0 || nextIdx >= list.length) return;
        const dir = nextIdx > idx ? 1 : -1;
        idx = nextIdx;
        currentRef = list[idx].ref;
        currentMsg = list[idx].msg;
        currentRoomId = list[idx].roomId || '';
        scale = 1;
        tx = 0;
        ty = 0;
        img.style.transition = 'transform 110ms ease-out, opacity 110ms ease-out';
        img.style.opacity = '0.2';
        img.style.transform = 'translateX(' + (-dir * 36) + 'px)';
        setTimeout(() => {
          img.style.transition = 'none';
          img.src = imageSrc(currentRef);
          img.style.transform = 'translateX(' + (dir * 36) + 'px)';
          requestAnimationFrame(() => {
            requestAnimationFrame(() => {
              img.style.transition = 'transform 180ms ease-out, opacity 180ms ease-out';
              img.style.opacity = '1';
              img.style.transform = 'translate(0px, 0px) scale(1)';
            });
          });
        }, 90);
        syncNav();
      }

      prevBtn.addEventListener('click', (e) => { e.stopPropagation(); showAt(idx - 1); });
      nextBtn.addEventListener('click', (e) => { e.stopPropagation(); showAt(idx + 1); });
      syncNav();

      function touchDist(t1, t2) {
        const dx = t1.clientX - t2.clientX;
        const dy = t1.clientY - t2.clientY;
        return Math.sqrt(dx * dx + dy * dy);
      }

      img.addEventListener('touchstart', (e) => {
        if (e.touches.length === 2) {
          e.preventDefault();
          panning = false;
          swiping = false;
          startDist = touchDist(e.touches[0], e.touches[1]);
          startScale = scale;
        } else if (e.touches.length === 1) {
          const now = Date.now();
          if (now - lastTap < 280) {
            e.preventDefault();
            scale = scale > 1.1 ? 1 : 2.2;
            tx = 0;
            ty = 0;
            applyTransform(false);
            lastTap = 0;
            return;
          }
          lastTap = now;
          if (scale > 1.05) {
            panning = true;
            swiping = false;
            panX = e.touches[0].clientX;
            panY = e.touches[0].clientY;
            startTx = tx;
            startTy = ty;
          } else if (list.length > 1) {
            swiping = true;
            swipeStartX = e.touches[0].clientX;
            swipeStartY = e.touches[0].clientY;
          }
        }
      }, { passive: false });

      img.addEventListener('touchmove', (e) => {
        if (e.touches.length === 2 && startDist > 0) {
          e.preventDefault();
          const d = touchDist(e.touches[0], e.touches[1]);
          scale = Math.max(1, Math.min(4, startScale * (d / startDist)));
          applyTransform(true);
        } else if (e.touches.length === 1 && panning && scale > 1.05) {
          e.preventDefault();
          tx = startTx + (e.touches[0].clientX - panX);
          ty = startTy + (e.touches[0].clientY - panY);
          applyTransform(true);
        } else if (e.touches.length === 1 && swiping && scale <= 1.05) {
          const dx = e.touches[0].clientX - swipeStartX;
          const dy = e.touches[0].clientY - swipeStartY;
          if (Math.abs(dx) > Math.abs(dy)) {
            e.preventDefault();
            img.style.transition = 'none';
            img.style.transform = 'translateX(' + (dx * 0.45) + 'px)';
          }
        }
      }, { passive: false });

      img.addEventListener('touchend', (e) => {
        if (e.touches.length < 2) startDist = 0;
        if (e.touches.length === 0) {
          let moved = false;
          if (swiping && scale <= 1.05 && e.changedTouches && e.changedTouches[0]) {
            const dx = e.changedTouches[0].clientX - swipeStartX;
            const dy = e.changedTouches[0].clientY - swipeStartY;
            if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy)) {
              if (dx < 0 && idx < list.length - 1) { showAt(idx + 1); moved = true; }
              else if (dx > 0 && idx > 0) { showAt(idx - 1); moved = true; }
            }
          }
          swiping = false;
          panning = false;
          if (!moved && scale <= 1.05) {
            scale = 1;
            applyTransform(false);
          }
        }
      });

      const bar = document.createElement('div');
      bar.className = 'photo-viewer-bar';
      bar.addEventListener('click', (e) => e.stopPropagation());

      const shareBtn = document.createElement('button');
      shareBtn.type = 'button';
      shareBtn.className = 'photo-viewer-btn';
      shareBtn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/></svg><span>공유</span>';
      shareBtn.addEventListener('click', async () => {
        try {
          const res = await fetch(imageSrc(currentRef));
          if (!res.ok) return;
          const blob = await res.blob();
          const ext = (blob.type && blob.type.split('/')[1]) ? blob.type.split('/')[1].replace('jpeg', 'jpg') : 'jpg';
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = 'subchat_' + String(currentRef).replace(/[^a-zA-Z0-9_-]/g, '') + '.' + ext;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(url), 4000);
        } catch (e) {}
      });

      const delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'photo-viewer-btn danger';
      delBtn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16"/><path d="M9 7V5h6v2"/><path d="M6 7l1 13h10l1-13"/></svg><span>삭제</span>';
      delBtn.addEventListener('click', () => {
        openConfirmModal('이 사진을 삭제할까요?', '삭제', async () => {
          const dead = currentRef;
          const deadMsg = currentMsg;
          if (!(await apiDelete('api/image/' + encodeURIComponent(dead)))) {
            toast('삭제하지 못했어요. 잠시 후 다시 시도해 주세요.');
            return;
          }
          roomCacheDrop(currentId);
          localImgCache.delete(dead);
          list.splice(idx, 1);
          if (deadMsg && Array.isArray(deadMsg.imgs)) {
            deadMsg.imgs = deadMsg.imgs.filter((x) => x !== dead);
          } else if (activeRoom && Array.isArray(activeRoom.msgs)) {
            for (const m of activeRoom.msgs) {
              if (Array.isArray(m.imgs) && m.imgs.includes(dead)) {
                m.imgs = m.imgs.filter((x) => x !== dead);
              }
            }
          }
          if (opts && typeof opts.onDeleted === 'function') opts.onDeleted(dead);
          if (currentId) renderRoom();
          toast('사진을 지웠습니다');
          if (!list.length) {
            wrap.remove();
          } else {
            showAt(Math.min(idx, list.length - 1));
          }
        });
      });

      const topBar = document.createElement('div');
      topBar.className = 'photo-viewer-top';
      topBar.addEventListener('click', (e) => e.stopPropagation());
      topBar.appendChild(roomInfoEl);
      topBar.appendChild(countEl);
      topBar.appendChild(actionsBox);

      bar.appendChild(shareBtn);
      bar.appendChild(delBtn);
      frame.appendChild(img);
      wrap.appendChild(topBar);
      wrap.appendChild(prevBtn);
      wrap.appendChild(frame);
      wrap.appendChild(nextBtn);
      wrap.appendChild(bar);
      wrap.appendChild(totalEl);
      wrap.addEventListener('click', () => {
        if (!menuBox.classList.contains('hidden')) { menuBox.classList.add('hidden'); return; }
        wrap.remove();
      });
      document.body.appendChild(wrap);
      openLayer('photo-viewer', () => {
        if (!wrap.isConnected) return false;
        wrap.remove();
        return true;
      });
    }

    function openMediaList(filterRoomId) {
      openMediaListInner(filterRoomId).catch((err) => toast('사진 목록을 열지 못했어요: ' + (err && err.message ? err.message : err)));
    }

    async function openMediaListInner(filterRoomId) {
      let media = [];
      try {
        const res = await fetch('api/media', { cache: 'no-store' });
        if (res.ok) {
          const d = await res.json();
          media = (d.items || []).map((x) => ({ src: x.id, roomId: x.room_id || '', roomTitle: x.room_title || '기타', size: x.size, at: x.at }));
        } else {
          media = collectMedia();
        }
      } catch (e) {
        try { media = collectMedia(); } catch (e2) { media = []; }
      }
      if (filterRoomId) {
        media = media.filter((m) => m.roomId === filterRoomId);
      }

      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card';

      const q = document.createElement('div');
      q.className = 'modal-q';
      q.textContent = '공유된 미디어 ' + media.length + '장';

      let selectedRoom = 'all';
      const tabs = document.createElement('select');
      tabs.className = 'media-select';
      tabs.addEventListener('change', () => {
        selectedRoom = tabs.value || 'all';
        drawGrid();
      });

      function drawTabs() {
        tabs.textContent = '';
        const counts = new Map();
        const titles = new Map();
        for (const item of media) {
          const rid = item.roomId || 'etc';
          counts.set(rid, (counts.get(rid) || 0) + 1);
          if (!titles.has(rid)) titles.set(rid, item.roomTitle || (findRoom(rid) || {}).title || '기타');
        }
        if (selectedRoom !== 'all' && !counts.has(selectedRoom)) selectedRoom = 'all';
        const defs = [['all', '전체 (' + media.length + ')']];
        for (const [rid, cnt] of counts.entries()) {
          defs.push([rid, titles.get(rid) + ' (' + cnt + ')']);
        }
        for (const [rid, label] of defs) {
          const opt = document.createElement('option');
          opt.value = rid;
          opt.textContent = label;
          if (selectedRoom === rid) opt.selected = true;
          tabs.appendChild(opt);
        }
        tabs.classList.toggle('hidden', counts.size <= 1);
      }

      const grid = document.createElement('div');
      grid.className = 'media-grid';

      const row = document.createElement('div');
      row.className = 'modal-row';
      const delBtn = document.createElement('button');
      delBtn.className = 'modal-no';
      delBtn.type = 'button';
      delBtn.textContent = '삭제';
      const saveBtn = document.createElement('button');
      saveBtn.className = 'modal-no';
      saveBtn.type = 'button';
      saveBtn.textContent = '공유';
      const close = document.createElement('button');
      close.className = 'modal-yes';
      close.type = 'button';
      close.textContent = '닫기';
      close.addEventListener('click', () => wrap.remove());
      row.appendChild(delBtn);
      row.appendChild(saveBtn);
      row.appendChild(close);

      let picked = new Set();

      function syncButtons() {
        delBtn.disabled = picked.size === 0;
        delBtn.style.opacity = picked.size ? '1' : '.5';
        delBtn.textContent = picked.size ? '삭제 (' + picked.size + ')' : '삭제';
        saveBtn.disabled = picked.size !== 1;
        saveBtn.style.opacity = picked.size === 1 ? '1' : '.4';
        saveBtn.textContent = picked.size > 1 ? '공유 (1장만)' : '공유';
      }

      saveBtn.addEventListener('click', async () => {
        if (!picked.size) return;
        const targets = [...picked];
        for (let i = 0; i < targets.length; i++) {
          const item = targets[i];
          try {
            const res = await fetch(imageSrc(item.src));
            if (!res.ok) continue;
            const blob = await res.blob();
            const ext = (blob.type && blob.type.split('/')[1]) ? blob.type.split('/')[1].replace('jpeg', 'jpg') : 'jpg';
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'subchat_' + String(item.src || i).replace(/[^a-zA-Z0-9_-]/g, '') + '.' + ext;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(url), 4000);
          } catch (e) {}
        }
      });

      function drawGrid() {
        grid.textContent = '';
        picked = new Set();
        const visible = selectedRoom === 'all'
          ? media
          : media.filter((m) => (m.roomId || 'etc') === selectedRoom);
        q.textContent = '공유된 미디어 ' + visible.length + '장';
        if (!visible.length) {
          const empty = document.createElement('div');
          empty.className = 'storage-note media-empty';
          empty.textContent = '공유된 사진이 없습니다.';
          grid.appendChild(empty);
          syncButtons();
          return;
        }
        for (const item of visible) {
          const cell = document.createElement('div');
          cell.className = 'media-item';
          const img = document.createElement('img');
          img.loading = 'lazy';
          img.src = imageSrc(item.src);
          img.alt = '사진';
          const mark = document.createElement('span');
          mark.className = 'media-check';
          mark.addEventListener('click', (e) => {
            e.stopPropagation();
            if (picked.has(item)) {
              picked.delete(item);
              cell.classList.remove('picked');
            } else {
              picked.add(item);
              cell.classList.add('picked');
            }
            syncButtons();
          });
          cell.appendChild(img);
          cell.appendChild(mark);
          cell.addEventListener('click', () => {
            openPhotoViewer(item.src, null, {
              items: visible,
              roomId: item.roomId,
              fromSettings: !filterRoomId,
              onDeleted: (dead) => {
                media = media.filter((m) => m.src !== dead);
                drawTabs();
                drawGrid();
                refreshStorageRow();
              },
              onBeforeJump: () => {
                wrap.remove();
                const ss = document.getElementById('settings-sheet');
                if (ss && !ss.classList.contains('hidden')) {
                  ss.classList.add('hidden');
                  updateBackFab();
                }
              }
            });
          });
          grid.appendChild(cell);
        }
        syncButtons();
      }

      delBtn.addEventListener('click', () => {
        if (!picked.size) return;
        const targets = [...picked];
        openDeleteConfirm(targets, async () => {
          const removed = [];
          for (const item of targets) {
            if (await apiDelete('api/image/' + encodeURIComponent(item.src))) {
              roomCacheDrop(currentId);
              removeMedia(item);
              removed.push(item);
            }
          }
          // 서버에서 지워진 사진만 이 화면에서 뺀다
          media = media.filter((m) => !removed.includes(m));
          drawTabs();
          drawGrid();
          refreshStorageRow();
          if (removed.length === targets.length) toast(targets.length + '장의 사진을 지웠습니다');
          else toast('삭제하지 못했어요. 잠시 후 다시 시도해 주세요.');
        });
      });

      drawTabs();
      drawGrid();

      card.appendChild(q);
      card.appendChild(tabs);
      card.appendChild(grid);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      openLayer('media', () => {
        if (!wrap.isConnected) return false;
        wrap.remove();
        return true;
      });
    }

    function toast(text) {
      const el = document.createElement('div');
      el.className = 'toast';
      el.textContent = text;
      document.body.appendChild(el);
      setTimeout(() => el.classList.add('show'), 10);
      setTimeout(() => {
        el.classList.remove('show');
        setTimeout(() => el.remove(), 220);
      }, 1600);
    }

    function openDeleteConfirm(items, done) {
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card';
      const q = document.createElement('div');
      q.className = 'modal-q';
      q.textContent = '선택한 항목들을 삭제합니다.';
      const note = document.createElement('div');
      note.className = 'storage-note';
      note.textContent = items.length + '장의 사진이 지워지고 되돌릴 수 없습니다.';
      const row = document.createElement('div');
      row.className = 'modal-row';
      const cancel = document.createElement('button');
      cancel.className = 'modal-no';
      cancel.type = 'button';
      cancel.textContent = '취소';
      cancel.addEventListener('click', () => wrap.remove());
      const ok = document.createElement('button');
      ok.className = 'modal-yes';
      ok.type = 'button';
      ok.textContent = '확인';
      ok.addEventListener('click', () => {
        wrap.remove();
        done();
      });
      row.appendChild(cancel);
      row.appendChild(ok);
      card.appendChild(q);
      card.appendChild(note);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      openLayer('confirm', () => {
        if (!wrap.isConnected) return false;
        wrap.remove();
        return true;
      });
    }

    // api/media 항목에는 msg 가 없으므로 사진 id 로 메시지를 찾는다.
    function removeMedia(item) {
      const src = item && item.src;
      if (!src) return false;
      localImgCache.delete(src);
      let hit = false;
      const strip = (m) => {
        if (!m || !Array.isArray(m.imgs) || m.imgs.indexOf(src) < 0) return false;
        m.imgs = m.imgs.filter((x) => x !== src);
        if (!m.imgs.length) delete m.imgs;
        m._saved = false;
        return true;
      };
      try {
        if (activeRoom && Array.isArray(activeRoom.msgs)) {
          for (const m of activeRoom.msgs) if (strip(m)) hit = true;
        }
        for (const meta of rooms()) {
          let r = null;
          try { r = loadRoom(meta.id); } catch (e) { r = null; }
          if (!r) continue;
          let changed = false;
          for (const m of r.msgs) if (strip(m)) changed = true;
          if (!changed) continue;
          hit = true;
          saveRoom(r);
        }
        if (src.indexOf(IMG_PREFIX) === 0 && localStorage.getItem(src) !== null) {
          try { localStorage.setItem(src, 'deleted'); } catch (e) {}
        }
        if (hit) {
          if (currentId) { try { renderRoom(); } catch (e) {} }
          updateStorageWarn();
        }
      } catch (e) {}
      return hit;
    }

    function downloadBlob(blob, name) {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
    }

    // 글은 텍스트 파일로, 사진은 사진 파일로 공유 창에 넘긴다.
    async function shareMessage(msg) {
      try {
        const imgs = Array.isArray(msg.imgs) ? msg.imgs : [];
        if (imgs.length) {
          const ref = imgs[0];
          const res = await fetch(imageSrc(ref));
          if (!res.ok) { toast('사진을 불러오지 못했어요'); return; }
          const blob = await res.blob();
          const ext = (blob.type && blob.type.split('/')[1]) ? blob.type.split('/')[1].replace('jpeg', 'jpg') : 'jpg';
          downloadBlob(blob, 'subchat_' + String(ref).replace(/[^a-zA-Z0-9_-]/g, '') + '.' + ext);
          if (imgs.length > 1) toast('사진 ' + imgs.length + '장 중 첫 장만 공유했어요');
          return;
        }
        const text = String(msg.t || '').trim();
        if (!text) { toast('공유할 내용이 없어요'); return; }
        downloadBlob(new Blob([text], { type: 'text/plain;charset=utf-8' }), 'subchat_' + String(msg.id || Date.now()).replace(/[^a-zA-Z0-9_-]/g, '') + '.txt');
      } catch (e) {
        toast('공유하지 못했어요');
      }
    }

    function openMessageMenu(msg, anchor) {
      const overlay = document.createElement('div');
      overlay.className = 'msg-overlay';

      const pop = document.createElement('div');
      pop.className = 'msg-pop';

      const bar = document.createElement('div');
      bar.className = 'react-bar';
      const emojis = ['👍', '❤️', '😂', '😮', '😢', '👏', '🔥'];
      for (const emoji of emojis) {
        const b = document.createElement('button');
        b.className = 'react-btn';
        b.type = 'button';
        b.textContent = emoji;
        b.addEventListener('click', () => {
          close();
          setReaction(msg, emoji);
        });
        bar.appendChild(b);
      }
      const more = document.createElement('button');
      more.className = 'react-more';
      more.type = 'button';
      more.textContent = '+';
      more.addEventListener('click', () => {
        close();
        showCopySheet(msg.t || '');
      });
      bar.appendChild(more);

      const menu = document.createElement('div');
      menu.className = 'msg-pop-menu';
      const items = [];
      const shareIcon = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/></svg>';
      if (String(msg.t || '').trim() || (Array.isArray(msg.imgs) && msg.imgs.length)) {
        items.push([shareIcon, '공유', async () => { close(); await shareMessage(msg); }]);
      }
      items.push(
        ['↩', '답장', () => { close(); showReplyBar(msg); document.getElementById('input').focus(); }],
        ['⧉', '복사', async () => {
          close();
          const ok = await copyText(msg.t || '');
          if (!ok) showCopySheet(msg.t || '');
        }],

        ['⇱', '선택', () => { close(); selectBubbleText(anchor.querySelector('.bubble')); }],
        ['🗑', '삭제', () => {
          close();
          openConfirmModal('이 메시지를 삭제할까요?', '삭제', async () => {
            // 보내지 못한 메시지는 서버에 없으니 이 기기에서만 지운다
            const localOnly = msg.failed && unsent.has(msg.id);
            if (msg.pending || (!localOnly && !(await apiDelete('api/message/' + encodeURIComponent(msg.id))))) {
              toast('삭제하지 못했어요. 잠시 후 다시 시도해 주세요.');
              return;
            }
            unsent.delete(msg.id);
            roomCacheDrop(currentId);
            if (Array.isArray(msg.imgs)) for (const ref of msg.imgs) localImgCache.delete(ref);
            if (activeRoom && Array.isArray(activeRoom.msgs)) {
              activeRoom.msgs = activeRoom.msgs.filter((x) => x.id !== msg.id);
            }
            renderRoom();
            toast('메시지를 삭제했어요');
          });
        }]
      );
      if (msg.react) items.push(['⦸', '반응 지우기', () => { close(); setReaction(msg, ''); }]);

      for (const [icon, label, fn] of items) {
        const b = document.createElement('button');
        b.type = 'button';
        const i = document.createElement('span');
        i.style.width = '16px';
        i.style.display = 'inline-flex';
        if (icon.indexOf('<svg') === 0) i.innerHTML = icon;
        else i.textContent = icon;
        const t = document.createElement('span');
        t.textContent = label;
        b.appendChild(i);
        b.appendChild(t);
        b.addEventListener('click', fn);
        menu.appendChild(b);
      }

      pop.appendChild(bar);
      pop.appendChild(menu);
      document.body.appendChild(overlay);
      document.body.appendChild(pop);

      // 말풍선 옆에 붙인다
      const rect = anchor.getBoundingClientRect();
      const popW = Math.min(260, window.innerWidth - 24);
      pop.style.width = popW + 'px';
      const left = Math.min(Math.max(12, rect.left), window.innerWidth - popW - 12);
      pop.style.left = left + 'px';
      const below = rect.bottom + 10;
      const estH = 190 + (items.length > 4 ? 34 : 0);
      pop.style.top = (below + estH < window.innerHeight ? below : Math.max(12, rect.top - estH)) + 'px';

      function close() {
        overlay.remove();
        pop.remove();
      }
      overlay.addEventListener('click', close);
    }

    // 클립보드가 막힌 환경에서는 글자를 직접 선택해 복사할 수 있게 보여 준다.
    function showCopySheet(text) {
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card';
      const q = document.createElement('div');
      q.className = 'modal-q';
      q.textContent = '이 글자를 길게 눌러 복사하세요';
      const area = document.createElement('textarea');
      area.className = 'field';
      area.rows = 5;
      area.value = text;
      area.readOnly = true;
      area.style.marginTop = '10px';
      const row = document.createElement('div');
      row.className = 'modal-row';
      const close = document.createElement('button');
      close.className = 'modal-no';
      close.type = 'button';
      close.textContent = '닫기';
      close.addEventListener('click', () => wrap.remove());
      row.appendChild(close);
      card.appendChild(q);
      card.appendChild(area);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      area.focus();
      area.select();
    }

    function alertFallback(text) {
      const room = findRoom(currentId);
      if (!room) return;
      room.msgs.push({ r: 'a', t: text, at: Date.now() });
      room.at = Date.now();
      saveRoom(room);
      renderRoom();
    }

    let backWasTyping = false;
    const backBtn = document.getElementById('back-fab');
    backBtn.addEventListener('pointerdown', () => {
      const input = document.getElementById('input');
      backWasTyping = document.activeElement === input;
    });
    backBtn.addEventListener('click', () => {
      const input = document.getElementById('input');
      if (backWasTyping) {
        backWasTyping = false;
        input.blur();
        return;
      }
      goBack();
    });
    document.getElementById('new-room').addEventListener('click', openSheet);
    document.getElementById('cancel-room').addEventListener('click', closeSheet);
    document.getElementById('create-room').addEventListener('click', createRoom);

    function draftKey(id) { return 'df:' + id; }

    function saveDraft(id, val) {
      if (!id) return;
      try {
        if (val) localStorage.setItem(draftKey(id), val);
        else localStorage.removeItem(draftKey(id));
      } catch (e) {}
    }

    function loadDraft(id) {
      try { return localStorage.getItem(draftKey(id)) || ''; } catch (e) { return ''; }
    }

    document.getElementById('input').addEventListener('input', (e) => {
      const el = e.target;
      el.style.height = 'auto';
      el.style.height = Math.min(100, el.scrollHeight) + 'px';
      saveDraft(currentId, el.value);
    });

    document.getElementById('reply-close').addEventListener('click', hideReplyBar);

    document.getElementById('send').addEventListener('click', (e) => {
      const input = document.getElementById('input');
      const text = input.value.trim();
      const room = activeRoom && activeRoom.id === currentId ? activeRoom : loadRoom(currentId);

      if (!text && !pendingImgs.length) {
        const last = room && room.msgs.length ? room.msgs[room.msgs.length - 1] : null;
        if (last && last.r === 'u') return; // 알림만 보내는 경우
        e.preventDefault();
        input.focus();
        return;
      }
      if (!room) return;

      let outText = text;
      if (replyCtx) {
        const quoted = (replyCtx.t || '사진').slice(0, 80).replace(/\n/g, ' ');
        outText = '↩ ' + quoted + '\n' + text;
      }
      const imgsToSend = pendingImgs.slice();
      input.value = '';
      input.style.height = 'auto';
      hideReplyBar();
      saveDraft(currentId, '');
      clearPending();
      sendMsg(room, outText, imgsToSend);
    });

    async function postJson(url, payload) {
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      let d = null;
      try { d = await res.json(); } catch (e) { d = null; }
      if (!res.ok || (d && d.ok === false)) throw new Error((d && d.error) || ('http ' + res.status));
      return d || {};
    }

    // 내 메시지를 방에 올리고 서버로 보낸다. 상태는 msg.pending / msg.failed 로 알 수 있다.
    // fileInfo: { id, name, size, mime, data_url }
    function sendMsg(room, text, imgSrcs, fileInfo) {
      const now = Date.now();
      const images = (imgSrcs || []).map((src) => {
        const iid = 'im:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
        localImgCache.set(iid, src);
        return { id: iid, data_url: src, done: false };
      });
      const msg = { id: msgId(), r: 'u', t: text, at: now, pending: true, failed: false };
      const p = { room_id: room.id, t: text, at: now, images, file: null };
      if (images.length) msg.imgs = images.map((i) => i.id);
      if (fileInfo) {
        msg.file = { id: fileInfo.id, name: fileInfo.name, size: fileInfo.size, mime: fileInfo.mime };
        p.file = Object.assign({ done: false }, fileInfo);
      }
      msg._send = p;
      unsent.set(msg.id, { room_id: room.id, msg });
      roomCacheDrop(room.id);
      room.msgs.push(msg);
      room.at = now;
      room.typing = true;
      stickBottom = true;
      renderRoom();
      startLivePoll(room.id);
      deliverMsg(msg);
    }

    // 사진, 파일, 메시지 순서로 올린다. 이미 올라간 것은 다시 보내지 않는다.
    async function deliverMsg(msg) {
      const p = msg._send;
      if (!p) return;
      msg.pending = true;
      msg.failed = false;
      try {
        for (const im of p.images) {
          if (im.done) continue;
          await postJson('api/image', { id: im.id, room_id: p.room_id, data_url: im.data_url, at: p.at });
          im.done = true;
          localImgCache.delete(im.id);
        }
        if (p.file && !p.file.done) {
          await postJson('api/file', {
            id: p.file.id, room_id: p.room_id, name: p.file.name, mime: p.file.mime, data_url: p.file.data_url, at: p.at
          });
          p.file.done = true;
        }
        const body = { id: msg.id, room_id: p.room_id, r: 'u', t: p.t, at: p.at };
        if (p.images.length) body.imgs = p.images.map((i) => i.id);
        if (p.file) body.file = { id: p.file.id, name: p.file.name, size: p.file.size, mime: p.file.mime };
        const d = await postJson('api/message', body);
        if (typeof d.seq === 'number') msg.seq = d.seq;
        msg.pending = false;
        delete msg._send;
        unsent.delete(msg.id);
        roomCacheDrop(p.room_id);
      } catch (err) {
        msg.pending = false;
        msg.failed = true;
        if (activeRoom && activeRoom.id === p.room_id) activeRoom.typing = false;
        toast('메시지를 보내지 못했어요. 연결을 확인해 주세요.');
      }
      if (currentId === p.room_id && activeRoom) renderRoom();
      updateStorageWarn();
    }

    // 보내지 못한 메시지를 다시 보낸다. 화면의 다시 보내기 버튼이 부른다.
    function retrySend(msgId) {
      const u = unsent.get(msgId);
      if (!u || !u.msg.failed || u.msg.pending || !u.msg._send) return false;
      u.msg.failed = false;
      u.msg.pending = true;
      if (currentId === u.room_id && activeRoom) {
        activeRoom.typing = true;
        renderRoom();
        startLivePoll(u.room_id);
      }
      deliverMsg(u.msg);
      return true;
    }

    let pollTimer = null;
    let pollStartedAt = 0;
    let pollInFlight = false;
    let lastAnimateId = null;

    function stopLivePoll() {
      if (pollTimer) {
        clearTimeout(pollTimer);
        pollTimer = null;
      }
    }

    async function checkBackendReplies(roomId) {
      if (!roomId || pollInFlight) return false;
      const room = activeRoom && activeRoom.id === roomId ? activeRoom : null;
      if (!room) return false;
      let maxSeq = 0;
      for (const m of room.msgs) {
        if (typeof m.seq === 'number' && m.seq > maxSeq) maxSeq = m.seq;
      }
      pollInFlight = true;
      try {
        const base = 'api/room/' + encodeURIComponent(roomId);
        const res = await fetch(base + '?after_seq=' + maxSeq, { cache: 'no-store' });
        if (!res.ok) return false;
        const data = await res.json();
        if (!data || data.ok === false || activeRoom !== room || currentId !== roomId) return false;
        const prevTyping = !!room.typing;
        let list = [];
        let added = 0;
        let changed = false;
        if (data.rev !== undefined && room.rev !== undefined && data.rev !== room.rev) {
          // PC 쪽 삭제, 반응, 수정까지 보이도록 방 전체를 다시 받아 서버 쪽 메시지를 통째로 바꾼다.
          const res2 = await fetch(base, { cache: 'no-store' });
          if (!res2.ok) return false;
          const full = await res2.json();
          if (!full || !full.ok || activeRoom !== room || currentId !== roomId) return false;
          const had = new Set(room.msgs.map((x) => x.id));
          roomCachePut(roomId, full);
          applyServerRoom(room, full);
          list = room.msgs.filter((x) => x.id && !had.has(x.id));
          for (const m of list) if (m.r === 'a') lastAnimateId = m.id;
          added = list.length;
          changed = true;
        } else {
          list = Array.isArray(data.msgs) ? data.msgs : [];
          for (const m of list) {
            if (!m || !m.id) continue;
            if (room.msgs.some((x) => x.id === m.id)) continue;
            room.msgs.push(m);
            room.at = Math.max(room.at || 0, m.at || Date.now());
            if (m.r === 'a') lastAnimateId = m.id;
            added++;
          }
          if (data.rev !== undefined) room.rev = data.rev;
          room.typing = !!data.typing;
        }
        if (added || changed || prevTyping !== room.typing) {
          if (currentId === roomId) {
            if (added) stickBottom = true;
            renderRoom();
          }
        }
        if (added && list.some((m) => m.r === 'a') && !room.typing) {
          stopLivePoll();
          pollStartedAt = 0;
          return true;
        }
      } catch (e) {
      } finally {
        pollInFlight = false;
      }
      return false;
    }

    function scheduleNextPoll(roomId) {
      stopLivePoll();
      if (document.visibilityState !== 'visible' || currentId !== roomId) return;
      const elapsed = Date.now() - pollStartedAt;
      if (elapsed > 600000) return;
      const delay = elapsed < 30000 ? 2200 : 8000;
      pollTimer = setTimeout(async () => {
        const done = await checkBackendReplies(roomId);
        if (!done) scheduleNextPoll(roomId);
      }, delay);
    }

    function startLivePoll(roomId) {
      if (!roomId) return;
      pollStartedAt = Date.now();
      scheduleNextPoll(roomId);
    }

    let roomsSyncing = false;
    async function syncRoomsFromBackend(timeoutMs) {
      if (roomsSyncing) return;
      roomsSyncing = true;
      const ac = timeoutMs ? new AbortController() : null;
      const to = ac ? setTimeout(() => ac.abort(), timeoutMs) : 0;
      try {
        const res = await fetch('api/rooms', ac ? { cache: 'no-store', signal: ac.signal } : { cache: 'no-store' });
        clearTimeout(to);
        if (!res.ok) return;
        const data = await res.json();
        if (Array.isArray(data.rooms)) {
          if (!data.rooms.length) {
            await migrateLocalToBackend();
            const res2 = await fetch('api/rooms', { cache: 'no-store' });
            if (res2.ok) {
              const d2 = await res2.json();
              dbRoomsCache = d2.rooms || [];
            }
          } else {
            dbRoomsCache = data.rooms;
          }
          if (!currentId) renderList();
        }
      } catch (e) {
      } finally {
        clearTimeout(to);
        roomsSyncing = false;
        roomsPending = false;
        // offline or failed: fall back to the local metas so the page is not blank
        if (dbRoomsCache === null && !currentId) renderList();
      }
    }

    async function migrateLocalToBackend() {
      const localRooms = [];
      let idx = [];
      try { idx = JSON.parse(localStorage.getItem('rooms:index') || '[]'); } catch (e) { idx = []; }
      if (!Array.isArray(idx) || !idx.length) return;
      const batchMsgs = [];
      const reads = [];
      for (const id of idx) {
        let meta = null;
        try { meta = JSON.parse(localStorage.getItem(PREFIX + id) || 'null'); } catch (e) { meta = null; }
        if (!meta) continue;
        localRooms.push({
          id,
          title: meta.title || '방',
          topic: meta.topic || '',
          at: meta.at || Date.now(),
          pinned: localStorage.getItem(PIN_PREFIX + id) === '1'
        });
        const rd = Number(localStorage.getItem('rd:' + id) || 0);
        if (rd) reads.push({ room_id: id, read_at: rd });
        const order = Array.isArray(meta.order) ? meta.order : [];
        for (let i = 0; i < order.length; i++) {
          const mid = order[i];
          let m = null;
          try { m = JSON.parse(localStorage.getItem(MSG_PREFIX + id + ':' + mid) || 'null'); } catch (e) { m = null; }
          if (!m) continue;
          const imgRefs = Array.isArray(m.imgs) ? m.imgs.slice() : (m.img ? [m.img] : []);
          for (const ref of imgRefs) {
            if (ref && ref.indexOf(IMG_PREFIX) === 0) {
              const rawImg = localStorage.getItem(ref);
              if (rawImg && rawImg.indexOf('data:image/') === 0) {
                try {
                  await fetch('api/image', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ id: ref, room_id: id, data_url: rawImg, at: m.at || Date.now() })
                  });
                } catch (e) {}
              }
            }
          }
          batchMsgs.push({
            id: mid,
            room_id: id,
            seq: i + 1,
            r: m.r || 'u',
            t: m.t || '',
            at: m.at || Date.now(),
            imgs: imgRefs,
            react: m.react || ''
          });
        }
      }
      await fetch('api/migrate_batch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rooms: localRooms, messages: [], reads })
      });
      for (let i = 0; i < batchMsgs.length; i += 25) {
        await fetch('api/migrate_batch', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ rooms: [], messages: batchMsgs.slice(i, i + 25), reads: [] })
        });
      }
    }

    let bgSyncTimer = null;
    let listSyncInFlight = false;
    function startBgSync() {
      if (bgSyncTimer) return;
      bgSyncTimer = setInterval(async () => {
        if (document.visibilityState !== 'visible') return;
        if (currentId) {
          if (!pollTimer) checkBackendReplies(currentId);
        } else if (!listSyncInFlight) {
          listSyncInFlight = true;
          try { await syncRoomsFromBackend(); } finally { listSyncInFlight = false; }
        }
      }, 3500);
    }
    startBgSync();

    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') {
        stopLivePoll();
      } else if (document.visibilityState === 'visible') {
        if (currentId) {
          checkBackendReplies(currentId);
          if (pollStartedAt && (Date.now() - pollStartedAt < 600000)) scheduleNextPoll(currentId);
        } else {
          syncRoomsFromBackend();
        }
      }
    });

    (async function start() {
      showScreen('list');
      renderList(); // loading line until the first api/rooms answer
      await syncRoomsFromBackend(4000);
      if (currentId || document.getElementById('screen-list').classList.contains('hidden')) return; // user already moved on
      let lastRoom = null;
      try { lastRoom = sessionStorage.getItem(LAST_ROOM); } catch (e) {}
      if (lastRoom && findRoom(lastRoom)) {
        openRoom(lastRoom);
      } else {
        showScreen('list');
        renderList();
      }
      try { updateStorageWarn(); refreshStorageRow(); } catch (e) {}
    })();
