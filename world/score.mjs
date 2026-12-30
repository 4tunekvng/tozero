// node world/score.mjs            runs every test and writes site/trial.json, which the page shows
// node world/score.mjs --freeze 2027   writes this year's forecast of a year nobody has seen
// node world/score.mjs --grade 2027    scores it once the records hold that year
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { load, learn, run, quantile } from "../site/engine.js";
import { backtest, tried, asPrinted, oneYear, guesses } from "../site/trials.js";

const at = p => new URL(p, import.meta.url);
const w = load(JSON.parse(readFileSync(at("../site/past.json"), "utf8")));
const years = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
const short = x => JSON.stringify(x, (_, v) => typeof v === "number" ? +v.toFixed(5) : v);
const [, , job, year] = process.argv;
const frozen = at(`../site/${year}.json`);

if (!job) {
  const all = tried(w);
  const past = {
    // The rules were settled on the practice years. The kept years were opened once, afterwards.
    practice: { killing: backtest(w, years(2001, 2007)).killing, hunger: backtest(w, years(2008, 2012)).hunger },
    kept: (({ killing, hunger }) => ({ killing, hunger }))(backtest(w, years(2013, 2020))),
    printed: asPrinted(w), plans: all.plans, rows: all.rows, left: all.left, guess: guesses(w, all.rows),
  };
  writeFileSync(at("../site/trial.json"), short(past));
  console.log(short(past.kept), short(past.plans));
} else if (job === "--freeze") {
  if (existsSync(frozen)) throw new Error(`${year} is already frozen, and a forecast is never rewritten`);
  const y = +year, rules = learn(w, w.last, w.hungerLast), formula = oneYear(w, y - w.last);
  if (y <= new Date().getUTCFullYear()) throw new Error(`${y} has already begun, so it would not be a forecast`);
  if (y <= w.last) throw new Error(`${y} is already in the records`);
  const runs = 1000, o = run(w, rules, { warYear: w.last, hungerYear: w.hungerLast, until: y, runs, seed: 1 });
  const countries = Object.fromEntries(w.c.map((c, i) => {
    const s = [...o.war[y][i]].sort((a, b) => a - b), last = c.L.slice(-5), active = Math.max(...last) >= Math.log(26);
    return [c.id, { chance: s.filter(x => x >= Math.log(1001)).length / runs, killed: [0.1, 0.5, 0.9].map(q => Math.round(Math.expm1(quantile(s, q)))), rival: +formula(last).toFixed(3), active }];
  }));
  writeFileSync(frozen, JSON.stringify({ year: y, made: new Date().toISOString().slice(0, 10), records_to: w.last,
    rival: "the same chance from a formula that knows only the last five years of deaths", active: "25 or more killed in one of the last five years; only these are graded",
    says: "chance of 1,000 or more people killed in organized violence that year, and a range for how many", countries }, null, 1) + "\n");
} else if (job === "--grade") {
  const f = JSON.parse(readFileSync(frozen, "utf8")), y = f.year - w.first;
  if (f.year > w.last) { console.log(`The records stop at ${w.last}. Nothing to grade yet.`); process.exit(0); }
  if (f.made >= `${f.year}-01-01`) throw new Error(`${year}.json was made after ${year} began, so it is not graded`);
  const rows = Object.entries(f.countries).filter(([id, p]) => p.active && w.c[w.at[id]].L[y] != null).map(([id, p]) => ({ ...p, before: w.c[w.at[id]].L[f.records_to - w.first] >= Math.log(1001) ? 1 : 0, real: Math.round(Math.expm1(w.c[w.at[id]].L[y])) }));
  const brier = g => rows.reduce((s, r) => s + (g(r) - (r.real >= 1000 ? 1 : 0)) ** 2, 0) / rows.length;
  console.log(short({ n: rows.length, simulation: brier(r => r.chance), formula: brier(r => r.rival), "same as the last year on record": brier(r => r.before),
    in_range: rows.filter(r => r.real >= r.killed[0] && r.real <= r.killed[2]).length / rows.length }));
}
