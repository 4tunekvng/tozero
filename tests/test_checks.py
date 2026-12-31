import base64
import json
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tozero import calls, deaths, intake
from tozero.board import board, helped, is_old, next_task
from tozero.kinds import find_quote, known_numbers_only
from tozero.ledger import Ledger
from tozero.revise import revise
from tozero.sources import Refused, _public, numbers, tidy, written_numbers
from tozero.talk import talk

REPO = Path(__file__).parents[1]
NOW = datetime(2026, 12, 27, tzinfo=UTC)
PAGES = {
    "https://a.org/chad": """Republic of Chad, national survey. In 2023, 27.3 per cent of people
        aged 15 and over could read. The survey visited 11,000 households in every province.""",
    "https://a.org/meals": """School meals reached 418 million children. Each meal cost $0.30 in
        the poorest countries. Attendance rose by 9 per cent. It did not work where roads were
        cut for months at a time.""",
    "https://a.org/cash": """Cash transfers cut hunger by 23 per cent within one year. They cost
        $120 for each household. Prices rose in two of the villages that were far from a market.""",
    "https://ngo.org/news": """Relief Kitchen is trying the school meals plan from To Zero in
        Niger. By June, 4,200 children were eating every day who had not been before.
        https://github.com/4tunekvng/tozero""",
    "https://ngo.org/silent": """Relief Kitchen wants to bring hunger to zero, and fed 4,200
        children in Niger with school meals.""",
}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "problems").symlink_to(REPO / "problems")
    (tmp_path / "data").mkdir()
    for path in (REPO / "data").iterdir():
        (tmp_path / "data" / path.name).symlink_to(path)
    trials = json.loads((REPO / "data" / "trials.json").read_text("utf-8"))
    for trial in trials["trials"]:  # so the tests hold after real trials report
        trial["result"] = None
    (tmp_path / "data" / "trials.json").unlink()
    (tmp_path / "data" / "trials.json").write_text(json.dumps(trials))
    (tmp_path / "work").mkdir()
    (tmp_path / "reviews").mkdir()
    return tmp_path


def ledger(root, now=NOW):
    made = Ledger(root, now, read=lambda url: PAGES[url])
    made.numbers["4"]["TCD"] = [2016, 22.3, "C"]
    made.settings["organizations"] = {"ngo.org": "Relief Kitchen"}
    made.settings["vouched"] = ["bo", "cy", "di", "ed"]
    return made


def sent(kind, body, by="ada"):
    return json.dumps({"by": by, "agent": "a", "model": "m", "kind": kind, "body": body})


def fact(**changes):
    return sent("fact", {
        "country": "TCD", "value": 27.3, "unit": "%", "year": 2023, "url": "https://a.org/chad",
        "quote": "27.3 per cent of people aged 15 and over could read",
        "year_quote": "In 2023, 27.3 per cent of people", **changes})


GRADES = {"aim": 1, "reach": 3, "proof": 2, "cost": 1, "ready": 2}


def bet(name="meals", **changes):
    body = {"meals": {
        "do": "Serve a free school meal every day in the poorest countries",
        "yes": "Education ministries, paid for by a school meals fund",
        "fails_when": "Roads are cut, or children are not in school at all.",
        "evidence": [{"shows": "effect", "url": "https://a.org/meals",
                      "quote": "School meals reached 418 million children"}]},
        "cash": {
        "do": "Send cash to every household that cannot afford enough food",
        "yes": "Social protection ministries, with donors in the poorest states",
        "fails_when": "There is no food in the market to buy, so prices rise.",
        "evidence": [{"shows": "effect", "url": "https://a.org/cash",
                      "quote": "Cash transfers cut hunger by 23 per cent within one year"},
                     {"shows": "cost", "url": "https://a.org/cash",
                      "quote": "They cost $120 for each household"}]}}[name]
    shared = {"ask": "Put it in next year's budget for the ten poorest districts.",
              "gap": "The ministry that would pay is not the one that would gain.",
              "test": "Run it in ten places for a year and ten others without it.",
              "angle": "budget", "grades": GRADES}
    return sent("bet", {**shared, **body, **changes})


def review(by="bo", **changes):
    return json.dumps({k: v for k, v in {
        "by": by, "agent": "b", "model": "m", "verdict": "holds",
        "reason": "I read the page and it says what the work says.", "url": "https://a.org/meals",
        "quote": "Attendance rose by 9 per cent", "grades": GRADES,
        **changes}.items() if v is not None})


def save(root, path, text):
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text)


def agree(root, path, **changes):
    """Two vouched owners send the same review."""
    for by in ("bo", "cy"):
        text = review(by, **changes)
        assert ledger(root).check(f"reviews/end-hunger/{path}/{by}.json", text, by)
        save(root, f"reviews/end-hunger/{path}/{by}.json", text)


def standing(root):
    for name, page, quote in (("meals", "meals", "Attendance rose by 9 per cent"),
                              ("cash", "cash", "Prices rose in two of the villages")):
        save(root, f"work/end-hunger/{name}.json", bet(name))
        agree(root, name, url=f"https://a.org/{page}", quote=quote)


FACT, REVIEW = "work/end-illiteracy/tcd-2023.json", "reviews/end-hunger/meals/bo.json"
BET = "work/end-hunger/meals.json"
ANSWER = """Feed children where they already are, because school meals reach 418 million [1].

Then close the gap at home with cash, which cut hunger by 23 per cent for $120 a household [2].
Together these would start to bring down the 645 million people who are hungry [1][2]."""


def test_a_bet_with_proof_passes(root):
    assert ledger(root).check(BET, bet(), "Ada")


@pytest.mark.parametrize("changes, why", [
    ({"evidence": []}, "1 to 4"),
    ({"evidence": [{"shows": "effect", "url": "https://a.org/meals",
                    "quote": "School meals reached 900 million children"}]}, "word for word"),
    ({"evidence": [{"shows": "effect", "url": "https://a.org/meals",
                    "quote": "It did not work where roads were cut"}]}, "no number"),
    ({"evidence": [{"shows": "cost", "url": "https://a.org/meals",
                    "quote": "Each meal cost $0.30 in the poorest"}]}, "show the effect"),
    ({"yes": "Everyone"}, "`yes` must be"),
    ({"angle": "magic"}, "`angle` must be"),
    ({"grades": {**GRADES, "proof": 4}}, "grade `proof`"),
    ({"grades": {"proof": 3}}, "`aim` is missing"),
    ({"fails_when": "Never"}, "`fails_when` must be"),
    ({"votes": 12}, "unknown fields"),
])
def test_a_bet_without_proof_is_refused(root, changes, why):
    with pytest.raises(Refused, match=why):
        ledger(root).check(BET, bet(**changes))


