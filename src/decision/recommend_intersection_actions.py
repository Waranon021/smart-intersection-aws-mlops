"""Rule-based operational recommendation layer for the original fuzzy-risk dataset.

Presentation role
-----------------
This file translates fuzzy risk categories and crossing context into human-readable monitoring,
queue-spillback, downstream-clearance, crossing-protection, bus-priority, and pedestrian-safety
recommendations. The output remains decision support for operators rather than commands sent to
real traffic controllers. prediction_enhanced_recommendations.py later upgrades these states with
next-10-minute machine-learning predictions.
"""

from pathlib import Path                                                       # Path library for stable project-folder navigation across terminal locations.
import pandas as pd                                                            # Pandas library for rule-based recommendation tables and summary outputs.

PROJECT_ROOT       = Path(__file__).resolve().parents[2]                       # Project root resolved from src/decision/ script location.
VALIDATED_INPUT    = PROJECT_ROOT / "data" / "curated" / "fuzzy_risk_scores_validated.csv"    # Validated fuzzy-risk dataset created after outlier handling.
CURATED_DIR        = PROJECT_ROOT / "data" / "curated"                         # Curated output folder for decision-support recommendation datasets.
REPORT_TABLE_DIR   = PROJECT_ROOT / "reports" / "tables"                       # Report table folder for presentation-ready recommendation summaries.
ACTION_OUTPUT      = CURATED_DIR / "intersection_recommendations.csv"           # Row-level recommendation output for every timestamp and sampling point.
HOURLY_OUTPUT      = CURATED_DIR / "hourly_intersection_recommendations.csv"    # Hourly recommendation output for report and dashboard use.
SUMMARY_OUTPUT     = CURATED_DIR / "recommendation_summary_by_point.csv"        # Point-level recommendation summary output.
REPORT_SUMMARY     = REPORT_TABLE_DIR / "recommendation_summary_by_point.csv"   # Report-ready copy of point-level recommendation summary.
REPORT_HOURLY      = REPORT_TABLE_DIR / "hourly_intersection_recommendations.csv"    # Report-ready copy of hourly recommendation table.
MAIN_POINT_ID      = "makkasan_crossing_reference"                             # Main case-study point for railway-crossing protection logic.

CRITICAL_RISK      = 85.0                                                       # Critical risk threshold for immediate crossing-protection recommendation.
HIGH_RISK          = 65.0                                                       # High risk threshold for downstream clearance and adaptive signal recommendation.
MEDIUM_RISK        = 40.0                                                       # Medium risk threshold for monitoring and preparation recommendation.
VERY_LOW_SPEED     = 10.0                                                       # Very-low-speed threshold indicating severe traffic slowdown.
LOW_SPEED          = 20.0                                                       # Low-speed threshold indicating heavy congestion.
HIGH_SPILLBACK     = 75.0                                                       # Queue-spillback threshold for railway-crossing warning logic.

def to_bool(value) -> bool:
    # Boolean converter.
    # Main purpose: keep compatibility when CSV boolean columns are loaded as bool, string, integer, or missing values.
    # Values such as True, "true", "1", and "yes" become True.

    if isinstance(value, bool):                                                 # Native boolean value check.
        return value                                                            # Native boolean returned directly.

    if pd.isna(value):                                                          # Missing value check.
        return False                                                            # Missing value treated as False.

    return str(value).strip().lower() in ["true", "1", "yes"]                   # String-style boolean converted into True or False.


def get_dominant_value(series: pd.Series):
    # Dominant-value helper.
    # Main purpose: select the most frequent recommendation or risk label in an hourly group.
    # Mode-based selection creates a readable summary for report tables.

    cleaned = series.dropna()                                                   # Missing values removed before mode calculation.

    if cleaned.empty:                                                           # Empty series check.
        return None                                                             # None returned when no valid value exists.

    return cleaned.mode().iloc[0]                                               # Most frequent value returned as dominant category.

