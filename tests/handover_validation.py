import json
import sys
import tempfile
import traceback

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch


# ==================================================
# PROJECT SETUP
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))

from finalization import handover_manager as hm


OUTPUT_DIR = PROJECT_ROOT / "outputs"

VALIDATION_REPORT = (
    OUTPUT_DIR / "handover_validation_report.json"
)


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


# ==================================================
# TEST 1 - STAGE 2 REPORT RETRIEVAL
# ==================================================

def test_stage2_report_retrieval():

    report = hm.retrieve_stage2_report()

    require_match(
        report["stage2_report_status"],
        "COMPLETED",
        "Stage 2 report status"
    )

    require_match(
        report["summary_consistency_status"],
        "PASSED",
        "Summary consistency"
    )

    require_match(
        report["source_report_consistency_status"],
        "PASSED",
        "Source report consistency"
    )

    snapshot_id = hm.validate_snapshot_id(
        report["baseline_snapshot_id"]
    )

    handover = hm.extract_handover(report)

    require_match(
        handover["handover_stage"],
        "Stage 3",
        "Handover destination"
    )

    require_match(
        handover["final_acceptance_status"],
        report["final_acceptance_status"],
        "Acceptance status"
    )

    require_match(
        handover["selected_candidate_id"],
        report["selected_candidate_id"],
        "Selected candidate identity"
    )

    return {
        "baseline_snapshot_id": snapshot_id,
        "target": report["target"],
        "report_status": "COMPLETED",
        "consistency_status": "PASSED"
    }


# ==================================================
# TEST 2 - HANDOVER CLASSIFICATIONS
# ==================================================

def test_handover_classifications():

    cases = [

        (
            "ACCEPTED",
            "AVAILABLE",
            "ACCEPTED_CONFIGURATION",
            True
        ),

        (
            "CONDITIONALLY_ACCEPTED",
            "CONDITIONALLY_AVAILABLE",
            "CONDITIONAL_CONFIGURATION",
            True
        ),

        (
            "INCOMPLETE",
            "NOT_AVAILABLE",
            "REPORTING_ONLY",
            False
        ),

        (
            "REJECTED",
            "NOT_AVAILABLE",
            "REPORTING_ONLY",
            False
        ),

        (
            "SKIPPED",
            "NOT_AVAILABLE",
            "REPORTING_ONLY",
            False
        ),

        (
            "NOT_PERFORMED",
            "NOT_AVAILABLE",
            "REPORTING_ONLY",
            False
        )
    ]

    validated_cases = []

    for (
        acceptance,
        handover_status,
        processing_mode,
        configuration_available
    ) in cases:

        handover = {

            "final_acceptance_status": acceptance,

            "handover_status": handover_status
        }

        result = hm.classify_handover(handover)

        require_match(
            result["handover_status"],
            handover_status,
            "Handover status"
        )

        require_match(
            result["processing_mode"],
            processing_mode,
            "Processing mode"
        )

        require_match(
            result["accepted_configuration_available"],
            configuration_available,
            "Configuration availability"
        )

        require_match(
            result["deployment_assessment_available"],
            configuration_available,
            "Deployment assessment availability"
        )

        require(
            result["reporting_available"] is True,
            "Reporting must remain available."
        )

        require(
            result["bitstream_generation_authorized"]
            is False,
            "Unexpected bitstream authorization."
        )

        require(
            result["automatic_deployment_allowed"]
            is False,
            "Unexpected deployment authorization."
        )

        validated_cases.append({

            "acceptance_status": acceptance,

            "handover_status": handover_status,

            "processing_mode": processing_mode,

            "status": "PASS"
        })

    return {

        "total_cases": len(cases),

        "passed_cases": len(validated_cases),

        "cases": validated_cases
    }


# ==================================================
# TEST 3 - BASELINE ARTIFACT INTEGRITY
# ==================================================

