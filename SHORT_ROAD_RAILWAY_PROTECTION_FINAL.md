# Final Short-Road Railway-Crossing Protection

## Purpose

This release keeps the approved rail-close layout instead of stretching the road geometry. The
upper and lower roads remain 32 m apart, the west and east signal columns remain 60 m apart, and
the real vertical railway remains connected through two SUMO `rail_crossing` junctions.

The control changes address the operating problem created by the real layout: the road sections
immediately before and after each railway crossing provide only about 6.0–9.2 m of modeled storage.
The controller must therefore coordinate the signal before the track with the signal after the
track rather than treating both intersections as independent storage locations.

## Final control priority

1. **Railway safety override** — approaching trains close the upstream road movement and clear the
   downstream side of the crossing.
2. **Short-zone downstream clearance** — the exit traffic light receives green before the entry
   movement may release another vehicle toward the track.
3. **Spillback entry hold** — a blocked downstream short zone removes the railway-entry movement
   from fuzzy selection; compatible side-road traffic is served or the entry signal remains all red.
4. **Protected transition state machine** — every incompatible change follows Green → Yellow 4 s
   → All Red 2 s → Next Green.
5. **Maximum green and fairness** — the normal 45 s maximum, 20 s minimum, hysteresis, bus priority,
   pedestrian demand, and fuzzy score operate only after railway and spillback safety conditions.

## Detector design

* Long approaches keep normal lane-area (E2) detectors.
* The four railway-adjacent entry/exit storage zones use `pos="0.1" endPos="-0.1"`, which confines
  each detector to the exact generated lane.
* The tested orange connecting road is excluded from the final network because the alternative increased gridlock and railway spillback.
* Ordinary short-zone clearance now respects a 20-second minimum side-road green and reacts to stopped/blocked traffic rather than every moving detector observation. Train protection still overrides immediately.
  count, speed, and waiting evidence are read directly through TraCI lane values.
* A generated-network validator checks detector bounds against the actual lane lengths produced by
  `netconvert`, not only against source coordinates.

## Keep-clear behavior

The central road signals, both railway crossings, the slip-lane diverge, and the slip-lane merge
explicitly use `keepClear="true"`. The fuzzy controller also checks downstream occupancy and jam
coverage because keep-clear behavior alone cannot coordinate two close traffic lights around a
railway crossing.

## Spillback thresholds

A short zone becomes blocked when stopped traffic covers a substantial portion of the limited
storage area. Separate lower release thresholds provide hysteresis so the controller does not
rapidly alternate between hold and release.

| Setting | Final value |
|---|---:|
| Lane occupancy block threshold | 75% |
| Lane jam-length block ratio | 80% |
| Blocked-lane ratio | 50% |
| Mean occupancy block threshold | 65% |
| Mean occupancy release threshold | 35% |
| Blocked-lane release ratio | 20% |

These values are prototype calibration parameters for the synthetic SUMO experiment, not field-
validated traffic-engineering timings.

## Files implementing the protection

```text
sumo_scenario/asok_makkasan_final/nodes.nod.xml
sumo_scenario/asok_makkasan_final/detectors.add.xml
src/simulation/asok_makkasan_config.py
src/simulation/asok_makkasan_metrics.py
src/simulation/run_asok_makkasan_baseline.py
src/simulation/run_asok_makkasan_fuzzy_control.py
src/simulation/validate_asok_makkasan_sources.py
src/simulation/validate_asok_makkasan_generated_network.py
src/simulation/validate_asok_makkasan_runtime_results.py
src/simulation/prepare_asok_makkasan_curated_output_no_pandas.py
src/simulation/build_asok_makkasan_network.py
```

## Final run commands

Run from the repository root:

```powershell
python -m src.simulation.validate_asok_makkasan_sources
python -m src.simulation.build_asok_makkasan_network
python -m src.simulation.run_asok_makkasan_full_pipeline
```

A final accepted run must contain all three messages:

```text
Generated-network validation passed.
Runtime result validation passed.
Asok-Makkasan full SUMO pipeline completed successfully.
```

## GUI command

```powershell
$env:SUMO_GUI="1"
$env:SUMO_DELAY_MS="20"
python -m src.simulation.run_asok_makkasan_fuzzy_control
```

The CSV output from a validated command-line run should be backed up before opening the GUI because
closing an interactive run early can leave a partial raw CSV.

## Report wording

> The road sections adjacent to the railway were retained as very short links to reflect the tightly
> spaced site layout. Rather than enlarging these links, the controller used bounded short-zone
> detectors, downstream pre-clearance, spillback entry holds, protected traffic-light transitions,
> and a hard railway-safety override. The implementation operates only within SUMO through TraCI and
> is not a field-calibrated controller for direct deployment.

## Maximum-green interaction with railway pre-clearance

When an upstream railway-entry movement reaches the 45-second maximum-green limit but the
downstream exit signal has not completed its protected transition, the controller records
`short_zone_preclear_wait`. The current non-entry movement is retained only until the downstream
exit is physically green. Entry release remains false throughout the wait, so no vehicle is sent
toward the short track-adjacent zone prematurely. The runtime validator accepts this exception only
when clearance is requested, release is still prohibited, no train is active, and the exit storage
zone is not in a hard spillback state.

## Heavy-demand calibration for the rail-close layout

The road-flow periods are 1.75 times the earlier wide-layout stress-test periods, which corresponds
to approximately 57% of the earlier arrival rate. This is not a low-traffic scenario: queues and
railway interruptions remain visible, but the demand no longer forces both controllers into total
saturation solely because the storage links were shortened to 6.0-9.2 m. Baseline and fuzzy runs
still use the same routes, flow periods, random seed, train schedule, and 3,600-second horizon.
