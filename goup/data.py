"""Static game data: muscles, exercises and the tier table.

Owner: Member A (stat engine).

Everything here is plain Python data (dicts, tuples, lists) so the rest of the
app can look things up without touching a database.
"""

# ---------------------------------------------------------------------------
# Muscles: 6 groups, 18 muscles
# ---------------------------------------------------------------------------

GROUPS = {
    "chest": ("upper_chest", "mid_chest", "lower_chest"),
    "shoulders": ("front_delt", "side_delt", "rear_delt"),
    "arms": ("biceps", "triceps", "forearms"),
    "back": ("lats", "upper_back", "lower_back"),
    "core": ("abs", "obliques"),
    "legs": ("quads", "hamstrings", "glutes", "calves"),
}

GROUP_LABELS = {
    "chest": "Chest",
    "shoulders": "Shoulders",
    "arms": "Arms",
    "back": "Back",
    "core": "Core",
    "legs": "Legs",
}

MUSCLE_LABELS = {
    "upper_chest": "Upper chest",
    "mid_chest": "Mid chest",
    "lower_chest": "Lower chest",
    "front_delt": "Front delts",
    "side_delt": "Side delts",
    "rear_delt": "Rear delts",
    "biceps": "Biceps",
    "triceps": "Triceps",
    "forearms": "Forearms",
    "lats": "Lats",
    "upper_back": "Upper back",
    "lower_back": "Lower back",
    "abs": "Abs",
    "obliques": "Obliques",
    "quads": "Quads",
    "hamstrings": "Hamstrings",
    "glutes": "Glutes",
    "calves": "Calves",
}

# Which group each muscle belongs to (built once from GROUPS).
MUSCLE_GROUP = {m: g for g, muscles in GROUPS.items() for m in muscles}
ALL_MUSCLES = tuple(MUSCLE_GROUP)

# Small muscles grow a little slower in real life.
SPEED_FACTOR = {"calves": 0.8, "forearms": 0.8}

# Hours until a muscle is fully recovered after training it.
LARGE_MUSCLES = {"upper_chest", "mid_chest", "lower_chest", "lats", "upper_back",
                 "quads", "hamstrings", "glutes"}
RECOVERY_HOURS_LARGE = 72
RECOVERY_HOURS_SMALL = 48


def recovery_hours(muscle):
    return RECOVERY_HOURS_LARGE if muscle in LARGE_MUSCLES else RECOVERY_HOURS_SMALL


# ---------------------------------------------------------------------------
# Tiers: (name, first stat of the tier, bench 3-rep-max / bodyweight ratio)
# ---------------------------------------------------------------------------

TIERS = (
    ("Iron", 0, 0.00),
    ("Bronze", 10, 0.45),
    ("Silver", 30, 0.70),
    ("Gold", 50, 0.90),
    ("Platinum", 70, 1.15),
    ("Diamond", 85, 1.35),
    ("Master", 95, 1.60),
)
# The ratio at which the stat reaches 100 (used only to interpolate inside Master).
TOP_RATIO = 1.85
DIVISIONS = ("III", "II", "I")

# ---------------------------------------------------------------------------
# Exercises
#   targets: muscle -> stimulus (1.0 primary, 0.5 secondary, 0.25 minor)
#   load: "weight" (barbell/dumbbell/machine kg) or "bodyweight" (added kg)
#   rest: default rest timer in seconds
# ---------------------------------------------------------------------------

