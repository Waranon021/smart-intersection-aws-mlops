# Code Presentation and Study Guide

## Purpose

This guide explains the complete project codebase as a connected system. Source files contain detailed inline comments using the correct comment syntax for each language:

- Python: `#` and module docstrings;
- SUMO/XML: `<!-- ... -->`;
- SQL: `--`;
- Windows batch: `REM`;
- YAML: `#`;
- LaTeX: `%`.

JSON does not support comments. `config/README.md` documents every JSON field without making the file invalid.

---

# 1. Full project architecture

```text
Original real-data decision-support workflow
Longdo Traffic API
    -> AWS Lambda + EventBridge
    -> S3 raw JSON
    -> local ETL
    -> congestion features
    -> fuzzy risk scoring
    -> rule recommendations
    -> ML next-10-minute prediction
    -> prediction-enhanced recommendations
    -> charts / Streamlit / Athena evidence

SUMO extension workflow
Plain XML geometry + routes + detectors
    -> source validator
    -> netconvert build
    -> fixed-time baseline
    -> fuzzy-control experiment
    -> no-pandas CSV aggregation
    -> report-ready baseline-versus-fuzzy tables
```

The original fuzzy-risk model and the SUMO fuzzy-signal controller are intentionally separate. The original model analyzes API-derived traffic conditions. The SUMO controller issues simulated traffic-light actions from queue length, waiting time, pedestrian demand, bus priority, and congestion level.

---

# 2. AWS ingestion code

## `aws/lambda/fetch_longdo_traffic_to_s3.py`

**Main responsibility:** collect Longdo traffic data and store immutable raw JSON in S3.

**Important sections:**

- `POINTS`: three fixed case-study coordinates;
- environment variables: API key, bucket, and prefix configuration;
- URL construction: safe API parameter encoding;
- timestamp conversion: Bangkok-local and UTC evidence;
- S3 partition key: year/month/day/hour structure;
- Lambda handler: one scheduled collection cycle;
- error handling: preserves failed point context for CloudWatch diagnosis.

**Connects to:** EventBridge before execution and `src/processing/process_longdo_raw_to_csv.py` after raw JSON download.

**Presentation statement:** scheduled cloud ingestion creates reproducible raw evidence but does not control real signals.

---

# 3. Original data-processing and analytics code

## `src/processing/process_longdo_raw_to_csv.py`

**Main responsibility:** flatten downloaded raw JSON into row-level CSV.

**Important outputs:**

- `data/processed/longdo_traffic_speed_flattened.csv`;
- data-quality summary files;
- report-ready validation tables.

**Connects to:** `src/features/build_congestion_features.py`.

## `src/features/build_congestion_features.py`

**Main responsibility:** create congestion, time, context, and sequential-change features.

**Important concepts:**

- raw speed preserved;
- analysis-safe speed capped transparently;
- congestion index normalized from speed;
- rush-hour and point-context flags;
- sudden speed-drop and queue-spillback proxy values.

**Connects to:** fuzzy risk scoring and ML model comparison.

## `src/decision/fuzzy_risk_logic.py`

**Main responsibility:** convert API-derived speed/congestion/context into fuzzy risk.

**Not the SUMO signal controller.** This file produces decision-support risk levels for observed/API data.

**Important outputs:**

- `fuzzy_risk_scores.csv`;
- `fuzzy_risk_summary_by_point.csv`.

## `src/decision/recommend_intersection_actions.py`

**Main responsibility:** translate fuzzy risk into operator-facing action language.

**Example states:** normal monitoring, queue-spillback watch, downstream clearance, crossing protection, bus priority suggestion, and pedestrian protection.

**Boundary:** recommendations are not direct commands to real traffic lights.

## `src/models/train_model_comparison.py`

**Main responsibility:** compare next-10-minute speed prediction models.

**Important methods:**

