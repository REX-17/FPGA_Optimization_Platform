import sys
import json
import shutil
import hashlib
import tempfile
import subprocess
import traceback

from pathlib import Path
from datetime import datetime, timezone


# ==================================================
# PROJECT CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

VALIDATION_DIR = (
    OUTPUT_DIR / "deployment_integration_validation"
)

VALIDATION_REPORT = (
    OUTPUT_DIR
    / "deployment_integration_validation_report.json"
)


TEST_CASES = {

    "ECP5": {

        "device": "LFE5U-45F",

        "package": "CABGA381",

        "speed_grade": "6",

        "extension": ".lpf",

        "pins": {

            "clk": "A10",

            "rst": "A11",

            "q[0]": "A12",

            "q[1]": "A13"
        }
    },

    "iCE40": {

        "device": "HX8K",

        "package": "ct256",

        "speed_grade": None,

        "extension": ".pcf",

        "pins": {

            "clk": "A1",

            "rst": "A10",

            "q[0]": "A11",

            "q[1]": "A15"
        }
    }
}


# ==================================================
# TEST RTL
# ==================================================

COUNTER_RTL = """
module counter (
    input wire clk,
    input wire rst,
    output reg [1:0] q
);

    always @(posedge clk) begin

        if (rst)
            q <= 2'b00;

        else
            q <= q + 2'b01;

    end

endmodule
"""


# ==================================================
# FUNCTIONAL TESTBENCH
# ==================================================

COUNTER_TB = """
`timescale 1ns/1ps

module counter_tb;

    reg clk;
    reg rst;

    wire [1:0] q;

    reg [1:0] expected;

    integer i;

    counter dut (
        .clk(clk),
        .rst(rst),
        .q(q)
    );

    always #5 clk = ~clk;

    initial begin

        $dumpfile("waveform.vcd");
        $dumpvars(0, counter_tb);

        clk = 0;
        rst = 1;
        expected = 0;

        repeat (2) @(posedge clk);

        #1;

        if (q !== 2'b00) begin

            $display("VERIFICATION_STATUS: FAIL");
            $fatal(1, "Reset operation failed");

        end

        @(negedge clk);

        rst = 0;

        for (i = 0; i < 16; i = i + 1) begin

            @(posedge clk);

            expected = expected + 2'b01;

            #1;

            if (q !== expected) begin

                $display("VERIFICATION_STATUS: FAIL");

                $fatal(
                    1,
                    "Expected %b, received %b",
                    expected,
                    q
                );

            end

        end

        @(negedge clk);

        rst = 1;

        @(posedge clk);

        #1;

        if (q !== 2'b00) begin

            $display("VERIFICATION_STATUS: FAIL");
            $fatal(1, "Final reset failed");

        end

        $display("Counter functional verification successful");
        $display("VERIFICATION_STATUS: PASS");

        $finish;

    end

endmodule
"""

# ==================================================
# VALIDATION HELPERS
# ==================================================

def require(condition, message):

    if not condition:
        raise AssertionError(message)


def require_match(actual, expected, label):

    require(
        actual == expected,
        f"{label}: expected {expected!r}, "
        f"received {actual!r}"
    )


def load_json(path):

    path = Path(path)

    require(
        path.is_file(),
        f"Missing report: {path}"
    )

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def save_json(path, data):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        json.dumps(
            data,
            indent=4,
            allow_nan=False
        ),
        encoding="utf-8"
    )


def validate_reference(reference, workspace):

    path = Path(
        reference["path"]
    ).resolve()

    require(
        path.is_relative_to(workspace.resolve()),
        f"Reference outside isolated workspace: {path}"
    )

    require(
        path.is_file(),
        f"Missing referenced file: {path}"
    )

    require(
        path.stat().st_size > 0,
        f"Empty referenced file: {path}"
    )

    require_match(
        path.stat().st_size,
        reference["size_bytes"],
        f"File size: {path}"
    )

    actual_hash = hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

    require_match(
        actual_hash,
        reference["sha256"],
        f"File hash: {path}"
    )

    return path


def load_pointer_report(pointer_path, workspace):

    pointer = load_json(pointer_path)

    report_path = validate_reference(
        pointer["report_reference"],
        workspace
    )

    require_match(
        Path(pointer["report_path"]).resolve(),
        report_path,
        "Pointer report path"
    )

    report = load_json(report_path)

    return pointer, report, report_path


