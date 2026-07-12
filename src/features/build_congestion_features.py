"""Feature-engineering pipeline for flattened Longdo traffic-speed observations.

Presentation role
-----------------
This file reads the processed row-level CSV and derives analysis-safe speed, congestion index,
time features, rush-hour indicators, point context, sequential changes, and queue-spillback proxy
features. The curated congestion_features.csv becomes the direct input to fuzzy_risk_logic.py and
train_model_comparison.py. Inline comments document each engineered feature and clarify which
values are observed, capped, or proxy-based.
"""

from pathlib import Path                                                       # Path library for stable project-folder navigation across different terminal locations.
import pandas as pd                                                            # Pandas library for tabular feature engineering and CSV export.


PROJECT_ROOT       = Path(__file__).resolve().parents[2]                       # Project root resolved from src/features/ script location.
PROCESSED_INPUT    = PROJECT_ROOT / "data" / "processed" / "longdo_traffic_speed_flattened.csv"    # Processed flattened CSV created by the raw JSON processing step.
CURATED_DIR        = PROJECT_ROOT / "data" / "curated"                         # Curated folder for analytical feature tables used by dashboard, fuzzy logic, and ML.
REPORT_TABLE_DIR   = PROJECT_ROOT / "reports" / "tables"                       # Report table folder for presentation-ready summary evidence.
FEATURE_OUTPUT     = CURATED_DIR / "congestion_features.csv"                   # Main output file containing row-level congestion and temporal features.
SUMMARY_OUTPUT     = CURATED_DIR / "congestion_feature_summary_by_point.csv"    # Curated summary table grouped by sampling point.
REPORT_OUTPUT      = REPORT_TABLE_DIR / "congestion_feature_summary_by_point.csv"    # Report-ready copy of the point-level feature summary.
DEFAULT_FREE_FLOW_SPEED_KMH = 50.0                                             # Assumed urban free-flow speed used as baseline for congestion index calculation.
FREE_FLOW_SPEED_BY_POINT = {                                                    # Optional point-specific free-flow speed configuration.
    "makkasan_crossing_reference":     50.0,                                    # Free-flow baseline for main Asok-Din Daeng railway-crossing reference point.
    "asok_din_daeng_west_approach":    50.0,                                    # Free-flow baseline for west approach sampling point.
    "asok_din_daeng_east_approach":    50.0,                                    # Free-flow baseline for east approach sampling point.
}

def classify_speed_level(speed_kmh: float) -> str:
    # Speed-level classifier.
    # Main purpose: convert numeric speed into human-readable traffic condition.
    # Classification supports report interpretation, dashboard labels, and fuzzy-rule input preparation.

    if pd.isna(speed_kmh):                                                      # Missing-speed check before rule-based classification.
        return "unknown"                                                        # Unknown label assigned when speed value is unavailable.

    if speed_kmh <= 10:                                                         # Very low speed threshold for severe congestion or queue-spillback condition.
        return "very_low"                                                       # Very low label indicates critical slow movement.

    if speed_kmh <= 20:                                                         # Low speed threshold for congested urban traffic.
        return "low"                                                            # Low label indicates heavy congestion.

    if speed_kmh <= 35:                                                         # Moderate speed threshold for partially congested movement.
        return "moderate"                                                       # Moderate label indicates unstable or medium traffic condition.

    return "normal"                                                             # Normal label indicates near free-flow or acceptable urban traffic speed.

def classify_congestion_level(congestion_index: float) -> str:
    # Congestion-level classifier.
    # Main purpose: convert congestion index into low, moderate, high, and severe categories.
    # Congestion index close to 1.0 means traffic speed is far below free-flow condition.

    if pd.isna(congestion_index):                                               # Missing-index check before category assignment.
        return "unknown"                                                        # Unknown label assigned when congestion index cannot be calculated.
    if congestion_index >= 0.80:                                                # Severe congestion threshold for very slow movement.
        return "severe"                                                         # Severe label indicates strong queue-spillback concern near the railway crossing.
    if congestion_index >= 0.60:                                                # High congestion threshold for traffic speed far below free flow.
        return "high"                                                           # High label indicates heavy congestion.
    if congestion_index >= 0.30:                                                # Moderate congestion threshold for reduced but still moving traffic.
        return "moderate"                                                       # Moderate label indicates partial congestion.
    return "low"                                                                # Low label indicates traffic speed close to free-flow baseline.

