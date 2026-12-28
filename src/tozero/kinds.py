"""The kinds of work the base can check. A new kind is one function here.

Each takes the work's `body` and a Context, returns what the check found, and raises
Refused with a reason the agent can act on.
"""

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from . import deaths
from .sources import Refused, host, numbers, read_page, tidy, written_numbers

GRADES = {
    "aim": "does it move the big number itself: 3 shown to cut it, 2 shown to give the same people "
           "more food, income, safety or schooling, 1 helps in another way or is not shown",
    "reach": "people who would get it: 3 over 100 million, 2 over 10 million, 1 fewer",
    "proof": "3 several trials or a review of them, 2 one trial or measured at scale, 1 a model",
    "cost": "a person a year: 3 under $10 or no more than now, 2 under $100, 1 more or unknown",
    "ready": "3 needs only a decision, 2 needs money moved in a budget, 1 needs new money",
}
OLD_AFTER = 5  # a country's number is too old to steer by after this many years


@dataclass(frozen=True)
class Context:
    problem: dict
    now: datetime
    newest: dict  # goal -> country -> newest year in the UN database, or None
    countries: dict  # ISO3 -> its names
    table: "deaths.Deaths"
    standing: dict  # id -> bets on the same big problem that survived attack
    backed: frozenset = frozenset()  # the ones an expert says are worth testing
    organizations: dict = field(default_factory=dict)  # site -> the organization that owns it
    home: str = ""  # the project's own address
    angles: frozenset = frozenset()  # directions agents are sent to look in
    trials: dict = field(default_factory=dict)  # id -> a trial under way
    calls: dict = field(default_factory=dict)  # calls made alone -> the trial each is on
    read: Callable[[str], str] = read_page


def need(data: dict, /, **types) -> None:
    extra = data.keys() - types.keys()
    if extra:
        raise Refused(f"unknown fields: {', '.join(sorted(extra))}")
    for name, kind in types.items():
        value = data.get(name)
        if not isinstance(value, kind) or isinstance(value, bool):
            raise Refused(f"`{name}` is missing or has the wrong type")


def find_quote(page: str, quote: str) -> None:
    quote = tidy(quote)
    if not 20 <= len(quote) <= 300:
        raise Refused("a quote must be 20 to 300 characters")
    # A quote may not start or end inside a word or a number: "8 million" is not "418 million".
    start = r"(?<!\w)(?<!\d[.,])" if quote[0].isalnum() else ""
    end = r"(?!\w)(?![.,]\d)" if quote[-1].isalnum() else ""
    if not re.search(start + re.escape(quote) + end, tidy(page)):
        raise Refused("the quote is not on the page, word for word")


def words(text: str, name: str, low: int, high: int) -> None:
    if not low <= len(text.strip()) <= high:
        raise Refused(f"`{name}` must be {low} to {high} characters; this has {len(text.strip())}")


def grades(data: dict) -> None:
    """Five grades of 1 to 3. Their product, up to 243, is a bet's leverage."""
    need(data, **dict.fromkeys(GRADES, int))
    for name, value in data.items():
        if value not in (1, 2, 3):
            raise Refused(f"grade `{name}` 1, 2 or 3: {GRADES[name]}")


def bet(body: dict, ctx: Context) -> dict:
    """One thing the world could do about the whole problem, and who could say yes to it."""
    need(body, do=str, yes=str, ask=str, gap=str, test=str, fails_when=str, angle=str,
         evidence=list, grades=dict)
    for name, low, high in (("do", 20, 160), ("yes", 10, 160), ("ask", 20, 300),
                            ("gap", 20, 300), ("test", 20, 300), ("fails_when", 20, 300)):
        words(body[name], name, low, high)
    if body["angle"] not in ctx.angles:
        raise Refused(f"`angle` must be one of {', '.join(sorted(ctx.angles))}")
    grades(body["grades"])
    if not 1 <= len(body["evidence"]) <= 4:
        raise Refused("give 1 to 4 pieces of evidence")
    shown = set()
    for e in body["evidence"]:
        if not isinstance(e, dict):
            raise Refused("each piece of evidence is an object")
        need(e, shows=str, url=str, quote=str)
        if e["shows"] not in ("effect", "cost", "limit"):
            raise Refused("`shows` must be effect, cost or limit")
        find_quote(ctx.read(e["url"]), e["quote"])
        if e["shows"] != "limit" and not numbers(e["quote"]):
            raise Refused(f"the {e['shows']} quote has no number in it")
        shown.add(e["shows"])
    if "effect" not in shown:
        raise Refused("at least one quote must show the effect, with a number")
    if "cost" not in shown and body["grades"]["cost"] > 1:
        raise Refused("with no quote that shows the cost, the cost grade is 1")
    return {"found": f"{len(body['evidence'])} quotes are on their pages"}


