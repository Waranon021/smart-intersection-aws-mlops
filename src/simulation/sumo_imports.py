"""SUMO Python-tool import helper for systems where pip installation is unavailable."""

import os  # Reads the SUMO_HOME environment variable configured on the user's machine.
import sys  # Extends Python's module search path with the official SUMO tools directory.


def add_sumo_tools_to_path() -> None:  # Makes TraCI and sumolib importable from SUMO_HOME/tools.
    """Append the official SUMO tools folder to sys.path exactly once."""

    sumo_home = os.environ.get("SUMO_HOME")  # SUMO_HOME points to the extracted or installed SUMO directory.
    if not sumo_home:  # Missing SUMO_HOME prevents reliable discovery of the official Python tools.
        raise RuntimeError("SUMO_HOME is not set. Set SUMO_HOME before running the simulation.")  # Clear setup guidance is returned instead of a vague import error.

    tools_path = os.path.join(sumo_home, "tools")  # TraCI and sumolib are distributed in this official subdirectory.
    if tools_path not in sys.path:  # Duplicate path entries are avoided across repeated imports.
        sys.path.append(tools_path)  # Python can now import the SUMO-provided traci and sumolib modules.