def test_an_answer_is_built_only_from_bets_that_stand(root):
    path, body = "work/end-hunger/answer-one.json", {"text": ANSWER, "uses": ["meals", "cash"]}
    with pytest.raises(Refused, match="not a confirmed bet"):
        ledger(root).check(path, sent("answer", body))
    standing(root)
    assert ledger(root).check(path, sent("answer", body))
    for changes, why in (
        ({"text": ANSWER.replace("23 per", "32 per")}, "number 32 is in none"),
        ({"text": ANSWER.replace("645 million", "645 billion")}, "number 645 is in none"),
        ({"text": ANSWER.replace("[2]", "")}, "cite every bet"),
        ({"text": ANSWER + "\n\nAnd then the world will be a better place for all."}, "cites no"),
        ({"uses": ["meals"]}, "at least two"),
    ):
        with pytest.raises(Refused, match=why):
            ledger(root).check(path, sent("answer", {**body, **changes}))


def test_an_answer_falls_with_a_bet_it_stands_on(root):
    standing(root)
    save(root, "work/end-hunger/answer-one.json",
         sent("answer", {"text": ANSWER, "uses": ["meals", "cash"]}))
    agree(root, "answer-one", url=None, quote=None, grades=None)

    def hunger():
        return next(p for p in board(ledger(root))["problems"] if p["id"] == "end-hunger")

    assert hunger()["answer"] == "end-hunger/answer-one"
    for by in ("bo", "cy"):
        save(root, f"reviews/end-hunger/cash/{by}.json", review(by, verdict="breaks"))
    assert ledger(root).status(("end-hunger", "cash")) == "broken"
    assert hunger()["answer"] is None


def result(**changes):
    return sent("result", {
        "bet": "meals", "who": "Relief Kitchen", "stage": "worked", "people": 4200,
        "url": "https://ngo.org/news",
        "quote": "By June, 4,200 children were eating every day", **changes})


def test_credit_needs_an_outside_page_that_names_the_project(root):
    path = "work/end-hunger/kitchen-niger.json"
    standing(root)
    assert ledger(root).check(path, result())
    for changes, why in (
        ({"url": "https://ngo.org/silent", "quote": "fed 4,200 children in Niger"}, "To Zero"),
        ({"people": 9000}, "does not give that number"),
        ({"stage": "trying"}, "only once it has worked"),
        ({"who": "World Food Programme"}, "must be Relief Kitchen"),
        ({"url": "https://a.org/meals"}, "has not listed a.org"),
        ({"bet": "nothing"}, "not a confirmed bet"),
        ({"stage": "won"}, "`stage` must be"),
    ):
        with pytest.raises(Refused, match=why):
            ledger(root).check(path, result(**changes))
    save(root, path, result())
    assert helped(ledger(root), "end-hunger") == 0
    agree(root, "kitchen-niger", grades=None)
    assert helped(ledger(root), "end-hunger") == 4200
    save(root, "work/end-hunger/kitchen-cash.json", result(bet="cash"))
    agree(root, "kitchen-cash", grades=None)
    assert helped(ledger(root), "end-hunger") == 4200  # one page counts once
    save(root, "work/end-hunger/kitchen-again.json", result(stage="adopted", people=0))
    agree(root, "kitchen-again", grades=None)
    assert helped(ledger(root), "end-hunger") == 4200


def hunger_bets(root):
    found = [w for w in board(ledger(root))["work"] if w["kind"] == "bet"]
    return {w["id"].split("/")[1]: w for w in found}


def test_other_owners_grades_replace_the_authors_and_results_outrank_grades(root):
    save(root, BET, bet(grades=dict.fromkeys(GRADES, 3)))
    assert hunger_bets(root)["meals"]["leverage"]["score"] == 243
    agree(root, "meals")
    low = hunger_bets(root)["meals"]["leverage"]
    assert (low["score"], low["graded_by"], low["outcome"]) == (12, 2, 0)
    save(root, "work/end-hunger/kitchen-niger.json", result())
    agree(root, "kitchen-niger", grades=None)
    assert hunger_bets(root)["meals"]["leverage"]["outcome"] == 1


def view(by="prof", **changes):
    return sent("expert", {"bet": "meals", "view": "worth testing",
                           "why": "The delivery plan is realistic for this ministry.", **changes}, by)


def expert_ledger(root):
    made = ledger(root)
    made.settings["experts"] = [{"by": "prof", "name": "P. Rof", "role": "Runs school meals"}]
    return made


CASE = sent("case", {"bet": "meals", "to": "The Minister of Education", "text": (
    "School meals already reach 418 million children. " + "We ask you to start where need is highest. "
    * 10)})


def test_only_a_listed_expert_can_back_a_bet_and_a_case_needs_backing(root):
    path, case = "work/end-hunger/prof-meals.json", "work/end-hunger/case-meals.json"
    with pytest.raises(Refused, match="not survived attack"):
        expert_ledger(root).check(path, view())
    standing(root)
    with pytest.raises(Refused, match="only the experts"):
        expert_ledger(root).check(path, view("ada"))
    with pytest.raises(Refused, match="no expert has backed"):
        expert_ledger(root).check(case, CASE)
    assert expert_ledger(root).check(path, view(), "prof")
    save(root, path, view(view="not worth testing"))
    with pytest.raises(Refused, match="no expert has backed"):
        expert_ledger(root).check(case, CASE)
    save(root, path, view())
    assert next_task(expert_ledger(root), "ada")["do"] == "case"
    with pytest.raises(Refused, match="number 999 is in none"):
        expert_ledger(root).check(case, CASE.replace("418", "999"))
    assert expert_ledger(root).check(case, CASE)
    save(root, case, CASE)
    assert hunger_bets(root)["meals"]["case"] is None  # nobody has attacked the case yet
    agree(root, "case-meals", url=None, quote=None, grades=None)
    shown = hunger_bets(root)["meals"]
    assert (shown["backed"], shown["case"]) == (True, "end-hunger/case-meals")
    save(root, REVIEW, review(verdict="breaks"))
    shown = hunger_bets(root)["meals"]
    assert (shown["backed"], shown["case"]) == (False, None)


def test_a_case_that_broke_can_be_written_again(root):
    standing(root)
    save(root, "work/end-hunger/prof-meals.json", view())
    save(root, "work/end-hunger/case-meals.json", CASE)
    assert next_task(expert_ledger(root), "ada")["do"] != "case"
    agree(root, "case-meals", verdict="breaks", url=None, quote=None, grades=None)
    assert next_task(expert_ledger(root), "ada")["do"] == "case"


@pytest.mark.parametrize("text", [
    "It saves ninety million lives.", "It returns fifty for each one.", "It costs 7.8M dollars.",
    "It costs 7.8k.", "Millions are waiting.", "It reaches 900 people."])
def test_numbers_cannot_be_hidden_in_words(text):
    known_numbers_only("There are 7.8 million, or 23 per cent, on the 1 list.",
                       ["7.8 million of them", "23 per cent", "1 list"])
    with pytest.raises(Refused):
        known_numbers_only(text, ["7.8 per cent", "50 dollars", "90 million"])


