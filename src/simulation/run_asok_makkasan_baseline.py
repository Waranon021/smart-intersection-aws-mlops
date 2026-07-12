"""
Run the one-hour fixed-time baseline experiment and export raw CSV evidence.

Presentation role
-----------------
The baseline is the control condition. SUMO-generated road signal programs and automatic
railway-crossing behavior remain active, but no fuzzy signal command is issued. Detector,
vehicle, pedestrian-scenario, bus, and railway fields are still recorded every second so the
baseline and fuzzy datasets use exactly the same measurement structure.

Pipeline connection
-------------------
asok_makkasan_config.py supplies paths and experiment duration.
asok_makkasan_metrics.py converts TraCI observations into comparable movement-group metrics.
prepare_asok_makkasan_curated_output_no_pandas.py later combines this CSV with the fuzzy CSV.
"""

from __future__ import annotations  # Supports modern type annotations consistently across Python versions.

import csv  # Built-in CSV output avoids a pandas dependency and works under restrictive application-control policies.
import os  # Environment variables select GUI mode, animation delay, and progress-report frequency.
import time  # Wall-clock timing makes long command-line runs visibly responsive and easier to diagnose.

from src.simulation.sumo_imports import add_sumo_tools_to_path  # Locates TraCI and sumolib inside the installed SUMO package.

add_sumo_tools_to_path()  # SUMO_HOME/tools must be available before importing traci and sumolib.

import traci  # TraCI advances SUMO and reads live detector, vehicle, and signal values.
from sumolib import checkBinary  # checkBinary resolves sumo.exe or sumo-gui.exe from the SUMO installation.

from src.simulation.asok_makkasan_config import (  # Shared configuration guarantees equal baseline/fuzzy duration and geometry.
    APPROACHES,
    BASELINE_OUTPUT,
    CORRIDOR_CSV_FIELDS,
    RAIL_CORRIDORS,
    SHORT_RAIL_ZONES,
    SHORT_ZONE_CSV_FIELDS,
    SIMULATION_MAX_STEPS,
    SUMO_CONFIG,
    SUMO_NET_FILE,
)
from src.simulation.asok_makkasan_metrics import (  # Shared measurement functions prevent inconsistent KPI definitions.
    collect_all_short_zone_metrics,
    collect_approach_metrics,
    flatten_short_zone_metrics,
    pedestrian_demand,
    railway_block_for_approach,
    railway_state,
    update_short_zone_latches,
)


FIELDNAMES = [
    "simulation_id",  # Stable run identifier for combined datasets.
    "scenario_type",  # Distinguishes fixed-time baseline from fuzzy control.
    "step",  # Simulation second from 0 to 3599.
    "approach_id",  # Human-readable movement-group identifier.
    "edge_id",  # Canonical edge or movement-group label.
    "controlled_edge_ids",  # Actual incoming SUMO edges grouped under the movement.
    "tls_id",  # Road traffic-light controller; blank for the slip road.
    "controlled_approach",  # Boolean flag used to exclude unsignalized geometry from controller-wide KPI claims.
    "rail_group",  # Upper, lower, or none for selective railway safety interpretation.
    "lane_count",  # Total incoming lanes represented by the movement group.
    "detector_count",  # Number of E2 and direct-lane measurement sources aggregated into the row.
    "measurement_source",  # e2, lane, or e2+lane documents how the compact movement was measured.
    "vehicle_count",  # Unique vehicles currently inside the detector area.
    "halting_vehicle_count",  # Stopped or near-stopped vehicles.
    "queue_length",  # Queue length in vehicles.
    "queue_pressure",  # Queue divided by lane count.
    "mean_speed_kmh",  # Human-readable detector speed.
    "waiting_time_sec",  # Average current waiting time.
    "congestion_level",  # Normalized 0–1 congestion input.
    "bus_priority",  # Delayed-bus observation flag.
    "pedestrian_demand",  # Deterministic scenario-generated pedestrian demand.
    "train_count_near_crossing",  # Trains inside warning/clearance zones.
    "upper_railway_block_active",  # Upper crossing safety status.
    "lower_railway_block_active",  # Lower crossing safety status.
    "railway_block_active",  # Network-level crossing safety status.
    "approach_railway_block_active",  # Selective crossing flag for the current movement group.
    "upper_rail_crossing_state",  # Raw SUMO automatic upper-crossing state.
    "lower_rail_crossing_state",  # Raw SUMO automatic lower-crossing state.
    "rail_crossing_state",  # Combined crossing-state trace.
    *SHORT_ZONE_CSV_FIELDS,  # Four short railway-adjacent zones are repeated on every row for standalone analysis.
    *CORRIDOR_CSV_FIELDS,  # Physical spillback and release conditions remain comparable with the fuzzy run.
    "signal_action",  # Baseline label; no fuzzy decision is applied.
    "traffic_light_update",  # Explicit statement that fixed-time/automatic railway behavior remains in control.
]


