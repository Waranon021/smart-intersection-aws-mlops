"""Prediction-enhanced recommendation pipeline for the original AWS/Longdo prototype.

Presentation role
-----------------
This file loads the recommendation dataset and the best next-10-minute speed model, calculates
short-term predicted conditions, upgrades operational recommendation states when deterioration is
expected, and exports curated summaries, alert examples, and report charts. The output becomes the
main dataset read by dashboard/streamlit_app.py.

Pipeline connection
-------------------
process_longdo_raw_to_csv.py -> build_congestion_features.py -> fuzzy_risk_logic.py ->
recommend_intersection_actions.py -> train_model_comparison.py -> this file -> dashboard/report.
Inline comments explain model fallback behavior, prediction interpretation, and the boundary
between operator recommendations and direct signal actuation.
"""

from pathlib import Path                                                       # Path library for stable project-folder navigation across terminal locations.

import joblib                                                                  # Joblib library for loading trained scikit-learn model pipeline.
import matplotlib.pyplot as plt                                                # Matplotlib library for prediction-enhanced report charts.
import pandas as pd                                                            # Pandas library for recommendation enhancement, grouping, and CSV export.


PROJECT_ROOT       = Path(__file__).resolve().parents[2]                       # Project root resolved from src/decision/ script location.
RECOMMEND_INPUT    = PROJECT_ROOT / "data" / "curated" / "intersection_recommendations.csv"    # Row-level recommendation dataset created by recommendation engine.
METRICS_INPUT      = PROJECT_ROOT / "reports" / "tables" / "model_comparison_metrics.csv"       # Model comparison table created by train_model_comparison.py.
BEST_MODEL_PATH    = PROJECT_ROOT / "models" / "best_speed_next_10min_model.pkl"                # Saved best model artifact when ML model beats baseline.
CURATED_DIR        = PROJECT_ROOT / "data" / "curated"                         # Curated output folder for prediction-enhanced recommendation datasets.
REPORT_TABLE_DIR   = PROJECT_ROOT / "reports" / "tables"                       # Report table folder for summary and alert evidence.
REPORT_FIGURE_DIR  = PROJECT_ROOT / "reports" / "figures"                      # Report figure folder for prediction-enhanced charts.
OUTPUT_PATH        = CURATED_DIR / "prediction_enhanced_recommendations.csv"    # Main output dataset with predicted speed and proactive recommendations.
SUMMARY_OUTPUT     = CURATED_DIR / "prediction_enhanced_summary_by_point.csv"   # Point-level summary of prediction-enhanced recommendations.
REPORT_SUMMARY     = REPORT_TABLE_DIR / "prediction_enhanced_summary_by_point.csv"    # Report-ready copy of prediction-enhanced point summary.
TOP_ALERTS_OUTPUT  = REPORT_TABLE_DIR / "top_prediction_alerts.csv"             # Report-ready table of highest-priority proactive alerts.

DPI                = 200                                                        # Figure export resolution for report-ready images.
MAIN_POINT_ID      = "makkasan_crossing_reference"                             # Main case-study point for railway-crossing prediction chart.
DEFAULT_FREE_FLOW_SPEED_KMH = 50.0                                             # Urban free-flow baseline used to estimate predicted congestion index.
VERY_LOW_SPEED     = 10.0                                                       # Very-low predicted speed threshold for severe short-term warning.
LOW_SPEED          = 20.0                                                       # Low predicted speed threshold for proactive queue-spillback warning.
HIGH_CONGESTION    = 0.60                                                       # High predicted congestion threshold.
SEVERE_CONGESTION  = 0.80                                                       # Severe predicted congestion threshold.