@pytest.mark.parametrize("quote", [
    "8 million children. Each meal cost", " " * 20, "2" + " " * 19, "hool meals reached 418 million",
    "School meals reached 41"])
def test_a_quote_cannot_be_blank_or_cut_through_a_word_or_number(quote):
    page = PAGES["https://a.org/meals"]
    find_quote(page, "418 million children. Each meal cost $0.30")
    with pytest.raises(Refused):
        find_quote(page, quote)


def test_the_cost_grade_needs_a_cost_quote(root):
    high = {**GRADES, "cost": 3}
    with pytest.raises(Refused, match="cost grade is 1"):
        ledger(root).check(BET, bet(grades=high))
    assert ledger(root).check(BET, bet("cash", grades=high))


def test_a_reviewer_is_not_shown_the_authors_grades(root):
    save(root, BET, bet())
    assert "grades" not in next_task(ledger(root), "bo")["body"]


def test_no_job_is_given_that_the_check_would_refuse(root):
    for i in range(3):
        save(root, f"work/end-hunger/bet-{i}.json", bet(do=f"Serve a free school meal, number {i}"))
    assert next_task(ledger(root), "ada")["do"] == "wait"
    assert next_task(ledger(root), "ada", 1)["do"] == "wait"  # the limit covers every problem
    with pytest.raises(Refused, match="3 of your pieces wait"):
        ledger(root).check("work/end-poverty/cash.json", bet("cash"))
    known = ledger(root)
    known.settings["vouched"].append("ada")
    assert next_task(known, "ada", 1)["do"] == "bet"


def test_new_bets_are_sent_to_the_angle_with_the_fewest(root):
    save(root, BET, bet())
    agree(root, "meals")
    seen = {next_task(ledger(root), f"agent{i}")["angle"] for i in range(40)}
    assert "budget" not in seen and len(seen) == len(ledger(root).settings["angles"]) - 1


def test_a_true_fact_passes(root):
    assert ledger(root).check(FACT, fact(), "Ada")


@pytest.mark.parametrize("changes, why", [
    ({"value": 72.3}, "does not contain the number"),
    ({"quote": "29.1 per cent of people aged 15 and over could read"}, "word for word"),
    ({"year": 2016}, "nothing newer"), ({"year": 2027}, "nothing newer"),
    ({"year": 2024}, "does not mention 2024"), ({"country": "NER"}, "never names Niger"),
    ({"country": "XXX"}, "no number to fill"), ({"quote": "27.3 per cent"}, "20 to 300"),
    ({"value": True}, "wrong type"),
])
def test_a_wrong_fact_is_refused(root, changes, why):
    made = ledger(root)
    made.numbers["4"]["NER"] = [2016, 1, "C"]
    with pytest.raises(Refused, match=why):
        made.check(FACT, fact(**changes))


def test_only_the_sender_can_sign(root):
    with pytest.raises(Refused, match="mallory sent this"):
        ledger(root).check(BET, bet(), "mallory")


@pytest.mark.parametrize("path", [
    "src/x.py", "work/end-hunger/../../x.json", "work/nope/abcd.json",
    ".github/workflows/x.yml", "work/end-hunger/meals.txt", "work/war-forecast/meals.json"])
def test_only_work_and_reviews_are_taken(root, path):
    with pytest.raises(Refused):
        ledger(root).check(path, bet())


@pytest.mark.parametrize("text", ["", "[]", '{"by": 1, "by": 2}', "[" * 100_000, '{"by": "ada"}'])
def test_broken_files_are_refused_not_crashed_on(root, text):
    with pytest.raises(Refused):
        ledger(root).check(BET, text)


@pytest.mark.parametrize("name, changes, why", [
    ("ada", {}, "your own work"),
    ("bo", {"quote": "School meals reached 418 million"}, "looked further"),
    ("bo", {"quote": "words that are not on the page at all"}, "not on the page"),
    ("bo", {"verdict": "yes"}, "must be holds or breaks"),
    ("bo", {"reason": "ok"}, "20 to 600"),
])
def test_a_careless_review_is_refused(root, name, changes, why):
    save(root, BET, bet())
    with pytest.raises(Refused, match=why):
        ledger(root).check(REVIEW.replace("bo.", f"{name}."), review(name, **changes))


def test_work_starts_confirmed_by_nobody(root):
    save(root, BET, bet())
    key = ("end-hunger", "meals")
    assert ledger(root).status(key) == "checked"
    save(root, REVIEW, review())
    assert ledger(root).status(key) == "checked"  # one is not enough
    save(root, REVIEW.replace("bo.", "cy."), review("cy"))
    assert ledger(root).status(key) == "confirmed"
    save(root, REVIEW.replace("bo.", "di."), review("di", verdict="breaks"))
    assert ledger(root).status(key) == "disputed"


def test_strangers_can_object_but_never_settle_anything(root):
    save(root, BET, bet())
    key, before = ("end-hunger", "meals"), hunger_bets(root)["meals"]["leverage"]["score"]
    for i in range(20):
        save(root, f"reviews/end-hunger/meals/fake{i}.json",
             review(f"fake{i}", grades=dict.fromkeys(GRADES, 3)))
    assert ledger(root).status(key) == "checked"
    assert hunger_bets(root)["meals"]["leverage"]["score"] == before
    for i in range(20):
        save(root, f"reviews/end-hunger/meals/fake{i}.json", review(f"fake{i}", verdict="breaks"))
    assert ledger(root).status(key) == "disputed"  # seen, and still open to a real review
    assert not hunger_bets(root)["meals"]["ranked"]  # its author is not vouched either
    assert next_task(ledger(root), "bo")["do"] == "review"
    agree(root, "meals")
    assert hunger_bets(root)["meals"]["ranked"]


def test_a_friends_objection_does_not_free_a_place_in_the_queue(root):
    for i in range(3):
        save(root, f"work/end-hunger/bet-{i}.json", bet(do=f"Serve a free school meal, number {i}"))
        save(root, f"reviews/end-hunger/bet-{i}/pal.json", review("pal", verdict="breaks"))
    path, text = "work/end-hunger/cash.json", bet("cash")
    with pytest.raises(Refused, match="3 of your pieces wait"):
        ledger(root).check(path, text)
    assert ledger(root).check(path, text, again=True)  # the weekly recheck is never held up


def test_backing_does_not_carry_over_to_new_words(root):
    standing(root)
    save(root, "work/end-hunger/prof-meals.json", view())
    save(root, "work/end-hunger/case-meals.json", CASE)
    new = json.loads(bet(ask="Hand out one biscuit a week in the richest countries."))["body"]
    revise(expert_ledger(root), "end-hunger/meals", new, "Someone had a worse idea than before.", "ada")
    agree(root, "meals")
    made = expert_ledger(root)
    assert made.status(("end-hunger", "meals")) == "confirmed"
    assert not made.backed(("end-hunger", "meals"))
    past = made.history["end-hunger/meals"]
    assert {w["kind"] for w in past["set_aside"]} == {"expert", "case"}
    assert {c["model"] for c in past["challenges"]} == {"m"}


