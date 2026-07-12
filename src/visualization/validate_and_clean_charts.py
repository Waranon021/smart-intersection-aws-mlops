"""Data-quality validation and cleaned-chart pipeline for API speed observations.

Presentation role
-----------------
This file flags unusually high urban speed values, preserves raw values, creates capped analysis
fields, calculates rolling trends, exports outlier evidence, and regenerates charts using explicit
cleaning assumptions. It prevents a visually convenient chart from silently replacing the raw
source and supports transparent discussion of API uncertainty in the report.
"""

from pathlib import Path                                                       # Path library for stable project-folder navigation across terminal locations.
import matplotlib.pyplot as plt                                                # Matplotlib library for generating validation and cleaned report charts.
import pandas as pd                                                            # Pandas library for outlier detection, validation tables, and chart-ready aggregation.

PROJECT_ROOT       = Path(__file__).resolve().parents[2]                       # Project root resolved from src/visualization/ script location.
RISK_INPUT         = PROJECT_ROOT / "data" / "curated" / "fuzzy_risk_scores.csv"    # Input dataset created by fuzzy_risk_logic.py.
CURATED_DIR        = PROJECT_ROOT / "data" / "curated"                         # Curated output folder for validated analytical datasets.
FIGURE_DIR         = PROJECT_ROOT / "reports" / "figures"                      # Report figure folder for cleaned visualization outputs.
TABLE_DIR          = PROJECT_ROOT / "reports" / "tables"                       # Report table folder for validation and outlier evidence.
VALIDATED_OUTPUT   = CURATED_DIR / "fuzzy_risk_scores_validated.csv"           # Validated output dataset preserving raw speed and adding analysis-safe speed fields.
OUTLIER_SUMMARY    = TABLE_DIR / "outlier_summary_by_point.csv"                # Report-ready summary table showing potential speed outliers by sampling point.
OUTLIER_DETAILS    = TABLE_DIR / "potential_speed_outlier_details.csv"         # Report-ready detail table listing records above the outlier threshold.
DPI                = 200                                                        # Figure export resolution for clear report and presentation screenshots.
MAIN_POINT_ID      = "makkasan_crossing_reference"                             # Main case-study point used for railway-crossing focused cleaned charts.
OUTLIER_SPEED_KMH  = 80.0                                                       # Urban-context threshold for flagging unusually high API speed values.
SPEED_CAP_KMH      = 80.0                                                       # Upper cap used only for cleaned visualization and analysis features.
ROLLING_WINDOW     = 6                                                          # Rolling window size based on six 10-minute records, equal to 60 minutes.

def save_chart(output_path: Path) -> None:
    # Chart export helper.
    # Main purpose: keep chart export behavior consistent across validation figures.
    # Tight layout reduces label cutoff in report and presentation usage.

    plt.tight_layout()                                                          # Layout spacing adjusted before saving figure.
    plt.savefig(output_path, dpi=DPI, bbox_inches="tight")                      # Current figure saved as high-resolution PNG file.
    plt.close()                                                                 # Figure closed after export to avoid memory buildup.

def load_dataset() -> pd.DataFrame:
    # Validated dataset loader.
    # Main purpose: load fuzzy risk dataset and normalize core numeric/date columns.
    # Input dataset contains speed, congestion, fuzzy risk, queue-spillback risk, source type, and location context.

    if not RISK_INPUT.exists():                                                 # Input file availability check before validation starts.
        raise FileNotFoundError(f"Fuzzy risk input file not found: {RISK_INPUT}")    # Clear error raised when Step 6 output is missing.

    df = pd.read_csv(RISK_INPUT)                                                # Fuzzy risk score dataset loaded into dataframe.

    df["collected_at_bangkok"] = pd.to_datetime(                                # Bangkok timestamp converted into datetime format.
        df["collected_at_bangkok"],                                             # Timestamp column selected from input dataset.
        errors="coerce",                                                        # Invalid timestamp values converted into missing datetime values.
    )

    df["speed_kmh"] = pd.to_numeric(df["speed_kmh"], errors="coerce")           # Raw speed column converted into numeric format.

    df["fuzzy_risk_score"] = pd.to_numeric(                                     # Fuzzy risk score converted into numeric format.
        df["fuzzy_risk_score"],                                                 # Fuzzy risk score column selected from input dataset.
        errors="coerce",                                                        # Invalid values converted into missing numeric values.
    )

    df["queue_spillback_risk_score"] = pd.to_numeric(                           # Queue-spillback risk score converted into numeric format.
        df["queue_spillback_risk_score"],                                       # Queue-spillback risk column selected from input dataset.
        errors="coerce",                                                        # Invalid values converted into missing numeric values.
    )

    df["congestion_index"] = pd.to_numeric(                                     # Congestion index converted into numeric format.
        df["congestion_index"],                                                 # Congestion index column selected from input dataset.
        errors="coerce",                                                        # Invalid values converted into missing numeric values.
    )

    df["date"] = df["collected_at_bangkok"].dt.date                             # Calendar date extracted for daily grouping.

    df["hour"] = df["collected_at_bangkok"].dt.hour                             # Hour extracted for hourly grouping.

    return df                                                                   # Prepared dataframe returned for validation steps.