def classify_operational_state(row: pd.Series) -> str:
    # Operational-state classifier.
    # Main purpose: summarize traffic condition into a decision-support state.
    # State labels help explain why a specific smart-intersection action is recommended.

    risk_score        = row.get("fuzzy_risk_score", 0)                           # Fuzzy risk score read from validated dataset.
    spillback_score   = row.get("queue_spillback_risk_score", 0)                 # Queue-spillback risk score read from validated dataset.
    speed             = row.get("analysis_speed_kmh", row.get("speed_kmh", 0))   # Cleaned analysis speed used when available; raw speed used as fallback.
    is_crossing       = to_bool(row.get("is_crossing_reference_point"))          # Main railway-crossing reference point flag.
    is_rush_hour      = to_bool(row.get("is_rush_hour"))                         # Rush-hour flag from temporal feature engineering.

    if is_crossing and (risk_score >= CRITICAL_RISK or spillback_score >= HIGH_SPILLBACK):    # Critical crossing-risk condition.
        return "critical_crossing_protection"                                    # State requiring immediate crossing protection.

    if risk_score >= HIGH_RISK and speed <= LOW_SPEED:                           # High risk with low-speed traffic condition.
        return "queue_spillback_watch"                                           # State requiring queue-spillback monitoring.

    if risk_score >= HIGH_RISK and is_rush_hour:                                 # High risk during peak traffic condition.
        return "rush_hour_adaptive_control"                                      # State requiring adaptive signal adjustment.

    if risk_score >= MEDIUM_RISK:                                                # Medium risk condition.
        return "elevated_monitoring"                                             # State requiring continued monitoring.

    return "normal_monitoring"                                                   # Normal state requiring no intervention beyond monitoring.


def build_signal_action(state: str) -> str:
    # Signal-action mapper.
    # Main purpose: convert operational state into traffic-signal recommendation.
    # Recommendation remains advisory and does not represent direct real-time signal control.

    if state == "critical_crossing_protection":                                  # Critical crossing-protection state.
        return "Hold upstream release and keep vehicles out of the railway-crossing zone until downstream clearance is confirmed."

    if state == "queue_spillback_watch":                                         # Queue-spillback watch state.
        return "Prioritize downstream clearance before extending green phase toward the crossing area."

    if state == "rush_hour_adaptive_control":                                    # Rush-hour adaptive-control state.
        return "Apply risk-aware adaptive green timing while respecting pedestrian and railway-clearance constraints."

    if state == "elevated_monitoring":                                           # Elevated monitoring state.
        return "Maintain adaptive monitoring and prepare phase adjustment if low-speed condition continues."

    return "Continue normal fixed-time or adaptive monitoring without additional intervention."    # Default normal-monitoring action.


def build_bus_priority_action(state: str) -> str:
    # Bus-priority mapper.
    # Main purpose: define bus priority as conditional instead of unconditional.
    # Conditional logic prevents buses from being released into a blocked downstream crossing zone.

    if state == "critical_crossing_protection":                                  # Critical crossing-protection state.
        return "Suspend bus priority until the crossing and downstream road section are clear."

    if state == "queue_spillback_watch":                                         # Queue-spillback watch state.
        return "Allow bus priority only when downstream clearance is available."

    if state == "rush_hour_adaptive_control":                                    # Rush-hour adaptive-control state.
        return "Apply conditional bus priority when bus arrival is detected and downstream traffic remains clear."

    return "Keep normal bus movement policy with downstream-clearance check."    # Default bus-priority policy.


def build_pedestrian_action(state: str) -> str:
    # Pedestrian-action mapper.
    # Main purpose: ensure vehicle optimization does not override pedestrian safety.
    # Pedestrian recommendation is included because the assignment requires support for pedestrians in mixed traffic.

    if state in ["critical_crossing_protection", "queue_spillback_watch"]:        # High crossing-risk states.
        return "Protect pedestrian phase and prevent turning-vehicle conflict during crossing."

    if state == "rush_hour_adaptive_control":                                    # Rush-hour adaptive-control state.
        return "Adjust pedestrian phase only within minimum safe crossing-time constraints."

    return "Maintain standard protected pedestrian crossing monitoring."         # Default pedestrian recommendation.


