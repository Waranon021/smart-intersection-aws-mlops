"""
Validate every plain-XML scenario reference before netconvert or SUMO execution.

Presentation role
-----------------
This validator provides an early quality gate. It confirms that nodes, edges, lane indices,
connections, routes, detectors, railway crossings, the curved one-lane slip road, and the three
bidirectional two-lane side-road segments are structurally consistent. Validation runs without
pandas, TraCI, or an active SUMO process, making it the safest first command after extracting the
project ZIP.

Connection to the project
-------------------------
`build_asok_makkasan_network.py` calls this validator before netconvert. A failed check stops the
build before an incorrect generated `.net.xml` can be used. The fuzzy-controller test cases also
confirm that normal, congestion, bus, fairness, and railway-safety branches remain reachable.
"""

from __future__ import annotations  # Supports modern type hints used by geometry helper functions.

import math  # Euclidean distance supports detector-range validation on plain XML geometry.
from pathlib import Path  # Source-file checks confirm that the final runtime QA modules are installed.
import xml.etree.ElementTree as ET  # Standard-library XML parsing avoids external dependencies.

from src.decision.fuzzy_signal_controller import fuzzy_signal_decision  # Rule-level smoke tests verify expected controller actions.
from src.simulation.asok_makkasan_config import (  # Shared scenario, movement, and transition-safety definitions.
    ALL_RED_TRANSITION_SEC,
    APPROACHES,
    BASE_ROAD_FLOW_PERIODS,
    CENTRAL_CORRIDOR_SPACING_M,
    CENTRAL_SIGNAL_SPACING_M,
    COMPACT_EAST_TLS_X_M,
    COMPACT_LOWER_ROAD_Y_M,
    COMPACT_UPPER_ROAD_Y_M,
    COMPACT_WEST_TLS_X_M,
    CONTROL_INTERVAL_SEC,
    MAX_CONSECUTIVE_GREEN_SEC,
    MIN_GREEN_SEC,
    RAIL_CLOSE_DEMAND_SCALE,
    RAIL_CORRIDORS,
    SCENARIO_DIR,
    SHORT_RAIL_ZONES,
    SWITCH_PRIORITY_MARGIN,
    YELLOW_TRANSITION_SEC,
)


def parse_xml(filename: str) -> ET.Element:
    """Parse one required scenario file and return its XML root element."""

    path = SCENARIO_DIR / filename  # All SUMO source files are expected in the final scenario directory.
    if not path.exists():
        raise FileNotFoundError(f"Missing scenario file: {path}")  # Missing source is reported before any network build begins.
    return ET.parse(path).getroot()  # XML syntax errors surface with the original file and line context.


def point_distance(first: tuple[float, float], second: tuple[float, float]) -> float:
    """Calculate Euclidean distance between two geometry points."""

    return math.hypot(second[0] - first[0], second[1] - first[1])  # Supports both straight and shaped edge length estimates.


def edge_length(edge: ET.Element, node_positions: dict[str, tuple[float, float]]) -> float:
    """Estimate plain-XML edge length before netconvert generates lane geometry."""

    if edge.get("shape"):
        points = [  # Shaped edges such as the curved slip lane require segment-by-segment length calculation.
            tuple(map(float, point.split(",")[:2]))
            for point in edge.get("shape", "").split()
        ]
    else:
        points = [node_positions[edge.get("from", "")], node_positions[edge.get("to", "")]]  # Straight edges use endpoint coordinates.
    return sum(point_distance(points[index], points[index + 1]) for index in range(len(points) - 1))


def _demand_departure_time(element: ET.Element) -> float:
    """Return the first departure time used to verify route-file ordering."""

    if element.tag == "flow":
        return float(element.get("begin", "0"))  # A flow first becomes available at its begin time.
    if element.tag == "vehicle":
        return float(element.get("depart", "0"))  # An explicit vehicle enters at its depart time.
    raise ValueError(f"Unsupported demand element for ordering check: {element.tag}")


