"""Fuzzy risk-scoring pipeline for the original Longdo/AWS decision-support dataset.

Presentation role
-----------------
This file converts speed, congestion, crossing context, rush-hour context, and sudden speed-drop
features into interpretable low, medium, high, and critical risk outputs. It reads
data/curated/congestion_features.csv from src/features/build_congestion_features.py and produces
row-level fuzzy risk plus point-level summary tables used by recommendations, charts, and the
Streamlit dashboard.

Distinction from SUMO fuzzy control
----------------------------------
This risk model analyzes observed/API-derived traffic conditions and generates decision-support
risk categories. src/decision/fuzzy_signal_controller.py is a separate model used inside SUMO
and accepts queue length, waiting time, pedestrian demand, bus priority, and congestion level.
Keeping both models separate prevents simulation control logic from overwriting the AWS evidence.
"""

from pathlib import Path                                                       # Path library for stable project-folder navigation across terminal locations.
import pandas as pd                                                            # Pandas library for tabular fuzzy-rule calculation and CSV export.


PROJECT_ROOT       = Path(__file__).resolve().parents[2]                       # Project root resolved from src/decision/ script location.
FEATURE_INPUT      = PROJECT_ROOT / "data" / "curated" / "congestion_features.csv"    # Input feature table created by build_congestion_features.py.
CURATED_DIR        = PROJECT_ROOT / "data" / "curated"                         # Curated output folder for risk-score datasets.
REPORT_TABLE_DIR   = PROJECT_ROOT / "reports" / "tables"                       # Report table folder for summary evidence.
RISK_OUTPUT        = CURATED_DIR / "fuzzy_risk_scores.csv"                     # Main output file containing row-level fuzzy risk scores.
SUMMARY_OUTPUT     = CURATED_DIR / "fuzzy_risk_summary_by_point.csv"           # Curated summary table grouped by sampling point and risk level.
REPORT_OUTPUT      = REPORT_TABLE_DIR / "fuzzy_risk_summary_by_point.csv"      # Report-ready copy of fuzzy risk summary.

def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    # Numeric clamp helper.
    # Main purpose: keep fuzzy membership values inside the valid 0–1 range.
    # Fuzzy membership degree below 0 becomes 0, and value above 1 becomes 1.

    return max(lower, min(value, upper))                                       # Value constrained between lower and upper bounds.

def left_shoulder_membership(x: float, start: float, end: float) -> float:
    # Left-shoulder fuzzy membership function.
    # Main purpose: represent conditions that are fully true at low values and gradually false at higher values.
    # Example: very low speed is fully true at low speed and becomes false when speed increases.

    if pd.isna(x):                                                              # Missing numeric value check.
        return 0.0                                                              # Missing value treated as no membership evidence.

    if x <= start:                                                              # Full membership zone.
        return 1.0                                                              # Condition fully true.

    if x >= end:                                                                # No membership zone.
        return 0.0                                                              # Condition fully false.

    return clamp((end - x) / (end - start))                                     # Linear decrease between start and end.

def right_shoulder_membership(x: float, start: float, end: float) -> float:
    # Right-shoulder fuzzy membership function.
    # Main purpose: represent conditions that are false at low values and fully true at high values.
    # Example: high congestion is weak at low congestion index and strong near severe congestion.

    if pd.isna(x):                                                              # Missing numeric value check.
        return 0.0                                                              # Missing value treated as no membership evidence.

    if x <= start:                                                              # No membership zone.
        return 0.0                                                              # Condition fully false.

    if x >= end:                                                                # Full membership zone.
        return 1.0                                                              # Condition fully true.

    return clamp((x - start) / (end - start))                                   # Linear increase between start and end.

