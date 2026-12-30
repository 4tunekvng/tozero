// The tree: where everything sits, the camera that flies through it, and how it is drawn.
// A node is {id, kind, icon, name, state, kids}. This file knows nothing about hunger.
import { still, hue } from './app.js';

const SIZE = { root: 0, cause: 13, idea: 15, part: 1.5, leaf: 3.1, bud: 6 };
const INK = '#15181d', BARK = '#3f342c', FONT = '"Hanken Grotesk",sans-serif', TINT = { stands: '47,122,80', broke: '168,62,42', disputed: '185,95,30' };
export const TONE = { stands: '#1f7a4d', changed: '#8f6210', fresh: '#8f6210', disputed: '#b35c1e', broke: '#a83e2a', none: '#6d7a70', proof: '#2f7a50', worry: '#b98a2e', small: '#93a886' };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), ease = t => 1 - (1 - t) ** 3;

/* Each node gets a circle of its own with its children on a ring inside it, open towards where it hangs.
   Every level looks the same, so whatever you fly to, you see one thing in the middle and what belongs to it around it. */
function measure(n) {
  n.size = n.kind === 'leaf' && n.up?.kind === 'cause' ? 6 : n.kind === 'bud' ? 7 : SIZE[n.kind]; n.kids.forEach(measure);
  if (!n.kids.length) { n.ring = 0; n.r = n.size + 1.6; return; }
  /* A crowded branch fills rings from the inside out, so a thousand ideas are still a crown and not a wheel. */
  if (n.kind === 'cause' && n.kids.length > 14 || n.kind === 'root') {
    const wide = Math.max(...n.kids.map(k => k.r)) + 2, all = [...n.kids]; let R = n.size + wide;
    while (all.length) { const step = 2 * Math.asin(Math.min(1, wide / R)), fit = Math.max(1, Math.floor(Math.PI * 1.72 / step)), row = all.splice(0, fit); row.forEach((k, i) => { k.turn = (i - (row.length - 1) / 2) * step; k.far = R; }); n.r = R + wide + 3; R += wide * 1.8; }
    n.ring = 0; return;
  }
  /* A crowd of leaves sits in two rows, or one busy question would blow its idea up. */
  const rows = n.kind === 'part' && n.kids.length > 6 ? 2 : 1, gap = { cause: 2.5, idea: 1.6, part: .9 }[n.kind] ?? 2, big = Math.max(...n.kids.map(k => k.r)), open = n.kind === 'cause' ? Math.PI * 1.72 : Math.PI * 1.62;
  const span = R => n.kids.reduce((s, k) => s + 2 * Math.asin(Math.min(1, (k.r + gap) / rows / R)), 0);
  let lo = n.size + big + gap, hi = lo * 60; if (span(lo) <= open) hi = lo; else for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; span(m) > open ? lo = m : hi = m; }
  const step = rows > 1 ? big * 1.9 : 0; n.ring = hi; n.r = hi + step + big + (n.kind === 'cause' ? 3 : 1);
  const used = span(hi), spare = (open - used) / n.kids.length; let a = -open / 2;
  for (const k of n.kids) { const w = 2 * Math.asin(Math.min(1, (k.r + gap) / rows / hi)) + spare; k.turn = a + w / 2; a += w; }
  n.kids.forEach((k, i) => k.far = i % rows * step);
}
function settle(n, x, y, dir) { let h = 7; for (const c of n.id) h = (h * 31 + c.charCodeAt(0)) % 997; n.lean = (h % 100 / 100 - .5) * 1.1; n.tint = (h % 37 / 37 - .5) * .34; n.x = x; n.y = y; n.dir = dir; for (const k of n.kids) settle(k, x + Math.cos(dir + k.turn) * (n.ring + (k.far || 0)), y + Math.sin(dir + k.turn) * (n.ring + (k.far || 0)), dir + k.turn); }
/* The branches share the space above the trunk, wide on a wide screen and tall on a tall one. */
export function layout(root, aspect) {
  root.kids.forEach(measure); root.size = 0; const k = root.kids, n = k.length; if (!n) { root.x = root.y = 0; root.r = 60; root.box = [-70, -70, 70, 20]; return; }
  const area = k.reduce((s, c) => s + (c.r * 2.08) ** 2, 0), H = Math.sqrt(area / clamp(aspect, .45, 2.6)), W = H * clamp(aspect, .45, 2.6);
  k.forEach((c, i) => { const t = n === 1 ? 0 : (i / (n - 1) * 2 - 1); c.x = t * W * .5; c.y = -H * .55 * Math.cos(t * 1.2) + (i % 2 ? H * .22 : -H * .12) * (aspect < 1.6 ? 1.5 : 1); });
  for (let s = 0; s < 500; s++) {
    for (const c of k) { c.x *= 1 - .004 / clamp(aspect, .5, 2); c.y += (-H * .5 - c.y) * .004 * clamp(aspect, .5, 2); }
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) { const a = k[i], b = k[j], dx = b.x - a.x || .01, dy = b.y - a.y || .01, d = Math.hypot(dx, dy), o = a.r + b.r + 4 - d; if (o > 0) { const p = o / d / 2; a.x -= dx * p; a.y -= dy * p; b.x += dx * p; b.y += dy * p; } }
  }
  const low = Math.max(...k.map(c => c.y + c.r)), trunk = Math.max(46, Math.min(90, H * .22)); for (const c of k) c.y -= low + trunk * (k.some(c => c.kind === 'cause') ? .35 : 1.05); root.girth = n > 3 ? 1 : .3 + n * .12;
  root.x = 0; root.y = 0; root.fork = -trunk;
  for (const c of k) settle(c, c.x, c.y, Math.atan2(c.y - root.fork * 1.4, c.x));
  const x0 = Math.min(...k.map(c => c.x - c.r)), x1 = Math.max(...k.map(c => c.x + c.r)), y0 = Math.min(...k.map(c => c.y - c.r)); root.box = [x0, y0, x1, 34]; root.r = Math.hypot(x1 - x0, y0) / 2; root.girth *= Math.max(1, (x1 - x0) / 1100);
}

