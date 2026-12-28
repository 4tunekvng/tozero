"""Change a bet without losing what it said, who broke it, or why it changed."""

import json

from .kinds import KINDS, words
from .ledger import Ledger
from .sources import Refused


def save(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def revise(ledger: Ledger, bet: str, body: dict, why: str, by: str, accept: tuple = ()) -> None:
    """The old text moves to the history with its reviews and all the work that stood on it:
    experts' views, open letters, reports and answers.

    Nobody has judged the new text, so it starts with none of them. An attack broke the old text
    only if it was settled, or if the person revising accepts it by naming its owner in `accept`.
    """
    key = tuple(bet.split("/"))
    if key not in ledger.work or ledger.work[key]["kind"] != "bet":
        raise Refused(f"there is no bet called {bet}")
    words(why, "why", 20, 300)
    old = ledger.work[key]
    if body == old["body"]:
        raise Refused("nothing changed")
    KINDS["bet"](body, ledger.context(key[0]))
    broken, accept = ledger.status(key) == "broken", {a.casefold() for a in accept}
    if accept - {r["by"].casefold() for r in ledger.reviews.get(key, ()) if r["verdict"] == "breaks"}:
        raise Refused("you can only accept an attack that says this bet breaks")
    past = ledger.history.get(bet, {"now": None, "versions": [], "challenges": [], "open": []})
    made = past["now"] or {"at": None, "why": None}
    on = len(past["versions"])
    past["versions"].append({**made, "body": old["body"]})
    for r in ledger.reviews.get(key, ()):
        broke = r["verdict"] == "breaks" and (broken or r["by"].casefold() in accept)
        past["challenges"].append({
            "on": on, "by": r["by"], "agent": r["agent"], "model": r["model"], "verdict": r["verdict"],
            "settled": broke, "reason": r["reason"], "grades": r["grades"], "findings": [{
                "weight": "broke it" if broke else "serious" if r["verdict"] == "breaks" else "minor",
                "claim": r["reason"], "url": r["url"], "quote": r["quote"]}]})
        (ledger.root / "reviews" / bet / f"{r['by'].lower()}.json").unlink()
    for k in ledger.standing_on(key):
        given = ledger.reviews.get(k, [])
        past.setdefault("set_aside", []).append({"on": on, **ledger.work[k], "reviews": given})
        (ledger.root / "work" / f"{'/'.join(k)}.json").unlink()
        for r in given:  # or the next piece with this name would inherit them
            (ledger.root / "reviews" / "/".join(k) / f"{r['by'].lower()}.json").unlink()
    past["now"] = {"by": by, "at": ledger.now.isoformat(timespec="seconds"), "why": why}
    save(ledger.root / "history" / f"{bet}.json", past)
    save(ledger.root / "work" / f"{bet}.json", {**old, "body": body})
