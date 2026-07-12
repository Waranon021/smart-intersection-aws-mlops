# Traffic-Light Transition Safety Patch

## Purpose

This patch replaces direct green-to-red signal changes with an explicit safety sequence:

```text
current green -> 4-second yellow -> 2-second all red -> next green
```

The controller also adds:

- 20-second minimum green time before a normal adaptive switch
- 45-second maximum consecutive green time when another movement has a queue
- 8-point fuzzy-priority hysteresis margin to reduce rapid switching
- staged railway upstream hold instead of instant all-red
- staged downstream railway-clearance green
- CSV trace fields for transition stage, current group, pending target, elapsed green time, and deferred-switch reason

## Files included

```text
src/simulation/asok_makkasan_config.py
src/simulation/run_asok_makkasan_fuzzy_control.py
src/simulation/validate_asok_makkasan_sources.py
```

The previously corrected `routes.rou.xml` must remain in the project. This patch does not replace or undo the chronological flow-order correction.

## Installation

Extract the ZIP into the project root:

```text
C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
```

Choose **Replace the files in the destination** for the three Python files.

## Validation

Run from the project root:

```powershell
python -m src.simulation.validate_asok_makkasan_sources
```

Expected additional confirmation:

```text
Verified transition safety: minimum green 20s, yellow 4s, all red 2s, maximum green 45s, hysteresis margin 8.0.
```

## Final simulation run

```powershell
python -m src.simulation.run_asok_makkasan_full_pipeline
```

The full pipeline reruns both baseline and fuzzy scenarios under the same demand and random seed, then recreates all curated comparison files.

## New fuzzy CSV fields

```text
tls_transition_stage
tls_current_group
tls_transition_target
green_elapsed_sec
switch_deferred_reason
```

These fields show whether a signal was in green, yellow, all-red clearance, or railway hold. They also show which movement was active, which movement was pending, and whether a normal switch was postponed by minimum-green or hysteresis protection.

## Expected result

Emergency-braking warnings caused by instantaneous traffic-light changes should reduce substantially. A small number may still occur under severe oversaturation, short detector distance, or vehicles already close to the stop line when yellow begins. The success criterion is not necessarily zero warnings in one run; the important checks are:

- no direct `green -> red` controller transition
- every incompatible switch passes through yellow and all red
- no normal switch before the minimum green time
- fewer rapid all-red cycles
- no collision or teleport warning caused by signal logic
- network performance remains reasonable after adding safety clearance time

## Important interpretation

The new fuzzy results will differ from the previous fuzzy results because safety clearance consumes additional time. This is expected. The safer result should replace the earlier fuzzy result in the report even if the numerical improvement becomes smaller.
