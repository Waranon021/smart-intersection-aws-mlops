"""
Central configuration for the final Asok–Makkasan SUMO experiment.

Presentation role
-----------------
This module acts as the single source of truth for file locations, experiment duration,
traffic-signal safety limits, railway-warning distances, and detector-to-approach mapping.
The baseline runner, fuzzy runner, metrics collector, validator, and CSV reporting pipeline
all import values from this file. Centralizing these values prevents hidden differences between
baseline and fuzzy experiments and makes every assumption visible during a presentation.

Pipeline connection
-------------------
SUMO plain XML -> build_asok_makkasan_network.py -> generated network -> baseline/fuzzy runners
-> raw CSV files -> prepare_asok_makkasan_curated_output_no_pandas.py -> report-ready tables.

Geometry interpretation
-----------------------
The final proposal retains the pink-box outer roads as normal two-lane bidirectional roads and
allows blue-box arterial approaches to continue straight or turn left. The orange connecting road
is deliberately excluded after simulation showed that reopening it overloaded the compact railway
storage area and increased gridlock.
The upper and lower modeled road centerlines are compressed to 32 m apart, and the two
side traffic-light columns are only 60 m apart. This produces a substantially shorter central
layout that better reflects the tightly grouped real-world junction area shown in the reference image.
The coordinate reference documents the case-study location but does not claim survey-grade accuracy.
"""

from pathlib import Path  # Cross-platform path handling avoids hard-coded Windows separators.


PROJECT_ROOT = Path(__file__).resolve().parents[2]  # Resolves the repository root from src/simulation for every runner.
SCENARIO_DIR = PROJECT_ROOT / "sumo_scenario" / "asok_makkasan_final"  # Stores the final straight-road, real-railway, bidirectional-side-road scenario.
SUMO_CONFIG = SCENARIO_DIR / "simulation.sumocfg"  # Shared SUMO configuration used by GUI, baseline, and fuzzy runs.
SUMO_NET_FILE = SCENARIO_DIR / "asok_makkasan_final.net.xml"  # Generated network; rebuilt from plain XML instead of edited manually.

SUMO_OUTPUT_DIR = PROJECT_ROOT / "data" / "sumo_outputs"  # Raw one-row-per-step-and-approach simulation evidence.
CURATED_DIR = PROJECT_ROOT / "data" / "curated"  # Combined and summarized outputs for dashboard or Athena extension.
REPORT_TABLE_DIR = PROJECT_ROOT / "reports" / "tables"  # Report-ready copies of summary and comparison tables.

BASELINE_OUTPUT = SUMO_OUTPUT_DIR / "asok_makkasan_baseline_results.csv"  # Fixed-time benchmark used as the control condition.
FUZZY_OUTPUT = SUMO_OUTPUT_DIR / "asok_makkasan_fuzzy_control_results.csv"  # Adaptive fuzzy-controller output under identical demand and seed.
CURATED_ROW_OUTPUT = CURATED_DIR / "asok_makkasan_signal_control_results.csv"  # Combined baseline and fuzzy row-level dataset.
CURATED_SUMMARY_OUTPUT = CURATED_DIR / "asok_makkasan_signal_control_summary.csv"  # Scenario-and-approach descriptive statistics.
CURATED_COMPARISON_OUTPUT = CURATED_DIR / "asok_makkasan_signal_control_comparison.csv"  # Baseline-versus-fuzzy percentage changes per movement group.
CURATED_OVERALL_OUTPUT = CURATED_DIR / "asok_makkasan_signal_control_overall.csv"  # Network-level comparison excluding the unsignalized slip road.
REPORT_SUMMARY_OUTPUT = REPORT_TABLE_DIR / "asok_makkasan_signal_control_summary.csv"  # Report copy of the approach summary.
REPORT_COMPARISON_OUTPUT = REPORT_TABLE_DIR / "asok_makkasan_signal_control_comparison.csv"  # Report copy of the approach comparison.
REPORT_OVERALL_OUTPUT = REPORT_TABLE_DIR / "asok_makkasan_signal_control_overall.csv"  # Report copy of the network-level comparison.

