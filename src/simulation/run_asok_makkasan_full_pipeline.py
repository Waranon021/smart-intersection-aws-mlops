"""Beginner-friendly orchestrator for the final rail-close SUMO experiment."""

from __future__ import annotations  # Enables current type-annotation syntax consistently across supported Python versions.

import subprocess  # Runs each pipeline stage as an isolated process with a visible exit status.
import sys  # Reuses the active Python interpreter for every module command.


COMMANDS = [  # Ordered stages prevent report CSV generation before safety validation succeeds.
    [sys.executable, "-m", "src.simulation.build_asok_makkasan_network"],  # Rebuild and validate the rail-close generated network from editable XML.
    [sys.executable, "-m", "src.simulation.run_asok_makkasan_baseline"],  # Run the fixed-time benchmark under the shared demand file.
    [sys.executable, "-m", "src.simulation.run_asok_makkasan_fuzzy_control"],  # Run the adaptive fuzzy controller with protected transitions.
    [sys.executable, "-m", "src.simulation.validate_asok_makkasan_runtime_results"],  # Verify transitions, max green, railway priority, and short-road coordination from the actual CSV.
    [sys.executable, "-m", "src.simulation.prepare_asok_makkasan_curated_output_no_pandas"],  # Create combined, summary, comparison, and report-ready CSV files.
]  # One list provides a single source of truth for the end-to-end command order.


def main() -> None:  # Executes every required experiment stage and stops at the first failure.
    """Run the complete rail-close build, experiment, safety validation, and reporting pipeline."""

    for command in COMMANDS:  # Each stage is launched only after the previous stage returns successfully.
        print(f"Running: {' '.join(command)}", flush=True)  # Forced flushing shows the stage boundary before the child process begins.
        unbuffered_command = [command[0], "-u", *command[1:]]  # Python -u forwards child heartbeat lines immediately through PowerShell.
        completed = subprocess.run(unbuffered_command, check=False)  # Non-zero status is handled explicitly instead of producing partial results.
        if completed.returncode != 0:  # Any build, simulation, validation, or export failure stops the pipeline.
            raise RuntimeError(f"Pipeline stopped because command failed: {' '.join(command)}")  # Failed stage is identified precisely.
    print("Asok-Makkasan full SUMO pipeline completed successfully.")  # Final marker confirms that build, both simulations, runtime safety, and reporting all passed.


if __name__ == "__main__":  # Supports `python -m src.simulation.run_asok_makkasan_full_pipeline`.
    main()  # Starts the complete experiment workflow.