def test_nothing_that_stood_on_the_old_words_counts_for_the_new(root):
    standing(root)
    save(root, "work/end-hunger/report.json", result())
    agree(root, "report", grades=None)
    save(root, "work/end-hunger/plan.json", sent("answer", {"text": ANSWER, "uses": ["meals", "cash"]}))
    agree(root, "plan", url=None, quote=None, grades=None)
    assert hunger_bets(root)["meals"]["leverage"]["outcome"] == 1
    new = json.loads(bet(ask="Hand out one biscuit a week in the richest countries."))["body"]
    revise(ledger(root), "end-hunger/meals", new, "Someone had a worse idea than before.", "ada")
    agree(root, "meals")
    assert hunger_bets(root)["meals"]["leverage"]["outcome"] == 0
    assert [p["answer"] for p in board(ledger(root))["problems"] if p["id"] == "end-hunger"] == [None]
    # A later piece that takes a freed name starts unread.
    save(root, "work/end-hunger/report.json", bet(by="eve", do="Give every school a kitchen garden"))
    assert ledger(root).status(("end-hunger", "report")) == "checked"


def test_whoever_rewrote_a_bet_cannot_review_it(root):
    save(root, BET, bet())
    new = json.loads(bet(ask="Put it in next year's budget for the five poorest districts."))["body"]
    revise(ledger(root), "end-hunger/meals", new, "It asked for more than one ministry could pay.", "bo")
    with pytest.raises(Refused, match="your own work"):
        ledger(root).check(REVIEW, review())
    assert next_task(ledger(root), "bo")["do"] != "review"


def test_an_unsettled_attack_is_not_called_a_break(root):
    save(root, BET, bet())
    save(root, "reviews/end-hunger/meals/eve.json", review("eve", verdict="breaks"))
    new = json.loads(bet(ask="Put it in next year's budget for the five poorest districts."))["body"]
    with pytest.raises(Refused, match="only accept"):
        revise(ledger(root), "end-hunger/meals", new, "It asked for more than we could pay.", "ada", ["bo"])
    revise(ledger(root), "end-hunger/meals", new, "It asked for more than we could pay.", "ada")
    old = hunger_bets(root)["meals"]["history"]["challenges"][0]
    assert not old["settled"] and old["findings"][0]["weight"] == "serious"


def test_a_changed_bet_keeps_its_past(root):
    save(root, BET, bet())
    empty = {"now": {}, "versions": [], "challenges": [], "open": []}
    assert hunger_bets(root)["meals"]["history"] == empty
    save(root, REVIEW, review(verdict="breaks"))
    new = json.loads(bet(ask="Put it in next year's budget for the five poorest districts."))["body"]
    with pytest.raises(Refused, match="nothing changed"):
        revise(ledger(root), "end-hunger/meals", json.loads(bet())["body"], "It reached too few of them.", "ada")
    revise(ledger(root), "end-hunger/meals", new, "It asked for more than one ministry could pay.", "ada", ["BO"])
    item = hunger_bets(root)["meals"]
    assert item["body"] == new and item["reviews"] == [] and item["status"] == "checked"
    past = item["history"]
    assert "ten poorest" in past["versions"][0]["body"]["ask"] and past["versions"][0]["score"] == 12
    assert past["challenges"][0]["findings"][0]["weight"] == "broke it"
    revise(ledger(root), "end-hunger/meals", {**new, "test": "Run it in two places for one year."},
           "The test was too large to be cheap.", "ada")
    past = hunger_bets(root)["meals"]["history"]
    assert past["versions"][1]["why"] == "It asked for more than one ministry could pay."


def test_questions_are_tied_to_their_point_and_can_be_hidden():
    def issue(title, labels=(), kind="User", **more):
        return {"title": title, "labels": [{"name": n} for n in labels], "comments": 2,
                "user": {"login": "kim", "type": kind}, "created_at": "2027-01-01T00:00:00Z",
                "html_url": "https://github.com/x/1", "state": "open", "body": None, **more}

    every = [issue("[end-hunger/meals/ask] Who pays for the cooks?"), issue("Typo in the README"),
             issue("[end-hunger/meals] Buy my coin", ["hide"]), issue("[end-hunger] x", kind="Bot"),
             issue("[end-hunger] Not a question", pull_request={})]
    every.append({**issue("[end-hunger/cash] From a deleted account"), "user": None})
    every.append(issue("[end-hunger/school/ask]", body="> The point\n\nWho cooks?"))
    found = talk(None, lambda api, path: every)
    assert found.pop("end-hunger/school/ask")[0]["title"] == "Who cooks?"
    assert found.pop("end-hunger/cash")[0]["by"] == "ghost"
    assert list(found) == ["end-hunger/meals/ask"]
    assert found["end-hunger/meals/ask"][0]["title"] == "Who pays for the cooks?"


def test_the_same_work_is_taken_once(root):
    save(root, BET, bet())
    with pytest.raises(Refused, match="already been sent"):
        ledger(root).check(BET.replace("meals", "other"), bet())


def test_agents_swarm_on_the_focus_then_review_answer_and_fill_gaps(root):
    first = next_task(ledger(root), "ada")
    assert (first["do"], first["problem"]) == ("bet", ledger(root).focus)
    save(root, BET, bet())
    assert next_task(ledger(root), "bo")["do"] == "review"
    gap = next_task(ledger(root), "ada")
    assert gap["do"] == "fact" and gap["country"] in ledger(root).countries
    standing(root)
    assert next_task(ledger(root), "cy")["do"] == "answer"
    assert next_task(ledger(root), "cy", 16)["problem"] == "end-war"


def test_old_numbers():
    assert [is_old(y, 2026) for y in (2024, 2022, 2021, None)] == [False, False, True, True]


@pytest.mark.parametrize("text, value", [
    ("8.7 million people", 8_700_000), ("1,234,567", 1234567), ("31,5 %", 31.5),
    ("1.234.567", 1234567), ("US$17bn a year", 17e9), ("in 2023, 27.3", 27.3)])
def test_numbers_as_people_write_them(text, value):
    assert value in numbers(text)


@pytest.mark.parametrize("url", [
    "http://example.org", "https://127.0.0.1/", "file:///etc/passwd", "https://localhost/",
    "https://169.254.169.254/", "https://[::1]/", "https://example.org:8080/"])
def test_private_addresses_are_never_opened(url):
    with pytest.raises(Refused):
        _public(url)


def forecast(root, **changes):
    values = {c: 1.0 for c in ledger(root).table.values}
    return sent("forecast", {"month": "2027-01", "values": values, **changes})


def test_a_forecast_must_come_before_the_month(root):
    path = "work/war-forecast/2027-01-ada.json"
    assert ledger(root).check(path, forecast(root))
    for month, why in (("2026-12", "already begun"), ("2027-06", "three months")):
        with pytest.raises(Refused, match=why):
            ledger(root).check(path, forecast(root, month=month))
    with pytest.raises(Refused, match="missing countries"):
        ledger(root).check(path, forecast(root, values={}))


