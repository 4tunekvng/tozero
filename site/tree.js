// The tree: a diagram that reads from left to right. Where everything sits, the camera, and how it is drawn.
// A node is {id, kind, name, state, kids}. This file knows nothing about hunger.
import { still, hue } from './app.js';

const INK = '#15181d', SOFT = '#565d6b', LINE = '#c9ced5', PAGE = '#fbfbfa', FONT = '"Hanken Grotesk",sans-serif';
export const TONE = { stands: '#1f7a4d', changed: '#3a6ea5', fresh: '#3a6ea5', disputed: '#b35c1e', broke: '#a83e2a', none: '#6d7a70', proof: '#1f7a4d', worry: '#c08a1e', small: '#a3abb5' };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), mix = (a, b, t) => a + (b - a) * t, ease = t => 1 - (1 - t) ** 3;
const ORDER = { proof: 0, broke: 1, worry: 2 };

/* Every idea gets the same height. Its questions share that height by how much was found on each,
   and the findings share the height of their question. So one zoom opens every level the same way. */
function stack(kids, y, h, weigh) { const all = kids.reduce((s, k) => s + weigh(k), 0) || 1; for (const k of kids) { k.y0 = y; k.h = h * weigh(k) / all; k.y = y + k.h / 2; y += k.h; } }
export function layout(root, narrow) {
  let y = 0; const last = root.kids.at(-1);
  for (const c of root.kids) {
    if (c.kind !== 'cause') { c.y0 = y; c.h = 1; c.y = y + .5; y += 1; inside(c, narrow); continue; }
    const ideas = c.kids.filter(k => k.kind === 'idea'), rest = c.kids.filter(k => k.kind !== 'idea'), tail = rest.length ? narrow ? .2 : .46 : 0; c.y0 = y; c.h = ideas.length + tail || 1;
    stack(ideas, y, ideas.length, () => 1); stack(rest, y + ideas.length + tail * .12, tail * .88, () => 1); ideas.forEach(i => inside(i, narrow)); c.y = y + (ideas.length || c.h) / 2; y += c.h + (c === last ? 0 : .35);
  }
  root.y0 = 0; root.h = Math.max(y, 1); root.y = root.h / 2;
}
function inside(n, narrow) { stack(n.kids, n.y0 + n.h * .04, n.h * .92, k => narrow ? 1 + k.kids.length * .12 : Math.max(1, k.kids.length)); n.row = Math.min(n.h, ...n.kids.map(k => k.h)); for (const p of n.kids) { stack(p.kids, p.y0 + p.h * .04, p.h * .92, () => 1); p.row = p.kids[0]?.h ?? p.h; } n.strip = n.kids.flatMap(p => p.kids).sort((a, b) => (ORDER[a.state] ?? 3) - (ORDER[b.state] ?? 3)); }