NUMERIC_FEATURES   = [                                                         # Numeric features expected by the trained model pipeline.
    "hour",                                                                    # Hour of day captures traffic pattern.
    "minute",                                                                  # Minute captures 10-minute collection interval.
    "is_weekend",                                                              # Weekend flag captures weekday/weekend traffic difference.
    "is_morning_peak",                                                         # Morning peak flag captures commuting-period behavior.
    "is_evening_peak",                                                         # Evening peak flag captures evening congestion behavior.
    "is_rush_hour",                                                            # Rush-hour flag captures peak-period condition.
    "analysis_speed_kmh",                                                      # Current cleaned speed.
    "analysis_speed_lag_1",                                                     # Previous 10-minute cleaned speed.
    "analysis_speed_lag_2",                                                     # Previous 20-minute cleaned speed.
    "analysis_speed_lag_3",                                                     # Previous 30-minute cleaned speed.
    "analysis_speed_rolling_30min",                                             # Rolling 30-minute cleaned speed.
    "analysis_speed_rolling_60min",                                             # Rolling 60-minute cleaned speed.
    "congestion_index",                                                        # Current congestion index.
    "fuzzy_risk_score",                                                        # Current fuzzy risk score.
    "queue_spillback_risk_score",                                               # Current queue-spillback risk score.
    "source_weight",                                                           # Longdo source confidence weight.
    "potential_speed_outlier",                                                  # Potential outlier flag.
]                                                                              # End of numeric feature list.


CATEGORICAL_FEATURES = [                                                       # Categorical features expected by the trained model pipeline.
    "point_id",                                                                 # Sampling point identifier.
    "road",                                                                     # Longdo snapped road name.
    "longdo_source",                                                            # Longdo source type such as real-time or predicted.
]                                                                              # End of categorical feature list.


def to_numeric_boolean(df: pd.DataFrame, column: str) -> pd.Series:
    # Boolean-to-numeric converter.
    # Main purpose: make CSV-loaded boolean columns compatible with machine-learning input.
    # True-style values become 1; False-style or missing values become 0.

    if column not in df.columns:                                                # Missing-column check for optional boolean features.
        return pd.Series(0, index=df.index)                                     # Zero series returned when column is absent.

    return (                                                                    # Converted boolean feature returned.
        df[column]                                                              # Source boolean-style column selected.
        .fillna(False)                                                          # Missing values treated as False.
        .astype(str)                                                            # Values converted into string for consistent parsing.
        .str.strip()                                                            # Extra whitespace removed.
        .str.lower()                                                            # Text normalized to lowercase.
        .isin(["true", "1", "yes"])                                             # True-style values detected.
        .astype(int)                                                            # Boolean result converted into 1 or 0.
    )


def load_best_model_name() -> str:
    # Best-model-name loader.
    # Main purpose: read model comparison metrics and identify the best model selected by lowest RMSE.
    # This name is used for report traceability and fallback logic.

    if not METRICS_INPUT.exists():                                              # Metrics file availability checked.
        return "Unknown"                                                        # Unknown returned when model comparison file is missing.

    metrics_df = pd.read_csv(METRICS_INPUT)                                     # Model comparison metrics loaded.

    if metrics_df.empty or "model" not in metrics_df.columns:                   # Empty or invalid metrics table checked.
        return "Unknown"                                                        # Unknown returned when model column is unavailable.

    return str(metrics_df.iloc[0]["model"])                                     # First row returned because metrics table was sorted by RMSE.


