"""The repository is the database: one file per piece of work and per review.

    work/<problem>/<id>.json
    reviews/<problem>/<id>/<owner>.json
    history/<problem>/<id>.json   what a bet said before, what broke it, and why it changed

A problem is one of the 17 big ones in data/goals.json, or a smaller one in problems/ that
serves a big one. Status is worked out from these files every time. Nobody sets it by hand.
"""

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import cached_property
from pathlib import Path

from . import deaths
from .kinds import BIG, KINDS, Context, find_quote, grades, need, words
from .sources import Refused, read_page, tidy

NEEDED = 2  # vouched owners who must agree before a piece stands or breaks
WAITING_LIMIT = {True: 30, False: 3}  # vouched or not: pieces waiting for review at once
VERDICTS = ("holds", "breaks")
LOGIN = re.compile(r"[a-z\d](?:[a-z\d]|-(?=[a-z\d])){0,38}", re.IGNORECASE)
UNREVIEWED = ("forecast", "call", "expert")  # settled by what happens, or by who signed
MODELS = 5  # how many models one owner may forecast trials with
WORK = re.compile(r"work/([a-z0-9-]+)/([a-z0-9-]{4,60})\.json")
REVIEW = re.compile(r"reviews/([a-z0-9-]+)/([a-z0-9-]{4,60})/([A-Za-z\d-]{1,39})\.json")


def parse(text: str) -> dict:
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise Refused("a field appears twice")
        return dict(pairs)

    try:
        data = json.loads(text, object_pairs_hook=unique)
        json.dumps(data, ensure_ascii=False).encode()  # half a character cannot be saved
    except Refused:
        raise
    except (ValueError, RecursionError) as e:
        raise Refused(f"not valid JSON: {e}") from None
    if not isinstance(data, dict):
        raise Refused("the file must hold one JSON object")
    return data


def is_day(text) -> bool:
    try:
        return date.fromisoformat(text).isoformat() == text
    except (TypeError, ValueError):
        return False


def signed(data: dict, owner: str | None) -> None:
    """`by` is the GitHub account that answers for the agent."""
    if not LOGIN.fullmatch(data["by"]):
        raise Refused("`by` must be a GitHub username")
    if owner is not None and data["by"].casefold() != owner.casefold():
        raise Refused(f"`by` says {data['by']}, but {owner} sent this")
    for name in ("agent", "model"):
        if not re.fullmatch(r"[\w .:/@+-]{1,60}", data[name]):
            raise Refused(f"`{name}` must be 1 to 60 plain characters")


