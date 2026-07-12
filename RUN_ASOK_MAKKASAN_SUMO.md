# Final Asok–Makkasan SUMO Scenario — Beginner Run Guide

> **Final release notice:** Follow [`RUN_RAIL_CLOSE_LAYOUT_FINAL.md`](RUN_RAIL_CLOSE_LAYOUT_FINAL.md). The current package retains 32 m road spacing, 60 m signal-column spacing, two real railway crossings, and coordinated short-road spillback protection.


## 1. Scenario scope

The cleaned scenario contains:

- a straight upper one-way carriageway with 3 lanes before and 4 lanes after the railway;
- a straight lower one-way carriageway with 4 lanes before and 5 lanes after the railway;
- a lower-left 4-lane northbound approach;
- a curved one-way, one-lane left-turn slip road;
- pink-box side roads modeled as **two-lane bidirectional roads**, one lane per direction;
- blue-box approaches that allow straight or left-turn movements;
- no orange-box connecting road; the tested reopening was rejected because it increased gridlock and railway spillback;
- one central bidirectional railway corridor;
- two real SUMO `rail_crossing` nodes;
- passenger cars, motorcycles, buses, and three deterministic train events;
- fuzzy inputs for queue length, waiting time, simulated pedestrian demand, bus priority, and congestion level;
- fairness protection, bounded green extension, all-red transitions, and railway safety override.

The scenario is a controlled simplified representation rather than survey-grade GIS or deployed traffic-signal engineering.

## 2. Extract the full clean ZIP

Recommended folder:

```text
C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
```

The project root should directly contain:

```text
README.md
CODE_PRESENTATION_GUIDE.md
src\
sumo_scenario\asok_makkasan_final\
data\
reports\
```

## 3. Confirm SUMO environment

Open a new PowerShell terminal:

```powershell
echo $env:SUMO_HOME
sumo --version
netconvert --version
```

Expected environment path:

```text
C:\sumo-1.27.1
```

The SUMO scripts load TraCI from `%SUMO_HOME%\tools`. `pip install traci` and `pip install sumolib` are unnecessary.

## 4. Validate source files

Run from the repository root:

```powershell
cd C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
python -m src.simulation.validate_asok_makkasan_sources
```

Expected checks include:

```text
Source validation passed.
Verified feature: one-way, one-lane curved left-turn slip road.
Verified final proposal: pink roads are bidirectional, blue approaches allow straight/left, and the rejected orange connector is absent.
Verified feature: two real SUMO rail_crossing nodes and bidirectional train routes.
```

## 5. Build the generated network

```powershell
python -m src.simulation.build_asok_makkasan_network
```

The build module runs validation first, then calls `netconvert`.

Generated file:

```text
sumo_scenario\asok_makkasan_final\asok_makkasan_final.net.xml
```

Editable source files:

```text
nodes.nod.xml
edges.edg.xml
connections.con.xml
routes.rou.xml
detectors.add.xml
simulation.sumocfg
```

Do not edit the generated `.net.xml` manually. Rebuild after changing plain XML.

## 6. Inspect geometry in SUMO GUI

```powershell
cd sumo_scenario\asok_makkasan_final
sumo-gui -c simulation.sumocfg
```

Geometry checklist:

1. upper and lower horizontal roads remain straight;
2. railway runs vertically through both carriageways;
3. curved one-lane slip road appears in the lower-left quadrant;
4. upper-left outer road displays one lane entering and one lane leaving;
5. upper-right outer road displays one lane entering and one lane leaving;
6. lower-right outer road displays one lane entering and one lane leaving;
7. cyan overlays are lane-area detectors, not railway tracks.

For a cleaner screenshot, hide detector visualization in SUMO GUI display settings.

## 7. Run fixed-time baseline

Return to the project root:

```powershell
cd C:\Users\Waranon-021\Desktop\smart-intersection-aws-mlops
python -m src.simulation.run_asok_makkasan_baseline
```

Output:

```text
data\sumo_outputs\asok_makkasan_baseline_results.csv
```

The baseline records all inputs and railway states but does not issue fuzzy signal commands.

## 8. Run fuzzy control

```powershell
python -m src.simulation.run_asok_makkasan_fuzzy_control
```

Output:

```text
data\sumo_outputs\asok_makkasan_fuzzy_control_results.csv
```

Each incoming approach has an explicit movement group, while lane connections preserve the blue-box straight/left options without an orange central connector.

## 9. Run fuzzy control in GUI mode

```powershell
$env:SUMO_GUI="1"
$env:SUMO_DELAY_MS="150"
python -m src.simulation.run_asok_makkasan_fuzzy_control
```

Slower animation:

```powershell
$env:SUMO_DELAY_MS="250"
python -m src.simulation.run_asok_makkasan_fuzzy_control
```

Remove temporary variables:

```powershell
Remove-Item Env:SUMO_GUI
Remove-Item Env:SUMO_DELAY_MS
```

Useful screenshot moments:

- normal mixed traffic before second 780;
- first train approach near second 780;
- road vehicles stopped at an automatic railway crossing;
- queue discharge after a train clears;
- buses waiting inside detectors;
- two-way vehicle movement on the circled two-lane roads.

## 10. Create report-ready CSV tables without pandas

```powershell
python -m src.simulation.prepare_asok_makkasan_curated_output_no_pandas
```

Outputs:

```text
data\curated\asok_makkasan_signal_control_results.csv
data\curated\asok_makkasan_signal_control_summary.csv
data\curated\asok_makkasan_signal_control_comparison.csv
data\curated\asok_makkasan_signal_control_overall.csv
reports\tables\asok_makkasan_signal_control_summary.csv
reports\tables\asok_makkasan_signal_control_comparison.csv
reports\tables\asok_makkasan_signal_control_overall.csv
```

## 11. Run all stages with one command

```powershell
python -m src.simulation.run_asok_makkasan_full_pipeline
```

Windows helper:

```text
RUN_SUMO_FULL_PIPELINE.bat
```

GUI helper:

```text
OPEN_SUMO_GUI.bat
```

## 12. Result interpretation

For `asok_makkasan_signal_control_comparison.csv`:

- negative `waiting_time_change_pct`: lower fuzzy waiting time;
- negative `queue_pressure_change_pct`: lower lane-normalized fuzzy queue;
- positive `speed_change_pct`: higher fuzzy speed;
- negative `congestion_change_pct`: lower fuzzy congestion;
- `controlled_edge_ids`: actual incoming edges served together;
- `controlled_approach=true`: included in traffic-signal controller evaluation;
- `interpretation_scope=monitored_uncontrolled_slip`: slip-road result must not be presented as fuzzy signal control.

The overall table must be checked together with every approach row. A favorable network average does not justify ignoring a severely deteriorated movement.

## 13. Suggested report wording

> The final SUMO proposal retains the pink-box roads as normal two-lane bidirectional roads and allows blue-box approaches to continue straight or turn left. A four-lane orange connector was simulated but rejected after it increased gridlock and railway spillback, so no vehicle edge remains in that area. The railway remains a bidirectional rail corridor with two automatic SUMO rail-crossing nodes.
