"""Streamlit dashboard for local analytics, fuzzy risk, machine-learning results, AWS evidence, and report exploration.

Presentation role
-----------------
This file is the user-facing visualization layer of the AWS decision-support prototype. It loads
curated CSV outputs created by processing, feature, fuzzy-risk, model, and recommendation scripts.
Optional boto3 functions can query Amazon Athena, inspect S3 prefixes, and list AWS Glue tables.
The SUMO extension produces separate curated comparison files that can later be added as another
dashboard page without changing the original Longdo analytics evidence.

Code-reading guide
------------------
The file is organized into path/constants, data-loading helpers, AWS/Athena helpers, sidebar
filters, page renderers, and the final page router. Inline comments identify data provenance and
explain which upstream script creates every important input file.
"""

from pathlib import Path                                                        # Path helps the dashboard locate project folders no matter where Streamlit is launched from.
from typing import Dict, Optional                                               # Typing improves readability for query-bank and AWS helper functions.
import time                                                                     # Time is used to wait between Athena query status checks.

import pandas as pd                                                             # Pandas loads CSV files and prepares dashboard-ready tables.
import plotly.express as px                                                     # Plotly Express creates interactive charts for the dashboard.
import streamlit as st                                                          # Streamlit builds the local dashboard interface.

try:                                                                            # Optional AWS SDK import starts here.
    import boto3                                                                # Boto3 allows live Athena, S3, and Glue calls from the AWS Live Query tab.
except ImportError:                                                             # Missing boto3 should not break the local dashboard.
    boto3 = None                                                                # AWS live features will show an installation error only when used.


PROJECT_ROOT = Path(__file__).resolve().parents[1]                              # Project root is one level above dashboard/.
CURATED_DIR = PROJECT_ROOT / "data" / "curated"                                # Curated data folder stores final analytical outputs.
REPORT_TABLE_DIR = PROJECT_ROOT / "reports" / "tables"                         # Report table folder stores metrics and alert tables.
ATHENA_SQL_PATH = PROJECT_ROOT / "aws" / "athena" / "sample_queries.sql"       # SQL file is parsed to build categorized Athena query menus.

MAIN_DATA_PATH = CURATED_DIR / "prediction_enhanced_recommendations.csv"        # Main dashboard dataset with prediction-enhanced recommendations.
SUMMARY_PATH = CURATED_DIR / "prediction_enhanced_summary_by_point.csv"         # Summary table by sampling point.
MODEL_METRICS_PATH = REPORT_TABLE_DIR / "model_comparison_metrics.csv"          # Model comparison metrics table.
TOP_ALERTS_PATH = REPORT_TABLE_DIR / "top_prediction_alerts.csv"                # Top high-priority alert examples.

AWS_REGION = "ap-southeast-7"                                                   # AWS Thailand region used by this project.
S3_BUCKET = "smart-intersection-makkasan-traffic"                               # Project S3 bucket.
ATHENA_DATABASE = "smart_intersection_makkasan_athena_db"                       # Glue/Athena database name.
ATHENA_OUTPUT_LOCATION = f"s3://{S3_BUCKET}/athena-results/"                    # Athena query result location.

ROAD_NAME_MAP = {                                                               # Thai-to-English road-name mapping for dashboard readability.
    "ถนนอโศก-ดินแดง": "Asok-Din Daeng Road",                                  # Main case-study road near the railway crossing.
    "ถนนกำแพงเพชร 7": "Kamphaeng Phet 7 Road",                                # West approach road returned by Longdo.
    "ถนนเชื่อมต่อ": "Connector Road",                                         # Connector road returned by Longdo for the east approach.
}

POINT_NAME_MAP = {                                                              # Technical point IDs are mapped to presentation-friendly names.
    "makkasan_crossing_reference": "Makkasan Crossing Reference",              # Main crossing reference point.
    "asok_din_daeng_west_approach": "Asok-Din Daeng West Approach",            # West approach before the crossing.
    "asok_din_daeng_east_approach": "Asok-Din Daeng East Approach",            # East approach after the crossing.
}

st.set_page_config(                                                             # Streamlit page setup starts here.
    page_title="Smart Intersection Dashboard",                                 # Browser tab title.
    page_icon="🚦",                                                            # Browser tab icon.
    layout="wide",                                                             # Wide layout makes tables and charts easier to read.
)


# -----------------------------------------------------------------------------
# Data loading and display preparation
# -----------------------------------------------------------------------------

def safe_read_csv(path: Path) -> pd.DataFrame:
    # Safe CSV loader.
    # Main purpose: return an empty DataFrame instead of crashing if an optional output file is missing.
    # This keeps the dashboard usable even if some report tables have not been generated yet.

    if not path.exists():                                                       # File existence is checked before reading.
        return pd.DataFrame()                                                   # Empty dataframe is used as a safe fallback.

    return pd.read_csv(path)                                                     # CSV file is loaded normally when available.


