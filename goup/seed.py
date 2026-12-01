"""Create demo data: a lifter with 16 weeks of history and sample users for the leaderboard.

Owner: Member B (records & storage).

Run:  python -m goup.seed            (writes data/sample_users.json and, if absent, data/goup_data.json)
      python -m goup.seed --force    (also replaces an existing data/goup_data.json)
"""

import argparse
import json
import os
import random
from datetime import datetime, timedelta

from .data import EXERCISES
from .models import ExerciseEntry, Profile, Routine, SetEntry, WorkoutSession
from .storage import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")

NAMES = ["IronMina", "SquatSeo", "Jiho", "BenchBear", "Dawn Lifter", "Haneul", "Yuna", "Doyun", "Coach Park",
         "Seojun", "Minseo", "LiftLog", "Gaon", "Ari", "Taeyang", "Rowan", "Sora", "Hyun", "Nari", "Jun",
         "Bori", "Leo", "Siwoo", "Chaeyoung", "Mason", "Eunbi", "Kai", "Daeho", "Yerin", "Theo"]
REGIONS = ["Mapo-gu", "Mapo-gu", "Mapo-gu", "Seongbuk-gu", "Gangnam-gu", "Gwanak-gu", "Seodaemun-gu", "Songpa-gu"]

# Three-day split: (body parts, [(exercise, sets, reps, share of current 3-rep max)])
SPLIT = [
    (["legs", "core"], [("squat", 3, 5, 0.85), ("leg_press", 3, 10, 0.85), ("leg_curl", 3, 10, 0.85),
                        ("calf_raise", 3, 12, 0.85), ("hanging_leg_raise", 3, 10, 1.0)]),
    (["chest", "shoulders", "arms"], [("bench_press", 3, 6, 0.85), ("overhead_press", 3, 6, 0.85),
                                      ("lateral_raise", 3, 12, 0.85), ("triceps_pushdown", 3, 12, 0.85)]),
    (["back", "arms"], [("pull_up", 3, 6, 1.0), ("barbell_row", 3, 8, 0.85), ("face_pull", 3, 12, 0.85),
                        ("barbell_curl", 3, 8, 0.85)]),
]
# Starting 3-rep max and weekly gain (kg) for each exercise in the demo.
START = {"squat": (77.5, 0.8), "leg_press": (150, 2.0), "leg_curl": (40, 0.5), "calf_raise": (60, 1.0),
         "hanging_leg_raise": (0, 0), "bench_press": (55, 0.4), "overhead_press": (35, 0.2),
         "lateral_raise": (8, 0.05), "triceps_pushdown": (25, 0.3), "pull_up": (0, 0.15),
         "barbell_row": (55, 0.5), "face_pull": (20, 0.25), "barbell_curl": (22.5, 0.1)}


def plate(x, step=2.5):
    return max(0.0, round(x / step) * step)


def demo_store(path, now=None):
    """Build the demo lifter: signed up 16 weeks ago, 3 workouts most weeks, one week off."""
    now = now or datetime.now()
    start = (now - timedelta(weeks=16)).replace(hour=19, minute=0, second=0, microsecond=0)
    store = Store(path)
    store.reset()
    store.set_profile(Profile(name="Demo", age=22, bodyweight=75, region="Mapo-gu", weekly_goal=3,
                              initial_lifts={"bench_press": 55, "squat": 77.5, "overhead_press": 35,
                                             "barbell_curl": 22.5, "pull_up": 0},
                              created_at=start))
    day = start + timedelta(days=1)
    split_index, session_id = 0, 0
    while day < now - timedelta(days=1):
        week = (day - start).days // 7
        if week != 9 and day.weekday() in (0, 2, 4):       # Mon / Wed / Fri, week 9 skipped
            parts, plan = SPLIT[split_index % 3]
            session_id += 1
            session = WorkoutSession(id=session_id, started_at=day, bodyweight=75, parts=parts)
            for ex_id, sets, reps, share in plan:
                base, gain = START[ex_id]
                best = base + gain * week
                if ex_id == "squat":
                    best = min(best, 90)                      # stuck just under the Gold test (92.5)
                weight = plate(best * share) if EXERCISES[ex_id]["load"] == "weight" else plate(best, 2.5)
                entries = [SetEntry(weight, reps, True) for _ in range(sets)]
                if ex_id in ("squat", "bench_press") and week % 2 == 1:
                    entries.insert(0, SetEntry(plate(best), 3, True))   # heavy triple every other week
                session.exercises.append(ExerciseEntry(ex_id, entries))
            session.finished_at = day + timedelta(minutes=70)
            store.sessions.append(session)
            split_index += 1
        day += timedelta(days=1)
    store.routines = [Routine("Leg day", [e for e, *_ in SPLIT[0][1]]),
                      Routine("Push day", [e for e, *_ in SPLIT[1][1]]),
                      Routine("Pull day", [e for e, *_ in SPLIT[2][1]])]
    store.save()
    return store


def sample_users(now=None, seed=7):
    """Other lifters for the leaderboard. Fixed seed, so everyone gets the same list."""
    now = now or datetime.now()
    rng = random.Random(seed)
    users = []
    for i, name in enumerate(NAMES):
        weeks_ago = rng.choice([2, 6, 10, 20, 40, 60, 90])
        overall = max(4.0, min(97.0, rng.gauss(40 + weeks_ago * 0.25, 13)))
        last_days = rng.choice([0, 1, 2, 3, 5, 8]) if i % 11 else 120     # a few dormant accounts
        users.append({"name": name, "region": REGIONS[i % len(REGIONS)],
                      "overall": round(overall, 1),
                      "consistency": round(min(100.0, max(0.0, rng.gauss(62, 22))), 1),
                      "first_workout": (now - timedelta(weeks=weeks_ago)).date().isoformat(),
                      "last_workout": (now - timedelta(days=last_days)).date().isoformat()})
    return users


def main():
    parser = argparse.ArgumentParser(description="Create GoUp demo data.")
    parser.add_argument("--force", action="store_true", help="replace data/goup_data.json if it exists")
    args = parser.parse_args()
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, "sample_users.json"), "w", encoding="utf-8") as f:
        json.dump(sample_users(), f, indent=2)
    print("Wrote data/sample_users.json")
    path = os.path.join(DATA_DIR, "goup_data.json")
    if os.path.exists(path) and not args.force:
        print("data/goup_data.json already exists (use --force to replace it with the demo lifter)")
        return
    store = demo_store(path)
    print(f"Wrote data/goup_data.json with {len(store.sessions)} demo workouts")


if __name__ == "__main__":
    main()