def add_validation_fields(df: pd.DataFrame) -> pd.DataFrame:
    # Validation-field builder.
    # Main purpose: preserve raw speed while adding outlier flags and capped analysis speed.
    # Raw speed remains unchanged for auditability; capped speed supports cleaner charts and safer ML inputs.

    df = df.copy()                                                              # Defensive copy created before adding validation fields.
    df["potential_speed_outlier"] = df["speed_kmh"] > OUTLIER_SPEED_KMH         # Potential outlier flag assigned to speeds above urban-context threshold.
    df["analysis_speed_kmh"] = df["speed_kmh"].clip(upper=SPEED_CAP_KMH)        # Analysis-safe speed created by capping high values while preserving raw speed.
    df["speed_cap_applied"] = df["speed_kmh"] != df["analysis_speed_kmh"]        # Flag showing whether capped speed differs from raw speed.
    df = df.sort_values(["point_id", "collected_at_bangkok"])                   # Records sorted by point and time before rolling calculation.
    df["analysis_speed_rolling_60min"] = (                                      # Rolling average speed created for smoother traffic trend interpretation.
        df.groupby("point_id")["analysis_speed_kmh"]                            # Analysis speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=ROLLING_WINDOW, min_periods=1).mean())    # Six-record rolling average calculated with early-window support.
        .round(2)                                                               # Rolling average rounded for report readability.
    )

    df["risk_rolling_60min"] = (                                                # Rolling average fuzzy risk score created for cleaner risk trend.
        df.groupby("point_id")["fuzzy_risk_score"]                              # Risk score grouped by sampling point.
        .transform(lambda s: s.rolling(window=ROLLING_WINDOW, min_periods=1).mean())    # Six-record rolling average calculated with early-window support.
        .round(2)                                                               # Rolling risk value rounded for report readability.
    )

    df["queue_spillback_rolling_60min"] = (                                     # Rolling average queue-spillback risk score created for railway-crossing narrative.
        df.groupby("point_id")["queue_spillback_risk_score"]                    # Queue-spillback score grouped by sampling point.
        .transform(lambda s: s.rolling(window=ROLLING_WINDOW, min_periods=1).mean())    # Six-record rolling average calculated with early-window support.
        .round(2)                                                               # Rolling spillback value rounded for report readability.
    )

    return df                                                                   # Validated dataframe returned with raw and analysis-safe fields.