def triangle_membership(x: float, left: float, center: float, right: float) -> float:
    # Triangular fuzzy membership function.
    # Main purpose: represent medium conditions with strongest membership near the center value.
    # Example: moderate congestion is strongest around the middle range and weaker at low/high extremes.

    if pd.isna(x):                                                              # Missing numeric value check.
        return 0.0                                                              # Missing value treated as no membership evidence.

    if x <= left or x >= right:                                                 # Outside triangle support.
        return 0.0                                                              # Condition false outside the triangle range.

    if x == center:                                                             # Peak point check.
        return 1.0                                                              # Full membership at the center point.

    if x < center:                                                              # Rising edge of triangle.
        return clamp((x - left) / (center - left))                              # Linear increase from left to center.

    return clamp((right - x) / (right - center))                                # Linear decrease from center to right.

def to_bool(value) -> bool:
    # Boolean converter.
    # Main purpose: keep compatibility when CSV boolean columns are loaded as bool, string, integer, or missing values.
    # Input values such as True, "True", "true", and 1 become True.

    if isinstance(value, bool):                                                  # Native boolean check.
        return value                                                            # Native boolean returned directly.

    if pd.isna(value):                                                           # Missing value check.
        return False                                                            # Missing value treated as False.

    return str(value).strip().lower() in ["true", "1", "yes"]                   # String and numeric-style booleans converted into True or False.


def classify_risk_level(score: float) -> str:
    # Risk-level classifier.
    # Main purpose: convert fuzzy risk score into human-readable decision-support category.
    # Categories support dashboard labels, report discussion, and safety recommendation logic.

    if pd.isna(score):                                                           # Missing score check.
        return "unknown"                                                        # Unknown label assigned when risk score cannot be calculated.

    if score >= 85:                                                             # Critical threshold for severe railway-crossing spillback risk.
        return "critical"                                                       # Critical label assigned to urgent safety-risk condition.

    if score >= 65:                                                             # High threshold for strong congestion and queue-risk condition.
        return "high"                                                           # High label assigned to important traffic-management condition.

    if score >= 40:                                                             # Medium threshold for moderate congestion or unstable flow condition.
        return "medium"                                                         # Medium label assigned to monitoring condition.

    return "low"                                                                # Low label assigned to normal or acceptable traffic condition.

def build_recommendation(risk_level: str) -> str:
    # Recommendation mapper.
    # Main purpose: convert risk level into smart-intersection decision-support action.
    # Output text can be used directly in dashboard, report, and presentation.

    if risk_level == "critical":                                                # Critical risk action.
        return "Trigger railway-crossing spillback warning and prevent additional vehicle release into the crossing zone."

    if risk_level == "high":                                                    # High risk action.
        return "Monitor queue spillback closely and prioritize downstream clearance before extending green phase."

    if risk_level == "medium":                                                  # Medium risk action.
        return "Maintain adaptive monitoring and prepare signal adjustment if low-speed condition continues."

    if risk_level == "low":                                                     # Low risk action.
        return "Continue normal monitoring under current traffic condition."

    return "Risk recommendation unavailable due to insufficient input data."     # Fallback recommendation for unknown risk state.