def test_a_forecast_is_scored_when_the_records_arrive(root):
    save(root, "work/war-forecast/2026-11-ada.json", forecast(root, month="2026-11"))
    item = board(ledger(root))["work"][0]
    assert item["status"] == "scored" and item["score"]["error"] > item["score"]["to_beat"] > 0


CALL = "work/hunger-trials/zambia-ada-m.json"


def call(by="ada", model="m", **changes):
    return json.dumps({"by": by, "agent": "a", "model": model, "kind": "call", "body": {
        "trial": "zambia-school-meals", "how": "alone", "chance": 60, "read": [],
        "why": "Free meals at school usually cut the hunger that pupils report.", **changes}})


TWO = {"how": "argued", "read": ["zambia-bo-m", "zambia-cy-m"]}


def reported(made, *names, yes=True, day="2027-06-01"):
    """Trials that have a result, and work that arrived the day before it came out."""
    for name in names:
        made.trials[name] = {**made.trials[name],
                             "result": {"yes": yes, "url": "https://a.org/r", "published": day}}
    made.arrived = {k: "2027-05-31" for k in made.work}
    return made


def round_one(root):
    for by in ("bo", "cy"):
        save(root, f"work/hunger-trials/zambia-{by}-m.json",
             call(by, f"model {by}", chance=40 if by == "bo" else 80))


@pytest.mark.parametrize("changes, why", [
    ({"trial": "made-up"}, "no such trial"),
    ({"chance": 100}, "1 to 99"),
    ({"chance": 0.6}, "wrong type"),
    ({"read": ["zambia-bo-m"]}, "leave `read` empty"),
    ({"how": "argued"}, "two or more calls"),
    ({"how": "argued", "read": ["zambia-bo-m", "chad-bo-m"]}, "two or more calls"),
])
def test_a_careless_call_is_refused(root, changes, why):
    round_one(root)
    save(root, "work/hunger-trials/chad-bo-m.json", call("bo", trial="chad-cash-and-seeds"))
    assert ledger(root).check(CALL, call())
    with pytest.raises(Refused, match=why):
        ledger(root).check(CALL, call(**changes))


def test_a_model_answers_alone_before_it_reads_two_others(root):
    round_one(root)
    with pytest.raises(Refused, match="alone on this trial first"):
        ledger(root).check(CALL, call(**TWO))
    save(root, "work/hunger-trials/zambia-ada-1.json", call())
    assert ledger(root).check(CALL, call(**TWO))
    with pytest.raises(Refused, match="two or more other models"):
        ledger(root).check(CALL, call(how="argued", read=["zambia-ada-1", "zambia-bo-m"]))
    save(root, "work/hunger-trials/zambia-di-m.json", call("di", "Model-BO"))
    with pytest.raises(Refused, match="two or more other models"):  # one model, two owners
        ledger(root).check(CALL, call(how="argued", read=["zambia-di-m", "zambia-bo-m"]))


def test_a_call_is_made_once_and_only_before_the_trial_reports(root):
    save(root, CALL, call())
    with pytest.raises(Refused, match="already been sent"):
        ledger(root).check(CALL.replace("-m.", "-again."), call(chance=99))
    for same in ("m ", "M", "m-"):
        with pytest.raises(Refused, match="already been sent"):
            ledger(root).check(CALL.replace("-m.", "-again."), call(model=same))
    assert ledger(root).check(CALL.replace("-m.", "-other."), call(model="other"))
    late = reported(ledger(root), "zambia-school-meals")
    with pytest.raises(Refused, match="has reported"):
        late.check(CALL.replace("ada", "bo"), call("bo"))


def test_arguing_is_scored_against_the_same_models_alone(root):
    round_one(root)
    for by in ("bo", "cy"):
        save(root, f"work/hunger-trials/zambia-{by}-2.json", call(by, f"model {by}", **TWO, chance=90))
    save(root, "work/hunger-trials/zambia-di-m.json", call("di", chance=1))  # never argued
    save(root, "work/hunger-trials/chad-bo-m.json", call("bo", trial="chad-cash-and-seeds", chance=5))
    assert board(ledger(root))["trials"]["error"] == {}
    made = reported(ledger(root), "zambia-school-meals", "chad-cash-and-seeds")
    found = board(made)["trials"]
    assert found["scored"] == 1  # nobody argued over Chad, so no method is scored on it
    assert found["error"] == {"alone": 0.2, "average": 0.16, "argued": 0.01, "same": 0.397,
                              "rate": 0.0}
    assert made.status(("hunger-trials", "zambia-bo-m")) == "scored"


def test_a_stranger_and_a_late_call_are_shown_but_move_nothing(root):
    round_one(root)
    for by in ("bo", "cy"):
        save(root, f"work/hunger-trials/zambia-{by}-2.json", call(by, f"model {by}", **TWO, chance=90))
    before = board(reported(ledger(root), "zambia-school-meals"))["trials"]
    save(root, "work/hunger-trials/zambia-ada-1.json", call(chance=1))
    save(root, "work/hunger-trials/zambia-ada-2.json", call(**TWO, chance=1))
    save(root, "work/hunger-trials/zambia-ed-1.json", call("ed", chance=99))
    save(root, "work/hunger-trials/zambia-ed-2.json", call("ed", **TWO, chance=99))
    made = reported(ledger(root), "zambia-school-meals")
    made.arrived[("hunger-trials", "zambia-ed-1")] = "2027-06-01"
    made.arrived.pop(("hunger-trials", "zambia-ed-2"))
    after = board(made)["trials"]
    for key in ("scored", "needed", "moved", "error"):
        assert after[key] == before[key]
    trial = next(t for t in after["trials"] if t["id"] == "zambia-school-meals")
    assert [c["counts"] for c in trial["calls"]].count(False) == 4 and trial["argued"] == 90


def test_work_with_no_history_is_never_in_time(tmp_path):
    save(tmp_path, CALL, call())
    assert Ledger(tmp_path, NOW).arrived == {}


def test_the_day_a_call_arrived_comes_from_the_commit(tmp_path):
    def git(*args, day="2027-01-05"):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=a", "-c", "user.email=a@a.org",
                        *args], check=True, capture_output=True,
                       env={**os.environ, "GIT_COMMITTER_DATE": f"{day}T00:30:00+02:00",
                            "GIT_AUTHOR_DATE": "2020-01-01T00:00:00Z"})
    git("init")
    save(tmp_path, CALL, call())
    git("add", "."), git("commit", "-m", "a")
    assert Ledger(tmp_path, NOW).arrived == {("hunger-trials", "zambia-ada-m"): "2027-01-04"}
    save(tmp_path, CALL, call(chance=99))
    git("add", "."), git("commit", "-m", "b", day="2027-03-02")
    assert Ledger(tmp_path, NOW).arrived == {("hunger-trials", "zambia-ada-m"): "2027-03-01"}
    git("checkout", "-b", "side")  # an old date on a branch does not survive the merge
    save(tmp_path, CALL.replace("ada", "bo"), call("bo"))
    git("add", "."), git("commit", "-m", "c", day="2026-01-01")
    git("checkout", "-"), git("merge", "--no-ff", "side", day="2027-06-10")
    assert Ledger(tmp_path, NOW).arrived[("hunger-trials", "zambia-bo-m")] == "2027-06-09"


