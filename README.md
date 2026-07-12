# Smart Intersection Management for Mixed Traffic

A cloud-assisted decision-support prototype for the **Asok–Din Daeng / Makkasan railway crossing area** in Bangkok, Thailand.

This project was developed for **AT87.9002 Selected Topic: Self-Driving Vehicles in Smart City** and ****AT87.9003 : Selected Topic: AI for Smart City** at the **Asian Institute of Technology (AIT)**. The project proposes a smart intersection management concept for mixed urban traffic and implements a working analytics prototype using **AWS**, **local data processing**, **fuzzy risk scoring**, **machine learning prediction**, **Amazon Athena SQL**, and a **Streamlit dashboard**.

---

## 1. Project Overview

Dense urban intersections are difficult to manage because different road users behave differently. In the Asok–Din Daeng / Makkasan railway crossing area, human-driven cars, motorcycles, buses, pedestrians, and railway-crossing constraints share limited road space. This can create congestion, queue spillback, and unsafe crossing conditions.

The full proposed system includes smart intersection infrastructure such as cameras, roadside sensors, roadside units, V2X communication, traffic signal controller integration, edge/cloud analytics, and operator dashboards.

The implemented prototype focuses on the analytics and decision-support layer. It does **not** directly control real traffic signals. Instead, it demonstrates how traffic speed data can be collected, processed, analyzed, predicted, and converted into operator-facing recommendations.

---

## Final SUMO Extension

A cleaned offline SUMO experiment extends the original AWS decision-support prototype without replacing the real-data evidence. The final proposal includes unequal-lane carriageways, a one-way curved slip road, normal two-lane bidirectional pink-box roads, blue-box straight/left movements, two real railway-crossing nodes, deterministic train events, a fixed-time baseline, and a safety-constrained adaptive fuzzy controller.

The blue-box approaches allow arterial traffic to continue straight or turn left into the pink roads. The pink roads retain normal two-way operation with one lane in each direction. A four-lane orange connecting road was evaluated as an alternative, but the simulation produced severe gridlock and railway spillback; therefore the connector is excluded from the final proposed network.

The final controller guarantees at least 20 seconds of side-road green before an ordinary short-zone clearance request may interrupt it. Clearance is triggered by stopped or blocked short-zone traffic instead of every moving detector observation; an approaching train remains an immediate safety override. Under the final one-hour demand, the two previously starved approaches receive 580 and 553 green seconds, respectively.

The latest geometry correction uses the user-supplied satellite reference near **13°45'01.1"N, 100°33'49.6"E**. The modeled upper and lower road centerlines are now **32 m apart instead of 120 m**, while the previously approved topology and lane counts remain unchanged. Old SUMO result CSV files are intentionally excluded because all results must be regenerated after the geometry correction.

Important guides:

- [`RUN_COMPACT_LAYOUT_FINAL.md`](RUN_COMPACT_LAYOUT_FINAL.md): exact validation, build, experiment, GUI, and output commands for the corrected layout;
- [`RUN_ASOK_MAKKASAN_SUMO.md`](RUN_ASOK_MAKKASAN_SUMO.md): original beginner commands and general result interpretation;
- [`CODE_PRESENTATION_GUIDE.md`](CODE_PRESENTATION_GUIDE.md): file-by-file explanation of the code layers and pipeline connection;
- [`CODE_DOCUMENTATION_AUDIT.md`](CODE_DOCUMENTATION_AUDIT.md): comment and documentation coverage for the final package;
- [`sumo_scenario/asok_makkasan_final/SCENARIO_GEOMETRY.md`](sumo_scenario/asok_makkasan_final/SCENARIO_GEOMETRY.md): corrected compact geometry, detector lengths, and modeling boundary.

The SUMO model is a controlled simplified simulation. It does not claim survey-grade geometry or real traffic-signal deployment.

---

## 2. Main Objectives

The project has the following objectives:

