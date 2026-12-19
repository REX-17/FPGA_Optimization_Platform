import math

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from optimization.candidate_manager import load_json

from optimization.exploration_engine import save_json

from optimization.candidate_ranker import (
    load_latest_pareto_report
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"

TOLERANCE = 1e-9


def load_latest_ranking_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_candidate_ranking_report.json"
    )

    report = load_json(
        pointer["report_path"]
    )

    pareto_report = load_latest_pareto_report()

    for field in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if not (
            pointer[field]
            == report[field]
            == pareto_report[field]
        ):

            raise ValueError(
                f"Ranking report mismatch: {field}"
            )

    if report["candidate_ranking_status"] not in [
        "COMPLETED",
        "NO_RANKABLE_GROUPS"
    ]:

        raise ValueError(
            "Candidate ranking is incomplete."
        )

    return report


def is_valid_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def compare_raw_metrics(
    candidate,
    baseline,
    definitions
):

    candidate_metrics = candidate["raw_metrics"]

    baseline_metrics = baseline["raw_metrics"]

    comparisons = {}

    for name, definition in definitions.items():

        candidate_value = candidate_metrics.get(name)

        baseline_value = baseline_metrics.get(name)

        result = {
            "baseline_value": baseline_value,
            "candidate_value": candidate_value,
            "unit": definition["unit"],
            "scoring_metric": definition["scoring_metric"],
            "absolute_change": None,
            "percentage_improvement": None,
            "comparison_status": "NOT_AVAILABLE"
        }

        if not (
            is_valid_number(candidate_value)
            and is_valid_number(baseline_value)
        ):

            comparisons[name] = result

            continue

        change = candidate_value - baseline_value

        improvement = (
            change
            if definition["higher_is_better"]
            else -change
        )

        result["absolute_change"] = change

        if math.isclose(
            candidate_value,
            baseline_value,
            rel_tol=TOLERANCE,
            abs_tol=TOLERANCE
        ):

            status = "UNCHANGED"

        elif improvement > 0:

            status = "IMPROVED"

        else:

            status = "DEGRADED"

        if (
            abs(baseline_value) > TOLERANCE
            and name != "timing_margin_ns"
        ):

            result["percentage_improvement"] = (
                improvement
                / abs(baseline_value)
                * 100
            )

        result["comparison_status"] = status

        comparisons[name] = result

    return comparisons


def summarize_metric_comparison(comparisons):

    summary = {
        "improved_metrics": [],
        "degraded_metrics": [],
        "unchanged_metrics": [],
        "unavailable_metrics": [],
        "improved_scoring_metrics": [],
        "degraded_scoring_metrics": []
    }

    status_mapping = {
        "IMPROVED": "improved_metrics",
        "DEGRADED": "degraded_metrics",
        "UNCHANGED": "unchanged_metrics",
        "NOT_AVAILABLE": "unavailable_metrics"
    }

    for name, comparison in comparisons.items():

        status = comparison["comparison_status"]

        summary[status_mapping[status]].append(name)

        if comparison["scoring_metric"]:

            if status == "IMPROVED":

                summary[
                    "improved_scoring_metrics"
                ].append(name)

            elif status == "DEGRADED":

                summary[
                    "degraded_scoring_metrics"
                ].append(name)

    return summary


def identify_technical_advantage(
    candidate,
    baseline,
    comparison_summary
):

    if not comparison_summary[
        "improved_scoring_metrics"
    ]:

        return False

    candidate_front = candidate[
        "pareto_front_number"
    ]

    baseline_front = baseline[
        "pareto_front_number"
    ]

    candidate_score = candidate[
        "objective_score"
    ]

    baseline_score = baseline[
        "objective_score"
    ]

    if candidate_front < baseline_front:

        return True

    if (
        candidate_front == baseline_front
        and candidate_score
        > baseline_score + TOLERANCE
    ):

        return True

    return False


def generate_verification_requirements(
    configuration,
    analysis_only
):

    requirements = [

        "Reimplement the selected configuration.",

        "Confirm that the reported timing and "
        "resource results are reproducible.",

        "Re-evaluate all mandatory timing and "
        "resource constraints.",

        "Perform functional verification using "
        "an appropriate self-checking testbench.",

        "Confirm functional equivalence or "
        "compliance with the intended specification."
    ]

    if configuration["rtl_parameters_changed"]:

        requirements.append(

            "Validate the changed RTL parameters "
            "against the intended functionality, "
            "interface, precision and latency."
        )

    if (
        configuration["functional_verification_status"]
        != "PASS"
    ):

        requirements.append(

            "Resolve the pending RTL functional "
            "verification status."
        )

    if analysis_only:

        requirements.append(

            "Provide valid board-specific constraints "
            "before generating a deployable bitstream."
        )

    return requirements