export class Tree {
  constructor(box, { pick, pad, near }) {
    this.box = box; this.pick = pick; this.pad = pad; this.near = near; this.c = document.createElement('canvas'); this.c.tabIndex = 0; this.c.setAttribute('role', 'application'); this.c.setAttribute('aria-label', 'The tree. Arrow keys: right goes in, left goes back, up and down go to the next one.');
    box.append(this.c); box.tree = this; this.g = this.c.getContext('2d'); this.cam = { x: 0, y: 0, k: 1 }; this.words = new Map(); this.hits = []; this.folk = []; this.time = Infinity; this.hands(); new ResizeObserver(() => this.fit()).observe(box);
  }
  show(root) { this.root = root; this.all = []; const walk = (n, up) => { n.up = up; this.all.push(n); n.kids.forEach(k => walk(k, n)); }; walk(root, null); this.byId = new Map(this.all.map(n => [n.id, n])); this.focus = root; this.W = 0; this.fit(); }
  fit() {
    const was = this.moved && this.W ? this.cam.k / this.aim(this.root).k : 0, W = this.box.clientWidth, H = this.box.clientHeight, d = Math.min(2, devicePixelRatio || 1); if (!W || !this.root) return;
    this.W = W; this.H = H; this.c.width = W * d; this.c.height = H * d; this.d = d; const [l, , r] = this.view(), S = this.S = r - l, thin = this.thin = S < 480; layout(this.root, thin);
    /* The columns, in pixels. Only the height zooms, so words are always the same size. */
    const flat = !this.root.kids.some(k => k.kind === 'cause'), a = thin ? 24 : S < 680 ? 130 : clamp(S * .17, 156, 196), b = flat ? 0 : thin ? 114 : clamp(S * .145, 122, 160);
    this.col = { root: 0, cause: a, idea: a + b }; this.col.part = this.col.idea + (thin ? 128 : clamp(S * .29, 200, 290)); this.col.leaf = this.col.part + (thin ? 92 : clamp(S * .2, 150, 190)); this.most = Math.max(1, ...this.all.map(n => n.strip?.length || 0));
    this.stopFly?.(); if (was) { this.cam.k = this.aim(this.root).k * was; this.cam.x = this.slide(this.cam.k); this.keep(); } else this.cam = this.aim(this.focus); this.draw();
  }
  view() { return this.pad(this.W, this.H); }
  aim(n) {
    const [, t, , b] = this.view(), h = b - t; let one = n; if (n.kind === 'leaf' || n.kind === 'bud') one = n.up; if (one.kind === 'part' && !one.kids.length) one = one.up;
    let k = h / one.h; if (one.kind === 'part') k = Math.min(k, 74 / one.row); if (one.kind === 'cause') k = Math.min(k, 260); if (one === this.root) k = Math.min(k, 90);
    const mid = one.kind === 'part' && k * one.h < h ? one.y : one.y0 + one.h / 2; return { k, y: mid - ((t + b) / 2 - this.H / 2) / k, x: this.shift(one.kind) };
  }
  shift(kind) { const c = this.col; return kind === 'root' ? 0 : kind === 'cause' ? this.thin ? c.cause : c.cause - 22 : kind === 'part' ? c.part - 22 : c.idea - 26; }
  /* Coming closer also slides to the right, so the level you can read is the one in view. */
  slide(k) { const at = [this.root, this.root.kids[0], this.root.kids.flatMap(c => [c, ...c.kids]).find(x => x.kind === 'idea')].filter(Boolean).map(n => [Math.log(this.aim(n).k), this.shift(n.kind)]), v = Math.log(k); let x = at[0][1]; for (let i = 1; i < at.length; i++) { const [a, p] = at[i - 1], [b, q] = at[i]; if (v > a && b > a) x = mix(p, q, clamp((v - a) / (b - a), 0, 1)); } return x; }
  go(n, ms = 800) { this.focus = n; this.moved = false; clearTimeout(this.calm); this.fly(this.aim(n), ms); }
  fly(to, ms = 800) {
    this.stopFly?.(); this.goal = to; const a = { ...this.cam }; if (still || !ms) { this.cam = to; this.goal = null; this.draw(); return; }
    const t0 = performance.now(); let on = true; this.stopFly = () => { on = false; this.goal = null; };
    const go = t => { if (!on) return; const u = clamp((t - t0) / ms, 0, 1), e = u < .5 ? 4 * u ** 3 : 1 - (-2 * u + 2) ** 3 / 2, k = Math.exp(mix(Math.log(a.k), Math.log(to.k), e)), f = Math.abs(to.k - a.k) < 1e-3 * a.k ? e : (1 / k - 1 / a.k) / (1 / to.k - 1 / a.k); this.cam = { k, x: mix(a.x, to.x, e), y: mix(a.y, to.y, f) }; this.draw(); if (u < 1) requestAnimationFrame(go); else this.goal = null; };
    requestAnimationFrame(go);
  }
  zoom(by, sx = null, sy = null, ms = 0) {
    const v = this.view(); sy ??= (v[1] + v[3]) / 2; const c = ms && this.goal || this.cam, wy = c.y + (sy - this.H / 2) / c.k, k = clamp(c.k * by, this.aim(this.root).k * .8, Math.max(c.k * Math.min(by, 1), 74 / (this.over_(wy, 'part')?.row || .1))), to = { k, y: wy - (sy - this.H / 2) / k, x: c.x + this.slide(k) - this.slide(c.k) };
    this.keep(to); this.settle(); if (ms) this.fly(to, ms); else { this.stopFly?.(); this.cam = to; this.draw(); }
  }
  keep(c = this.cam) { c.y = clamp(c.y, 0, this.root.h); c.x = clamp(c.x, -40, Math.max(this.slide(c.k), this.shift(this.focus.kind === 'leaf' ? 'part' : this.focus.kind)) + 40); }
  /* Whoever zooms or drags by hand is told where they are once they stop. */
  settle() { this.moved = true; clearTimeout(this.calm); this.calm = setTimeout(() => { const [, t, , b] = this.view(), y = this.cam.y + ((t + b) / 2 - this.H / 2) / this.cam.k, h = b - t, idea = this.over_(y, 'idea'), part = this.over_(y, 'part'), cause = this.over_(y, 'cause'); const n = part && part.h * this.cam.k > h * .75 ? part : idea && this.opens(idea) ? idea : cause && cause.h * this.cam.k > h * .7 ? cause : this.root; if (n !== this.focus && this.time === Infinity) { this.focus = n; this.near?.(n); this.draw(); } }, 350); }
  over_(y, kind) { return this.all.find(n => n.kind === kind && y >= n.y0 && y <= n.y0 + n.h); }
  /* An idea opens when every line in it can be read. A whole cause keeps its ideas closed, so they all look alike. */
  opens(n) { return n.row * this.cam.k > 13.5 && n.h * this.cam.k > (this.thin ? 210 : 190) && (this.moved || !['root', 'cause'].includes(this.focus.kind)); }
  Y(y) { return (y - this.cam.y) * this.cam.k + this.H / 2; }
  X(x) { return x - this.cam.x + this.view()[0]; }
  at(n) { return [this.X(this.col[n.kind] ?? this.col.idea), this.Y(n.y)]; }
  under(sx, sy) { const [, t, , b] = this.view(); if (sy < t - 8 || sy > b + 8) return null; for (let i = this.hits.length - 1; i >= 0; i--) { const [n, l, t, r, b] = this.hits[i]; if (sx >= l && sx <= r && sy >= t && sy <= b) return n; } return null; }
  hands() {
    const c = this.c, pts = new Map(); let moved = 0, start = null, last = 0;
    c.addEventListener('pointerdown', e => { c.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.offsetX, e.offsetY]); if (pts.size === 1) { moved = 0; start = [e.offsetX, e.offsetY]; } else moved = 99; });
    c.addEventListener('pointermove', e => {
      const was = pts.get(e.pointerId); if (!was) { if (e.pointerType === 'mouse') { const n = this.under(e.offsetX, e.offsetY), o = n?.face ? null : n; c.style.cursor = n ? 'pointer' : 'grab'; if (o !== this.over) { this.over = o; this.draw(); } } return; }
      const now = [e.offsetX, e.offsetY]; if (pts.size === 1) { moved = Math.max(moved, Math.hypot(now[0] - start[0], now[1] - start[1])); if (moved > 6) { this.stopFly?.(); this.cam.x -= now[0] - was[0]; this.cam.y -= (now[1] - was[1]) / this.cam.k; this.keep(); this.settle(); this.draw(); } }
      else if (pts.size === 2) { const other = [...pts].find(([i]) => i !== e.pointerId)[1], d0 = Math.hypot(was[0] - other[0], was[1] - other[1]), d1 = Math.hypot(now[0] - other[0], now[1] - other[1]); this.zoom(d1 / Math.max(8, d0), (now[0] + other[0]) / 2, (now[1] + other[1]) / 2); }
      pts.set(e.pointerId, now);
    });
    const up = e => { if (!pts.delete(e.pointerId) || e.type !== 'pointerup' || moved > 6 || pts.size) return; const n = this.under(e.offsetX, e.offsetY); if (n) this.pick(n); else if (performance.now() - last < 350) this.zoom(2, e.offsetX, e.offsetY, 350); last = performance.now(); };
    c.addEventListener('pointerup', up); c.addEventListener('pointercancel', up); c.addEventListener('pointerleave', () => { if (this.over) { this.over = null; this.draw(); } });
    c.addEventListener('wheel', e => { e.preventDefault(); if (!e.ctrlKey && Math.abs(e.deltaX) > Math.abs(e.deltaY)) { this.stopFly?.(); this.cam.x += e.deltaX; this.keep(); this.settle(); this.draw(); } else this.zoom(Math.exp(-clamp(e.deltaY, -60, 60) * (e.ctrlKey ? .012 : .004)), e.offsetX, e.offsetY); }, { passive: false });
    c.addEventListener('keydown', e => this.key(e));
  }
  key(e) { const n = this.focus, s = n.up?.kids || [n], i = s.indexOf(n), to = { ArrowRight: n.kids[0], Enter: n.kids[0], ArrowLeft: n.up, ArrowDown: s[(i + 1) % s.length], ArrowUp: s[(i - 1 + s.length) % s.length] }[e.key]; if (to) { e.preventDefault(); this.pick(to); } else if (e.key === '+' || e.key === '=') this.zoom(1.5, null, null, 250); else if (e.key === '-') this.zoom(1 / 1.5, null, null, 250); }
  /* While the work is replayed, a node is as solid as the time since it was added. */
  grown(n) { return this.time === Infinity || n.born == null ? 1 : clamp((this.time - n.born) / .9 + .02, 0, 1) * (this.time >= n.born); }
  stateOf(n) { return this.time === Infinity ? n.state : n.states?.findLast(s => s[0] <= this.time)?.[1] ?? (n.states ? 'fresh' : n.state); }
  draw() { if (!this.wait) { this.wait = true; requestAnimationFrame(() => { this.wait = false; this.again = false; this.paint(); if (this.again) this.draw(); }); } }
  clear() { this.words.clear(); }

  /* Words: one line cut to fit, or a few lines wrapped. Both are remembered, because measuring is slow. */
  width(s, font) { const k = font + s; let w = this.words.get(k); if (w === undefined) { this.g.font = font; w = this.g.measureText(s).width; this.words.set(k, w); } return w; }
  cut(s, font, w) { if (this.width(s, font) <= w) return s; const k = `${font}|${w | 0}|${s}`; let v = this.words.get(k); if (v === undefined) { let lo = 0, hi = s.length; while (lo < hi) { const m = lo + hi + 1 >> 1; this.width(s.slice(0, m) + '…', font) <= w ? lo = m : hi = m - 1; } v = lo ? s.slice(0, lo).trimEnd() + '…' : ''; this.words.set(k, v); } return v; }
  wrap(s, font, w, most = 9) { const k = `${font}/${w | 0}/${most}/${s}`; let v = this.words.get(k); if (!v) { v = []; let line = ''; for (const t of s.split(' ')) { const next = line ? line + ' ' + t : t; if (line && this.width(next, font) > w) { v.push(line); line = t; } else line = next; } v.push(line); if (v.length > most) { v[most - 1] = this.cut(v.slice(most - 1).join(' '), font, w); v.length = most; } v = v.map(l => this.cut(l, font, w)); this.words.set(k, v); } return v; }
  say(s, x, y, font, color = INK, align = 'left') { const g = this.g; g.font = font; g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(s, x, y); return x + this.width(s, font); }
  /* A block of wrapped lines around a middle that stays in view while its own stretch does. Returns its box. */
  block(parts, x, n, w) {
    const [, t, , b] = this.view(), rows = parts.filter(p => p && p[0]).flatMap(([s, font, lh, color, most, gap = 0]) => this.wrap(s, font, w, most).map((l, i) => [l, font, lh, color, i ? 0 : gap])), H = rows.reduce((s, r) => s + r[2] + r[4], 0), lo = Math.max(t, this.Y(n.y0)) + H / 2, hi = Math.min(b, this.Y(n.y0 + n.h)) - H / 2, y = lo > hi ? this.Y(n.y0) >= t ? lo : hi : clamp(this.Y(n.y), lo, hi);
    let at = y - H / 2, r = x; for (const [l, font, lh, color, gap] of rows) { at += gap; r = Math.max(r, this.say(l, x, at + lh / 2, font, color)); at += lh; } return { y, l: x, r, t: y - H / 2, b: y + H / 2 };
  }
  link(x0, y0, x1, y1, hot, t = 1) { const g = this.g; if (x1 <= x0) return; g.strokeStyle = hot ? INK : LINE; g.lineWidth = hot ? 2 : 1.4; g.beginPath(); g.moveTo(x0, y0); const m = (x0 + x1) / 2; if (t >= 1) g.bezierCurveTo(m, y0, m, y1, x1, y1); else for (let i = 1; i <= 16; i++) { const u = i / 16 * t, v = 1 - u; g.lineTo(v ** 3 * x0 + 3 * v * v * u * m + 3 * v * u * u * m + u ** 3 * x1, (v ** 3 + 3 * v * v * u) * y0 + (3 * v * u * u + u ** 3) * y1); } g.stroke(); }

  paint() {
    const { g, W, H, d, cam, root, col, thin } = this; if (!root || !W) return; const k = cam.k, [l, top, right, bottom] = this.view(); g.setTransform(d, 0, 0, d, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, W, H); this.hits = []; this.spot = new Map();
    const X = x => x - cam.x + l, seen = n => this.Y(n.y0 + n.h) > -20 && this.Y(n.y0) < H + 20, path = new Set(); for (let n = this.over || (this.focus === root ? null : this.focus); n; n = n.up) path.add(n);
    const hit = (n, a, b, c, e) => this.hits.push([n, a, b, c, e]), box = { root: null };
    // the problem
    const R = root, big = thin ? 0 : col.cause - 48; let rx = X(0) + 11, ry = clamp(this.Y(R.y), top + 40, bottom - 40);
    if (big) { g.globalAlpha = clamp(1 + (X(0) - l) / 90, 0, 1); const s = clamp(big / 5.3, 14, 30), o = this.block([[R.big?.[0] || R.name, `780 ${s}px ${FONT}`, s * 1.08, INK, 2], [R.big?.[1], `550 15px ${FONT}`, 20, SOFT, 3, 3]], X(0), { y0: R.y0, h: R.h, y: R.y }, big); rx = o.r + 10; ry = o.y; hit(R, o.l - 8, o.t - 8, o.r + 8, o.b + 8); this.spot.set(R, [o.l, o.b + 8]); } else { g.fillStyle = INK; g.beginPath(); g.arc(X(0) + 5, ry, 5, 0, 7); g.fill(); hit(R, X(0) - 10, ry - 22, X(0) + 22, ry + 22); this.spot.set(R, [X(0) + 12, ry]); }
    const mids = root.kids.filter(n => n.kind === 'cause'), direct = root.kids.filter(n => n.kind !== 'cause');
    // causes
    for (const c of mids) {
      const t = this.grown(c); if (!t) continue; const Yc = this.Y(c.y), h = c.h * k, x = X(col.cause), w = col.idea - col.cause - (thin ? 26 : 40), hot = path.has(c); if (h < 4) continue;
      const f = thin ? 13 : Math.min(17, Math.max(13, h * .5)), font = `700 ${f}px ${FONT}`; g.globalAlpha = 1; let y = Yc, r = x;
      if (seen(c)) { g.globalAlpha = t; const o = this.block([[c.name, font, f * 1.16, INK, h > f * 2.4 ? 3 : 1]], x, { y0: c.y0, h: c.h, y: c.y }, w); y = o.y; r = o.r; if (hot) { g.fillStyle = INK; g.fillRect(o.l, o.b + 2, Math.min(w, o.r - o.l), 2); } }
      this.link(rx, ry, x - 8, y, hot, t); box[c.id] = [r + 8, y]; hit(c, x - 8, Math.max(top - 10, this.Y(c.y0)), X(col.idea) - 14, Math.min(bottom + 10, this.Y(c.y0 + c.h)));
    }
    let drawn = -9;
    for (const c of [...mids, ...direct]) for (const n of c.kind === 'cause' ? c.kids : [c]) {
      const t = this.grown(n); if (!t || !seen(n)) continue; const [fx, fy] = box[n.up.id] || [rx, ry], y = this.Y(n.y), h = n.h * k, x = X(col.idea); if (h < 2.2 && y - drawn < 2.2) continue; drawn = y;
      if (n.kind === 'idea') this.idea(n, x, fx, fy, t, path, hit); else {
        if (h < 13 && !path.has(n)) continue;
        g.globalAlpha = t; this.link(fx, fy, x - 8, y, path.has(n), t); const f = Math.min(15, Math.max(11, h * .7)), font = `${n.kind === 'bud' ? 650 : 500} ${f}px ${FONT}`, rows = this.wrap(n.name, font, right - x - 16, Math.max(1, Math.min(3, h / (f * 1.25) | 0)));
        if (n.kind === 'bud') { g.strokeStyle = path.has(n) ? INK : SOFT; g.lineWidth = 1.6; g.beginPath(); g.moveTo(x - 5, y); g.lineTo(x + 5, y); g.moveTo(x, y - 5); g.lineTo(x, y + 5); g.stroke(); } else tick(g, x - 2, y, 4, Math.min(16, h * .7), TONE.proof);
        let r = 0; rows.forEach((s, i) => r = Math.max(r, this.say(s, x + 12, y + (i - (rows.length - 1) / 2) * f * 1.25, font, path.has(n) || n.kind !== 'bud' ? INK : SOFT))); hit(n, x - 12, y - h / 2, r + 8, y + h / 2);
      }
    }
    this.people(right); g.globalAlpha = 1; g.fillStyle = PAGE; g.fillRect(0, bottom + 6, W, H); if (thin) g.fillRect(0, 0, W, top - 6); if (this.moved || this.focus !== this.root) for (const [a, b] of [[top - 6, top + 14], [bottom + 6, bottom - 14]]) { const f = g.createLinearGradient(0, a, 0, b); f.addColorStop(0, PAGE); f.addColorStop(1, 'rgba(251,251,250,0)'); g.fillStyle = f; g.fillRect(0, Math.min(a, b), W, 20); } this.heads(top, X, right);
  }
  /* One idea: a line of words from afar, a paragraph closer up, and its whole argument once there is room. */
  idea(n, x, fx, fy, t, path, hit) {
    const { g, col, thin } = this, k = this.cam.k, y = this.Y(n.y), h = n.h * k, [l, top, right, bottom] = this.view(), hot = path.has(n), state = this.stateOf(n), tone = TONE[state] || TONE.none, open = this.turn(n), over = this.over === n && open < .5; g.globalAlpha = t;
    if (over) { g.fillStyle = '#eceef0'; g.beginPath(); g.roundRect(x - 10, y - h / 2, (thin ? right : this.strips(right, x).end) - x + 14, h, Math.min(8, h / 4)); g.fill(); }
    const dot = clamp(h * .2, 1, thin ? 4.5 : 6), max = right - x, room = h * .9; let end = x + 10, mid = y; const shown = open > .5; if (h >= 9) hit(n, x - 12, y - h / 2, right + 4, y + h / 2);
    const [num, short, what, catches, untested] = (this.intro || this.time === Infinity) && n.big || [], ink = untested ? SOFT : tone, wide = shown ? col.part - col.idea - (thin ? 26 : 44) : max;
    if (shown) {
      const s = thin ? .82 : 1, f = clamp((col.part - col.idea) / 12, 15, 22) * (thin ? 1 : .95), big = num ? Math.min(f * 1.5, 40 * (wide - 16) / this.width(num, `780 40px ${FONT}`)) : 0, o = this.block([[n.name, `750 ${f}px ${FONT}`, f * 1.14, INK, 4], [num, `780 ${big}px ${FONT}`, big * 1.08, ink, 1, 10 * s], [what, `550 ${15 * s}px ${FONT}`, 19 * s, INK, 5, 2], !thin && catches && room > 330 && [`The catch: ${catches}`, `450 14px ${FONT}`, 18, SOFT, 6, 10]], x + 14, n, wide - 14); mid = o.y; end = o.r; g.globalAlpha = t;
    } else if (h >= 9) {
      const one = h < 40, f = one ? clamp(h * (thin ? .76 : .58), 10, thin ? 13 : 15.5) : 17, name = `${one ? 600 : 700} ${f}px ${FONT}`, bold = `750 ${f}px ${FONT}`, soft = `450 ${one ? f - 1 : 15}px ${FONT}`, S = this.strips(right, x); mid = y;
      if (one) {
        const numW = num ? this.width(num, bold) : 0, nameW = thin ? max - 16 - (num ? numW + 10 : 0) : Math.min(max - 20, f * 14.5); const s = this.cut(n.name, name, nameW); end = this.say(s, x + 16, y, name);
        if (num) { if (thin) this.say(num, right, y, bold, ink, 'right'); else { const at = x + 16 + nameW + 6; if (at + numW < S.x - 8) end = this.say(num, at, y, bold, ink); const st = at + f * 6.4; if (short && S.x - 14 - st > 60) end = this.say(this.cut(short, soft, S.x - 14 - st), st, y, soft, SOFT); } }
      } else { const w = (thin ? right : S.x - 16) - x - 14, o = this.block([[n.name, name, 21, INK, 1], room > 95 && [n.say, `450 15px ${FONT}`, 19, SOFT, 2, 2], num && [untested ? what : `${num} ${what}`, `600 15px ${FONT}`, 19, INK, room > 60 ? 2 : 1, 3], room > 130 && catches && [`The catch: ${catches}`, `450 15px ${FONT}`, 19, SOFT, 2, 3]], x + 16, n, w); mid = o.y; end = o.r; }
    }
    this.link(fx, fy, x - dot - 3, mid, hot, t); g.fillStyle = tone; g.beginPath(); const rank = n.rank && h > 13, r = rank ? Math.min(10, h * .42) : dot; g.arc(x, mid, r, 0, 7); g.fill(); if (rank) this.say(String(n.rank), x, mid + .5, `800 ${r * 1.35}px ${FONT}`, '#fff', 'center'); this.spot.set(n, [thin ? x - 5 : Math.min(end + 10, right - 30), mid]);
    // findings: a row of ticks when folded, a branch each when open
    const S = this.strips(right, x), many = n.strip || []; if (open > .02) for (const p of n.kids) this.part(p, x + col.part - col.idea - (thin ? 20 : 38), mid, t * open, path, hit);
    if (h >= 13 && S.step && open < 1) { let nth = 0; for (const f of many) { const a = this.grown(f) * t * (1 - open); if (!a) continue; const tx = S.x + S.step / 2 + nth++ * S.step; g.globalAlpha = a; tick(g, tx, y, Math.max(1.6, S.step - 1.7), clamp(h * .5, 6, 18), TONE[f.state] || TONE.small, this.over === f); if (h > 18) hit(f, tx - S.step / 2, y - Math.max(10, h * .3), tx + S.step / 2, y + Math.max(10, h * .3)); } } g.globalAlpha = 1;
  }
  /* Opening and closing take a moment and never stop half way. */
  turn(n) { const to = +this.opens(n); n.o ??= to; if (still || Math.abs(n.o - to) < .02) n.o = to; else { n.o += (to - n.o) * .22; this.again = true; } return n.o; }
  strips(right, x) { const seals = this.S > 800 ? 68 : 0, w = this.S < 680 ? 0 : Math.min(this.most * 4.7, (right - x) * .26); const end = Math.min(right, x + 800); return { x: end - seals - w, step: w / this.most, end }; }
  /* One question about an idea, and what was found on it. */
  part(p, fx, fy, t, path, hit) {
    const { g, col, thin } = this, k = this.cam.k, x = this.X(col.part), Yp = this.Y(p.y), h = p.h * k, [l, top, right, bottom] = this.view(), g1 = this.grown(p) * t; if (!g1 || Yp + h / 2 < -20 || Yp - h / 2 > this.H + 20) return; g.globalAlpha = g1; const hot = path.has(p), f = thin ? 13 : 14.5, font = `650 ${f}px ${FONT}`;
    const o = this.block([[p.name, font, f * 1.18, INK, h > f * 2.5 ? 3 : 1]], x + 8, p, col.leaf - col.part - (thin ? 14 : 34)); if (hot) { g.fillStyle = INK; g.fillRect(o.l, o.b + 1, o.r - o.l, 2); } this.link(fx, fy, x, o.y, hot, t); hit(p, x - 6, Yp - h / 2, p.kids.length ? this.X(col.leaf) - 12 : right + 4, Yp + h / 2); this.spot.set(p, [o.r + 8, o.y]);
    const X = this.X(col.leaf), row = p.row * k, out = clamp((row - 15) / 2, 0, 1);
    if (!p.kids.length) { const s = p.note; if (s && !thin) { const nf = `450 14px ${FONT}`, rows = this.wrap(s, nf, right - X - 8, Math.max(1, Math.min(3, h / 18 | 0))); rows.forEach((r, i) => this.say(r, X, o.y + (i - (rows.length - 1) / 2) * 18, nf, SOFT)); } return; }
    p.kids.forEach((n, i) => {
      const a = this.grown(n) * t; if (!a) return; const y = this.Y(n.y), hotN = path.has(n); if (y < -20 || y > this.H + 20) return; g.globalAlpha = a; const tone = TONE[n.state] || TONE.small;
      if (!out) { const step = Math.min(8, (right - X - 6) / p.kids.length); tick(g, X + i * step, o.y, step - 2.6, clamp(h * .5, 8, 16), tone, hotN); return; }
      this.link(o.r + 8, o.y, X - 6, y, hotN, a); tick(g, X, y, 4, Math.min(18, row * .66), tone); const lf = thin ? 13 : 14.5, ff = `${hotN ? 650 : 480} ${lf}px ${FONT}`, w = right - X - (thin ? 12 : 40), rows = this.wrap(n.name, ff, w, Math.max(1, Math.min(4, row / (lf * 1.24) | 0))); if (hotN) { g.fillStyle = '#eceef0'; g.beginPath(); g.roundRect(X - 6, y - row / 2 + 1, right - X + 12, row - 2, 6); g.fill(); tick(g, X, y, 4, Math.min(18, row * .66), tone); }
      rows.forEach((s, j) => this.say(s, X + 10, y + (j - (rows.length - 1) / 2) * lf * 1.24, ff)); hit(n, X - 8, y - row / 2, right + 4, y + row / 2); this.spot.set(n, [right - 8, y]);
    });
  }
  /* What each column holds, in the words of whoever set them. */
  heads(top, X, right) {
    if (this.thin || !this.titles || !this.all.some(n => n.kind === 'idea')) return; const { g, col } = this, font = `600 13px ${FONT}`, y = top - 20, k = this.cam.k, one = this.root.kids.flatMap(c => c.kind === 'cause' ? c.kids : [c]).find(n => n.kind === 'idea' && this.Y(n.y0) < this.H / 2 && this.Y(n.y0 + n.h) > this.H / 2), open = one && one.o > .5; g.globalAlpha = 1; g.fillStyle = PAGE; g.fillRect(0, 0, this.W, top - 4);
    const S = this.strips(right, X(col.idea)), list = open ? [['idea', X(col.idea)], ['part', X(col.part) + 8], ['leaf', X(col.leaf)], ['who', right, 'right']] : [['root', X(0)], ...(col.idea > col.cause ? [['cause', X(col.cause)]] : []), ['idea', X(col.idea) + 14], ...(S.step ? [['strip', S.x]] : []), ...(this.S > 800 ? [['who', S.end, 'right']] : [])]; let end = -99;
    for (const [id, x, align] of list) { const s = this.titles[id]; if (!s || x < 0 || x > right - 40 && !align) continue; const w = this.width(s, font), a = align ? x - w : x; if (a < end + 12) continue; this.say(s, a, y, font, SOFT); end = a + w; }
  }
  /* The agents. At work: a pointer with a name, on the line it works on. Finished: a seal with initials at the end of the line. */
  people(right) {
    const { g } = this, now = performance.now(), used = new Map(); let moving = false;
    for (const f of [...this.folk].sort((a, b) => !!a.awake - !!b.awake)) {
      const n = this.byId.get(f.on), at = n && this.spot.get(n), key = f.on + !!f.awake; f.at = null; if (!at || !this.grown(n)) continue; const i = used.get(key) || 0; used.set(key, i + 1); let [x, y] = at; if (y < 0 || y > this.H) continue;
      if (!f.awake) { const row = n.h * this.cam.k; if (this.thin || n.kind === 'cause' || n === this.root || row < 16 || n.kind === 'idea' && (n.o > .5 || this.S <= 800) || i > 3) continue; const s = clamp(row * .36, 7, 10), sx = (n.kind === 'idea' ? this.strips(right, this.X(this.col.idea)).end : right) - s - (n.kind === 'idea' ? i * s * 1.75 : 0); g.globalAlpha = this.grown(n); seal(g, sx, y, s, hue(f.who), f.mark || ''); f.at = [sx, y, s]; this.hits.push([{ face: f }, sx - s, y - s - 2, sx + s, y + s + 2]); continue; }
      const drift = still ? 0 : now / 700 + i * 2; moving ||= !still; x += (f.says ? 0 : i * 14) + Math.cos(drift) * 2.5; y += Math.sin(drift * 1.3) * 2; g.globalAlpha = 1; const font = `650 13px ${FONT}`, w = f.says ? this.width(f.says, font) + 16 : 0; x = Math.min(x + (used.get(n + 'x' + n.id) || 0), right - w - 18); used.set(n + 'x' + n.id, (used.get(n + 'x' + n.id) || 0) + w + 20); pointer(g, x, y - 6, hue(f.who)); f.at = [x + 8, y, 12];
      if (f.says) { g.fillStyle = hue(f.who); g.beginPath(); g.roundRect(x + 13, y - 11, w, 22, 6); g.fill(); this.say(f.says, x + 21, y + .5, font, '#fff'); } this.hits.push([{ face: f }, x - 4, y - 12, x + 14 + w, y + 12]);
    }
    g.globalAlpha = 1; clearTimeout(this.nod); if (moving) this.nod = setTimeout(() => this.draw(), 33);
  }
}
/* One finding: a short upright bar in the colour of what it does to the idea. */
function tick(g, x, y, w, h, tone, hot) { w = Math.max(1, w); g.fillStyle = hot ? INK : tone; g.beginPath(); g.roundRect(x - w / 2, y - h / 2, w, h, Math.min(2, w / 2)); g.fill(); }
/* A finished agent: a small seal with its initials. */
function seal(g, x, y, r, fill, mark) { g.beginPath(); g.arc(x, y, r + 1.5, 0, 7); g.fillStyle = PAGE; g.fill(); g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = fill; g.fill(); if (r < 7) return; g.fillStyle = '#fff'; g.font = `700 ${r * .9}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(mark, x, y + r * .06); }
/* An agent at work: the pointer everyone knows from working in one document together. */
function pointer(g, x, y, fill) { g.beginPath(); g.moveTo(x, y); g.lineTo(x + 5, y + 15); g.lineTo(x + 8, y + 9); g.lineTo(x + 14, y + 6.5); g.closePath(); g.fillStyle = fill; g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.lineJoin = 'round'; g.stroke(); }
