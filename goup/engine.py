"""The stat engine: turns workout records into muscle stats, tiers and promotions.

Owner: Member A (stat engine).

Design in one paragraph
-----------------------
Only the 18 muscle stats (0-100) are stored. A group's stat is the average of
its muscles and the overall stat is the average of the groups. Every effective
set raises the muscles it trains by a small amount that shrinks as the stat
approaches 100, so growth is fast for beginners and slow for veterans (about
half the remaining gap per year with ideal training, matching published
estimates of real muscle gain). A group cannot pass the top of its tier until
the user lifts the promotion-test weight for 3 reps.

The whole history is *replayed* from the sign-up numbers every time, so stats
are always consistent with the records (editing or deleting a workout just
means replaying again).
"""

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .data import (ALL_MUSCLES, EXERCISES, GROUPS, MUSCLE_GROUP, SPEED_FACTOR, TEST_LIFTS,
                   TIERS, TOP_RATIO, DIVISIONS, recovery_hours)

# --- tuning constants (all starting values, adjust after testing) -----------
GROWTH_RATE = 0.0011          # share of the remaining gap gained per ideal set
WEEKLY_FULL_SETS = 10         # sets per muscle per 7 days that count fully
WEEKLY_HALF_SETS = 20         # after this, extra sets count for nothing
WEEKLY_REDUCED = 0.3          # value of sets 11-20
RECOVERY_START = 0.3          # growth multiplier right after training a muscle
EFFECTIVE_MIN_REPS = 5        # an effective set needs at least this many reps...
EFFECTIVE_MIN_LOAD = 0.6      # ...with at least 60% of the 3-rep-max
GRACE_DAYS = 14               # no decay for two weeks off
DECAY_PER_WEEK = 0.02         # then 2% a week
PEAK_FLOOR = 0.8              # never below 80% of the best stat ever reached
DORMANT_DAYS = 90             # no records for 3 months = dormant
JUMP_LIMIT = 1.3              # a set 30% above the best estimated max is flagged
CONSISTENCY_WEEKS = 12
LEADERBOARD_MIN_DAYS = 28


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------

def round_up(value, step=2.5):
    """Round up to the next plate step (2.5 kg)."""
    return math.ceil(value / step - 1e-9) * step


def ratio_to_stat(ratio):
    """Map a bench-equivalent 3RM/bodyweight ratio to a stat with the tier table."""
    if ratio <= 0:
        return 0.0
    points = [(r, s) for _, s, r in TIERS] + [(TOP_RATIO, 100)]
    for (r0, s0), (r1, s1) in zip(points, points[1:]):
        if ratio < r1:
            return s0 + (ratio - r0) / (r1 - r0) * (s1 - s0)
    return 99.0  # sign-up assignment never gives 100


def tier_index(stat):
    index = 0
    for i, (_, start, _) in enumerate(TIERS):
        if stat >= start:
            index = i
    return index


def tier_start(index):
    return TIERS[index][1]


def tier_ceiling(index):
    """Highest stat allowed before the promotion test (e.g. 49.9 for Silver)."""
    return 100.0 if index >= len(TIERS) - 1 else TIERS[index + 1][1] - 0.1


def tier_label(stat):
    """'Silver II' style label. The three divisions split the tier evenly."""
    index = tier_index(stat)
    start = tier_start(index)
    end = 100 if index == len(TIERS) - 1 else TIERS[index + 1][1]
    division = min(2, int((stat - start) / ((end - start) / 3)))
    return f"{TIERS[index][0]} {DIVISIONS[division]}"


def estimated_1rm(weight, reps):
    """Epley formula. A 3-rep set gives weight x 1.1."""
    return weight * (1 + reps / 30) if reps > 1 else weight


def as_3rm(weight, reps):
    """Convert any set to the weight you could lift for 3 reps."""
    return estimated_1rm(weight, reps) / 1.1


def age_factor(age):
    if age >= 60:
        return 0.90
    if age >= 40:
        return 0.95
    return 1.0


def recovery_factor(hours_since, muscle):
    """0.3 right after training, rising in a straight line to 1.0 when recovered."""
    if hours_since is None:
        return 1.0
    full = recovery_hours(muscle)
    if hours_since >= full:
        return 1.0
    return min(1.0, RECOVERY_START + (1 - RECOVERY_START) * hours_since / full)


