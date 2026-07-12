"""Batch chart-generation pipeline for the original AWS/Longdo analytical results.

Presentation role
-----------------
This file reads fuzzy-risk and related curated tables, prepares chart-ready aggregations, and saves
high-resolution figures plus supporting CSV tables for the report, README, and presentation.
Each chart helper documents its source columns and analytical purpose so visual evidence can be
traced back to the processing and decision layers.
"""

from pathlib import Path                                                       # Path library for stable project-folder navigation across terminal locations.
import matplotlib.pyplot as plt                                                # Matplotlib library for generating report-ready charts without external dashboard tools.
import pandas as pd                                                            # Pandas library for reading curated CSV data and preparing chart-ready tables.

PROJECT_ROOT       = Path(__file__).resolve().parents[2]                       # Project root resolved from src/visualization/ script location.
RISK_INPUT         = PROJECT_ROOT / "data" / "curated" / "fuzzy_risk_scores.csv"    # Main curated dataset produced by fuzzy_risk_logic.py.
FIGURE_DIR         = PROJECT_ROOT / "reports" / "figures"                      # Output folder for PNG figures used in report, presentation, and GitHub README.
TABLE_DIR          = PROJECT_ROOT / "reports" / "tables"                       # Output folder for chart-ready summary tables.
DPI                = 200                                                        # Figure export resolution for clear report and presentation screenshots.
MAIN_POINT_ID      = "makkasan_crossing_reference"                             # Main case-study point used for railway-crossing focused time-series charts.
RISK_LEVEL_ORDER   = ["low", "medium", "high", "critical"]                     # Risk-level order used for consistent chart and table presentation.

def save_chart(output_path: Path) -> None:
    # Chart export helper.
    # Main purpose: keep figure saving behavior consistent across all report charts.
    # Tight layout reduces label cutoff when charts are inserted into PDF report or presentation slides.

    plt.tight_layout()                                                          # Layout adjusted to reduce overlap between title, axis labels, and tick labels.
    plt.savefig(output_path, dpi=DPI, bbox_inches="tight")                      # Current matplotlib figure saved as a high-resolution PNG file.
    plt.close()                                                                 # Figure closed after saving to prevent memory buildup during batch chart generation.

def load_risk_dataset() -> pd.DataFrame:
    # Curated fuzzy-risk dataset loader.
    # Main purpose: load decision-support dataset created after congestion feature engineering.
    # This dataset contains raw speed, congestion index, fuzzy risk score, risk level, and point context columns.

    if not RISK_INPUT.exists():                                                 # Input file availability check before visualization starts.
        raise FileNotFoundError(f"Fuzzy risk input file not found: {RISK_INPUT}")    # Clear error raised when Step 6 output is missing.

    df = pd.read_csv(RISK_INPUT)                                                # Fuzzy risk score CSV loaded into pandas dataframe.

    df["collected_at_bangkok"] = pd.to_datetime(                                # Timestamp column converted into datetime format for time-series charts.
        df["collected_at_bangkok"],                                             # Bangkok timestamp column selected from curated dataset.
        errors="coerce",                                                        # Invalid timestamp values converted into missing datetime values.
    )

    df["speed_kmh"] = pd.to_numeric(df["speed_kmh"], errors="coerce")           # Speed column converted into numeric format for chart aggregation.
    df["congestion_index"] = pd.to_numeric(df["congestion_index"], errors="coerce")    # Congestion index converted into numeric format.
    df["fuzzy_risk_score"] = pd.to_numeric(df["fuzzy_risk_score"], errors="coerce")    # Fuzzy risk score converted into numeric format.
    df["queue_spillback_risk_score"] = pd.to_numeric(                           # Queue-spillback score converted into numeric format.
        df["queue_spillback_risk_score"],                                       # Queue-spillback risk score column selected.
        errors="coerce",                                                        # Invalid values converted into missing numeric values.
    )

    df["date"] = df["collected_at_bangkok"].dt.date                             # Calendar date extracted for daily grouping.
    df["hour"] = df["collected_at_bangkok"].dt.hour                             # Hour extracted for hourly traffic-pattern grouping.

    return df                                                                   # Cleaned dataframe returned for all chart functions.