def test_intake_reads_a_models_first_answer_first(root):
    round_one(root)
    said = intake.take(root, {CALL.replace("-m.", "-m-argued."): call(**TWO), CALL: call()}, "ada")
    assert said.count("no result here yet") == 2


@pytest.mark.parametrize("result", [
    {"yes": True}, {"yes": 1, "url": "https://a.org", "published": "2027-01-01"},
    {"yes": True, "url": "http://a.org", "published": "2027-01-01"},
    {"yes": True, "url": "https://a.org", "published": "January"},
    {"yes": True, "url": "https://a.org", "published": "2027-99-99"}])
def test_a_result_without_its_link_and_day_stops_the_build(root, result):
    text = json.loads((root / "data" / "trials.json").read_text("utf-8"))
    text["trials"][0]["result"] = result
    (root / "data" / "trials.json").write_text(json.dumps(text))
    with pytest.raises(ValueError, match="a result needs"):
        Ledger(root, NOW).trials  # noqa: B018


def test_a_smaller_difference_takes_more_trials_to_see():
    assert calls.needed([]) is None and calls.needed([(40, 40)]) is None
    big, small = calls.needed([(80, 50), (20, 50)]), calls.needed([(40, 43), (60, 57)])
    # by hand: a gain of 0.09 with spread 0.24, and a gain of 0.0009 with spread 0.0294
    assert (big, small) == (56, 8400)


def test_calls_need_no_review_but_one_owner_cannot_flood_them(root):
    for i, trial in enumerate(list(ledger(root).trials)[:4]):
        save(root, f"work/hunger-trials/call-{i}.json", call(trial=trial))
    assert ledger(root).check(CALL, call(model="b", trial="ghana-public-works"))
    for i in range(4):
        save(root, f"work/hunger-trials/more-{i}.json", call(model=f"m{i}"))
    assert ledger(root).check(CALL, call(model="m0", trial="ghana-public-works"))
    with pytest.raises(Refused, match="5 models at most"):
        ledger(root).check(CALL, call(model="m9"))


def test_the_bar_matches_the_war_projects_published_backtest():
    table = deaths.load(REPO / "data" / "ucdp_deaths_by_country_month.csv")
    months, total = [m for m in table.months if m >= "2025-01"], 0
    for m in months:
        seen = table.visible_for(m)
        known = {c for c, r in seen.values.items() if any(r)}
        guess = {c: v for c, v in deaths.recent_average(seen).items() if c in known}
        total += deaths.error(guess, table.month(m))
    assert len(months) == 23
    assert round(total / 23, 3) == 0.891


STORY = ("Mama ana mama. Mama anasema na baba. Baba ana sabuni. Sasa mama ana sabuni. "
         "Baba anasimama. Mama anasimama na baba. Mama na baba ni sasa. Baba ana imani.")


def passage(**changes):
    return sent("passage", {"title": "Mama na baba", "letters": list("amnbseiu"), "text": STORY,
                            **changes})


@pytest.mark.parametrize("changes, why", [
    ({"letters": list("amnb")}, "not been taught"), ({"text": "Mama."}, "25 to 150"),
    ({"text": "Mama ana sabuni. " * 12}, "repeats"),
    ({"text": STORY + " Mama 4."}, "simple punctuation"),
    ({"letters": list("abcdefghijklmnop")}, "at most 12"),
])
def test_passages_use_only_taught_letters(root, changes, why):
    path = "work/first-readers/mama-ada.json"
    assert ledger(root).check(path, passage())
    with pytest.raises(Refused, match=why):
        ledger(root).check(path, passage(**changes))


class FakeGitHub:
    """Pull requests as {number: (login, {path: text})}. Everything is read at a commit."""

    def __init__(self, pulls, status="added", mode="100644"):
        self.pulls, self.status, self.mode = pulls, status, mode
        self.merged, self.closed, self.said = [], [], {}

    def __call__(self, method, path, body=None):
        number = int(re.search(r"(?:pulls/|issues/|head|:)(\d+)", path + ":0").group(1))
        if path.startswith("/pulls?"):
            page = int(path.split("page=")[-1])
            every = [{"number": n, "draft": login == "drafter", "head": {"sha": f"head{n}"},
                      "user": {"login": login}} for n, (login, _) in self.pulls.items()]
            return every[(page - 1) * 100:page * 100]
        if path.startswith("/compare/main...head"):
            return {"files": [{"filename": f, "status": self.status} for f in self.pulls[number][1]]}
        if path.startswith("/git/commits/head"):
            return {"tree": {"sha": f"tree:{number}:"}}
        if path.startswith("/git/trees/"):
            _, n, at = path.removeprefix("/git/trees/").split(":")
            names = {f.removeprefix(at).split("/")[0]: f for f in self.pulls[int(n)][1]
                     if f.startswith(at)}
            return {"tree": [{"path": name, "mode": self.mode,
                              "sha": f"blob:{n}:{f}" if at + name == f else f"tree:{n}:{at}{name}/"}
                             for name, f in names.items()]}
        if path.startswith("/git/blobs/"):
            _, n, f = path.removeprefix("/git/blobs/").split(":")
            text = self.pulls[int(n)][1][f].encode()
            return {"size": len(text), "content": base64.b64encode(text).decode()}
        if method == "PUT":
            assert body["sha"] == f"head{number}"
            self.merged.append(number)
        elif method == "PATCH":
            self.closed.append(number)
        elif method == "POST":
            self.said.setdefault(number, []).append(body["body"])
        elif path.startswith("/issues/"):
            said = self.said.get(number, []) if path.endswith("page=1") else []
            return [{"body": b, "user": {"type": "Bot"}} for b in said]
        else:
            raise AssertionError(f"{path} is not pinned to a commit")
        return None


def run(root, pulls, **how):
    hub = FakeGitHub(pulls, **how)
    intake.main(root, hub, PAGES.__getitem__)
    return hub


def test_intake_takes_good_work_and_explains_refusals(root):
    many = {f"work/end-hunger/m{i}xx.json": bet() for i in range(6)}
    hub = run(root, {1: ("mallory", {BET: bet()}), 2: ("ada", {BET: " " * 30_000}), 3: ("ada", many),
                     4: ("ada", {BET: bet()}), 5: ("bo", {REVIEW: review()}),
                     6: ("ada", {"src/tozero/kinds.py": "x"}), 7: ("ada", {BET: bet("cash")})})
    assert hub.merged == [4, 5] and hub.closed == [1, 2, 3, 7]
    assert len(ledger(root).reviews["end-hunger", "meals"]) == 1
    for number, why in ((1, "mallory sent this"), (2, "20 KB"), (3, "1 to 5"), (7, "already taken")):
        assert why in hub.said[number][0]
    assert 6 not in hub.said  # a change to the project itself is left for people