def to_bool_series(series: pd.Series) -> pd.Series:
    # Boolean parser.
    # Main purpose: convert CSV-loaded boolean-like values into real True/False values.
    # This is needed because CSV files may store booleans as text such as true, True, 1, or yes.

    return (                                                                    # Boolean conversion pipeline starts here.
        series.fillna(False)                                                    # Missing values are treated as False.
        .astype(str)                                                            # All values are converted to text for consistent comparison.
        .str.strip()                                                            # Extra spaces are removed.
        .str.lower()                                                            # Text is normalized to lowercase.
        .isin(["true", "1", "yes"])                                         # True-style values are detected.
    )


def add_display_columns(df: pd.DataFrame) -> pd.DataFrame:
    # Display-column builder.
    # Main purpose: preserve raw technical columns while creating English-facing display columns.
    # Thai road names are kept in road_original and translated into road_english for dashboard tables.

    if df.empty:                                                                # Empty dataframes are returned directly.
        return df

    result_df = df.copy()                                                       # Defensive copy prevents mutation of cached data.

    if "road" in result_df.columns:                                             # Road translation runs only when a road column exists.
        result_df["road_original"] = result_df["road"]                        # Original road value is preserved for traceability.
        result_df["road_english"] = (                                          # English road-name display column is created.
            result_df["road"]                                                  # Original road column is selected.
            .map(ROAD_NAME_MAP)                                                 # Known Thai names are translated.
            .fillna(result_df["road"])                                         # Unknown values fall back to their original value.
        )
        result_df["road"] = result_df["road_english"]                         # Dashboard-facing road column becomes English.

    if "point_id" in result_df.columns:                                         # Point display conversion runs only when point_id exists.
        result_df["point_display"] = (                                         # Readable sampling point column is created.
            result_df["point_id"]                                              # Technical point ID is selected.
            .map(POINT_NAME_MAP)                                                # Known IDs are translated into readable labels.
            .fillna(result_df["point_id"])                                     # Unknown IDs fall back to original IDs.
        )

    return result_df                                                            # Prepared dataframe is returned.


@st.cache_data                                                                  # Streamlit caches local CSV loading for faster reruns.
def load_dashboard_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    # Cached dashboard data loader.
    # Main purpose: load local curated outputs produced by the AWS + local analytics pipeline.
    # The dashboard uses local files for stable demo performance, while AWS Live Query proves cloud connectivity.

    main_df = safe_read_csv(MAIN_DATA_PATH)                                      # Main recommendation dataset is loaded.
    summary_df = safe_read_csv(SUMMARY_PATH)                                     # Point-level summary dataset is loaded.
    metrics_df = safe_read_csv(MODEL_METRICS_PATH)                               # ML model metric table is loaded.
    alerts_df = safe_read_csv(TOP_ALERTS_PATH)                                   # Top alert examples are loaded.

    main_df = add_display_columns(main_df)                                       # English road and point labels are added to main data.
    summary_df = add_display_columns(summary_df)                                 # English road and point labels are added to summary data.
    alerts_df = add_display_columns(alerts_df)                                   # English road and point labels are added to alert data.

    if not main_df.empty:                                                        # Main dataframe is prepared only when available.
        main_df["collected_at_bangkok"] = pd.to_datetime(                       # Timestamp column is converted to datetime.
            main_df["collected_at_bangkok"],                                    # Bangkok timestamp column is selected.
            errors="coerce",                                                    # Invalid timestamps become missing datetime values.
        )
        main_df["date"] = main_df["collected_at_bangkok"].dt.date              # Date is extracted for filtering.
        main_df["hour"] = main_df["collected_at_bangkok"].dt.hour              # Hour is extracted for hourly charts.

        numeric_columns = [                                                     # Numeric fields used for KPIs and charts are listed.
            "speed_kmh",                                                       # Raw speed value from Longdo.
            "analysis_speed_kmh",                                              # Cleaned/capped speed used for analysis.
            "predicted_speed_next_10min",                                      # ML-predicted speed for the next 10 minutes.
            "fuzzy_risk_score",                                                # Fuzzy risk score.
            "queue_spillback_risk_score",                                      # Queue-spillback risk score.
            "predicted_congestion_index",                                      # Predicted congestion index.
            "prediction_enhanced_priority",                                    # Recommendation priority after ML enhancement.
        ]

        for column in numeric_columns:                                          # Numeric conversion loop starts here.
            if column in main_df.columns:                                       # Column existence is checked for compatibility.
                main_df[column] = pd.to_numeric(main_df[column], errors="coerce")    # Values are converted into numeric type.

        if "prediction_triggered_upgrade" in main_df.columns:                   # Upgrade flag is parsed when available.
            main_df["prediction_triggered_upgrade_bool"] = to_bool_series(      # Boolean upgrade column is created for counting.
                main_df["prediction_triggered_upgrade"]                         # Original CSV column is selected.
            )

    return main_df, summary_df, metrics_df, alerts_df                            # Prepared dashboard datasets are returned.


# -----------------------------------------------------------------------------
# Athena SQL query-bank parsing
# -----------------------------------------------------------------------------

def fallback_query_bank() -> Dict[str, Dict[str, str]]:
    # Fallback Athena query bank.
    # Main purpose: keep AWS Live Query usable even if aws/athena/sample_queries.sql is missing.
    # The full 35-query set should normally be loaded from sample_queries.sql.

    return {
        "01 Validation & Table Health": {
            "Query 01: Validate main Athena table row count": """
SELECT COUNT(*) AS row_count
FROM prediction_enhanced_recommendations;
""",
        },
        "02 Traffic & Congestion Analytics": {
            "Query 06: Average speed, fuzzy risk, and predicted speed by sampling point": """
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed_next_10min
FROM prediction_enhanced_recommendations
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY avg_fuzzy_risk_score DESC;
""",
        },
    }


