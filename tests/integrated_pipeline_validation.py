import sys
import json
import shutil
import hashlib
import tempfile
import subprocess

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "outputs"

VALIDATION_DIR = OUTPUT_DIR / "integrated_pipeline_validation"

TEST_CASES = {
    "ECP5": {
        "device": "LFE5U-45F",
        "expected_acceptance": "CONDITIONALLY_ACCEPTED",
        "expected_exit_code": 0,
        "expected_handover": "CONDITIONALLY_AVAILABLE"
    },
    "iCE40": {
        "device": "HX8K",
        "expected_acceptance": "INCOMPLETE",
        "expected_exit_code": 1,
        "expected_handover": "NOT_AVAILABLE"
    }
}


def require(condition, message):

    if not condition:
        raise AssertionError(message)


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

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        json.dumps(data, indent=4),
        encoding="utf-8"
    )


def validate_reference(reference, workspace):

    path = Path(reference["path"]).resolve()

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

    require(
        path.stat().st_size == reference["size_bytes"],
        f"File size mismatch: {path}"
    )

    actual_hash = hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

    require(
        actual_hash == reference["sha256"],
        f"File hash mismatch: {path}"
    )


# ==================================================
# ISOLATED WORKSPACE PREPARATION
# ==================================================

def prepare_workspace(workspace):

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
        "verification"
    ]

    for directory in directories:

        shutil.copytree(
            PROJECT_ROOT / directory,
            workspace / directory,
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc"
            )
        )

    for filename in [
        "main.py",
        "input_handler.py",
        "error_handler.py",
        "report_generator.py"
    ]:

        shutil.copy2(
            PROJECT_ROOT / filename,
            workspace / filename
        )

    tests_directory = workspace / "tests"

    tests_directory.mkdir(exist_ok=True)

    for filename in [
        "multiplier.v",
        "multiplier_tb.v"
    ]:

        source = PROJECT_ROOT / "tests" / filename

        require(
            source.is_file(),
            f"Missing test file: {source}"
        )

        shutil.copy2(
            source,
            tests_directory / filename
        )

    (workspace / "outputs").mkdir(
        exist_ok=True
    )


# ==================================================
# AUTOMATED FPGA CONFIGURATION
# ==================================================

def get_configuration_inputs(workspace, device):

    registry = load_json(
        workspace / "config" / "fpga_devices.json"
    )

    for family_index, (family, profile) in enumerate(
        registry.items(),
        start=1
    ):

        devices = list(profile["devices"])

        if device not in devices:
            continue

        device_index = devices.index(device) + 1

        return [
            str(family_index),
            str(device_index),
            "50",
            "3",
            "n",
            "n",
            "n",
            "",
            "n"
        ]

    raise ValueError(
        f"Device not found in registry: {device}"
    )


# ==================================================
# T6 AND T7 - INTEGRATED PIPELINE EXECUTION
# ==================================================

