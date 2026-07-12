"""Build and validate the rail-close SUMO network from editable plain-XML source files."""

from __future__ import annotations  # Enables current type-annotation syntax consistently across supported Python versions.

import subprocess  # Launches the source validator and official netconvert executable as visible pipeline stages.
import sys  # Reuses the active Python interpreter when invoking the validation module.

from src.simulation.asok_makkasan_config import SCENARIO_DIR, SUMO_NET_FILE  # Shared paths prevent hard-coded project locations.


def main() -> None:  # Validates all source files and generates the final .net.xml output.
    """Run source validation, netconvert, and generated-lane validation for the rail-close layout."""

    validation_command = [sys.executable, "-m", "src.simulation.validate_asok_makkasan_sources"]  # Structural checks run before network generation.
    validation = subprocess.run(validation_command, check=False)  # Non-zero status is handled with a project-specific error below.
    if validation.returncode != 0:  # Invalid geometry, routes, detectors, or controller configuration must stop the build.
        raise RuntimeError("Scenario source validation failed; netconvert was not started.")  # Prevents creation of a misleading generated network.

    node_file = SCENARIO_DIR / "nodes.nod.xml"  # Node coordinates define rail-close road spacing, rail crossings, diverge, and merge points.
    edge_file = SCENARIO_DIR / "edges.edg.xml"  # Edge definitions provide lane counts, speeds, directions, rail edges, and the curved slip road.
    connection_file = SCENARIO_DIR / "connections.con.xml"  # Explicit lane connections prevent unwanted auto-generated turns.

    required_files = [node_file, edge_file, connection_file]  # These three plain-XML files are required by netconvert.
    missing_files = [str(path) for path in required_files if not path.exists()]  # Missing inputs are collected for one readable error.
    if missing_files:  # Network generation cannot continue with incomplete source files.
        raise FileNotFoundError(f"Missing SUMO source files: {missing_files}")  # Exact missing paths are reported.

    command = [  # Official netconvert command preserves the intended left-hand rail-close geometry.
        "netconvert",  # SUMO network-conversion executable found through PATH.
        "--node-files", str(node_file),  # Editable node source file.
        "--edge-files", str(edge_file),  # Editable edge source file.
        "--connection-files", str(connection_file),  # Explicit legal lane-to-lane movements.
        "--output-file", str(SUMO_NET_FILE),  # Generated network destination used by baseline, fuzzy, and GUI runs.
        "--lefthand", "true",  # Thailand uses left-hand traffic.
        "--no-turnarounds", "true",  # Automatic U-turns are disabled.
        "--tls.default-type", "static",  # Auto-generated static programs form the fixed-time baseline condition.
        "--junctions.corner-detail", "8",  # Extra corner detail improves the compact junction and curved-slip visualization.
    ]  # Command list avoids shell quoting issues on Windows paths.

    completed = subprocess.run(command, check=False)  # netconvert writes its normal validation messages directly to the terminal.
    if completed.returncode != 0:  # Any netconvert geometry or connection error must stop the experiment.
        raise RuntimeError(f"netconvert failed with exit code {completed.returncode}")  # Exit code supports troubleshooting.

    generated_validation_command = [  # The post-build check uses actual netconvert lane lengths rather than source-coordinate estimates.
        sys.executable,
        "-m",
        "src.simulation.validate_asok_makkasan_generated_network",
    ]
    generated_validation = subprocess.run(generated_validation_command, check=False)
    if generated_validation.returncode != 0:
        raise RuntimeError(
            "Generated-network validation failed; detector placement or railway topology is unsafe."
        )

    print("Success.")  # Simple success marker remains compatible with previous presentation instructions.
    print(f"Final rail-close Asok-Makkasan network created: {SUMO_NET_FILE}")  # Generated file path is shown for GUI access.


if __name__ == "__main__":  # Supports direct execution and `python -m` execution from the project root.
    main()  # Starts validation and network generation.