def prepare_prediction_features(df: pd.DataFrame) -> pd.DataFrame:
    # Prediction feature preparation.
    # Main purpose: recreate the same feature columns used during model training.
    # This allows the trained model to generate predicted speed for every recommendation row.

    df = df.copy()                                                              # Defensive copy created before feature preparation.

    df["collected_at_bangkok"] = pd.to_datetime(                                # Timestamp converted into pandas datetime format.
        df["collected_at_bangkok"],                                             # Bangkok timestamp column selected.
        errors="coerce",                                                        # Invalid timestamps converted into missing datetime values.
    )

    df = df.sort_values(["point_id", "collected_at_bangkok"]).reset_index(drop=True)    # Records sorted by point and time for lag features.
    df["analysis_speed_kmh"] = pd.to_numeric(df["analysis_speed_kmh"], errors="coerce")    # Cleaned speed converted into numeric format.
    df["analysis_speed_lag_1"] = df.groupby("point_id")["analysis_speed_kmh"].shift(1)    # Previous 10-minute speed recreated.
    df["analysis_speed_lag_2"] = df.groupby("point_id")["analysis_speed_kmh"].shift(2)    # Previous 20-minute speed recreated.
    df["analysis_speed_lag_3"] = df.groupby("point_id")["analysis_speed_kmh"].shift(3)    # Previous 30-minute speed recreated.

    df["analysis_speed_rolling_30min"] = (                                      # Rolling 30-minute speed recreated.
        df.groupby("point_id")["analysis_speed_kmh"]                            # Speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=3, min_periods=1).mean())         # Three 10-minute records averaged.
    )

    df["analysis_speed_rolling_60min"] = (                                      # Rolling 60-minute speed recreated.
        df.groupby("point_id")["analysis_speed_kmh"]                            # Speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=6, min_periods=1).mean())         # Six 10-minute records averaged.
    )

    boolean_columns = [                                                         # Boolean-style columns required as numeric model input.
        "is_weekend",                                                           # Weekend flag.
        "is_morning_peak",                                                      # Morning peak flag.
        "is_evening_peak",                                                      # Evening peak flag.
        "is_rush_hour",                                                         # Rush-hour flag.
        "potential_speed_outlier",                                              # Potential speed outlier flag.
    ]                                                                          # End of boolean feature list.

    for column in boolean_columns:                                              # Loop through boolean-style columns.
        df[column] = to_numeric_boolean(df, column)                             # Boolean values converted into numeric 1/0.

    numeric_columns = [                                                         # Numeric columns requiring conversion.
        "hour",                                                                 # Hour column.
        "minute",                                                               # Minute column.
        "congestion_index",                                                     # Congestion-index column.
        "fuzzy_risk_score",                                                     # Fuzzy risk score column.
        "queue_spillback_risk_score",                                           # Queue-spillback risk score column.
        "source_weight",                                                        # Source confidence weight column.
    ]                                                                          # End of numeric conversion list.

    for column in numeric_columns:                                              # Loop through numeric columns.
        if column in df.columns:                                                # Column existence checked.
            df[column] = pd.to_numeric(df[column], errors="coerce")             # Column converted into numeric format.

    return df                                                                   # Feature-prepared dataframe returned.


def generate_predictions(df: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    # Prediction generator.
    # Main purpose: apply the saved best model to all recommendation rows.
    # Fallback: when best model artifact is unavailable, current speed is used as last-value baseline prediction.

    df = df.copy()                                                              # Defensive copy created before adding prediction columns.

    best_model_name = load_best_model_name()                                    # Best model name read from metrics table.

    if BEST_MODEL_PATH.exists():                                                # Saved model artifact checked.
        model = joblib.load(BEST_MODEL_PATH)                                    # Best trained model pipeline loaded from models folder.
        X = df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]                         # Model feature matrix selected.
        df["predicted_speed_next_10min"] = model.predict(X)                     # Next 10-minute speed predicted using trained ML pipeline.
        prediction_method = best_model_name                                     # Prediction method recorded as the best model name.
    else:                                                                       # Fallback branch when no model artifact exists.
        df["predicted_speed_next_10min"] = df["analysis_speed_kmh"]             # Last-value baseline prediction uses current speed.
        prediction_method = "Last Value Baseline"                               # Prediction method recorded as baseline.

    df["predicted_speed_next_10min"] = df["predicted_speed_next_10min"].clip(lower=0, upper=80)    # Predicted speed constrained to analysis-safe range.
    df["prediction_method"] = prediction_method                                 # Prediction method column added for traceability.

    return df, prediction_method                                                # Prediction-enhanced dataframe and method returned.


