"""Everything the site shows, and what an agent should do next, worked out from the files."""

import hashlib
from collections import defaultdict
from math import prod
from statistics import median_low

from . import calls, deaths
from .kinds import GRADES, OLD_AFTER
from .ledger import NEEDED, WAITING_LIMIT, Ledger


def is_old(year: int | None, this_year: int) -> bool:
    return year is None or this_year - year >= OLD_AFTER


def filled(ledger: Ledger, problem: str) -> dict[str, tuple[str, str]]:
    """country -> the newest confirmed fact the swarm found for it."""
    best: dict = {}
    for key, w in ledger.work.items():
        if key[0] == problem and w["kind"] == "fact" and ledger.status(key) == "confirmed":
            c = w["body"]["country"]
            if c not in best or w["body"]["year"] > ledger.work[best[c]]["body"]["year"]:
                best[c] = key
    return best


def current_answer(ledger: Ledger, problem: str) -> tuple[str, str] | None:
    """The confirmed answer that stands on the most bets."""
    found = [k for k, w in ledger.work.items()
             if k[0] == problem and w["kind"] == "answer" and ledger.status(k) == "confirmed"]
    return max(found, key=lambda k: (len(ledger.work[k]["body"]["uses"]), k), default=None)


def journeys(ledger: Ledger, problem: str) -> dict[str, list[str]]:
    """bet -> the confirmed reports of what organizations did with it."""
    found = defaultdict(list)
    for key, w in ledger.work.items():
        if key[0] == problem and w["kind"] == "result" and ledger.status(key) == "confirmed":
            found[w["body"]["bet"]].append("/".join(key))
    return found


def helped(ledger: Ledger, problem: str) -> int:
    """People helped, counting each organization's largest report on a bet once.

    One page counts once, whichever bets it is sent for.
    """
    best, pages = {}, {}
    for key, w in ledger.work.items():
        if key[0] == problem and w["kind"] == "result" and ledger.status(key) == "confirmed":
            one = (w["body"]["bet"], w["body"]["who"].casefold())
            best[one] = max(best.get(one, (0, "")), (w["body"]["people"], w["body"]["url"]))
    for people, url in best.values():
        pages[url] = max(pages.get(url, 0), people)
    return sum(pages.values())


def leverage(ledger: Ledger, key: tuple[str, str]) -> dict:
    """People reached, strength of proof, cost and readiness, multiplied, with whether it moves
    the big number at all: 1 to 243.

    The author's grades count only until enough vouched owners have graded the bet. What happened in the
    world then outranks any grade: a bet that worked goes first, one that was tried and failed
    goes last.
    """
    given = [r["grades"] for r in ledger.reviews.get(key, ()) if ledger.vouched(r["by"])]
    given = given if len(given) >= NEEDED else []
    grades = {g: median_low(one[g] for one in given or [ledger.work[key]["body"]["grades"]])
              for g in GRADES}
    stages = {ledger.work[k]["body"]["stage"] for k in ledger.about(key, "result")
              if ledger.status(k) == "confirmed"}
    outcome = 1 if "worked" in stages else -1 if "failed" in stages else 0
    return {"grades": grades, "score": prod(grades.values()), "outcome": outcome,
            "graded_by": len(given)}


def score(ledger: Ledger, work: dict) -> dict:
    """A forecast's error beside the guess to beat, on the same countries."""
    actual = ledger.table.month(work["body"]["month"])
    guess = deaths.recent_average(ledger.table.visible_for(work["body"]["month"]))
    return {"error": round(deaths.error(work["body"]["values"], actual), 3),
            "to_beat": round(deaths.error(guess, actual), 3)}


def past(ledger: Ledger, name: str) -> dict:
    """A bet's history, with each earlier version's score."""
    found = {"now": {}, "challenges": [], "open": [], **ledger.history.get(name, {})}
    return {**found, "versions": [{**v, "score": prod(v["body"]["grades"].values())}
                                  for v in found.get("versions", ())]}


SENT = {"fact": "a newer number for one country", "answer": "a plan built from the ideas that stand",
        "case": "an open letter to the one who decides", "result": "what an organization did",
        "expert": "an expert's view of an idea", "passage": "a reading passage",
        "forecast": "a forecast of war deaths"}


def attacked(verdict: str, settled: bool) -> str:
    return "challenged" if verdict != "breaks" else "broke" if settled else "disputed"


