# IronMetrics

A local strength training journal for logging sets, reviewing personal records and tracking weekly workload. IronMetrics runs on Python, Streamlit, pandas, Plotly and SQLite.

![Overview with a synthetic workout and three personal records](docs/screenshots/overview.jpg)

**All workout figures shown here are synthetic.** The screenshots come from the running app. Demo Mode generates 36 workouts and 216 sets across 12 weeks in memory. Each of the six exercises has a distinct progression, including plateaus and lighter sessions.

## Optional Machine Learning experiment

An isolated [activity recognition benchmark](ml/README.md) compares a baseline with logistic regression on the public UCI HAR smartphone-sensor dataset, using person-disjoint validation and held-out evaluation. **It does not analyze your IronMetrics workouts, predict strength or train on Demo Mode.** A locally executed run on the original UCI HAR dataset achieved **95.49% held-out accuracy** and **95.46% macro-F1** (majority-class baseline: **18.22% accuracy**). Full protocol, confusion matrix and limitations are documented in the [ML experiment README](ml/README.md). These scores measure recognition of six everyday activities, not gym lifts.

## Run with Docker Compose

From the project root, with Docker and Compose installed, run the following command.

```sh
docker compose up --build -d
```

Open [IronMetrics](http://127.0.0.1:8502). An empty journal opens in Demo Mode. Switch it off to log your own workouts or import a CSV. Compose binds to the local loopback interface and mounts `./local_data` at `/app/local_data`.

```sh
docker compose down
```

Stopping the service preserves the database in the host directory.

## Training workflow

| View | What to do |
| --- | --- |
| Overview | Review the latest workout, filter totals by date or exercise, and switch between weekly volume and working sets. |
| Strength | Choose a lift and compare daily top weights with estimated one-rep maximums. |
| Log Workout | Enter a title, date and start time. Add one set or a batch of identical sets, with optional RPE. Reuse the session details to add another exercise. |
| History | Review sessions, export the journal as CSV, or edit and delete individual manual sets. |
| Import Hevy | Preview a workout export, confirm the import and review the counts of new, updated and unchanged sets. |

![Bench press progression in Demo Mode](docs/screenshots/strength.jpg)

<p>
  <img src="docs/screenshots/workload-mobile.jpg" width="31%" alt="Weekly volume on a phone with synthetic data">
  <img src="docs/screenshots/history-mobile.jpg" width="31%" alt="Synthetic workout journal on a phone">
  <img src="docs/screenshots/log-mobile.jpg" width="31%" alt="Empty manual workout form on a phone">
</p>

## Import a Hevy export

1. Follow [Hevy’s export instructions](https://help.hevyapp.com/hc/en-us/articles/43708290987415-Exporting-Your-Data-from-Hevy) or try the [four-set synthetic sample](samples/hevy_demo.csv) in an empty test journal.
2. Turn off Demo Mode and open **Import Hevy**. Choose the CSV and review the preview of up to 30 rows.
3. Select **Import validated sets**. The entire file must pass validation before any rows are written. Importing the sample twice into an empty journal yields four new sets, then four unchanged sets.

The parser accepts kilograms or pounds and converts pounds to kilograms. It also supports distance and duration. The original upload is processed in memory. Confirming an import writes records to the private journal, including when using the sample CSV.

Set identity depends on session start, title, exercise, set index and occurrence order. A changed weight or repetition count updates a matching set. Renaming a session or reordering repeated blocks can create additional entries. Refresh imported sets by reimporting the source export. The journal export is a record of the stored data, not a full database backup.

## Reading the numbers

- **Volume** sums weight in kilograms multiplied by repetitions for working sets. Weeks start on Monday. Warm-ups are excluded. Weeks with no recorded sessions have no bar.
- **Personal records** show the heaviest working set for up to three exercises in the selected period. Each sparkline compares daily bests across up to 12 training days. The change uses the first and last displayed values.
- **Strength** uses the Epley estimate `weight × (1 + reps / 30)` for 2–10 reps and the actual weight for a single repetition. The chart uses positive-weight sets of 1–10 reps. The heaviest-set card also includes longer sets.

## Data and limitations

IronMetrics is designed for one user on a trusted local machine. The default database is `local_data/ironmetrics.db`. Set `IRONMETRICS_DB_PATH` to override the location when running Python directly. Stop the app before copying the database directory for backup. Keep private exports, database files and credentials outside version control.

Demo Mode uses only generated rows. The app checks for existing workouts at startup to select the initial mode. Editing, exporting and importing are available in private mode. Hevy synchronization is manual. Validation uses synthetic fixtures, and localized dates or changes to the Hevy export format can require parser adjustments.

## Python development

Use Python 3.12 and a virtual environment. Activate it with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

```sh
python -m venv .venv
# Activate the environment before continuing.
python -m pip install -e ".[dev]"
python -m streamlit run app.py
```

Streamlit normally serves the app at [localhost:8501](http://localhost:8501).

```sh
python -m pytest -q
docker compose config --quiet
```

The tests use temporary databases. They cover import validation, deduplication, storage, strength metrics, demo isolation and Streamlit workflows. [GitHub Actions](.github/workflows/check.yml) runs the checks on pushes and pull requests, starts Compose and probes Streamlit’s health endpoint.

## Image credit

The workout banner uses a locally stored [training photograph from Unsplash](https://images.unsplash.com/photo-1517836357463-d25dfeac3438).
