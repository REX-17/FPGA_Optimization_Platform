import math

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from implementation.baseline_manager import (
    extract_implementation_metrics
)

from implementation.comparison_engine import (
    compare_implementations
)

from implementation.configuration_recovery import (
    load_json,
    save_json,
    require_match,
    validate_file,
    get_run_directory
)

from implementation.reimplementation_engine import (
    validate_reimplementation_inputs,
    validate_implementation_report
)

from verification.rtl_verifier import (
    load_latest_recovery_report,
    validate_recovery_report
)

from verification.post_implementation_verifier import (
    load_latest_reimplementation_report,
    validate_final_artifacts
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"

BASELINE_DIR = OUTPUT_DIR / "baseline"

# Numerical tolerance for reproducibility checks

RELATIVE_TOLERANCE = 1e-6
ABSOLUTE_TOLERANCE = 1e-6


def compare_numeric_values(expected, actual):

    if expected is None or actual is None:

        return {
            "expected": expected,
            "actual": actual,
            "absolute_difference": None,
            "status": (
                "NOT_APPLICABLE"
                if expected is None and actual is None
                else "MISMATCH"
            )
        }

    if (
        type(expected) not in (int, float)
        or type(actual) not in (int, float)
        or not math.isfinite(expected)
        or not math.isfinite(actual)
    ):

        raise ValueError("Invalid numerical metric.")

    difference = actual - expected

    matches = math.isclose(
        expected,
        actual,
        rel_tol=RELATIVE_TOLERANCE,
        abs_tol=ABSOLUTE_TOLERANCE
    )

    return {
        "expected": expected,
        "actual": actual,
        "absolute_difference": difference,
        "status": (
            "MATCH"
            if matches
            else "MISMATCH"
        )
    }


def validate_handover(
    recovery_report,
    reimplementation_report
):

    recovery_valid = validate_recovery_report(
        recovery_report
    )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id",
        "selected_candidate_id",
        "target",
        "analysis_only",
        "optimisation_objective",
        "configuration_recovery_status"
    ]:

        require_match(
            reimplementation_report[key],
            recovery_report[key],
            key
        )

    require_match(
        reimplementation_report[
            "source_recovery_generated_at"
        ],
        recovery_report["generated_at"],
        "Recovery timestamp"
    )

    require_match(
        get_run_directory(reimplementation_report),
        get_run_directory(recovery_report),
        "Exploration run directory"
    )

    if not recovery_valid:

        return False

    if reimplementation_report[
        "reimplementation_status"
    ] != "COMPLETED":

        return False

    required_statuses = {
        "rtl_verification_status": "PASS",
        "handover_validation_status": "PASSED",
        "input_integrity_status": "PASSED",
        "synthesis_status": "SUCCESS",
        "implementation_status": "SUCCESS",
        "artifact_preservation_status": "PASSED",
        "workspace_restoration_status": "SUCCESS"
    }

    for key, expected in required_statuses.items():

        require_match(
            reimplementation_report[key],
            expected,
            key
        )

    require_match(
        reimplementation_report["effective_parameters"],
        recovery_report["effective_parameters"],
        "Effective RTL parameters"
    )

    require_match(
        reimplementation_report[
            "expected_implementation_metrics"
        ],
        recovery_report[
            "expected_implementation_metrics"
        ],
        "Expected implementation metrics"
    )

    return True