@st.cache_data                                                                  # Parsed query bank is cached because the SQL file rarely changes during one dashboard session.
def load_athena_query_categories(sql_path: Path) -> Dict[str, Dict[str, str]]:
    # SQL-file parser.
    # Main purpose: turn aws/athena/sample_queries.sql into a categorized Streamlit query menu.
    # Category headings use comments such as -- 01 Validation & Table Health.
    # Query headings use comments such as -- Query 01: Validate main Athena table row count.

    if not sql_path.exists():                                                   # Missing SQL file is handled with fallback queries.
        return fallback_query_bank()

    lines = sql_path.read_text(encoding="utf-8").splitlines()                  # SQL file is read line by line.
    categories: Dict[str, Dict[str, str]] = {}                                  # Output category dictionary is initialized.
    current_category = "Uncategorized"                                         # Default category is used until a heading is found.
    current_query_name: Optional[str] = None                                    # Current query name placeholder.
    current_sql_lines: list[str] = []                                           # Current query SQL body accumulator.

    def save_current_query() -> None:                                           # Helper saves the active query into the output dictionary.
        nonlocal current_query_name, current_sql_lines, current_category         # Outer state variables are referenced.
        if current_query_name and current_sql_lines:                            # Query is saved only when both name and SQL body exist.
            sql_text = "\n".join(current_sql_lines).strip()                    # SQL body is joined and trimmed.
            if sql_text:                                                        # Empty SQL blocks are ignored.
                categories.setdefault(current_category, {})[current_query_name] = sql_text    # Query is stored under its category.
        current_query_name = None                                               # Active query name is reset.
        current_sql_lines = []                                                  # Active SQL body is reset.

    for raw_line in lines:                                                       # SQL file parsing loop starts.
        line = raw_line.rstrip()                                                # Right-side whitespace is removed.
        stripped = line.strip()                                                 # Fully stripped text supports heading detection.

        if stripped.startswith("-- Query "):                                   # Query heading detection.
            save_current_query()                                                # Previous query is saved before starting a new query.
            current_query_name = stripped.replace("-- ", "", 1).strip()       # Query name keeps the query number and title.
            current_sql_lines = []                                              # New SQL body accumulator is initialized.
            continue                                                            # Parser moves to next line.

        if stripped.startswith("-- ") and not stripped.startswith("-- =") and "Query" not in stripped:    # Category heading detection.
            heading = stripped.replace("-- ", "", 1).strip()                 # Category text is extracted from SQL comment.
            if heading[:2].isdigit():                                           # Numbered headings such as 01, 02, 03 are treated as categories.
                save_current_query()                                            # Previous query is saved before changing category.
                current_category = heading                                      # Current category is updated.
                categories.setdefault(current_category, {})                      # Category entry is created if missing.
            continue                                                            # Parser moves to next line.

        if stripped.startswith("--") or stripped == "":                        # Separators and blank lines are skipped outside active SQL blocks.
            if current_query_name and stripped == "":                          # Blank lines inside a query are preserved lightly.
                current_sql_lines.append(line)
            continue                                                            # Parser moves to next line.

        if current_query_name:                                                   # SQL lines are recorded only inside a query block.
            current_sql_lines.append(line)                                      # SQL line is added to the active query body.

    save_current_query()                                                        # Last query is saved after parsing finishes.

    return categories if categories else fallback_query_bank()                   # Parsed categories are returned, or fallback is used if parsing failed.


# -----------------------------------------------------------------------------
# Filter and dashboard visual sections
# -----------------------------------------------------------------------------

