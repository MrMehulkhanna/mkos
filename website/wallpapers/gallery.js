(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)], root = document.documentElement, clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  let calm = matchMedia('(prefers-reduced-motion: reduce)').matches; try { const c = localStorage.getItem('calm'); if (c) calm = c === '1'; } catch {}
  const wide = innerWidth > 860, W = '../assets/walls/', show = $('.show'), layers = $('.layers'), strip = $('.strip'), line = $('.line');
  const list = $$('.tiles li').map(li => ({ li, ...li.dataset, name: $('span', li).textContent, alt: $('img', li).alt })), n = list.length; if (!n) return;
  let cur = -1, top = null, os = null, x = 100, held = false, stay = 0;

  // ── one wallpaper slides over the other; the line between picture and model stays where it is ──
  function go(i, dir, quick) {
    i = (i + n) % n; if (i === cur) return; const w = list[i], d = dir || Math.sign(i - cur) || 1, was = top, first = cur < 0; cur = i; clearTimeout(stay);
    const l = document.createElement('div'); l.className = 'l'; l.style.setProperty('--c', w.acc);
    l.innerHTML = `<div class="in" style="background-image:url(${W + w.id}-s.webp)"><img alt="" src="${W + w.id}.webp"><div class="bm" style="${+w.faces ? `background-image:url(${W + w.id}-m.webp)` : 'display:none'}"></div></div>`;
    layers.append(l); top = l; const im = $('img', l); im.decode().then(() => im.classList.add('rdy'), () => im.classList.add('rdy'));
    const ease = 'cubic-bezier(.72,0,.16,1)', ms = calm ? 1 : quick ? 260 : 950;
    if (!first) {
      l.animate([{ clipPath: d > 0 ? 'inset(0 0 0 100%)' : 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0 0 0)' }], { duration: ms, easing: ease }).finished.then(() => { while (layers.firstChild !== l && layers.contains(l)) layers.firstChild.remove(); }, () => {});
      if (!calm && !quick) { l.firstChild.animate([{ transform: `translateX(${d * 24}%) scale(1.12)` }, { transform: 'none' }], { duration: ms, easing: ease }); was?.firstChild.animate([{ transform: 'none' }, { transform: `translateX(${-d * 13}%)` }], { duration: ms, easing: ease, fill: 'forwards' }); }
    }
    root.style.setProperty('--acc', w.acc); root.style.setProperty('--wash', w.wash); $('meta[name=theme-color]').content = w.wash;
    const nm = $('.nm'), old = $$('span', nm), s = document.createElement('span'); s.textContent = w.name; nm.append(s);
    old.forEach(o => o.animate([{ transform: getComputedStyle(o).transform }, { transform: `translateY(${-d * 110}%)` }], { duration: calm ? 1 : 520, easing: 'cubic-bezier(.6,0,.3,1)', fill: 'forwards' }).finished.then(() => o.remove()));
    if (!first && !calm) s.animate([{ transform: `translateY(${d * 110}%)` }, { transform: 'none' }], { duration: 760, delay: 90, easing: 'cubic-bezier(.2,1,.3,1)', fill: 'backwards' });
    const f = +w.faces; $('.al').innerHTML = `${w.alt}.${f ? ` <b>${f >= 1e6 ? (f / 1e6).toFixed(1) + ' million' : Math.round(f / 1e3) * 1000 >= 1e4 ? (Math.round(f / 1e3) + ',000') : f} faces.</b>` : ''}`;
    const dl = $('.dl'), mv = $('.mv'); dl.href = `full/mk-${w.id}.jpg`; dl.textContent = `Download, ${w.mb} MB`; dl.title = '2880 × 1620'; mv.hidden = !w.live; if (w.live) { mv.href = `full/live-mk-${w.id}.mp4`; mv.textContent = `The moving one, ${w.live} MB`; }
    $$('button', strip).forEach((b, k) => { b.classList.toggle('on', k === i); b.setAttribute('aria-pressed', k === i); });
    history.replaceState(null, '', '#' + w.id); os?.wall(w.id);
    for (const k of [i + d, i + 2 * d]) new Image().src = W + list[(k + n) % n].id + '.webp';
    // one that moves starts moving when you stay with it
    if (w.live && !calm && wide && !navigator.connection?.saveData) stay = setTimeout(() => {
      const v = document.createElement('video'); Object.assign(v, { muted: true, loop: true, playsInline: true, src: `full/live-mk-${w.id}.mp4` }); im.after(v);
      v.addEventListener('playing', () => v.classList.add('rdy'), { once: true }); if (x > 99) v.play().catch(() => {});
    }, quick ? 1600 : 1100);
  }
  // the model is the first moment of the loop, so the loop waits there while the line is in the picture
  function pull(v) {
    x = clamp(v, 0, 100); const inn = clamp((100 - x) / 6, 0, 1); show.style.setProperty('--x', x + '%'); line.style.setProperty('--in', inn); line.style.setProperty('--on', x < 99.5 ? 1 : 0); line.setAttribute('aria-valuenow', Math.round(100 - x));
    const vd = top && $('video', top); if (vd) { if (x < 99) { if (!vd.paused) { vd.pause(); vd.currentTime = 0; } } else if (vd.paused) vd.play().catch(() => {}); }
  }
  const glide = (a, b, ms, then) => { const t0 = performance.now(), step = t => { if (held) return; const p = clamp((t - t0) / ms, 0, 1); pull(a + (b - a) * (p < .5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2)); p < 1 ? requestAnimationFrame(step) : then?.(); }; requestAnimationFrame(step); };
  const share = e => { const r = show.getBoundingClientRect(); return (e.clientX - r.left) / r.width * 100; };
  line.addEventListener('pointerdown', e => { held = true; line.setPointerCapture(e.pointerId); e.stopPropagation(); const a = share(e) - x; line.onpointermove = m => pull(share(m) - (x > 97 ? 0 : a * .2)); });
  const drop = () => { if (!held) return; held = false; line.onpointermove = null; if (x > 95) glide(x, 100, 260); }; line.addEventListener('pointerup', drop); line.addEventListener('pointercancel', drop);
  line.addEventListener('keydown', e => { const k = { ArrowLeft: -5, ArrowRight: 5, Home: -100, End: 100 }[e.key]; if (k) { e.preventDefault(); e.stopPropagation(); held = true; pull(x + k); held = false; } });

  // ── ways to the next one: the strip (press, or slide along it), a swipe, the arrow keys ──
  strip.innerHTML = list.map(w => `<button aria-label="${w.name}" title="${w.name}" style="background-image:url(${W + w.id}-s.webp)"></button>`).join('');
  let run = false; const at = e => { const b = document.elementFromPoint(e.clientX, strip.getBoundingClientRect().top + 20)?.closest('.strip button'); return b ? [...strip.children].indexOf(b) : -1; };
  strip.addEventListener('pointerdown', e => { const k = at(e); if (k < 0) return; run = false; strip.setPointerCapture(e.pointerId); const x0 = e.clientX; e.stopPropagation(); go(k); strip.onpointermove = m => { if (Math.abs(m.clientX - x0) > 6) run = true; const j = at(m); if (run && j >= 0) go(j, 0, true); }; });
  for (const t of ['pointerup', 'pointercancel']) strip.addEventListener(t, () => { strip.onpointermove = null; });
  strip.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go([...strip.children].indexOf(document.activeElement)); } });
  let sx = null; show.addEventListener('pointerdown', e => { if (e.target.closest('a,button,.osw,.line,.strip')) return; sx = e.clientX; show.classList.add('drag'); });
  addEventListener('pointerup', e => { if (sx === null) return; const d = e.clientX - sx; sx = null; show.classList.remove('drag'); if (Math.abs(d) > 50) go(cur - Math.sign(d), -Math.sign(d)); }); addEventListener('pointercancel', () => { sx = null; show.classList.remove('drag'); });
  const inView = () => scrollY < innerHeight * .6;
  addEventListener('keydown', e => { if (e.target.closest?.('.os,input,textarea') || e.ctrlKey || e.metaKey || e.altKey) return; if (e.key === 'Escape' && show.classList.contains('desk')) return desk(false); if (!inView()) return; if (e.key === 'ArrowRight') go(cur + 1, 1); if (e.key === 'ArrowLeft') go(cur - 1, -1); });
  let wheel = 0; show.addEventListener('wheel', e => { if (Math.abs(e.deltaX) < Math.abs(e.deltaY) * 1.5 || Math.abs(e.deltaX) < 12) return; e.preventDefault(); if (e.timeStamp - wheel > 700) { wheel = e.timeStamp; go(cur + Math.sign(e.deltaX), Math.sign(e.deltaX)); } }, { passive: false });

  // ── the same picture on a working desktop ──
  const osw = $('.osw'), see = $('.see'), shut = document.createElement('button'); shut.className = 'shut'; shut.textContent = '×'; shut.setAttribute('aria-label', 'Close the desktop'); show.append(shut);
  function desk(on) {
    if (on && !os) { for (const w of list) MKOS.WALLS[w.id] = [w.name, w.acc, w.wash]; osw.hidden = false; os = new MKOS($('#os'), { base: '../', design: wide ? 1000 : 700 }); os.wall(list[cur].id); setTimeout(() => os.scene('cc'), 900); }
    show.classList.toggle('desk', on); see.setAttribute('aria-pressed', on); if (on) { osw.hidden = false; osw.classList.add('off'); void osw.offsetWidth; osw.classList.remove('off'); shut.focus({ preventScroll: true }); } else { osw.classList.add('off'); setTimeout(() => { if (!show.classList.contains('desk')) osw.hidden = true; }, 450); see.focus({ preventScroll: true }); }
  }
  see.onclick = () => desk(true); shut.onclick = () => desk(false);

  // ── the wall: it swells where the pointer is ──
  const ul = $('.tiles'); let on = list.map(w => w.li), hot = null;
  const shape = li => {
    if (!wide) return; const C = innerWidth > 1500 ? 6 : innerWidth > 1150 ? 5 : 4, R = Math.ceil(on.length / C), k = li ? on.indexOf(li) : -9, c = k % C, r = Math.floor(k / C), grow = (j, h) => `minmax(0,${(li && !calm ? 1 + 1.15 * Math.exp(-((j - h) ** 2) / .6) : 1).toFixed(3)}fr)`;
    ul.style.height = innerWidth / C * .6 * R + 'px'; ul.style.gridTemplateColumns = Array.from({ length: C }, (_, j) => grow(j, c)).join(' '); ul.style.gridTemplateRows = Array.from({ length: R }, (_, j) => grow(j, r)).join(' ');
  };
  shape(); addEventListener('resize', () => shape(null));
  ul.addEventListener('pointerover', e => {
    const li = e.target.closest('li'); if (!li || li === hot || e.pointerType === 'touch') return; hot && $('video', hot)?.remove(); hot = li; shape(li);
    if (li.dataset.live && !calm) { const v = document.createElement('video'); Object.assign(v, { muted: true, loop: true, playsInline: true, autoplay: true, src: W + li.dataset.id + '-s.mp4' }); v.style.opacity = 0; v.onplaying = () => { v.style.opacity = 1; }; $('img', li).after(v); }
  });
  ul.addEventListener('pointerleave', () => { hot && $('video', hot)?.remove(); hot = null; shape(null); });
  ul.addEventListener('click', e => { const a = e.target.closest('a'); if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); go(list.findIndex(w => w.li === a.parentElement)); scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' }); });
  $('.chips').addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return; $$('.chips button').forEach(o => { o.classList.toggle('on', o === b); o.setAttribute('aria-pressed', o === b); }); const f = b.dataset.f;
    const set = () => { on = []; for (const w of list) { const ok = !f || (f === 'live' ? !!w.live : w.tone === f); w.li.hidden = !ok; if (ok) on.push(w.li); } shape(null); };
    if (document.startViewTransition && !calm) { list.forEach(w => { w.li.style.viewTransitionName = 'w-' + w.id; }); document.startViewTransition(set).finished.finally(() => list.forEach(w => { w.li.style.viewTransitionName = ''; })); } else set();
  });

  // ── start: the one in the address, or another one every day ──
  const h = list.findIndex(w => '#' + w.id === location.hash); go(h >= 0 ? h : Math.floor(Date.now() / 864e5) % n); pull(100);
  addEventListener('hashchange', () => { const k = list.findIndex(w => '#' + w.id === location.hash); if (k >= 0) go(k); });
  if (!calm) setTimeout(() => { if (!held && x === 100 && inView() && !show.classList.contains('desk')) glide(100, 58, 1500, () => setTimeout(() => { if (!held) glide(58, 100, 1100); }, 500)); }, 2000);
  window.gallery = { go, pull, desk, list };
})();
