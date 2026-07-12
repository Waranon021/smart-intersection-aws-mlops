"""Run the adaptive fuzzy traffic-signal experiment with staged, safety-aware transitions.

Presentation role
-----------------
This module is the real-time SUMO control layer. Every simulation second collects queue length,
waiting time, pedestrian demand, bus priority, congestion level, and railway status. Every control
interval, fuzzy scores and fairness history select one compatible movement group at each road
traffic light.

Traffic-light transition safety
-------------------------------
A movement change is never commanded as an instantaneous green-to-red jump. The controller uses
this explicit state machine:

    current green -> yellow -> all red -> next green

Normal adaptive switching also obeys a minimum green duration and a fuzzy-score hysteresis margin.
A maximum-green quality gate now runs every simulation second rather than only at ten-second fuzzy
review points. Once the normal green reaches forty-five seconds, any competing traffic call starts
yellow and all-red clearance immediately. Resting in green is permitted only when no alternative
movement has demand, while railway downstream clearance remains an explicit safety override. Both
exceptions are written to CSV for runtime validation and report transparency.

These constraints reduce rapid signal oscillation and reduce the probability of SUMO emergency-
braking warnings near a stop line. Railway protection remains the highest-priority override, but it
still uses the yellow and all-red clearance sequence because the train-warning zone is activated
before the train reaches the road crossing.

Output connection
-----------------
The raw CSV written here is combined with the fixed-time baseline by
prepare_asok_makkasan_curated_output_no_pandas.py. Transition stage, current movement, pending
movement, elapsed green time, and deferred-switch reason are recorded for report traceability.
"""

from __future__ import annotations  # Enables modern container type hints consistently.

import csv  # Built-in CSV output avoids pandas and supports Windows application-control restrictions.
import os  # Environment variables select GUI mode, animation delay, and progress-report frequency.
import time  # Wall-clock timing exposes progress during detailed TraCI control and CSV collection.
from collections import defaultdict  # Groups movement rows by traffic-light controller.

from src.simulation.sumo_imports import add_sumo_tools_to_path  # Adds SUMO Python tools before TraCI imports.

add_sumo_tools_to_path()  # SUMO_HOME/tools becomes importable without installing traci through pip.

import traci  # TraCI advances SUMO, reads detector values, and changes traffic-light states.
from sumolib import checkBinary  # Resolves sumo.exe or sumo-gui.exe from the installed SUMO directory.

from src.decision.fuzzy_signal_controller import fuzzy_signal_decision  # Converts assignment inputs into explainable fuzzy actions.
from src.simulation.asok_makkasan_config import (  # Shared experiment and safety settings maintain reproducibility.
    ALL_RED_TRANSITION_SEC,
    APPROACHES,
    CONTROLLED_APPROACH_IDS,
    CORRIDOR_CSV_FIELDS,
    CONTROL_INTERVAL_SEC,
    FAIRNESS_LIMIT_SEC,
    FUZZY_OUTPUT,
    LOWER_RAIL_CLEARANCE_TLS,
    LOWER_RAIL_UPSTREAM_TLS,
    MAX_CONSECUTIVE_GREEN_SEC,
    MIN_GREEN_SEC,
    RAIL_CORRIDORS,
    ROAD_TLS_IDS,
    SHORT_RAIL_ZONES,
    SHORT_ZONE_CSV_FIELDS,
    SIMULATION_MAX_STEPS,
    SUMO_CONFIG,
    SUMO_NET_FILE,
    SWITCH_PRIORITY_MARGIN,
    UPPER_RAIL_CLEARANCE_TLS,
    UPPER_RAIL_UPSTREAM_TLS,
    YELLOW_TRANSITION_SEC,
)
from src.simulation.asok_makkasan_metrics import (  # Shared metric definitions make baseline/fuzzy results directly comparable.
    collect_all_short_zone_metrics,
    collect_approach_metrics,
    flatten_short_zone_metrics,
    pedestrian_demand,
    railway_block_for_approach,
    railway_state,
    update_short_zone_latches,
)


RAILWAY_HOLD_GROUP = "__railway_hold__"  # Internal target representing a deliberate all-red upstream railway hold.
SPILLBACK_HOLD_GROUP = "__spillback_hold__"  # Internal target used when a short corridor cannot safely accept another vehicle.
STARTUP_HOLD_GROUP = "__startup_hold__"  # Safe all-red startup prevents an untracked fixed-program green during controller initialization.

FIELDNAMES = [
    "simulation_id",  # Stable identifier for the adaptive run.
    "scenario_type",  # Comparison key used by the no-pandas report pipeline.
    "step",  # Simulation second.
    "approach_id",  # Fuzzy movement-group identifier.
    "edge_id",  # Canonical presentation label.
    "controlled_edge_ids",  # Actual incoming SUMO edges receiving green together.
    "tls_id",  # Traffic-light controller serving the movement group.
    "controlled_approach",  # False only for the monitored slip road.
    "rail_group",  # Upper, lower, or none for selective safety override.
    "lane_count",  # Total incoming lanes represented by the movement group.
    "detector_count",  # Number of E2 and direct-lane measurement sources aggregated.
    "measurement_source",  # e2, lane, or e2+lane documents compact-link measurement.
    "vehicle_count",  # Unique vehicles inside detector areas.
    "halting_vehicle_count",  # Stopped or near-stopped vehicles.
    "queue_length",  # Queue length in vehicles.
    "queue_pressure",  # Queue normalized by lane count.
    "mean_speed_kmh",  # Average detector speed.
    "waiting_time_sec",  # Average current vehicle waiting time.
    "congestion_level",  # Speed-derived 0–1 congestion score.
    "bus_priority",  # Delayed-bus demand flag.
    "pedestrian_demand",  # Deterministic scenario-generated demand.
    "train_count_near_crossing",  # Trains inside warning/clearance zones.
    "upper_railway_block_active",  # Upper crossing protection state.
    "lower_railway_block_active",  # Lower crossing protection state.
    "railway_block_active",  # Network-level crossing status.
    "approach_railway_block_active",  # Movement-specific railway fuzzy input.
    "upper_rail_crossing_state",  # Raw automatic upper-crossing state.
    "lower_rail_crossing_state",  # Raw automatic lower-crossing state.
    "rail_crossing_state",  # Combined crossing-state trace.
    *SHORT_ZONE_CSV_FIELDS,  # Four railway-adjacent short zones are repeated for standalone row analysis.
    *CORRIDOR_CSV_FIELDS,  # Coordinated entry-release and clearance conditions for upper and lower rail corridors.
    "fairness_wait_sec",  # Seconds since the movement group was last served.
    "queue_low",  # Low queue-pressure membership.
    "queue_medium",  # Medium queue-pressure membership.
    "queue_high",  # High queue-pressure membership.
    "waiting_short",  # Short-wait membership.
    "waiting_medium",  # Medium-wait membership.
    "waiting_long",  # Long-wait membership.
    "pedestrian_low",  # Low pedestrian-demand membership.
    "pedestrian_medium",  # Medium pedestrian-demand membership.
    "pedestrian_high",  # High pedestrian-demand membership.
    "bus_high",  # High bus-priority membership.
    "congestion_low",  # Low congestion membership.
    "congestion_medium",  # Medium congestion membership.
    "congestion_high",  # High congestion membership.
    "railway_block",  # Railway safety membership.
    "fairness_high",  # Fairness-override membership.
    "rule_railway_hold",  # Railway rule activation strength.
    "rule_fairness",  # Fairness rule activation strength.
    "rule_bus_priority",  # Bus rule activation strength.
    "rule_extend_green",  # Queue/wait/congestion rule activation strength.
    "rule_pedestrian",  # Pedestrian service rule activation strength.
    "rule_monitor",  # Adaptive-monitoring rule activation strength.
    "rule_normal",  # Normal-cycle rule activation strength.
    "fuzzy_signal_priority_score",  # Defuzzified 0–100 movement priority.
    "priority_level",  # Low, medium, high, or critical interpretation.
    "signal_action",  # Recommended fuzzy action.
    "green_extension_sec",  # Bounded requested green duration.
    "selected_for_tls",  # Movement group selected at the corresponding traffic light.
    "traffic_light_update",  # Human-readable command trace for debugging and presentation.
    "tls_transition_stage",  # green, yellow, all_red, startup_hold, spillback_hold, or railway_hold.
    "tls_current_group",  # Movement currently receiving green or railway_hold.
    "tls_transition_target",  # Movement scheduled after the clearance sequence.
    "green_elapsed_sec",  # Elapsed seconds of the current green movement.
    "switch_deferred_reason",  # Minimum-green or hysteresis explanation when a switch is postponed.
    "max_green_limit_sec",  # Configured maximum normal green duration used by the runtime safety check.
    "max_green_cap_active",  # True when the hard cap started a transition during this simulation second.
    "max_green_override_reason",  # Documented reason for remaining green beyond the cap, such as no conflicting demand or railway clearance.
    "competing_demand_count",  # Number of alternative movement groups currently requesting service at the same traffic light.
    "short_road_control_action",  # Spillback hold, pre-clearance, coordinated release, or no short-road intervention.
]


