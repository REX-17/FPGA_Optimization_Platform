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

from finalization import deployment_assessor as da

OUTPUT_DIR = PROJECT_ROOT / "outputs"

VALIDATION_REPORT = (
    OUTPUT_DIR / "deployment_validation_report.json"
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

    except (ValueError, FileNotFoundError):
        return

    raise AssertionError(
        f"Expected failure was not detected: {label}"
    )


def require_status(result, expected, label):

    require_match(
        result["status"],
        expected,
        f"{label}: {result.get('reason')}"
    )


# ==================================================
# SYNTHETIC VALIDATION FIXTURE
# ==================================================

def create_fixture():

    return {

        "target": {
            "family": "ECP5",
            "device": "LFE5U-45F"
        },

        "classification": {
            "final_acceptance_status": "ACCEPTED",
            "accepted_configuration_available": True
        },

        "accepted_configuration": {

            "target": {
                "family": "ECP5",
                "device": "LFE5U-45F"
            },

            "design": {
                "top_module": "counter"
            },

            "advanced": {
                "package": None,
                "speed_grade": None
            },

            "constraints": {
                "analysis_only": False,
                "file": None
            }
        },

        "configuration_validation": {
            "configuration_validation_status": "PASSED"
        },

        "final_implementation_metrics": {

            "status": {
                "pipeline_status": "SUCCESS",
                "timing_status": "PASS",
                "resource_status": "PASS",
                "requirement_status": "PASS",
                "physical_capacity_status": "PASS"
            },

            "performance": {
                "target_frequency_mhz": 50.0,
                "achieved_fmax_mhz": 100.0
            }
        },

        "final_artifact_validation": {

            "artifact_validation_status": "PASSED",

            "total_artifacts": len(
                da.REQUIRED_ARTIFACTS
            ),

            "validated_artifacts": len(
                da.REQUIRED_ARTIFACTS
            ),

            "artifacts": {

                name: {
                    "integrity_status": "PASSED"
                }

                for name in da.REQUIRED_ARTIFACTS
            }
        },

        "analysis_only": False,

        "functional_equivalence_established": False,

        "full_timing_signoff": False
    }


def create_successful_checks():

    return {

        name: da.create_check(
            name,
            True,
            "Synthetic successful assessment."
        )

        for name in sorted(da.REQUIRED_CHECKS)
    }


# ==================================================
# T1 - HANDOVER RETRIEVAL
# ==================================================

def test_handover_retrieval():

    handover = da.retrieve_handover()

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
        "Stage 2 report validation"
    )

    require(
        handover["deployment_ready"] is False,
        "Unexpected deployment authorization."
    )

    require(
        handover["bitstream_generation_authorized"]
        is False,
        "Unexpected bitstream authorization."
    )

    return {

        "baseline_snapshot_id": (
            handover["baseline_snapshot_id"]
        ),

        "handover_retrieval": "PASSED"
    }


# ==================================================
# T2 - ACCEPTANCE ASSESSMENT
# ==================================================

def test_acceptance():

    statuses = [

        "ACCEPTED",

        "CONDITIONALLY_ACCEPTED",

        "INCOMPLETE",

        "REJECTED",

        "SKIPPED",

        "NOT_PERFORMED"
    ]

    total_cases = 0

    for status in statuses:

        fixture = create_fixture()

        fixture["classification"][
            "final_acceptance_status"
        ] = status

        expected = (
            "PASS"
            if status == "ACCEPTED"
            else "FAIL"
        )

        require_status(
            da.assess_acceptance(fixture),
            expected,
            status
        )

        total_cases += 1

    for configuration in (None, {}, []):

        fixture = create_fixture()

        fixture["accepted_configuration"] = (
            configuration
        )

        require_status(
            da.assess_acceptance(fixture),
            "FAIL",
            "Missing or invalid configuration"
        )

        total_cases += 1

    fixture = create_fixture()

    fixture["configuration_validation"][
        "configuration_validation_status"
    ] = "FAILED"

    require_status(
        da.assess_acceptance(fixture),
        "FAIL",
        "Invalid configuration validation"
    )

    total_cases += 1

    fixture = create_fixture()

    fixture["classification"][
        "accepted_configuration_available"
    ] = False

    require_status(
        da.assess_acceptance(fixture),
        "FAIL",
        "Unavailable accepted configuration"
    )

    total_cases += 1

    return {

        "total_cases": total_cases,

        "acceptance_assessment": "PASSED"
    }


# ==================================================
# T3 - DEVICE COMPATIBILITY
# ==================================================