def get_source_weight(longdo_source: str) -> float:
    # Source-weight mapper.
    # Main purpose: assign confidence weight based on Longdo data source type.
    # Real-time records receive higher confidence than predicted records for risk and congestion interpretation.

    if longdo_source == "real-time":                                            # Real-time source check from Longdo response.
        return 1.00                                                             # Full confidence weight assigned to real-time data.
    if longdo_source == "predicted":                                            # Predicted source check from Longdo response.
        return 0.70                                                             # Lower confidence weight assigned to predicted data.
    return 0.50                                                                 # Conservative fallback weight assigned to unknown source type.

def build_congestion_index(df: pd.DataFrame) -> pd.DataFrame:
    # Congestion-index builder.
    # Main purpose: create congestion severity features from traffic speed.
    # Formula: congestion_index = 1 - speed_kmh / free_flow_speed_kmh.
    # Output range is clipped between 0 and 1 for stable dashboard and model input.

    df = df.copy()                                                              # Defensive copy created before modifying dataframe.
    df["free_flow_speed_kmh"] = df["point_id"].map(FREE_FLOW_SPEED_BY_POINT)    # Point-specific free-flow baseline assigned from configuration.
    df["free_flow_speed_kmh"] = df["free_flow_speed_kmh"].fillna(DEFAULT_FREE_FLOW_SPEED_KMH)    # Default free-flow speed assigned when point_id is not configured.
    df["congestion_index"] = 1 - (df["speed_kmh"] / df["free_flow_speed_kmh"])  # Congestion index calculated from observed speed and free-flow baseline.
    df["congestion_index"] = df["congestion_index"].clip(lower=0, upper=1)      # Congestion index clipped to valid 0–1 range.
    df["congestion_index_pct"] = (df["congestion_index"] * 100).round(2)        # Percentage version created for easier report and chart interpretation.
    df["speed_level"] = df["speed_kmh"].apply(classify_speed_level)             # Human-readable speed level assigned from speed thresholds.
    df["congestion_level"] = df["congestion_index"].apply(classify_congestion_level)    # Human-readable congestion level assigned from congestion-index thresholds.
    return df                                                                   # Dataframe with congestion-index features returned.

def add_temporal_sequence_features(df: pd.DataFrame) -> pd.DataFrame:
    # Temporal sequence feature builder.
    # Main purpose: create lag, rolling average, and speed-drop features for short-term traffic behavior.
    # Sequence features support later ML prediction and congestion-spike analysis.

    df = df.copy()                                                              # Defensive copy created before sequence feature generation.
    df = df.sort_values(["point_id", "collected_at_bangkok"])                   # Records sorted by point and timestamp before lag and rolling calculations.
    df["speed_lag_1"] = df.groupby("point_id")["speed_kmh"].shift(1)            # Previous 10-minute speed value created per sampling point.
    df["speed_lag_2"] = df.groupby("point_id")["speed_kmh"].shift(2)            # Previous 20-minute speed value created per sampling point.
    df["speed_lag_3"] = df.groupby("point_id")["speed_kmh"].shift(3)            # Previous 30-minute speed value created per sampling point.
    df["rolling_avg_speed_30min"] = (                                           # Rolling 30-minute average speed feature created.
        df.groupby("point_id")["speed_kmh"]                                     # Speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=3, min_periods=1).mean())         # Three 10-minute records averaged with early-window support.
        .round(2)                                                               # Rolling average rounded for readability.
    )

    df["rolling_avg_speed_60min"] = (                                           # Rolling 60-minute average speed feature created.
        df.groupby("point_id")["speed_kmh"]                                     # Speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=6, min_periods=1).mean())         # Six 10-minute records averaged with early-window support.
        .round(2)                                                               # Rolling average rounded for readability.
    )
    df["rolling_min_speed_30min"] = (                                           # Rolling 30-minute minimum speed feature created.
        df.groupby("point_id")["speed_kmh"]                                     # Speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=3, min_periods=1).min())          # Minimum speed over the latest three records.
        .round(2)                                                               # Rolling minimum rounded for readability.
    )
    df["speed_drop_from_previous"] = (df["speed_lag_1"] - df["speed_kmh"]).round(2)    # Positive value indicates speed decreased from previous interval.
    df["sudden_speed_drop_flag"] = df["speed_drop_from_previous"] >= 10         # Flag for speed drop of at least 10 km/h within one 10-minute interval.

    return df                                                                   # Dataframe with temporal sequence features returned.


