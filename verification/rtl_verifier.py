
import json
import argparse
import re
import math
import shutil

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from error_handler import (
    run_tool,
    raise_tool_error
)

from verification.simulator import (
    check_iverilog,
    get_testbench
)

from rtl.parameter_handler import (
    validate_parameter_overrides
)

from implementation.configuration_recovery import (
    load_json,
    save_json,
    require_match,
    validate_file,
    calculate_file_hash,
    create_file_record,
    get_run_directory,
    load_latest_selection_report,
    validate_selection_report
)

from optimization.configuration_selector import (
    validate_selection_provenance
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


def load_latest_recovery_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_configuration_recovery.json"
    )

    report_path = validate_file(
        pointer["report_path"],
        EXPLORATION_DIR / "runs"
    )

    report = load_json(report_path)

    run_directory = get_run_directory(report)

    require_match(
        Path(report_path).resolve(),
        run_directory / "configuration_recovery_report.json",
        "Recovery report path"
    )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id",
        "selected_candidate_id",
        "configuration_recovery_status"
    ]:

        require_match(
            pointer[key],
            report[key],
            key
        )

    return report


def validate_file_integrity(record):

    path = Path(record["path"])

    if not path.is_file():

        raise FileNotFoundError(
            f"Recovered file missing: {path}"
        )

    require_match(
        path.stat().st_size,
        record["size_bytes"],
        f"File size: {path.name}"
    )

    require_match(
        calculate_file_hash(path),
        record["sha256"],
        f"SHA-256 integrity: {path.name}"
    )

    return path


def validate_recovery_report(report):

    selection = load_latest_selection_report()

    validate_selection_report(selection)

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id",
        "selected_candidate_id",
        "selection_status",
        "user_confirmed",
        "target",
        "analysis_only",
        "optimisation_objective"
    ]:

        require_match(
            report[key],
            selection[key],
            key
        )

    if report["configuration_recovery_status"] == (
        "SKIPPED_NO_CONFIRMED_SELECTION"
    ):

        return False

    require_match(
        report["configuration_recovery_status"],
        "COMPLETED",
        "Configuration recovery status"
    )

    require_match(
        report["configuration_consistency_status"],
        "PASSED",
        "Configuration consistency"
    )

    require_match(
        report["artifact_validation_status"],
        "PASSED",
        "Artifact validation"
    )

    selection_method = validate_selection_provenance(selection)

    require_match(
        report.get("selection_method", "MANUAL_CLI"),
        selection_method,
        "Selection method"
    )

    require_match(
        report.get("automatic_selection_authorized", False),
        selection.get("automatic_selection_authorized", False),
        "Automatic selection authorization"
    )

    if selection_method == "MANUAL_CLI":
        require_match(
            report["user_confirmed"],
            True,
            "User confirmation"
        )
    else:
        require_match(
            report["user_confirmed"],
            False,
            "Automatic selection provenance"
        )

    require_match(
        report["selected_configuration"],
        selection["selected_configuration"],
        "Selected configuration"
    )

    if not report["preserved_rtl_files"]:

        raise ValueError(
            "No recovered RTL files available."
        )

    for record in report["preserved_rtl_files"]:

        validate_file_integrity(record)

    if report["preserved_constraint_file"]:

        validate_file_integrity(
            report["preserved_constraint_file"]
        )

    configuration = report[
        "reimplementation_configuration"
    ]

    require_match(
        configuration["design"]["rtl_files"],
        [
            record["path"]
            for record in report["preserved_rtl_files"]
        ],
        "Recovered RTL paths"
    )

    require_match(
        configuration["target"],
        report["target"],
        "Recovered FPGA target"
    )

    return True


def recover_parameter_information(report):

    configuration = report[
        "reimplementation_configuration"
    ]

    parameter_report_path = (
        Path(report["baseline_snapshot_directory"])
        / "rtl_parameter_report.json"
    )

    parameter_report = load_json(
        parameter_report_path
    )

    require_match(
        parameter_report["top_module"],
        configuration["design"]["top_module"],
        "RTL top module"
    )

    overrides = validate_parameter_overrides(
        parameter_report,
        configuration["rtl_parameters"]["overrides"]
    )

    effective_parameters = {}

    for name, parameter in (
        parameter_report["parameters"].items()
    ):

        if parameter["integer_override_supported"]:

            effective_parameters[name] = parameter[
                "decoded_unsigned_value"
            ]

    effective_parameters.update(overrides)

    require_match(
        effective_parameters,
        report["effective_parameters"],
        "Effective RTL parameters"
    )

    return {
        "overrides": overrides,
        "effective_parameters": effective_parameters
    }