def load_final_metrics(
    recovery_report,
    reimplementation_report
):

    artifacts = validate_final_artifacts(
        reimplementation_report
    )

    require_match(
        len(artifacts),
        10,
        "Final artifact count"
    )

    directory = Path(
        reimplementation_report[
            "reimplementation_directory"
        ]
    ).resolve()

    expected_directory = (
        get_run_directory(recovery_report)
        / "reimplementation"
        / recovery_report["selected_candidate_id"]
        / reimplementation_report["reimplementation_id"]
    ).resolve()

    require_match(
        directory,
        expected_directory,
        "Reimplementation directory"
    )

    report_files = {
        "configuration_report": "final_configuration.json",
        "implementation_report": "final_implementation_report.json",
        "metrics_report": "final_implementation_metrics.json"
    }

    loaded = {}

    for key, filename in report_files.items():

        path = validate_file(
            reimplementation_report[key],
            directory
        )

        require_match(
            Path(path).resolve(),
            directory / filename,
            key
        )

        loaded[key] = load_json(path)

    configuration = loaded["configuration_report"]

    expected_configuration = (
        validate_reimplementation_inputs(
            recovery_report
        )
    )

    require_match(
        configuration,
        expected_configuration,
        "Final implementation configuration"
    )

    implementation = loaded["implementation_report"]

    validate_implementation_report(
        configuration,
        implementation
    )

    # Cross-check preserved analysis reports.

    analysis_fields = {
        "timing_report": "timing_analysis",
        "resource_report": "resource_analysis",
        "primitive_report": "primitive_analysis",
        "resource_constraint_report": (
            "resource_constraint_analysis"
        )
    }

    for artifact_name, analysis_key in (
        analysis_fields.items()
    ):

        path = reimplementation_report[
            "preserved_artifacts"
        ][artifact_name]["path"]

        require_match(
            Path(implementation[artifact_name]).resolve(),
            Path(path).resolve(),
            artifact_name
        )

        require_match(
            load_json(path),
            implementation[analysis_key],
            analysis_key
        )

    actual_metrics = extract_implementation_metrics(
        implementation
    )

    require_match(
        actual_metrics,
        loaded["metrics_report"],
        "Saved final metrics"
    )

    require_match(
        actual_metrics,
        reimplementation_report[
            "implementation_metrics"
        ],
        "Reimplementation metrics"
    )

    return actual_metrics


def load_baseline_metrics(recovery_report):

    snapshot_id = recovery_report[
        "baseline_snapshot_id"
    ]

    directory = Path(
        recovery_report[
            "baseline_snapshot_directory"
        ]
    ).resolve()

    require_match(
        directory,
        (BASELINE_DIR / snapshot_id).resolve(),
        "Baseline snapshot directory"
    )

    metrics_path = validate_file(
        directory / "baseline_metrics.json",
        directory
    )

    implementation_path = validate_file(
        directory / "baseline_implementation_report.json",
        directory
    )

    baseline_report = load_json(metrics_path)

    require_match(
        baseline_report["snapshot_id"],
        snapshot_id,
        "Baseline snapshot ID"
    )

    metrics = baseline_report["metrics"]

    extracted = extract_implementation_metrics(
        load_json(implementation_path)
    )

    require_match(
        metrics,
        extracted,
        "Baseline metric consistency"
    )

    return metrics


def validate_performance(metrics):

    performance = metrics["performance"]

    target = performance["target_frequency_mhz"]

    achieved = performance["achieved_fmax_mhz"]

    if not math.isfinite(target) or target <= 0:

        raise ValueError(
            "Invalid target frequency."
        )

    result = {
        "target_frequency_mhz": target,
        "achieved_fmax_mhz": achieved,
        "minimum_clock_period_ns": (
            performance["minimum_clock_period_ns"]
        ),
        "timing_margin_ns": (
            performance["timing_margin_ns"]
        ),
        "frequency_margin_mhz": (
            performance["frequency_margin_mhz"]
        ),
        "reported_timing_status": (
            metrics["status"]["timing_status"]
        ),
        "clock_validation_results": [],
        "status": "INCOMPLETE"
    }

    if achieved is None:

        return result

    if not math.isfinite(achieved) or achieved <= 0:

        raise ValueError(
            "Invalid achieved frequency."
        )

    target_period = 1000 / target

    minimum_period = 1000 / achieved

    calculated = {
        "target_period_ns": target_period,
        "minimum_clock_period_ns": minimum_period,
        "timing_margin_ns": (
            target_period - minimum_period
        ),
        "frequency_margin_mhz": (
            achieved - target
        )
    }

    for key, value in calculated.items():

        comparison = compare_numeric_values(
            value,
            performance[key]
        )

        require_match(
            comparison["status"],
            "MATCH",
            key
        )

    frequency_passed = achieved >= target

    reported_passed = (
        metrics["status"]["timing_status"]
        == "PASS"
    )

    result["frequency_requirement_met"] = (
        frequency_passed
    )

    result["status"] = (
        "PASS"
        if frequency_passed and reported_passed
        else "FAIL"
    )

    return result