def test_device_compatibility():

    registry = da.DeviceRegistry()

    validated_devices = []

    for family in registry.get_families():

        for device in registry.get_devices(family):

            fixture = create_fixture()

            target = {
                "family": family,
                "device": device
            }

            fixture["target"] = deepcopy(target)

            fixture["accepted_configuration"][
                "target"
            ] = deepcopy(target)

            result = da.assess_device(fixture)

            require_status(
                result,
                "PASS",
                f"{family}: {device}"
            )

            require_match(
                result["expected_constraint_extension"],
                registry.get_toolchain(family)[
                    "constraint_extension"
                ],
                "Constraint extension"
            )

            require(
                result["board_compatibility_verified"]
                is False,
                "Board compatibility incorrectly verified."
            )

            validated_devices.append(
                f"{family}: {device}"
            )

    require_match(
        len(validated_devices),
        13,
        "Registered device count"
    )

    invalid_cases = [

        ("UNKNOWN", "UNKNOWN"),

        ("ECP5", "INVALID_DEVICE"),

        ("iCE40", "INVALID_DEVICE"),

        ("ECP5", None),

        ("iCE40", ""),

        ("ECP5", "HX8K"),

        ("iCE40", "LFE5U-45F")
    ]

    for family, device in invalid_cases:

        fixture = create_fixture()

        target = {
            "family": family,
            "device": device
        }

        fixture["target"] = deepcopy(target)

        fixture["accepted_configuration"][
            "target"
        ] = deepcopy(target)

        require_status(
            da.assess_device(fixture),
            "FAIL",
            f"Invalid target: {family}, {device}"
        )

    fixture = create_fixture()

    fixture["accepted_configuration"][
        "target"
    ]["device"] = "LFE5U-85F"

    require_status(
        da.assess_device(fixture),
        "FAIL",
        "Configuration target mismatch"
    )

    fixture = create_fixture()

    fixture["accepted_configuration"][
        "advanced"
    ] = {

        "package": "CABGA381",

        "speed_grade": "6"
    }

    result = da.assess_device(fixture)

    require_match(
        result["package"],
        "CABGA381",
        "Package retrieval"
    )

    require_match(
        result["speed_grade"],
        "6",
        "Speed grade retrieval"
    )

    require(
        result["package_compatibility_verified"]
        is False,
        "Package compatibility incorrectly verified."
    )

    return {

        "registered_devices_validated": len(
            validated_devices
        ),

        "validated_devices": validated_devices,

        "invalid_targets_tested": len(invalid_cases),

        "target_mismatch_detection": "PASSED",

        "package_and_speed_grade_retrieval": "PASSED"
    }


# ==================================================
# T4 - BASIC PHYSICAL CONSTRAINTS
# ==================================================

def test_physical_constraints():

    fixture = create_fixture()

    fixture["analysis_only"] = True

    require_status(
        da.assess_physical_constraints(fixture),
        "FAIL",
        "Analysis-only configuration"
    )

    fixture = create_fixture()

    fixture["accepted_configuration"][
        "constraints"
    ]["analysis_only"] = True

    require_status(
        da.assess_physical_constraints(fixture),
        "FAIL",
        "Analysis-only constraint configuration"
    )

    fixture = create_fixture()

    require_status(
        da.assess_physical_constraints(fixture),
        "FAIL",
        "Missing constraint file"
    )

    fixture = create_fixture()

    fixture["accepted_configuration"] = None

    require_status(
        da.assess_physical_constraints(fixture),
        "FAIL",
        "Missing accepted configuration"
    )

    return {

        "total_cases": 4,

        "analysis_only_restriction": "PASSED",

        "missing_constraint_detection": "PASSED"
    }


# ==================================================
# T5 - FUNCTIONAL VERIFICATION
# ==================================================

def test_functional_verification():

    fixture = create_fixture()

    result = da.assess_functional_verification(
        fixture
    )

    require_status(
        result,
        "PASS",
        "Accepted testbench verification"
    )

    require(
        result["formal_equivalence_established"]
        is False,
        "Formal equivalence incorrectly established."
    )

    require_match(
        result["verification_scope"],
        "TESTBENCH_BASED_FUNCTIONAL_VERIFICATION",
        "Verification scope"
    )

    fixture[
        "functional_equivalence_established"
    ] = True

    require_status(
        da.assess_functional_verification(fixture),
        "PASS",
        "Accepted functional verification"
    )

    invalid_statuses = [

        "CONDITIONALLY_ACCEPTED",

        "INCOMPLETE",

        "REJECTED",

        "SKIPPED",

        "NOT_PERFORMED"
    ]

    for status in invalid_statuses:

        fixture = create_fixture()

        fixture["classification"][
            "final_acceptance_status"
        ] = status

        require_status(
            da.assess_functional_verification(fixture),
            "FAIL",
            status
        )

    fixture = create_fixture()

    fixture["configuration_validation"][
        "configuration_validation_status"
    ] = "FAILED"

    require_status(
        da.assess_functional_verification(fixture),
        "FAIL",
        "Failed configuration validation"
    )

    fixture = create_fixture()

    fixture["classification"][
        "accepted_configuration_available"
    ] = False

    require_status(
        da.assess_functional_verification(fixture),
        "FAIL",
        "Unavailable accepted configuration"
    )

    return {

        "total_cases": 9,

        "testbench_verification": "PASSED",

        "formal_equivalence_distinction": "PASSED",

        "nonaccepted_status_restrictions": "PASSED"
    }


# ==================================================
# T6 - TIMING ASSESSMENT
# ==================================================

