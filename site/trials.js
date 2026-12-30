// Holds the simulated world against what really happened. Each test stands at the start of some
// year, hands the engine only what was on record then, runs five years on, and opens the answer.
import { learn, run, quantile, score } from "./engine.js";

const mean = a => a.length ? a.reduce((s, x) => s + x, 0) / a.length : NaN;
const AHEAD = [1, 2, 3, 4, 5];
export const RUNS = 200;
// Killing up to last year, and hunger up to two years ago, which is how late the records come out.
export const known = T => ({ warYear: T - 1, hungerYear: T - 2, until: T + 5 });

// `moves` changes what was learned; without any the records decide.
const at = (w, T, moves, extra) => {
  const k = known(T), rules = learn(w, k.warYear, k.hungerYear, moves);
  return { rules, out: run(w, rules, { ...k, runs: RUNS, seed: T, ...extra }) };
};
const band = a => { const s = [...a].sort((x, y) => x - y); return { lo: quantile(s, 0.1), mid: quantile(s, 0.5), hi: quantile(s, 0.9), s }; };

// Killing: the average of ln(1 + deaths) over the five years after the start.
export function killing(w, T, out, i) {
  const c = w.c[i], f = w.first, real = AHEAD.map(k => c.L[T + k - f]);
  if (real.some(x => x == null) || c.L[T - 1 - f] == null) return null;
  const before = c.L.slice(Math.max(0, T - 5 - f), T - f).filter(x => x != null);
  if (Math.max(...before) < Math.log(26)) return null; // only places with 25 deaths in one of the last five years
  const sums = Array.from({ length: RUNS }, (_, r) => mean(AHEAD.map(k => out.war[T + k][i][r])));
  const big = Array.from({ length: RUNS }, (_, r) => AHEAD.some(k => out.war[T + k][i][r] >= Math.log(1001)) ? 1 : 0);
  // The same five years added up, for telling people: one terrible year is not averaged away.
  const add = band(Array.from({ length: RUNS }, (_, r) => AHEAD.reduce((s, k) => s + Math.expm1(out.war[T + k][i][r]), 0)));
  const total = [real.reduce((s, x) => s + Math.expm1(x), 0), add.lo, add.mid, add.hi].map(Math.round);
  return { id: c.id, T, total, real: mean(real), ...band(sums), same: c.L[T - 1 - f], usual: mean(before),
    p: mean(big), was: before.some(x => x >= Math.log(1001)) ? 1 : 0, war: real.some(x => x >= Math.log(1001)) ? 1 : 0 };
}
// Hunger: the percent of people undernourished five years after the start.
export function hunger(w, T, out, i) {
  const c = w.c[i], f = w.first, real = c.raw[T + 5 - f], now = c.raw[T - 2 - f], then = c.raw[T - 7 - f];
  if (real == null || now == null || now <= 50 || isNaN(out.hunger[T + 5][i][0])) return null;
  const b = band(Array.from(out.hunger[T + 5][i], x => x * 100));
  return { id: c.id, T, real: real / 10, ...b, same: now / 10,
    trend: then == null ? null : Math.min(95, Math.max(2.5, (now + (now - then) * 7 / 5) / 10)) };
}
// Year by year, for the drawing: the range without the plan, and the middle.
const path = (o, key, years, i) => years.map(y => { const b = band(Array.from(o[key][y][i])); return [b.lo, b.mid, b.hi].map(x => +x.toFixed(4)); });
const off = (rows, key) => mean(rows.filter(r => r[key] != null).map(r => Math.abs(r[key] - r.real)));
const above = rows => mean(rows.map(r => r.real > r.hi + 1e-9 ? 1 : 0));
const below = rows => mean(rows.map(r => r.real < r.lo - 1e-9 ? 1 : 0));
const caught = rows => mean(rows.map(r => r.real >= r.lo - 1e-9 && r.real <= r.hi + 1e-9 ? 1 : 0));