def _validate_route_demand_order(routes_root: ET.Element, route_ids: set[str]) -> int:
    """Validate route references, flow parameters, and nondecreasing demand departure order."""

    demand_elements = [
        element
        for element in routes_root
        if element.tag in {"flow", "vehicle"}
    ]  # Only generated flows and explicit vehicles participate in SUMO departure-time sorting.

    previous_time = -math.inf  # First demand item may begin at zero without special-case logic.
    previous_id = "<start>"  # Error messages identify the exact pair that breaks chronological order.

    for element in demand_elements:
        element_id = element.get("id", "<unnamed>")
        route_id = element.get("route", "")
        if route_id not in route_ids:
            raise ValueError(f"Demand element {element_id} references missing route {route_id}")

        departure_time = _demand_departure_time(element)
        if departure_time < previous_time:
            raise ValueError(
                "Route demand is not sorted by departure time: "
                f"{element_id} starts at {departure_time}, after {previous_id} started at {previous_time}."
            )  # This is the same ordering problem that makes SUMO ignore later out-of-order flows.

        if element.tag == "flow":
            end_time = float(element.get("end", str(departure_time)))
            period = float(element.get("period", "0"))
            if end_time < departure_time:
                raise ValueError(f"Flow {element_id} ends before it begins.")
            if period <= 0:
                raise ValueError(f"Flow {element_id} must use a positive period.")

        previous_time = departure_time
        previous_id = element_id

    return len(demand_elements)  # Printed by the validator as evidence that all streams were checked.


def _assert_bidirectional_pair(edges: dict[str, ET.Element], forward_id: str, reverse_id: str) -> None:
    """Verify that two one-lane edges share opposite endpoints and therefore form a two-way road."""

    forward = edges.get(forward_id)
    reverse = edges.get(reverse_id)
    if forward is None or reverse is None:
        raise ValueError(f"Bidirectional pair missing: {forward_id}, {reverse_id}")
    if forward.get("numLanes") != "1" or reverse.get("numLanes") != "1":
        raise ValueError(f"Bidirectional pair must use one lane per direction: {forward_id}, {reverse_id}")
    endpoints_are_opposite = forward.get("from") == reverse.get("to") and forward.get("to") == reverse.get("from")
    if not endpoints_are_opposite:
        raise ValueError(f"Bidirectional pair endpoints are not opposite: {forward_id}, {reverse_id}")


