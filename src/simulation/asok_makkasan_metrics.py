"""
TraCI metric collection for the final Asok–Makkasan SUMO scenario.

Presentation role
-----------------
This module converts low-level SUMO detector and vehicle values into assignment-ready fuzzy
inputs: queue length, waiting time, pedestrian demand, bus priority, and congestion level.
The same functions are imported by both baseline and fuzzy runners so measurement logic remains
identical. Equal measurement logic is essential because only signal-control behavior should differ
between baseline and fuzzy experiments.

Important modeling rule
-----------------------
A two-lane bidirectional road is represented by two opposing one-lane SUMO edges. Detector values
from both directions are aggregated into one movement-group record when both compatible directions
receive green together. Queue pressure divides total queued vehicles by total incoming lane count,
preventing a five-lane road and a one-lane road from being interpreted as equally congested merely
because both contain the same number of queued vehicles.
"""

from __future__ import annotations  # Enables modern type hints without runtime forward-reference issues.

import math  # Ceiling calculations convert blocked-lane ratios into conservative lane-count thresholds.

import traci  # TraCI provides live SUMO detector, vehicle, lane, and traffic-light values.

from src.simulation.asok_makkasan_config import (  # Centralized constants prevent baseline/fuzzy measurement differences.
    FREE_FLOW_SPEED_MPS,
    RAIL_CROSSING_IDS,
    SHORT_RAIL_ZONES,
    SHORT_ZONE_BLOCKED_LANE_RATIO,
    SHORT_ZONE_LANE_BLOCK_JAM_RATIO,
    SHORT_ZONE_LANE_BLOCK_OCCUPANCY_PCT,
    SHORT_ZONE_MEAN_BLOCK_OCCUPANCY_PCT,
    SHORT_ZONE_MEAN_RELEASE_OCCUPANCY_PCT,
    SHORT_ZONE_RELEASED_LANE_RATIO,
    TRAIN_CLEARANCE_DISTANCE_M,
    TRAIN_WARNING_DISTANCE_M,
)


def safe_average(values: list[float]) -> float:
    """Return an arithmetic mean or zero when no valid observations exist."""

    return sum(values) / len(values) if values else 0.0  # Empty detectors produce zero instead of division-by-zero errors.


def congestion_from_speed(vehicle_count: int, mean_speed_mps: float) -> float:
    """Convert speed reduction into a bounded congestion score from zero to one."""

    if vehicle_count <= 0:  # No detected vehicle means no observed congestion rather than artificial maximum congestion.
        return 0.0
    usable_speed = max(mean_speed_mps, 0.0)  # Negative detector values represent unavailable data and are clamped before normalization.
    return 1.0 - min(usable_speed / FREE_FLOW_SPEED_MPS, 1.0)  # Zero speed maps to 1.0; free-flow speed or above maps to 0.0.