- time-ordered target creation;
- leakage-safe chronological split;
- Last Value Baseline;
- Linear Regression;
- Random Forest;
- Gradient Boosting;
- MLP Neural Network;
- MAE/RMSE/R² comparison;
- selected model artifact saved with joblib.

## `src/decision/prediction_enhanced_recommendations.py`

**Main responsibility:** combine current fuzzy state with predicted near-future speed.

**Connects to:** trained model artifact, recommendation dataset, dashboard, and report figures.

**Presentation statement:** ML acts as an early-warning enhancement rather than a perfect traffic forecast.

---

# 4. Visualization and dashboard code

## `src/visualization/validate_and_clean_charts.py`

**Main responsibility:** preserve raw API values while producing transparent capped/rolling analysis fields and outlier evidence.

## `src/visualization/make_report_charts.py`

**Main responsibility:** generate static report figures and chart-support CSV tables.

## `dashboard/streamlit_app.py`

**Main responsibility:** display system overview, traffic analytics, fuzzy risk, recommendations, ML results, and live AWS evidence.

**Important file sections:**

1. project paths and dataset locations;
2. safe local CSV loading;
3. Athena SQL query-bank parsing;
4. optional boto3 clients;
5. query execution and status polling;
6. sidebar filters;
7. page-specific chart and table renderers;
8. final navigation router.

**Connects to:** every curated dataset from the original pipeline. SUMO tables can be added later as a separate page without replacing real-data evidence.

---

# 5. SUMO editable scenario files

## `sumo_scenario/asok_makkasan_final/nodes.nod.xml`

Defines:

- four road traffic-light junctions;
- two actual `rail_crossing` nodes;
- railway outer nodes;
- slip-road diverge and merge nodes;
- straight-road endpoint coordinates.

## `sumo_scenario/asok_makkasan_final/edges.edg.xml`

Defines:

- upper 3-to-4-lane one-way carriageway;
- lower 4-to-5-lane one-way carriageway;
- lower-left four-lane approach;
- one-lane curved slip road;
- bidirectional two-lane side roads using one one-lane edge per direction;
- bidirectional railway using opposite rail edges.

**Critical geometry rule:** `numLanes="1"` on each opposing side-road edge means two lanes total, one in each direction. `spreadType="right"` separates opposite edges visually in SUMO GUI.

## `connections.con.xml`

Defines exact legal lane movements and prevents unwanted auto-generated turns.

**Important examples:**

- compatible opposite side-road directions continue straight;
- four northbound lanes compress to one northbound lane after the lower-left junction;
- southbound west-side return traffic turns into the westbound lower carriageway;
- slip-road lane 0 bypasses the lower-left signal and merges into lane 0;
- railway movements remain straight through both crossings.

## `routes.rou.xml`

Defines:

- vehicle types;
- horizontal routes;
- both directions of every side road;
- slip-road route;
- northbound and southbound train routes;
- deterministic traffic flows and train departure times.

## `detectors.add.xml`

Defines lane-area detectors used to calculate queue length, stopped vehicles, speed, waiting time, congestion, and bus presence.

Opposing one-lane detectors are grouped by `asok_makkasan_config.APPROACHES` for two-way movement control.

## `simulation.sumocfg`

Connects network, routes, detectors, one-hour duration, one-second step length, disabled teleporting, and terminal logging.

---

# 6. SUMO Python modules

## `src/simulation/sumo_imports.py`

Adds `%SUMO_HOME%\tools` to Python's import path. TraCI and sumolib work without pip installation.

## `src/simulation/asok_makkasan_config.py`

Central source of truth for:

- file paths;
- one-hour duration;
- fuzzy review interval;
- all-red transition;
- maximum continuous green;
- fairness limit;
- railway warning/clearance distances;
- movement-group detector and controlled-edge mapping.

**Key field:** `controlled_edges` lists all compatible incoming edges receiving green together.

## `src/simulation/validate_asok_makkasan_sources.py`

Checks:

