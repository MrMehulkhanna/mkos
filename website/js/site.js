// MKOS — site motion. Lenis smooths the scroll; GSAP ScrollTrigger ties each
// section's animation to scroll position, so moving the wheel *is* moving
// the animation (scrubbed), never a timer racing ahead of the reader.
(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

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
  $$('a[href^="#"]').forEach(a => a.addEventListener('click', e => {
    const t = $(a.getAttribute('href'));
    if (t) { e.preventDefault(); lenis.scrollTo(t, { duration: 1.4, easing: x => 1 - Math.pow(1 - x, 4) }); }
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

  // hero leaves: title drifts up and fades as you scroll away
  gsap.to('.hero-title', {
    yPercent: -18, opacity: 0.15, ease: 'none',
    scrollTrigger: { trigger: '.hero', start: 'top top', end: 'bottom top', scrub: true }
  });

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
