"""IronMetrics strength training journal."""

from __future__ import annotations

from base64 import b64encode
from datetime import datetime, time
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from ironmetrics.analytics import overview, with_metrics
from ironmetrics.demo import demo_sets
from ironmetrics.hevy import HevyImportError, parse_hevy_csv
from ironmetrics.storage import add_manual, all_sets, delete_manual, has_workouts, import_sets, update_manual

ROOT = Path(__file__).parent
RED = "#ff4545"
PAGES = ["Overview", "Strength", "Log Workout", "History", "Import Hevy"]


def go_to_log():
    st.session_state.navigation = "Log Workout"


def last_session(data):
    latest = data.sort_values("timestamp").iloc[-1]
    session = data[(data.workout_at == latest.workout_at) & (data.workout_title == latest.workout_title)]
    photo = b64encode((ROOT / "training.jpg").read_bytes()).decode()
    st.html(f"""
        <style>.banner {{--photo:url(data:image/jpeg;base64,{photo})}}</style>
        <section class="banner">
          <div class="kicker">Last workout</div>
          <div class="session">{escape(latest.workout_title)}</div>
          <div class="sub">{latest.day:%A, %d %B %Y}</div>
          <div class="stats sub">
            <div><b>{session.exercise.nunique()}</b>Exercises</div>
            <div><b>{session.working.sum()}</b>Working sets</div>
            <div><b>{session.volume_kg.sum():,.0f} kg</b>Volume</div>
          </div>
        </section>""")



