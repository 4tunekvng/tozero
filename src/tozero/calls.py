"""Calls on trials that have not reported yet, and how they are scored.

Two questions. Can the models tell which trials will work, better than giving every trial the
same chance? And does arguing add anything to a plain average of the same models alone?
"""

from math import ceil, log10, sqrt
from statistics import mean, pvariance

from .ledger import Ledger


def off(chance: float, yes: float) -> float:
    return (chance / 100 - yes) ** 2


def needed(pairs: list[tuple[float, float]]) -> int | None:
    """Trials to score before the first forecaster could be shown to beat the second.

    To see it 8 times in 10, at p below 0.05, if the first one's chances are exactly right.
    That is the best case, so this is the fewest it could take. Rounded up to two figures.
    """
    gains, spread = [], []
    for first, second in pairs:
        p = first / 100
        if_yes, if_no = (off(second, y) - off(first, y) for y in (1, 0))
        gain = p * if_yes + (1 - p) * if_no
        gains.append(gain)
        spread.append(p * (if_yes - gain) ** 2 + (1 - p) * (if_no - gain) ** 2)
    if not gains or not (gap := mean(gains)):
        return None
    count = ((1.96 + 0.84) * sqrt(mean(spread) + pvariance(gains)) / gap) ** 2
    step = 10 ** max(0, int(log10(max(count, 1))) - 1)
    return ceil(count / step) * step


def table(ledger: Ledger) -> dict:
    """Every trial with its calls, and each method's mean squared error once trials report."""
    trials, pairs = [], {}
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
        if both := alone.keys() & argued.keys():  # the same models for every method
            pairs[name] = [alone[k] for k in both], [argued[k] for k in both]
    average = {name: mean(alone) for name, (alone, _) in pairs.items()}
    after = {name: mean(argued) for name, (_, argued) in pairs.items()}
    same = mean(after.values()) if after else 50
    errors: dict = {"alone": [], "average": [], "argued": [], "same": []}
    for name, (alone, _) in pairs.items():
        if result := ledger.trials[name]["result"]:
            yes = float(result["yes"])
            errors["alone"].append(mean(off(c, yes) for c in alone))
            errors["average"].append(off(average[name], yes))
            errors["argued"].append(off(after[name], yes))
            errors["same"].append(off(same, yes))
    settings = ledger._json("trials.json")
    goals = sorted({p["goal"] for p in ledger.problems.values() if "call" in p["kinds"]})
    return {"goals": goals, "scored": len(errors["same"]),
            "needed": {"same": needed([(after[n], same) for n in pairs]),
                       "average": needed([(after[n], average[n]) for n in pairs])},
            "moved": round(mean(abs(after[n] - average[n]) for n in pairs)) if pairs else None,
            "error": {k: round(mean(v), 3) for k, v in errors.items() if v},
            "counts_as_yes": settings["counts_as_yes"], "left_out": settings["left_out"],
            "trials": trials}
