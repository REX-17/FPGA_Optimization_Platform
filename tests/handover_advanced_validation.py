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
    OUTPUT_DIR / "handover_advanced_validation_report.json"
)

BATCH1_REPORT = (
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


def expect_failure(function, label):

    try:

        function()

    except (ValueError, FileNotFoundError) as error:

        return {
            "case": label,
            "status": "PASS",
            "detected_error": str(error),
            "error_type": type(error).__name__
        }

    raise AssertionError(
        f"Expected failure was not detected: {label}"
    )


def load_json(path):

    with Path(path).open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


# ==================================================
# CONDITIONAL CONFIGURATION TEST FIXTURE
# ==================================================

def create_conditional_fixture(root):

    root = Path(root).resolve()

    snapshot_id = "20261212_120000_000001"

    run_id = "EXPLORATION_20261212_120001_000001"

    target = {
        "family": "ECP5",
        "device": "LFE5U-45F"
    }

    requirements = {
        "target_frequency_mhz": 50.0,
        "optimisation_objective": "Balanced"
    }

    configuration = {

        "target": deepcopy(target),

        "requirements": deepcopy(requirements),

        "optimisation_objective": "Balanced",

        "constraints": {
            "analysis_only": True
        },

        "rtl_parameters": {
            "overrides": {}
        }
    }

    metrics = {

        "target": deepcopy(target),

        "analysis_only": True,

        "status": {
            "pipeline_status": "SUCCESS",
            "requirement_status": "PASS",
            "timing_status": "PASS",
            "resource_status": "PASS"
        },

        "performance": {
            "target_frequency_mhz": 50.0,
            "achieved_fmax_mhz": 100.0
        }
    }

    artifact_directory = (
        root
        / "exploration"
        / "runs"
        / run_id
        / "reimplementation"
        / "artifacts"
    )

    artifact_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    references = {}

    for name in hm.REQUIRED_ARTIFACTS:

        artifact_path = (
            artifact_directory / f"{name}.txt"
        )

        artifact_path.write_text(
            f"Synthetic validation artifact: {name}",
            encoding="utf-8"
        )

        references[name] = hm.create_file_record(
            artifact_path
        )

    stage2_report = {

        "baseline_snapshot_id": snapshot_id,

        "exploration_run_id": run_id,

        "target": deepcopy(target),

        "requirements": deepcopy(requirements),

        "optimisation_objective": "Balanced"
    }

    handover = {

        "handover_status": "CONDITIONALLY_AVAILABLE",

        "final_acceptance_status": (
            "CONDITIONALLY_ACCEPTED"
        ),

        "selected_candidate_id": "BASELINE",

        "accepted_configuration": configuration,

        "effective_parameters": {},

        "final_implementation_metrics": metrics,

        "artifact_references": references,

        "analysis_only": True,

        "reporting_handover_available": True,

        "deployment_ready": False,

        "bitstream_generation_authorized": False,

        "automatic_deployment_allowed": False,

        "deployment_reassessment_required": True
    }

    return stage2_report, handover


# ==================================================
# TEST 6 - CONDITIONALLY ACCEPTED CONFIGURATION
# ==================================================

def test_conditional_configuration():

    cases = []

    with tempfile.TemporaryDirectory(
        prefix="conditional_handover_"
    ) as temporary_directory:

        root = Path(temporary_directory).resolve()

        stage2_report, handover = (
            create_conditional_fixture(root)
        )

        classification = hm.classify_handover(
            handover
        )

        require_match(
            classification["processing_mode"],
            "CONDITIONAL_CONFIGURATION",
            "Conditional processing mode"
        )

        require(
            classification[
                "accepted_configuration_available"
            ] is True,
            "Conditional configuration unavailable."
        )

        require(
            classification[
                "deployment_assessment_available"
            ] is True,
            "Deployment assessment unavailable."
        )

        configuration_validation = (
            hm.validate_accepted_configuration(
                stage2_report,
                handover,
                classification
            )
        )

        require_match(
            configuration_validation[
                "configuration_validation_status"
            ],
            "PASSED",
            "Conditional configuration validation"
        )

        with patch.object(hm, "OUTPUT_DIR", root):

            artifact_validation = (
                hm.validate_final_artifacts(
                    stage2_report,
                    handover,
                    classification
                )
            )

        require_match(
            artifact_validation["validated_artifacts"],
            10,
            "Final artifact count"
        )

        require_match(
            artifact_validation[
                "artifact_validation_status"
            ],
            "PASSED",
            "Final artifact validation"
        )

        cases.append({
            "case": "Valid conditional configuration",
            "status": "PASS"
        })

        # Incorrect FPGA target.

        invalid = deepcopy(handover)

        invalid["accepted_configuration"][
            "target"
        ]["device"] = "LFE5U-85F"

        cases.append(
            expect_failure(
                lambda: hm.validate_accepted_configuration(
                    stage2_report,
                    invalid,
                    classification
                ),
                "Mismatched FPGA target"
            )
        )

        # Incorrect target frequency.

        invalid = deepcopy(handover)

        invalid["accepted_configuration"][
            "requirements"
        ]["target_frequency_mhz"] = 75.0

        cases.append(
            expect_failure(
                lambda: hm.validate_accepted_configuration(
                    stage2_report,
                    invalid,
                    classification
                ),
                "Mismatched requirements"
            )
        )

        # Failed implementation requirements.

        invalid = deepcopy(handover)

        invalid["final_implementation_metrics"][
            "status"
        ]["requirement_status"] = "FAIL"

        cases.append(
            expect_failure(
                lambda: hm.validate_accepted_configuration(
                    stage2_report,
                    invalid,
                    classification
                ),
                "Failed implementation requirements"
            )
        )

        # Missing accepted configuration.

        invalid = deepcopy(handover)

        invalid["accepted_configuration"] = None

        cases.append(
            expect_failure(
                lambda: hm.validate_accepted_configuration(
                    stage2_report,
                    invalid,
                    classification
                ),
                "Missing accepted configuration"
            )
        )

        # Exercise the accepted classification and
        # configuration-validation branch as well.

        accepted = deepcopy(handover)

        accepted["final_acceptance_status"] = (
            "ACCEPTED"
        )

        accepted["handover_status"] = "AVAILABLE"

        accepted_classification = (
            hm.classify_handover(accepted)
        )

        require_match(
            accepted_classification["processing_mode"],
            "ACCEPTED_CONFIGURATION",
            "Accepted processing mode"
        )

        accepted_validation = (
            hm.validate_accepted_configuration(
                stage2_report,
                accepted,
                accepted_classification
            )
        )

        require_match(
            accepted_validation[
                "configuration_validation_status"
            ],
            "PASSED",
            "Accepted configuration validation"
        )

        cases.append({
            "case": "Accepted configuration branch",
            "status": "PASS"
        })

    return {

        "fixture_type": "SYNTHETIC",

        "configuration_validation": "PASSED",

        "final_artifacts_validated": 10,

        "total_cases": len(cases),

        "cases": cases
    }


# ==================================================
# TEST 7 - INCOMPLETE CONFIGURATION HANDLING
# ==================================================

def test_incomplete_configuration():

    cases = []

    with tempfile.TemporaryDirectory(
        prefix="incomplete_handover_"
    ) as temporary_directory:

        root = Path(temporary_directory).resolve()

        stage2_report, handover = (
            create_conditional_fixture(root)
        )

        handover["final_acceptance_status"] = (
            "INCOMPLETE"
        )

        handover["handover_status"] = "NOT_AVAILABLE"

        handover["accepted_configuration"] = None

        classification = hm.classify_handover(
            handover
        )

        require_match(
            classification["processing_mode"],
            "REPORTING_ONLY",
            "Incomplete processing mode"
        )

        require(
            classification["reporting_available"]
            is True,
            "Reporting must remain available."
        )

        require(
            classification[
                "accepted_configuration_available"
            ] is False,
            "Incomplete configuration was accepted."
        )

        require(
            classification[
                "deployment_assessment_available"
            ] is False,
            "Incomplete configuration became eligible."
        )

        validation = hm.validate_accepted_configuration(
            stage2_report,
            handover,
            classification
        )

        require_match(
            validation["configuration_validation_status"],
            "NOT_APPLICABLE",
            "Incomplete configuration validation"
        )

        cases.append({
            "case": "Incomplete configuration",
            "status": "PASS"
        })

        # Incomplete configurations may still retain
        # implementation artifacts for reporting.

        with patch.object(hm, "OUTPUT_DIR", root):

            artifact_validation = (
                hm.validate_final_artifacts(
                    stage2_report,
                    handover,
                    classification
                )
            )

        require_match(
            artifact_validation["validated_artifacts"],
            10,
            "Preserved analytical artifacts"
        )

        cases.append({
            "case": "Incomplete analytical artifacts",
            "status": "PASS"
        })

        # An incomplete configuration must not
        # contain an accepted configuration.

        invalid = deepcopy(handover)

        invalid["accepted_configuration"] = {
            "target": stage2_report["target"]
        }

        cases.append(
            expect_failure(
                lambda: hm.validate_accepted_configuration(
                    stage2_report,
                    invalid,
                    classification
                ),
                "Unexpected accepted configuration"
            )
        )

        # Inconsistent acceptance classification.

        invalid = deepcopy(handover)

        invalid["handover_status"] = "AVAILABLE"

        cases.append(
            expect_failure(
                lambda: hm.classify_handover(invalid),
                "Invalid incomplete classification"
            )
        )

    return {

        "fixture_type": "SYNTHETIC",

        "processing_mode": "REPORTING_ONLY",

        "reporting_available": True,

        "accepted_configuration_available": False,

        "deployment_assessment_available": False,

        "total_cases": len(cases),

        "cases": cases
    }


# ==================================================
# TEST 8 - ARTIFACT FAILURE DETECTION
# ==================================================

def test_artifact_failure_detection():

    cases = []

    with tempfile.TemporaryDirectory(
        prefix="handover_artifact_test_"
    ) as temporary_directory:

        root = Path(temporary_directory).resolve()

        allowed_directory = root / "artifacts"

        allowed_directory.mkdir()

        artifact = allowed_directory / "artifact.txt"

        artifact.write_text(
            "ORIGINAL_ARTIFACT",
            encoding="utf-8"
        )

        reference = hm.create_file_record(artifact)

        result = hm.validate_artifact_reference(
            "test_artifact",
            reference,
            allowed_directory
        )

        require_match(
            result["integrity_status"],
            "PASSED",
            "Original artifact integrity"
        )

        cases.append({
            "case": "Valid artifact",
            "status": "PASS"
        })

        # Modify content without changing file size.

        artifact.write_text(
            "MODIFIED_ARTIFACT",
            encoding="utf-8"
        )

        require_match(
            artifact.stat().st_size,
            reference["size_bytes"],
            "Same-size modification"
        )

        cases.append(
            expect_failure(
                lambda: hm.validate_artifact_reference(
                    "modified_artifact",
                    reference,
                    allowed_directory
                ),
                "Modified artifact SHA-256"
            )
        )

        # Restore original content.

        artifact.write_text(
            "ORIGINAL_ARTIFACT",
            encoding="utf-8"
        )

        # Incorrect file size metadata.

        invalid_reference = deepcopy(reference)

        invalid_reference["size_bytes"] += 1

        cases.append(
            expect_failure(
                lambda: hm.validate_artifact_reference(
                    "incorrect_size",
                    invalid_reference,
                    allowed_directory
                ),
                "Incorrect artifact size"
            )
        )

        # Missing SHA-256 field.

        invalid_reference = deepcopy(reference)

        invalid_reference.pop("sha256")

        cases.append(
            expect_failure(
                lambda: hm.validate_artifact_reference(
                    "missing_hash",
                    invalid_reference,
                    allowed_directory
                ),
                "Missing SHA-256 reference"
            )
        )

        # Artifact outside the permitted directory.

        outside_file = root / "outside.txt"

        outside_file.write_text(
            "OUTSIDE_ARTIFACT",
            encoding="utf-8"
        )

        outside_reference = hm.create_file_record(
            outside_file
        )

        cases.append(
            expect_failure(
                lambda: hm.validate_artifact_reference(
                    "outside_artifact",
                    outside_reference,
                    allowed_directory
                ),
                "Artifact outside allowed directory"
            )
        )

        # Missing required artifact collection.

        cases.append(
            expect_failure(
                lambda: hm.validate_artifact_collection(
                    {},
                    allowed_directory,
                    require_all=True
                ),
                "Missing required artifacts"
            )
        )

        # Empty artifact.

        artifact.write_text(
            "",
            encoding="utf-8"
        )

        cases.append(
            expect_failure(
                lambda: hm.validate_artifact_reference(
                    "empty_artifact",
                    reference,
                    allowed_directory
                ),
                "Empty artifact"
            )
        )

        # Deleted artifact.

        artifact.unlink()

        cases.append(
            expect_failure(
                lambda: hm.validate_artifact_reference(
                    "deleted_artifact",
                    reference,
                    allowed_directory
                ),
                "Deleted artifact"
            )
        )

    return {

        "artifact_failure_detection": "PASSED",

        "production_artifacts_modified": False,

        "total_cases": len(cases),

        "cases": cases
    }


# ==================================================
# TEST 9 - STALE HANDOVER AND REPORT INTEGRITY
# ==================================================

def test_stale_handover_detection():

    cases = []

    report = hm.generate_handover_report()

    current_stage2 = hm.retrieve_stage2_report()

    with tempfile.TemporaryDirectory(
        prefix="stale_handover_test_"
    ) as temporary_directory:

        root = Path(temporary_directory).resolve()

        pointer_path = root / "latest_handover.json"

        handover_directory = root / "handover"

        with patch.object(
            hm,
            "HANDOVER_DIR",
            handover_directory
        ), patch.object(
            hm,
            "LATEST_HANDOVER_REPORT",
            pointer_path
        ):

            report_path = Path(
                hm.save_handover_report(report)
            )

            loaded = hm.load_latest_handover_report()

            require_match(
                loaded,
                report,
                "Original handover report"
            )

            cases.append({
                "case": "Valid saved handover",
                "status": "PASS"
            })

            # Modify the saved report without
            # updating its integrity reference.

            modified = deepcopy(report)

            modified["deployment_ready"] = True

            hm.write_json_atomic(
                modified,
                report_path
            )

            cases.append(
                expect_failure(
                    hm.load_latest_handover_report,
                    "Modified handover report"
                )
            )

            # Restore the valid report.

            hm.save_handover_report(report)

            # Modify pointer identity.

            pointer = load_json(pointer_path)

            pointer["processing_mode"] = (
                "INVALID_PROCESSING_MODE"
            )

            hm.write_json_atomic(
                pointer,
                pointer_path
            )

            cases.append(
                expect_failure(
                    hm.load_latest_handover_report,
                    "Inconsistent handover pointer"
                )
            )

            hm.save_handover_report(report)

            # Simulate a newer Stage 2 report.

            newer_stage2 = deepcopy(current_stage2)

            newer_stage2["generated_at"] = (
                "2099-01-01T00:00:00+00:00"
            )

            with patch.object(
                hm,
                "retrieve_stage2_report",
                return_value=newer_stage2
            ):

                cases.append(
                    expect_failure(
                        hm.load_latest_handover_report,
                        "Stale Stage 2 generation time"
                    )
                )

            # Simulate a different baseline snapshot.

            different_stage2 = deepcopy(
                current_stage2
            )

            different_stage2[
                "baseline_snapshot_id"
            ] = "20990101_000000_000001"

            with patch.object(
                hm,
                "retrieve_stage2_report",
                return_value=different_stage2
            ):

                cases.append(
                    expect_failure(
                        hm.load_latest_handover_report,
                        "Stale baseline identity"
                    )
                )

            # Modify a report and update its pointer
            # hash. Regeneration must still detect
            # inconsistent report contents.

            modified = deepcopy(report)

            modified["handover_reason"] = (
                "Incorrect modified handover reason"
            )

            hm.save_handover_report(modified)

            cases.append(
                expect_failure(
                    hm.load_latest_handover_report,
                    "Regenerated report mismatch"
                )
            )

            # Restore and confirm normal retrieval.

            hm.save_handover_report(report)

            restored = hm.load_latest_handover_report()

            require_match(
                restored,
                report,
                "Restored handover report"
            )

            cases.append({
                "case": "Restored report retrieval",
                "status": "PASS"
            })

    return {

        "stale_handover_detection": "PASSED",

        "report_integrity_detection": "PASSED",

        "production_reports_modified": False,

        "total_cases": len(cases),

        "cases": cases
    }


# ==================================================
# TEST 10 - DEPLOYMENT RESTRICTIONS
# ==================================================

def test_deployment_restrictions():

    cases = []

    report = hm.generate_handover_report()

    stage2_report = hm.retrieve_stage2_report()

    for field in (

        "deployment_ready",

        "bitstream_generation_authorized",

        "automatic_deployment_allowed"
    ):

        require(
            report[field] is False,
            f"Unexpected authorization: {field}"
        )

    require(
        report["deployment_reassessment_required"]
        is True,
        "Deployment reassessment is not required."
    )

    require_match(
        report["bitstream_generation_status"],
        "NOT_PERFORMED",
        "Bitstream generation status"
    )

    cases.append({
        "case": "Actual handover restrictions",
        "status": "PASS"
    })

    # Check restrictions for every acceptance state.

    for acceptance, status in (
        hm.ACCEPTANCE_HANDOVER_MAPPING.items()
    ):

        classification = hm.classify_handover({

            "final_acceptance_status": acceptance,

            "handover_status": status
        })

        require(
            classification[
                "bitstream_generation_authorized"
            ] is False,
            f"Unexpected authorization: {acceptance}"
        )

        require(
            classification[
                "automatic_deployment_allowed"
            ] is False,
            f"Unexpected deployment: {acceptance}"
        )

        require(
            classification[
                "deployment_reassessment_required"
            ] is True,
            f"Missing reassessment: {acceptance}"
        )

        cases.append({
            "case": f"Restrictions for {acceptance}",
            "status": "PASS"
        })

    # Inject invalid authorization into a handover.
    # Mock reconstruction to exercise the explicit
    # authorization checks independently.

    for field in (

        "deployment_ready",

        "bitstream_generation_authorized",

        "automatic_deployment_allowed",

        "deployment_reassessment_required"
    ):

        modified_report = deepcopy(stage2_report)

        modified_handover = modified_report[
            "stage3_handover"
        ]

        modified_handover[field] = (
            False
            if field == "deployment_reassessment_required"
            else True
        )

        if field == "deployment_ready":

            modified_report[field] = True

        with patch.object(
            hm,
            "generate_stage3_handover",
            return_value=deepcopy(modified_handover)
        ):

            cases.append(
                expect_failure(
                    lambda: hm.extract_handover(
                        modified_report
                    ),
                    f"Invalid authorization: {field}"
                )
            )

    require(
        bool(report["deployment_blockers"]),
        "Deployment blockers are missing."
    )

    return {

        "deployment_ready": False,

        "bitstream_generation_authorized": False,

        "automatic_deployment_allowed": False,

        "deployment_reassessment_required": True,

        "deployment_restrictions": "PASSED",

        "total_cases": len(cases),

        "cases": cases
    }


# ==================================================
# BATCH 1 RESULT VALIDATION
# ==================================================

def validate_batch1_results():

    report = load_json(BATCH1_REPORT)

    require_match(
        report["stage"],
        "3.1.6",
        "Batch 1 stage"
    )

    require_match(
        report["batch"],
        1,
        "Batch number"
    )

    require_match(
        report["total_tests"],
        5,
        "Batch 1 test count"
    )

    require_match(
        report["passed"],
        5,
        "Batch 1 passed tests"
    )

    require_match(
        report["failed"],
        0,
        "Batch 1 failed tests"
    )

    require_match(
        report["overall_status"],
        "PASSED",
        "Batch 1 status"
    )

    expected_ids = {
        "T1", "T2", "T3", "T4", "T5"
    }

    actual_ids = {
        result["test_id"]
        for result in report["results"]
        if result["status"] == "PASS"
    }

    require_match(
        actual_ids,
        expected_ids,
        "Batch 1 successful test identities"
    )

    return report


# ==================================================
# AUTOMATED TEST RUNNER
# ==================================================

def run_validation():

    batch1 = validate_batch1_results()

    tests = [

        (
            "T6",
            "Conditionally accepted configuration",
            test_conditional_configuration
        ),

        (
            "T7",
            "Incomplete configuration handling",
            test_incomplete_configuration
        ),

        (
            "T8",
            "Artifact failure detection",
            test_artifact_failure_detection
        ),

        (
            "T9",
            "Stale handover and report integrity",
            test_stale_handover_detection
        ),

        (
            "T10",
            "Deployment and bitstream restrictions",
            test_deployment_restrictions
        )
    ]

    results = []

    print("\n" + "=" * 65)

    print("STAGE 3.1.6 - HANDOVER VALIDATION")

    print("BATCH 2 - TESTS T6 TO T10")

    print("=" * 65)

    print("\nBatch 1 results: VERIFIED (5/5)")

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

            print(
                "Validation cases:",
                details.get("total_cases", 1)
            )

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

    combined_passed = batch1["passed"] + passed

    combined_failed = batch1["failed"] + failed

    combined_total = (
        batch1["total_tests"] + len(results)
    )

    overall_status = (
        "PASSED"
        if combined_failed == 0
        else "FAILED"
    )

    report = {

        "stage": "3.1.6",

        "validation_type": (
            "ADVANCED_HANDOVER_VALIDATION"
        ),

        "batch": 2,

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_tests": len(results),

        "passed": passed,

        "failed": failed,

        "overall_status": (
            "PASSED" if failed == 0 else "FAILED"
        ),

        "results": results,

        "batch1_report": str(BATCH1_REPORT),

        "combined_validation": {

            "total_tests": combined_total,

            "passed": combined_passed,

            "failed": combined_failed,

            "overall_status": overall_status
        },

        "stage3_1_status": (
            "COMPLETED"
            if overall_status == "PASSED"
            else "VALIDATION_FAILED"
        )
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    hm.write_json_atomic(
        report,
        VALIDATION_REPORT
    )

    print("\n" + "=" * 65)

    print("BATCH 2 VALIDATION SUMMARY")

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

    print("\n" + "=" * 65)

    print("COMBINED STAGE 3.1 VALIDATION")

    print("=" * 65)

    print(f"Batch 1: {batch1['passed']}/5")

    print(f"Batch 2: {passed}/5")

    print(f"Total tests: {combined_total}")

    print(f"Total passed: {combined_passed}")

    print(f"Total failed: {combined_failed}")

    print(f"Overall status: {overall_status}")

    print(
        "Stage 3.1 status:",
        report["stage3_1_status"]
    )

    print(
        "\nValidation report:",
        VALIDATION_REPORT
    )

    print("=" * 65)

    return 0 if combined_failed == 0 else 1


if __name__ == "__main__":

    raise SystemExit(run_validation())
