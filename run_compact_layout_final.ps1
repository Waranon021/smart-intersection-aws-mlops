# Run this script from the extracted repository root.                                  # The working directory must contain README.md and src/.
$ErrorActionPreference = "Stop"                                                       # PowerShell stops immediately when a command fails.

python -m src.simulation.validate_asok_makkasan_sources                               # Validates geometry, routes, short-zone detectors, railway topology, and safety rules.
python -m src.simulation.build_asok_makkasan_network                                  # Rebuilds the network and checks detector bounds against generated lane lengths.
python -m src.simulation.run_asok_makkasan_full_pipeline                              # Runs baseline, fuzzy coordination, runtime validation, and report-table creation.

Write-Host "Rail-close pipeline finished. Review data\curated and reports\tables."     # Final output locations are displayed for the report workflow.