def validate_resources(metrics):

    resources = metrics[
        "physical_resources"
    ]["native_utilization"]

    checks = []

    for name, resource in resources.items():

        used = resource["used"]

        available = resource["available"]

        if (
            type(used) not in (int, float)
            or type(available) not in (int, float)
            or not math.isfinite(used)
            or not math.isfinite(available)
            or used < 0
            or available < 0
        ):

            raise ValueError(
                f"Invalid resource values: {name}"
            )

        checks.append({
            "resource": name,
            "used": used,
            "available": available,
            "status": (
                "PASS"
                if used <= available
                else "FAIL"
            )
        })

    capacity_passed = (
        bool(checks)
        and all(
            item["status"] == "PASS"
            for item in checks
        )
    )

    reported_capacity = metrics[
        "status"
    ]["physical_capacity_status"]

    constraint_status = metrics[
        "status"
    ]["resource_status"]

    if (
        any(
            item["status"] == "FAIL"
            for item in checks
        )
        or constraint_status == "FAIL"
        or reported_capacity == "FAIL"
    ):

        status = "FAIL"

    elif (
        capacity_passed
        and reported_capacity == "PASS"
        and constraint_status == "PASS"
    ):

        status = "PASS"

    else:

        status = "INCOMPLETE"

    return {
        "physical_capacity_checks": checks,
        "physical_capacity_status": reported_capacity,
        "resource_constraint_status": constraint_status,
        "configured_limits_percent": deepcopy(
            metrics["resource_constraints"][
                "configured_limits_percent"
            ]
        ),
        "constraint_evaluations": deepcopy(
            metrics["resource_constraints"][
                "evaluations"
            ]
        ),
        "status": status
    }


def validate_reproducibility(expected, actual):

    performance_checks = {}

    for key in [
        "target_frequency_mhz",
        "achieved_fmax_mhz",
        "target_period_ns",
        "minimum_clock_period_ns",
        "timing_margin_ns",
        "frequency_margin_mhz"
    ]:

        performance_checks[key] = (
            compare_numeric_values(
                expected["performance"][key],
                actual["performance"][key]
            )
        )

    resource_checks = {}

    for section, key in [
        ("logical_resources", "primitive_counts"),
        ("physical_resources", "primitive_counts"),
        ("physical_resources", "native_utilization")
    ]:

        name = f"{section}.{key}"

        expected_value = expected[section][key]

        actual_value = actual[section][key]

        resource_checks[name] = {
            "expected": deepcopy(expected_value),
            "actual": deepcopy(actual_value),
            "status": (
                "MATCH"
                if expected_value == actual_value
                else "MISMATCH"
            )
        }

    for section, key in [
        ("logical_resources", "total_mapped_cells"),
        ("physical_resources", "total_routed_cells")
    ]:

        name = f"{section}.{key}"

        resource_checks[name] = {
            "expected": expected[section][key],
            "actual": actual[section][key],
            "status": (
                "MATCH"
                if expected[section][key]
                == actual[section][key]
                else "MISMATCH"
            )
        }

    status_match = (
        expected["status"] == actual["status"]
    )

    constraint_match = (
        expected["resource_constraints"]
        == actual["resource_constraints"]
    )

    mismatches = []

    for checks in [
        performance_checks,
        resource_checks
    ]:

        for name, result in checks.items():

            if result["status"] == "MISMATCH":

                mismatches.append(name)

    if not status_match:

        mismatches.append("requirement_statuses")

    if not constraint_match:

        mismatches.append("resource_constraints")

    return {
        "relative_tolerance": RELATIVE_TOLERANCE,
        "absolute_tolerance": ABSOLUTE_TOLERANCE,
        "performance_checks": performance_checks,
        "resource_checks": resource_checks,
        "requirement_status_match": status_match,
        "resource_constraint_match": constraint_match,
        "mismatched_metrics": mismatches,
        "total_mismatches": len(mismatches),
        "status": (
            "PASSED"
            if not mismatches
            else "FAILED"
        )
    }


