# GoUp — real workouts, game-style stats

GoUp is a workout tracker for gym-goers who want to *see* their progress. Every set you log raises the stats of the muscles it trains, at the speed real muscle grows. Body parts climb from **Iron to Master**, and the only way into the next tier is to pass a real **promotion test**: lift a set weight for 3 reps.

Built in Python with Flask and matplotlib for the final project of [COURSE NAME].

![Workout screen](docs/screenshots/05_workout_set_table.png)

## Features

- **Starting tier from real lifts**: enter your 3-rep max for 5 test lifts at sign-up; skipped body parts are rated after the first workout.
- **18 muscle stats in 6 groups** (chest, shoulders, arms, back, core, legs). Each exercise trains its main muscles fully and its helper muscles partly.
- **Realistic growth**: about half the remaining gap per year with ideal training, slowed by poor recovery, too many weekly sets, age and time off.
- **Tiers and promotion tests**: stats stop at the top of a tier until you lift the test weight (e.g. 75 kg lifter: squat 92.5 kg × 3 for Gold legs). Passing early lifts every muscle of the group to the new tier.
- **Workout logging**: pick body parts, then exercises for each part; a set table with weight, reps, last time and a check box; unlimited sets; "next exercise" button; reorder; add exercises mid-workout; rest timer.
- **Routines**: save the exercises you picked and start them again in one tap.
- **Consistency score**: weekly goals over the last 12 weeks raise growth by up to 20%.
- **Personal records and charts**: stat history, weekly effective sets, sets per muscle group, best lifts and estimated 1-rep max.
- **Ranking**: compare with lifters in your district, everyone, or your tier (sample lifters in this demo). Only accounts with 4+ weeks of records are listed.
- **Safety nets**: input validation, sets 30% above your best are set aside, a damaged data file is moved aside instead of crashing, CSV export.

## Install and run

Python 3.10 or newer.

```bash
git clone [REPOSITORY URL]
cd goup
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m goup.seed      # optional: demo lifter with 16 weeks of history + sample ranking users
python app.py            # then open http://127.0.0.1:5000
```

Without `python -m goup.seed` the app starts at the sign-up screen with an empty profile. The ranking needs `data/sample_users.json`, which is included (re-create it with the seed command). To start over, use **Settings → Delete all data**, or delete `data/goup_data.json`.

Run the tests:

```bash
python -m pytest
```

## Demo walkthrough (about 3 minutes)

1. `python -m goup.seed --force`, then `python app.py`.
2. **Home**: the Legs card shows the Gold promotion test, *Squat 92.5 kg × 3* (best so far 90 kg).
3. **Workout → Legs + Core → Choose exercises** (Squat, Leg press, Calf raise, Hanging leg raise).
4. In Squat, change set 1 to **92.5 kg × 3** and press ✓: the set shows *Passed* and the rest timer starts.
5. Check a few more sets, press **Next: Leg press**, try **Reorder**.
6. **End workout**: the result screen shows *Legs: Silver → Gold*, the new squat record and what grew.
7. **Stats** and **Ranking** show the charts and your place in Mapo-gu.

## Project structure

```
app.py                  start the web server
goup/
  data.py               muscles, exercises, tier table            (Member A)
  engine.py             stat growth, tiers, promotion, decay      (Member A)
  models.py             Profile, WorkoutSession, SetEntry, Routine (Member B)
  storage.py            JSON save/load, CSV export                (Member B)
  leaderboard.py        ranking rules                             (Member B)
  seed.py               demo data and sample users                (Member B)
  web.py                Flask routes for every screen             (Member C)
  charts.py             matplotlib charts                          (Member C)
  templates/, static/   HTML pages and CSS                        (Member C)
tests/                  pytest: engine, storage, web flow
data/                   goup_data.json (your data, not in git), sample_users.json
docs/screenshots/       screenshots used in the report
```

## How the numbers work

| Rule | Value |
| --- | --- |
| Growth per effective set | (100 − stat) × 0.0011 × stimulus × muscle speed × age × recovery × weekly-set factor × (1 + consistency/500) |
| Stimulus | main muscle 1.0, helper 0.5, minor 0.25 |
| Effective set | 5+ reps at 60%+ of your best 3-rep weight |
| Weekly sets per muscle | sets 1–10 count fully, 11–20 count 30%, 21+ do not count |
| Recovery | 30% right after training, full after 48 h (small muscles) or 72 h (large) |
| Time off | no change for 14 days, then −2% a week, never below 80% of your peak or the start of your tier |
| Tiers (bench 3RM ÷ bodyweight) | Iron 0–10 (<0.45), Bronze 10–30, Silver 30–50 (0.70), Gold 50–70 (0.90), Platinum 70–85 (1.15), Diamond 85–95 (1.35), Master 95+ (1.60) |
| Other test lifts | squat ×1.35, overhead press ×0.65, barbell curl ×0.40, pull-up (bodyweight + added) ×1.20 |

The engine *replays* every workout from the sign-up numbers each time a page loads, so stats always match the records.

Growth speed is set to match published estimates of natural muscle gain (Lyle McDonald's model: roughly 10 kg in year one, half of that each year after), and the tier ratios were checked against Strength Level's bench-press standards.

## Known limits

- Single user on one computer (one JSON file), no login.
- Other lifters in the ranking are generated sample data.
- Core has no promotion test yet: a rep-based table is still to be designed.
- Machine and bodyweight exercises use simple rules (bodyweight sets count with 5+ reps).

## Acknowledgements

- [Flask](https://flask.palletsprojects.com/) and [matplotlib](https://matplotlib.org/) (BSD-style licenses), [pytest](https://pytest.org/).
- Lyle McDonald, "What's My Genetic Muscular Potential?" (bodyrecomposition.com) — growth-rate model.
- [Strength Level](https://strengthlevel.com/strength-standards/male/kg) — strength standards used to check the tier table.
- Epley formula for estimated 1-rep max.
- Visual style follows the colors of the Wanted Design System (CC BY 4.0) used in our Figma prototype.
- [AI ASSISTANCE: state how AI tools were used, following the course policy.]

## Team

| Member | Role |
| --- | --- |
| [Ryu Sung Ouk] | Stat engine: `data.py`, `engine.py`, `tests/test_engine.py` |
| [Son Siwoo] | Records and storage: `models.py`, `storage.py`, `leaderboard.py`, `seed.py` |
| [Alduhaim Aseel] | Screens and charts: `web.py`, `charts.py`, templates, CSS, web tests |