def weekly_factor(sets_this_week):
    if sets_this_week < WEEKLY_FULL_SETS:
        return 1.0
    if sets_this_week < WEEKLY_HALF_SETS:
        return WEEKLY_REDUCED
    return 0.0


def test_requirement(group, bodyweight, target_tier):
    """Weight needed (3 reps) to be promoted into target_tier, or None for groups without a test."""
    if group not in TEST_LIFTS or target_tier >= len(TIERS):
        return None
    exercise_id, multiplier = TEST_LIFTS[group]
    total = round_up(TIERS[target_tier][2] * bodyweight * multiplier)
    bodyweight_lift = EXERCISES[exercise_id]["load"] == "bodyweight"
    added = max(0.0, round_up(total - bodyweight)) if bodyweight_lift else total
    return {"exercise_id": exercise_id, "exercise": EXERCISES[exercise_id]["name"],
            "weight": added, "bodyweight_lift": bodyweight_lift, "reps": 3,
            "tier": TIERS[target_tier][0]}


def stat_from_lift(group, weight, bodyweight):
    """Initial stat of a group from the 3-rep max of its test lift."""
    exercise_id, multiplier = TEST_LIFTS[group]
    load = weight + bodyweight if EXERCISES[exercise_id]["load"] == "bodyweight" else weight
    return ratio_to_stat(load / bodyweight / multiplier)


def week_start(moment):
    day = moment.date() - timedelta(days=moment.weekday())
    return datetime(day.year, day.month, day.day)


def consistency(workout_times, weekly_goal, now):
    """Weighted share of the last 12 weeks in which the weekly goal was met (0-100).

    Recent weeks weigh more (12 for the latest down to 1). The week in progress
    only joins the window once its goal is met, so the score never dips just
    because it is Monday.
    """
    counts = {}
    for t in workout_times:
        if t <= now:
            counts[week_start(t)] = counts.get(week_start(t), 0) + 1
    this_week = week_start(now)
    first = 0 if counts.get(this_week, 0) >= weekly_goal else 1
    weeks = [this_week - timedelta(weeks=first + k) for k in range(CONSISTENCY_WEEKS)]
    total = sum(CONSISTENCY_WEEKS - k for k, w in enumerate(weeks) if counts.get(w, 0) >= weekly_goal)
    return total / 78 * 100


# ---------------------------------------------------------------------------
# Replay
# ---------------------------------------------------------------------------

@dataclass
class SessionReport:
    """What one finished workout changed. Shown on the result screen."""
    session_id: int
    muscles_before: dict = field(default_factory=dict)
    muscles_after: dict = field(default_factory=dict)
    groups_before: dict = field(default_factory=dict)
    groups_after: dict = field(default_factory=dict)
    overall_before: float = 0.0
    overall_after: float = 0.0
    promotions: list = field(default_factory=list)       # (group, old tier name, new tier name)
    records: list = field(default_factory=list)          # (exercise_id, weight, reps)
    flagged: list = field(default_factory=list)          # (exercise_id, weight, reps)
    effective_sets: int = 0
    consistency: float = 0.0


