"""Rank the local user alongside the sample lifters from goup.seed."""

import json
from dataclasses import dataclass
from datetime import date

from .engine import DORMANT_DAYS, LEADERBOARD_MIN_DAYS, tier_label

METRICS = {"overall": "Overall stat", "consistency": "Consistency"}
SCOPES = {"region": "My district", "all": "Everyone", "tier": "Same tier"}


@dataclass
class Lifter:
    name: str
    region: str
    overall: float
    consistency: float
    first_workout: date
    last_workout: date
    is_me: bool = False

    @property
    def tier(self):
        return tier_label(self.overall)

    def eligible(self, today):
        return ((today - self.first_workout).days >= LEADERBOARD_MIN_DAYS
                and (today - self.last_workout).days < DORMANT_DAYS)


def load_sample_users(path):
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        return [Lifter(u["name"], u["region"], float(u["overall"]), float(u["consistency"]),
                       date.fromisoformat(u["first_workout"]), date.fromisoformat(u["last_workout"]))
                for u in raw]
    except (OSError, json.JSONDecodeError, KeyError, ValueError):
        return []


def build_board(lifters, me, scope="region", metric="overall", today=None):
    """Return (rows, my_row). Unranked users get None for my_row."""
    today = today or date.today()
    pool = [l for l in lifters if l.eligible(today)]
    if me is not None and me.eligible(today):
        pool.append(me)
    if scope == "region" and me is not None:
        pool = [l for l in pool if l.region == me.region]
    elif scope == "tier" and me is not None:
        tier_name = me.tier.split()[0]
        pool = [l for l in pool if l.tier.split()[0] == tier_name]
    pool.sort(key=lambda l: (getattr(l, metric), l.overall), reverse=True)
    rows = [{"rank": i, "name": l.name, "region": l.region, "tier": l.tier,
             "value": getattr(l, metric), "is_me": l.is_me}
            for i, l in enumerate(pool, start=1)]
    mine = next((r for r in rows if r["is_me"]), None)
    return rows, mine