export class Tree {
  constructor(box, { pick, pad, avoid }) {
    this.box = box; this.pick = pick; this.pad = pad; this.avoid = avoid; this.c = document.createElement('canvas'); this.c.tabIndex = 0; this.c.setAttribute('role', 'application'); this.c.setAttribute('aria-label', 'The tree. Arrow keys: down goes in, up goes back, left and right go to the next one.');
    this.names = document.createElement('div'); this.names.className = 'names'; this.names.setAttribute('aria-hidden', 'true'); box.append(this.c, this.names); this.g = this.c.getContext('2d');
    this.cam = { x: 0, y: -100, k: 1 }; this.tags = new Map(); this.folk = []; this.time = Infinity; this.hands(); new ResizeObserver(() => this.fit()).observe(box);
  }
  plant(root) { this.root = root; this.all = []; const walk = (n, up) => { n.up = up; this.all.push(n); n.kids.forEach(k => walk(k, n)); }; walk(root, null); this.byId = new Map(this.all.map(n => [n.id, n])); this.focus = root; this.aspect = null; this.fit(true); }
  fit(jump) {
    const W = this.box.clientWidth, H = this.box.clientHeight, d = Math.min(2, devicePixelRatio || 1); if (!W || !this.root) return;
    this.W = W; this.H = H; this.c.width = W * d; this.c.height = H * d; this.d = d; const v = this.view(), a = (v[2] - v[0]) / (v[3] - v[1]); if (a !== this.aspect) { this.aspect = a; layout(this.root, a * 1.08); } this.stopFly?.(); this.cam = this.aim(this.focus); this.draw();
  }
  view() { return this.pad(this.W, this.H); }
  aim(n) {
    const [l, t, r, b] = this.view(), w = r - l, h = b - t; let x, y, k;
    if (n === this.root) { const [x0, y0, x1, y1] = n.box; k = Math.min(w / (x1 - x0), h / (y1 - y0), 2.4); x = (x0 + x1) / 2; y = (y0 + y1) / 2; }
    else { const one = n.kids.length ? n : n.up === this.root ? n : n.up, m = one.kids.length ? one.r + (one.kind === 'part' ? 7 : one.kind === 'idea' ? 3 : 0) : one.r * 5; k = Math.min(w, h) / 2 / m; x = one.x; y = one.y; if (one !== n) { k = Math.min(k * 1.15, 26); x += (n.x - x) * .35; y += (n.y - y) * .35; } k = Math.min(k, 26); }
    return { x: x - ((l + r) / 2 - this.W / 2) / k, y: y - ((t + b) / 2 - this.H / 2) / k, k };
  }
  go(n, ms = 900) { this.focus = n; this.fly(this.aim(n), ms); }
  /* The camera backs off a little, crosses over, then comes in. */
  fly(to, ms = 900) {
    this.stopFly?.(); const a = { ...this.cam }; if (still || !ms) { this.cam = to; this.draw(); return; }
    const far = Math.hypot(to.x - a.x, to.y - a.y) * Math.min(a.k, to.k) / this.W, dip = clamp(far * .5, 0, 1.1), t0 = performance.now(); let on = true; this.stopFly = () => on = false;
    const go = t => { if (!on) return; const u = clamp((t - t0) / ms, 0, 1), e = u < .5 ? 4 * u ** 3 : 1 - (-2 * u + 2) ** 3 / 2, k = Math.exp(Math.log(a.k) + (Math.log(to.k) - Math.log(a.k)) * e - dip * Math.sin(Math.PI * e)), f = Math.abs(to.k - a.k) < 1e-3 * a.k ? e : (1 / Math.exp(Math.log(a.k) + (Math.log(to.k) - Math.log(a.k)) * e) - 1 / a.k) / (1 / to.k - 1 / a.k);
      this.cam = { k, x: a.x + (to.x - a.x) * f, y: a.y + (to.y - a.y) * f }; this.draw(); if (u < 1) requestAnimationFrame(go); };
    requestAnimationFrame(go);
  }
  zoom(by, sx = null, sy = null, ms = 0) {
    const v = this.view(); sx ??= (v[0] + v[2]) / 2; sy ??= (v[1] + v[3]) / 2; const c = this.cam, lo = this.aim(this.root).k * .6, k = clamp(c.k * by, lo, 60), wx = c.x + (sx - this.W / 2) / c.k, wy = c.y + (sy - this.H / 2) / c.k, to = { k, x: wx - (sx - this.W / 2) / k, y: wy - (sy - this.H / 2) / k };
    if (ms) this.fly(to, ms); else { this.stopFly?.(); this.cam = to; this.draw(); }
  }
  at(n) { return [(n.x - this.cam.x) * this.cam.k + this.W / 2, (n.y - this.cam.y) * this.cam.k + this.H / 2]; }
  /* What is under a finger: a node if one is close, or else the smallest puff that is big enough to aim at. */
  under(sx, sy, reach = 16) {
    for (const [n, l, t, r, b] of this.signs || []) if (sx >= l && sx <= r && sy >= t - 3 && sy <= b + 3) return n;
    for (const f of this.folk) if (f.at && f.at[2] >= 8 && Math.hypot(sx - f.at[0], sy - f.at[1]) < f.at[2] + 3) return { face: f };
    let best = null, near = Infinity; for (const n of this.all) { if (n === this.root || !this.grown(n)) continue; const r = this.rad(n); if (r < 3.5 || this.near(n) < .4) continue; const [x, y] = this.at(n), d = Math.hypot(x - sx, y - sy) - r; if (d < Math.min(reach, r + 4) && d < near) { near = d; best = n; } } if (best) return best;
    let n = this.root, ok = null; for (;;) { const k = n.kids.find(k => { const [x, y] = this.at(k); return k.r * this.cam.k > 26 && Math.hypot(x - sx, y - sy) < k.r * this.cam.k; }); if (!k) break; ok = n = k; } if (ok) return ok;
    const [x, y] = this.at(this.root); return Math.abs(sx - x) < 90 && sy > y - 60 && sy < y + 60 ? this.root : null;
  }
  hands() {
    const c = this.c, pts = new Map(); let moved = 0, start = null, last = 0;
    c.addEventListener('pointerdown', e => { c.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.offsetX, e.offsetY]); if (pts.size === 1) { moved = 0; start = [e.offsetX, e.offsetY]; } else moved = 99; });
    c.addEventListener('pointermove', e => {
      const was = pts.get(e.pointerId); if (!was) { if (e.pointerType === 'mouse') { const n = this.under(e.offsetX, e.offsetY), o = n?.face ? null : n; c.style.cursor = n ? 'pointer' : 'grab'; if (o !== this.over) { this.over = o; this.draw(); } } return; }
      const now = [e.offsetX, e.offsetY]; if (pts.size === 1) { moved = Math.max(moved, Math.hypot(now[0] - start[0], now[1] - start[1])); if (moved > 6) { this.stopFly?.(); this.cam.x -= (now[0] - was[0]) / this.cam.k; this.cam.y -= (now[1] - was[1]) / this.cam.k; this.keep(); this.draw(); } }
      else if (pts.size === 2) { const other = [...pts].find(([i]) => i !== e.pointerId)[1], d0 = Math.hypot(was[0] - other[0], was[1] - other[1]), d1 = Math.hypot(now[0] - other[0], now[1] - other[1]); this.zoom(d1 / Math.max(8, d0), (now[0] + other[0]) / 2, (now[1] + other[1]) / 2); }
      pts.set(e.pointerId, now);
    });
    const up = e => { if (!pts.delete(e.pointerId) || e.type !== 'pointerup' || moved > 6 || pts.size) return; const n = this.under(e.offsetX, e.offsetY, e.pointerType === 'mouse' ? 12 : 22); if (n) this.pick(n); else if (performance.now() - last < 350) this.zoom(2, e.offsetX, e.offsetY, 350); last = performance.now(); };
    c.addEventListener('pointerup', up); c.addEventListener('pointercancel', up); c.addEventListener('pointerleave', () => { if (this.over) { this.over = null; this.draw(); } });
    c.addEventListener('wheel', e => { e.preventDefault(); if (e.ctrlKey || Math.abs(e.deltaY) > 3 && !e.shiftKey) this.zoom(Math.exp(-clamp(e.deltaY, -60, 60) * (e.ctrlKey ? .012 : .004)), e.offsetX, e.offsetY); }, { passive: false });
    c.addEventListener('keydown', e => { const n = this.focus, s = n.up?.kids || [n], i = s.indexOf(n), to = { ArrowDown: n.kids[0], Enter: n.kids[0], ArrowUp: n.up, ArrowRight: s[(i + 1) % s.length], ArrowLeft: s[(i - 1 + s.length) % s.length] }[e.key]; if (to) { e.preventDefault(); this.pick(to); } else if (e.key === '+' || e.key === '=') this.zoom(1.5, null, null, 250); else if (e.key === '-') this.zoom(1 / 1.5, null, null, 250); });
  }
  keep() { const [x0, y0, x1, y1] = this.root.box; this.cam.x = clamp(this.cam.x, x0, x1); this.cam.y = clamp(this.cam.y, y0, y1); }
  /* While the tree is growing, a node is as big as the time since it was added. */
  grown(n) { return this.time === Infinity ? 1 : n.born == null ? 1 : clamp((this.time - n.born) / 1.6 + .02, 0, 1) * (this.time >= n.born); }
  stateOf(n) { return this.time === Infinity ? n.state : n.states?.findLast(s => s[0] <= this.time)?.[1] ?? (n.states ? 'fresh' : n.state); }
  /* From afar an idea is a dot. As you come closer it opens to its full size. */
  rad(n) { const r = n.size * this.cam.k, R = n.r * this.cam.k; if (n.kind !== 'idea') return n.kind === 'part' ? Math.min(r, 9) : n.kind === 'cause' ? Math.min(r, 12) : r; const dot = Math.max(n.rank ? 7.5 : 4.5, Math.min(r, n.rank ? 12 : 7)); return dot + (Math.max(r, dot) - dot) * clamp((R - 70) / 80, 0, 1); }
  /* Questions and leaves fade in as you come closer, so the whole tree stays calm. */
  near(n) { const i = n.kind === 'part' ? n.up : n.kind === 'leaf' && n.up.kind === 'part' ? n.up.up : null; return i ? 1 : n.kind === 'bud' || n.kind === 'leaf' ? clamp((n.up.r * this.cam.k - 130) / 80, n.kind === 'bud' ? n.up === this.root ? 1 : 0 : .85, 1) : 1; }
  draw() { if (!this.wait) { this.wait = true; requestAnimationFrame(() => { this.wait = false; this.paint(); }); } }
  paint() {
    const { g, W, H, d, cam, root } = this; if (!root || !W) return; const k = cam.k; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
    const X = x => (x - cam.x) * k + W / 2, Y = y => (y - cam.y) * k + H / 2, seen = n => { const x = X(n.x), y = Y(n.y), r = n.r * k + 40; return x > -r && x < W + r && y > -r && y < H + r; };
    // the ground is one line that fades out
    const fat = root.girth || .4, gy = Y(7), far = Math.max(W * .42, 420 * k * Math.max(1, fat)), line = g.createLinearGradient(X(0) - far, 0, X(0) + far, 0); line.addColorStop(0, 'rgba(63,52,44,0)'); line.addColorStop(.5, 'rgba(63,52,44,.5)'); line.addColorStop(1, 'rgba(63,52,44,0)'); g.strokeStyle = line; g.lineWidth = 1.2; g.beginPath(); g.moveTo(X(0) - far, gy); g.lineTo(X(0) + far, gy); g.stroke();
    const disc = (n, r, rgb, a) => { const x = X(n.x), y = Y(n.y), R = Math.max(1, r * k), f = g.createRadialGradient(x, y, R * .1, x, y, R); f.addColorStop(0, `rgba(${rgb},${a})`); f.addColorStop(.7, `rgba(${rgb},${a * .55})`); f.addColorStop(1, `rgba(${rgb},0)`); g.fillStyle = f; g.beginPath(); g.arc(X(n.x), Y(n.y), Math.max(0, r * k), 0, 7); g.fill(); };
    const limb = (a, b, w0, w1, x0 = a.x, y0 = a.y, cx, cy) => { const t = ease(Math.min(1, this.grown(b) * 1.8)); if (!t) return; const qx = X(cx ?? (x0 + b.x) / 2), qy = Y(cy ?? (y0 + b.y) / 2), ax = X(x0), ay = Y(y0), bx = X(b.x), by = Y(b.y); if (w0 * k < 5) { g.lineWidth = Math.max(.7, (w0 + w1) / 2 * k); g.strokeStyle = BARK; g.beginPath(); g.moveTo(ax, ay); g.quadraticCurveTo(ax + (qx - ax) * t, ay + (qy - ay) * t, ax + (bx - ax) * t, ay + (by - ay) * t); g.stroke(); return; }
      const L = [], R = [], N = 18; for (let i = 0; i <= N; i++) { const u = i / N * t, v = 1 - u, px = v * v * ax + 2 * v * u * qx + u * u * bx, py = v * v * ay + 2 * v * u * qy + u * u * by; let tx = 2 * v * (qx - ax) + 2 * u * (bx - qx), ty = 2 * v * (qy - ay) + 2 * u * (by - qy); const l = Math.hypot(tx, ty) || 1, w = (w0 + (w1 - w0) * u) * k / 2; tx /= l; ty /= l; L.push([px - ty * w, py + tx * w]); R.push([px + ty * w, py - tx * w]); } g.fillStyle = BARK; g.beginPath(); [...L, ...R.reverse()].forEach((p, i) => i ? g.lineTo(...p) : g.moveTo(...p)); g.fill(); };
    const inside = [];
    const bloom = n => ease(clamp((this.grown(n) - .45) / .55, 0, 1));
    for (const c of root.kids) { const t = bloom(c); if (!t) continue; if (seen(c)) disc(c, c.r * 1.12 * t, TINT[this.stateOf(c)] || TINT.stands, c.kind === 'bud' ? 0 : .13 * clamp(1.5 - c.r * k / 700, .3, 1)); }
    // trunk and branches
    const many = root.kids.length; g.fillStyle = BARK; g.beginPath(); g.moveTo(X(-17 * fat), Y(9)); g.quadraticCurveTo(X(-8 * fat), Y(0), X(-7.5 * fat), Y(root.fork ?? -40)); g.lineTo(X(7.5 * fat), Y(root.fork ?? -40)); g.quadraticCurveTo(X(8 * fat), Y(0), X(17 * fat), Y(9)); g.fill();
    for (const c of root.kids) limb(root, c, clamp(20 - many, 7, 15) * fat, 5 * fat, 0, root.fork + 3, c.x * .18, (root.fork + c.y) * .56);
    for (const c of root.kids) for (const n of [c, ...c.kids]) { if (n.kind !== 'idea' || !seen(n)) continue; const t = bloom(n); if (t) disc(n, n.r * 1.15 * t, TINT[this.stateOf(n)] || TINT.stands, .15 * clamp(1.5 - n.r * k / 400, .35, 1)); }
    for (const n of this.all) { if (n === root || n.up === root && n.kind === 'cause' ? !seen(n) : !seen(n.up || n)) continue; if (n === root || !this.grown(n) || (n.kind === 'part' ? n : n.kind === 'leaf' && n.up.kind === 'part' ? n.up : root).r * k < 1.5 && (n.kind === 'part' || n.kind === 'leaf')) continue; g.globalAlpha = this.near(n); if (n.up !== root) limb(n.up, n, { cause: 3.6, idea: 1.1, part: .42 }[n.up.kind] || 1, { cause: 1.5, idea: .55, part: .2 }[n.up.kind] || .5); inside.push(n); } g.globalAlpha = 1;
    // the nodes
    for (const n of inside.reverse()) {
      const t = bloom(n), r = this.rad(n) * t, x = X(n.x), y = Y(n.y); if (r < .6 || x < -r || x > W + r || y < -r || y > H + r) continue; g.globalAlpha = this.near(n); const state = n.kind === 'idea' || n.kind === 'leaf' ? this.stateOf(n) : 'none', hot = n === this.focus || n === this.over;
      if (n.kind === 'leaf') { leaf(g, x, y, r * 1.55, n.dir + n.lean, TONE[state] || TONE.none, n.tint, hot); continue; }
      if (n.kind === 'cause' || n.kind === 'part') { g.fillStyle = BARK; g.beginPath(); g.arc(x, y, Math.max(1.1, r), 0, 7); g.fill(); if (hot) { g.strokeStyle = INK; g.lineWidth = 2; g.beginPath(); g.arc(x, y, r + 5, 0, 7); g.stroke(); } continue; }
      if (n.kind === 'bud') { g.strokeStyle = hot ? INK : '#6d7a70'; g.lineWidth = hot ? 2 : 1.4; g.fillStyle = '#fff'; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.setLineDash([3, 3]); g.stroke(); g.setLineDash([]); const m = r * .4; g.beginPath(); g.moveTo(x - m, y); g.lineTo(x + m, y); g.moveTo(x, y - m); g.lineTo(x, y + m); g.stroke(); continue; }
      /* An idea is a plain dot from afar. Close up it opens and shows the one number that speaks for it. */
      const open = clamp((r - 44) / 4, 0, 1), tone = TONE[state] || TONE.none; g.fillStyle = tone; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
      if (open) { g.globalAlpha *= open; g.fillStyle = '#fff'; g.beginPath(); g.arc(x, y, r - Math.max(2.5, r * .045), 0, 7); g.fill(); const [a, b] = n.big || [n.name, '']; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = INK; const fit = (t, w, top, bold) => { g.font = `${bold} ${top}px ${FONT}`; const m = g.measureText(t).width; const px = Math.min(top, top * w / m); g.font = `${bold} ${px}px ${FONT}`; return px; }; fit(a, r * 1.5, r * .44, 800); g.fillText(a, x, y - (b ? r * .06 : 0)); if (b) { g.fillStyle = '#565d6b'; fit(b, r * 1.5, r * .2, 600); g.fillText(b, x, y + r * .32); } }
      else if (n.rank && r > 7 && r < 24) { g.fillStyle = '#fff'; g.font = `800 ${r * 1.15}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(n.rank, x, y + r * .06); }
      if (hot) { g.strokeStyle = INK; g.lineWidth = 2; g.beginPath(); g.arc(x, y, r + 4, 0, 7); g.stroke(); }
    }
    g.globalAlpha = 1; this.people(X, Y); this.label();
  }
  /* The agents. At work: a pointer with a name. Finished: a small seal with initials, seen up close. */
  people(X, Y) {
    const { g } = this, byNode = new Map(); for (const f of this.folk) { const n = this.byId.get(f.on); f.at = null; if (!n || !this.grown(n)) continue; const list = byNode.get(n) || byNode.set(n, []).get(n); list.push(f); }
    const now = performance.now(); let moving = false; this.shout = [];
    for (const [n, list] of byNode) list.slice(0, 6).forEach((f, i) => {
      const r = this.rad(n), nx = X(n.x), ny = Y(n.y); if (nx < -200 || ny < -200 || nx > this.W + 200 || ny > this.H + 200) return;
      if (!f.awake) { const s = n.kind === 'idea' ? clamp(r * .19, 0, 19) : 0; if (s < 8) return; const a = -Math.PI / 2 + (i - (Math.min(6, list.length) - 1) / 2) * .46, x = nx + Math.cos(a) * r, y = ny + Math.sin(a) * r; f.at = [x, y, s]; seal(g, x, y, s, hue(f.who), f.mark || ''); return; }
      const drift = still ? 0 : now / 700 + i * 2, x = nx + r * .5 + 5 + Math.cos(drift) * 3 + i * 14, y = ny + r * .4 + 4 + Math.sin(drift * 1.3) * 3 + i * 10; moving ||= !still; f.at = [x + 8, y + 9, 12]; pointer(g, x, y, hue(f.who));
      if (f.says) { g.font = `650 14px ${FONT}`; g.textAlign = 'left'; g.textBaseline = 'middle'; const w = g.measureText(f.says).width + 18, bx = x + 16 + w > this.view()[2] ? x - w - 4 : x + 16, by = y + 26; this.shout.push([bx, by - 14, bx + w, by + 14, null]); g.fillStyle = hue(f.who); g.beginPath(); g.roundRect(bx, by - 14, w, 28, 7); g.fill(); g.fillStyle = '#fff'; g.fillText(f.says, bx + 9, by + 1); }
    });
    clearTimeout(this.nod); if (moving) this.nod = setTimeout(() => this.draw(), 33);
  }
  /* Names go where there is room and never on top of a face, a leaf or each other. The branches come
     first and always get a name; an idea goes without one only when nothing near it is free. */
  label() {
    const k = this.cam.k, v = this.view(), keep = new Set(), order = [], solid = [], taken = [...this.avoid?.() || [], ...this.shout], F = this.focus, near = new Set([F, ...F.kids || []]);
    for (const n of this.all) {
      if (n === this.root || this.grown(n) < .9 || n === F && n.kind === 'idea' && this.W < 700) continue; const r = this.rad(n), [x, y] = this.at(n); if (this.near(n) < .5 || x < -60 || x > this.W + 60 || y < -40 || y > this.H + 20) continue;
      if (r > 3.5) solid.push([x - r * .85, y - r * .85, x + r * .85, y + r * .85, n]);
      if (n.kind === 'leaf' && n !== F && n !== this.over && !(n.up.kind === 'cause' && n.up === F && this.W > 700) || n.kind === 'bud' && !near.has(n) && F !== n.up) continue;
      if ((n.kind === 'idea' ? n.r * k * .1 : r) < { cause: 2, idea: 3, part: n.up === F ? 1.5 : 3.5, leaf: 9, bud: 9 }[n.kind]) continue;
      order.push([n === this.over && n.kind === 'leaf' ? 20 : n === F ? -2 : n.kind === 'cause' ? 0 : (near.has(n) ? 1 : 10) + { idea: 2, part: 3, leaf: 5, bud: 4 }[n.kind], n, x, y, r]);
    }
    for (const f of this.folk) if (f.at) { const [x, y, s] = f.at; solid.push([x - s, y - s, x + s, y + s, null]); }
    order.sort((a, b) => a[0] - b[0] || a[3] - b[3]); this.signs = [];
    const hit = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    for (const [, n, x, y, r] of order) {
      let t = this.tags.get(n); if (!t) { t = document.createElement('div'); t.className = 'name ' + n.kind; t.textContent = n.name; this.names.append(t); this.tags.set(n, t); t.w = 0; }
      /* The result joins the name for the strongest ideas, and for the rest once you are close enough to read it. */
      const full = !!n.big && r < 44 && (!!n.rank && this.W > 1250 || n.r * k > 74); if (full !== !!t.full) { t.full = full; t.w = 0; t.style.width = ''; t.textContent = n.name; if (full) { const b = document.createElement('b'), i = document.createElement('i'); b.textContent = n.big[0]; i.textContent = n.big[1]; t.append(b, i); } }
      if (!t.w) { t.hidden = false; const q = document.createRange(); q.selectNodeContents(t); const pad = 2 * parseFloat(getComputedStyle(t).paddingLeft); t.style.width = Math.ceil(q.getBoundingClientRect().width + pad + 1) + 'px'; t.w = t.offsetWidth; t.h = t.offsetHeight; }
      const w = t.w, h = t.h, must = n === F || n === this.over && n.kind === 'leaf' || n.kind === 'cause' && F === this.root && this.W > 350 || n.rank && F === this.root && this.W > 700, far = n.kind === 'cause' ? 22 : 4; let best = null, cost = Infinity;
      for (const gap of n.kind === 'cause' && this.W < 700 ? [2] : [3, 12, 26, 44]) { for (const [dx, dy] of [...n.kind === 'cause' && this.W < 360 ? [[0, 0]] : [], [0, 1], [0, -1], [1, 0], [-1, 0], [.8, .8], [-.8, .8], [.8, -.8], [-.8, -.8]]) {
        const cx = x + dx * (r + gap + w / 2), cy = y + dy * (r + gap + h / 2), a = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]; if (a[0] < 2 || a[1] < v[1] - 14 || a[2] > this.W - 2 || a[3] > this.H - 2) continue;
        let c = gap * far; for (const q of taken) c += hit(a, q) * 6; for (const q of solid) if (q[4] !== n || dx || dy) c += hit(a, q) * (q[4] && q[4].kind === 'leaf' ? 1 : /idea|cause/.test(q[4]?.kind) ? n.kind === 'cause' ? 30 : 6 : 2); if (!dx && !dy) c = c * .25 + 1; if (c < cost) { cost = c; best = a; }
      } if (cost <= gap * far) break; }
      if (!best || cost > (must ? Infinity : n.kind === 'idea' ? w * h * 1.1 : w * h * .25)) continue;
      taken.push([best[0] - 2, best[1] - 1, best[2] + 2, best[3] + 1]); this.signs.push([n, ...best]); keep.add(n); t.style.transform = `translate(${best[0].toFixed(1)}px,${best[1].toFixed(1)}px)`; t.classList.toggle('hot', n === F || n === this.over);
    }
    for (const [n, t] of this.tags) { if (keep.has(n)) t.hidden = false; else if (this.tags.size > 500) { t.remove(); this.tags.delete(n); } else t.hidden = true; }
  }
  clear() { this.names.textContent = ''; this.tags.clear(); }
}
/* A real leaf: a pointed blade and a midrib, a little lighter or darker than its neighbours. */
function leaf(g, x, y, r, dir, tone, tint, hot) {
  if (r < 3) { g.fillStyle = tone; const c = Math.cos(dir) * r, d = Math.sin(dir) * r; g.beginPath(); g.moveTo(x - c, y - d); g.lineTo(x - d * .5, y + c * .5); g.lineTo(x + c, y + d); g.lineTo(x + d * .5, y - c * .5); g.fill(); return; }
  g.save(); g.translate(x, y); g.rotate(dir); g.fillStyle = tone; g.beginPath(); g.moveTo(-r, 0); g.bezierCurveTo(-r * .45, -r * .72, r * .45, -r * .62, r * 1.1, 0); g.bezierCurveTo(r * .45, r * .62, -r * .45, r * .72, -r, 0); g.fill(); g.fillStyle = tint > 0 ? `rgba(255,255,255,${tint})` : `rgba(20,30,20,${-tint})`; g.fill();
  if (r > 7) { g.strokeStyle = 'rgba(255,255,255,.55)'; g.lineWidth = Math.max(.7, r * .05); g.beginPath(); g.moveTo(-r, 0); g.lineTo(r * .85, 0); if (r > 16) for (const u of [-.45, -.1, .25]) for (const v of [-1, 1]) { g.moveTo(u * r, 0); g.lineTo((u + .26) * r, v * r * .3); } g.stroke(); }
  if (hot) { g.strokeStyle = INK; g.lineWidth = 2; g.beginPath(); g.moveTo(-r - 3, 0); g.bezierCurveTo(-r * .45, -r * .72 - 4, r * .45, -r * .62 - 4, r * 1.1 + 4, 0); g.bezierCurveTo(r * .45, r * .62 + 4, -r * .45, r * .72 + 4, -r - 3, 0); g.stroke(); }
  g.restore();
}
function seal(g, x, y, s, colour, mark) { g.fillStyle = colour; g.beginPath(); g.arc(x, y, s, 0, 7); g.fill(); g.lineWidth = Math.max(1.5, s * .13); g.strokeStyle = '#fff'; g.stroke(); g.fillStyle = '#fff'; g.font = `700 ${s * .82}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(mark, x, y + s * .05); }
function pointer(g, x, y, colour) { g.fillStyle = colour; g.strokeStyle = '#fff'; g.lineWidth = 1.8; g.lineJoin = 'round'; g.beginPath(); g.moveTo(x, y); g.lineTo(x + 17, y + 9); g.lineTo(x + 9.5, y + 11); g.lineTo(x + 5.5, y + 18.5); g.closePath(); g.fill(); g.stroke(); }
