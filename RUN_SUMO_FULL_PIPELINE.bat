@echo off
REM ============================================================================
REM RUN_SUMO_FULL_PIPELINE.bat
REM Runs the final rail-close baseline/fuzzy experiment and all quality gates.
REM ============================================================================
cd /d "%~dp0"

REM The Python orchestrator rebuilds the network, validates generated detector
REM bounds, runs both scenarios, validates transitions and short-road coordination,
REM and creates curated/report CSV files.
echo Running the final rail-close SUMO pipeline...
python -m src.simulation.run_asok_makkasan_full_pipeline
if errorlevel 1 goto :error

echo.
echo Final rail-close SUMO pipeline completed successfully.
pause
exit /b 0

:error
echo.
echo Final rail-close SUMO pipeline failed. Review the first error shown above.
pause
exit /b 1