def make_average_speed_by_hour_chart(df: pd.DataFrame) -> None:
    # Average-speed-by-hour chart.
    # Main purpose: compare hourly traffic speed patterns across the three sampling points.
    # Chart interpretation: lower average speed indicates heavier congestion or slower traffic movement.

    chart_data = (                                                              # Aggregation pipeline started for hourly average speed.
        df.groupby(["hour", "point_id"], dropna=False)["speed_kmh"]             # Records grouped by hour and sampling point.
        .mean()                                                                 # Average speed calculated for each hour and point.
        .reset_index()                                                          # Grouped result converted back into normal columns.
        .pivot(index="hour", columns="point_id", values="speed_kmh")            # Table reshaped into hour-by-point format for line plotting.
        .sort_index()                                                           # Hour values sorted from 0 to 23.
    )

    chart_data.to_csv(TABLE_DIR / "chart_average_speed_by_hour.csv", encoding="utf-8-sig")    # Chart-ready data exported for report evidence.

    plt.figure(figsize=(12, 6))                                                  # New single figure created for hourly average speed chart.
    chart_data.plot(marker="o")                                                  # Line chart generated with one line per sampling point.
    plt.title("Average Traffic Speed by Hour")                                   # Chart title added for report readability.
    plt.xlabel("Hour of Day")                                                    # X-axis label added for temporal interpretation.
    plt.ylabel("Average Speed (km/h)")                                           # Y-axis label added with speed unit.
    plt.xticks(range(0, 24))                                                     # Hour ticks shown from 0 to 23.
    plt.grid(True, alpha=0.3)                                                    # Light grid added to improve value reading without changing chart style.
    plt.legend(title="Sampling Point")                                           # Legend added to identify each point line.
    save_chart(FIGURE_DIR / "average_speed_by_hour.png")                         # Figure exported to reports/figures folder.

