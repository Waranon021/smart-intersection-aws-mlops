# Smart Intersection AWS MLOps and Fuzzy SUMO Control

An end-to-end academic smart-city project for mixed urban traffic near the **Asok-Din Daeng / Makkasan railway crossing area, Bangkok**.

The repository combines two connected phases:

1. **Cloud-assisted traffic analytics** - Longdo traffic observations, AWS ingestion, data processing, fuzzy risk scoring, machine-learning speed prediction, Athena queries, and a Streamlit dashboard.
2. **Fuzzy traffic-signal continuation** - a SUMO/TraCI experiment that compares fixed-time and adaptive fuzzy control under unequal lanes, short roads, buses, pedestrians, and railway interruptions.

Course: **AT87.9003 : Selected Topic: AI for Smart City**<br>
Author: **Waranon Neamtuptim (st125934)**<br>
Institution: **Asian Institute of Technology (AIT)**

> This is an academic decision-support and simulation prototype. It is not a certified traffic-signal controller and must not be connected directly to field signals or railway protection equipment.

---

## 1. Project Outcomes

### Phase 1: AWS, Longdo, analytics, and dashboard

- 3,024 Longdo traffic-speed records collected across three sampling points.
- Scheduled AWS Lambda ingestion with EventBridge and S3 storage.
- Local ETL, data-quality checks, congestion features, and interpretable fuzzy risk scores.
- Comparison of Last Value, Linear Regression, Random Forest, Gradient Boosting, and MLP models.
- Prediction-enhanced intersection recommendations.
- Athena-ready tables and an interactive Streamlit dashboard.

### Phase 2: Fuzzy SUMO signal control

- 24 road edges, 50 connections, 12 routes, and two railway-adjacent control corridors.
- Mixed passenger cars, motorcycles, buses, pedestrians, and deterministic train events.
- Fuzzy inputs: queue length, waiting time, pedestrian demand, bus priority, and congestion level.
- Additional safeguards: minimum service for long-waiting approaches, railway priority, protected yellow/all-red transitions, maximum green, and short-road queue protection.
- Fixed-time and fuzzy scenarios use the same network, demand, and random seed.

Final controlled-period comparison:

| Metric | Fixed time | Fuzzy control | Change |
|---|---:|---:|---:|
| Mean waiting time | 18.857 s | 16.929 s | -10.224% |
| Mean queue pressure | 5.412 veh/lane | 3.760 veh/lane | -30.525% |
| Mean speed | 16.030 km/h | 16.136 km/h | +0.661% |
| Mean congestion level | 0.496 | 0.484 | -2.419% |
| Vehicles still in the network at simulation end | 777 | 463 | -40.4% |

These values describe this controlled experiment only. Approach-level results must be checked together with network averages.

---

## 2. System Architecture

```text
Longdo Traffic API
        |
        v
EventBridge -> AWS Lambda -> Amazon S3 raw JSON
                                |
                                v
                    Local ETL and validation
                                |
             +------------------+------------------+
             |                  |                  |
             v                  v                  v
      Congestion features   Fuzzy risk       ML prediction
             |                  |                  |
             +------------------+------------------+
                                |
                                v
                 Prediction-enhanced recommendations
                         |                 |
                         v                 v
                  Glue / Athena     Streamlit dashboard

SUMO network + routes + detectors + railway state
                         |
                         v
                  TraCI measurement loop
                         |
                         v
           Fuzzy movement priority and fairness
                         |
                         v
       Deterministic safety and transition manager
                         |
                         v
           Signal state, logs, validation, report tables
```

The edge/simulation controller is separated from the cloud analytics layer. In a future field system, safety-critical signal and railway logic should remain local and fail-safe; AWS should support history, monitoring, forecasting, and audit.

---

## 3. Repository Structure

