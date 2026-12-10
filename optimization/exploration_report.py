import json

from pathlib import Path
from datetime import datetime, timezone

from optimization.candidate_manager import (
    load_json,
    load_latest_exploration,
    load_baseline_metrics
)

from optimization.exploration_engine import (
    save_json
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


def load_latest_management_report():

    pointer_path = (
        EXPLORATION_DIR
        / "latest_candidate_management.json"
    )

    pointer = load_json(pointer_path)

    report = load_json(
        pointer["management_report"]
    )

    for field in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if pointer[field] != report[field]:

            raise ValueError(
                f"Management report mismatch: {field}"
            )

    return report


def load_preserved_exploration_plan(
    execution_report
):

    run_directory = Path(
        execution_report["run_directory"]
    )

    plan_path = (
        run_directory / "exploration_plan.json"
    )

    return load_json(plan_path)


def validate_report_consistency(
    plan,
    execution_report,
    management_report,
    baseline_report
):

    snapshot_id = baseline_report[
        "snapshot_id"
    ]

    for report in [
        plan,
        execution_report,
        management_report
    ]:

        if report["baseline_snapshot_id"] != snapshot_id:

            raise ValueError(
                "Baseline snapshot mismatch."
            )

    if (
        execution_report["exploration_run_id"]
        != management_report["exploration_run_id"]
    ):

        raise ValueError(
            "Execution and management reports "
            "belong to different exploration runs."
        )

    for field in [

        "target",

        "optimisation_objective",

        "exploration_strategy"
    ]:

        if not (
            plan[field]
            == execution_report[field]
            == management_report[field]
        ):

            raise ValueError(
                f"Report configuration mismatch: {field}"
            )

    for field in [

        "maximum_iterations",

        "total_generated_candidates",

        "planned_iterations"
    ]:

        if plan[field] != execution_report[field]:

            raise ValueError(
                f"Exploration plan mismatch: {field}"
            )

    planned_ids = [

        candidate["candidate_id"]

        for candidate in plan[
            "selected_candidates"
        ]
    ]

    executed_ids = [

        candidate["candidate_id"]

        for candidate in execution_report[
            "candidate_results"
        ]
    ]

    managed_ids = [

        candidate["candidate_id"]

        for candidate in management_report[
            "candidate_results"
        ]
    ]

    if executed_ids != managed_ids:

        raise ValueError(
            "Executed and compared candidate lists differ."
        )

    if executed_ids != planned_ids[:len(executed_ids)]:

        raise ValueError(
            "Executed candidates do not match "
            "the planned execution order."
        )

    if len(executed_ids) > plan["maximum_iterations"]:

        raise ValueError(
            "Exploration iteration budget exceeded."
        )

    if (
        len(executed_ids)
        != execution_report["attempted_candidates"]
    ):

        raise ValueError(
            "Attempted candidate count mismatch."
        )


def extract_baseline_summary(baseline_report):

    metrics = baseline_report[
        "metrics"
    ]

    return {

        "snapshot_id": baseline_report[
            "snapshot_id"
        ],

        "target": metrics["target"],

        "design": metrics["design"],

        "configuration": metrics[
            "configuration"
        ],

        "performance": metrics[
            "performance"
        ],

        "logical_resources": metrics[
            "logical_resources"
        ],

        "physical_resources": metrics[
            "physical_resources"
        ],

        "resource_constraints": metrics[
            "resource_constraints"
        ],

        "status": metrics["status"],

        "analysis_only": metrics[
            "analysis_only"
        ],

        "full_timing_signoff": False,

        "preserved_artifacts": baseline_report[
            "preserved_artifacts"
        ],

        "preserved_rtl_files": baseline_report[
            "preserved_rtl_files"
        ],

        "preserved_constraint_file": baseline_report[
            "preserved_constraint_file"
        ]
    }


def extract_exploration_statistics(
    plan,
    execution_report,
    management_report
):

    management_summary = management_report[
        "management_summary"
    ]

    return {

        "exploration_strategy": plan[
            "exploration_strategy"
        ],

        "maximum_iterations": plan[
            "maximum_iterations"
        ],

        "total_generated_candidates": plan[
            "total_generated_candidates"
        ],

        "selected_candidates": plan[
            "selected_candidate_count"
        ],

        "unselected_candidates": plan[
            "unselected_candidate_count"
        ],

        "planned_iterations": plan[
            "planned_iterations"
        ],

        "attempted_candidates": execution_report[
            "attempted_candidates"
        ],

        "successful_implementations": execution_report[
            "successful_candidates"
        ],

        "failed_implementations": execution_report[
            "failed_candidates"
        ],

        "remaining_candidates": execution_report[
            "remaining_candidates"
        ],

        "successfully_compared_candidates": (
            management_summary[
                "successfully_compared_candidates"
            ]
        ),

        "failed_comparisons": management_summary[
            "failed_comparisons"
        ],

        "skipped_comparisons": management_summary[
            "skipped_comparisons"
        ],

        "planned_coverage_percent": plan[
            "search_space_coverage_percent"
        ],

        "attempted_coverage_percent": execution_report[
            "attempted_coverage_percent"
        ],

        "successful_coverage_percent": execution_report[
            "successful_coverage_percent"
        ],

        "iteration_budget_limited": plan[
            "iteration_budget_limited"
        ],

        "total_execution_time_seconds": execution_report[
            "total_execution_time_seconds"
        ],

        "workspace_restoration_status": execution_report[
            "workspace_restoration_status"
        ],

        "execution_status": execution_report[
            "execution_status"
        ],

        "management_status": management_report[
            "management_status"
        ]
    }


def create_candidate_summary(
    execution_result,
    management_result
):

    if (
        execution_result["candidate_id"]
        != management_result["candidate_id"]
    ):

        raise ValueError(
            "Candidate report ID mismatch."
        )

    summary = {

        "candidate_id": execution_result[
            "candidate_id"
        ],

        "execution_order": execution_result[
            "execution_order"
        ],

        "effective_parameters": execution_result[
            "effective_parameters"
        ],

        "configuration_changes": execution_result[
            "configuration_changes"
        ],

        "rtl_parameters_changed": execution_result[
            "rtl_parameters_changed"
        ],

        "synthesis_status": execution_result[
            "synthesis_status"
        ],

        "implementation_status": execution_result[
            "implementation_status"
        ],

        "execution_status": execution_result[
            "execution_status"
        ],

        "comparison_status": management_result[
            "comparison_status"
        ],

        "requirement_classification": management_result[
            "requirement_classification"
        ],

        "timing_status": execution_result[
            "timing_status"
        ],

        "resource_status": execution_result[
            "resource_status"
        ],

        "requirement_status": execution_result[
            "requirement_status"
        ],

        "functional_verification_status": (
            execution_result[
                "functional_verification_status"
            ]
        ),

        "post_route_functional_verification": (
            execution_result[
                "post_route_functional_verification"
            ]
        ),

        "recommendation_status": management_result[
            "recommendation_status"
        ],

        "execution_time_seconds": execution_result[
            "execution_time_seconds"
        ],

        "candidate_directory": execution_result[
            "candidate_directory"
        ],

        "configuration_report": execution_result[
            "configuration_report"
        ],

        "error": (

            management_result.get("error")

            or execution_result.get("error")
        )
    }

    if execution_result["execution_status"] == "SUCCESS":

        summary.update({

            "achieved_fmax_mhz": execution_result[
                "achieved_fmax_mhz"
            ],

            "implementation_report": execution_result[
                "implementation_report"
            ],

            "metrics_report": execution_result[
                "metrics_report"
            ],

            "preserved_artifacts": execution_result[
                "preserved_artifacts"
            ]
        })

    if management_result["comparison_status"] == "SUCCESS":

        summary.update({

            "logical_resources": management_result[
                "logical_resources"
            ],

            "physical_resources": management_result[
                "physical_resources"
            ],

            "comparison_summary": management_result[
                "comparison_summary"
            ],

            "comparison_highlights": management_result[
                "comparison_highlights"
            ],

            "comparison_report": management_result[
                "comparison_report"
            ]
        })

    return summary


def generate_candidate_summaries(
    execution_report,
    management_report
):

    management_results = {

        candidate["candidate_id"]: candidate

        for candidate in management_report[
            "candidate_results"
        ]
    }

    summaries = []

    for execution_result in execution_report[
        "candidate_results"
    ]:

        candidate_id = execution_result[
            "candidate_id"
        ]

        management_result = management_results[
            candidate_id
        ]

        summary = create_candidate_summary(

            execution_result,

            management_result
        )

        summaries.append(summary)

    return summaries


def generate_observed_findings(
    candidate_summaries,
    baseline_summary
):

    compared_candidates = [

        candidate

        for candidate in candidate_summaries

        if candidate["comparison_status"] == "SUCCESS"
    ]

    timing_available = [

        candidate

        for candidate in compared_candidates

        if candidate.get("achieved_fmax_mhz") is not None
    ]

    highest_observed_fmax = None

    if timing_available:

        maximum_fmax = max(

            candidate["achieved_fmax_mhz"]

            for candidate in timing_available
        )

        highest_observed_fmax = {

            "achieved_fmax_mhz": maximum_fmax,

            "candidate_ids": [

                candidate["candidate_id"]

                for candidate in timing_available

                if candidate["achieved_fmax_mhz"]
                == maximum_fmax
            ]
        }

    # Identify lowest observed usage separately
    # for each native physical resource.

    lowest_observed_resource_usage = {}

    resource_names = set()

    for candidate in compared_candidates:

        resource_names.update(

            candidate["physical_resources"][
                "native_utilization"
            ].keys()
        )

    for resource_name in sorted(resource_names):

        observations = []

        for candidate in compared_candidates:

            resources = candidate[
                "physical_resources"
            ]["native_utilization"]

            resource = resources.get(
                resource_name
            )

            if resource is None:

                continue

            if resource["available"] <= 0:

                continue

            observations.append({

                "candidate_id": candidate[
                    "candidate_id"
                ],

                "used": resource["used"],

                "available": resource["available"]
            })

        if not observations:

            continue

        minimum_usage = min(

            observation["used"]

            for observation in observations
        )

        baseline_resource = baseline_summary[
            "physical_resources"
        ]["native_utilization"].get(
            resource_name
        )

        lowest_observed_resource_usage[
            resource_name
        ] = {

            "baseline_used": (

                baseline_resource["used"]

                if baseline_resource is not None

                else None
            ),

            "minimum_candidate_usage": minimum_usage,

            "candidate_ids": [

                observation["candidate_id"]

                for observation in observations

                if observation["used"] == minimum_usage
            ]
        }

    return {

        "highest_observed_candidate_fmax": (
            highest_observed_fmax
        ),

        "baseline_fmax_mhz": baseline_summary[
            "performance"
        ]["achieved_fmax_mhz"],

        "lowest_observed_resource_usage": (
            lowest_observed_resource_usage
        ),

        "candidates_with_available_fmax": len(
            timing_available
        ),

        "candidates_without_available_fmax": (

            len(compared_candidates)

            - len(timing_available)
        ),

        "findings_are_descriptive_only": True,

        "objective_based_ranking_performed": False,

        "final_recommendation_performed": False
    }


def generate_report_limitations(
    statistics,
    candidate_summaries,
    baseline_summary
):

    limitations = [

        "Timing results are post-route estimates, "
        "not physical hardware measurements.",

        "Full timing signoff has not been performed.",

        "Resource reductions do not automatically "
        "establish a superior implementation.",

        "Different RTL parameter values may change "
        "functionality, precision, latency or interfaces.",

        "Observed metric extrema are not final "
        "optimisation recommendations.",

        "Unique configurations may produce identical "
        "hardware implementations.",

        "Artifact integrity has not been "
        "cryptographically verified.",

        "Source file immutability during exploration "
        "has not been independently verified."
    ]

    if baseline_summary["analysis_only"]:

        limitations.append(

            "Physical board constraints were not supplied. "
            "Results are intended for analysis only."
        )

    if statistics["successful_coverage_percent"] < 100:

        limitations.append(

            "Not every generated candidate was "
            "successfully implemented."
        )

    if statistics["iteration_budget_limited"]:

        limitations.append(

            "Candidate selection was restricted "
            "by the iteration budget."
        )

    if statistics["failed_implementations"] > 0:

        limitations.append(

            "Some candidate implementations failed."
        )

    if statistics["failed_comparisons"] > 0:

        limitations.append(

            "Some candidate comparisons failed."
        )

    if any(

        candidate["functional_verification_status"]
        != "PASS"

        for candidate in candidate_summaries
    ):

        limitations.append(

            "Some candidates have not passed "
            "functional verification."
        )

    if any(

        candidate["post_route_functional_verification"]
        != "PASS"

        for candidate in candidate_summaries
    ):

        limitations.append(

            "Post-route functional verification "
            "has not been established for all candidates."
        )

    if any(

        candidate["timing_status"] == "NOT_APPLICABLE"

        for candidate in candidate_summaries
    ):

        limitations.append(

            "Clock timing could not be evaluated "
            "for some candidates."
        )

    return limitations


def generate_exploration_report(
    execution_report=None,
    management_report=None
):

    if execution_report is None:

        execution_report = load_latest_exploration()

    if management_report is None:

        management_report = (
            load_latest_management_report()
        )

    plan = load_preserved_exploration_plan(
        execution_report
    )

    baseline_report = load_baseline_metrics(

        execution_report["baseline_snapshot_id"]
    )

    validate_report_consistency(

        plan,

        execution_report,

        management_report,

        baseline_report
    )

    baseline_summary = extract_baseline_summary(
        baseline_report
    )

    statistics = extract_exploration_statistics(

        plan,

        execution_report,

        management_report
    )

    candidate_summaries = generate_candidate_summaries(

        execution_report,

        management_report
    )

    findings = generate_observed_findings(

        candidate_summaries,

        baseline_summary
    )

    limitations = generate_report_limitations(

        statistics,

        candidate_summaries,

        baseline_summary
    )

    report = {

        "project": "FPGA Optimization Platform",

        "stage": "Design Space Exploration",

        "report_type": (
            "CONSOLIDATED_EXPLORATION_REPORT"
        ),

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": execution_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": execution_report[
            "baseline_snapshot_id"
        ],

        "target": execution_report[
            "target"
        ],

        "optimisation_objective": execution_report[
            "optimisation_objective"
        ],

        "baseline_summary": baseline_summary,

        "exploration_statistics": statistics,

        "requirement_summary": management_report[
            "management_summary"
        ],

        "candidate_summaries": candidate_summaries,

        "observed_findings": findings,

        "limitations": limitations,

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "objective_based_ranking_status": (
            "NOT_PERFORMED"
        ),

        "final_recommendation_status": (
            "NOT_PERFORMED"
        ),

        "report_generation_status": "COMPLETED",

        "run_directory": execution_report[
            "run_directory"
        ]
    }

    return report


def save_exploration_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "consolidated_exploration_report.json"
    )

    latest_report = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "report_generation_status": report[
            "report_generation_status"
        ]
    }

    save_json(

        latest_report,

        EXPLORATION_DIR
        / "latest_exploration_report.json"
    )

    print(
        f"\nConsolidated exploration report saved: "
        f"{report_path}"
    )

    return report_path