def sumo_command() -> list[str]:
    """Build the reproducible SUMO command for command-line or GUI execution."""

    use_gui = os.environ.get("SUMO_GUI") == "1"  # SUMO_GUI=1 enables visualization without changing simulation logic.
    binary = checkBinary("sumo-gui" if use_gui else "sumo")  # GUI supports screenshots; command-line mode runs faster.
    command = [binary, "-c", str(SUMO_CONFIG), "--seed", "42"]  # Fixed random seed preserves identical traffic demand across experiments.
    if use_gui:
        command.extend(["--start", "--delay", os.environ.get("SUMO_DELAY_MS", "100")])  # Delay slows the animation for railway and queue screenshots.
    return command


def main() -> None:
    """Execute the fixed-time baseline and create asok_makkasan_baseline_results.csv."""

    if not SUMO_NET_FILE.exists():  # Generated network must exist before SUMO can load the scenario.
        raise FileNotFoundError("Network missing. Run: python -m src.simulation.build_asok_makkasan_network")

    BASELINE_OUTPUT.parent.mkdir(parents=True, exist_ok=True)  # Output folder is created automatically for a clean project checkout.
    print("Starting fixed-time baseline TraCI run...", flush=True)  # Immediate feedback confirms that the child runner launched instead of silently waiting.
    traci.start(sumo_command())  # Starts SUMO as a TraCI-controlled process while leaving fixed signal programs unchanged.

    step = 0  # Defined before try/finally so completion reporting remains available after normal execution.
    remaining = 0  # Default supports safe reporting if SUMO ends at the experiment boundary.
    short_zone_latches = {zone_id: False for zone_id in SHORT_RAIL_ZONES}  # Baseline records the same hysteresis-based physical blockage state as fuzzy control.
    progress_interval = max(1, int(os.environ.get("SUMO_PROGRESS_INTERVAL", "100")))  # Default heartbeat appears every 100 simulated seconds without flooding PowerShell.
    wall_clock_started = time.perf_counter()  # Elapsed time helps distinguish slow processing from an actual stalled process.
    try:
        with BASELINE_OUTPUT.open("w", newline="", encoding="utf-8-sig") as file:  # UTF-8 with BOM opens cleanly in Windows Excel.
            writer = csv.DictWriter(file, fieldnames=FIELDNAMES)  # Stable column order supports later no-pandas aggregation.
            writer.writeheader()  # Header documents the schema before row-level evidence.

            while step < SIMULATION_MAX_STEPS and traci.simulation.getMinExpectedNumber() > 0:  # Equal one-hour cap prevents baseline/fuzzy duration bias.
                traci.simulationStep()  # Advances all road users and trains by one simulation second.
                rail_state = railway_state()  # Reads train proximity and automatic crossing signals once per second.
                short_zone_metrics = collect_all_short_zone_metrics()  # Short storage zones are sampled once and reused across all approach rows.
                update_short_zone_latches(short_zone_metrics, short_zone_latches)  # Hysteresis prevents one-second occupancy chatter in baseline evidence.
                short_zone_fields = flatten_short_zone_metrics(short_zone_metrics)  # Nested zone data becomes stable CSV columns.

                corridor_fields: dict[str, object] = {}  # Baseline records physical corridor conditions without changing fixed-time signals.
                for corridor_name, corridor_config in RAIL_CORRIDORS.items():
                    entry_zone = short_zone_metrics[corridor_config["entry_zone"]]  # Zone immediately before the railway track.
                    exit_zone = short_zone_metrics[corridor_config["exit_zone"]]  # Zone immediately after the railway track.
                    rail_blocked = bool(rail_state[corridor_config["rail_block_field"]])  # Train proximity closes the corresponding road crossing.
                    clearance_requested = bool(entry_zone["busy"] or exit_zone["busy"] or exit_zone["blocked"] or rail_blocked)  # A busy compact corridor would benefit from coordinated exit clearance.
                    corridor_fields[f"{corridor_name}_spillback_active"] = bool(exit_zone["blocked"])  # Downstream blocked storage is the key spillback condition.
                    corridor_fields[f"{corridor_name}_entry_release_permitted"] = bool(not exit_zone["blocked"] and not rail_blocked)  # Physical release condition only; baseline does not enforce it.
                    corridor_fields[f"{corridor_name}_clearance_requested"] = clearance_requested  # Report field indicates when compact-zone clearance would be requested.

                for approach_id, approach_config in APPROACHES.items():  # Produces one row per movement group per second.
                    metrics = collect_approach_metrics(approach_id, approach_config)  # Aggregates multi-lane or bidirectional detector groups.
                    approach_block = railway_block_for_approach(metrics["rail_group"], rail_state)  # Applies the correct upper/lower railway context.
                    controlled = bool(metrics["controlled_approach"])  # Slip road remains monitored but excluded from traffic-light control claims.
                    writer.writerow(
                        {
                            "simulation_id": "asok_makkasan_baseline",  # Unique baseline identifier used by combined reporting.
                            "scenario_type": "baseline_fixed_time",  # Comparison key expected by the reporting script.
                            "step": step,
                            **metrics,  # Queue, waiting, speed, congestion, bus, lane, and detector fields.
                            "pedestrian_demand": pedestrian_demand(step, approach_id),  # Same deterministic pedestrian scenario used by fuzzy control.
                            **rail_state,  # Train and automatic crossing evidence.
                            **short_zone_fields,  # Identical short-zone evidence supports direct baseline/fuzzy comparison.
                            **corridor_fields,  # Baseline physical spillback states are recorded but not actuated.
                            "approach_railway_block_active": approach_block,
                            "signal_action": "fixed_time_program" if controlled else "uncontrolled_left_turn_slip",
                            "traffic_light_update": "automatic_fixed_time_and_rail_crossing" if controlled else "not_signal_controlled",
                        }
                    )

                step += 1  # Step increments only after every movement group has been written.
                if step == 1 or step % progress_interval == 0 or step == SIMULATION_MAX_STEPS:
                    elapsed_sec = time.perf_counter() - wall_clock_started  # Wall-clock duration includes SUMO stepping, TraCI reads, and CSV writing.
                    active_vehicles = traci.vehicle.getIDCount()  # Active count confirms that SUMO continues to process the congested scenario.
                    expected_vehicles = traci.simulation.getMinExpectedNumber()  # Expected count includes active and not-yet-inserted demand.
                    print(
                        f"[Baseline] step {step}/{SIMULATION_MAX_STEPS} | active={active_vehicles} | expected={expected_vehicles} | elapsed={elapsed_sec:.1f}s",
                        flush=True,
                    )  # Forced flushing makes progress visible even when launched through the full-pipeline subprocess.

        remaining = traci.simulation.getMinExpectedNumber()  # Vehicles remaining at 3600 seconds document demand saturation without extending the experiment.
    finally:
        traci.close()  # Connection closes even when a file, detector, or SUMO runtime error occurs.

    print(f"Baseline output created: {BASELINE_OUTPUT}")  # Terminal confirmation identifies the exact evidence file.
    print(f"Baseline stopped at step {step} / {SIMULATION_MAX_STEPS}; remaining vehicles: {remaining}")  # Reproducibility trace for presentations and debugging.


if __name__ == "__main__":  # Module execution guard supports `python -m src.simulation.run_asok_makkasan_baseline`.
    main()
