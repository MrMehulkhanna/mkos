/* A working copy of the MKOS desktop for the browser.
   new MKOS(element, {base, dock, boot}) — windows tile, drag, snap and close; the launcher,
   Control Center, overview, widgets, assistant and settings are real controls.
   .scene(name) puts it into a known state, so a page can drive it both ways. */
(() => {
  const P = {
    wifi: 'M2.5 8.5a15 15 0 0 1 19 0M5.8 12a10 10 0 0 1 12.4 0M9 15.6a5 5 0 0 1 6 0M12 19h.01', bt: 'M7 7l10 10-5 4V3l5 4L7 17',
    vol: 'M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18.3 6.3a8 8 0 0 1 0 11.4', mic: 'M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21',
    bat: 'M3 8h15v8H3zM21 11v2', bolt: 'M13 3L5 13.5h6L10 21l8-10.5h-6z', sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4',
    moon: 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z', eye: 'M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM12 9.3a2.7 2.7 0 1 0 0 5.4 2.7 2.7 0 0 0 0-5.4z',
    pad: 'M7 7.5h10a4.5 4.5 0 0 1 4.4 5.4l-.7 3.4a2.3 2.3 0 0 1-4 1L15 15.5H9l-1.700 1.800a2.300 2.300 0 0 1-4-1l-.7-3.400A4.500 4.500 0 0 1 7 7.500zM8 10v3M6.500 11.500h3M16 11.500h.01', leaf: 'M5 19C4 10 9 4.500 20 4c.500 11-5 16-13 14M5 19c2-5 5-7.500 9-9.500',
    lock: 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3', star: 'M11 3l1.900 6.100L19 11l-6.100 1.900L11 19l-1.900-6.100L3 11l6.100-1.900zM19 3v4M17 5h4', bell: 'M6 16V11a6 6 0 0 1 12 0v5l1.500 2h-15zM10 21h4M4 4l16 17',
    term: 'M5 7l5 5-5 5M12.500 17H19', find: 'M11 4.500a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13zM16 16l4.500 4.500', tune: 'M4 7h9M17 7h3M4 12h3M11 12h9M4 17h7M15 17h5M15 5v4M9 10v4M13 15v4', pulse: 'M3 12h4l2.500-7 4.500 14 2.500-7H21',
    folder: 'M3 6.500h6.500l2 2.500H21v10H3z', file: 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 15.500h6', web: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18', gear: 'M12 8.700a3.300 3.300 0 1 0 0 6.600 3.300 3.300 0 0 0 0-6.600zM12 2.800l1 2.700 2.700.9 2.500-1.300 1.400 1.900-1.500 2.500.8 2.500 2.700 1-.4 2.400-2.900.4-1.500 2.300.8 2.800-2.200 1-2-2.100h-2.800l-2 2.100-2.200-1 .8-2.800L5.700 16l-2.900-.4-.4-2.400 2.700-1 .8-2.500-1.500-2.500 1.400-1.900 2.500 1.300L11 5.500z',
    x: 'M6 6l12 12M18 6L6 18', min: 'M5 17h14', max: 'M5 5h14v14H5z', play: 'M8 5l11 7-11 7z', pause: 'M8 5v14M16 5v14', next: 'M6 5l9 7-9 7zM18.500 5v14', prev: 'M18 5l-9 7 9 7zM5.500 5v14',
    grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', note: 'M5 4h14v11l-5 5H5zM14 20v-5h5M8.500 8.500h7M8.500 12h4', image: 'M4 5h16v14H4zM4 16l5-5 4 4 2.500-2.500L20 17M15.500 9h.01', key: 'M3 7h18v10H3zM7 11h.01M11 11h.01M15 11h.01M8 14h8', power: 'M12 3v8M7 6.500a8 8 0 1 0 10 0', send: 'M4 12l16-8-5 16-3.500-6.500z', mon: 'M3 5h18v11H3zM9 20h6M12 16v4', paint: 'M12 3a9 9 0 0 0 0 18c2 0 2-1.500 1.500-2.500-.6-1.300.300-2.500 1.700-2.500H18a3 3 0 0 0 3-3c0-5.500-4-10-9-10zM7.500 12h.01M9.500 8h.01M14.500 8h.01',
  };
  const I = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${P[n]}"/></svg>`;
  const MARK = ['M46 14 A20 20 0 1 0 50 44', 'M15 42 V22 L24 32 L33 22 V42', 'M33 33 L45 22 M33 33 L45 44'];
  const mark = (w = 3.6, extra = '') => `<svg viewBox="0 0 64 64" aria-hidden="true">${MARK.map(d => `<path pathLength="1" d="${d}" stroke-width="${w}" ${extra}/>`).join('')}<circle cx="48" cy="29" r="2.8"/></svg>`;

  // id: name, accent, page wash
  const WALLS = {
    terraces: ['Terraces', '#ff9166', '#1c0f26'], pins: ['Pins', '#6ea8ff', '#071430'], ribbons: ['Ribbons', '#a78bff', '#0f0a2a'], silk: ['Silk', '#5fd6a8', '#04170f'], dunes: ['Dunes', '#f59a5b', '#210d0a'],
    city: ['City', '#ffb68a', '#10102c'], glass: ['Glass', '#f0688a', '#1a0c22'], beads: ['Beads', '#5fd9cf', '#03171d'], moon: ['Moon', '#a9b8e8', '#07090f'], monolith: ['Monolith', '#ff8d74', '#0a0a14'],
  };
  const FS = {
    home: ['Documents', 'Pictures', 'Music', 'Videos', 'Downloads'], Documents: ['Trips', 'packing.txt', 'ideas.md'], Trips: ['jaipur.txt', 'spiti-valley.txt'], Pictures: Object.keys(WALLS).map(w => w + '.jpg'),
    Music: ['night-drive.flac', 'first-rain.flac'], Videos: ['ripple.mp4'], Downloads: ['mkos-linux.iso'],
  };
  const TXT = {
    'packing.txt': 'charger\npassport copy\nrain jacket\ntea, milk and bread', 'ideas.md': '# Ideas\n\nA desktop where every wallpaper starts from one line.\nLet the whole system take its colour.',
    'jaipur.txt': 'Hawa Mahal before nine, it gets busy.\nTrain at 17:50, coach B2.', 'spiti-valley.txt': 'Kaza, Key, Chicham bridge.\nNo signal after Losar. Download the maps first.',
  };
  const KEYS = [['Search and launch', 'tap Super'], ['Overview of all workspaces', 'Super Tab'], ['Control Center', 'Super O'], ['Widgets', 'Super B'], ['Assistant', 'Super I'], ['Voice typing', 'Super H'], ['Voice control', 'Super T'], ['Snap left, snap right', 'Super ← →'], ['Maximise', 'Super ↑'], ['Thirds', 'Super Alt 1 2 3'], ['Next layout', 'Super Alt M'], ['Go to a workspace', 'Super 1 … 9'], ['Copy text from the screen', 'Super Shift O'], ['Clipboard history', 'Super Shift V'], ['Share screen', 'Super D'], ['Project: which screens', 'Super P'], ['Game mode', 'Super G'], ['Lock screen', 'Super L'], ['Task manager', 'Ctrl Shift Esc'], ['Power menu', 'Super Shift Esc']];
  const APPS = { term: ['Terminal', 'term'], files: ['Files', 'folder'], web: ['Firefox', 'web'], settings: ['Settings', 'gear'], notes: ['Notes', 'note'], monitor: ['Task manager', 'pulse'], player: ['Videos', 'play'] };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;

  class MKOS extends EventTarget {
    constructor(el, o = {}) {
      super();
      this.el = el; this.o = { base: '', design: 1440, dock: false, live: true, ...o };
      this.s = { ws: 1, layout: 'tiles', wall: 'terraces', accent: null, wifi: true, bt: true, dnd: false, saver: false, game: false, comfort: false, ai: true, perf: false, bright: 91, vol: 64, mic: 40, playing: true, charging: true, bat: 82, motion: 1, radius: 18 };
      this.wins = []; this.nid = 1; this.act = null; this.panel = null; this.timers = new Set(); this.hist = [];
      el.classList.add('os'); this.build(); this.resize(); this.wall(this.s.wall); this.sync(); this.bind();
      new ResizeObserver(() => this.resize()).observe(el);
      this.tick(); this.clockT = setInterval(() => this.tick(), 1000);
    }
    img(id, big) { return `${this.o.base}assets/walls/${id}${big ? '' : '-s'}.webp`; }
    $(q) { return this.el.querySelector(q); }
    after(ms, f) { const t = setTimeout(() => { this.timers.delete(t); f(); }, RM ? Math.min(ms, 60) : ms); this.timers.add(t); return t; }
    quiet() { this.timers.forEach(clearTimeout); this.timers.clear(); }
    emit(n, d) { this.dispatchEvent(new CustomEvent(n, { detail: d })); }

    build() {
      const cap = Object.entries(WALLS);
      this.el.innerHTML = `<div class="os-view"><div class="os-wall"></div><div class="dock-edge"></div><div class="os-space"></div><div class="snapbox"></div>
      <div class="os-bar"><div class="os-ws" role="group" aria-label="Workspaces"></div><div class="os-title"></div><div class="wc"><button data-w="min" aria-label="Minimise">${I('min')}</button><button data-w="max" aria-label="Maximise">${I('max')}</button><button class="x" data-w="x" aria-label="Close">${I('x')}</button></div><span class="sp"></span>
        <button class="pill st" data-do="cc" aria-label="Network and sound">${I('wifi')}${I('bt')}${I('vol')}</button>
        <button class="pill md" data-do="play" aria-label="Play or pause"><span class="eq"><i></i><i></i><i></i></span><span>Night Drive</span></button>
        <button class="pill" data-do="cc" aria-label="Battery"><span class="g">${I('bat')}<span class="batn"></span></span></button>
        <button class="pill aib" data-do="ai">${I('star')}<span>Assistant</span></button>
        <button class="ib" data-do="launcher" aria-label="Search and launch">${I('find')}</button><button class="ib" data-do="cc" aria-label="Control Center">${I('tune')}</button>
        <button class="pill" data-do="widgets"><span class="tm"></span></button></div>
      <div class="dock" role="toolbar" aria-label="Dock"></div>
      <div class="ov" role="dialog" aria-label="Overview"></div>
      <div class="panel lau" role="dialog" aria-label="Launcher"><label>${I('find')}<input type="text" placeholder="Search apps, files and settings" aria-label="Search" autocomplete="off" spellcheck="false"></label><ul></ul></div>
      <div class="panel cc" role="dialog" aria-label="Control Center">
        <div class="big"><button data-t="wifi"><span class="o">${I('wifi')}</span><span><b>Wi-Fi</b><small></small></span></button><button data-t="bt"><span class="o">${I('bt')}</span><span><b>Bluetooth</b><small></small></span></button></div>
        <div class="chips">${[['dnd', 'bell', 'Do Not Disturb'], ['perf', 'bolt', 'Performance'], ['comfort', 'eye', 'Eye Comfort'], ['ai', 'star', 'AI on'], ['game', 'pad', 'Game mode'], ['saver', 'leaf', 'Battery saver']].map(([k, i, t]) => `<button data-t="${k}">${I(i)}<span>${t}</span></button>`).join('')}<button data-do="lock">${I('lock')}Lock</button></div>
        <div class="card">${[['bright', 'sun', 'Brightness', ''], ['vol', 'vol', 'Volume', ''], ['mic', 'mic', 'Microphone', '--c:var(--green)']].map(([k, i, t, c]) => `<div class="sl">${I(i)}<input type="range" data-r="${k}" aria-label="${t}" style="${c}"><output></output></div>`).join('')}</div>
        <div class="card media"><img alt="" src="${this.img('city')}"><div><b>Night Drive</b><small>Sample track</small></div><button class="rb" aria-label="Previous">${I('prev')}</button><button class="rb p" data-do="play" aria-label="Play or pause"></button><button class="rb" aria-label="Next">${I('next')}</button></div>
        <div class="two"><div class="card"><span style="color:var(--green)">${I('bat')}</span><div><b class="batn"></b><small class="bats"></small></div></div><button class="card" data-do="settings">${I('gear')}<b>Settings</b></button></div></div>
      <div class="panel ai" role="dialog" aria-label="Assistant"><header><span class="o">${I('star')}</span><div><b>MKOS</b><small>local model, on this PC</small></div><button class="rb" data-do="none" aria-label="Close">${I('x')}</button></header><div class="log" aria-live="polite"></div><form><input type="text" aria-label="Message" placeholder="Ask, or give it a task" autocomplete="off"><button class="rb" aria-label="Send">${I('send')}</button></form></div>
      <div class="panel wid" role="dialog" aria-label="Widgets"></div>
      <div class="osd" role="status"></div><div class="tint warm"></div><div class="tint dim"></div>
      <button class="lock" data-do="unlock" aria-label="Unlock"><span class="n tm"></span><span class="dt"></span><span class="h">${I('lock')}Press to unlock</span></button>
      <div class="boot">${mark(3.4)}</div></div>`;
      this.view = this.$('.os-view'); this.space = this.$('.os-space');
      this.$('.os-wall').innerHTML = cap.map(([k]) => `<img alt="" data-w="${k}" decoding="async">`).join('');
      this.$('.os-ws').innerHTML = [1, 2, 3].map(n => `<button data-ws="${n}" aria-label="Workspace ${n}">${n}</button>`).join('');
      this.$('.dock').innerHTML = ['web', 'term', 'files', 'player', 'notes', 'settings'].map(a => `<button data-app="${a}" aria-label="${APPS[a][0]}">${I(APPS[a][1])}</button>`).join('');
      if (this.o.dock) this.$('.dock').classList.add('on');
    }
    resize() {
      const w = this.el.clientWidth, h = this.el.clientHeight;
      if (!w || !h) return;
      const k = w < 760 ? .82 : clamp(w / this.o.design, .3, 1.6);
      this.k = k; this.W = Math.round(w / k); this.H = Math.round(h / k);
      this.view.style.cssText = `width:${this.W}px;height:${this.H}px;transform:scale(${k})`;
      const nar = this.W < 800;
      if (nar !== this.narrow) { this.narrow = nar; this.el.classList.toggle('narrow', nar); this.$('.pill.md').hidden = nar; this.$('.pill.st').hidden = nar; this.$('.aib span').hidden = nar; for (const q of ['.pill.md', '.pill.st', '.aib span']) this.$(q).style.display = nar ? 'none' : ''; }
      this.place(true);
    }

    // ── windows ──────────────────────────────────────────────────────────
    open(app, d = {}) {
      const same = this.wins.find(w => w.app === app && app !== 'term' && !d.twin);
      if (same) { if (d.file || d.page || d.dir || d.site) { same.d = d; this.fill(same); } same.min = false; this.go(same.ws); this.focus(same); this.place(); return same; }
      const w = { id: this.nid++, app, d, ws: d.ws || this.s.ws, snap: d.snap || null, float: null };
      const e = w.el = document.createElement('section');
      e.className = 'win in'; e.dataset.id = w.id;
      e.innerHTML = `<header class="win-h">${I(APPS[app][1])}<span></span></header><div class="win-b"></div>`;
      this.wins.push(w); this.space.append(e); this.fill(w); this.focus(w); this.place();
      void e.offsetWidth; e.classList.remove('in');
      if (app === 'term' && this.o.live && d.type !== false && matchMedia('(hover:hover)').matches && this.byHand) e.querySelector('input')?.focus({ preventScroll: true });
      return w;
    }
    close(w) { if (!w) return; w.el.classList.add('in'); w.stop?.(); this.wins = this.wins.filter(x => x !== w); setTimeout(() => w.el.remove(), 260); if (this.act === w) this.focus(this.wins.filter(x => x.ws === this.s.ws && !x.min).pop()); this.place(); }
    focus(w) { this.act = w || null; this.wins.forEach(x => x.el.classList.toggle('act', x === w)); if (w?.snap || w?.float) { this.top = (this.top || 10) + 1; w.el.style.zIndex = Math.min(this.top, 19); } this.bar(); }
    go(n) { if (n === this.s.ws) return; this.dir = n > this.s.ws ? 1 : -1; this.s.ws = n; this.focus(this.wins.filter(x => x.ws === n && !x.min).pop()); this.place(); this.emit('ws', n); }
    rects(n, W = this.W, H = this.H) {
      // the shell's own gaps: 40 under the bar, 6 between windows
      const g = 6, a = { x: g, y: 40, w: W - 2 * g, h: H - 40 - g - (this.o.dock ? 66 : 0) }, out = [];
      if (this.narrow) return Array.from({ length: n }, () => a);
      if (this.s.layout === 'columns') { const w = (a.w - g * (n - 1)) / n; for (let i = 0; i < n; i++) out.push({ x: a.x + i * (w + g), y: a.y, w, h: a.h }); return out; }
      if (this.s.layout === 'master' && n > 1) { const m = a.w * .58, h = (a.h - g * (n - 2)) / (n - 1); out.push({ ...a, w: m }); for (let i = 0; i < n - 1; i++) out.push({ x: a.x + m + g, y: a.y + i * (h + g), w: a.w - m - g, h }); return out; }
      let r = a;
      for (let i = 0; i < n; i++) {
        if (i === n - 1) { out.push(r); break; }
        if (r.w >= r.h) { const w = (r.w - g) / 2; out.push({ ...r, w }); r = { ...r, x: r.x + w + g, w }; } else { const h = (r.h - g) / 2; out.push({ ...r, h }); r = { ...r, y: r.y + h + g, h }; }
      }
      return out;
    }
    zone(z) { const g = 6, y = 40, h = this.H - y - g - (this.o.dock ? 66 : 0), W = this.W - 2 * g; return { l: { x: g, y, w: W / 2 - 3, h }, r: { x: g + W / 2 + 3, y, w: W / 2 - 3, h }, max: { x: g, y, w: W, h }, t1: { x: g, y, w: W / 3 - 4, h }, t2: { x: g + W / 3 + 2, y, w: W / 3 - 4, h }, t3: { x: g + W * 2 / 3 + 4, y, w: W / 3 - 4, h } }[z]; }
    place(now) {
      for (const n of [1, 2, 3]) {
        const all = this.wins.filter(w => w.ws === n), tiled = all.filter(w => !w.min && !w.snap && !w.float), rs = this.rects(tiled.length), up = all.filter(w => !w.min), front = up.includes(this.act) ? this.act : up[up.length - 1];
        all.forEach(w => {
          const i = tiled.indexOf(w), r = this.narrow ? this.zone('max') : w.float || (w.snap ? this.zone(w.snap) : i >= 0 ? rs[i] : w.r) || rs[0] || this.zone('max'), st = w.el.style;
          w.r = r;
          const off = (n - this.s.ws) * (this.W + 30);
          if (now) st.transition = 'none';
          Object.assign(st, { left: r.x + 'px', top: r.y + 'px', width: r.w + 'px', height: r.h + 'px' });
          w.el.classList.toggle('min', !!w.min); w.el.classList.toggle('back', !!this.narrow && w !== front);
          st.transform = n === this.s.ws || w.min ? '' : `translateX(${off}px)`; st.visibility = Math.abs(n - this.s.ws) > 1 ? 'hidden' : '';
          w.el.inert = n !== this.s.ws || !!w.min || (this.narrow && w !== front);
          if (this.narrow && !w.min) st.zIndex = w === front ? 5 : 1; else if (!w.snap && !w.float) st.zIndex = '';
          if (now) { void w.el.offsetWidth; st.transition = ''; }
        });
      }
      this.bar();
    }
    bar() {
      this.el.querySelectorAll('.os-ws button').forEach(b => { const n = +b.dataset.ws; b.classList.toggle('on', n === this.s.ws); b.classList.toggle('has', this.wins.some(w => w.ws === n)); b.setAttribute('aria-pressed', n === this.s.ws); });
      const t = this.$('.os-title'), w = this.act; this.$('.os-bar .wc').hidden = !w;
      t.innerHTML = w ? `<b>${esc(this.title(w))}</b>` : this.wins.some(x => x.min) ? `<button class="pill" data-do="restore">${this.wins.filter(x => x.min).length} minimised</button>` : '';
      this.el.querySelectorAll('.dock button').forEach(b => b.classList.toggle('run', this.wins.some(x => x.app === b.dataset.app)));
    }
    title(w) { const f = w.d; return w.app === 'files' ? (f.dir && f.dir !== 'home' ? f.dir : 'Home') : f.file || (w.app === 'web' && f.site ? 'City Museum' : w.app === 'term' ? '~' : APPS[w.app][0]); }

    // ── apps ─────────────────────────────────────────────────────────────
    fill(w) {
      const b = w.el.querySelector('.win-b'), T = () => { w.el.querySelector('.win-h span').textContent = this.title(w); this.bar(); };
      w.stop?.(); w.stop = null; b.className = 'win-b';
      ({
        term: () => {
          b.innerHTML = '<div class="term"><div class="out"></div><form><span class="p">~ ❯</span><input type="text" aria-label="Terminal" autocomplete="off" autocapitalize="off" spellcheck="false"></form></div>';
          const inp = b.querySelector('input'), out = b.querySelector('.out');
          w.print = h => { out.insertAdjacentHTML('beforeend', h + '\n'); b.scrollTop = 1e6; };
          w.run = c => { w.print(`<span class="p">~ ❯</span> ${esc(c)}`); const r = this.cmd(c, w); if (r) w.print(r); b.scrollTop = 1e6; };
          w.type = (c, done) => { let i = 0; const f = () => { inp.value = c.slice(0, ++i); if (i < c.length) this.after(38, f); else this.after(260, () => { inp.value = ''; w.run(c); done?.(); }); }; f(); };
          let h = 0;
          b.querySelector('form').onsubmit = e => { e.preventDefault(); const c = inp.value; inp.value = ''; if (c.trim()) this.hist.push(c); h = this.hist.length; w.run(c); };
          inp.onkeydown = e => { if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); h = clamp(h + (e.key === 'ArrowUp' ? -1 : 1), 0, this.hist.length); inp.value = this.hist[h] || ''; } if (e.key === 'Tab' && inp.value) { const m = Object.keys(this.cmds()).find(x => x.startsWith(inp.value)); if (m) { e.preventDefault(); inp.value = m; } } };
          b.onclick = () => { if (!String(getSelection())) inp.focus({ preventScroll: true }); };
          if (w.d.run) w.run(w.d.run);
        },
        files: () => {
          const dir = w.d.dir || 'home', ic = n => FS[n] ? `<span class="ic">${I('folder')}</span>` : /\.jpg$/.test(n) ? `<span class="ic"><img alt="" src="${this.img(n.slice(0, -4))}"></span>` : `<span class="ic">${I(/mp4|flac/.test(n) ? 'play' : 'file')}</span>`;
          b.innerHTML = `<div class="files"><div class="side">${['home', 'Documents', 'Pictures', 'Music', 'Videos', 'Downloads'].map(d => `<button data-dir="${d}" class="${d === dir ? 'on' : ''}">${I(d === 'Pictures' ? 'image' : 'folder')}${d === 'home' ? 'Home' : d}</button>`).join('')}</div><div class="grid">${FS[dir].map(n => `<button data-f="${esc(n)}">${ic(n)}${esc(n)}</button>`).join('')}</div></div>`;
          b.onclick = e => { const d = e.target.closest('[data-dir]'), f = e.target.closest('[data-f]')?.dataset.f; if (d || FS[f]) { w.d = { dir: d ? d.dataset.dir : f }; this.fill(w); } else if (f) this.file(f); };
        },
        notes: () => { const f = w.d.file || 'packing.txt'; w.d = { ...w.d, file: f }; b.innerHTML = /\.jpg$/.test(f) ? `<img class="pic" alt="" src="${this.img(f.slice(0, -4), 1)}">` : `<div class="doc"><h4>${esc(f)}</h4>${esc(TXT[f] || '')}</div>`; },
        web: () => {
          b.innerHTML = `<div class="web"><div class="url">${I('lock')}<span>${w.d.site ? 'city-museum.example/visit' : 'mkos start page'}</span></div><div class="page">${w.d.site ? `<div class="museum"><small>City Museum</small><h4>Plan your visit</h4><table><tr class="h"><td>Tuesday to Sunday</td><td>10:30 – 17:45</td></tr><tr class="h"><td>Monday</td><td>Closed</td></tr><tr><td>Last entry</td><td>17:00</td></tr></table></div>` : `<div class="start"><h4>Hello from MKOS.</h4><p>This browser is part of the simulation, so it only opens this page.</p><p><a href="https://github.com/MrMehulkhanna/mkos" target="_blank" rel="noopener">MKOS on GitHub</a></p></div>`}</div></div>`;
        },
        player: () => { b.innerHTML = `<div class="play"><video src="${this.o.base}assets/live/ripple.mp4" poster="${this.o.base}assets/live/ripple.jpg" muted loop playsinline ${RM ? '' : 'autoplay'} preload="none"></video><div class="ctl"><button class="rb p" aria-label="Play or pause">${I('pause')}</button><i></i><span>ripple.mp4</span>&nbsp;</div></div>`; const v = b.querySelector('video'), p = b.querySelector('.rb'); p.onclick = () => { v.paused ? v.play() : v.pause(); p.innerHTML = I(v.paused ? 'play' : 'pause'); }; w.stop = () => v.pause(); },
        monitor: () => {
          const pr = w.pr = w.d.hot ? [['stuck-tab', 97, 6.1, 1], ['MKOS shell', 2, .3], ['firefox', 4, 1.2], ['Hyprland', 1, .1]] : [['firefox', 4, 1.2], ['MKOS shell', 2, .3], ['Hyprland', 1, .1], ['kitty', 0, .1]];
          b.innerHTML = `<div class="mon"><div class="gs">${['CPU', 'Memory', 'GPU', 'Network'].map(n => `<div>${n}<b></b><canvas width="240" height="68"></canvas></div>`).join('')}</div><div class="l"></div></div>`;
          const rows = () => { b.querySelector('.l').innerHTML = w.pr.map((p, i) => `<div class="pr ${p[3] ? 'hot' : ''}"><span>${p[0]}</span><span>${p[1]}%</span><span>${p[2]} GB</span><button data-i="${i}">Stop</button></div>`).join(''); };
          rows(); b.onclick = e => { const i = e.target.dataset.i; if (i !== undefined) { const p = w.pr.splice(i, 1)[0]; rows(); this.osd('check', `${p[0]} stopped`); } };
          const hs = [[], [], [], []], cs = [...b.querySelectorAll('canvas')], bs = [...b.querySelectorAll('.gs b')], col = ['--blue', '--green', '--purple', '--teal'];
          const draw = () => { const hot = w.pr.some(p => p[3]), v = [hot ? 88 + Math.random() * 10 : 5 + Math.random() * 9, hot ? 93 : 38 + Math.random() * 2, 4 + Math.random() * 6, 10 + Math.random() * 40]; bs[0].textContent = Math.round(v[0]) + '%'; bs[1].textContent = (v[1] * .152).toFixed(1) + ' GB'; bs[2].textContent = Math.round(v[2]) + '%'; bs[3].textContent = Math.round(v[3] * 9) + ' KB/s'; cs.forEach((c, i) => { hs[i].push(v[i]); if (hs[i].length > 40) hs[i].shift(); const x = c.getContext('2d'); x.clearRect(0, 0, 240, 68); x.strokeStyle = getComputedStyle(this.el).getPropertyValue(col[i]); x.lineWidth = 3; x.beginPath(); hs[i].forEach((y, j) => x.lineTo(240 - (hs[i].length - 1 - j) * 6.2, 64 - y * .6)); x.stroke(); }); };
          for (let i = 0; i < 30; i++) draw(); const t = setInterval(() => { if (!this.off) draw(); }, 700); w.stop = () => clearInterval(t);
        },
        settings: () => {
          const pg = w.d.page || 'Wallpaper', pgs = [['Wallpaper', 'image'], ['Appearance', 'paint'], ['Windows', 'grid'], ['Power', 'leaf'], ['Display', 'mon'], ['Shortcuts', 'key']];
          const tog = (k, t, d) => `<div class="row"><div><b>${t}</b><small>${d}</small></div><button class="tog" role="switch" data-t="${k}" aria-label="${t}" aria-checked="${!!this.s[k]}"></button></div>`;
          const body = {
            Wallpaper: () => `<div class="wps">${Object.entries(WALLS).map(([k, v]) => `<button data-wall="${k}" aria-label="${v[0]}" class="${k === this.s.wall ? 'on' : ''}"><img alt="" loading="lazy" src="${this.img(k)}"><span>${v[0]}</span></button>`).join('')}</div>`,
            Appearance: () => `<div class="row"><div><b>Accent colour</b><small>Auto takes it from the wallpaper here</small></div><div class="sw">${['auto', '#7aa2f7', '#bb9af7', '#8bd5a1', '#e8c77b', '#ef8f9d', '#ff5a1f'].map(c => `<button data-acc="${c}" aria-label="${c}" class="${(this.s.accent || 'auto') === c ? 'on' : ''}" style="background:${c === 'auto' ? 'conic-gradient(#ef8f9d,#e8c77b,#8bd5a1,#7aa2f7,#bb9af7,#ef8f9d)' : c}"></button>`).join('')}</div></div>
              <div class="row"><div><b>Corner radius</b><small>For windows and panels</small></div><input type="range" data-r="radius" min="0" max="30" aria-label="Corner radius"></div><div class="row"><div><b>Motion</b><small>From instant to slow and dramatic</small></div><input type="range" data-r="motion" min="0" max="1.5" step=".05" aria-label="Motion"></div>`,
            Windows: () => `<div class="row"><div><b>Layout</b><small>How new windows share the screen</small></div><div class="chips">${[['tiles', 'Tiles'], ['master', 'Master'], ['columns', 'Columns']].map(([k, t]) => `<button class="chip" data-lay="${k}" style="${this.s.layout === k ? 'background:var(--acc);color:var(--on)' : ''}">${t}</button>`).join('')}</div></div>`,
            Power: () => tog('saver', 'Battery saver', '60 Hz, still wallpaper, effects paused. Turns on when the charger comes out.') + tog('game', 'Game mode', 'No effects, no notifications, the whole GPU for the game.') + tog('charging', 'Charger connected', 'Only in this simulation: pull the plug and see'),
            Display: () => `<div class="row"><div><b>Built-in screen</b><small>2880 × 1620, 120 Hz. A change you don't confirm in 15 seconds undoes itself.</small></div></div>` + tog('comfort', 'Eye Comfort', 'Warmer colours in the evening') + `<div class="row"><div><b>Brightness</b></div><input type="range" data-r="bright" aria-label="Brightness"></div>`,
            Shortcuts: () => `<div class="keys">${KEYS.map(([a, k]) => `<div><span>${a}</span><kbd>${k}</kbd></div>`).join('')}</div>`,
          };
          b.innerHTML = `<div class="set"><nav>${pgs.map(([n, i]) => `<button data-pg="${n}" class="${n === pg ? 'on' : ''}">${I(i)}${n}</button>`).join('')}</nav><main><h4>${pg}</h4>${body[pg]()}</main></div>`;
          b.onclick = e => { const q = k => e.target.closest(`[data-${k}]`)?.dataset[k]; let v; if ((v = q('pg'))) { w.d = { page: v }; this.fill(w); } else if ((v = q('wall'))) this.wall(v, true); else if ((v = q('acc'))) { this.s.accent = v === 'auto' ? null : v; this.sync(); } else if ((v = q('lay'))) { this.s.layout = v; this.fill(w); this.place(); } };
          this.sync();
        },
      })[w.app]();
      T();
    }
    file(f) { if (/\.jpg$/.test(f)) this.open('notes', { file: f }); else if (/mp4/.test(f)) this.open('player'); else if (/flac/.test(f)) { this.s.playing = true; this.sync(); this.osd('play', 'Night Drive'); } else if (/iso/.test(f)) location.href = 'https://github.com/MrMehulkhanna/mkos/releases/latest'; else this.open('notes', { file: f }); }
    cmds() {
      return {
        help: 'This list', fetch: 'About this system', 'mkos doctor': 'What needs fixing, and how', 'mkos harden status': 'Firewall and SSH', ls: 'Files here', 'cat packing.txt': 'Read a file', 'wallpaper pins': 'Change the wallpaper', 'layout columns': 'Rearrange the windows', saver: 'Battery saver on or off', lock: 'Lock the screen', clear: 'Clean up',
      };
    }
    cmd(raw, w) {
      const c = raw.trim(), [a, ...r] = c.split(/\s+/), arg = r.join(' ');
      const tb = o => `<table>${Object.entries(o).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v}</td></tr>`).join('')}</table>`;
      if (!c) return '';
      if (/^(help|mkos)$/.test(c)) return tb(this.cmds());
      if (/^(neo|fast)?fetch$/.test(a)) return `<div class="fetch">${mark(4, 'fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"')}${tb({ OS: 'MKOS Linux 2026.12', Desktop: 'MKOS Shell, Hyprland', AI: 'llama.cpp, local, offline', Display: '2880×1620 OLED, 120 Hz', Telemetry: 'none' })}</div>`;
      if (c === 'mkos doctor') return `<span class="g">✓</span> No failed services\n<span class="g">✓</span> Freeze protection on (zram + earlyoom)\n<span class="g">✓</span> Firewall on\n<span class="${this.s.wifi ? 'g">✓</span> Internet reachable' : 'y">!</span> Wi-Fi is off   <span class="d">→ turn it on in Control Center</span>'}`;
      if (c === 'mkos harden status') return 'firewall: <span class="g">on</span>\nssh password login: <span class="g">no</span>';
      if (a === 'ls') return (FS[arg || 'home'] || []).join('  ') || `ls: ${esc(arg)}: not found`;
      if (a === 'cat') return TXT[arg] ? esc(TXT[arg]) : `cat: ${esc(arg)}: not found`;
      if (a === 'echo') return esc(arg);
      if (a === 'date') return new Date().toString().slice(0, 24);
      if (a === 'uname') return 'Linux mkos 7.3.4 x86_64';
      if (a === 'whoami') return 'you';
      if (a === 'wallpaper') { if (!WALLS[arg]) return 'one of: ' + Object.keys(WALLS).join(', '); this.wall(arg, true); return ''; }
      if (a === 'layout') { if (!/^(tiles|master|columns)$/.test(arg)) return 'tiles, master or columns'; this.s.layout = arg; this.place(); return ''; }
      if (a === 'saver') { this.set('saver', !this.s.saver); return ''; }
      if (a === 'lock') { this.after(250, () => this.show('lock')); return ''; }
      if (a === 'clear') { w.el.querySelector('.out').innerHTML = ''; return ''; }
      if (a === 'exit') { this.close(w); return ''; }
      if (a === 'sudo' || a === 'rm') return '<span class="y">Not in here.</span> Install MKOS and it is all yours.';
      if (a === 'ai') { this.show('ai'); this.say(arg || 'hello'); return ''; }
      return `${esc(a)}: command not found   <span class="d">try</span> <span class="a">help</span>`;
    }

    // ── state ────────────────────────────────────────────────────────────
    wall(id, tell) {
      if (!WALLS[id]) return;
      this.s.wall = id;
      const im = this.$(`.os-wall [data-w=${id}]`);
      if (!im.src) im.src = this.img(id, this.el.clientWidth * devicePixelRatio > 900);
      const show = () => { if (this.s.wall === id) this.el.querySelectorAll('.os-wall .on').forEach(x => x !== im && x.classList.remove('on')), im.classList.add('on'); };
      im.complete && im.naturalWidth ? show() : (im.onload = show);
      this.$('.lock').style.backgroundImage = `url("${this.img(id)}")`;
      this.el.querySelectorAll('[data-wall]').forEach(b => b.classList.toggle('on', b.dataset.wall === id));
      this.sync(); this.emit('wall', { id, name: WALLS[id][0], accent: WALLS[id][1], wash: WALLS[id][2], byHand: !!tell });
    }
    set(k, v, silent) {
      this.s[k] = v;
      const say = { wifi: ['wifi', v ? 'Wi-Fi on' : 'Wi-Fi off'], bt: ['bt', v ? 'Bluetooth on' : 'Bluetooth off'], dnd: ['bell', v ? 'Do Not Disturb on' : 'Notifications on'], saver: ['leaf', v ? 'Battery saver on: 60 Hz, still wallpaper' : 'Battery saver off: 120 Hz'], game: ['pad', v ? 'Game mode on' : 'Game mode off'], comfort: ['eye', v ? 'Eye Comfort on' : 'Eye Comfort off'], ai: ['star', v ? 'Assistant on' : 'Assistant off, model unloaded'], perf: ['bolt', v ? 'Performance profile' : 'Balanced profile'] }[k];
      if (k === 'charging') { this.osd(v ? 'bolt' : 'bat', v ? 'Charging' : 'On battery'); this.s.saver = !v; }
      if (k === 'ai' && !v && this.panel === 'ai') this.show(null);
      if (say && !silent) this.osd(...say);
      this.sync(); this.emit('set', { k, v });
    }
    sync() {
      const s = this.s, st = this.el.style, q = x => this.el.querySelectorAll(x);
      st.setProperty('--acc', s.accent || WALLS[s.wall][1]); st.setProperty('--r', s.radius + 'px'); st.setProperty('--mv', .42 * s.motion + 's');
      this.el.classList.toggle('saver', s.saver); this.el.classList.toggle('game', s.game); this.el.classList.toggle('paused', !s.playing || s.saver);
      q('[data-t]').forEach(b => { b.setAttribute(b.classList.contains('tog') ? 'aria-checked' : 'aria-pressed', !!s[b.dataset.t]); });
      q('[data-r]').forEach(i => { const k = i.dataset.r, a = +i.min || 0, z = +(i.max || 100); i.value = s[k]; i.style.setProperty('--v', (s[k] - a) / (z - a) * 100 + '%'); const o = i.nextElementSibling; if (o?.tagName === 'OUTPUT') o.textContent = Math.round(s[k]) + '%'; });
      const sm = q('.cc .big small'); sm[0].textContent = s.wifi ? 'Home' : 'Off'; sm[1].textContent = s.bt ? 'Keyboard' : 'Off';
      this.$('.cc [data-t=ai] span').textContent = s.ai ? 'AI on' : 'AI off'; this.$('.aib').style.display = s.ai ? '' : 'none';
      this.$('.tint.dim').style.opacity = (100 - s.bright) / 100 * .72; this.$('.tint.warm').style.opacity = s.comfort ? .3 : 0;
      this.$('.cc .rb.p').innerHTML = I(s.playing ? 'pause' : 'play');
      q('.batn').forEach(x => { x.textContent = Math.round(s.bat) + '%'; }); this.$('.bats').textContent = s.charging ? 'Charging' : s.saver ? 'Battery saver' : 'On battery';
    }
    tick() {
      const d = new Date(), t = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', hour12: false });
      if (t === this.now) return; this.now = t;
      this.el.querySelectorAll('.tm').forEach(x => { x.textContent = t; }); this.$('.dt').textContent = d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
    }
    osd(ic, t) { const o = this.$('.osd'); o.innerHTML = I(P[ic] ? ic : 'star') + esc(t); o.classList.add('on'); clearTimeout(this.ot); this.ot = setTimeout(() => o.classList.remove('on'), 1900); }

    // ── panels ───────────────────────────────────────────────────────────
    show(p, d = {}) {
      if (p && p === this.panel && !d.keep) p = null;
      const was = this.panel; this.panel = p;
      const on = (q, v) => { const e = this.$(q); e.classList.toggle('on', v); if (e.classList.contains('panel') || q === '.ov') e.inert = !v; };
      on('.lau', p === 'launcher'); on('.cc', p === 'cc'); on('.ai', p === 'ai'); on('.wid', p === 'widgets'); on('.ov', p === 'overview'); on('.lock', p === 'lock');
      if (p === 'launcher') { const i = this.$('.lau input'); i.value = d.q || ''; this.find(); if (this.byHand) i.focus({ preventScroll: true }); }
      if (p === 'widgets') this.widgets(); if (p === 'overview') this.overview();
      if (p === 'ai') { if (!this.$('.ai .log').children.length) this.$('.ai .log').innerHTML = '<p class="it">Ask something, or give me a task. Try “find the museum opening hours and save them”.</p>'; if (this.byHand) this.$('.ai input').focus({ preventScroll: true }); }
      if (was !== p) this.emit('panel', p);
    }
    find() {
      const q = this.$('.lau input').value.trim(), l = q.toLowerCase(), r = [];
      const add = (i, t, d, f) => r.push({ i, t, d, f });
      if (q.startsWith('>')) add('term', `Run: ${q.slice(1).trim()}`, 'In a terminal', () => { const w = this.open('term'); if (q.slice(1).trim()) w.run(q.slice(1).trim()); });
      else if (q.startsWith('?')) add('star', `Ask: ${q.slice(1).trim()}`, 'The local assistant', () => { this.show('ai', { keep: 1 }); this.say(q.slice(1).trim() || 'hello'); });
      else {
        for (const [k, [t, i]] of Object.entries(APPS)) if (t.toLowerCase().includes(l)) add(i, t, 'App', () => this.open(k));
        if (l) {
          for (const p of ['Wallpaper', 'Appearance', 'Windows', 'Power', 'Display', 'Shortcuts']) if (p.toLowerCase().includes(l)) add('gear', p, 'Settings', () => this.open('settings', { page: p }));
          for (const [k, [t]] of Object.entries(WALLS)) if (t.toLowerCase().includes(l)) add('image', t, 'Set as wallpaper', () => this.wall(k, true));
          for (const [t, f] of [['Lock screen', () => this.show('lock')], ['Overview', () => this.show('overview')], ['Widgets', () => this.show('widgets')], ['Control Center', () => this.show('cc')], ['Game mode', () => this.set('game', !this.s.game)], ['Battery saver', () => this.set('saver', !this.s.saver)]]) if (t.toLowerCase().includes(l)) add('bolt', t, 'Action', f);
          for (const d in FS) for (const f of FS[d]) if (f.toLowerCase().includes(l) && !/jpg$/.test(f)) add(FS[f] ? 'folder' : 'file', f, d === 'home' ? 'Home' : d, () => FS[f] ? this.open('files', { dir: f }) : this.file(f));
        }
        if (!r.length) { add('term', `Run: ${q}`, 'In a terminal', () => this.open('term').run(q)); add('star', `Ask: ${q}`, 'The local assistant', () => { this.show('ai', { keep: 1 }); this.say(q); }); }
      }
      this.res = r.slice(0, 5); this.sel = 0;
      this.$('.lau ul').innerHTML = this.res.map((x, i) => `<li class="${i ? '' : 'on'}"><button data-n="${i}" tabindex="-1">${I(x.i)}<span><b>${esc(x.t)}</b><small>${esc(x.d)}</small></span><em>↵</em></button></li>`).join('');
    }
    pick(i) { const x = this.res[i]; if (!x) return; this.show(null); x.f(); }
    widgets() {
      const d = new Date(), y = d.getFullYear(), m = d.getMonth(), f = new Date(y, m, 1).getDay(), n = new Date(y, m + 1, 0).getDate(), left = Math.round((new Date(y, 11, 31) - new Date(y, m, d.getDate())) / 864e5);
      let c = '<tr>' + 'SMTWTFS'.split('').map(x => `<th>${x}</th>`).join('') + '</tr><tr>' + '<td></td>'.repeat(f);
      for (let i = 1; i <= n; i++) c += `<td class="${i === d.getDate() ? 'td' : ''}">${i}</td>` + ((i + f) % 7 ? '' : '</tr><tr>');
      const bar = (t, v, c, l) => `<p><span>${t}</span><i style="--v:${v}%;--c:var(--${c})"></i><span>${l}</span></p>`;
      this.$('.wid').innerHTML = `<div class="w2 clock"><span class="n">${this.now}</span><small>${d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</small></div><div class="w2"><div class="cal"><div><div class="n">${d.getDate()}</div><b>${d.toLocaleDateString('en-GB', { month: 'long' })}</b><br><small>${left} days left this year</small></div><table>${c}</tr></table></div></div>
        <div><h5>Battery</h5><span class="n">${Math.round(this.s.bat)}%</span><small>${this.s.charging ? 'charging' : 'on battery'}</small></div><div><h5>System</h5><div class="bars">${bar('CPU', 7, 'blue', '7%')}${bar('RAM', 41, 'green', '6.2G')}${bar('GPU', 4, 'purple', '4%')}${bar('Temp', 46, 'yellow', '52°')}</div></div><div><h5>Storage</h5><span class="n">49%</span><small>117 GB free</small></div><div><h5>Weather</h5><span class="n">16°C</span><small>Clear</small></div>
        <div class="w2"><h5>Playing</h5><div class="media"><img alt="" src="${this.img('city')}"><div><b>Night Drive</b><small>Sample track</small></div><button class="rb p" data-do="play" aria-label="Play or pause">${I(this.s.playing ? 'pause' : 'play')}</button></div></div><div><h5>Network</h5><span class="n" style="font-size:24px">${this.s.wifi ? 'Home' : 'Off'}</span><small>${this.s.wifi ? '↓ 651 KB/s' : 'Wi-Fi is off'}</small></div><div><h5>Notes</h5><small style="color:var(--t2);white-space:pre-line">${esc(TXT['packing.txt'].split('\n').slice(0, 3).join('\n'))}</small></div>`;
    }
    overview() {
      this.$('.ov').innerHTML = [1, 2, 3].map(n => `<button data-ws="${n}" class="${n === this.s.ws ? 'on' : ''}" aria-label="Workspace ${n}" style="background-image:url('${this.img(this.s.wall)}')"><span class="no">${n}</span></button>`).join('');
      const bs = this.$('.ov').querySelectorAll('button');
      for (const w of this.wins) {
        if (w.min) continue;
        const r = w.r, m = document.createElement('span'); m.className = 'mini'; m.style.cssText = `left:${r.x / this.W * 100}%;top:${r.y / this.H * 100}%;width:${r.w / this.W * 100}%;height:${r.h / this.H * 100}%`;
        const c = w.el.querySelector('.win-b').cloneNode(true); c.querySelectorAll('input').forEach(x => x.replaceWith(document.createElement('i'))); c.querySelectorAll('button').forEach(x => { const s = document.createElement('div'); s.className = x.className; s.innerHTML = x.innerHTML; x.replaceWith(s); });
        const bw = bs[0].clientWidth || 400, z = bw / this.W; c.style.cssText = `width:${r.w}px;height:${r.h}px;overflow:hidden;transform:scale(${z})`;
        m.append(c); bs[w.ws - 1].append(m);
      }
    }

    // ── assistant: a script that shows how the real one works ────────────
    say(t) {
      const log = this.$('.ai .log'), add = h => { log.insertAdjacentHTML('beforeend', h); log.scrollTop = 1e6; return log.lastElementChild; }, l = t.toLowerCase();
      this.quiet(); add(`<p class="me">${esc(t)}</p>`);
      const it = (h, ms = 500) => this.after(ms, () => add(`<p class="it">${h}</p>`));
      if (/museum|opening|task/.test(l)) return this.task(add, l);
      let m;
      if ((m = Object.keys(WALLS).find(k => l.includes(k)))) { this.wall(m, true); return it(`Done. The wallpaper is ${WALLS[m][0]}.`); }
      for (const [re, k, on] of [[/wi-?fi/, 'wifi'], [/bluetooth/, 'bt'], [/saver|battery/, 'saver', 1], [/game/, 'game', 1], [/comfort|warm|night/, 'comfort', 1], [/disturb|quiet/, 'dnd', 1]]) if (re.test(l) && /turn|on|off|switch|enable|disable|mode/.test(l)) { const v = !/\b(off|disable)\b/.test(l); this.set(k, v); return it(`Done, that's ${v ? 'on' : 'off'}.`); }
      if ((m = l.match(/(volume|brightness)\D*(\d+)/))) { this.set(m[1] === 'volume' ? 'vol' : 'bright', clamp(+m[2], m[1] === 'volume' ? 0 : 10, 100)); return it(`${m[1] === 'volume' ? 'Volume' : 'Brightness'} is at ${clamp(+m[2], 0, 100)}%.`); }
      if ((m = Object.entries(APPS).find(([k, v]) => /open|start|launch/.test(l) && (l.includes(v[0].toLowerCase()) || l.includes(k))))) { this.open(m[0]); return it(`${m[1][0]} is open.`); }
      if (/audit|check my|healthy|slow|pc ok/.test(l)) return it('<b>All good: 10 checks passed.</b>\nServices, disk, memory, network, power and security are fine. These come from real readings on a real MKOS PC; in here they are only an example.', 700);
      if (/lock/.test(l)) { this.after(500, () => this.show('lock')); return it('Locking.'); }
      it('In here I follow a small script, so I know only a few things: wallpapers, volume, Wi-Fi, battery saver, opening apps, and one full task. On your own PC a real model answers, offline.', 600);
    }
    task(add, l) {
      const plan = add('<div class="plan"><p>Open the museum\'s page</p><p>Read the opening hours</p><p>Save them to Documents</p></div>'), ps = plan.querySelectorAll('p'), st = (i, c) => { ps[i].className = c; };
      const keep = () => { const lg = this.$('.ai .log'); lg.scrollTop = 1e6; };
      this.after(350, () => { st(0, 'now'); });
      this.after(1100, () => { this.open('web', { site: 1 }); });
      this.after(2100, () => { st(0, 'ok'); st(1, 'now'); });
      this.after(2700, () => { this.wins.find(w => w.app === 'web')?.el.querySelectorAll('tr.h').forEach(r => r.classList.add('hit')); });
      this.after(3700, () => { st(1, 'ok'); st(2, 'now'); TXT['museum.txt'] = 'City Museum\n\nTuesday to Sunday  10:30 – 17:45\nMonday  closed'; if (!FS.Documents.includes('museum.txt')) FS.Documents.push('museum.txt'); });
      this.after(4500, () => { st(2, 'ok'); this.open('notes', { file: 'museum.txt' }); });
      this.after(5200, () => {
        add('<p class="it">The museum opens at 10:30 and closes at 17:45, and it is closed on Mondays. I saved that as Documents/museum.txt.</p>');
        const a = add('<div class="ask"><b>Send it to Asha too?</b><br>Anything others will see waits for your OK.<div><button class="y">Send</button><button>Don\'t</button></div></div>'); keep(); this.emit('ask');
        a.querySelectorAll('button').forEach((b, i) => { b.onclick = () => { a.remove(); add(`<p class="it">${i ? 'Not sent.' : 'On a real MKOS PC it would now press Send. This one has nowhere to send it.'}</p>`); }; });
      });
    }

    // ── known states, for pages that drive the desktop ───────────────────
    reset(list = [], o = {}) {
      this.quiet(); this.byHand = false; this.$('.snapbox').classList.remove('on');
      const want = list.map(x => (typeof x === 'string' ? { app: x } : x)), keep = [];
      Object.assign(this.s, { layout: 'tiles', saver: false, game: false, comfort: false, dnd: false, charging: true, bright: 91, wifi: true, bt: true, ai: true, playing: true }, o.set);
      const ws = o.ws || 1;
      for (const x of want) {
        let w = this.wins.find(v => v.app === x.app && !keep.includes(v));
        if (!w) { this.s.ws = x.ws || 1; w = this.open(x.app, { ...x.d, ws: x.ws || 1, twin: 1 }); } else if (JSON.stringify(w.d0) !== JSON.stringify(x.d)) { w.d = { ...x.d }; this.fill(w); }
        w.d0 = x.d; Object.assign(w, { ws: x.ws || 1, snap: x.snap || null, float: null, min: false }); keep.push(w);
      }
      this.wins.filter(w => !keep.includes(w)).forEach(w => this.close(w));
      this.wins = keep; this.s.ws = ws; this.focus(keep.filter(w => w.ws === ws).pop()); this.place(); this.sync();
      this.show(o.panel || null, { keep: 1, q: o.q });
    }
    scene(n) {
      if (this.at === n) return; this.at = n;
      const T = { app: 'term', d: { run: 'fetch' } }, F = { app: 'files', d: { dir: 'Pictures' } }, N = { app: 'notes', d: { file: 'spiti-valley.txt' } }, V = 'player', two = [T, F];
      const S = {
        clean: () => this.reset([]), home: () => this.reset([T, F, { ...N }]),
        launcher: () => { this.reset(two, { panel: 'launcher' }); const w = 'wall'; [...w].forEach((_, i) => this.after(350 + i * 130, () => { const f = this.$('.lau input'); f.value = w.slice(0, i + 1); this.find(); })); },
        tiles: () => { this.reset([T]); this.after(420, () => this.open('files', { dir: 'Pictures' })); this.after(900, () => this.open('notes', { file: 'spiti-valley.txt' })); this.after(1800, () => { this.s.layout = 'master'; this.place(); }); this.after(2900, () => { this.s.layout = 'columns'; this.place(); }); this.after(4000, () => { this.s.layout = 'tiles'; this.place(); }); },
        snap: () => { this.reset([T, F, N]); const g = (a, z) => { a.forEach((x, i) => { if (this.wins[i]) this.wins[i].snap = z[i]; }); this.place(); }; this.after(400, () => g([0, 1, 2], ['t1', 't2', 't3'])); },
        overview: () => { this.reset([T, F, { app: V, ws: 2 }, { app: 'monitor', ws: 2 }, { app: 'settings', ws: 3, d: { page: 'Shortcuts' } }]); this.after(350, () => { this.show('overview', { keep: 1 }); }); },
        cc: () => this.reset(two, { panel: 'cc' }), widgets: () => this.reset([], { panel: 'widgets' }), wallpaper: () => this.reset([{ app: 'settings', d: { page: 'Wallpaper' }, snap: null }]), appearance: () => this.reset([T, { app: 'settings', d: { page: 'Appearance' } }]),
        saver: () => this.reset([{ app: 'settings', d: { page: 'Power' } }], { set: { charging: false, saver: true } }), game: () => { this.reset([V], { set: {} }); this.after(500, () => { this.set('game', true); if (this.wins[0]) this.wins[0].snap = 'max'; this.place(); }); },
        shortcuts: () => this.reset([{ app: 'settings', d: { page: 'Shortcuts' } }]), display: () => this.reset([{ app: 'settings', d: { page: 'Display' } }]), windows: () => this.reset([T, N, { app: 'settings', d: { page: 'Windows' } }]),
        freeze: () => { this.reset([{ app: 'monitor', d: { hot: 1 } }]); this.after(2400, () => { const w = this.wins[0]; if (w?.pr?.some(p => p[3])) { w.el.querySelector('.hot button')?.click(); this.osd('bolt', 'stuck-tab was using all memory, so it was stopped'); } }); },
        doctor: () => { this.reset([{ app: 'term', d: {} }]); this.after(400, () => this.wins[0]?.type?.('mkos doctor')); }, harden: () => { this.reset([{ app: 'term', d: { a: 1 } }]); this.after(400, () => this.wins[0]?.type?.('mkos harden status')); },
        task: () => { this.reset([], { panel: 'ai' }); this.$('.ai .log').innerHTML = ''; this.after(500, () => this.say('find the museum opening hours and save them')); },
        lock: () => this.reset(two, { panel: 'lock' }), boot: () => { this.reset([]); this.boot(); }, comfort: () => { this.reset([F], { panel: 'cc' }); this.after(600, () => this.set('comfort', true)); },
        music: () => this.reset([V], { panel: 'cc' }),
        voice: () => { this.reset([{ app: 'notes', d: { file: 'ideas.md' } }]); this.after(500, () => { this.osd('mic', 'Listening'); const d = this.$('.doc'), t = '\n\nMeet Asha at six, and bring the blue folder.'; [...t].forEach((c, i) => this.after(500 + i * 42, () => { if (d) d.textContent += i ? c : '\n'; })); this.after(700 + t.length * 42, () => this.osd('mic', 'Typed on this PC, nothing uploaded')); }); },
        ocr: () => { this.reset([{ app: 'web', d: { site: 1 } }]); this.after(900, () => { const t = this.$('.museum table'), b = this.$('.snapbox'); if (!t) return; const v = this.view.getBoundingClientRect(), r = t.getBoundingClientRect(), k = v.width / this.W || 1; Object.assign(b.style, { left: (r.left - v.left) / k - 8 + 'px', top: (r.top - v.top) / k - 6 + 'px', width: r.width / k + 16 + 'px', height: r.height / k + 12 + 'px' }); b.classList.add('on'); this.after(1500, () => { b.classList.remove('on'); this.osd('file', 'Copied: Tuesday to Sunday, 10:30 – 17:45'); }); }); },
        ask: () => { this.reset([], { panel: 'ai' }); this.$('.ai .log').innerHTML = ''; this.after(500, () => this.say('is my pc healthy?')); }, files: () => this.reset([{ app: 'files', d: { dir: 'home' } }]),
      };
      (S[n] || S.home)();
    }
    boot(done) { const b = this.$('.boot'); b.classList.remove('on'); void b.offsetWidth; b.classList.add('on'); setTimeout(() => { b.classList.remove('on'); done?.(); }, RM ? 200 : 1900); }

    // ── hands ────────────────────────────────────────────────────────────
    bind() {
      const e = this.el, pt = ev => { const r = this.view.getBoundingClientRect(); return [(ev.clientX - r.left) / r.width * this.W, (ev.clientY - r.top) / r.height * this.H]; };
      this.show(null);
      e.addEventListener('pointerdown', ev => {
        this.byHand = true; if (!ev.target.closest('.ai')) this.quiet(); this.emit('hand');
        const w = this.wins.find(x => x.el.contains(ev.target)); if (w && w !== this.act) { this.focus(w); if (this.narrow) this.place(); }
        const h = ev.target.closest('.win-h'); if (!w || !h || ev.target.closest('button') || this.narrow || ev.button) return;
        const [sx, sy] = pt(ev), o = { ...w.r }; let mv = false; h.setPointerCapture(ev.pointerId);
        const move = m => {
          const [x, y] = pt(m); if (!mv && Math.hypot(x - sx, y - sy) < 6) return;
          if (!mv) { mv = true; w.el.classList.add('drag'); w.el.style.zIndex = 19; const nw = Math.min(o.w, this.W * .46), nh = Math.min(o.h, this.H * .6); o.x = sx - (sx - o.x) * nw / o.w; o.w = nw; o.h = nh; w.snap = null; w.float = { ...o }; this.place(); }
          w.float = { ...o, x: o.x + x - sx, y: Math.max(38, o.y + y - sy) }; w.r = w.float; w.el.style.left = w.float.x + 'px'; w.el.style.top = w.float.y + 'px';
        };
        const up = () => { h.removeEventListener('pointermove', move); w.el.classList.remove('drag'); if (mv) this.place(); };
        h.addEventListener('pointermove', move); h.addEventListener('pointerup', up, { once: true }); h.addEventListener('pointercancel', up, { once: true });
      });
      e.addEventListener('dblclick', ev => { const h = ev.target.closest('.win-h'), w = this.wins.find(x => x.el.contains(ev.target)); if (h && w && !ev.target.closest('button')) { w.float = null; w.snap = w.snap === 'max' ? null : 'max'; this.focus(w); this.place(); } });
      e.addEventListener('click', ev => {
        const b = ev.target.closest('button'), d = b?.dataset || {};
        if (!b) { if (this.panel && this.panel !== 'lock' && !ev.target.closest('.panel')) this.show(null); return; }
        this.byHand = true;
        if (d.ws) { this.show(null); this.go(+d.ws); } else if (d.app) { this.show(null); this.open(d.app); } else if (d.n) this.pick(+d.n);
        else if (d.t) this.set(d.t, !this.s[d.t]); else if (d.w) { const w = this.act; if (!w) return; if (d.w === 'x') this.close(w); else if (d.w === 'min') { w.min = true; this.focus(this.wins.filter(x => x.ws === this.s.ws && !x.min).pop()); this.place(); } else { w.float = null; w.snap = w.snap === 'max' ? null : 'max'; this.focus(w); this.place(); } }
        else if (d.do) ({ play: () => { this.s.playing = !this.s.playing; this.sync(); if (this.panel === 'widgets') this.widgets(); }, none: () => this.show(null), unlock: () => this.show(null), settings: () => { this.show(null); this.open('settings'); }, restore: () => { this.wins.forEach(w => { w.min = false; }); this.focus(this.wins.filter(w => w.ws === this.s.ws).pop()); this.place(); } }[d.do] || (() => this.show(d.do)))();
      });
      e.addEventListener('input', ev => { const r = ev.target.dataset.r; if (r) { this.s[r] = +ev.target.value; if (r === 'bright') this.s.bright = Math.max(10, this.s.bright); this.sync(); } else if (ev.target.closest('.lau')) this.find(); });
      this.$('.ai form').addEventListener('submit', ev => { ev.preventDefault(); const i = this.$('.ai input'); if (i.value.trim()) this.say(i.value.trim()); i.value = ''; });
      this.$('.lau').addEventListener('keydown', ev => { const d = { ArrowDown: 1, ArrowUp: -1 }[ev.key]; if (d && this.res.length) { ev.preventDefault(); this.sel = (this.sel + d + this.res.length) % this.res.length; this.el.querySelectorAll('.lau li').forEach((l, i) => l.classList.toggle('on', i === this.sel)); } if (ev.key === 'Enter') { ev.preventDefault(); this.pick(this.sel); } });
      e.addEventListener('keydown', ev => { if (ev.key === 'Escape' && this.panel) { ev.stopPropagation(); this.show(null); } });
      if (this.o.dock === false) { this.$('.dock-edge').addEventListener('pointerenter', () => this.$('.dock').classList.add('on')); this.$('.dock').addEventListener('pointerleave', () => this.$('.dock').classList.remove('on')); }
    }
  }
  Object.assign(MKOS, { WALLS, APPS, KEYS, icon: I, mark });
  window.MKOS = MKOS;
})();