def calculate_row_risk(row: pd.Series) -> dict:
    # Row-level fuzzy risk calculator.
    # Main purpose: combine speed, congestion, rush-hour context, speed-drop signal, and crossing-location context.
    # Method: fuzzy membership degrees are calculated first, then rule strengths are combined using maximum rule activation.

    speed_kmh              = row.get("speed_kmh")                               # Speed value in kilometers per hour.
    congestion_index       = row.get("congestion_index")                        # Congestion index from 0 to 1.
    is_crossing_reference  = to_bool(row.get("is_crossing_reference_point"))     # Main railway-crossing point flag.
    is_approach_point      = to_bool(row.get("is_approach_sampling_point"))      # Approach sampling point flag.
    is_rush_hour           = to_bool(row.get("is_rush_hour"))                   # Morning/evening peak-period flag.
    sudden_speed_drop      = to_bool(row.get("sudden_speed_drop_flag"))          # Sudden speed-drop flag from previous interval.
    connector_road_match   = to_bool(row.get("is_connector_road_match"))        # Connector-road snapping flag.
    source_weight          = row.get("source_weight", 0.5)                      # Source confidence weight from real-time or predicted Longdo source.
    very_low_speed_deg     = left_shoulder_membership(speed_kmh, 8, 18)         # Degree of very-low-speed condition.
    low_speed_deg          = triangle_membership(speed_kmh, 8, 18, 32)          # Degree of low-speed but moving condition.
    normal_speed_deg       = right_shoulder_membership(speed_kmh, 30, 50)       # Degree of normal traffic-speed condition.
    high_congestion_deg    = right_shoulder_membership(congestion_index, 0.55, 0.85)    # Degree of high-congestion condition.
    moderate_congestion_deg = triangle_membership(congestion_index, 0.25, 0.50, 0.75)    # Degree of moderate-congestion condition.

    low_congestion_deg     = left_shoulder_membership(congestion_index, 0.20, 0.45)      # Degree of low-congestion condition.
    crossing_context_deg   = 1.00 if is_crossing_reference else 0.60 if is_approach_point else 0.30    # Location sensitivity degree for crossing-related risk.
    rush_hour_deg          = 1.00 if is_rush_hour else 0.30                     # Rush-hour context degree.
    speed_drop_deg         = 1.00 if sudden_speed_drop else 0.00                # Sudden speed-drop degree.
    connector_penalty_deg  = 0.70 if connector_road_match else 1.00             # Lower interpretation confidence for connector-road snapped records.
    rule_critical_crossing = min(very_low_speed_deg, high_congestion_deg, crossing_context_deg) * 100    # Critical rule for very low speed at crossing.
    rule_high_rush_hour    = min(high_congestion_deg, rush_hour_deg) * 85       # High rule for high congestion during rush hour.
    rule_high_speed_drop   = min(high_congestion_deg, speed_drop_deg) * 80      # High rule for congestion with sudden speed drop.
    rule_high_approach     = min(high_congestion_deg, crossing_context_deg) * 75    # High rule for congested crossing approach.
    rule_medium_congestion = moderate_congestion_deg * 55                       # Medium rule for moderate congestion.
    rule_low_condition     = min(normal_speed_deg, low_congestion_deg) * 20     # Low rule for normal speed and low congestion.

    raw_risk_score         = max(                                                # Maximum rule activation selected as Mamdani-style decision score.
        rule_critical_crossing,                                                  # Critical crossing rule candidate.
        rule_high_rush_hour,                                                     # Rush-hour congestion rule candidate.
        rule_high_speed_drop,                                                    # Speed-drop rule candidate.
        rule_high_approach,                                                       # Approach congestion rule candidate.
        rule_medium_congestion,                                                  # Moderate congestion rule candidate.
        rule_low_condition,                                                       # Low-risk condition rule candidate.
    )

    adjusted_risk_score    = raw_risk_score * connector_penalty_deg             # Connector-road snapped records adjusted downward for interpretation confidence.
    adjusted_risk_score    = clamp(adjusted_risk_score, 0, 100)                 # Final risk score constrained to 0–100 range.
    queue_spillback_score  = max(                                                # Queue-spillback sub-score calculated separately for railway-crossing narrative.
        rule_critical_crossing,                                                  # Very-low-speed crossing condition.
        rule_high_approach,                                                       # High approach-congestion condition.
        rule_high_speed_drop,                                                     # Sudden speed-drop congestion condition.
    )

    queue_spillback_score  = clamp(queue_spillback_score, 0, 100)               # Queue-spillback score constrained to 0–100 range.
    risk_level             = classify_risk_level(adjusted_risk_score)           # Human-readable risk level assigned from fuzzy score.
    recommendation         = build_recommendation(risk_level)                   # Decision-support recommendation generated from risk level.

    return {                                                                    # Fuzzy membership degrees and decision outputs returned as dictionary.
        "very_low_speed_degree":        round(very_low_speed_deg, 3),            # Fuzzy degree for very-low-speed condition.
        "low_speed_degree":             round(low_speed_deg, 3),                 # Fuzzy degree for low-speed condition.
        "normal_speed_degree":          round(normal_speed_deg, 3),              # Fuzzy degree for normal-speed condition.
        "high_congestion_degree":       round(high_congestion_deg, 3),           # Fuzzy degree for high-congestion condition.
        "moderate_congestion_degree":   round(moderate_congestion_deg, 3),       # Fuzzy degree for moderate-congestion condition.
        "low_congestion_degree":        round(low_congestion_deg, 3),            # Fuzzy degree for low-congestion condition.
        "crossing_context_degree":      round(crossing_context_deg, 3),          # Fuzzy/context degree for railway-crossing sensitivity.
        "rush_hour_degree":             round(rush_hour_deg, 3),                 # Fuzzy/context degree for rush-hour sensitivity.
        "speed_drop_degree":            round(speed_drop_deg, 3),                # Fuzzy/context degree for sudden speed drop.
        "data_confidence_weight":       round(float(source_weight), 3),          # Source confidence weight retained from Longdo real-time/predicted source.
        "connector_penalty_degree":     round(connector_penalty_deg, 3),         # Connector-road interpretation penalty.
        "raw_fuzzy_risk_score":         round(raw_risk_score, 2),                # Raw fuzzy risk score before connector adjustment.
        "fuzzy_risk_score":             round(adjusted_risk_score, 2),           # Final fuzzy risk score after context adjustment.
        "queue_spillback_risk_score":   round(queue_spillback_score, 2),         # Railway-crossing spillback-specific risk score.
        "risk_level":                   risk_level,                              # Final risk level label.
        "risk_recommendation":          recommendation,                          # Decision-support recommendation text.
    }