1. Propose a full-scale smart intersection architecture for mixed traffic.
2. Collect traffic speed data from the Longdo Traffic API using AWS Lambda and Amazon EventBridge.
3. Store raw API responses in Amazon S3 as a simple traffic data lake.
4. Convert raw JSON files into structured analytical tables.
5. Create congestion-related features for traffic analysis.
6. Apply fuzzy risk scoring to estimate congestion and queue-spillback risk.
7. Train and compare multiple machine learning models for next 10-minute speed prediction.
8. Generate prediction-enhanced traffic management recommendations.
9. Query curated outputs using AWS Glue and Amazon Athena.
10. Visualize the results through an interactive Streamlit dashboard.

---

## 3. Case Study Area

The selected case study area is the **Asok–Din Daeng / Makkasan railway crossing area** in Bangkok, Thailand.

Three sampling points were used in the prototype:

| Sampling Point ID              | Purpose                | Description                                                     |
| ------------------------------ | ---------------------- | --------------------------------------------------------------- |
| `makkasan_crossing_reference`  | Case reference         | Main Asok–Din Daeng / Makkasan railway crossing reference point |
| `asok_din_daeng_west_approach` | Traffic speed sampling | West approach before the railway crossing                       |
| `asok_din_daeng_east_approach` | Traffic speed sampling | East approach after the railway crossing                        |

These sampling points were selected to observe traffic conditions before, around, and after the crossing area.

---

## 4. System Architecture

The project has two architecture levels.

### 4.1 Proposed Full-Scale Smart Intersection Architecture

The proposed full-scale smart intersection system includes:

* mixed road users: autonomous vehicles, human-driven cars, motorcycles, buses, and pedestrians
* field infrastructure: camera/CCTV, LiDAR/radar, roadside sensors, pedestrian button, roadside unit, and traffic signal controller
* communication layer: V2I/V2X, 4G/5G, and fiber network
* edge/cloud analytics: data fusion, object/event detection, congestion risk analysis, traffic prediction, and decision engine
* recommendation layer: adaptive signal timing suggestion, crossing protection warning, bus priority, emergency priority, and pedestrian safety support
* monitoring layer: dashboard, traffic operator, and performance reports

This architecture represents the target deployment concept for a real smart intersection system.

### 4.2 Implemented AWS Analytics Prototype

The implemented prototype focuses on the data and decision-support layer.

```text
Longdo Traffic API
→ Amazon EventBridge
→ AWS Lambda
→ Amazon S3 raw JSON storage
→ Local ETL and feature engineering
→ Fuzzy risk scoring
→ Machine learning prediction
→ Recommendation generation
→ Amazon S3 curated outputs
→ AWS Glue Data Catalog
→ Amazon Athena SQL
→ Streamlit dashboard
```

This means the project implements the analytics workflow, but it does not directly operate physical cameras, traffic signals, RSU hardware, or V2X infrastructure.

For more detail about the AWS implementation, see [AWS Architecture](aws/architecture/aws_architecture.md).

---

## 5. Data Pipeline

### 5.1 AWS Data Ingestion

Amazon EventBridge triggers an AWS Lambda function every 10 minutes. The Lambda function calls the Longdo Traffic API for each sampling point and stores the response as JSON in Amazon S3.

Raw files are stored using a time-based folder structure:

```text
raw/longdo_traffic_speed/
  year=2026/
    month=06/
      day=DD/
        hour=HH/
          longdo_traffic_speed_YYYYMMDD_HHMMSS.json
```

This structure keeps the collected API responses organized by collection date and hour.

### 5.2 Local Processing

After AWS collection, the raw JSON files are downloaded and processed locally.

The local processing step performs:

* flattening of nested JSON responses
* timestamp cleaning
* road name standardization
* sampling point standardization
* abnormal speed handling
* time-based feature creation
* lag speed and rolling speed calculation
* congestion indicator calculation
* preparation for fuzzy risk scoring
* preparation for machine learning prediction
* recommendation table generation