# ==================================================
# SUBPROCESS EXECUTION
# ==================================================

def run_command(
    workspace,
    command,
    log_name,
    input_text=None,
    timeout=1800
):

    log_path = workspace / log_name

    command = list(command)

    if input_text is not None:

        bootstrap = """
import sys
import os
import runpy
import builtins

def controlled_input(prompt=""):

    sys.stdout.write(prompt)
    sys.stdout.flush()

    data = bytearray()

    while True:

        character = os.read(0, 1)

        if not character:

            if not data:
                raise EOFError("EOF when reading a line")

            break

        if character == b"\\n":
            break

        data.extend(character)

    return data.decode("utf-8").rstrip("\\r")

builtins.input = controlled_input

script = sys.argv[1]

sys.argv = sys.argv[1:]

runpy.run_path(script, run_name="__main__")
"""

        # Apply controlled input to Python processes
        # inside the isolated validation workspace.

        startup_path = workspace / "sitecustomize.py"

        startup_path.write_text(
            bootstrap.split("script = sys.argv[1]")[0],
            encoding="utf-8"
        )

        import os

        environment = os.environ.copy()

        existing_path = environment.get(
            "PYTHONPATH", ""
        )

        environment["PYTHONPATH"] = (
            str(workspace)
            + (
                os.pathsep + existing_path
                if existing_path else ""
            )
        )

        input_path = workspace / "automated_inputs.txt"

        input_path.write_text(
            input_text,
            encoding="utf-8"
        )

        with log_path.open(
            "w", encoding="utf-8"
        ) as log:

            with input_path.open("rb") as input_stream:

                result = subprocess.run(

                    command,

                    cwd=workspace,

                    stdin=input_stream,

                    stdout=log,

                    stderr=subprocess.STDOUT,

                    env=environment,

                    timeout=timeout
                )

    else:

        with log_path.open(
            "w", encoding="utf-8"
        ) as log:

            result = subprocess.run(

                command,

                cwd=workspace,

                stdin=subprocess.DEVNULL,

                stdout=log,

                stderr=subprocess.STDOUT,

                timeout=timeout
            )

    return result.returncode, log_path
# ==================================================
# ISOLATED WORKSPACE PREPARATION
# ==================================================

def prepare_workspace(workspace, family):

    workspace.mkdir(
        parents=True,
        exist_ok=True
    )

    directories = [

        "config",

        "implementation",

        "rtl",

        "analysis",

        "optimization",

        "verification",

        "finalization"
    ]

    for directory in directories:

        source = PROJECT_ROOT / directory

        require(
            source.is_dir(),
            f"Missing project directory: {source}"
        )

        shutil.copytree(

            source,

            workspace / directory,

            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc"
            )
        )

    filenames = [

        "main.py",

        "input_handler.py",

        "error_handler.py",

        "report_generator.py"
    ]

    for filename in filenames:

        shutil.copy2(

            PROJECT_ROOT / filename,

            workspace / filename
        )

    tests_dir = workspace / "tests"

    tests_dir.mkdir(exist_ok=True)

    (workspace / "outputs").mkdir(
        exist_ok=True
    )

    (tests_dir / "counter.v").write_text(

        COUNTER_RTL.strip() + "\n",

        encoding="utf-8"
    )

    (tests_dir / "counter_tb.v").write_text(

        COUNTER_TB.strip() + "\n",

        encoding="utf-8"
    )

    case = TEST_CASES[family]

    constraint_path = (

        tests_dir

        / f"counter{case['extension']}"
    )

    lines = []

    for port, pin in case["pins"].items():

        if family == "ECP5":

            lines.append(
                f'LOCATE COMP "{port}" SITE "{pin}";'
            )

        else:

            lines.append(
                f"set_io {port} {pin}"
            )

    constraint_path.write_text(

        "\n".join(lines) + "\n",

        encoding="utf-8"
    )

    return constraint_path


# ==================================================
# AUTOMATED CONFIGURATION INPUTS
# ==================================================