def add_context_flags(df: pd.DataFrame) -> pd.DataFrame:
    # Context-flag builder.
    # Main purpose: add case-study-specific interpretation features.
    # Context flags distinguish railway-crossing reference point, approach points, snapped-road quality, and rush-hour conditions.

    df = df.copy()                                                              # Defensive copy created before adding context flags.
    df["is_crossing_reference_point"] = df["point_id"].eq("makkasan_crossing_reference")    # Main railway-crossing reference point flag.
    df["is_approach_sampling_point"] = df["purpose"].eq("traffic_speed_sampling")    # Approach point flag based on point purpose.
    df["is_primary_road_match"] = df["road"].eq("ถนนอโศก-ดินแดง")              # Road-match flag for the main Asok-Din Daeng road segment.
    df["is_connector_road_match"] = df["road"].eq("ถนนเชื่อมต่อ")              # Connector-road flag used to identify less ideal map snapping.
    df["is_low_speed"] = df["speed_kmh"] <= 20                                  # Low-speed flag for heavy congestion indication.
    df["is_very_low_speed"] = df["speed_kmh"] <= 10                             # Very-low-speed flag for severe queue or near-stop traffic movement.
    df["is_rush_hour"] = df["is_morning_peak"] | df["is_evening_peak"]          # Rush-hour flag combined from morning and evening peak flags.
    df["source_weight"] = df["longdo_source"].apply(get_source_weight)          # Confidence weight created from real-time or predicted Longdo source type.
    df["weighted_congestion_index"] = (df["congestion_index"] * df["source_weight"]).round(3)    # Weighted congestion index accounts for source confidence.
    return df                                                                   # Dataframe with case-study context features returned.


def build_point_summary(df: pd.DataFrame) -> pd.DataFrame:
    # Point-level feature summary builder.
    # Main purpose: summarize traffic conditions by sampling point for report tables.
    # Output table supports discussion about primary crossing point, approaches, road snapping, and congestion severity.

    summary = (                                                                 # Pandas method chain started for point-level aggregation.
        df.groupby(                                                             # Records grouped by sampling point and snapped road.
            [
                "point_id",                                                     # Sampling point identifier.
                "point_name",                                                   # Human-readable point label.
                "purpose",                                                      # Sampling point purpose.
                "road",                                                         # Snapped road name from Longdo.
            ],
            dropna=False,                                                       # Missing road values retained in summary output.
        )
        .agg(                                                                   # Aggregated metrics calculated for each point.
            sample_count                  = ("speed_kmh", "count"),             # Number of valid speed samples.
            avg_speed_kmh                 = ("speed_kmh", "mean"),              # Average observed speed.
            min_speed_kmh                 = ("speed_kmh", "min"),               # Minimum observed speed.
            max_speed_kmh                 = ("speed_kmh", "max"),               # Maximum observed speed.
            avg_congestion_index          = ("congestion_index", "mean"),       # Average congestion index.
            max_congestion_index          = ("congestion_index", "max"),        # Maximum congestion index.
            severe_congestion_count       = ("congestion_level", lambda s: (s == "severe").sum()),    # Count of severe congestion records.
            high_congestion_count         = ("congestion_level", lambda s: (s == "high").sum()),      # Count of high congestion records.
            low_speed_count               = ("is_low_speed", "sum"),            # Count of low-speed records.
            very_low_speed_count          = ("is_very_low_speed", "sum"),       # Count of very-low-speed records.
            sudden_speed_drop_count       = ("sudden_speed_drop_flag", "sum"),  # Count of sudden speed-drop events.
            real_time_count               = ("longdo_source", lambda s: (s == "real-time").sum()),    # Count of real-time records.
            predicted_count               = ("longdo_source", lambda s: (s == "predicted").sum()),    # Count of predicted records.
            connector_road_match_count    = ("is_connector_road_match", "sum"), # Count of records snapped to connector road.
        )
        .reset_index()                                                          # Grouped index converted back into normal table columns.
    )

    numeric_columns = [                                                         # Numeric columns selected for rounding.
        "avg_speed_kmh",                                                        # Average speed column.
        "min_speed_kmh",                                                        # Minimum speed column.
        "max_speed_kmh",                                                        # Maximum speed column.
        "avg_congestion_index",                                                 # Average congestion-index column.
        "max_congestion_index",                                                 # Maximum congestion-index column.
    ]

    summary[numeric_columns] = summary[numeric_columns].round(2)                # Numeric metrics rounded for clean report presentation.

    return summary                                                              # Point-level summary returned.


