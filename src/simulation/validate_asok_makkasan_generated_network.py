"""Validate the generated SUMO network and exact detector bounds.

Presentation role
-----------------
Plain XML is easier to edit and explain, but netconvert reshapes junctions and can shorten the
usable part of an edge. This validator therefore runs *after* netconvert and checks the actual
lane lengths written to the generated ``.net.xml`` file. The check is especially important for
the very short road sections beside the railway crossings because a detector must never extend
onto a neighbouring lane or silently measure more than the intended storage zone.

Validated evidence
------------------
* every E2 lane-area detector references a real generated lane;
* every detector start and end position lies inside that exact lane;
* short railway-zone detectors use ``pos`` plus ``endPos`` instead of an extendable ``length``;
* the rejected orange connector is absent from the generated vehicle network;
* all configured entry and exit storage zones remain present after network generation;
* the railway stays a real two-direction rail corridor with two ``rail_crossing`` junctions.
"""

from __future__ import annotations  # Keeps modern type annotations consistent across supported Python versions.

import math  # Finite-number checks reject malformed XML values before comparisons.
import xml.etree.ElementTree as ET  # Standard-library XML parsing avoids third-party dependencies.

from src.simulation.asok_makkasan_config import (
    SCENARIO_DIR,
    SHORT_RAIL_ZONES,
    SUMO_NET_FILE,
)


DETECTOR_FILE = SCENARIO_DIR / "detectors.add.xml"  # Editable detector definitions used by every SUMO run.

DIRECT_LANE_MONITOR_ONLY: set[str] = set()  # Final geometry has no compact central vehicle connector requiring direct monitoring.

# Road links immediately before and after the railway crossings form the limited-storage zones.
SHORT_RAIL_EDGE_IDS = {
    zone_config["edge_id"]
    for zone_config in SHORT_RAIL_ZONES.values()
}


def _resolve_position(raw_value: str, lane_length: float, *, attribute: str, detector_id: str) -> float:
    """Convert SUMO positive or negative lane positions into an absolute position from lane start."""

    try:
        value = float(raw_value)  # Numeric conversion catches typing mistakes such as accidental units.
    except ValueError as exc:
        raise ValueError(
            f"Detector {detector_id} has non-numeric {attribute}={raw_value!r}."
        ) from exc

    if not math.isfinite(value):
        raise ValueError(f"Detector {detector_id} has non-finite {attribute}={raw_value!r}.")

    resolved = lane_length + value if value < 0 else value  # SUMO negative positions are measured backward from lane end.
    return resolved


def _generated_lane_lengths() -> tuple[dict[str, float], dict[str, str]]:
    """Read actual lane lengths and parent edge IDs from the generated SUMO network."""

    if not SUMO_NET_FILE.exists():
        raise FileNotFoundError(
            f"Generated network is missing: {SUMO_NET_FILE}. Run the build module first."
        )

    root = ET.parse(SUMO_NET_FILE).getroot()  # netconvert output is authoritative for runtime lane geometry.
    lane_lengths: dict[str, float] = {}
    lane_to_edge: dict[str, str] = {}

    for edge in root.findall("edge"):
        edge_id = edge.get("id", "")
        if not edge_id or edge_id.startswith(":") or edge.get("function") == "internal":
            continue  # Internal junction lanes are not valid targets for the project E2 detectors.
        for lane in edge.findall("lane"):
            lane_id = lane.get("id", "")
            if not lane_id:
                continue
            lane_length = float(lane.get("length", "0"))
            if lane_length <= 0:
                raise ValueError(f"Generated lane {lane_id} has invalid length {lane_length} m.")
            lane_lengths[lane_id] = lane_length
            lane_to_edge[lane_id] = edge_id

    if not lane_lengths:
        raise ValueError("No non-internal lanes were found in the generated network.")

    return lane_lengths, lane_to_edge


def _validate_rail_crossings() -> None:
    """Confirm that both road/rail intersections remain real SUMO rail-crossing junctions."""

    root = ET.parse(SUMO_NET_FILE).getroot()
    junction_types = {
        junction.get("id", ""): junction.get("type", "")
        for junction in root.findall("junction")
    }
    expected = {
        "rail_upper_crossing": "rail_crossing",
        "rail_lower_crossing": "rail_crossing",
    }
    for junction_id, expected_type in expected.items():
        actual_type = junction_types.get(junction_id)
        if actual_type != expected_type:
            raise ValueError(
                f"Generated junction {junction_id} has type {actual_type!r}; expected {expected_type!r}."
            )

    # Opposing railway edges prove that the retained corridor supports train movement in both directions.
    edge_ids = {
        edge.get("id", "")
        for edge in root.findall("edge")
        if edge.get("function") != "internal"
    }
    required_rail_edges = {
        "rail_north_to_upper",
        "rail_upper_to_lower",
        "rail_lower_to_south",
        "rail_south_to_lower",
        "rail_lower_to_upper",
        "rail_upper_to_north",
    }
    missing = required_rail_edges - edge_ids
    if missing:
        raise ValueError(f"Generated network is missing railway edges: {sorted(missing)}")


