"""Charts drawn with matplotlib and returned as PNG bytes.

Owner: Member C (screens & charts).

Every chart shows one measure in one colour, with a quiet grid and the
numbers that matter written on the chart, so nothing depends on colour alone.
"""

import io
from datetime import timedelta

import matplotlib

matplotlib.use("Agg")  # draw to files, no window needed
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from .data import GROUP_LABELS, GROUPS  # noqa: E402
from .engine import WEEKLY_FULL_SETS, week_start  # noqa: E402

BLUE = "#0066FF"
BLUE_LIGHT = "#CCE0FF"
INK = "#171719"
MUTED = "#70737C"
GRID = "#E1E2E4"


def _figure(width=6.4, height=3.0):
    fig, ax = plt.subplots(figsize=(width, height), dpi=110)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _png(fig):
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def stat_history_chart(history, group=None):
    """Line chart of the overall stat (or one group's stat) after every workout."""
    points = []
    for when, snap in history:
        value = snap["overall"] if group is None else snap["groups"].get(group)
        if value is not None:
            points.append((when, value))
    fig, ax = _figure()
    if len(points) < 2:
        ax.text(0.5, 0.5, "Log a few workouts to see your trend", ha="center", va="center",
                color=MUTED, transform=ax.transAxes)
        ax.set_yticks([])
        ax.set_xticks([])
        return _png(fig)
    xs, ys = zip(*points)
    ax.plot(xs, ys, color=BLUE, linewidth=2, solid_capstyle="round")
    ax.fill_between(xs, ys, min(ys) - 1, color=BLUE_LIGHT, alpha=0.5, linewidth=0)
    ax.scatter([xs[-1]], [ys[-1]], color=BLUE, s=36, zorder=3)
    ax.annotate(f"{ys[-1]:.1f}", (xs[-1], ys[-1]), textcoords="offset points", xytext=(-6, 8),
                ha="right", color=INK, fontsize=10, fontweight="bold")
    ax.set_ylim(min(ys) - 1, max(ys) + 1.5)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=6))
    title = "Overall stat" if group is None else f"{GROUP_LABELS[group]} stat"
    ax.set_title(title, loc="left", color=INK, fontsize=11, fontweight="bold")
    return _png(fig)


def weekly_sets_chart(reports, sessions, now, weeks=12):
    """Bar chart: effective sets per week for the last `weeks` weeks."""
    starts = [week_start(now) - timedelta(weeks=k) for k in range(weeks - 1, -1, -1)]
    counts = {s: 0 for s in starts}
    for session in sessions:
        ws = week_start(session.started_at)
        if ws in counts and session.id in reports:
            counts[ws] += reports[session.id].effective_sets
    fig, ax = _figure(height=2.6)
    values = [counts[s] for s in starts]
    colors = [BLUE] * (weeks - 1) + [BLUE_LIGHT]       # the week in progress is lighter
    ax.bar(range(weeks), values, color=colors, width=0.7, edgecolor="white", linewidth=1)
    ax.set_xticks(range(weeks))
    ax.set_xticklabels([s.strftime("%m/%d") for s in starts], rotation=0, fontsize=8)
    for i, v in enumerate(values):
        if v:
            ax.text(i, v + 0.5, str(v), ha="center", va="bottom", fontsize=8, color=MUTED)
    ax.set_title("Effective sets per week (last bar = this week)", loc="left", color=INK,
                 fontsize=11, fontweight="bold")
    return _png(fig)


def group_sets_chart(state, now):
    """Horizontal bars: sets per group in the last 7 days, with the 10-set line."""
    labels, values = [], []
    for group, muscles in GROUPS.items():
        # A group's weekly volume is its busiest muscle's count.
        values.append(max(state.sets_last_7_days(m, now) for m in muscles))
        labels.append(GROUP_LABELS[group])
    fig, ax = _figure(height=2.6)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    y = range(len(labels))[::-1]
    ax.barh(list(y), values, color=BLUE, height=0.6, edgecolor="white", linewidth=1)
    ax.axvline(WEEKLY_FULL_SETS, color=INK, linewidth=1, linestyle=(0, (3, 3)))
    ax.text(WEEKLY_FULL_SETS, len(labels) - 0.4, " 10 sets: full growth", color=INK, fontsize=8,
            va="bottom")
    for yi, v in zip(y, values):
        ax.text(v + 0.2, yi, f"{v:g}", va="center", fontsize=8, color=MUTED)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels, color=INK)
    ax.set_xlim(0, max(WEEKLY_FULL_SETS + 4, max(values) + 3))
    ax.set_title("Weekly sets (busiest muscle per group, last 7 days)", loc="left", color=INK, fontsize=11,
                 fontweight="bold")
    return _png(fig)