def add_predicted_congestion_fields(df: pd.DataFrame) -> pd.DataFrame:
    # Predicted-congestion field builder.
    # Main purpose: translate predicted speed into predicted congestion level.
    # These fields connect ML output to proactive traffic-management recommendations.

    df = df.copy()                                                              # Defensive copy created before adding predicted congestion fields.

    if "free_flow_speed_kmh" not in df.columns:                                 # Free-flow baseline column availability checked.
        df["free_flow_speed_kmh"] = DEFAULT_FREE_FLOW_SPEED_KMH                 # Default free-flow speed assigned when missing.

    df["free_flow_speed_kmh"] = pd.to_numeric(                                  # Free-flow baseline converted into numeric format.
        df["free_flow_speed_kmh"],                                              # Free-flow speed column selected.
        errors="coerce",                                                        # Invalid values converted into missing numeric values.
    ).fillna(DEFAULT_FREE_FLOW_SPEED_KMH)                                       # Missing values filled with default baseline.

    df["predicted_congestion_index"] = (                                        # Predicted congestion index calculated from predicted speed.
        1 - (df["predicted_speed_next_10min"] / df["free_flow_speed_kmh"])      # Formula mirrors current congestion-index calculation.
    ).clip(lower=0, upper=1)                                                    # Predicted index constrained to valid 0–1 range.

    df["predicted_low_speed_flag"] = df["predicted_speed_next_10min"] <= LOW_SPEED    # Low predicted speed flag added.
    df["predicted_very_low_speed_flag"] = df["predicted_speed_next_10min"] <= VERY_LOW_SPEED    # Very-low predicted speed flag added.
    df["predicted_high_congestion_flag"] = df["predicted_congestion_index"] >= HIGH_CONGESTION    # High predicted congestion flag added.
    df["predicted_severe_congestion_flag"] = df["predicted_congestion_index"] >= SEVERE_CONGESTION    # Severe predicted congestion flag added.

    return df                                                                   # Dataframe with predicted congestion fields returned.


def enhance_operational_state(row: pd.Series) -> str:
    # Prediction-enhanced state classifier.
    # Main purpose: upgrade recommendation state when ML predicts short-term deterioration.
    # Current state remains dominant unless predicted speed suggests proactive intervention.

    current_state       = row.get("operational_state", "normal_monitoring")      # Current recommendation state read from recommendation engine.
    is_crossing         = str(row.get("point_id")) == MAIN_POINT_ID              # Main crossing point checked.
    predicted_very_low  = bool(row.get("predicted_very_low_speed_flag"))         # Predicted very-low-speed flag read.
    predicted_low       = bool(row.get("predicted_low_speed_flag"))              # Predicted low-speed flag read.
    predicted_severe    = bool(row.get("predicted_severe_congestion_flag"))      # Predicted severe-congestion flag read.
    predicted_high      = bool(row.get("predicted_high_congestion_flag"))        # Predicted high-congestion flag read.

    if current_state == "critical_crossing_protection":                         # Existing critical state preserved.
        return current_state                                                    # Critical state returned without downgrade.

    if is_crossing and (predicted_very_low or predicted_severe):                 # Main crossing predicted to deteriorate severely.
        return "proactive_crossing_protection_warning"                          # Proactive crossing-protection warning assigned.

    if predicted_low and predicted_high:                                         # Low predicted speed and high congestion expected.
        return "proactive_queue_spillback_watch"                                # Proactive queue-spillback watch assigned.

    if current_state == "normal_monitoring" and predicted_low:                   # Normal current state but low speed predicted.
        return "proactive_elevated_monitoring"                                  # Proactive monitoring assigned.

    return current_state                                                        # Current state retained when prediction does not require upgrade.


def build_proactive_action(state: str) -> str:
    # Proactive-action mapper.
    # Main purpose: convert prediction-enhanced state into short-term traffic-management action.
    # This action explains how ML prediction supports smart-intersection decision making.

    if state == "proactive_crossing_protection_warning":                        # Proactive crossing warning state.
        return "Prepare upstream hold and crossing-clearance warning because the next 10-minute speed prediction indicates severe slowdown near the railway crossing."

    if state == "proactive_queue_spillback_watch":                              # Proactive queue-spillback watch state.
        return "Prepare downstream-clearance priority because predicted speed indicates likely queue buildup within the next 10 minutes."

    if state == "proactive_elevated_monitoring":                                # Proactive elevated monitoring state.
        return "Increase monitoring frequency because predicted speed suggests upcoming low-speed traffic condition."

    if state == "critical_crossing_protection":                                 # Existing critical crossing state.
        return "Immediately maintain crossing-protection action and prevent additional vehicle release into the crossing zone."

    if state == "queue_spillback_watch":                                        # Existing queue-spillback watch state.
        return "Continue queue-spillback watch and prioritize downstream clearance."

    if state == "rush_hour_adaptive_control":                                   # Existing adaptive control state.
        return "Continue risk-aware adaptive signal timing under safety constraints."

    if state == "elevated_monitoring":                                          # Existing monitoring state.
        return "Continue elevated monitoring and prepare signal adjustment if congestion persists."

    return "Continue normal monitoring with prediction-based awareness."         # Default proactive action.