class StatState:
    """All derived numbers for one user at one moment."""

    def __init__(self, profile):
        self.profile = profile
        self.stats = {m: 0.0 for m in ALL_MUSCLES}
        self.peak = {m: 0.0 for m in ALL_MUSCLES}
        self.base = {m: 0.0 for m in ALL_MUSCLES}        # stat when last trained (decay starts here)
        self.last_trained = {m: None for m in ALL_MUSCLES}
        self.group_tier = {g: 0 for g in GROUPS}
        self.rated = {g: False for g in GROUPS}
        self.best3 = {}          # exercise_id -> (weight, reps, time) heaviest load lifted 3+ reps
        self.best_e1rm = {}      # exercise_id -> estimated 1RM of total load
        self.weekly_log = []     # (time, muscle, amount)
        self.workout_times = []
        self._assign_from_signup()

    # -- sign-up -------------------------------------------------------------
    def _set_group(self, group, stat):
        for m in GROUPS[group]:
            self.stats[m] = self.peak[m] = self.base[m] = stat
        self.group_tier[group] = tier_index(stat)
        self.rated[group] = True

    def _assign_from_signup(self):
        p = self.profile
        for group, (exercise_id, _) in TEST_LIFTS.items():
            if exercise_id in p.initial_lifts:
                weight = p.initial_lifts[exercise_id]
                self._set_group(group, stat_from_lift(group, weight, p.bodyweight))
                self.best3[exercise_id] = (weight, 3, p.created_at)
                load = weight + (p.bodyweight if EXERCISES[exercise_id]["load"] == "bodyweight" else 0)
                self.best_e1rm[exercise_id] = estimated_1rm(load, 3)
        # Core has no test lift yet: it starts at the average of the rated groups.
        if self.rated_groups():
            self._set_group("core", self.average_of_rated())

    def rated_groups(self):
        return [g for g in GROUPS if self.rated[g]]

    def average_of_rated(self):
        groups = self.rated_groups()
        return sum(self.group_stat(g) for g in groups) / len(groups) if groups else 0.0

    # -- read-only views -----------------------------------------------------
    def group_stat(self, group):
        muscles = GROUPS[group]
        return sum(self.stats[m] for m in muscles) / len(muscles)

    def overall(self):
        groups = self.rated_groups()
        if not groups:
            return 0.0
        value = sum(self.group_stat(g) for g in groups) / len(groups)
        # The overall tier may be at most two tiers above the weakest group.
        weakest = min(tier_index(self.group_stat(g)) for g in groups)
        if weakest + 3 < len(TIERS):
            value = min(value, tier_start(weakest + 3) - 0.1)
        return value

    def cap(self, group):
        if group not in TEST_LIFTS:
            return 100.0
        return tier_ceiling(self.group_tier[group])

    def is_waiting(self, group):
        """True when every muscle of the group is stuck at the tier ceiling."""
        return group in TEST_LIFTS and all(self.stats[m] >= self.cap(group) - 1e-9 for m in GROUPS[group])

    def recovery(self, muscle, now):
        last = self.last_trained[muscle]
        hours = None if last is None else (now - last).total_seconds() / 3600
        return recovery_factor(hours, muscle)

    def group_recovery(self, group, now):
        return min(self.recovery(m, now) for m in GROUPS[group])

    def snapshot(self):
        return {"overall": self.overall(),
                "groups": {g: self.group_stat(g) for g in GROUPS if self.rated[g]}}

    # -- time passing --------------------------------------------------------
    def apply_decay(self, now):
        for m in ALL_MUSCLES:
            last = self.last_trained[m]
            if last is None:
                continue
            idle_days = (now - last).total_seconds() / 86400
            if idle_days <= GRACE_DAYS:
                continue
            weeks = (idle_days - GRACE_DAYS) / 7
            group = MUSCLE_GROUP[m]
            floor = max(PEAK_FLOOR * self.peak[m], tier_start(self.group_tier[group]))
            decayed = max(floor, self.base[m] * (1 - DECAY_PER_WEEK) ** weeks)
            self.stats[m] = min(self.stats[m], decayed)

    def sets_last_7_days(self, muscle, now):
        since = now - timedelta(days=7)
        return sum(a for t, m, a in self.weekly_log if m == muscle and since < t <= now)

    # -- one workout ---------------------------------------------------------
    def apply_session(self, session):
        now = session.started_at
        p = self.profile
        bw = session.bodyweight or p.bodyweight
        self.apply_decay(now)
        report = SessionReport(session.id)
        report.consistency = consistency(self.workout_times, p.weekly_goal, now)
        bonus = report.consistency / 500
        recovery = {m: self.recovery(m, now) for m in ALL_MUSCLES}
        report.muscles_before = dict(self.stats)
        report.groups_before = {g: self.group_stat(g) for g in GROUPS if self.rated[g]}
        report.overall_before = self.overall()
        self._assign_unrated(session, bw)
        trained = set()

        for entry in session.exercises:
            info = EXERCISES[entry.exercise_id]
            bodyweight_lift = info["load"] == "bodyweight"
            for s in entry.done_sets:
                load = s.weight + (bw if bodyweight_lift else 0)
                e1rm = estimated_1rm(load, s.reps)
                previous = self.best_e1rm.get(entry.exercise_id)
                if previous and e1rm > previous * JUMP_LIMIT:
                    report.flagged.append((entry.exercise_id, s.weight, s.reps))
                    continue
                self._check_promotion(entry.exercise_id, s, bw, report)
                self._check_record(entry.exercise_id, s, e1rm, now, report)
                best = self.best3.get(entry.exercise_id)
                effective = s.reps >= EFFECTIVE_MIN_REPS and (
                    best is None or s.weight >= EFFECTIVE_MIN_LOAD * best[0])
                if not effective:
                    continue
                report.effective_sets += 1
                for muscle, stimulus in info["targets"].items():
                    self._grow(muscle, stimulus, recovery[muscle], bonus, now)
                    self.weekly_log.append((now, muscle, stimulus))
                    trained.add(muscle)

        for m in trained:
            self.last_trained[m] = now
            self.base[m] = self.stats[m]
        self.workout_times.append(now)
        report.muscles_after = dict(self.stats)
        report.groups_after = {g: self.group_stat(g) for g in GROUPS if self.rated[g]}
        report.overall_after = self.overall()
        return report

    def _assign_unrated(self, session, bw):
        """A group skipped at sign-up gets its first stat from this workout."""
        for entry in session.exercises:
            group = EXERCISES[entry.exercise_id]["group"]
            if self.rated[group] or not entry.done_sets:
                continue
            test = TEST_LIFTS.get(group)
            if test and test[0] == entry.exercise_id:
                extra = bw if EXERCISES[test[0]]["load"] == "bodyweight" else 0
                best = max(as_3rm(s.weight + extra, s.reps) for s in entry.done_sets) - extra
                self._set_group(group, stat_from_lift(group, max(0.0, best), bw))
        for entry in session.exercises:
            group = EXERCISES[entry.exercise_id]["group"]
            if not self.rated[group] and entry.done_sets:
                # No test lift logged: start from the average of the other groups (or Bronze).
                self._set_group(group, self.average_of_rated() if self.rated_groups() else tier_start(1))

    def _check_promotion(self, exercise_id, s, bw, report):
        for group, (test_id, _) in TEST_LIFTS.items():
            if test_id != exercise_id:
                continue
            while self.group_tier[group] < len(TIERS) - 1 and s.reps >= 3:
                need = test_requirement(group, bw, self.group_tier[group] + 1)
                if s.weight + 1e-9 < need["weight"]:
                    break
                old = TIERS[self.group_tier[group]][0]
                self.group_tier[group] += 1
                start = tier_start(self.group_tier[group])
                for m in GROUPS[group]:   # early promotion lifts every muscle to the new tier
                    if self.stats[m] < start:
                        self.stats[m] = start
                        self.peak[m] = max(self.peak[m], start)
                report.promotions.append((group, old, TIERS[self.group_tier[group]][0]))

    def _check_record(self, exercise_id, s, e1rm, now, report):
        if s.reps >= 3:
            best = self.best3.get(exercise_id)
            if best is None or s.weight > best[0]:
                if best is not None:
                    report.records.append((exercise_id, s.weight, s.reps))
                self.best3[exercise_id] = (s.weight, s.reps, now)
        self.best_e1rm[exercise_id] = max(self.best_e1rm.get(exercise_id, 0.0), e1rm)

    def _grow(self, muscle, stimulus, recovery, bonus, now):
        group = MUSCLE_GROUP[muscle]
        stat = self.stats[muscle]
        comeback = 2.0 if stat < self.peak[muscle] - 0.05 else 1.0
        factor = (stimulus * SPEED_FACTOR.get(muscle, 1.0) * age_factor(self.profile.age)
                  * recovery * weekly_factor(self.sets_last_7_days(muscle, now))
                  * (1 + bonus) * comeback)
        gained = (100 - stat) * GROWTH_RATE * factor
        self.stats[muscle] = min(stat + gained, self.cap(group))
        self.peak[muscle] = max(self.peak[muscle], self.stats[muscle])


@dataclass
class ReplayResult:
    state: StatState
    reports: dict                 # session id -> SessionReport
    history: list                 # [(time, snapshot)] starting at sign-up
    consistency: float
    dormant: bool


def replay(profile, sessions, now=None):
    """Rebuild every stat from sign-up and the finished workouts, oldest first."""
    now = now or datetime.now()
    state = StatState(profile)
    history = [(profile.created_at, state.snapshot())]
    reports = {}
    finished = sorted((s for s in sessions if not s.is_active), key=lambda s: s.started_at)
    for session in finished:
        reports[session.id] = state.apply_session(session)
        history.append((session.started_at, state.snapshot()))
    state.apply_decay(now)
    last = finished[-1].started_at if finished else profile.created_at
    return ReplayResult(state=state, reports=reports, history=history,
                        consistency=consistency(state.workout_times, profile.weekly_goal, now),
                        dormant=(now - last).days >= DORMANT_DAYS)