def test_timing():

    cases = [

        (50.0, 100.0, "PASS", "PASS"),

        (50.0, 50.0, "PASS", "PASS"),

        (50.0, 25.0, "PASS", "FAIL"),

        (50.0, 100.0, "FAIL", "FAIL"),

        (50.0, None, "PASS", "FAIL"),

        (0, 100.0, "PASS", "FAIL"),

        (50.0, float("inf"), "PASS", "FAIL"),

        (50.0, float("nan"), "PASS", "FAIL"),

        (50.0, True, "PASS", "FAIL"),

        (50.0, None, "NOT_APPLICABLE", "FAIL"),

        (-50.0, 100.0, "PASS", "FAIL"),

        (50.0, -100.0, "PASS", "FAIL"),

        ("50", 100.0, "PASS", "FAIL"),

        (50.0, "100", "PASS", "FAIL"),

        (None, 100.0, "PASS", "FAIL"),

        (50.0, 100.0, "INCOMPLETE", "FAIL")
    ]

    for target, achieved, status, expected in cases:

        fixture = create_fixture()

        metrics = fixture[
            "final_implementation_metrics"
        ]

        metrics["performance"] = {

            "target_frequency_mhz": target,

            "achieved_fmax_mhz": achieved
        }

        metrics["status"]["timing_status"] = status

        result = da.assess_timing(fixture)

        require_status(
            result,
            expected,
            f"Timing case: {target}, {achieved}, "
            f"{status}"
        )

        require(
            result["full_timing_signoff"] is False,
            "Full timing signoff incorrectly established."
        )

        # Ensure invalid numeric values cannot
        # produce nonstandard JSON reports.

        json.dumps(result, allow_nan=False)

    return {

        "total_cases": len(cases),

        "timing_assessment": "PASSED",

        "invalid_numeric_values_restricted": True,

        "full_timing_signoff_distinction": "PASSED"
    }


# ==================================================
# T7 - RESOURCE ASSESSMENT
# ==================================================

def test_resources():

    fixture = create_fixture()

    require_status(
        da.assess_resources(fixture),
        "PASS",
        "Valid resource requirements"
    )

    cases = [

        ("resource_status", "FAIL"),

        ("resource_status", "INCOMPLETE"),

        ("requirement_status", "FAIL"),

        ("requirement_status", "INCOMPLETE"),

        ("physical_capacity_status", "FAIL"),

        ("physical_capacity_status", None),

        ("resource_status", None),

        ("requirement_status", None)
    ]

    for field, value in cases:

        fixture = create_fixture()

        fixture["final_implementation_metrics"][
            "status"
        ][field] = value

        require_status(
            da.assess_resources(fixture),
            "FAIL",
            f"{field}: {value}"
        )

    return {

        "total_cases": len(cases) + 1,

        "resource_assessment": "PASSED"
    }


# ==================================================
# T8 - IMPLEMENTATION ARTIFACTS
# ==================================================

def test_implementation_artifacts():

    fixture = create_fixture()

    require_status(
        da.assess_implementation_artifacts(fixture),
        "PASS",
        "Validated implementation artifacts"
    )

    fixture = create_fixture()

    fixture["final_artifact_validation"][
        "validated_artifacts"
    ] -= 1

    require_status(
        da.assess_implementation_artifacts(fixture),
        "FAIL",
        "Incomplete artifact validation"
    )

    fixture = create_fixture()

    fixture["final_artifact_validation"][
        "artifact_validation_status"
    ] = "FAILED"

    require_status(
        da.assess_implementation_artifacts(fixture),
        "FAIL",
        "Failed artifact integrity"
    )

    fixture = create_fixture()

    del fixture["final_artifact_validation"][
        "artifacts"
    ]["routed_configuration"]

    require_status(
        da.assess_implementation_artifacts(fixture),
        "FAIL",
        "Missing routed configuration"
    )

    fixture = create_fixture()

    fixture["final_implementation_metrics"][
        "status"
    ]["pipeline_status"] = "FAILED"

    require_status(
        da.assess_implementation_artifacts(fixture),
        "FAIL",
        "Failed implementation pipeline"
    )

    fixture = create_fixture()

    fixture["final_artifact_validation"][
        "total_artifacts"
    ] += 1

    require_status(
        da.assess_implementation_artifacts(fixture),
        "FAIL",
        "Incorrect artifact count"
    )

    return {

        "total_cases": 6,

        "artifact_assessment": "PASSED"
    }


# ==================================================
# T9 - ELIGIBILITY AND RESTRICTIONS
# ==================================================

def test_eligibility():

    fixture = create_fixture()

    checks = create_successful_checks()

    result = da.determine_eligibility(
        fixture,
        checks
    )

    require(
        result["bitstream_generation_eligible"]
        is True,
        "Successful decision branch failed."
    )

    require(
        result["bitstream_generation_authorized"]
        is True,
        "Experimental generation was not authorized."
    )

    require_match(
        result["bitstream_generation_scope"],
        "EXPERIMENTAL_ONLY",
        "Bitstream generation scope"
    )

    require(
        result["deployment_ready"] is False,
        "Physical deployment was authorized."
    )

    require(
        result["automatic_deployment_allowed"]
        is False,
        "Automatic deployment was authorized."
    )

    require(
        result["board_compatibility_verified"]
        is False,
        "Board compatibility incorrectly verified."
    )

    for name in checks:

        modified = deepcopy(checks)

        modified[name]["status"] = "FAIL"

        modified[name]["reason"] = (
            "Synthetic assessment failure."
        )

        result = da.determine_eligibility(
            fixture,
            modified
        )

        require(
            result["bitstream_generation_authorized"]
            is False,
            f"Failed check did not block: {name}"
        )

    fixture["analysis_only"] = True

    result = da.determine_eligibility(
        fixture,
        checks
    )

    require(
        result["bitstream_generation_authorized"]
        is False,
        "Analysis-only configuration was authorized."
    )

    fixture["classification"][
        "accepted_configuration_available"
    ] = False

    result = da.determine_eligibility(
        fixture,
        checks
    )

    require_match(
        result["deployment_readiness_status"],
        "REPORTING_ONLY",
        "Reporting-only decision"
    )

    # Validate toolchain discovery for both families.

    for family, device in [

        ("ECP5", "LFE5U-45F"),

        ("iCE40", "HX8K")
    ]:

        fixture = create_fixture()

        fixture["target"] = {
            "family": family,
            "device": device
        }

        with patch(
            "shutil.which",
            return_value=None
        ):

            require_status(
                da.assess_toolchain(fixture),
                "FAIL",
                f"Unavailable {family} toolchain"
            )

        with patch(
            "shutil.which",
            return_value="synthetic_executable"
        ):

            result = da.assess_toolchain(fixture)

            require_status(
                result,
                "PASS",
                f"Available {family} toolchain"
            )

            require_match(
                result["toolchain_validation_scope"],
                "EXECUTABLE_DISCOVERY",
                "Toolchain validation scope"
            )

            require_match(
                len(result["tools"]),
                3,
                "Required executable count"
            )

    return {

        "eligibility_decision": "PASSED",

        "individual_failed_checks_tested": len(checks),

        "toolchain_families_tested": 2,

        "automatic_deployment_restricted": True,

        "physical_deployment_restricted": True
    }