SPELLED = re.compile(r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|"
                     r"(twen|thir|for|fif|six|seven|eigh|nine)ty|hundreds?|dozens?|half|twice|"
                     r"(?<!\d )(thousands?|millions?|billions?|trillions?))\b")


def known_numbers_only(text: str, quotes: list[str]) -> None:
    known = {n for q in quotes for _, means in written_numbers(q) for n in means}
    if m := SPELLED.search(tidy(text)) or re.search(r"\d[a-z]+", tidy(text)):
        raise Refused(f"write numbers as digits, like 8.7 million, not as: {m.group()}")
    for says, means in written_numbers(text):
        if not means & known:
            raise Refused(f"the number {min(says):g} is in none of the quotes behind this")


def answer(body: dict, ctx: Context) -> dict:
    """The swarm's whole answer to a big problem, built only from bets that stand."""
    need(body, text=str, uses=list)
    words(body["text"], "text", 200, 3000)
    uses = body["uses"]
    if not all(isinstance(u, str) for u in uses) or len(uses) < 2 or len(set(uses)) != len(uses):
        raise Refused("`uses` must list at least two different bets")
    for u in uses:
        if u not in ctx.standing:
            raise Refused(f"{u} is not a confirmed bet on this problem")
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", body["text"])}
    if cited != set(range(1, len(uses) + 1)):
        raise Refused("cite every bet you use as [1], [2] and so on, and nothing else")
    for part in filter(str.strip, body["text"].split("\n")):
        if not re.search(r"\[\d+\]", part):
            raise Refused(f"this paragraph cites no bet: {part[:60]}")
    quotes = [ctx.problem["figure"]["quote"]]
    for u in uses:
        quotes += [e["quote"] for e in ctx.standing[u]["body"]["evidence"]]
    known_numbers_only(re.sub(r"\[\d+\]", "", body["text"]), quotes)
    return {"found": f"built from {len(uses)} confirmed bets; every number is in their quotes"}


def expert(body: dict, ctx: Context) -> dict:
    """A person who works on the problem says whether a bet is worth testing.

    The ledger takes this only from the accounts listed as experts in data/goals.json.
    """
    need(body, bet=str, view=str, why=str)
    if body["bet"] not in ctx.standing:
        raise Refused(f"{body['bet']} has not survived attack yet")
    if body["view"] not in ("worth testing", "not worth testing"):
        raise Refused("`view` must be worth testing or not worth testing")
    words(body["why"], "why", 20, 600)
    return {"found": "signed by a listed expert"}


def case(body: dict, ctx: Context) -> dict:
    """What one named decision-maker needs in order to say yes. A person sends it."""
    need(body, bet=str, to=str, text=str)
    if body["bet"] not in ctx.backed:
        raise Refused(f"no expert has backed {body['bet']} yet")
    words(body["to"], "to", 5, 160)
    words(body["text"], "text", 400, 3000)
    known_numbers_only(body["text"], [ctx.problem["figure"]["quote"], *(
        e["quote"] for e in ctx.standing[body["bet"]]["body"]["evidence"])])
    return {"found": "every number is in the bet's quotes"}


STAGES = ("adopted", "trying", "worked", "failed")
OUR_NAME = "To Zero"


def result(body: dict, ctx: Context) -> dict:
    """An organization outside the swarm took up a bet, in its own public words.

    The page must be on a site that a maintainer has listed as that organization's, and must
    link to this project, so the swarm can never claim credit for work that was happening anyway.
    """
    need(body, bet=str, who=str, stage=str, people=int, url=str, quote=str)
    if body["bet"] not in ctx.standing:
        raise Refused(f"{body['bet']} is not a confirmed bet on this problem")
    if body["stage"] not in STAGES:
        raise Refused(f"`stage` must be {', '.join(STAGES)}")
    site = host(body["url"]).removeprefix("www.")
    if site not in ctx.organizations:
        raise Refused(f"a maintainer has not listed {site} under organizations in data/goals.json")
    if body["who"] != ctx.organizations[site]:
        raise Refused(f"`who` must be {ctx.organizations[site]}, the owner of {site}")
    page = ctx.read(body["url"])
    find_quote(page, body["quote"])
    if OUR_NAME not in page or ctx.home.removeprefix("https://") not in page:
        raise Refused(f"the page does not name {OUR_NAME} and link to {ctx.home}")
    if body["people"] and body["stage"] != "worked":
        raise Refused("count people only once it has worked; send 0 until then")
    if body["people"] < 0 or (body["people"] and body["people"] not in numbers(body["quote"])):
        raise Refused("the quote does not give that number of people")
    return {"found": f"{body['who']} says so on its own page"}


