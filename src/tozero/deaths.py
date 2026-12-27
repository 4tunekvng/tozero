"""Recorded deaths from organized violence, and how a forecast of them is scored.

Data: Uppsala Conflict Data Program, CC BY 4.0. See data/SOURCES.md.
"""

import csv
import math
from dataclasses import dataclass
from pathlib import Path

from .sources import Refused

# UCDP publishes a month's records about the 20th of the next month. When month T
# begins, T-1 is not out yet, so T-2 is the newest a forecaster could have seen.
PUBLICATION_LAG = 2


def add_months(month: str, n: int) -> str:
    year, mon = map(int, month.split("-"))
    total = year * 12 + mon - 1 + n
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


@dataclass(frozen=True)
class Deaths:
    months: tuple[str, ...]
    names: dict[str, str]
    values: dict[str, tuple[int, ...]]

    def month(self, month: str) -> dict[str, int]:
        i = self.months.index(month)
        return {c: row[i] for c, row in self.values.items()}

    def visible_for(self, target: str) -> "Deaths":
        n = self.months.index(add_months(target, -PUBLICATION_LAG)) + 1
        return Deaths(self.months[:n], self.names, {c: r[:n] for c, r in self.values.items()})


def load(path: Path) -> Deaths:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    values = {r[0]: tuple(map(int, r[2:])) for r in rows[1:]}
    if len(values) != len(rows) - 1 or any(len(v) != len(rows[0]) - 2 for v in values.values()):
        raise ValueError(f"{path.name} has a repeated or incomplete row")
    return Deaths(tuple(rows[0][2:]), {r[0]: r[1] for r in rows[1:]}, values)


def check(forecast: dict, countries: set[str]) -> None:
    missing, extra = countries - forecast.keys(), forecast.keys() - countries
    if missing or extra:
        raise Refused(f"missing countries {sorted(missing)[:5]}, unexpected {sorted(extra)[:5]}")
    for c, v in forecast.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            raise Refused(f"country {c}: {v!r} is not a count of deaths")


def error(forecast: dict[str, float], actual: dict[str, int]) -> float:
    """Mean squared error of log(1 + deaths), over the countries that were forecast.

    The log makes 10 against 100 as wrong as 100 against 1,000, so one very deadly
    war does not decide the whole score. Lower is better.
    """
    return sum((math.log1p(v) - math.log1p(actual[c])) ** 2 for c, v in forecast.items()) / len(
        forecast
    )


def recent_average(seen: Deaths) -> dict[str, float]:
    """The guess to beat: the typical month of the last six published."""
    return {c: math.expm1(sum(map(math.log1p, r[-6:])) / 6) for c, r in seen.values.items()}