# ==================================================
# T10 - REPORT INTEGRITY AND RETRIEVAL
# ==================================================

def test_report_integrity():

    report = da.generate_deployment_report()

    require_match(
        report["assessment_status"],
        "COMPLETED",
        "Assessment completion"
    )

    require_match(
        report["total_checks"],
        8,
        "Assessment check count"
    )

    require_match(
        report["passed_checks"]
        + report["failed_checks"],
        report["total_checks"],
        "Assessment count consistency"
    )

    require(
        report["deployment_ready"] is False,
        "Unexpected deployment readiness."
    )

    require(
        report["automatic_deployment_allowed"]
        is False,
        "Unexpected automatic deployment authorization."
    )

    if report["analysis_only"]:

        require(
            report["bitstream_generation_authorized"]
            is False,
            "Analysis-only bitstream authorization."
        )

    with tempfile.TemporaryDirectory(
        prefix="deployment_report_test_"
    ) as directory:

        root = Path(directory)

        pointer = root / "latest_deployment.json"

        with patch.object(
            da,
            "DEPLOYMENT_DIR",
            root / "deployment"
        ), patch.object(
            da,
            "LATEST_DEPLOYMENT_REPORT",
            pointer
        ):

            report_path = Path(
                da.save_deployment_report(report)
            )

            require(
                report_path.is_file(),
                "Deployment report missing."
            )

            require(
                pointer.is_file(),
                "Deployment pointer missing."
            )

            require_match(
                da.load_latest_deployment_report(),
                report,
                "Saved deployment report"
            )

            # --------------------------------------
            # Test unauthorized report modification
            # --------------------------------------

            modified = deepcopy(report)

            modified["deployment_ready"] = True

            da.write_json_atomic(
                modified,
                report_path
            )

            expect_failure(
                da.load_latest_deployment_report,
                "Modified deployment report"
            )

            da.save_deployment_report(report)

            # --------------------------------------
            # Test unauthorized pointer modification
            # --------------------------------------

            modified_pointer = da.load_json(pointer)

            modified_pointer[
                "deployment_readiness_status"
            ] = "INVALID_STATUS"

            da.write_json_atomic(
                modified_pointer,
                pointer
            )

            expect_failure(
                da.load_latest_deployment_report,
                "Modified deployment pointer"
            )

            da.save_deployment_report(report)

            # --------------------------------------
            # Test stale handover detection
            # --------------------------------------

            handover = da.retrieve_handover()

            modified_handover = deepcopy(handover)

            modified_handover["generated_at"] = (
                "2099-01-01T00:00:00+00:00"
            )

            with patch.object(
                da,
                "retrieve_handover",
                return_value=modified_handover
            ):

                expect_failure(
                    da.load_latest_deployment_report,
                    "Stale deployment report"
                )

            # --------------------------------------
            # Test semantic report consistency
            # --------------------------------------

            modified = deepcopy(report)

            modified["assessment_checks"][
                "acceptance"
            ]["reason"] = "Invalid modified reason."

            da.save_deployment_report(modified)

            expect_failure(
                da.load_latest_deployment_report,
                "Regenerated assessment mismatch"
            )

            da.save_deployment_report(report)

            # --------------------------------------
            # Test prohibited deployment status
            # --------------------------------------

            modified = deepcopy(report)

            modified["deployment_ready"] = True

            expect_failure(
                lambda: da.save_deployment_report(
                    modified
                ),
                "Unauthorized deployment report"
            )

            modified = deepcopy(report)

            modified[
                "automatic_deployment_allowed"
            ] = True

            expect_failure(
                lambda: da.save_deployment_report(
                    modified
                ),
                "Unauthorized automatic deployment"
            )

            require_match(
                da.load_latest_deployment_report(),
                report,
                "Restored deployment report"
            )

    return {

        "report_generation": "PASSED",

        "report_retrieval": "PASSED",

        "integrity_detection": "PASSED",

        "pointer_validation": "PASSED",

        "stale_report_detection": "PASSED",

        "semantic_consistency": "PASSED",

        "deployment_restrictions": "PASSED",

        "production_reports_modified": False
    }


# ==================================================
# T11 - EXTENDED PHYSICAL CONSTRAINT VALIDATION
# ==================================================

