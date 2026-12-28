"""Calls on trials that have not reported yet, and how they are scored.

The question is whether agents that argue do better than a plain average of the same agents
working alone. If they do not, the arguing is not worth its cost.
"""

from math import ceil
from statistics import mean

from .ledger import Ledger

# To see a gap of 0.05 in squared error 8 times in 10, at p below 0.05, when the gap between two
# methods varies from trial to trial by about 0.15. The 0.15 is a guess until trials report.
NEEDED = ceil(((1.96 + 0.84) * 0.15 / 0.05) ** 2)


def table(ledger: Ledger) -> dict:
    """Every trial with its calls, and each method's mean squared error once trials report."""
    trials, errors = [], {"alone": [], "average": [], "argued": [], "coin": []}
    made: dict = {name: [] for name in ledger.trials}
    for (problem, name), w in ledger.work.items():
        if w["kind"] == "call":
            made[w["body"]["trial"]].append({
                "id": f"{problem}/{name}", "by": w["by"], "agent": w["agent"], "model": w["model"],
                **{k: w["body"][k] for k in ("how", "chance", "why")}})
    for name, trial in ledger.trials.items():
        alone, argued = ({(c["by"].casefold(), c["model"].casefold()): c["chance"]
                          for c in made[name] if c["how"] == how} for how in ("alone", "argued"))
        trials.append({**trial, "calls": made[name],
                       "alone": round(mean(alone.values())) if alone else None,
                       "argued": round(mean(argued.values())) if argued else None})
        both = alone.keys() & argued.keys()  # the same models on the same trial for every method
        if trial["result"] and both:
            alone, argued = [alone[k] for k in both], [argued[k] for k in both]
            yes = float(trial["result"]["yes"])

            def off(chance, yes=yes):
                return (chance / 100 - yes) ** 2

            errors["alone"].append(mean(map(off, alone)))
            errors["average"].append(off(mean(alone)))
            errors["argued"].append(off(mean(argued)))
            errors["coin"].append(off(50))
    settings = ledger._json("trials.json")
    goals = sorted({p["goal"] for p in ledger.problems.values() if "call" in p["kinds"]})
    return {"goals": goals, "needed": NEEDED, "scored": len(errors["coin"]),
            "error": {k: round(mean(v), 3) for k, v in errors.items() if v},
            "counts_as_yes": settings["counts_as_yes"], "left_out": settings["left_out"],
            "trials": trials}