def test_baseline_artifact_integrity():

    report = hm.retrieve_stage2_report()

    handover = hm.extract_handover(report)

    validation = hm.validate_baseline_artifacts(
        report,
        handover
    )

    require_match(
        validation["artifact_validation_status"],
        "PASSED",
        "Baseline artifact validation"
    )

    require_match(
        validation["total_artifacts"],
        10,
        "Total baseline artifacts"
    )

    require_match(
        validation["validated_artifacts"],
        10,
        "Validated baseline artifacts"
    )

    validated_names = set(
        validation["artifacts"]
    )

    require_match(
        validated_names,
        set(hm.REQUIRED_ARTIFACTS),
        "Required artifact names"
    )

    total_bytes = 0

    for name, artifact in (
        validation["artifacts"].items()
    ):

        require_match(
            artifact["integrity_status"],
            "PASSED",
            f"{name} integrity"
        )

        require(
            Path(artifact["path"]).is_file(),
            f"{name} does not exist."
        )

        require(
            artifact["size_bytes"] > 0,
            f"{name} is empty."
        )

        require(
            len(artifact["sha256"]) == 64,
            f"{name} has an invalid SHA-256 hash."
        )

        total_bytes += artifact["size_bytes"]

    return {

        "total_artifacts": 10,

        "validated_artifacts": 10,

        "total_artifact_bytes": total_bytes,

        "artifact_names": sorted(validated_names),

        "integrity_status": "PASSED"
    }


# ==================================================
# TEST 4 - REPORTING-ONLY HANDOVER
# ==================================================

def test_reporting_only_handover():

    report = hm.retrieve_stage2_report()

    handover = hm.extract_handover(report)

    classification = hm.classify_handover(
        handover
    )

    require_match(
        classification["processing_mode"],
        "REPORTING_ONLY",
        "Processing mode"
    )

    require_match(
        classification["handover_status"],
        "NOT_AVAILABLE",
        "Handover status"
    )

    require(
        classification["reporting_available"]
        is True,
        "Reporting is unavailable."
    )

    require(
        classification[
            "accepted_configuration_available"
        ] is False,
        "Unexpected accepted configuration."
    )

    require(
        classification[
            "deployment_assessment_available"
        ] is False,
        "Unexpected deployment assessment."
    )

    require(
        handover["accepted_configuration"] is None,
        "Reporting-only handover contains "
        "an accepted configuration."
    )

    configuration_validation = (
        hm.validate_accepted_configuration(
            report,
            handover,
            classification
        )
    )

    require_match(
        configuration_validation[
            "configuration_validation_status"
        ],
        "NOT_APPLICABLE",
        "Configuration validation"
    )

    final_validation = hm.validate_final_artifacts(
        report,
        handover,
        classification
    )

    require_match(
        final_validation["total_artifacts"],
        0,
        "Final artifact count"
    )

    require_match(
        final_validation["artifact_validation_status"],
        "NOT_APPLICABLE",
        "Final artifact validation"
    )

    return {

        "processing_mode": "REPORTING_ONLY",

        "final_acceptance_status": handover[
            "final_acceptance_status"
        ],

        "reporting_available": True,

        "accepted_configuration_available": False,

        "deployment_assessment_available": False,

        "configuration_validation_status": (
            "NOT_APPLICABLE"
        ),

        "final_artifact_count": 0
    }


# ==================================================
# TEST 5 - REPORT GENERATION AND RETRIEVAL
# ==================================================