// Harder rivals than "nothing changes", all learned only from stretches that ended before T: a
// straight line for how many are killed, the plain share of places that went to war, and a
// formula for the odds that knows nothing but the last five years of deaths.
const signs = a => [1, a.at(-1) / 5, mean(a) / 5, Math.max(...a) / 5];
const odds = (b, x) => 1 / (1 + Math.exp(-b.reduce((s, v, i) => s + v * x[i], 0)));
const fit = seen => {
  const b = [0, 0, 0, 0];
  for (let n = 0; n < 3000; n++) {
    const g = [0, 0, 0, 0];
    for (const [x, y] of seen) { const e = odds(b, x) - y; for (let i = 0; i < 4; i++) g[i] += e * x[i]; }
    for (let i = 0; i < 4; i++) b[i] -= 2 * g[i] / seen.length;
  }
  return b;
};
// The same formula for one single year, `gap` years after the last record.
export function oneYear(w, gap) {
  const seen = [];
  for (const c of w.c) for (let i = 5; i - 1 + gap < c.L.length; i++) {
    const a = c.L.slice(i - 5, i), y = c.L[i - 1 + gap];
    if (y != null && a.every(x => x != null) && Math.max(...a) >= Math.log(26)) seen.push([signs(a), y >= Math.log(1001) ? 1 : 0]);
  }
  const b = fit(seen);
  return a => odds(b, signs(a.map(x => x ?? 0)));
}
export function simple(w, T) {
  const f = w.first, xy = [], war = [[0, 0], [0, 0]], seen = [];
  for (const c of w.c) for (let t = f + 5; t + 5 <= T - 1; t++) {
    const a = c.L.slice(t - 5 - f, t - f), b = AHEAD.map(k => c.L[t + k - f]);
    if ([...a, ...b].some(x => x == null) || Math.max(...a) < Math.log(26)) continue;
    const was = Math.max(...a) >= Math.log(1001) ? 1 : 0, is = Math.max(...b) >= Math.log(1001) ? 1 : 0;
    xy.push([mean(a), mean(b)]); war[was][0]++; war[was][1] += is; seen.push([signs(a), is]);
  }
  if (xy.length < 30) return null;
  const mx = mean(xy.map(p => p[0])), my = mean(xy.map(p => p[1]));
  const m = mean(xy.map(p => (p[0] - mx) * (p[1] - my))) / mean(xy.map(p => (p[0] - mx) ** 2));
  const b = fit(seen);
  return { line: x => my + m * (x - mx), rate: war.map(([n, k]) => (k + 1) / (n + 2)), formula: a => odds(b, signs(a)) };
}

export function backtest(w, years, moves) {
  const kill = [], food = [];
  for (const T of years) {
    const { out, rules } = at(w, T, moves), rival = simple(w, T);
    w.c.forEach((_, i) => {
      if (T + 5 <= w.last) { const k = killing(w, T, out, i); if (k) kill.push({ ...k, line: rival?.line(k.usual) ?? null, rate: rival?.rate[k.was] ?? null, formula: rival?.formula(w.c[i].L.slice(T - 5 - w.first, T - w.first).map(x => x ?? 0)) ?? null }); }
      if (rules.hunger && T + 5 <= w.hungerLast) { const h = hunger(w, T, out, i); if (h) food.push(h); }
    });
  }
  const brier = key => mean(kill.filter(r => r[key] != null).map(r => (r[key] - r.war) ** 2));
  return { kill, food,
    killing: { n: kill.length, sim: off(kill, "mid"), same: off(kill, "same"), usual: off(kill, "usual"), line: off(kill, "line"), caught: caught(kill), above: above(kill), below: below(kill),
      war: { sim: brier("p"), was: brier("was"), rate: brier("rate"), formula: brier("formula") } },
    hunger: { n: food.length, sim: off(food, "mid"), same: off(food, "same"), trend: off(food, "trend"), caught: caught(food), above: above(food), below: below(food) } };
}

// Every start of every plan in the lists, whether or not it went well.
export function starts(w) {
  const list = [];
  for (const c of w.c) {
    // A second mission within a year of the last one is the same stay.
    const spans = [...c.missions].sort((a, b) => a[0] - b[0]);
    let end = -9;
    for (const [a, b] of spans) { if (a > end + 1) list.push({ plan: "peacekeepers", id: c.id, T: a }); end = Math.max(end, b); }
    let last = -9;
    for (const y of c.peace) { if (y > last + 4) { list.push({ plan: "agreement", id: c.id, T: y }); last = y; } }
  }
  for (const p of w.past.programs) for (const [T, ids] of Object.entries(p.starts)) for (const id of ids) list.push({ plan: p.id, id, T: +T });
  return list;
}

