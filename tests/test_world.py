"""The simulated world: it must not see the future, and its page must show what its tests found."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HEAD = """
import { readFileSync } from "node:fs";
import * as E from "SITE/engine.js";
import * as T from "SITE/trials.js";
const read = f => JSON.parse(readFileSync("SITE/" + f, "utf8"));
const say = x => console.log(JSON.stringify(x));
""".replace("SITE", (ROOT / "site").as_posix())


def node(code):
    done = subprocess.run(["node", "--input-type=module", "-e", HEAD + code],
                          capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_a_forecast_does_not_move_when_the_future_changes():
    same = node("""
      const start = 2013, a = read("past.json"), b = read("past.json");
      for (const c of Object.values(b.countries)) {
        const cut = (list, first, from) => list && list.map((x, i) => first + i >= from ? 77777 : x);
        c.war = cut(c.war, 1989, start); c.income = cut(c.income, 1989, start);
        c.people = cut(c.people, 1989, start);
        c.hunger = c.hunger && c.hunger.map((x, i) => 2001 + i >= start - 1 ? 900 : x);
        c.peace = c.peace.filter(y => y < start).concat(start, start + 2);
        c.missions = c.missions.filter(m => m[0] < start).concat([[start, 2025]]);
      }
      const go = past => { const w = E.load(past), k = T.known(start);
        const o = E.run(w, E.learn(w, k.warYear, k.hungerYear), { ...k, runs: 20, seed: 3 });
        return JSON.stringify([start, start + 5].map(y => [o.war[y], o.hunger[y]].map(m => m.map(r => [...r])))); };
      say([go(a) === go(b), go(a).length > 1000]);
    """)
    assert same == [True, True]


def test_a_mission_that_later_ended_is_not_known_to_end():
    assert node("""
      const past = read("past.json"), later = read("past.json");
      later.countries.MLI.missions = [[2013, 2025]];
      const go = p => { const w = E.load(p), o = E.run(w, E.learn(w, 2015, 2014),
        { warYear: 2015, hungerYear: 2014, until: 2025, runs: 20, seed: 3 }); return [...o.war[2025][w.at.MLI]].join(); };
      say(go(past) === go(later));
    """)


def test_the_page_shows_what_the_tests_find_now():
    now = node("""
      const w = E.load(read("past.json")), b = T.backtest(w, [2013, 2014, 2015, 2016, 2017, 2018, 2019, 2020]);
      say({ killing: b.killing, hunger: b.hunger });
    """)
    shown = json.loads((ROOT / "site/trial.json").read_text("utf-8"))["kept"]
    for part in ("killing", "hunger"):
        assert shown[part]["n"] == now[part]["n"]
        for key in ("sim", "same", "caught"):
            assert abs(shown[part][key] - now[part][key]) < 1e-3, (part, key)


def test_the_guessing_game_plays_what_the_simulation_finds_now():
    now = node("""
      const w = E.load(read("past.json")), rows = read("trial.json").rows.filter(r => r.T === 2013);
      say(T.guesses(w, rows));
    """)
    trial = json.loads((ROOT / "site/trial.json").read_text("utf-8"))
    rows = {f"{r['plan']}/{r['id']}-{r['T']}" for r in trial["rows"]}
    assert len(now) > 5 and rows - set(trial["guess"]) == {"agreement/SSD-2012"}  # one year on record
    for key, g in now.items():
        assert trial["guess"][key]["piles"] == g["piles"] and trial["guess"][key]["was"] == g["was"], key
    for key, g in trial["guess"].items():
        assert sum(g["piles"]) == 200 and g["before"] > 0, key
        assert g["was"] == (0 if g["after"] < g["before"] else 2) or abs(g["after"] / g["before"] - 1) <= .2501, key


def test_a_plan_that_cuts_killing_cuts_it_and_a_plan_that_does_nothing_changes_nothing():
    cut, nothing = node("""
      const w = E.load(read("past.json")), go = plan => T.ahead(w, "NGA", { runs: 200, plan }).total[1], base = go();
      say([go((c) => c.id === "NGA" ? { war: -0.5 } : undefined) / base, go(() => undefined) / base]);
    """)
    assert cut < 0.7
    assert nothing == 1


def test_shares_stay_between_none_and_all_and_turn_back():
    worst, low, high = node("""
      const p = [0.025, 0.1, 0.33, 0.5, 0.78];
      say([Math.max(...p.map(x => Math.abs(E.share(E.score(x)) - x))), E.share(-9), E.share(9)]);
    """)
    assert worst < 1e-4 and low >= 0 and high <= 1


def test_the_records_and_the_page_agree():
    sys.path.insert(0, str(ROOT / "world"))
    import build
    past = json.loads((ROOT / "site/past.json").read_text("utf-8"))["countries"]
    for number, _, *cells in build.lines("war-deaths.txt"):
        assert past[build.UCDP[number]]["war"] == build.unroll(cells), number
    for iso, *cells in build.lines("hunger.txt"):
        if iso in past:
            assert past[iso]["hunger"] == build.unroll(cells), iso


def test_every_start_is_either_tested_or_has_a_reason():
    trial = json.loads((ROOT / "site/trial.json").read_text("utf-8"))
    total = node('say(T.starts(E.load(read("past.json"))).length)')
    assert len(trial["rows"]) + len(trial["left"]) == total
    assert all(x["why"] for x in trial["left"])


def test_a_frozen_forecast_cannot_be_written_again():
    done = subprocess.run(["node", "world/score.mjs", "--freeze", "2027"], cwd=ROOT,
                          capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "already frozen" in done.stderr


def test_moving_a_rule_moves_that_belief_and_learns_the_rest_again():
    by_hand, around, average = node("""
      const w = E.load(read("past.json")), a = E.learn(w, 2014, 2013), b = E.learn(w, 2014, 2013, [["war", 3, 0.1]]);
      const miss = r => { let s = 0, n = 0; for (const years of Object.values(r.luck.war.of)) for (const e of years) if (e != null) { s += e; n++; } return s / n; };
      say([b.war[3] - a.war[3], Math.abs(b.war[0] - a.war[0]), Math.abs(miss(b))]);
    """)
    assert abs(by_hand - 0.1) < 1e-9
    assert around > 0.001
    assert average < 1e-6


def forecast_desk(tmp_path):
    """A scratch copy of the files that freeze and grade a forecast."""
    for folder in ("site", "world"):
        (tmp_path / folder).mkdir()
    for name in ("site/engine.js", "site/trials.js", "site/past.json", "site/2027.json", "world/score.mjs"):
        shutil.copy(ROOT / name, tmp_path / name)
    (tmp_path / "package.json").write_text('{"type": "module"}', "utf-8")
    return lambda *do: subprocess.run(["node", "world/score.mjs", *do], cwd=tmp_path,
                                      capture_output=True, text=True, check=False)


def test_a_result_on_the_edge_of_the_range_is_inside_it(tmp_path):
    desk = forecast_desk(tmp_path)
    past = json.loads((tmp_path / "site/past.json").read_text("utf-8"))
    frozen = json.loads((tmp_path / "site/2027.json").read_text("utf-8"))["countries"]
    past["last"] = 2027
    for iso, c in past["countries"].items():
        c["war"] += [0, frozen[iso]["killed"][0]]
        c["income"] += [None, None]
    (tmp_path / "site/past.json").write_text(json.dumps(past), "utf-8")
    assert json.loads(desk("--grade", "2027").stdout)["in_range"] == 1


def test_a_year_that_has_begun_is_neither_frozen_nor_graded(tmp_path):
    desk = forecast_desk(tmp_path)
    late = desk("--freeze", "2026")
    assert late.returncode != 0 and "already begun" in late.stderr
    path = tmp_path / "site/2027.json"
    path.write_text(path.read_text("utf-8").replace('"made": "2026-', '"made": "2027-'), "utf-8")
    past = json.loads((tmp_path / "site/past.json").read_text("utf-8"))
    past["last"] = 2027
    (tmp_path / "site/past.json").write_text(json.dumps(past), "utf-8")
    assert "not graded" in desk("--grade", "2027").stderr


def test_a_plan_is_compared_only_where_something_like_it_exists():
    plans = json.loads((ROOT / "site/trial.json").read_text("utf-8"))["plans"]
    assert all(0 < p["matched"] <= p["n"] for p in plans.values())
    assert sum(p["matched"] for p in plans.values()) == 130
    assert plans["peacekeepers"]["matched"] < plans["peacekeepers"]["n"]
