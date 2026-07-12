@echo off
REM ============================================================================
REM OPEN_SUMO_GUI.bat
REM Validates, rebuilds, and opens the final rail-close SUMO geometry.
REM ============================================================================
cd /d "%~dp0"

REM Validate 32 m road spacing, 60 m signal spacing, railway crossings, bounded
REM short-zone detectors, direct 0.2 m lane monitors, and controller safety rules.
echo Validating the final rail-close SUMO source files...
python -m src.simulation.validate_asok_makkasan_sources
if errorlevel 1 goto :error

REM Rebuild the network and verify detector bounds against actual generated lanes.
echo Building and validating the final rail-close network...
python -m src.simulation.build_asok_makkasan_network
if errorlevel 1 goto :error

REM Open step zero for geometry and detector-placement screenshots only.
cd /d "%~dp0sumo_scenario\asok_makkasan_final"
sumo-gui -c simulation.sumocfg
exit /b 0

:error
echo.
echo SUMO GUI could not be opened because validation or network building failed.
pause
exit /b 1
