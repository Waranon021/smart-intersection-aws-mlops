# Code Documentation Audit

## Documentation standard applied

The final rail-close package uses three documentation levels:

1. Module docstrings explain each file's purpose, assumptions, and pipeline connection.
2. Section comments explain related operations and the reason for each control stage.
3. Inline `#` comments explain important executable statements, thresholds, mappings, output fields,
   safety decisions, and validation failures.

Comments are intentionally attached to meaningful operations rather than repetitive closing brackets
or obvious list punctuation, because artificial comments on every symbol would reduce readability.

## Files re-audited for the final release

- `src/decision/fuzzy_signal_controller.py`
- `src/simulation/asok_makkasan_config.py`
- `src/simulation/asok_makkasan_metrics.py`
- `src/simulation/build_asok_makkasan_network.py`
- `src/simulation/run_asok_makkasan_baseline.py`
- `src/simulation/run_asok_makkasan_fuzzy_control.py`
- `src/simulation/validate_asok_makkasan_sources.py`
- `src/simulation/validate_asok_makkasan_generated_network.py`
- `src/simulation/validate_asok_makkasan_runtime_results.py`
- `src/simulation/prepare_asok_makkasan_curated_output_no_pandas.py`
- `src/simulation/run_asok_makkasan_full_pipeline.py`
- all plain SUMO XML files in `sumo_scenario/asok_makkasan_final/`

## Safety and short-road logic documented in code

- two real railway crossings and bidirectional train movement;
- explicit keep-clear junctions;
- exact `pos/endPos` detector bounds on short links;
- explicit blue-box straight/left connections and exclusion of the rejected orange connector;
- entry and exit short-zone occupancy/jam measurements;
- hysteresis-based spillback detection and release;
- downstream pre-clearance before railway-entry green;
- entry hold when downstream storage is blocked;
- railway safety priority above all road rules;
- minimum green, yellow, all-red, and maximum green;
- fairness, bus priority, pedestrian demand, and fuzzy selection;
- generated-network validation using actual netconvert lane lengths;
- runtime CSV validation of both signal transitions and corridor coordination.

## Final geometry interpretation

- Upper/lower road centerlines remain 32 m apart.
- West/east traffic-light columns remain 60 m apart.
- Generated railway-adjacent road links remain approximately 6.0-9.2 m long.
- The geometry is not enlarged to remove congestion; controller coordination handles the limited
  storage represented by the short links.

## Final short-road coordination additions

The final package documents the following runtime branches directly beside the relevant Python
statements using `#` comments and also with module/function docstrings:

- exact short-zone detector measurement and latch hysteresis;
- validation that the rejected orange connector has no edge, route, detector, or movement group;
- downstream exit pre-clearance before railway-entry green;
- railway and spillback hard holds;
- protected green → yellow → all-red → next-green transitions;
- maximum-green pre-clearance waiting and its runtime validation;
- final end-of-step release-permission recomputation.