def create_recommendation(
    configuration,
    recommendation_type,
    reasons,
    analysis_only,
    baseline=None,
    definitions=None
):

    comparisons = {}

    comparison_summary = None

    if (
        baseline is not None
        and definitions is not None
        and configuration["candidate_id"] != "BASELINE"
    ):

        comparisons = compare_raw_metrics(

            configuration,

            baseline,

            definitions
        )

        comparison_summary = (
            summarize_metric_comparison(
                comparisons
            )
        )

    warnings = list(
        configuration.get(
            "scoring_warnings", []
        )
    )

    if configuration["rtl_parameters_changed"]:

        warnings.append(

            "This configuration changes RTL "
            "parameters and is not automatically "
            "functionally equivalent to the baseline."
        )

    if (
        comparison_summary is not None
        and comparison_summary["degraded_metrics"]
    ):

        warnings.append(

            "The configuration improves some metrics "
            "but degrades others."
        )

    if (
        comparison_summary is not None
        and comparison_summary["unavailable_metrics"]
    ):

        warnings.append(

            "Some baseline comparisons could not "
            "be performed."
        )

    if analysis_only:

        warnings.append(

            "The implementation is analysis-only "
            "and is not ready for board deployment."
        )

    return {

        "candidate_id": configuration[
            "candidate_id"
        ],

        "configuration_type": configuration[
            "configuration_type"
        ],

        "recommendation_type": recommendation_type,

        "recommendation_status": (
            "PROVISIONAL_PENDING_VERIFICATION"
        ),

        "rank": configuration["rank"],

        "pareto_front_number": configuration[
            "pareto_front_number"
        ],

        "pareto_status": configuration[
            "pareto_status"
        ],

        "objective_score": configuration[
            "objective_score"
        ],

        "performance_score": configuration[
            "performance_score"
        ],

        "resource_efficiency_score": configuration[
            "resource_efficiency_score"
        ],

        "eligibility_classification": configuration[
            "eligibility_classification"
        ],

        "functional_verification_status": configuration[
            "functional_verification_status"
        ],

        "effective_parameters": deepcopy(
            configuration["effective_parameters"]
        ),

        "rtl_parameters_changed": configuration[
            "rtl_parameters_changed"
        ],

        "configuration_changes": deepcopy(
            configuration["configuration_changes"]
        ),

        "raw_metrics": deepcopy(
            configuration["raw_metrics"]
        ),

        "baseline_comparison": comparisons,

        "baseline_comparison_summary": (
            comparison_summary
        ),

        "recommendation_reasons": reasons,

        "recommendation_warnings": list(
            dict.fromkeys(warnings)
        ),

        "verification_requirements": (
            generate_verification_requirements(

                configuration,

                analysis_only
            )
        ),

        "final_recommendation_allowed": False,

        "deployment_ready": False
    }