def get_configuration_inputs(
    workspace,
    family,
    constraint_path
):

    case = TEST_CASES[family]

    registry = load_json(

        workspace

        / "config"

        / "fpga_devices.json"
    )

    families = list(registry)

    family_index = families.index(family) + 1

    devices = list(
        registry[family]["devices"]
    )

    device_index = (
        devices.index(case["device"]) + 1
    )

    # Retrieve actual device capabilities using
    # the production device registry.

    capability_code = """
import json
from config.device_registry import DeviceRegistry

registry = DeviceRegistry()

profile = registry.get_device_profile(
    sys.argv[1],
    sys.argv[2]
)

print(json.dumps(profile["capabilities"]))
"""

    capability_code = (
        "import sys\n" + capability_code
    )

    result = subprocess.run(

        [

            sys.executable,

            "-c",

            capability_code,

            family,

            case["device"]
        ],

        cwd=workspace,

        capture_output=True,

        text=True,

        errors="replace",

        timeout=60
    )

    require(
        result.returncode == 0,
        "Unable to retrieve device capabilities:\n"
        + result.stderr
    )

    capabilities = json.loads(
        result.stdout.strip()
    )

    inputs = [

        str(family_index),

        str(device_index),

        "50",

        "3",

        # Resource limits
        "n",

        # Parameter overrides
        "n",

        # Parameter exploration
        "n",

        # Physical constraint file
        constraint_path.relative_to(
            workspace
        ).as_posix(),

        # Modify advanced configuration
        "y",

        # FPGA package
        case["package"]
    ]

    if family == "ECP5":

        # Tool default, 6, 7, 8
        inputs.append("2")

    if capabilities["dsp_supported"]:

        # Default DSP mapping
        inputs.append("")

    if capabilities["bram_supported"]:

        # Default BRAM mapping
        inputs.append("")

    inputs.extend([

        # Maximum iterations
        "",

        # Exploration strategy
        "",

        # Placement seed
        ""
    ])

    return inputs


# ==================================================
# T15 AND T16 - CONSTRAINED IMPLEMENTATION
# ==================================================

