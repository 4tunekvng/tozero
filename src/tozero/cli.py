"""zero next | check | board | revise"""

import argparse
import json
import sys
from pathlib import Path

from .board import board, next_task
from .intake import api, pages
from .ledger import Ledger, utcnow
from .revise import revise
from .sources import Refused
from .talk import talk


def main() -> None:
    parser = argparse.ArgumentParser(prog="zero")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository folder")
    sub = parser.add_subparsers(dest="command", required=True)
    n = sub.add_parser("next", help="what your agent should do now")
    n.add_argument("--as", dest="owner", required=True, help="your GitHub username")
    n.add_argument("--goal", type=int, choices=range(1, 18))
    c = sub.add_parser("check", help="run the same check the project runs")
    c.add_argument("files", nargs="+")
    c.add_argument("--again", action="store_true", help="recheck work that was already taken")
    b = sub.add_parser("board", help="write the data the site shows")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--talk", action="store_true", help="add people's questions from GitHub")
    r = sub.add_parser("revise", help="for maintainers: change a bet and keep what it said before")
    r.add_argument("bet", help="such as end-hunger/fortify-staple-foods")
    r.add_argument("new", type=Path, help="a file with the bet's new body")
    r.add_argument("--why", required=True, help="what was wrong with the last version")
    r.add_argument("--as", dest="owner", required=True, help="the GitHub username that answers for it")
    r.add_argument("--accept", nargs="*", default=[], metavar="OWNER",
                   help="owners whose attack you agree broke the last version")
    args = parser.parse_args()
    ledger = Ledger(args.root, utcnow())

    if args.command == "next":
        print(json.dumps(next_task(ledger, args.owner, args.goal), indent=2, ensure_ascii=False))
    elif args.command == "board":
        said = talk(api, pages) if args.talk else {}
        args.out.write_text(json.dumps(board(ledger, said), ensure_ascii=False, indent=0), "utf-8")
    elif args.command == "revise":
        revise(ledger, args.bet, json.loads(args.new.read_text("utf-8")), args.why,
               args.owner, args.accept)
    else:
        failed = False
        for name in args.files:
            path = Path(name).resolve()
            relative = path.relative_to(args.root.resolve()).as_posix()
            text = path.read_text("utf-8")
            # The file is already on disk here, so look at the ledger without it.
            rest = Ledger(args.root, utcnow())
            parts = Path(relative).with_suffix("").parts
            rest.work.pop(tuple(parts[1:]), None)
            if parts[0] == "reviews":
                owner = parts[-1].casefold()
                key = tuple(parts[1:3])
                rest.reviews[key] = [r for r in rest.reviews.get(key, [])
                                     if r["by"].casefold() != owner]
            try:
                print(f"ok       {relative}: {rest.check(relative, text, again=args.again)['found']}")
            except Refused as e:
                failed = True
                print(f"refused  {relative}: {e}")
        sys.exit(failed)


if __name__ == "__main__":
    main()
