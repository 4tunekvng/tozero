"""Join the records in world/records into site/past.json, which the simulation reads.

    python world/build.py POPULATION.csv OWID_CO2_DATA.csv

The two files are downloads, too big to keep here: World Bank population from
github.com/datasets/population, and Maddison real income from github.com/owid/co2-data.
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDS = ROOT / "world" / "records"
# Move these when a year is added to the records.
FIRST, LAST = 1989, 2025
HUNGER_FIRST, HUNGER_LAST = 2001, 2024

# Uppsala numbers countries its own way.
UCDP_LIST = """
2:USA 20:CAN 41:HTI 42:DOM 51:JAM 52:TTO 70:MEX 90:GTM 91:HND 92:SLV 93:NIC 94:CRI 95:PAN 100:COL
101:VEN 110:GUY 130:ECU 135:PER 140:BRA 145:BOL 150:PRY 160:ARG 200:GBR 211:BEL 220:FRA 230:ESP
339:ALB 343:MKD 344:HRV 345:SRB 346:BIH 359:MDA 360:ROU 365:RUS 369:UKR 371:ARM 372:GEO 373:AZE
404:GNB 432:MLI 433:SEN 434:BEN 435:MRT 436:NER 437:CIV 438:GIN 439:BFA 450:LBR 451:SLE 452:GHA
461:TGO 471:CMR 475:NGA 482:CAF 483:TCD 484:COG 490:COD 500:UGA 501:KEN 510:TZA 516:BDI 517:RWA
520:SOM 522:DJI 530:ETH 531:ERI 540:AGO 541:MOZ 551:ZMB 552:ZWE 560:ZAF 565:NAM 570:LSO 572:SWZ
580:MDG 581:COM 600:MAR 615:DZA 616:TUN 620:LBY 625:SDN 626:SSD 630:IRN 640:TUR 645:IRQ 651:EGY
652:SYR 660:LBN 663:JOR 666:ISR 670:SAU 678:YEM 680:YEM 690:KWT 692:BHR 700:AFG 702:TJK 703:KGZ
704:UZB 710:CHN 750:IND 770:PAK 771:BGD 775:MMR 780:LKA 790:NPL 800:THA 811:KHM 812:LAO 820:MYS
840:PHL 850:IDN 910:PNG
"""
UCDP = dict(pair.split(":") for pair in UCDP_LIST.split())


def unroll(cells):
    """'0x3 5 -x2' is 0 0 0 5 and two years with no record."""
    out = []
    for cell in cells:
        value, _, times = cell.partition("x")
        out += [None if value == "-" else int(value)] * int(times or 1)
    return out


def lines(name):
    return [row.split() for row in (RECORDS / name).read_text("utf-8").splitlines()]


def series(path, code, year, value):
    out = defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row[value] and FIRST - 1 <= int(row[year]) <= LAST:
                out[row[code]][int(row[year])] = float(row[value])
    return out


def borders(names):
    """Two countries are neighbours when the map draws one line for both."""
    geometries = json.loads((ROOT / "site/world.json").read_text("utf-8"))["objects"]["countries"]
    owners = defaultdict(set)

    def walk(arcs, iso):
        for a in arcs:
            if isinstance(a, list):
                walk(a, iso)
            else:
                owners[a if a >= 0 else ~a].add(iso)

    for g in geometries["geometries"]:
        if iso := names.get(g.get("id")):
            walk(g["arcs"], iso)
    near = defaultdict(set)
    for pair in owners.values():
        for iso in pair:
            near[iso] |= pair - {iso}
    return near


def build(population, owid):
    names = json.loads((ROOT / "data/countries.json").read_text("utf-8"))
    people = series(population, "Country Code", "Year", "Value")
    gdp = series(owid, "iso_code", "year", "gdp")
    near = borders({v["un"]: k for k, v in names.items()})
    war, hunger, printed, peace, missions = {}, {}, {}, defaultdict(set), defaultdict(list)
    for number, _, *cells in lines("war-deaths.txt"):
        war[UCDP[number]] = unroll(cells)
    for iso, *cells in lines("hunger.txt"):
        hunger[iso] = unroll(cells)
    for iso, *cells in lines("hunger-as-published.txt"):
        printed[iso] = [None if c == "-" else [int(x) for x in c.split("/")] for c in cells]
    for row in lines("peace-agreements.txt"):
        for number in (c.rstrip(",") for c in row if len(c.rstrip(",")) < 4):
            # The last digit is the kind: 1 full, 2 partial, 3 only an agreement to keep talking.
            peace[UCDP[number]] |= {int(c[:4]) for c in row if len(c) == 5 and c[4] in "12"}
    for iso, span in lines("missions.txt"):
        missions[iso].append([int(y) for y in span.split("-")])

    countries = {}
    for iso, known in sorted(names.items()):
        if len(people[iso]) < LAST - FIRST:
            continue
        # Income per person; missing years stay missing.
        income = [round(gdp[iso][y] / people[iso][y]) if y in gdp[iso] and y in people[iso] else None
                  for y in range(FIRST, LAST + 1)]
        countries[iso] = {
            "name": known["names"][0],
            "near": sorted(n for n in near[iso] if len(people[n]) >= LAST - FIRST),
            "people": [round(people[iso][y] / 1000) if y in people[iso] else None
                       for y in range(FIRST, LAST + 1)],
            "income": income,
            "war": war.get(iso, [0] * (LAST - FIRST + 1)),
            "hunger": hunger.get(iso),
            "printed": printed.get(iso),
            "peace": sorted(y for y in peace[iso] if FIRST <= y),
            "missions": missions[iso],
        }
        for key in ("people", "income", "war"):
            assert len(countries[iso][key]) == LAST - FIRST + 1, (iso, key)
        assert hunger.get(iso) is None or len(hunger[iso]) == HUNGER_LAST - HUNGER_FIRST + 1, iso
    lost = (set(war) | set(hunger)) - set(countries)
    print(len(countries), "countries; in the records but left out:", sorted(lost))
    return {"first": FIRST, "last": LAST, "hunger_first": HUNGER_FIRST, "hunger_last": HUNGER_LAST,
            "printed_years": [[2011, 2006, "October 2013"], [2013, 2008, "December 2015"],
                              [2016, 2011, "October 2018"], [2017, 2012, "December 2019"]],
            "programs": json.loads((ROOT / "world/programs.json").read_text("utf-8")),
            "countries": countries}


if __name__ == "__main__":
    text = json.dumps(build(*sys.argv[1:3]), ensure_ascii=False, separators=(",", ":"))
    (ROOT / "site/past.json").write_text(text, "utf-8")
    print(len(text), "bytes")