def test_integrated_pipeline(
    workspace,
    family,
    collected_results
):

    case = TEST_CASES[family]

    device = case["device"]

    run_directory = workspace / family

    prepare_workspace(run_directory)

    configuration_inputs = get_configuration_inputs(
        run_directory,
        device
    )

    inputs = [
        "tests/multiplier.v",
        "multiplier",
        "tests/multiplier_tb.v",
        "multiplier_tb"
    ]

    inputs.extend(configuration_inputs)

    inputs.extend([
        "y",
        "1",
        "y",
        "tests/multiplier_tb.v",
        "multiplier_tb",
        "dut"
    ])

    input_text = "\n".join(inputs) + "\n"

    (run_directory / "automated_inputs.txt").write_text(
        input_text,
        encoding="utf-8"
    )

    print(f"  Target: {device}")

    print("  Executing complete pipeline...")

    log_path = run_directory / "pipeline_execution.log"

    with log_path.open(
        "w",
        encoding="utf-8"
    ) as log:

        result = subprocess.run(
            [sys.executable, "main.py"],
            cwd=run_directory,
            input=input_text,
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=1800
        )

    outputs = run_directory / "outputs"

    error_report = outputs / "error_report.json"

    if error_report.exists():

        raise RuntimeError(
            "Pipeline generated an error report:\n"
            + error_report.read_text(encoding="utf-8")
            + f"\nFull log: {log_path}"
        )

    require(
        result.returncode == case["expected_exit_code"],
        f"Unexpected exit code: {result.returncode}. "
        f"Inspect {log_path}"
    )

    stage1_report = load_json(
        outputs / "analysis_report.json"
    )

    require(
        bool(stage1_report),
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

    pointer = load_json(
        outputs / "latest_stage2_report.json"
    )

    report_path = Path(
        pointer["report_path"]
    ).resolve()

    require(
        report_path.is_relative_to(outputs.resolve()),
        "Stage 2 report outside isolated workspace"
    )

    report = load_json(report_path)

    require(
        configuration["target"]["device"] == device,
        "Incorrect FPGA target"
    )

    require(
        configuration["requirements"][
            "target_frequency_mhz"
        ] == 50,
        "Incorrect target frequency"
    )

    require(
        configuration["requirements"][
            "optimisation_objective"
        ] == "Balanced",
        "Incorrect optimisation objective"
    )

    require(
        configuration["constraints"]["analysis_only"]
        is True,
        "Expected analysis-only configuration"
    )

    require(
        implementation["pipeline_status"] == "SUCCESS",
        "Baseline implementation failed"
    )

    require(
        implementation["requirement_status"] == "PASS",
        "Baseline requirements not satisfied"
    )

    require(
        scope["stage1_verification_status"] == "PASS",
        "Original RTL functional verification failed"
    )

    require(
        session["exploration_enabled"] is True,
        "Exploration was not enabled"
    )

    require(
        session["exploration_status"] == "COMPLETED",
        "Exploration did not complete successfully"
    )

    require(
        session["optimization_status"] == "COMPLETED",
        "Optimisation incomplete"
    )

    require(
        session["verification_status"] == "COMPLETED",
        "Verification workflow incomplete"
    )

    require(
        report["stage2_report_status"] == "COMPLETED",
        "Stage 2 report incomplete"
    )

    require(
        report["final_acceptance_status"]
        == case["expected_acceptance"],
        "Unexpected final acceptance status: "
        + report["final_acceptance_status"]
    )

    collected_results[family] = {
        "workspace": run_directory,
        "configuration": configuration,
        "implementation": implementation,
        "session": session,
        "pointer": pointer,
        "report": report,
        "exit_code": result.returncode
    }

    print(f"  Exit code: {result.returncode}")

    print(
        "  Final acceptance:",
        report["final_acceptance_status"]
    )

    print(
        "  Stage 2 report:",
        report["stage2_report_status"]
    )

    return {
        "device": device,
        "exit_code": result.returncode,
        "final_acceptance_status":
            report["final_acceptance_status"],
        "report_path": str(report_path),
        "execution_log": str(log_path)
    }


# ==================================================
# T8 - CONSOLIDATED REPORT CONSISTENCY
# ==================================================

def test_report_consistency(collected_results):

    require(
        len(collected_results) == 2,
        "Both integrated pipeline tests must pass"
    )

    validated_references = 0

    snapshot_ids = set()

    exploration_ids = set()

    for family, data in collected_results.items():

        report = data["report"]

        session = data["session"]

        pointer = data["pointer"]

        workspace = data["workspace"]

        require(
            report["report_collection_status"]
            == "COMPLETED",
            f"{family}: Report collection incomplete"
        )

        require(
            report["source_report_consistency_status"]
            == "PASSED",
            f"{family}: Source report inconsistency"
        )

        require(
            report["summary_consistency_status"]
            == "PASSED",
            f"{family}: Summary inconsistency"
        )

        require(
            report["total_source_reports"] == 11,
            f"{family}: Unexpected source report count"
        )

        require(
            report["available_source_reports"] == 11,
            f"{family}: Missing source reports"
        )

        for key in [
            "baseline_snapshot_id",
            "exploration_run_id"
        ]:

            require(
                report[key] == session[key] == pointer[key],
                f"{family}: Identity mismatch: {key}"
            )

        snapshot_ids.add(
            report["baseline_snapshot_id"]
        )

        exploration_ids.add(
            report["exploration_run_id"]
        )

        require(
            report["target"]
            == data["configuration"]["target"],
            f"{family}: Target mismatch"
        )

        require(
            report["requirements"]
            == data["configuration"]["requirements"],
            f"{family}: Requirement mismatch"
        )

        validate_reference(
            pointer["report_reference"],
            workspace
        )

        for name, reference in report[
            "source_report_references"
        ].items():

            require(
                reference is not None,
                f"{family}: Missing reference: {name}"
            )

            validate_reference(
                reference,
                workspace
            )

            validated_references += 1

        # Reload and regenerate the consolidated report
        # using the actual production report functions.

        validation_code = """
from implementation.stage2_report import (
    load_latest_stage2_report,
    generate_stage2_report
)

saved = load_latest_stage2_report()
regenerated = generate_stage2_report()

saved.pop("generated_at", None)
regenerated.pop("generated_at", None)

if saved != regenerated:
    raise AssertionError(
        "Regenerated Stage 2 report differs from saved report"
    )

print("Report regeneration: PASS")
"""

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                validation_code
            ],
            cwd=workspace,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120
        )

        require(
            result.returncode == 0,
            f"{family}: Report regeneration failed:\n"
            + result.stdout
            + result.stderr
        )

    require(
        len(snapshot_ids) == 2,
        "Baseline snapshot identity collision"
    )

    require(
        len(exploration_ids) == 2,
        "Exploration identity collision"
    )

    require(
        validated_references == 22,
        "Unexpected validated reference count"
    )

    return (
        "22 source report references, 2 consolidated "
        "report hashes and report regeneration validated"
    )


