/* The page around the desktop: one camera that scrolls through it, and the sections after. */
(() => {
  const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)], root = document.documentElement;
  const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };
  const calm = store.get('calm') ? store.get('calm') === '1' : matchMedia('(prefers-reduced-motion: reduce)').matches, small = innerWidth <= 860;
  root.classList.toggle('calm-on', calm);
  const cb = $('.calm'); cb.setAttribute('aria-pressed', calm); cb.onclick = () => { store.set('calm', calm ? '0' : '1'); location.reload(); };

  // ── the desktop in the hero ──
  const os = window.os = new MKOS($('#os-main'), { dock: false, design: small ? 820 : 1440 }), all = [os];
  os.el.classList.add('nobar'); os.reset([]); os.at = 'clean';
  const paint = id => {
    const [, acc, wash] = MKOS.WALLS[id];
    root.style.setProperty('--acc', acc); root.style.setProperty('--wash', wash); $('meta[name=theme-color]').content = wash;
    $$('.wbg:first-child').forEach(i => { const o = i.nextElementSibling; o.style.backgroundImage = i.style.backgroundImage; o.style.opacity = 1; i.style.backgroundImage = `url(assets/walls/${id}.webp)`; requestAnimationFrame(() => requestAnimationFrame(() => { o.style.opacity = 0; })); });
    $$('[data-pick]').forEach(b => { b.classList.toggle('on', b.dataset.pick === id); b.setAttribute('aria-pressed', b.dataset.pick === id); });
    all.forEach(o => { if (o.s.wall !== id) o.wall(id); });
  };
  const pick = (id, k) => `<button type="button" data-pick="${id}" aria-label="${MKOS.WALLS[id][0]} wallpaper" ${k ? `style="background-image:url(assets/walls/${id}-s.webp)"` : ''}>${k ? '' : `<img src="assets/walls/${id}-s.webp" alt="" width="480" height="270" loading="lazy"><span>${MKOS.WALLS[id][0]}</span>`}</button>`;
  const ids = Object.keys(MKOS.WALLS).slice(0, 10), every = MKOS.ORDER || ids;
  $('.dots').innerHTML = (small ? ids.slice(0, 7) : ids).map(i => pick(i, 1)).join('');
  $('.plane').innerHTML = every.map(i => pick(i)).join('');
  document.addEventListener('click', e => { const b = e.target.closest('[data-pick]'); if (b) paint(b.dataset.pick); });
  os.addEventListener('wall', e => paint(e.detail.id)); paint('terraces');

  // more desktops, only when they come near
  const near = (el, f) => new IntersectionObserver((es, o) => { if (es[0].isIntersecting) { o.disconnect(); f(); } }, { rootMargin: '700px' }).observe(el);
  const seen = (el, f, m = '-30% 0px') => new IntersectionObserver(es => es.forEach(e => f(e.isIntersecting)), { rootMargin: m }).observe(el);
  const add = (q, start) => near($(q), () => { const o = new MKOS($(q), { dock: q === '#os-try', design: small ? 820 : q === '#os-ai' ? 1180 : 1440 }); o.wall(os.s.wall); o.addEventListener('wall', e => e.detail.byHand && paint(e.detail.id)); all.push(o); start(o); });
  add('#os-ai', o => { o.reset([], { panel: 'ai' }); let ran; seen(o.el, v => { if (v && !ran) { ran = 1; o.at = 0; o.scene('task'); } }); });
  add('#os-try', o => { o.scene('home'); window.osTry = o; });
  $$('.battery video').forEach(v => { if (!calm) seen(v, on => { v.dataset.on = on ? 1 : ''; on && !v.dataset.off ? v.play().catch(() => {}) : v.pause(); }, '100px'); });

  // ── the touchpad: this page's brightness, warmth and song hang on it ──
  let wake = () => {};
  {
    const v = { vol: 60, bright: 100, song: 0, playing: false, mute: false, mic: false, eye: false, dnd: false }, dim = document.body.appendChild(document.createElement('div')), warm = document.body.appendChild(document.createElement('div')), tune = window.Tune && new Tune();
    dim.className = 'pg-dim'; warm.className = 'pg-warm'; let seek = 0, demo = [];
    const loud = () => tune?.volume(v.mute ? 0 : v.vol), show = () => { dim.style.opacity = (100 - v.bright) * .0072; warm.style.opacity = v.eye ? .42 : 0; };
    const said = (k, x) => {
      if (x !== undefined) { v[k] = x; if (k === 'vol') { v.mute = false; loud(); } if (k === 'song' && tune) { clearTimeout(seek); seek = setTimeout(() => tune.seek(x / 100 * tune.long), 160); } return show(); }
      ({ play: () => { v.playing = !v.playing; loud(); tune?.[v.playing ? 'play' : 'pause'](); }, prev: () => { v.song = 0; tune?.seek(0); }, next: () => { v.song = 0; tune?.seek(0); }, mute: () => { v.mute = !v.mute; loud(); }, mic: () => { v.mic = !v.mic; }, eye: () => { v.eye = !v.eye; }, dnd: () => { v.dnd = !v.dnd; },
        done: () => { v.bright = 100; v.eye = false; v.playing = false; tune?.pause(); } })[k](); show();
    };
    const stop = () => { demo.forEach(clearTimeout); demo = []; pad.up('demo', true); };
    const pad = new MKOS.Pad($('#tpad'), () => v, said, { art: 'assets/walls/city-s.webp', by: 'Played by this page', long: tune?.long, hand: stop });
    $('.keys2').innerHTML = '<i class="f"></i>'.repeat(10) + '<i class="f x"></i>'.repeat(4) + ('<i></i>'.repeat(10) + '<i class="x"></i>'.repeat(4)).repeat(3) + '<i class="w3"></i><i></i><i class="w3"></i><i class="sp"></i><i class="w3 x"></i><i class="w3 x"></i><i class="x"></i><i></i>';
    setInterval(() => { if (v.playing && tune && pad.held !== 'song' && !document.hidden) { v.song = tune.now / tune.long * 100; pad.sync(); } }, 500);
    // the first time it comes by, a finger shows what it does
    let shown = calm; wake = () => { if (shown) return; shown = true; const at = (ms, f) => demo.push(setTimeout(f, ms)); pad.glide(at, 500, 1100, [.915, .24], [.915, .74]); pad.glide(at, 1750, 1000, [.915, .74], [.915, .24]); };
    seen($('.tp'), on => { if (on) wake(); else { stop(); if (v.bright < 100 && !v.playing) { v.bright = 100; show(); pad.sync(); } } }, '-20% 0px');
  }

  // ── what could it run: mkos-models worked the table out beforehand ──
  near($('#fit'), async () => {
    const d = await (await fetch('js/models.json')).json(), s = { vram: 6, ram: 16 }, list = $('.jobs'), was = [];
    const seg = (k, t, o) => `<fieldset><legend>${t}</legend><div class="seg">${o.map(([v, n]) => `<label><input type="radio" name="${k}" value="${v}" ${s[k] === v ? 'checked' : ''}><span>${n}</span></label>`).join('')}</div></fieldset>`;
    $('.knobs').innerHTML = seg('vram', 'Graphics memory', [[0, 'None'], ...[4, 6, 8, 12, 16, 24].map(v => [v, v + ' GB'])]) + seg('ram', 'Memory', [8, 16, 32, 64].map(v => [v, v + ' GB']));
    const LV = { fast: 'fast', well: 'runs on the card', shared: 'shares the work with normal memory', cpu: 'on the processor, slower', heavy: 'needs a stronger card', new: 'should run, not tried by us yet' };
    const draw = () => {
      const pc = d.pcs[`${s.vram}-${s.ram}`], name = (id, ed) => { const m = d.models[id]; return ed && m[2] ? [m[2], m[3]] : [m[0], m[1]]; };
      const rows = [...pc.jobs.map(([id, l]) => [0, 1].map(ed => [...name(id, ed), l])), ...pc.make.map(([std, alt, l]) => [0, 1].map(ed => { const [n, gb, two] = d.makers[ed ? alt : std], v = ed && alt !== std ? 'fast' : l; return [ed ? n + (two ? ' Uncensored' : ', no filter') : n, gb, v === 'fast' ? 'well' : v]; }))];
      if (!list.children.length) list.innerHTML = rows.map((r, i) => `<li><h3>${d.jobs[i][0]}</h3>${['Standard', 'Uncensored'].map(t => `<div><span class="ed">${t}</span><b></b><span class="sz"></span></div>`).join('')}<span class="lv"></span></li>`).join('');
      rows.forEach((r, i) => { const li = list.children[i], k = r.join(); if (was[i] === k) return; li.classList.remove('ch'); if (was[i]) { void li.offsetWidth; li.classList.add('ch'); } was[i] = k; li.dataset.l = r[0][2]; r.forEach((m, j) => { li.querySelectorAll('b')[j].textContent = m[0].replace(/ (Uncensored|Abliterated)$/, ''); li.querySelectorAll('.sz')[j].textContent = `${m[1].toFixed(1)} GB`; }); li.querySelector('.lv').textContent = LV[r[0][2]]; });
      const b = pc.big, m = b && name(b[0], 0); $('.huge').innerHTML = b ? `The biggest it can still carry is <b>${m[0]}</b>, ${m[1].toFixed(1)} GB${b[1] === 'shared' ? ', shared between the card and normal memory.'.replace('the card and', s.vram ? 'the card and' : 'the processor and') : '.'}` : 'With 8 GB of memory and no graphics card the assistant is slow. Everything else in MKOS runs well, and you can leave it out.';
    };
    $('.knobs').addEventListener('change', e => { s[e.target.name] = +e.target.value; draw(); }); draw(); window.ScrollTrigger?.refresh();
  });

  // ── a sentence, and what MKOS makes of it: on wide screens the picture stands still and changes ──
  { const v = $('.wkv'), li = $$('.wk li'); if (!small && !calm) { li.forEach((l, i) => { const im = l.querySelector('img'); if (!i) im.classList.add('on'); v.append(im); }); const im = [...v.querySelectorAll('img')]; $('.week').classList.add('step'); const pickDay = k => { li.forEach((l, i) => l.classList.toggle('on', i === k)); im.forEach((x, i) => x.classList.toggle('on', i === k)); }; li.forEach((l, i) => seen(l, on => on && pickDay(i), '-48% 0px')); } }

  // ── this page's own requests ──
  const count = () => {
    const r = [{ name: location.href, transferSize: 0 }, ...performance.getEntriesByType('resource')].filter(x => /^http/.test(x.name)), out = r.filter(x => new URL(x.name).origin !== location.origin);
    $('#rq').textContent = r.length; $('#rx').textContent = out.length;
    $('.reqs').innerHTML = r.slice(-14).reverse().map(x => { const u = new URL(x.name); return `<li><span>${u.pathname.replace(/^.*\/(?=[^/]+\/[^/]*$)/, '')}</span><span>${u.origin === location.origin ? 'this site' : u.host}</span></li>`; }).join('');
  };
  seen($('.proof'), v => v && count(), '0px');

  // ── the bar: sections are workspaces ──
  const links = $$('.spaces a'), secs = links.map(a => $(a.hash));
  let lenis = null;
  const where = () => { const y = innerHeight * .45; let k = 0; secs.forEach((s, i) => { if (s.getBoundingClientRect().top <= y) k = i; }); if (where.k !== k) { where.k = k; links.forEach((a, i) => { a.classList.toggle('on', i === k); i === k ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current'); }); $('.where').textContent = links[k].dataset.t; } };
  addEventListener('scroll', where, { passive: true }); where();
  document.addEventListener('click', e => { const a = e.target.closest('a[href^="#"]'); if (!a || !lenis) return; const t = $(a.hash); if (!t) return; e.preventDefault(); history.replaceState(null, '', a.hash); const far = Math.abs(t.getBoundingClientRect().top) > innerHeight * 6; lenis.scrollTo(t, { duration: far ? 1.7 : 1.1, force: true }); });

  $('.copy').onclick = async e => { try { await navigator.clipboard.writeText($('.needs code').textContent); e.target.textContent = 'Copied'; } catch { e.target.textContent = 'Select and copy'; } setTimeout(() => { e.target.textContent = 'Copy'; }, 1600); };

  if (calm || !window.gsap) { root.classList.add('calm-on'); $$('.reads div').forEach(d => d.classList.add('off')); $('.hz b').textContent = 60; $$('.made2 video').forEach(v => { v.controls = true; }); return; }

  // ── motion ──
  gsap.registerPlugin(ScrollTrigger);
  lenis = new Lenis({ lerp: .11, anchors: false, prevent: n => !!n.closest?.('.win-b,.ai .log,.set main') && n.closest('.frame') });
  lenis.on('scroll', ScrollTrigger.update); gsap.ticker.add(t => lenis.raf(t * 1000)); gsap.ticker.lagSmoothing(0);

  // boot, once a visit; a page opened further down starts there
  const top = scrollY < 40 && !location.hash;
  if (top && !sessionStorage.getItem('b')) { try { sessionStorage.setItem('b', 1); } catch { /* fine */ } os.boot(); gsap.from('.hero h1 span', { yPercent: 60, opacity: 0, duration: 1.3, stagger: .13, ease: 'expo.out', delay: 1.75 }); gsap.from('.hero > :not(h1)', { y: 26, opacity: 0, duration: 1, stagger: .08, ease: 'power3.out', delay: 2.15 }); gsap.from('.bar', { yPercent: -160, duration: 1, ease: 'expo.out', delay: 1.6 }); }

  // the camera. Each stop: where the screen stands (scale, x, y in % of the window, tilt) and what it looks at (zoom, focus)
  const caps = $$('.caps li'), n = caps.length;
  const wide = [{ s: .66, x: 13.6, ry: -9, z: 1.42, fx: .5, fy: .2 }, { s: .66, x: 13.6, ry: -6, z: 1, fx: .5, fy: .5 }, { s: .7, x: 14, ry: 0, rx: 9, z: 1, fx: .5, fy: .5 }, { s: .66, x: 13.6, ry: -10, z: 1.75, fx: 1, fy: 0 }, { s: .66, x: 13.6, ry: -4, z: 1.12, fx: .5, fy: .5 }];
  const tall = wide.map((w, i) => ({ s: .65, x: 0, y: -11, ry: 0, z: 1, fx: .5, fy: .5, rx: i === 2 ? 8 : 0 })), stops = small ? tall : wide;
  const scr = $('.screen'), cam = $('.cam');
  gsap.set(scr, { transformPerspective: 1800 });
  const foc = o => ({ scale: o.z, xPercent: -(o.z - 1) * o.fx * 100, yPercent: -(o.z - 1) * o.fy * 100 });
  const tl = gsap.timeline({ defaults: { ease: 'power2.inOut' } });
  tl.to('.hero', { opacity: 0, y: -50, duration: .5, ease: 'power1.in' }, 0).set('.hero', { visibility: 'hidden' }, .5);
  stops.forEach((o, i) => {
    const t = i + .08;
    tl.to(scr, { scale: o.s, xPercent: o.x, yPercent: o.y || 0, rotationY: o.ry, rotationX: o.rx || 0, borderRadius: 30, duration: .62 }, t).to(cam, { ...foc(o), duration: .62 }, t);
    tl.fromTo(caps[i], { opacity: 0, y: 46 }, { opacity: 1, y: 0, duration: .26, ease: 'power2.out' }, t + .36);
    if (i < n - 1) tl.to(caps[i], { opacity: 0, y: -46, duration: .2, ease: 'power2.in' }, i + .98);
  });
  tl.to({}, { duration: .35 });
  let step = -1;
  const at = p => { const t = p * tl.duration(), k = t < .3 ? -1 : Math.min(n - 1, Math.floor(t - .3)); if (k !== step) { step = k; os.scene(k < 0 ? 'clean' : caps[k].dataset.scene); os.el.classList.toggle('nobar', k < 0); caps.forEach((c, i) => { c.inert = i !== k; }); $('.hero').inert = k >= 0; } };
  ScrollTrigger.create({ trigger: '.stage', start: 'top top', end: 'bottom bottom', scrub: .5, animation: tl, onUpdate: s => at(s.progress), onToggle: s => { os.off = !s.isActive; os.el.classList.toggle('still', !s.isActive); } });

  // the hero wallpaper leans with the pointer
  if (!small) { const w = $('#os-main .os-wall'), mx = gsap.quickTo(w, 'x', { duration: 1.1, ease: 'power3' }), my = gsap.quickTo(w, 'y', { duration: 1.1, ease: 'power3' }); gsap.set(w, { scale: 1.035 }); addEventListener('pointermove', e => { if (step < 0) { mx((.5 - e.clientX / innerWidth) * 34); my((.5 - e.clientY / innerHeight) * 22); } }, { passive: true }); }

  // wallpapers fly past
  gsap.fromTo('.plane', { x: small ? 90 : 260, yPercent: small ? 4 : -14 }, { x: small ? -90 : -260, yPercent: small ? -22 : -52, ease: 'none', scrollTrigger: { trigger: '.wall3d', start: 'top bottom', end: 'bottom top', scrub: .6 } });
  // the three windows of the store come apart as you pass
  { const st = { trigger: '.shelf', start: 'top 92%', end: 'bottom 88%', scrub: .5 }, t = gsap.timeline({ defaults: { ease: 'none' }, scrollTrigger: st }); t.from('.shelf', { clipPath: 'inset(9% 7% 9% 7% round 60px)', duration: .45 }, 0).from('.s1', { yPercent: 16, scale: .9, duration: 1 }, 0).from('.s2', { yPercent: 58, duration: 1 }, 0).from('.s3', { yPercent: 95, xPercent: small ? 0 : 14, duration: 1 }, 0); }
  $$('.pics img:not(.bk)').forEach(i => gsap.fromTo(i, { yPercent: 9 }, { yPercent: -4, ease: 'none', scrollTrigger: { trigger: i.parentElement, start: 'top bottom', end: 'bottom top', scrub: .5 } }));
  // zero
  gsap.from('.z', { scale: 2.6, xPercent: 30, opacity: 0, transformOrigin: '50% 60%', ease: 'power2.out', scrollTrigger: { trigger: '.private', start: 'top 85%', end: 'top 5%', scrub: .5 } });
  // unplug
  const drop = small ? 34 : Math.max(16, Math.min(118, $('.rig').clientHeight / 2 - 62)), pull = small ? 16 : 64, cable = $('.cable').getBoundingClientRect();
  const ex = Math.round(400 - pull / cable.width * 400), ey = Math.round(60 + drop / cable.height * 120); // where the plug ends up, in the drawing's own units
  const lid = $('.battery video'), hz = $('.hz b'), rd = $$('.reads div');
  ScrollTrigger.create({ trigger: '.battery', start: 'top top', end: 'bottom bottom', scrub: .4, animation: gsap.timeline().to('.plug', { x: -pull, y: drop, rotation: 38, duration: .5, ease: 'power2.in' }, .15).to('.wire', { attr: { d: `M0 60C120 60 40 ${ey - 7} ${ex - 160} ${ey + 4}S${ex - 70} ${ey - 46} ${ex} ${ey}` }, duration: .5, ease: 'power2.in' }, .15).to({}, { duration: .35 }),
    onUpdate: s => { const p = s.progress; rd.forEach((r, i) => r.classList.toggle('off', p > .34 + i * .07)); const off = p > .34; hz.textContent = off ? 60 : 120; if (off !== !!lid.dataset.off) { lid.dataset.off = off ? 1 : ''; off ? lid.pause() : lid.play().catch(() => {}); } } });
  // a window walks to the other laptop
  ScrollTrigger.create({ trigger: '.pcs', start: 'top top', end: 'bottom bottom', scrub: .4, animation: gsap.timeline().from('.link', { scaleX: 0, duration: .2 }, 0).to('.mover', { left: small ? '61%' : '65%', duration: .6, ease: 'power1.inOut' }, .22).to('.mover', { y: -26, scale: 1.07, duration: .3, yoyo: true, repeat: 1, ease: 'sine.inOut' }, .22).to({}, { duration: .15 }) });
  // the laptop lies down in front of you
  gsap.from('.slab', { rotationX: 48, scale: .82, y: 90, transformPerspective: 1500, transformOrigin: '50% 100%', ease: 'none', scrollTrigger: { trigger: '.slab', start: 'top 100%', end: 'top 34%', scrub: .5 } });
  // three sentences: a picture, the picture changed, the picture moving
  {
    const li = $$('.said li'), v = $('.reel video'); gsap.set(li.slice(1), { opacity: 0, y: 26 });
    const t = gsap.timeline({ defaults: { ease: 'none' } }), turn = (l, i, at) => t.to(l, { clipPath: 'inset(0 0 0 0%)', duration: 1 }, at).from(l.firstElementChild, { xPercent: 14, scale: 1.12, duration: 1 }, at).to(li[i - 1], { opacity: 0, y: -26, duration: .3 }, at + .05).to(li[i], { opacity: 1, y: 0, duration: .3 }, at + .4);
    t.from('.reel', { scale: .86, duration: .5 }, 0); turn($('.n2'), 1, .8); turn($('.n3'), 2, 2.4); t.to({}, { duration: .7 });
    ScrollTrigger.create({ trigger: '.made2', start: 'top top', end: 'bottom bottom', scrub: .5, animation: t, onUpdate: s => { const on = s.progress > .55; if (on !== !v.paused) on ? v.play().catch(() => {}) : v.pause(); }, onToggle: s => { if (!s.isActive) v.pause(); } });
  }
  // the disk makes room
  if (!small) gsap.from('.mk-p', { width: '0%', paddingLeft: 0, paddingRight: 0, ease: 'none', scrollTrigger: { trigger: '.disk', start: 'top 88%', end: 'top 32%', scrub: .5 } });
  gsap.from('.frame.wide', { scale: .8, rotationX: 24, transformPerspective: 1500, transformOrigin: '50% 0', ease: 'none', scrollTrigger: { trigger: '.frame.wide', start: 'top 96%', end: 'top 26%', scrub: .5 } });
  // cheap when out of sight
  $$('.frame .os-host').forEach(el => seen(el, v => { const o = all.find(x => x.el === el); if (o) { o.off = !v; el.classList.toggle('still', !v); } }, '80px'));
})();