def build_fuzzy_risk_scores(df: pd.DataFrame) -> pd.DataFrame:
    # Fuzzy risk score builder.
    # Main purpose: apply fuzzy risk calculator to every traffic record.
    # Output becomes row-level decision-support dataset for dashboard and report analysis.

    df = df.copy()                                                              # Defensive copy created before adding risk-score columns.

    risk_rows = df.apply(calculate_row_risk, axis=1, result_type="expand")      # Fuzzy risk dictionary expanded into dataframe columns.

    df = pd.concat([df, risk_rows], axis=1)                                     # Original congestion features combined with fuzzy risk outputs.

    return df                                                                   # Fuzzy risk dataframe returned.

def build_fuzzy_summary(df: pd.DataFrame) -> pd.DataFrame:
    # Fuzzy risk summary builder.
    # Main purpose: summarize risk-score patterns by sampling point and road.
    # Output table supports report discussion about high-risk locations and queue-spillback exposure.

    summary = (                                                                 # Pandas method chain started for point-level fuzzy risk summary.
        df.groupby(                                                             # Records grouped by point, purpose, and road.
            [
                "point_id",                                                     # Sampling point identifier.
                "point_name",                                                   # Human-readable point label.
                "purpose",                                                      # Point purpose such as case_reference or traffic_speed_sampling.
                "road",                                                         # Snapped road name returned by Longdo.
            ],
            dropna=False,                                                       # Missing values retained in grouped output.
        )
        .agg(                                                                   # Aggregated fuzzy risk metrics calculated.
            sample_count                  = ("fuzzy_risk_score", "count"),      # Number of scored records.
            avg_fuzzy_risk_score          = ("fuzzy_risk_score", "mean"),       # Average fuzzy risk score.
            max_fuzzy_risk_score          = ("fuzzy_risk_score", "max"),        # Maximum fuzzy risk score.
            avg_queue_spillback_score     = ("queue_spillback_risk_score", "mean"),    # Average railway-crossing spillback risk score.
            max_queue_spillback_score     = ("queue_spillback_risk_score", "max"),     # Maximum railway-crossing spillback risk score.
            critical_count                = ("risk_level", lambda s: (s == "critical").sum()),    # Count of critical-risk records.
            high_count                    = ("risk_level", lambda s: (s == "high").sum()),        # Count of high-risk records.
            medium_count                  = ("risk_level", lambda s: (s == "medium").sum()),      # Count of medium-risk records.
            low_count                     = ("risk_level", lambda s: (s == "low").sum()),         # Count of low-risk records.
            avg_congestion_index          = ("congestion_index", "mean"),       # Average congestion index for comparison with fuzzy risk.
            avg_speed_kmh                 = ("speed_kmh", "mean"),              # Average speed for interpretation.
            real_time_count               = ("longdo_source", lambda s: (s == "real-time").sum()),    # Count of real-time source records.
            predicted_count               = ("longdo_source", lambda s: (s == "predicted").sum()),    # Count of predicted source records.
        )
        .reset_index()                                                          # Grouped index converted back into normal columns.
    )

    numeric_columns = [                                                         # Numeric columns selected for rounding.
        "avg_fuzzy_risk_score",                                                 # Average fuzzy risk score.
        "max_fuzzy_risk_score",                                                 # Maximum fuzzy risk score.
        "avg_queue_spillback_score",                                            # Average queue-spillback risk score.
        "max_queue_spillback_score",                                            # Maximum queue-spillback risk score.
        "avg_congestion_index",                                                 # Average congestion-index value.
        "avg_speed_kmh",                                                        # Average speed value.
    ]

    summary[numeric_columns] = summary[numeric_columns].round(2)                # Numeric values rounded for report readability.

    return summary                                                              # Fuzzy risk summary returned.

