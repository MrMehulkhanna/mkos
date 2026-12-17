// MKOS — site motion. Lenis smooths the scroll; GSAP ScrollTrigger ties each
// section's animation to scroll position, so moving the wheel *is* moving
// the animation (scrubbed), never a timer racing ahead of the reader.
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // copy the build commands (works with or without motion)
  const copy = $('.copy');
  if (copy) copy.addEventListener('click', () => {
    const txt = $$('.get-code code span').map(x => x.textContent).join('\n');
    navigator.clipboard.writeText(txt).then(() => { copy.textContent = 'Copied'; setTimeout(() => { copy.textContent = 'Copy'; }, 1600); });
  });

  if (reduce || !window.gsap || !window.ScrollTrigger) {
    document.documentElement.classList.add('js-done');
    return;
  }
  gsap.registerPlugin(ScrollTrigger);

  // ── smooth scroll, one clock for Lenis and GSAP ──
  const lenis = new Lenis({ lerp: 0.085, smoothWheel: true, wheelMultiplier: 0.95 });
  lenis.on('scroll', ScrollTrigger.update);
  gsap.ticker.add(t => lenis.raf(t * 1000));
  gsap.ticker.lagSmoothing(0);
  // A section link fades the page out, lands on the section, and fades back
  // in. A smooth scroll would replay every pinned scene on the way there.
  const veil = $('.veil');
  let jumping = false;
  $$('a[href^="#"]').forEach(a => a.addEventListener('click', e => {
    const t = $(a.getAttribute('href'));
    if (!t) return;
    e.preventDefault();
    if (jumping) return;
    jumping = true;
    gsap.timeline({ onComplete: () => { jumping = false; } })
      .to(veil, { opacity: 1, duration: 0.32, ease: 'power2.in' })
      .fromTo('.veil img', { scale: 0.8, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.3, ease: 'power2.out' }, 0.05)
      .add(() => { lenis.scrollTo(t, { immediate: true, force: true }); ScrollTrigger.update(); })
      .to('.veil img', { scale: 1.15, opacity: 0, duration: 0.3, ease: 'power2.in' }, '+=0.12')
      .to(veil, { opacity: 0, duration: 0.55, ease: 'power2.out' }, '<0.1');
  }));

  // ── text decode: characters scramble, then settle left to right ──
  const glyphs = '!<>-_\\/[]{}—=+*^?#0123456789ABCDEF';
  function decode(el, dur = 0.9) {
    const final = el.dataset.text || el.textContent;
    const o = { p: 0 };
    return gsap.to(o, {
      p: 1, duration: dur, ease: 'none',
      onUpdate() {
        const n = Math.floor(o.p * final.length);
        let s = final.slice(0, n);
        for (let i = n; i < final.length; i++) s += final[i] === ' ' ? ' ' : glyphs[(Math.random() * glyphs.length) | 0];
        el.textContent = s;
      },
      onComplete() { el.textContent = final; }
    });
  }

  // ── intro: logo strokes draw, counter runs, then the curtain lifts ──
  const paths = $$('.intro-mark .draw');
  paths.forEach(p => { const l = p.getTotalLength(); p.style.strokeDasharray = l; p.style.strokeDashoffset = l; });
  lenis.stop();
  const count = { v: 0 };
  const intro = gsap.timeline({ onComplete: () => { document.documentElement.classList.add('js-done'); lenis.start(); } });
  intro
    .to(paths, { strokeDashoffset: 0, duration: 1.1, ease: 'power2.inOut', stagger: 0.12 })
    .to(count, { v: 100, duration: 1.3, ease: 'power1.inOut', onUpdate: () => { $('.intro-count').textContent = String(Math.round(count.v)).padStart(3, '0'); } }, 0)
    .to('.intro-mark', { scale: 0.86, opacity: 0, duration: 0.45, ease: 'power2.in' }, '+=0.15')
    .to('.intro', { yPercent: -100, duration: 0.9, ease: 'expo.inOut' }, '-=0.1')
    // hero: words rise out of their lines, label decodes
    .from('.hero-title .word', { yPercent: 110, duration: 1.1, ease: 'expo.out', stagger: 0.07 }, '-=0.45')
    .add(() => decode($('.hero-label')), '<')
    .from('.hero-foot > *', { opacity: 0, y: 18, duration: 0.8, ease: 'power3.out', stagger: 0.1 }, '-=0.7');

  // hero: the chrome mark floats in, turns toward the pointer, and sinks
  // back as you scroll away
  gsap.from('.hero-art', { opacity: 0, scale: 0.85, duration: 1.6, ease: 'expo.out', delay: 2.1 });
  gsap.to('.hero-mark', { y: -14, duration: 3.2, ease: 'sine.inOut', yoyo: true, repeat: -1 });
  const tiltX = gsap.quickTo('.hero-mark', 'rotationY', { duration: 0.9, ease: 'power3.out' });
  const tiltY = gsap.quickTo('.hero-mark', 'rotationX', { duration: 0.9, ease: 'power3.out' });
  addEventListener('pointermove', e => {
    tiltX((e.clientX / innerWidth - 0.5) * 22);
    tiltY(-(e.clientY / innerHeight - 0.5) * 16);
  });
  gsap.to('.hero-art', {
    yPercent: -30, scale: 0.8, opacity: 0, ease: 'none',
    scrollTrigger: { trigger: '.hero', start: 'top top', end: 'bottom top', scrub: true }
  });

  // a soft light follows the pointer around the page
  const glow = $('.glow-cursor');
  const gx = gsap.quickTo(glow, 'x', { duration: 1.1, ease: 'power3.out' });
  const gy = gsap.quickTo(glow, 'y', { duration: 1.1, ease: 'power3.out' });
  addEventListener('pointermove', e => { gx(e.clientX); gy(e.clientY); gsap.to(glow, { opacity: 1, duration: 0.6, overwrite: 'auto' }); });

  // 3D icons rise into place with a little turn as their block arrives
  $$('.steps .icon3d, .col .icon3d').forEach(ic => gsap.from(ic, { rotateY: -70, rotateZ: -12, scale: 0.6, opacity: 0, duration: 1.2,
    ease: 'back.out(1.6)', transformPerspective: 600, scrollTrigger: { trigger: ic, start: 'top 90%', once: true } }));

  // numbers count up once they are on screen
  $$('.stat-n').forEach(el => {
    const to = +el.dataset.to, suf = el.dataset.suffix || '', o = { v: 0 };
    ScrollTrigger.create({ trigger: el, start: 'top 90%', once: true, onEnter: () =>
      gsap.to(o, { v: to, duration: 1.4, ease: 'power3.out',
        onUpdate: () => { el.textContent = Math.round(o.v) + suf; } }) });
    el.textContent = '0' + suf;
  });

  // hero leaves: title drifts up and fades as you scroll away
  gsap.to('.hero-title', {
    yPercent: -18, opacity: 0.15, ease: 'none',
    scrollTrigger: { trigger: '.hero', start: 'top top', end: 'bottom top', scrub: true }
  });

  // ── layers: the desktop floats apart in 3D, then folds flat as you scroll ──
  if ($('.assemble') && !matchMedia('(max-width: 760px)').matches) {
    const depth = { '.asm-desk': 0, '.asm-bar': 140, '.asm-wid': 220, '.asm-launch': 380, '.asm-cc': 300 };
    gsap.set('.asm-scene', { rotateX: 52, rotateZ: -24, scale: 0.74, y: 40 });
    Object.entries(depth).forEach(([sel, z]) => gsap.set(sel, { z }));
    // panels drift a little while the scene waits, so it never looks frozen
    gsap.to(['.asm-wid', '.asm-launch', '.asm-cc'], { y: -12, duration: 2.6, ease: 'sine.inOut', yoyo: true, repeat: -1, stagger: 0.4 });
    const atl = gsap.timeline({ scrollTrigger: { trigger: '.assemble', start: 'top top', end: '+=220%', scrub: 0.8, pin: true } });
    atl.to({}, { duration: 0.25 })
       .to('.asm-scene', { rotateX: 0, rotateZ: 0, scale: 1, y: 0, duration: 1, ease: 'power2.inOut' })
       .to(['.asm-wid', '.asm-launch', '.asm-cc'], { z: 0, opacity: 0, duration: 0.8, ease: 'power2.in', stagger: 0.12 }, '<0.15')
       .to('.asm-bar', { z: 0, duration: 0.8, ease: 'power2.inOut' }, '<')
       .to('.asm-tag', { opacity: 0, duration: 0.3 }, '<')
       .from('.asm-cap', { opacity: 0, y: 14, duration: 0.3 }, '>-0.1')
       .to({}, { duration: 0.3 });
  }

  // ── 01: pinned, each word replaces the last as you scroll ──
  const words = $$('.stack-word');
  gsap.set(words, { yPercent: 105, opacity: 0 });
  gsap.set(words[0], { yPercent: 0, opacity: 1 });
  const wtl = gsap.timeline({
    scrollTrigger: { trigger: '.pin-words', start: 'top top', end: '+=260%', scrub: 0.8, pin: true }
  });
  words.forEach((w, i) => {
    if (i === 0) return;
    wtl.to(words[i - 1], { yPercent: -105, opacity: 0, duration: 1, ease: 'power2.inOut' })
       .to(w, { yPercent: 0, opacity: 1, duration: 1, ease: 'power2.inOut' }, '<');
  });
  wtl.to('.pin-progress span', { scaleX: 1, ease: 'none', duration: wtl.duration() }, 0);
  // the contour render behind the words settles in as they change
  wtl.to('.pin-bg img', { opacity: 0.85, scale: 1, ease: 'power1.out', duration: wtl.duration() }, 0);
  gsap.to('.pin-words', {   // the page darkens slightly while pinned
    backgroundColor: '#070707', ease: 'none',
    scrollTrigger: { trigger: '.pin-words', start: 'top top', end: '+=260%', scrub: true }
  });

  // ── 02: the big word assembles letter by letter with scroll ──
  const big = $('.split-big');
  big.innerHTML = big.textContent.split('').map(c => `<span class="ch">${c}</span>`).join('');
  gsap.from('.split-big .ch', {
    yPercent: 100, ease: 'power3.out', stagger: 0.06,
    scrollTrigger: { trigger: '.split-big', start: 'top 92%', end: 'top 35%', scrub: 0.6 }
  });

  // ── generic: blocks rise in, one after another, labels decode ──
  $$('.reveal').forEach(el => {
    gsap.from(el, {
      y: 46, opacity: 0, duration: 1.1, ease: 'expo.out',
      scrollTrigger: { trigger: el, start: 'top 88%', once: true,
        onEnter: () => $$('.scramble', el).forEach(s => decode(s, 1.1)) }
    });
  });

  // ── 03: the screenshot opens from a slit to full width ──
  gsap.timeline({ scrollTrigger: { trigger: '.shot', start: 'top 85%', end: 'center 45%', scrub: 0.6 } })
    .to('.shot-frame', { clipPath: 'inset(0% 0% 0% 0% round 0px)', ease: 'none' })
    .to('.shot-frame img', { scale: 1, filter: 'grayscale(0) contrast(1)', ease: 'none' }, 0);
  // ticker drifts with scroll direction
  gsap.to('.ticker-track', {
    xPercent: -50, ease: 'none',
    scrollTrigger: { trigger: '.ticker', start: 'top bottom', end: 'bottom top', scrub: 1 }
  });

  // ── 03b: pinned tour, each step wipes the next screen up over the last ──
  const tourShots = $$('.tour-screen img'), tourItems = $$('.tour-list li');
  const isMobile = matchMedia('(max-width: 760px)').matches;
  if (!isMobile) {
    const ttl = gsap.timeline({ scrollTrigger: { trigger: '.tour', start: 'top top', end: '+=' + (tourShots.length * 70) + '%',
      scrub: 0.6, pin: true,
      onUpdate: st => { const k = Math.min(tourItems.length - 1, Math.floor(st.progress * tourItems.length * 0.999));
        tourItems.forEach((li, i) => li.classList.toggle('on', i === k)); } } });
    tourShots.forEach((img, i) => { if (i) ttl.to(img, { clipPath: 'inset(0% 0 0 0)', duration: 1, ease: 'power2.inOut' }, i - 0.5); });
    ttl.to({}, { duration: 0.5 });
  }
  gsap.from('.tour-screen', { y: 80, rotateX: 8, transformPerspective: 1400, opacity: 0, duration: 1.2, ease: 'expo.out',
    scrollTrigger: { trigger: '.tour', start: 'top 75%', once: true } });

  // ── up close: tiles rise in, then lean toward the pointer with a sheen ──
  $$('.b').forEach((b, i) => {
    gsap.from(b, { y: 70, rotateX: 22, opacity: 0, duration: 1.2, ease: 'expo.out', delay: (i % 3) * 0.08,
      transformPerspective: 1200, scrollTrigger: { trigger: b, start: 'top 92%', once: true } });
    const rx = gsap.quickTo(b, 'rotationX', { duration: 0.6, ease: 'power3.out' });
    const ry = gsap.quickTo(b, 'rotationY', { duration: 0.6, ease: 'power3.out' });
    b.addEventListener('pointermove', e => {
      const r = b.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      ry((x - 0.5) * 8); rx(-(y - 0.5) * 8);
      b.style.setProperty('--mx', x * 100 + '%'); b.style.setProperty('--my', y * 100 + '%');
    });
    b.addEventListener('pointerleave', () => { rx(0); ry(0); });
  });

  // ── 04: vertical scroll drives the cards sideways ──
  const track = $('.hscroll-track');
  gsap.to(track, {
    x: () => -(track.scrollWidth - innerWidth),
    ease: 'none',
    scrollTrigger: { trigger: '.hscroll', start: 'top top', end: () => '+=' + (track.scrollWidth - innerWidth),
      scrub: 0.8, pin: true, invalidateOnRefresh: true }
  });
  $$('.card').forEach((c, i) => gsap.from(c, {
    rotate: 3 - i, y: 60, opacity: 0.2, ease: 'none',
    scrollTrigger: { trigger: '.hscroll', start: 'top 70%', end: 'top top', scrub: true }
  }));

  // ── 05: the live wallpaper opens up and plays only while visible ──
  const vid = $('.look-video');
  gsap.to('.look-stage', { clipPath: 'inset(0% 0% 0% 0% round 22px)', ease: 'none',
    scrollTrigger: { trigger: '.look-stage', start: 'top 90%', end: 'center 55%', scrub: 0.6 } });
  ScrollTrigger.create({ trigger: '.look-stage', start: 'top bottom', end: 'bottom top',
    onToggle: s => s.isActive ? vid.play().catch(() => {}) : vid.pause() });
  // two rows of stills slide past each other
  gsap.fromTo('.look-row.r1', { x: 0 }, { x: () => -innerWidth * 0.25, ease: 'none',
    scrollTrigger: { trigger: '.look-rows', start: 'top bottom', end: 'bottom top', scrub: 1, invalidateOnRefresh: true } });
  gsap.fromTo('.look-row.r2', { x: () => -innerWidth * 0.2 }, { x: 0, ease: 'none',
    scrollTrigger: { trigger: '.look-rows', start: 'top bottom', end: 'bottom top', scrub: 1, invalidateOnRefresh: true } });

  // the starfield plays only while the closing section is on screen
  const endVid = $('.end-bg video');
  ScrollTrigger.create({ trigger: '.end', start: 'top bottom', end: 'bottom top',
    onToggle: st => st.isActive ? (endVid.preload = 'auto', endVid.play().catch(() => {})) : endVid.pause() });
  gsap.fromTo('.end-bg video', { scale: 1.25 }, { scale: 1, ease: 'none',
    scrollTrigger: { trigger: '.end', start: 'top bottom', end: 'bottom bottom', scrub: true } });

  // ── 06: last words rise as the page ends ──
  gsap.from('.end-title .word', {
    yPercent: 110, ease: 'expo.out', duration: 1.2, stagger: 0.08,
    scrollTrigger: { trigger: '.end', start: 'top 70%', once: true }
  });

  // ── the floating rail follows the section you are in ──
  const links = $$('.rail a'), bar = $('.rail-bar');
  function moveBar(a) {
    links.forEach(l => l.classList.toggle('on', l === a));
    gsap.to(bar, { x: a.offsetLeft - 6, width: a.offsetWidth, duration: 0.55, ease: 'expo.out' });
  }
  links.forEach(a => {
    const sec = $(a.getAttribute('href'));
    ScrollTrigger.create({ trigger: sec, start: 'top 55%', end: 'bottom 55%',
      onToggle: s => s.isActive && moveBar(a) });
  });
  gsap.from('.rail', { y: 90, opacity: 0, duration: 1, ease: 'expo.out',
    scrollTrigger: { trigger: '.pin-words', start: 'top 80%', once: true } });

  // positions depend on image heights: measure again whenever one arrives
  addEventListener('load', () => ScrollTrigger.refresh());
  $$('img').forEach(img => img.complete || img.addEventListener('load', () => ScrollTrigger.refresh(), { once: true }));
  intro.eventCallback('onComplete', () => { document.documentElement.classList.add('js-done'); lenis.start(); ScrollTrigger.refresh(); });
})();
