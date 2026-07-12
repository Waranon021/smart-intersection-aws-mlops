# Runtime progress and speed patch

This patch addresses a run that appears to stop at `run_asok_makkasan_baseline`.

## Root cause

The baseline and fuzzy runners disabled SUMO per-step logging and printed only after all 3,600
simulation seconds were complete. The detailed short-road dataset also performs many TraCI calls,
so PowerShell could remain visually unchanged for several minutes even while SUMO was advancing.

## Changes

- Prints an immediate startup message for baseline and fuzzy runs.
- Prints progress every 100 simulated seconds by default.
- Forces unbuffered child-process output through the full pipeline.
- Avoids duplicate waiting-time TraCI queries during bus-priority checks.
- Filters deterministic `train_...` IDs locally before reading train position, avoiding a vehicle-class
  TraCI query for every active road vehicle every second.
- Does not change geometry, traffic demand, fuzzy rules, signal safety, detector definitions, or KPI formulas.

## Installation

Extract this ZIP into the project root and replace the four existing files.

## Run

```powershell
cd C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
Stop-Process -Name sumo,sumo-gui -Force -ErrorAction SilentlyContinue
Remove-Item Env:SUMO_GUI -ErrorAction SilentlyContinue
Remove-Item Env:SUMO_DELAY_MS -ErrorAction SilentlyContinue
$env:SUMO_PROGRESS_INTERVAL="100"
python -m src.simulation.run_asok_makkasan_full_pipeline
```

Expected heartbeat:

```text
Starting fixed-time baseline TraCI run...
[Baseline] step 1/3600 | active=... | expected=... | elapsed=...s
[Baseline] step 100/3600 | active=... | expected=... | elapsed=...s
```

A changing step number confirms that the run is active. If step 1 does not appear within about
30 seconds, run the baseline module directly so any TraCI/SUMO error is shown without the parent
pipeline:

```powershell
python -u -m src.simulation.run_asok_makkasan_baseline
```