// For each start: what the world without the plan expected, what the learned rules said the plan
// would do, and what happened. Then the same miss for places that did not get the plan that year.
export function tried(w, moves, first = 1996) {
  const all = starts(w), rows = [], left = [], cache = {}, planned = {};
  // Did this place have the same kind of plan at any time from four years before to four after?
  const has = (c, T, plan) => plan === "peacekeepers" ? c.missions.some(([a, b]) => a <= T + 4 && b >= T - 4)
    : plan === "agreement" ? c.peace.some(y => Math.abs(y - T) <= 4)
    : all.some(s => s.plan === plan && s.id === c.id && Math.abs(s.T - T) <= 4);
  for (const s of all) {
    const food = !["peacekeepers", "agreement"].includes(s.plan), i = w.at[s.id];
    if (i == null || s.T < (food ? 2009 : first) || s.T + 5 > (food ? w.hungerLast : w.last)) { left.push({ ...s, why: i == null ? "no records" : "too early or too recent" }); continue; }
    const base = cache[s.T] ??= at(w, s.T, moves);
    const without = (food ? hunger : killing)(w, s.T, base.out, i);
    if (!without) { left.push({ ...s, why: food ? "hunger was already under 5%, or no figure" : "under 25 deaths a year before it, or no figure" }); continue; }
    const years = Array.from({ length: food ? 7 : 6 }, (_, k) => s.T + 5 - (food ? 6 : 5) + k);
    const row = { ...s, food, ...without, years, path: path(base.out, food ? "hunger" : "war", years, i), with: null };
    delete row.s;
    if (!food) {
      // One run holds every start of this kind of plan in this year.
      const o = planned[s.plan + s.T] ??= run(w, base.rules, { ...known(s.T), runs: RUNS, seed: s.T, plan: (c, y) =>
        y >= s.T && (s.plan === "peacekeepers" || y < s.T + 5) && all.some(a => a.plan === s.plan && a.T === s.T && a.id === c.id) ? (s.plan === "peacekeepers" ? { guard: 1 } : { sign: 1 }) : undefined });
      const k = killing(w, s.T, o, i);
      row.with = k.mid; row.total.push(k.total[2]);
      row.planned = path(o, "war", years, i).map(b => b[1]);
    }
    rows.push(row);
  }
  const plans = {};
  for (const plan of new Set(all.map(s => s.plan))) {
    const mine = rows.filter(r => r.plan === plan);
    if (!mine.length) continue;
    // Everyone without the plan, by start year. A place's gap is how far it missed what was expected
    // of it, less the same miss for the ten without the plan that began nearest to its level.
    const food = mine[0].food, rest = {};
    for (const T of new Set(mine.map(r => r.T))) rest[T] = w.c.map((c, i) => has(c, T, plan) ? null : (food ? hunger : killing)(w, T, cache[T].out, i)).filter(Boolean);
    const ten = r => rest[r.T].filter(o => o.id !== r.id).sort((a, b) => Math.abs(a.same - r.same) - Math.abs(b.same - r.same)).slice(0, 10);
    const gap = r => r.real - r.mid - mean(ten(r).map(o => o.real - o.mid));
    // The largest wars have nobody like them. A start has a fair match when the ten began, on
    // average, within three times its deaths, or within 5 points of its hunger.
    const fair = r => Math.abs(mean(ten(r).map(o => o.same)) - r.same) <= (food ? 5 : Math.log(3));
    const other = Object.fromEntries(Object.entries(rest).map(([T, a]) => [T, a.map(gap)]));
    const weigh = some => {
      const pairs = some.map(r => ({ id: r.id, d: gap(r) })), ids = [...new Set(pairs.map(p => p.id))];
      let x = 7;
      const rnd = () => (x = x * 48271 % 2147483647) / 2147483647, one = a => a[Math.floor(rnd() * a.length)];
      const g = mean(pairs.map(p => p.d)), boot = [], fake = [];
      for (let b = 0; b < 2000; b++) {
        boot.push(mean(ids.map(() => one(ids)).flatMap(id => pairs.filter(p => p.id === id).map(p => p.d)))); // shuffle whole countries
        fake.push(mean(some.map(r => one(other[r.T])))); // the gap a group that got nothing shows by luck
      }
      boot.sort((a, b) => a - b); fake.sort((a, b) => a - b);
      // Keep the wider of the two answers to "how much of this could be luck".
      return { n: some.length, gap: g, lo: Math.min(quantile(boot, 0.025), g - quantile(fake, 0.975)), hi: Math.max(quantile(boot, 0.975), g - quantile(fake, 0.025)) };
    };
    const { n: matched, ...answer } = weigh(mine.filter(fair));
    plans[plan] = { n: mine.length, food, caught: caught(mine), sim: off(mine, "mid"), with: off(mine, "with"), same: off(mine, "same"),
      matched, ...answer, everyone: weigh(mine), better: mean(mine.map(r => r.real < r.mid ? 1 : 0)) };
  }
  return { rows, left, plans };
}