def build_outlier_summary(df: pd.DataFrame) -> pd.DataFrame:
    # Outlier-summary builder.
    # Main purpose: quantify unusually high speed values by sampling point and Longdo source type.
    # Summary supports limitation discussion about road-level API estimates and map snapping behavior.

    summary = (                                                                 # Aggregation pipeline started for outlier summary.
        df.groupby(["point_id", "point_name", "purpose", "road"], dropna=False) # Records grouped by sampling point and snapped road.
        .agg(                                                                   # Outlier and speed statistics calculated.
            sample_count=("speed_kmh", "count"),                                # Total available speed samples.
            outlier_count=("potential_speed_outlier", "sum"),                   # Number of records above outlier threshold.
            capped_count=("speed_cap_applied", "sum"),                          # Number of records affected by analysis-speed cap.
            avg_raw_speed_kmh=("speed_kmh", "mean"),                            # Average raw speed before capping.
            max_raw_speed_kmh=("speed_kmh", "max"),                             # Maximum raw speed observed in dataset.
            avg_analysis_speed_kmh=("analysis_speed_kmh", "mean"),              # Average capped analysis speed.
            max_analysis_speed_kmh=("analysis_speed_kmh", "max"),               # Maximum capped analysis speed.
            real_time_count=("longdo_source", lambda s: (s == "real-time").sum()),    # Real-time records counted for source-quality context.
            predicted_count=("longdo_source", lambda s: (s == "predicted").sum()),    # Predicted records counted for source-quality context.
        )
        .reset_index()                                                          # Grouped index converted back into normal columns.
    )

    summary["outlier_rate_pct"] = (summary["outlier_count"] / summary["sample_count"] * 100).round(2)    # Outlier rate calculated as percentage.

    numeric_columns = [                                                         # Numeric columns selected for clean rounding.
        "avg_raw_speed_kmh",                                                     # Average raw speed column.
        "max_raw_speed_kmh",                                                     # Maximum raw speed column.
        "avg_analysis_speed_kmh",                                                # Average capped speed column.
        "max_analysis_speed_kmh",                                                # Maximum capped speed column.
    ]

    summary[numeric_columns] = summary[numeric_columns].round(2)                # Numeric speed metrics rounded for report readability.

    return summary                                                              # Outlier summary dataframe returned.

