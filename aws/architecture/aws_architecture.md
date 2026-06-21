# AWS Architecture for Smart Intersection Analytics Prototype

This document explains the AWS architecture used in the **Smart Intersection Management for Mixed Traffic** project. The AWS part of the project supports data ingestion, raw data storage, curated data organization, SQL-based analysis, and dashboard evidence for the Asok–Din Daeng / Makkasan railway crossing case study.

The full smart intersection concept includes field sensors, roadside units, V2X communication, traffic signal controllers, and traffic operators. However, this implemented AWS prototype focuses on the **cloud-assisted analytics and decision-support layer**. It does not directly control real traffic signals.

---

## 1. Purpose of the AWS Architecture

The AWS architecture was designed to answer one main question:

> How can traffic data be collected, stored, processed, queried, and visualized in a reliable way for a smart intersection decision-support prototype?

AWS was used for the following purposes:

* collect traffic speed data automatically
* store raw API responses in a structured data lake
* preserve timestamped traffic records for later analysis
* organize curated outputs for SQL querying
* provide evidence that the prototype has a working cloud data pipeline
* support a Streamlit dashboard with optional live Athena queries

The architecture supports the implemented analytics prototype, while the complete smart intersection deployment remains a proposed future system.

---

## 2. Implemented AWS Services

| AWS Service           | Role in This Project                                                                                 |
| --------------------- | ---------------------------------------------------------------------------------------------------- |
| Amazon EventBridge    | Triggers the Lambda function on a fixed schedule                                                     |
| AWS Lambda            | Calls the Longdo Traffic API and writes raw JSON data to S3                                          |
| Amazon S3             | Stores raw JSON files, curated CSV outputs, report assets, model artifacts, and Athena query results |
| AWS Glue Crawler      | Scans Athena-ready folders in S3 and detects table schemas                                           |
| AWS Glue Data Catalog | Stores metadata tables used by Athena                                                                |
| Amazon Athena         | Runs SQL queries directly over curated traffic data stored in S3                                     |
| Streamlit Dashboard   | Displays local curated outputs and optional live Athena query results                                |

---

## 3. High-Level Architecture Flow

```text
Longdo Traffic API
→ Amazon EventBridge
→ AWS Lambda
→ Amazon S3 raw data lake
→ Local ETL / Feature Engineering / Fuzzy Risk / ML / Recommendations
→ Amazon S3 curated data layer
→ AWS Glue Crawler
→ AWS Glue Data Catalog
→ Amazon Athena SQL
→ Streamlit Dashboard
```

The project separates the system into two parts:

1. **AWS ingestion and query layer**
   AWS is used to collect, store, catalog, and query traffic data.

2. **Local analytics processing layer**
   Local Python scripts and notebooks are used for ETL, feature engineering, fuzzy risk scoring, machine learning prediction, and recommendation generation.

This design keeps the project practical for an academic prototype while still showing real AWS integration.

---

## 4. Architecture Diagram

```mermaid
flowchart LR
    subgraph Source["Data Source"]
        Longdo["Longdo Traffic API"]
    end

    subgraph Ingestion["AWS Ingestion Layer"]
        EventBridge["Amazon EventBridge\n10-minute schedule"]
        Lambda["AWS Lambda\nfetch traffic data"]
    end

    subgraph RawLake["Raw Data Lake"]
        S3Raw["Amazon S3\nraw JSON files"]
    end

    subgraph LocalProcessing["Local Processing & ML"]
        ETL["ETL / Cleaning"]
        Feature["Feature Engineering"]
        Fuzzy["Fuzzy Risk Scoring"]
        ML["ML Training & Prediction"]
        Recommend["Recommendation Generation"]
    end

    subgraph CuratedLayer["Curated Data Layer"]
        S3Curated["Amazon S3\ncurated CSV outputs"]
        AthenaCurated["Amazon S3\nathena_curated folders"]
    end

    subgraph AWSAnalytics["AWS Analytics Layer"]
        Glue["AWS Glue Crawler\nData Catalog"]
        Athena["Amazon Athena SQL"]
    end

    subgraph Visualization["Application Layer"]
        Streamlit["Streamlit Dashboard\nLocal Demo + Live Athena Query"]
        Analyst["Traffic Analyst / Operator"]
    end

    Longdo --> Lambda
    EventBridge --> Lambda
    Lambda --> S3Raw

    S3Raw --> ETL
    ETL --> Feature
    Feature --> Fuzzy
    Feature --> ML
    Fuzzy --> Recommend
    ML --> Recommend

    ETL --> S3Curated
    Feature --> S3Curated
    Fuzzy --> S3Curated
    ML --> S3Curated
    Recommend --> S3Curated

    S3Curated --> AthenaCurated
    AthenaCurated --> Glue
    Glue --> Athena
    Athena --> Streamlit
    S3Curated --> Streamlit
    Streamlit --> Analyst
```