def build_motorcycle_action(state: str) -> str:
    # Motorcycle-action mapper.
    # Main purpose: add safety treatment for motorcycles because lane-filtering behavior differs from car-like movement.
    # Recommendation supports mixed-traffic discussion in the final report.

    if state in ["critical_crossing_protection", "queue_spillback_watch"]:        # High-risk traffic states.
        return "Increase phase-change safety buffer and monitor motorcycle filtering near the stop line."

    if state == "rush_hour_adaptive_control":                                    # Rush-hour adaptive-control state.
        return "Monitor motorcycle density near the stop line before changing phase timing."

    return "Continue motorcycle-aware monitoring under normal signal operation."  # Default motorcycle recommendation.

def build_v2x_action(state: str) -> str:
    # V2X and autonomous-vehicle advisory mapper.
    # Main purpose: connect the proposed intersection system to autonomous vehicles and connected vehicles.
    # Output can be explained as future SPaT/MAP or warning-message integration.

    if state == "critical_crossing_protection":                                  # Critical crossing-protection state.
        return "Broadcast V2X warning: crossing zone may be blocked; connected vehicles should slow down before the stop line."

    if state == "queue_spillback_watch":                                         # Queue-spillback watch state.
        return "Broadcast advisory speed reduction and downstream-clearance warning to connected vehicles."

    if state == "rush_hour_adaptive_control":                                    # Rush-hour adaptive-control state.
        return "Broadcast SPaT and expected delay information to connected and autonomous vehicles."

    return "Provide standard SPaT/MAP information for connected-vehicle awareness."    # Default V2X recommendation.

def build_operator_message(row: pd.Series, state: str) -> str:
    # Operator-message builder.
    # Main purpose: create one concise human-readable summary for dashboard or report examples.
    # Message combines risk score, speed, and recommended traffic-management action.

    point_id         = row.get("point_id")                                       # Sampling point identifier read from row.
    speed            = row.get("analysis_speed_kmh", row.get("speed_kmh"))       # Cleaned analysis speed read from row.
    risk_score       = row.get("fuzzy_risk_score")                               # Fuzzy risk score read from row.
    spillback_score  = row.get("queue_spillback_risk_score")                     # Queue-spillback risk score read from row.

    if state == "critical_crossing_protection":                                  # Critical state message.
        return f"Critical crossing risk at {point_id}: speed={speed:.2f} km/h, risk={risk_score:.2f}, spillback={spillback_score:.2f}. Hold upstream release and clear downstream first."

    if state == "queue_spillback_watch":                                         # High queue-spillback watch message.
        return f"High queue-spillback watch at {point_id}: speed={speed:.2f} km/h, risk={risk_score:.2f}. Prioritize downstream clearance."

    if state == "rush_hour_adaptive_control":                                    # Rush-hour adaptive-control message.
        return f"Rush-hour adaptive control recommended at {point_id}: risk={risk_score:.2f}. Adjust green timing only within safety constraints."

    if state == "elevated_monitoring":                                           # Medium-risk monitoring message.
        return f"Elevated monitoring at {point_id}: risk={risk_score:.2f}. Prepare signal adjustment if congestion persists."

    return f"Normal monitoring at {point_id}: speed={speed:.2f} km/h, risk={risk_score:.2f}."    # Normal monitoring message.


def calculate_control_priority(row: pd.Series, state: str) -> int:
    # Control-priority calculator.
    # Main purpose: convert recommendation state into numeric priority for sorting and dashboard display.
    # Higher priority means stronger need for operator attention or automated advisory response.

    if state == "critical_crossing_protection":                                 # Critical state priority.
        return 5                                                                # Highest priority assigned to crossing-protection action.

    if state == "queue_spillback_watch":                                        # Queue-spillback watch priority.
        return 4                                                                # High priority assigned to spillback-watch action.

    if state == "rush_hour_adaptive_control":                                   # Rush-hour adaptive-control priority.
        return 3                                                                # Medium-high priority assigned to adaptive control.

    if state == "elevated_monitoring":                                          # Elevated monitoring priority.
        return 2                                                                # Medium priority assigned to monitoring action.

    return 1                                                                    # Lowest priority assigned to normal monitoring.

