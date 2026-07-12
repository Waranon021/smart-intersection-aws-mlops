# Configuration File Guide

## `points_makkasan.json`

JSON does not support comments, so field explanations are documented here rather than inserted into the file and breaking the parser.

- `case_study`: common location label used in the report and project documentation;
- `sampling_points`: three Longdo API query locations used by the original AWS analytics prototype;
- `id`: stable machine-readable point key used in CSV grouping and dashboard filters;
- `name`: presentation-ready point description;
- `lon`, `lat`: query coordinates sent to the Longdo Traffic API;
- `purpose`: distinguishes the crossing reference from traffic-speed approach samples.

This JSON file belongs to the original Longdo/AWS pipeline. SUMO geometry is defined separately in `sumo_scenario/asok_makkasan_final/` and does not claim that the three API coordinates are lane-level engineering survey points.

## `project_config.yaml`

YAML comments explain AWS region, S3 prefixes, Athena database, Longdo radius, timezone, and dashboard file names. The YAML file is primarily a deployment/documentation reference; several existing scripts retain explicit constants for reproducibility.