---

## 5. Data Ingestion Layer

The ingestion layer is responsible for collecting traffic speed data from the Longdo Traffic API.

### 5.1 EventBridge Schedule

Amazon EventBridge triggers the Lambda function every 10 minutes.

A 10-minute interval was selected because it provides better temporal resolution than hourly collection while still remaining reasonable for a small academic prototype.

### 5.2 Lambda Function

The Lambda function performs the following steps:

1. reads environment variables such as the API key and S3 bucket name
2. loops through the configured sampling points
3. calls the Longdo Traffic API for each point
4. captures the API response, status code, request coordinates, and metadata
5. creates a JSON record for the collection time
6. writes the JSON file into Amazon S3

The Lambda code is stored in:

```text
aws/lambda/fetch_longdo_traffic_to_s3.py
```

### 5.3 Lambda Output Example

Each Lambda run creates one JSON file containing all sampling point results for that collection time.

The JSON record includes:

* collection timestamp in Bangkok time
* source name
* case study name
* point count
* point ID
* point name
* request longitude and latitude
* API status code
* API response data
* road name
* direction
* speed
* Longdo source type

---

## 6. Raw S3 Data Lake Structure

Raw API responses are stored in Amazon S3 using a time-based folder structure.

```text
raw/
└── longdo_traffic_speed/
    └── year=2026/
        └── month=06/
            └── day=DD/
                └── hour=HH/
                    └── longdo_traffic_speed_YYYYMMDD_HHMMSS.json
```

Example path:

```text
raw/longdo_traffic_speed/year=2026/month=06/day=12/hour=15/longdo_traffic_speed_20260612_150442.json
```

This structure is useful because:

* raw files are organized by collection time
* each collection event can be traced back
* files can be downloaded later for local processing
* the folder structure can support future partition-based processing

---

## 7. Local Processing Layer

The local processing layer converts raw API JSON files into analytical tables.

This step was done locally instead of fully on AWS because the project is an academic prototype. Running additional cloud processing services such as SageMaker, Glue ETL jobs, or ECS would add cost and complexity beyond the required scope.

Local processing performs:

* JSON flattening
* timestamp standardization
* road name cleaning
* point ID standardization
* abnormal speed handling
* time feature creation
* lag speed calculation
* rolling speed calculation
* congestion indicator creation
* fuzzy risk scoring
* machine learning model comparison
* next 10-minute speed prediction
* prediction-enhanced recommendation generation

The local layer is the bridge between the raw AWS data lake and the final dashboard outputs.

---

## 8. Curated Data Layer

After local processing, curated CSV outputs are uploaded back to Amazon S3.

The project uses two main curated locations.

### 8.1 General Curated Folder

```text
curated/
```

This folder stores general processed outputs and final analytical CSV files.

Example files:

```text
curated/congestion_features.csv
curated/fuzzy_risk_scores_validated.csv
curated/intersection_recommendations.csv
curated/prediction_enhanced_recommendations.csv
curated/prediction_enhanced_summary_by_point.csv
curated/recommendation_summary_by_point.csv
```