def test_constrained_pipeline(
    workspace,
    family,
    collected_results
):

    case = TEST_CASES[family]

    run_directory = workspace / family

    constraint_path = prepare_workspace(
        run_directory,
        family
    )

    inputs = [

        "tests/counter.v",

        "counter",

        "tests/counter_tb.v",

        "counter_tb"
    ]

    inputs.extend(

        get_configuration_inputs(

            run_directory,

            family,

            constraint_path
        )
    )

    inputs.extend([

        # Enable exploration
        "y",

        # Select first recommended configuration
        "1",

        # Confirm configuration selection
        "y",

        # Final verification testbench
        "tests/counter_tb.v",

        # Testbench top
        "counter_tb",

        # DUT instance
        "dut"
    ])

    input_text = "\n".join(inputs) + "\n"

    (run_directory / "automated_inputs.txt").write_text(

        input_text,

        encoding="utf-8"
    )

    print(f"  Family: {family}")

    print(f"  Device: {case['device']}")

    print(f"  Package: {case['package']}")

    print("  Running Stage 1 and Stage 2...")

    exit_code, log_path = run_command(

        run_directory,

        [sys.executable, "main.py"],

        "pipeline_execution.log",

        input_text=input_text
    )

    outputs = run_directory / "outputs"

    error_report = outputs / "error_report.json"

    require(
        not error_report.exists(),
        "Pipeline generated an error report:\n"
        + (
            error_report.read_text(
                encoding="utf-8"
            )
            if error_report.exists()
            else ""
        )
        + f"\nExecution log: {log_path}"
    )

    require(
        exit_code in (0, 1),
        f"Unexpected pipeline exit code: {exit_code}"
    )

    stage1 = load_json(

        outputs / "analysis_report.json"
    )

    require(
        bool(stage1),
        "Stage 1 report is empty"
    )

    configuration = load_json(

        outputs / "fpga_configuration.json"
    )

    implementation = load_json(

        outputs

        / "implementation"

        / "fpga_implementation_report.json"
    )

    scope = load_json(

        outputs / "fpga_verification_scope.json"
    )

    session = load_json(

        outputs

        / "exploration"

        / "exploration_session_status.json"
    )

    pointer, report, report_path = load_pointer_report(

        outputs / "latest_stage2_report.json",

        run_directory
    )

    require_match(

        configuration["target"]["family"],

        family,

        "FPGA family"
    )

    require_match(

        configuration["target"]["device"],

        case["device"],

        "FPGA device"
    )

    require_match(

        configuration["advanced"]["package"],

        case["package"],

        "FPGA package"
    )

    require_match(

        configuration["advanced"]["speed_grade"],

        case["speed_grade"],

        "FPGA speed grade"
    )

    require_match(

        configuration["requirements"][
            "target_frequency_mhz"
        ],

        50,

        "Target frequency"
    )

    require_match(

        configuration["requirements"][
            "optimisation_objective"
        ],

        "Balanced",

        "Optimisation objective"
    )

    require(

        configuration["constraints"][
            "analysis_only"
        ] is False,

        "Expected constrained implementation"
    )

    require(

        report["analysis_only"] is False,

        "Stage 2 incorrectly classified as analysis-only"
    )

    require_match(

        implementation["pipeline_status"],

        "SUCCESS",

        "Implementation pipeline"
    )

    require_match(

        implementation["requirement_status"],

        "PASS",

        "Implementation requirements"
    )

    require_match(

        scope["stage1_verification_status"],

        "PASS",

        "Original RTL verification"
    )

    require(

        session["exploration_enabled"] is True,

        "Exploration was not enabled"
    )

    require(

        session["exploration_status"] in (

            "COMPLETED",

            "COMPLETED_WITH_FAILURES"
        ),

        "Exploration failed"
    )

    require_match(

        session["optimization_status"],

        "COMPLETED",

        "Optimisation workflow"
    )

    require_match(

        session["verification_status"],

        "COMPLETED",

        "Verification workflow"
    )

    require_match(

        report["stage2_report_status"],

        "COMPLETED",

        "Stage 2 report"
    )

    require_match(

        report["summary_consistency_status"],

        "PASSED",

        "Stage 2 summary consistency"
    )

    require_match(

        report["source_report_consistency_status"],

        "PASSED",

        "Stage 2 source consistency"
    )

    # ----------------------------------------------
    # Validate genuine preserved constraint file
    # ----------------------------------------------

    constraint_reference = report[

        "baseline_summary"

    ]["preserved_constraint_file"]

    require(

        constraint_reference is not None,

        "Preserved constraint reference missing"
    )

    preserved_constraint = validate_reference(

        constraint_reference,

        run_directory
    )

    expected_directory = (

        outputs

        / "baseline"

        / report["baseline_snapshot_id"]

        / "artifacts"
    )

    require(

        preserved_constraint.is_relative_to(
            expected_directory.resolve()
        ),

        "Constraint outside baseline artifact directory"
    )

    require_match(

        preserved_constraint.suffix.lower(),

        case["extension"],

        "Preserved constraint extension"
    )

    require_match(

        preserved_constraint.read_bytes(),

        constraint_path.read_bytes(),

        "Preserved constraint content"
    )

    # ----------------------------------------------
    # Validate final configuration recovery
    # ----------------------------------------------

    verification_report = Path(
        session["verification_report"]
    )

    verification_directory = (
        verification_report.parent
    )

    recovery = load_json(

        verification_directory

        / "configuration_recovery_report.json"
    )

    rtl_verification = load_json(

        verification_directory

        / "rtl_verification_report.json"
    )

    reimplementation = load_json(

        verification_directory

        / "final_reimplementation_report.json"
    )

    acceptance = load_json(

        verification_directory

        / "final_acceptance_report.json"
    )

    require_match(

        recovery["configuration_recovery_status"],

        "COMPLETED",

        "Configuration recovery"
    )

    require_match(

        rtl_verification["rtl_verification_status"],

        "PASS",

        "Selected RTL verification"
    )

    require_match(

        reimplementation["reimplementation_status"],

        "COMPLETED",

        "Final reimplementation"
    )

    recovered_configuration = recovery[
        "reimplementation_configuration"
    ]

    require_match(

        Path(
            recovered_configuration[
                "constraints"
            ]["file"]
        ).resolve(),

        preserved_constraint,

        "Recovered physical constraint"
    )

    require(

        recovered_configuration[
            "constraints"
        ]["analysis_only"] is False,

        "Recovered configuration lost physical constraints"
    )

    final_status = report[
        "final_acceptance_status"
    ]

    require_match(

        final_status,

        acceptance["final_acceptance_status"],

        "Final acceptance consistency"
    )

    require(

        final_status in (

            "ACCEPTED",

            "CONDITIONALLY_ACCEPTED",

            "INCOMPLETE"
        ),

        f"Unexpected acceptance outcome: {final_status}"
    )

    expected_exit_code = (

        1 if final_status == "INCOMPLETE" else 0
    )

    require_match(

        exit_code,

        expected_exit_code,

        "Pipeline exit code"
    )

    collected_results[family] = {

        "workspace": run_directory,

        "configuration": configuration,

        "implementation": implementation,

        "session": session,

        "stage2_pointer": pointer,

        "stage2_report": report,

        "recovery": recovery,

        "acceptance": acceptance,

        "constraint_reference": constraint_reference
    }

    print("  Constrained implementation: SUCCESS")

    print("  Final acceptance:", final_status)

    print("  Preserved constraint:", preserved_constraint)

    return {

        "family": family,

        "device": case["device"],

        "package": case["package"],

        "analysis_only": False,

        "implementation_status": "SUCCESS",

        "final_acceptance_status": final_status,

        "constraint_integrity": "PASSED",

        "stage2_report": str(report_path),

        "execution_log": str(log_path)
    }


