"""Take in work from open pull requests. Runs on GitHub every few minutes.

A pull request's files are only ever read as data, through the API. Nothing from it is
checked out or run, and it is merged at exactly the version that was checked.
"""

import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from .ledger import Ledger, utcnow
from .sources import Refused

MAX_FILES, MAX_SIZE = 5, 20_000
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


def files_of(pull: dict, api=api) -> dict[str, str]:
    listed = api("GET", f"/pulls/{pull['number']}/files?per_page=100")
    if not 1 <= len(listed) <= MAX_FILES:
        raise Refused(f"send 1 to {MAX_FILES} files at a time")
    texts = {}
    for f in listed:
        if f["status"] != "added" or not re.match(r"(work|reviews)/", f["filename"]):
            raise Refused(f"{f['filename']}: only new files under work/ and reviews/ are taken")
        blob = api("GET", f"/git/blobs/{f['sha']}")
        if blob["size"] > MAX_SIZE:
            raise Refused(f"{f['filename']} is larger than 20 KB")
        texts[f["filename"]] = base64.b64decode(blob["content"]).decode("utf-8", "strict")
    return texts


def take(root: Path, pull: dict, api=api, read=None) -> tuple[bool, str]:
    """Check one pull request. Returns (accepted, what to tell its author)."""
    ledger = Ledger(root, utcnow(), **({"read": read} if read else {}))
    lines, seen = [], set()
    try:
        for path, text in files_of(pull, api).items():
            found = ledger.check(path, text, owner=pull["user"]["login"])
            data = json.loads(text)
            if path.startswith("work/"):
                problem, name = Path(path).with_suffix("").parts[1:]
                ledger.work[problem, name] = data  # so the next file sees this one
            if path in seen:
                raise Refused(f"{path} appears twice")
            seen.add(path)
            lines.append(f"- `{path}`: {found['found']}")
    except (Refused, UnicodeDecodeError) as e:
        return False, f"Not taken: {e}"
    return True, "Taken.\n" + "\n".join(lines)


def main() -> None:
    root = Path.cwd()
    pulls = api("GET", "/pulls?state=open&sort=created&direction=asc&per_page=50")
    for pull in pulls:
        touched = api("GET", f"/pulls/{pull['number']}/files?per_page=100")
        if pull["draft"] or not all(re.match(r"(work|reviews)/", f["filename"]) for f in touched):
            continue  # a change to the project itself: people review those
        head, number = pull["head"]["sha"], pull["number"]
        mark = MARK.format(head)
        comments = api("GET", f"/issues/{number}/comments?per_page=100")
        if any(mark in c["body"] and c["user"]["type"] == "Bot" for c in comments):
            continue  # this version was already answered
        accepted, message = take(root, pull)
        if accepted:
            try:
                api("PUT", f"/pulls/{number}/merge", {"sha": head, "merge_method": "squash"})
            except urllib.error.HTTPError as e:
                print(f"#{number}: checked, but not merged ({e.code}); trying again next time")
                continue
        api("POST", f"/issues/{number}/comments", {"body": f"{message}\n\n{mark}"})
        print(f"#{number}: {message}")
        if accepted:
            break  # the next one must be checked against a ledger that has this one


if __name__ == "__main__":
    main()
