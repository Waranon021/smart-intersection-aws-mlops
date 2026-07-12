"""Mamdani-style fuzzy decision function for adaptive SUMO traffic-signal control.

Presentation role
-----------------
This module evaluates queue pressure, waiting time, pedestrian demand, bus priority,
congestion, railway safety, and approach fairness. Every membership degree, rule
activation, priority score, action label, and bounded green-extension request is returned
for CSV logging so the controller remains explainable during the report and presentation.
"""

from __future__ import annotations  # Enables modern type annotations without runtime compatibility issues.


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:  # Keeps fuzzy memberships inside the valid range.
    """Restrict one numeric value to the inclusive interval [lower, upper]."""

    return max(lower, min(value, upper))  # Prevents numerical membership values below zero or above one.


def left_shoulder(x: float, full_until: float, zero_after: float) -> float:  # Models a condition that is strongest at low values.
    """Return a left-shoulder membership degree."""

    if x <= full_until:  # Values below the full-membership threshold belong completely to the low set.
        return 1.0  # Full membership is returned for clearly low inputs.
    if x >= zero_after:  # Values beyond the zero threshold no longer belong to the low set.
        return 0.0  # Zero membership is returned for clearly non-low inputs.
    return clamp((zero_after - x) / (zero_after - full_until))  # Linear interpolation forms the descending shoulder.


def right_shoulder(x: float, zero_until: float, full_after: float) -> float:  # Models a condition that strengthens at high values.
    """Return a right-shoulder membership degree."""

    if x <= zero_until:  # Values below the zero threshold do not belong to the high set.
        return 0.0  # Zero membership is returned for clearly non-high inputs.
    if x >= full_after:  # Values above the full threshold belong completely to the high set.
        return 1.0  # Full membership is returned for clearly high inputs.
    return clamp((x - zero_until) / (full_after - zero_until))  # Linear interpolation forms the ascending shoulder.


def triangle(x: float, left: float, center: float, right: float) -> float:  # Models a medium operating range around one peak.
    """Return a triangular membership degree."""

    if x <= left or x >= right:  # Inputs outside the triangle have no membership.
        return 0.0  # Zero membership is returned at and beyond both triangle boundaries.
    if x == center:  # The center of the triangle is the full-membership point.
        return 1.0  # Peak membership is returned at the central value.
    if x < center:  # Inputs on the left side rise toward the center.
        return clamp((x - left) / (center - left))  # Linear interpolation forms the ascending triangle side.
    return clamp((right - x) / (right - center))  # Linear interpolation forms the descending triangle side.


def classify_priority(score: float) -> str:  # Converts the numeric fuzzy score into a report-friendly category.
    """Translate a 0-100 priority score into low, medium, high, or critical."""

    if score >= 80:  # Very strong rule activation is treated as critical priority.
        return "critical"  # Critical label supports urgent railway or fairness reporting.
    if score >= 60:  # Strong but non-critical activation is treated as high priority.
        return "high"  # High label supports queue, bus, or pedestrian intervention reporting.
    if score >= 35:  # Moderate activation is treated as medium priority.
        return "medium"  # Medium label indicates continued adaptive monitoring.
    return "low"  # Weak activation keeps the movement under normal-cycle behavior.