def make_main_point_speed_trend_chart(df: pd.DataFrame) -> None:
    # Main-point speed trend chart.
    # Main purpose: show how speed changes over time at the main Asok-Din Daeng railway-crossing reference point.
    # Chart interpretation: sharp drops or long low-speed periods support queue-spillback risk discussion.

    main_df = df[df["point_id"] == MAIN_POINT_ID].copy()                         # Main railway-crossing reference point selected.
    main_df = main_df.sort_values("collected_at_bangkok")                       # Time-series records sorted by timestamp.
    main_df[["collected_at_bangkok", "speed_kmh"]].to_csv(                      # Chart-ready main-point speed trend exported for traceability.
        TABLE_DIR / "chart_main_point_speed_trend.csv",                         # Output table path for the chart data.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(14, 6))                                                  # New single figure created for main-point speed trend.
    plt.plot(main_df["collected_at_bangkok"], main_df["speed_kmh"], marker="o", markersize=2)    # Time-series speed line plotted.
    plt.title("Traffic Speed Trend at Makkasan Railway Crossing Reference Point")    # Chart title added for case-study interpretation.
    plt.xlabel("Collection Time (Bangkok)")                                      # X-axis label added with timezone context.
    plt.ylabel("Speed (km/h)")                                                   # Y-axis label added with speed unit.
    plt.grid(True, alpha=0.3)                                                    # Light grid added for easier time-series reading.
    plt.gcf().autofmt_xdate()                                                    # Timestamp labels rotated automatically to prevent overlap.
    save_chart(FIGURE_DIR / "main_point_speed_trend.png")                        # Figure exported to reports/figures folder.

def make_congestion_index_by_point_chart(df: pd.DataFrame) -> None:
    # Congestion-index-by-point chart.
    # Main purpose: compare average congestion severity across sampling points.
    # Chart interpretation: higher congestion index means observed speed is further below free-flow baseline.

    chart_data = (                                                              # Aggregation pipeline started for average congestion by point.
        df.groupby(["point_id", "point_name"], dropna=False)["congestion_index"] # Records grouped by sampling point.
        .mean()                                                                 # Average congestion index calculated.
        .reset_index()                                                          # Grouped result converted into normal columns.
        .sort_values("congestion_index", ascending=False)                       # Points sorted from highest to lowest congestion.
    )

    chart_data["congestion_index_pct"] = (chart_data["congestion_index"] * 100).round(2)    # Percentage version created for report readability.

    chart_data.to_csv(                                                          # Chart-ready congestion comparison exported.
        TABLE_DIR / "chart_congestion_index_by_point.csv",                      # Output table path for chart data.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Thai text compatibility.
    )

    plt.figure(figsize=(12, 6))                                                  # New single figure created for congestion index comparison.
    plt.bar(chart_data["point_id"], chart_data["congestion_index_pct"])          # Bar chart generated from average congestion index percentage.
    plt.title("Average Congestion Index by Sampling Point")                      # Chart title added for report readability.
    plt.xlabel("Sampling Point")                                                 # X-axis label added for location context.
    plt.ylabel("Average Congestion Index (%)")                                   # Y-axis label added in percentage format.
    plt.xticks(rotation=20, ha="right")                                          # X-axis labels rotated to avoid overlap.
    plt.grid(axis="y", alpha=0.3)                                                # Light horizontal grid added for easier comparison.
    save_chart(FIGURE_DIR / "congestion_index_by_point.png")                     # Figure exported to reports/figures folder.

def make_fuzzy_risk_trend_chart(df: pd.DataFrame) -> None:
    # Fuzzy-risk time-series chart.
    # Main purpose: show decision-support risk level changes over time at the main crossing reference point.
    # Chart interpretation: high or critical peaks indicate periods requiring closer monitoring or signal-control intervention.

    main_df = df[df["point_id"] == MAIN_POINT_ID].copy()                         # Main railway-crossing reference point selected.
    main_df = main_df.sort_values("collected_at_bangkok")                       # Records sorted by timestamp for correct time-series plotting.
    main_df[["collected_at_bangkok", "fuzzy_risk_score", "queue_spillback_risk_score"]].to_csv(    # Chart-ready risk trend exported.
        TABLE_DIR / "chart_fuzzy_risk_trend.csv",                               # Output table path for risk trend chart data.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(14, 6))                                                  # New single figure created for fuzzy risk trend.
    plt.plot(main_df["collected_at_bangkok"], main_df["fuzzy_risk_score"], marker="o", markersize=2)    # Fuzzy risk score time-series line plotted.
    plt.plot(main_df["collected_at_bangkok"], main_df["queue_spillback_risk_score"], marker="x", markersize=2)    # Queue-spillback risk score time-series plotted.
    plt.title("Fuzzy Risk Score Trend at Makkasan Railway Crossing Reference Point")    # Chart title added for decision-support interpretation.
    plt.xlabel("Collection Time (Bangkok)")                                      # X-axis label added with timezone context.
    plt.ylabel("Risk Score (0–100)")                                             # Y-axis label added with risk-score scale.
    plt.legend(["Fuzzy Risk Score", "Queue Spillback Risk Score"])               # Legend added to distinguish general risk and spillback-specific risk.
    plt.grid(True, alpha=0.3)                                                    # Light grid added for easier trend reading.
    plt.gcf().autofmt_xdate()                                                    # Timestamp labels rotated automatically to prevent overlap.
    save_chart(FIGURE_DIR / "fuzzy_risk_trend_main_point.png")                   # Figure exported to reports/figures folder.

def make_risk_level_distribution_chart(df: pd.DataFrame) -> None:
    # Risk-level distribution chart.
    # Main purpose: summarize the number of records classified into low, medium, high, and critical risk.
    # Chart interpretation: distribution shows how often the system detected monitoring or intervention-level conditions.

    risk_counts = (                                                             # Risk-count table created from risk_level column.
        df["risk_level"]                                                        # Risk-level column selected.
        .value_counts()                                                         # Number of records counted for each risk level.
        .reindex(RISK_LEVEL_ORDER, fill_value=0)                                # Risk levels ordered consistently and missing levels filled with zero.
    )

    risk_counts.to_csv(                                                         # Chart-ready risk-level distribution exported.
        TABLE_DIR / "chart_risk_level_distribution.csv",                        # Output table path for distribution chart data.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(10, 6))                                                  # New single figure created for risk distribution.
    plt.bar(risk_counts.index, risk_counts.values)                              # Bar chart generated for risk-level counts.
    plt.title("Fuzzy Risk Level Distribution")                                   # Chart title added for report readability.
    plt.xlabel("Risk Level")                                                     # X-axis label added for category interpretation.
    plt.ylabel("Number of Records")                                              # Y-axis label added for count interpretation.
    plt.grid(axis="y", alpha=0.3)                                                # Light horizontal grid added for easier value comparison.
    save_chart(FIGURE_DIR / "risk_level_distribution.png")                       # Figure exported to reports/figures folder.


def make_source_type_distribution_chart(df: pd.DataFrame) -> None:
    # Longdo-source distribution chart.
    # Main purpose: compare real-time and predicted data availability by sampling point.
    # Chart interpretation: higher real-time count gives stronger evidence for observed traffic behavior.

    chart_data = (                                                              # Aggregation pipeline started for source-type count.
        df.groupby(["point_id", "longdo_source"], dropna=False)                 # Records grouped by sampling point and Longdo source type.
        .size()                                                                 # Number of records counted for each group.
        .reset_index(name="record_count")                                       # Count result converted into normal dataframe.
        .pivot(index="point_id", columns="longdo_source", values="record_count")    # Table reshaped for grouped bar chart.
        .fillna(0)                                                              # Missing source categories filled with zero.
    )

    chart_data.to_csv(                                                          # Chart-ready source-type distribution exported.
        TABLE_DIR / "chart_source_type_distribution.csv",                       # Output table path for source-type chart data.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    plt.figure(figsize=(12, 6))                                                  # New single figure created for source-type distribution.

    chart_data.plot(kind="bar")                                                  # Bar chart generated using pandas matplotlib backend.
    plt.title("Longdo Source Type Distribution by Sampling Point")               # Chart title added for data-quality interpretation.
    plt.xlabel("Sampling Point")                                                 # X-axis label added for location context.
    plt.ylabel("Number of Records")                                              # Y-axis label added for record count.
    plt.xticks(rotation=20, ha="right")                                          # X-axis labels rotated to prevent overlap.
    plt.grid(axis="y", alpha=0.3)                                                # Light horizontal grid added for easier count comparison.
    plt.legend(title="Longdo Source")                                            # Legend added to distinguish real-time and predicted records.
    save_chart(FIGURE_DIR / "source_type_distribution_by_point.png")             # Figure exported to reports/figures folder.

def make_hourly_risk_heat_table(df: pd.DataFrame) -> None:
    # Hourly risk summary table.
    # Main purpose: create a report-ready table showing average fuzzy risk score by date and hour for the main point.
    # This table supports later heatmap or dashboard creation without requiring another transformation step.

    main_df = df[df["point_id"] == MAIN_POINT_ID].copy()                         # Main railway-crossing reference point selected.

    hourly_risk = (                                                             # Aggregation pipeline started for hourly risk table.
        main_df.groupby(["date", "hour"], dropna=False)                         # Records grouped by date and hour.
        .agg(                                                                   # Hourly risk and speed metrics calculated.
            sample_count=("fuzzy_risk_score", "count"),                         # Number of records in each hourly group.
            avg_speed_kmh=("speed_kmh", "mean"),                                # Average speed per hour.
            avg_congestion_index=("congestion_index", "mean"),                  # Average congestion index per hour.
            avg_fuzzy_risk_score=("fuzzy_risk_score", "mean"),                  # Average fuzzy risk score per hour.
            max_fuzzy_risk_score=("fuzzy_risk_score", "max"),                   # Maximum fuzzy risk score per hour.
            critical_count=("risk_level", lambda s: (s == "critical").sum()),   # Critical records counted per hour.
            high_count=("risk_level", lambda s: (s == "high").sum()),           # High-risk records counted per hour.
        )
        .reset_index()                                                          # Grouped result converted into normal dataframe.
    )

    numeric_columns = [                                                         # Numeric columns selected for rounding.
        "avg_speed_kmh",                                                        # Average speed column.
        "avg_congestion_index",                                                 # Average congestion index column.
        "avg_fuzzy_risk_score",                                                 # Average fuzzy risk score column.
        "max_fuzzy_risk_score",                                                 # Maximum fuzzy risk score column.
    ]

    hourly_risk[numeric_columns] = hourly_risk[numeric_columns].round(2)         # Numeric values rounded for report readability.

    hourly_risk.to_csv(                                                         # Hourly risk table exported for report and later dashboard use.
        TABLE_DIR / "hourly_risk_summary_main_point.csv",                       # Output table path for main-point hourly risk summary.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

def main() -> None:
    # Main report-chart pipeline.
    # Pipeline position: runs after fuzzy_risk_logic.py and before README/report writing.
    # Output provides visual evidence for traffic pattern, congestion severity, fuzzy risk logic, and data-source quality.

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)                               # Figure output folder created when missing.
    TABLE_DIR.mkdir(parents=True, exist_ok=True)                                # Table output folder created when missing.

    df = load_risk_dataset()                                                    # Fuzzy risk dataset loaded and prepared for visualization.
    make_average_speed_by_hour_chart(df)                                        # Chart 1 generated: average speed by hour.
    make_main_point_speed_trend_chart(df)                                       # Chart 2 generated: speed trend at main railway-crossing point.
    make_congestion_index_by_point_chart(df)                                    # Chart 3 generated: congestion index comparison by point.
    make_fuzzy_risk_trend_chart(df)                                             # Chart 4 generated: fuzzy risk trend at main crossing point.
    make_risk_level_distribution_chart(df)                                      # Chart 5 generated: overall risk-level distribution.
    make_source_type_distribution_chart(df)                                     # Chart 6 generated: real-time vs predicted source count by point.
    make_hourly_risk_heat_table(df)                                             # Report table generated: hourly risk summary for main crossing point.

    print("Report chart generation completed successfully.")                     # Console confirmation for successful chart generation.
    print(f"Figures saved to: {FIGURE_DIR}")                                     # Figure output folder printed for quick navigation.
    print(f"Chart tables saved to: {TABLE_DIR}")                                 # Chart-data table folder printed for quick navigation.

if __name__ == "__main__":                                                       # Direct script execution guard.
    main()                                                                      # Main visualization pipeline executed when script runs from terminal.