### 8.2 Athena-Ready Curated Folder

```text
athena_curated/
```

This folder is organized in a query-friendly way for AWS Glue and Athena.

Example structure:

```text
athena_curated/
├── congestion_features/
│   └── congestion_features.csv
├── fuzzy_risk_scores_validated/
│   └── fuzzy_risk_scores_validated.csv
├── intersection_recommendations/
│   └── intersection_recommendations.csv
├── prediction_enhanced_recommendations/
│   └── prediction_enhanced_recommendations.csv
├── prediction_enhanced_summary_by_point/
│   └── prediction_enhanced_summary_by_point.csv
└── recommendation_summary_by_point/
    └── recommendation_summary_by_point.csv
```

This folder design helps Glue create cleaner tables and avoids confusion from placing many unrelated CSV files in one folder.

---

## 9. Glue and Athena Layer

### 9.1 AWS Glue Crawler

AWS Glue Crawler scans the `athena_curated/` folder and creates table metadata in the Glue Data Catalog.

The crawler detects:

* table names
* column names
* data types
* source S3 locations
* file format classification

The resulting tables are then available in Amazon Athena.

### 9.2 Glue Data Catalog

The Glue Data Catalog stores metadata for the Athena tables.

Main tables include:

| Table                                  | Purpose                                        |
| -------------------------------------- | ---------------------------------------------- |
| `prediction_enhanced_recommendations`  | Main final analytical and recommendation table |
| `intersection_recommendations`         | Rule-based recommendation outputs              |
| `fuzzy_risk_scores_validated`          | Fuzzy risk scoring records                     |
| `congestion_features`                  | Feature-engineered traffic records             |
| `prediction_enhanced_summary_by_point` | Point-level summary for report and dashboard   |
| `recommendation_summary_by_point`      | Recommendation summary by sampling point       |

### 9.3 Amazon Athena

Amazon Athena is used to run SQL queries over the curated CSV data stored in S3.

Athena queries are used for:

* validating row counts
* checking average speed by point
* checking average fuzzy risk by point
* finding high-priority alerts
* reviewing recommendation outputs
* exporting evidence tables for the report
* supporting the live query tab in the Streamlit dashboard

Sample SQL queries are stored in:

```text
aws/athena/sample_queries.sql
```

---

## 10. Dashboard Integration

The Streamlit dashboard has two data modes.

### 10.1 Local CSV Mode

In local mode, the dashboard reads curated CSV files from the local project folder.

This mode is useful because:

* the dashboard can run without AWS credentials
* presentation can continue even if the network is unstable
* data visualizations load quickly
* curated outputs can be reviewed offline

### 10.2 AWS Live Query Mode

In AWS live query mode, the dashboard uses Amazon Athena to run selected SQL queries.

This mode is useful because:

* it proves that the S3 + Glue + Athena pipeline works
* query results are retrieved from AWS
* the dashboard can show live data lake evidence
* selected SQL queries can be demonstrated during presentation

The dashboard file is stored in:

```text
dashboard/streamlit_app.py
```

---

## 11. S3 Prefixes Used in the Project

The project bucket is organized using the following prefixes:

```text
raw/
processed/
curated/
athena_curated/
reports/
models/
athena-results/
```

| Prefix            | Purpose                                       |
| ----------------- | --------------------------------------------- |
| `raw/`            | Stores raw Longdo API JSON responses          |
| `processed/`      | Stores intermediate processed files if needed |
| `curated/`        | Stores final analytical CSV outputs           |
| `athena_curated/` | Stores Athena-ready CSV folders               |
| `reports/`        | Stores figures, tables, and evidence outputs  |
| `models/`         | Stores trained model artifacts when needed    |
| `athena-results/` | Stores Athena query result outputs            |

---

## 12. IAM Policy

The Lambda function requires permission to write raw JSON data into the S3 bucket.

