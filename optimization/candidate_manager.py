import json
import re

from pathlib import Path
from datetime import datetime, timezone

from implementation.comparison_engine import (
    compare_implementations
)

from implementation.baseline_manager import (
    extract_implementation_metrics
)

from optimization.exploration_engine import (
    save_json
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

BASELINE_DIR = OUTPUT_DIR / "baseline"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


def load_json(path):

    path = Path(path)

    if not path.is_file():

        raise FileNotFoundError(
            f"Required report not found: {path}"
        )

    with open(
        path,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def load_latest_exploration():

    pointer_path = (
        EXPLORATION_DIR / "latest_exploration.json"
    )

    pointer = load_json(pointer_path)

    execution_report = load_json(
        pointer["execution_report"]
    )

    if (
        pointer["exploration_run_id"]
        != execution_report["exploration_run_id"]
    ):

        raise ValueError(
            "Exploration run ID mismatch."
        )

    if (
        pointer["baseline_snapshot_id"]
        != execution_report["baseline_snapshot_id"]
    ):

        raise ValueError(
            "Exploration baseline snapshot mismatch."
        )

    return execution_report


def load_baseline_metrics(snapshot_id):

    if not re.fullmatch(
        r"\d{8}_\d{6}_\d{6}",
        snapshot_id
    ):

        raise ValueError(
            "Invalid baseline snapshot ID."
        )

    snapshot_directory = (
        BASELINE_DIR / snapshot_id
    )

    metrics_path = (
        snapshot_directory / "baseline_metrics.json"
    )

    baseline_report = load_json(
        metrics_path
    )

    if baseline_report["snapshot_id"] != snapshot_id:

        raise ValueError(
            "Baseline metrics snapshot mismatch."
        )

    if (
        baseline_report["metrics"]["status"][
            "pipeline_status"
        ] != "SUCCESS"
    ):

        raise ValueError(
            "Baseline implementation was unsuccessful."
        )

    return baseline_report


def validate_execution_report(
    execution_report,
    baseline_report
):

    allowed_statuses = [

        "COMPLETED",

        "COMPLETED_WITH_FAILURES",

        "ALL_CANDIDATES_FAILED",

        "NO_CANDIDATES",

        "CANCELLED"
    ]

    if execution_report[
        "execution_status"
    ] not in allowed_statuses:

        raise ValueError(
            "Exploration execution is incomplete "
            "or encountered a system-level failure."
        )

    if execution_report.get(
        "workspace_restoration_status"
    ) != "SUCCESS":

        raise ValueError(
            "Implementation workspace restoration "
            "was unsuccessful."
        )

    if (
        execution_report["baseline_snapshot_id"]
        != baseline_report["snapshot_id"]
    ):

        raise ValueError(
            "Baseline snapshot mismatch."
        )

    baseline_target = baseline_report[
        "metrics"
    ]["target"]

    exploration_target = execution_report[
        "target"
    ]

    for key in ["family", "device"]:

        if (
            baseline_target[key]
            != exploration_target[key]
        ):

            raise ValueError(
                f"Exploration target mismatch: {key}"
            )

    if (
        execution_report["optimisation_objective"]
        != baseline_report["metrics"][
            "configuration"
        ]["optimisation_objective"]
    ):

        raise ValueError(
            "Optimisation objective mismatch."
        )

    candidate_results = execution_report[
        "candidate_results"
    ]

    if (
        len(candidate_results)
        != execution_report["attempted_candidates"]
    ):

        raise ValueError(
            "Attempted candidate count mismatch."
        )

    candidate_ids = set()

    for result in candidate_results:

        candidate_id = result["candidate_id"]

        if candidate_id in candidate_ids:

            raise ValueError(
                f"Duplicate candidate ID: {candidate_id}"
            )

        candidate_ids.add(candidate_id)

        if (
            result["baseline_snapshot_id"]
            != baseline_report["snapshot_id"]
        ):

            raise ValueError(
                f"Baseline mismatch for {candidate_id}"
            )


def validate_preserved_artifacts(candidate_result):

    required_artifacts = [

        "mapped_netlist",

        "synthesis_log",

        "routed_netlist",

        "routed_configuration",

        "pnr_report",

        "pnr_log",

        "timing_report",

        "resource_report",

        "primitive_report",

        "resource_constraint_report"
    ]

    preserved_artifacts = candidate_result[
        "preserved_artifacts"
    ]

    candidate_directory = Path(
        candidate_result["candidate_directory"]
    ).resolve()

    missing_artifacts = []

    for artifact_name in required_artifacts:

        artifact_path = preserved_artifacts.get(
            artifact_name
        )

        if not artifact_path:

            missing_artifacts.append(
                artifact_name
            )

            continue

        path = Path(artifact_path).resolve()

        if not path.is_relative_to(
            candidate_directory
        ):

            raise ValueError(
                f"Artifact outside candidate directory: "
                f"{artifact_name}"
            )

        if not path.is_file():

            missing_artifacts.append(
                artifact_name
            )

    if missing_artifacts:

        raise FileNotFoundError(

            "Missing candidate artifacts: "

            + ", ".join(missing_artifacts)
        )

    return {

        "artifact_validation_status": "PASS",

        "total_validated_artifacts": len(
            required_artifacts
        )
    }


def load_candidate_metrics(candidate_result):

    metrics = load_json(
        candidate_result["metrics_report"]
    )

    implementation_report = load_json(
        candidate_result["implementation_report"]
    )

    extracted_metrics = (
        extract_implementation_metrics(
            implementation_report
        )
    )

    if metrics != extracted_metrics:

        raise ValueError(
            "Preserved candidate metrics do not match "
            "the implementation report."
        )

    if metrics["status"]["pipeline_status"] != "SUCCESS":

        raise ValueError(
            "Candidate implementation was unsuccessful."
        )

    for status_name in [

        "timing_status",

        "resource_status",

        "requirement_status"
    ]:

        if (
            metrics["status"][status_name]
            != candidate_result[status_name]
        ):

            raise ValueError(
                f"Candidate status mismatch: {status_name}"
            )

    configuration = load_json(
        candidate_result["configuration_report"]
    )

    validation_fields = {

        "target": "target",

        "design": "design",

        "requirements": "requirements",

        "constraints": "constraints",

        "rtl_parameters": "rtl_parameters",

        "advanced_configuration": "advanced"
    }

    for report_key, config_key in (
        validation_fields.items()
    ):

        if (
            implementation_report[report_key]
            != configuration[config_key]
        ):

            raise ValueError(
                f"Candidate configuration mismatch: "
                f"{report_key}"
            )

    return metrics


def classify_requirement_status(metrics):

    status = metrics["status"]

    if (

        status["requirement_status"] == "FAIL"

        or status["timing_status"] == "FAIL"

        or status["resource_status"] == "FAIL"

        or status["physical_capacity_status"] == "FAIL"
    ):

        return "REQUIREMENTS_FAILED"

    if (

        status["requirement_status"] == "PASS"

        and status["timing_status"] == "PASS"

        and status["resource_status"] == "PASS"

        and status["physical_capacity_status"] == "PASS"
    ):

        return "REQUIREMENTS_PASSED"

    return "REQUIREMENTS_INCOMPLETE"


def classify_metric_changes(comparisons):

    improved = []

    degraded = []

    unchanged = []

    unavailable = []

    for comparison in comparisons:

        metric_name = comparison["metric"]

        status = comparison["status"]

        if status == "IMPROVED":

            improved.append(metric_name)

        elif status == "DEGRADED":

            degraded.append(metric_name)

        elif status == "UNCHANGED":

            unchanged.append(metric_name)

        else:

            unavailable.append(metric_name)

    return {

        "improved": improved,

        "degraded": degraded,

        "unchanged": unchanged,

        "unavailable": unavailable,

        "improved_count": len(improved),

        "degraded_count": len(degraded),

        "unchanged_count": len(unchanged),

        "unavailable_count": len(unavailable)
    }


def extract_comparison_highlights(comparison):

    performance = classify_metric_changes(

        comparison["performance_comparison"]
    )

    logical_resources = classify_metric_changes(

        comparison["logical_resource_comparison"]
    )

    physical_resources = classify_metric_changes(

        comparison["physical_resource_comparison"]
    )

    fmax_comparison = next(

        (

            item

            for item in comparison[
                "performance_comparison"
            ]

            if item["metric"] == "achieved_fmax_mhz"
        ),

        None
    )

    return {

        "performance": performance,

        "logical_resources": logical_resources,

        "physical_resources": physical_resources,

        "fmax_comparison": fmax_comparison
    }


def compare_candidate(
    candidate_result,
    baseline_report
):

    candidate_id = candidate_result[
        "candidate_id"
    ]

    candidate_directory = Path(
        candidate_result["candidate_directory"]
    )

    result = {

        "candidate_id": candidate_id,

        "baseline_snapshot_id": baseline_report[
            "snapshot_id"
        ],

        "execution_order": candidate_result[
            "execution_order"
        ],

        "effective_parameters": candidate_result[
            "effective_parameters"
        ],

        "configuration_changes": candidate_result[
            "configuration_changes"
        ],

        "rtl_parameters_changed": candidate_result[
            "rtl_parameters_changed"
        ],

        "execution_status": candidate_result[
            "execution_status"
        ],

        "functional_verification_status": (
            candidate_result[
                "functional_verification_status"
            ]
        ),

        "post_route_functional_verification": (
            candidate_result[
                "post_route_functional_verification"
            ]
        ),

        "execution_time_seconds": candidate_result[
            "execution_time_seconds"
        ],

        "candidate_directory": str(
            candidate_directory
        )
    }

    # Exclude failed implementations from comparison.

    if candidate_result[
        "execution_status"
    ] != "SUCCESS":

        result.update({

            "comparison_status": "SKIPPED",

            "requirement_classification": (
                "NOT_EVALUATED"
            ),

            "artifact_validation_status": (
                "NOT_PERFORMED"
            ),

            "reason": (
                "Candidate implementation unsuccessful."
            ),

            "error": candidate_result.get("error"),

            "recommendation_status": "NOT_ELIGIBLE"
        })

        return result

    try:

        # Validate preserved implementation artifacts.

        artifact_validation = (
            validate_preserved_artifacts(
                candidate_result
            )
        )

        result.update(
            artifact_validation
        )

        # Retrieve standardised candidate metrics.

        candidate_metrics = load_candidate_metrics(
            candidate_result
        )

        baseline_metrics = baseline_report[
            "metrics"
        ]

        # Reuse the existing comparison engine.

        comparison = compare_implementations(

            baseline_metrics,

            candidate_metrics
        )

        highlights = extract_comparison_highlights(
            comparison
        )

        requirement_classification = (
            classify_requirement_status(
                candidate_metrics
            )
        )

        # Do not recommend unverified configurations.

        if requirement_classification == (
            "REQUIREMENTS_FAILED"
        ):

            recommendation_status = "NOT_ELIGIBLE"

        elif result[
            "functional_verification_status"
        ] != "PASS":

            recommendation_status = (
                "PENDING_FUNCTIONAL_VERIFICATION"
            )

        elif requirement_classification != (
            "REQUIREMENTS_PASSED"
        ):

            recommendation_status = (
                "PENDING_REQUIREMENT_VALIDATION"
            )

        else:

            recommendation_status = (
                "PENDING_OBJECTIVE_RANKING"
            )

        # Preserve a separate comparison report.

        comparison_report = {

            "candidate_id": candidate_id,

            "baseline_snapshot_id": baseline_report[
                "snapshot_id"
            ],

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "requirement_classification": (
                requirement_classification
            ),

            "functional_verification_status": result[
                "functional_verification_status"
            ],

            "rtl_parameters_changed": result[
                "rtl_parameters_changed"
            ],

            "comparison": comparison,

            "comparison_highlights": highlights,

            "recommendation_status": (
                recommendation_status
            ),

            "functional_equivalence_established": False,

            "full_timing_signoff": False
        }

        comparison_path = save_json(

            comparison_report,

            candidate_directory
            / "candidate_comparison.json"
        )

        result.update({

            "comparison_status": "SUCCESS",

            "requirement_classification": (
                requirement_classification
            ),

            "timing_status": candidate_metrics[
                "status"
            ]["timing_status"],

            "resource_status": candidate_metrics[
                "status"
            ]["resource_status"],

            "requirement_status": candidate_metrics[
                "status"
            ]["requirement_status"],

            "achieved_fmax_mhz": candidate_metrics[
                "performance"
            ]["achieved_fmax_mhz"],

            "logical_resources": candidate_metrics[
                "logical_resources"
            ],

            "physical_resources": candidate_metrics[
                "physical_resources"
            ],

            "comparison_summary": comparison[
                "comparison_summary"
            ],

            "comparison_highlights": highlights,

            "comparison_report": comparison_path,

            "metrics_report": candidate_result[
                "metrics_report"
            ],

            "recommendation_status": (
                recommendation_status
            ),

            "error": None
        })

        print(
            f"{candidate_id}: Comparison successful"
        )

    except Exception as error:

        result.update({

            "comparison_status": "FAILED",

            "requirement_classification": (
                "NOT_EVALUATED"
            ),

            "recommendation_status": "NOT_ELIGIBLE",

            "error": {

                "error_type": type(error).__name__,

                "error_message": str(error)
            }
        })

        result.setdefault(

            "artifact_validation_status",

            "FAILED_OR_INCOMPLETE"
        )

        print(
            f"{candidate_id}: Comparison failed"
        )

        print(f"Error: {error}")

    save_json(

        result,

        candidate_directory
        / "candidate_management_report.json"
    )

    return result


def generate_management_summary(results):

    compared = [

        result

        for result in results

        if result["comparison_status"] == "SUCCESS"
    ]

    failed = [

        result

        for result in results

        if result["comparison_status"] == "FAILED"
    ]

    skipped = [

        result

        for result in results

        if result["comparison_status"] == "SKIPPED"
    ]

    passed_requirements = [

        result["candidate_id"]

        for result in compared

        if result["requirement_classification"]
        == "REQUIREMENTS_PASSED"
    ]

    failed_requirements = [

        result["candidate_id"]

        for result in compared

        if result["requirement_classification"]
        == "REQUIREMENTS_FAILED"
    ]

    incomplete_requirements = [

        result["candidate_id"]

        for result in compared

        if result["requirement_classification"]
        == "REQUIREMENTS_INCOMPLETE"
    ]

    unverified = [

        result["candidate_id"]

        for result in compared

        if result["functional_verification_status"]
        != "PASS"
    ]

    improved_fmax = []

    reduced_physical_resources = []

    for result in compared:

        highlights = result[
            "comparison_highlights"
        ]

        fmax = highlights[
            "fmax_comparison"
        ]

        if fmax and fmax["status"] == "IMPROVED":

            improved_fmax.append(
                result["candidate_id"]
            )

        if highlights[
            "physical_resources"
        ]["improved_count"] > 0:

            reduced_physical_resources.append(
                result["candidate_id"]
            )

    return {

        "total_processed_candidates": len(results),

        "successfully_compared_candidates": len(
            compared
        ),

        "failed_comparisons": len(failed),

        "skipped_comparisons": len(skipped),

        "requirements_passed_count": len(
            passed_requirements
        ),

        "requirements_failed_count": len(
            failed_requirements
        ),

        "requirements_incomplete_count": len(
            incomplete_requirements
        ),

        "requirements_passed_candidates": (
            passed_requirements
        ),

        "requirements_failed_candidates": (
            failed_requirements
        ),

        "requirements_incomplete_candidates": (
            incomplete_requirements
        ),

        "functionally_unverified_candidates": (
            unverified
        ),

        "functionally_unverified_count": len(
            unverified
        ),

        "candidates_with_improved_fmax": (
            improved_fmax
        ),

        "candidates_with_reduced_physical_resources": (
            reduced_physical_resources
        )
    }


def manage_candidates(execution_report):

    baseline_report = load_baseline_metrics(

        execution_report["baseline_snapshot_id"]
    )

    validate_execution_report(

        execution_report,

        baseline_report
    )

    run_directory = Path(
        execution_report["run_directory"]
    )

    print("\n" + "=" * 60)

    print("FPGA CANDIDATE MANAGEMENT AND COMPARISON")

    print("=" * 60)

    print(
        f"\nExploration run: "
        f"{execution_report['exploration_run_id']}"
    )

    print(
        f"Baseline snapshot: "
        f"{baseline_report['snapshot_id']}"
    )

    print("\nComparing candidates against baseline...\n")

    candidate_results = []

    for candidate in execution_report[
        "candidate_results"
    ]:

        result = compare_candidate(

            candidate,

            baseline_report
        )

        candidate_results.append(result)

    summary = generate_management_summary(
        candidate_results
    )

    if not candidate_results:

        management_status = "NO_CANDIDATES"

    elif summary[
        "successfully_compared_candidates"
    ] == 0:

        management_status = "NO_SUCCESSFUL_COMPARISONS"

    elif summary["failed_comparisons"] > 0:

        management_status = "COMPLETED_WITH_ERRORS"

    elif summary["skipped_comparisons"] > 0:

        management_status = "COMPLETED_WITH_SKIPS"

    else:

        management_status = "COMPLETED"

    report = {

        "exploration_run_id": execution_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": baseline_report[
            "snapshot_id"
        ],

        "target": execution_report["target"],

        "optimisation_objective": execution_report[
            "optimisation_objective"
        ],

        "exploration_strategy": execution_report[
            "exploration_strategy"
        ],

        "exploration_execution_status": (
            execution_report["execution_status"]
        ),

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "baseline_metrics": baseline_report[
            "metrics"
        ],

        "management_summary": summary,

        "candidate_results": candidate_results,

        "management_status": management_status,

        "objective_based_ranking_status": (
            "NOT_PERFORMED"
        ),

        "final_recommendation_status": (
            "NOT_PERFORMED"
        ),

        "run_directory": str(run_directory)
    }

    report_path = save_json(

        report,

        run_directory
        / "candidate_management_report.json"
    )

    latest_management = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "management_report": report_path,

        "management_status": management_status
    }

    save_json(

        latest_management,

        EXPLORATION_DIR
        / "latest_candidate_management.json"
    )

    print(
        f"\nCandidate management report saved: "
        f"{report_path}"
    )

    return report