def get_module_name(prompt, supplied_name=None):

    name = (
        input(prompt).strip()
        if supplied_name is None
        else str(supplied_name).strip()
    )

    if not re.fullmatch(
        r"[a-zA-Z_][a-zA-Z0-9_$]*",
        name
    ):

        raise ValueError(
            "Invalid Verilog module name."
        )

    return name


def get_dut_instance(supplied_instance=None):

    instance = (
        input(
            "\nEnter DUT instance path relative to "
            "the testbench (e.g. dut): "
        ).strip()
        if supplied_instance is None
        else str(supplied_instance).strip()
    )

    if not re.fullmatch(
        r"[a-zA-Z_][a-zA-Z0-9_$]*"
        r"(\.[a-zA-Z_][a-zA-Z0-9_$]*)*",
        instance
    ):

        raise ValueError(
            "Invalid DUT instance path."
        )

    return instance


def generate_parameter_checker(
    verification_directory,
    testbench_top,
    dut_instance,
    effective_parameters
):

    checker_module = (
        "__fpga_platform_parameter_checker"
    )

    checker_path = (
        verification_directory
        / "parameter_checker.sv"
    )

    lines = [
        "`timescale 1ns/1ps",
        f"module {checker_module};",
        "initial begin"
    ]

    for name, value in effective_parameters.items():

        if not re.fullmatch(
            r"[a-zA-Z_][a-zA-Z0-9_$]*",
            name
        ):

            raise ValueError(
                f"Invalid parameter name: {name}"
            )

        reference = (
            f"{testbench_top}."
            f"{dut_instance}.{name}"
        )

        lines.extend([
            f"    if ({reference} !== {value}) begin",
            f'        $display("PARAMETER_MISMATCH: {name}");',
            '        $fatal(1, "Selected RTL parameter mismatch");',
            "    end"
        ])

    lines.extend([
        '    $display("PARAMETER_CHECK_STATUS: PASS");',
        "end",
        "endmodule"
    ])

    checker_path.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    return checker_path, checker_module


def execute_rtl_simulation(
    rtl_files,
    testbench,
    testbench_top,
    dut_instance,
    effective_parameters,
    verification_directory
):

    executable = (
        verification_directory
        / "simulation.vvp"
    )

    compile_log = (
        verification_directory
        / "compile_log.txt"
    )

    simulation_log = (
        verification_directory
        / "simulation_log.txt"
    )

    checker_path = None

    command = [
        "iverilog",
        "-g2012",
        "-s", testbench_top,
        "-o", str(executable)
    ]

    if effective_parameters:

        checker_path, checker_module = (
            generate_parameter_checker(
                verification_directory,
                testbench_top,
                dut_instance,
                effective_parameters
            )
        )

        command.extend([
            "-s", checker_module
        ])

    command.extend(
        str(Path(path).resolve())
        for path in rtl_files
    )

    command.append(
        str(testbench.resolve())
    )

    if checker_path:

        command.append(str(checker_path))

    print("\nCompiling recovered RTL and testbench...")

    compilation = run_tool(
        command=command,
        log_path=compile_log,
        tool_name="RTL verification compilation",
        timeout=60,
        cwd=PROJECT_ROOT
    )

    if compilation.returncode != 0:

        return {
            "compilation_status": "FAILED",
            "simulation_status": "NOT_PERFORMED",
            "parameter_validation_status": "NOT_PERFORMED",
            "rtl_verification_status": "UNVERIFIED",
            "failure_reason": "RTL or testbench compilation failed.",
            "compile_log": str(compile_log),
            "simulation_log": None,
            "waveform_files": [],
            "returncode": compilation.returncode
        }

    raise_tool_error(
        compilation,
        "RTL verification compilation",
        compile_log
    )

    print("Compilation successful.")
    print("Running RTL functional verification...")

    simulation = run_tool(
        command=["vvp", str(executable)],
        log_path=simulation_log,
        tool_name="RTL functional verification",
        timeout=60,
        cwd=verification_directory
    )

    output_lines = [
        line.strip()
        for line in simulation.stdout.splitlines()
    ]

    parameter_mismatch = any(
        line.startswith("PARAMETER_MISMATCH:")
        for line in output_lines
    )

    if not effective_parameters:

        parameter_status = "NOT_APPLICABLE"

    elif parameter_mismatch:

        parameter_status = "FAILED"

    elif "PARAMETER_CHECK_STATUS: PASS" in output_lines:

        parameter_status = "PASSED"

    else:

        parameter_status = "UNVERIFIED"

    if parameter_mismatch:

        verification_status = "UNVERIFIED"

        failure_reason = (
            "Testbench DUT parameters do not match "
            "the selected configuration."
        )

    elif (
        simulation.returncode != 0
        or "VERIFICATION_STATUS: FAIL" in output_lines
    ):

        verification_status = "FAIL"

        failure_reason = (
            "Simulation failed or reported "
            "a functional failure."
        )

    elif (
        "VERIFICATION_STATUS: PASS" in output_lines
        and parameter_status in [
            "PASSED",
            "NOT_APPLICABLE"
        ]
    ):

        verification_status = "PASS"

        failure_reason = None

    else:

        verification_status = "UNVERIFIED"

        failure_reason = (
            "Required verification evidence "
            "was not produced."
        )

    waveform_files = sorted(
        str(path.resolve())
        for path in verification_directory.glob("*.vcd")
        if path.is_file()
        and path.stat().st_size > 0
    )

    return {
        "compilation_status": "SUCCESS",

        "simulation_status": (
            "SUCCESS"
            if simulation.returncode == 0
            else "FAILED"
        ),

        "parameter_validation_status": parameter_status,

        "rtl_verification_status": verification_status,

        "failure_reason": failure_reason,

        "returncode": simulation.returncode,

        "output": simulation.stdout,

        "errors": simulation.stderr,

        "compile_log": str(compile_log),

        "simulation_log": str(simulation_log),

        "simulation_executable": str(executable),

        "parameter_checker": (
            str(checker_path)
            if checker_path
            else None
        ),

        "waveform_files": waveform_files
    }