def format_fmax(value):

    if value is None:

        return "Not available"

    return f"{value:.3f} MHz"


def print_exploration_report(report):

    statistics = report[
        "exploration_statistics"
    ]

    requirements = report[
        "requirement_summary"
    ]

    baseline = report[
        "baseline_summary"
    ]

    findings = report[
        "observed_findings"
    ]

    print("\n" + "=" * 65)

    print("CONSOLIDATED FPGA EXPLORATION REPORT")

    print("=" * 65)

    print(
        f"\nExploration run: "
        f"{report['exploration_run_id']}"
    )

    print(
        f"Baseline snapshot: "
        f"{report['baseline_snapshot_id']}"
    )

    print(
        f"Target FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{report['optimisation_objective']}"
    )

    print("\n--- BASELINE SUMMARY ---")

    print(
        f"Target frequency: "
        f"{baseline['performance']['target_frequency_mhz']} MHz"
    )

    print(
        f"Baseline Fmax: "
        f"{format_fmax(baseline['performance']['achieved_fmax_mhz'])}"
    )

    print(
        f"Baseline requirement status: "
        f"{baseline['status']['requirement_status']}"
    )

    print("\n--- EXPLORATION STATISTICS ---")

    for key, value in statistics.items():

        label = key.replace("_", " ").title()

        if key.endswith("_percent"):

            print(f"{label}: {value:.2f}%")

        elif key.endswith("_seconds"):

            print(f"{label}: {value:.2f} seconds")

        else:

            print(f"{label}: {value}")

    print("\n--- REQUIREMENT SUMMARY ---")

    print(
        f"Requirements passed: "
        f"{requirements['requirements_passed_count']}"
    )

    print(
        f"Requirements failed: "
        f"{requirements['requirements_failed_count']}"
    )

    print(
        f"Requirements incomplete: "
        f"{requirements['requirements_incomplete_count']}"
    )

    print(
        f"Functionally unverified candidates: "
        f"{requirements['functionally_unverified_count']}"
    )

    print("\n--- CANDIDATE SUMMARY ---")

    for candidate in report[
        "candidate_summaries"
    ]:

        print("\n" + "-" * 50)

        print(
            f"Candidate: {candidate['candidate_id']}"
        )

        print(
            f"Effective parameters: "
            f"{candidate['effective_parameters']}"
        )

        print(
            f"Execution status: "
            f"{candidate['execution_status']}"
        )

        print(
            f"Comparison status: "
            f"{candidate['comparison_status']}"
        )

        print(
            f"Requirement classification: "
            f"{candidate['requirement_classification']}"
        )

        print(
            f"Fmax: "
            f"{format_fmax(candidate.get('achieved_fmax_mhz'))}"
        )

        if candidate["comparison_status"] == "SUCCESS":

            comparison = candidate[
                "comparison_summary"
            ]

            print(
                f"Improved metrics: "
                f"{comparison['improved_metrics']}"
            )

            print(
                f"Degraded metrics: "
                f"{comparison['degraded_metrics']}"
            )

            print(
                f"Unchanged metrics: "
                f"{comparison['unchanged_metrics']}"
            )

            print(
                f"Unavailable metrics: "
                f"{comparison['unavailable_metrics']}"
            )

        print(
            f"Functional verification: "
            f"{candidate['functional_verification_status']}"
        )

        print(
            f"Recommendation status: "
            f"{candidate['recommendation_status']}"
        )

        if candidate["error"]:

            print(
                f"Error: {candidate['error']}"
            )

    print("\n--- OBSERVED FINDINGS ---")

    highest_fmax = findings[
        "highest_observed_candidate_fmax"
    ]

    if highest_fmax is None:

        print("Highest observed candidate Fmax: N/A")

    else:

        print(
            f"Highest observed candidate Fmax: "
            f"{format_fmax(highest_fmax['achieved_fmax_mhz'])}"
        )

        print(
            f"Candidate IDs: "
            f"{highest_fmax['candidate_ids']}"
        )

    print("\nLowest observed physical resource usage:")

    for name, resource in findings[
        "lowest_observed_resource_usage"
    ].items():

        print(
            f"{name}: "
            f"Baseline={resource['baseline_used']}, "
            f"Minimum candidate="
            f"{resource['minimum_candidate_usage']}"
        )

        print(
            f"  Candidates: "
            f"{resource['candidate_ids']}"
        )

    print("\n--- LIMITATIONS ---")

    for index, limitation in enumerate(

        report["limitations"],

        start=1
    ):

        print(f"{index}. {limitation}")

    print("\n" + "=" * 65)

    print(
        f"Report generation: "
        f"{report['report_generation_status']}"
    )

    print("Objective-based ranking: Pending")

    print("Final optimisation recommendation: Pending")

    print("=" * 65)


if __name__ == "__main__":

    report = generate_exploration_report()

    print_exploration_report(report)

    save_exploration_report(report)