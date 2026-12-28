/* “Night Drive”: a song the page plays by itself, note by note. No file is loaded and nobody else's music is used.
   bar() writes one bar into any audio context, so it can be checked without speakers. */
(() => {
  const BPM = 92, BEAT = 60 / BPM, BAR = BEAT * 4, hz = m => 440 * 2 ** ((m - 69) / 12);
  const CHORDS = [[41, [57, 60, 64, 67]], [40, [55, 59, 62, 67]], [45, [55, 59, 60, 64]], [43, [55, 59, 62, 64]], [41, [57, 60, 64, 69]], [40, [55, 59, 62, 66]], [38, [57, 60, 65, 69]], [43, [55, 60, 62, 65]]];
  const RUN = [0, 2, 1, 3, 2, 1, 3, 2];
  let hiss = null;
  const noise = c => { if (hiss?.sampleRate === c.sampleRate) return hiss; hiss = c.createBuffer(1, c.sampleRate / 4, c.sampleRate); const d = hiss.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; return hiss; };

  function room(c, out) {                                  // everything goes through here: a soft echo, then a limiter
    const sum = c.createGain(), lim = c.createDynamicsCompressor(), d = c.createDelay(1), back = c.createGain(), wet = c.createGain(), tone = c.createBiquadFilter();
    lim.threshold.value = -14; lim.ratio.value = 6; d.delayTime.value = BEAT * .75; back.gain.value = .36; wet.gain.value = .5; tone.type = 'lowpass'; tone.frequency.value = 2400;
    sum.connect(lim); d.connect(tone); tone.connect(back); back.connect(d); tone.connect(wet); wet.connect(lim); lim.connect(out);
    return { dry: sum, echo: d };
  }
  function note(c, to, type, f, t, len, peak, { cut = 0, rise = .008, slide = 0, detune = 0 } = {}) {
    const o = c.createOscillator(), g = c.createGain(); o.type = type; o.frequency.setValueAtTime(f, t); o.detune.value = detune; if (slide) o.frequency.exponentialRampToValueAtTime(slide, t + len * .6);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(peak, t + rise); g.gain.setValueAtTime(peak, Math.max(t + rise, t + len * .3)); g.gain.exponentialRampToValueAtTime(.0008, t + len);
    if (cut) { const l = c.createBiquadFilter(); l.type = 'lowpass'; l.frequency.setValueAtTime(cut * .6, t); l.frequency.linearRampToValueAtTime(cut, t + len * .4); l.frequency.linearRampToValueAtTime(cut * .6, t + len); l.Q.value = .7; o.connect(l); l.connect(g); } else o.connect(g);
    g.connect(to); o.start(t); o.stop(t + len + .02);
  }
  function bar(c, r, n, t) {
    const [root, notes] = CHORDS[n % 8], part = Math.floor(n / 8) % 4;      // the song grows: chords, then bass, then the run and the drums
    for (const m of notes) for (const d of [-7, 7]) note(c, r.dry, 'sawtooth', hz(m), t, BAR * 1.06, .026, { cut: 760 + part * 170, rise: .5, detune: d });
    if (n >= 4) for (const [b, l] of [[0, 1.4], [1.5, .9], [2.5, 1.3]]) note(c, r.dry, 'triangle', hz(root), t + b * BEAT, l * BEAT, .19, { cut: 420, rise: .012 });
    if (n >= 8) for (let i = 0; i < 8; i++) { const m = notes[RUN[(i + n * 3) % 8]] + 12; for (const to of [r.dry, r.echo]) note(c, to, 'triangle', hz(m), t + i * BEAT / 2, .42, to === r.echo ? .035 : .05, { cut: 2600 }); }
    if (n >= 8 && part !== 0) for (let b = 0; b < 4; b++) {
      if (b % 2 === 0) note(c, r.dry, 'sine', 118, t + b * BEAT, .24, .34, { slide: 44, rise: .003 });
      for (const [at, v] of [[.5, .035], ...(b % 2 ? [[0, .085]] : [])]) { const s = c.createBufferSource(), h = c.createBiquadFilter(), g = c.createGain(), T = t + (b + at) * BEAT; s.buffer = noise(c); h.type = 'highpass'; h.frequency.value = at ? 7500 : 1700; g.gain.setValueAtTime(v, T); g.gain.exponentialRampToValueAtTime(.0008, T + (at ? .05 : .13)); s.connect(h); h.connect(g); g.connect(r.dry); s.start(T); s.stop(T + .2); }
    }
  }
  class Tune {
    constructor() { this.long = Math.round(BAR * 86); this.at = 0; this.v = .3; this.on = false; }
    ready() { if (this.c) return; const A = window.AudioContext || window.webkitAudioContext; this.c = new A(); this.out = this.c.createGain(); this.out.gain.value = 0; this.out.connect(this.c.destination); }
    get now() { return this.on ? Math.max(0, this.at + this.c.currentTime - this.t0) % this.long : this.at; }   // the first note is a moment ahead
    volume(v) { this.v = (v / 100) ** 1.7 * .9; if (this.on) this.out.gain.setTargetAtTime(this.v, this.c.currentTime, .03); }
    play() { if (this.on) return; this.ready(); this.c.resume(); this.on = true; this.start(); }
    pause() { if (!this.on) return; this.at = this.now; this.on = false; clearInterval(this.k); this.out.gain.setTargetAtTime(0, this.c.currentTime, .04); const r = this.r; setTimeout(() => r?.disconnect(), 300); }
    seek(s) { this.at = Math.max(0, Math.min(this.long - 1, s)); if (this.on) { const r = this.r; r.gain.setTargetAtTime(0, this.c.currentTime, .03); setTimeout(() => r.disconnect(), 250); clearInterval(this.k); this.start(); } }
    start() {
      const c = this.c; this.r = c.createGain(); this.r.connect(this.out); this.t0 = c.currentTime + .06; this.out.gain.setTargetAtTime(this.v, c.currentTime, .08);
      const room_ = room(c, this.r); let n = Math.floor(this.at / BAR), t = this.t0 - (this.at % BAR);
      const more = () => { while (t < c.currentTime + .9) { if (t > c.currentTime - .01) bar(c, room_, n, t); else bar(c, room_, n, this.t0); n++; t += BAR; } };
      more(); this.k = setInterval(more, 250);
    }
  }
  window.Tune = Object.assign(Tune, { bar, room, BAR });
})();
