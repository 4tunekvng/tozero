// The simulated world. One file runs in the browser and in Node, so the page and the tests
// can never disagree. Every country is an agent with four things that change each year: people
// killed, income, hunger, and what is going on next door. What each one does next is learned from
// the years before the start and nothing later. `moves` lets anyone overrule what was learned.

// The numbers in each rule, in order.
//   war:    base, last year's killing, killing over five years, worst neighbour, size, income,
//           peacekeepers, peace agreement
//   growth: base, last year's growth, killing
//   hunger: base, how fast it was changing, level, growth, killing
const FLOOR = 25; // the UN prints "under 2.5%" and nothing finer; figures here are tenths of a percent
const BINS = [0.5, 2, 4.5, 7];

// A normal curve and its inverse, so a share never leaves 0 to 100 percent.
export const share = z => {
  const t = 1 / (1 + 0.2316419 * Math.abs(z)), d = 0.3989422804 * Math.exp(-z * z / 2);
  const p = d * t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return z > 0 ? 1 - p : p;
};
export const score = p => {
  let lo = -5, hi = 5;
  for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; share(m) < p ? lo = m : hi = m; }
  return (lo + hi) / 2;
};
export const dice = seed => () => {
  seed = seed + 0x6D2B79F5 | 0;
  let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
  return ((t ^ t >>> 14) >>> 0) / 4294967296;
};
export const quantile = (sorted, q) => {
  const i = (sorted.length - 1) * q, a = Math.floor(i);
  return sorted[a] + (sorted[Math.min(a + 1, sorted.length - 1)] - sorted[a]) * (i - a);
};
const mean = a => a.reduce((s, x) => s + x, 0) / a.length;

export function load(past) {
  const ids = Object.keys(past.countries), n = past.last - past.first + 1;
  const at = Object.fromEntries(ids.map((id, i) => [id, i]));
  return {
    past, ids, at, first: past.first, last: past.last, hungerLast: past.hunger_last,
    c: ids.map(id => {
      const c = past.countries[id];
      const inc = c.income.map(x => x ?? null);
      return {
        id, name: c.name, near: c.near.map(x => at[x]), peace: c.peace, missions: c.missions,
        people: c.people, inc,
        L: c.war.map(x => x == null ? null : Math.log1p(x)),
        g: inc.map((x, i) => i && x && inc[i - 1] ? Math.max(-0.4, Math.min(0.4, Math.log(x / inc[i - 1]))) : null),
        z: Array.from({ length: n }, (_, i) => {
          const h = c.hunger?.[i + past.first - past.hunger_first];
          return h == null ? null : score(h / 1000);
        }),
        raw: Array.from({ length: n }, (_, i) => c.hunger?.[i + past.first - past.hunger_first] ?? null),
      };
    }),
  };
}