def collect_approach_metrics(approach_id: str, config: dict) -> dict:
    """
    Aggregate E2 detectors and direct lane monitors assigned to one movement group.

    Standard approaches use lane-area detectors because E2 output provides queue length in vehicles.
    The four 0.2 m connectors between the tightly grouped junctions are too short for a normal E2
    detector. Those connectors are therefore read directly with TraCI lane variables. A halting
    vehicle on a direct lane monitor contributes one queued vehicle, which is a transparent and
    conservative approximation for a connector that has effectively no storage capacity.
    """

    vehicle_ids: set[str] = set()  # A set prevents duplicate counting when detector regions touch.
    queue_lengths: list[float] = []  # E2 jam lengths and direct-lane halting counts share vehicle units.
    halting_counts: list[float] = []  # Total stopped traffic supports reporting and bus-priority checks.
    speed_values: list[float] = []  # Only valid nonnegative speed samples contribute to the mean.

    detector_ids = list(config.get("detectors", []))  # Normal E2 measurement sources may be empty for a short connector.
    lane_monitor_ids = list(config.get("lane_monitors", []))  # Direct lane sources are used only where an E2 detector would spill over.

    for detector_id in detector_ids:
        detector_vehicle_ids = traci.lanearea.getLastStepVehicleIDs(detector_id)  # Vehicles currently overlapping the E2 detector area.
        vehicle_ids.update(detector_vehicle_ids)  # Union operation preserves unique vehicle counts across lanes.
        queue_lengths.append(float(traci.lanearea.getJamLengthVehicle(detector_id)))  # SUMO E2 queue length is already expressed in vehicles.
        halting_counts.append(float(traci.lanearea.getLastStepHaltingNumber(detector_id)))  # Halting threshold comes from the E2 definition.
        detector_speed = float(traci.lanearea.getLastStepMeanSpeed(detector_id))  # Detector speed is returned in metres per second.
        if detector_speed >= 0:
            speed_values.append(detector_speed)  # Empty-detector sentinel values are excluded from the average.

    for lane_id in lane_monitor_ids:
        lane_vehicle_ids = traci.lane.getLastStepVehicleIDs(lane_id)  # Direct lane retrieval remains confined to the exact short connector.
        vehicle_ids.update(lane_vehicle_ids)  # A vehicle is counted once even if it is also seen by another source during a boundary transition.
        lane_halting = float(traci.lane.getLastStepHaltingNumber(lane_id))  # No-storage connectors use stopped vehicles as their queue approximation.
        queue_lengths.append(lane_halting)  # One stopped vehicle on a 0.2 m connector is already operationally important.
        halting_counts.append(lane_halting)  # The same value is retained for descriptive validation.
        lane_speed = float(traci.lane.getLastStepMeanSpeed(lane_id))  # Direct lane mean speed uses the same m/s unit as E2 speed.
        if lane_speed >= 0:
            speed_values.append(lane_speed)  # Only valid speed observations contribute to the group mean.

    waiting_by_vehicle = {
        vehicle_id: float(traci.vehicle.getWaitingTime(vehicle_id))
        for vehicle_id in vehicle_ids
    }  # One waiting-time TraCI call per observed vehicle avoids reading the same value twice during bus-priority evaluation.
    waiting_values = list(waiting_by_vehicle.values())  # The cached values preserve the original average-waiting KPI definition.

    bus_priority = int(
        any(
            vehicle_id.startswith(("buses_", "bus_")) and waiting_time >= 5
            for vehicle_id, waiting_time in waiting_by_vehicle.items()
        )
    )  # Route-file bus flow IDs are deterministic, so ID-prefix filtering avoids one vehicle-class TraCI round trip for every detected road user.

    vehicle_count = len(vehicle_ids)  # Unique observed vehicles across E2 and direct-lane sources.
    mean_speed_mps = safe_average(speed_values)  # Empty movement groups receive zero while congestion checks vehicle_count.
    queue_length = sum(queue_lengths)  # Total queued vehicles across all represented lanes.
    lane_count = int(config["lane_count"])  # Physical incoming-lane count normalizes queue pressure.
    controlled_edges = list(config.get("controlled_edges", []))  # Actual incoming edges that receive green together.

    return {
        "approach_id": approach_id,  # Stable identifier used in summaries and figure labels.
        "edge_id": config["edge_id"],  # Canonical edge or grouped-movement label.
        "controlled_edge_ids": "|".join(controlled_edges),  # Actual edges remain traceable in raw evidence.
        "tls_id": config["tls_id"],  # Empty only for the uncontrolled slip road.
        "controlled_approach": bool(config["controlled"]),  # Determines inclusion in controller-wide KPI claims.
        "rail_group": config["rail_group"],  # Upper, lower, or none for railway overrides.
        "lane_count": lane_count,  # Denominator for queue-pressure normalization.
        "detector_count": len(detector_ids) + len(lane_monitor_ids),  # Quality-control count includes both measurement source types.
        "measurement_source": "e2+lane" if detector_ids and lane_monitor_ids else ("lane" if lane_monitor_ids else "e2"),  # CSV field explains how the movement was measured.
        "vehicle_count": vehicle_count,  # Current unique vehicle occupancy in the monitored approach region.
        "halting_vehicle_count": round(sum(halting_counts), 3),  # Total stopped or near-stopped vehicles.
        "queue_length": round(queue_length, 3),  # Direct fuzzy queue input in vehicle units.
        "queue_pressure": round(queue_length / max(lane_count, 1), 3),  # Lane-normalized queue supports fair comparison across widths.
        "mean_speed_kmh": round(mean_speed_mps * 3.6, 3),  # Human-readable speed for tables and charts.
        "waiting_time_sec": round(safe_average(waiting_values), 3),  # Average current waiting time of observed vehicles.
        "congestion_level": round(congestion_from_speed(vehicle_count, mean_speed_mps), 3),  # Bounded 0–1 fuzzy congestion input.
        "bus_priority": bus_priority,  # One means a delayed bus is currently present.
    }