def test_extended_physical_constraints():

    total_cases = 0

    family_results = []

    for family, device, extension in [

        ("ECP5", "LFE5U-45F", ".lpf"),

        ("iCE40", "HX8K", ".pcf")
    ]:

        family_cases = 0

        with tempfile.TemporaryDirectory(
            prefix="physical_validation_"
        ) as directory:

            root = Path(directory)

            snapshot_id = "20261212_120000_000001"

            artifact_dir = (
                root
                / "baseline"
                / snapshot_id
                / "artifacts"
            )

            artifact_dir.mkdir(parents=True)

            constraint = (
                artifact_dir / f"design{extension}"
            )

            mapped = (
                artifact_dir / "mapped_netlist.json"
            )

            netlist = {

                "modules": {

                    "counter": {

                        "ports": {

                            "clk": {
                                "direction": "input",
                                "bits": [2]
                            },

                            "q": {
                                "direction": "output",
                                "bits": [3, 4]
                            }
                        }
                    }
                }
            }

            da.write_json_atomic(
                netlist,
                mapped
            )

            fixture = create_fixture()

            fixture["target"] = {

                "family": family,

                "device": device
            }

            fixture["baseline_snapshot_id"] = (
                snapshot_id
            )

            fixture["source_stage2_generated_at"] = (
                "2026-12-12T12:00:00+00:00"
            )

            configuration = fixture[
                "accepted_configuration"
            ]

            configuration["target"] = deepcopy(
                fixture["target"]
            )

            configuration["design"] = {
                "top_module": "counter"
            }

            configuration["constraints"] = {

                "analysis_only": False,

                "file": str(constraint)
            }

            fixture["final_artifact_validation"][
                "artifacts"
            ]["mapped_netlist"] = {

                **da.create_file_record(mapped),

                "integrity_status": "PASSED"
            }

            def write_constraints(assignments):

                lines = []

                for port, pin in assignments:

                    if family == "ECP5":

                        lines.append(
                            f'LOCATE COMP "{port}" '
                            f'SITE "{pin}";'
                        )

                    else:

                        lines.append(
                            f"set_io {port} {pin}"
                        )

                constraint.write_text(
                    "\n".join(lines),
                    encoding="utf-8"
                )

            def create_stage2_fixture():

                return {

                    "baseline_snapshot_id": (
                        snapshot_id
                    ),

                    "generated_at": fixture[
                        "source_stage2_generated_at"
                    ],

                    "baseline_summary": {

                        "preserved_constraint_file": (
                            da.create_file_record(
                                constraint
                            )
                        )
                    }
                }

            def assess_with_stage2(
                stage2,
                expected,
                label
            ):

                with patch.object(
                    da,
                    "load_latest_stage2_report",
                    return_value=stage2
                ):

                    result = (
                        da.assess_physical_constraints(
                            fixture
                        )
                    )

                    require_status(
                        result,
                        expected,
                        f"{family}: {label}"
                    )

                    require(
                        result[
                            "board_compatibility_verified"
                        ] is False,
                        "Board compatibility incorrectly "
                        "verified."
                    )

                    return result

            valid_assignments = [

                ("clk", "A1"),

                ("q[0]", "A2"),

                ("q[1]", "A3")
            ]

            cases = [

                (
                    "Complete pin coverage",
                    valid_assignments,
                    "PASS"
                ),

                (
                    "Missing port",
                    valid_assignments[:-1],
                    "FAIL"
                ),

                (
                    "Duplicate physical pin",
                    [
                        ("clk", "A1"),
                        ("q[0]", "A1"),
                        ("q[1]", "A3")
                    ],
                    "FAIL"
                ),

                (
                    "Unknown port",
                    valid_assignments
                    + [("unknown", "A4")],
                    "FAIL"
                ),

                (
                    "Duplicate logical port",
                    valid_assignments
                    + [("clk", "A4")],
                    "FAIL"
                )
            ]

            with patch.object(
                da,
                "OUTPUT_DIR",
                root
            ):

                # ----------------------------------
                # Pin coverage validation
                # ----------------------------------

                for label, assignments, expected in cases:

                    write_constraints(assignments)

                    stage2 = create_stage2_fixture()

                    result = assess_with_stage2(
                        stage2,
                        expected,
                        label
                    )

                    if expected == "PASS":

                        require(
                            result[
                                "constraint_integrity_verified"
                            ] is True,
                            "Constraint integrity not verified."
                        )

                        require(
                            result[
                                "physical_constraint_coverage_verified"
                            ] is True,
                            "Pin coverage not verified."
                        )

                        require_match(
                            result["required_ports"],
                            ["clk", "q[0]", "q[1]"],
                            "Required top-level ports"
                        )

                    family_cases += 1

                # ----------------------------------
                # Constraint file modification
                # ----------------------------------

                write_constraints(valid_assignments)

                stage2 = create_stage2_fixture()

                with constraint.open(
                    "a",
                    encoding="utf-8"
                ) as file:

                    file.write("\n# Modified file")

                assess_with_stage2(
                    stage2,
                    "FAIL",
                    "Modified constraint file"
                )

                family_cases += 1

                # ----------------------------------
                # Incorrect constraint extension
                # ----------------------------------

                write_constraints(valid_assignments)

                stage2 = create_stage2_fixture()

                wrong_extension = (
                    artifact_dir / "design.txt"
                )

                wrong_extension.write_text(
                    constraint.read_text(
                        encoding="utf-8"
                    ),
                    encoding="utf-8"
                )

                configuration["constraints"][
                    "file"
                ] = str(wrong_extension)

                assess_with_stage2(
                    stage2,
                    "FAIL",
                    "Incorrect constraint extension"
                )

                family_cases += 1

                configuration["constraints"][
                    "file"
                ] = str(constraint)

                # ----------------------------------
                # Empty constraint file
                # ----------------------------------

                constraint.write_text(
                    "",
                    encoding="utf-8"
                )

                assess_with_stage2(
                    stage2,
                    "FAIL",
                    "Empty constraint file"
                )

                family_cases += 1

                # ----------------------------------
                # Deleted constraint file
                # ----------------------------------

                constraint.unlink()

                assess_with_stage2(
                    stage2,
                    "FAIL",
                    "Deleted constraint file"
                )

                family_cases += 1

                # ----------------------------------
                # Constraint outside snapshot
                # ----------------------------------

                write_constraints(valid_assignments)

                stage2 = create_stage2_fixture()

                outside_file = (
                    root / f"outside{extension}"
                )

                outside_file.write_text(
                    constraint.read_text(
                        encoding="utf-8"
                    ),
                    encoding="utf-8"
                )

                configuration["constraints"][
                    "file"
                ] = str(outside_file)

                assess_with_stage2(
                    stage2,
                    "FAIL",
                    "Constraint outside snapshot"
                )

                family_cases += 1

                configuration["constraints"][
                    "file"
                ] = str(constraint)

                # ----------------------------------
                # Stale source report
                # ----------------------------------

                modified_stage2 = deepcopy(stage2)

                modified_stage2["generated_at"] = (
                    "2099-01-01T00:00:00+00:00"
                )

                assess_with_stage2(
                    modified_stage2,
                    "FAIL",
                    "Stale Stage 2 source"
                )

                family_cases += 1

                # ----------------------------------
                # Modified mapped netlist
                # ----------------------------------

                modified_netlist = deepcopy(netlist)

                modified_netlist["modules"][
                    "counter"
                ]["ports"]["extra"] = {

                    "direction": "input",

                    "bits": [5]
                }

                da.write_json_atomic(
                    modified_netlist,
                    mapped
                )

                assess_with_stage2(
                    stage2,
                    "FAIL",
                    "Modified mapped netlist"
                )

                family_cases += 1

                # ----------------------------------
                # Restore original mapped netlist
                # ----------------------------------

                da.write_json_atomic(
                    netlist,
                    mapped
                )

                fixture["final_artifact_validation"][
                    "artifacts"
                ]["mapped_netlist"] = {

                    **da.create_file_record(mapped),

                    "integrity_status": "PASSED"
                }

                assess_with_stage2(
                    stage2,
                    "PASS",
                    "Restored valid artifacts"
                )

                family_cases += 1

                # ----------------------------------
                # Unsupported pin declaration
                # ----------------------------------

                if family == "ECP5":

                    constraint.write_text(
                        'LOCATE COMP "clk" INVALID "A1";',
                        encoding="utf-8"
                    )

                else:

                    constraint.write_text(
                        "set_io -unsupported clk A1",
                        encoding="utf-8"
                    )

                stage2 = create_stage2_fixture()

                assess_with_stage2(
                    stage2,
                    "FAIL",
                    "Unsupported pin declaration"
                )

                family_cases += 1

        total_cases += family_cases

        family_results.append({

            "family": family,

            "device": device,

            "cases": family_cases,

            "status": "PASSED"
        })

    return {

        "families_tested": 2,

        "total_cases": total_cases,

        "family_results": family_results,

        "constraint_coverage_validation": "PASSED",

        "constraint_integrity_validation": "PASSED",

        "mapped_netlist_integrity": "PASSED",

        "validation_scope": "SYNTHETIC_FIXTURES",

        "physical_board_validation_performed": False
    }