// Least squares with some of the numbers already decided: the rest settle around them.
function settle(rows, width, fixed) {
  const held = Object.entries(fixed).map(([k, v]) => [+k, v]);
  if (!held.length) return least(rows, width);
  const free = Array.from({ length: width }, (_, i) => i).filter(i => !(i in fixed));
  const b = least(rows.map(([x, y]) => [free.map(i => x[i]), held.reduce((r, [k, v]) => r - v * x[k], y)]), free.length);
  const out = Array(width).fill(0);
  free.forEach((k, i) => out[k] = b[i]);
  for (const [k, v] of held) out[k] = v;
  return out;
}
function least(rows, width) {
  // Ordinary least squares; a whisper of ridge keeps a column of zeros from breaking it.
  const A = Array.from({ length: width }, () => new Float64Array(width + 1));
  for (const [x, y] of rows) for (let i = 0; i < width; i++) {
    for (let j = 0; j < width; j++) A[i][j] += x[i] * x[j];
    A[i][width] += x[i] * y;
  }
  for (let i = 0; i < width; i++) A[i][i] += 1e-6;
  for (let i = 0; i < width; i++) {
    let p = i;
    for (let r = i + 1; r < width; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r;
    [A[i], A[p]] = [A[p], A[i]];
    for (let r = 0; r < width; r++) if (r !== i) {
      const f = A[r][i] / A[i][i];
      for (let k = i; k <= width; k++) A[r][k] -= f * A[i][k];
    }
  }
  return A.map((r, i) => r[width] / r[i]);
}
const dot = (b, x) => { let s = 0; for (let i = 0; i < b.length; i++) s += b[i] * x[i]; return s; };
const bin = v => { let i = 0; while (i < BINS.length && v > BINS[i]) i++; return i; };
const five = L => mean(L.filter(x => x != null));

const guarded = (c, year) => c.missions.some(([a, b]) => a <= year && year <= b) ? 1 : 0;
const signed = (c, year) => c.peace.some(y => y <= year && year < y + 5) ? 1 : 0;
// Agreements signed by `known` and still under five years old in `year`.
const standing = (c, known, year) => c.peace.some(y => y <= known && y <= year && year < y + 5) ? 1 : 0;
const size = (c, upto) => { for (let i = upto; i >= 0; i--) if (c.people[i]) return Math.log(c.people[i]); return Math.log(c.people.find(x => x)); };
const rich = (c, upto) => { for (let i = upto; i >= 0; i--) if (c.inc[i]) return Math.log(c.inc[i]); return 8.8; };

// What the world did, up to `warYear` for killing and income and `hungerYear` for hunger.
// `moves` lists [part, place in the rule, how much to add to what the records say]. The rest of
// that rule is then learned again around it, so a move changes one belief and not the average.
export function learn(w, warYear, hungerYear, moves = []) {
  const move = (rows, b, part) => {
    const mine = moves.filter(m => m[0] === part);
    return mine.length ? settle(rows, b.length, Object.fromEntries(mine.map(([, k, v]) => [k, b[k] + v]))) : b;
  };
  const f = w.first, W = [], G = [], H = [];
  for (const c of w.c) {
    for (let i = 1; i <= warYear - f; i++) {
      const a = c.L[i - 1], b = c.L[i];
      if (a != null && b != null) {
        const next = Math.max(0, ...c.near.map(n => w.c[n].L[i - 1] ?? 0));
        W.push([[1, a, five(c.L.slice(Math.max(0, i - 5), i)), next, size(c, i - 1) - 9, rich(c, i - 1) - 9,
          guarded(c, i + f), signed(c, i + f)], b, i, c.id]);
      }
      if (c.g[i] != null && c.g[i - 1] != null && b != null) G.push([[1, c.g[i - 1], b], c.g[i], i, c.id]);
    }
    for (let i = 2; i <= hungerYear - f; i++) {
      const [z2, z1, z0] = [c.z[i - 2], c.z[i - 1], c.z[i]];
      if (z2 == null || z1 == null || z0 == null || (c.raw[i] === FLOOR && c.raw[i - 1] === FLOOR)) continue;
      H.push([[1, z1 - z2, z1 + 1.3, c.g[i] ?? 0.02, c.L[i] ?? 0], z0 - z1, i, c.id]);
    }
  }
  const out = { war: least(W, 8), growth: least(G, 3), hunger: H.length > 60 ? least(H, 5) : null, rows: [W.length, G.length, H.length] };
  // Yearly momentum fades slower in smoothed records than in life. Keep only as much of it as
  // would have given the best four-year forecasts inside the years already seen.
  if (out.hunger) {
    let best = Infinity, keep = 1;
    for (const k of [0, 0.25, 0.5, 0.75, 1]) {
      const b = out.hunger.slice(); b[1] *= k;
      let e = 0;
      for (const c of w.c) for (let i = 1; i + 4 <= hungerYear - f; i++) {
        if (c.z[i - 1] == null || c.z[i] == null || c.z[i + 4] == null || c.raw[i] === FLOOR) continue;
        let z = c.z[i], d = z - c.z[i - 1];
        for (let s = 1; s <= 4; s++) { d = dot(b, [1, d, z + 1.3, 0.02, c.L[i] ?? 0]); z += d; }
        e += Math.abs(z - c.z[i + 4]);
      }
      if (e < best - 1e-9) { best = e; keep = k; }
    }
    out.hunger[1] *= keep;
  }
  out.war = move(W, out.war, "war");
  out.growth = move(G, out.growth, "growth");
  if (out.hunger) out.hunger = move(H, out.hunger, "hunger");
  // What the rules could not explain is kept as each country's own run of luck, and replayed. So a
  // bad year for the whole world stays one, and bad luck that lasted for years lasts for years.
  out.luck = {
    war: replay(W, out.war, x => bin(x[1])), growth: replay(G, out.growth, () => 0),
    hunger: out.hunger ? replay(H, out.hunger, () => 0) : null,
  };
  return out;
}
function replay(rows, b, kind) {
  const of = {}, start = {};
  for (const [x, y, i, who] of rows) {
    (of[who] ??= [])[i] = y - dot(b, x);
    ((start[i] ??= {})[kind(x)] ??= []).push(who);
  }
  const years = Object.keys(start).map(Number);
  return { of, start, years, last: Math.max(...years) };
}

// Runs the world forward. Peacekeepers already there are assumed to stay, and nothing signed or
// sent after `warYear` is used. `plan(c, year)` may return {guard, sign, hunger, war}: peacekeepers there,
// an agreement in force, and a push on hunger or killing each year, in the units of the rules.
export function run(w, rules, { warYear, hungerYear, until, runs = 300, seed = 1, plan, hungerStart }) {
  const f = w.first, N = w.c.length, rnd = dice(seed), from = Math.min(warYear, hungerYear);
  const steps = until - from, out = { from, until, war: [], hunger: [] };
  for (let y = from + 1; y <= until; y++) { out.war[y] = w.c.map(() => new Float64Array(runs)); out.hunger[y] = w.c.map(() => new Float64Array(runs)); }
  // Each country borrows the luck of one that was in the same state in the borrowed year, and
  // follows it for up to five years. All countries borrow from the same calendar years.
  const BLOCK = 5;
  const lender = (luck, year, kind) => {
    const start = luck.start[year] ?? luck.start[luck.last];
    let who = start[kind];
    for (let d = 1; !who && d < 6; d++) who = start[kind - d] ?? start[kind + d];
    return who[Math.floor(rnd() * who.length)];
  };
  const draw = luck => {
    const whole = luck.years.filter(y => y + BLOCK - 1 <= luck.last), from = whole.length ? whole : luck.years;
    return from[Math.floor(rnd() * from.length)];
  };
  const fixed = w.c.map(c => [size(c, warYear - f) - 9, rich(c, warYear - f) - 9]);
  const topL = Math.log(3e6);
  const kinds = rules.hunger ? ["war", "growth", "hunger"] : ["war", "growth"], at0 = {}, who = {};
  for (let r = 0; r < runs; r++) {
    let L = w.c.map(c => { const h = c.L.slice(Math.max(0, from - f - 4), from - f + 1).map(x => x ?? 0); return h; });
    let g = w.c.map(c => c.g[from - f] ?? 0.02);
    let z = w.c.map((c, i) => hungerStart ? hungerStart[i]?.[0] ?? null : c.z[hungerYear - f]);
    let dz = w.c.map((c, i) => hungerStart ? hungerStart[i]?.[1] ?? 0 : (c.z[hungerYear - f] ?? 0) - (c.z[hungerYear - f - 1] ?? c.z[hungerYear - f] ?? 0));
    for (let y = from + 1; y <= until; y++) {
      if ((y - from - 1) % BLOCK === 0) for (const k of kinds) { at0[k] = draw(rules.luck[k]) - (y - from - 1); who[k] = []; }
      const borrow = (k, i, kind) => {
        const luck = rules.luck[k], year = at0[k] + (y - from - 1);
        let got = luck.of[who[k][i]]?.[year];
        if (got == null) { // the lender's record ended: find another
          const again = year <= luck.last ? year : draw(luck);
          who[k][i] = lender(luck, again, kind);
          got = luck.of[who[k][i]]?.[again] ?? 0;
        }
        return got;
      };
      const now = L.map(h => h[h.length - 1]), nextL = [];
      for (let i = 0; i < N; i++) {
        const c = w.c[i], p = plan?.(c, y);
        if (y <= warYear) nextL[i] = c.L[y - f] ?? 0; // already on record when the forecast is made
        else {
          let near = 0;
          for (const n of c.near) if (now[n] > near) near = now[n];
          const m = dot(rules.war, [1, now[i], mean(L[i]), near, fixed[i][0], fixed[i][1], p?.guard ?? guarded(c, warYear), p?.sign ?? standing(c, warYear, y)]) + (p?.war ?? 0);
          const l = m + borrow("war", i, bin(now[i]));
          nextL[i] = l < Math.LN2 ? 0 : Math.min(topL, l); // less than one death is none
        }
        const gg = y <= warYear && c.g[y - f] != null ? c.g[y - f] : dot(rules.growth, [1, g[i], nextL[i]]) + borrow("growth", i, 0);
        g[i] = Math.max(-0.4, Math.min(0.4, gg));
        if (z[i] != null && y > hungerYear && rules.hunger) {
          dz[i] = dot(rules.hunger, [1, dz[i], z[i] + 1.3, g[i], nextL[i]]) + (p?.hunger ?? 0) + borrow("hunger", i, 0);
          z[i] = Math.max(-1.96, Math.min(1.3, z[i] + dz[i]));
        }
        out.war[y][i][r] = nextL[i];
        out.hunger[y][i][r] = z[i] == null ? NaN : share(z[i]);
      }
      for (let i = 0; i < N; i++) { L[i] = L[i].concat(nextL[i]).slice(-5); }
    }
  }
  return out;
}