def main() -> None:
    # Main congestion-feature pipeline.
    # Pipeline position: runs after process_longdo_raw_to_csv.py and before fuzzy_risk_logic.py.
    # Output becomes the main analytical dataset for dashboard, fuzzy risk scoring, and ML training.

    CURATED_DIR.mkdir(parents=True, exist_ok=True)                              # Curated output folder created when missing.

    REPORT_TABLE_DIR.mkdir(parents=True, exist_ok=True)                         # Report table output folder created when missing.

    if not PROCESSED_INPUT.exists():                                            # Processed input file availability checked before feature engineering.
        raise FileNotFoundError(f"Processed input file not found: {PROCESSED_INPUT}")    # Clear error raised when previous processing step has not been completed.

    df = pd.read_csv(PROCESSED_INPUT)                                           # Flattened processed CSV loaded into dataframe.

    df["collected_at_bangkok"] = pd.to_datetime(                                # Collection timestamp converted from text into datetime format.
        df["collected_at_bangkok"],                                             # Timestamp column selected from processed dataset.
        errors="coerce",                                                        # Invalid timestamps converted into missing datetime values.
    )

    df["speed_kmh"] = pd.to_numeric(df["speed_kmh"], errors="coerce")           # Speed column converted to numeric format for feature calculations.
    df["hour"] = pd.to_numeric(df["hour"], errors="coerce")                     # Hour column converted to numeric format for peak-period features.
    df = build_congestion_index(df)                                             # Congestion index and congestion-level features created.
    df = add_temporal_sequence_features(df)                                     # Lag, rolling average, and speed-drop features created.
    df = add_context_flags(df)                                                  # Case-specific context flags and source-confidence features created.
    point_summary = build_point_summary(df)                                     # Point-level congestion summary created for report and dashboard.

    df.to_csv(                                                                  # Row-level congestion feature dataset exported.
        FEATURE_OUTPUT,                                                         # Output path for congestion_features.csv.
        index=False,                                                            # Pandas index excluded from CSV file.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    point_summary.to_csv(                                                       # Point-level feature summary exported to curated folder.
        SUMMARY_OUTPUT,                                                         # Output path for curated point summary CSV.
        index=False,                                                            # Pandas index excluded from CSV file.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    point_summary.to_csv(                                                       # Point-level feature summary copied to report tables folder.
        REPORT_OUTPUT,                                                          # Output path for report-ready point summary CSV.
        index=False,                                                            # Pandas index excluded from CSV file.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for report table compatibility.
    )

    print("Congestion feature engineering completed successfully.")              # Console confirmation for successful feature generation.
    print(f"Input rows: {len(df)}")                                              # Number of processed rows used for feature engineering.
    print(f"Feature output: {FEATURE_OUTPUT}")                                   # Path of generated congestion feature dataset.
    print(f"Point summary output: {SUMMARY_OUTPUT}")                             # Path of generated curated point summary.
    print(f"Report table output: {REPORT_OUTPUT}")                               # Path of generated report-ready point summary.


if __name__ == "__main__":                                                       # Direct script execution guard.
    main()                                                                      # Main congestion-feature pipeline executed when script runs from terminal.