def calculate_enhanced_priority(row: pd.Series) -> int:
    # Enhanced-priority calculator.
    # Main purpose: combine current control priority with prediction-based upgrades.
    # Higher priority indicates stronger need for proactive operator attention.

    current_priority = int(row.get("control_priority", 1))                      # Current recommendation priority read from recommendation engine.

    enhanced_state = row.get("prediction_enhanced_state", "normal_monitoring")   # Prediction-enhanced state read.

    if enhanced_state in ["critical_crossing_protection", "proactive_crossing_protection_warning"]:    # Critical or proactive crossing-protection state.
        return max(current_priority, 5)                                         # Highest priority returned.

    if enhanced_state in ["queue_spillback_watch", "proactive_queue_spillback_watch"]:    # Queue-spillback watch state.
        return max(current_priority, 4)                                         # High priority returned.

    if enhanced_state in ["rush_hour_adaptive_control", "proactive_elevated_monitoring"]: # Adaptive or proactive monitoring state.
        return max(current_priority, 3)                                         # Medium-high priority returned.

    if enhanced_state == "elevated_monitoring":                                # Elevated monitoring state.
        return max(current_priority, 2)                                         # Medium priority returned.

    return current_priority                                                     # Original priority returned when no upgrade is needed.


def build_enhanced_recommendations(df: pd.DataFrame) -> pd.DataFrame:
    # Prediction-enhanced recommendation builder.
    # Main purpose: combine existing recommendation engine output with next-10-minute speed prediction.
    # Output changes the system from reactive monitoring into proactive decision support.

    df = df.copy()                                                              # Defensive copy created before adding enhanced recommendation columns.
    df["prediction_enhanced_state"] = df.apply(enhance_operational_state, axis=1)    # Prediction-enhanced state generated row by row.
    df["prediction_enhanced_priority"] = df.apply(calculate_enhanced_priority, axis=1)    # Prediction-enhanced priority generated row by row.
    df["proactive_action_recommendation"] = df["prediction_enhanced_state"].apply(build_proactive_action)    # Proactive action text generated.
    df["prediction_triggered_upgrade"] = df["prediction_enhanced_state"] != df["operational_state"]    # Upgrade flag created when prediction changes state.

    return df                                                                   # Enhanced recommendation dataframe returned.


def build_summary_by_point(df: pd.DataFrame) -> pd.DataFrame:
    # Prediction-enhanced point summary builder.
    # Main purpose: summarize proactive warnings and prediction-upgraded states by sampling point.
    # Summary table supports report discussion about how ML prediction improves the recommendation engine.

    summary = (                                                                 # Aggregation pipeline started for point-level summary.
        df.groupby(["point_id", "point_name", "purpose", "road"], dropna=False) # Records grouped by point and road.
        .agg(                                                                   # Prediction-enhanced metrics calculated.
            sample_count=("prediction_enhanced_state", "count"),                # Number of records per point.
            avg_current_speed_kmh=("analysis_speed_kmh", "mean"),               # Average current cleaned speed.
            avg_predicted_speed_next_10min=("predicted_speed_next_10min", "mean"),    # Average predicted next speed.
            avg_predicted_congestion_index=("predicted_congestion_index", "mean"),    # Average predicted congestion index.
            prediction_upgrade_count=("prediction_triggered_upgrade", "sum"),   # Count of prediction-triggered state upgrades.
            max_prediction_priority=("prediction_enhanced_priority", "max"),    # Maximum enhanced priority.
            proactive_crossing_warning_count=("prediction_enhanced_state", lambda s: (s == "proactive_crossing_protection_warning").sum()),    # Count of proactive crossing warnings.
            proactive_queue_watch_count=("prediction_enhanced_state", lambda s: (s == "proactive_queue_spillback_watch").sum()),    # Count of proactive queue-spillback watches.
            proactive_monitoring_count=("prediction_enhanced_state", lambda s: (s == "proactive_elevated_monitoring").sum()),    # Count of proactive monitoring events.
            critical_current_count=("operational_state", lambda s: (s == "critical_crossing_protection").sum()),    # Count of already-critical current states.
        )
        .reset_index()                                                          # Grouped index converted back into normal table columns.
    )

    numeric_columns = [                                                         # Numeric columns selected for clean rounding.
        "avg_current_speed_kmh",                                                 # Average current speed column.
        "avg_predicted_speed_next_10min",                                        # Average predicted speed column.
        "avg_predicted_congestion_index",                                        # Average predicted congestion column.
    ]

    summary[numeric_columns] = summary[numeric_columns].round(2)                # Numeric metrics rounded for report readability.

    return summary                                                              # Point-level prediction-enhanced summary returned.