def recommend_group(
    group,
    definitions,
    analysis_only
):

    result = {

        "group_id": group["group_id"],

        "group_signature": group[
            "group_signature"
        ],

        "effective_parameters": deepcopy(
            group["effective_parameters"]
        ),

        "contains_baseline": group[
            "contains_baseline"
        ],

        "group_ranking_status": group[
            "group_ranking_status"
        ],

        "group_recommendation_status": (
            "NOT_EVALUATED"
        ),

        "recommendation_reason": None,

        "primary_recommendation": None,

        "alternative_recommendations": [],

        "final_recommendation_allowed": False
    }


        # Retain an eligible baseline when ranking cannot
    # distinguish the available configurations.

    if group["group_ranking_status"] != "COMPLETED":

        baseline = next(
            (
                configuration
                for configuration in group["unranked_configurations"]
                if configuration["candidate_id"] == "BASELINE"
            ),
            None
        )

        if (
            baseline is not None
            and group["contains_baseline"]
           and baseline["eligibility_classification"] in (
                "ELIGIBLE",
            "PROVISIONALLY_ELIGIBLE"
            )
            and baseline["preliminary_ranking_allowed"] is True
            and baseline["functional_verification_status"] != "FAIL"
            and baseline["rank"] is None
            and baseline["objective_score"] is None
        ):

            reasons = [
                "The baseline satisfies all mandatory "
                "implementation requirements.",

                "No reliable ranking could be established "
                "for the available configurations.",

                "Retaining the baseline avoids unsupported "
                "claims of optimisation improvement.",

                "The baseline requires final verification."
            ]

            result["primary_recommendation"] = (
                create_recommendation(
                    baseline,
                    "RETAIN_BASELINE",
                    reasons,
                    analysis_only
                )
            )

            result["group_recommendation_status"] = (
                "BASELINE_RETENTION_PROPOSED"
            )

            result["recommendation_reason"] = reasons[0]

            return result

    if group["group_ranking_status"] != "COMPLETED":

        result["group_recommendation_status"] = (
            "NO_RECOMMENDATION"
        )

        result["recommendation_reason"] = (

            group.get("group_ranking_reason")

            or "No reliable candidate ranking exists."
        )

        return result

    ranked = group["ranked_configurations"]

    if not ranked:

        result["group_recommendation_status"] = (
            "NO_RECOMMENDATION"
        )

        result["recommendation_reason"] = (
            "No ranked configurations are available."
        )

        return result

    baseline = next(

        (
            configuration

            for configuration in ranked

            if configuration["candidate_id"]
            == "BASELINE"
        ),

        None
    )

    top_ranked = [

        configuration

        for configuration in ranked

        if configuration["rank"] == 1
    ]

    if not top_ranked:

        raise ValueError(
            "Ranked group does not contain Rank 1."
        )

    # CASE 1:
    # The baseline participates in the ranking.

    if baseline is not None:

        preferred_candidates = []

        for candidate in top_ranked:

            if candidate["candidate_id"] == "BASELINE":

                continue

            comparisons = compare_raw_metrics(

                candidate,

                baseline,

                definitions
            )

            comparison_summary = (
                summarize_metric_comparison(
                    comparisons
                )
            )

            if identify_technical_advantage(

                candidate,

                baseline,

                comparison_summary
            ):

                preferred_candidates.append(
                    candidate
                )

        # Retain the baseline if no top-ranked
        # candidate demonstrates technical advantage.

        if not preferred_candidates:

            reasons = [

                "No top-ranked candidate demonstrates "
                "a sufficient technical advantage "
                "over the baseline.",

                "Retaining the baseline avoids "
                "unnecessary configuration changes."
            ]

            result["primary_recommendation"] = (
                create_recommendation(

                    baseline,

                    "RETAIN_BASELINE",

                    reasons,

                    analysis_only
                )
            )

            result["group_recommendation_status"] = (
                "BASELINE_RETENTION_PROPOSED"
            )

            result["recommendation_reason"] = (
                reasons[0]
            )

            return result

        # Select the highest-ranked technically
        # preferable candidate.

        selected = preferred_candidates[0]

        reasons = [

            "The candidate demonstrates a technical "
            "advantage over the baseline.",

            "The candidate satisfies preliminary "
            "ranking requirements.",

            "The candidate belongs to the highest "
            "ranked Pareto and objective-score tier."
        ]

        result["primary_recommendation"] = (
            create_recommendation(

                selected,

                "OPTIMIZED_CANDIDATE",

                reasons,

                analysis_only,

                baseline,

                definitions
            )
        )

        for alternative in preferred_candidates[1:]:

            result["alternative_recommendations"].append(

                create_recommendation(

                    alternative,

                    "EQUALLY_RANKED_ALTERNATIVE",

                    [

                        "The candidate shares the "
                        "highest ranking position.",

                        "The candidate demonstrates "
                        "a technical advantage "
                        "over the baseline."
                    ],

                    analysis_only,

                    baseline,

                    definitions
                )
            )

        result["group_recommendation_status"] = (
            "OPTIMIZED_CANDIDATE_PROPOSED"
        )

        result["recommendation_reason"] = reasons[0]

        return result

    # CASE 2:
    # No ranked baseline is present in this group.

    selected = top_ranked[0]

    if selected["rtl_parameters_changed"]:

        recommendation_type = (
            "PARAMETER_DESIGN_ALTERNATIVE"
        )

        group_status = (
            "PARAMETER_ALTERNATIVE_PROPOSED"
        )

        reasons = [

            "The configuration is highest-ranked "
            "within its RTL parameter group.",

            "The configuration represents a "
            "separate parameterized design alternative.",

            "Direct superiority over the original "
            "baseline has not been established."
        ]

    else:

        recommendation_type = (
            "CANDIDATE_WITHOUT_RANKED_BASELINE"
        )

        group_status = (
            "BASELINE_COMPARISON_UNAVAILABLE"
        )

        reasons = [

            "The configuration is highest-ranked "
            "within its comparison group.",

            "The original baseline was not available "
            "for ranking in this group.",

            "Improvement over the baseline cannot "
            "be established from ranking alone."
        ]

    result["primary_recommendation"] = (
        create_recommendation(

            selected,

            recommendation_type,

            reasons,

            analysis_only
        )
    )

    for alternative in top_ranked[1:]:

        result["alternative_recommendations"].append(

            create_recommendation(

                alternative,

                "EQUALLY_RANKED_ALTERNATIVE",

                [

                    "The configuration shares the "
                    "highest rank within its group.",

                    "Additional verification and "
                    "user selection are required."
                ],

                analysis_only
            )
        )

    result["group_recommendation_status"] = (
        group_status
    )

    result["recommendation_reason"] = reasons[0]

    return result