def export_outlier_details(df: pd.DataFrame) -> None:
    # Outlier-detail exporter.
    # Main purpose: preserve individual suspicious high-speed records for audit and report appendix.
    # Detail table helps justify cleaned visualizations without deleting original raw data.

    detail_columns = [                                                          # Columns selected for outlier detail export.
        "collected_at_bangkok",                                                  # Timestamp of potential outlier record.
        "point_id",                                                             # Sampling point identifier.
        "point_name",                                                           # Human-readable point name.
        "road",                                                                 # Snapped road name returned by Longdo.
        "speed_kmh",                                                            # Raw speed value before capping.
        "analysis_speed_kmh",                                                   # Capped speed value used in cleaned analysis.
        "longdo_source",                                                        # Real-time or predicted source type.
        "snapped_lon",                                                          # Snapped longitude returned by Longdo.
        "snapped_lat",                                                          # Snapped latitude returned by Longdo.
    ]

    outliers = df[df["potential_speed_outlier"]].copy()                         # Potential outlier records selected.

    outliers[detail_columns].to_csv(                                            # Potential outlier details exported to report table folder.
        OUTLIER_DETAILS,                                                        # Output path for outlier detail table.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

def make_cleaned_speed_trend_chart(df: pd.DataFrame) -> None:
    # Cleaned main-point speed trend chart.
    # Main purpose: show railway-crossing speed pattern with capped speed and 60-minute rolling average.
    # Chart interpretation: cleaned speed trend reduces misleading impact from unusually high API speed spikes.

    main_df = df[df["point_id"] == MAIN_POINT_ID].copy()                         # Main railway-crossing reference point selected.
    main_df = main_df.sort_values("collected_at_bangkok")                       # Records sorted by timestamp for correct line plotting.
    main_df[                                                                    # Chart-ready table exported for traceability.
        [
            "collected_at_bangkok",                                             # Timestamp column.
            "speed_kmh",                                                        # Raw speed column.
            "analysis_speed_kmh",                                               # Capped analysis speed column.
            "analysis_speed_rolling_60min",                                     # Rolling 60-minute speed column.
            "potential_speed_outlier",                                          # Outlier flag column.
        ]
    ].to_csv(
        TABLE_DIR / "chart_cleaned_main_point_speed_trend.csv",                 # Output table path for cleaned speed trend chart data.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(14, 6))                                                  # New single figure created for cleaned speed trend.
    plt.plot(main_df["collected_at_bangkok"], main_df["analysis_speed_kmh"], marker="o", markersize=2)    # Capped analysis speed plotted over time.
    plt.plot(main_df["collected_at_bangkok"], main_df["analysis_speed_rolling_60min"], linewidth=2)    # Rolling 60-minute speed trend plotted.
    plt.title("Cleaned Traffic Speed Trend at Makkasan Railway Crossing Reference Point")    # Chart title added for report interpretation.
    plt.xlabel("Collection Time (Bangkok)")                                      # X-axis label added with timezone context.
    plt.ylabel("Speed (km/h)")                                                   # Y-axis label added with speed unit.
    plt.legend(["Capped Speed", "60-Minute Rolling Average"])                    # Legend added to distinguish raw-capped trend and smoothed trend.
    plt.grid(True, alpha=0.3)                                                    # Light grid added for easier value reading.
    plt.gcf().autofmt_xdate()                                                    # Date labels rotated automatically to reduce overlap.
    save_chart(FIGURE_DIR / "main_point_speed_trend_cleaned.png")                # Cleaned speed trend chart exported to reports/figures.


def make_hourly_cleaned_speed_chart(df: pd.DataFrame) -> None:
    # Hourly cleaned speed chart.
    # Main purpose: show average capped speed by hour for each sampling point.
    # Chart interpretation: hourly aggregation reduces 10-minute noise and supports daily traffic-pattern discussion.

    chart_data = (                                                              # Aggregation pipeline started for hourly analysis speed.
        df.groupby(["hour", "point_id"], dropna=False)["analysis_speed_kmh"]     # Records grouped by hour and sampling point.
        .mean()                                                                 # Average capped speed calculated.
        .reset_index()                                                          # Grouped result converted into normal columns.
        .pivot(index="hour", columns="point_id", values="analysis_speed_kmh")    # Table reshaped into hour-by-point format.
        .sort_index()                                                           # Hour values sorted from 0 to 23.
    )

    chart_data.to_csv(                                                          # Chart-ready data exported for report evidence.
        TABLE_DIR / "chart_hourly_cleaned_speed_by_point.csv",                  # Output table path for cleaned hourly speed chart data.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(12, 6))                                                  # New single figure created for hourly cleaned speed chart.
    chart_data.plot(marker="o")                                                  # Line chart generated with one line per sampling point.
    plt.title("Average Capped Traffic Speed by Hour")                            # Chart title added for report readability.
    plt.xlabel("Hour of Day")                                                    # X-axis label added for temporal interpretation.
    plt.ylabel("Average Capped Speed (km/h)")                                    # Y-axis label added with analysis speed unit.
    plt.xticks(range(0, 24))                                                     # Hour ticks shown from 0 to 23.
    plt.grid(True, alpha=0.3)                                                    # Light grid added for easier comparison.
    plt.legend(title="Sampling Point")                                           # Legend added to identify sampling points.
    save_chart(FIGURE_DIR / "average_capped_speed_by_hour.png")                  # Cleaned hourly speed chart exported to reports/figures.

def make_hourly_risk_trend_chart(df: pd.DataFrame) -> None:
    # Hourly fuzzy-risk trend chart.
    # Main purpose: summarize fuzzy risk score by hour at the main railway-crossing point.
    # Chart interpretation: hourly risk trend is easier to read than dense 10-minute risk score plotting.

    main_df = df[df["point_id"] == MAIN_POINT_ID].copy()                         # Main railway-crossing reference point selected.

    hourly = (                                                                  # Aggregation pipeline started for hourly risk table.
        main_df.groupby(["date", "hour"], dropna=False)                         # Records grouped by date and hour.
        .agg(                                                                   # Hourly values calculated.
            avg_fuzzy_risk_score=("fuzzy_risk_score", "mean"),                  # Average fuzzy risk score per hour.
            avg_queue_spillback_risk_score=("queue_spillback_risk_score", "mean"),    # Average queue-spillback risk score per hour.
            avg_analysis_speed_kmh=("analysis_speed_kmh", "mean"),              # Average capped speed per hour.
        )
        .reset_index()                                                          # Grouped result converted into normal columns.
    )

    hourly["hour_index"] = range(len(hourly))                                    # Sequential x-axis index created for multi-day hourly chart readability.

    hourly.to_csv(                                                              # Chart-ready hourly risk data exported.
        TABLE_DIR / "chart_hourly_fuzzy_risk_main_point.csv",                   # Output table path for hourly risk trend data.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(14, 6))                                                  # New single figure created for hourly risk trend.
    plt.plot(hourly["hour_index"], hourly["avg_fuzzy_risk_score"], marker="o", markersize=2)    # Hourly average fuzzy risk score plotted.
    plt.plot(hourly["hour_index"], hourly["avg_queue_spillback_risk_score"], marker="x", markersize=2)    # Hourly average queue-spillback risk score plotted.
    plt.title("Hourly Average Fuzzy Risk Score at Makkasan Railway Crossing Reference Point")    # Chart title added for report interpretation.
    plt.xlabel("Sequential Hour Across Collection Period")                       # X-axis label added for multi-day hourly timeline.
    plt.ylabel("Average Risk Score (0–100)")                                     # Y-axis label added with risk score scale.
    plt.legend(["Fuzzy Risk Score", "Queue Spillback Risk Score"])               # Legend added to distinguish general and spillback risk scores.
    plt.grid(True, alpha=0.3)                                                    # Light grid added for easier trend reading.
    save_chart(FIGURE_DIR / "hourly_fuzzy_risk_main_point.png")                  # Hourly risk trend chart exported to reports/figures.

def make_outlier_count_chart(summary: pd.DataFrame) -> None:
    # Outlier-count chart.
    # Main purpose: show how many unusually high-speed records appear at each sampling point.
    # Chart interpretation: point-specific outlier concentration helps explain data cleaning decisions.

    chart_data = summary.sort_values("outlier_count", ascending=False)           # Summary sorted by outlier count from highest to lowest.

    chart_data.to_csv(                                                          # Chart-ready outlier summary exported.
        TABLE_DIR / "chart_speed_outlier_count_by_point.csv",                   # Output table path for outlier chart data.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(12, 6))                                                  # New single figure created for outlier count chart.
    plt.bar(chart_data["point_id"], chart_data["outlier_count"])                 # Bar chart generated for outlier counts by point.
    plt.title("Potential Speed Outlier Count by Sampling Point")                 # Chart title added for validation discussion.
    plt.xlabel("Sampling Point")                                                 # X-axis label added for location context.
    plt.ylabel("Number of Records Above 80 km/h")                                # Y-axis label added with outlier threshold context.
    plt.xticks(rotation=20, ha="right")                                          # X-axis labels rotated to reduce overlap.
    plt.grid(axis="y", alpha=0.3)                                                # Light horizontal grid added for easier comparison.

    save_chart(FIGURE_DIR / "speed_outlier_count_by_point.png")                  # Outlier count chart exported to reports/figures.

def main() -> None:
    # Main validation and cleaned-chart pipeline.
    # Pipeline position: runs after make_report_charts.py and before ML training.
    # Output preserves raw data, adds analysis-safe speed fields, and creates cleaner report visuals.

    CURATED_DIR.mkdir(parents=True, exist_ok=True)                               # Curated folder created when missing.
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)                                # Figure folder created when missing.
    TABLE_DIR.mkdir(parents=True, exist_ok=True)                                 # Table folder created when missing.

    df = load_dataset()                                                          # Fuzzy risk dataset loaded and normalized.

    validated_df = add_validation_fields(df)                                     # Outlier flags, capped speed, and rolling averages added.
    outlier_summary = build_outlier_summary(validated_df)                        # Point-level outlier summary created.
    validated_df.to_csv(                                                        # Validated dataset exported to curated folder.
        VALIDATED_OUTPUT,                                                       # Validated dataset output path.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Thai road names and Excel compatibility.
    )

    outlier_summary.to_csv(                                                      # Outlier summary exported to report table folder.
        OUTLIER_SUMMARY,                                                        # Outlier summary output path.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for report table compatibility.
    )

    export_outlier_details(validated_df)                                         # Potential outlier detail records exported.
    make_cleaned_speed_trend_chart(validated_df)                                 # Cleaned main-point speed trend chart generated.
    make_hourly_cleaned_speed_chart(validated_df)                                # Hourly capped-speed chart generated.
    make_hourly_risk_trend_chart(validated_df)                                   # Hourly fuzzy-risk trend chart generated.
    make_outlier_count_chart(outlier_summary)                                    # Outlier-count chart generated.

    print("Validation and cleaned chart generation completed successfully.")      # Console confirmation for successful validation step.
    print(f"Validated dataset: {VALIDATED_OUTPUT}")                              # Validated dataset output path printed.
    print(f"Outlier summary: {OUTLIER_SUMMARY}")                                 # Outlier summary output path printed.
    print(f"Outlier details: {OUTLIER_DETAILS}")                                 # Outlier details output path printed.
    print(f"Figures saved to: {FIGURE_DIR}")                                     # Figure output folder printed.

if __name__ == "__main__":                                                       # Direct script execution guard.
    main()                                                                      # Main validation and cleaned-chart pipeline executed when script runs from terminal.