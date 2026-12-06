import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "outputs"


class ToolExecutionError(RuntimeError):

    pass


def prepare_outputs():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    generated_files = [
        "rtl_netlist.json",
        "yosys_log.txt",
        "simulation.vvp",
        "compile_log.txt",
        "simulation_log.txt",
        "waveform.vcd",
        "synthesized_netlist.json",
        "synthesized_design.v",
        "synthesis_log.txt",
        "analysis_report.json",
        "error_report.json"
    ]

    for filename in generated_files:

        file_path = OUTPUT_DIR / filename

        file_path.unlink(missing_ok=True)

    print("\nOutput directory prepared successfully.")


def run_tool(
    command,
    log_path,
    tool_name,
    timeout=120,
    cwd=None
):

    log_path = Path(log_path)

    log_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    try:

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            cwd=cwd
        )

    except FileNotFoundError as error:

        message = (
            f"{tool_name} was not found. "
            "Activate OSS CAD Suite and try again."
        )

        log_path.write_text(
            message,
            encoding="utf-8"
        )

        raise ToolExecutionError(message) from error

    except subprocess.TimeoutExpired as error:

        message = (
            f"{tool_name} exceeded the "
            f"{timeout}-second timeout."
        )

        stdout = error.stdout or ""
        stderr = error.stderr or ""

        if isinstance(stdout, bytes):
            stdout = stdout.decode(errors="replace")

        if isinstance(stderr, bytes):
            stderr = stderr.decode(errors="replace")

        log_path.write_text(
            stdout + "\n" + stderr + "\n" + message,
            encoding="utf-8"
        )

        raise ToolExecutionError(message) from error

    log_path.write_text(
        result.stdout + "\n" + result.stderr,
        encoding="utf-8"
    )

    return result


def raise_tool_error(result, tool_name, log_path):

    if result.returncode == 0:
        return

    output = result.stdout + "\n" + result.stderr

    lines = [
        line.strip()
        for line in output.splitlines()
        if line.strip()
    ]

    error_lines = [
        line for line in lines
        if "error" in line.lower()
        or "fatal" in line.lower()
    ]

    relevant_lines = (
        error_lines[-5:]
        if error_lines
        else lines[-5:]
    )

    details = "\n".join(relevant_lines)

    raise ToolExecutionError(
        f"{tool_name} failed.\n"
        f"{details}\n"
        f"Full log: {log_path}"
    )