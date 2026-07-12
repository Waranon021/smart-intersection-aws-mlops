"""No-pandas reporting pipeline for SUMO baseline and fuzzy-control results.

Presentation role
-----------------
This file reads both raw CSV outputs with the Python standard library, combines row-level evidence,
calculates movement-group summaries, produces baseline-versus-fuzzy percentage changes, and
creates a network-level comparison excluding the unsignalized slip road. The implementation avoids
pip-installed pandas because Windows application-control policy blocked the project virtual
environment's pip executable during setup.
"""

from __future__ import annotations  # Keeps current type-annotation syntax available across supported Python versions.

import csv  # Reads and writes report-ready files with the Python standard library.
from collections import defaultdict  # Groups rows by scenario and approach without pandas.
from statistics import mean  # Calculates arithmetic means for queue, waiting, speed, and congestion metrics.

from src.simulation.asok_makkasan_config import (
    BASELINE_OUTPUT,
    CURATED_COMPARISON_OUTPUT,
    CURATED_OVERALL_OUTPUT,
    CURATED_ROW_OUTPUT,
    CURATED_SUMMARY_OUTPUT,
    FUZZY_OUTPUT,
    REPORT_COMPARISON_OUTPUT,
    REPORT_OVERALL_OUTPUT,
    REPORT_SUMMARY_OUTPUT,
)


def to_float(value, default: float = 0.0) -> float:
    # Safe numeric conversion.
    # Main purpose: keep CSV aggregation stable when a value is blank or unavailable.
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def to_bool(value) -> bool:
    # Safe Boolean conversion.
    # Main purpose: normalize Python and CSV Boolean representations.
    return str(value).strip().lower() in {"1", "true", "yes"}


def read_csv(path):
    # Built-in CSV reader.
    # Main purpose: avoid pandas while preserving every raw simulation field.
    if not path.exists():
        return [], []
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        return list(reader), list(reader.fieldnames or [])


def write_csv(path, fieldnames, rows):
    # Stable CSV writer.
    # Main purpose: export curated and report tables in a reproducible column order.
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def percent_change(baseline: float, fuzzy: float):
    # Percentage-change helper.
    # Main purpose: express improvement or deterioration from baseline to fuzzy control.
    if baseline == 0:
        return ""
    return round(((fuzzy - baseline) / baseline) * 100.0, 3)


def combine_rows():
    # Row-level combination pipeline.
    # Main purpose: merge equal-duration baseline and fuzzy outputs for later dashboard or Athena integration.
    baseline_rows, baseline_fields = read_csv(BASELINE_OUTPUT)  # Fixed-time rows form the experimental control condition.
    fuzzy_rows, fuzzy_fields = read_csv(FUZZY_OUTPUT)  # Adaptive rows form the treatment condition under identical demand.
    if not baseline_rows or not fuzzy_rows:
        raise FileNotFoundError("Baseline or fuzzy CSV is missing. Run both simulations before preparing curated output.")

    combined_fields: list[str] = []
    for field in baseline_fields + fuzzy_fields:
        if field not in combined_fields:
            combined_fields.append(field)

    for row in baseline_rows:
        row.setdefault("fuzzy_signal_priority_score", "")
        row.setdefault("priority_level", "not_applicable")
        row.setdefault("selected_for_tls", "")
        row.setdefault("fairness_wait_sec", "")

    combined_rows = baseline_rows + fuzzy_rows  # Concatenation preserves every second from both scenarios.
    for row in combined_rows:
        row["intersection_id"] = "asok_makkasan_final"
        row["geometry_scope"] = "simplified_straight_roads_bidirectional_two_lane_side_roads_real_rail_crossings_and_one_lane_left_slip"

    for field in ["intersection_id", "geometry_scope"]:
        if field not in combined_fields:
            combined_fields.append(field)

    return combined_rows, combined_fields