def sumo_command() -> list[str]:
    """Build a reproducible SUMO command for fast execution or GUI demonstration."""

    use_gui = os.environ.get("SUMO_GUI") == "1"  # SUMO_GUI=1 activates visualization while preserving the same controller.
    binary = checkBinary("sumo-gui" if use_gui else "sumo")  # Command-line mode is faster; GUI mode supports screenshots.
    command = [binary, "-c", str(SUMO_CONFIG), "--seed", "42"]  # Same seed as baseline preserves identical traffic demand.
    if use_gui:
        command.extend(["--start", "--delay", os.environ.get("SUMO_DELAY_MS", "100")])  # Adjustable delay keeps signal and train events visible.
    return command


def all_red_state(tls_id: str) -> str:
    """Construct an all-red state with exactly one character per controlled link."""

    return "r" * len(traci.trafficlight.getControlledLinks(tls_id))  # State-string length must match SUMO's controlled-link count.


def yellow_state_from_current(tls_id: str) -> str:
    """Convert every currently green link to yellow while forcing all other links to red."""

    current_state = traci.trafficlight.getRedYellowGreenState(tls_id)  # Reads the online state currently displayed in SUMO.
    return "".join("y" if signal in {"G", "g"} else "r" for signal in current_state)  # No new movement can enter during clearance.


def _split_controlled_edges(row: dict) -> list[str]:
    """Decode the pipe-separated edge list recorded by collect_approach_metrics()."""

    return [edge_id for edge_id in str(row.get("controlled_edge_ids", "")).split("|") if edge_id]  # Empty slip-road list remains empty.


def green_state_for_edges(tls_id: str, edge_ids: list[str]) -> tuple[str, int]:
    """Build a protected-green state for all compatible incoming edges in one movement group."""

    edge_prefixes = tuple(edge_id + "_" for edge_id in edge_ids)  # Lane IDs begin with the parent edge ID plus an underscore.
    state_chars: list[str] = []  # One signal character is produced for every SUMO controlled-link group.
    matched_links = 0  # Count verifies that requested movement edges actually exist at the traffic light.

    for link_group in traci.trafficlight.getControlledLinks(tls_id):
        matched = any(link and link[0].startswith(edge_prefixes) for link in link_group) if edge_prefixes else False  # Incoming lane determines movement ownership.
        state_chars.append("G" if matched else "r")  # Compatible selected links receive protected green; all others remain red.
        if matched:
            matched_links += 1

    return "".join(state_chars), matched_links  # Returned count supports explicit no-match error traces.


def set_green_for_edges(tls_id: str, edge_ids: list[str], duration_sec: int) -> str:
    """Apply green to one movement group and return a presentation-friendly command trace."""

    state, matched_links = green_state_for_edges(tls_id, edge_ids)  # Converts movement-group edge IDs into a SUMO signal-state string.
    edge_label = "+".join(edge_ids) if edge_ids else "no_edges"  # Combined label documents bidirectional groups in CSV traces.

    if matched_links <= 0:
        traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Safe fallback prevents accidental green on an unidentified movement.
        traci.trafficlight.setPhaseDuration(tls_id, duration_sec)
        return f"{tls_id}:no_matching_links_for_{edge_label}"

    traci.trafficlight.setRedYellowGreenState(tls_id, state)  # Direct online state activates all selected compatible incoming edges.
    traci.trafficlight.setPhaseDuration(tls_id, duration_sec)  # Duration remains bounded by controller and safety settings.
    return f"{tls_id}:green_for_{edge_label}:{matched_links}_links:{duration_sec}s"


def group_controlled_rows_by_tls(rows: list[dict]) -> dict[str, list[dict]]:
    """Group signal-controlled movement rows by the road traffic light that serves them."""

    grouped: dict[str, list[dict]] = defaultdict(list)  # Each traffic light compares only its own competing movement groups.
    for row in rows:
        if row["controlled_approach"] and row["tls_id"]:  # Unsignalized slip-road metrics remain in CSV but do not enter selection.
            grouped[row["tls_id"]].append(row)
    return grouped


def choose_with_fairness(rows: list[dict]) -> dict:
    """Select a fairness-critical queued movement or otherwise the highest fuzzy priority."""

    fairness_candidates = [
        row
        for row in rows
        if row["fairness_wait_sec"] >= FAIRNESS_LIMIT_SEC and row["queue_length"] > 0
    ]  # Only genuinely queued movements can invoke fairness protection.

    if fairness_candidates:
        return max(
            fairness_candidates,
            key=lambda row: (row["fairness_wait_sec"], row["queue_pressure"]),
        )  # Longest unserved time dominates; queue pressure breaks ties.

    return max(rows, key=lambda row: float(row["fuzzy_signal_priority_score"]))  # Normal case selects the strongest defuzzified demand.


def competing_demand_rows(rows: list[dict], current_approach_id: str) -> list[dict]:
    """Return alternative movements that have a real service request at the current second.

    Queue length is the primary conflicting-call signal. Vehicle count covers moving vehicles that
    have reached a detector but are not yet halting, and bus priority preserves the assignment's
    public-transport requirement. Empty approaches are intentionally excluded so the controller may
    rest in green instead of wasting yellow/all-red time on a movement with no demand.
    """

    return [
        row
        for row in rows
        if row["approach_id"] != current_approach_id
        and (
            float(row["queue_length"]) > 0
            or int(row["vehicle_count"]) > 0
            or int(row["bus_priority"]) > 0
        )
    ]


def row_has_demand(row: dict) -> bool:
    """Return True when a movement has a queue, an observed vehicle, or a delayed bus call."""

    return bool(
        float(row.get("queue_length", 0)) > 0
        or int(row.get("vehicle_count", 0)) > 0
        or int(row.get("bus_priority", 0)) > 0
    )  # The same demand definition is reused by pre-clearance and spillback restrictions.


