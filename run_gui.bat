@echo off
setlocal EnableExtensions EnableDelayedExpansion

set "PROJECT_ROOT=%~dp0"
set "CHECK_ONLY="
set "OSS_ARGUMENT="

if /I "%~1"=="--check" (
    set "CHECK_ONLY=1"
    set "OSS_ARGUMENT=%~2"
) else (
    set "OSS_ARGUMENT=%~1"
)

if not defined OSS_ARGUMENT if defined OSS_CAD_SUITE_HOME set "OSS_ARGUMENT=%OSS_CAD_SUITE_HOME%"

if defined OSS_ARGUMENT (
    if not exist "%OSS_ARGUMENT%\environment.bat" (
        echo ERROR: environment.bat was not found under "%OSS_ARGUMENT%".
        exit /b 2
    )
    call "%OSS_ARGUMENT%\environment.bat"
    if errorlevel 1 (
        echo ERROR: OSS CAD Suite environment activation failed.
        exit /b 2
    )
    set "FPGA_OSS_CAD_SUITE_HOME=%OSS_ARGUMENT%"
) else (
    where yosys.exe >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Set OSS_CAD_SUITE_HOME, pass the suite directory, or activate its environment first.
        exit /b 2
    )
)

set "PROJECT_PYTHON="
if defined FPGA_PYTHON_EXE set "PROJECT_PYTHON=%FPGA_PYTHON_EXE%"
if not defined PROJECT_PYTHON if exist "%PROJECT_ROOT%.venv\Scripts\python.exe" set "PROJECT_PYTHON=%PROJECT_ROOT%.venv\Scripts\python.exe"

if defined PROJECT_PYTHON (
    if not exist "%PROJECT_PYTHON%" (
        echo ERROR: Python interpreter was not found: "%PROJECT_PYTHON%".
        exit /b 2
    )
    "%PROJECT_PYTHON%" -c "import sys; assert sys.version_info[:2] == (3, 13), 'Python 3.13 is required'; import flask, plotly, graphviz"
    if errorlevel 1 (
        echo ERROR: Python 3.13 or a required Python package is unavailable. Run setup_windows.bat.
        exit /b 2
    )
    if defined CHECK_ONLY (
        rem Keep running through the tool availability checks below.
    ) else (
        "%PROJECT_PYTHON%" "%PROJECT_ROOT%app.py"
        exit /b !ERRORLEVEL!
    )
) else (
    py -3.13 -c "import sys; assert sys.version_info[:2] == (3, 13), 'Python 3.13 is required'; import flask, plotly, graphviz"
    if errorlevel 1 (
        echo ERROR: Python 3.13 or a required Python package is unavailable. Set FPGA_PYTHON_EXE or run setup_windows.bat.
        exit /b 2
    )
    if defined CHECK_ONLY (
        rem Keep running through the tool availability checks below.
    ) else (
        py -3.13 "%PROJECT_ROOT%app.py"
        exit /b !ERRORLEVEL!
    )
)

echo Python 3.13 and Flask, Plotly, and Graphviz Python packages: OK

for %%T in (yosys.exe iverilog.exe vvp.exe nextpnr-ecp5.exe nextpnr-ice40.exe icepack.exe ecppack.exe dot.exe) do (
    where %%T >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Required executable %%T was not found on PATH.
        exit /b 3
    )
    echo %%T: OK
)

if defined CHECK_ONLY (
    echo Setup check passed. Start the GUI by running run_gui.bat.
    exit /b 0
)

endlocal