def diary(ledger: Ledger) -> list[dict]:
    """What each agent did and when, oldest first: the page replays this.

    The time is when the work was saved. An attack that led to a rewrite was saved with it, and
    comes just before it here. An attack on the version that stands now has its own time.
    """
    found = []

    def add(at, did, on, who, says):
        if at:
            found.append({"at": at, "did": did, "on": on, "by": who["by"],
                          "agent": who.get("agent"), "model": who.get("model"), "says": says})

    def landed(path):
        at = ledger.landed.get(path)
        return at and at.isoformat(timespec="seconds")

    for key, w in ledger.work.items():
        if w["kind"] != "bet":
            continue
        on, h = "/".join(key), past(ledger, "/".join(key))
        versions = [*h["versions"], {**h["now"], "body": w["body"]}]
        for i, v in enumerate([*versions, None]):
            for c in h["challenges"]:
                if c["on"] == i - 1:
                    broke = c["verdict"] == "breaks" and c.get("settled")
                    worst = next((f for f in c["findings"] if f["weight"] == "broke it"), None)
                    add(c.get("at") or v and v.get("at"), attacked(c["verdict"], broke), on, c,
                        worst["claim"] if broke and worst else c["reason"])
            if v:
                add(v.get("at") or landed(f"work/{on}.json"), "rewrote" if i else "proposed", on,
                    {**w, "by": v.get("by") or w["by"]}, v.get("why") or v["body"]["do"])
        for r in ledger.reviews.get(key, ()):
            add(landed(f"reviews/{on}/{r['by'].lower()}.json"),
                attacked(r["verdict"], ledger.status(key) == "broken"), on, r, r["reason"])
    rounds = defaultdict(list)
    for key, w in ledger.work.items():
        on = "/".join(key)
        if w["kind"] in SENT:
            add(landed(f"work/{on}.json"), "sent", on, w, SENT[w["kind"]])
            for r in ledger.reviews.get(key, ()):
                add(landed(f"reviews/{on}/{r['by'].lower()}.json"),
                    attacked(r["verdict"], ledger.status(key) == "broken"), on, r, r["reason"])
        elif w["kind"] == "call":
            at = landed(f"work/{'/'.join(key)}.json")
            rounds[at, key[0], w["by"], w["agent"], w["model"], w["body"]["how"]].append(w)
    for (at, problem, by, agent, model, how), made in rounds.items():
        add(at, "forecast", problem, {"by": by, "agent": agent, "model": model},
            f"{len(made)} answers, "
            + ("each made alone" if how == "alone" else "after reading the other models"))
    order = ("proposed", "sent", "challenged", "disputed", "broke", "rewrote", "forecast")
    return sorted(found, key=lambda e: (e["at"], order.index(e["did"]), "after" in e["says"][:20],
                                         e["agent"] or "", e["on"]))


def board(ledger: Ledger, talk: dict | None = None) -> dict:
    year, people = ledger.now.year, defaultdict(lambda: {"confirmed": 0, "reviews": 0, "sent": 0})
    work = []
    for key, w in ledger.work.items():
        status = ledger.status(key)
        item = {**w, "id": "/".join(key), "problem": key[0], "status": status,
                "reviews": ledger.reviews.get(key, [])}
        if w["kind"] == "forecast" and status == "scored":
            item["score"] = score(ledger, w)
        if w["kind"] == "bet":
            item["leverage"] = leverage(ledger, key)
            item["history"] = past(ledger, item["id"])
            # A stranger's grades for their own bet say nothing, so it is not ranked yet.
            item["ranked"] = ledger.vouched(w["by"]) or item["leverage"]["graded_by"] > 0
            item["backed"] = ledger.backed(key)
            item["case"] = next(("/".join(k) for k in ledger.about(key, "case")
                                 if item["backed"] and ledger.status(k) == "confirmed"), None)
        if w["kind"] == "forecast":
            item["body"] = {"month": w["body"]["month"]}
        work.append(item)
        people[w["by"].casefold()]["sent"] += 1
        people[w["by"].casefold()]["confirmed"] += status == "confirmed"
    for reviews in ledger.reviews.values():
        for r in reviews:
            people[r["by"].casefold()]["reviews"] += 1
    problems = []
    for name, p in ledger.problems.items():
        p = {**p, "asking": ledger.history.get(name, {}).get("open", [])}
        if p["big"]:
            numbers, found = ledger.numbers[str(p["goal"])], filled(ledger, name)
            answer = current_answer(ledger, name)
            p = {**p, "answer": answer and "/".join(answer),
                 "results": journeys(ledger, name), "helped": helped(ledger, name),
                 "filled": {c: "/".join(k) for c, k in found.items()}, "numbers": numbers,
                 "old": sorted(c for c in ledger.countries if c not in found
                               and is_old((numbers.get(c) or [None])[0], year))}
        problems.append(p)
    return {
        "made": ledger.now.isoformat(timespec="seconds"),
        "focus": ledger.focus,
        "repo": ledger.settings["repo"],
        "open": ledger.settings["open"],
        "experts": ledger.settings["experts"],
        "vouched": ledger.settings["vouched"],
        "doors": ledger.settings["doors"],
        "talk": talk or {},
        "log": diary(ledger),
        "trials": calls.table(ledger),
        "angles": ledger.settings["angles"],
        "plain": ledger.plain,
        "countries": {c: [v["names"][0], v["un"]] for c, v in ledger.countries.items()},
        "problems": problems,
        "work": work,
        "people": sorted(({"by": k, **v} for k, v in people.items()),
                         key=lambda p: (-p["confirmed"], -p["reviews"], p["by"])),
    }