def export_top_alerts(df: pd.DataFrame) -> None:
    # Top-alert exporter.
    # Main purpose: create a small table of high-priority proactive examples for report discussion.
    # These rows can be used as concrete examples of how the system would assist an operator.

    alert_df = df[df["prediction_enhanced_priority"] >= 4].copy()               # High-priority recommendation records selected.

    alert_df = alert_df.sort_values(                                            # Alerts sorted by priority and predicted congestion severity.
        ["prediction_enhanced_priority", "predicted_congestion_index"],          # Sorting columns selected.
        ascending=[False, False],                                                # Highest priority and highest predicted congestion first.
    )

    selected_columns = [                                                        # Columns selected for compact alert report table.
        "collected_at_bangkok",                                                  # Timestamp of alert.
        "point_id",                                                             # Sampling point identifier.
        "road",                                                                 # Snapped road name.
        "analysis_speed_kmh",                                                    # Current cleaned speed.
        "predicted_speed_next_10min",                                            # ML predicted speed next 10 minutes.
        "fuzzy_risk_score",                                                      # Current fuzzy risk score.
        "queue_spillback_risk_score",                                            # Current queue-spillback risk score.
        "operational_state",                                                     # Original recommendation state.
        "prediction_enhanced_state",                                             # Prediction-enhanced state.
        "prediction_enhanced_priority",                                          # Enhanced priority.
        "proactive_action_recommendation",                                       # Proactive action text.
    ]

    alert_df[selected_columns].head(30).to_csv(                                 # Top 30 high-priority alerts exported.
        TOP_ALERTS_OUTPUT,                                                       # Output path for top alert table.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )


def make_prediction_trend_chart(df: pd.DataFrame) -> None:
    # Prediction trend chart.
    # Main purpose: compare current speed and predicted next-10-minute speed at the main crossing reference point.
    # Chart shows how the ML layer provides short-term look-ahead support.

    main_df = df[df["point_id"] == MAIN_POINT_ID].copy()                         # Main crossing reference point selected.
    main_df = main_df.sort_values("collected_at_bangkok")                        # Records sorted by time for correct line plotting.
    plt.figure(figsize=(14, 6))                                                   # New single figure created for prediction trend.
    plt.plot(main_df["collected_at_bangkok"], main_df["analysis_speed_kmh"], marker="o", markersize=2)    # Current speed plotted.
    plt.plot(main_df["collected_at_bangkok"], main_df["predicted_speed_next_10min"], marker="x", markersize=2)    # Predicted next speed plotted.
    plt.title("Current vs Predicted Next 10-Minute Speed at Makkasan Crossing")   # Chart title added for report interpretation.
    plt.xlabel("Collection Time (Bangkok)")                                      # X-axis label added with timezone context.
    plt.ylabel("Speed (km/h)")                                                   # Y-axis label added with speed unit.
    plt.legend(["Current Capped Speed", "Predicted Next 10-Minute Speed"])       # Legend added to distinguish current and predicted speed.
    plt.grid(True, alpha=0.3)                                                    # Light grid added for easier trend reading.
    plt.gcf().autofmt_xdate()                                                    # Timestamp labels rotated automatically.
    plt.tight_layout()                                                           # Layout adjusted before saving.
    plt.savefig(REPORT_FIGURE_DIR / "current_vs_predicted_speed_main_point.png", dpi=200, bbox_inches="tight")    # Figure exported to report folder.
    plt.close()                                                                  # Figure closed after export.


def make_upgrade_distribution_chart(df: pd.DataFrame) -> None:
    # Prediction-upgrade distribution chart.
    # Main purpose: count how often ML prediction upgrades recommendation state by sampling point.
    # Chart explains whether ML adds practical proactive value to the decision-support system.

    chart_data = (                                                               # Aggregation pipeline started for upgrade count.
        df.groupby("point_id")["prediction_triggered_upgrade"]                   # Upgrade flag grouped by sampling point.
        .sum()                                                                  # Number of upgrades counted.
        .sort_values(ascending=False)                                            # Points sorted by upgrade count.
    )

    plt.figure(figsize=(12, 6))                                                   # New single figure created for upgrade distribution chart.
    plt.bar(chart_data.index, chart_data.values)                                 # Bar chart generated for prediction-triggered upgrades.
    plt.title("Prediction-Triggered Recommendation Upgrades by Sampling Point")   # Chart title added for report interpretation.
    plt.xlabel("Sampling Point")                                                  # X-axis label added for location context.
    plt.ylabel("Number of Prediction-Triggered Upgrades")                         # Y-axis label added for upgrade count.
    plt.xticks(rotation=20, ha="right")                                           # X-axis labels rotated to prevent overlap.
    plt.grid(axis="y", alpha=0.3)                                                 # Light horizontal grid added for readability.
    plt.tight_layout()                                                            # Layout adjusted before saving.
    plt.savefig(REPORT_FIGURE_DIR / "prediction_upgrade_count_by_point.png", dpi=200, bbox_inches="tight")    # Chart exported to report folder.
    plt.close()                                                                   # Figure closed after export.


def main() -> None:
    # Main prediction-enhanced recommendation pipeline.
    # Pipeline position: runs after model comparison and smart-intersection recommendation generation.
    # Output demonstrates how ML prediction is used for proactive traffic-management recommendations.

    CURATED_DIR.mkdir(parents=True, exist_ok=True)                                # Curated output folder created when missing.
    REPORT_TABLE_DIR.mkdir(parents=True, exist_ok=True)                          # Report table folder created when missing.
    REPORT_FIGURE_DIR.mkdir(parents=True, exist_ok=True)                         # Report figure folder created when missing.

    if not RECOMMEND_INPUT.exists():                                             # Recommendation input availability checked.
        raise FileNotFoundError(f"Recommendation input not found: {RECOMMEND_INPUT}")    # Clear error raised when Step 8 recommendation output is missing.

    df = pd.read_csv(RECOMMEND_INPUT)                                            # Row-level smart-intersection recommendations loaded.
    df = prepare_prediction_features(df)                                         # ML feature columns prepared.
    df, prediction_method = generate_predictions(df)                             # Predicted next-10-minute speed generated.
    df = add_predicted_congestion_fields(df)                                     # Predicted congestion fields created.
    enhanced_df = build_enhanced_recommendations(df)                             # Prediction-enhanced recommendation logic applied.

    summary_df = build_summary_by_point(enhanced_df)                             # Point-level prediction-enhanced summary created.

    enhanced_df.to_csv(                                                          # Main prediction-enhanced recommendation dataset exported.
        OUTPUT_PATH,                                                             # Output path for prediction_enhanced_recommendations.csv.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    summary_df.to_csv(                                                           # Curated point-level summary exported.
        SUMMARY_OUTPUT,                                                          # Output path for prediction-enhanced summary.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    summary_df.to_csv(                                                           # Report-ready summary exported.
        REPORT_SUMMARY,                                                          # Report summary output path.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for report table compatibility.
    )

    export_top_alerts(enhanced_df)                                               # Top proactive alert examples exported.
    make_prediction_trend_chart(enhanced_df)                                     # Current-vs-predicted speed trend chart generated.
    make_upgrade_distribution_chart(enhanced_df)                                 # Prediction-upgrade distribution chart generated.

    print("Prediction-enhanced recommendation generation completed successfully.")    # Console confirmation for successful pipeline execution.
    print(f"Prediction method: {prediction_method}")                              # Prediction method printed for traceability.
    print(f"Output dataset: {OUTPUT_PATH}")                                       # Main output dataset path printed.
    print(f"Summary output: {SUMMARY_OUTPUT}")                                    # Summary output path printed.
    print(f"Top alerts output: {TOP_ALERTS_OUTPUT}")                              # Top alerts table path printed.


if __name__ == "__main__":                                                        # Direct script execution guard.
    main()                                                                       # Main prediction-enhanced recommendation pipeline executed when script runs from terminal.