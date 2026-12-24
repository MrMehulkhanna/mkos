(() => {
  const os = window.os = new MKOS(document.getElementById('os'), { base: '../', dock: false, design: 1080 }), root = document.documentElement, small = innerWidth <= 860;
  os.addEventListener('wall', e => { root.style.setProperty('--acc', e.detail.accent); root.style.setProperty('--wash', e.detail.wash); });
  const arts = [...document.querySelectorAll('.fl article')]; let cur = null;
  // the article nearest to the reading line is the one on the desktop
  const pick = () => { const y = innerHeight * (small ? .62 : .5); let best = arts[0], d = 1e9; for (const a of arts) { const r = a.getBoundingClientRect(), m = Math.abs(r.top + (small ? 60 : r.height / 2) - y); if (m < d) { d = m; best = a; } } if (best !== cur) { cur?.classList.remove('on'); cur = best; cur.classList.add('on'); clearTimeout(pick.t); pick.t = setTimeout(() => os.scene(cur.dataset.scene), 140); } };
  let w = 0; addEventListener('scroll', () => { if (!w) { w = 1; requestAnimationFrame(() => { w = 0; pick(); }); } }, { passive: true }); pick();
})();