# ==================================================
# T9 - FINAL CONFIGURATION AND ACCEPTANCE
# ==================================================

def test_final_acceptance(collected_results):

    require(
        len(collected_results) == 2,
        "Both integrated pipeline tests must pass"
    )

    for family, data in collected_results.items():

        report = data["report"]

        session = data["session"]

        verification = load_json(
            session["verification_report"]
        )

        run_directory = Path(
            session["verification_report"]
        ).parent

        selection = load_json(
            run_directory
            / "configuration_selection_report.json"
        )

        recovery = load_json(
            run_directory
            / "configuration_recovery_report.json"
        )

        rtl = load_json(
            run_directory
            / "rtl_verification_report.json"
        )

        reimplementation = load_json(
            run_directory
            / "final_reimplementation_report.json"
        )

        acceptance = load_json(
            run_directory
            / "final_acceptance_report.json"
        )

        require(
            selection["selection_status"]
            == "SELECTION_CONFIRMED",
            f"{family}: Selection not confirmed"
        )

        require(
            selection["user_confirmed"] is True,
            f"{family}: Confirmation flag missing"
        )

        require(
            selection["selected_candidate_id"]
            == report["selected_candidate_id"]
            == verification["selected_candidate_id"],
            f"{family}: Selected candidate mismatch"
        )

        require(
            recovery["configuration_recovery_status"]
            == "COMPLETED",
            f"{family}: Configuration recovery failed"
        )

        require(
            rtl["rtl_verification_status"] == "PASS",
            f"{family}: Selected RTL verification failed"
        )

        require(
            reimplementation["reimplementation_status"]
            == "COMPLETED",
            f"{family}: Reimplementation incomplete"
        )

        expected = TEST_CASES[family][
            "expected_acceptance"
        ]

        require(
            acceptance["final_acceptance_status"]
            == verification["final_acceptance_status"]
            == report["final_acceptance_status"]
            == session["final_acceptance_status"]
            == expected,
            f"{family}: Final acceptance mismatch"
        )

        require(
            report["acceptance_passed"] is False,
            f"{family}: Incorrect unconditional acceptance"
        )

        require(
            report["conditional_acceptance"]
            == (expected == "CONDITIONALLY_ACCEPTED"),
            f"{family}: Conditional acceptance mismatch"
        )

        summary = report["final_verification_summary"]

        if expected == "CONDITIONALLY_ACCEPTED":

            require(
                summary["accepted_configuration"]
                is not None,
                f"{family}: Accepted configuration missing"
            )

            require(
                summary["final_implementation_metrics"]
                is not None,
                f"{family}: Final metrics missing"
            )

        else:

            require(
                summary["accepted_configuration"] is None,
                f"{family}: Incomplete design incorrectly accepted"
            )

        print(
            f"  {family}: {expected} correctly represented"
        )

    return (
        "Configuration selection, recovery, RTL verification, "
        "reimplementation and acceptance consistency validated"
    )


# ==================================================
# T10 - STAGE 3 HANDOVER AND SAFETY RESTRICTIONS
# ==================================================