def summarize_group(rows: list[dict]) -> dict:
    # Approach-level aggregation.
    # Main purpose: calculate queue, waiting, speed, congestion, railway, bus, and controller-action metrics.
    action_counts: dict[str, int] = defaultdict(int)
    for row in rows:
        action_counts[row.get("signal_action", "")] += 1

    return {
        "scenario_type": rows[0].get("scenario_type", ""),
        "approach_id": rows[0].get("approach_id", ""),
        "tls_id": rows[0].get("tls_id", ""),
        "controlled_edge_ids": rows[0].get("controlled_edge_ids", ""),  # Actual incoming SUMO edges represented by the movement group.
        "controlled_approach": rows[0].get("controlled_approach", ""),
        "lane_count": rows[0].get("lane_count", ""),
        "sample_count": len(rows),
        "avg_vehicle_count": round(mean(to_float(row.get("vehicle_count")) for row in rows), 3),
        "avg_halting_vehicle_count": round(mean(to_float(row.get("halting_vehicle_count")) for row in rows), 3),
        "avg_queue_length": round(mean(to_float(row.get("queue_length")) for row in rows), 3),
        "max_queue_length": round(max(to_float(row.get("queue_length")) for row in rows), 3),
        "avg_queue_pressure": round(mean(to_float(row.get("queue_pressure")) for row in rows), 3),
        "max_queue_pressure": round(max(to_float(row.get("queue_pressure")) for row in rows), 3),
        "avg_waiting_time_sec": round(mean(to_float(row.get("waiting_time_sec")) for row in rows), 3),
        "max_waiting_time_sec": round(max(to_float(row.get("waiting_time_sec")) for row in rows), 3),
        "avg_speed_kmh": round(mean(to_float(row.get("mean_speed_kmh")) for row in rows), 3),
        "avg_congestion_level": round(mean(to_float(row.get("congestion_level")) for row in rows), 3),
        "bus_priority_observation_count": sum(to_float(row.get("bus_priority")) >= 1 for row in rows),
        "railway_block_step_count": sum(to_bool(row.get("approach_railway_block_active")) for row in rows),
        "train_observation_count": sum(to_float(row.get("train_count_near_crossing")) > 0 for row in rows),
        "avg_fuzzy_priority_score": round(mean(to_float(row.get("fuzzy_signal_priority_score")) for row in rows), 3),
        "max_fuzzy_priority_score": round(max(to_float(row.get("fuzzy_signal_priority_score")) for row in rows), 3),
        "extend_green_count": action_counts.get("extend_green", 0),
        "fairness_priority_count": action_counts.get("fairness_priority_green", 0),
        "bus_priority_green_count": action_counts.get("bus_priority_green", 0),
        "railway_safety_hold_count": action_counts.get("railway_safety_hold", 0),
        "pedestrian_service_count": action_counts.get("pedestrian_service", 0),
        "adaptive_monitoring_count": action_counts.get("adaptive_monitoring", 0),
        "normal_cycle_count": action_counts.get("normal_cycle", 0),
        "fixed_time_count": action_counts.get("fixed_time_program", 0),
        "uncontrolled_slip_count": action_counts.get("uncontrolled_left_turn_slip", 0) + action_counts.get("monitored_uncontrolled_slip", 0),
    }


def build_summary(rows: list[dict]) -> list[dict]:
    # Summary grouping pipeline.
    # Main purpose: produce one report-ready row per scenario and approach, including the monitored slip lane.
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)  # Key format is (scenario type, approach ID).
    for row in rows:
        grouped[(row.get("scenario_type", ""), row.get("approach_id", ""))].append(row)
    return [summarize_group(group_rows) for _, group_rows in sorted(grouped.items())]


def build_comparison(summary_rows: list[dict]) -> list[dict]:
    # Baseline-versus-fuzzy comparison pipeline.
    # Main purpose: quantify changes for each approach under the same one-hour simulation window.
    indexed = {(row["scenario_type"], row["approach_id"]): row for row in summary_rows}  # Direct lookup pairs each baseline row with its fuzzy counterpart.
    approach_ids = sorted({row["approach_id"] for row in summary_rows})
    comparison_rows: list[dict] = []

    for approach_id in approach_ids:
        baseline = indexed.get(("baseline_fixed_time", approach_id))
        fuzzy = indexed.get(("fuzzy_control", approach_id))
        if not baseline or not fuzzy:
            continue

        baseline_wait = to_float(baseline["avg_waiting_time_sec"])
        fuzzy_wait = to_float(fuzzy["avg_waiting_time_sec"])
        baseline_queue = to_float(baseline["avg_queue_pressure"])
        fuzzy_queue = to_float(fuzzy["avg_queue_pressure"])
        baseline_speed = to_float(baseline["avg_speed_kmh"])
        fuzzy_speed = to_float(fuzzy["avg_speed_kmh"])
        baseline_congestion = to_float(baseline["avg_congestion_level"])
        fuzzy_congestion = to_float(fuzzy["avg_congestion_level"])

        comparison_rows.append(
            {
                "approach_id": approach_id,
                "tls_id": baseline["tls_id"],
                "controlled_edge_ids": baseline.get("controlled_edge_ids", ""),  # Preserves bidirectional group traceability in the comparison table.
                "controlled_approach": baseline["controlled_approach"],
                "lane_count": baseline["lane_count"],
                "baseline_avg_waiting_time_sec": baseline_wait,
                "fuzzy_avg_waiting_time_sec": fuzzy_wait,
                "waiting_time_change_pct": percent_change(baseline_wait, fuzzy_wait),
                "baseline_avg_queue_pressure": baseline_queue,
                "fuzzy_avg_queue_pressure": fuzzy_queue,
                "queue_pressure_change_pct": percent_change(baseline_queue, fuzzy_queue),
                "baseline_avg_speed_kmh": baseline_speed,
                "fuzzy_avg_speed_kmh": fuzzy_speed,
                "speed_change_pct": percent_change(baseline_speed, fuzzy_speed),
                "baseline_avg_congestion_level": baseline_congestion,
                "fuzzy_avg_congestion_level": fuzzy_congestion,
                "congestion_change_pct": percent_change(baseline_congestion, fuzzy_congestion),
                "fuzzy_extend_green_count": fuzzy["extend_green_count"],
                "fuzzy_fairness_priority_count": fuzzy["fairness_priority_count"],
                "fuzzy_bus_priority_green_count": fuzzy["bus_priority_green_count"],
                "fuzzy_railway_safety_hold_count": fuzzy["railway_safety_hold_count"],
                "interpretation_scope": "controller_performance" if to_bool(baseline["controlled_approach"]) else "monitored_uncontrolled_slip",
            }
        )

    return comparison_rows