This local processing step acts as the bridge between the raw AWS data lake and the final dashboard outputs.

### 5.3 Curated Data Outputs

The processed results are saved as curated CSV files.

Important curated outputs include:

| Output Table                               | Purpose                                              |
| ------------------------------------------ | ---------------------------------------------------- |
| `congestion_features.csv`                  | Feature-engineered traffic records                   |
| `fuzzy_risk_scores_validated.csv`          | Fuzzy risk scoring records                           |
| `intersection_recommendations.csv`         | Rule-based smart intersection recommendations        |
| `prediction_enhanced_recommendations.csv`  | Final recommendation table enhanced by ML prediction |
| `prediction_enhanced_summary_by_point.csv` | Point-level summary for dashboard and report         |
| `model_comparison_metrics.csv`             | Machine learning model comparison results            |

---

## 6. Fuzzy Risk Scoring

Fuzzy risk scoring was used because traffic conditions are not always simply safe or unsafe. A road segment can be moderately congested, highly congested, or close to critical depending on speed, queue-spillback risk, and crossing context.

The fuzzy logic layer converts speed and queue-related conditions into interpretable risk levels:

* `low`
* `medium`
* `high`
* `critical`

This makes the output easier for a traffic operator to interpret than raw speed values alone.

---

## 7. Machine Learning Prediction

The project compares several machine learning models for next 10-minute speed prediction.

| Model               | Role in the Experiment                                  |
| ------------------- | ------------------------------------------------------- |
| Last Value Baseline | Simple benchmark that repeats the latest observed speed |
| Linear Regression   | Interpretable statistical benchmark                     |
| Random Forest       | Non-linear tree-based model                             |
| Gradient Boosting   | Strong tree-based model for tabular data                |
| MLP Neural Network  | Neural network experiment aligned with the course topic |

Random Forest was selected as the final model because it achieved the best RMSE and R² in this experiment. Gradient Boosting had slightly better MAE, but RMSE was prioritized because large prediction errors are more important in traffic safety and queue-spillback situations.

The ML model is used as a decision-support signal. It is not used as an autonomous traffic controller.

---

## 8. Recommendation Logic

The final system converts traffic analytics, fuzzy risk scores, and ML prediction results into operator-facing recommendations.

Example recommendation states include:

* `normal_monitoring`
* `elevated_monitoring`
* `queue_spillback_watch`
* `proactive_queue_spillback_watch`
* `critical_crossing_protection`
* `proactive_crossing_protection_warning`

Example recommendation actions include:

* prepare downstream clearance priority
* prepare upstream holding
* issue crossing-clearance warning
* maintain pedestrian safety monitoring
* allow bus priority only when downstream clearance is available
* increase monitoring near the railway crossing when risk increases

The recommendation logic is designed to support human traffic operators rather than replace them.

---

## 9. Streamlit Dashboard

The Streamlit dashboard provides an interactive interface for reviewing the project results.

Main dashboard sections include:

1. System Overview
2. Traffic Analytics
3. Fuzzy Risk and Smart Intersection Recommendations
4. Machine Learning Prediction Layer
5. Current Speed vs Predicted Next 10-Minute Speed
6. AWS Live Query and Data Lake Evidence

The dashboard can read local curated CSV files by default. It can also run live Athena SQL queries when AWS credentials and Athena configuration are available.

Example dashboard metrics include:

| Metric                |      Value |
| --------------------- | ---------: |
| Records               |      3,024 |
| Sampling Points       |          3 |
| Average Speed         | 20.20 km/h |
| Average Risk          |      39.79 |
| High-Priority Records |      1,448 |
| ML-Triggered Upgrades |      1,257 |

---

## 10. AWS Evidence

The project includes AWS-based evidence through:

* Amazon S3 raw data lake prefixes
* Amazon S3 curated data outputs
* AWS Lambda ingestion function
* Amazon EventBridge schedule
* AWS Glue Data Catalog tables
* Amazon Athena SQL queries
* Streamlit live Athena query tab

Example Athena queries include:

* table row count validation
* average speed and fuzzy risk by sampling point
* high-priority prediction-enhanced alerts
* hourly risk trend
* recommendation summary by sampling point
* source quality and Longdo source type checks

The Athena query file is located at:

```text
aws/athena/sample_queries.sql
```

For more detail about the AWS implementation, see [AWS Architecture](aws/architecture/aws_architecture.md).

---

## 11. Repository Structure

```text
smart-intersection-aws-mlops/
├── aws/
│   ├── architecture/
│   │   └── aws_architecture.md
│   ├── athena/
│   │   └── sample_queries.sql
│   ├── iam/
│   │   └── lambda_s3_put_policy.json
│   └── lambda/
│       └── fetch_longdo_traffic_to_s3.py
│
├── config/
│   ├── points_makkasan.json
│   └── project_config.yaml
│
├── dashboard/
│   └── streamlit_app.py
│
├── data/
│   └── curated/
│       └── sample or final analytical CSV outputs
│
├── docs/
│   ├── data_dictionary.md
│   ├── limitations.md
│   ├── methodology.md
│   ├── project_scope.md
│   └── system_architecture.md
│
├── notebooks/
│   ├── 01_data_quality_check.ipynb
│   ├── 02_visual_analytics.ipynb
│   ├── 03_congestion_features.ipynb
│   └── 04_ml_experiment.ipynb
│
├── reports/
│   ├── figures/
│   └── tables/
│
├── smart_intersection_latex_report/
│   ├── main.tex
│   └── main.pdf
│
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

---

## 12. Setup Instructions

### 12.1 Clone the Repository

```bash
git clone https://github.com/Waranon021/smart-intersection-aws-mlops.git
cd smart-intersection-aws-mlops
```

### 12.2 Create a Python Environment

```bash
python -m venv .venv
```

Activate the environment on Windows:

```powershell
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 12.3 Configure Environment Variables

Create a `.env` file based on `.env.example`.

```env
LONGDO_API_KEY=replace_with_your_longdo_api_key
LONGDO_RANGE=0.001

AWS_REGION=ap-southeast-7
S3_BUCKET=replace_with_your_s3_bucket_name

ATHENA_DATABASE=smart_intersection_makkasan_athena_db
ATHENA_OUTPUT_LOCATION=s3://replace_with_your_s3_bucket_name/athena-results/

DASHBOARD_DEFAULT_TABLE=prediction_enhanced_recommendations
```

Do not commit `.env` to GitHub.

---

## 13. Running the Dashboard

Run the Streamlit dashboard from the project root:

```bash
streamlit run dashboard/streamlit_app.py
```

The dashboard reads local curated CSV files by default. AWS Live Query requires:

* configured AWS credentials
* an Athena database
* an Athena output location
* Glue Data Catalog tables created from Athena-ready S3 folders

---

## 14. AWS Setup Summary

The AWS setup follows this high-level process:

1. Create an S3 bucket.
2. Create the `raw/`, `processed/`, `curated/`, `athena_curated/`, `reports/`, `models/`, and `athena-results/` prefixes.
3. Create a Lambda function for Longdo API ingestion.
4. Attach an IAM policy that allows Lambda to write raw JSON files to S3.
5. Create an EventBridge schedule to trigger Lambda every 10 minutes.
6. Upload curated CSV outputs to `athena_curated/`.
7. Create or run a Glue Crawler over the `athena_curated/` prefix.
8. Query the created tables using Athena.
9. Connect the Streamlit dashboard to local CSV files and optional live Athena queries.

Detailed AWS documentation is available in [AWS Architecture](aws/architecture/aws_architecture.md).

---


## Final Rail-Close SUMO Safety Release