def test_stage3_handover(collected_results):

    require(
        len(collected_results) == 2,
        "Both integrated pipeline tests must pass"
    )

    for family, data in collected_results.items():

        report = data["report"]

        handover = report["stage3_handover"]

        verification = report[
            "final_verification_summary"
        ]

        require(
            handover["handover_status"]
            == TEST_CASES[family]["expected_handover"],
            f"{family}: Unexpected handover status"
        )

        require(
            handover["reporting_handover_available"]
            is True,
            f"{family}: Reporting handover unavailable"
        )

        for key in [
            "selected_candidate_id",
            "final_acceptance_status",
            "accepted_configuration",
            "effective_parameters",
            "final_implementation_metrics",
            "artifact_references"
        ]:

            require(
                handover[key] == verification[key],
                f"{family}: Handover mismatch: {key}"
            )

        require(
            handover["analysis_only"] is True,
            f"{family}: Analysis-only restriction missing"
        )

        require(
            report["deployment_ready"] is False,
            f"{family}: Incorrect deployment readiness"
        )

        require(
            handover["deployment_ready"] is False,
            f"{family}: Deployment incorrectly authorized"
        )

        require(
            handover["bitstream_generation_authorized"]
            is False,
            f"{family}: Bitstream incorrectly authorized"
        )

        require(
            handover["automatic_deployment_allowed"]
            is False,
            f"{family}: Automatic deployment enabled"
        )

        require(
            handover["deployment_reassessment_required"]
            is True,
            f"{family}: Deployment reassessment missing"
        )

        require(
            report["full_timing_signoff"] is False,
            f"{family}: Incorrect timing signoff claim"
        )

        require(
            report["physical_hardware_validation_performed"]
            is False,
            f"{family}: Incorrect hardware validation claim"
        )

        require(
            report["bitstream_generation_status"]
            == "NOT_PERFORMED",
            f"{family}: Incorrect bitstream status"
        )

        require(
            bool(handover["deployment_blockers"]),
            f"{family}: Deployment blockers missing"
        )

        print(
            f"  {family}: "
            f"{handover['handover_status']}"
        )

    return (
        "Stage 3 handover and deployment restrictions "
        "validated for both FPGA families"
    )


# ==================================================
# MAIN VALIDATION
# ==================================================

def main():

    print("\n" + "=" * 65)

    print("STAGE 2.12.6 - INTEGRATED PIPELINE VALIDATION")

    print("=" * 65)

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
            "T6 - Complete ECP5 pipeline",
            lambda: test_integrated_pipeline(
                workspace,
                "ECP5",
                collected_results
            )
        ),
        (
            "T7 - Complete iCE40 pipeline",
            lambda: test_integrated_pipeline(
                workspace,
                "iCE40",
                collected_results
            )
        ),
        (
            "T8 - Consolidated report consistency",
            lambda: test_report_consistency(
                collected_results
            )
        ),
        (
            "T9 - Final configuration and acceptance",
            lambda: test_final_acceptance(
                collected_results
            )
        ),
        (
            "T10 - Stage 3 handover restrictions",
            lambda: test_stage3_handover(
                collected_results
            )
        )
    ]

    for name, function in tests:

        print(f"\n{name}")

        try:

            details = function()

            results.append({
                "test": name,
                "status": "PASS",
                "details": details
            })

            print("PASS")

            if isinstance(details, str):

                print(f"  {details}")

        except Exception as error:

            results.append({
                "test": name,
                "status": "FAIL",
                "error_type": type(error).__name__,
                "error": str(error)
            })

            print(
                f"FAIL: {type(error).__name__}: {error}"
            )

    passed = sum(
        item["status"] == "PASS"
        for item in results
    )

    failed = len(results) - passed

    report = {
        "stage": "2.12.6",
        "validation_type":
            "INTEGRATED_PIPELINE_REGRESSION",
        "workspace": str(workspace),
        "total_tests": len(results),
        "passed": passed,
        "failed": failed,
        "overall_status":
            "PASS" if failed == 0 else "FAIL",
        "results": results
    }

    report_path = (
        OUTPUT_DIR
        / "integrated_pipeline_validation_report.json"
    )

    save_json(
        report_path,
        report
    )

    print("\n" + "=" * 65)

    print("INTEGRATED PIPELINE VALIDATION SUMMARY")

    print("=" * 65)

    for item in results:

        print(
            f"{item['test']}: {item['status']}"
        )

    print(f"\nTotal tests: {len(results)}")

    print(f"Passed: {passed}")

    print(f"Failed: {failed}")

    print(
        f"Overall status: {report['overall_status']}"
    )

    print(f"Report saved: {report_path}")

    print(f"Preserved workspace: {workspace}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    sys.exit(main())