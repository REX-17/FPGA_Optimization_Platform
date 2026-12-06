from error_handler import (
    run_tool,
    raise_tool_error
)


import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "outputs"

def check_iverilog():

    result = subprocess.run(
        ["iverilog", "-V"],
        capture_output=True,
        text=True,
        check=True
    )

    subprocess.run(
        ["vvp", "-V"],
        capture_output=True,
        text=True,
        check=True
    )

    print("\nIcarus Verilog connected successfully.")
    print(result.stdout.splitlines()[0])

def get_testbench():

    user_input = input(
        "\nEnter testbench path "
        "(press Enter to skip simulation): "
    ).strip().strip('"')

    if not user_input:
        return None

    path = Path(user_input).resolve()

    if not path.is_file():

        raise FileNotFoundError(
            f"Testbench not found: {path}"
        )

    if path.suffix.lower() not in [".v", ".sv"]:

        raise ValueError("Unsupported testbench format.")

    if path.stat().st_size == 0:

        raise ValueError("Testbench is empty.")

    return path

def run_simulation(rtl_files, testbench, top_module):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    executable = OUTPUT_DIR / "simulation.vvp"
    compile_log = OUTPUT_DIR / "compile_log.txt"
    simulation_log = OUTPUT_DIR / "simulation_log.txt"
    waveform_path = OUTPUT_DIR / "waveform.vcd"

    # Remove previous simulation outputs
    executable.unlink(missing_ok=True)
    simulation_log.unlink(missing_ok=True)
    waveform_path.unlink(missing_ok=True)

    # Compile RTL and testbench
    command = [
        "iverilog",
        "-g2012",
        "-s", top_module,
        "-o", str(executable)
    ]

    command.extend(
        str(Path(file).resolve())
        for file in rtl_files
    )

    command.append(str(testbench.resolve()))

    print("\nCompiling RTL and testbench...")

    compilation = run_tool(
        command=command,
        log_path=compile_log,
        tool_name="Icarus Verilog compilation",
        timeout=60,
        cwd=PROJECT_ROOT
    )

    raise_tool_error(
        compilation,
        "Icarus Verilog compilation",
        compile_log
    )

    if compilation.returncode != 0:

        raise RuntimeError(
            f"Simulation compilation failed. "
            f"Check {compile_log}"
        )

    print("Compilation successful.")
    print("Running functional simulation...")

    # Execute compiled simulation
    simulation = run_tool(
        command=["vvp", str(executable)],
        log_path=simulation_log,
        tool_name="Icarus Verilog simulation",
        timeout=60,
        cwd=OUTPUT_DIR
    )

    # Extract verification status
    output_lines = [
        line.strip()
        for line in simulation.stdout.splitlines()
    ]

    if (
        simulation.returncode != 0
        or "VERIFICATION_STATUS: FAIL" in output_lines
    ):

        verification_status = "FAIL"

    elif "VERIFICATION_STATUS: PASS" in output_lines:

        verification_status = "PASS"

    else:

        verification_status = "UNVERIFIED"

    return {
        "success": simulation.returncode == 0,
        "verification_status": verification_status,
        "returncode": simulation.returncode,
        "output": simulation.stdout,
        "errors": simulation.stderr,
        "compile_log": str(compile_log),
        "simulation_log": str(simulation_log)
    }

def print_simulation_report(results):

    print("\n" + "=" * 50)
    print("FUNCTIONAL SIMULATION REPORT")
    print("=" * 50)

    if results["success"]:

        print("\nSimulation execution successful.")

    else:

        print("\nSimulation execution failed.")

    print(
        f"\nVerification Status: "
        f"{results['verification_status']}"
    )

    print("\n--- SIMULATION OUTPUT ---")
    print(results["output"])

    if results["errors"]:

        print("\n--- SIMULATION ERRORS ---")
        print(results["errors"])

    print(
        f"\nCompilation Log: "
        f"{results['compile_log']}"
    )

    print(
        f"Simulation Log: "
        f"{results['simulation_log']}"
    )