def normalize_comparison_paths(
    actual_metrics,
    recovery_report
):

    # Only normalize paths after preserved input
    # integrity and configuration validation.

    original = recovery_report[
        "original_configuration"
    ]

    recovered = validate_reimplementation_inputs(
        recovery_report
    )

    require_match(
        actual_metrics["design"],
        recovered["design"],
        "Recovered design"
    )

    require_match(
        actual_metrics["configuration"]["constraints"],
        recovered["constraints"],
        "Recovered constraints"
    )

    normalized = deepcopy(actual_metrics)

    normalized["design"] = deepcopy(
        original["design"]
    )

    normalized["configuration"]["constraints"] = (
        deepcopy(original["constraints"])
    )

    return normalized


def evaluate_retained_improvements(
    expected_comparison,
    actual_comparison
):

    results = []

    for section in [
        "performance_comparison",
        "logical_resource_comparison",
        "physical_resource_comparison"
    ]:

        actual_lookup = {
            item["metric"]: item
            for item in actual_comparison[section]
        }

        for expected in expected_comparison[section]:

            if expected["status"] != "IMPROVED":

                continue

            name = expected["metric"]

            actual = actual_lookup.get(name)

            if (
                actual is None
                or actual["status"] == "NOT_AVAILABLE"
            ):

                status = "UNVERIFIED"

            elif actual["status"] != "IMPROVED":

                status = "NOT_RETAINED"

            else:

                expected_gain = abs(
                    expected["absolute_change"]
                )

                actual_gain = abs(
                    actual["absolute_change"]
                )

                retained = (
                    actual_gain >= expected_gain
                    or math.isclose(
                        actual_gain,
                        expected_gain,
                        rel_tol=RELATIVE_TOLERANCE,
                        abs_tol=ABSOLUTE_TOLERANCE
                    )
                )

                status = (
                    "RETAINED"
                    if retained
                    else "PARTIALLY_RETAINED"
                )

            results.append({
                "category": section,
                "metric": name,
                "expected_comparison": expected,
                "actual_comparison": actual,
                "status": status
            })

    if not results:

        status = "NOT_APPLICABLE"

    elif all(
        item["status"] == "RETAINED"
        for item in results
    ):

        status = "RETAINED"

    elif any(
        item["status"] == "UNVERIFIED"
        for item in results
    ):

        status = "UNVERIFIED"

    else:

        status = "NOT_FULLY_RETAINED"

    return {
        "total_expected_improvements": len(results),
        "improvement_results": results,
        "status": status
    }


