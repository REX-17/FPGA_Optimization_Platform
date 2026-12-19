import sys
import json
import subprocess
import tempfile
import shutil

from pathlib import Path
from datetime import datetime, timezone


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))

from samples.sample_manager import (
    load_sample_registry,
    list_samples,
    load_sample,
    get_sample_library_summary,
    resolve_sample_file
)

from visualization.waveform_visualizer import parse_vcd


OUTPUT_DIR = PROJECT_ROOT / "outputs"

REPORT_PATH = (
    OUTPUT_DIR / "sample_library_validation_report.json"
)

RESULTS = []


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def run_test(test_id, name, function):

    print("\n" + "-" * 65)
    print(f"{test_id} - {name}")

    try:

        details = function()

        RESULTS.append({
            "test_id": test_id,
            "name": name,
            "status": "PASS",
            "details": details
        })

        print("RESULT: PASS")

    except Exception as error:

        RESULTS.append({
            "test_id": test_id,
            "name": name,
            "status": "FAIL",
            "error": str(error)
        })

        print("RESULT: FAIL")
        print(str(error))


def run_command(command, cwd):

    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120
    )

    require(
        result.returncode == 0,
        f"Command failed: {command}\n"
        f"{result.stdout}\n{result.stderr}"
    )

    return result.stdout


def test_registry():

    registry = load_sample_registry()

    summary = get_sample_library_summary()

    require(
        len(registry["samples"]) == 8,
        "Expected eight sample designs."
    )

    require(
        summary["total_rtl_files"] == 10,
        "Expected ten RTL files."
    )

    require(
        summary["total_testbenches"] == 8,
        "Expected eight testbenches."
    )

    require(
        summary["difficulty_counts"] == {
            "Beginner": 3,
            "Intermediate": 3,
            "Advanced": 2
        },
        "Incorrect difficulty distribution."
    )

    return {
        "samples": 8,
        "rtl_files": 10,
        "testbenches": 8
    }


def test_sample_loading():

    for item in list_samples():

        sample = load_sample(item["id"])

        require(
            sample["source"] == "BUILT_IN_SAMPLE",
            "Incorrect design source."
        )

        require(
            sample["analysis_only"] is True,
            "Sample must default to analysis-only mode."
        )

        require(
            sample["constraint_file"] is None,
            "Unexpected physical constraints."
        )

        require(
            sample["deployment_ready"] is False,
            "Unsafe deployment status."
        )

        require(
            sample["automatic_deployment_allowed"] is False,
            "Unsafe automatic deployment status."
        )

        require(
            sample["parameter_overrides"] == {},
            "Unexpected parameter overrides."
        )

        require(
            all(
                Path(file).is_file()
                for file in sample["rtl_files"]
            ),
            "Missing RTL file."
        )

        require(
            Path(sample["testbench"]).is_file(),
            "Missing testbench."
        )

    return "All eight samples loaded successfully."


def test_invalid_inputs():

    try:
        load_sample("invalid_sample")
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Invalid sample ID was accepted."
        )

    try:
        resolve_sample_file("../main.py")
    except ValueError:
        pass
    else:
        raise AssertionError(
            "Directory traversal was accepted."
        )

    return "Invalid sample references rejected."


def test_toolchain():

    tools = {}

    for tool in ("yosys", "iverilog", "vvp"):

        location = shutil.which(tool)

        require(
            location is not None,
            f"Required tool unavailable: {tool}"
        )

        tools[tool] = location

    return tools


def yosys_quote(path):

    return '"' + Path(path).as_posix().replace(
        '"', '\\"'
    ) + '"'


