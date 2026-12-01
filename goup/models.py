"""Domain objects: profile, workout sessions, sets and routines.

Owner: Member B (records & storage).

Each class knows how to validate itself and how to turn itself into a plain
dict (for JSON) and back.
"""

from dataclasses import dataclass, field
from datetime import datetime

from .data import EXERCISES, GROUPS


class ValidationError(ValueError):
    """Raised when user input does not make sense (negative weight, unknown exercise...)."""


def _parse_time(value):
    return datetime.fromisoformat(value) if value else None


def _time_str(value):
    return value.isoformat(timespec="seconds") if value else None


def parse_number(text, label, minimum=0.0, maximum=1000.0, integer=False):
    """Convert form text to a number, raising ValidationError with a readable message."""
    try:
        value = int(text) if integer else float(text)
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a number.") from None
    if not minimum <= value <= maximum:
        raise ValidationError(f"{label} must be between {minimum:g} and {maximum:g}.")
    return value


@dataclass
class Profile:
    name: str
    age: int
    bodyweight: float
    region: str
    weekly_goal: int = 3
    # exercise_id -> 3-rep max entered at sign-up (pull_up: added kg). Missing = skipped.
    initial_lifts: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def validate(self):
        if not self.name.strip():
            raise ValidationError("Please enter a nickname.")
        if not 14 <= self.age <= 90:
            raise ValidationError("Age must be between 14 and 90.")
        if not 30 <= self.bodyweight <= 250:
            raise ValidationError("Bodyweight must be between 30 and 250 kg.")
        if not 1 <= self.weekly_goal <= 7:
            raise ValidationError("Weekly goal must be 1 to 7 workouts.")
        for ex_id, kg in self.initial_lifts.items():
            if ex_id not in EXERCISES:
                raise ValidationError(f"Unknown exercise: {ex_id}")
            if kg < 0:
                raise ValidationError("Weights cannot be negative.")
        return self

    def to_dict(self):
        return {"name": self.name, "age": self.age, "bodyweight": self.bodyweight,
                "region": self.region, "weekly_goal": self.weekly_goal,
                "initial_lifts": dict(self.initial_lifts),
                "created_at": _time_str(self.created_at)}

    @classmethod
    def from_dict(cls, d):
        return cls(name=d["name"], age=int(d["age"]), bodyweight=float(d["bodyweight"]),
                   region=d.get("region", ""), weekly_goal=int(d.get("weekly_goal", 3)),
                   initial_lifts={k: float(v) for k, v in d.get("initial_lifts", {}).items()},
                   created_at=_parse_time(d.get("created_at")) or datetime.now())


@dataclass
class SetEntry:
    weight: float
    reps: int
    done: bool = False

    def validate(self):
        if self.weight < 0 or self.weight > 500:
            raise ValidationError("Weight must be between 0 and 500 kg.")
        if self.reps < 0 or self.reps > 100:
            raise ValidationError("Reps must be between 0 and 100.")
        if self.done and self.reps == 0:
            raise ValidationError("Enter the reps before checking a set.")
        return self

    def to_dict(self):
        return {"weight": self.weight, "reps": self.reps, "done": self.done}

    @classmethod
    def from_dict(cls, d):
        return cls(float(d["weight"]), int(d["reps"]), bool(d.get("done", False)))


@dataclass
class ExerciseEntry:
    exercise_id: str
    sets: list = field(default_factory=list)
    finished: bool = False

    def __post_init__(self):
        if self.exercise_id not in EXERCISES:
            raise ValidationError(f"Unknown exercise: {self.exercise_id}")

    @property
    def info(self):
        return EXERCISES[self.exercise_id]

    @property
    def done_sets(self):
        return [s for s in self.sets if s.done]

    def to_dict(self):
        return {"exercise_id": self.exercise_id, "finished": self.finished,
                "sets": [s.to_dict() for s in self.sets]}

    @classmethod
    def from_dict(cls, d):
        return cls(d["exercise_id"], [SetEntry.from_dict(s) for s in d.get("sets", [])],
                   bool(d.get("finished", False)))


@dataclass
class WorkoutSession:
    id: int
    started_at: datetime
    bodyweight: float
    parts: list = field(default_factory=list)
    exercises: list = field(default_factory=list)
    finished_at: datetime = None

    @property
    def is_active(self):
        return self.finished_at is None

    def find(self, exercise_id):
        for entry in self.exercises:
            if entry.exercise_id == exercise_id:
                return entry
        raise ValidationError(f"{exercise_id} is not in this workout.")

    def add_exercise(self, exercise_id, sets=None):
        if any(e.exercise_id == exercise_id for e in self.exercises):
            return
        self.exercises.append(ExerciseEntry(exercise_id, sets or []))

    def move(self, index, step):
        """Move an exercise up (step=-1) or down (step=+1) in the list."""
        target = index + step
        if 0 <= index < len(self.exercises) and 0 <= target < len(self.exercises):
            self.exercises[index], self.exercises[target] = self.exercises[target], self.exercises[index]

    def to_dict(self):
        return {"id": self.id, "started_at": _time_str(self.started_at),
                "finished_at": _time_str(self.finished_at), "bodyweight": self.bodyweight,
                "parts": list(self.parts), "exercises": [e.to_dict() for e in self.exercises]}

    @classmethod
    def from_dict(cls, d):
        return cls(id=int(d["id"]), started_at=_parse_time(d["started_at"]),
                   bodyweight=float(d["bodyweight"]), parts=list(d.get("parts", [])),
                   exercises=[ExerciseEntry.from_dict(e) for e in d.get("exercises", [])],
                   finished_at=_parse_time(d.get("finished_at")))


@dataclass
class Routine:
    name: str
    exercise_ids: list

    def validate(self):
        if not self.name.strip():
            raise ValidationError("Give the routine a name.")
        if not self.exercise_ids:
            raise ValidationError("A routine needs at least one exercise.")
        unknown = [e for e in self.exercise_ids if e not in EXERCISES]
        if unknown:
            raise ValidationError(f"Unknown exercise: {unknown[0]}")
        return self

    @property
    def parts(self):
        """Groups this routine covers, in the usual group order."""
        used = {EXERCISES[e]["group"] for e in self.exercise_ids}
        return [g for g in GROUPS if g in used]

    def to_dict(self):
        return {"name": self.name, "exercise_ids": list(self.exercise_ids)}

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], list(d["exercise_ids"]))