EXERCISES = {
    # chest
    "bench_press": {"name": "Bench press", "group": "chest", "load": "weight", "rest": 120,
                    "targets": {"mid_chest": 1.0, "upper_chest": 0.5, "lower_chest": 0.5,
                                "triceps": 0.5, "front_delt": 0.5}},
    "incline_bench": {"name": "Incline bench press", "group": "chest", "load": "weight", "rest": 120,
                      "targets": {"upper_chest": 1.0, "mid_chest": 0.5, "front_delt": 0.5,
                                  "triceps": 0.25}},
    "dips": {"name": "Dips", "group": "chest", "load": "bodyweight", "rest": 90,
             "targets": {"lower_chest": 1.0, "triceps": 0.5, "mid_chest": 0.25, "front_delt": 0.25}},
    "cable_fly": {"name": "Cable fly", "group": "chest", "load": "weight", "rest": 60,
                  "targets": {"mid_chest": 1.0, "upper_chest": 0.25, "lower_chest": 0.25}},
    # shoulders
    "overhead_press": {"name": "Overhead press", "group": "shoulders", "load": "weight", "rest": 120,
                       "targets": {"front_delt": 1.0, "side_delt": 0.5, "triceps": 0.5,
                                   "upper_chest": 0.25}},
    "lateral_raise": {"name": "Lateral raise", "group": "shoulders", "load": "weight", "rest": 60,
                      "targets": {"side_delt": 1.0}},
    "face_pull": {"name": "Face pull", "group": "shoulders", "load": "weight", "rest": 60,
                  "targets": {"rear_delt": 1.0, "upper_back": 0.5}},
    # arms
    "barbell_curl": {"name": "Barbell curl", "group": "arms", "load": "weight", "rest": 90,
                     "targets": {"biceps": 1.0, "forearms": 0.5}},
    "hammer_curl": {"name": "Hammer curl", "group": "arms", "load": "weight", "rest": 60,
                    "targets": {"biceps": 1.0, "forearms": 1.0}},
    "triceps_pushdown": {"name": "Triceps pushdown", "group": "arms", "load": "weight", "rest": 60,
                         "targets": {"triceps": 1.0}},
    # back
    "pull_up": {"name": "Pull-up", "group": "back", "load": "bodyweight", "rest": 120,
                "targets": {"lats": 1.0, "biceps": 0.5, "upper_back": 0.5, "rear_delt": 0.25}},
    "lat_pulldown": {"name": "Lat pulldown", "group": "back", "load": "weight", "rest": 90,
                     "targets": {"lats": 1.0, "biceps": 0.5, "upper_back": 0.25}},
    "barbell_row": {"name": "Barbell row", "group": "back", "load": "weight", "rest": 120,
                    "targets": {"upper_back": 1.0, "lats": 0.5, "rear_delt": 0.5, "biceps": 0.25,
                                "lower_back": 0.25}},
    "back_extension": {"name": "Back extension", "group": "back", "load": "bodyweight", "rest": 60,
                       "targets": {"lower_back": 1.0, "glutes": 0.5, "hamstrings": 0.25}},
    # core
    "cable_crunch": {"name": "Cable crunch", "group": "core", "load": "weight", "rest": 60,
                     "targets": {"abs": 1.0, "obliques": 0.5}},
    "hanging_leg_raise": {"name": "Hanging leg raise", "group": "core", "load": "bodyweight", "rest": 60,
                          "targets": {"abs": 1.0, "obliques": 0.5}},
    "crunch": {"name": "Crunch", "group": "core", "load": "bodyweight", "rest": 60,
               "targets": {"abs": 1.0}},
    "russian_twist": {"name": "Russian twist", "group": "core", "load": "weight", "rest": 60,
                      "targets": {"obliques": 1.0, "abs": 0.25}},
    # legs
    "squat": {"name": "Squat", "group": "legs", "load": "weight", "rest": 120,
              "targets": {"quads": 1.0, "glutes": 0.5, "hamstrings": 0.25, "lower_back": 0.25}},
    "leg_press": {"name": "Leg press", "group": "legs", "load": "weight", "rest": 120,
                  "targets": {"quads": 1.0, "glutes": 0.5}},
    "leg_extension": {"name": "Leg extension", "group": "legs", "load": "weight", "rest": 60,
                      "targets": {"quads": 1.0}},
    "leg_curl": {"name": "Leg curl", "group": "legs", "load": "weight", "rest": 60,
                 "targets": {"hamstrings": 1.0}},
    "romanian_deadlift": {"name": "Romanian deadlift", "group": "legs", "load": "weight", "rest": 120,
                          "targets": {"hamstrings": 1.0, "glutes": 0.5, "lower_back": 0.5}},
    "hip_thrust": {"name": "Hip thrust", "group": "legs", "load": "weight", "rest": 90,
                   "targets": {"glutes": 1.0, "hamstrings": 0.5}},
    "lunge": {"name": "Lunge", "group": "legs", "load": "weight", "rest": 90,
              "targets": {"glutes": 1.0, "quads": 0.5}},
    "calf_raise": {"name": "Calf raise", "group": "legs", "load": "weight", "rest": 60,
                   "targets": {"calves": 1.0}},
}

# Promotion test lift for each group and how heavy it is compared with the bench press.
# Core has no test yet (a rep-based table is still undecided), so its stat is not capped.
TEST_LIFTS = {
    "chest": ("bench_press", 1.00),
    "legs": ("squat", 1.35),
    "shoulders": ("overhead_press", 0.65),
    "arms": ("barbell_curl", 0.40),
    "back": ("pull_up", 1.20),  # bodyweight + added weight
}


def exercises_for_group(group):
    """Return [(exercise_id, info), ...] for one muscle group, in catalog order."""
    return [(ex_id, info) for ex_id, info in EXERCISES.items() if info["group"] == group]
