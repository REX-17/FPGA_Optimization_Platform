from pathlib import Path
from datetime import datetime, timezone

from optimization.candidate_manager import (
    load_json,
    load_baseline_metrics,
    load_latest_exploration,
    classify_requirement_status
)

from optimization.exploration_engine import (
    save_json
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

BASELINE_DIR = OUTPUT_DIR / "baseline"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


ELIGIBILITY_CLASSES = [
    "ELIGIBLE",
    "PROVISIONALLY_ELIGIBLE",
    "CONDITIONAL",
    "INELIGIBLE"
]


def load_latest_exploration_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_exploration_report.json"
    )

    report = load_json(
        pointer["report_path"]
    )

    execution_report = load_latest_exploration()

    for field in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if not (
            pointer[field]
            == report[field]
            == execution_report[field]
        ):

            raise ValueError(
                f"Exploration report mismatch: {field}"
            )

    if report["report_generation_status"] != "COMPLETED":

        raise ValueError(
            "Exploration report is incomplete."
        )

    return report


def classify_eligibility(
    execution_success,
    comparison_success,
    requirement_classification,
    functional_verification_status,
    rtl_parameters_changed=False,
    post_route_verification="NOT_PERFORMED"
):

    reasons = []

    warnings = []

    failures = []

    if not execution_success:

        failures.append(
            "Implementation was unsuccessful."
        )

    if not comparison_success:

        failures.append(
            "Candidate comparison was unsuccessful."
        )

    if requirement_classification == "REQUIREMENTS_FAILED":

        failures.append(
            "One or more mandatory requirements failed."
        )

    if functional_verification_status == "FAIL":

        failures.append(
            "RTL functional verification failed."
        )

    if post_route_verification == "FAIL":

        failures.append(
            "Post-route functional verification failed."
        )

    if rtl_parameters_changed:

        warnings.append(
            "RTL parameter changes may affect functionality, "
            "precision, latency or interfaces."
        )

    if functional_verification_status != "PASS":

        warnings.append(
            "RTL functional verification has not passed."
        )

    if post_route_verification != "PASS":

        warnings.append(
            "Post-route functional verification is pending."
        )

    if failures:

        classification = "INELIGIBLE"

        reasons.extend(failures)

    elif requirement_classification != "REQUIREMENTS_PASSED":

        classification = "CONDITIONAL"

        reasons.append(
            "Mandatory requirements could not be "
            "fully evaluated."
        )

    elif (
        functional_verification_status != "PASS"
        or rtl_parameters_changed
    ):

        classification = "PROVISIONALLY_ELIGIBLE"

        reasons.append(
            "Implementation requirements are satisfied."
        )

        reasons.append(
            "Functional suitability or equivalence "
            "requires further verification."
        )

    else:

        classification = "ELIGIBLE"

        reasons.append(
            "Implementation requirements and RTL "
            "functional verification have passed."
        )

    preliminary_ranking_allowed = (
        classification in [
            "ELIGIBLE",
            "PROVISIONALLY_ELIGIBLE"
        ]
    )

    return {

        "eligibility_classification": classification,

        "preliminary_ranking_allowed": (
            preliminary_ranking_allowed
        ),

        "final_recommendation_allowed": False,

        "eligibility_reasons": reasons,

        "eligibility_warnings": warnings
    }


def load_baseline_verification(snapshot_id):

    verification_path = (
        BASELINE_DIR
        / snapshot_id
        / "fpga_verification_scope.json"
    )

    if not verification_path.is_file():

        return {

            "functional_verification_status": "UNVERIFIED",

            "post_route_functional_verification": (
                "NOT_PERFORMED"
            )
        }

    verification = load_json(
        verification_path
    )

    return {

        "functional_verification_status": verification.get(
            "fpga_rtl_verification_status",
            "UNVERIFIED"
        ),

        "post_route_functional_verification": verification.get(
            "post_route_functional_verification",
            "NOT_PERFORMED"
        )
    }