# ==================================================
# T12 - EXTENDED ELIGIBILITY RESTRICTIONS
# ==================================================

def test_extended_eligibility():

    fixture = create_fixture()

    checks = create_successful_checks()

    result = da.determine_eligibility(
        fixture,
        checks
    )

    require(
        result["bitstream_generation_authorized"]
        is True,
        "Positive eligibility branch failed."
    )

    require_match(
        result["bitstream_generation_scope"],
        "EXPERIMENTAL_ONLY",
        "Bitstream generation scope"
    )

    require_match(
        result["bitstream_generation_status"],
        "NOT_PERFORMED",
        "Bitstream generation status"
    )

    require(
        not result["bitstream_generation_blockers"],
        "Unexpected bitstream generation blockers."
    )

    physical_sources = {

        blocker["source"]

        for blocker in result["deployment_blockers"]
    }

    required_physical_blockers = {

        "formal_equivalence",

        "timing_signoff",

        "board_compatibility",

        "bitstream_generation",

        "hardware_validation"
    }

    require(
        required_physical_blockers.issubset(
            physical_sources
        ),
        "Required physical deployment blockers missing."
    )

    # ----------------------------------------------
    # Missing mandatory assessment checks
    # ----------------------------------------------

    for name in checks:

        modified = deepcopy(checks)

        del modified[name]

        result = da.determine_eligibility(
            fixture,
            modified
        )

        require(
            result["bitstream_generation_authorized"]
            is False,
            f"Missing check accepted: {name}"
        )

    # ----------------------------------------------
    # Unexpected assessment checks
    # ----------------------------------------------

    modified = deepcopy(checks)

    modified["unexpected_check"] = da.create_check(
        "unexpected_check",
        True,
        "Unexpected synthetic assessment."
    )

    result = da.determine_eligibility(
        fixture,
        modified
    )

    require(
        result["bitstream_generation_authorized"]
        is False,
        "Unexpected assessment check accepted."
    )

    # ----------------------------------------------
    # Invalid acceptance states
    # ----------------------------------------------

    invalid_statuses = [

        "CONDITIONALLY_ACCEPTED",

        "INCOMPLETE",

        "REJECTED",

        "SKIPPED",

        "NOT_PERFORMED"
    ]

    for status in invalid_statuses:

        fixture = create_fixture()

        fixture["classification"][
            "final_acceptance_status"
        ] = status

        result = da.determine_eligibility(
            fixture,
            checks
        )

        require(
            result["bitstream_generation_authorized"]
            is False,
            f"Invalid acceptance authorized: {status}"
        )

        require_match(
            result["bitstream_generation_scope"],
            "NONE",
            "Restricted bitstream scope"
        )

    # ----------------------------------------------
    # Missing accepted configuration
    # ----------------------------------------------

    for configuration in (None, {}, []):

        fixture = create_fixture()

        fixture["accepted_configuration"] = (
            configuration
        )

        result = da.determine_eligibility(
            fixture,
            checks
        )

        require(
            result["bitstream_generation_authorized"]
            is False,
            "Missing configuration was authorized."
        )

    # ----------------------------------------------
    # Failed configuration validation
    # ----------------------------------------------

    fixture = create_fixture()

    fixture["configuration_validation"][
        "configuration_validation_status"
    ] = "FAILED"

    result = da.determine_eligibility(
        fixture,
        checks
    )

    require(
        result["bitstream_generation_authorized"]
        is False,
        "Invalid configuration was authorized."
    )

    # ----------------------------------------------
    # Missing availability confirmation
    # ----------------------------------------------

    fixture = create_fixture()

    fixture["classification"][
        "accepted_configuration_available"
    ] = False

    result = da.determine_eligibility(
        fixture,
        checks
    )

    require(
        result["bitstream_generation_authorized"]
        is False,
        "Unavailable configuration was authorized."
    )

    require_match(
        result["deployment_readiness_status"],
        "REPORTING_ONLY",
        "Unavailable configuration readiness"
    )

    # ----------------------------------------------
    # Physical deployment must remain restricted
    # ----------------------------------------------

    fixture = create_fixture()

    fixture["full_timing_signoff"] = True

    fixture[
        "functional_equivalence_established"
    ] = True

    result = da.determine_eligibility(
        fixture,
        checks
    )

    require(
        result["deployment_ready"] is False,
        "Physical deployment incorrectly authorized."
    )

    require(
        result["automatic_deployment_allowed"]
        is False,
        "Automatic deployment incorrectly authorized."
    )

    return {

        "positive_decision_branch": "PASSED",

        "missing_check_cases": len(checks),

        "unexpected_check_detection": "PASSED",

        "invalid_acceptance_cases": len(
            invalid_statuses
        ),

        "configuration_restrictions": "PASSED",

        "deployment_restrictions": "PASSED",

        "validation_scope": "SYNTHETIC_DECISION_TEST"
    }