def choose_max_green_successor(rows: list[dict], current_approach_id: str) -> dict | None:
    """Choose the most defensible competing movement when the normal-green cap is reached.

    Fairness-critical demand ranks first, followed by delayed buses, elapsed fairness time, queue
    pressure, and fuzzy priority. Returning ``None`` means no conflicting movement currently has a
    traffic call; in that special case the signal may rest in green and the CSV records the explicit
    ``no_competing_demand`` override rather than pretending that the forty-five-second cap failed.
    """

    candidates = competing_demand_rows(rows, current_approach_id)
    if not candidates:
        return None

    return max(
        candidates,
        key=lambda row: (
            row["fairness_wait_sec"] >= FAIRNESS_LIMIT_SEC,
            int(row["bus_priority"]) > 0,
            float(row["fairness_wait_sec"]),
            float(row["queue_pressure"]),
            float(row["fuzzy_signal_priority_score"]),
        ),
    )


def main() -> None:
    """Execute the safety-staged fuzzy experiment and write detailed row-level CSV evidence."""

    if not SUMO_NET_FILE.exists():  # netconvert must build the network after any plain-XML geometry change.
        raise FileNotFoundError("Network missing. Run: python -m src.simulation.build_asok_makkasan_network")

    FUZZY_OUTPUT.parent.mkdir(parents=True, exist_ok=True)  # Clean checkouts receive the raw-output directory automatically.
    print("Starting fuzzy-control TraCI run...", flush=True)  # Immediate feedback confirms that the adaptive child process launched correctly.
    traci.start(sumo_command())  # Starts SUMO and opens the bidirectional TraCI control connection.

    last_served_step = {approach_id: 0 for approach_id in CONTROLLED_APPROACH_IDS}  # Movement-level service history drives fairness calculations.
    current_group_by_tls = {tls_id: "" for tls_id in ROAD_TLS_IDS}  # Movement currently receiving protected green.
    green_started_step = {tls_id: 0 for tls_id in ROAD_TLS_IDS}  # Start time supports minimum and maximum green constraints.
    transition_stage_by_tls = {tls_id: "green" for tls_id in ROAD_TLS_IDS}  # Explicit online state-machine stage.
    transition_target_by_tls = {tls_id: "" for tls_id in ROAD_TLS_IDS}  # Movement scheduled after yellow and all-red clearance.
    transition_until_step = {tls_id: -1 for tls_id in ROAD_TLS_IDS}  # Earliest second when the next transition stage may begin.
    update_message_by_tls = {tls_id: "initial_fixed_program" for tls_id in ROAD_TLS_IDS}  # CSV-friendly command history.
    deferred_reason_by_tls = {tls_id: "" for tls_id in ROAD_TLS_IDS}  # Explains why a requested normal switch was postponed.
    max_green_override_reason_by_tls = {tls_id: "" for tls_id in ROAD_TLS_IDS}  # Records only justified exceptions to the normal forty-five-second cap.
    competing_demand_count_by_tls = {tls_id: 0 for tls_id in ROAD_TLS_IDS}  # Runtime evidence used by the final result validator.
    max_green_cap_active_by_tls = {tls_id: False for tls_id in ROAD_TLS_IDS}  # True only on the second when the cap begins a safe transition.
    short_zone_latches = {zone_id: False for zone_id in SHORT_RAIL_ZONES}  # Hysteresis keeps short-zone blockage stable around threshold values.
    corridor_preclear_pending = {corridor_name: False for corridor_name in RAIL_CORRIDORS}  # Exit green is prepared before an entry signal releases traffic toward the track.
    short_road_action_by_tls = {tls_id: "none" for tls_id in ROAD_TLS_IDS}  # Per-TLS trace explains every compact-corridor intervention.

    # TraCI connects after SUMO has loaded its static baseline programs. The fuzzy experiment replaces
    # those initial states with an explicit all-red startup hold before the first simulation step so no
    # untracked fixed-program green can release traffic toward a short railway link. Normal corridor
    # coordination then opens each movement through the same protected transition state machine.
    for tls_id in ROAD_TLS_IDS:
        traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Every road link begins red under fuzzy-controller authority.
        traci.trafficlight.setPhaseDuration(tls_id, CONTROL_INTERVAL_SEC)  # A bounded hold remains active until the first safe target is selected.
        transition_stage_by_tls[tls_id] = "startup_hold"  # Distinct stage makes initialization visible in runtime CSV evidence.
        current_group_by_tls[tls_id] = "startup_hold"  # Startup is not treated as a normal movement for fairness or max-green calculations.
        update_message_by_tls[tls_id] = f"{tls_id}:safe_startup_all_red"  # Human-readable trace explains the deliberate initial hold.

    step = 0  # Defined before try/finally for reliable completion reporting.
    remaining = 0  # Default prevents an unbound variable if the run ends exactly at initialization.
    progress_interval = max(1, int(os.environ.get("SUMO_PROGRESS_INTERVAL", "100")))  # A 100-step heartbeat balances visibility with readable terminal output.
    wall_clock_started = time.perf_counter()  # Elapsed time distinguishes a computationally heavy run from an actual deadlock.

    try:
        with FUZZY_OUTPUT.open("w", newline="", encoding="utf-8-sig") as file:  # UTF-8 BOM improves compatibility with Windows spreadsheet software.
            writer = csv.DictWriter(file, fieldnames=FIELDNAMES)  # Fixed schema supports direct comparison with baseline output.
            writer.writeheader()

            while step < SIMULATION_MAX_STEPS and traci.simulation.getMinExpectedNumber() > 0:  # Equal one-hour window prevents duration bias.
                traci.simulationStep()  # Advances road vehicles and trains by one second.
                rail_state = railway_state()  # Railway status is read once and reused for all movement rows during the step.
                short_zone_metrics = collect_all_short_zone_metrics()  # Four limited-storage zones are sampled before any signal command.
                update_short_zone_latches(short_zone_metrics, short_zone_latches)  # Separate release thresholds prevent one-second hold chatter.
                short_zone_fields = flatten_short_zone_metrics(short_zone_metrics)  # Shared zone evidence is appended to every approach row.
                row_buffer: list[dict] = []  # Complete movement snapshot is assembled before any selection command.

                for approach_id, approach_config in APPROACHES.items():
                    metrics = collect_approach_metrics(approach_id, approach_config)  # Aggregates one-way or bidirectional detector groups consistently.
                    controlled = bool(metrics["controlled_approach"])  # Slip road receives metrics but no signal command.
                    fairness_wait = max(0, step - last_served_step[approach_id]) if controlled else 0  # Uncontrolled geometry has no fairness clock.
                    ped_demand = pedestrian_demand(step, approach_id)  # Deterministic input allows baseline/fuzzy scenario parity.
                    approach_block = railway_block_for_approach(metrics["rail_group"], rail_state)  # Upper and lower crossings are handled selectively.
                    decision = fuzzy_signal_decision(
                        queue_length=metrics["queue_length"],
                        lane_count=metrics["lane_count"],
                        waiting_time_sec=metrics["waiting_time_sec"],
                        pedestrian_demand=ped_demand,
                        bus_priority=metrics["bus_priority"],
                        congestion_level=metrics["congestion_level"],
                        railway_block_active=approach_block,
                        fairness_wait_sec=fairness_wait,
                    )  # Returns memberships, rule strengths, priority score, action, and bounded extension.

                    if not controlled:
                        decision["signal_action"] = "monitored_uncontrolled_slip"  # Prevents report wording from implying the slip road is signal-controlled.
                        decision["green_extension_sec"] = 0

                    row_buffer.append(
                        {
                            "simulation_id": "asok_makkasan_fuzzy",
                            "scenario_type": "fuzzy_control",
                            "step": step,
                            **metrics,
                            "pedestrian_demand": ped_demand,
                            **rail_state,
                            **short_zone_fields,  # Identical compact-zone evidence is written for every movement at this second.
                            "approach_railway_block_active": approach_block,
                            "fairness_wait_sec": fairness_wait,
                            **decision,
                        }
                    )

                rows_by_tls = group_controlled_rows_by_tls(row_buffer)  # Reused by transition advancement, overrides, and normal selection.
                selected_approach_by_tls: dict[str, str] = {}  # Records the movement selected during the current review step.
                overridden_tls: set[str] = set()  # Railway-protected signals bypass normal fuzzy selection for the current step.
                deferred_reason_by_tls = {tls_id: "" for tls_id in ROAD_TLS_IDS}  # Deferral messages apply only to the current simulation step.
                max_green_cap_active_by_tls = {tls_id: False for tls_id in ROAD_TLS_IDS}  # Cap activation is an event, not a persistent state.
                short_road_action_by_tls = {tls_id: "none" for tls_id in ROAD_TLS_IDS}  # Compact-corridor action messages apply only to the current second.
                competing_demand_count_by_tls = {
                    tls_id: len(competing_demand_rows(tls_rows, current_group_by_tls[tls_id]))
                    for tls_id, tls_rows in rows_by_tls.items()
                }  # Counts refresh every second so a newly arriving conflicting call triggers the cap immediately.
                blocked_approach_ids_by_tls: dict[str, set[str]] = defaultdict(set)  # Entry movements are temporarily removed when downstream storage is unsafe.
                corridor_fields: dict[str, object] = {}  # Repeated CSV fields document coordinated clearance and release permission.

                def begin_safe_transition(tls_id: str, target_group: str, reason: str) -> None:
                    """Start yellow then all-red clearance, or all-red directly when no link is green."""

                    transition_target_by_tls[tls_id] = target_group  # A forced railway target may replace a previous pending normal target.
                    max_green_override_reason_by_tls[tls_id] = ""  # A staged movement change ends any previous cap exception.
                    current_state = traci.trafficlight.getRedYellowGreenState(tls_id)  # Determines whether a yellow stage is physically meaningful.
                    has_active_green = any(signal in {"G", "g"} for signal in current_state)

                    if has_active_green:
                        traci.trafficlight.setRedYellowGreenState(tls_id, yellow_state_from_current(tls_id))  # Existing green links receive yellow; all others stay red.
                        traci.trafficlight.setPhaseDuration(tls_id, YELLOW_TRANSITION_SEC)
                        transition_stage_by_tls[tls_id] = "yellow"
                        transition_until_step[tls_id] = step + YELLOW_TRANSITION_SEC
                        update_message_by_tls[tls_id] = f"{tls_id}:yellow_transition_to_{target_group}:{YELLOW_TRANSITION_SEC}s:{reason}"
                    else:
                        traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Existing all-red/hold state requires only clearance time.
                        traci.trafficlight.setPhaseDuration(tls_id, ALL_RED_TRANSITION_SEC)
                        transition_stage_by_tls[tls_id] = "all_red"
                        transition_until_step[tls_id] = step + ALL_RED_TRANSITION_SEC
                        update_message_by_tls[tls_id] = f"{tls_id}:all_red_clearance_to_{target_group}:{ALL_RED_TRANSITION_SEC}s:{reason}"

                # Advance any previously scheduled yellow -> all-red -> green/railway-hold sequence.
                for tls_id, tls_rows in rows_by_tls.items():
                    stage = transition_stage_by_tls[tls_id]

                    if stage == "yellow" and step >= transition_until_step[tls_id]:
                        traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Conflict area clears after yellow ends.
                        traci.trafficlight.setPhaseDuration(tls_id, ALL_RED_TRANSITION_SEC)
                        transition_stage_by_tls[tls_id] = "all_red"
                        transition_until_step[tls_id] = step + ALL_RED_TRANSITION_SEC
                        update_message_by_tls[tls_id] = f"{tls_id}:all_red_after_yellow:{ALL_RED_TRANSITION_SEC}s"
                        stage = "all_red"

                    if stage == "all_red" and step >= transition_until_step[tls_id]:
                        target_group = transition_target_by_tls[tls_id]

                        if target_group in {RAILWAY_HOLD_GROUP, SPILLBACK_HOLD_GROUP}:
                            traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Upstream road remains closed while the crossing is protected.
                            traci.trafficlight.setPhaseDuration(tls_id, CONTROL_INTERVAL_SEC)
                            hold_stage = "railway_hold" if target_group == RAILWAY_HOLD_GROUP else "spillback_hold"  # Distinct stages preserve report traceability.
                            transition_stage_by_tls[tls_id] = hold_stage
                            current_group_by_tls[tls_id] = hold_stage
                            transition_target_by_tls[tls_id] = ""
                            update_message_by_tls[tls_id] = f"{tls_id}:{hold_stage}_all_red"
                        elif target_group:
                            matching_row = next((row for row in tls_rows if row["approach_id"] == target_group), None)
                            if matching_row is None:
                                traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Missing target mapping fails safe instead of displaying a wrong green.
                                traci.trafficlight.setPhaseDuration(tls_id, CONTROL_INTERVAL_SEC)
                                transition_stage_by_tls[tls_id] = "railway_hold"
                                current_group_by_tls[tls_id] = "railway_hold"
                                transition_target_by_tls[tls_id] = ""
                                update_message_by_tls[tls_id] = f"{tls_id}:missing_target_{target_group}:safe_all_red"
                            else:
                                target_edges = _split_controlled_edges(matching_row)
                                duration = max(MIN_GREEN_SEC, CONTROL_INTERVAL_SEC, int(matching_row["green_extension_sec"]))  # New movement receives a stable minimum green window.
                                update_message_by_tls[tls_id] = set_green_for_edges(tls_id, target_edges, duration)
                                transition_stage_by_tls[tls_id] = "green"
                                current_group_by_tls[tls_id] = target_group
                                green_started_step[tls_id] = step
                                last_served_step[target_group] = step
                                transition_target_by_tls[tls_id] = ""
                                max_green_override_reason_by_tls[tls_id] = ""  # Every new normal green starts with no cap exception.

                def force_railway_hold(tls_id: str, label: str) -> None:
                    """Request a staged upstream all-red hold without bypassing yellow clearance."""

                    stage = transition_stage_by_tls[tls_id]
                    max_green_override_reason_by_tls[tls_id] = ""  # All-red railway hold is not a green-duration exception.
                    if stage == "railway_hold" and current_group_by_tls[tls_id] == "railway_hold":
                        traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Reasserts the hold for GUI and online-state consistency.
                        traci.trafficlight.setPhaseDuration(tls_id, CONTROL_INTERVAL_SEC)
                        update_message_by_tls[tls_id] = f"{tls_id}:{label}:maintained"
                    elif stage in {"yellow", "all_red"}:
                        transition_target_by_tls[tls_id] = RAILWAY_HOLD_GROUP  # Railway safety replaces any lower-priority pending target.
                        update_message_by_tls[tls_id] = f"{tls_id}:{label}:override_pending_transition"
                    else:
                        begin_safe_transition(tls_id, RAILWAY_HOLD_GROUP, label)  # Railway warning distance provides time for yellow and all-red clearance.

                def force_clearance_green(tls_id: str, approach_id: str, label: str, override_reason: str) -> None:
                    """Prioritize a downstream clearance movement through the staged transition logic."""

                    stage = transition_stage_by_tls[tls_id]
                    current_group = current_group_by_tls[tls_id]
                    current_green_elapsed = max(0, step - green_started_step[tls_id]) if stage == "green" else 0
                    if (
                        override_reason == "short_zone_clearance"
                        and stage == "green"
                        and current_group != approach_id
                        and current_green_elapsed < MIN_GREEN_SEC
                    ):
                        deferred_reason_by_tls[tls_id] = f"side_road_minimum_green:{current_green_elapsed}/{MIN_GREEN_SEC}s"
                        update_message_by_tls[tls_id] = f"{tls_id}:{label}:deferred_for_side_road_minimum_green"
                        return  # Ordinary short-zone coordination cannot starve a side road; an actual train still overrides immediately.
                    max_green_override_reason_by_tls[tls_id] = override_reason  # Railway or short-zone clearance may intentionally exceed the normal green cap.
                    if stage == "green" and current_group_by_tls[tls_id] == approach_id:
                        matching_row = next(row for row in rows_by_tls[tls_id] if row["approach_id"] == approach_id)
                        duration = max(MIN_GREEN_SEC, CONTROL_INTERVAL_SEC, int(matching_row["green_extension_sec"]))
                        traci.trafficlight.setPhaseDuration(tls_id, duration)  # Existing clearance green is extended without unnecessary state changes.
                        last_served_step[approach_id] = step
                        update_message_by_tls[tls_id] = f"{tls_id}:{label}:clearance_green_extended:{duration}s"
                    elif stage in {"yellow", "all_red"}:
                        transition_target_by_tls[tls_id] = approach_id  # Railway clearance becomes the pending target after the current clearance sequence.
                        update_message_by_tls[tls_id] = f"{tls_id}:{label}:clearance_target_pending"
                    else:
                        begin_safe_transition(tls_id, approach_id, label)  # Any conflicting active green receives yellow before the clearance movement starts.

                def force_spillback_restriction(tls_id: str, blocked_approach_id: str, label: str) -> None:
                    """Remove an unsafe railway-entry movement and serve another demand or hold all red.

                    The restriction never changes green directly to red. When another movement at the
                    same junction has demand, that movement becomes the staged target. If no alternative
                    demand exists, the signal enters a documented all-red spillback hold until the exit
                    zone clears and the downstream traffic light is ready.
                    """

                    tls_rows = rows_by_tls[tls_id]  # Only movement groups controlled by this traffic light are eligible alternatives.
                    alternatives = [
                        row for row in tls_rows
                        if row["approach_id"] != blocked_approach_id and row_has_demand(row)
                    ]  # The blocked railway-entry movement is never selected while release permission is false.
                    target_group = choose_with_fairness(alternatives)["approach_id"] if alternatives else SPILLBACK_HOLD_GROUP  # Useful side-road demand is preferred over wasting capacity.
                    stage = transition_stage_by_tls[tls_id]  # Current state determines whether a new staged transition is required.
                    current_group = current_group_by_tls[tls_id]  # Current movement is compared with the unsafe entry approach.
                    pending_group = transition_target_by_tls[tls_id]  # A pending unsafe target can be replaced before green begins.

                    if stage in {"yellow", "all_red"} and pending_group == blocked_approach_id:
                        transition_target_by_tls[tls_id] = target_group  # Pending entry release is cancelled before reaching green.
                        update_message_by_tls[tls_id] = f"{tls_id}:{label}:replaced_pending_{blocked_approach_id}_with_{target_group}"
                    elif stage == "green" and current_group == blocked_approach_id:
                        begin_safe_transition(tls_id, target_group, label)  # Active entry green receives yellow and all-red before the safer target.
                    elif stage in {"spillback_hold", "startup_hold"} and target_group == SPILLBACK_HOLD_GROUP:
                        traci.trafficlight.setRedYellowGreenState(tls_id, all_red_state(tls_id))  # Startup or active spillback hold remains explicit in GUI and TraCI state.
                        traci.trafficlight.setPhaseDuration(tls_id, CONTROL_INTERVAL_SEC)
                        transition_stage_by_tls[tls_id] = "spillback_hold"  # A blocked corridor converts generic startup hold into a reportable spillback hold.
                        current_group_by_tls[tls_id] = "spillback_hold"
                        update_message_by_tls[tls_id] = f"{tls_id}:{label}:spillback_hold_maintained"
                    elif stage in {"spillback_hold", "startup_hold"} and target_group != SPILLBACK_HOLD_GROUP:
                        begin_safe_transition(tls_id, target_group, f"{label}_alternative_demand")  # New side-road demand may leave either all-red hold safely.

                    short_road_action_by_tls[tls_id] = f"{label}:blocked={blocked_approach_id}:target={target_group}"  # CSV trace explains the intervention.

                # Railway protection has highest authority, but no road signal changes directly from green to red.
                if rail_state["upper_railway_block_active"]:
                    force_railway_hold(UPPER_RAIL_UPSTREAM_TLS, "upper_rail_upstream_hold")
                    force_clearance_green(UPPER_RAIL_CLEARANCE_TLS, "upper_rail_4lanes_to_east", "upper_rail_downstream_clearance", "railway_downstream_clearance")
                    overridden_tls.update({UPPER_RAIL_UPSTREAM_TLS, UPPER_RAIL_CLEARANCE_TLS})

                if rail_state["lower_railway_block_active"]:
                    force_railway_hold(LOWER_RAIL_UPSTREAM_TLS, "lower_rail_upstream_hold")
                    force_clearance_green(LOWER_RAIL_CLEARANCE_TLS, "lower_rail_5lanes_to_west", "lower_rail_downstream_clearance", "railway_downstream_clearance")
                    overridden_tls.update({LOWER_RAIL_UPSTREAM_TLS, LOWER_RAIL_CLEARANCE_TLS})

                # Coordinate the two road signals around each short railway-crossing corridor.
                # The exit signal is prepared first. The entry movement is permitted only after the
                # exit movement is already green, the exit storage zone is not blocked, and no train
                # protection is active. This prevents a vehicle from being released toward a full
                # six-to-nine-metre link beside the railway.
                for corridor_name, corridor_config in RAIL_CORRIDORS.items():
                    entry_tls = corridor_config["entry_tls"]  # Traffic light before the railway crossing.
                    exit_tls = corridor_config["exit_tls"]  # Traffic light after the railway crossing.
                    entry_approach = corridor_config["entry_approach"]  # Horizontal movement entering the rail-adjacent short link.
                    exit_approach = corridor_config["exit_approach"]  # Horizontal movement clearing the downstream short link.
                    entry_zone = short_zone_metrics[corridor_config["entry_zone"]]  # Storage immediately before the track.
                    exit_zone = short_zone_metrics[corridor_config["exit_zone"]]  # Storage immediately after the track.
                    rail_blocked = bool(rail_state[corridor_config["rail_block_field"]])  # Train protection always outranks road coordination.
                    entry_row = next(row for row in rows_by_tls[entry_tls] if row["approach_id"] == entry_approach)  # Entry demand and fuzzy priority are read from the normal movement row.

                    entry_current_or_pending = (
                        current_group_by_tls[entry_tls] == entry_approach
                        or transition_target_by_tls[entry_tls] == entry_approach
                    )  # An active or scheduled entry movement requires continuous downstream clearance.
                    if current_group_by_tls[entry_tls] == entry_approach and transition_stage_by_tls[entry_tls] == "green":
                        corridor_preclear_pending[corridor_name] = False  # Pre-clearance has completed once the entry movement actually begins.

                    if (
                        not row_has_demand(entry_row)
                        and not entry_zone["busy"]
                        and not exit_zone["busy"]
                        and not entry_current_or_pending
                    ):
                        corridor_preclear_pending[corridor_name] = False  # Empty corridors return both signals to normal fuzzy control.

                    entry_stopped = int(entry_zone["halting_vehicle_count"]) > 0  # Moving vehicles alone do not justify monopolizing the downstream signal.
                    exit_stopped = int(exit_zone["halting_vehicle_count"]) > 0  # A stopped vehicle is a real clearance call; free-flow passage is not.
                    clearance_requested = bool(
                        rail_blocked
                        or exit_zone["blocked"]
                        or entry_stopped
                        or exit_stopped
                        or entry_current_or_pending
                        or corridor_preclear_pending[corridor_name]
                    )  # Clearance responds to stopped/blocked traffic or a coordinated entry release, not every moving detector observation.

                    if clearance_requested and not rail_blocked:
                        force_clearance_green(
                            exit_tls,
                            exit_approach,
                            f"{corridor_name}_short_zone_clearance",
                            "short_zone_clearance",
                        )  # Downstream green is established before upstream traffic may enter.
                        overridden_tls.add(exit_tls)  # Normal fuzzy selection cannot immediately replace the required clearance green.
                        short_road_action_by_tls[exit_tls] = f"{corridor_name}:downstream_clearance_requested"

                    exit_ready = bool(
                        transition_stage_by_tls[exit_tls] == "green"
                        and current_group_by_tls[exit_tls] == exit_approach
                    )  # Entry release waits until the downstream movement is physically green, not merely selected.
                    entry_release_permitted = bool(exit_ready and not exit_zone["blocked"] and not rail_blocked)  # Full downstream storage or a train closes the entry gate.
                    spillback_active = bool(exit_zone["blocked"])  # The latched downstream state is the reportable spillback condition.

                    # Complete a pending pre-clearance handshake as soon as the exit movement becomes
                    # physically green. Waiting for the next ten-second fuzzy review previously kept
                    # the exit signal on the railway movement for hundreds of unnecessary seconds.
                    # Minimum green is still respected at the entry signal, so the improvement does
                    # not reintroduce rapid or unsafe signal changes.
                    if corridor_preclear_pending[corridor_name] and entry_release_permitted:
                        entry_stage = transition_stage_by_tls[entry_tls]  # Current protected stage at the upstream signal.
                        entry_current = current_group_by_tls[entry_tls]  # Movement currently receiving green or an internal hold label.
                        entry_elapsed = max(0, step - green_started_step[entry_tls]) if entry_stage == "green" else 0  # Minimum-green clock applies only to a real green stage.
                        entry_has_demand = row_has_demand(entry_row)  # Empty pre-clear requests are cancelled instead of reserving downstream capacity.

                        if not entry_has_demand and not entry_zone["busy"]:
                            corridor_preclear_pending[corridor_name] = False  # Stale request is removed when no vehicle remains to enter the corridor.
                            short_road_action_by_tls[entry_tls] = f"{corridor_name}:preclear_cancelled_no_entry_demand"
                        elif entry_stage in {"yellow", "all_red"}:
                            transition_target_by_tls[entry_tls] = entry_approach  # Existing protected transition is retargeted to the now-cleared railway entry.
                            corridor_preclear_pending[corridor_name] = False  # Pending status is replaced by an explicit transition target.
                            overridden_tls.add(entry_tls)  # Normal fuzzy selection cannot overwrite the completed handshake this second.
                            selected_approach_by_tls[entry_tls] = entry_approach
                            update_message_by_tls[entry_tls] = f"{entry_tls}:{corridor_name}_preclear_complete_target_pending"
                            short_road_action_by_tls[entry_tls] = f"{corridor_name}:preclear_complete_transition_pending"
                        elif entry_stage != "green" or entry_current in {"railway_hold", "spillback_hold", "startup_hold", ""} or entry_elapsed >= MIN_GREEN_SEC:
                            begin_safe_transition(entry_tls, entry_approach, f"{corridor_name}_downstream_preclear_complete")  # Green-to-entry change still uses yellow and all-red when needed.
                            corridor_preclear_pending[corridor_name] = False  # Explicit transition target now keeps downstream clearance active.
                            overridden_tls.add(entry_tls)  # Later max-green and normal selection branches must not replace the coordinated release.
                            selected_approach_by_tls[entry_tls] = entry_approach
                            short_road_action_by_tls[entry_tls] = f"{corridor_name}:preclear_complete_entry_transition"
                        else:
                            deferred_reason_by_tls[entry_tls] = f"{corridor_name}_preclear_ready_minimum_green:{entry_elapsed}/{MIN_GREEN_SEC}s"  # Entry waits only for the protected minimum green to finish.
                            short_road_action_by_tls[entry_tls] = f"{corridor_name}:preclear_ready_waiting_minimum_green"

                    hard_entry_block = bool(rail_blocked or exit_zone["blocked"])  # Train protection or full downstream storage makes entry physically unsafe.
                    entry_active_or_pending = bool(
                        current_group_by_tls[entry_tls] == entry_approach
                        or transition_target_by_tls[entry_tls] == entry_approach
                    )  # A fail-safe restriction is required if entry is already active before clearance becomes ready.

                    if hard_entry_block:
                        blocked_approach_ids_by_tls[entry_tls].add(entry_approach)  # Hard safety blocks remove the entry movement from every selector.
                        if not rail_blocked:
                            force_spillback_restriction(entry_tls, entry_approach, f"{corridor_name}_entry_hold")
                            if entry_active_or_pending:
                                overridden_tls.add(entry_tls)  # A staged safety intervention owns this traffic light for the current second.
                    elif not entry_release_permitted and entry_active_or_pending:
                        force_spillback_restriction(entry_tls, entry_approach, f"{corridor_name}_preclear_fail_safe")
                        overridden_tls.add(entry_tls)  # Entry cannot remain active while the downstream signal is still preparing clearance.
                    elif corridor_preclear_pending[corridor_name]:
                        short_road_action_by_tls[entry_tls] = f"{corridor_name}:entry_release_ready_after_preclear"
                    elif entry_current_or_pending:
                        short_road_action_by_tls[entry_tls] = f"{corridor_name}:coordinated_entry_release"

                    corridor_fields[f"{corridor_name}_spillback_active"] = spillback_active
                    corridor_fields[f"{corridor_name}_entry_release_permitted"] = entry_release_permitted
                    corridor_fields[f"{corridor_name}_clearance_requested"] = clearance_requested

                # Recount only physically eligible competitors after railway/short-zone filtering. This keeps
                # the CSV evidence consistent when raw detector demand exists on a movement that safety logic
                # has temporarily removed from the successor pool.
                competing_demand_count_by_tls = {
                    tls_id: len(
                        competing_demand_rows(
                            [row for row in tls_rows if row["approach_id"] not in blocked_approach_ids_by_tls[tls_id]],
                            current_group_by_tls[tls_id],
                        )
                    )
                    for tls_id, tls_rows in rows_by_tls.items()
                }

                # Enforce the maximum normal green every simulation second rather than waiting for the next
                # ten-second fuzzy review. This closes the runtime gap that previously allowed a green
                # movement to continue to 54–83 seconds before a conflicting call was reconsidered.
                max_green_handled_tls: set[str] = set()
                for tls_id, tls_rows in rows_by_tls.items():
                    if tls_id in overridden_tls:
                        continue  # Railway protection has higher authority and records its own explicit override reason.
                    if transition_stage_by_tls[tls_id] != "green":
                        continue  # Yellow, all-red, and railway-hold stages have no active normal green to cap.

                    current_approach_id = current_group_by_tls[tls_id]
                    if current_approach_id in {"", "railway_hold", "spillback_hold", "startup_hold"}:
                        continue  # Initialization and all-red hold stages are not normal green intervals.

                    eligible_tls_rows = [
                        row for row in tls_rows
                        if row["approach_id"] not in blocked_approach_ids_by_tls[tls_id]
                    ]  # Unsafe railway-entry movements are excluded from the hard-cap successor pool.
                    green_elapsed = max(0, step - green_started_step[tls_id])
                    if green_elapsed < MAX_CONSECUTIVE_GREEN_SEC:
                        max_green_override_reason_by_tls[tls_id] = ""  # No exception exists while the normal cap has not been reached.
                        continue

                    successor = choose_max_green_successor(eligible_tls_rows, current_approach_id)
                    if successor is None:
                        max_green_override_reason_by_tls[tls_id] = "no_competing_demand"
                        deferred_reason_by_tls[tls_id] = "maximum_green_rest_in_green:no_competing_demand"
                        update_message_by_tls[tls_id] = (
                            f"{tls_id}:maximum_green_{MAX_CONSECUTIVE_GREEN_SEC}s:"
                            "rest_in_green_no_competing_demand"
                        )
                        max_green_handled_tls.add(tls_id)
                        continue  # Resting in green is safer and more efficient than serving an empty movement.

                    successor_id = successor["approach_id"]
                    successor_entry_corridor = next(
                        (
                            (name, config)
                            for name, config in RAIL_CORRIDORS.items()
                            if config["entry_tls"] == tls_id and config["entry_approach"] == successor_id
                        ),
                        None,
                    )  # A hard max-green transfer toward the railway still requires downstream pre-clearance.
                    if successor_entry_corridor is not None:
                        corridor_name, _ = successor_entry_corridor
                        release_field = f"{corridor_name}_entry_release_permitted"
                        if not bool(corridor_fields.get(release_field, False)):
                            corridor_preclear_pending[corridor_name] = True  # Exit clearance begins on the next controller second.
                            corridor_fields[f"{corridor_name}_clearance_requested"] = True  # Runtime evidence records the pre-clear request immediately.
                            max_green_override_reason_by_tls[tls_id] = "short_zone_preclear_wait"
                            deferred_reason_by_tls[tls_id] = f"maximum_green_wait_for_{corridor_name}_downstream_preclear"
                            update_message_by_tls[tls_id] = f"{tls_id}:maximum_green_wait_for_{corridor_name}_preclear"
                            short_road_action_by_tls[tls_id] = f"{corridor_name}:max_green_preclear_wait"
                            max_green_handled_tls.add(tls_id)
                            continue  # Current safe green remains temporarily while the downstream signal is prepared.

                    selected_approach_by_tls[tls_id] = successor_id
                    max_green_cap_active_by_tls[tls_id] = True
                    max_green_override_reason_by_tls[tls_id] = ""
                    begin_safe_transition(tls_id, successor_id, "maximum_green_cap")
                    max_green_handled_tls.add(tls_id)

                # Normal fuzzy selection occurs only at scheduled control reviews and outside active railway overrides.
                for tls_id, tls_rows in rows_by_tls.items():
                    if tls_id in overridden_tls:
                        continue  # Railway command already has authority for the current step.
                    if tls_id in max_green_handled_tls:
                        continue  # The hard cap already switched or intentionally rested in green during this second.
                    if transition_stage_by_tls[tls_id] in {"yellow", "all_red"}:
                        continue  # A transition must finish before a new normal target is considered.
                    if step % CONTROL_INTERVAL_SEC != 0:
                        continue  # Signal priorities remain stable between ten-second reviews.

                    eligible_tls_rows = [
                        row for row in tls_rows
                        if row["approach_id"] not in blocked_approach_ids_by_tls[tls_id]
                    ]  # A short-zone safety hold removes only the unsafe entry movement, not useful side-road service.
                    if not eligible_tls_rows:
                        short_road_action_by_tls[tls_id] = f"{tls_id}:no_eligible_movement_spillback_hold"
                        continue  # An explicit all-red hold already owns the signal when no safe movement exists.

                    selected = choose_with_fairness(eligible_tls_rows)  # Fairness may override fuzzy score among movements that remain physically safe.
                    current_approach_id = current_group_by_tls[tls_id]
                    green_elapsed = max(0, step - green_started_step[tls_id]) if transition_stage_by_tls[tls_id] == "green" else 0
                    competing_queued_rows = [
                        row
                        for row in eligible_tls_rows
                        if row["approach_id"] != current_approach_id and row["queue_length"] > 0
                    ]  # A maximum-green cap is meaningful only when another movement has real queued demand.
                    cap_forces_switch = bool(
                        current_approach_id
                        and current_approach_id not in {"railway_hold", "spillback_hold", "startup_hold"}
                        and green_elapsed >= MAX_CONSECUTIVE_GREEN_SEC
                        and competing_queued_rows
                    )

                    if cap_forces_switch and selected["approach_id"] == current_approach_id:
                        selected = max(
                            competing_queued_rows,
                            key=lambda row: (row["fairness_wait_sec"] >= FAIRNESS_LIMIT_SEC, row["fairness_wait_sec"], float(row["fuzzy_signal_priority_score"])),
                        )  # The cap must transfer service to a queued competitor rather than cycling back to the same movement.

                    selected_approach_id = selected["approach_id"]
                    selected_edges = _split_controlled_edges(selected)
                    selected_approach_by_tls[tls_id] = selected_approach_id

                    selected_entry_corridor = next(
                        (
                            (name, config)
                            for name, config in RAIL_CORRIDORS.items()
                            if config["entry_tls"] == tls_id and config["entry_approach"] == selected_approach_id
                        ),
                        None,
                    )  # Railway-entry green requires a downstream pre-clearance handshake before transition.
                    if selected_entry_corridor is not None:
                        corridor_name, _ = selected_entry_corridor
                        release_field = f"{corridor_name}_entry_release_permitted"
                        if not bool(corridor_fields.get(release_field, False)):
                            corridor_preclear_pending[corridor_name] = True  # The next second prepares exit green without granting entry yet.
                            corridor_fields[f"{corridor_name}_clearance_requested"] = True  # The current CSV row records why the entry switch was deferred.
                            deferred_reason_by_tls[tls_id] = f"{corridor_name}_downstream_preclear_required"
                            update_message_by_tls[tls_id] = f"{tls_id}:switch_deferred_for_{corridor_name}_downstream_preclear"
                            short_road_action_by_tls[tls_id] = f"{corridor_name}:preclear_requested_before_entry"
                            continue  # Entry remains on its current safe movement until the exit signal is physically green.

                    if transition_stage_by_tls[tls_id] == "green" and current_approach_id == selected_approach_id and not cap_forces_switch:
                        duration = max(CONTROL_INTERVAL_SEC, int(selected["green_extension_sec"]))  # Same movement may continue without yellow/all-red cycling.
                        traci.trafficlight.setPhaseDuration(tls_id, duration)
                        last_served_step[selected_approach_id] = step
                        edge_label = "+".join(selected_edges)
                        update_message_by_tls[tls_id] = f"{tls_id}:bounded_extension_for_{selected_approach_id}[{edge_label}]:{duration}s"
                        continue

                    current_row = next((row for row in tls_rows if row["approach_id"] == current_approach_id), None)
                    current_score = float(current_row["fuzzy_signal_priority_score"]) if current_row else 0.0
                    selected_score = float(selected["fuzzy_signal_priority_score"])
                    urgent_action = selected["signal_action"] in {"fairness_priority_green", "bus_priority_green"}  # Urgent demand bypasses score hysteresis but not minimum green.
                    minimum_green_satisfied = current_approach_id in {"", "railway_hold", "spillback_hold", "startup_hold"} or green_elapsed >= MIN_GREEN_SEC
                    margin_satisfied = selected_score >= current_score + SWITCH_PRIORITY_MARGIN

                    if not minimum_green_satisfied:
                        deferred_reason_by_tls[tls_id] = f"minimum_green_active:{green_elapsed}/{MIN_GREEN_SEC}s"
                        update_message_by_tls[tls_id] = f"{tls_id}:switch_deferred_minimum_green_to_{selected_approach_id}"
                        continue

                    if not cap_forces_switch and not urgent_action and current_row is not None and not margin_satisfied:
                        deferred_reason_by_tls[tls_id] = f"hysteresis_margin_not_met:{selected_score:.2f}<{current_score:.2f}+{SWITCH_PRIORITY_MARGIN:.2f}"
                        update_message_by_tls[tls_id] = f"{tls_id}:switch_deferred_hysteresis_to_{selected_approach_id}"
                        continue

                    switch_reason = "maximum_green_cap" if cap_forces_switch else ("urgent_priority" if urgent_action else "priority_margin")
                    begin_safe_transition(tls_id, selected_approach_id, switch_reason)  # Every incompatible normal switch receives yellow then all red.

                # Recalculate release permission from the *final* TLS states after railway overrides,
                # spillback restrictions, max-green checks, and normal fuzzy selection have all run.
                # Without this final pass, a downstream signal could begin yellow later in the same
                # second while the earlier corridor snapshot still reported release permission.
                for corridor_name, corridor_config in RAIL_CORRIDORS.items():
                    entry_tls = corridor_config["entry_tls"]  # Upstream signal controlling traffic toward the railway.
                    exit_tls = corridor_config["exit_tls"]  # Downstream signal that must clear the short exit zone.
                    entry_approach = corridor_config["entry_approach"]  # Movement entering the track-adjacent storage area.
                    exit_approach = corridor_config["exit_approach"]  # Movement clearing traffic away from the track.
                    exit_zone = short_zone_metrics[corridor_config["exit_zone"]]  # Final release still depends on measured downstream storage.
                    rail_blocked = bool(rail_state[corridor_config["rail_block_field"]])  # An active train always cancels road entry permission.
                    exit_ready_final = bool(
                        transition_stage_by_tls[exit_tls] == "green"
                        and current_group_by_tls[exit_tls] == exit_approach
                    )  # Pending or yellow exit states do not count as usable downstream clearance.
                    release_final = bool(exit_ready_final and not exit_zone["blocked"] and not rail_blocked)
                    corridor_fields[f"{corridor_name}_entry_release_permitted"] = release_final  # CSV now matches the physical state at the end of this control second.

                    entry_physically_green = bool(
                        transition_stage_by_tls[entry_tls] == "green"
                        and current_group_by_tls[entry_tls] == entry_approach
                    )  # Runtime assertion protects against future code changes that bypass corridor coordination.
                    if entry_physically_green and not release_final:
                        raise RuntimeError(
                            f"Unsafe {corridor_name} corridor state at step {step}: "
                            "entry movement is green without downstream clearance permission."
                        )

                for row in row_buffer:  # Raw evidence is written only after every signal command for the step has been decided.
                    row.update(corridor_fields)  # Repeated corridor state keeps each CSV row independently interpretable.
                    if row["controlled_approach"]:
                        tls_id = row["tls_id"]
                        row["selected_for_tls"] = selected_approach_by_tls.get(tls_id, "")
                        row["traffic_light_update"] = update_message_by_tls.get(tls_id, "not_updated")
                        row["tls_transition_stage"] = transition_stage_by_tls.get(tls_id, "")
                        row["tls_current_group"] = current_group_by_tls.get(tls_id, "")
                        row["tls_transition_target"] = transition_target_by_tls.get(tls_id, "")
                        row["green_elapsed_sec"] = max(0, step - green_started_step[tls_id]) if transition_stage_by_tls.get(tls_id) == "green" else 0
                        row["switch_deferred_reason"] = deferred_reason_by_tls.get(tls_id, "")
                        row["max_green_limit_sec"] = MAX_CONSECUTIVE_GREEN_SEC
                        row["max_green_cap_active"] = max_green_cap_active_by_tls.get(tls_id, False)
                        row["max_green_override_reason"] = max_green_override_reason_by_tls.get(tls_id, "")
                        row["competing_demand_count"] = competing_demand_count_by_tls.get(tls_id, 0)
                        row["short_road_control_action"] = short_road_action_by_tls.get(tls_id, "none")
                    else:
                        row["selected_for_tls"] = ""
                        row["traffic_light_update"] = "not_signal_controlled"
                        row["tls_transition_stage"] = "not_applicable"
                        row["tls_current_group"] = ""
                        row["tls_transition_target"] = ""
                        row["green_elapsed_sec"] = 0
                        row["switch_deferred_reason"] = ""
                        row["max_green_limit_sec"] = MAX_CONSECUTIVE_GREEN_SEC
                        row["max_green_cap_active"] = False
                        row["max_green_override_reason"] = "not_applicable"
                        row["competing_demand_count"] = 0
                        row["short_road_control_action"] = "not_applicable"
                    writer.writerow(row)

                step += 1
                if step == 1 or step % progress_interval == 0 or step == SIMULATION_MAX_STEPS:
                    elapsed_sec = time.perf_counter() - wall_clock_started  # Includes fuzzy inference, protected transitions, TraCI reads, and CSV writes.
                    active_vehicles = traci.vehicle.getIDCount()  # Active road and rail users demonstrate continued SUMO advancement.
                    expected_vehicles = traci.simulation.getMinExpectedNumber()  # Includes active and pending demand under congested insertion conditions.
                    print(
                        f"[Fuzzy] step {step}/{SIMULATION_MAX_STEPS} | active={active_vehicles} | expected={expected_vehicles} | elapsed={elapsed_sec:.1f}s",
                        flush=True,
                    )  # Forced flushing keeps progress visible when the runner is invoked by the parent pipeline.

        remaining = traci.simulation.getMinExpectedNumber()  # Remaining vehicles reveal whether the one-hour demand exceeds discharge capacity.
    finally:
        traci.close()  # SUMO closes even if detector IDs, routes, or traffic-light commands raise an exception.

    print(f"Fuzzy-control output created: {FUZZY_OUTPUT}")  # Terminal confirms the exact adaptive evidence file.
    print(f"Fuzzy control stopped at step {step} / {SIMULATION_MAX_STEPS}; remaining vehicles: {remaining}")  # Completion trace supports reproducibility.


if __name__ == "__main__":  # Supports `python -m src.simulation.run_asok_makkasan_fuzzy_control` from the project root.
    main()