def test_design(sample_id):

    sample = load_sample(sample_id)

    with tempfile.TemporaryDirectory() as temp:

        directory = Path(temp)

        executable = directory / "simulation.vvp"

        waveform = directory / "waveform.vcd"

        netlist = directory / "netlist.json"

        # Compile RTL and testbench.

        command = [
            "iverilog",
            "-g2012",
            "-s",
            sample["testbench_top_module"],
            "-o",
            str(executable),
            *sample["rtl_files"],
            sample["testbench"]
        ]

        run_command(command, directory)

        print("Compilation: PASS")

        # Run functional simulation.

        simulation_output = run_command(
            ["vvp", str(executable)],
            directory
        )

        lines = [
            line.strip()
            for line in simulation_output.splitlines()
        ]

        require(
            "VERIFICATION_STATUS: FAIL" not in lines,
            "Functional verification failed."
        )

        require(
            "VERIFICATION_STATUS: PASS" in lines,
            "Verification PASS marker missing."
        )

        print("Functional simulation: PASS")

        # Validate waveform generation and parsing.

        require(
            waveform.is_file(),
            "Waveform file was not generated."
        )

        require(
            waveform.stat().st_size > 0,
            "Generated waveform is empty."
        )

        parsed = parse_vcd(waveform)

        require(
            parsed["signal_count"] > 0,
            "No waveform signals detected."
        )

        require(
            parsed["transition_count"] > 0,
            "No waveform transitions detected."
        )

        print("Waveform validation: PASS")

        # Perform generic RTL synthesis.

        rtl_arguments = " ".join(
            yosys_quote(file)
            for file in sample["rtl_files"]
        )

        yosys_script = (
            f"read_verilog -sv {rtl_arguments}; "
            f"hierarchy -check -top "
            f"{sample['top_module']}; "
            f"synth -top {sample['top_module']}; "
            f"check -assert; "
            f"write_json {yosys_quote(netlist)}"
        )

        run_command(
            ["yosys", "-Q", "-p", yosys_script],
            directory
        )

        require(
            netlist.is_file(),
            "Synthesized netlist missing."
        )

        with netlist.open(
            "r",
            encoding="utf-8"
        ) as file:

            synthesized = json.load(file)

        modules = synthesized.get("modules", {})

        require(
            sample["top_module"] in modules,
            "Expected top module missing."
        )

        cells = modules[
            sample["top_module"]
        ].get("cells", {})

        require(
            len(cells) > 0,
            "Synthesized design contains no cells."
        )

        print("Generic synthesis: PASS")

        return {
            "sample_id": sample_id,
            "top_module": sample["top_module"],
            "compilation": "PASS",
            "functional_simulation": "PASS",
            "waveform_validation": "PASS",
            "generic_synthesis": "PASS",
            "synthesized_cells": len(cells),
            "waveform_signals": parsed["signal_count"],
            "waveform_transitions":
                parsed["transition_count"]
        }


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    print("=" * 65)
    print("SAMPLE LIBRARY VALIDATION")
    print("=" * 65)

    run_test(
        "T01",
        "Sample registry and library structure",
        test_registry
    )

    run_test(
        "T02",
        "Sample loading and default settings",
        test_sample_loading
    )

    run_test(
        "T03",
        "Invalid input and path protection",
        test_invalid_inputs
    )

    run_test(
        "T04",
        "Required toolchain availability",
        test_toolchain
    )

    sample_ids = [
        "binary_counter",
        "alu",
        "fsm_controller",
        "pipelined_adder",
        "parameterized_multiplier",
        "synchronous_fifo",
        "fir_filter",
        "hierarchical_design"
    ]

    for index, sample_id in enumerate(
        sample_ids,
        start=5
    ):

        run_test(
            f"T{index:02d}",
            sample_id.replace("_", " ").title(),
            lambda sid=sample_id: test_design(sid)
        )

    passed = sum(
        result["status"] == "PASS"
        for result in RESULTS
    )

    failed = len(RESULTS) - passed

    report = {
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_tests": len(RESULTS),

        "passed": passed,

        "failed": failed,

        "validation_status": (
            "PASSED" if failed == 0 else "FAILED"
        ),

        "results": RESULTS,

        "device_specific_implementation_tested": False,

        "physical_hardware_validated": False,

        "deployment_ready": False
    }

    REPORT_PATH.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("FINAL VALIDATION SUMMARY")
    print("=" * 65)

    for result in RESULTS:

        print(
            f"{result['test_id']} | "
            f"{result['status']} | "
            f"{result['name']}"
        )

    print("\nTotal tests:", len(RESULTS))
    print("Passed:", passed)
    print("Failed:", failed)

    print(
        "Validation status:",
        report["validation_status"]
    )

    print("Report:", REPORT_PATH)

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    raise SystemExit(main())