def collect_short_zone_metrics(zone_id: str, zone_config: dict) -> dict:
    """Read one short railway-adjacent storage zone and derive block/release calls.

    A moving vehicle may occupy most of a six-to-nine-metre detector without representing gridlock.
    The lane-block rule therefore requires either a stopped vehicle at high occupancy or a jam that
    covers most of the detector. Zone-level protection activates only when at least half of the lanes
    are blocked, or when average occupancy is high while stopped traffic is present.
    """

    occupancies: list[float] = []  # Percentage occupancy is collected independently for every lane.
    jam_ratios: list[float] = []  # Jam length is normalized by detector length so unequal short lanes remain comparable.
    halting_counts: list[int] = []  # Stopped vehicles distinguish a queue from a moving platoon.
    vehicle_ids: set[str] = set()  # Unique IDs support a transparent zone vehicle count.
    blocked_lanes = 0  # Lane-level blocked calls are aggregated into the zone ratio.

    for detector_id in zone_config["detectors"]:
        detector_length = max(float(traci.lanearea.getLength(detector_id)), 0.1)  # A positive floor prevents division by zero on malformed geometry.
        occupancy = max(0.0, float(traci.lanearea.getLastStepOccupancy(detector_id)))  # TraCI returns occupancy as a percentage.
        jam_length_m = max(0.0, float(traci.lanearea.getJamLengthMeters(detector_id)))  # Jam length includes vehicle gaps.
        jam_ratio = min(jam_length_m / detector_length, 1.0)  # Values above the detector length are capped for interpretable ratios.
        halting = int(traci.lanearea.getLastStepHaltingNumber(detector_id))  # Stopped vehicles are read for the same one-second step.

        occupancies.append(occupancy)  # Per-lane values later produce mean and maximum summaries.
        jam_ratios.append(jam_ratio)  # Normalized jam coverage supports short edges of different lengths.
        halting_counts.append(halting)  # Total halting traffic is retained for CSV evidence.
        vehicle_ids.update(traci.lanearea.getLastStepVehicleIDs(detector_id))  # A vehicle is counted once across the zone.

        lane_blocked = (
            occupancy >= SHORT_ZONE_LANE_BLOCK_OCCUPANCY_PCT and halting > 0
        ) or jam_ratio >= SHORT_ZONE_LANE_BLOCK_JAM_RATIO  # Moving high-occupancy traffic alone does not block the lane.
        blocked_lanes += int(lane_blocked)  # Boolean-to-integer conversion supports a simple blocked-lane ratio.

    detector_count = len(zone_config["detectors"])  # Every configured short-zone lane must have one E2 detector.
    blocked_lane_ratio = blocked_lanes / max(detector_count, 1)  # Zero-detector protection keeps malformed input from crashing silently.
    mean_occupancy = safe_average(occupancies)  # Average occupancy prevents one busy lane from closing a wide multi-lane zone.
    halting_total = sum(halting_counts)  # Total stopped traffic provides the second half of the occupancy block rule.
    minimum_halting_for_mean_block = max(1, math.ceil(detector_count / 2))  # Half the lanes must contain stopped traffic for the mean-occupancy trigger.

    block_call = (
        blocked_lane_ratio >= SHORT_ZONE_BLOCKED_LANE_RATIO
        or (mean_occupancy >= SHORT_ZONE_MEAN_BLOCK_OCCUPANCY_PCT and halting_total >= minimum_halting_for_mean_block)
    )  # Either widespread lane blocking or widespread stopped occupancy closes the entry release.
    release_call = (
        blocked_lane_ratio <= SHORT_ZONE_RELEASED_LANE_RATIO
        and mean_occupancy <= SHORT_ZONE_MEAN_RELEASE_OCCUPANCY_PCT
        and halting_total == 0
    )  # A separate lower threshold prevents rapid chatter around the block boundary.

    return {
        "zone_id": zone_id,  # Stable key used by corridor configuration and CSV flattening.
        "corridor": zone_config["corridor"],  # Upper or lower railway-crossing corridor.
        "role": zone_config["role"],  # Entry zone lies before the track; exit zone lies after it.
        "edge_id": zone_config["edge_id"],  # Plain-XML edge represented by the detector group.
        "mean_occupancy_pct": round(mean_occupancy, 3),  # Average occupied detector percentage across lanes.
        "max_occupancy_pct": round(max(occupancies, default=0.0), 3),  # Highest lane occupancy assists detailed debugging.
        "vehicle_count": len(vehicle_ids),  # Unique road vehicles currently touching the zone.
        "halting_vehicle_count": halting_total,  # Stopped vehicles currently inside the limited storage area.
        "blocked_lane_ratio": round(blocked_lane_ratio, 3),  # Fraction of lanes assessed as blocked.
        "mean_jam_ratio": round(safe_average(jam_ratios), 3),  # Average jam coverage relative to detector length.
        "block_call": bool(block_call),  # Instantaneous request to set the stateful spillback latch.
        "release_call": bool(release_call),  # Instantaneous request to clear the latch after the zone empties.
        "busy": bool(vehicle_ids) or halting_total > 0,  # Busy zones request downstream clearance even before they become fully blocked.
    }


