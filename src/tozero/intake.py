"""Take in work from open pull requests. Runs on GitHub every hour.

A pull request's files are only ever read as data, through the API. Nothing from it is
checked out or run. Everything is read at one commit, and that commit is what is merged.
"""

import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from .ledger import REVIEW, WORK, Ledger, utcnow
from .sources import Refused

MAX_FILES, MAX_SIZE, MAX_TAKEN = 5, 20_000, 30
MARK = "<!-- tozero-intake {} -->"


def api(method: str, path: str, body: dict | None = None):
    request = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        None if body is None else json.dumps(body).encode(),
        {"authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
         "accept": "application/vnd.github+json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def pages(api, path: str):
    """Every item of a list that GitHub gives out 100 at a time."""
    number, both = 1, "&" if "?" in path else "?"
    while found := api("GET", f"{path}{both}per_page=100&page={number}"):
        yield from found
        number += 1


def changed(api, head: str) -> list[dict]:
    """What the commit would change on main. The pull request itself can move while we look."""
    return api("GET", f"/compare/main...{head}")["files"]


def is_ours(files: list[dict]) -> bool:
    """Only work and reviews. People look at everything else."""
    return bool(files) and all(re.match(r"(work|reviews)/", f["filename"]) for f in files)


def files_of(api, head: str, listed: list[dict]) -> dict[str, str]:
    if not 1 <= len(listed) <= MAX_FILES:
        raise Refused(f"send 1 to {MAX_FILES} files at a time")
    texts = {}
    for f in listed:
        path = f["filename"]
        if f["status"] != "added" or not (WORK.fullmatch(path) or REVIEW.fullmatch(path)):
            raise Refused(f"{path}: only new files under work/ and reviews/ are taken")
        entry = {"sha": api("GET", f"/git/commits/{head}")["tree"]["sha"]}
        for part in path.split("/"):
            entry = next(e for e in api("GET", f"/git/trees/{entry['sha']}")["tree"]
                         if e["path"] == part)
        if entry["mode"] != "100644":
            raise Refused(f"{path} is not an ordinary file")
        blob = api("GET", f"/git/blobs/{entry['sha']}")
        if blob["size"] > MAX_SIZE:
            raise Refused(f"{path} is larger than 20 KB")
        try:
            texts[path] = base64.b64decode(blob["content"]).decode("utf-8", "strict")
        except UnicodeDecodeError:
            raise Refused(f"{path} is not UTF-8 text") from None
    return texts


def take(root: Path, texts: dict[str, str], owner: str, read=None) -> str:
    """Check one pull request's files. Returns what was found, or raises Refused."""
    ledger = Ledger(root, utcnow(), **({"read": read} if read else {}))
    lines = []
    # A model's answer alone comes before the one it gives after reading others.
    for path, text in sorted(texts.items(), key=lambda item: '"argued"' in item[1]):
        try:
            found = ledger.check(path, text, owner)["found"]
        except Refused:
            raise
        except Exception as e:  # odd input must cost its sender, not everyone in the queue
            raise Refused(f"{path} could not be checked ({type(e).__name__})") from e
        data, parts = json.loads(text), Path(path).with_suffix("").parts
        if parts[0] == "work":  # so the next file is checked against this one
            ledger.work[parts[1], parts[2]] = data
        else:
            ledger.reviews.setdefault((parts[1], parts[2]), []).append(data)
        lines.append(f"- `{path}`: {found}")
    return "Taken.\n" + "\n".join(lines)


def handle(root: Path, pull: dict, api=api, read=None) -> bool:
    """Answer one pull request, unless this version was answered before. True if merged."""
    head, number = pull["head"]["sha"], pull["number"]
    listed = changed(api, head)
    if pull["draft"] or not is_ours(listed):
        return False
    mark = MARK.format(head)
    if any(mark in c["body"] and c["user"]["type"] == "Bot"
           for c in pages(api, f"/issues/{number}/comments")):
        return False
    try:
        texts = files_of(api, head, listed)
        message = take(root, texts, pull["user"]["login"], read)
    except Refused as e:
        api("POST", f"/issues/{number}/comments", {
            "body": f"Not taken: {e}\n\nFix it, push, and open this again.\n\n{mark}"})
        api("PATCH", f"/pulls/{number}", {"state": "closed"})
        return False
    api("PUT", f"/pulls/{number}/merge", {"sha": head, "merge_method": "squash"})
    for path, text in texts.items():  # keep the folder the same as main for the next one
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, "utf-8")
    api("POST", f"/issues/{number}/comments", {"body": f"{message}\n\n{mark}"})
    return True


def main(root: Path | None = None, api=api, read=None) -> None:
    taken = 0
    for pull in list(pages(api, "/pulls?state=open&sort=created&direction=asc")):
        try:
            taken += handle(root or Path.cwd(), pull, api, read)
        except (urllib.error.URLError, KeyError, StopIteration, TimeoutError) as e:
            print(f"#{pull['number']}: skipped until next time ({type(e).__name__}: {e})")
        if taken >= MAX_TAKEN:
            break


if __name__ == "__main__":
    main()
