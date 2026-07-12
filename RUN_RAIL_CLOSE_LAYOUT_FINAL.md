# Run the Final Rail-Close Layout

The final layout retains the short real-world-style road sections beside two railway crossings and
uses coordinated downstream clearance instead of enlarging the geometry.

## 1. Open PowerShell in the project root

```powershell
cd C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
```

## 2. Validate and build

```powershell
python -m src.simulation.validate_asok_makkasan_sources
python -m src.simulation.build_asok_makkasan_network
```

The build must print:

```text
Generated-network validation passed.
Verified detector confinement: no E2 detector crosses an adjacent lane or junction.
Verified railway topology: two real rail_crossing junctions and bidirectional train edges.
```

## 3. Inspect the geometry in SUMO-GUI

```powershell
sumo-gui -c sumo_scenario\asok_makkasan_final\simulation.sumocfg
```

This direct GUI command is for geometry inspection only. Close it before running the controlled
experiment.

## 4. Run the final experiment

```powershell
python -m src.simulation.run_asok_makkasan_full_pipeline
```

The final run must end with:

```text
Runtime result validation passed.
Verified runtime safety: protected transitions, maximum green, railway priority, and short-road spillback coordination all passed.
Asok-Makkasan full SUMO pipeline completed successfully.
```

## 5. Result locations

```text
data\sumo_outputs\
data\curated\
reports\tables\
```

## 6. Back up validated CSV files before GUI screenshots

```powershell
New-Item -ItemType Directory -Force data\final_validated_backup\sumo_outputs
New-Item -ItemType Directory -Force data\final_validated_backup\curated
Copy-Item data\sumo_outputs\*.csv data\final_validated_backup\sumo_outputs\ -Force
Copy-Item data\curated\*.csv data\final_validated_backup\curated\ -Force
```

## 7. Open the fuzzy controller in GUI mode

```powershell
$env:SUMO_GUI="1"
$env:SUMO_DELAY_MS="20"
python -m src.simulation.run_asok_makkasan_fuzzy_control
```

Closing the GUI early creates a partial raw fuzzy CSV, which is why the validated files must be
backed up first.