def print_management_summary(report):

    summary = report[
        "management_summary"
    ]

    print("\n" + "=" * 60)

    print("CANDIDATE MANAGEMENT SUMMARY")

    print("=" * 60)

    print(
        f"\nTarget FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{report['optimisation_objective']}"
    )

    print(
        f"\nTotal processed candidates: "
        f"{summary['total_processed_candidates']}"
    )

    print(
        f"Successfully compared candidates: "
        f"{summary['successfully_compared_candidates']}"
    )

    print(
        f"Failed comparisons: "
        f"{summary['failed_comparisons']}"
    )

    print(
        f"Skipped comparisons: "
        f"{summary['skipped_comparisons']}"
    )

    print(
        f"\nRequirements passed: "
        f"{summary['requirements_passed_count']}"
    )

    print(
        f"Requirements failed: "
        f"{summary['requirements_failed_count']}"
    )

    print(
        f"Requirements incompletely evaluated: "
        f"{summary['requirements_incomplete_count']}"
    )

    print(
        f"Functionally unverified candidates: "
        f"{summary['functionally_unverified_count']}"
    )

    print(
        f"\nCandidates with improved Fmax: "
        f"{len(summary['candidates_with_improved_fmax'])}"
    )

    print(
        f"Candidates with at least one reduced "
        f"physical resource: "
        f"{len(summary['candidates_with_reduced_physical_resources'])}"
    )

    print("\n--- INDIVIDUAL CANDIDATE COMPARISONS ---")

    for result in report["candidate_results"]:

        print("\n" + "-" * 50)

        print(
            f"Candidate: {result['candidate_id']}"
        )

        print(
            f"Comparison status: "
            f"{result['comparison_status']}"
        )

        if result["comparison_status"] != "SUCCESS":

            print(
                f"Details: {result.get('error')}"
            )

            continue

        print(
            f"Effective parameters: "
            f"{result['effective_parameters']}"
        )

        print(
            f"Requirement classification: "
            f"{result['requirement_classification']}"
        )

        comparison_summary = result[
            "comparison_summary"
        ]

        print(
            f"Improved metrics: "
            f"{comparison_summary['improved_metrics']}"
        )

        print(
            f"Degraded metrics: "
            f"{comparison_summary['degraded_metrics']}"
        )

        print(
            f"Unchanged metrics: "
            f"{comparison_summary['unchanged_metrics']}"
        )

        print(
            f"Unavailable metrics: "
            f"{comparison_summary['unavailable_metrics']}"
        )

        fmax = result[
            "comparison_highlights"
        ]["fmax_comparison"]

        if (
            fmax
            and fmax["status"] != "NOT_AVAILABLE"
        ):

            print(
                f"Baseline Fmax: "
                f"{fmax['baseline']:.3f} MHz"
            )

            print(
                f"Candidate Fmax: "
                f"{fmax['candidate']:.3f} MHz"
            )

            print(
                f"Fmax status: "
                f"{fmax['status']}"
            )

        else:

            print("Fmax comparison: Not available")

        print(
            f"Functional verification: "
            f"{result['functional_verification_status']}"
        )

        print(
            f"Recommendation status: "
            f"{result['recommendation_status']}"
        )

    print(
        f"\nCandidate management status: "
        f"{report['management_status']}"
    )

    print("Objective-based ranking: Pending")

    print("Final optimisation recommendation: Pending")


if __name__ == "__main__":

    execution_report = load_latest_exploration()

    management_report = manage_candidates(
        execution_report
    )

    print_management_summary(
        management_report
    )