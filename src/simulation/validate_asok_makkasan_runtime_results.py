"""Validate final fuzzy-control safety and short-road coordination evidence.

Presentation role
-----------------
Source checks prove that XML references and configuration constants exist, while this module proves
that the online TraCI controller actually obeyed them during the full 3,600-second experiment.
The validator reads the generated fuzzy CSV and rejects a run before report tables are created when
protected transitions, maximum-green enforcement, railway priority, or short-road spillback logic
behaves inconsistently.

Validated evidence
------------------
* one complete approach row exists for every simulation second;
* each road traffic light reports one internally consistent state per second;
* yellow lasts four seconds and normal all-red clearance lasts two seconds;
* incompatible green groups never change directly;
* maximum green is enforced unless a documented clearance exception is active;
* entry traffic is never released across a railway when the downstream short zone is blocked;
* coordinated entry release requires the downstream exit signal to be green first;
* both upper and lower short-road corridors exercise coordinated clearance during the experiment.
"""

from __future__ import annotations  # Keeps modern type annotations compatible across supported Python versions.

import csv  # Reads final runtime evidence without adding a pandas dependency.
from collections import Counter, defaultdict  # Counts events and groups rows by step and traffic light.

from src.simulation.asok_makkasan_config import (
    ALL_RED_TRANSITION_SEC,
    APPROACHES,
    CORRIDOR_CSV_FIELDS,
    FUZZY_OUTPUT,
    MAX_CONSECUTIVE_GREEN_SEC,
    RAIL_CORRIDORS,
    ROAD_TLS_IDS,
    SHORT_ZONE_CSV_FIELDS,
    SIMULATION_MAX_STEPS,
    YELLOW_TRANSITION_SEC,
)


# Required columns prove that transition, max-green, detector, and corridor-coordination branches
# ran online. Missing evidence stops the pipeline rather than allowing an unverifiable result.
REQUIRED_COLUMNS = {
    "step",
    "approach_id",
    "tls_id",
    "controlled_approach",
    "tls_transition_stage",
    "tls_current_group",
    "tls_transition_target",
    "green_elapsed_sec",
    "traffic_light_update",
    "max_green_limit_sec",
    "max_green_cap_active",
    "max_green_override_reason",
    "competing_demand_count",
    "upper_railway_block_active",
    "lower_railway_block_active",
    "short_road_control_action",
    *SHORT_ZONE_CSV_FIELDS,
    *CORRIDOR_CSV_FIELDS,
}

# These values describe one physical traffic-light state and therefore must be identical across all
# approach rows that share the same TLS at the same second.
TLS_TRACE_COLUMNS = (
    "tls_transition_stage",
    "tls_current_group",
    "tls_transition_target",
    "green_elapsed_sec",
    "traffic_light_update",
    "max_green_limit_sec",
    "max_green_cap_active",
    "max_green_override_reason",
    "competing_demand_count",
    "short_road_control_action",
)

# Short-zone and corridor fields describe the whole network snapshot, so every approach row at one
# second must repeat the same values. This repeated schema supports independent CSV filtering.
GLOBAL_STEP_COLUMNS = tuple(SHORT_ZONE_CSV_FIELDS + CORRIDOR_CSV_FIELDS)

# Green beyond the normal cap is allowed only when wasting the current green would reduce safety or
# create unnecessary signal changes. Every exception is validated against runtime conditions below.
ALLOWED_MAX_GREEN_OVERRIDES = {
    "no_competing_demand",
    "railway_downstream_clearance",
    "short_zone_clearance",
    "short_zone_preclear_wait",
}


def as_bool(value: object) -> bool:
    """Interpret CSV Boolean spellings without depending on automatic type inference."""

    return str(value).strip().lower() in {"1", "true", "yes"}  # Normalizes values written by csv.DictWriter.


def as_int(value: object) -> int:
    """Convert integer-like CSV values such as ``24`` or ``24.0`` safely."""

    text = str(value).strip()  # Empty optional fields represent zero in runtime evidence.
    return int(float(text)) if text else 0  # Float conversion accepts CSV values formatted with a decimal point.