def _overall_for_scenario(rows: list[dict], scenario_type: str) -> dict:
    # Network-level controlled-approach aggregation.
    # Main purpose: summarize controller performance without mixing in the unsignalized slip lane.
    selected = [row for row in rows if row.get("scenario_type") == scenario_type and to_bool(row.get("controlled_approach"))]
    return {
        "scenario_type": scenario_type,
        "controlled_sample_count": len(selected),
        "avg_waiting_time_sec": round(mean(to_float(row.get("waiting_time_sec")) for row in selected), 3),
        "avg_queue_pressure": round(mean(to_float(row.get("queue_pressure")) for row in selected), 3),
        "avg_speed_kmh": round(mean(to_float(row.get("mean_speed_kmh")) for row in selected), 3),
        "avg_congestion_level": round(mean(to_float(row.get("congestion_level")) for row in selected), 3),
        "upper_spillback_step_count": len({int(row.get("step", 0)) for row in selected if to_bool(row.get("upper_spillback_active"))}),  # Unique seconds avoid multiplying one physical event by nine approach rows.
        "lower_spillback_step_count": len({int(row.get("step", 0)) for row in selected if to_bool(row.get("lower_spillback_active"))}),  # Lower-corridor blocked-storage duration supports report discussion.
        "upper_clearance_request_step_count": len({int(row.get("step", 0)) for row in selected if to_bool(row.get("upper_clearance_requested"))}),  # Coordinated downstream clearance evidence for the upper crossing.
        "lower_clearance_request_step_count": len({int(row.get("step", 0)) for row in selected if to_bool(row.get("lower_clearance_requested"))}),  # Coordinated downstream clearance evidence for the lower crossing.
    }


def build_overall(rows: list[dict]) -> list[dict]:
    # Network-level comparison pipeline.
    # Main purpose: provide a concise overall table while retaining approach-level evidence for validation.
    baseline = _overall_for_scenario(rows, "baseline_fixed_time")
    fuzzy = _overall_for_scenario(rows, "fuzzy_control")
    return [
        baseline,
        fuzzy,
        {
            "scenario_type": "fuzzy_minus_baseline_percent",
            "controlled_sample_count": "",
            "avg_waiting_time_sec": percent_change(to_float(baseline["avg_waiting_time_sec"]), to_float(fuzzy["avg_waiting_time_sec"])),
            "avg_queue_pressure": percent_change(to_float(baseline["avg_queue_pressure"]), to_float(fuzzy["avg_queue_pressure"])),
            "avg_speed_kmh": percent_change(to_float(baseline["avg_speed_kmh"]), to_float(fuzzy["avg_speed_kmh"])),
            "avg_congestion_level": percent_change(to_float(baseline["avg_congestion_level"]), to_float(fuzzy["avg_congestion_level"])),
            "upper_spillback_step_count": "",  # Event counts are reported directly rather than converted into misleading percentages.
            "lower_spillback_step_count": "",
            "upper_clearance_request_step_count": "",
            "lower_clearance_request_step_count": "",
        },
    ]


def main() -> None:
    # Final no-pandas reporting pipeline.
    # Main purpose: create all important CSV files required for quality checks, dashboard work, and report writing.
    combined_rows, combined_fields = combine_rows()
    summary_rows = build_summary(combined_rows)
    comparison_rows = build_comparison(summary_rows)
    overall_rows = build_overall(combined_rows)

    summary_fields = list(summary_rows[0].keys()) if summary_rows else []
    comparison_fields = list(comparison_rows[0].keys()) if comparison_rows else []
    overall_fields = list(overall_rows[0].keys()) if overall_rows else []

    write_csv(CURATED_ROW_OUTPUT, combined_fields, combined_rows)
    write_csv(CURATED_SUMMARY_OUTPUT, summary_fields, summary_rows)
    write_csv(REPORT_SUMMARY_OUTPUT, summary_fields, summary_rows)
    write_csv(CURATED_COMPARISON_OUTPUT, comparison_fields, comparison_rows)
    write_csv(REPORT_COMPARISON_OUTPUT, comparison_fields, comparison_rows)
    write_csv(CURATED_OVERALL_OUTPUT, overall_fields, overall_rows)
    write_csv(REPORT_OVERALL_OUTPUT, overall_fields, overall_rows)

    print(f"Combined row-level output created: {CURATED_ROW_OUTPUT}")
    print(f"Approach summary output created: {CURATED_SUMMARY_OUTPUT}")
    print(f"Approach comparison output created: {CURATED_COMPARISON_OUTPUT}")
    print(f"Overall comparison output created: {CURATED_OVERALL_OUTPUT}")


if __name__ == "__main__":
    main()