def validate_final_implementation(
    recovery_report=None,
    reimplementation_report=None
):

    if recovery_report is None:

        recovery_report = (
            load_latest_recovery_report()
        )

    if reimplementation_report is None:

        reimplementation_report = (
            load_latest_reimplementation_report()
        )

    report = {
        "project": "FPGA Optimization Platform",
        "stage": "2.10.6",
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

        "reimplementation_id": (
            reimplementation_report.get(
                "reimplementation_id"
            )
        ),

        "source_reimplementation_generated_at": (
            reimplementation_report["generated_at"]
        ),

        "target": deepcopy(
            recovery_report["target"]
        ),

        "analysis_only": recovery_report[
            "analysis_only"
        ],

        "optimisation_objective": recovery_report[
            "optimisation_objective"
        ],

        "reimplementation_status": (
            reimplementation_report[
                "reimplementation_status"
            ]
        ),

        "handover_validation_status": "NOT_PERFORMED",
        "artifact_integrity_status": "NOT_PERFORMED",
        "metric_consistency_status": "NOT_PERFORMED",
        "performance_validation_status": "NOT_PERFORMED",
        "resource_validation_status": "NOT_PERFORMED",
        "reproducibility_status": "NOT_PERFORMED",
        "requirement_validation_status": "NOT_PERFORMED",
        "improvement_retention_status": "NOT_PERFORMED",
        "implementation_validation_status": "NOT_STARTED",

        "expected_metrics": None,
        "actual_metrics": None,
        "baseline_metrics": None,

        "performance_validation": None,
        "resource_validation": None,
        "reproducibility_validation": None,

        "expected_baseline_comparison": None,
        "actual_baseline_comparison": None,
        "improvement_retention": None,

        "validation_passed": False,
        "full_timing_signoff": False,
        "functional_equivalence_established": False,
        "final_acceptance_status": "NOT_PERFORMED",
        "deployment_ready": False,

        "run_directory": str(
            get_run_directory(recovery_report)
        ),

        "limitations": [
            "Performance is estimated from FPGA implementation reports.",
            "Resource constraint results are reused from the validated implementation report.",
            "Reproducibility covers selected numerical and resource metrics.",
            "Matching metrics do not establish identical physical routing.",
            "Parameter changes may alter design functionality or capacity.",
            "Functional verification is evaluated separately.",
            "Physical hardware validation is not performed."
        ]
    }

    handover_valid = validate_handover(
        recovery_report,
        reimplementation_report
    )

    if not handover_valid:

        report["handover_validation_status"] = (
            "BLOCKED"
        )

        report["implementation_validation_status"] = (
            "SKIPPED_REIMPLEMENTATION_NOT_VERIFIED"
        )

        return report

    report["handover_validation_status"] = "PASSED"

    actual = load_final_metrics(
        recovery_report,
        reimplementation_report
    )

    report["artifact_integrity_status"] = "PASSED"

    report["metric_consistency_status"] = "PASSED"

    expected = deepcopy(
        recovery_report[
            "expected_implementation_metrics"
        ]
    )

    baseline = load_baseline_metrics(
        recovery_report
    )

    report["expected_metrics"] = expected

    report["actual_metrics"] = actual

    report["baseline_metrics"] = baseline

    performance = validate_performance(actual)

    resources = validate_resources(actual)

    reproducibility = validate_reproducibility(
        expected,
        actual
    )

    report["performance_validation"] = performance

    report["resource_validation"] = resources

    report["reproducibility_validation"] = (
        reproducibility
    )

    report["performance_validation_status"] = (
        performance["status"]
    )

    report["resource_validation_status"] = (
        resources["status"]
    )

    report["reproducibility_status"] = (
        reproducibility["status"]
    )

    normalized_actual = normalize_comparison_paths(
        actual,
        recovery_report
    )

    expected_comparison = compare_implementations(
        baseline,
        expected
    )

    actual_comparison = compare_implementations(
        baseline,
        normalized_actual
    )

    retention = evaluate_retained_improvements(
        expected_comparison,
        actual_comparison
    )

    report["expected_baseline_comparison"] = (
        expected_comparison
    )

    report["actual_baseline_comparison"] = (
        actual_comparison
    )

    report["improvement_retention"] = retention

    report["improvement_retention_status"] = (
        retention["status"]
    )

    requirement_status = actual[
        "status"
    ]["requirement_status"]

    if (
        performance["status"] == "FAIL"
        or resources["status"] == "FAIL"
        or requirement_status == "FAIL"
    ):

        report["requirement_validation_status"] = (
            "FAIL"
        )

    elif (
        performance["status"] == "PASS"
        and resources["status"] == "PASS"
        and requirement_status == "PASS"
    ):

        report["requirement_validation_status"] = (
            "PASS"
        )

    else:

        report["requirement_validation_status"] = (
            "INCOMPLETE"
        )

    passed = (
        report["requirement_validation_status"]
        == "PASS"
        and reproducibility["status"] == "PASSED"
        and retention["status"] in [
            "RETAINED",
            "NOT_APPLICABLE"
        ]
    )

    report["validation_passed"] = passed

    if passed:

        report["implementation_validation_status"] = (
            "PASSED"
        )

    elif (
        report["requirement_validation_status"]
        == "FAIL"
        or reproducibility["status"] == "FAILED"
        or retention["status"] == "NOT_FULLY_RETAINED"
    ):

        report["implementation_validation_status"] = (
            "FAILED"
        )

    else:

        report["implementation_validation_status"] = (
            "INCOMPLETE"
        )

    return report