- XML syntax;
- required node types;
- slip-road geometry;
- one-lane-per-direction bidirectional pairs;
- node/edge references;
- lane indices;
- route continuity;
- explicit connections;
- detector ranges;
- approach mapping;
- fuzzy rule smoke tests.

## `src/simulation/build_asok_makkasan_network.py`

Runs validation and calls `netconvert`. Generated `.net.xml` is build output, not editable source.

## `src/simulation/asok_makkasan_metrics.py`

Converts TraCI data into fuzzy inputs and report metrics.

**Important calculations:**

- `queue_length`: sum across lane detectors;
- `queue_pressure`: queue divided by movement-group lane count;
- `waiting_time_sec`: average observed vehicle waiting time;
- `bus_priority`: delayed bus present for at least five seconds;
- `congestion_level`: speed reduction normalized to 0–1;
- railway block: train proximity or automatic crossing red state.

## `src/decision/fuzzy_signal_controller.py`

Defines membership functions, rule activations, priority score, action, and bounded green duration.

**Input variables:**

- queue length / lane count;
- waiting time;
- pedestrian demand;
- bus priority;
- congestion level;
- railway safety state;
- fairness wait.

**Output actions:**

- `normal_cycle`;
- `adaptive_monitoring`;
- `extend_green`;
- `pedestrian_service`;
- `bus_priority_green`;
- `fairness_priority_green`;
- `railway_safety_hold`.

## `run_asok_makkasan_baseline.py`

Records fixed-time and automatic railway behavior without fuzzy commands.

## `run_asok_makkasan_fuzzy_control.py`

Main adaptive controller:

1. advance one simulation step;
2. read railway status;
3. collect each movement group's detectors;
4. compute fuzzy decision;
5. apply railway override when required;
6. group competing movements by traffic light;
7. apply fairness selection;
8. serve compatible `controlled_edges` together;
9. enforce all-red and maximum continuous green;
10. write explainable row-level CSV.

## `prepare_asok_makkasan_curated_output_no_pandas.py`

Combines raw outputs and creates approach-level and network-level comparison tables using only the Python standard library.

## `run_asok_makkasan_full_pipeline.py`

Runs build, baseline, fuzzy control, and report-table generation in order.

---

# 7. AWS SQL and configuration files

## `aws/athena/sample_queries.sql`

SQL is organized into table health, traffic/congestion, fuzzy safety, ML impact, recommendation, and source-quality sections. Each query provides report or dashboard evidence from S3 tables cataloged by Glue.

## `config/project_config.yaml`

Documents region, bucket placeholders, S3 prefixes, Athena database/output location, Longdo query radius, timezone, and dashboard table names.

## `config/points_makkasan.json`

Documents three Longdo sampling points. JSON cannot contain comments; field explanations are in `config/README.md`.

---

# 8. Recommended presentation order

1. Explain the real site and mixed-traffic/railway problem.
2. Show the original AWS cloud-assisted decision-support architecture.
3. Explain the limitation: speed API data cannot directly provide queue, pedestrian, bus, and signal-phase control evidence.
4. Introduce SUMO as an offline simulation layer.
5. Show plain XML geometry and the generated GUI.
6. Point out the three two-lane bidirectional roads and one-lane slip road.
7. Explain detectors and queue pressure normalization.
8. Explain fuzzy membership functions and rule base.
9. Explain railway safety override and fairness cap.
10. Compare equal-duration fixed-time baseline and fuzzy results.
11. Inspect every approach before claiming overall improvement.
12. State limitations: simplified geometry, simulated pedestrian demand, uncalibrated field flows, and no real signal deployment.

---

# 9. Files intentionally excluded from the clean ZIP

- `.git/` repository history;
- `.venv/` machine-specific virtual environment;
- `__pycache__/` and `.pyc` files;
- generated SUMO `.net.xml` before local build;
- obsolete simple/star-shaped/V2/V3 scenarios;
- obsolete SUMO output CSV files;
- duplicate experimental controllers.

This clean structure prevents an old incorrect scenario from being accidentally opened or cited in the report.