# ==================================================
# T17 - STAGE 3 HANDOVER INTEGRATION
# ==================================================

def test_handover_integration(collected_results):

    require_match(

        len(collected_results),

        2,

        "Completed constrained pipelines"
    )

    family_results = []

    for family, data in collected_results.items():

        workspace = data["workspace"]

        stage2 = data["stage2_report"]

        outputs = workspace / "outputs"

        print(f"  Processing {family} handover...")

        exit_code, log_path = run_command(

            workspace,

            [

                sys.executable,

                "-m",

                "finalization.handover_manager"
            ],

            "handover_execution.log"
        )

        require_match(

            exit_code,

            0,

            f"{family} handover exit code; "
            f"inspect {log_path}"
        )

        pointer, handover, report_path = (
            load_pointer_report(

                outputs

                / "stage3"

                / "latest_handover.json",

                workspace
            )
        )

        require_match(

            handover["handover_processing_status"],

            "COMPLETED",

            "Handover processing"
        )

        require_match(

            handover["handover_consistency_status"],

            "PASSED",

            "Handover consistency"
        )

        require_match(

            handover["stage2_report_validation_status"],

            "PASSED",

            "Source report validation"
        )

        require_match(

            handover["source_stage2_generated_at"],

            stage2["generated_at"],

            "Stage 2 timestamp"
        )

        for key in [

            "baseline_snapshot_id",

            "exploration_run_id",

            "target",

            "design",

            "selected_candidate_id"
        ]:

            require_match(

                handover[key],

                stage2[key],

                f"Handover consistency: {key}"
            )

        require_match(

            handover["source_handover"],

            stage2["stage3_handover"],

            "Source handover"
        )

        require(

            handover["analysis_only"] is False,

            "Constrained handover classified as analysis-only"
        )

        classification = handover["classification"]

        final_status = stage2[
            "final_acceptance_status"
        ]

        expected_available = final_status in (

            "ACCEPTED",

            "CONDITIONALLY_ACCEPTED"
        )

        expected_handover_status = {

            "ACCEPTED": "AVAILABLE",

            "CONDITIONALLY_ACCEPTED":
                "CONDITIONALLY_AVAILABLE",

            "INCOMPLETE": "NOT_AVAILABLE"
        }[final_status]

        require_match(

            classification["final_acceptance_status"],

            final_status,

            "Acceptance classification"
        )

        require_match(

            classification["handover_status"],

            expected_handover_status,

            "Handover classification"
        )

        require_match(

            classification[
                "accepted_configuration_available"
            ],

            expected_available,

            "Accepted configuration availability"
        )

        baseline_validation = handover[
            "baseline_artifact_validation"
        ]

        require_match(

            baseline_validation[
                "artifact_validation_status"
            ],

            "PASSED",

            "Baseline artifact validation"
        )

        validated_artifacts = 0

        for collection in [

            handover["baseline_artifact_validation"],

            handover["final_artifact_validation"]
        ]:

            for name, reference in collection[
                "artifacts"
            ].items():

                require_match(

                    reference["integrity_status"],

                    "PASSED",

                    f"Artifact integrity: {name}"
                )

                validate_reference(

                    reference,

                    workspace
                )

                validated_artifacts += 1

        if expected_available:

            configuration = handover[
                "accepted_configuration"
            ]

            require(

                isinstance(configuration, dict)
                and bool(configuration),

                "Accepted configuration missing"
            )

            require_match(

                handover["configuration_validation"][
                    "configuration_validation_status"
                ],

                "PASSED",

                "Accepted configuration validation"
            )

            require_match(

                Path(
                    configuration["constraints"]["file"]
                ).resolve(),

                Path(
                    data["constraint_reference"]["path"]
                ).resolve(),

                "Handover constraint path"
            )

        else:

            require(

                handover["accepted_configuration"] is None,

                "Unavailable configuration incorrectly accepted"
            )

        for key in [

            "deployment_ready",

            "bitstream_generation_authorized",

            "automatic_deployment_allowed"
        ]:

            require(

                handover[key] is False,

                f"Unexpected handover authorization: {key}"
            )

        data["handover"] = handover

        data["handover_pointer"] = pointer

        family_results.append({

            "family": family,

            "handover_status": expected_handover_status,

            "final_acceptance_status": final_status,

            "validated_artifacts": validated_artifacts,

            "report_path": str(report_path),

            "execution_log": str(log_path),

            "status": "PASS"
        })

        print(
            "  Handover status:",
            expected_handover_status
        )

    return {

        "families_validated": 2,

        "family_results": family_results,

        "handover_integration": "PASSED"
    }