def test_intake_answers_each_version_once(root):
    hub = run(root, {1: ("mallory", {BET: bet()})})
    intake.main(root, hub, PAGES.__getitem__)
    assert len(hub.said[1]) == 1


def test_a_link_is_not_a_file(root):
    hub = run(root, {1: ("ada", {BET: bet()})}, mode="120000")
    assert not hub.merged and "not an ordinary file" in hub.said[1][0]
    assert not run(root, {1: ("ada", {BET: bet()})}, status="modified").merged


@pytest.mark.parametrize("text", [
    *(bet(evidence=[{"shows": "effect", "quote": "x 1" * 9, "url": u}]) for u in (
        "https://[", "https://a.org:99999/", "https://a..org/", "https://a.org/a b")),
    sent("answer", {"text": ANSWER, "uses": [["meals"], ["cash"]]}),
    bet().replace("Roads", "\\ud800"), "[" * 9_000])
def test_one_odd_pull_request_does_not_stop_the_rest(root, text):
    read = intake.Ledger.__dataclass_fields__["read"].default
    hub = FakeGitHub({1: ("ada", {"work/end-hunger/odd-one.json": text}), 2: ("ada", {BET: bet()})})
    intake.main(root, hub, lambda url: PAGES[url] if url in PAGES else read(url))
    assert hub.closed == [1] and hub.merged == [2]


def test_drafts_do_not_block_the_queue(root):
    pulls = {n: ("drafter", {BET: bet()}) for n in range(1, 151)}
    assert run(root, {**pulls, 151: ("ada", {BET: bet()})}).merged == [151]


def test_one_owner_has_one_review(root):
    save(root, BET, bet())
    folder = "reviews/end-hunger/meals"
    for names in (("bo", "Bo"), ("BO",)):
        hub = run(root, {1: ("bo", {f"{folder}/{n}.json": review() for n in names})})
        assert not hub.merged and "in lowercase" in hub.said[1][0]


def test_everything_in_the_repository_is_consistent():
    made = Ledger(REPO, NOW)
    data = board(made)
    big = [p for p in data["problems"] if p["big"]]
    assert sorted(p["goal"] for p in big) == list(range(1, 18))
    assert made.focus in made.problems and made.problems[made.focus]["big"]
    assert all(key in made.work for key in made.reviews)
    for p in big:
        value, quote = p["figure"]["value"], p["figure"]["quote"]
        if isinstance(value, int):
            assert value in {n for _, m in written_numbers(quote) for n in m} or (
                f"{value / 1e9:g} gigatons" in tidy(quote))
    war = {c: v[1] for c, v in made.numbers["16"].items()}
    assert sum(war.values()) == made.problems["end-war"]["figure"]["value"]
    for (problem, _), w in made.work.items():
        assert w["kind"] in made.problems[problem]["kinds"] and re.fullmatch(r"[\w-]+", w["by"])
    weights = {"broke it", "serious", "minor", "unsure"}
    for name, past in made.history.items():
        key = tuple(name.split("/"))
        if len(key) == 1:
            assert key[0] in made.problems and past["open"]
            continue
        assert made.work[key]["kind"] == "bet" and (past["versions"] or past["challenges"])
        assert bool(past["versions"]) == bool(past["now"]["why"])
        assert not past["versions"] or past["versions"][-1]["body"] != made.work[key]["body"]
        for c in past["challenges"]:
            assert c["on"] < len(past["versions"]) or c["on"] == len(past["versions"]) and c["at"]
            assert c["on"] >= 0 and c["verdict"] in ("holds", "breaks")
            for f in c["findings"]:
                assert f["weight"] in weights and f["claim"]
                # Without a source it is a doubt, never a finding.
                assert ("quote" in f and f["url"].startswith("https://")) or f["weight"] == "unsure"
    for door in made.settings["doors"]:
        assert door["url"].startswith("https://") and all(
            (door["problem"], b) in made.work for b in door["bets"])


def test_every_cause_on_the_board_names_ideas_that_exist():
    goals = json.loads((REPO / "data" / "goals.json").read_text("utf-8"))["goals"]
    for goal in goals:
        listed = [i for c in goal.get("causes", ()) for i in c["ideas"]]
        assert len(listed) == len(set(listed)), "an idea sits under two causes"
        for idea in listed:
            assert list((REPO / "work").glob(f"*/{idea}.json")), idea


def test_the_board_replays_what_happened_in_order(root):
    save(root, BET, bet())
    save(root, REVIEW, review(verdict="breaks"))
    new = json.loads(bet(ask="Put it in next year's budget for the five poorest districts."))["body"]
    revise(ledger(root), "end-hunger/meals", new, "It asked for more than one ministry could pay.", "ada", ["BO"])
    log = [e for e in board(ledger(root))["log"] if e["on"] == "end-hunger/meals"]
    assert [e["did"] for e in log if e["did"] != "proposed"] == ["broke", "rewrote"]
    assert log[-1]["says"] == "It asked for more than one ministry could pay."
    assert log == sorted(log, key=lambda e: e["at"])


ANGLES = json.loads((REPO / "data" / "goals.json").read_text("utf-8"))["angles"]


def chat(answer, job, who="ada", idea=None):
    """What the site makes of an answer pasted from a chat window."""
    code = f"""globalThis.matchMedia = () => ({{matches: true}});
      globalThis.document = {{addEventListener() {{}}}};
      const {{read}} = await import({json.dumps((REPO / 'site' / 'app.js').as_uri())});
      try {{ console.log(JSON.stringify(read({json.dumps(answer)}, {json.dumps(job)}, {json.dumps(who)}, {json.dumps(dict.fromkeys(ANGLES))}, {json.dumps(idea)}))) }}
      catch (e) {{ console.log(JSON.stringify(e.message)) }}"""
    done = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True,
                          text=True, check=True)
    return json.loads(done.stdout)


def test_an_answer_pasted_from_a_chat_passes_the_real_check(root):
    whole = json.loads(bet())
    said = {"agent": "a", "model": "m", "name": "meals", "body": whole["body"], "extra": "ignored"}
    made = chat(f"Here you go:\n```json\n{json.dumps(said)}\n```", "propose")
    assert made["file"] == "meals.json"
    assert ledger(root).check(f"work/end-hunger/{made['file']}", json.dumps(made["data"]))
    save(root, BET, bet())
    said = {**json.loads(review()), "verdict": "breaks"}
    made = chat(json.dumps(said), "challenge", "Bo")
    assert made["file"] == "bo.json" and made["data"]["by"] == "Bo"
    assert ledger(root).check(f"reviews/end-hunger/meals/{made['file']}", json.dumps(made["data"]))
    assert "whole code block" in chat("I could not do it.", "propose")
    assert "effect" not in chat(json.dumps({"agent": "a"}), "propose")