// The guessing game: did it go down, stay about the same, or go up? Killing is five years before
// against five years after. Hunger is the last count before against the count five years on.
export const CUT = { war: 0.25, hunger: 0.1 };
export const pile = (after, before, cut) => after < before * (1 - cut) ? 0 : after > before * (1 + cut) ? 2 : 1;
const sum = a => a.reduce((s, x) => s + Math.expm1(x ?? 0), 0);
export const five = (w, o, i, T) => Array.from(o.war[T + 1][i], (_, r) => sum(AHEAD.map(k => o.war[T + k][i][r])));
export const recorded = (w, i, from, to) => sum(w.c[i].L.slice(from - w.first, to + 1 - w.first));
export function guesses(w, rows) {
  const all = starts(w), seen = {}, out = {};
  for (const { plan, id, T, food } of rows) {
    const i = w.at[id], k = known(T), f = w.first;
    // For war the computer is told what was tried. It has no rule for what a food program does.
    const o = seen[(food ? "food" : plan) + T] ??= run(w, learn(w, k.warYear, k.hungerYear), { ...k, runs: RUNS, seed: T, plan: food ? undefined : (c, y) =>
      y >= T && (plan === "peacekeepers" || y < T + 5) && all.some(a => a.plan === plan && a.T === T && a.id === c.id) ? (plan === "peacekeepers" ? { guard: 1 } : { sign: 1 }) : undefined });
    // Five years against five years: a country with fewer on record is left out.
    if (!food && [-5, -4, -3, -2, -1, ...AHEAD].some(k => w.c[i].L[T + k - f] == null)) continue;
    const before = food ? w.c[i].raw[T - 2 - f] / 10 : recorded(w, i, T - 5, T - 1), after = food ? w.c[i].raw[T + 5 - f] / 10 : recorded(w, i, T + 1, T + 5);
    const worlds = food ? Array.from(o.hunger[T + 5][i], x => x * 100) : five(w, o, i, T), cut = CUT[food ? "hunger" : "war"], piles = [0, 0, 0];
    for (const x of worlds) piles[pile(x, before, cut)]++;
    out[`${plan}/${id}-${T}`] = { before, after, piles, says: piles.indexOf(Math.max(...piles)), was: pile(after, before, cut) };
  }
  return out;
}

// The same five-year hunger test, starting from the number the UN had printed at the time.
export function asPrinted(w, moves) {
  const f = w.first, out = [];
  w.past.printed_years.forEach(([now, then, when], k) => {
    const start = w.c.map(c => { const p = w.past.countries[c.id].printed?.[k]; if (!p) return null; const z = score(p[0] / 1000); return [z, (z - score(p[1] / 1000)) / 5]; });
    const rules = learn(w, now + 1, now, moves);
    const o = run(w, rules, { warYear: now + 1, hungerYear: now, until: now + 5, runs: RUNS, seed: now, hungerStart: start });
    const rows = [];
    w.c.forEach((c, i) => {
      const p = w.past.countries[c.id].printed?.[k], real = c.raw[now + 5 - f], today = c.raw[now - f];
      if (!p || real == null || today == null || p[0] <= 50) return;
      rows.push({ id: c.id, T: now, real: real / 10, ...band(Array.from(o.hunger[now + 5][i], x => x * 100)), same: p[0] / 10, today: today / 10 });
    });
    out.push({ when, now, n: rows.length, sim: off(rows, "mid"), same: off(rows, "same"), caught: caught(rows), revised: mean(rows.map(r => Math.abs(r.same - r.today))) });
  });
  return out;
}

// How often did hunger, or killing, fall by at least this much in five years anywhere since the records began?
export function everFell(w, cut, minimum = 100) {
  let n = 0, hit = 0; const who = [];
  for (const c of w.c) for (let i = 0; i + 5 < c.raw.length; i++) {
    if (c.raw[i] == null || c.raw[i + 5] == null || c.raw[i] < minimum) continue;
    n++; if (c.raw[i + 5] <= c.raw[i] * (1 - cut)) { hit++; who.push([c.name, w.first + i]); }
  }
  return { n, hit, who };
}

// What would happen from here. `plan` as in the engine; returns yearly ranges for one country.
export function ahead(w, id, { plan, moves, runs = 300, until = w.last + 6 } = {}) {
  const rules = learn(w, w.last, w.hungerLast, moves), i = w.at[id];
  const o = run(w, rules, { warYear: w.last, hungerYear: w.hungerLast, until, runs, seed: 1, plan });
  const years = Array.from({ length: until - w.last }, (_, k) => w.last + 1 + k);
  const total = band(Array.from({ length: runs }, (_, r) => years.reduce((s, y) => s + Math.expm1(o.war[y][i][r]), 0)));
  return { years, war: path(o, "war", years, i), hunger: isNaN(o.hunger[until][i][0]) ? null : path(o, "hunger", years, i),
    odds: mean(Array.from({ length: runs }, (_, r) => years.some(y => o.war[y][i][r] >= Math.log(1001)) ? 1 : 0)), total: [total.lo, total.mid, total.hi] };
}