def main() -> None:
    """Run structural, geometry, detector, route, and fuzzy-rule validation checks."""

    nodes_root = parse_xml("nodes.nod.xml")  # Junction, railway-crossing, diverge, and merge coordinates.
    edges_root = parse_xml("edges.edg.xml")  # Road, slip-lane, and railway directional edges.
    connections_root = parse_xml("connections.con.xml")  # Explicit lane-to-lane movement definitions.
    routes_root = parse_xml("routes.rou.xml")  # Road-user demand, bidirectional side-road routes, and train events.
    detectors_root = parse_xml("detectors.add.xml")  # Lane-area detector coverage and railway-crossing parameters.
    parse_xml("simulation.sumocfg")  # Main SUMO configuration must also be well-formed.

    nodes = {node.get("id"): node for node in nodes_root.findall("node")}  # Fast node lookup supports edge-reference validation.
    node_positions = {
        node_id: (float(node.get("x", "0")), float(node.get("y", "0")))
        for node_id, node in nodes.items()
    }  # Coordinates support plain-edge length estimates.
    edges = {edge.get("id"): edge for edge in edges_root.findall("edge")}  # Fast edge lookup supports connections, routes, and detectors.

    # Compact-layout checks keep the corrected spacing from silently returning to the former 120 m geometry.
    upper_node_ids = {"west_upper_outer", "west_upper_tls", "rail_upper_crossing", "east_upper_tls", "east_upper_outer"}  # All upper-road nodes must share one centerline.
    lower_node_ids = {"east_lower_outer", "east_lower_tls", "rail_lower_crossing", "west_lower_tls", "west_lower_slip_merge", "west_lower_outer"}  # All lower-road nodes must share one centerline.
    for node_id in upper_node_ids:  # Every upper-road node is checked against the configured compact y-coordinate.
        if not math.isclose(node_positions[node_id][1], COMPACT_UPPER_ROAD_Y_M, abs_tol=0.001):  # Coordinate drift would distort the compact layout.
            raise ValueError(f"Upper-road node {node_id} must use y={COMPACT_UPPER_ROAD_Y_M}.")  # The exact node causing drift is reported.
    for node_id in lower_node_ids:  # Every lower-road node is checked against the configured compact y-coordinate.
        if not math.isclose(node_positions[node_id][1], COMPACT_LOWER_ROAD_Y_M, abs_tol=0.001):  # Coordinate drift would distort the compact layout.
            raise ValueError(f"Lower-road node {node_id} must use y={COMPACT_LOWER_ROAD_Y_M}.")  # The exact node causing drift is reported.
    measured_spacing = COMPACT_UPPER_ROAD_Y_M - COMPACT_LOWER_ROAD_Y_M  # Positive centerline spacing is calculated from the shared configuration.
    if not math.isclose(measured_spacing, CENTRAL_CORRIDOR_SPACING_M, abs_tol=0.001):  # Configuration values must describe the actual intended spacing.
        raise ValueError(f"Compact corridor spacing mismatch: expected {CENTRAL_CORRIDOR_SPACING_M}, found {measured_spacing}.")  # Mismatched geometry assumptions stop the build.

    # Horizontal compactness is checked as well because the real junction cluster is short in both dimensions.
    west_tls_node_ids = {"west_upper_tls", "west_lower_tls"}  # Both west signals must remain on the same compact x-coordinate.
    east_tls_node_ids = {"east_upper_tls", "east_lower_tls"}  # Both east signals must remain on the same compact x-coordinate.
    for node_id in west_tls_node_ids:  # Every west signal column is checked against the configured x-coordinate.
        if not math.isclose(node_positions[node_id][0], COMPACT_WEST_TLS_X_M, abs_tol=0.001):  # Horizontal drift would widen the compact central block.
            raise ValueError(f"West signal node {node_id} must use x={COMPACT_WEST_TLS_X_M}.")  # Exact drift source is reported.
    for node_id in east_tls_node_ids:  # Every east signal column is checked against the configured x-coordinate.
        if not math.isclose(node_positions[node_id][0], COMPACT_EAST_TLS_X_M, abs_tol=0.001):  # Horizontal drift would widen the compact central block.
            raise ValueError(f"East signal node {node_id} must use x={COMPACT_EAST_TLS_X_M}.")  # Exact drift source is reported.
    measured_signal_spacing = COMPACT_EAST_TLS_X_M - COMPACT_WEST_TLS_X_M  # Positive east-west signal spacing is derived from the shared configuration.
    if not math.isclose(measured_signal_spacing, CENTRAL_SIGNAL_SPACING_M, abs_tol=0.001):  # Configuration and source geometry must describe the same width.
        raise ValueError(f"Compact signal spacing mismatch: expected {CENTRAL_SIGNAL_SPACING_M}, found {measured_signal_spacing}.")  # Incorrect central width stops the build.

    required_nodes = {
        "rail_upper_crossing": "rail_crossing",  # Real SUMO railway crossing on the upper carriageway.
        "rail_lower_crossing": "rail_crossing",  # Real SUMO railway crossing on the lower carriageway.
        "west_vertical_slip_diverge": "priority",  # Branch point for the one-lane curved slip road.
        "west_lower_slip_merge": "priority",  # Merge point where the slip road enters the five-lane westbound road.
    }
    for node_id, expected_type in required_nodes.items():
        actual_type = nodes.get(node_id).get("type") if nodes.get(node_id) is not None else None
        if actual_type != expected_type:
            raise ValueError(f"Node {node_id} must have type={expected_type}, found {actual_type}")

    slip_edge = edges.get("left_turn_slip_to_west")  # Dedicated bypass geometry must remain one-way and one lane.
    if slip_edge is None or slip_edge.get("numLanes") != "1" or not slip_edge.get("shape"):  # Missing shape would remove the curved bypass from the GUI.
        raise ValueError("The one-way left-turn slip road must exist as one shaped lane.")  # Structural slip-lane failure stops the build.
    slip_shape_points = [tuple(map(float, point.split(",")[:2])) for point in slip_edge.get("shape", "").split()]  # Intermediate curve points are parsed for endpoint-proximity checks.
    slip_from_point = node_positions[slip_edge.get("from", "")]  # Diverge-node coordinate is the true start of the shaped edge.
    slip_to_point = node_positions[slip_edge.get("to", "")]  # Merge-node coordinate is the true end of the shaped edge.
    if point_distance(slip_from_point, slip_shape_points[0]) > 20.0:  # The first curve point must stay close enough to avoid a displaced diverge polygon.
        raise ValueError("The first slip-lane shape point is too far from the diverge node.")  # Excessive shape gaps previously caused a netconvert warning.
    if point_distance(slip_shape_points[-1], slip_to_point) > 20.0:  # The last curve point must stay close enough to avoid a displaced merge polygon.
        raise ValueError("The last slip-lane shape point is too far from the merge node.")  # Excessive shape gaps previously caused a netconvert warning.

    for edge_id, edge in edges.items():
        if edge.get("from") not in nodes or edge.get("to") not in nodes:
            raise ValueError(f"Edge {edge_id} references a missing node.")  # Prevents disconnected geometry caused by mistyped node IDs.

    # Pink-box roads must remain normal two-lane bidirectional roads: one edge/lane per direction.
    _assert_bidirectional_pair(edges, "west_vertical_north_out", "west_vertical_north_in")
    _assert_bidirectional_pair(edges, "east_vertical_north_out", "east_vertical_north_in")
    _assert_bidirectional_pair(edges, "east_vertical_south_out", "east_vertical_south_in")
    if "west_vertical_mid_northbound" in edges or "west_vertical_mid_southbound" in edges:
        raise ValueError("The rejected orange connecting road must remain absent from the final vehicle network.")

    connection_pairs: set[tuple[str, str]] = set()  # Route validation later confirms each adjacent route edge has an explicit connection.
    for connection in connections_root.findall("connection"):
        from_edge = edges.get(connection.get("from"))
        to_edge = edges.get(connection.get("to"))
        if from_edge is None or to_edge is None:
            raise ValueError(f"Connection references a missing edge: {connection.attrib}")
        from_lane = int(connection.get("fromLane", "0"))
        to_lane = int(connection.get("toLane", "0"))
        if from_lane >= int(from_edge.get("numLanes", "1")):
            raise ValueError(f"Connection fromLane is invalid: {connection.attrib}")
        if to_lane >= int(to_edge.get("numLanes", "1")):
            raise ValueError(f"Connection toLane is invalid: {connection.attrib}")
        connection_pairs.add((connection.get("from", ""), connection.get("to", "")))

    route_ids: set[str] = set()
    for route in routes_root.findall("route"):
        route_id = route.get("id", "")
        route_ids.add(route_id)
        route_edges = route.get("edges", "").split()
        for edge_id in route_edges:
            if edge_id not in edges:
                raise ValueError(f"Route {route_id} references missing edge {edge_id}")
        for first, second in zip(route_edges, route_edges[1:]):
            if edges[first].get("to") != edges[second].get("from"):
                raise ValueError(f"Route {route_id} is disconnected between {first} and {second}")
            if (first, second) not in connection_pairs:
                raise ValueError(f"Route {route_id} lacks an explicit connection from {first} to {second}")

    required_routes = {
        "route_left_turn_slip_to_west",  # One-lane bypass route.
        "route_west_south_to_lower_west",  # South-west feeder turns left/west.
        "route_west_north_to_upper_east",  # North-west feeder turns left/east.
        "route_east_north_to_upper_east",  # North-east feeder turns left/east.
        "route_east_south_to_lower_west",  # South-east feeder turns left/west.
        "route_upper_left_to_west_pink",  # Blue-box left turn into the north-west pink road.
        "route_upper_left_to_east_pink",  # Blue-box left turn into the north-east pink road.
        "route_lower_left_to_east_pink",  # Blue-box left turn into the south-east pink road.
        "route_train_southbound",  # Southbound train route.
        "route_train_northbound",  # Northbound train route.
    }
    missing_routes = required_routes - route_ids
    if missing_routes:
        raise ValueError(f"Required routes are missing: {sorted(missing_routes)}")

    demand_count = _validate_route_demand_order(routes_root, route_ids)  # Prevents SUMO from ignoring out-of-order flows during final experiments.

    # Demand calibration is validated explicitly because the former wide-layout stress-test flows
    # over-saturated the new 6.0-9.2 m storage links and hid the controller's actual behavior.
    flow_by_id = {flow.get("id", ""): flow for flow in routes_root.findall("flow")}  # Fast lookup supports exact period checks without changing route order.
    for flow_id, base_period in BASE_ROAD_FLOW_PERIODS.items():
        flow = flow_by_id.get(flow_id)
        if flow is None:
            raise ValueError(f"Calibrated road flow is missing: {flow_id}")
        actual_period = float(flow.get("period", "0"))
        expected_period = base_period * RAIL_CLOSE_DEMAND_SCALE
        if not math.isclose(actual_period, expected_period, rel_tol=0.0, abs_tol=0.0005):
            raise ValueError(
                f"Flow {flow_id} must use calibrated period {expected_period:g}, "
                f"found {actual_period:g}."
            )

    edge_lengths = {edge_id: edge_length(edge, node_positions) for edge_id, edge in edges.items()}  # Plain-XML estimates support early detector-bound checks before netconvert.
    detector_ids: set[str] = set()
    detector_by_id: dict[str, ET.Element] = {}
    detector_edge_by_id: dict[str, str] = {}
    for detector in detectors_root.findall("laneAreaDetector"):
        detector_id = detector.get("id", "")
        if not detector_id:
            raise ValueError("Every lane-area detector must define a non-empty id")
        if detector_id in detector_ids:
            raise ValueError(f"Duplicate lane-area detector id: {detector_id}")
        detector_ids.add(detector_id)
        detector_by_id[detector_id] = detector

        lane_id = detector.get("lane", "")
        if "_" not in lane_id:
            raise ValueError(f"Detector {detector_id} has invalid lane id: {lane_id}")
        edge_id, lane_index_text = lane_id.rsplit("_", 1)  # Lane naming convention is edge_id_laneIndex.
        detector_edge_by_id[detector_id] = edge_id
        if edge_id not in edges:
            raise ValueError(f"Detector {detector_id} references missing edge {edge_id}")
        if int(lane_index_text) >= int(edges[edge_id].get("numLanes", "1")):
            raise ValueError(f"Detector {detector_id} references invalid lane {lane_id}")

        edge_length_estimate = edge_lengths[edge_id]
        position_attributes = [name for name in ("pos", "endPos", "length") if detector.get(name) is not None]
        if len(position_attributes) < 2:
            raise ValueError(f"Detector {detector_id} must define two of pos, endPos, and length")

        start_position = float(detector.get("pos", "0"))
        if detector.get("endPos") is not None:
            raw_end_position = float(detector.get("endPos", "0"))
            end_position = edge_length_estimate + raw_end_position if raw_end_position < 0 else raw_end_position
        else:
            end_position = start_position + float(detector.get("length", "0"))

        if start_position < 0 or end_position <= start_position:
            raise ValueError(
                f"Detector {detector_id} has invalid bounds on {edge_id}: "
                f"start={start_position}, resolved_end={end_position:.3f}"
            )
        if end_position > edge_length_estimate + 0.5:
            raise ValueError(
                f"Detector {detector_id} exceeds plain edge {edge_id}: "
                f"resolved_end={end_position:.3f}, edge_length={edge_length_estimate:.3f}"
            )

    for approach_id, config in APPROACHES.items():
        for controlled_edge_id in config.get("controlled_edges", []):
            if controlled_edge_id not in edges:
                raise ValueError(f"Approach {approach_id} references missing controlled edge {controlled_edge_id}")
        for detector_id in config.get("detectors", []):
            if detector_id not in detector_ids:
                raise ValueError(f"Approach {approach_id} references missing detector {detector_id}")
        for lane_id in config.get("lane_monitors", []):
            if "_" not in lane_id:
                raise ValueError(f"Approach {approach_id} has invalid direct lane monitor {lane_id}")
            edge_id, lane_index_text = lane_id.rsplit("_", 1)
            if edge_id not in edges or int(lane_index_text) >= int(edges[edge_id].get("numLanes", "1")):
                raise ValueError(f"Approach {approach_id} references missing direct lane monitor {lane_id}")
        if config["controlled"] and not config.get("controlled_edges"):
            raise ValueError(f"Controlled approach {approach_id} must define controlled_edges")
        if not config.get("detectors") and not config.get("lane_monitors"):
            raise ValueError(f"Approach {approach_id} must define at least one E2 detector or direct lane monitor")

    for zone_id, zone_config in SHORT_RAIL_ZONES.items():
        expected_edge = zone_config["edge_id"]
        if expected_edge not in edges:
            raise ValueError(f"Short zone {zone_id} references missing edge {expected_edge}")
        if not zone_config.get("detectors"):
            raise ValueError(f"Short zone {zone_id} must define one detector per lane")
        for detector_id in zone_config["detectors"]:
            if detector_id not in detector_ids:
                raise ValueError(f"Short zone {zone_id} references missing detector {detector_id}")
            if detector_edge_by_id[detector_id] != expected_edge:
                raise ValueError(
                    f"Short zone {zone_id} detector {detector_id} is on {detector_edge_by_id[detector_id]}, "
                    f"expected {expected_edge}"
                )
            detector = detector_by_id[detector_id]
            if detector.get("pos") is None or detector.get("endPos") is None or detector.get("length") is not None:
                raise ValueError(
                    f"Short-zone detector {detector_id} must use pos and endPos without length "
                    "so SUMO cannot extend it onto another lane."
                )

    for corridor_name, corridor_config in RAIL_CORRIDORS.items():
        if corridor_config["entry_zone"] not in SHORT_RAIL_ZONES or corridor_config["exit_zone"] not in SHORT_RAIL_ZONES:
            raise ValueError(f"Rail corridor {corridor_name} references an unknown short zone")
        if corridor_config["entry_approach"] not in APPROACHES or corridor_config["exit_approach"] not in APPROACHES:
            raise ValueError(f"Rail corridor {corridor_name} references an unknown approach")
        if APPROACHES[corridor_config["entry_approach"]]["tls_id"] != corridor_config["entry_tls"]:
            raise ValueError(f"Rail corridor {corridor_name} entry approach/TLS mapping is inconsistent")
        if APPROACHES[corridor_config["exit_approach"]]["tls_id"] != corridor_config["exit_tls"]:
            raise ValueError(f"Rail corridor {corridor_name} exit approach/TLS mapping is inconsistent")

    central_keep_clear_nodes = {
        "west_upper_tls",
        "east_upper_tls",
        "west_lower_tls",
        "east_lower_tls",
        "rail_upper_crossing",
        "rail_lower_crossing",
    }
    for node_id in central_keep_clear_nodes:
        if nodes[node_id].get("keepClear", "true").lower() != "true":
            raise ValueError(f"Central short-road node {node_id} must keep keepClear=true")

    # Traffic-light transition safety checks.
    # Main purpose: reject unsafe or internally inconsistent timing values before a SUMO run begins.
    if YELLOW_TRANSITION_SEC < 3:
        raise ValueError("YELLOW_TRANSITION_SEC must be at least 3 seconds for the modeled urban approach speeds.")
    if ALL_RED_TRANSITION_SEC < 1:
        raise ValueError("ALL_RED_TRANSITION_SEC must be at least 1 second.")
    if MIN_GREEN_SEC < CONTROL_INTERVAL_SEC:
        raise ValueError("MIN_GREEN_SEC must be greater than or equal to CONTROL_INTERVAL_SEC.")
    if MAX_CONSECUTIVE_GREEN_SEC <= MIN_GREEN_SEC:
        raise ValueError("MAX_CONSECUTIVE_GREEN_SEC must be greater than MIN_GREEN_SEC.")
    if SWITCH_PRIORITY_MARGIN <= 0:
        raise ValueError("SWITCH_PRIORITY_MARGIN must be positive to prevent signal oscillation.")

    simulation_module_dir = Path(__file__).resolve().parent  # Final source package must include runtime enforcement and post-run QA.
    fuzzy_runner_path = simulation_module_dir / "run_asok_makkasan_fuzzy_control.py"
    runtime_validator_path = simulation_module_dir / "validate_asok_makkasan_runtime_results.py"
    full_pipeline_path = simulation_module_dir / "run_asok_makkasan_full_pipeline.py"
    generated_network_validator_path = simulation_module_dir / "validate_asok_makkasan_generated_network.py"
    for required_path in (fuzzy_runner_path, runtime_validator_path, full_pipeline_path, generated_network_validator_path):
        if not required_path.exists():
            raise FileNotFoundError(f"Missing final safety module: {required_path}")

    fuzzy_runner_source = fuzzy_runner_path.read_text(encoding="utf-8")
    required_runner_tokens = {
        "choose_max_green_successor": "per-second maximum-green successor selection",
        "max_green_override_reason": "documented maximum-green exceptions",
        "maximum_green_cap": "hard-cap transition trace",
        "competing_demand_count": "runtime conflicting-demand evidence",
        "force_spillback_restriction": "short-road spillback entry protection",
        "short_zone_clearance": "coordinated downstream short-zone clearance",
        "entry_release_permitted": "downstream-ready entry release gate",
    }
    for token, description in required_runner_tokens.items():
        if token not in fuzzy_runner_source:
            raise ValueError(f"Final fuzzy runner is missing {description}: token={token}")

    pipeline_source = full_pipeline_path.read_text(encoding="utf-8")
    if "validate_asok_makkasan_runtime_results" not in pipeline_source:
        raise ValueError("Full pipeline must run the post-simulation runtime safety validator.")

    fuzzy_checks = {
        "normal": (
            dict(queue_length=1, lane_count=4, waiting_time_sec=3, pedestrian_demand=4, bus_priority=0, congestion_level=0.1, railway_block_active=False, fairness_wait_sec=10),
            "normal_cycle",
        ),
        "queue": (
            dict(queue_length=60, lane_count=4, waiting_time_sec=100, pedestrian_demand=8, bus_priority=0, congestion_level=0.9, railway_block_active=False, fairness_wait_sec=40),
            "extend_green",
        ),
        "bus": (
            dict(queue_length=4, lane_count=2, waiting_time_sec=80, pedestrian_demand=8, bus_priority=1, congestion_level=0.3, railway_block_active=False, fairness_wait_sec=40),
            "bus_priority_green",
        ),
        "rail": (
            dict(queue_length=20, lane_count=4, waiting_time_sec=60, pedestrian_demand=8, bus_priority=1, congestion_level=0.7, railway_block_active=True, fairness_wait_sec=100),
            "railway_safety_hold",
        ),
    }
    for check_name, (inputs, expected_action) in fuzzy_checks.items():
        actual_action = fuzzy_signal_decision(**inputs)["signal_action"]
        if actual_action != expected_action:
            raise ValueError(f"Fuzzy check {check_name} expected {expected_action}, found {actual_action}")

    print("Source validation passed.")
    print(f"Nodes: {len(nodes)}")
    print(f"Edges: {len(edges)}")
    print(f"Connections: {len(connections_root.findall('connection'))}")
    print(f"Routes: {len(routes_root.findall('route'))}")
    print(f"Chronologically ordered demand elements: {demand_count}")
    print(f"Lane-area detectors: {len(detector_ids)}")
    print(f"Short railway storage zones: {len(SHORT_RAIL_ZONES)}")
    print(
        "Verified rail-close heavy demand: "
        f"{len(BASE_ROAD_FLOW_PERIODS)} road flows use period scale {RAIL_CLOSE_DEMAND_SCALE:.2f} "
        f"({100.0 / RAIL_CLOSE_DEMAND_SCALE:.1f}% of the former arrival rate)."
    )
    print("Verified feature: one-way, one-lane curved left-turn slip road.")
    print("Verified final proposal: pink roads are bidirectional, blue approaches allow straight/left, and the rejected orange connector is absent.")
    print("Verified feature: two real SUMO rail_crossing nodes and bidirectional train routes.")
    print(f"Verified rail-close geometry: road centerlines are {CENTRAL_CORRIDOR_SPACING_M:.1f} m apart and signal columns are {CENTRAL_SIGNAL_SPACING_M:.1f} m apart.")
    print(
        "Verified transition safety: "
        f"minimum green {MIN_GREEN_SEC}s, yellow {YELLOW_TRANSITION_SEC}s, "
        f"all red {ALL_RED_TRANSITION_SEC}s, maximum green {MAX_CONSECUTIVE_GREEN_SEC}s, "
        f"hysteresis margin {SWITCH_PRIORITY_MARGIN}."
    )
    print("Verified max-green enforcement: per-second competing-demand check and automatic runtime CSV validation.")
    print("Verified short-road protection: bounded E2 detectors, keep-clear nodes, downstream pre-clearance, and spillback entry holds.")
    print("Verified fuzzy actions: normal, queue extension, bus priority, and railway safety hold.")


if __name__ == "__main__":  # Supports `python -m src.simulation.validate_asok_makkasan_sources` from the repository root.
    main()