def consecutive_runs(rows: list[dict], field: str) -> list[tuple[str, int, int]]:
    """Return continuous value runs as ``(value, start_step, end_step)`` tuples."""

    if not rows:
        return []  # An empty trace contains no intervals to validate.

    runs: list[tuple[str, int, int]] = []  # Each tuple stores one uninterrupted stage interval.
    value = str(rows[0][field])
    start_step = as_int(rows[0]["step"])
    previous_step = start_step

    for row in rows[1:]:
        step = as_int(row["step"])
        next_value = str(row[field])
        if next_value != value or step != previous_step + 1:
            runs.append((value, start_step, previous_step))
            value = next_value
            start_step = step
        previous_step = step

    runs.append((value, start_step, previous_step))
    return runs


def _corridor_for_exit_tls(tls_id: str) -> tuple[str, dict] | None:
    """Return the corridor configuration whose downstream exit signal matches ``tls_id``."""

    for corridor_name, corridor_config in RAIL_CORRIDORS.items():
        if corridor_config["exit_tls"] == tls_id:
            return corridor_name, corridor_config
    return None


def _corridor_for_entry_tls(tls_id: str) -> tuple[str, dict] | None:
    """Return the corridor configuration whose upstream entry signal matches ``tls_id``."""

    for corridor_name, corridor_config in RAIL_CORRIDORS.items():
        if corridor_config["entry_tls"] == tls_id:
            return corridor_name, corridor_config
    return None


def _validate_max_green_override(row: dict, tls_id: str, override_reason: str, competing_count: int) -> None:
    """Validate one documented reason for extending green beyond the normal maximum."""

    step = as_int(row["step"])
    if override_reason not in ALLOWED_MAX_GREEN_OVERRIDES:
        raise ValueError(
            f"{tls_id} uses unsupported max-green override {override_reason!r} at step {step}."
        )

    if override_reason == "no_competing_demand":
        if competing_count != 0:
            raise ValueError(
                f"{tls_id} claims no_competing_demand at step {step}, "
                f"but competing_demand_count={competing_count}."
            )
        return

    if override_reason == "short_zone_preclear_wait":
        corridor_match = _corridor_for_entry_tls(tls_id)
        if corridor_match is None:
            raise ValueError(
                f"{tls_id} claims short_zone_preclear_wait at step {step}, "
                "but it is not a railway-corridor entry signal."
            )
        corridor_name, corridor_config = corridor_match
        clearance_field = f"{corridor_name}_clearance_requested"
        release_field = f"{corridor_name}_entry_release_permitted"
        exit_blocked_field = f"{corridor_config['exit_zone']}_blocked"
        rail_field = corridor_config["rail_block_field"]
        if not as_bool(row[clearance_field]):
            raise ValueError(
                f"{tls_id} claims short_zone_preclear_wait at step {step} "
                f"without {clearance_field}=true."
            )
        if as_bool(row[release_field]):
            raise ValueError(
                f"{tls_id} claims short_zone_preclear_wait at step {step}, "
                f"but {release_field}=true already permits entry."
            )
        if as_bool(row[exit_blocked_field]) or as_bool(row[rail_field]):
            raise ValueError(
                f"{tls_id} claims short_zone_preclear_wait at step {step} during a hard block; "
                "spillback or railway safety should be the controlling reason."
            )
        return

    corridor_match = _corridor_for_exit_tls(tls_id)
    if corridor_match is None:
        raise ValueError(
            f"{tls_id} claims {override_reason} at step {step}, but it is not a railway-corridor exit signal."
        )
    corridor_name, corridor_config = corridor_match

    if override_reason == "railway_downstream_clearance":
        rail_field = corridor_config["rail_block_field"]
        if not as_bool(row[rail_field]):
            raise ValueError(
                f"{tls_id} claims railway_downstream_clearance at step {step} "
                f"without {rail_field}=true."
            )
        return

    if override_reason == "short_zone_clearance":
        clearance_field = f"{corridor_name}_clearance_requested"
        if not as_bool(row[clearance_field]):
            raise ValueError(
                f"{tls_id} claims short_zone_clearance at step {step} "
                f"without {clearance_field}=true."
            )