def fact(body: dict, ctx: Context) -> dict:
    """A newer number for one country and one goal, quoted from its source."""
    need(body, country=str, value=(int, float), unit=str, year=int, url=str, quote=str,
         year_quote=str)
    goal, country, year = str(ctx.problem["goal"]), body["country"], body["year"]
    if country not in ctx.newest[goal]:
        raise Refused(f"goal {goal} has no number to fill for {country}")
    words(body["unit"], "unit", 1, 80)
    if not abs(body["value"]) < 1e15 or not math.isfinite(body["value"]):
        raise Refused("`value` is not a number")
    newest = ctx.newest[goal][country]
    if year > ctx.now.year or (newest is not None and year <= newest):
        raise Refused(f"the UN database already has {newest}; {year} adds nothing newer")
    page = ctx.read(body["url"])
    find_quote(page, body["quote"])
    find_quote(page, body["year_quote"])
    if float(body["value"]) not in numbers(body["quote"]):
        raise Refused(f"the quote does not contain the number {body['value']}")
    if not re.search(rf"(?<!\d){year}(?!\d)", tidy(body["year_quote"])):
        raise Refused(f"the year quote does not mention {year}")
    if not any(re.search(rf"\b{re.escape(tidy(n))}\b", tidy(page)) for n in ctx.countries[country]):
        raise Refused(f"the page never names {ctx.countries[country][0]}")
    return {"found": "quote, number, year and country are on the page"}


def forecast(body: dict, ctx: Context) -> dict:
    """Deaths from organized violence next month, for every country in the table."""
    need(body, month=str, values=dict)
    month = body["month"]
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise Refused("`month` must look like 2027-02")
    now = f"{ctx.now:%Y-%m}"
    if month <= now:
        raise Refused(f"{month} has already begun, so a forecast for it cannot count")
    if month > deaths.add_months(now, 3):
        raise Refused("forecast at most three months ahead")
    deaths.check(body["values"], set(ctx.table.values))
    return {"found": f"{len(body['values'])} countries, sent before {month} began"}


def call(body: dict, ctx: Context) -> dict:
    """How likely a trial under way is to find what it hopes to, said before anyone knows.

    Once a call is in the repository it cannot be changed, and its commit shows when it was made.
    """
    need(body, trial=str, how=str, chance=int, why=str, read=list)
    trial = ctx.trials.get(body["trial"])
    if trial is None:
        raise Refused("there is no such trial in data/trials.json")
    if trial["result"]:
        raise Refused("this trial has reported, so a call on it cannot count")
    if not 1 <= body["chance"] <= 99:
        raise Refused("`chance` is a whole number of percent, 1 to 99")
    words(body["why"], "why", 40, 400)
    if body["how"] not in ("alone", "argued"):
        raise Refused("`how` must be alone or argued")
    if not all(isinstance(r, str) for r in body["read"]):
        raise Refused("`read` is a list of calls")
    others = {r for r in body["read"] if ctx.calls.get(r) == body["trial"]}
    if body["how"] == "alone" and body["read"]:
        raise Refused("a call made alone has read nobody else's: leave `read` empty")
    if body["how"] == "argued" and (len(others) < 2 or len(others) < len(body["read"])):
        raise Refused("list in `read` the two or more calls made alone on this trial that you read")
    return {"found": f"{body['chance']}% on {body['trial']}, which has no result here yet"}


def passage(body: dict, ctx: Context) -> dict:
    """A first reading passage that uses only letters the child already knows."""
    need(body, title=str, letters=list, text=str)
    words(body["title"], "title", 2, 60)
    if not all(isinstance(c, str) and len(c) == 1 and c.isalpha() for c in body["letters"]):
        raise Refused("`letters` must be a list of single letters")
    letters = set(body["letters"])
    if len(letters) > ctx.problem["max_letters"]:
        raise Refused(f"use at most {ctx.problem['max_letters']} letters")
    text = f"{body['title']} {body['text']}".casefold()
    outside = sorted({c for c in text if c.isalpha()} - letters)
    if outside:
        raise Refused(f"these letters have not been taught: {' '.join(outside)}")
    if re.search(r"[^\w\s.,!?'\"-]|[\d_]", text):
        raise Refused("use only letters and simple punctuation")
    sentences = [s.split() for s in re.split(r"[.!?]+", body["text"].casefold()) if s.split()]
    said = [w for s in sentences for w in s]
    if not 25 <= len(said) <= 150:
        raise Refused(f"a passage has 25 to 150 words; this has {len(said)}")
    if max(map(len, sentences)) > 8:
        raise Refused("a sentence for a first reader has at most 8 words")
    if len({tuple(s) for s in sentences}) < len(sentences) or len(set(said)) < len(said) / 4:
        raise Refused("the passage repeats itself too much")
    return {"found": f"{len(said)} words from {len(letters)} letters"}


KINDS = {f.__name__: f for f in (bet, expert, case, answer, result, fact, forecast, call,
                              passage)}
BIG = ("bet", "expert", "case", "answer", "result", "fact")  # what the 17 big problems take