def evaluate_baseline(baseline_report):

    snapshot_id = baseline_report[
        "snapshot_id"
    ]

    metrics = baseline_report[
        "metrics"
    ]

    status = metrics["status"]

    verification = load_baseline_verification(
        snapshot_id
    )

    requirement_classification = (
        classify_requirement_status(metrics)
    )

    eligibility = classify_eligibility(

        execution_success=(
            status["pipeline_status"] == "SUCCESS"
        ),

        comparison_success=True,

        requirement_classification=(
            requirement_classification
        ),

        functional_verification_status=verification[
            "functional_verification_status"
        ],

        rtl_parameters_changed=False,

        post_route_verification=verification[
            "post_route_functional_verification"
        ]
    )

    result = {

        "candidate_id": "BASELINE",

        "configuration_type": "BASELINE",

        "baseline_snapshot_id": snapshot_id,

        "execution_status": status[
            "pipeline_status"
        ],

        "comparison_status": "NOT_REQUIRED",

        "requirement_classification": (
            requirement_classification
        ),

        "timing_status": status[
            "timing_status"
        ],

        "resource_status": status[
            "resource_status"
        ],

        "requirement_status": status[
            "requirement_status"
        ],

        "physical_capacity_status": status[
            "physical_capacity_status"
        ],

        "functional_verification_status": verification[
            "functional_verification_status"
        ],

        "post_route_functional_verification": verification[
            "post_route_functional_verification"
        ],

        "rtl_parameters_changed": False,

        "configuration_changes": [],

        "metrics": metrics
    }

    result.update(eligibility)

    return result


def evaluate_candidate(
    candidate,
    baseline_report
):

    candidate_id = candidate["candidate_id"]

    execution_success = all(

        candidate.get(field) == "SUCCESS"

        for field in [
            "execution_status",
            "synthesis_status",
            "implementation_status"
        ]
    )

    comparison_success = (
        candidate["comparison_status"] == "SUCCESS"
    )

    metrics = None

    evaluation_error = None

    requirement_classification = candidate[
        "requirement_classification"
    ]

    if execution_success and comparison_success:

        try:

            candidate_directory = Path(
                candidate["candidate_directory"]
            ).resolve()

            metrics_path = Path(
                candidate["metrics_report"]
            ).resolve()

            if not metrics_path.is_relative_to(
                candidate_directory
            ):

                raise ValueError(
                    "Metrics report is outside "
                    "the candidate directory."
                )

            metrics = load_json(metrics_path)

            baseline_metrics = baseline_report[
                "metrics"
            ]

            if metrics["target"] != baseline_metrics["target"]:

                raise ValueError(
                    "Candidate target mismatch."
                )

            if metrics["design"] != baseline_metrics["design"]:

                raise ValueError(
                    "Candidate design mismatch."
                )

            if metrics["status"]["pipeline_status"] != "SUCCESS":

                raise ValueError(
                    "Candidate metrics indicate "
                    "an unsuccessful implementation."
                )

            calculated_classification = (
                classify_requirement_status(metrics)
            )

            if (
                calculated_classification
                != requirement_classification
            ):

                raise ValueError(
                    "Candidate requirement "
                    "classification mismatch."
                )

            for field in [
                "timing_status",
                "resource_status",
                "requirement_status"
            ]:

                if (
                    metrics["status"][field]
                    != candidate[field]
                ):

                    raise ValueError(
                        f"Candidate status mismatch: {field}"
                    )

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError
        ) as error:

            comparison_success = False

            metrics = None

            evaluation_error = {

                "error_type": type(error).__name__,

                "error_message": str(error)
            }

    eligibility = classify_eligibility(

        execution_success=execution_success,

        comparison_success=comparison_success,

        requirement_classification=(
            requirement_classification
        ),

        functional_verification_status=candidate[
            "functional_verification_status"
        ],

        rtl_parameters_changed=candidate[
            "rtl_parameters_changed"
        ],

        post_route_verification=candidate[
            "post_route_functional_verification"
        ]
    )

    if evaluation_error:

        eligibility["eligibility_reasons"].append(
            evaluation_error["error_message"]
        )

    result = {

        "candidate_id": candidate_id,

        "configuration_type": "CANDIDATE",

        "baseline_snapshot_id": baseline_report[
            "snapshot_id"
        ],

        "execution_order": candidate[
            "execution_order"
        ],

        "execution_status": candidate[
            "execution_status"
        ],

        "synthesis_status": candidate[
            "synthesis_status"
        ],

        "implementation_status": candidate[
            "implementation_status"
        ],

        "comparison_status": candidate[
            "comparison_status"
        ],

        "requirement_classification": (
            requirement_classification
        ),

        "timing_status": candidate[
            "timing_status"
        ],

        "resource_status": candidate[
            "resource_status"
        ],

        "requirement_status": candidate[
            "requirement_status"
        ],

        "physical_capacity_status": (

            metrics["status"]["physical_capacity_status"]

            if metrics is not None

            else "NOT_EVALUATED"
        ),

        "functional_verification_status": candidate[
            "functional_verification_status"
        ],

        "post_route_functional_verification": candidate[
            "post_route_functional_verification"
        ],

        "rtl_parameters_changed": candidate[
            "rtl_parameters_changed"
        ],

        "effective_parameters": candidate[
            "effective_parameters"
        ],

        "configuration_changes": candidate[
            "configuration_changes"
        ],

        "candidate_directory": candidate[
            "candidate_directory"
        ],

        "configuration_report": candidate[
            "configuration_report"
        ],

        "metrics": metrics,

        "error": (
            evaluation_error
            or candidate.get("error")
        )
    }

    result.update(eligibility)

    return result