def fuzzy_signal_decision(  # Evaluates all assignment inputs and returns an explainable controller decision.
    queue_length: float,  # Number of queued vehicles observed by the movement-group detectors.
    lane_count: int,  # Total incoming lanes used to normalize queue pressure across unequal road widths.
    waiting_time_sec: float,  # Average detector-level waiting metric for the movement group.
    pedestrian_demand: float,  # Synthetic pedestrian-demand count used by the assignment prototype.
    bus_priority: float,  # Binary or numeric indicator showing whether a waiting bus needs priority.
    congestion_level: float,  # Normalized congestion estimate between zero and one.
    railway_block_active: bool,  # Hard safety flag activated when a relevant train approaches or occupies a crossing.
    fairness_wait_sec: float,  # Time since the movement last received effective service.
) -> dict:  # Dictionary output contains memberships, rule strengths, action, and bounded extension request.
    """Evaluate the fuzzy rule base for one approach at one simulation step."""

    queue_pressure = queue_length / max(lane_count, 1)  # Lane normalization prevents wide roads from dominating only because they contain more lanes.

    queue_low = left_shoulder(queue_pressure, 0.5, 2.0)  # Low queue pressure is strongest below 0.5 vehicles per lane.
    queue_medium = triangle(queue_pressure, 1.0, 3.0, 5.5)  # Medium pressure peaks around three queued vehicles per lane.
    queue_high = right_shoulder(queue_pressure, 3.0, 14.0)  # A wider shoulder preserves severity differences on oversaturated short roads instead of making 7 and 20 vehicles/lane identical.

    waiting_short = left_shoulder(waiting_time_sec, 10.0, 30.0)  # Waiting below ten seconds belongs fully to the short set.
    waiting_medium = triangle(waiting_time_sec, 20.0, 55.0, 90.0)  # Medium waiting peaks at approximately fifty-five seconds.
    waiting_long = right_shoulder(waiting_time_sec, 75.0, 140.0)  # Long waiting becomes full near one hundred forty seconds.

    pedestrian_low = left_shoulder(pedestrian_demand, 4.0, 10.0)  # Low pedestrian demand is strongest at four people or fewer.
    pedestrian_medium = triangle(pedestrian_demand, 6.0, 14.0, 22.0)  # Medium demand peaks around fourteen people.
    pedestrian_high = right_shoulder(pedestrian_demand, 18.0, 30.0)  # High pedestrian demand becomes full near thirty people.

    congestion_low = left_shoulder(congestion_level, 0.10, 0.35)  # Low congestion belongs fully near free-flow conditions.
    congestion_medium = triangle(congestion_level, 0.20, 0.55, 0.85)  # Medium congestion peaks around 0.55.
    congestion_high = right_shoulder(congestion_level, 0.70, 0.95)  # High congestion becomes full near 0.95.

    bus_high = 1.0 if bus_priority >= 1.0 else 0.0  # A detected waiting bus activates full bus-priority membership.
    railway_block = 1.0 if railway_block_active else 0.0  # Railway safety is represented as a hard binary override.
    fairness_high = right_shoulder(fairness_wait_sec, 60.0, 100.0)  # Starvation prevention strengthens after prolonged lack of service.

    rule_railway_hold = railway_block * 100.0  # Railway safety receives the highest possible rule strength.
    rule_fairness = min(fairness_high, max(queue_medium, queue_high, waiting_long)) * 96.0  # A queued movement waiting too long receives near-critical priority.
    bus_congestion_gate = max(0.25, 1.0 - congestion_high)  # Conditional transit priority is retained in congestion but cannot dominate a saturated approach forever.
    rule_bus_priority = min(bus_high, 1.0 - railway_block) * max(0.65, waiting_medium, waiting_long) * bus_congestion_gate * 92.0  # A delayed bus receives priority only to the degree that network conditions can absorb it safely.
    rule_extend_green = max(  # Competing congestion rules are aggregated with the Mamdani maximum operator.
        min(queue_high, congestion_high) * 85.0,  # High queue and high congestion justify strong bounded queue clearing.
        min(queue_high, waiting_long) * 82.0,  # High queue and long waiting also justify a green extension.
        min(queue_medium, waiting_medium, congestion_medium) * 62.0,  # Combined medium conditions justify a smaller intervention.
    )  # Maximum aggregation keeps the strongest queue-clearing rule.
    rule_pedestrian = min(pedestrian_high, max(queue_low, 1.0 - congestion_high), 1.0 - railway_block) * 68.0  # Pedestrian service is allowed only in a safe non-railway window.
    rule_monitor = max(queue_medium, waiting_medium, congestion_medium, pedestrian_medium * 0.7) * 42.0  # Moderate conditions remain under adaptive monitoring.
    rule_normal = min(queue_low, waiting_short, congestion_low) * 20.0  # Light traffic supports normal-cycle operation.

    priority_score = max(  # Winner-takes-strongest aggregation selects the dominant rule for the current movement.
        rule_railway_hold,  # Hard railway safety rule is considered first.
        rule_fairness,  # Fairness rule prevents long-term starvation.
        rule_bus_priority,  # Bus rule supports public-transport priority.
        rule_extend_green,  # Queue-clearing rule supports congested approaches.
        rule_pedestrian,  # Pedestrian rule provides demand-responsive service.
        rule_monitor,  # Monitoring rule handles medium conditions.
        rule_normal,  # Normal rule handles light conditions.
    )  # Final score is expressed on a 0-100 scale.

    if rule_railway_hold == priority_score and priority_score >= 50:  # Railway safety dominates whenever its hard flag is active.
        signal_action = "railway_safety_hold"  # Upstream road service is held while the affected crossing is protected.
        green_extension_sec = 0  # No ordinary green extension is requested during a railway hold.
    elif rule_fairness == priority_score and priority_score >= 50:  # Fairness service is selected for a starved queued movement.
        signal_action = "fairness_priority_green"  # The controller records a starvation-prevention action.
        green_extension_sec = 18  # Fairness receives a bounded eighteen-second extension request.
    elif rule_bus_priority == priority_score and priority_score >= 50:  # Waiting-bus demand is selected when safety permits.
        signal_action = "bus_priority_green"  # The controller records a bus-priority action.
        green_extension_sec = 20  # Bus priority receives the maximum ordinary extension request.
    elif rule_extend_green == priority_score and priority_score >= 50:  # Congestion-driven queue clearing is selected.
        signal_action = "extend_green"  # The controller records a bounded green-extension action.
        green_extension_sec = 16  # Queue clearing receives a sixteen-second extension request.
    elif rule_pedestrian == priority_score and priority_score >= 45:  # Strong pedestrian demand is selected in a safe window.
        signal_action = "pedestrian_service"  # The controller records pedestrian-responsive service.
        green_extension_sec = 8  # Pedestrian demand receives a short bounded service request.
    elif priority_score >= 35:  # Medium conditions do not justify a high-priority intervention.
        signal_action = "adaptive_monitoring"  # The controller records continued adaptive observation.
        green_extension_sec = 10  # A short review interval is requested before the next decision.
    else:  # Weak rule activation indicates light traffic conditions.
        signal_action = "normal_cycle"  # The movement remains under normal-cycle behavior.
        green_extension_sec = 10  # A standard short service request keeps the controller responsive.

    green_extension_sec = min(green_extension_sec, 20)  # A hard twenty-second request limit prevents one rule from monopolizing green time.

    return {  # Explainable fields are written directly to the fuzzy-control CSV.
        "queue_pressure": round(queue_pressure, 3),  # Lane-normalized queue pressure.
        "queue_low": round(queue_low, 3),  # Low queue-membership degree.
        "queue_medium": round(queue_medium, 3),  # Medium queue-membership degree.
        "queue_high": round(queue_high, 3),  # High queue-membership degree.
        "waiting_short": round(waiting_short, 3),  # Short waiting-membership degree.
        "waiting_medium": round(waiting_medium, 3),  # Medium waiting-membership degree.
        "waiting_long": round(waiting_long, 3),  # Long waiting-membership degree.
        "pedestrian_low": round(pedestrian_low, 3),  # Low pedestrian-membership degree.
        "pedestrian_medium": round(pedestrian_medium, 3),  # Medium pedestrian-membership degree.
        "pedestrian_high": round(pedestrian_high, 3),  # High pedestrian-membership degree.
        "bus_high": round(bus_high, 3),  # Waiting-bus priority membership.
        "congestion_low": round(congestion_low, 3),  # Low congestion-membership degree.
        "congestion_medium": round(congestion_medium, 3),  # Medium congestion-membership degree.
        "congestion_high": round(congestion_high, 3),  # High congestion-membership degree.
        "railway_block": round(railway_block, 3),  # Hard railway-safety membership.
        "fairness_high": round(fairness_high, 3),  # Starvation-prevention membership.
        "rule_railway_hold": round(rule_railway_hold, 2),  # Railway-rule activation strength.
        "rule_fairness": round(rule_fairness, 2),  # Fairness-rule activation strength.
        "rule_bus_priority": round(rule_bus_priority, 2),  # Bus-priority rule activation strength.
        "rule_extend_green": round(rule_extend_green, 2),  # Queue-clearing rule activation strength.
        "rule_pedestrian": round(rule_pedestrian, 2),  # Pedestrian-service rule activation strength.
        "rule_monitor": round(rule_monitor, 2),  # Adaptive-monitoring rule activation strength.
        "rule_normal": round(rule_normal, 2),  # Normal-cycle rule activation strength.
        "fuzzy_signal_priority_score": round(priority_score, 2),  # Final 0-100 movement priority score.
        "priority_level": classify_priority(priority_score),  # Report-friendly low/medium/high/critical label.
        "signal_action": signal_action,  # Selected explainable action label.
        "green_extension_sec": green_extension_sec,  # Bounded extension request consumed by the safe transition manager.
    }  # One complete explainable decision record is returned.