# ==================================================
# T18 - DEPLOYMENT ASSESSMENT INTEGRATION
# ==================================================

def test_deployment_integration(collected_results):

    require_match(

        len(collected_results),

        2,

        "Available constrained pipelines"
    )

    family_results = []

    required_checks = {

        "acceptance",

        "device",

        "physical_constraints",

        "functional_verification",

        "timing",

        "resources",

        "implementation_artifacts",

        "toolchain"
    }

    for family, data in collected_results.items():

        workspace = data["workspace"]

        stage2 = data["stage2_report"]

        require(

            "handover" in data,

            f"{family}: Stage 3 handover unavailable"
        )

        handover = data["handover"]

        print(f"  Assessing {family} deployment readiness...")

        exit_code, log_path = run_command(

            workspace,

            [

                sys.executable,

                "-m",

                "finalization.deployment_assessor"
            ],

            "deployment_execution.log"
        )

        require_match(

            exit_code,

            0,

            f"{family} deployment assessment exit code; "
            f"inspect {log_path}"
        )

        pointer, report, report_path = (
            load_pointer_report(

                workspace

                / "outputs"

                / "stage3"

                / "latest_deployment.json",

                workspace
            )
        )

        require_match(

            report["assessment_status"],

            "COMPLETED",

            "Deployment assessment completion"
        )

        require_match(

            report["source_handover"],

            handover,

            "Deployment source handover"
        )

        require_match(

            report["source_handover_generated_at"],

            handover["generated_at"],

            "Deployment source timestamp"
        )

        require_match(

            report["source_stage2_generated_at"],

            stage2["generated_at"],

            "Deployment Stage 2 source timestamp"
        )

        for key in [

            "baseline_snapshot_id",

            "exploration_run_id",

            "target",

            "design",

            "selected_candidate_id"
        ]:

            require_match(

                report[key],

                handover[key],

                f"Deployment consistency: {key}"
            )

        require(

            report["analysis_only"] is False,

            "Constrained implementation incorrectly "
            "classified as analysis-only"
        )

        checks = report["assessment_checks"]

        require_match(

            set(checks),

            required_checks,

            "Required deployment assessment checks"
        )

        require_match(

            report["total_checks"],

            8,

            "Total deployment checks"
        )

        passed_checks = sum(

            check["status"] == "PASS"

            for check in checks.values()
        )

        require_match(

            report["passed_checks"],

            passed_checks,

            "Passed assessment count"
        )

        require_match(

            report["failed_checks"],

            8 - passed_checks,

            "Failed assessment count"
        )

        require_match(

            checks["device"]["status"],

            "PASS",

            "Device compatibility"
        )

        require_match(

            checks["toolchain"]["status"],

            "PASS",

            "Toolchain discovery"
        )

        classification = handover[
            "classification"
        ]

        available = classification[
            "accepted_configuration_available"
        ]

        final_status = classification[
            "final_acceptance_status"
        ]

        require_match(

            report["final_acceptance_status"],

            final_status,

            "Deployment acceptance status"
        )

        physical = checks[
            "physical_constraints"
        ]

        if available:

            require_match(

                physical["status"],

                "PASS",

                "Genuine physical constraint validation: "
                + str(physical.get("reason"))
            )

            require(

                physical[
                    "constraint_integrity_verified"
                ] is True,

                "Genuine constraint integrity not verified"
            )

            require(

                physical[
                    "physical_constraint_coverage_verified"
                ] is True,

                "Genuine pin coverage not verified"
            )

            require_match(

                set(physical["required_ports"]),

                set(TEST_CASES[family]["pins"]),

                "Required RTL port coverage"
            )

            require_match(

                set(physical["assigned_ports"]),

                set(TEST_CASES[family]["pins"]),

                "Assigned RTL port coverage"
            )

            require(

                not physical["missing_ports"],

                "Missing physical port assignments"
            )

            require(

                not physical["duplicate_pins"],

                "Duplicate physical pin assignments"
            )

            require(

                not physical["unknown_ports"],

                "Unknown physical port assignments"
            )

        else:

            require_match(

                physical["status"],

                "FAIL",

                "Unavailable configuration constraint restriction"
            )

        expected_eligible = (

            available is True

            and final_status == "ACCEPTED"

            and passed_checks == 8
        )

        require_match(

            report["bitstream_generation_eligible"],

            expected_eligible,

            "Bitstream eligibility"
        )

        require_match(

            report["bitstream_generation_authorized"],

            expected_eligible,

            "Bitstream authorization"
        )

        if expected_eligible:

            expected_readiness = (
                "BITSTREAM_GENERATION_ELIGIBLE"
            )

            expected_scope = "EXPERIMENTAL_ONLY"

        elif not available:

            expected_readiness = "REPORTING_ONLY"

            expected_scope = "NONE"

        else:

            expected_readiness = "NOT_ELIGIBLE"

            expected_scope = "NONE"

        require_match(

            report["deployment_readiness_status"],

            expected_readiness,

            "Deployment readiness classification"
        )

        require_match(

            report["bitstream_generation_scope"],

            expected_scope,

            "Bitstream generation scope"
        )

        require_match(

            report["bitstream_generation_status"],

            "NOT_PERFORMED",

            "Bitstream generation status"
        )

        for key in [

            "deployment_ready",

            "automatic_deployment_allowed",

            "board_compatibility_verified",

            "package_compatibility_verified",

            "physical_hardware_validation_performed"
        ]:

            require(

                report[key] is False,

                f"Unsupported deployment claim: {key}"
            )

        require(

            bool(report["deployment_blockers"]),

            "Physical deployment blockers missing"
        )

        # ------------------------------------------
        # Production loader revalidation
        # ------------------------------------------

        validation_code = """
from finalization.deployment_assessor import (
    load_latest_deployment_report
)

report = load_latest_deployment_report()

assert report["assessment_status"] == "COMPLETED"
assert report["deployment_ready"] is False

print("Deployment report revalidation: PASS")
"""

        reload_code, reload_log = run_command(

            workspace,

            [

                sys.executable,

                "-c",

                validation_code
            ],

            "deployment_revalidation.log",

            timeout=180
        )

        require_match(

            reload_code,

            0,

            f"Deployment report revalidation; "
            f"inspect {reload_log}"
        )

        data["deployment_report"] = report

        data["deployment_pointer"] = pointer

        family_results.append({

            "family": family,

            "final_acceptance_status": final_status,

            "assessment_status": "COMPLETED",

            "physical_constraint_status":
                physical["status"],

            "physical_constraint_coverage_verified":
                physical[
                    "physical_constraint_coverage_verified"
                ],

            "passed_checks": passed_checks,

            "failed_checks": 8 - passed_checks,

            "deployment_readiness_status":
                expected_readiness,

            "bitstream_generation_authorized":
                expected_eligible,

            "deployment_ready": False,

            "report_path": str(report_path),

            "execution_log": str(log_path),

            "status": "PASS"
        })

        print("  Physical constraints:", physical["status"])

        print("  Assessment checks:", passed_checks, "/ 8")

        print("  Readiness:", expected_readiness)

        print("  Bitstream authorized:", expected_eligible)

    return {

        "families_validated": 2,

        "family_results": family_results,

        "deployment_integration": "PASSED",

        "physical_hardware_validation_performed": False
    }