def generate_recommendation_summary(groups):

    primary = [

        group["primary_recommendation"]

        for group in groups

        if group["primary_recommendation"] is not None
    ]

    return {

        "total_comparison_groups": len(groups),

        "groups_with_recommendations": len(primary),

        "groups_without_recommendations": (
            len(groups) - len(primary)
        ),

        "optimized_candidate_count": sum(

            recommendation["recommendation_type"]
            == "OPTIMIZED_CANDIDATE"

            for recommendation in primary
        ),

        "baseline_retention_count": sum(

            recommendation["recommendation_type"]
            == "RETAIN_BASELINE"

            for recommendation in primary
        ),

        "parameter_alternative_count": sum(

            recommendation["recommendation_type"]
            == "PARAMETER_DESIGN_ALTERNATIVE"

            for recommendation in primary
        ),

        "candidates_without_ranked_baseline": sum(

            recommendation["recommendation_type"]
            == "CANDIDATE_WITHOUT_RANKED_BASELINE"

            for recommendation in primary
        ),

        "alternative_recommendation_count": sum(

            len(group["alternative_recommendations"])

            for group in groups
        ),

        "provisional_recommendation_count": (

            len(primary)

            + sum(

                len(group["alternative_recommendations"])

                for group in groups
            )
        ),

        "final_verified_recommendation_count": 0
    }


def determine_primary_selection(groups):

    baseline_group = next(

        (

            group

            for group in groups

            if group["contains_baseline"]
        ),

        None
    )

    if baseline_group is not None:

        recommendation = baseline_group[
            "primary_recommendation"
        ]

        if recommendation is not None:

            return {

                "selection_status": (
                    "PROVISIONAL_SELECTION_AVAILABLE"
                ),

                "selected_group_id": baseline_group[
                    "group_id"
                ],

                "selected_candidate_id": recommendation[
                    "candidate_id"
                ],

                "selected_recommendation_type": recommendation[
                    "recommendation_type"
                ],

                "selection_reason": (

                    "The selection belongs to the "
                    "original baseline comparison group."
                ),

                "user_confirmation_required": True,

                "verification_required": True
            }

    alternatives_available = any(

        group["primary_recommendation"] is not None

        for group in groups
    )

    if alternatives_available:

        status = "USER_SELECTION_REQUIRED"

        reason = (

            "Design alternatives exist, but no "
            "reliable primary selection can be "
            "established in the baseline group."
        )

    else:

        status = "NO_SELECTION_AVAILABLE"

        reason = (

            "No configuration satisfies the "
            "recommendation requirements."
        )

    return {

        "selection_status": status,

        "selected_group_id": None,

        "selected_candidate_id": None,

        "selected_recommendation_type": None,

        "selection_reason": reason,

        "user_confirmation_required": (
            alternatives_available
        ),

        "verification_required": (
            alternatives_available
        )
    }


