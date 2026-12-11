    let sortMode = 'recent';
    try { sortMode = localStorage.getItem('subchat:sort') || 'recent'; } catch (e) {}

    function renderList() {
      const list = document.getElementById('room-list');
      list.textContent = '';
      const q = searchQuery.trim().toLowerCase();
      const all = listRooms().filter((r) => {
        if (!q) return true;
        return (r.title || '').toLowerCase().indexOf(q) >= 0
          || (r.topic || '').toLowerCase().indexOf(q) >= 0;
      });
      all.sort((a, b) => {
        const pa = (a.pinned || pinOf(a.id)) ? 1 : 0;
        const pb = (b.pinned || pinOf(b.id)) ? 1 : 0;
        if (pa !== pb) return pb - pa;
        if (sortMode === 'name') {
          return (a.title || '').localeCompare(b.title || '', 'ko');
        }
        if (sortMode === 'unread') {
          const ua = a.unread || 0;
          const ub = b.unread || 0;
          if ((ua > 0) !== (ub > 0)) return ub > 0 ? 1 : -1;
          if (ua !== ub) return ub - ua;
        }
        return (b.last_at || b.at || 0) - (a.last_at || a.at || 0);
      });
      if (!all.length) {
        const empty = document.createElement('div');
        empty.className = 'empty';
        empty.textContent = roomsPending ? '불러오는 중이에요' : q
          ? '"' + searchQuery.trim() + '"와 맞는 방이 없어요.'
          : '아직 방이 없어요.\n주제 하나에 방 하나를 만들면 대화가 섞이지 않습니다.';
        list.appendChild(empty);
        return;
      }
      for (const room of all) {
        const btn = document.createElement('button');
        btn.className = 'room';
        btn.type = 'button';

        const main = document.createElement('div');
        main.className = 'room-main';

        const name = document.createElement('div');
        name.className = 'room-name';
        const nameText = document.createElement('span');
        nameText.textContent = room.title;
        name.appendChild(nameText);
        if (room.topic) {
          const tp = document.createElement('span');
          tp.className = 'topic-inline';
          tp.textContent = room.topic;
          name.appendChild(tp);
        }
        const lastR = room.lastR !== undefined ? room.lastR : (room.last_r || '');
        if (room.unread > 0) {
          const badge = document.createElement('span');
          badge.className = 'unread-badge';
          badge.textContent = room.unread > 99 ? '99+' : String(room.unread);
          name.appendChild(badge);
        } else {
          let readAt = 0;
          try { readAt = Number(localStorage.getItem('rd:' + room.id) || 0); } catch (e) { readAt = 0; }
          if (lastR === 'a' && (room.at || 0) > readAt) {
            const dot = document.createElement('span');
            dot.className = 'dot';
            name.appendChild(dot);
          }
        }

        if (loadDraft(room.id)) {
          const draft = document.createElement('span');
          draft.className = 'draft';
          draft.textContent = '⋯';
          draft.title = '쓰다 만 메시지가 있어요';
          name.appendChild(draft);
        }

        if (pinOf(room.id)) {
          const pin = document.createElement('span');
          pin.className = 'pin-mark';
          pin.textContent = '고정';
          name.appendChild(pin);
        }

        const preview = document.createElement('div');
        preview.className = 'room-preview';
        const lastText = room.last !== undefined ? room.last : (room.last_text || '');
        preview.textContent = lastText ? lastText.replace(/\n/g, ' ') : (room.topic || '아직 대화가 없어요');

        const time = document.createElement('div');
        time.className = 'room-time';
        time.textContent = listTimeStr(room.last_at || room.at);

        main.appendChild(name);
        main.appendChild(preview);

        btn.appendChild(main);
        btn.appendChild(time);
        btn.addEventListener('click', () => openRoom(room.id));

        list.appendChild(buildRoomRow(room, btn));
      }
    }

    function attachLongPress(row, msg) {
      let timer = null;
      const start = () => {
        clearTimeout(timer);
        timer = setTimeout(() => {
          timer = null;
          if (navigator.vibrate) { try { navigator.vibrate(12); } catch (e) {} }
          openMessageMenu(msg, row);
        }, 480);
      };
      const stop = () => { if (timer) { clearTimeout(timer); timer = null; } };
      let sx = 0;
      let sy = 0;
      row.addEventListener('pointerdown', (e) => {
        sx = e.clientX;
        sy = e.clientY;
        start();
      });
      row.addEventListener('pointerup', stop);
      row.addEventListener('pointercancel', stop);
      row.addEventListener('pointermove', (e) => {
        if (Math.abs(e.clientX - sx) > 10 || Math.abs(e.clientY - sy) > 10) stop();
      });
    }

    function buildRoomRow(room, btn) {
      const row = document.createElement('div');
      row.className = 'room-row';

      const actions = document.createElement('div');
      actions.className = 'room-actions';

      const pinBtn = document.createElement('button');
      pinBtn.className = 'row-act' + (pinOf(room.id) ? ' on' : '');
      pinBtn.type = 'button';
      pinBtn.setAttribute('aria-label', pinOf(room.id) ? '고정 해제' : '맨 위에 고정');
      pinBtn.innerHTML = pinOf(room.id) ? PIN_SVG_ON : PIN_SVG_OFF;
      pinBtn.addEventListener('click', () => {
        setPin(room.id, !pinOf(room.id));
        renderList();
      });

      const editBtn = document.createElement('button');
      editBtn.className = 'row-act';
      editBtn.type = 'button';
      editBtn.setAttribute('aria-label', '방 정보 수정');
      editBtn.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>';
      editBtn.addEventListener('click', () => openRoomEdit(room.id));

      const delBtn = document.createElement('button');
      delBtn.className = 'row-act danger';
      delBtn.type = 'button';
      delBtn.setAttribute('aria-label', '방 나가기');
      delBtn.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16"/><path d="M9 7V5h6v2"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>';
      delBtn.addEventListener('click', () => {
        openConfirmModal('이 방을 나갈까요?\n대화 내용이 모두 지워집니다.', '나가기', () => {
          removeRoom(room.id);
          renderList();
        });
      });

      actions.appendChild(pinBtn);
      actions.appendChild(editBtn);
      actions.appendChild(delBtn);

      const shell = document.createElement('div');
      shell.className = 'room-shell';
      shell.appendChild(btn);

      row.appendChild(actions);
      row.appendChild(shell);

      attachSwipe(row, shell);
      attachRowLongPress(btn, room);

      return row;
    }

    function attachRowLongPress(el, room) {
      let timer = null;
      let sx = 0;
      let sy = 0;
      let fired = false;

      const cancel = () => {
        if (timer) {
          clearTimeout(timer);
          timer = null;
        }
      };

      el.addEventListener('touchstart', (e) => {
        const t = e.touches[0];
        sx = t.clientX;
        sy = t.clientY;
        fired = false;
        cancel();
        timer = setTimeout(() => {
          timer = null;
          fired = true;
          try { if (navigator.vibrate) navigator.vibrate(8); } catch (err) {}
          closeOpenRow();
          openRoomMenu(room);
        }, 460);
      }, { passive: true });

      el.addEventListener('touchmove', (e) => {
        const t = e.touches[0];
        if (Math.abs(t.clientX - sx) > 10 || Math.abs(t.clientY - sy) > 10) cancel();
      }, { passive: true });

      el.addEventListener('touchend', cancel);
      el.addEventListener('touchcancel', cancel);

      // 길게 눌러 연 경우에는 방이 열리지 않게 한다
      el.addEventListener('click', (e) => {
        if (fired) {
          e.preventDefault();
          e.stopPropagation();
          fired = false;
        }
      }, true);
    }

    function openMsgSearch() {
      if (!activeRoom) return;
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop msg-search-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card msg-search-card';

      const input = document.createElement('input');
      input.className = 'field';
      input.type = 'text';
      input.placeholder = '대화 내용 검색';
      input.autocomplete = 'off';

      const count = document.createElement('div');
      count.className = 'storage-note';
      count.style.margin = '6px 0';

      const list = document.createElement('div');
      list.className = 'msg-results';

      const row = document.createElement('div');
      row.className = 'modal-row';
      const close = document.createElement('button');
      close.className = 'modal-yes';
      close.type = 'button';
      close.textContent = '닫기';
      close.addEventListener('click', () => wrap.remove());
      row.appendChild(close);

      function draw() {
        const q = input.value.trim().toLowerCase();
        list.textContent = '';
        if (!q) {
          count.textContent = '검색어를 입력하세요';
          return;
        }
        const hits = activeRoom.msgs.filter((m) => (m.t || '').toLowerCase().indexOf(q) >= 0);
        count.textContent = hits.length + '개 찾음';
        if (!hits.length) {
          const none = document.createElement('div');
          none.className = 'storage-note';
          none.textContent = '맞는 대화가 없습니다';
          list.appendChild(none);
          return;
        }
        for (const m of hits.slice().reverse()) {
          const item = document.createElement('button');
          item.className = 'msg-result';
          item.type = 'button';
          const meta = document.createElement('div');
          meta.className = 'msg-result-meta';
          meta.textContent = (m.r === 'u' ? '나' : '비서') + '  ' + dayStr(m.at) + ' ' + timeStr(m.at);
          const text = document.createElement('div');
          text.className = 'msg-result-text';
          text.textContent = (m.t || '사진').slice(0, 120);
          item.appendChild(meta);
          item.appendChild(text);
          item.addEventListener('click', () => {
            wrap.remove();
            const el = m.id ? document.querySelector('.msg[data-id="' + CSS.escape(String(m.id)) + '"]') : null;
            if (el) {
              el.scrollIntoView({ block: 'center' });
              el.classList.add('flash');
              setTimeout(() => el.classList.remove('flash'), 1400);
            }
          });
          list.appendChild(item);
        }
      }

      input.addEventListener('input', draw);

      card.appendChild(input);
      card.appendChild(count);
      card.appendChild(list);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      openLayer('msg-search', () => {
        if (!wrap.isConnected) return false;
        wrap.remove();
        return true;
      });
      draw();
      setTimeout(() => input.focus(), 40);
    }

    function openRoomMenu(room) {
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card room-menu';

      const head = document.createElement('div');
      head.className = 'rm-head';
      const title = document.createElement('div');
      title.className = 'rm-title';
      title.textContent = room.title;
      head.appendChild(title);
      if (room.topic) {
        const sub = document.createElement('div');
        sub.className = 'rm-sub';
        sub.textContent = room.topic;
        head.appendChild(sub);
      }
      card.appendChild(head);

      const pinned = !!pinOf(room.id);
      const pinRow = document.createElement('button');
      pinRow.className = 'rm-row';
      pinRow.type = 'button';
      pinRow.innerHTML = (pinned ? PIN_SVG_ON : PIN_SVG_OFF) + '<span>' + (pinned ? '상단 고정 해제' : '상단에 고정') + '</span>';
      pinRow.addEventListener('click', () => {
        setPin(room.id, !pinned);
        wrap.remove();
        renderList();
      });

      const editRow = document.createElement('button');
      editRow.className = 'rm-row';
      editRow.type = 'button';
      editRow.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg><span>방 정보 수정</span>';
      editRow.addEventListener('click', () => {
        wrap.remove();
        openRoomEdit(room.id);
      });

      const delRow = document.createElement('button');
      delRow.className = 'rm-row danger';
      delRow.type = 'button';
      delRow.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16"/><path d="M9 7V5h6v2"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6"/><path d="M14 11v6"/></svg><span>방 나가기</span>';
      delRow.addEventListener('click', () => {
        wrap.remove();
        openConfirmModal('이 방을 나갈까요?\n대화 내용이 모두 지워집니다.', '나가기', () => {
          removeRoom(room.id);
          renderList();
        });
      });

      card.appendChild(pinRow);
      card.appendChild(editRow);
      card.appendChild(delRow);

      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      openLayer('room-menu', () => {
        if (!wrap.isConnected) return false;
        wrap.remove();
        return true;
      });
    }

    let openRowEl = null;

    function closeOpenRow() {
      if (openRowEl && typeof openRowEl._close === 'function') openRowEl._close();
      openRowEl = null;
    }

    document.addEventListener('pointerdown', (e) => {
      if (openRowEl && !openRowEl.contains(e.target)) closeOpenRow();
    }, true);

    function attachSwipe(row, shell) {
      let startX = 0;
      let startY = 0;
      let baseX = 0;
      let axis = null;
      let moved = false;

      const setX = (x, animate) => {
        shell.style.transition = animate ? 'transform .22s cubic-bezier(.22,1,.36,1)' : 'none';
        shell.style.transform = 'translateX(' + x + 'px)';
      };
      const isOpen = () => shell.dataset.open === '1';
      const open = () => {
        if (openRowEl && openRowEl !== row) closeOpenRow();
        openRowEl = row;
        row.classList.add('open');
        shell.dataset.open = '1';
        setX(-ACTION_W, true);
      };

      const close = () => {
        row.classList.remove('open');
        shell.dataset.open = '0';
        setX(0, true);
        if (openRowEl === row) openRowEl = null;
      };
      row._close = close;

      const begin = (x, y) => {
        startX = x;
        startY = y;
        baseX = isOpen() ? -ACTION_W : 0;
        axis = null;
        moved = false;
      };

      const move = (x, y, ev) => {
        const dx = x - startX;
        const dy = y - startY;
        if (axis === null) {
          if (Math.abs(dx) > 7 && Math.abs(dx) > Math.abs(dy)) axis = 'h';
          else if (Math.abs(dy) > 7) axis = 'v';
        }
        if (axis !== 'h') return;
        moved = true;
        if (ev && ev.cancelable) ev.preventDefault();
        const next = Math.min(0, Math.max(-ACTION_W, baseX + dx));
        setX(next, false);
      };

      const end = (x) => {
        if (axis !== 'h' || !moved) {
          // 그냥 탭이면 열려 있던 줄만 닫는다
          if (isOpen() && axis !== 'h') close();
          return;
        }
        const dx = x - startX;
        const next = Math.min(0, Math.max(-ACTION_W, baseX + dx));
        if (next < -ACTION_W / 2) open();
        else close();
      };

      row.addEventListener('touchstart', (e) => {
        const t = e.touches[0];
        begin(t.clientX, t.clientY);
      }, { passive: true });

      row.addEventListener('touchmove', (e) => {
        const t = e.touches[0];
        move(t.clientX, t.clientY, e);
      }, { passive: false });

      row.addEventListener('touchend', (e) => {
        const t = e.changedTouches[0];
        if (t) end(t.clientX);
      });

      // 마우스로 시험할 때
      row.addEventListener('mousedown', (e) => begin(e.clientX, e.clientY));
      row.addEventListener('mousemove', (e) => { if (startX) move(e.clientX, e.clientY, e); });
      row.addEventListener('mouseup', (e) => end(e.clientX));
      row.addEventListener('mouseleave', () => { if (startX) { end(startX + 1); startX = 0; } });

      // 열린 상태에서 방을 열지 않게. 사이드바 버튼은 그대로 동작시킨다.
      row.addEventListener('click', (e) => {
        if (!isOpen()) return;
        if (e.target.closest('.room-actions')) return;
        e.preventDefault();
        e.stopPropagation();
        close();
      }, true);
    }

    // 링크를 누르면 주소를 통째로 보여 준다. 붙여넣을 수 있게 골라 둔다.
    function showLinkSheet(url) {
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card';
      const q = document.createElement('div');
      q.className = 'modal-q';
      q.textContent = '링크 주소';
      const area = document.createElement('textarea');
      area.className = 'field';
      area.rows = 3;
      area.value = String(url || '');
      area.readOnly = true;
      area.style.marginTop = '10px';
      const note = document.createElement('div');
      note.className = 'storage-note';
      note.textContent = '주소를 길게 눌러 복사한 뒤 브라우저에 붙여넣으면 열립니다.';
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
      card.appendChild(note);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      area.focus();
      area.select();
    }

    // 주소는 링크로 바꾸고, 나머지 글자는 그대로 둡니다.
    function linkifyInto(node, text) {
      const s = String(text == null ? '' : text);
      if (!s) return;
      const re = /(https?:\/\/[^\s<>"']+|www\.[^\s<>"']+)/gi;
      let last = 0;
      let hit;
      while ((hit = re.exec(s)) !== null) {
        if (hit.index > last) node.appendChild(document.createTextNode(s.slice(last, hit.index)));
        const raw = hit[0];
        const tail = raw.match(/[.,;:!?)\]]+$/);
        const clean = tail ? raw.slice(0, raw.length - tail[0].length) : raw;
        if (clean) {
          const a = document.createElement('a');
          a.className = 'link';
          a.href = /^www\./i.test(clean) ? 'https://' + clean : clean;
          a.textContent = clean;
          a.rel = 'noopener noreferrer';
          // 말풍선 쪽 눌림 처리에 링크 탭이 삼켜지지 않게 하고, 주소를 보여 준다
          a.addEventListener('pointerdown', (ev) => ev.stopPropagation());
          a.addEventListener('click', (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            showLinkSheet(a.getAttribute('href') || clean);
          });
          node.appendChild(a);
        }
        if (tail) node.appendChild(document.createTextNode(tail[0]));
        last = hit.index + raw.length;
      }
      if (last < s.length) node.appendChild(document.createTextNode(s.slice(last)));
    }

    function renderRoom() {
      const room = activeRoom && activeRoom.id === currentId ? activeRoom : loadRoom(currentId);
      if (!room) {
        goList();
        return;
      }
      activeRoom = room;
      document.getElementById('title').textContent = room.title;
      try { localStorage.setItem('subchat:last', currentId || ''); } catch (e) {}
      const titleEl = document.getElementById('title');
      titleEl.classList.add('editable-title');
      const topic = document.getElementById('room-topic');
      topic.textContent = room.topic || '';
      topic.classList.toggle('empty', !room.topic);
      topic.classList.toggle('hidden', !room.topic);

      const box = document.getElementById('msgs');
      box.textContent = '';
      const nodes = [];
      let lastDay = '';
      let waiting = false;

      for (const m of room.msgs) {
        const imgs = m.imgs && m.imgs.length ? m.imgs : (m.img ? [m.img] : []);
        if (!m.t && !imgs.length && !m.file) continue;
        const day = dayStr(m.at);
        if (day && day !== lastDay) {
          const sep = document.createElement('div');
          sep.className = 'waiting';
          sep.textContent = day;
          nodes.push(sep);
          lastDay = day;
        }
        const row = document.createElement('div');
        row.className = 'msg ' + (m.r === 'u' ? 'u' : 'a');
        if (lastAnimateId && m.id === lastAnimateId) {
          row.classList.add('pop-in');
          lastAnimateId = null;
        }
        if (m.id) row.dataset.id = m.id;
        const bubble = document.createElement('div');
        bubble.className = 'bubble';
        if (imgs.length === 1) {
          const img = document.createElement('img');
          img.loading = 'lazy';
          img.className = 'msg-img';
          img.src = imageSrc(imgs[0]);
          img.alt = '사진';
          img.addEventListener('click', (e) => { e.stopPropagation(); openPhotoViewer(imgs[0], m); });
          bubble.appendChild(img);
        } else if (imgs.length > 1) {
          if (!m.t) bubble.classList.add('has-stack');
          const stack = document.createElement('div');
          stack.className = 'photo-stack';
          stack.style.height = (210 + (imgs.length - 1) * 64) + 'px';
          imgs.forEach((src, i) => {
            const img = document.createElement('img');
            img.className = 'stack-img';
            img.src = imageSrc(src);
            img.alt = '사진 ' + (i + 1);
            const lefts = [16, 0, 30, 6];
            img.style.left = lefts[i % lefts.length] + '%';
            img.style.top = (i * 64) + 'px';
            img.style.transform = 'rotate(' + (i % 2 ? 1.6 : -1.8) + 'deg)';
            img.style.zIndex = String(i + 1);
            img.addEventListener('click', (e) => { e.stopPropagation(); openPhotoViewer(src, m); });
            stack.appendChild(img);
          });
          bubble.appendChild(stack);
        }
        if (m.file) {
          const href = m.file.id ? 'api/file/' + encodeURIComponent(m.file.id)
            : (String(m.file.url || '').indexOf('data:') === 0 ? m.file.url : '');
          const a = document.createElement(href ? 'a' : 'span');
          a.className = 'file-chip';
          if (href) {
            a.href = href;
            a.setAttribute('download', m.file.name || 'file');
          }
          a.textContent = '📄 ' + (m.file.name || '파일');
          bubble.appendChild(a);
          if (m.file.size) {
            const meta = document.createElement('div');
            meta.className = 'file-meta';
            meta.textContent = fmtSize(m.file.size).replace(/(\d)(KB|MB)$/, '$1 $2');
            bubble.appendChild(meta);
          }
        }
        if (m.t) {
          if (m.t.indexOf('↩ ') === 0) {
            const sepIdx = m.t.indexOf('\n\n');
            const quoteLine = sepIdx > 0 ? m.t.slice(0, sepIdx) : m.t.split('\n')[0];
            const restText = sepIdx > 0 ? m.t.slice(sepIdx + 2) : m.t.slice(quoteLine.length).replace(/^\n+/, '');
            const qEl = document.createElement('div');
            qEl.className = 'msg-quote';
            qEl.textContent = quoteLine;
            qEl.addEventListener('click', (e) => {
              e.stopPropagation();
              const needle = quoteLine.replace(/^↩\s*/, '').replace(/…$/, '').trim();
              if (!needle) return;
              const myIdx = room.msgs.indexOf(m);
              let target = null;
              for (let k = (myIdx > 0 ? myIdx - 1 : room.msgs.length - 1); k >= 0; k--) {
                const cand = room.msgs[k];
                if (cand && cand.t && cand.t.indexOf(needle) !== -1) { target = cand; break; }
              }
              if (!target || !target.id) { toast('원본 메시지를 찾지 못했어요'); return; }
              const node = box.querySelector('.msg[data-id="' + CSS.escape(target.id) + '"]');
              if (!node) { toast('원본 메시지를 찾지 못했어요'); return; }
              node.scrollIntoView({ behavior: 'smooth', block: 'center' });
              node.classList.add('flash-hit');
              setTimeout(() => node.classList.remove('flash-hit'), 1600);
            });
            bubble.appendChild(qEl);
            if (restText) {
              const txt = document.createElement('span');
              linkifyInto(txt, restText);
              bubble.appendChild(txt);
            }
          } else {
            const txt = document.createElement('span');
            linkifyInto(txt, m.t);
            bubble.appendChild(txt);
          }
        }
        if (m.react) {
          const badge = document.createElement('div');
          badge.className = 'react-badge';
          badge.textContent = m.react;
          bubble.appendChild(badge);
        }
        const time = document.createElement('div');
        time.className = 'msg-time';
        time.textContent = timeStr(m.at);
        if (m.r === 'u') {
          if (!m.pending && !m.failed) row.appendChild(time);
          row.appendChild(bubble);
        } else {
          row.appendChild(bubble);
          row.appendChild(time);
        }
        attachLongPress(row, m);
        if (m.pending) row.dataset.state = 'pending';
        else if (m.failed) row.dataset.state = 'failed';
        if (m.pending || m.failed) {
          const st = document.createElement('div');
          st.className = 'msg-state' + (m.failed ? ' err' : '');
          const ic = document.createElement('span');
          ic.className = m.failed ? 'mark' : 'spin';
          if (m.failed) ic.textContent = '!';
          const tx = document.createElement('span');
          tx.textContent = m.failed ? '보내지 못했어요' : '보내는 중이에요';
          st.appendChild(ic);
          st.appendChild(tx);
          if (m.failed) {
            const rb = document.createElement('button');
            rb.className = 'retry';
            rb.type = 'button';
            rb.textContent = '다시 보내기';
            rb.addEventListener('click', (e) => { e.stopPropagation(); retrySend(m.id); });
            st.appendChild(rb);
          }
          row.appendChild(st);
        }
        nodes.push(row);
      }

      // 답을 기다리는 점: 서버가 쓰는 중이라고 하거나, 마지막이 내 메시지(실패 아님, 10분 이내)일 때만
      const lastMsg = room.msgs.length ? room.msgs[room.msgs.length - 1] : null;
      waiting = !!lastMsg && lastMsg.r === 'u' && !lastMsg.failed && (Date.now() - (lastMsg.at || 0)) < 600000;
      if (waiting || (activeRoom && activeRoom.typing)) {
        const w = document.createElement('div');
        w.className = 'msg a typing-row';
        const b = document.createElement('div');
        b.className = 'bubble';
        const dots = document.createElement('span');
        dots.className = 'typing-dots';
        dots.innerHTML = '<span></span><span></span><span></span>';
        b.appendChild(dots);
        w.appendChild(b);
        nodes.push(w);
      }
      for (const node of nodes) box.appendChild(node);

      if (stickBottom) {
        scrollBoxToBottom();
        requestAnimationFrame(scrollBoxToBottom);
      }
      updateBackFab();
    }

    function scrollBoxToBottom() {
      const box = document.getElementById('msgs');
      if (!box) return;
      box.scrollTop = box.scrollHeight;
    }

    function updateStick() {
      const box = document.getElementById('msgs');
      if (!box) return;
      stickBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 56;
    }

    let stickBottom = true;

    document.getElementById('msgs').addEventListener('scroll', updateStick);
    document.getElementById('input').addEventListener('input', () => {
      if (stickBottom) scrollBoxToBottom();
    });
    document.getElementById('input').addEventListener('focus', () => {
      // 목록을 보고 있던 자리를 지킨다. 이미 바닥에 있을 때만 따라간다.
      if (stickBottom) scrollBoxToBottom();
    });

    if (window.visualViewport) {
      window.visualViewport.addEventListener('resize', () => {
        if (stickBottom) scrollBoxToBottom();
      });
    }

    // 입력칸이 아닌 곳을 누르면 어디든 키보드를 닫는다.
    document.addEventListener('pointerdown', (e) => {
      const input = document.getElementById('input');
      if (document.activeElement !== input) return;
      const t = e.target;
      if (t === input || (t.closest && (t.closest('.input') || t.closest('.composer')))) return;
      input.blur();
    }, true);

    document.getElementById('msgs').addEventListener('pointerdown', (e) => {
      // 링크를 누를 때는 막지 않는다
      if (e.target.closest && e.target.closest('a')) return;
      if (e.target.closest && e.target.closest('.msg')) e.preventDefault();
    });

    document.getElementById('title').addEventListener('click', () => {
      if (currentId) openRoomEdit();
    });

    document.getElementById('room-topic').addEventListener('click', () => {
      const room = findRoom(currentId);
      if (!room) return;
      const box = document.getElementById('room-topic');
      if (box.dataset.editing === '1') return;
      box.dataset.editing = '1';
      box.textContent = '';

      const input = document.createElement('input');
      input.className = 'field';
      input.type = 'text';
      input.maxLength = 60;
      input.value = room.topic || '';
      input.placeholder = '이 방의 주제 한 줄';

      const row = document.createElement('div');
      row.className = 'sheet-row';
      row.style.marginTop = '8px';

      const save = document.createElement('button');
      save.className = 'btn primary';
      save.type = 'button';
      save.textContent = '저장';
      const cancel = document.createElement('button');
      cancel.className = 'btn';
      cancel.type = 'button';
      cancel.textContent = '취소';

      row.appendChild(cancel);
      row.appendChild(save);
      box.appendChild(input);
      box.appendChild(row);
      input.focus();

      const done = (val) => {
        box.dataset.editing = '0';
        if (val !== null) {
          const r2 = findRoom(currentId);
          if (r2) {
            r2.topic = val;
            saveRoom(r2);
          }
        }
        renderRoom();
      };
      save.addEventListener('click', () => {
        done(input.value.trim());
        sendTopicUpdate(input.value.trim());
      });
      cancel.addEventListener('click', () => done(null));
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); save.click(); }
        if (e.key === 'Escape') done(null);
      });
    });

    document.getElementById('screen-room').addEventListener('click', (e) => {
      const t = e.target;
      const input = document.getElementById('input');
      const blank = t.id === 'msgs' || t.id === 'screen-room'
        || (t.closest && !t.closest('.msg') && !t.closest('a') && !t.closest('button') && !!t.closest('#msgs'));

      if (blank) {
        input.blur(); // 빈 곳을 누르면 키보드만 닫는다. 다시 열지 않는다.
        return;
      }
      if (t.id === 'input') return;
      if (t.closest && (t.closest('.bubble') || t.closest('.msg'))) return; // 말풍선은 그대로
    });

    (function initSortMenu() {
      const btn = document.getElementById('sort-btn');
      const menu = document.getElementById('sort-menu');
      if (!btn || !menu) return;
      function syncSortMenu() {
        menu.querySelectorAll('button[data-sort]').forEach((b) => {
          b.classList.toggle('on', b.getAttribute('data-sort') === sortMode);
        });
      }
      syncSortMenu();
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        syncSortMenu();
        menu.classList.toggle('hidden');
      });
      menu.addEventListener('click', (e) => {
        const opt = e.target.closest('button[data-sort]');
        if (!opt) return;
        sortMode = opt.getAttribute('data-sort') || 'recent';
        try { localStorage.setItem('subchat:sort', sortMode); } catch (err) {}
        menu.classList.add('hidden');
        renderList();
      });
      document.addEventListener('click', (e) => {
        if (!menu.classList.contains('hidden') && !e.target.closest('.sort-wrap')) {
          menu.classList.add('hidden');
        }
      });
    })();