MAP_REFERENCE_LATITUDE = 13.7503056  # Decimal latitude converted from 13°45'01.1"N for report traceability.
MAP_REFERENCE_LONGITUDE = 100.5637778  # Decimal longitude converted from 100°33'49.6"E for report traceability.
COMPACT_UPPER_ROAD_Y_M = 16.0  # Upper modeled road centerline in the local SUMO coordinate system.
COMPACT_LOWER_ROAD_Y_M = -16.0  # Lower modeled road centerline in the local SUMO coordinate system.
CENTRAL_CORRIDOR_SPACING_M = 32.0  # Distance between the two modeled road centerlines after the compact-layout correction.
COMPACT_WEST_TLS_X_M = -30.0  # West signalized junction column in the local SUMO coordinate system.
COMPACT_EAST_TLS_X_M = 30.0  # East signalized junction column in the local SUMO coordinate system.
CENTRAL_SIGNAL_SPACING_M = 60.0  # Horizontal distance between the west and east signalized junction columns.

# The former wide-layout stress test used the base periods below. Multiplying periods by 1.75
# lowers the arrival rate to about 57% while preserving a visibly congested rail-close scenario.
# Keeping the calibration in shared configuration lets the source validator reject accidental use
# of the old over-saturated demand file after geometry changes.
RAIL_CLOSE_DEMAND_SCALE = 1.75  # Period multiplier applied to non-bus road flows in routes.rou.xml.
BASE_ROAD_FLOW_PERIODS = {
    "cars_upper": 3.2,
    "motos_upper": 8.0,
    "cars_lower": 2.8,
    "motos_lower": 7.0,
    "cars_west_northbound": 4.4,
    "motos_west_northbound": 11.0,
    "cars_east_southbound": 6.0,
    "motos_east_southbound": 15.0,
    "cars_east_northbound": 7.0,
    "cars_west_southbound": 8.5,
    "motos_east_northbound": 18.0,
    "cars_left_turn_slip": 13.0,
    "motos_west_southbound": 20.0,
    "motos_left_turn_slip": 26.0,
}  # IDs and base periods are explicit so report assumptions and validation remain auditable.

FREE_FLOW_SPEED_MPS = 11.11  # Reference free-flow speed of about 40 km/h used to normalize congestion from observed speed.
SIMULATION_MAX_STEPS = 3600  # One simulated hour keeps baseline and fuzzy comparisons equal and reproducible.
CONTROL_INTERVAL_SEC = 10  # Fuzzy priorities are reconsidered every ten seconds rather than changing signals every second.
MIN_GREEN_SEC = 20  # Every road movement keeps green for at least twenty seconds before a normal adaptive switch can occur.
YELLOW_TRANSITION_SEC = 4  # Four seconds of yellow gives vehicles approaching at about 40 km/h time to decelerate before red.
ALL_RED_TRANSITION_SEC = 2  # A two-second all-red clearance interval separates incompatible movement groups after yellow.
MAX_CONSECUTIVE_GREEN_SEC = 45  # Forty-five seconds balances queue discharge with starvation prevention under heavy demand.
SWITCH_PRIORITY_MARGIN = 8.0  # A competing movement normally needs an eight-point fuzzy advantage before replacing the current green.
FAIRNESS_LIMIT_SEC = 90  # A queued movement becomes fairness-critical after ninety seconds without service.
TRAIN_WARNING_DISTANCE_M = 500.0  # Blue-box turning traffic needs early pre-clearance so a train cannot meet vehicles trapped on the short crossing links.
TRAIN_CLEARANCE_DISTANCE_M = 160.0  # Rear-clearance distance keeps protection active until the train fully leaves the crossing area.