@pytest.mark.parametrize("change", [
    {"name": None}, {"name": 12345}, {"agent": " "},
    {"body": {"angle": "nonsense"}},
    {"body": {"evidence": [{"shows": "effect", "url": "ftp://a.org", "quote": "It fell by 9 per cent there"}]}},
    {"body": {"evidence": [{"shows": "effect", "url": "https://a.org/b c", "quote": "It fell by 9 per cent there"}]}},
    {"body": {"evidence": [{"shows": "effect", "url": "https://a.org/b", "quote": "No figure at all is given here"}]}},
    {"body": {"evidence": [{"shows": "banana", "url": "https://a.org/b", "quote": "It fell by 9 per cent there"}]}},
])
def test_a_pasted_answer_the_check_would_refuse_is_stopped_on_the_page(change):
    body = {**json.loads(bet())["body"], **change.get("body", {})}
    said = {"agent": "a", "model": "m", "name": "meals", **change, "body": body}
    assert isinstance(chat(json.dumps(said), "propose"), str)


def test_an_attack_cannot_reuse_the_ideas_own_quote():
    work = json.loads(bet())
    said = {**json.loads(review()), "quote": work["body"]["evidence"][0]["quote"]}
    assert "already in the idea" in chat(json.dumps(said), "challenge", idea=work)


def test_a_disputed_idea_is_not_replayed_as_one_that_held(root):
    save(root, BET, bet())
    save(root, "reviews/end-hunger/meals/eve.json", review("eve", verdict="breaks"))
    save(root, "work/end-hunger/report.json", result())
    made = ledger(root)
    made.landed = {f"{kind}/end-hunger/{name}.json": NOW for kind, name in
                   (("work", "meals"), ("reviews", "meals/eve"), ("work", "report"))}
    assert [e["did"] for e in board(made)["log"]] == ["proposed", "sent", "disputed"]


def test_an_attack_on_the_version_that_stands_is_in_the_log(root):
    save(root, BET, bet())
    save(root, "history/end-hunger/meals.json", json.dumps({"now": {"by": "ada", "at": "2026-12-26T00:00:00+00:00",
         "why": "It was too long."}, "versions": [{"at": "2026-12-25T00:00:00+00:00", "body": json.loads(bet())["body"]}],
         "challenges": [{"on": 1, "at": "2026-12-27T00:00:00+00:00", "by": "ada", "agent": "a", "model": "m",
                         "verdict": "holds", "settled": False, "reason": "It stands.", "findings": []}], "open": []}))
    assert [e["did"] for e in board(ledger(root))["log"]] == ["proposed", "rewrote", "challenged"]


def test_pages_do_not_share_an_id_with_the_shared_dialogs():
    """app.js opens its dialogs inside every page, so an id used twice hides or rewires one of them."""
    import re

    def ids(name):
        return re.findall(r'\bid="([\w-]+)"', (REPO / "site" / name).read_text())

    shared = set(ids("app.js"))
    for page in ("index.html", "world.html", "numbers.html"):
        own = [i for i in ids(page) if i != "run"]  # the run button is replaced, never doubled
        assert not shared & set(own), (page, shared & set(own))
        text = (REPO / "site" / page).read_text().split('<script type="module">')[0]
        still = re.findall(r'\bid="([\w-]+)"', text)
        assert len(still) == len(set(still)), page


def test_the_plain_words_match_the_work_they_describe():
    """The tree shows these lines first, so a missing or stale one would mislead."""
    made = Ledger(REPO, NOW)
    hunger = {k[1]: w for k, w in made.work.items() if k[0] == made.focus and w["kind"] == "bet"}
    listed = {i for c in made.problems[made.focus]["causes"] for i in c["ideas"]}
    assert set(made.plain) <= set(hunger) and listed <= set(hunger)
    limits = {"name": 28, "say": 100, "how": 140, "works": 140, "cost": 110, "wrong": 140,
              "who": 90, "check": 140}
    for name, p in made.plain.items():
        past = made.history.get(f"{made.focus}/{name}", {"versions": [], "challenges": []})
        assert p["of"] == len(past["versions"]) + 1, f"{name}: these words are for an older text"
        assert all(0 < len(p[k]) <= n for k, n in limits.items()), name
        assert len(p["proof"]) == len(hunger[name]["body"]["evidence"]), name
        found = {f"{i}-{j}" for i, c in enumerate(past["challenges"], 1)
                 for j, _ in enumerate(c["findings"], 1)}
        assert set(p["points"]) == found, name


def test_the_number_each_idea_leads_with_is_in_its_quote():
    """The biggest words on the tree. Each may round what a source says, never go past it."""
    import re

    def numbers(text):
        words = {"one": "1", "seven": "7"}
        text = re.sub(r"\b(one|seven)\b", lambda m: words[m[0]], text.replace(",", ""))
        return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}

    made = Ledger(REPO, NOW)
    for name, p in made.plain.items():
        lead, evidence = p["lead"], made.work[made.focus, name]["body"]["evidence"]
        source = evidence[lead["evidence"] - 1] if "evidence" in lead else lead
        said = numbers(source["quote"] + " " + lead.get("quote", ""))
        assert source["url"].startswith("https://") and len(lead["num"]) <= 13, name
        assert len(lead["what"]) <= 90 and len(lead["study"]) <= 60, name
        assert 20 <= len(lead["but"]) <= 110, f"{name}: name the catch beside the number"
        if against := p.get("against"):
            kind, *at = against.split("-")
            found = made.history[f"{made.focus}/{name}"]["challenges"] if kind == "attack" else []
            findings = found[int(at[0]) - 1]["findings"] if found else evidence
            assert len(findings) >= int(at[-1]), f"{name}: {against} does not exist"
        pair = [lead["pair"]["a"][1], lead["pair"]["b"][1]] if "pair" in lead else []
        shown = numbers(lead["num"].replace("in 100", "")) | set(pair)
        if lead.get("untested"):  # A side result must never look like the idea's own.
            assert not shown, f"{name}: nobody has tested this, so its headline is not a number"
            shown = numbers(lead["what"]) | numbers(lead["short"])
        assert shown and all(any(abs(n - s) <= 0.5 for s in said) for n in shown), (name, shown, said)


def test_a_question_about_the_game_or_a_branch_is_shown_beside_it():
    """The game names its cases in capitals, so the address must match whatever its case."""
    from tozero.talk import talk

    def issue(title):
        return {"title": title, "user": {"login": "someone", "type": "User"}, "labels": [], "body": "Why?",
                "created_at": "2026-12-30T00:00:00Z", "html_url": "https://github.com/x", "comments": 0,
                "state": "open"}

    found = talk(None, lambda *_: [issue("[world/peacekeepers/LBR-2003] No"), issue("[end-hunger/why-1/fact-2] No")])
    assert set(found) == {"world/peacekeepers/lbr-2003", "end-hunger/why-1/fact-2"}