def collect_all_short_zone_metrics() -> dict[str, dict]:
    """Collect the four railway-adjacent short zones once per simulation second."""

    return {
        zone_id: collect_short_zone_metrics(zone_id, zone_config)
        for zone_id, zone_config in SHORT_RAIL_ZONES.items()
    }  # One shared snapshot is reused by every approach row and controller decision.


def update_short_zone_latches(zone_metrics: dict[str, dict], latched: dict[str, bool]) -> dict[str, bool]:
    """Apply hysteresis so short-zone blocking does not oscillate around a threshold."""

    for zone_id, metrics in zone_metrics.items():
        currently_blocked = bool(latched.get(zone_id, False))  # Missing state defaults to unblocked during initialization.
        if currently_blocked and metrics["release_call"]:
            latched[zone_id] = False  # Release requires low occupancy, few blocked lanes, and zero stopped vehicles.
        elif not currently_blocked and metrics["block_call"]:
            latched[zone_id] = True  # A widespread stopped queue activates the protective hold.
        metrics["blocked"] = bool(latched.get(zone_id, False))  # The latched state is written back for control and CSV output.
    return latched  # The same mutable dictionary is returned for explicit call-site readability.


def flatten_short_zone_metrics(zone_metrics: dict[str, dict]) -> dict:
    """Convert nested zone data into stable repeated CSV columns."""

    flattened: dict[str, object] = {}  # Flat columns are easier to inspect in Excel, Athena, and dashboard tools.
    for zone_id, metrics in zone_metrics.items():
        flattened[f"{zone_id}_mean_occupancy_pct"] = metrics["mean_occupancy_pct"]
        flattened[f"{zone_id}_vehicle_count"] = metrics["vehicle_count"]
        flattened[f"{zone_id}_halting_vehicle_count"] = metrics["halting_vehicle_count"]
        flattened[f"{zone_id}_blocked_lane_ratio"] = metrics["blocked_lane_ratio"]
        flattened[f"{zone_id}_blocked"] = metrics.get("blocked", metrics["block_call"])
    return flattened  # Baseline and fuzzy runners append exactly the same zone schema.


def pedestrian_demand(step: int, approach_id: str) -> int:
    """
    Generate reproducible pedestrian-demand episodes for controlled experimentation.

    Field pedestrian counts were not available in the original AWS dataset. Deterministic demand
    windows make the required fuzzy input testable without presenting simulated values as measured
    Bangkok observations. Report wording should identify this field as scenario-generated demand.
    """

    if 600 <= step < 900 and "east" in approach_id:  # Morning-style demand episode near east-side movements.
        return 26
    if 1500 <= step < 1800 and "west" in approach_id:  # Mid-experiment demand episode near west-side movements.
        return 22
    if 2520 <= step < 2760 and "rail" in approach_id:  # Crossing-area demand episode tests interaction with railway protection.
        return 18
    return 8  # Low background demand avoids a permanently zero pedestrian input.


def _train_near_upper_crossing(vehicle_id: str, edge_id: str) -> bool:
    """Return True while a train approaches, occupies, or clears the upper road crossing."""

    lane_position = float(traci.vehicle.getLanePosition(vehicle_id))  # Distance already traveled on the current rail lane.
    if edge_id == "rail_north_to_upper":
        edge_length = float(traci.lane.getLength(traci.vehicle.getLaneID(vehicle_id)))  # Remaining distance determines early warning activation.
        return edge_length - lane_position <= TRAIN_WARNING_DISTANCE_M
    if edge_id in {"rail_upper_to_lower", "rail_lower_to_upper"}:
        return True  # Train on the central railway segment is relevant to both road crossings.
    if edge_id == "rail_upper_to_north":
        return lane_position <= TRAIN_CLEARANCE_DISTANCE_M  # Protection remains active until the train rear clears the upper crossing.
    return False