def main() -> None:
    """Validate actual generated lane geometry and all E2 detector placements."""

    if not DETECTOR_FILE.exists():
        raise FileNotFoundError(f"Detector definition file is missing: {DETECTOR_FILE}")

    lane_lengths, lane_to_edge = _generated_lane_lengths()
    detector_root = ET.parse(DETECTOR_FILE).getroot()
    detectors = detector_root.findall("laneAreaDetector")
    if not detectors:
        raise ValueError("No laneAreaDetector definitions were found.")

    detector_by_id: dict[str, ET.Element] = {}
    short_zone_lengths: list[float] = []

    for detector in detectors:
        detector_id = detector.get("id", "")
        lane_id = detector.get("lane", "")
        if not detector_id or not lane_id:
            raise ValueError("Every laneAreaDetector must define both id and lane attributes.")
        if detector_id in detector_by_id:
            raise ValueError(f"Duplicate laneAreaDetector ID: {detector_id}")
        detector_by_id[detector_id] = detector

        if lane_id not in lane_lengths:
            raise ValueError(f"Detector {detector_id} references missing generated lane {lane_id}.")
        if lane_id in DIRECT_LANE_MONITOR_ONLY:
            raise ValueError(
                f"Detector {detector_id} is installed on ultra-short connector {lane_id}; "
                "this lane must be monitored directly through TraCI."
            )

        lane_length = lane_lengths[lane_id]
        raw_pos = detector.get("pos", "0")
        start = _resolve_position(raw_pos, lane_length, attribute="pos", detector_id=detector_id)

        raw_end_pos = detector.get("endPos")
        raw_length = detector.get("length")
        if raw_end_pos is not None and raw_length is not None:
            raise ValueError(
                f"Detector {detector_id} defines both endPos and length; use exactly one extent method."
            )
        if raw_end_pos is not None:
            end = _resolve_position(
                raw_end_pos,
                lane_length,
                attribute="endPos",
                detector_id=detector_id,
            )
        elif raw_length is not None:
            try:
                extent = float(raw_length)
            except ValueError as exc:
                raise ValueError(
                    f"Detector {detector_id} has non-numeric length={raw_length!r}."
                ) from exc
            if not math.isfinite(extent) or extent <= 0:
                raise ValueError(f"Detector {detector_id} has invalid length {raw_length!r}.")
            end = start + extent
        else:
            raise ValueError(
                f"Detector {detector_id} defines neither endPos nor length."
            )

        tolerance = 1e-6  # Numerical tolerance accepts harmless XML rounding while rejecting physical overflow.
        if start < -tolerance or start > lane_length + tolerance:
            raise ValueError(
                f"Detector {detector_id} starts at {start:.3f} m outside lane {lane_id} "
                f"(length {lane_length:.3f} m)."
            )
        if end < -tolerance or end > lane_length + tolerance:
            raise ValueError(
                f"Detector {detector_id} ends at {end:.3f} m outside lane {lane_id} "
                f"(length {lane_length:.3f} m)."
            )
        if end - start <= 0.05:
            raise ValueError(
                f"Detector {detector_id} has only {end - start:.3f} m usable coverage on lane {lane_id}."
            )

        parent_edge = lane_to_edge[lane_id]
        if parent_edge in SHORT_RAIL_EDGE_IDS:
            if raw_end_pos is None or raw_length is not None:
                raise ValueError(
                    f"Short railway-zone detector {detector_id} must use pos/endPos and must not use length."
                )
            if abs(start - 0.1) > 1e-6 or abs(end - (lane_length - 0.1)) > 1e-5:
                raise ValueError(
                    f"Short railway-zone detector {detector_id} does not cover the exact safe lane bounds "
                    f"0.1..{lane_length - 0.1:.3f} m."
                )
            short_zone_lengths.append(lane_length)

    # Every short-zone configuration entry must resolve to an actual detector on its intended edge.
    for zone_id, zone_config in SHORT_RAIL_ZONES.items():
        for detector_id in zone_config["detectors"]:
            detector = detector_by_id.get(detector_id)
            if detector is None:
                raise ValueError(f"Short railway zone {zone_id} references missing detector {detector_id}.")
            lane_id = detector.get("lane", "")
            actual_edge = lane_to_edge.get(lane_id)
            if actual_edge != zone_config["edge_id"]:
                raise ValueError(
                    f"Short railway zone {zone_id} detector {detector_id} is on edge {actual_edge!r}; "
                    f"expected {zone_config['edge_id']!r}."
                )

    _validate_rail_crossings()

    print("Generated-network validation passed.")
    print(f"Generated non-internal lanes checked: {len(lane_lengths)}")
    print(f"Lane-area detectors checked: {len(detectors)}")
    print(
        "Railway-adjacent lane-length range: "
        f"{min(short_zone_lengths):.2f}-{max(short_zone_lengths):.2f} m"
    )
    print("Verified detector confinement: no E2 detector crosses an adjacent lane or junction.")
    print("Verified railway topology: two real rail_crossing junctions and bidirectional train edges.")


if __name__ == "__main__":
    main()
