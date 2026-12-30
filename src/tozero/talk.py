"""Questions and pushback from people: GitHub issues that name a point in the tree.

The site opens an issue whose title starts with the point's address in square brackets, such as
[end-hunger/fortify-staple-foods/ask]. The words stay on GitHub, where their author can edit
them. A maintainer hides one from the site with the label `hide`.
"""

import re

POINT = re.compile(r"\[([A-Za-z0-9-]+(?:/[A-Za-z0-9-]+){0,2})\]\s*(.*)")


def talk(api, pages) -> dict[str, list[dict]]:
    """point -> what people said about it, oldest first."""
    found: dict = {}
    for issue in pages(api, "/issues?state=all&sort=created&direction=asc"):
        named = POINT.match(issue["title"])
        author = issue["user"] or {"login": "ghost", "type": "User"}  # the account was deleted
        if ("pull_request" in issue or not named or author["type"] == "Bot"
                or any(label["name"] == "hide" for label in issue["labels"])):
            continue
        lines = [t for t in (issue["body"] or "").splitlines() if t.strip() and t[0] != ">"]
        title = named[2].strip() or (lines or ["No title"])[0]
        found.setdefault(named[1].lower(), []).append({
            "title": title[:200], "by": author["login"], "at": issue["created_at"],
            "url": issue["html_url"], "replies": issue["comments"], "open": issue["state"] == "open"})
    return found