def apply_sidebar_filters(df: pd.DataFrame) -> pd.DataFrame:
    # Sidebar filter function.
    # Main purpose: filter dashboard records by sampling point, Longdo source, date range, and priority.
    # Filters use English display labels so the dashboard remains presentation-friendly.

    if df.empty:                                                                # Empty dataframe is returned directly.
        return df

    st.sidebar.header("Dashboard Filters")                                      # Sidebar header is displayed.

    point_column = "point_display" if "point_display" in df.columns else "point_id"    # English point labels are preferred.
    available_points = sorted(df[point_column].dropna().unique())               # Available sampling points are listed.
    selected_points = st.sidebar.multiselect(                                   # Sampling point multi-select is created.
        "Sampling Point",                                                       # Filter label.
        available_points,                                                       # Filter choices.
        default=available_points,                                               # All points selected by default.
    )

    available_sources = sorted(df["longdo_source"].dropna().unique()) if "longdo_source" in df.columns else []    # Longdo source values are listed.
    selected_sources = st.sidebar.multiselect(                                  # Longdo source multi-select is created.
        "Longdo Source",                                                        # Filter label.
        available_sources,                                                      # Source choices.
        default=available_sources,                                              # All sources selected by default.
    )

    min_date = df["date"].min()                                                  # Earliest date is detected.
    max_date = df["date"].max()                                                  # Latest date is detected.
    selected_date_range = st.sidebar.date_input(                                # Date range filter is created.
        "Date Range",                                                           # Filter label.
        value=(min_date, max_date),                                             # Full date range selected by default.
        min_value=min_date,                                                     # Lower bound.
        max_value=max_date,                                                     # Upper bound.
    )

    min_priority = int(df["prediction_enhanced_priority"].min())                 # Minimum priority is detected.
    max_priority = int(df["prediction_enhanced_priority"].max())                 # Maximum priority is detected.
    selected_priority = st.sidebar.slider(                                      # Priority threshold slider is created.
        "Minimum Recommendation Priority",                                      # Slider label.
        min_value=min_priority,                                                 # Slider minimum.
        max_value=max_priority,                                                 # Slider maximum.
        value=min_priority,                                                     # Default value.
    )

    filtered_df = df.copy()                                                     # Defensive copy is created before filtering.

    if selected_points:                                                         # Sampling point filter is applied when values are selected.
        filtered_df = filtered_df[filtered_df[point_column].isin(selected_points)]    # Selected points are retained.

    if selected_sources and "longdo_source" in filtered_df.columns:             # Source filter is applied when available.
        filtered_df = filtered_df[filtered_df["longdo_source"].isin(selected_sources)]    # Selected source types are retained.

    if isinstance(selected_date_range, tuple) and len(selected_date_range) == 2: # Date range input is validated.
        start_date, end_date = selected_date_range                              # Start and end dates are unpacked.
        filtered_df = filtered_df[(filtered_df["date"] >= start_date) & (filtered_df["date"] <= end_date)]    # Date filter is applied.

    filtered_df = filtered_df[filtered_df["prediction_enhanced_priority"] >= selected_priority]    # Priority threshold is applied.

    return filtered_df                                                          # Filtered dataframe is returned.


def show_kpi_cards(df: pd.DataFrame) -> None:
    # KPI card renderer.
    # Main purpose: summarize the current filtered dataset using six quick indicators.
    # These indicators are useful for the first dashboard screenshot in the report.

    total_records = len(df)                                                     # Total record count is calculated.
    total_points = df["point_id"].nunique()                                     # Number of unique sampling points is calculated.
    avg_speed = df["analysis_speed_kmh"].mean()                                 # Average cleaned speed is calculated.
    avg_risk = df["fuzzy_risk_score"].mean()                                    # Average fuzzy risk is calculated.
    high_priority = (df["prediction_enhanced_priority"] >= 4).sum()             # High-priority records are counted.
    upgrades = df["prediction_triggered_upgrade_bool"].sum() if "prediction_triggered_upgrade_bool" in df.columns else 0    # ML upgrades are counted.

    col1, col2, col3, col4, col5, col6 = st.columns(6)                           # Six KPI columns are created.
    col1.metric("Records", f"{total_records:,}")                               # Total records KPI.
    col2.metric("Sampling Points", f"{total_points}")                          # Sampling point KPI.
    col3.metric("Avg Speed", f"{avg_speed:.2f} km/h")                           # Average speed KPI.
    col4.metric("Avg Risk", f"{avg_risk:.2f}")                                 # Average risk KPI.
    col5.metric("High Priority", f"{high_priority:,}")                         # High-priority KPI.
    col6.metric("ML Upgrades", f"{int(upgrades):,}")                           # ML upgrade KPI.


def show_overview_tab(df: pd.DataFrame, summary_df: pd.DataFrame) -> None:
    # Overview tab renderer.
    # Main purpose: introduce the system and display the first layer of traffic-risk evidence.
    # This page is suitable for report and presentation screenshots.

    st.subheader("System Overview")                                             # Section title is displayed.
    st.write(                                                                   # System overview text is displayed.
        "This dashboard presents a smart intersection decision-support prototype for the "
        "Asok–Din Daeng / Makkasan railway crossing area. It combines AWS data collection, "
        "traffic analytics, fuzzy risk scoring, machine learning prediction, and rule-based recommendation logic."
    )
    show_kpi_cards(df)                                                          # KPI cards are displayed.
    st.divider()                                                                # Divider separates KPI cards from charts.

    col1, col2 = st.columns(2)                                                   # Two-column chart layout is created.

    with col1:                                                                  # Left overview chart starts.
        point_summary = (                                                       # Point summary aggregation starts.
            df.groupby(["point_display", "road"], dropna=False)                # Records are grouped by readable point and English road.
            .agg(
                sample_count=("point_id", "count"),                           # Records per point are counted.
                avg_speed_kmh=("analysis_speed_kmh", "mean"),                 # Average speed is calculated.
                avg_fuzzy_risk_score=("fuzzy_risk_score", "mean"),            # Average fuzzy risk is calculated.
                avg_predicted_speed=("predicted_speed_next_10min", "mean"),   # Average predicted speed is calculated.
            )
            .reset_index()                                                      # Grouped result is converted into a normal dataframe.
        )
        fig = px.bar(                                                           # Average risk bar chart is created.
            point_summary,
            x="point_display",
            y="avg_fuzzy_risk_score",
            hover_data=["road", "sample_count", "avg_speed_kmh", "avg_predicted_speed"],
            title="Average Fuzzy Risk Score by Sampling Point",
        )
        st.plotly_chart(fig, use_container_width=True)                          # Chart is displayed.

    with col2:                                                                  # Right overview chart starts.
        state_counts = df["prediction_enhanced_state"].value_counts().reset_index()    # Recommendation states are counted.
        state_counts.columns = ["state", "count"]                             # Columns are renamed.
        fig = px.bar(                                                           # State distribution chart is created.
            state_counts,
            x="count",
            y="state",
            orientation="h",
            title="Recommendation State Distribution",
        )
        st.plotly_chart(fig, use_container_width=True)                          # Chart is displayed.

    st.markdown("### Point-Level Summary Table")                                # Summary table title is displayed.
    if not summary_df.empty:                                                    # Summary table availability is checked.
        st.dataframe(summary_df, use_container_width=True)                      # Summary table is displayed.
    else:
        st.info("Point-level summary file is not available.")                  # Missing summary message is displayed.