def print_implementation_validation_report(report):

    print("\n" + "=" * 60)

    print("STAGE 2.10.6: IMPLEMENTATION VALIDATION")

    print("=" * 60)

    fields = {
        "Selected configuration": "selected_candidate_id",
        "Reimplementation": "reimplementation_status",
        "Handover validation": "handover_validation_status",
        "Artifact integrity": "artifact_integrity_status",
        "Metric consistency": "metric_consistency_status",
        "Performance validation": "performance_validation_status",
        "Resource validation": "resource_validation_status",
        "Requirement validation": "requirement_validation_status",
        "Reproducibility": "reproducibility_status",
        "Improvement retention": "improvement_retention_status",
        "Implementation validation": "implementation_validation_status",
        "Validation passed": "validation_passed",
        "Final acceptance": "final_acceptance_status",
        "Deployment ready": "deployment_ready"
    }

    for label, key in fields.items():

        print(f"{label}: {report[key]}")

    if report["actual_metrics"] is not None:

        expected = report[
            "expected_metrics"
        ]["performance"]

        actual = report[
            "actual_metrics"
        ]["performance"]

        print("\n--- PERFORMANCE COMPARISON ---")

        print(
            f"Target frequency: "
            f"{actual['target_frequency_mhz']} MHz"
        )

        print(
            f"Expected Fmax: "
            f"{expected['achieved_fmax_mhz']} MHz"
        )

        print(
            f"Actual Fmax: "
            f"{actual['achieved_fmax_mhz']} MHz"
        )

        print(
            f"Timing margin: "
            f"{actual['timing_margin_ns']} ns"
        )

    reproducibility = report[
        "reproducibility_validation"
    ]

    if reproducibility is not None:

        print(
            "\nMetric mismatches: "
            f"{reproducibility['total_mismatches']}"
        )

        for name in reproducibility[
            "mismatched_metrics"
        ]:

            print(f"  Mismatch: {name}")


def save_implementation_validation_report(report):

    run_directory = get_run_directory(report)

    report_path = save_json(
        report,
        run_directory
        / "implementation_validation_report.json"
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

        "reimplementation_id": report[
            "reimplementation_id"
        ],

        "report_path": report_path,

        "implementation_validation_status": report[
            "implementation_validation_status"
        ],

        "validation_passed": report[
            "validation_passed"
        ]
    }

    save_json(
        pointer,
        EXPLORATION_DIR
        / "latest_implementation_validation.json"
    )

    print(
        f"\nValidation report saved: {report_path}"
    )

    return report_path


if __name__ == "__main__":

    pointer_path = (
        EXPLORATION_DIR
        / "latest_implementation_validation.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        report = validate_final_implementation()

        print_implementation_validation_report(
            report
        )

        save_implementation_validation_report(
            report
        )

        if report[
            "implementation_validation_status"
        ] == "FAILED":

            raise SystemExit(1)

    except KeyboardInterrupt:

        print("\nImplementation validation cancelled.")

        raise SystemExit(130)

    except Exception as error:

        print(
            f"\nImplementation validation failed: {error}"
        )

        raise SystemExit(1)