def generate_eligibility_summary(results):

    groups = {

        classification: []

        for classification in ELIGIBILITY_CLASSES
    }

    for result in results:

        classification = result[
            "eligibility_classification"
        ]

        groups[classification].append(
            result["candidate_id"]
        )

    ranking_candidates = [

        result["candidate_id"]

        for result in results

        if result["preliminary_ranking_allowed"]
    ]

    return {

        "total_evaluated_configurations": len(results),

        "total_evaluated_candidates": sum(

            result["configuration_type"] == "CANDIDATE"

            for result in results
        ),

        "eligible_count": len(
            groups["ELIGIBLE"]
        ),

        "provisionally_eligible_count": len(
            groups["PROVISIONALLY_ELIGIBLE"]
        ),

        "conditional_count": len(
            groups["CONDITIONAL"]
        ),

        "ineligible_count": len(
            groups["INELIGIBLE"]
        ),

        "eligible_configurations": groups[
            "ELIGIBLE"
        ],

        "provisionally_eligible_configurations": groups[
            "PROVISIONALLY_ELIGIBLE"
        ],

        "conditional_configurations": groups[
            "CONDITIONAL"
        ],

        "ineligible_configurations": groups[
            "INELIGIBLE"
        ],

        "preliminary_ranking_count": len(
            ranking_candidates
        ),

        "preliminary_ranking_configurations": (
            ranking_candidates
        ),

        "final_recommendation_count": 0
    }