```text
smart-intersection-aws-mlops/
|-- aws/
|   |-- architecture/                 # AWS design documentation
|   |-- athena/                       # Athena SQL queries
|   |-- iam/                          # Example IAM policy
|   `-- lambda/                       # Longdo-to-S3 Lambda function
|-- config/                           # Sampling points and project configuration
|-- dashboard/                        # Streamlit application
|-- data/
|   |-- raw/                          # Local raw input; ignored by Git
|   |-- processed/                    # Intermediate data; ignored by Git
|   |-- curated/                      # Analytical and SUMO summary outputs
|   `-- sumo_outputs/                 # Large raw SUMO logs; ignored by Git
|-- models/                           # Trained model artifacts and metadata
|-- reports/
|   |-- figures/                      # Analytics and final SUMO figures
|   `-- tables/                       # Report-ready CSV tables
|-- src/
|   |-- processing/                   # Raw JSON to structured CSV
|   |-- features/                     # Congestion feature engineering
|   |-- decision/                     # Fuzzy risk, signal control, recommendations
|   |-- models/                       # Model comparison and training
|   |-- simulation/                   # SUMO build, run, preparation, validation
|   `-- visualization/                # Report chart generation and cleaning
|-- sumo_scenario/asok_makkasan_final/ # Editable SUMO XML scenario
|-- smart_intersection_latex_report/  # Original proposal in Springer format
|-- Older Proposal Report/            # Archived pre-Springer proposal and figures
|-- Continuation Fuzzy Logic Proposed Report/
|                                      # Latest Fuzzy continuation report
|-- OPEN_SUMO_GUI.bat                  # GUI helper
|-- RUN_SUMO_FULL_PIPELINE.bat         # Full SUMO helper
`-- requirements.txt
```

---

## 4. Prerequisites

### Required

- Windows PowerShell
- Python 3.10 or newer
- Git
- [Eclipse SUMO](https://eclipse.dev/sumo/) with `SUMO_HOME` configured

The project was validated with SUMO 1.27.1. A different recent version may work but should be revalidated.

### Optional

- AWS account for Lambda, S3, Glue, and Athena evidence
- MiKTeX or TeX Live for compiling the reports
- VS Code with LaTeX Workshop

Verify SUMO:

```powershell
echo $env:SUMO_HOME
sumo --version
netconvert --version
```

The simulation scripts import `traci` and `sumolib` from `%SUMO_HOME%\tools`; separate pip installation is not required.

---

## 5. Installation

### Step 1 - Clone the repository

```powershell
git clone https://github.com/Waranon021/smart-intersection-aws-mlops.git
cd smart-intersection-aws-mlops
```

### Step 2 - Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Step 3 - Install Python dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Step 4 - Configure local environment variables

Copy `.env.example` to `.env` and replace placeholders:

```powershell
Copy-Item .env.example .env
```

Example:

```env
LONGDO_API_KEY=replace_with_your_longdo_api_key
LONGDO_RANGE=0.001
AWS_REGION=ap-southeast-7
S3_BUCKET=replace_with_your_s3_bucket_name
ATHENA_DATABASE=smart_intersection_makkasan_athena_db
ATHENA_OUTPUT_LOCATION=s3://replace_with_your_s3_bucket_name/athena-results/
DASHBOARD_DEFAULT_TABLE=prediction_enhanced_recommendations
```

Never commit `.env`, AWS credentials, or API keys.

---

## 6. Phase 1 - Build the AWS/Longdo Analytics Pipeline

AWS collection is optional when the repository already contains suitable local data. For a new collection, deploy `aws/lambda/fetch_longdo_traffic_to_s3.py`, grant the minimum required S3 permission, and trigger it with EventBridge. See [AWS architecture documentation](aws/architecture/aws_architecture.md).

After downloading raw JSON into `data/raw/`, run the following commands from the repository root.

### Step 1 - Flatten and validate raw Longdo JSON

```powershell
python -m src.processing.process_longdo_raw_to_csv
```

Produces structured traffic records, hourly summaries, and data-quality tables.

### Step 2 - Build congestion features

```powershell
python -m src.features.build_congestion_features
```

Creates time features, lag/rolling speed fields, queue-related indicators, and point summaries.

### Step 3 - Calculate fuzzy traffic risk

```powershell
python -m src.decision.fuzzy_risk_logic
```

Produces interpretable low, medium, high, and critical risk records.

### Step 4 - Generate initial recommendations

```powershell
python -m src.decision.recommend_intersection_actions
```

Converts current traffic and risk conditions into operator-facing actions.

### Step 5 - Train and compare prediction models

```powershell
python -m src.models.train_model_comparison
```

Compares baseline, linear, tree-based, and MLP models using time-ordered train/test data.

### Step 6 - Add prediction-enhanced recommendations

```powershell
python -m src.decision.prediction_enhanced_recommendations
```

Updates recommendation priority when the predicted next condition is worse than the current condition.

### Step 7 - Generate and validate report charts

```powershell
python -m src.visualization.make_report_charts
python -m src.visualization.validate_and_clean_charts
```

Charts are saved in `reports/figures/`; chart source tables are saved in `reports/tables/`.

### Step 8 - Run the Streamlit dashboard

```powershell
streamlit run dashboard/streamlit_app.py
```

The dashboard uses local curated CSV files by default. Live Athena queries additionally require valid AWS credentials, a Glue/Athena database, and an Athena result location.

---

## 7. Phase 2 - Run the Fuzzy SUMO Experiment

Run every command from the repository root.

### Step 1 - Validate editable scenario sources

```powershell
python -m src.simulation.validate_asok_makkasan_sources
```

This checks topology, lane connections, railway nodes, routes, detector placement, and required control groups before network generation.

### Step 2 - Build and validate the SUMO network

```powershell
python -m src.simulation.build_asok_makkasan_network
```

Generated file:

```text
sumo_scenario\asok_makkasan_final\asok_makkasan_final.net.xml
```

Do not edit the generated `.net.xml` manually. Edit the plain XML source files and rebuild.

### Step 3 - Inspect geometry only

```powershell
sumo-gui -c sumo_scenario\asok_makkasan_final\simulation.sumocfg
```

Close this GUI before starting a controlled experiment.

### Step 4 - Run the fixed-time baseline

```powershell
python -m src.simulation.run_asok_makkasan_baseline
```

### Step 5 - Run adaptive fuzzy control

```powershell
python -m src.simulation.run_asok_makkasan_fuzzy_control
```

### Step 6 - Prepare comparison tables

```powershell
python -m src.simulation.prepare_asok_makkasan_curated_output_no_pandas
```

### Step 7 - Validate runtime safety and results

```powershell
python -m src.simulation.validate_asok_makkasan_runtime_results
```

### Recommended - Run all SUMO stages together

```powershell
python -m src.simulation.run_asok_makkasan_full_pipeline
```

Windows helper:

```powershell
.\RUN_SUMO_FULL_PIPELINE.bat
```

The successful run should end with runtime validation passing for protected transitions, maximum green, railway priority, and short-road coordination.

---

## 8. Open Fuzzy Control in SUMO GUI

### Using PowerShell

```powershell
$env:SUMO_GUI="1"
$env:SUMO_DELAY_MS="100"
python -m src.simulation.run_asok_makkasan_fuzzy_control
```

Use a smaller delay for a faster run or a larger delay for presentation and screenshots.

Remove the temporary settings afterward:

```powershell
Remove-Item Env:SUMO_GUI
Remove-Item Env:SUMO_DELAY_MS
```

### Using the helper

```powershell
.\OPEN_SUMO_GUI.bat
```

Closing the GUI before the simulation finishes creates a partial raw result file. Back up validated results before running a screenshot session if the final CSV outputs must be preserved.

---

## 9. SUMO Outputs

Large second-by-second results are written locally and excluded from Git:

```text
data\sumo_outputs\asok_makkasan_baseline_results.csv
data\sumo_outputs\asok_makkasan_fuzzy_control_results.csv
```

Curated and report-ready outputs:

```text
data\curated\asok_makkasan_signal_control_results.csv
data\curated\asok_makkasan_signal_control_summary.csv
data\curated\asok_makkasan_signal_control_comparison.csv
data\curated\asok_makkasan_signal_control_overall.csv
reports\tables\asok_makkasan_signal_control_summary.csv
reports\tables\asok_makkasan_signal_control_comparison.csv
reports\tables\asok_makkasan_signal_control_overall.csv
```

Interpret percentage columns as follows:

- negative waiting-time change: fuzzy control reduced waiting;
- negative queue-pressure change: fuzzy control reduced queue per lane;
- positive speed change: fuzzy control increased speed;
- negative congestion change: fuzzy control reduced congestion.

Always inspect each approach row. A favorable network average can hide deterioration on one movement.

---

## 10. Controller Summary

The fuzzy controller evaluates each movement using:

- lane-normalized queue pressure;
- waiting time;
- simulated pedestrian demand;
- conditional bus priority;
- congestion level;
- railway block state;
- time since the movement last received effective service.

The fuzzy output is a movement-priority score and a bounded green request. A deterministic transition manager then decides whether that request can be applied safely.

Key timing values:

| Setting | Value |
|---|---:|
| Control review interval | 10 s |
| Minimum green | 20 s |
| Yellow | 4 s |
| All red | 2 s |
| Maximum ordinary green | 45 s |
| Long-wait fairness limit | 90 s |
| Train warning region | 500 m |

The signal sequence is always:

```text
current green -> yellow -> all red -> next green
```

Railway safety and short-road storage constraints can override an ordinary fuzzy request.

---

## 11. Reports

### Original proposal - Springer format

- Source: [`smart_intersection_latex_report/main.tex`](smart_intersection_latex_report/main.tex)
- PDF: [`smart_intersection_latex_report/main.pdf`](smart_intersection_latex_report/main.pdf)

### Archived pre-Springer proposal

- Source: [`Older Proposal Report/Proposal Report.tex`](Older%20Proposal%20Report/Proposal%20Report.tex)
- PDF: [`Older Proposal Report/Proposal Report.pdf`](Older%20Proposal%20Report/Proposal%20Report.pdf)

### Fuzzy continuation report - Springer format

- Source: [`Continuation Fuzzy Logic Proposed Report/Fuzzy Continuation Report.tex`](Continuation%20Fuzzy%20Logic%20Proposed%20Report/Fuzzy%20Continuation%20Report.tex)
- PDF: [`Continuation Fuzzy Logic Proposed Report/Fuzzy Continuation Report.pdf`](Continuation%20Fuzzy%20Logic%20Proposed%20Report/Fuzzy%20Continuation%20Report.pdf)

Compile a report from its own folder:

```powershell
pdflatex "Report Name.tex"
bibtex "Report Name"       # only when the report uses a .bib database
pdflatex "Report Name.tex"
pdflatex "Report Name.tex"
```

Both Springer report folders include the required `sn-jnl.cls` and bibliography style.

---

## 12. AWS Deployment Summary

1. Create an S3 bucket and prefixes for raw, curated, Athena-ready, report, model, and query-result data.
2. Deploy `aws/lambda/fetch_longdo_traffic_to_s3.py`.
3. Store the Longdo key in Lambda environment variables or an approved secret store.
4. Attach least-privilege IAM permission for S3 writes and logging.
5. Create an EventBridge schedule, for example every 10 minutes.
6. Download raw JSON for local processing or run an equivalent managed ETL job.
7. Upload curated CSV outputs to the Athena-ready S3 prefix.
8. Register tables with AWS Glue.
9. Run queries from `aws/athena/sample_queries.sql`.
10. Configure the Streamlit AWS Live Query section if live cloud evidence is required.

Do not place signal or railway safety actuation behind a cloud-only dependency.

---

## 13. Validation Checklist

Before presenting or regenerating the report:

- [ ] Python dependencies install successfully.
- [ ] `SUMO_HOME`, `sumo`, and `netconvert` are available.
- [ ] Source validation passes.
- [ ] Network generation and generated-network validation pass.
- [ ] Fixed-time and fuzzy runs use the same demand and seed.
- [ ] Runtime safety validation passes.
- [ ] Overall metrics and every approach row are reviewed.
- [ ] GUI screenshots come from the final fuzzy configuration.
- [ ] LaTeX builds without missing figures or undefined references.
- [ ] API keys, `.env`, credentials, and large raw outputs remain outside Git.

---

## 14. Limitations

- The road network is a controlled simplified representation, not survey-grade GIS.
- Traffic demand is synthetic and does not cover every Bangkok traffic pattern.
- The reported experiment uses one main demand profile and seed.
- Motorcycle filtering, informal stopping, incidents, weather, and human behavior are simplified.
- Pedestrian demand is a controller input rather than a fully calibrated pedestrian simulation.
- Bus priority does not yet use complete timetables, passenger load, or service reliability targets.
- Detector failure, noise, and communication delay require additional testing.
- Fuzzy membership breakpoints and rule weights require field calibration.
- Network averages can improve while an individual approach becomes worse.
- The railway model does not replace authoritative interlocking or fail-safe equipment.
- Field counts, hardware-in-the-loop tests, supervised trials, and rollback procedures are required before deployment.

---

## 15. Documentation

- [Beginner SUMO guide](RUN_ASOK_MAKKASAN_SUMO.md)
- [Final rail-close run guide](RUN_RAIL_CLOSE_LAYOUT_FINAL.md)
- [Short-road and railway protection](SHORT_ROAD_RAILWAY_PROTECTION_FINAL.md)
- [Code presentation guide](CODE_PRESENTATION_GUIDE.md)
- [Code documentation audit](CODE_DOCUMENTATION_AUDIT.md)
- [Final scenario geometry](sumo_scenario/asok_makkasan_final/SCENARIO_GEOMETRY.md)
- [AWS architecture](aws/architecture/aws_architecture.md)

---

## 16. Data and Security Policy

Included in Git:

- source code and safe configuration examples;
- editable SUMO XML sources;
- documentation and run guides;
- selected report figures and small summary tables;
- LaTeX sources and submission PDFs.

Excluded from Git:

- `.env`, API keys, AWS credentials, and secret files;
- full raw Longdo downloads;
- large second-by-second SUMO CSV files;
- Python caches, LaTeX auxiliary files, and temporary render folders;
- unnecessary model binaries.

---

## 17. Author and Usage

**Waranon Neamtuptim**<br>
Student ID: **st125934**<br>
GitHub: [Waranon021](https://github.com/Waranon021)<br>
Course: **AT87.9003 : Selected Topic: AI for Smart City**<br>
Institution: **Asian Institute of Technology**

This repository is intended for academic coursework and portfolio demonstration. External use should credit the author and must not describe the prototype as a certified traffic-control or railway-safety system.