def verify_rtl(
    recovery_report=None,
    testbench_path=None,
    testbench_top=None,
    dut_instance=None,
    functional_verification_enabled=True,
    non_interactive=False
):

    if recovery_report is None:

        recovery_report = (
            load_latest_recovery_report()
        )

    recovery_valid = validate_recovery_report(
        recovery_report
    )

    run_directory = get_run_directory(
        recovery_report
    )

    report = {
        "project": "FPGA Optimization Platform",

        "stage": "2.10.3",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": recovery_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": recovery_report[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": recovery_report[
            "selected_candidate_id"
        ],

        "target": deepcopy(
            recovery_report["target"]
        ),

        "analysis_only": recovery_report[
            "analysis_only"
        ],

        "configuration_recovery_status": recovery_report[
            "configuration_recovery_status"
        ],

        "source_recovery_generated_at": recovery_report[
            "generated_at"
        ],

        "rtl_integrity_status": "NOT_PERFORMED",

        "testbench": None,

        "functional_verification_requested": (
            functional_verification_enabled
        ),

        "testbench_top": None,

        "dut_instance": None,

        "parameter_overrides": {},

        "effective_parameters": {},

        "parameter_validation_status": "NOT_PERFORMED",

        "compilation_status": "NOT_PERFORMED",

        "simulation_status": "NOT_PERFORMED",

        "rtl_verification_status": "NOT_PERFORMED",

        "functional_equivalence_established": False,

        "reimplementation_status": "NOT_PERFORMED",

        "final_acceptance_status": "NOT_PERFORMED",

        "deployment_ready": False,

        "verification_passed": False,

        "run_directory": str(run_directory),

        "limitations": [
            "Verification is limited to the supplied testbench.",
            "Simulation does not establish formal equivalence.",
            "The user must supply a compatible testbench.",
            "The DUT instance must correspond to the selected RTL design.",
            "Parameterized testbenches must instantiate the selected parameter values.",
            "Post-implementation verification remains pending."
        ]
    }

    if not recovery_valid:

        report["rtl_verification_status"] = (
            "SKIPPED_NO_RECOVERED_CONFIGURATION"
        )

        return report

    report["rtl_integrity_status"] = "PASSED"

    parameters = recover_parameter_information(
        recovery_report
    )

    report["parameter_overrides"] = (
        parameters["overrides"]
    )

    report["effective_parameters"] = (
        parameters["effective_parameters"]
    )

    if not functional_verification_enabled:
        report["rtl_verification_status"] = "SKIPPED_DISABLED"
        report["verification_skip_reason"] = (
            "Functional verification was disabled by the GUI configuration."
        )
        return report

    configuration = recovery_report[
        "reimplementation_configuration"
    ]

    rtl_files = configuration[
        "design"
    ]["rtl_files"]

    print("\nSelected RTL module:")
    print(configuration["design"]["top_module"])

    print("\nSelected effective parameters:")
    print(parameters["effective_parameters"])

    if non_interactive and not testbench_path:
        raise ValueError(
            "GUI functional verification requires a testbench path."
        )

    testbench = get_testbench(testbench_path)

    if testbench is None:

        report["rtl_verification_status"] = "SKIPPED"

        return report

    if non_interactive and not testbench_top:
        raise ValueError(
            "GUI functional verification requires a testbench top module."
        )

    testbench_top = get_module_name(
        "\nEnter testbench top module name: ",
        testbench_top
    )

    if non_interactive and not dut_instance:
        raise ValueError(
            "GUI functional verification requires a DUT instance path."
        )

    dut_instance = get_dut_instance(dut_instance)

    if testbench_top == configuration["design"]["top_module"]:

        raise ValueError(
            "Testbench top must differ from the RTL top."
        )

    check_iverilog()

    verification_id = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    verification_directory = (
        run_directory
        / "rtl_verification"
        / recovery_report["selected_candidate_id"]
        / verification_id
    )

    verification_directory.mkdir(
        parents=True,
        exist_ok=False
    )

    preserved_testbench = (
        verification_directory
        / testbench.name
    )

    shutil.copy2(
        testbench,
        preserved_testbench
    )

    report["testbench"] = create_file_record(
        preserved_testbench
    )

    report["testbench_top"] = testbench_top

    report["dut_instance"] = dut_instance

    report["verification_directory"] = str(
        verification_directory
    )

    try:

        results = execute_rtl_simulation(
            rtl_files,
            preserved_testbench,
            testbench_top,
            dut_instance,
            parameters["effective_parameters"],
            verification_directory
        )

        report.update(results)

    except Exception as error:

        report["rtl_verification_status"] = "UNVERIFIED"

        report["failure_reason"] = str(error)

        report["error_type"] = type(error).__name__

    report["verification_passed"] = (
        report["rtl_verification_status"] == "PASS"
    )

    return report