def show_traffic_analytics_tab(df: pd.DataFrame) -> None:
    # Traffic analytics tab renderer.
    # Main purpose: show speed, congestion, and source-type patterns from the collected traffic data.
    # This tab explains the data-analysis part before fuzzy risk and ML prediction.

    st.subheader("Traffic Analytics")                                           # Tab title is displayed.

    hourly_speed = (                                                            # Hourly speed aggregation starts.
        df.groupby(["hour", "point_display"], dropna=False)                    # Records are grouped by hour and readable sampling point.
        .agg(avg_speed_kmh=("analysis_speed_kmh", "mean"))                    # Average cleaned speed is calculated.
        .reset_index()                                                          # Grouped result is converted into dataframe.
    )
    fig = px.line(                                                              # Hourly speed line chart is created.
        hourly_speed,
        x="hour",
        y="avg_speed_kmh",
        color="point_display",
        markers=True,
        title="Average Capped Traffic Speed by Hour",
    )
    st.plotly_chart(fig, use_container_width=True)                              # Chart is displayed.

    col1, col2 = st.columns(2)                                                   # Two-column layout is created.
    with col1:                                                                  # Predicted congestion chart starts.
        congestion_by_point = (                                                 # Congestion aggregation starts.
            df.groupby(["point_display", "road"], dropna=False)                # Records are grouped by point and road.
            .agg(avg_predicted_congestion=("predicted_congestion_index", "mean"))    # Average predicted congestion is calculated.
            .reset_index()
        )
        fig = px.bar(                                                           # Congestion bar chart is created.
            congestion_by_point,
            x="point_display",
            y="avg_predicted_congestion",
            hover_data=["road"],
            title="Average Predicted Congestion Index by Point",
        )
        st.plotly_chart(fig, use_container_width=True)                          # Chart is displayed.

    with col2:                                                                  # Source distribution chart starts.
        if "longdo_source" in df.columns:                                       # Source column availability is checked.
            source_counts = (                                                   # Source counts are calculated.
                df.groupby(["point_display", "longdo_source"], dropna=False)
                .size()
                .reset_index(name="record_count")
            )
            fig = px.bar(                                                       # Grouped source bar chart is created.
                source_counts,
                x="point_display",
                y="record_count",
                color="longdo_source",
                barmode="group",
                title="Longdo Source Type by Sampling Point",
            )
            st.plotly_chart(fig, use_container_width=True)                      # Chart is displayed.


def show_risk_recommendation_tab(df: pd.DataFrame, alerts_df: pd.DataFrame) -> None:
    # Risk and recommendation tab renderer.
    # Main purpose: show fuzzy risk distribution, priority levels, and concrete mixed-traffic actions.
    # This is the tab that most directly answers the project problem statement.

    st.subheader("Fuzzy Risk and Smart Intersection Recommendations")            # Tab title is displayed.
    col1, col2 = st.columns(2)                                                   # Two-column layout is created.

    with col1:                                                                  # Risk level chart starts.
        if "risk_level" in df.columns:                                          # Risk level availability is checked.
            risk_counts = df["risk_level"].value_counts().reset_index()         # Risk levels are counted.
            risk_counts.columns = ["risk_level", "count"]                     # Columns are renamed.
            fig = px.pie(                                                       # Risk pie chart is created.
                risk_counts,
                names="risk_level",
                values="count",
                title="Fuzzy Risk Level Distribution",
            )
            st.plotly_chart(fig, use_container_width=True)                      # Chart is displayed.

    with col2:                                                                  # Priority chart starts.
        priority_counts = df["prediction_enhanced_priority"].value_counts().sort_index().reset_index()    # Priority values are counted.
        priority_counts.columns = ["priority", "count"]                       # Columns are renamed.
        fig = px.bar(                                                           # Priority bar chart is created.
            priority_counts,
            x="priority",
            y="count",
            title="Prediction-Enhanced Priority Distribution",
        )
        st.plotly_chart(fig, use_container_width=True)                          # Chart is displayed.

    st.markdown("### High-Priority Alerts")                                     # Alert section title is displayed.
    if not alerts_df.empty:                                                     # Pre-exported alert table availability is checked.
        st.dataframe(alerts_df, use_container_width=True)                       # Alert table is displayed.
    else:
        alert_columns = [                                                       # Fallback alert columns are selected.
            "collected_at_bangkok",
            "point_display",
            "road",
            "analysis_speed_kmh",
            "predicted_speed_next_10min",
            "fuzzy_risk_score",
            "prediction_enhanced_state",
            "proactive_action_recommendation",
        ]
        available_columns = [c for c in alert_columns if c in df.columns]       # Only available columns are kept.
        st.dataframe(df[df["prediction_enhanced_priority"] >= 4][available_columns].head(50), use_container_width=True)    # Fallback table is displayed.

    st.markdown("### Action Recommendation Examples")                           # Action table title is displayed.
    action_columns = [                                                          # Recommendation columns are listed.
        "point_display",
        "prediction_enhanced_state",
        "signal_control_recommendation",
        "bus_priority_recommendation",
        "pedestrian_safety_recommendation",
        "motorcycle_safety_recommendation",
        "v2x_av_recommendation",
        "proactive_action_recommendation",
    ]
    available_action_columns = [c for c in action_columns if c in df.columns]   # Existing columns are kept.
    st.dataframe(df[available_action_columns].drop_duplicates().head(30), use_container_width=True)    # Example recommendations are displayed.