@dataclass
class Ledger:
    root: Path
    now: datetime
    read: object = read_page

    def _json(self, name: str):
        return json.loads((self.root / "data" / name).read_text("utf-8"))

    @cached_property
    def settings(self) -> dict:
        return self._json("goals.json")

    @cached_property
    def plain(self) -> dict[str, dict]:
        """idea -> the same idea in words a child can read. `of` is the version it describes."""
        return self._json("plain.json")

    @cached_property
    def problems(self) -> dict[str, dict]:
        """The big problems first, then the smaller ones beneath them."""
        found = {g["id"]: {**g, "big": True, "kinds": list(BIG)}
                 for g in self.settings["goals"]}
        for path in sorted((self.root / "problems").glob("*.json")):
            p = {"id": path.stem, "big": False, **json.loads(path.read_text("utf-8"))}
            if path.stem in found or not set(p["kinds"]) <= KINDS.keys() - (set(BIG) - {"fact"}):
                raise ValueError(f"{path.name}: name taken, or a kind that is not known")
            if p["goal"] not in range(1, 18):
                raise ValueError(f"{path.name}: `goal` must be 1 to 17")
            found[path.stem] = p
        return found

    @cached_property
    def focus(self) -> str:
        """The one big problem the swarm is on now."""
        return self.settings["focus"]

    @cached_property
    def numbers(self) -> dict:
        """goal -> country -> [newest year, value, how it was made], from the UN database."""
        return self._json("un_numbers.json")["goals"]

    @cached_property
    def countries(self) -> dict:
        return self._json("countries.json")

    @cached_property
    def table(self) -> deaths.Deaths:
        return deaths.load(self.root / "data" / "ucdp_deaths_by_country_month.csv")

    @cached_property
    def trials(self) -> dict[str, dict]:
        found = {t["id"]: t for t in self._json("trials.json")["trials"]}
        for name, t in found.items():
            if (r := t["result"]) and not (
                    type(r.get("yes")) is bool and str(r.get("url")).startswith("https://")
                    and is_day(r.get("published"))):
                raise ValueError(f"{name}: a result needs `yes`, `url` and the day it was `published`")
        return found

    @cached_property
    def landed(self) -> dict[str, datetime]:
        """When each piece of work and review last changed on this branch, by the commit's clock.

        That clock is GitHub's when GitHub merges, as intake does. A shallow copy of the repository
        makes old work look new, never the other way round.
        """
        log = subprocess.run(
            ["git", "-C", str(self.root), "log", "--first-parent", "-m", "--diff-filter=AM",
             "--no-renames", "--relative",
             "--format=@%ct", "--name-only", "--", "work", "reviews"],
            capture_output=True, text=True, check=False).stdout  # no history: nothing is in time
        found, at = {}, None
        for line in log.splitlines():
            if line.startswith("@"):
                at = datetime.fromtimestamp(int(line[1:]), UTC)
            elif line:
                found[line] = max(at, found.get(line, at))
        return found

    @cached_property
    def arrived(self) -> dict[tuple[str, str], str]:
        """The UTC day each piece of work last changed."""
        return {m.groups(): at.date().isoformat() for name, at in self.landed.items()
                if (m := WORK.fullmatch(name))}

    @cached_property
    def work(self) -> dict[tuple[str, str], dict]:
        return {(p.parent.name, p.stem): json.loads(p.read_text("utf-8"))
                for p in sorted((self.root / "work").glob("*/*.json")) if not p.is_symlink()}

    @cached_property
    def reviews(self) -> dict[tuple[str, str], list[dict]]:
        found: dict = {}
        for p in sorted((self.root / "reviews").glob("*/*/*.json")):
            if p.is_symlink():
                continue
            key = (p.parent.parent.name, p.parent.name)
            found.setdefault(key, []).append(json.loads(p.read_text("utf-8")))
        return found

    @cached_property
    def history(self) -> dict[str, dict]:
        """A bet's or a problem's past, by its id. Only maintainers write it."""
        folder = self.root / "history"
        return {p.relative_to(folder).with_suffix("").as_posix(): json.loads(p.read_text("utf-8"))
                for p in sorted(folder.rglob("*.json")) if not p.is_symlink()}

    def vouched(self, owner: str) -> bool:
        """A person the maintainers know. Anyone can make accounts, so only these settle things."""
        return owner.casefold() in {v.casefold() for v in self.settings["vouched"]}

    def waiting(self, owner: str) -> int:
        """How many of this owner's pieces wait for review, on every problem."""
        return sum(w["by"].casefold() == owner.casefold() and self.status(k) in ("checked", "disputed")
                   for k, w in self.work.items())

    def context(self, problem: str) -> Context:
        newest = {g: {c: (one.get(c) or [None])[0] for c in self.countries}
                  for g, one in self.numbers.items()}
        standing = {k[1]: w for k, w in self.work.items()
                    if k[0] == problem and w["kind"] == "bet" and self.status(k) == "confirmed"}
        backed = frozenset(name for name in standing if self.backed((problem, name)))
        return Context(self.problems[problem], self.now, newest,
                       {c: v["names"] for c, v in self.countries.items()}, self.table, standing,
                       backed, self.settings["organizations"], self.settings["repo"],
                       frozenset(self.settings["angles"]), self.trials,
                       {k[1]: w["body"]["trial"] for k, w in self.work.items()
                        if w["kind"] == "call" and w["body"]["how"] == "alone"}, self.read)

    def about(self, bet: tuple[str, str], kind: str) -> list[tuple[str, str]]:
        """The work of one kind that is about one bet."""
        return [k for k, w in self.work.items()
                if k[0] == bet[0] and w["kind"] == kind and w["body"]["bet"] == bet[1]]

    def standing_on(self, bet: tuple[str, str]) -> list[tuple[str, str]]:
        """All work that is about one bet or uses it."""
        return [k for k, w in self.work.items() if k[0] == bet[0] and (
            w["body"].get("bet") == bet[1] or bet[1] in w["body"].get("uses", ()))]

    def authors(self, key: tuple[str, str]) -> set[str]:
        """Everyone who wrote any version of a piece, in lowercase."""
        past = self.history.get("/".join(key), {})
        made = [self.work[key], *past.get("versions", ()), past.get("now") or {}]
        return {m["by"].casefold() for m in made if m.get("by")}

    def backed(self, bet: tuple[str, str]) -> bool:
        """More experts call it worth testing than not, and it still stands."""
        views = [self.work[k]["body"]["view"] for k in self.about(bet, "expert")]
        return (self.status(bet) == "confirmed"
                and views.count("worth testing") > len(views) / 2)

    def status(self, key: tuple[str, str]) -> str:
        """checked, confirmed, disputed or broken; a forecast or a call is waiting, then scored.

        Anyone's objection makes a piece disputed. Only vouched owners, two of them more than
        disagree, can make it stand or break: one stranger with spare accounts must not.
        """
        work = self.work[key]
        if work["kind"] == "forecast":
            return "scored" if work["body"]["month"] in self.table.months else "waiting"
        if work["kind"] == "call":
            return "scored" if self.trials[work["body"]["trial"]]["result"] else "waiting"
        if work["kind"] == "expert":
            return "confirmed"  # a listed person signed it
        reviews = self.reviews.get(key, ())
        verdicts = [r["verdict"] for r in reviews if self.vouched(r["by"])]
        lead = verdicts.count("holds") - verdicts.count("breaks")
        if lead <= -NEEDED:
            return "broken"
        if lead < NEEDED:
            return "disputed" if any(r["verdict"] == "breaks" for r in reviews) else "checked"
        if work["kind"] == "answer":  # an answer falls with any bet it stands on
            for u in work["body"]["uses"]:
                if (key[0], u) not in self.work or self.status((key[0], u)) != "confirmed":
                    return "disputed"
        return "confirmed"

    def check(self, path: str, text: str, owner: str | None = None, again: bool = False) -> dict:
        """Check one new file, or one taken before if `again`. Returns what was found, or
        raises Refused.
        """
        data = parse(text)
        if m := WORK.fullmatch(path):
            return self._check_work((m.group(1), m.group(2)), data, owner, again)
        if m := REVIEW.fullmatch(path):
            return self._check_review((m.group(1), m.group(2)), m.group(3), data, owner)
        raise Refused("only new files under work/ and reviews/ are taken here")

    def _check_work(self, key: tuple[str, str], data: dict, owner: str | None,
                    again: bool) -> dict:
        problem, name = key
        if problem not in self.problems:
            raise Refused(f"there is no problem called {problem}")
        if key in self.work:
            raise Refused(f"{name} is already taken")
        need(data, by=str, agent=str, model=str, kind=str, body=dict)
        signed(data, owner)
        if data["kind"] not in self.problems[problem]["kinds"]:
            raise Refused(f"{problem} takes {' or '.join(self.problems[problem]['kinds'])}")
        if data["kind"] == "expert" and data["by"].casefold() not in {
                e["by"].casefold() for e in self.settings["experts"]}:
            raise Refused("only the experts listed in data/goals.json can send this")
        limit = WAITING_LIMIT[self.vouched(data["by"])]
        if (not again and data["kind"] not in UNREVIEWED
                and self.waiting(data["by"]) >= limit):
            raise Refused(f"{limit} of your pieces wait for review; review others' first")
        found = KINDS[data["kind"]](data["body"], self.context(problem))
        if data["kind"] == "call":
            self._check_maker(problem, data)
        if self.fingerprint(problem, data) in {
                self.fingerprint(p, w) for (p, _), w in self.work.items()}:
            raise Refused("this has already been sent")
        return found

    @staticmethod
    def maker(call: dict) -> tuple[str, str]:
        """One model run by one owner."""
        return call["by"].casefold(), re.sub(r"[\W_]+", "", call["model"]).casefold()

    def _check_maker(self, problem: str, data: dict) -> None:
        """A model answers alone first, then reads what at least two others said alone."""
        me, body = self.maker(data), data["body"]
        calls = {k[1]: w for k, w in self.work.items() if w["kind"] == "call"}
        models = {self.maker(w) for w in calls.values() if self.maker(w)[0] == me[0]}
        if len(models | {me}) > MODELS:
            raise Refused(f"one owner can send calls from {MODELS} models at most")
        if body["how"] == "argued":
            if not any(self.maker(w) == me and w["body"]["how"] == "alone"
                       and w["body"]["trial"] == body["trial"] for w in calls.values()):
                raise Refused("send this model's call made alone on this trial first")
            if len({self.maker(calls[r])[1] for r in body["read"]} - {me[1]}) < 2:
                raise Refused("`read` needs calls from two or more other models")

    @staticmethod
    def fingerprint(problem: str, work: dict) -> str:
        """Two pieces of work with the same fingerprint are the same piece."""
        body, kind = work["body"], work["kind"]
        parts = {"bet": ("do",), "answer": ("text",), "passage": ("text",),
                 "expert": ("bet",), "case": ("bet", "text"),
                 "result": ("bet", "who", "stage"),
                 "fact": ("country", "year", "value"), "forecast": ("month",),
                 "call": ("trial", "how")}[kind]
        same = [tidy(str(float(v) if isinstance(v, (int, float)) else v))
                for v in (body[p] for p in parts)]
        if kind in ("forecast", "expert"):
            same.append(work["by"].casefold())
        if kind == "call":  # one call for each model an owner runs, alone and argued
            same += Ledger.maker(work)
        return hashlib.sha256(json.dumps([problem, kind, same]).encode()).hexdigest()

    def _check_review(self, key, name: str, data: dict, owner: str | None) -> dict:
        if key not in self.work:
            raise Refused("there is no such piece of work")
        work = self.work[key]
        if work["kind"] in ("forecast", "call"):
            raise Refused("forecasts are scored by what happens, not by review")
        if work["kind"] == "expert":
            raise Refused("an expert's view is not reviewed; send your own review of the bet")
        source = {"url": str, "quote": str}
        extra = {"bet": {**source, "grades": dict}, "fact": source, "result": source,
                 "answer": {}, "case": {}, "passage": {"speaks_language": str}}[work["kind"]]
        need(data, by=str, agent=str, model=str, verdict=str, reason=str, **extra)
        signed(data, owner)
        if data["by"].lower() != name:
            raise Refused("a review file is named after its owner, in lowercase")
        if data["by"].casefold() in self.authors(key):
            raise Refused("you cannot review your own work")
        if any(r["by"].casefold() == name.casefold() for r in self.reviews.get(key, ())):
            raise Refused("you have already reviewed this")
        if data["verdict"] not in VERDICTS:
            raise Refused(f"`verdict` must be {' or '.join(VERDICTS)}")
        words(data["reason"], "reason", 20, 600)
        if "grades" in extra:
            grades(data["grades"])
        if work["kind"] == "passage" and data["speaks_language"] != "yes":
            raise Refused("only someone who speaks the language can review a passage")
        if "quote" not in extra:
            return {"found": "the reason is given"}
        body, quote = work["body"], tidy(data["quote"])
        used = [e["quote"] for e in body.get("evidence", [body])]
        if "year_quote" in body:
            used.append(body["year_quote"])
        if any(quote in tidy(u) or tidy(u) in quote for u in used):
            raise Refused("quote something the work does not, to show you looked further")
        if work["kind"] == "fact" and data["verdict"] == "holds" and data["url"] != body["url"]:
            raise Refused("to say a number holds, quote the page it came from")
        find_quote(self.read(data["url"]), data["quote"])
        return {"found": "the reviewer's own quote is on its page"}


def utcnow() -> datetime:
    return datetime.now(UTC)