def generate_recommendations(
    ranking_report=None
):

    if ranking_report is None:

        ranking_report = (
            load_latest_ranking_report()
        )

    if ranking_report["candidate_ranking_status"] not in [

        "COMPLETED",

        "NO_RANKABLE_GROUPS"
    ]:

        raise ValueError(
            "Candidate ranking is incomplete."
        )

    definitions = ranking_report[
        "metric_definitions"
    ]

    analysis_only = ranking_report[
        "analysis_only"
    ]

    recommendation_groups = [

        recommend_group(

            group,

            definitions,

            analysis_only
        )

        for group in ranking_report[
            "comparison_groups"
        ]
    ]

    summary = generate_recommendation_summary(
        recommendation_groups
    )

    primary_selection = determine_primary_selection(
        recommendation_groups
    )

    if summary["groups_with_recommendations"] == 0:

        engine_status = (
            "NO_RECOMMENDATIONS_AVAILABLE"
        )

    else:

        engine_status = "COMPLETED"

    return {

        "project": "FPGA Optimization Platform",

        "stage": "Intelligent Recommendation Engine",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": ranking_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": ranking_report[
            "baseline_snapshot_id"
        ],

        "target": ranking_report["target"],

        "optimisation_objective": ranking_report[
            "optimisation_objective"
        ],

        "analysis_only": analysis_only,

        "objective_weights": ranking_report[
            "objective_weights"
        ],

        "recommendation_method": (
            "EXPLAINABLE_RULE_BASED_SELECTION"
        ),

        "recommendation_summary": summary,

        "primary_selection": primary_selection,

        "comparison_groups": recommendation_groups,

        "excluded_configurations": ranking_report[
            "excluded_configurations"
        ],

        "recommendation_engine_status": engine_status,

        "final_recommendation_status": (
            "PENDING_VERIFICATION"

            if summary["groups_with_recommendations"] > 0

            else "NOT_AVAILABLE"
        ),

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "deployment_ready": False,

        "limitations": [

            "Recommendations are relative to the "
            "explored configurations.",

            "Ranking tie-breakers alone do not "
            "establish technical improvement.",

            "Different RTL parameter groups "
            "are not directly compared.",

            "The primary selection requires "
            "user confirmation.",

            "Resource efficiency is not a direct "
            "physical silicon area measurement.",

            "All proposed configurations require "
            "appropriate final verification.",

            "No final verified recommendation "
            "is generated at this stage."
        ],

        "run_directory": ranking_report[
            "run_directory"
        ]
    }


def save_recommendation_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "recommendation_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "recommendation_engine_status": report[
            "recommendation_engine_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_recommendation_report.json"
    )

    print(
        f"\nRecommendation report saved: {report_path}"
    )

    return report_path


def print_recommendation_report(report):

    print("\n" + "=" * 65)

    print("FPGA INTELLIGENT RECOMMENDATION ENGINE")

    print("=" * 65)

    print(
        f"\nTarget FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{report['optimisation_objective']}"
    )

    for group in report["comparison_groups"]:

        print("\n" + "-" * 60)

        print(
            f"Comparison group: {group['group_id']}"
        )

        print(
            f"Effective parameters: "
            f"{group['effective_parameters']}"
        )

        print(
            f"Recommendation status: "
            f"{group['group_recommendation_status']}"
        )

        recommendation = group[
            "primary_recommendation"
        ]

        if recommendation is None:

            print(
                f"Reason: "
                f"{group['recommendation_reason']}"
            )

            continue

        print(
            f"\nRecommended configuration: "
            f"{recommendation['candidate_id']}"
        )

        print(
            f"Recommendation type: "
            f"{recommendation['recommendation_type']}"
        )

        print(
            f"Rank: {recommendation['rank']}"
        )

        objective_score = recommendation["objective_score"]

        formatted_score = (
            "N/A"
            if objective_score is None
            else f"{objective_score:.4f}"
        )

        print(f"Objective score: {formatted_score}")

        print("\nRecommendation reasons:")

        for reason in recommendation[
            "recommendation_reasons"
        ]:

            print(f"  - {reason}")

        comparisons = recommendation[
            "baseline_comparison"
        ]

        if comparisons:

            print("\nComparison against baseline:")

            for name, comparison in comparisons.items():

                print(
                    f"  {name}: "
                    f"{comparison['baseline_value']} -> "
                    f"{comparison['candidate_value']} "
                    f"{comparison['unit']} "
                    f"({comparison['comparison_status']})"
                )

        if recommendation["recommendation_warnings"]:

            print("\nWarnings:")

            for warning in recommendation[
                "recommendation_warnings"
            ]:

                print(f"  - {warning}")

        print("\nVerification requirements:")

        for requirement in recommendation[
            "verification_requirements"
        ]:

            print(f"  - {requirement}")

        alternatives = group[
            "alternative_recommendations"
        ]

        if alternatives:

            print("\nEqually ranked alternatives:")

            for alternative in alternatives:

                print(
                    f"  - {alternative['candidate_id']}"
                )

    print("\n--- PRIMARY SELECTION ---")

    for key, value in report[
        "primary_selection"
    ].items():

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print("\n--- RECOMMENDATION SUMMARY ---")

    for key, value in report[
        "recommendation_summary"
    ].items():

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print(
        f"\nRecommendation engine: "
        f"{report['recommendation_engine_status']}"
    )

    print(
        f"Final recommendation: "
        f"{report['final_recommendation_status']}"
    )

    print("Deployment ready: False")

    print("=" * 65)


if __name__ == "__main__":

    report = generate_recommendations()

    print_recommendation_report(report)

    save_recommendation_report(report)