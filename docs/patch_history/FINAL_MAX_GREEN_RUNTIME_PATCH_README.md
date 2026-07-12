# Final Maximum-Green Runtime Patch

## Purpose

This patch closes the remaining traffic-light transition issue found in the latest fuzzy-control CSV.
The configuration already declared a maximum normal green of 45 seconds, but the previous runner
checked that limit only during 10-second fuzzy reviews and only when a queued competitor was selected.
Observed green intervals could therefore continue beyond 45 seconds without a clear runtime reason.

The final runner now checks the maximum-green rule every simulation second.

## Final control sequence

```text
Minimum green: 20 seconds
Normal maximum green: 45 seconds when competing demand exists
Yellow transition: 4 seconds
All-red clearance: 2 seconds
Priority hysteresis: 8 fuzzy-score points
Railway safety: highest-priority override
```

At 45 seconds:

1. Alternative movement groups are checked for real demand.
2. A queued vehicle, detected moving vehicle, or delayed bus counts as a competing traffic call.
3. The best competing movement is selected using fairness, bus priority, waiting time, queue pressure,
   and fuzzy priority.
4. The current green changes through `green -> yellow -> all red -> next green`.

Two documented exceptions are allowed:

- `no_competing_demand`: the signal rests in green because switching to an empty movement would waste
  yellow/all-red time and reduce safety and capacity.
- `railway_downstream_clearance`: railway protection intentionally keeps the downstream clearance
  movement open while a crossing event is active.

These exceptions are not hidden. Every second is written to the fuzzy CSV and checked by the new
runtime validator.

## Files in this patch

```text
src/simulation/run_asok_makkasan_fuzzy_control.py
src/simulation/validate_asok_makkasan_runtime_results.py
src/simulation/run_asok_makkasan_full_pipeline.py
src/simulation/validate_asok_makkasan_sources.py
FINAL_MAX_GREEN_RUNTIME_PATCH_README.md
```

No geometry, route demand, detector, fuzzy-membership, baseline, or AWS files are replaced.
The chronologically sorted `routes.rou.xml` already installed in the project remains unchanged.

## Installation

Extract the ZIP directly into the project root:

```text
C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
```

Select **Replace the files in the destination**.

The final paths must look like:

```text
smart-intersection-aws-mlops\
├── src\
│   └── simulation\
│       ├── run_asok_makkasan_fuzzy_control.py
│       ├── validate_asok_makkasan_runtime_results.py
│       ├── run_asok_makkasan_full_pipeline.py
│       └── validate_asok_makkasan_sources.py
└── FINAL_MAX_GREEN_RUNTIME_PATCH_README.md
```

## Source validation

```powershell
cd C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
python -m src.simulation.validate_asok_makkasan_sources
```

Expected additional confirmation:

```text
Verified max-green enforcement: per-second competing-demand check and automatic runtime CSV validation.
```

## Final complete run

```powershell
python -m src.simulation.run_asok_makkasan_full_pipeline
```

The pipeline now runs five stages:

```text
1. Build network
2. Run fixed-time baseline
3. Run final fuzzy controller
4. Validate observed runtime transition safety
5. Generate curated and report-ready CSV files
```

The run is final-ready only when this line appears:

```text
Runtime result validation passed.
```

The validator also reports:

```text
Completed yellow intervals
Completed all-red intervals
Maximum-green cap transition events
Maximum normal green elapsed before transition
Documented max-green exception seconds
```

## New fuzzy CSV evidence fields

```text
max_green_limit_sec
max_green_cap_active
max_green_override_reason
competing_demand_count
```

Interpretation:

- `max_green_limit_sec`: configured normal cap, currently 45 seconds.
- `max_green_cap_active`: true on the second the cap starts a safe transition.
- `max_green_override_reason`: blank during normal operation; records only a justified exception.
- `competing_demand_count`: number of alternative movement groups currently requesting service.

## Final acceptance criteria before GUI screenshots

The console must show all of the following:

```text
Route file should be sorted by departure time        -> must not appear
emergency braking / emergency stop                   -> should not appear from signal transition
Runtime result validation passed.                    -> must appear
Asok-Makkasan full SUMO pipeline completed successfully. -> must appear
```

A remaining `Shape for junction 'west_vertical_slip_diverge'` message is a nonfatal geometric-shape
warning from netconvert. It does not indicate a signal-state, route-order, or fuzzy-runtime failure,
and the previously reviewed GUI geometry remains the source for visual confirmation.
