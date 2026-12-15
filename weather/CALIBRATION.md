# Rail temperature model: calibration note

The engine estimates rail temperature from the forecast. It is an **estimate**, not a
measurement. This note checks the model against published figures, gives its
uncertainty as a range and shows what that range means for the 50°C rule (a team
assumption, not verified).

## The model

```
T_rail = T_air + (1 − R) × G / h_eff
```

R = 0.25 (solar reflectance of bare weathered rail), h_eff = 40 W/(m²·K) (heat loss to
the air). In full sun (G = 850 W/m²) this puts the rail **15.9°C above air**. The team's
model was fitted on US field data. There are no rail temperature measurements for this
line, so the check below uses published figures from elsewhere.

## Published figures

| Source | What it reports | Model in the same situation |
|---|---|---|
| Network Rail, UK (2015 media briefing, 2023 "Why rails buckle in Britain") | Rails in direct sunshine "can be as much as 20 degrees centigrade above air temperature", and at 30°C air "up to 20 degrees higher" | +15.9°C in full sun, below the published maximum |
| Yang et al. 2026, *Eng* 7(10) 571, field sensors on a ballasted line in Shanxi, China, Aug-Dec 2024 | Monthly maximum rail temperature above maximum air temperature on open track: 14.3, 11.7, 6.3, 7.2 and 14.2°C | 14.3°C (August) is inside the model's range of +13 to +19°C |
| Network Rail, UK (2015 media briefing) | "A painted rail will be five to ten degrees cooler than an unpainted rail" | White coating (R = 0.70): 9.6°C cooler in full sun |

Sources:
- Network Rail media briefing, 30 June 2015: <https://www.networkrailmediacentre.co.uk/news/media-briefing-network-rail-battles-the-buckle-during-hot-weather>
- Network Rail, "Why rails buckle in Britain", 9 June 2023: <https://www.networkrail.co.uk/stories/why-rails-buckle-in-britain/>
- Yang, Huang, Dai, Wang, "Research on Distribution Laws of Railway Rail Temperature and Longitudinal Force Under a Cross-Line Bridge", *Eng* 2026, 7(10), 571: <https://doi.org/10.3390/eng7100571>

Only figures read in these sources are used. Other often-quoted figures (the US FRA
rail temperature studies, a rule of thumb of rail ≈ 1.5 × air temperature) could not be
checked at the source and are left out.

## Uncertainty range

The central model sits between the measured monthly maxima (up to 14.3°C above air) and
the published upper limit (20°C). Varying R from 0.30 to 0.20 and h_eff from 45 to
35 W/(m²·K) moves the full-sun rise from **+13.2°C to +19.4°C**, which covers both. The
estimate is therefore stated as **about +16°C ± 3°C above air in full sun**. In cloud or
low sun the rise is smaller and so is the absolute error.

The model has no thermal lag (it peaks with the sun, real rails peak a little later) and
no extra cooling by wind, so on windy days it errs on the hot side.

## What the range means for the 50°C rule

With ±3°C, the 50°C rule fires in full sun at an air temperature of about **31 to 37°C**
(central 34°C). Both replays were rerun with the cooler end, the central model, the
hotter end and the coating scenario (`snapshots/replay_*/rail_sensitivity.csv`, most
recent forecast):

| Case | R | h_eff | Rise in full sun | Heatwave 2026: highest rail | Heatwave 2026: rail alert segment-days | Storm 2024: highest rail |
|---|---|---|---|---|---|---|
| Cooler end | 0.30 | 45 | +13.2°C | 45.3°C | 0 | 27.5°C |
| Central | 0.25 | 40 | +15.9°C | 47.8°C | 0 | 29.3°C |
| Hotter end | 0.20 | 35 | +19.4°C | 51.1°C | 262 | 31.5°C |
| Coating scenario | 0.70 | 40 | +6.4°C | 38.9°C | 0 | 23.1°C |

During the June-July 2026 heatwave the central estimate peaked at 47.8°C, just under
50°C. At the hotter end of the range the rail crossed 50°C on 262 segment-days. So
**whether rail alerts fire in a real Lithuanian heatwave depends on the model's
uncertainty**: the result is "close to the 50°C rule", not "safely below it". White
coating (a scenario, not a measured value) would have kept the rail near 39°C, about 9°C
cooler, in line with the published 5-10°C.

## Conclusions

- Keep R = 0.25 and h_eff = 40 W/(m²·K). The model agrees with the published figures.
- State rail temperatures as an estimate with ±3°C.
- Rail alerts near 50°C are borderline: in the June-July 2026 heatwave every one of the
  18 forecast points peaked between 45.6 and 47.8°C (central estimate), 2 to 4.5°C under
  the rule, so the whole line was within the model's uncertainty of it.
- Real rail temperature sensors on a few sunny stretches would narrow the range more
  than any further modelling.
