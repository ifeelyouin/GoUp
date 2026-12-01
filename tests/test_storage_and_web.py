"""Tests for storage (Member B) and the web screens (Member C)."""

import json
import re
from datetime import datetime

import pytest

from goup.models import Profile, Routine, ValidationError, parse_number
from goup.seed import sample_users
from goup.storage import Store
from goup.web import create_app

NOW = datetime(2026, 12, 7, 18, 0)


def make_profile():
    return Profile("Tester", 22, 75, "Mapo-gu", 3, {"bench_press": 60, "squat": 85}, NOW)


# --- storage ----------------------------------------------------------------

def test_store_round_trip(tmp_path):
    path = tmp_path / "data.json"
    store = Store(str(path))
    store.set_profile(make_profile())
    session = store.start_session(["legs"], ["squat"], now=NOW)
    session.exercises[0].sets[:] = []
    store.add_routine(Routine("Legs", ["squat", "leg_curl"]))
    again = Store(str(path))
    assert again.profile.name == "Tester"
    assert again.active_session().id == session.id
    assert again.routines[0].parts == ["legs"]


def test_broken_file_is_moved_aside(tmp_path):
    path = tmp_path / "data.json"
    path.write_text("{ not json")
    store = Store(str(path))
    assert store.profile is None and store.warning
    assert list(tmp_path.glob("data.json.broken-*"))


def test_validation_errors():
    with pytest.raises(ValidationError):
        parse_number("abc", "Weight")
    with pytest.raises(ValidationError):
        Profile("", 22, 75, "", 3).validate()
    with pytest.raises(ValidationError):
        Routine("Empty", []).validate()


def test_one_workout_at_a_time(tmp_path):
    store = Store(str(tmp_path / "d.json"))
    store.set_profile(make_profile())
    store.start_session(["legs"], ["squat"], now=NOW)
    with pytest.raises(ValidationError):
        store.start_session(["chest"], ["bench_press"], now=NOW)


# --- web: a whole workout from sign-up to result ---------------------------

@pytest.fixture()
def client(tmp_path):
    samples = tmp_path / "samples.json"
    samples.write_text(json.dumps(sample_users(NOW)))
    app = create_app(str(tmp_path / "data.json"), str(samples), now=NOW)
    app.config["TESTING"] = True
    return app.test_client()


def sign_up(client):
    return client.post("/onboarding", data={"name": "Kyle", "age": "22", "bodyweight": "75",
                                            "region": "Mapo-gu", "weekly_goal": "3",
                                            "bench_press": "60", "squat": "85", "overhead_press": "",
                                            "barbell_curl": "", "pull_up": ""})


def test_new_user_is_sent_to_sign_up(client):
    assert client.get("/").headers["Location"].endswith("/onboarding")


def test_bad_sign_up_shows_error(client):
    r = client.post("/onboarding", data={"name": "", "age": "22", "bodyweight": "75"})
    assert r.status_code == 400 and b"nickname" in r.data


def test_full_workout_flow(client):
    assert sign_up(client).status_code == 302
    assert b"Silver" in client.get("/welcome").data
    r = client.post("/workout/start", data={"parts": ["legs", "core"]})
    assert "parts=legs,core" in r.headers["Location"]
    # Core without an exercise is refused.
    r = client.post("/workout/plan", data={"parts": "legs,core", "exercises": ["squat"]})
    assert b"Pick at least one exercise for: Core" in r.data
    r = client.post("/workout/plan", data={"parts": "legs,core", "exercises": ["squat", "crunch"],
                                           "routine": "Leg day"})
    workout_url = r.headers["Location"]
    sid = int(re.search(r"/workout/(\d+)", workout_url).group(1))
    assert b"Leg day" in client.get("/routines").data
    page = client.get(workout_url).data
    assert b"Gold promotion test" in page and b"92.5" in page
    # Check a set at the test weight: promotion; rest timer is requested.
    r = client.post(f"/workout/{sid}/set", data={"ex": 0, "set": 0, "weight": "92.5", "reps": "3", "op": "done"})
    assert "rest=120" in r.headers["Location"]
    client.post(f"/workout/{sid}/add-set", data={"ex": 0})
    client.post(f"/workout/{sid}/set", data={"ex": 0, "set": 1, "weight": "70", "reps": "8", "op": "done"})
    client.post(f"/workout/{sid}/finish-exercise", data={"ex": 0})
    client.post(f"/workout/{sid}/move", data={"ex": 1, "dir": "up"})
    client.post(f"/workout/{sid}/set", data={"ex": 0, "set": 0, "weight": "0", "reps": "15", "op": "done"})
    r = client.post(f"/workout/{sid}/finish")
    result = client.get(r.headers["Location"]).data
    assert b"Legs: Silver" in result and b"Gold" in result and b"Record" in result


def test_bad_set_input_is_rejected(client):
    sign_up(client)
    r = client.post("/workout/plan", data={"parts": "legs", "exercises": ["squat"]})
    sid = int(re.search(r"/workout/(\d+)", r.headers["Location"]).group(1))
    r = client.post(f"/workout/{sid}/set", data={"ex": 0, "set": 0, "weight": "-5", "reps": "5", "op": "done"},
                    follow_redirects=True)
    assert b"Weight must be between" in r.data
    r = client.post(f"/workout/{sid}/finish", follow_redirects=True)
    assert b"Check at least one set" in r.data


@pytest.mark.parametrize("url", ["/", "/stats", "/stats?group=legs", "/leaderboard",
                                 "/leaderboard?scope=all&metric=consistency", "/routines", "/settings",
                                 "/chart/history.png", "/chart/weekly.png", "/chart/groups.png",
                                 "/export.csv", "/workout/start"])
def test_every_screen_opens(client, url):
    sign_up(client)
    assert client.get(url).status_code == 200