def show_ml_prediction_tab(df: pd.DataFrame, metrics_df: pd.DataFrame) -> None:
    # ML prediction tab renderer.
    # Main purpose: show model comparison, next-speed prediction, and ML-triggered recommendation upgrades.
    # value_name uses speed_value_kmh to avoid conflict with the existing speed_kmh column.

    st.subheader("Machine Learning Prediction Layer")                           # Tab title is displayed.

    if not metrics_df.empty:                                                    # Model metrics availability is checked.
        fig = px.bar(                                                           # RMSE comparison chart is created.
            metrics_df.sort_values("rmse_kmh"),
            x="model",
            y="rmse_kmh",
            hover_data=["mae_kmh", "r2_score"],
            title="Model Comparison by RMSE",
        )
        st.plotly_chart(fig, use_container_width=True)                          # Model comparison chart is displayed.
        st.dataframe(metrics_df, use_container_width=True)                      # Metrics table is displayed.
    else:
        st.info("Model comparison metrics file is not available.")             # Missing metrics message is displayed.

    st.markdown("### Current Speed vs Predicted Next 10-Minute Speed")          # Prediction trend title is displayed.
    main_point_df = df[df["point_id"] == "makkasan_crossing_reference"].copy() # Main crossing reference point is selected.
    main_point_df = main_point_df.sort_values("collected_at_bangkok")           # Records are sorted by timestamp.

    if not main_point_df.empty:                                                 # Trend chart is shown when main point data exists.
        trend_df = main_point_df.melt(                                          # Wide dataframe is reshaped to long format.
            id_vars=["collected_at_bangkok"],                                  # Timestamp is kept as identifier.
            value_vars=["analysis_speed_kmh", "predicted_speed_next_10min"],  # Current and predicted speed columns are selected.
            var_name="speed_type",                                             # Speed type labels current versus predicted values.
            value_name="speed_value_kmh",                                      # New value column avoids duplicate speed_kmh conflict.
        )
        fig = px.line(                                                          # Current-versus-predicted line chart is created.
            trend_df,
            x="collected_at_bangkok",
            y="speed_value_kmh",
            color="speed_type",
            title="Current vs Predicted Speed at Makkasan Crossing",
        )
        st.plotly_chart(fig, use_container_width=True)                          # Prediction trend chart is displayed.
    else:
        st.info("No Makkasan crossing records available after filters.")       # Missing main point message is displayed.

    st.markdown("### Prediction-Triggered Recommendation Upgrades")             # Upgrade chart title is displayed.
    if "prediction_triggered_upgrade_bool" in df.columns:                       # Upgrade column availability is checked.
        upgrade_counts = (                                                      # Upgrade counts are calculated by point.
            df.groupby("point_display")["prediction_triggered_upgrade_bool"]
            .sum()
            .reset_index(name="upgrade_count")
            .sort_values("upgrade_count", ascending=False)
        )
        fig = px.bar(                                                           # Upgrade bar chart is created.
            upgrade_counts,
            x="point_display",
            y="upgrade_count",
            title="Prediction-Triggered Recommendation Upgrades by Point",
        )
        st.plotly_chart(fig, use_container_width=True)                          # Upgrade chart is displayed.


# -----------------------------------------------------------------------------
# AWS live query helpers
# -----------------------------------------------------------------------------

def parse_athena_result(rows: list) -> pd.DataFrame:
    # Athena result parser.
    # Main purpose: convert raw Athena API result rows into a pandas dataframe.
    # Athena returns the first row as headers and all values as strings.

    if not rows:                                                                # Empty result is checked.
        return pd.DataFrame()

    columns = [cell.get("VarCharValue", "") for cell in rows[0].get("Data", [])]    # Header row is parsed.
    records = []                                                                # Output row list is initialized.

    for row in rows[1:]:                                                        # Data rows are parsed after the header.
        cells = row.get("Data", [])                                            # Row cells are selected.
        values = [cell.get("VarCharValue", None) for cell in cells]            # Cell values are extracted.
        while len(values) < len(columns):                                       # Missing trailing cells are padded.
            values.append(None)
        records.append(values[:len(columns)])                                   # Row is trimmed or padded to column length.

    return pd.DataFrame(records, columns=columns)                               # Parsed result dataframe is returned.