def main() -> None:
    # Main fuzzy risk pipeline.
    # Pipeline position: runs after build_congestion_features.py and before report charts or ML training.
    # Output provides decision-support labels for smart intersection and railway-crossing risk management.

    CURATED_DIR.mkdir(parents=True, exist_ok=True)                              # Curated output folder created when missing.

    REPORT_TABLE_DIR.mkdir(parents=True, exist_ok=True)                         # Report table output folder created when missing.

    if not FEATURE_INPUT.exists():                                              # Congestion feature input checked before fuzzy scoring.
        raise FileNotFoundError(f"Congestion feature input not found: {FEATURE_INPUT}")    # Clear error raised when previous feature step is missing.

    df = pd.read_csv(FEATURE_INPUT)                                             # Congestion feature table loaded into dataframe.

    df["speed_kmh"] = pd.to_numeric(df["speed_kmh"], errors="coerce")           # Speed column converted to numeric format.

    df["congestion_index"] = pd.to_numeric(df["congestion_index"], errors="coerce")    # Congestion-index column converted to numeric format.

    df["source_weight"] = pd.to_numeric(df["source_weight"], errors="coerce").fillna(0.5)    # Source-confidence weight converted to numeric format.

    risk_df = build_fuzzy_risk_scores(df)                                       # Row-level fuzzy risk scores generated.

    summary_df = build_fuzzy_summary(risk_df)                                   # Point-level fuzzy risk summary generated.

    risk_df.to_csv(                                                             # Row-level fuzzy risk dataset exported.
        RISK_OUTPUT,                                                            # Main fuzzy risk output path.
        index=False,                                                            # Pandas index excluded from CSV file.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    summary_df.to_csv(                                                          # Curated fuzzy summary exported.
        SUMMARY_OUTPUT,                                                         # Curated summary output path.
        index=False,                                                            # Pandas index excluded from CSV file.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    summary_df.to_csv(                                                          # Report-ready fuzzy summary exported.
        REPORT_OUTPUT,                                                          # Report table output path.
        index=False,                                                            # Pandas index excluded from CSV file.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for report table compatibility.
    )

    print("Fuzzy risk scoring completed successfully.")                          # Console confirmation for successful fuzzy scoring.
    print(f"Input rows: {len(df)}")                                              # Number of input congestion feature rows.
    print(f"Risk output: {RISK_OUTPUT}")                                         # Path of generated fuzzy risk dataset.
    print(f"Summary output: {SUMMARY_OUTPUT}")                                   # Path of generated fuzzy summary table.
    print(f"Report table output: {REPORT_OUTPUT}")                               # Path of generated report-ready fuzzy summary.

if __name__ == "__main__":                                                       # Direct script execution guard.
    main()                                                                      # Main fuzzy risk pipeline executed when script runs from terminal.