def sparkline(series):
    recent = series.dropna().tail(12)
    if len(recent) < 2:
        return ""
    first, last = recent.iloc[0], recent.iloc[-1]
    low, high = recent.min(), recent.max()
    points = []
    for index, load in enumerate(recent):
        x = 4 + 292 * index / (len(recent) - 1)
        y = 22 if high == low else 37 - 30 * (load - low) / (high - low)
        points.append(f"{x:.2f},{y:.2f}")
    start, end = recent.index[0], recent.index[-1]
    date_format = "%d %b" if start.year == end.year else "%b %Y"
    change = f"{last - first:+.2f}".rstrip("0").rstrip(".") if last != first else "0"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 44" preserveAspectRatio="none" aria-hidden="true">
            <polyline points="{' '.join(points)}" fill="none" stroke="{RED}"
                      stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
            <circle cx="296" cy="{y:.2f}" r="3.5" fill="{RED}"/>
          </svg>"""
    encoded = b64encode(svg.encode()).decode()
    return f"""
        <div class="trend">
          <div class="row sub"><span>Daily best · {len(recent)} days</span><b>{change} kg</b></div>
          <img alt="" src="data:image/svg+xml;base64,{encoded}">
          <div class="row sub"><span>{start:{date_format}} · {first:.2f} kg</span>
            <span>{end:{date_format}} · {last:.2f} kg</span></div>
        </div>"""


def progress_card(name, value, detail, series):
    score = f'{value:g} <small>kg</small>' if pd.notna(value) else "—"
    return (f'<article class="card"><strong>{escape(name)}</strong>'
            f'<div class="score">{score}</div><div class="sub">{escape(detail)}</div>'
            f'{sparkline(series)}</article>')


def records(data):
    work = data[data.working & data.weight_kg.gt(0)]
    best = work.sort_values(["weight_kg", "timestamp"], ascending=False).drop_duplicates("exercise")
    if best.empty:
        st.caption("Log a weighted working set to see your first record.")
        return
    cards = []
    for row in best.head(3).itertuples():
        daily = work[work.exercise == row.exercise].groupby("day").weight_kg.max()
        detail = f"{row.day:%d %b %Y}"
        if pd.notna(row.reps):
            detail = f"{int(row.reps)} reps · {detail}"
        cards.append(progress_card(row.exercise, row.weight_kg, detail, daily))
    st.html('<div class="cards">' + "".join(cards) + "</div>")


def chart(fig, dates, unit):
    # Keep ticks on actual observations, including both ends of the range.
    count = len(dates)
    ticks = [dates[i] for i in sorted({round(i * (count - 1) / 2) for i in range(3)})]
    fmt = "%d %b" if dates[0].year == dates[-1].year else "%d %b<br>%Y"
    fig.update_layout(
        autosize=True, height=340, paper_bgcolor="#1b1c20", plot_bgcolor="#1b1c20",
        font=dict(color="#dedce0", size=13), margin=dict(l=64, r=32, t=44, b=60, autoexpand=True),
        legend=dict(orientation="h", title_text="", x=0, y=-0.32, yanchor="top"),
        hovermode="x unified", bargap=0.32,
    )
    fig.update_yaxes(title_text=unit, title_standoff=10, automargin=True, nticks=5,
                     gridcolor="#38393e", zeroline=False, tickformat="~s")
    fig.update_xaxes(title_text=None, automargin=True, tickmode="array", tickvals=ticks,
                     ticktext=[day.strftime(fmt) for day in ticks], tickangle=0,
                     hoverformat="%d %b %Y", showgrid=False, ticks="outside", ticklen=7,
                     tickcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, theme=None, use_container_width=True, config={"responsive": True})


def strength(data):
    lifts = sorted(data.exercise.unique())
    default = next((i for i, name in enumerate(lifts) if "bench press" in name.lower()), 0)
    lift = st.selectbox("Track exercise", lifts, index=default)
    working = data[(data.exercise == lift) & data.working]
    loads = working.dropna(subset=["weight_kg"]).groupby("day").weight_kg.max()
    trend = working.dropna(subset=["estimated_1rm"]).groupby("day").agg(
        estimated=("estimated_1rm", "max"), load=("weight_kg", "max"))
    cards = [
        progress_card("Heaviest set", loads.max(), lift, loads),
        progress_card("Best estimated 1RM", round(trend.estimated.max(), 1),
                      "Epley estimate · 1–10 reps", trend.estimated),
    ]
    if len(loads) >= 2:
        delta = loads.iloc[-1] - loads.iloc[0]
        cards.append(progress_card("Latest session", loads.iloc[-1],
                                   f"{delta:+g} kg since {loads.index[0]:%d %b %Y}", loads.tail(1)))
    st.html('<div class="cards">' + "".join(cards) + "</div>")
    if trend.empty:
        st.info("No working sets with positive weight and 1–10 reps for this exercise.")
    else:
        st.subheader("Load progression")
        chart(px.line(trend.reset_index().rename(columns={"estimated": "Estimated 1RM",
                                                          "load": "Top working weight"}),
                      x="day", y=["Estimated 1RM", "Top working weight"], markers=True,
                      color_discrete_sequence=[RED, "#b8b7bd"], labels={"day": "Session date", "value": "kg"}),
              trend.index.tolist(), "kg")
        st.caption("Daily bests from working sets of 1–10 reps. Estimates vary with fatigue and technique.")


def journal_entry(stamp, title, session):
    blocks = [f'<article class="entry"><div class="kicker">{pd.Timestamp(stamp):%a, %d %b %Y · %H:%M}</div>',
              f'<div class="row"><h3>{escape(title)}</h3><span class="sub">{len(session)} sets · '
              f'{session.volume_kg.sum():,.0f} kg</span></div>']
    for lift, sets in session.groupby("exercise", sort=False):
        blocks.append(f'<div class="lift">{escape(lift)}</div>')
        for row in sets.sort_values("set_index", kind="stable").itertuples():
            values = []
            if pd.notna(row.weight_kg):
                values.append(f"{row.weight_kg:g} kg")
            if pd.notna(row.reps):
                values.append(f"{row.reps:g} reps")
            if pd.notna(row.distance_km):
                values.append(f"{row.distance_km:g} km")
            if pd.notna(row.duration_seconds):
                values.append(f"{row.duration_seconds:g} s")
            effort = f" · RPE {row.rpe:g}" if pd.notna(row.rpe) else ""
            blocks.append(f'<div class="row set"><span class="sub">Set {row.set_index + 1} · '
                          f'{escape(row.set_type)} · {escape(row.source)}</span>'
                          f'<b>{" × ".join(values)}{effort}</b></div>')
    st.html("".join(blocks) + "</article>")


st.set_page_config(page_title="IronMetrics · Training log", page_icon="🏋️", layout="wide")
st.html(f"<style>{(ROOT / 'style.css').read_text(encoding='utf-8-sig')}</style>")
if "demo_mode" not in st.session_state:
    st.session_state.demo_mode = not has_workouts()
with st.container(key="mast"):
    brand, mode = st.columns([5, 1])
    brand.html('<div class="brand">Iron<span>Metrics</span></div>')
    demo = mode.toggle("Demo Mode", key="demo_mode", help="Show synthetic workouts stored in memory.")
page = st.radio("Training", PAGES, horizontal=True, key="navigation", label_visibility="collapsed")
source = demo_sets() if demo else all_sets()

if "notice" in st.session_state:
    st.success(st.session_state.pop("notice"))

if page in ("Overview", "Strength"):
    if source.empty:
        st.title(page)
        st.info("Log a workout or import a Hevy CSV to start your training history.")
        st.stop()
    data = with_metrics(source)
    if page == "Overview":
        last_session(data)
    else:
        st.title("Strength")
    if page == "Overview":
        with st.container(key="actions"):
            log, filters = st.columns([1, 3])
            log.button("Log Workout", icon=":material/add:", type="primary",
                       on_click=go_to_log, use_container_width=True)
    else:
        filters = st.container()
    with filters.expander("Training filters"):
        dates = st.date_input("Date range", (min(data.day), max(data.day)), key=f"dates_{page}_{demo}")
        if len(dates) != 2:
            st.info("Choose an end date.")
            st.stop()
        data = data[data.day.between(*dates)]
        if page == "Overview":
            choice = st.selectbox("Exercise", ["All exercises", *sorted(data.exercise.unique())])
            if choice != "All exercises":
                data = data[data.exercise == choice]
    if data.empty:
        st.info("No sessions in this date range.")
        st.stop()
    if page == "Strength":
        strength(data)
    else:
        totals = overview(data)
        st.html(f"""
            <div class="summary">
              <div><b>{totals['sessions']:,}</b>Workouts</div>
              <div><b>{totals['working_sets']:,}</b>Working sets</div>
              <div><b>{totals['volume_kg']:,.0f} kg</b>Volume</div>
              <span>{dates[0]:%d %b %Y} – {dates[1]:%d %b %Y}</span>
            </div>""")
        st.subheader("Personal records")
        records(data)
        st.subheader("Weekly workload")
        weekly = data.groupby("week", as_index=False).agg(volume=("volume_kg", "sum"), sets=("working", "sum"))
        metric = st.radio("Weekly measure", ["Volume", "Sets"], horizontal=True, label_visibility="collapsed")
        chart(px.bar(weekly, x="week", y=metric.lower(), color_discrete_sequence=[RED],
                     labels={"week": "Week starting", "volume": "Volume (kg × reps)", "sets": "Working sets"}),
              weekly.week.tolist(), "Volume (kg)" if metric == "Volume" else "Working sets")

if page == "Import Hevy":
    st.title("Import Hevy")
    st.write("In Hevy: Profile → Settings → Export & Import Data → Export Data → Export Workouts. Upload the resulting CSV here.")
    st.caption("Supported exports include `weight_kg` or `weight_lbs`. Original CSV files are not retained. Invalid rows stop the entire import; nothing is partially saved.")
    if demo:
        st.info("Switch off demo mode above to import into your private workout history.")
    else:
        uploaded = st.file_uploader("Hevy CSV file", type=["csv"], accept_multiple_files=False)
        if uploaded is not None:
            try:
                records = parse_hevy_csv(uploaded.getvalue())
            except HevyImportError as exc:
                st.error(str(exc))
            else:
                st.success(f"Validated {len(records)} sets. Review the preview before importing.")
                preview = pd.DataFrame([r.as_dict() for r in records])
                st.dataframe(preview[["workout_at", "workout_title", "exercise", "set_index", "set_type", "weight_kg", "reps", "rpe"]].head(30),
                             use_container_width=True, hide_index=True)
                if st.button("Import validated sets", type="primary"):
                    stats = import_sets(records)
                    st.success(f"Imported: {stats['added']} new · {stats['updated']} updated · {stats['unchanged']} unchanged.")
                    st.info("Return to Overview to see the latest charts.")

if page == "Log Workout":
    st.title("Log workout")
    if demo:
        st.info("Disable demo mode above to save a real workout.")
    else:
        real = source
        with st.container(border=True):
            workout_title = st.text_input("Workout name", placeholder="Upper A")
            a, b = st.columns(2)
            workout_date = a.date_input("Workout date")
            workout_time = b.time_input("Start time", time(18, 0))
            exercise = st.text_input("Exercise", placeholder="Bench Press (Barbell)")
            if not real.empty and exercise.strip():
                previous = real[real.exercise.str.casefold() == exercise.strip().casefold()]
                previous = previous.dropna(subset=["weight_kg", "reps"])
                if not previous.empty:
                    last = previous.iloc[-1]
                    st.caption(f"Last set · {last.weight_kg:g} kg × {last.reps:g} reps · {last.workout_at[:10]}")
            st.subheader("Working sets")
            c1, c2, c3 = st.columns(3)
            weight = c1.number_input("Weight (kg)", min_value=0.0, max_value=5000.0, value=60.0, step=2.5)
            reps = c2.number_input("Reps per set", min_value=1, max_value=1000, value=8)
            sets = c3.number_input("Sets", min_value=1, max_value=30, value=1)
            with_rpe = st.checkbox("Record RPE")
            rpe = st.number_input("RPE", min_value=0.0, max_value=10.0, value=8.0, step=0.5, disabled=not with_rpe)
            submitted = st.button(f"Add {sets} set" + ("s" if sets > 1 else ""), type="primary", icon=":material/add:")
        if submitted:
            try:
                count = add_manual(datetime.combine(workout_date, workout_time), workout_title,
                                   exercise, float(weight), int(reps), int(sets), float(rpe) if with_rpe else None)
                st.success(f"Saved {count} × {weight:g} kg × {reps} reps.")
                real = all_sets()
            except ValueError as exc:
                st.error(str(exc))

        if not real.empty:
            stamp = datetime.combine(workout_date, workout_time).isoformat(timespec="seconds")
            current = real[(real.workout_at == stamp) & (real.workout_title == workout_title.strip())]
            if not current.empty:
                journal_entry(stamp, workout_title.strip(), with_metrics(current))

if page == "History":
    st.title("Workout journal")
    if source.empty:
        st.info("Your workout history is empty.")
    else:
        sessions = list(with_metrics(source).sort_values("workout_at", ascending=False).groupby(
            ["workout_at", "workout_title"], sort=False))
        page_count = (len(sessions) + 9) // 10
        number = st.number_input("Journal page", 1, page_count, 1) if page_count > 1 else 1
        for (stamp, title), session in sessions[(number-1)*10:number*10]:
            journal_entry(stamp, title, session)
        if not demo:
            st.download_button("Export your history as CSV", source.to_csv(index=False).encode("utf-8"),
                               file_name="ironmetrics_history.csv", mime="text/csv")
            manual = source[source.source == "manual"]
            if not manual.empty:
                st.subheader("Edit or delete manual sets")
                manual = manual.set_index("id")
                options = manual.index.tolist()
                chosen = st.selectbox("Choose a set", options, format_func=lambda uid: (
                    lambda r: f"{r.workout_at[:16]} · {r.exercise} · set {r.set_index + 1}"
                )(manual.loc[uid]))
                row = manual.loc[chosen]
                with st.form(f"edit_manual_{chosen}"):
                    new_title = st.text_input("Workout", value=str(row.workout_title))
                    new_exercise = st.text_input("Exercise", value=str(row.exercise))
                    new_weight = st.number_input("Weight (kg)", min_value=0.0, value=float(row.weight_kg))
                    new_reps = st.number_input("Reps", min_value=1, value=int(row.reps))
                    new_rpe = st.number_input("RPE (0 means not recorded)", min_value=0.0, max_value=10.0,
                                              value=float(row.rpe) if pd.notna(row.rpe) else 0.0, step=0.5)
                    do_update = st.form_submit_button("Save changes")
                if do_update:
                    try:
                        update_manual(chosen, workout_title=new_title, exercise=new_exercise,
                                      weight_kg=float(new_weight), reps=int(new_reps),
                                      rpe=float(new_rpe) if new_rpe > 0 else None)
                        st.session_state.notice = "Manual set updated."
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                confirm = st.checkbox("I understand this permanently deletes the selected manual set", key=f"confirm_{chosen}")
                if st.button("Delete selected set", disabled=not confirm):
                    delete_manual(chosen)
                    st.session_state.notice = "Set deleted."
                    st.rerun()
            else:
                st.caption("Editing is available for manually logged sets; Hevy records can be refreshed by reimporting their CSV.")
        else:
            st.caption("Demo entries are read-only. Switch to your private data to log or edit real workouts.")