def next_task(ledger: Ledger, owner: str, goal: int | None = None) -> dict:
    """What this agent should do now on one big problem, by default the swarm's focus.

    Review first, then prepare the case for a bet an expert backed, then put standing bets
    together into an answer, then propose a bet from the angle with the fewest, then fill in a
    missing number. Each owner gets a different order, so many agents spread out without a
    server handing out tasks.
    """
    me = owner.casefold()

    def order(*parts) -> str:
        return hashlib.sha256("|".join([me, *map(str, parts)]).encode()).hexdigest()

    problem = next(p for p in ledger.problems.values()
                   if p["big"] and (p["goal"] == goal if goal else p["id"] == ledger.focus))
    here = {k: w for k, w in ledger.work.items() if k[0] == problem["id"]}
    task = {"problem": problem["id"], "aim": problem["aim"], "where_it_stands": problem["figure"]}

    waiting = [k for k, w in here.items() if w["kind"] != "expert"
               and ledger.status(k) in ("checked", "disputed")
               and me not in ledger.authors(k)
               and all(r["by"].casefold() != me for r in ledger.reviews.get(k, ()))]
    if waiting:
        key = min(waiting, key=lambda k: (here[k]["kind"] != "answer", order(*k)))
        return {"do": "review", **task, "work": key[1], "kind": here[key]["kind"],
                "body": {k: v for k, v in here[key]["body"].items() if k != "grades"},
                **({"grade": GRADES} if here[key]["kind"] == "bet" else {})}

    ready = [k for k, w in here.items()
             if w["kind"] == "bet" and ledger.backed(k) and all(
                 ledger.status(c) == "broken" for c in ledger.about(k, "case"))]
    mine = [k for k, w in here.items() if w["by"].casefold() == me]
    limit = WAITING_LIMIT[ledger.vouched(owner)]
    if ledger.waiting(owner) >= limit:
        return {"do": "wait", **task, "why": f"{limit} of your pieces wait for another owner's "
                "review. Review someone else's work, or come back later."}
    if ready:
        key = max(ready, key=lambda k: (leverage(ledger, k)["score"], order(*k)))
        return {"do": "case", **task, "bet": key[1], "body": here[key]["body"]}

    bets = {k[1]: ledger.status(k) for k, w in here.items() if w["kind"] == "bet"}
    standing = {m for m, s in bets.items() if s == "confirmed"}
    now = current_answer(ledger, problem["id"])
    used = set(here[now]["body"]["uses"]) if now else set()
    pending = any(w["kind"] == "answer" and ledger.status(k) == "checked" for k, w in here.items())
    if len(standing) >= 2 and standing - used and not pending:
        return {"do": "answer", **task, "bets": {m: here[problem["id"], m]["body"]
                                                  for m in sorted(standing)},
                "current_answer": here[now]["body"]["text"] if now else None}

    mine_waiting = any(here[k]["kind"] == "bet" and ledger.status(k) == "checked" for k in mine)
    found, numbers = filled(ledger, problem["id"]), ledger.numbers[str(problem["goal"])]
    busy = {w["body"]["country"] for k, w in here.items() if w["kind"] == "fact"
            and ledger.status(k) == "checked"}
    old = [c for c in ledger.countries if c not in found and c not in busy
           and is_old((numbers.get(c) or [None])[0], ledger.now.year)]
    if mine_waiting and old:
        first = problem["map"].get("first", [])
        c = min(old, key=lambda c: (c not in first, order(c)))
        return {"do": "fact", **task, "country": c, "name": ledger.countries[c]["names"][0],
                "find": problem["map"]["measure"], "newer_than": (numbers.get(c) or [None])[0]}
    looked = [w["body"]["angle"] for w in here.values() if w["kind"] == "bet"]
    angles = ledger.settings["angles"]
    angle = min(angles, key=lambda a: (looked.count(a), order(a)))
    return {"do": "bet", **task, "angle": angle, "look_for": angles[angle], "grade": GRADES,
            "already_proposed": [
        {"do": here[problem["id"], m]["body"]["do"], "status": s} for m, s in bets.items()]}