def print_rtl_verification_report(report):

    print("\n" + "=" * 60)

    print("STAGE 2.10.3: RTL FUNCTIONAL VERIFICATION")

    print("=" * 60)

    fields = {
        "Selected configuration": "selected_candidate_id",

        "RTL integrity": "rtl_integrity_status",

        "Effective parameters": "effective_parameters",

        "Parameter validation": "parameter_validation_status",

        "Compilation": "compilation_status",

        "Simulation": "simulation_status",

        "RTL verification": "rtl_verification_status",

        "Verification passed": "verification_passed",

        "Final acceptance": "final_acceptance_status",

        "Deployment ready": "deployment_ready"
    }

    for label, key in fields.items():

        print(f"{label}: {report[key]}")

    if report.get("failure_reason"):

        print(
            f"\nReason: {report['failure_reason']}"
        )

    if report.get("output"):

        print("\n--- SIMULATION OUTPUT ---")

        print(report["output"])

    if report.get("errors"):

        print("\n--- SIMULATION ERRORS ---")

        print(report["errors"])

    if report.get("waveform_files"):

        print("\nWaveform files:")

        for path in report["waveform_files"]:

            print(path)


def save_rtl_verification_report(report):

    run_directory = get_run_directory(report)

    report_path = save_json(
        report,
        run_directory
        / "rtl_verification_report.json"
    )

    pointer = {
        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": report[
            "selected_candidate_id"
        ],

        "report_path": report_path,

        "rtl_verification_status": report[
            "rtl_verification_status"
        ],

        "verification_passed": report[
            "verification_passed"
        ]
    }

    save_json(
        pointer,
        EXPLORATION_DIR
        / "latest_rtl_verification.json"
    )

    print(
        f"\nRTL verification report saved: {report_path}"
    )

    return report_path


if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument("--non-interactive", action="store_true")
    parser.add_argument("--skip-functional-verification", action="store_true")
    parser.add_argument("--testbench-path")
    parser.add_argument("--testbench-top")
    parser.add_argument("--dut-instance")
    args = parser.parse_args()

    pointer_path = (
        EXPLORATION_DIR
        / "latest_rtl_verification.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        verification_report = verify_rtl(
            testbench_path=args.testbench_path,
            testbench_top=args.testbench_top,
            dut_instance=args.dut_instance,
            functional_verification_enabled=(
                not args.skip_functional_verification
            ),
            non_interactive=args.non_interactive
        )

        print_rtl_verification_report(
            verification_report
        )

        save_rtl_verification_report(
            verification_report
        )

    except KeyboardInterrupt:

        print("\nRTL verification cancelled.")

        raise SystemExit(130)

    except Exception as error:

        print(f"\nRTL verification failed: {error}")

        raise SystemExit(1)
