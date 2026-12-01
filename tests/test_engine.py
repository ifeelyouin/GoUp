"""Tests for the stat engine (Member A)."""

from datetime import datetime, timedelta

import pytest

from goup import engine
from goup.data import GROUPS
from goup.models import ExerciseEntry, Profile, SetEntry, WorkoutSession

START = datetime(2026, 9, 7, 19, 0)   # a Monday


def profile(**lifts):
    lifts = lifts or {"bench_press": 60, "squat": 85, "overhead_press": 37.5, "barbell_curl": 22.5,
                      "pull_up": 0}
    return Profile("Tester", 22, 75, "Mapo-gu", 3, lifts, START)


def session(i, when, *exercises):
    s = WorkoutSession(i, when, 75, [])
    for ex_id, sets in exercises:
        s.exercises.append(ExerciseEntry(ex_id, [SetEntry(w, r, True) for w, r in sets]))
    s.finished_at = when + timedelta(hours=1)
    return s


# --- tier table -------------------------------------------------------------

@pytest.mark.parametrize("ratio, stat", [(0.45, 10), (0.70, 30), (0.80, 40), (0.90, 50), (1.15, 70),
                                         (1.35, 85), (1.60, 95), (3.0, 99)])
def test_ratio_to_stat(ratio, stat):
    assert engine.ratio_to_stat(ratio) == pytest.approx(stat)


@pytest.mark.parametrize("stat, label", [(0, "Iron III"), (9.9, "Iron I"), (36.0, "Silver III"), (37.4, "Silver II"),
                                         (49.9, "Silver I"), (50, "Gold III"), (99, "Master I")])
def test_tier_label(stat, label):
    assert engine.tier_label(stat) == label


def test_promotion_test_weights_for_75kg():
    # Bench for Silver .. Master and squat for Gold, rounded up to 2.5 kg.
    bench = [engine.test_requirement("chest", 75, t)["weight"] for t in range(2, 7)]
    assert bench == [52.5, 67.5, 87.5, 102.5, 120]
    assert engine.test_requirement("legs", 75, 3)["weight"] == 92.5
    assert engine.test_requirement("core", 75, 3) is None


def test_pull_up_test_is_added_weight():
    need = engine.test_requirement("back", 75, 3)       # Gold: 0.9 x 75 x 1.2 = 81 -> 82.5 total
    assert need["bodyweight_lift"] and need["weight"] == 7.5


# --- growth -----------------------------------------------------------------

def test_one_year_of_ideal_training_gives_about_50():
    """10 sets a week, full recovery, full consistency: half the gap in a year (McDonald model)."""
    stat = 0.0
    for _ in range(52 * 10):
        stat += (100 - stat) * engine.GROWTH_RATE * 1.2
    assert 48 < stat < 52


def test_weekly_factor_and_recovery():
    assert engine.weekly_factor(9.5) == 1.0
    assert engine.weekly_factor(10) == 0.3
    assert engine.weekly_factor(20) == 0.0
    assert engine.recovery_factor(0, "quads") == pytest.approx(0.3)
    assert engine.recovery_factor(36, "quads") == pytest.approx(0.65)
    assert engine.recovery_factor(72, "quads") == 1.0
    assert engine.recovery_factor(48, "biceps") == 1.0


def test_signup_assignment_and_core_average():
    state = engine.StatState(profile())
    assert state.group_stat("chest") == pytest.approx(engine.ratio_to_stat(60 / 75))
    rated = [g for g in GROUPS if g != "core"]
    assert state.group_stat("core") == pytest.approx(sum(state.group_stat(g) for g in rated) / 5)


def test_effective_sets_raise_trained_muscles_only():
    p = profile()
    s = session(1, START + timedelta(days=1), ("squat", [(70, 5)] * 3))
    result = engine.replay(p, [s], START + timedelta(days=2))
    report = result.reports[1]
    assert report.effective_sets == 3
    assert report.muscles_after["quads"] > report.muscles_before["quads"]
    assert report.muscles_after["biceps"] == report.muscles_before["biceps"]


def test_light_or_short_sets_do_not_count():
    p = profile()
    s = session(1, START + timedelta(days=1), ("squat", [(40, 10), (80, 4)]))   # 40 < 60% of 85; 4 reps
    assert engine.replay(p, [s]).reports[1].effective_sets == 0


def test_stat_waits_at_the_tier_ceiling_until_the_test_is_passed():
    p = profile(squat=91)                      # legs start just under Gold (49.x)
    sessions = [session(i, START + timedelta(days=3 * i), ("squat", [(80, 8)] * 4))
                for i in range(1, 30)]
    state = engine.replay(p, sessions, START + timedelta(days=91)).state
    assert state.stats["quads"] == pytest.approx(49.9)      # stopped at the Silver ceiling
    assert state.group_tier["legs"] == 2                     # 80 kg never reaches the 92.5 kg test


def test_passing_the_test_promotes_and_lifts_every_muscle():
    p = profile()                             # squat 85 -> Silver
    s = session(1, START + timedelta(days=2), ("squat", [(92.5, 3)]))
    result = engine.replay(p, [s], START + timedelta(days=3))
    assert result.reports[1].promotions == [("legs", "Silver", "Gold")]
    assert all(result.state.stats[m] >= 50 for m in GROUPS["legs"])
    assert result.reports[1].records == [("squat", 92.5, 3)]


def test_suspicious_jump_is_ignored():
    p = profile()
    s = session(1, START + timedelta(days=2), ("squat", [(140, 3)]))
    report = engine.replay(p, [s]).reports[1]
    assert report.flagged == [("squat", 140, 3)] and report.promotions == []


def test_skipped_group_is_rated_by_first_test_lift():
    p = profile(bench_press=60)               # legs skipped at sign-up
    assert not engine.StatState(p).rated["legs"]
    s = session(1, START + timedelta(days=1), ("squat", [(100, 5)]))
    state = engine.replay(p, [s]).state
    assert state.rated["legs"] and state.group_tier["legs"] == 3     # ~110 kg 3RM at 75 kg = Gold


def test_decay_after_two_weeks_with_floor():
    p = profile()
    s = session(1, START + timedelta(days=1), ("squat", [(70, 5)] * 3))
    fresh = engine.replay(p, [s], START + timedelta(days=10)).state.stats["quads"]
    later = engine.replay(p, [s], START + timedelta(days=1 + 14 + 70)).state.stats["quads"]
    assert later < fresh
    assert later >= 30                        # never below the start of Silver


def test_consistency_weights_recent_weeks():
    times = [START + timedelta(weeks=w, days=d) for w in range(12) for d in (0, 2, 4)]
    now = START + timedelta(weeks=12)        # Monday of week 13, nothing done yet
    assert engine.consistency(times, 3, now) == pytest.approx(100)
    assert engine.consistency(times[:-3], 3, now) == pytest.approx((78 - 12) / 78 * 100)


def test_overall_is_capped_two_tiers_above_weakest_group():
    p = profile(bench_press=110, squat=150, overhead_press=70, barbell_curl=45, pull_up=40)
    state = engine.StatState(p)
    for m in GROUPS["arms"]:
        state.stats[m] = 5.0                 # arms at Iron
    assert state.overall() <= engine.tier_start(3) - 0.1