def run_athena_query(sql: str) -> pd.DataFrame:
    # Live Athena query runner.
    # Main purpose: execute SQL directly against Athena using local AWS credentials.
    # The dashboard waits for completion, then downloads the first result page into a dataframe.

    if boto3 is None:                                                           # Boto3 availability is checked.
        raise RuntimeError("boto3 is not installed. Run: pip install boto3")    # Clear installation instruction is shown.

    athena = boto3.client("athena", region_name=AWS_REGION)                    # Athena client is created.
    start_response = athena.start_query_execution(                              # Query execution is started.
        QueryString=sql,
        QueryExecutionContext={"Database": ATHENA_DATABASE},
        ResultConfiguration={"OutputLocation": ATHENA_OUTPUT_LOCATION},
    )
    query_execution_id = start_response["QueryExecutionId"]                    # Query execution ID is stored.

    final_state: Optional[str] = None                                           # Final state placeholder is initialized.
    failure_reason: Optional[str] = None                                        # Failure reason placeholder is initialized.

    for _ in range(90):                                                         # Query status is polled for up to 90 seconds.
        status_response = athena.get_query_execution(QueryExecutionId=query_execution_id)    # Status is requested.
        status = status_response["QueryExecution"]["Status"]                  # Status object is selected.
        state = status["State"]                                                # Query state is extracted.

        if state in ["SUCCEEDED", "FAILED", "CANCELLED"]:                    # Terminal states are checked.
            final_state = state                                                 # Final state is stored.
            failure_reason = status.get("StateChangeReason")                   # Failure reason is stored when available.
            break

        time.sleep(1)                                                           # One-second delay avoids excessive API calls.

    if final_state != "SUCCEEDED":                                             # Query success is validated.
        raise RuntimeError(f"Athena query did not succeed. State={final_state}. Reason={failure_reason}")

    result_response = athena.get_query_results(QueryExecutionId=query_execution_id, MaxResults=1000)    # Query results are downloaded.
    return parse_athena_result(result_response["ResultSet"]["Rows"])           # Raw rows are parsed into dataframe.


def check_s3_prefix(prefix: str) -> dict:
    # S3 prefix checker.
    # Main purpose: verify whether expected data-lake zones contain at least one object.
    # This supports a simple AWS evidence table inside the dashboard.

    if boto3 is None:                                                           # Boto3 availability is checked.
        raise RuntimeError("boto3 is not installed. Run: pip install boto3")

    s3 = boto3.client("s3", region_name=AWS_REGION)                            # S3 client is created.
    response = s3.list_objects_v2(Bucket=S3_BUCKET, Prefix=prefix, MaxKeys=1)    # One object is enough to prove prefix existence.
    return {"prefix": prefix, "exists": response.get("KeyCount", 0) > 0}      # Prefix status is returned.


def list_glue_tables() -> pd.DataFrame:
    # Glue Data Catalog lister.
    # Main purpose: show table names, S3 locations, file classification, and schema sizes from AWS Glue.
    # This provides clear evidence that the curated S3 data is cataloged for Athena.

    if boto3 is None:                                                           # Boto3 availability is checked.
        raise RuntimeError("boto3 is not installed. Run: pip install boto3")

    glue = boto3.client("glue", region_name=AWS_REGION)                        # Glue client is created.
    paginator = glue.get_paginator("get_tables")                               # Paginator handles more than one page of Glue tables.
    rows = []                                                                   # Output rows are initialized.

    for page in paginator.paginate(DatabaseName=ATHENA_DATABASE):               # Glue table pages are iterated.
        for table in page.get("TableList", []):                                # Tables are iterated.
            storage = table.get("StorageDescriptor", {})                       # Storage metadata is selected.
            rows.append({                                                       # Glue metadata row is created.
                "table_name": table.get("Name"),
                "location": storage.get("Location"),
                "classification": table.get("Parameters", {}).get("classification"),
                "column_count": len(storage.get("Columns", [])),
            })

    return pd.DataFrame(rows)                                                   # Glue table metadata dataframe is returned.