# ==================================================
# T13 - COMPLETE ARTIFACT REQUIREMENTS
# ==================================================

def test_extended_artifact_requirements():

    fixture = create_fixture()

    require_status(
        da.assess_implementation_artifacts(fixture),
        "PASS",
        "Complete artifact collection"
    )

    for name in da.REQUIRED_ARTIFACTS:

        fixture = create_fixture()

        validation = fixture[
            "final_artifact_validation"
        ]

        del validation["artifacts"][name]

        # Adjust counts so that the test independently
        # checks the mandatory artifact name.

        validation["total_artifacts"] -= 1

        validation["validated_artifacts"] -= 1

        result = da.assess_implementation_artifacts(
            fixture
        )

        require_status(
            result,
            "FAIL",
            f"Missing artifact: {name}"
        )

        require(
            name in result["missing_artifacts"],
            f"Missing artifact not identified: {name}"
        )

    for name in da.REQUIRED_ARTIFACTS:

        fixture = create_fixture()

        fixture["final_artifact_validation"][
            "artifacts"
        ][name]["integrity_status"] = "FAILED"

        result = da.assess_implementation_artifacts(
            fixture
        )

        require_status(
            result,
            "FAIL",
            f"Failed artifact integrity: {name}"
        )

        require(
            name in result["failed_artifacts"],
            f"Failed artifact not identified: {name}"
        )

    for name in da.REQUIRED_ARTIFACTS:

        fixture = create_fixture()

        del fixture["final_artifact_validation"][
            "artifacts"
        ][name]["integrity_status"]

        require_status(
            da.assess_implementation_artifacts(fixture),
            "FAIL",
            f"Missing integrity status: {name}"
        )

    return {

        "required_artifacts": len(
            da.REQUIRED_ARTIFACTS
        ),

        "missing_artifact_cases": len(
            da.REQUIRED_ARTIFACTS
        ),

        "failed_integrity_cases": len(
            da.REQUIRED_ARTIFACTS
        ),

        "missing_integrity_status_cases": len(
            da.REQUIRED_ARTIFACTS
        ),

        "complete_artifact_validation": "PASSED"
    }


# ==================================================
# T14 - GENUINE STAGE 2 HANDOVER COMPATIBILITY
# ==================================================

