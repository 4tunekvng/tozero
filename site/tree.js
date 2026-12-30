// The tree: where everything sits, the camera that flies through it, and how it is drawn.
// A node is {id, kind, icon, name, state, kids}. This file knows nothing about hunger.
import { still, hue } from './app.js';

const SIZE = { root: 0, cause: 26, idea: 20, part: 4.6, leaf: 2.1, bud: 9 };
const INK = '#17202e', BARK = '#6b4a36', PUFF = { stands: '#bfe6c6', changed: '#fbe6a2', fresh: '#fbe6a2', disputed: '#f6d9b0', broke: '#e6d5cd', none: '#d5ecd9' };
export const TONE = { stands: '#17914f', changed: '#d99400', fresh: '#d99400', disputed: '#d2691e', broke: '#c43d2b', none: '#7d9a86', proof: '#2f6fd0', worry: '#3c4657', small: '#8a94a3' };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), ease = t => 1 - (1 - t) ** 3;

/* Each node gets a circle of its own with its children on a ring inside it, open towards where it hangs.
   Every level looks the same, so whatever you fly to, you see one thing in the middle and what belongs to it around it. */
function measure(n) {
  n.size = n.kind === 'leaf' && n.up?.kind === 'cause' ? 8 : n.kind === 'bud' ? 12 : SIZE[n.kind]; n.kids.forEach(measure);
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
function settle(n, x, y, dir) { n.x = x; n.y = y; n.dir = dir; for (const k of n.kids) settle(k, x + Math.cos(dir + k.turn) * (n.ring + (k.far || 0)), y + Math.sin(dir + k.turn) * (n.ring + (k.far || 0)), dir + k.turn); }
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
  /* On a small picture an idea is drawn bigger than its place in the plan, so its face and icon can still be seen. */
  rad(n) { const r = n.size * this.cam.k; return n.kind === 'idea' ? Math.max(r, Math.min(18, n.r * this.cam.k * .44)) : n.kind === 'cause' ? Math.max(r, Math.min(15, n.r * this.cam.k * .2)) : r; }
  /* Questions and leaves fade in as you come closer, so the whole tree stays calm. */
  near(n) { const i = n.kind === 'part' ? n.up : n.kind === 'leaf' && n.up.kind === 'part' ? n.up.up : null; return i ? clamp((i.r * this.cam.k - 45) / 70, .22, 1) : n.kind === 'bud' || n.kind === 'leaf' ? clamp((n.up.r * this.cam.k - 130) / 80, n.kind === 'bud' && n.up === this.root ? 1 : .22, 1) : 1; }
  draw() { if (!this.wait) { this.wait = true; requestAnimationFrame(() => { this.wait = false; this.paint(); }); } }
  paint() {
    const { g, W, H, d, cam, root } = this; if (!root || !W) return; const k = cam.k; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H);
    const X = x => (x - cam.x) * k + W / 2, Y = y => (y - cam.y) * k + H / 2, seen = n => { const x = X(n.x), y = Y(n.y), r = n.r * k + 40; return x > -r && x < W + r && y > -r && y < H + r; };
    // the ground
    const fat = root.girth || .4, gy = Y(6); g.fillStyle = '#d6e8c4'; g.beginPath(); g.ellipse(X(0), gy + 260 * k * Math.max(1, fat), 2200 * k * Math.max(1, fat), 262 * k * Math.max(1, fat), 0, 0, 7); g.fill(); if (gy < H) { g.beginPath(); g.rect(0, gy + 60 * k, W, H); g.fill(); }
    const disc = (n, r, fill) => { g.fillStyle = fill; g.beginPath(); g.arc(X(n.x), Y(n.y), Math.max(0, r * k), 0, 7); g.fill(); };
    const limb = (a, b, w0, w1, x0 = a.x, y0 = a.y, cx, cy) => { const t = ease(Math.min(1, this.grown(b) * 1.8)); if (!t) return; const qx = X(cx ?? (x0 + b.x) / 2), qy = Y(cy ?? (y0 + b.y) / 2), ax = X(x0), ay = Y(y0), bx = X(b.x), by = Y(b.y); if (w0 * k < 5) { g.lineWidth = Math.max(.7, (w0 + w1) / 2 * k); g.strokeStyle = BARK; g.beginPath(); g.moveTo(ax, ay); g.quadraticCurveTo(ax + (qx - ax) * t, ay + (qy - ay) * t, ax + (bx - ax) * t, ay + (by - ay) * t); g.stroke(); return; }
      const L = [], R = [], N = 18; for (let i = 0; i <= N; i++) { const u = i / N * t, v = 1 - u, px = v * v * ax + 2 * v * u * qx + u * u * bx, py = v * v * ay + 2 * v * u * qy + u * u * by; let tx = 2 * v * (qx - ax) + 2 * u * (bx - qx), ty = 2 * v * (qy - ay) + 2 * u * (by - qy); const l = Math.hypot(tx, ty) || 1, w = (w0 + (w1 - w0) * u) * k / 2; tx /= l; ty /= l; L.push([px - ty * w, py + tx * w]); R.push([px + ty * w, py - tx * w]); } g.fillStyle = BARK; g.beginPath(); [...L, ...R.reverse()].forEach((p, i) => i ? g.lineTo(...p) : g.moveTo(...p)); g.fill(); };
    const inside = [];
    const bloom = n => ease(clamp((this.grown(n) - .45) / .55, 0, 1));
    for (const c of root.kids) { const t = bloom(c); if (!t) continue; if (seen(c)) disc(c, c.r * t, c.kind === 'cause' ? '#e4f4e4' : c.kind === 'bud' ? '#eef3ea' : PUFF[this.stateOf(c)] || PUFF.none); }
    // trunk and branches
    const many = root.kids.length; g.fillStyle = BARK; g.beginPath(); g.moveTo(X(-17 * fat), Y(9)); g.quadraticCurveTo(X(-8 * fat), Y(0), X(-7.5 * fat), Y(root.fork ?? -40)); g.lineTo(X(7.5 * fat), Y(root.fork ?? -40)); g.quadraticCurveTo(X(8 * fat), Y(0), X(17 * fat), Y(9)); g.fill();
    for (const c of root.kids) limb(root, c, clamp(20 - many, 7, 15) * fat, 5 * fat, 0, root.fork + 3, c.x * .18, (root.fork + c.y) * .56);
    for (const c of root.kids) for (const n of [c, ...c.kids]) { if (n.kind !== 'idea' || !seen(n)) continue; const t = bloom(n); if (t) disc(n, n.r * t, PUFF[this.stateOf(n)]); }
    for (const n of this.all) { if (n === root || n.up === root && n.kind === 'cause' ? !seen(n) : !seen(n.up || n)) continue; if (n === root || !this.grown(n) || (n.kind === 'part' ? n : n.kind === 'leaf' && n.up.kind === 'part' ? n.up : root).r * k < 1.5 && (n.kind === 'part' || n.kind === 'leaf')) continue; g.globalAlpha = this.near(n); if (n.up !== root) limb(n.up, n, { cause: 4.4, idea: 1.3, part: .5 }[n.up.kind] || 1, { cause: 2.2, idea: .8, part: .3 }[n.up.kind] || .6); inside.push(n); } g.globalAlpha = 1;
    // the nodes
    for (const n of inside.reverse()) {
      const t = bloom(n), r = this.rad(n) * t, x = X(n.x), y = Y(n.y); if (r < .6 || x < -r || x > W + r || y < -r || y > H + r) continue; g.globalAlpha = this.near(n); const state = n.kind === 'idea' || n.kind === 'leaf' ? this.stateOf(n) : 'none', hot = n === this.focus || n === this.over;
      if (n.kind === 'leaf' && r < 15) { g.save(); g.translate(x, y); g.rotate(n.dir + .6); g.fillStyle = TONE[state] || TONE.none; g.beginPath(); g.ellipse(0, 0, r * 1.25, r * .72, 0, 0, 7); g.fill(); g.restore(); if (hot) { g.strokeStyle = INK; g.lineWidth = 2.5; g.beginPath(); g.arc(x, y, r * 1.5 + 2, 0, 7); g.stroke(); } continue; }
      g.fillStyle = '#fff'; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
      g.lineWidth = hot ? Math.max(3, r * .14) : Math.max(n.kind === 'part' ? .8 : 1.5, r * .1); g.strokeStyle = hot ? INK : n.kind === 'bud' ? '#5f7568' : TONE[n.kind === 'cause' ? 'none' : state] || TONE.none; if (n.kind === 'cause' && !hot) g.strokeStyle = BARK; g.setLineDash(n.kind === 'bud' ? [r * .35, r * .28] : []); g.beginPath(); g.arc(x, y, r, 0, 7); g.stroke(); g.setLineDash([]);
      if (n.kind === 'leaf') { const m = r * .42; g.strokeStyle = TONE[state] || TONE.none; g.lineWidth = Math.max(2, r * .17); g.lineCap = 'round'; g.beginPath(); if (state === 'proof') { g.moveTo(x - m, y + m * .1); g.lineTo(x - m * .25, y + m * .8); g.lineTo(x + m, y - m * .7); } else if (state === 'broke') { g.moveTo(x - m, y - m); g.lineTo(x + m, y + m); g.moveTo(x + m, y - m); g.lineTo(x - m, y + m); } else if (state === 'small' || state === 'none') { g.moveTo(x - m, y); g.lineTo(x + m, y); } else { g.moveTo(x, y - m * 1.2); g.lineTo(x, y + m * .3); g.moveTo(x, y + m * 1.15); g.lineTo(x, y + m * 1.16); } g.stroke(); g.lineCap = 'butt'; }
      if (r > 5.5 && n.icon) { g.font = `${r * (n.kind === 'bud' ? 1.3 : 1.05)}px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#4c6356'; g.fillText(n.icon, x, y + r * .06); }
    }
    g.globalAlpha = 1; this.people(X, Y); this.label();
  }
  /* The agents: round, with eyes. Closed eyes: finished. Open eyes: working now. */
  people(X, Y) {
    const { g } = this, k = this.cam.k, byNode = new Map(); for (const f of this.folk) { const n = this.byId.get(f.on); if (!n || !this.grown(n)) continue; f.at = null; const list = byNode.get(n) || byNode.set(n, []).get(n); list.push(f); }
    const now = performance.now(); let moving = false; this.shout = [];
    for (const [n, list] of byNode) list.slice(0, 6).forEach((f, i) => {
      const s = f.big ? (this.W > 700 ? 15 : 10) : clamp(this.rad(n) * .32, 0, 15); if (s < 2.4) return; const a = -Math.PI * .5 + (i - (Math.min(6, list.length) - 1) / 2) * .62, rr = this.rad(n) + s * .55, x = X(n.x) + Math.cos(a) * rr, bob = f.awake && !still ? Math.sin(now / 260 + i) * s * .16 : 0, y = Y(n.y) + Math.sin(a) * rr + bob; moving ||= f.awake && !still; f.at = [x, y, s]; if (x < -30 || y < -30 || x > this.W + 30 || y > this.H + 30) return;
      face(g, x, y, s, hue(f.who), f.awake);
      if (f.awake && f.says && s > 6) { const text = f.says; g.font = '650 14px "Hanken Grotesk",sans-serif'; g.textAlign = 'left'; g.textBaseline = 'middle'; const w = g.measureText(text).width + 20, bx = x + s + 5 + w > this.view()[2] ? x - s - 5 - w : x + s + 5; this.shout.push([bx, y - 15, bx + w, y + 15, null]); g.fillStyle = hue(f.who); g.beginPath(); g.roundRect(bx, y - 15, w, 30, 15); g.fill(); g.fillStyle = '#fff'; g.fillText(text, bx + 10, y + 1); }
    });
    clearTimeout(this.nod); if (moving) this.nod = setTimeout(() => this.draw(), 33);
  }
  /* Names go where there is room and never on top of a face, a leaf or each other. The branches come
     first and always get a name; an idea goes without one only when nothing near it is free. */
  label() {
    const k = this.cam.k, v = this.view(), keep = new Set(), order = [], solid = [], taken = [...this.avoid?.() || [], ...this.shout], F = this.focus, near = new Set([F, ...F.kids || []]);
    for (const n of this.all) {
      if (n === this.root || this.grown(n) < .9) continue; const r = this.rad(n), [x, y] = this.at(n); if (this.near(n) < .5 || x < -60 || x > this.W + 60 || y < -40 || y > this.H + 20) continue;
      if (r > 3.5) solid.push([x - r * .85, y - r * .85, x + r * .85, y + r * .85, n]);
      if (n.kind === 'leaf' && n !== F && n !== this.over && !(n.up.kind === 'cause' && n.up === F && this.W > 700) || n.kind === 'bud' && !near.has(n) && F !== n.up) continue;
      if ((n.kind === 'idea' ? n.size * k : r) < { cause: 2, idea: 7, part: 11, leaf: 5, bud: 9 }[n.kind]) continue;
      order.push([n === this.over && n.kind === 'leaf' ? 20 : n === F ? -2 : n.kind === 'cause' ? 0 : (near.has(n) ? 1 : 10) + { idea: 2, part: 3, leaf: 5, bud: 4 }[n.kind], n, x, y, r]);
    }
    for (const f of this.folk) if (f.at) { const [x, y, s] = f.at; solid.push([x - s, y - s, x + s, y + s, null]); }
    order.sort((a, b) => a[0] - b[0] || a[3] - b[3]); this.signs = [];
    const hit = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    for (const [, n, x, y, r] of order) {
      let t = this.tags.get(n); if (!t) { t = document.createElement('div'); t.className = 'name ' + n.kind; t.textContent = n.name; this.names.append(t); this.tags.set(n, t); t.w = 0; }
      if (!t.w) { t.hidden = false; const q = document.createRange(); q.selectNodeContents(t); const pad = 2 * parseFloat(getComputedStyle(t).paddingLeft); t.style.width = Math.ceil(q.getBoundingClientRect().width + pad + 1) + 'px'; t.w = t.offsetWidth; t.h = t.offsetHeight; }
      const w = t.w, h = t.h, must = n === F || n === this.over && n.kind === 'leaf' || n.kind === 'cause' && F === this.root, far = n.kind === 'cause' ? 22 : 4; let best = null, cost = Infinity;
      for (const gap of n.kind === 'cause' && this.W < 700 ? [2] : [3, 12, 26, 44]) { for (const [dx, dy] of [...n.kind === 'cause' && this.W < 360 ? [[0, 0]] : [], [0, 1], [0, -1], [1, 0], [-1, 0], [.8, .8], [-.8, .8], [.8, -.8], [-.8, -.8]]) {
        const cx = x + dx * (r + gap + w / 2), cy = y + dy * (r + gap + h / 2), a = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]; if (a[0] < 2 || a[1] < v[1] - 14 || a[2] > this.W - 2 || a[3] > this.H - 2) continue;
        let c = gap * far; for (const q of taken) c += hit(a, q) * 6; for (const q of solid) if (q[4] !== n || dx || dy) c += hit(a, q) * (q[4] && q[4].kind === 'leaf' ? 1 : /idea|cause/.test(q[4]?.kind) ? 6 : 2); if (!dx && !dy) c = c * .25 + 1; if (c < cost) { cost = c; best = a; }
      } if (cost <= gap * far) break; }
      if (!best || cost > (must ? Infinity : n.kind === 'idea' ? w * h * .7 : w * h * .25)) continue;
      taken.push([best[0] - 2, best[1] - 1, best[2] + 2, best[3] + 1]); this.signs.push([n, ...best]); keep.add(n); t.style.transform = `translate(${best[0].toFixed(1)}px,${best[1].toFixed(1)}px)`; t.classList.toggle('hot', n === F || n === this.over);
    }
    for (const [n, t] of this.tags) { if (keep.has(n)) t.hidden = false; else if (this.tags.size > 500) { t.remove(); this.tags.delete(n); } else t.hidden = true; }
  }
  clear() { this.names.textContent = ''; this.tags.clear(); }
}
export function face(g, x, y, s, colour, awake) {
  g.fillStyle = colour; g.beginPath(); g.arc(x, y, s, 0, 7); g.fill(); g.lineWidth = Math.max(1, s * .14); g.strokeStyle = '#fff'; g.stroke(); if (s < 4) return;
  for (const e of [-.36, .36]) if (awake) { g.fillStyle = '#fff'; g.beginPath(); g.arc(x + e * s, y - s * .08, s * .25, 0, 7); g.fill(); g.fillStyle = INK; g.beginPath(); g.arc(x + e * s + s * .05, y - s * .04, s * .13, 0, 7); g.fill(); } else { g.strokeStyle = '#fff'; g.lineWidth = Math.max(1, s * .13); g.beginPath(); g.arc(x + e * s, y - s * .08, s * .2, .25, Math.PI - .25); g.stroke(); }
}
