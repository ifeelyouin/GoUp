"""Saving and loading the user's data as a JSON file, plus CSV export.

Owner: Member B (records & storage).

The whole app state lives in one JSON file. Writes go to a temporary file
first and then replace the real one, so a crash never leaves half a file.
A corrupted file is moved aside (not deleted) and the app starts fresh.
"""

import csv
import io
import json
import os
import shutil
from datetime import datetime

from .data import EXERCISES
from .models import Profile, Routine, ValidationError, WorkoutSession


class StorageError(Exception):
    """The data file could not be read or written."""


class Store:
    def __init__(self, path):
        self.path = path
        self.profile = None
        self.sessions = []
        self.routines = []
        self.warning = None          # message shown once if the file had to be reset
        self.load()

    # -- file handling -------------------------------------------------------
    def load(self):
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self.profile = Profile.from_dict(raw["profile"]) if raw.get("profile") else None
            self.sessions = [WorkoutSession.from_dict(s) for s in raw.get("sessions", [])]
            self.routines = [Routine.from_dict(r) for r in raw.get("routines", [])]
        except (json.JSONDecodeError, KeyError, TypeError, ValueError, ValidationError) as exc:
            backup = f"{self.path}.broken-{datetime.now():%Y%m%d%H%M%S}"
            shutil.move(self.path, backup)
            self.profile, self.sessions, self.routines = None, [], []
            self.warning = f"Your data file was damaged ({type(exc).__name__}). It was moved to {backup}."
        except OSError as exc:
            raise StorageError(f"Cannot read {self.path}: {exc}") from exc

    def save(self):
        data = {"version": 1,
                "profile": self.profile.to_dict() if self.profile else None,
                "sessions": [s.to_dict() for s in self.sessions],
                "routines": [r.to_dict() for r in self.routines]}
        folder = os.path.dirname(os.path.abspath(self.path))
        tmp = self.path + ".tmp"
        try:
            os.makedirs(folder, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except OSError as exc:
            raise StorageError(f"Cannot save {self.path}: {exc}") from exc

    # -- profile -------------------------------------------------------------
    def set_profile(self, profile):
        self.profile = profile.validate()
        self.save()

    def reset(self):
        self.profile, self.sessions, self.routines = None, [], []
        self.save()

    # -- workouts ------------------------------------------------------------
    def finished_sessions(self):
        return sorted((s for s in self.sessions if not s.is_active), key=lambda s: s.started_at)

    def active_session(self):
        return next((s for s in self.sessions if s.is_active), None)

    def get_session(self, session_id):
        for s in self.sessions:
            if s.id == session_id:
                return s
        raise KeyError(session_id)

    def start_session(self, parts, exercise_ids, now=None):
        if self.active_session():
            raise ValidationError("Finish or cancel the workout in progress first.")
        if not exercise_ids:
            raise ValidationError("Pick at least one exercise.")
        session = WorkoutSession(id=max((s.id for s in self.sessions), default=0) + 1,
                                 started_at=now or datetime.now(),
                                 bodyweight=self.profile.bodyweight, parts=list(parts))
        for ex_id in exercise_ids:
            session.add_exercise(ex_id)
        self.sessions.append(session)
        self.save()
        return session

    def delete_session(self, session_id):
        self.sessions = [s for s in self.sessions if s.id != session_id]
        self.save()

    # -- routines ------------------------------------------------------------
    def add_routine(self, routine):
        routine.validate()
        if any(r.name == routine.name for r in self.routines):
            raise ValidationError(f'A routine called "{routine.name}" already exists.')
        self.routines.append(routine)
        self.save()

    def delete_routine(self, name):
        self.routines = [r for r in self.routines if r.name != name]
        self.save()

    # -- export --------------------------------------------------------------
    def export_csv(self):
        """All finished sets as CSV text (date, exercise, set, weight, reps)."""
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["date", "workout_id", "exercise", "set", "weight_kg", "reps"])
        for s in self.finished_sessions():
            for entry in s.exercises:
                for n, st in enumerate(entry.done_sets, start=1):
                    writer.writerow([s.started_at.date().isoformat(), s.id,
                                     EXERCISES[entry.exercise_id]["name"], n, st.weight, st.reps])
        return out.getvalue()