The final SUMO scenario keeps the tightly spaced road and railway geometry: 32 m between the upper
and lower road centerlines and 60 m between the west and east signal columns. Two real SUMO
`rail_crossing` nodes and bidirectional train routes remain in the network.

The adaptive controller now coordinates each signal before the track with the signal after the
track. Entry traffic is released only after downstream clearance is physically green, the short
exit zone has storage space, and no railway block is active. Exact detector bounds, map-verified
the excluded orange connector, keep-clear junctions, spillback holds, yellow/all-red transitions,
and runtime validation are included.

Run the final pipeline from the repository root:

```powershell
python -m src.simulation.run_asok_makkasan_full_pipeline
```

Implementation details and report wording are documented in
[SHORT_ROAD_RAILWAY_PROTECTION_FINAL.md](SHORT_ROAD_RAILWAY_PROTECTION_FINAL.md).

---

## 15. Data Policy

Raw JSON files from the API are excluded from GitHub because they contain many timestamped files and make the repository unnecessarily large.

The repository should include:

* source code
* dashboard code
* sample queries
* architecture documentation
* safe configuration examples
* report files
* selected figures and summary tables
* small curated sample outputs if needed

The repository should not include:

* API keys
* `.env`
* AWS credentials
* full raw data dump
* temporary files
* cache files
* large model artifacts unless necessary

---

## 16. Limitations

This project is a decision-support prototype, not a production traffic control system.

Main limitations:

* Longdo Traffic API provides speed and source type, but not direct accident labels.
* Vehicle type composition is not directly observed.
* Pedestrian flow is not directly measured.
* Bus GPS and emergency vehicle data are not directly integrated.
* Lane-level queue length and traffic signal phase data are not available.
* The ML model is trained on short-term collected data.
* Fuzzy rules are interpretable but require expert calibration before real deployment.
* The system does not directly control physical traffic signals.

---

## 17. Future Work

Future improvements could include:

* direct CCTV or computer vision integration
* V2X / RSU simulation
* pedestrian detection
* bus priority data integration
* traffic signal phase and timing data
* longer-term data collection
* digital twin simulation
* cloud-based model training
* automated dashboard deployment
* real-time alert notification

---

## 18. Prototype Scope

This repository demonstrates an academic prototype of a smart intersection decision-support system.

Implemented parts:

* AWS Lambda traffic data ingestion
* Amazon EventBridge scheduling
* Amazon S3 raw and curated data organization
* local ETL and feature engineering
* fuzzy risk scoring
* machine learning model comparison
* prediction-enhanced recommendation logic
* Athena SQL evidence
* Streamlit dashboard

Not implemented in this prototype:

* real traffic signal control
* direct CCTV processing
* physical RSU deployment
* real V2X communication
* production-grade traffic control automation
* real-time enforcement or emergency dispatch integration

The system should be understood as a proof-of-concept analytics prototype that supports traffic operators with faster, data-driven situational awareness.

---

## 19. Author

**Waranon Neamtuptim**
Student ID: **st125934**
GitHub: [Waranon021](https://github.com/Waranon021)
Course: **AT87.9002 Selected Topic: Self-Driving Vehicles in Smart City** and **AT87.9003 : Selected Topic: AI for Smart City**
Institution: **Asian Institute of Technology (AIT)**
Faculty: **Faculty of Advanced Science and Technology (FAST)**

---

## 20. License and Usage

This project is developed for academic coursework and portfolio demonstration. External use should credit the author and should not treat the prototype as a certified traffic control system.

### Final rail-close demand calibration

The final SUMO scenario uses a heavy but operational synthetic demand profile calibrated for the
6.0-9.2 m railway-adjacent storage links. Road-flow periods are 1.75 times the former wide-layout
stress-test periods; bus and train schedules are unchanged. This prevents geometry-driven total
gridlock from hiding the effect of signal control while retaining visible congestion for the report.