# ==================================================
# MAIN VALIDATION RUNNER
# ==================================================

def main():

    print("\n" + "=" * 70)

    print("STAGE 3.2 - CONSTRAINED DEPLOYMENT INTEGRATION")

    print("=" * 70)

    VALIDATION_DIR.mkdir(

        parents=True,

        exist_ok=True
    )

    workspace = Path(

        tempfile.mkdtemp(

            prefix="validation_",

            dir=VALIDATION_DIR
        )
    )

    collected_results = {}

    results = []

    tests = [

        (

            "T15",

            "Genuine constrained ECP5 implementation",

            lambda: test_constrained_pipeline(

                workspace,

                "ECP5",

                collected_results
            )
        ),

        (

            "T16",

            "Genuine constrained iCE40 implementation",

            lambda: test_constrained_pipeline(

                workspace,

                "iCE40",

                collected_results
            )
        ),

        (

            "T17",

            "Stage 3 handover and artifact integrity",

            lambda: test_handover_integration(
                collected_results
            )
        ),

        (

            "T18",

            "Deployment assessment and eligibility",

            lambda: test_deployment_integration(
                collected_results
            )
        )
    ]

    for test_id, test_name, function in tests:

        print(f"\n[{test_id}] {test_name}")

        try:

            details = function()

            results.append({

                "test_id": test_id,

                "test_name": test_name,

                "status": "PASS",

                "details": details
            })

            print("Result: PASS")

        except Exception as error:

            results.append({

                "test_id": test_id,

                "test_name": test_name,

                "status": "FAIL",

                "error_type": type(error).__name__,

                "error": str(error),

                "traceback": traceback.format_exc()
            })

            print("Result: FAIL")

            print(
                f"{type(error).__name__}: {error}"
            )

    passed = sum(

        result["status"] == "PASS"

        for result in results
    )

    failed = len(results) - passed

    overall_status = (

        "PASSED" if failed == 0 else "FAILED"
    )

    # Record genuine positive constraint coverage
    # separately from successful restriction testing.

    coverage_results = {}

    for family, data in collected_results.items():

        deployment = data.get("deployment_report")

        if deployment is None:

            coverage_results[family] = (
                "NOT_COMPLETED"
            )

            continue

        physical = deployment[
            "assessment_checks"
        ]["physical_constraints"]

        coverage_results[family] = (

            "VERIFIED"

            if physical[
                "physical_constraint_coverage_verified"
            ]

            else "NOT_ESTABLISHED"
        )

    report = {

        "stage": "3.2.7",

        "validation_type": (
            "CONSTRAINED_DEPLOYMENT_INTEGRATION"
        ),

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "workspace": str(workspace),

        "total_tests": len(results),

        "passed": passed,

        "failed": failed,

        "overall_status": overall_status,

        "genuine_constraint_coverage": coverage_results,

        "physical_hardware_validation_performed": False,

        "production_pipeline_reports_modified": False,

        "results": results
    }

    save_json(

        VALIDATION_REPORT,

        report
    )

    print("\n" + "=" * 70)

    print("DEPLOYMENT INTEGRATION VALIDATION SUMMARY")

    print("=" * 70)

    for result in results:

        print(

            f"{result['test_id']} - "

            f"{result['test_name']}: "

            f"{result['status']}"
        )

    print(f"\nTotal tests: {len(results)}")

    print(f"Passed: {passed}")

    print(f"Failed: {failed}")

    print(f"Overall status: {overall_status}")

    print("\nGenuine constraint coverage:")

    for family, status in coverage_results.items():

        print(f"  {family}: {status}")

    print(f"\nReport saved: {VALIDATION_REPORT}")

    print(f"Preserved workspace: {workspace}")

    print("=" * 70)

    return 0 if failed == 0 else 1


# ==================================================
# COMMAND-LINE EXECUTION
# ==================================================

if __name__ == "__main__":

    raise SystemExit(main())