def evaluate_eligibility(exploration_report=None):

    if exploration_report is None:

        exploration_report = (
            load_latest_exploration_report()
        )

    if (
        exploration_report["report_generation_status"]
        != "COMPLETED"
    ):

        raise ValueError(
            "Exploration report is incomplete."
        )

    snapshot_id = exploration_report[
        "baseline_snapshot_id"
    ]

    baseline_report = load_baseline_metrics(
        snapshot_id
    )

    baseline_metrics = baseline_report[
        "metrics"
    ]

    if (
        exploration_report["baseline_summary"]["snapshot_id"]
        != snapshot_id
    ):

        raise ValueError(
            "Baseline summary snapshot mismatch."
        )

    for field in ["family", "device"]:

        if (
            exploration_report["target"][field]
            != baseline_metrics["target"][field]
        ):

            raise ValueError(
                f"Baseline target mismatch: {field}"
            )

    if (
        exploration_report["optimisation_objective"]
        != baseline_metrics["configuration"][
            "optimisation_objective"
        ]
    ):

        raise ValueError(
            "Optimisation objective mismatch."
        )

    statistics = exploration_report[
        "exploration_statistics"
    ]

    if (
        statistics["workspace_restoration_status"]
        != "SUCCESS"
    ):

        raise ValueError(
            "Implementation workspace restoration failed."
        )

    candidates = exploration_report[
        "candidate_summaries"
    ]

    if len(candidates) != statistics["attempted_candidates"]:

        raise ValueError(
            "Candidate count mismatch."
        )

    results = []

    baseline_result = evaluate_baseline(
        baseline_report
    )

    results.append(baseline_result)

    candidate_ids = {"BASELINE"}

    for candidate in candidates:

        candidate_id = candidate["candidate_id"]

        if candidate_id in candidate_ids:

            raise ValueError(
                f"Duplicate candidate ID: {candidate_id}"
            )

        candidate_ids.add(candidate_id)

        result = evaluate_candidate(

            candidate,

            baseline_report
        )

        results.append(result)

    summary = generate_eligibility_summary(
        results
    )

    if summary["preliminary_ranking_count"] == 0:

        ranking_status = (
            "NO_ELIGIBLE_CONFIGURATIONS"
        )

    else:

        ranking_status = "READY_FOR_PRELIMINARY_RANKING"

    report = {

        "project": "FPGA Optimization Platform",

        "stage": "Candidate Eligibility Evaluation",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": exploration_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": snapshot_id,

        "target": exploration_report[
            "target"
        ],

        "optimisation_objective": exploration_report[
            "optimisation_objective"
        ],

        "analysis_only": baseline_metrics[
            "analysis_only"
        ],

        "eligibility_summary": summary,

        "configuration_results": results,

        "eligibility_evaluation_status": "COMPLETED",

        "ranking_readiness_status": ranking_status,

        "objective_based_ranking_status": "NOT_PERFORMED",

        "final_recommendation_status": "NOT_PERFORMED",

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "run_directory": exploration_report[
            "run_directory"
        ]
    }

    return report


def save_eligibility_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "eligibility_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "eligibility_evaluation_status": report[
            "eligibility_evaluation_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_eligibility_report.json"
    )

    print(
        f"\nEligibility report saved: {report_path}"
    )

    return report_path


def print_eligibility_report(report):

    summary = report[
        "eligibility_summary"
    ]

    print("\n" + "=" * 65)

    print("FPGA CANDIDATE ELIGIBILITY EVALUATION")

    print("=" * 65)

    print(
        f"\nTarget FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{report['optimisation_objective']}"
    )

    print(
        f"Exploration run: "
        f"{report['exploration_run_id']}"
    )

    print("\n--- CONFIGURATION ELIGIBILITY ---")

    for result in report["configuration_results"]:

        print("\n" + "-" * 50)

        print(
            f"Configuration: "
            f"{result['candidate_id']}"
        )

        print(
            f"Eligibility: "
            f"{result['eligibility_classification']}"
        )

        print(
            f"Requirements: "
            f"{result['requirement_classification']}"
        )

        print(
            f"Functional verification: "
            f"{result['functional_verification_status']}"
        )

        print(
            f"Preliminary ranking allowed: "
            f"{result['preliminary_ranking_allowed']}"
        )

        for reason in result["eligibility_reasons"]:

            print(f"Reason: {reason}")

        for warning in result["eligibility_warnings"]:

            print(f"Warning: {warning}")

    print("\n--- ELIGIBILITY SUMMARY ---")

    print(
        f"Total evaluated configurations: "
        f"{summary['total_evaluated_configurations']}"
    )

    print(
        f"Total evaluated candidates: "
        f"{summary['total_evaluated_candidates']}"
    )

    print(
        f"Eligible: "
        f"{summary['eligible_count']}"
    )

    print(
        f"Provisionally eligible: "
        f"{summary['provisionally_eligible_count']}"
    )

    print(
        f"Conditional: "
        f"{summary['conditional_count']}"
    )

    print(
        f"Ineligible: "
        f"{summary['ineligible_count']}"
    )

    print(
        f"\nConfigurations available for ranking: "
        f"{summary['preliminary_ranking_count']}"
    )

    print(
        f"Ranking readiness: "
        f"{report['ranking_readiness_status']}"
    )

    print(
        f"Eligibility evaluation: "
        f"{report['eligibility_evaluation_status']}"
    )

    print("Objective-based ranking: Pending")

    print("Final optimisation recommendation: Pending")

    print("=" * 65)


if __name__ == "__main__":

    report = evaluate_eligibility()

    print_eligibility_report(report)

    save_eligibility_report(report)