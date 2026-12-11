    // ---- 표시 설정 ----
    const CFG = { fs: 'cfg:fs', theme: 'cfg:theme', font: 'cfg:font' };
    const FS_VALS = ['s', 'm', 'l', 'xl'];
    const THEMES = [
      ['light', '라이트'], ['dark', '다크'],
      ['mint', '민트'], ['sakura', '벚꽃'], ['ocean', '바다'], ['forest', '숲'],
      ['cream', '크림']
    ];
    const FONTS = [
      ['Pretendard', '기본'], ['Hahmlet', '명조'], ['Hanna', '한나 손글씨'],
      ['Gaegu', '개구 연필'], ['Kirang Haerang', '키랑 삐뚤'],
      ['Nanum Pen', '나눔 펜'], ['Nanum Brush Script', '나눔 붓'],
      ['Do Hyeon', '도현 굵은'], ['Galmuri11', '갈무리 픽셀']
    ];
    const THEME_VALS = THEMES.map((t) => t[0]);
    const FONT_VALS = FONTS.map((f) => f[0]);

    function cfgGet(key, fallback) {
      try { return localStorage.getItem(CFG[key]) || fallback; } catch (e) { return fallback; }
    }

    function buildRows() {
      const themeRow = document.getElementById('theme-row');
      if (themeRow && !themeRow.children.length) {
        for (const [id, name] of THEMES) {
          const b = document.createElement('button');
          b.className = 'opt pill';
          b.type = 'button';
          b.setAttribute('data-theme', id);
          b.textContent = name;
          themeRow.appendChild(b);
        }
      }
      const fontRow = document.getElementById('font-row');
      if (fontRow && !fontRow.children.length) {
        for (const [id, name] of FONTS) {
          const b = document.createElement('button');
          b.className = 'opt font-opt';
          b.type = 'button';
          b.setAttribute('data-font', id);
          b.style.fontFamily = "'" + id + "', Pretendard, sans-serif";
          b.textContent = name;
          fontRow.appendChild(b);
        }
      }
    }

    function chevron(dir) {
      const d = dir === 'left' ? 'M15 5l-7 7 7 7' : 'M9 5l7 7-7 7';
      return '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        + 'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="' + d + '"/></svg>';
    }

    const rowSyncs = [];

    function syncRows() {
      for (const fn of rowSyncs) fn();
    }

    function addArrows(row) {
      if (!row || row.dataset.arrows === '1') return;
      row.dataset.arrows = '1';

      const wrap = document.createElement('div');
      wrap.className = 'row-wrap';
      row.parentNode.insertBefore(wrap, row);
      wrap.appendChild(row);

      const left = document.createElement('button');
      left.className = 'arrow left';
      left.type = 'button';
      left.setAttribute('aria-label', '왼쪽으로 넘기기');
      left.innerHTML = chevron('left');

      const right = document.createElement('button');
      right.className = 'arrow right';
      right.type = 'button';
      right.setAttribute('aria-label', '오른쪽으로 넘기기');
      right.innerHTML = chevron('right');

      wrap.appendChild(left);
      wrap.appendChild(right);

      const step = () => Math.max(90, Math.round(row.clientWidth * 0.7));
      left.addEventListener('click', () => row.scrollBy({ left: -step(), behavior: 'smooth' }));
      right.addEventListener('click', () => row.scrollBy({ left: step(), behavior: 'smooth' }));
      const sync = () => {
        left.classList.toggle('show', row.scrollLeft > 2);
        right.classList.toggle('show', row.scrollLeft + row.clientWidth < row.scrollWidth - 2);
      };
      row.addEventListener('scroll', sync);
      window.addEventListener('resize', sync);
      rowSyncs.push(sync);
      setTimeout(sync, 80);
      setTimeout(sync, 400);
    }

    buildRows();
    addArrows(document.getElementById('theme-row'));
    addArrows(document.getElementById('font-row'));

    function applyDisplay() {
      const root = document.documentElement;
      const fs = cfgGet('fs', 'm');
      let theme = cfgGet('theme', 'light');
      if (THEME_VALS.indexOf(theme) < 0) theme = 'light';
      const font = cfgGet('font', 'Pretendard');
      root.setAttribute('data-fs', FS_VALS.indexOf(fs) >= 0 ? fs : 'm');
      const useFont = FONT_VALS.indexOf(font) >= 0 ? font : 'Pretendard';
      root.setAttribute('data-font', useFont);
      document.body.style.fontFamily = "'" + useFont + "', Pretendard, system-ui, sans-serif";
      if (THEME_VALS.indexOf(theme) >= 0) root.setAttribute('data-theme', theme);
      else root.removeAttribute('data-theme');
      const mark = (rowId, attr, val) => {
        const row = document.getElementById(rowId);
        if (!row) return;
        for (const b of row.querySelectorAll('.opt')) {
          b.classList.toggle('on', b.getAttribute('data-' + attr) === val);
        }
      };
      mark('fs-row', 'fs', cfgGet('fs', 'm'));
      mark('theme-row', 'theme', theme);
      mark('font-row', 'font', font);
    }

    function setCfg(key, val) {
      try { localStorage.setItem(CFG[key], val); } catch (e) {}
      applyDisplay();
    }

    applyDisplay();

    // PC 연결 팝업. 코드는 서버가 60초마다 바꾸고, 이 쪽은 1.5초마다 상태를 물어 화면만 바꾼다.
    const PAIR_ROTATE_S = 60;
    const PAIR_ANSWER_S = 60;
    let pair = null;

    function pairPost(path, body, keepalive) {
      const init = { method: 'POST', keepalive: !!keepalive };
      if (body) {
        init.headers = { 'Content-Type': 'application/json' };
        init.body = JSON.stringify(body);
      }
      return fetch(path, init);
    }

    function pairEls(spec) {
      const card = document.createElement('div');
      card.className = 'modal-card';
      if (spec.q) {
        const q = document.createElement('div');
        q.className = 'modal-q';
        q.textContent = spec.q;
        card.appendChild(q);
      }
      if (spec.code) {
        const c = document.createElement('div');
        c.className = 'code-big';
        c.textContent = spec.code;
        card.appendChild(c);
      }
      const lines = document.createElement('div');
      lines.className = 'modal-lines' + (spec.bar ? ' tight' : '');
      const refs = {};
      for (const ln of spec.lines) {
        const s = document.createElement('span');
        if (typeof ln === 'string') {
          s.textContent = ln;
        } else if (ln.name) {
          s.appendChild(document.createTextNode('PC 이름: '));
          const b = document.createElement('b');
          b.textContent = ln.name;
          s.appendChild(b);
        } else {
          s.textContent = ln.text;
          refs[ln.ref] = s;
        }
        lines.appendChild(s);
      }
      card.appendChild(lines);
      if (spec.bar) {
        const cd = document.createElement('div');
        cd.className = 'cd';
        refs.bar = document.createElement('i');
        cd.appendChild(refs.bar);
        card.appendChild(cd);
      }
      let focusBtn = null;
      if (spec.buttons && spec.buttons.length) {
        const row = document.createElement('div');
        row.className = 'modal-row';
        for (const b of spec.buttons) {
          const el = document.createElement('button');
          el.type = 'button';
          el.className = (b.def ? 'modal-yes' : 'modal-no') + (b.danger ? ' danger' : '');
          el.textContent = b.text;
          el.addEventListener('click', b.fn);
          if (b.def) focusBtn = el;
          row.appendChild(el);
        }
        card.appendChild(row);
      }
      return { card, refs, focusBtn };
    }

    function pairRender(p, key, spec) {
      p.shown = key;
      if (p.net && spec.net !== false) spec.lines.push('연결이 불안정해서 다시 시도하고 있어요.');
      const r = pairEls(spec);
      p.refs = r.refs;
      p.wrap.textContent = '';
      p.wrap.appendChild(r.card);
      if (r.focusBtn) r.focusBtn.focus();
      pairTick(p);
    }

    function pairTick(p) {
      if (p.shown === 'wait' && p.refs.sec) {
        const left = Math.max(0, Math.ceil((p.endAt - Date.now()) / 1000));
        p.refs.sec.textContent = left + '초 뒤에 새 코드로 바뀌어요.';
        p.refs.bar.style.width = Math.min(100, left / PAIR_ROTATE_S * 100) + '%';
      } else if (p.shown === 'request' && p.refs.sec) {
        const left = Math.max(0, Math.ceil((p.replyEnd - Date.now()) / 1000));
        p.refs.sec.textContent = left + '초 안에 답해 주세요.';
      }
    }

    // 이름 끝 글자에 맞춰 을/를을 고른다. 한글과 숫자만 가리고 나머지는 를.
    function objParticle(name) {
      const ch = name.charCodeAt(name.length - 1);
      if (ch >= 0xac00 && ch <= 0xd7a3) return (ch - 0xac00) % 28 ? '을' : '를';
      return /[013678]$/.test(name) ? '을' : '를';
    }

    function pairClose(p) {
      if (pair !== p) return;
      clearTimeout(p.pollT);
      clearInterval(p.tickT);
      clearTimeout(p.autoT);
      if (!p.ended) pairPost('api/pair/cancel', null, true).catch(() => {});
      p.wrap.remove();
      const i = layerStack.findIndex((l) => l.name === 'pair-ui');
      if (i >= 0) layerStack.splice(i, 1);
      pair = null;
    }

    function pairView(p, st) {
      const close = () => pairClose(p);
      const retry = () => { p.ended = false; p.answered = false; p.replyEnd = 0; p.code = ''; pairStart(p); };
      if (st.state === 'waiting') {
        if (st.code !== p.code) p.shown = '';
        p.code = st.code;
        p.endAt = Date.now() + st.expires_in * 1000;
        if (p.shown !== 'wait') {
          pairRender(p, 'wait', {
            q: 'PC와 연결', code: p.code, bar: true,
            lines: ['PC 프로그램에 이 코드를 입력해 주세요.', '코드는 다른 사람에게 알리지 마세요.', { ref: 'sec', text: '' }],
            buttons: [{ text: '취소', def: true, fn: close }]
          });
        } else pairTick(p);
      } else if (st.state === 'request') {
        p.name = st.name || 'PC';
        if (p.answered || p.shown === 'request') return;
        if (!p.replyEnd) p.replyEnd = Date.now() + PAIR_ANSWER_S * 1000;
        const answer = (approve) => {
          p.answered = true;
          pairRender(p, approve ? 'approving' : 'rejected', approve
            ? { lines: ['PC가 연결을 마치는 중이에요.'] }
            : { lines: ['연결을 거절했어요.'] });
          // no cancel after a reject: the server keeps the answer 10 s so the PC can read it
          if (!approve) { p.ended = true; clearTimeout(p.autoT); p.autoT = setTimeout(close, 2500); }
          const failed = () => {
            toast('답을 보내지 못했어요. 잠시 뒤 다시 시도해 주세요.');
            if (pair !== p) return;
            p.answered = false; p.ended = false; p.shown = '';  // show the question again
            if (!approve) { clearTimeout(p.autoT); pairPoll(p); }
          };
          pairPost('api/pair/answer', { approve }).then((r) => r.json()).then((d) => {
            if (!d || !d.ok) failed();
          }).catch(failed);
        };
        pairRender(p, 'request', {
          q: 'PC에서 연결을 요청했어요.',
          lines: [{ name: p.name }, '직접 코드를 입력한 PC가 아니면 거절해 주세요.', { ref: 'sec', text: '' }, '이 PC를 연결할까요?'],
          buttons: [{ text: '거절', def: true, fn: () => answer(false) }, { text: '연결', fn: () => answer(true) }]
        });
      } else if (st.state === 'approved') {
        if (p.shown !== 'approving') pairRender(p, 'approving', { lines: ['PC가 연결을 마치는 중이에요.'] });
      } else if (st.state === 'rejecting') {
        if (p.shown !== 'rejected') {
          p.ended = true;
          pairRender(p, 'rejected', { lines: ['연결을 거절했어요.'] });
          clearTimeout(p.autoT); p.autoT = setTimeout(close, 2500);
        }
      } else if (st.state === 'idle') {
        p.ended = true;
        pairRender(p, 'idle', {
          net: false, lines: ['코드 사용 시간이 지났어요.', "'PC와 연결'을 다시 눌러 주세요."],
          buttons: [{ text: '확인', def: true, fn: close }]
        });
      } else if (st.state === 'ended') {
        p.ended = true;
        const r = st.reason;
        if (r === 'done') {
          const n = p.name || 'PC';
          pcWaitStart(n);
          pairRender(p, 'done', { net: false, lines: [n + objParticle(n) + ' 연결했어요.'], buttons: [{ text: '확인', def: true, fn: () => { close(); sendProfileRequest(); } }] });
        } else if (r === 'multi') {
          pairRender(p, 'multi', {
            net: false, lines: ['연결 요청이 여러 개 와서 취소했어요.', '안전을 위해 새 코드로 다시 시도해 주세요.'],
            buttons: [{ text: '닫기', def: true, fn: close }, { text: '다시 시도', fn: retry }]
          });
        } else if (r === 'rejected') {
          if (p.shown !== 'rejected') {
            pairRender(p, 'rejected', { net: false, lines: ['연결을 거절했어요.'] });
            { clearTimeout(p.autoT); p.autoT = setTimeout(close, 2500); };
          }
        } else if (r === 'unconfirmed') {
          pairRender(p, 'unconfirmed', {
            net: false, lines: ['PC 연결을 확인하지 못했어요.', "모르는 PC라면 '연결된 PC 모두 끊기'를 눌러 주세요."],
            buttons: [{ text: '확인', def: true, fn: close }]
          });
        } else {
          pairRender(p, 'timeout', {
            net: false, lines: ['응답이 없어서 연결 요청을 취소했어요.', '필요하면 PC에서 코드를 다시 입력해 주세요.'],
            buttons: [{ text: '확인', def: true, fn: close }]
          });
        }
      }
    }

    function pairPoll(p) {
      if (pair !== p || p.ended) return;
      fetch('api/pair/status').then((r) => r.json()).then((d) => {
        if (pair !== p || p.ended) return;
        const net = !!d.network;
        if (net !== p.net) { p.net = net; p.shown = ''; }
        pairView(p, d);
      }).catch(() => {}).then(() => {
        if (pair === p && !p.ended) p.pollT = setTimeout(() => pairPoll(p), 1500);
      });
    }

    function pairStart(p) {
      pairRender(p, 'start', { net: false, lines: ['코드를 만드는 중이에요.'], buttons: [{ text: '취소', def: true, fn: () => pairClose(p) }] });
      pairPost('api/pair/start').then((r) => r.json()).catch(() => null).then((d) => {
        if (pair !== p) {
          if (d && d.ok) pairPost('api/pair/cancel', null, true).catch(() => {});
          return;
        }
        if (!d || !d.ok) {
          p.ended = true;
          pairRender(p, 'fail', { net: false, lines: ['코드를 만들지 못했어요.', '연결을 확인하고 다시 눌러 주세요.'], buttons: [{ text: '확인', def: true, fn: () => pairClose(p) }] });
          return;
        }
        p.net = false;
        pairView(p, { state: 'waiting', code: d.code, expires_in: d.expires_in });
        p.pollT = setTimeout(() => pairPoll(p), 1500);
      });
    }

    function openPairing() {
      if (pair) return;
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const p = { wrap, ended: false, shown: '', code: '', net: false, name: '', refs: {} };
      pair = p;
      if (!pcLast) loadPcs(); // baseline list for the loading row after pairing
      wrap.addEventListener('keydown', (e) => {
        if (e.key !== 'Enter') return;
        const b = wrap.querySelector('.modal-yes');
        if (b && document.activeElement !== b) { e.preventDefault(); b.click(); }
      });
      document.body.appendChild(wrap);
      openLayer('pair-ui', () => { pairClose(p); return true; });
      p.tickT = setInterval(() => pairTick(p), 1000);
      pairStart(p);
    }

    window.addEventListener('pagehide', () => {
      if (pair && !pair.ended) pairPost('api/pair/cancel', null, true).catch(() => {});
    });

    function confirmDisconnectAll() {
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const r = pairEls({
        q: '연결된 PC를 모두 끊을까요?', lines: ['모든 PC의 연결이 끊겨요.', '다시 쓰려면 각 PC에서 새로 연결해야 해요.'],
        buttons: [
          { text: '취소', def: true, fn: () => wrap.remove() },
          {
            text: '모두 끊기', danger: true,
            fn: () => {
              wrap.remove();
              fetch('api/sync/new_code', { method: 'POST' }).then((x) => x.json()).then((d) => {
                toast(d && d.ok ? '연결된 PC를 모두 끊었어요.' : '끊지 못했어요. 잠시 뒤 다시 시도해 주세요.');
                loadPcs();
              }).catch(() => toast('끊지 못했어요. 잠시 뒤 다시 시도해 주세요.'));
            }
          }
        ]
      });
      wrap.appendChild(r.card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      if (r.focusBtn) r.focusBtn.focus();
    }

    // ---- 연결된 PC 목록 ----
    const PC_ICON = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2" y="2.5" width="12" height="8.5" rx="1.5"/><path d="M6 13.5h4M8 11v2.5"/></svg>';
    const PC_ON_MS = 120000;

    function pcSeenText(diff) {
      const m = Math.floor(diff / 60000);
      if (m < 1) return '방금';
      if (m < 60) return m + '분 전';
      if (m < 1440) return Math.floor(m / 60) + '시간 전';
      return Math.floor(m / 1440) + '일 전';
    }

    // After a pairing finishes the PC's first heartbeat can take a while: show a loading row until it is listed.
    const PC_WAIT_MS = 60000;
    let pcWait = null; // { until, snap: Map(pc_id -> seen_at), found }
    let pcLast = null; // last list from the server { pcs, now }

    function pcWaitStart(name) {
      const snap = new Map();
      if (pcLast) for (const pc of pcLast.pcs) snap.set(pc.pc_id, pc.seen_at);
      pcWait = { until: Date.now() + PC_WAIT_MS, snap, name: name || '', found: false };
      if (pcLast) renderPcs(pcLast.pcs, pcLast.now);
      loadPcs();
    }

    function pcNoteRow(loading) {
      const item = document.createElement('div');
      item.className = 'pc-item';
      item.setAttribute('role', 'status');
      item.setAttribute('aria-live', 'polite');
      const ico = document.createElement('div');
      ico.className = 'pc-ico' + (loading ? '' : ' warn');
      if (loading) {
        const sp = document.createElement('span');
        sp.className = 'spin';
        sp.setAttribute('aria-hidden', 'true');
        ico.appendChild(sp);
      } else {
        ico.setAttribute('aria-hidden', 'true');
        ico.textContent = '!';
      }
      const text = document.createElement('div');
      text.className = 'pc-text';
      const name = document.createElement('span');
      name.className = 'pc-name';
      name.textContent = loading ? '연결한 PC를 불러오고 있어요' : '연결한 PC 정보를 아직 받지 못했어요';
      const sub = document.createElement('span');
      sub.className = 'pc-seen';
      sub.textContent = loading ? '잠시만 기다려 주세요.' : 'PC에서 서브챗이 켜져 있는지 확인해 주세요.';
      text.appendChild(name);
      text.appendChild(sub);
      item.appendChild(ico);
      item.appendChild(text);
      return item;
    }

    function renderPcs(pcs, now) {
      const list = document.getElementById('pc-list');
      list.textContent = '';
      document.getElementById('pc-hint').hidden = pcs.length === 0;
      if (pcWait && Date.now() > pcWait.until + 600000) pcWait = null; // stale: do not keep the notice for days
      // new pc_id, or (re-pairing) the same name with a newer seen_at; other PCs' normal heartbeats do not count
      if (pcWait && pcs.some((pc) => !pc.legacy && (!pcWait.snap.has(pc.pc_id) ||
        (pcWait.name && (pc.name || 'PC') === pcWait.name && pc.seen_at > pcWait.snap.get(pc.pc_id))))) pcWait = null;
      const note = pcWait ? pcNoteRow(Date.now() < pcWait.until) : null;
      if (note) list.appendChild(note);
      if (!pcs.length) {
        if (note) return;
        const e = document.createElement('div');
        e.className = 'pc-empty';
        for (const t of ['연결된 PC가 없어요.', "아래 'PC와 연결'을 눌러 시작해 보세요."]) {
          const s = document.createElement('span');
          s.textContent = t;
          e.appendChild(s);
        }
        list.appendChild(e);
        return;
      }
      for (const pc of pcs) {
        const item = document.createElement('div');
        item.className = 'pc-item' + (pc.legacy ? ' old' : '');
        const ico = document.createElement('div');
        ico.className = 'pc-ico';
        ico.innerHTML = PC_ICON;
        const text = document.createElement('div');
        text.className = 'pc-text';
        const name = document.createElement('span');
        name.className = 'pc-name';
        name.textContent = pc.legacy ? '이름을 알 수 없는 PC' : (pc.name || 'PC');
        const seen = document.createElement('span');
        seen.className = 'pc-seen';
        const dot = document.createElement('i');
        seen.appendChild(dot);
        if (pc.legacy) {
          seen.appendChild(document.createTextNode('이전 버전이라 하나만 끊을 수 없어요'));
        } else {
          const diff = now - pc.seen_at; // phone clock, not the PC's
          const on = !pc.off && diff < PC_ON_MS;
          if (on) dot.className = 'on';
          seen.appendChild(document.createTextNode(on ? '지금 사용 중' : pcSeenText(diff)));
        }
        text.appendChild(name);
        text.appendChild(seen);
        item.appendChild(ico);
        item.appendChild(text);
        if (!pc.legacy) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'opt';
          b.textContent = '연결 끊기';
          b.setAttribute('aria-label', (pc.name || 'PC') + ' 연결 끊기');
          b.addEventListener('click', () => confirmKickPc(pc));
          item.appendChild(b);
        }
        list.appendChild(item);
      }
    }

    function renderPickleName(n) {
      const el = document.getElementById('pk-name');
      el.textContent = n || '아직 없어요 (PC에서 처음 대화하면 표시돼요)';
      el.classList.toggle('none', !n);
    }

    function loadPcs() {
      fetch('api/pcs').then((r) => r.json()).then((d) => {
        if (d && Array.isArray(d.pcs)) { pcLast = { pcs: d.pcs, now: d.now }; renderPcs(d.pcs, d.now); renderPickleName(d.pickle_name); }
      }).catch(() => {});
    }

    // 2 s tick: fast refresh while waiting for a just-paired PC (until the deadline passes), else every 30 s
    let pcTick = 0;
    setInterval(() => {
      if (document.getElementById('settings-sheet').classList.contains('hidden')) return;
      pcTick++;
      if ((pcWait && Date.now() < pcWait.until + 2000) || pcTick % 15 === 0) loadPcs();
    }, 2000);

    function confirmKickPc(pc) {
      const fail = () => toast('끊지 못했어요. 잠시 뒤 다시 시도해 주세요.');
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const r = pairEls({
        q: (pc.name || 'PC') + ' 연결을 끊을까요?',
        lines: ['이 PC가 켜져 있어야 끊을 수 있어요.', "잃어버린 PC라면 '연결된 PC 모두 끊기'를 사용해 주세요."],
        buttons: [
          { text: '취소', def: true, fn: () => wrap.remove() },
          {
            text: '연결 끊기', danger: true,
            fn: () => {
              wrap.remove();
              fetch('api/pcs/kick', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pc_id: pc.pc_id })
              }).then((x) => x.json()).then((d) => {
                if (d && d.ok) toast('연결을 끊었어요.'); else fail();
                loadPcs();
              }).catch(fail);
            }
          }
        ]
      });
      wrap.appendChild(r.card);
      wrap.addEventListener('click', (e) => { if (e.target === wrap) wrap.remove(); });
      document.body.appendChild(wrap);
      if (r.focusBtn) r.focusBtn.focus();
    }

    // ---- 버그 신고 / 의견 보내기 ----
    function openFeedback() {
      if (document.getElementById('fb-wrap')) return;
      const MAX_IMG = 3 * 1024 * 1024, MAX_TOTAL = 8 * 1024 * 1024;
      const imgs = [];
      let sending = false;
      const wrap = document.createElement('div');
      wrap.id = 'fb-wrap';
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card';
      const el = (tag, cls, text) => {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text) e.textContent = text;
        return e;
      };
      const q = el('div', 'modal-q', '버그 신고 / 의견 보내기');
      const priv = el('div', 'fb-privacy');
      priv.appendChild(el('b', '', '개인정보 안내'));
      for (const t of ['내용과 사진은 앱 버전과 함께 개발자에게 보내져요.', '개인정보나 대화 내용은 넣지 말아 주세요.',
        '사진에 대화가 보이면 가려서 첨부해 주세요.', '사진에 위치 정보가 숨어 있을 수 있어요.']) priv.appendChild(el('span', '', t));
      const row1 = el('div', 'fb-row');
      row1.appendChild(el('b', '', '어떤 문제나 의견이 있나요?'));
      const count = el('span', '', '0 / 2000');
      count.style.color = 'var(--muted)';
      row1.appendChild(count);
      const ta = el('textarea', 'field fb-ta');
      ta.maxLength = 2000;
      const hint = el('div', 'storage-note', '내용을 먼저 입력해 주세요.');
      const row2 = el('div', 'fb-row');
      const imgLabel = el('b');
      const attach = el('button', 'opt', '사진 첨부');
      attach.type = 'button';
      row2.appendChild(imgLabel);
      row2.appendChild(attach);
      const file = el('input');
      file.type = 'file';
      file.accept = 'image/png,image/jpeg';
      file.multiple = true;
      file.className = 'hidden';
      const thumbs = el('div', 'fb-thumbs');
      const err = el('div', 'fb-err hidden');
      const btns = el('div', 'modal-row');
      const no = el('button', 'modal-no', '닫기');
      no.type = 'button';
      const yes = el('button', 'modal-yes', '보내기');
      yes.type = 'button';
      btns.appendChild(no);
      btns.appendChild(yes);
      for (const n of [q, priv, row1, ta, hint, row2, file, thumbs, err, btns]) card.appendChild(n);
      wrap.appendChild(card);

      const showErr = (t) => { err.textContent = t || ''; err.classList.toggle('hidden', !t); };
      function refresh() {
        const has = !!ta.value.trim();
        count.textContent = ta.value.length + ' / 2000';
        hint.classList.toggle('hidden', has);
        yes.disabled = !has || sending;
        yes.style.opacity = has ? '' : '0.45';
        no.disabled = sending;
        attach.disabled = sending;
        imgLabel.textContent = '사진 (' + imgs.length + '/3)';
        thumbs.textContent = '';
        imgs.forEach((im, i) => {
          const th = el('div', 'fb-th');
          const img = el('img');
          img.src = im.url;
          img.alt = '';
          const x = el('button', '', '×');
          x.type = 'button';
          x.setAttribute('aria-label', '사진 빼기');
          x.disabled = sending;
          x.addEventListener('click', () => { imgs.splice(i, 1); showErr(''); refresh(); });
          th.appendChild(img);
          th.appendChild(x);
          thumbs.appendChild(th);
        });
      }
      const readFile = (f) => new Promise((res, rej) => {
        const r = new FileReader();
        r.onerror = () => rej(new Error('read'));
        r.onload = () => res(String(r.result));
        r.readAsDataURL(f);
      });
      async function addFiles(list) {
        showErr('');
        for (const f of list) {
          if (f.type !== 'image/png' && f.type !== 'image/jpeg') { showErr(f.name + ': PNG, JPG만 첨부할 수 있어요.'); continue; }
          if (imgs.length >= 3) { showErr('사진은 3장까지 첨부할 수 있어요.'); break; }
          if (f.size > MAX_IMG) { showErr(f.name + ' 파일이 3 MB를 넘어요.'); continue; }
          if (imgs.some((im) => im.name === f.name && im.size === f.size)) { showErr(f.name + ' 은(는) 이미 첨부했어요.'); continue; }
          // base64 makes the request about 4/3 larger; the server accepts 12 MB per request
          if (imgs.reduce((s, im) => s + im.size, 0) + f.size > MAX_TOTAL) { showErr('사진은 모두 합쳐 8 MB까지 첨부할 수 있어요.'); continue; }
          try {
            const url = await readFile(f);
            imgs.push({ name: f.name, size: f.size, mime: f.type, url, b64: url.slice(url.indexOf(',') + 1) });
          } catch (e) { showErr(f.name + ' 파일을 읽을 수 없어요.'); }
        }
        refresh();
      }
      attach.addEventListener('click', () => file.click());
      file.addEventListener('change', () => { const l = Array.from(file.files); file.value = ''; addFiles(l); });
      ta.addEventListener('input', refresh);

      function confirmClose() {
        const cw = el('div', 'modal-backdrop');
        const cc = el('div', 'modal-card');
        cc.appendChild(el('div', 'modal-q', '쓴 내용이 사라져요. 닫을까요?'));
        const cr = el('div', 'modal-row');
        const keep = el('button', 'modal-no', '계속 쓰기');
        keep.type = 'button';
        const bye = el('button', 'modal-yes', '닫기');
        bye.type = 'button';
        keep.addEventListener('click', () => cw.remove());
        bye.addEventListener('click', () => { cw.remove(); wrap.remove(); });
        cr.appendChild(keep);
        cr.appendChild(bye);
        cc.appendChild(cr);
        cw.appendChild(cc);
        document.body.appendChild(cw);
        openLayer('fb-confirm', () => {
          if (!cw.isConnected) return false;
          cw.remove();
          return true;
        });
      }
      function tryClose() {
        if (sending) return;
        if (ta.value.trim()) confirmClose(); else wrap.remove();
      }
      no.addEventListener('click', tryClose);
      yes.addEventListener('click', async () => {
        if (sending || !ta.value.trim()) return;
        sending = true;
        showErr('');
        refresh();
        yes.textContent = '';
        yes.appendChild(el('span', 'spin'));
        yes.appendChild(document.createTextNode(' 보내는 중...'));
        let ok = false;
        try {
          const r = await fetch('api/feedback', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: ta.value, images: imgs.map((im) => ({ name: im.name, mime: im.mime, b64: im.b64 })) })
          });
          const d = await r.json();
          ok = r.ok && !!(d && d.ok);
        } catch (e) {}
        sending = false;
        if (ok) { wrap.remove(); toast('보냈어요. 고마워요.'); return; }
        yes.textContent = '보내기';
        refresh();
        showErr('보내지 못했어요. 인터넷 연결을 확인하고 다시 시도해 주세요.');
      });
      // 바깥을 눌러도 닫지 않는다 (쓰던 글을 잃지 않게)
      document.body.appendChild(wrap);
      openLayer('feedback', () => {
        if (!wrap.isConnected) return false;
        tryClose();
        return true;
      });
      refresh();
      ta.focus();
    }
    document.getElementById('fb-open').addEventListener('click', openFeedback);

    document.getElementById('pair-open').addEventListener('click', openPairing);
    document.getElementById('pair-reset').addEventListener('click', confirmDisconnectAll);

    let migSkippedShown = false;

    let updBusy = false;
    // Korean particle after a version ending in a digit: 0,1,3,6,7,8 -> 이, else 가
    function verSubj(v) {
      return v + ('013678'.indexOf(String(v).slice(-1)) >= 0 ? '이' : '가');
    }
    async function checkUpdate(forced) {
      if (updBusy) return;
      updBusy = true;
      const btn = document.getElementById('upd-check');
      const note = document.getElementById('upd-note');
      const req = document.getElementById('upd-request');
      if (forced) {
        btn.disabled = true;
        btn.textContent = '확인하는 중…';
        note.textContent = '새 버전이 있는지 확인하고 있어요.';
      }
      const ctl = new AbortController();
      const timer = setTimeout(() => ctl.abort(), 10000);
      let d = null;
      try {
        const r = await fetch('api/update/check' + (forced ? '?force=1' : ''), { signal: ctl.signal });
        d = await r.json();
      } catch (e) { d = null; }
      clearTimeout(timer);
      if (d && d.current) {
        const ve = document.getElementById('upd-version');
        ve.textContent = '현재 버전 ' + d.current;
        ve.style.visibility = 'visible';
      }
      if (d && d.ok) {
        req.classList.toggle('hidden', !d.newer);
        note.textContent = d.newer
          ? '새 버전 ' + verSubj(d.latest) + ' 나왔어요.\n\'피클에게 부탁하기\'를 누르면 업데이트를 부탁해요.'
          : '최신 버전이에요.';
      } else {
        req.classList.add('hidden');
        note.textContent = forced ? '확인하지 못했어요.\n인터넷 연결을 확인하고 다시 눌러 주세요.' : '';
      }
      btn.disabled = false;
      btn.textContent = '업데이트 확인';
      updBusy = false;
    }
    document.getElementById('upd-check').addEventListener('click', () => checkUpdate(true));
    document.getElementById('upd-request').addEventListener('click', (e) => {
      const a = e.currentTarget;
      document.getElementById('upd-note').textContent = '피클에게 부탁했어요.\n잠시 기다려 주세요.';
      a.classList.add('busy');
      setTimeout(() => a.classList.remove('busy'), 10000);
    });

    function openSettings() {
      applyDisplay();
      checkUpdate(false);
      try { refreshStorageRow(); } catch (e) {}
      loadPcs();
      fetch('api/sync/info').then((r) => r.json()).then((d) => {
        if (d && d.mig_skipped > 0 && !migSkippedShown) {
          migSkippedShown = true;
          toast('이전 대화 중 옮기지 못한 항목이 ' + d.mig_skipped + '개 있어요.');
        }
      }).catch(() => {});
      const el = document.getElementById('settings-sheet');
      el.classList.remove('hidden');
      updateBackFab();
      requestAnimationFrame(syncRows);
      setTimeout(syncRows, 120);
      setTimeout(syncRows, 400);
      openLayer('settings-ui', () => {
        if (el.classList.contains('hidden')) return false;
        el.classList.add('hidden');
        updateBackFab();
        return true;
      });
    }

    const searchWrap = document.getElementById('search-wrap');
    const searchInput = document.getElementById('search-input');
    document.getElementById('search-btn').addEventListener('click', () => {
      if (searchWrap.classList.contains('open')) {
        searchWrap.classList.remove('open');
        searchInput.value = '';
        searchQuery = '';
        renderList();
        searchInput.blur();
      } else {
        searchWrap.classList.add('open');
        setTimeout(() => searchInput.focus(), 30);
      }
    });
    searchInput.addEventListener('input', () => {
      searchQuery = searchInput.value;
      renderList();
    });
    searchInput.addEventListener('blur', () => {
      if (!searchInput.value.trim()) {
        searchWrap.classList.remove('open');
        searchQuery = '';
        renderList();
      }
    });
    document.getElementById('room-search-btn').addEventListener('click', openMsgSearch);
    const swBtn = document.getElementById('storage-warn');
    if (swBtn) swBtn.addEventListener('click', showStorageWarning);
    const amBtn = document.getElementById('alert-media');
    if (amBtn) amBtn.addEventListener('click', () => { openMediaList(); });
    document.getElementById('open-storage').addEventListener('click', (e) => {
      e.stopPropagation();
      openMediaList();
    });
    document.getElementById('settings-sheet').addEventListener('click', (e) => {
      if (e.target.closest('#open-storage')) openMediaList();
    });
    document.getElementById('gear').addEventListener('click', openSettings);
    const rmf = document.getElementById('room-media-fab');
    if (rmf) rmf.addEventListener('click', () => { if (currentId) openMediaList(currentId); });
    const msgsEl = document.getElementById('msgs');
    const sbbEl = document.getElementById('scroll-bottom-btn');
    if (msgsEl && sbbEl) {
      const syncScrollBtn = () => {
        if (!currentId) { sbbEl.classList.remove('show'); return; }
        const dist = msgsEl.scrollHeight - msgsEl.scrollTop - msgsEl.clientHeight;
        sbbEl.classList.toggle('show', dist > 180);
      };
      msgsEl.addEventListener('scroll', syncScrollBtn, { passive: true });
      sbbEl.addEventListener('click', () => {
        msgsEl.scrollTo({ top: msgsEl.scrollHeight, behavior: 'smooth' });
      });
    }
    document.getElementById('settings-fab').addEventListener('click', () => {
      document.getElementById('settings-sheet').classList.add('hidden');
      updateBackFab();
    });
    document.getElementById('close-settings').addEventListener('click', () => {
      document.getElementById('settings-sheet').classList.add('hidden');
      updateBackFab();
    });
    document.getElementById('settings-sheet').addEventListener('click', (e) => {
      if (e.target.id === 'settings-sheet') {
        e.target.classList.add('hidden');
        updateBackFab();
      }
    });
    for (const [rowId, key, attr] of [['fs-row', 'fs', 'fs'], ['theme-row', 'theme', 'theme'], ['font-row', 'font', 'font']]) {
      const row = document.getElementById(rowId);
      row.addEventListener('click', (e) => {
        const btn = e.target.closest('.opt');
        if (!btn) return;
        setCfg(key, btn.getAttribute('data-' + attr));
      });
    }

    // ---- 사진 보내기 ----
    function shrinkImage(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error('read'));
        reader.onload = () => {
          const img = new Image();
          img.onerror = () => reject(new Error('decode'));
          img.onload = () => {
            const max = 1000;
            const scale = Math.min(1, max / Math.max(img.width, img.height));
            const canvas = document.createElement('canvas');
            canvas.width = Math.round(img.width * scale);
            canvas.height = Math.round(img.height * scale);
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
            resolve(canvas.toDataURL('image/jpeg', 0.72));
          };
          img.src = reader.result;
        };
        reader.readAsDataURL(file);
      });
    }

    let pendingImgs = [];

    function showPending() {
      const box = document.getElementById('pending');
      if (!box) return;
      box.textContent = '';
      if (!pendingImgs.length) {
        box.classList.add('hidden');
        return;
      }
      pendingImgs.forEach((src, i) => {
        const wrap = document.createElement('div');
        wrap.className = 'thumb';
        const img = document.createElement('img');
        img.src = src;
        img.alt = '보낼 사진';
        const x = document.createElement('button');
        x.className = 'thumb-x';
        x.type = 'button';
        x.setAttribute('aria-label', '사진 빼기');
        x.textContent = '×';
        x.addEventListener('click', () => {
          pendingImgs.splice(i, 1);
          showPending();
        });
        wrap.appendChild(img);
        wrap.appendChild(x);
        box.appendChild(wrap);
      });
      box.classList.remove('hidden');
      box.scrollLeft = box.scrollWidth;
    }

    function clearPending() {
      pendingImgs = [];
      showPending();
    }

    function openAttachSheet() {
      if (!currentId) return;
      const el = document.getElementById('attach-sheet');
      el.classList.remove('hidden');
      updateBackFab();
      openLayer('attach-sheet', () => {
        if (el.classList.contains('hidden')) return false;
        el.classList.add('hidden');
        updateBackFab();
        return true;
      });
    }

    function closeAttachSheet() {
      document.getElementById('attach-sheet').classList.add('hidden');
      updateBackFab();
    }

    document.getElementById('attach').addEventListener('click', (e) => {
      e.currentTarget.blur();
      openAttachSheet();
    });
    document.getElementById('attach-cancel').addEventListener('click', closeAttachSheet);
    document.getElementById('attach-sheet').addEventListener('click', (e) => {
      if (e.target.id === 'attach-sheet') {
        closeAttachSheet();
        return;
      }
      const btn = e.target.closest('.attach-opt');
      if (!btn) return;
      closeAttachSheet();
      const pick = btn.getAttribute('data-pick');
      const input = document.getElementById(pick === 'camera' ? 'file-camera' : pick === 'any' ? 'file-any' : 'file-media');
      if (input) input.click();
    });

    function readAsDataUrl(file) {
      return new Promise((resolve, reject) => {
        const r = new FileReader();
        r.onerror = () => reject(new Error('read'));
        r.onload = () => resolve(r.result);
        r.readAsDataURL(file);
      });
    }

    function pushLocal(msg, note) {
      const room = activeRoom && activeRoom.id === currentId ? activeRoom : loadRoom(currentId);
      if (!room) return;
      if (note) msg.t = note;
      room.msgs.push(msg);
      room.at = Date.now();
      saveRoom(room);
      stickBottom = true;
      renderRoom();
    }

    async function handlePick(e) {
      const files = Array.from(e.target.files || []);
      e.target.value = '';
      if (!files.length || !currentId) return;

      const images = files.filter((f) => (f.type || '').indexOf('image/') === 0);
      if (images.length) {
        for (const img of images) {
          try {
            pendingImgs.push(await shrinkImage(img));
          } catch (err) {}
        }
        if (!pendingImgs.length) {
          pushLocal({ r: 'a', t: '사진을 읽지 못했어요. 다른 사진으로 다시 시도해 주세요.', at: Date.now() });
        } else {
          showPending();
        }
        return;
      }
      const file = files[0];
      const type = file.type || '';
      if (file.size > 150 * 1024) {
        pushLocal({ r: 'a', t: '이 파일은 150KB가 넘어서 저장할 수 없어요. 용량을 줄여서 다시 보내 주세요.', at: Date.now() });
        return;
      }
      try {
        const url = await readAsDataUrl(file);
        const room = activeRoom && activeRoom.id === currentId ? activeRoom : loadRoom(currentId);
        if (!room) return;
        sendMsg(room, '', [], {
          id: 'fl_' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6),
          name: file.name,
          size: file.size,
          mime: type || 'application/octet-stream',
          data_url: url
        });
      } catch (err) {
        pushLocal({ r: 'a', t: '파일을 읽지 못했어요.', at: Date.now() });
      }
    }

    for (const id of ['file-media', 'file-camera', 'file-any']) {
      document.getElementById(id).addEventListener('change', handlePick);
    }

    function sendProfileRequest() {
      const a = document.createElement('a');
      a.href = 'prompt:PC와 서브챗을 연결했어요. 서브챗 미니앱에 네 이름을 등록해 줘. mini-app call 로 서브챗 미니앱의 POST api/profile 에 {"name": "네 이름"} 을 보내면 돼. name 에는 이름만 넣고 다른 말은 넣지 마.';
      a.style.display = 'none';
      document.body.appendChild(a);
      a.click();
      setTimeout(() => a.remove(), 0);
    }

    function sendTopicUpdate(text) {
      const a = document.createElement('a');
      a.href = 'prompt:서브챗 방 주제를 이렇게 바꿨어요: ' + text;
      a.style.display = 'none';
      document.body.appendChild(a);
      a.click();
      setTimeout(() => a.remove(), 0);
    }

    async function openRoom(id) {
      currentId = id;
      activeRoom = loadRoom(id) || { id, title: '불러오는 중', topic: '', at: Date.now(), msgs: [] };
      // 보내는 중이거나 못 보낸 메시지는 상태(pending/failed)를 가진 원래 객체로 바꿔 보여 준다.
      activeRoom.msgs = activeRoom.msgs.map((m) => { const u = m && unsent.get(m.id); return u ? u.msg : m; });
      const cached = roomCacheGet(id); // 지난번 응답이 있으면 서버 응답 전에 먼저 보여 준다
      if (cached) { activeRoom = { id, msgs: [] }; applyServerRoom(activeRoom, cached); }
      stickBottom = true;
      try { localStorage.setItem('rd:' + id, String(Date.now())); } catch (e) {}
      try { sessionStorage.setItem(LAST_ROOM, id); } catch (e) {}
      showScreen('room');
      clearPending();
      const inputEl = document.getElementById('input');
      inputEl.value = loadDraft(id);
      inputEl.style.height = 'auto';
      if (inputEl.value) inputEl.style.height = Math.min(104, inputEl.scrollHeight) + 'px';
      renderRoom();
      try {
        const res = await fetch('api/room/' + encodeURIComponent(id), { cache: 'no-store' });
        if (res.status === 404) roomCacheDrop(id);
        if (res.ok) {
          const data = await res.json();
          if (data && data.ok) roomCachePut(id, data);
          if (data && data.ok && currentId === id) {
            const fresh = { id: data.room.id, msgs: [] };
            applyServerRoom(fresh, data);
            activeRoom = fresh;
            if (dbRoomsCache) {
              const hit = dbRoomsCache.find((r) => r.id === id);
              if (hit) hit.unread = 0;
            }
            stickBottom = true;
            renderRoom();
            const last = activeRoom.msgs.length ? activeRoom.msgs[activeRoom.msgs.length - 1] : null;
            if (activeRoom.typing || (last && last.r === 'u' && !last.failed)) startLivePoll(id);
          }
        }
      } catch (e) {}
    }

    function goList() {
      stopLivePoll();
      currentId = null;
      activeRoom = null;
      try { sessionStorage.removeItem(LAST_ROOM); } catch (e) {}
      showScreen('list');
      renderList();
      syncRoomsFromBackend();
    }

    function openSheet() {
      document.getElementById('sheet').classList.remove('hidden');
      document.getElementById('f-title').value = '';
      document.getElementById('f-topic').value = '';
      updateBackFab();
      setTimeout(() => document.getElementById('f-title').focus(), 60);
    }

    function closeSheet() {
      document.getElementById('sheet').classList.add('hidden');
      updateBackFab();
    }

    async function createRoom() {
      const title = document.getElementById('f-title').value.trim();
      if (!title) {
        document.getElementById('f-title').focus();
        return;
      }
      const topic = document.getElementById('f-topic').value.trim();
      const id = 'c' + Date.now().toString(36);
      const now = Date.now();
      saveRoom({ id, title, topic, msgs: [], at: now });
      try {
        await fetch('api/rooms', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id, title, topic, pinned: false, at: now })
        });
      } catch (e) {}
      if (dbRoomsCache) dbRoomsCache.unshift({ id, title, topic, at: now, pinned: false, last_text: '', last_r: '', unread: 0 });
      closeSheet();
      openRoom(id);
    }

    function openConfirmModal(question, yesLabel, onYes) {
      const wrap = document.createElement('div');
      wrap.className = 'modal-backdrop';
      const card = document.createElement('div');
      card.className = 'modal-card';
      const q = document.createElement('div');
      q.className = 'modal-q';
      q.textContent = question;
      const row = document.createElement('div');
      row.className = 'modal-row';
      const no = document.createElement('button');
      no.className = 'modal-no';
      no.type = 'button';
      no.textContent = '아니요';
      no.addEventListener('click', () => wrap.remove());
      const yes = document.createElement('button');
      yes.className = 'modal-yes';
      yes.type = 'button';
      yes.textContent = yesLabel || '네';
      yes.addEventListener('click', () => {
        wrap.remove();
        onYes();
      });
      row.appendChild(no);
      row.appendChild(yes);
      card.appendChild(q);
      card.appendChild(row);
      wrap.appendChild(card);
      wrap.addEventListener('click', (e) => {
        if (e.target === wrap) wrap.remove();
      });
      document.body.appendChild(wrap);
      openLayer('confirm', () => {
        if (!wrap.isConnected) return false;
        wrap.remove();
        return true;
      });
    }

    window.josa = function (word, pair) {
      const text = String(word || '').trim();
      const code = text.slice(-1).charCodeAt(0);
      if (code >= 0xac00 && code <= 0xd7a3) {
        return (code - 0xac00) % 28 !== 0 ? pair[0] : pair[1];
      }
      return pair[1];
    };

    document.getElementById('back').addEventListener('click', goBack);
    let replyCtx = null;

    function showReplyBar(msg) {
      replyCtx = msg;
      const bar = document.getElementById('reply-bar');
      const text = document.getElementById('reply-text');
      text.textContent = (msg.t || '사진').slice(0, 60);
      bar.classList.remove('hidden');
    }

    function hideReplyBar() {
      replyCtx = null;
      const bar = document.getElementById('reply-bar');
      if (bar) bar.classList.add('hidden');
    }

    async function copyText(text) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (e) {
        try {
          const area = document.createElement('textarea');
          area.value = text;
          area.style.position = 'fixed';
          area.style.opacity = '0';
          document.body.appendChild(area);
          area.select();
          const ok = document.execCommand('copy');
          area.remove();
          return ok;
        } catch (err) { return false; }
      }
    }

    function setReaction(msg, emoji) {
      const room = activeRoom && activeRoom.id === currentId ? activeRoom : loadRoom(currentId);
      if (!room) return;
      const target = room.msgs.find((m) => m.id === msg.id)
        || room.msgs.find((m) => m.at === msg.at && m.r === msg.r);
      if (!target) return;
      target.react = emoji;
      roomCacheDrop(room.id);
      target._saved = false;
      room.at = Date.now();
      renderRoom();
      if (target.id) {
        fetch('api/react', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: target.id, react: emoji || '' })
        }).catch(() => {});
      }
    }

    function selectBubbleText(el) {
      try {
        const range = document.createRange();
        range.selectNodeContents(el);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        return true;
      } catch (e) { return false; }
    }