def show_aws_live_tab() -> None:
    # AWS live query tab renderer.
    # Main purpose: provide live Athena SQL, S3 prefix checks, and Glue table evidence.
    # Query selection is separated by category so the user does not face one long dropdown list.

    st.subheader("AWS Live Query and Data Lake Evidence")                       # Tab title is displayed.
    st.write(                                                                   # AWS live tab explanation is displayed.
        "This tab queries Amazon Athena, checks S3 prefixes, and lists Glue Data Catalog tables. "
        "Local AWS credentials must be configured before running live checks."
    )

    st.markdown("### AWS Configuration")                                        # Configuration section title is displayed.
    st.dataframe(pd.DataFrame([                                                 # Configuration table is displayed.
        {"item": "AWS Region", "value": AWS_REGION},
        {"item": "S3 Bucket", "value": S3_BUCKET},
        {"item": "Athena Database", "value": ATHENA_DATABASE},
        {"item": "Athena Result Location", "value": ATHENA_OUTPUT_LOCATION},
    ]), use_container_width=True)

    st.markdown("### Live Athena SQL Query")                                    # SQL query section title is displayed.
    query_categories = load_athena_query_categories(ATHENA_SQL_PATH)            # Categorized query bank is loaded from sample_queries.sql.

    query_category = st.selectbox(                                              # Query category selector is created.
        "Select query category",
        list(query_categories.keys()),
    )
    selected_query_bank = query_categories[query_category]                      # Queries from selected category are loaded.

    query_name = st.selectbox(                                                  # Query selector is created inside the selected category.
        "Select Athena query",
        list(selected_query_bank.keys()),
    )

    sql = st.text_area(                                                         # SQL editor textbox is created.
        "SQL",
        value=selected_query_bank[query_name].strip(),
        height=320,
    )

    if st.button("Run Live Athena Query"):                                      # Live query button is checked.
        try:                                                                    # Error handling starts.
            with st.spinner("Running Athena query..."):
                result_df = run_athena_query(sql)                               # Athena SQL is executed.
            result_df = add_display_columns(result_df)                          # Road and point display columns are applied when possible.
            st.success("Athena query completed.")                              # Success message is displayed.
            st.dataframe(result_df, use_container_width=True)                   # Result table is displayed.

            csv_bytes = result_df.to_csv(index=False).encode("utf-8-sig")       # Result is prepared as downloadable CSV.
            st.download_button(                                                 # Download button is displayed.
                label="Download query result as CSV",
                data=csv_bytes,
                file_name="athena_query_result.csv",
                mime="text/csv",
            )
        except Exception as error:                                              # AWS or SQL errors are caught.
            st.error(str(error))                                                # Error message is displayed.

    st.divider()                                                                # Divider separates live SQL from AWS infrastructure checks.

    st.markdown("### S3 Data Lake Prefix Check")                                # S3 prefix check section title is displayed.
    prefixes = ["raw/", "processed/", "curated/", "athena_curated/", "reports/", "models/", "athena-results/"]    # Expected S3 zones.
    if st.button("Check S3 Prefixes"):                                          # Prefix check button is checked.
        try:
            checks = [check_s3_prefix(prefix) for prefix in prefixes]           # Expected prefixes are checked.
            st.dataframe(pd.DataFrame(checks), use_container_width=True)        # Prefix result table is displayed.
        except Exception as error:
            st.error(str(error))                                                # Error message is displayed.

    st.markdown("### Glue Data Catalog Tables")                                 # Glue table section title is displayed.
    if st.button("List Glue Tables"):                                           # Glue table button is checked.
        try:
            st.dataframe(list_glue_tables(), use_container_width=True)           # Glue metadata table is displayed.
        except Exception as error:
            st.error(str(error))                                                # Error message is displayed.


# -----------------------------------------------------------------------------
# Main Streamlit application
# -----------------------------------------------------------------------------

def main() -> None:
    # Main Streamlit dashboard application.
    # Main purpose: combine stable local analytics with optional live AWS evidence.
    # This supports both classroom demo reliability and portfolio-level cloud proof.

    st.title("🚦 Smart Intersection Decision Support Dashboard")                # Main dashboard title is displayed.
    st.caption(                                                                 # Dashboard subtitle is displayed.
        "Asok–Din Daeng / Makkasan Railway Crossing Area | "
        "AWS + Fuzzy Logic + ML Prediction + Recommendation Engine"
    )

    main_df, summary_df, metrics_df, alerts_df = load_dashboard_data()           # Dashboard datasets are loaded.

    if main_df.empty:                                                           # Main data availability is checked.
        st.error(                                                               # Missing dataset error is displayed.
            "Main dataset is missing. Run the pipeline until "
            "data/curated/prediction_enhanced_recommendations.csv is created."
        )
        return                                                                  # Dashboard stops when main data is missing.

    filtered_df = apply_sidebar_filters(main_df)                                # Sidebar filters are applied.

    if filtered_df.empty:                                                       # Empty filtered dataset is checked.
        st.warning("No data available after applying filters.")                # Warning is displayed.
        return                                                                  # Dashboard stops when filters remove all records.

    tab_overview, tab_traffic, tab_risk, tab_ml, tab_aws = st.tabs([             # Dashboard tabs are created.
        "Overview",
        "Traffic Analytics",
        "Risk & Recommendations",
        "ML Prediction",
        "AWS Live Query",
    ])

    with tab_overview:                                                          # Overview tab content starts.
        show_overview_tab(filtered_df, summary_df)

    with tab_traffic:                                                           # Traffic tab content starts.
        show_traffic_analytics_tab(filtered_df)

    with tab_risk:                                                              # Risk tab content starts.
        show_risk_recommendation_tab(filtered_df, alerts_df)

    with tab_ml:                                                                # ML tab content starts.
        show_ml_prediction_tab(filtered_df, metrics_df)

    with tab_aws:                                                               # AWS tab content starts.
        show_aws_live_tab()


if __name__ == "__main__":                                                     # Direct Streamlit execution guard.
    main()                                                                      # Main dashboard function is executed.