# Short-road spillback thresholds are intentionally conservative because the road links beside the
# railway store only a small number of vehicles. A detector lane is considered blocked only when a
# stopped queue occupies most of its usable length; moving vehicles passing through do not trigger
# a false hold. Separate block and release thresholds create hysteresis and prevent rapid on/off
# signal oscillation when occupancy sits close to the boundary.
SHORT_ZONE_LANE_BLOCK_OCCUPANCY_PCT = 75.0  # A stopped lane above this occupancy is treated as unavailable for another entering vehicle.
SHORT_ZONE_LANE_BLOCK_JAM_RATIO = 0.80  # A jam covering at least 80% of a detector also marks that lane as blocked.
SHORT_ZONE_BLOCKED_LANE_RATIO = 0.50  # Half of the short-zone lanes blocked activates corridor spillback protection.
SHORT_ZONE_RELEASED_LANE_RATIO = 0.20  # The protection latch releases only after nearly all lanes have cleared.
SHORT_ZONE_MEAN_BLOCK_OCCUPANCY_PCT = 65.0  # High average occupancy plus stopped traffic provides a second block trigger.
SHORT_ZONE_MEAN_RELEASE_OCCUPANCY_PCT = 35.0  # Low average occupancy and zero halting vehicles permit reopening.

ROAD_TLS_IDS = ["west_upper_tls", "west_lower_tls", "east_upper_tls", "east_lower_tls"]  # Four road traffic-light controllers surrounding the two rail crossings.
UPPER_RAIL_UPSTREAM_TLS = "west_upper_tls"  # Stops new upper-road traffic before a train reaches the upper crossing.
UPPER_RAIL_CLEARANCE_TLS = "east_upper_tls"  # Releases downstream upper-road traffic away from the railway.
LOWER_RAIL_UPSTREAM_TLS = "east_lower_tls"  # Stops new lower-road traffic before a train reaches the lower crossing.
LOWER_RAIL_CLEARANCE_TLS = "west_lower_tls"  # Releases downstream lower-road traffic away from the railway.

RAIL_CROSSING_IDS = ["rail_upper_crossing", "rail_lower_crossing"]  # SUMO automatic rail-crossing signal IDs queried through TraCI.

# Four E2 detector groups represent the tiny storage areas immediately before and after both
# railway crossings. Entry zones are upstream of the track; exit zones are downstream. The same
# downstream detector IDs also contribute to the normal fuzzy approach metrics, avoiding duplicate
# overlapping detectors in SUMO-GUI.
SHORT_RAIL_ZONES = {
    "upper_entry": {
        "corridor": "upper",
        "role": "entry",
        "edge_id": "upper_west_to_rail",
        "detectors": ["zone_upper_entry_0", "zone_upper_entry_1", "zone_upper_entry_2"],
    },
    "upper_exit": {
        "corridor": "upper",
        "role": "exit",
        "edge_id": "upper_rail_to_east",
        "detectors": [
            "det_upper_rail_east_0",
            "det_upper_rail_east_1",
            "det_upper_rail_east_2",
            "det_upper_rail_east_3",
        ],
    },
    "lower_entry": {
        "corridor": "lower",
        "role": "entry",
        "edge_id": "lower_east_to_rail",
        "detectors": ["zone_lower_entry_0", "zone_lower_entry_1", "zone_lower_entry_2", "zone_lower_entry_3"],
    },
    "lower_exit": {
        "corridor": "lower",
        "role": "exit",
        "edge_id": "lower_rail_to_west_tls",
        "detectors": [
            "det_lower_rail_west_0",
            "det_lower_rail_west_1",
            "det_lower_rail_west_2",
            "det_lower_rail_west_3",
            "det_lower_rail_west_4",
        ],
    },
}

# Each corridor links the traffic light before a railway crossing with the traffic light after it.
# The exit signal must be green and the downstream short zone must have storage space before the
# entry signal is allowed to release the horizontal railway-crossing movement.
RAIL_CORRIDORS = {
    "upper": {
        "entry_tls": "west_upper_tls",
        "entry_approach": "upper_west_3lanes_to_east",
        "entry_zone": "upper_entry",
        "exit_tls": "east_upper_tls",
        "exit_approach": "upper_rail_4lanes_to_east",
        "exit_zone": "upper_exit",
        "rail_block_field": "upper_railway_block_active",
    },
    "lower": {
        "entry_tls": "east_lower_tls",
        "entry_approach": "east_lower_4lanes_to_west",
        "entry_zone": "lower_entry",
        "exit_tls": "west_lower_tls",
        "exit_approach": "lower_rail_5lanes_to_west",
        "exit_zone": "lower_exit",
        "rail_block_field": "lower_railway_block_active",
    },
}

