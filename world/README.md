# The simulated world

Every country is an agent. Each year its killing, income and hunger change, by rules learned only
from years before the start, plus luck borrowed from what the rules could not explain in real
countries. War next door matters, war slows income, and income moves hunger.

- `../site/engine.js`: the world. `learn` reads the past, `run` plays it forward.
- `../site/trials.js`: the tests against history.
- `records/`: what happened. `0x3 5 -x2` means 0, 0, 0, 5, then two years with no record.
- `programs.json`: food programs, with who joined and when.
- `build.py`: joins the records into `../site/past.json`.
- `score.mjs`: `node world/score.mjs` reruns every test and writes `../site/trial.json`.

## Change it

1. **Add something that was tried.** Use a whole list, not chosen successes. A food program goes in
   `programs.json`, a UN mission in `records/missions.txt`.
2. **Add a variable or a better rule** in `engine.js`.
3. Run `python world/build.py POPULATION.csv OWID_CO2_DATA.csv` if you changed a record, then
   `node world/score.mjs`, and send both results: before and after.

Settle a new rule on the practice years (2001 to 2007 for war, 2008 to 2012 for hunger), then look
at 2013 to 2020 once. Those years are public, so anyone can fit them, on purpose or not. Only
forecasts frozen before the year begins settle it: `node world/score.mjs --freeze 2028`, and
`--grade 2027` once the records hold 2027. Both refuse a
forecast made after its year began.

To add a year, put the new column in `war-deaths.txt` or `hunger.txt`, move `LAST` or `HUNGER_LAST`
at the top of `build.py`, and run step 3. Update `missions.txt` for missions that ended or began.

## Records

| File | What | From |
|---|---|---|
| `war-deaths.txt` | People killed in organized violence, 1989 to 2025, best estimate | UCDP Country-Year Dataset on Organized Violence 26.1, CC BY 4.0 |
| `peace-agreements.txt` | Agreements by year and kind (1 full, 2 partial, 3 process). Kind 3 is not used | UCDP Peace Agreement Dataset 22.2, ends in 2021 |
| `hunger.txt` | Undernourishment in tenths of a percent, 2001 to 2024. 25 means 2.5% or less | FAO through World Bank WDI, updated 16 December 2026 |
| `hunger-as-published.txt` | Newest value and the one five years before, as printed in October 2013, December 2015, October 2018 and December 2019 | World Bank WDI Database Archives |
| `missions.txt` | Years with a UN peacekeeping mission | Wikipedia, List of United Nations peacekeeping missions. Abyei is entered under Sudan, Western Sahara under Morocco, Kashmir under India and Pakistan |

All were read on 29 December 2026. Income is Maddison Project GDP over World Bank population, and
stops in 2022. The first four were copied from a browser and checked against a checksum made there.

## Known limits

- The tests use today's corrected records, not what was known then. For hunger that matters: the
  figure for one past year was later changed by 5 to 7 points on average. Four editions as printed
  are tested apart, and there only 48% to 59% of outcomes fell inside the range that should hold 80%.
- The signing year of the African farm pact is known only by period, so 2010 to 2012 is entered as
  2011 and 2013 to 2014 as 2013.
- That test also learns its rules from today's records, so the true figure is probably lower.
- The mission list was incomplete when 2013 to 2020 was first opened. It was completed after a review
  and the years were run again. No rule was tuned on them.
- Peace agreements after 2021 are not in the records, so the simulation treats those years as having
  none. This touches the forecasts from 2025 on, not the tests to 2020.
- Comparing places with and without a plan does not make the plan the cause. A start counts only if
  the ten places compared with it began, on average, within three times its deaths or 5 points of its
  hunger. That rule was added after a review showed that two very large wars with nothing like them
  decided the peacekeeper result. With every start in, missions look 73% better (11% to 93%).
- Israel's deaths include Gaza and the West Bank, as in Uppsala's table.