def test_genuine_handover_compatibility():

    stage2 = da.load_latest_stage2_report()

    handover = da.retrieve_handover()

    report = da.generate_deployment_report()

    require_match(
        stage2["baseline_snapshot_id"],
        handover["baseline_snapshot_id"],
        "Stage 2 and Stage 3 snapshot identity"
    )

    require_match(
        stage2["generated_at"],
        handover["source_stage2_generated_at"],
        "Stage 2 source timestamp"
    )

    require_match(
        stage2["exploration_run_id"],
        handover["exploration_run_id"],
        "Exploration run identity"
    )

    require_match(
        report["target"],
        stage2["target"],
        "FPGA target consistency"
    )

    require_match(
        report["design"],
        handover["design"],
        "Design consistency"
    )

    require_match(
        report["final_acceptance_status"],
        stage2["final_acceptance_status"],
        "Acceptance consistency"
    )

    require_match(
        report["analysis_only"],
        stage2["analysis_only"],
        "Implementation mode consistency"
    )

    require_match(
        report["source_handover"],
        handover,
        "Source handover consistency"
    )

    require_match(
        report["source_handover_generated_at"],
        handover["generated_at"],
        "Source handover timestamp"
    )

    require_match(
        set(report["assessment_checks"]),
        da.REQUIRED_CHECKS,
        "Mandatory assessment coverage"
    )

    require_match(
        report["assessment_status"],
        "COMPLETED",
        "Assessment completion"
    )

    require(
        report["deployment_ready"] is False,
        "Physical deployment incorrectly authorized."
    )

    require(
        report["automatic_deployment_allowed"]
        is False,
        "Automatic deployment incorrectly authorized."
    )

    require(
        report["physical_hardware_validation_performed"]
        is False,
        "Hardware validation incorrectly established."
    )

    if stage2["analysis_only"]:

        require(
            report["bitstream_generation_authorized"]
            is False,
            "Analysis-only bitstream authorized."
        )

        require_match(
            report["bitstream_generation_scope"],
            "NONE",
            "Analysis-only bitstream scope"
        )

    if stage2["final_acceptance_status"] != "ACCEPTED":

        require(
            report["bitstream_generation_authorized"]
            is False,
            "Nonaccepted configuration authorized."
        )

    if not handover["classification"][
        "accepted_configuration_available"
    ]:

        require_match(
            report["deployment_readiness_status"],
            "REPORTING_ONLY",
            "Reporting-only handover classification"
        )

    return {

        "source": "GENUINE_STAGE2_REPORT",

        "baseline_snapshot_id": stage2[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": stage2[
            "exploration_run_id"
        ],

        "target": stage2["target"],

        "analysis_only": stage2["analysis_only"],

        "final_acceptance_status": stage2[
            "final_acceptance_status"
        ],

        "deployment_readiness_status": report[
            "deployment_readiness_status"
        ],

        "bitstream_generation_authorized": report[
            "bitstream_generation_authorized"
        ],

        "integration_status": "PASSED"
    }


# ==================================================
# AUTOMATED VALIDATION RUNNER
# ==================================================

def run_validation():

    tests = [

        (
            "T1",
            "Handover retrieval",
            test_handover_retrieval
        ),

        (
            "T2",
            "Acceptance assessment",
            test_acceptance
        ),

        (
            "T3",
            "Device compatibility - 13 models",
            test_device_compatibility
        ),

        (
            "T4",
            "Basic physical constraints",
            test_physical_constraints
        ),

        (
            "T5",
            "Functional verification",
            test_functional_verification
        ),

        (
            "T6",
            "Timing assessment",
            test_timing
        ),

        (
            "T7",
            "Resource assessment",
            test_resources
        ),

        (
            "T8",
            "Implementation artifacts",
            test_implementation_artifacts
        ),

        (
            "T9",
            "Eligibility and restrictions",
            test_eligibility
        ),

        (
            "T10",
            "Report integrity and retrieval",
            test_report_integrity
        ),

        (
            "T11",
            "Extended physical constraints",
            test_extended_physical_constraints
        ),

        (
            "T12",
            "Extended eligibility restrictions",
            test_extended_eligibility
        ),

        (
            "T13",
            "Complete artifact requirements",
            test_extended_artifact_requirements
        ),

        (
            "T14",
            "Genuine Stage 2 compatibility",
            test_genuine_handover_compatibility
        )
    ]

    results = []

    print("\n" + "=" * 65)

    print("STAGE 3.2.7 - DEPLOYMENT VALIDATION")

    print("=" * 65)

    for test_id, test_name, function in tests:

        print(f"\n[{test_id}] {test_name}")

        try:

            details = function()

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

        "stage": "3.2.7",

        "validation_type": "DEPLOYMENT_VALIDATION",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_tests": len(results),

        "passed": passed,

        "failed": failed,

        "overall_status": (
            "PASSED" if failed == 0 else "FAILED"
        ),

        "validation_scope": (
            "COMPONENT_REGRESSION_AND_CURRENT_HANDOVER"
        ),

        "genuine_constrained_pipeline_validation": (
            "PENDING"
        ),

        "physical_hardware_validation_performed": False,

        "results": results
    }

    da.write_json_atomic(
        report,
        VALIDATION_REPORT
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
        "\nGenuine constrained pipeline validation:",
        report[
            "genuine_constrained_pipeline_validation"
        ]
    )

    print(
        "\nValidation report:",
        VALIDATION_REPORT
    )

    print("=" * 65)

    return 0 if failed == 0 else 1


# ==================================================
# COMMAND-LINE EXECUTION
# ==================================================

if __name__ == "__main__":

    raise SystemExit(run_validation())