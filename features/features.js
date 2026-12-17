// MKOS features page. One pinned scene: the list on the left, a stage on the
// right. Scrolling moves through the list one feature at a time; the screen for
// that feature swings forward in 3D while the last one falls back into depth.
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const A = '../assets/os/';

  // [title, one line, image | html, width, height]
  const F = [
    ['Live overview', 'Every workspace at once, each window drawn live — not a frozen thumbnail.', 'overview.webp', 1760, 580],
    ['Launcher', 'One box: open an app, search the web, run a command, ask the AI or control the PC.', 'launcher.webp', 1320, 550],
    ['Control Center', 'Wi-Fi, Bluetooth, focus, power profile, sound and media in one glance.', 'cc.webp', 840, 1330],
    ['AI, on this machine', 'A local model answers in the shell, the browser and by voice. Nothing leaves.', 'ai.webp', 890, 1350],
    ['Widgets', 'A StandBy-style board: time, calendar, battery, system, weather, music.', 'widgets.webp', 2000, 1250],
    ['Freeze shield', 'Live CPU, memory, GPU and network — and a watchdog that stops a runaway app.', 'activity-stats.webp', 880, 150],
    ['One machine, two PCs', 'Use another laptop as a second screen, with your mouse and keyboard.', 'share.webp', 1400, 1400],
    ['Display & Project', 'Arrange screens by dragging. Extend, duplicate or switch with Super+P.', 'settings-display.webp', 2000, 1380],
    ['Wallpapers', 'Stills and live loops drawn from the MK mark; live ones pause on battery.', 'settings-wallpaper.webp', 2000, 1380],
    ['Appearance', 'Accent colour, glass, corner radius and how lively the motion feels.', 'settings-appearance.webp', 2000, 1380],
    ['Battery saver & Game mode', 'Saver turns itself on when the charger comes out. Game mode hands the GPU to the game.', 'settings-power.webp', 2000, 1380],
    ['Windows', 'Gaps, borders, rounding — and the window buttons where you want them.', 'settings-windows.webp', 2000, 1380],
    ['Shortcuts', 'Over a hundred, searchable, every one of them yours to change.', 'settings-shortcuts.webp', 2000, 1380],
    ['Updates you choose', 'No forced restarts. Update when you want; every boot image is checked first.', 'update.webp', 1380, 1160],
    ['Lock screen', 'Quiet, fast, and it locks by itself when you walk away.', 'lock.webp', 2880, 1620],
    ['Firewall on by default', 'Nothing on café or campus Wi-Fi can reach in. SSH takes keys, never passwords.', 'html:firewall'],
    ['Hotspot, kept online', 'Share your connection while staying on Wi-Fi yourself.', 'html:hotspot'],
    ['MK from the first frame', 'The boot screen is MKOS too. No other name scrolls past.', 'boot.webp', 2880, 1620],
  ];

  const HTML = {
    firewall: `<div class="fx-term">
      <div class="fx-term-bar"><i></i><i></i><i></i><span class="mono">mkos — security</span></div>
      <pre class="mono"><b>~ ❯</b> mkos harden status
firewall: <em>on</em>
ssh password login: <em>no</em>

<b>~ ❯</b> <span class="fx-caret"></span></pre></div>`,
    hotspot: `<div class="fx-card">
      <p class="mono fx-card-h">Network · Hotspot</p>
      <div class="fx-row"><div><strong>Wi-Fi hotspot</strong><small>Share this PC's internet with your phone or another PC</small></div><span class="fx-toggle on"></span></div>
      <div class="fx-row"><div><strong>MKOS-mk</strong><small>Password ••••••••</small></div><span class="fx-pill mono">New password</span></div>
      <div class="fx-row"><div><strong>Connected devices</strong><small>Your Wi-Fi stays connected while it runs</small></div><span class="fx-pill mono">2</span></div>
    </div>`,
  };

  // ── build list + stage ──
  const list = $('#fx-list'), stage = $('#fx-stage');
  F.forEach(([t, d, src, w, h], i) => {
    const li = document.createElement('li');
    li.innerHTML = `<span class="fx-arrow" aria-hidden="true">→</span><span class="fx-name">${t}</span><span class="fx-desc">${d}</span>`;
    list.appendChild(li);
    const fig = document.createElement('figure');
    fig.className = 'fx-slide';
    if (src.startsWith('html:')) fig.innerHTML = HTML[src.slice(5)];
    else {
      const wide = w / h > 2.2, tall = h > w;
      fig.innerHTML = `<img src="${A + src}" alt="MKOS — ${t}" width="${w}" height="${h}" decoding="async" ${i > 2 ? 'loading="lazy"' : ''} class="${wide ? 'wide' : tall ? 'tall' : ''}">`;
    }
    stage.appendChild(fig);
  });
  $('.fx-total').textContent = String(F.length).padStart(2, '0');
  $('.fx-count').textContent = F.length;

  const slides = $$('.fx-slide'), items = $$('.fx-list li');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const small = matchMedia('(max-width: 860px)').matches;

  // phones and reduced motion: a plain list, each feature followed by its screen
  if (reduce || small || !window.gsap || !window.ScrollTrigger) {
    document.documentElement.classList.add('fx-static');
    items.forEach((li, i) => li.after(slides[i]));
    items.forEach(li => li.classList.add('on'));
    return;
  }
  gsap.registerPlugin(ScrollTrigger);

  const lenis = new Lenis({ lerp: 0.085, smoothWheel: true });
  lenis.on('scroll', ScrollTrigger.update);
  gsap.ticker.add(t => lenis.raf(t * 1000));
  gsap.ticker.lagSmoothing(0);

  // intro words rise
  gsap.from('.fx-title .word', { yPercent: 110, duration: 1.2, ease: 'expo.out', stagger: 0.08, delay: 0.15 });
  gsap.from('.fx-intro .kicker, .fx-sub, .fx-intro .scroll-hint', { opacity: 0, y: 16, duration: 1, ease: 'power3.out', stagger: 0.1, delay: 0.5 });

  // ── the pinned walk through the list ──
  gsap.set(slides, { opacity: 0, yPercent: 14, rotateX: -16, z: -220 });
  gsap.set(slides[0], { opacity: 1, yPercent: 0, rotateX: 0, z: 0 });
  const tl = gsap.timeline({ defaults: { ease: 'power2.inOut', duration: 1 } });
  slides.forEach((s, i) => {
    if (!i) return;
    tl.to(slides[i - 1], { opacity: 0, yPercent: -10, rotateX: 14, z: -280, scale: 0.96 }, i - 1)
      .fromTo(s, { opacity: 0, yPercent: 14, rotateX: -16, z: -220, scale: 1 },
                 { opacity: 1, yPercent: 0, rotateX: 0, z: 0, scale: 1 }, i - 1 + 0.15);
  });
  tl.to({}, { duration: 0.6 });   // hold the last one a moment

  let current = -1;
  function setActive(k) {
    if (k === current) return;
    current = k;
    items.forEach((li, i) => {
      li.classList.toggle('on', i === k);
      li.classList.toggle('past', i < k);
    });
    $('.fx-now').textContent = String(k + 1).padStart(2, '0');
    // keep the active name near the middle of the list's viewport
    const li = items[k], box = list.parentElement.getBoundingClientRect();
    const target = li.offsetTop - box.height * 0.42;
    gsap.to(list, { y: -Math.max(0, target), duration: 0.6, ease: 'power3.out', overwrite: true });
  }
  ScrollTrigger.create({
    trigger: '.fx-pin', start: 'top top', end: '+=' + (F.length * 70) + '%',
    pin: true, scrub: 0.7, animation: tl,
    // slide i swaps in over timeline time i-1 … i+0.15; its name lights at the midpoint
    onUpdate: st => setActive(Math.min(F.length - 1, Math.floor(st.progress * tl.duration() + 0.35))),
  });
  setActive(0);

  // clicking a name glides straight to that feature
  const pinST = ScrollTrigger.getAll().find(s => s.pin);
  items.forEach((li, i) => li.addEventListener('click', () => {
    const t = i ? i + 0.15 : 0;                       // the moment slide i has settled
    const y = pinST.start + (pinST.end - pinST.start) * (t / tl.duration()) + 2;
    lenis.scrollTo(y, { duration: 0.9, easing: x => 1 - Math.pow(1 - x, 3) });
  }));

  // the stage leans toward the pointer; a soft light follows it
  const stg = $('.fx-stage');
  const rx = gsap.quickTo(stg, 'rotationX', { duration: 0.9, ease: 'power3.out' });
  const ry = gsap.quickTo(stg, 'rotationY', { duration: 0.9, ease: 'power3.out' });
  addEventListener('pointermove', e => {
    const nx = e.clientX / innerWidth - 0.5, ny = e.clientY / innerHeight - 0.5;
    ry(nx * 10); rx(-ny * 7);
    stg.style.setProperty('--lx', (e.clientX / innerWidth * 100) + '%');
    stg.style.setProperty('--ly', (e.clientY / innerHeight * 100) + '%');
  });

  gsap.from('.fx-end .h2', { y: 40, opacity: 0, duration: 1.1, ease: 'expo.out',
    scrollTrigger: { trigger: '.fx-end', start: 'top 75%', once: true } });
  addEventListener('load', () => ScrollTrigger.refresh());
})();