def test_handover_report_generation():

    generated_report = hm.generate_handover_report()

    require_match(
        generated_report["handover_processing_status"],
        "COMPLETED",
        "Handover processing"
    )

    require_match(
        generated_report[
            "stage2_report_validation_status"
        ],
        "PASSED",
        "Stage 2 validation"
    )

    require_match(
        generated_report[
            "handover_consistency_status"
        ],
        "PASSED",
        "Handover consistency"
    )

    require_match(
        generated_report["total_validated_artifacts"],
        10,
        "Total validated artifacts"
    )

    # Save and reload inside an isolated directory.
    # Existing production reports remain unchanged.

    with tempfile.TemporaryDirectory(
        prefix="stage3_handover_test_"
    ) as temporary_directory:

        temporary_root = Path(
            temporary_directory
        ).resolve()

        temporary_handover_directory = (
            temporary_root / "handover"
        )

        temporary_pointer = (
            temporary_root / "latest_handover.json"
        )

        with patch.object(
            hm,
            "HANDOVER_DIR",
            temporary_handover_directory
        ), patch.object(
            hm,
            "LATEST_HANDOVER_REPORT",
            temporary_pointer
        ):

            report_path = hm.save_handover_report(
                generated_report
            )

            require(
                Path(report_path).is_file(),
                "Handover report was not saved."
            )

            require(
                temporary_pointer.is_file(),
                "Handover pointer was not saved."
            )

            loaded_report = (
                hm.load_latest_handover_report()
            )

            require_match(
                loaded_report,
                generated_report,
                "Saved and loaded handover report"
            )

            with temporary_pointer.open(
                "r",
                encoding="utf-8"
            ) as file:

                pointer = json.load(file)

            require_match(
                pointer["baseline_snapshot_id"],
                generated_report[
                    "baseline_snapshot_id"
                ],
                "Pointer baseline identity"
            )

            require_match(
                pointer["report_reference"],
                hm.create_file_record(report_path),
                "Pointer report integrity"
            )

            regenerated_report = (
                hm.generate_handover_report()
            )

            original = deepcopy(generated_report)

            regenerated = deepcopy(
                regenerated_report
            )

            original.pop("generated_at")

            regenerated.pop("generated_at")

            require_match(
                original,
                regenerated,
                "Report reproducibility"
            )

    return {

        "report_generation": "PASSED",

        "report_preservation": "PASSED",

        "pointer_validation": "PASSED",

        "report_retrieval": "PASSED",

        "report_reproducibility": "PASSED",

        "production_reports_modified": False
    }


# ==================================================
# AUTOMATED TEST RUNNER
# ==================================================

def run_validation():

    tests = [

        (
            "T1",
            "Stage 2 report retrieval",
            test_stage2_report_retrieval
        ),

        (
            "T2",
            "Handover classifications",
            test_handover_classifications
        ),

        (
            "T3",
            "Baseline artifact integrity",
            test_baseline_artifact_integrity
        ),

        (
            "T4",
            "Reporting-only handover",
            test_reporting_only_handover
        ),

        (
            "T5",
            "Handover report generation and retrieval",
            test_handover_report_generation
        )
    ]

    results = []

    print("\n" + "=" * 65)

    print("STAGE 3.1.6 - HANDOVER VALIDATION")

    print("BATCH 1 - TESTS T1 TO T5")

    print("=" * 65)

    for test_id, test_name, test_function in tests:

        print(f"\n[{test_id}] {test_name}")

        try:

            details = test_function()

            result = {

                "test_id": test_id,

                "test_name": test_name,

                "status": "PASS",

                "details": details
            }

            print("Result: PASS")

        except Exception as error:

            result = {

                "test_id": test_id,

                "test_name": test_name,

                "status": "FAIL",

                "error_type": type(error).__name__,

                "error": str(error),

                "traceback": traceback.format_exc()
            }

            print("Result: FAIL")

            print(
                f"{type(error).__name__}: {error}"
            )

        results.append(result)

    passed = sum(
        result["status"] == "PASS"
        for result in results
    )

    failed = len(results) - passed

    report = {

        "stage": "3.1.6",

        "validation_type": "HANDOVER_VALIDATION",

        "batch": 1,

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_tests": len(results),

        "passed": passed,

        "failed": failed,

        "overall_status": (
            "PASSED" if failed == 0 else "FAILED"
        ),

        "results": results
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    with VALIDATION_REPORT.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4
        )

    print("\n" + "=" * 65)

    print("VALIDATION SUMMARY")

    print("=" * 65)

    for result in results:

        print(
            f"{result['test_id']} - "
            f"{result['test_name']}: "
            f"{result['status']}"
        )

    print(f"\nTotal tests: {len(results)}")

    print(f"Passed: {passed}")

    print(f"Failed: {failed}")

    print(
        "Overall status:",
        report["overall_status"]
    )

    print(
        "\nValidation report:",
        VALIDATION_REPORT
    )

    print("=" * 65)

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    raise SystemExit(run_validation())