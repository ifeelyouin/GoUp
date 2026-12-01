"""Flask web app: every screen of GoUp.

Owner: Member C (screens & charts).

Each route reads the JSON store, replays the stat engine and renders a Jinja
template. Forms post back to a route, which validates, saves and redirects
(the Post/Redirect/Get pattern), so refreshing a page never repeats an action.
"""

import os
from datetime import date, datetime

from flask import (Flask, Response, abort, flash, g, redirect, render_template, request,
                   url_for)

from . import charts
from .data import EXERCISES, GROUP_LABELS, GROUPS, MUSCLE_LABELS, TEST_LIFTS, exercises_for_group
from .engine import estimated_1rm, replay, test_requirement, tier_ceiling, tier_label
from .leaderboard import METRICS, SCOPES, Lifter, build_board, load_sample_users
from .models import Profile, Routine, SetEntry, ValidationError, parse_number
from .storage import Store, StorageError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGIONS = ("Mapo-gu", "Seongbuk-gu", "Gangnam-gu", "Gwanak-gu", "Seodaemun-gu", "Songpa-gu")


def create_app(data_path=None, sample_path=None, now=None):
    """Build the app. Tests pass their own file paths and a fixed `now`."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("GOUP_SECRET", "goup-dev-key")
    app.config["DATA_PATH"] = data_path or os.path.join(ROOT, "data", "goup_data.json")
    app.config["SAMPLE_PATH"] = sample_path or os.path.join(ROOT, "data", "sample_users.json")
    app.config["NOW"] = now          # None = real clock
    app.jinja_env.filters["extract"] = lambda key, container: container[key]

    def current_time():
        return app.config["NOW"] or datetime.now()

    # -- per-request helpers -------------------------------------------------
    def store():
        if "store" not in g:
            g.store = Store(app.config["DATA_PATH"])
            if g.store.warning:
                flash(g.store.warning, "error")
        return g.store

    def result():
        if "result" not in g:
            g.result = replay(store().profile, store().sessions, current_time())
        return g.result

    @app.before_request
    def need_profile():
        open_pages = {"onboarding", "static"}
        if request.endpoint not in open_pages and store().profile is None:
            return redirect(url_for("onboarding"))
        return None

    @app.errorhandler(StorageError)
    def storage_failed(exc):
        return render_template("error.html", message=str(exc)), 500

    @app.context_processor
    def helpers():
        return {"GROUP_LABELS": GROUP_LABELS, "EXERCISES": EXERCISES, "MUSCLE_LABELS": MUSCLE_LABELS,
                "tier_label": tier_label, "nav": request.endpoint}

    # -- sign-up -------------------------------------------------------------
    @app.route("/onboarding", methods=["GET", "POST"])
    def onboarding():
        if request.method == "GET":
            return render_template("onboarding.html", regions=REGIONS, form={},
                                   lifts=[(g_, TEST_LIFTS[g_][0]) for g_ in TEST_LIFTS])
        form = request.form
        try:
            lifts = {}
            for group, (ex_id, _) in TEST_LIFTS.items():
                text = form.get(ex_id, "").strip()
                if text:
                    lifts[ex_id] = parse_number(text, EXERCISES[ex_id]["name"], 0, 400)
            profile = Profile(name=form.get("name", "").strip(),
                              age=int(parse_number(form.get("age"), "Age", 14, 90, integer=True)),
                              bodyweight=parse_number(form.get("bodyweight"), "Bodyweight", 30, 250),
                              region=form.get("region", REGIONS[0]),
                              weekly_goal=int(parse_number(form.get("weekly_goal", 3), "Weekly goal", 1, 7,
                                                           integer=True)),
                              initial_lifts=lifts, created_at=current_time())
            store().set_profile(profile)
        except ValidationError as exc:
            flash(str(exc), "error")
            return render_template("onboarding.html", regions=REGIONS, form=form,
                                   lifts=[(g_, TEST_LIFTS[g_][0]) for g_ in TEST_LIFTS]), 400
        return redirect(url_for("welcome"))

    @app.route("/welcome")
    def welcome():
        return render_template("welcome.html", groups=group_cards(), overall=overall_card())

    # -- home ----------------------------------------------------------------
    def group_cards():
        state = result().state
        now = current_time()
        cards = []
        for group, muscles in GROUPS.items():
            stat = state.group_stat(group) if state.rated[group] else None
            need = test_requirement(group, store().profile.bodyweight, state.group_tier[group] + 1)
            best = state.best3.get(need["exercise_id"]) if need else None
            cards.append({
                "id": group, "label": GROUP_LABELS[group], "rated": state.rated[group],
                "stat": stat, "tier": tier_label(stat) if stat is not None else "Unrated",
                "waiting": state.rated[group] and state.is_waiting(group),
                "cap": tier_ceiling(state.group_tier[group]) if group in TEST_LIFTS else None,
                "recovery": state.group_recovery(group, now),
                "test": need, "best": best[0] if best else None,
                "muscles": [(MUSCLE_LABELS[m], state.stats[m]) for m in muscles],
            })
        return cards

    def overall_card():
        state = result().state
        value = state.overall()
        return {"stat": value, "tier": tier_label(value), "consistency": result().consistency,
                "bonus": result().consistency / 5}

    @app.route("/")
    def home():
        now = current_time()
        cards = group_cards()
        this_week = sum(1 for s in store().finished_sessions()
                        if s.started_at.isocalendar()[:2] == now.isocalendar()[:2])
        ready = [c for c in cards if c["recovery"] >= 1.0]
        ready.sort(key=lambda c: (c["stat"] if c["stat"] is not None else -1))
        challenge = next((c for c in cards if c["waiting"] and c["test"]), None)
        if challenge is None:
            close = [c for c in cards if c["test"] and c["best"] is not None]
            close.sort(key=lambda c: c["test"]["weight"] - c["best"])
            challenge = close[0] if close else None
        return render_template("home.html", cards=cards, overall=overall_card(), ready=ready[:2],
                               challenge=challenge, this_week=this_week,
                               goal=store().profile.weekly_goal, active=store().active_session())

    # -- starting a workout --------------------------------------------------
    @app.route("/workout/start", methods=["GET", "POST"])
    def workout_start():
        active = store().active_session()
        if active:
            return redirect(url_for("workout", session_id=active.id))
        if request.method == "POST":
            parts = [p for p in request.form.getlist("parts") if p in GROUPS]
            if not parts:
                flash("Pick at least one body part.", "error")
                return redirect(url_for("workout_start"))
            return redirect(url_for("workout_plan", parts=",".join(parts)))
        now = current_time()
        state = result().state
        parts = [{"id": g_, "label": GROUP_LABELS[g_], "recovery": state.group_recovery(g_, now)}
                 for g_ in GROUPS]
        return render_template("start.html", parts=parts, routines=store().routines)

    @app.route("/workout/plan", methods=["GET", "POST"])
    def workout_plan():
        parts = [p for p in request.values.get("parts", "").split(",") if p in GROUPS]
        if not parts:
            return redirect(url_for("workout_start"))
        if request.method == "POST":
            chosen = [e for e in request.form.getlist("exercises") if e in EXERCISES]
            chosen.sort(key=lambda e: EXERCISES[e]["group"] == "core")   # core work goes last
            missing = [GROUP_LABELS[p] for p in parts
                       if not any(EXERCISES[e]["group"] == p for e in chosen)]
            if missing:
                flash(f"Pick at least one exercise for: {', '.join(missing)}.", "error")
                return render_template("plan.html", parts=plan_parts(parts, chosen),
                                       parts_csv=",".join(parts), routine_name=request.form.get("routine", ""))
            name = request.form.get("routine", "").strip()
            try:
                if name:
                    store().add_routine(Routine(name, chosen))
                session = begin(parts, chosen)
            except ValidationError as exc:
                flash(str(exc), "error")
                return render_template("plan.html", parts=plan_parts(parts, chosen),
                                       parts_csv=",".join(parts), routine_name=name)
            return redirect(url_for("workout", session_id=session.id))
        return render_template("plan.html", parts=plan_parts(parts, []), parts_csv=",".join(parts),
                               routine_name="")

    def plan_parts(parts, chosen):
        state = result().state
        out = []
        for p in parts:
            items = []
            for ex_id, info in exercises_for_group(p):
                best = state.best3.get(ex_id)
                items.append({"id": ex_id, "name": info["name"], "checked": ex_id in chosen,
                              "targets": ", ".join(MUSCLE_LABELS[m] for m, c in info["targets"].items()
                                                   if c >= 1.0),
                              "test": TEST_LIFTS.get(p, ("",))[0] == ex_id,
                              "best": best[0] if best else None, "bodyweight": info["load"] == "bodyweight"})
            out.append({"id": p, "label": GROUP_LABELS[p], "items": items})
        return out

    @app.post("/workout/routine")
    def workout_from_routine():
        name = request.form.get("name", "")
        routine = next((r for r in store().routines if r.name == name), None)
        if routine is None:
            abort(404)
        try:
            session = begin(routine.parts, routine.exercise_ids)
        except ValidationError as exc:
            flash(str(exc), "error")
            return redirect(url_for("workout_start"))
        return redirect(url_for("workout", session_id=session.id))

    def begin(parts, exercise_ids):
        session = store().start_session(parts, exercise_ids, now=current_time())
        for entry in session.exercises:
            entry.sets = suggest_sets(entry.exercise_id)
        store().save()
        return session

    def suggest_sets(exercise_id):
        """Pre-fill sets from the last time this exercise was done, or from the best lift."""
        for s in reversed(store().finished_sessions()):
            for entry in s.exercises:
                if entry.exercise_id == exercise_id and entry.done_sets:
                    return [SetEntry(x.weight, x.reps) for x in entry.done_sets]
        best = result().state.best3.get(exercise_id)
        if best:
            weight = max(0.0, round(best[0] * 0.8 / 2.5) * 2.5)
            return [SetEntry(weight, 8) for _ in range(3)]
        return [SetEntry(0.0, 10) for _ in range(3)]

    def previous_sets(exercise_id, before_id):
        for s in reversed(store().finished_sessions()):
            if s.id == before_id:
                continue
            for entry in s.exercises:
                if entry.exercise_id == exercise_id and entry.done_sets:
                    return entry.done_sets
        return []

    # -- the workout in progress ---------------------------------------------
    def active_or_404(session_id):
        try:
            session = store().get_session(session_id)
        except KeyError:
            abort(404)
        if not session.is_active:
            return None
        return session

    @app.route("/workout/<int:session_id>")
    def workout(session_id):
        session = active_or_404(session_id)
        if session is None:
            return redirect(url_for("workout_result", session_id=session_id))
        state = result().state
        bw = session.bodyweight
        open_index = request.args.get("open", type=int)
        if open_index is None:
            open_index = next((i for i, e in enumerate(session.exercises) if not e.finished), -1)
        items = []
        for i, entry in enumerate(session.exercises):
            info = entry.info
            group = info["group"]
            test = None
            if TEST_LIFTS.get(group, ("",))[0] == entry.exercise_id:
                test = test_requirement(group, bw, state.group_tier[group] + 1)
            best = state.best3.get(entry.exercise_id)
            prev = previous_sets(entry.exercise_id, session.id)
            rows = []
            for j, s in enumerate(entry.sets):
                rows.append({"index": j, "weight": s.weight, "reps": s.reps, "done": s.done,
                             "prev": f"{prev[j].weight:g} × {prev[j].reps}" if j < len(prev) else "–",
                             "record": bool(s.done and s.reps >= 3 and best and s.weight > best[0]),
                             "passes": bool(s.done and test and s.reps >= 3 and s.weight >= test["weight"]),
                             "effective": s.done and s.reps >= 5 and (not best or s.weight >= 0.6 * best[0])})
            nxt = next((k for k in range(i + 1, len(session.exercises))
                        if not session.exercises[k].finished), None)
            items.append({"index": i, "id": entry.exercise_id, "name": info["name"],
                          "finished": entry.finished, "open": i == open_index, "rows": rows,
                          "done_count": len(entry.done_sets), "rest": info["rest"],
                          "bodyweight": info["load"] == "bodyweight", "best": best[0] if best else None,
                          "test": test, "finish_label": finish_label(len(entry.done_sets),
                                                                      session.exercises[nxt].info["name"]
                                                                      if nxt is not None else None)})
        all_done = all(e.finished for e in session.exercises)
        return render_template("workout.html", session=session, items=items, all_done=all_done,
                               rest=request.args.get("rest", type=int), sorting=request.args.get("sort") == "1",
                               elapsed=int((current_time() - session.started_at).total_seconds() // 60))

    def finish_label(done_count, next_name):
        if done_count:
            return f"Next: {next_name}" if next_name else "Finish this exercise"
        return f"Skip, next: {next_name}" if next_name else "Skip this exercise"

    def back_to(session, open_index=None, **extra):
        return redirect(url_for("workout", session_id=session.id, open=open_index, **extra)
                        + (f"#ex{open_index}" if open_index is not None else ""))

    def entry_at(session):
        try:
            return int(request.form["ex"]), session.exercises[int(request.form["ex"])]
        except (KeyError, ValueError, IndexError):
            abort(400)

    @app.post("/workout/<int:session_id>/set")
    def update_set(session_id):
        session = active_or_404(session_id) or abort(400)
        i, entry = entry_at(session)
        try:
            j = int(request.form["set"])
            s = entry.sets[j]
            s.weight = parse_number(request.form.get("weight", s.weight), "Weight", 0, 500)
            s.reps = int(parse_number(request.form.get("reps", s.reps), "Reps", 0, 100, integer=True))
            completing = request.form.get("op") == "done" and not s.done
            s.done = completing or (request.form.get("op") != "undo" and s.done)
            s.validate()
        except ValidationError as exc:
            entry.sets[j].done = False
            flash(str(exc), "error")
            return back_to(session, i)
        except (KeyError, ValueError, IndexError):
            abort(400)
        store().save()
        if completing:
            return back_to(session, i, rest=entry.info["rest"])
        return back_to(session, i)

    @app.post("/workout/<int:session_id>/add-set")
    def add_set(session_id):
        session = active_or_404(session_id) or abort(400)
        i, entry = entry_at(session)
        last = entry.sets[-1] if entry.sets else SetEntry(0.0, 10)
        entry.sets.append(SetEntry(last.weight, last.reps))
        store().save()
        return back_to(session, i)

    @app.post("/workout/<int:session_id>/remove-set")
    def remove_set(session_id):
        session = active_or_404(session_id) or abort(400)
        i, entry = entry_at(session)
        if len(entry.sets) > 1 and not entry.sets[-1].done:
            entry.sets.pop()
            store().save()
        else:
            flash("Only an unchecked last set can be removed.", "error")
        return back_to(session, i)

    @app.post("/workout/<int:session_id>/finish-exercise")
    def finish_exercise(session_id):
        session = active_or_404(session_id) or abort(400)
        i, entry = entry_at(session)
        entry.finished = True
        store().save()
        nxt = next((k for k in range(i + 1, len(session.exercises)) if not session.exercises[k].finished),
                   next((k for k in range(len(session.exercises)) if not session.exercises[k].finished), None))
        return back_to(session, nxt if nxt is not None else -1)

    @app.post("/workout/<int:session_id>/move")
    def move_exercise(session_id):
        session = active_or_404(session_id) or abort(400)
        i, _ = entry_at(session)
        session.move(i, -1 if request.form.get("dir") == "up" else 1)
        store().save()
        return redirect(url_for("workout", session_id=session.id, sort=1))

    @app.route("/workout/<int:session_id>/add", methods=["GET", "POST"])
    def add_exercise(session_id):
        session = active_or_404(session_id) or abort(400)
        if request.method == "POST":
            chosen = [e for e in request.form.getlist("exercises") if e in EXERCISES]
            for ex_id in chosen:
                if not any(e.exercise_id == ex_id for e in session.exercises):
                    session.add_exercise(ex_id, suggest_sets(ex_id))
                    group = EXERCISES[ex_id]["group"]
                    if group not in session.parts:
                        session.parts.append(group)
            store().save()
            return redirect(url_for("workout", session_id=session.id))
        have = {e.exercise_id for e in session.exercises}
        groups = [{"label": GROUP_LABELS[g_], "items": [{"id": e, "name": info["name"], "have": e in have}
                                                         for e, info in exercises_for_group(g_)]}
                  for g_ in GROUPS]
        return render_template("add_exercise.html", session=session, groups=groups)

    @app.post("/workout/<int:session_id>/finish")
    def finish_workout(session_id):
        session = active_or_404(session_id) or abort(400)
        if not any(e.done_sets for e in session.exercises):
            flash("Check at least one set before finishing, or cancel the workout.", "error")
            return redirect(url_for("workout", session_id=session.id))
        session.finished_at = current_time()
        store().save()
        return redirect(url_for("workout_result", session_id=session.id))

    @app.post("/workout/<int:session_id>/cancel")
    def cancel_workout(session_id):
        store().delete_session(session_id)
        flash("Workout cancelled.", "info")
        return redirect(url_for("home"))

    @app.route("/workout/<int:session_id>/result")
    def workout_result(session_id):
        report = result().reports.get(session_id)
        if report is None:
            abort(404)
        session = store().get_session(session_id)
        changed = []
        for group in GROUPS:
            if group not in report.groups_after:
                continue
            before = report.groups_before.get(group)
            after = report.groups_after[group]
            muscles = [(MUSCLE_LABELS[m], report.muscles_before[m], report.muscles_after[m])
                       for m in GROUPS[group] if report.muscles_after[m] - report.muscles_before[m] > 0.005]
            if muscles or before is None:
                changed.append({"label": GROUP_LABELS[group], "before": before, "after": after,
                                "muscles": muscles})
        return render_template("result.html", session=session, report=report, changed=changed)

    # -- stats, history, leaderboard ----------------------------------------
    @app.route("/stats")
    def stats():
        group = request.args.get("group")
        if group not in GROUPS:
            group = None
        state = result().state
        bw = store().profile.bodyweight
        records = []
        for ex_id, (weight, reps, when) in sorted(state.best3.items(), key=lambda kv: EXERCISES[kv[0]]["name"]):
            info = EXERCISES[ex_id]
            load = weight + (bw if info["load"] == "bodyweight" else 0)
            records.append({"name": info["name"], "weight": weight, "reps": reps, "date": when.date(),
                            "e1rm": estimated_1rm(load, reps), "bodyweight": info["load"] == "bodyweight"})
        tests = [c for c in group_cards() if c["test"]]
        history = [{"id": s.id, "date": s.started_at, "names": ", ".join(e.info["name"] for e in s.exercises),
                    "sets": result().reports[s.id].effective_sets}
                   for s in reversed(store().finished_sessions())]
        return render_template("stats.html", group=group, records=records, tests=tests, history=history[:20])

    @app.route("/chart/<name>.png")
    def chart(name):
        res = result()
        now = current_time()
        if name == "history":
            group = request.args.get("group")
            png = charts.stat_history_chart(res.history, group if group in GROUPS else None)
        elif name == "weekly":
            png = charts.weekly_sets_chart(res.reports, store().finished_sessions(), now)
        elif name == "groups":
            png = charts.group_sets_chart(res.state, now)
        else:
            abort(404)
        return Response(png, mimetype="image/png")

    @app.route("/leaderboard")
    def leaderboard():
        scope = request.args.get("scope", "region")
        metric = request.args.get("metric", "overall")
        scope = scope if scope in SCOPES else "region"
        metric = metric if metric in METRICS else "overall"
        profile = store().profile
        finished = store().finished_sessions()
        today = current_time().date()
        me = Lifter(profile.name, profile.region, result().state.overall(), result().consistency,
                    finished[0].started_at.date() if finished else today,
                    finished[-1].started_at.date() if finished else today, is_me=True)
        rows, mine = build_board(load_sample_users(app.config["SAMPLE_PATH"]), me, scope, metric, today)
        days_left = max(0, 28 - (today - me.first_workout).days) if finished else 28
        return render_template("leaderboard.html", rows=rows, mine=mine, scope=scope, metric=metric,
                               scopes=SCOPES, metrics=METRICS, me=me, days_left=days_left,
                               dormant=result().dormant)

    # -- routines and settings ----------------------------------------------
    @app.route("/routines", methods=["GET", "POST"])
    def routines():
        if request.method == "POST":
            store().delete_routine(request.form.get("name", ""))
            flash("Routine deleted.", "info")
            return redirect(url_for("routines"))
        return render_template("routines.html", routines=store().routines)

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        profile = store().profile
        if request.method == "POST":
            if request.form.get("action") == "reset":
                store().reset()
                return redirect(url_for("onboarding"))
            try:
                profile.bodyweight = parse_number(request.form.get("bodyweight"), "Bodyweight", 30, 250)
                profile.weekly_goal = int(parse_number(request.form.get("weekly_goal"), "Weekly goal", 1, 7,
                                                       integer=True))
                profile.region = request.form.get("region", profile.region)
                store().set_profile(profile)
                flash("Saved.", "info")
            except ValidationError as exc:
                flash(str(exc), "error")
            return redirect(url_for("settings"))
        return render_template("settings.html", profile=profile, regions=REGIONS)

    @app.route("/export.csv")
    def export_csv():
        return Response(store().export_csv(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=goup-{date.today()}.csv"})

    return app