def build_recommendations(df: pd.DataFrame) -> pd.DataFrame:
    # Row-level recommendation builder.
    # Main purpose: convert validated fuzzy-risk records into actionable smart-intersection recommendations.
    # Output connects analytics results to proposed traffic-management strategies.

    df = df.copy()                                                              # Defensive copy created before adding recommendation columns.
    operational_states = []                                                     # Temporary list for operational state labels.
    signal_actions = []                                                         # Temporary list for signal-control recommendations.
    bus_actions = []                                                            # Temporary list for bus-priority recommendations.
    pedestrian_actions = []                                                     # Temporary list for pedestrian-safety recommendations.
    motorcycle_actions = []                                                     # Temporary list for motorcycle-aware recommendations.
    v2x_actions = []                                                            # Temporary list for V2X and AV advisory recommendations.
    operator_messages = []                                                      # Temporary list for dashboard-ready operator messages.
    control_priorities = []                                                     # Temporary list for numeric control-priority values.

    for _, row in df.iterrows():                                                # Iterates through each traffic record for recommendation generation.
        state = classify_operational_state(row)                                 # Operational state classified from risk, speed, spillback, and context.
        operational_states.append(state)                                        # Operational state stored for output dataset.
        signal_actions.append(build_signal_action(state))                       # Signal action generated from operational state.
        bus_actions.append(build_bus_priority_action(state))                    # Bus-priority action generated from operational state.
        pedestrian_actions.append(build_pedestrian_action(state))               # Pedestrian action generated from operational state.
        motorcycle_actions.append(build_motorcycle_action(state))               # Motorcycle action generated from operational state.
        v2x_actions.append(build_v2x_action(state))                             # V2X action generated from operational state.
        operator_messages.append(build_operator_message(row, state))            # Human-readable operator message generated.
        control_priorities.append(calculate_control_priority(row, state))       # Numeric control priority generated.

    df["operational_state"] = operational_states                                # Operational state column added to dataset.
    df["control_priority"] = control_priorities                                 # Numeric control-priority column added to dataset.
    df["signal_control_recommendation"] = signal_actions                        # Signal-control recommendation column added.
    df["bus_priority_recommendation"] = bus_actions                             # Bus-priority recommendation column added.
    df["pedestrian_safety_recommendation"] = pedestrian_actions                 # Pedestrian-safety recommendation column added.
    df["motorcycle_safety_recommendation"] = motorcycle_actions                 # Motorcycle-aware recommendation column added.
    df["v2x_av_recommendation"] = v2x_actions                                   # V2X and autonomous-vehicle advisory column added.
    df["operator_message"] = operator_messages                                  # Dashboard-ready operator message column added.

    return df                                                                   # Recommendation dataset returned.


