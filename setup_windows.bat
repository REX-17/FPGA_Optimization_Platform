@echo off
setlocal

set "PROJECT_ROOT=%~dp0"
set "OSS_ARGUMENT=%~1"
if not defined OSS_ARGUMENT if defined OSS_CAD_SUITE_HOME set "OSS_ARGUMENT=%OSS_CAD_SUITE_HOME%"

if not defined OSS_ARGUMENT (
    echo Usage: setup_windows.bat "path-to-OSS-CAD-Suite-root"
    echo Or set OSS_CAD_SUITE_HOME to the directory containing environment.bat.
    exit /b 2
)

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
set "OSS_CAD_SUITE_HOME=%OSS_ARGUMENT%"

if defined FPGA_PYTHON_EXE (
    if not exist "%FPGA_PYTHON_EXE%" (
        echo ERROR: FPGA_PYTHON_EXE was not found: "%FPGA_PYTHON_EXE%".
        exit /b 2
    )
    "%FPGA_PYTHON_EXE%" -c "import sys; assert sys.version_info[:2] == (3, 13), 'Python 3.13 is required'"
    if errorlevel 1 exit /b 2
    "%FPGA_PYTHON_EXE%" -m venv "%PROJECT_ROOT%.venv"
) else (
    py -3.13 -c "import sys; assert sys.version_info[:2] == (3, 13), 'Python 3.13 is required'"
    if errorlevel 1 (
        echo ERROR: Install Python 3.13 with the Windows Python launcher, or set FPGA_PYTHON_EXE.
        exit /b 2
    )
    py -3.13 -m venv "%PROJECT_ROOT%.venv"
)
if errorlevel 1 (
    echo ERROR: Failed to create the project virtual environment.
    exit /b 2
)

"%PROJECT_ROOT%.venv\Scripts\python.exe" -m pip install -r "%PROJECT_ROOT%requirements.txt"
if errorlevel 1 (
    echo ERROR: Python dependency installation failed.
    exit /b 4
)

call "%PROJECT_ROOT%run_gui.bat" --check "%OSS_ARGUMENT%"
exit /b %ERRORLEVEL%
