from error_handler import (
    run_tool,
    raise_tool_error
)

import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def check_yosys():

    result = subprocess.run(
        ["yosys", "-V"],
        capture_output=True,
        text=True,
        check=True
    )

    print("Yosys connected successfully.")
    print(result.stdout.strip())


def generate_netlist(rtl_files, top_module=None):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    netlist_path = OUTPUT_DIR / "rtl_netlist.json"
    log_path = OUTPUT_DIR / "yosys_log.txt"

    commands = []

    for file in rtl_files:

        file = Path(file)
        file_path = file.as_posix()

        if file.suffix.lower() == ".sv":

            commands.append(
                f'read_verilog -sv "{file_path}"'
            )

        else:

            commands.append(
                f'read_verilog "{file_path}"'
            )

    hierarchy_command = (
        f"hierarchy -check -top {top_module}"
        if top_module
        else "hierarchy -check -auto-top"
    )

    commands.extend([
        hierarchy_command,
        "proc",
        "opt",
        "check -assert",
        "stat",
        f'write_json "{netlist_path.as_posix()}"'
    ])

    yosys_script = "; ".join(commands)

    print("\nExecuting Yosys...")

    netlist_path.unlink(missing_ok=True)

    result = run_tool(
        command=["yosys", "-p", yosys_script],
        log_path=log_path,
        tool_name="Yosys RTL analysis",
        timeout=120
    )

    raise_tool_error(
        result,
        "Yosys RTL analysis",
        log_path
    )

    if result.returncode != 0:

        raise RuntimeError(
            f"Yosys execution failed. Check {log_path}"
        )

    if not netlist_path.is_file():

        raise RuntimeError(
            "Netlist was not generated."
        )

    print("Yosys execution successful.")
    print(f"Netlist generated: {netlist_path}")
    print(f"Log saved: {log_path}")

    return netlist_path


def synthesize_rtl(rtl_files, top_module=None):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    netlist_path = OUTPUT_DIR / "synthesized_netlist.json"
    verilog_path = OUTPUT_DIR / "synthesized_design.v"
    log_path = OUTPUT_DIR / "synthesis_log.txt"

    commands = []

    for file in rtl_files:

        file = Path(file)
        file_path = file.as_posix()

        if file.suffix.lower() == ".sv":

            commands.append(
                f'read_verilog -sv "{file_path}"'
            )

        else:

            commands.append(
                f'read_verilog "{file_path}"'
            )

    hierarchy_command = (
        f"hierarchy -check -top {top_module}"
        if top_module
        else "hierarchy -check -auto-top"
    )

    synthesis_command = (
        f"synth -top {top_module} -flatten"
        if top_module
        else "synth -auto-top -flatten"
    )

    commands.extend([
        hierarchy_command,
        synthesis_command,
        "check -assert",
        "stat",
        f'write_json "{netlist_path.as_posix()}"',
        f'write_verilog -noattr "{verilog_path.as_posix()}"'
    ])

    yosys_script = "; ".join(commands)

    netlist_path.unlink(missing_ok=True)
    verilog_path.unlink(missing_ok=True)

    print("\nExecuting generic logic synthesis...")

    result = run_tool(
        command=["yosys", "-p", yosys_script],
        log_path=log_path,
        tool_name="Yosys generic synthesis",
        timeout=300
    )

    raise_tool_error(
        result,
        "Yosys generic synthesis",
        log_path
    )

    if result.returncode != 0:

        raise RuntimeError(
            f"Synthesis failed. Check {log_path}"
        )

    if not netlist_path.is_file() or not verilog_path.is_file():

        raise RuntimeError(
            "Synthesized output files were not generated."
        )

    print("Generic synthesis completed successfully.")

    print(f"Synthesized netlist: {netlist_path}")
    print(f"Synthesized Verilog: {verilog_path}")
    print(f"Synthesis log: {log_path}")

    return netlist_path