def build_hourly_recommendations(df: pd.DataFrame) -> pd.DataFrame:
    # Hourly recommendation summary builder.
    # Main purpose: aggregate row-level recommendations into readable hourly decision-support summaries.
    # Output helps final report avoid overly detailed 10-minute tables.

    hourly = (                                                                  # Aggregation pipeline started for hourly recommendation table.
        df.groupby(["date", "hour", "point_id", "point_name", "purpose", "road"], dropna=False)    # Records grouped by date, hour, point, and road.
        .agg(                                                                   # Hourly recommendation metrics calculated.
            sample_count=("operational_state", "count"),                        # Number of records in each hourly group.
            avg_analysis_speed_kmh=("analysis_speed_kmh", "mean"),              # Average cleaned speed in each hour.
            avg_fuzzy_risk_score=("fuzzy_risk_score", "mean"),                  # Average fuzzy risk score in each hour.
            max_fuzzy_risk_score=("fuzzy_risk_score", "max"),                   # Maximum fuzzy risk score in each hour.
            avg_queue_spillback_risk_score=("queue_spillback_risk_score", "mean"),    # Average queue-spillback risk in each hour.
            max_queue_spillback_risk_score=("queue_spillback_risk_score", "max"),     # Maximum queue-spillback risk in each hour.
            max_control_priority=("control_priority", "max"),                   # Highest control priority in each hour.
            dominant_operational_state=("operational_state", get_dominant_value),    # Most frequent operational state in each hour.
            critical_count=("risk_level", lambda s: (s == "critical").sum()),   # Number of critical-risk records in each hour.
            high_count=("risk_level", lambda s: (s == "high").sum()),           # Number of high-risk records in each hour.
        )
        .reset_index()                                                          # Grouped index converted back into normal table columns.
    )

    numeric_columns = [                                                          # Numeric columns selected for rounding.
        "avg_analysis_speed_kmh",                                                # Average cleaned speed column.
        "avg_fuzzy_risk_score",                                                  # Average fuzzy risk score column.
        "max_fuzzy_risk_score",                                                  # Maximum fuzzy risk score column.
        "avg_queue_spillback_risk_score",                                        # Average queue-spillback score column.
        "max_queue_spillback_risk_score",                                        # Maximum queue-spillback score column.
    ]

    hourly[numeric_columns] = hourly[numeric_columns].round(2)                  # Numeric hourly metrics rounded for report readability.

    return hourly                                                               # Hourly recommendation table returned.


def build_point_summary(df: pd.DataFrame) -> pd.DataFrame:
    # Point-level recommendation summary builder.
    # Main purpose: summarize action frequency and priority by sampling point.
    # Output supports final report section about recommended smart-intersection strategies.

    summary = (                                                                 # Aggregation pipeline started for point-level recommendation summary.
        df.groupby(["point_id", "point_name", "purpose", "road"], dropna=False) # Records grouped by sampling point and road.
        .agg(                                                                   # Recommendation metrics calculated.
            sample_count=("operational_state", "count"),                        # Number of records for each sampling point.
            avg_analysis_speed_kmh=("analysis_speed_kmh", "mean"),              # Average cleaned speed at each point.
            avg_fuzzy_risk_score=("fuzzy_risk_score", "mean"),                  # Average fuzzy risk score at each point.
            avg_queue_spillback_risk_score=("queue_spillback_risk_score", "mean"),    # Average queue-spillback risk score at each point.
            max_control_priority=("control_priority", "max"),                   # Maximum control priority observed at each point.
            critical_crossing_protection_count=("operational_state", lambda s: (s == "critical_crossing_protection").sum()),    # Count of critical crossing-protection recommendations.
            queue_spillback_watch_count=("operational_state", lambda s: (s == "queue_spillback_watch").sum()),    # Count of queue-spillback watch recommendations.
            rush_hour_adaptive_control_count=("operational_state", lambda s: (s == "rush_hour_adaptive_control").sum()),    # Count of rush-hour adaptive-control recommendations.
            elevated_monitoring_count=("operational_state", lambda s: (s == "elevated_monitoring").sum()),    # Count of elevated monitoring recommendations.
            normal_monitoring_count=("operational_state", lambda s: (s == "normal_monitoring").sum()),    # Count of normal monitoring records.
            dominant_operational_state=("operational_state", get_dominant_value),    # Most frequent operational state at each point.
        )
        .reset_index()                                                          # Grouped index converted back into normal table columns.
    )

    numeric_columns = [                                                         # Numeric columns selected for rounding.
        "avg_analysis_speed_kmh",                                                # Average cleaned speed column.
        "avg_fuzzy_risk_score",                                                  # Average fuzzy risk score column.
        "avg_queue_spillback_risk_score",                                        # Average queue-spillback risk column.
    ]

    summary[numeric_columns] = summary[numeric_columns].round(2)                # Numeric point-level metrics rounded for report readability.

    return summary                                                              # Point-level recommendation summary returned.


