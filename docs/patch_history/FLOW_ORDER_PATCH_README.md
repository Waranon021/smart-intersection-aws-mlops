# Asok–Makkasan SUMO Flow-Order Patch

## Purpose

This patch fixes the SUMO warning:

```text
Route file should be sorted by departure time, ignoring '...'
```

The original `routes.rou.xml` grouped flows by road direction. Some flows with `begin="0"`
appeared after flows that started at `120`, `180`, or later. SUMO reads route demand
incrementally, so an out-of-order flow may be ignored even though the simulation continues.
That behavior makes baseline-versus-fuzzy results incomplete and unsuitable as final evidence.

## Files included

```text
sumo_scenario/asok_makkasan_final/routes.rou.xml
src/simulation/validate_asok_makkasan_sources.py
```

### `routes.rou.xml`

All `<flow>` and `<vehicle>` elements are ordered by the first possible departure time:

```text
0, 15, 20, 30, 30, 35, 45, 120, 180, 240, 300, 360, 420, 780, 1860, 2940
```

The traffic volumes, route paths, vehicle parameters, bus periods, train events, and random
behavior settings are unchanged. Only demand-element order and explanatory XML comments are
changed, preserving a fair comparison with the previous scenario design.

### `validate_asok_makkasan_sources.py`

The validator now checks:

- every flow and vehicle references an existing route;
- every flow has a valid begin/end range;
- every flow uses a positive period;
- all flow begin times and vehicle depart times are nondecreasing.

A future out-of-order edit will stop validation before SUMO runs and produces incomplete data.

## Installation

Extract this ZIP into the repository root and allow Windows to replace the two existing files:

```text
C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
```

The ZIP already contains the correct folder structure, so the final locations must be:

```text
C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops\sumo_scenario\asok_makkasan_final\routes.rou.xml
C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops\src\simulation\validate_asok_makkasan_sources.py
```

## Validation command

Run from the repository root:

```powershell
cd C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
python -m src.simulation.validate_asok_makkasan_sources
```

Expected additional line:

```text
Chronologically ordered demand elements: 23
```

## Final rerun

Run the complete pipeline again so all CSV files are overwritten with demand-complete results:

```powershell
python -m src.simulation.run_asok_makkasan_full_pipeline
```

The final console must not contain:

```text
Route file should be sorted by departure time
ignoring 'cars_lower'
ignoring 'cars_left_turn_slip'
```

## Final output files to inspect

```text
data/sumo_outputs/asok_makkasan_baseline_results.csv
data/sumo_outputs/asok_makkasan_fuzzy_control_results.csv
data/curated/asok_makkasan_signal_control_summary.csv
data/curated/asok_makkasan_signal_control_comparison.csv
data/curated/asok_makkasan_signal_control_overall.csv
```

The slip-lane approach should no longer remain zero for all 3,600 steps because its car and
motorcycle flows are now loaded in chronological order.

## Other warnings

The following messages are not changed by this patch:

```text
Warning: Shape for junction 'west_vertical_slip_diverge' has distance ...
Warning: Vehicle ... performs emergency braking ...
```

The junction-shape message is a non-fatal netconvert geometry warning; the generated network and
GUI can still be used when the road shape is visually correct. A single emergency-braking event
is also not evidence that the experiment failed. It represents a microscopic vehicle interaction
near a queue or signal transition. Repeated emergency-braking or collision warnings would require
separate traffic-demand or car-following calibration.

No geometry, fuzzy-rule threshold, signal timing, traffic volume, or vehicle behavior parameter is
changed in this patch. This prevents multiple experimental variables from being changed at the
same time before the final comparison run.