def main() -> None:
    """Run structural, signal-state, railway, and short-road safety checks."""

    # Stage 1: require a completed fuzzy output before any runtime validation begins.
    if not FUZZY_OUTPUT.exists():
        raise FileNotFoundError(
            f"Missing fuzzy runtime output: {FUZZY_OUTPUT}. "
            "Run python -m src.simulation.run_asok_makkasan_fuzzy_control first."
        )

    # Stage 2: load the complete CSV and confirm that all final evidence columns exist.
    with FUZZY_OUTPUT.open("r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        fieldnames = set(reader.fieldnames or [])
        missing_columns = REQUIRED_COLUMNS - fieldnames
        if missing_columns:
            raise ValueError(
                "Fuzzy output is missing required runtime evidence columns: "
                f"{sorted(missing_columns)}"
            )
        rows = list(reader)

    # Stage 3: verify one row per configured approach for every simulation second.
    expected_row_count = SIMULATION_MAX_STEPS * len(APPROACHES)
    if len(rows) != expected_row_count:
        raise ValueError(
            f"Expected {expected_row_count} fuzzy rows "
            f"({SIMULATION_MAX_STEPS} steps x {len(APPROACHES)} approaches), found {len(rows)}."
        )

    rows_by_step: dict[int, list[dict]] = defaultdict(list)  # Supports global snapshot and corridor checks.
    rows_by_step_approach: dict[tuple[int, str], dict] = {}  # Locates entry/exit movement rows directly.
    for row in rows:
        step = as_int(row["step"])
        approach_id = row["approach_id"]
        rows_by_step[step].append(row)
        key = (step, approach_id)
        if key in rows_by_step_approach:
            raise ValueError(f"Duplicate approach row at step={step}, approach_id={approach_id}.")
        rows_by_step_approach[key] = row

    expected_steps = set(range(SIMULATION_MAX_STEPS))
    actual_steps = set(rows_by_step)
    if actual_steps != expected_steps:
        missing = sorted(expected_steps - actual_steps)[:10]
        extra = sorted(actual_steps - expected_steps)[:10]
        raise ValueError(f"Unexpected simulation-step coverage. Missing={missing}, extra={extra}")

    for step, step_rows in rows_by_step.items():
        if len(step_rows) != len(APPROACHES):
            raise ValueError(
                f"Step {step} contains {len(step_rows)} approach rows; expected {len(APPROACHES)}."
            )
        first_row = step_rows[0]
        for row in step_rows[1:]:
            inconsistent = [
                column
                for column in GLOBAL_STEP_COLUMNS
                if str(first_row.get(column, "")) != str(row.get(column, ""))
            ]
            if inconsistent:
                raise ValueError(
                    f"Global short-road evidence is contradictory at step {step}: {inconsistent}"
                )

    # Stage 4: collapse repeated approach rows into one authoritative TLS state per second.
    unique_tls_rows: dict[tuple[int, str], dict] = {}
    controlled_rows = 0
    for row in rows:
        if not as_bool(row["controlled_approach"]):
            continue
        controlled_rows += 1
        tls_id = row["tls_id"]
        if tls_id not in ROAD_TLS_IDS:
            raise ValueError(f"Controlled row references unexpected road traffic light: {tls_id}")
        key = (as_int(row["step"]), tls_id)
        existing = unique_tls_rows.get(key)
        if existing is None:
            unique_tls_rows[key] = row
            continue
        inconsistent = [
            column
            for column in TLS_TRACE_COLUMNS
            if str(existing.get(column, "")) != str(row.get(column, ""))
        ]
        if inconsistent:
            raise ValueError(
                f"Traffic light {tls_id} reports contradictory state at step {row['step']}: {inconsistent}"
            )

    traces_by_tls: dict[str, list[dict]] = defaultdict(list)
    for (_, tls_id), row in sorted(unique_tls_rows.items()):
        traces_by_tls[tls_id].append(row)

    # Stage 5: validate protected transition durations and maximum-green decisions.
    yellow_runs = 0
    all_red_runs = 0
    direct_green_switches = 0
    cap_transition_events = 0
    cap_override_seconds: Counter[str] = Counter()
    maximum_observed_normal_green = 0

    for tls_id in ROAD_TLS_IDS:
        trace = traces_by_tls[tls_id]
        if len(trace) != SIMULATION_MAX_STEPS:
            raise ValueError(
                f"Traffic light {tls_id} has {len(trace)} unique runtime seconds; "
                f"expected {SIMULATION_MAX_STEPS}."
            )

        stage_runs = consecutive_runs(trace, "tls_transition_stage")
        for run_index, (stage, start_step, end_step) in enumerate(stage_runs):
            duration = end_step - start_step + 1
            is_final_truncated_run = end_step == SIMULATION_MAX_STEPS - 1

            if stage == "yellow":
                yellow_runs += 1
                if not is_final_truncated_run and duration != YELLOW_TRANSITION_SEC:
                    raise ValueError(
                        f"{tls_id} yellow interval {start_step}-{end_step} lasted {duration}s; "
                        f"expected {YELLOW_TRANSITION_SEC}s."
                    )
                if run_index + 1 < len(stage_runs) and stage_runs[run_index + 1][0] != "all_red":
                    raise ValueError(
                        f"{tls_id} yellow interval at step {start_step} was not followed by all_red."
                    )

            if stage == "all_red":
                all_red_runs += 1
                if not is_final_truncated_run and duration != ALL_RED_TRANSITION_SEC:
                    raise ValueError(
                        f"{tls_id} all-red interval {start_step}-{end_step} lasted {duration}s; "
                        f"expected {ALL_RED_TRANSITION_SEC}s."
                    )

        previous_row: dict | None = None
        for row in trace:
            stage = row["tls_transition_stage"]
            current_group = row["tls_current_group"]
            elapsed = as_int(row["green_elapsed_sec"])
            competing_count = as_int(row["competing_demand_count"])
            override_reason = row["max_green_override_reason"].strip()
            cap_active = as_bool(row["max_green_cap_active"])

            if cap_active:
                cap_transition_events += 1
                if stage not in {"yellow", "all_red"}:
                    raise ValueError(
                        f"{tls_id} reports max_green_cap_active at step {row['step']} "
                        f"while stage={stage}; a protected transition should already be active."
                    )

            if stage == "green":
                if override_reason:
                    cap_override_seconds[override_reason] += 1
                if elapsed < MAX_CONSECUTIVE_GREEN_SEC:
                    maximum_observed_normal_green = max(maximum_observed_normal_green, elapsed)
                elif not override_reason:
                    raise ValueError(
                        f"{tls_id} remained green for {elapsed}s at step {row['step']} "
                        "without a documented max-green exception."
                    )
                else:
                    _validate_max_green_override(row, tls_id, override_reason, competing_count)

                if (
                    elapsed >= MAX_CONSECUTIVE_GREEN_SEC
                    and competing_count > 0
                    and override_reason not in {
                        "railway_downstream_clearance",
                        "short_zone_clearance",
                        "short_zone_preclear_wait",
                    }
                ):
                    raise ValueError(
                        f"{tls_id} exceeded normal max green at step {row['step']} "
                        f"while {competing_count} competing movement(s) had demand."
                    )

            if previous_row is not None:
                previous_stage = previous_row["tls_transition_stage"]
                previous_group = previous_row["tls_current_group"]
                if (
                    previous_stage == "green"
                    and stage == "green"
                    and previous_group
                    and current_group
                    and previous_group != current_group
                ):
                    direct_green_switches += 1
            previous_row = row

    # Stage 6: validate coordinated entry/exit operation beside both railway crossings.
    spillback_seconds: Counter[str] = Counter()
    clearance_seconds: Counter[str] = Counter()
    coordinated_release_seconds: Counter[str] = Counter()

    for step in range(SIMULATION_MAX_STEPS):
        global_row = rows_by_step[step][0]
        for corridor_name, corridor_config in RAIL_CORRIDORS.items():
            entry_row = rows_by_step_approach[(step, corridor_config["entry_approach"])]
            exit_row = rows_by_step_approach[(step, corridor_config["exit_approach"])]
            entry_tls_state = unique_tls_rows[(step, corridor_config["entry_tls"])]
            exit_tls_state = unique_tls_rows[(step, corridor_config["exit_tls"])]

            spillback = as_bool(global_row[f"{corridor_name}_spillback_active"])
            release_permitted = as_bool(global_row[f"{corridor_name}_entry_release_permitted"])
            clearance_requested = as_bool(global_row[f"{corridor_name}_clearance_requested"])
            exit_zone_blocked = as_bool(global_row[f"{corridor_config['exit_zone']}_blocked"])
            rail_active = as_bool(global_row[corridor_config["rail_block_field"]])

            if spillback != exit_zone_blocked:
                raise ValueError(
                    f"{corridor_name} spillback flag disagrees with {corridor_config['exit_zone']} "
                    f"blocked state at step {step}."
                )
            if spillback:
                spillback_seconds[corridor_name] += 1
                if release_permitted:
                    raise ValueError(
                        f"{corridor_name} entry release was permitted during downstream spillback at step {step}."
                    )
            if clearance_requested:
                clearance_seconds[corridor_name] += 1

            entry_is_green = (
                entry_tls_state["tls_transition_stage"] == "green"
                and entry_tls_state["tls_current_group"] == corridor_config["entry_approach"]
            )
            exit_is_green = (
                exit_tls_state["tls_transition_stage"] == "green"
                and exit_tls_state["tls_current_group"] == corridor_config["exit_approach"]
            )

            # The entry movement must not physically show green unless all corridor release checks pass.
            if entry_is_green and not release_permitted:
                raise ValueError(
                    f"{corridor_name} entry movement is green without release permission at step {step}."
                )

            if release_permitted:
                coordinated_release_seconds[corridor_name] += 1
                if rail_active:
                    raise ValueError(
                        f"{corridor_name} entry release was permitted during an active railway block at step {step}."
                    )
                if exit_zone_blocked:
                    raise ValueError(
                        f"{corridor_name} entry release was permitted while the exit zone was blocked at step {step}."
                    )
                if not exit_is_green:
                    raise ValueError(
                        f"{corridor_name} entry release was permitted before downstream exit green at step {step}."
                    )

            # The row-level fuzzy decision and the physical TLS state must refer to the same movement group.
            if entry_is_green and entry_row["tls_current_group"] != corridor_config["entry_approach"]:
                raise ValueError(f"{corridor_name} entry row/TLS mismatch at step {step}.")
            if exit_is_green and exit_row["tls_current_group"] != corridor_config["exit_approach"]:
                raise ValueError(f"{corridor_name} exit row/TLS mismatch at step {step}.")

    # Stage 7: require every critical branch to be exercised before results are accepted as final.
    if direct_green_switches:
        raise ValueError(
            f"Detected {direct_green_switches} direct green-to-green group changes without clearance."
        )
    if yellow_runs == 0 or all_red_runs == 0:
        raise ValueError("No complete yellow/all-red transition evidence was found.")
    if cap_transition_events == 0:
        raise ValueError(
            "The scenario never exercised a maximum-green cap transition; final safety evidence is incomplete."
        )
    for corridor_name in RAIL_CORRIDORS:
        if clearance_seconds[corridor_name] == 0:
            raise ValueError(f"The {corridor_name} corridor never requested downstream pre-clearance.")
        if coordinated_release_seconds[corridor_name] == 0:
            raise ValueError(f"The {corridor_name} corridor never completed a coordinated entry release.")

    print("Runtime result validation passed.")
    print(f"Fuzzy rows checked: {len(rows)}")
    print(f"Controlled approach rows checked: {controlled_rows}")
    print(f"Unique TLS-second states checked: {len(unique_tls_rows)}")
    print(f"Completed yellow intervals: {yellow_runs}")
    print(f"Completed all-red intervals: {all_red_runs}")
    print(f"Maximum-green cap transition events: {cap_transition_events}")
    print(f"Maximum normal green elapsed before transition: {maximum_observed_normal_green}s")
    print(
        "Documented max-green exception seconds: "
        + (", ".join(f"{reason}={count}" for reason, count in sorted(cap_override_seconds.items())) or "none")
    )
    print(
        "Short-road spillback seconds: "
        + ", ".join(f"{name}={spillback_seconds[name]}" for name in RAIL_CORRIDORS)
    )
    print(
        "Downstream pre-clearance request seconds: "
        + ", ".join(f"{name}={clearance_seconds[name]}" for name in RAIL_CORRIDORS)
    )
    print(
        "Coordinated entry-release seconds: "
        + ", ".join(f"{name}={coordinated_release_seconds[name]}" for name in RAIL_CORRIDORS)
    )
    print(
        "Verified runtime safety: protected transitions, maximum green, railway priority, "
        "and short-road spillback coordination all passed."
    )


if __name__ == "__main__":
    main()