def main() -> None:
    # Main smart-intersection recommendation pipeline.
    # Pipeline position: runs after fuzzy risk validation and before ML comparison or final reporting.
    # Output converts analytics into practical traffic-management strategies for the proposed system.

    CURATED_DIR.mkdir(parents=True, exist_ok=True)                              # Curated output folder created when missing.
    REPORT_TABLE_DIR.mkdir(parents=True, exist_ok=True)                         # Report table folder created when missing.

    if not VALIDATED_INPUT.exists():                                             # Validated fuzzy-risk input checked before recommendation generation.
        raise FileNotFoundError(f"Validated fuzzy risk input not found: {VALIDATED_INPUT}")    # Clear error raised when Step 7.5 output is missing.

    df = pd.read_csv(VALIDATED_INPUT)                                            # Validated fuzzy-risk dataset loaded into dataframe.

    df["collected_at_bangkok"] = pd.to_datetime(                                 # Timestamp column converted into datetime format.
        df["collected_at_bangkok"],                                              # Bangkok timestamp column selected from validated dataset.
        errors="coerce",                                                         # Invalid timestamps converted into missing datetime values.
    )

    df["date"] = df["collected_at_bangkok"].dt.date                              # Calendar date extracted for hourly recommendation grouping.
    df["hour"] = df["collected_at_bangkok"].dt.hour                              # Hour extracted for hourly recommendation grouping.
    df["analysis_speed_kmh"] = pd.to_numeric(df["analysis_speed_kmh"], errors="coerce")    # Cleaned speed converted into numeric format.
    df["fuzzy_risk_score"] = pd.to_numeric(df["fuzzy_risk_score"], errors="coerce")    # Fuzzy risk score converted into numeric format.
    df["queue_spillback_risk_score"] = pd.to_numeric(df["queue_spillback_risk_score"], errors="coerce")    # Queue-spillback risk converted into numeric format.

    recommendation_df = build_recommendations(df)                                # Row-level recommendation dataset generated.
    hourly_df = build_hourly_recommendations(recommendation_df)                  # Hourly recommendation summary generated.
    summary_df = build_point_summary(recommendation_df)                          # Point-level recommendation summary generated.

    recommendation_df.to_csv(                                                    # Row-level recommendation dataset exported.
        ACTION_OUTPUT,                                                           # Output path for intersection_recommendations.csv.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    hourly_df.to_csv(                                                            # Hourly recommendation dataset exported.
        HOURLY_OUTPUT,                                                           # Output path for hourly_intersection_recommendations.csv.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    summary_df.to_csv(                                                           # Point-level recommendation summary exported.
        SUMMARY_OUTPUT,                                                          # Output path for recommendation_summary_by_point.csv.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    summary_df.to_csv(                                                           # Report-ready point-level recommendation summary exported.
        REPORT_SUMMARY,                                                          # Report table output path.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for report table compatibility.
    )

    hourly_df.to_csv(                                                            # Report-ready hourly recommendation table exported.
        REPORT_HOURLY,                                                           # Report table output path.
        index=False,                                                             # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                    # UTF-8 with BOM used for report table compatibility.
    )
    print("Smart-intersection recommendation generation completed successfully.") # Console confirmation for successful recommendation generation.
    print(f"Recommendation output: {ACTION_OUTPUT}")                              # Row-level recommendation output path printed.
    print(f"Hourly recommendation output: {HOURLY_OUTPUT}")                       # Hourly recommendation output path printed.
    print(f"Summary output: {SUMMARY_OUTPUT}")                                    # Point-level summary output path printed.
    print(f"Report summary output: {REPORT_SUMMARY}")                             # Report summary output path printed.

if __name__ == "__main__":                                                       # Direct script execution guard.
    main()                                                                      # Main recommendation pipeline executed when script runs from terminal.