# These fields are appended to both raw CSV schemas so baseline and fuzzy runs record identical
# short-road evidence. Repetition across approach rows is deliberate: every row remains independently
# interpretable when filtered in Excel, Athena, or a dashboard.
SHORT_ZONE_CSV_FIELDS = [
    f"{zone_id}_{metric}"
    for zone_id in SHORT_RAIL_ZONES
    for metric in (
        "mean_occupancy_pct",
        "vehicle_count",
        "halting_vehicle_count",
        "blocked_lane_ratio",
        "blocked",
    )
]

CORRIDOR_CSV_FIELDS = [
    "upper_spillback_active",
    "lower_spillback_active",
    "upper_entry_release_permitted",
    "lower_entry_release_permitted",
    "upper_clearance_requested",
    "lower_clearance_requested",
]

# Each dictionary entry represents one fuzzy-controlled movement group rather than one raw edge.
# controlled_edges lists every compatible incoming edge that receives green together.
# lane_count is the total number of incoming lanes covered by the group and normalizes queue pressure.
# detectors supplies lane-area observations to asok_makkasan_metrics.collect_approach_metrics().
APPROACHES = {
    "upper_west_3lanes_to_east": {
        "edge_id": "west_upper_in",  # Canonical edge label written to CSV and used for a single-edge horizontal movement.
        "controlled_edges": ["west_upper_in"],  # Only the three-lane west approach receives green for this movement group.
        "lane_count": 3,  # Three incoming lanes make queue pressure comparable with narrower roads.
        "tls_id": "west_upper_tls",  # Traffic-light controller serving the movement.
        "controlled": True,  # Included in fuzzy selection and fairness history.
        "rail_group": "upper",  # Railway safety override applies when the upper crossing is blocked.
        "detectors": ["det_west_upper_0", "det_west_upper_1", "det_west_upper_2"],  # One detector per lane.
    },
    "west_north_left_to_upper_east": {
        "edge_id": "west_vertical_north_in",  # North-west feeder approaching southbound.
        "controlled_edges": ["west_vertical_north_in"],  # Physical closure permits only the left turn onto the upper eastbound road.
        "lane_count": 1,  # One inbound feeder lane is modeled.
        "tls_id": "west_upper_tls",  # Competes with the upper horizontal carriageway at the upper-left signal.
        "controlled": True,  # Included in signal selection and fairness tracking.
        "rail_group": "none",  # Side-road service is not directly stopped by the railway override unless the shared road signal is overridden.
        "detectors": ["det_west_north_southbound"],  # The long outer lane keeps a normal E2 detector.
    },
    "lower_rail_5lanes_to_west": {
        "edge_id": "lower_rail_to_west_tls",  # Canonical five-lane movement immediately downstream of the lower crossing.
        "controlled_edges": ["lower_rail_to_west_tls"],  # All five compatible lanes receive green together.
        "lane_count": 5,  # Five lanes normalize queue pressure for this wide approach.
        "tls_id": "west_lower_tls",  # Lower-left controller serves the downstream railway movement.
        "controlled": True,  # Included in fuzzy selection and fairness tracking.
        "rail_group": "lower",  # Lower railway protection can request downstream clearance for this movement.
        "detectors": [
            "det_lower_rail_west_0",
            "det_lower_rail_west_1",
            "det_lower_rail_west_2",
            "det_lower_rail_west_3",
            "det_lower_rail_west_4",
        ],
    },
    "west_south_4lanes_left_to_west": {
        "edge_id": "west_vertical_south_to_tls",  # Canonical four-lane movement after the slip-lane diverge.
        "controlled_edges": ["west_vertical_south_to_tls"],  # All four feeder lanes turn left onto the westbound lower road.
        "lane_count": 4,  # Four lanes normalize queue pressure for the post-diverge approach.
        "tls_id": "west_lower_tls",  # Lower-left controller serves the northbound approach.
        "controlled": True,  # Included in signal selection and fairness tracking.
        "rail_group": "none",  # This side-road movement is not itself a rail-crossing approach.
        "detectors": [
            "det_west_vertical_to_tls_0",
            "det_west_vertical_to_tls_1",
            "det_west_vertical_to_tls_2",
            "det_west_vertical_to_tls_3",
        ],
    },
    "left_turn_slip_1lane_to_west": {
        "edge_id": "left_turn_slip_to_west",  # Canonical identifier for the unsignalized curved bypass.
        "controlled_edges": [],  # Empty list confirms that the bypass lane is monitored but never signal-controlled.
        "lane_count": 1,  # One physical bypass lane is monitored independently.
        "tls_id": "",  # Empty controller ID documents that the slip lane is not signal controlled.
        "controlled": False,  # Excluded from fuzzy selection but retained in CSV monitoring.
        "rail_group": "none",  # The bypass does not cross the railway.
        "detectors": ["det_left_turn_slip"],
    },
    "upper_rail_4lanes_to_east": {
        "edge_id": "upper_rail_to_east",  # Canonical four-lane movement immediately downstream of the upper crossing.
        "controlled_edges": ["upper_rail_to_east"],  # All four compatible lanes receive green together.
        "lane_count": 4,  # Four lanes normalize downstream railway-clearance demand.
        "tls_id": "east_upper_tls",  # Upper-right controller clears vehicles away from the railway.
        "controlled": True,  # Included in fuzzy selection and fairness tracking.
        "rail_group": "upper",  # Upper railway protection can request downstream clearance.
        "detectors": [
            "det_upper_rail_east_0",
            "det_upper_rail_east_1",
            "det_upper_rail_east_2",
            "det_upper_rail_east_3",
        ],
    },
    "east_north_left_to_upper_east": {
        "edge_id": "east_vertical_north_in",  # North-east feeder approaching southbound.
        "controlled_edges": ["east_vertical_north_in"],  # Only the left turn onto east_upper_out exists.
        "lane_count": 1,  # One inbound lane; the central feature is a footpath.
        "tls_id": "east_upper_tls",  # Upper-right controller serves the bidirectional side road.
        "controlled": True,  # Included in signal selection and fairness tracking.
        "rail_group": "none",  # This side-road movement is not itself a rail-crossing approach.
        "detectors": ["det_east_north_southbound"],  # The long outer lane uses a standard E2 detector.
    },
    "east_lower_4lanes_to_west": {
        "edge_id": "east_lower_in",  # Canonical lower-right four-lane approach before the crossing.
        "controlled_edges": ["east_lower_in"],  # All four compatible lanes receive green together.
        "lane_count": 4,  # Four lanes normalize queue pressure for the lower-right approach.
        "tls_id": "east_lower_tls",  # Lower-right controller meters traffic toward the crossing.
        "controlled": True,  # Included in fuzzy selection and fairness tracking.
        "rail_group": "lower",  # Lower railway protection can hold this upstream movement.
        "detectors": ["det_east_lower_0", "det_east_lower_1", "det_east_lower_2", "det_east_lower_3"],
    },
    "east_south_left_to_lower_west": {
        "edge_id": "east_vertical_south_in",  # South-east feeder approaching northbound.
        "controlled_edges": ["east_vertical_south_in"],  # Only the left turn onto the westbound lower road exists.
        "lane_count": 1,  # One inbound lane; no central east-side motor road exists.
        "tls_id": "east_lower_tls",  # Lower-right controller serves the bidirectional side road.
        "controlled": True,  # Included in signal selection and fairness tracking.
        "rail_group": "none",  # This side-road movement is not itself a rail-crossing approach.
        "detectors": ["det_east_south_northbound"],  # The long outer lane uses a standard E2 detector.
    },
}  # Nine signal-controlled movement groups plus one monitored one-lane slip road.

CONTROLLED_APPROACH_IDS = [  # Fairness history is created only for approaches that can receive a traffic-light command.
    approach_id
    for approach_id, config in APPROACHES.items()
    if config["controlled"]
]