def _train_near_lower_crossing(vehicle_id: str, edge_id: str) -> bool:
    """Return True while a train approaches, occupies, or clears the lower road crossing."""

    lane_position = float(traci.vehicle.getLanePosition(vehicle_id))
    if edge_id == "rail_south_to_lower":
        edge_length = float(traci.lane.getLength(traci.vehicle.getLaneID(vehicle_id)))
        return edge_length - lane_position <= TRAIN_WARNING_DISTANCE_M
    if edge_id in {"rail_upper_to_lower", "rail_lower_to_upper"}:
        return True
    if edge_id == "rail_lower_to_south":
        return lane_position <= TRAIN_CLEARANCE_DISTANCE_M
    return False


def railway_state() -> dict:
    """
    Read train proximity and automatic SUMO rail-crossing signal states.

    The returned upper/lower flags drive safety overrides in the fuzzy runner and are recorded in
    both experiment CSV files. Recording the raw crossing state makes every railway intervention
    auditable during result review.
    """

    upper_train_ids: set[str] = set()  # Trains relevant to the upper road crossing.
    lower_train_ids: set[str] = set()  # Trains relevant to the lower road crossing.

    for vehicle_id in traci.vehicle.getIDList():
        if not vehicle_id.startswith("train_"):
            continue  # Deterministic train IDs avoid an expensive vehicle-class TraCI query for every active road vehicle on every simulation second.
        edge_id = traci.vehicle.getRoadID(vehicle_id)  # Current rail edge determines crossing proximity after the inexpensive local ID filter.
        if _train_near_upper_crossing(vehicle_id, edge_id):
            upper_train_ids.add(vehicle_id)
        if _train_near_lower_crossing(vehicle_id, edge_id):
            lower_train_ids.add(vehicle_id)

    crossing_states: dict[str, str] = {}  # Stores SUMO red/yellow/green strings for each automatic railway crossing.
    for crossing_id in RAIL_CROSSING_IDS:
        try:
            crossing_states[crossing_id] = traci.trafficlight.getRedYellowGreenState(crossing_id)  # Direct evidence of automatic gate/signal behavior.
        except traci.TraCIException:
            crossing_states[crossing_id] = "unavailable"  # Explicit unavailable value prevents silent assumptions when a crossing signal cannot be read.

    upper_state = crossing_states.get("rail_upper_crossing", "unavailable")
    lower_state = crossing_states.get("rail_lower_crossing", "unavailable")
    upper_signal_block = upper_state != "unavailable" and "r" in upper_state.lower() and "g" not in upper_state.lower()  # Fully red road state indicates closure.
    lower_signal_block = lower_state != "unavailable" and "r" in lower_state.lower() and "g" not in lower_state.lower()

    upper_active = bool(upper_train_ids) or upper_signal_block  # Either detected train proximity or SUMO crossing closure activates protection.
    lower_active = bool(lower_train_ids) or lower_signal_block

    return {
        "train_count_near_crossing": len(upper_train_ids | lower_train_ids),  # Unique train count across both crossing zones.
        "upper_railway_block_active": upper_active,  # Upper-road safety override input.
        "lower_railway_block_active": lower_active,  # Lower-road safety override input.
        "railway_block_active": upper_active or lower_active,  # Network-level safety status for reporting.
        "upper_rail_crossing_state": upper_state,  # Raw upper automatic crossing state.
        "lower_rail_crossing_state": lower_state,  # Raw lower automatic crossing state.
        "rail_crossing_state": f"upper={upper_state}|lower={lower_state}",  # Compact combined trace for CSV inspection.
    }


def railway_block_for_approach(rail_group: str, state: dict) -> bool:
    """Apply a railway safety flag only to movement groups associated with the affected crossing."""

    if rail_group == "upper":
        return bool(state["upper_railway_block_active"])  # Upper road receives protection without unnecessarily stopping unrelated lower movements.
    if rail_group == "lower":
        return bool(state["lower_railway_block_active"])  # Lower road receives protection independently.
    return False  # Side roads and the slip lane do not receive a direct railway fuzzy input.