The policy template is stored in:

```text
aws/iam/lambda_s3_put_policy.json
```

The policy should allow:

* `s3:PutObject` for the raw data prefix
* `s3:ListBucket` for the project bucket

A safe template should use a placeholder such as:

```text
YOUR_BUCKET_NAME
```

before being replaced with the actual bucket name during AWS setup.

API keys and AWS credentials must not be committed to GitHub.

---

## 13. Environment Variables

The Lambda function and dashboard use environment variables for configuration.

Example environment variables:

```text
LONGDO_API_KEY=replace_with_your_longdo_api_key
LONGDO_RANGE=0.001
AWS_REGION=ap-southeast-7
S3_BUCKET=replace_with_your_s3_bucket_name
ATHENA_DATABASE=smart_intersection_makkasan_athena_db
ATHENA_OUTPUT_LOCATION=s3://replace_with_your_s3_bucket_name/athena-results/
```

The repository should include `.env.example`, but not `.env`.

`.env` is ignored because it may contain API keys or AWS-specific settings.

---

## 14. Security Notes

Sensitive values must not be committed to GitHub.

Do not commit:

* Longdo API key
* `.env`
* AWS access key
* AWS secret access key
* AWS session token
* private `.pem` or `.key` files
* personal AWS credentials
* unnecessary private account identifiers

The GitHub repository should only contain safe templates, source code, example configuration, report files, and selected outputs.

---

## 15. Why Local Processing Was Used

The prototype uses local processing for ETL, fuzzy logic, and machine learning.

This decision was made for practical reasons:

* lower AWS cost
* easier debugging
* faster iteration during coursework
* simpler development in VS Code
* easier creation of figures and report tables
* enough for an academic proof-of-concept

In a production system, these steps could be moved to AWS services such as:

* AWS Glue ETL
* Amazon SageMaker
* AWS Step Functions
* Amazon ECS
* Amazon EMR
* AWS Lambda-based processing
* Managed Airflow

For this project, local processing is acceptable because the main goal is to demonstrate a working decision-support pipeline, not a production-grade traffic platform.

---

## 16. Prototype Scope

This AWS architecture is an implemented analytics prototype.

Implemented parts:

* EventBridge scheduled ingestion
* Lambda API collection
* S3 raw JSON storage
* local ETL and feature engineering
* fuzzy risk scoring
* ML model comparison
* prediction-enhanced recommendations
* S3 curated outputs
* Glue table cataloging
* Athena SQL queries
* Streamlit dashboard visualization

Not implemented in this prototype:

* real traffic signal control
* direct CCTV image processing
* physical RSU deployment
* real V2X communication
* live pedestrian detection
* production-grade automated traffic control
* emergency dispatch integration
* certified safety-critical deployment

The system should be understood as a **decision-support prototype**. It supports traffic operators with faster, data-driven situational awareness, but it does not replace human traffic control decisions.

---

## 17. Future AWS Improvements

Future cloud improvements could include:

* AWS Glue ETL jobs for automated processing
* AWS Step Functions for pipeline orchestration
* Amazon SageMaker for model training and model registry
* Amazon EventBridge Pipes for cleaner event integration
* AWS Lambda layers for dependency management
* Amazon QuickSight for BI dashboards
* CloudWatch dashboards and alarms
* automated deployment through AWS CDK or Terraform
* CI/CD workflow through GitHub Actions

These improvements were not required for the current prototype, but they would make the system more scalable and production-ready.

---

## 18. Summary

The AWS architecture demonstrates a working cloud-assisted traffic analytics pipeline.

The main value of the AWS implementation is that it connects:

```text
scheduled data collection
→ cloud storage
→ local analytics processing
→ curated cloud data
→ SQL evidence
→ dashboard visualization
```

This architecture supports the broader smart intersection concept by providing the data and analytics foundation needed for future field integration with sensors, RSU, V2X, and traffic signal systems.
