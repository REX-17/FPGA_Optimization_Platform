import math

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from optimization.candidate_manager import load_json

from optimization.exploration_engine import save_json

from optimization.pareto_analyzer import (
    load_latest_scoring_report
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"

SCORE_PRECISION = 9


def load_latest_pareto_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_pareto_analysis_report.json"
    )

    report = load_json(
        pointer["report_path"]
    )

    scoring_report = load_latest_scoring_report()

    for field in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if not (
            pointer[field]
            == report[field]
            == scoring_report[field]
        ):

            raise ValueError(
                f"Pareto report mismatch: {field}"
            )

    if report["pareto_analysis_status"] not in [
        "COMPLETED",
        "NO_ANALYZABLE_GROUPS"
    ]:

        raise ValueError(
            "Pareto analysis is incomplete."
        )

    return report


def is_rankable(configuration):

    if not configuration.get(
        "preliminary_ranking_allowed", False
    ):

        return False

    if not configuration.get(
        "objective_ranking_allowed", False
    ):

        return False

    if configuration.get(
        "eligibility_classification"
    ) not in [
        "ELIGIBLE",
        "PROVISIONALLY_ELIGIBLE"
    ]:

        return False

    if configuration.get("pareto_status") not in [
        "PARETO_OPTIMAL",
        "DOMINATED"
    ]:

        return False

    front = configuration.get(
        "pareto_front_number"
    )

    if (
        not isinstance(front, int)
        or isinstance(front, bool)
        or front < 1
    ):

        return False

    score = configuration.get(
        "objective_score"
    )

    if (
        not isinstance(score, (int, float))
        or isinstance(score, bool)
        or not math.isfinite(score)
        or not 0 <= score <= 1
    ):

        return False

    return True


def get_ranking_key(configuration):

    if not is_rankable(configuration):

        raise ValueError(
            "Configuration is not eligible for ranking."
        )

    front = configuration[
        "pareto_front_number"
    ]

    score = round(
        configuration["objective_score"],
        SCORE_PRECISION
    )

    verification_priority = (

        0

        if configuration[
            "functional_verification_status"
        ] == "PASS"

        else 1
    )

    change_count = len(
        configuration.get(
            "configuration_changes", []
        )
    )

    baseline_priority = (

        0

        if configuration["candidate_id"] == "BASELINE"

        else 1
    )

    return (

        front,

        -score,

        verification_priority,

        change_count,

        baseline_priority,

        configuration["candidate_id"]
    )


def get_technical_ranking_key(configuration):

    # Candidate ID is excluded so that technically
    # equivalent ranking positions can be identified.

    return get_ranking_key(configuration)[:-1]


def calculate_baseline_score_difference(
    configuration,
    baseline
):

    if baseline is None:

        return None

    candidate_score = configuration.get(
        "objective_score"
    )

    baseline_score = baseline.get(
        "objective_score"
    )

    if (
        candidate_score is None
        or baseline_score is None
    ):

        return None

    return candidate_score - baseline_score


def create_unranked_configuration(
    configuration,
    reason
):

    result = deepcopy(configuration)

    result.update({

        "rank": None,

        "ranking_position": None,

        "ranking_status": "NOT_RANKED",

        "ranking_reason": reason,

        "tied_rank": False,

        "baseline_objective_score_difference": None,

        "baseline_rank_difference": None,

        "final_recommendation_allowed": False
    })

    return result


def rank_configurations(configurations):

    candidate_ids = [
        configuration["candidate_id"]
        for configuration in configurations
    ]

    if len(candidate_ids) != len(set(candidate_ids)):

        raise ValueError(
            "Duplicate configuration IDs detected."
        )

    rankable = [

        configuration

        for configuration in configurations

        if is_rankable(configuration)
    ]

    ordered = sorted(
        rankable,
        key=get_ranking_key
    )

    baseline = next(

        (

            configuration

            for configuration in ordered

            if configuration["candidate_id"] == "BASELINE"
        ),

        None
    )

    ranked = []

    previous_key = None

    current_rank = None

    for position, configuration in enumerate(
        ordered,
        start=1
    ):

        technical_key = get_technical_ranking_key(
            configuration
        )

        if technical_key != previous_key:

            current_rank = position

        result = deepcopy(configuration)

        result.update({

            "rank": current_rank,

            "ranking_position": position,

            "ranking_status": "RANKED",

            "ranking_reason": (
                "Ranked using Pareto front, objective score, "
                "functional verification and "
                "configuration-change criteria."
            ),

            "tied_rank": False,

            "baseline_objective_score_difference": (
                calculate_baseline_score_difference(
                    configuration,
                    baseline
                )
            ),

            "baseline_rank_difference": None,

            "final_recommendation_allowed": False
        })

        ranked.append(result)

        previous_key = technical_key

    rank_counts = {}

    for configuration in ranked:

        rank = configuration["rank"]

        rank_counts[rank] = (
            rank_counts.get(rank, 0) + 1
        )

    baseline_result = next(

        (

            configuration

            for configuration in ranked

            if configuration["candidate_id"] == "BASELINE"
        ),

        None
    )

    for configuration in ranked:

        configuration["tied_rank"] = (

            rank_counts[configuration["rank"]] > 1
        )

        if baseline_result is not None:

            configuration["baseline_rank_difference"] = (

                baseline_result["rank"]

                - configuration["rank"]
            )

    return ranked


def rank_group(group):

    configurations = group[
        "analyzed_configurations"
    ]

    ranked = []

    unranked = []

    if group["evaluation_scope"] == (
        "CONDITIONAL_ANALYSIS"
    ):

        group_status = "CONDITIONAL_ANALYSIS_ONLY"

        reason = (
            "Mandatory requirements were not "
            "fully evaluated."
        )

    elif group["pareto_analysis_status"] != "COMPLETED":

        group_status = "PARETO_ANALYSIS_UNAVAILABLE"

        reason = (

            group.get("pareto_analysis_reason")

            or "Pareto analysis was not completed."
        )

    else:

        rankable_count = sum(

            is_rankable(configuration)

            for configuration in configurations
        )

        if rankable_count < 2:

            group_status = (
                "INSUFFICIENT_RANKABLE_CONFIGURATIONS"
            )

            reason = (
                "At least two comparable configurations "
                "are required for ranking."
            )

        else:

            group_status = "COMPLETED"

            reason = None

    if group_status == "COMPLETED":

        ranked = rank_configurations(
            configurations
        )

        ranked_ids = {

            configuration["candidate_id"]

            for configuration in ranked
        }

        for configuration in configurations:

            if configuration["candidate_id"] not in ranked_ids:

                unranked.append(

                    create_unranked_configuration(

                        configuration,

                        "Configuration does not satisfy "
                        "ranking requirements."
                    )
                )

    else:

        unranked = [

            create_unranked_configuration(
                configuration,
                reason
            )

            for configuration in configurations
        ]

    baseline = next(

        (

            configuration

            for configuration in ranked

            if configuration["candidate_id"] == "BASELINE"
        ),

        None
    )

    top_ranked = [

        configuration

        for configuration in ranked

        if configuration["rank"] == 1
    ]

    configurations_above_baseline = []

    configurations_below_baseline = []

    configurations_tied_with_baseline = []

    if baseline is not None:

        baseline_rank = baseline["rank"]

        for configuration in ranked:

            candidate_id = configuration["candidate_id"]

            if candidate_id == "BASELINE":

                continue

            if configuration["rank"] < baseline_rank:

                configurations_above_baseline.append(
                    candidate_id
                )

            elif configuration["rank"] > baseline_rank:

                configurations_below_baseline.append(
                    candidate_id
                )

            else:

                configurations_tied_with_baseline.append(
                    candidate_id
                )

    result = deepcopy(group)

    result.update({

        "group_ranking_status": group_status,

        "group_ranking_reason": reason,

        "ranked_configuration_count": len(ranked),

        "unranked_configuration_count": len(unranked),

        "ranked_configurations": ranked,

        "unranked_configurations": unranked,

        "top_ranked_configurations": [

            configuration["candidate_id"]

            for configuration in top_ranked
        ],

        "top_ranked_configuration_count": len(
            top_ranked
        ),

        "top_objective_score": (

            top_ranked[0]["objective_score"]

            if top_ranked

            else None
        ),

        "baseline_rank": (

            baseline["rank"]

            if baseline is not None

            else None
        ),

        "baseline_objective_score": (

            baseline["objective_score"]

            if baseline is not None

            else None
        ),

        "baseline_is_top_ranked": (

            baseline["rank"] == 1

            if baseline is not None

            else None
        ),

        "configurations_above_baseline": (
            configurations_above_baseline
        ),

        "configurations_below_baseline": (
            configurations_below_baseline
        ),

        "configurations_tied_with_baseline": (
            configurations_tied_with_baseline
        ),

        "baseline_comparison_available": (
            baseline is not None
        ),

        "final_recommendation_allowed": False
    })

    return result


def generate_ranking_summary(groups):

    ranked = [

        configuration

        for group in groups

        for configuration in group[
            "ranked_configurations"
        ]
    ]

    unranked = [

        configuration

        for group in groups

        for configuration in group[
            "unranked_configurations"
        ]
    ]

    baseline = next(

        (

            configuration

            for configuration in ranked

            if configuration["candidate_id"] == "BASELINE"
        ),

        None
    )

    return {

        "total_comparison_groups": len(groups),

        "groups_successfully_ranked": sum(

            group["group_ranking_status"]
            == "COMPLETED"

            for group in groups
        ),

        "groups_not_ranked": sum(

            group["group_ranking_status"]
            != "COMPLETED"

            for group in groups
        ),

        "total_processed_configurations": (
            len(ranked) + len(unranked)
        ),

        "total_ranked_configurations": len(ranked),

        "total_unranked_configurations": len(unranked),

        "top_ranked_configuration_count": sum(

            configuration["rank"] == 1

            for configuration in ranked
        ),

        "ranked_pareto_optimal_count": sum(

            configuration["pareto_status"]
            == "PARETO_OPTIMAL"

            for configuration in ranked
        ),

        "ranked_dominated_count": sum(

            configuration["pareto_status"]
            == "DOMINATED"

            for configuration in ranked
        ),

        "ranked_functionally_verified_count": sum(

            configuration["functional_verification_status"]
            == "PASS"

            for configuration in ranked
        ),

        "ranked_functionally_unverified_count": sum(

            configuration["functional_verification_status"]
            != "PASS"

            for configuration in ranked
        ),

        "tied_rank_configuration_count": sum(

            configuration["tied_rank"]

            for configuration in ranked
        ),

        "baseline_ranked": baseline is not None,

        "baseline_rank": (

            baseline["rank"]

            if baseline is not None

            else None
        ),

        "baseline_is_top_ranked": (

            baseline["rank"] == 1

            if baseline is not None

            else None
        ),

        "configurations_ranked_above_baseline": [

            candidate_id

            for group in groups

            for candidate_id in group[
                "configurations_above_baseline"
            ]
        ]
    }


def rank_candidates(pareto_report=None):

    if pareto_report is None:

        pareto_report = load_latest_pareto_report()

    if pareto_report["pareto_analysis_status"] not in [
        "COMPLETED",
        "NO_ANALYZABLE_GROUPS"
    ]:

        raise ValueError(
            "Pareto analysis is incomplete."
        )

    ranked_groups = [

        rank_group(group)

        for group in pareto_report[
            "comparison_groups"
        ]
    ]

    summary = generate_ranking_summary(
        ranked_groups
    )

    if summary["groups_successfully_ranked"] == 0:

        ranking_status = "NO_RANKABLE_GROUPS"

    else:

        ranking_status = "COMPLETED"

    return {

        "project": "FPGA Optimization Platform",

        "stage": "Candidate Ranking",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": pareto_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": pareto_report[
            "baseline_snapshot_id"
        ],

        "target": pareto_report["target"],

        "optimisation_objective": pareto_report[
            "optimisation_objective"
        ],

        "analysis_only": pareto_report[
            "analysis_only"
        ],

        "objective_weights": pareto_report[
            "objective_weights"
        ],

        "metric_definitions": pareto_report[
            "metric_definitions"
        ],

        "ranking_method": (
            "PARETO_PRIORITY_OBJECTIVE_SCORE"
        ),

        "ranking_criteria": [

            "Eligibility filtering",

            "Ascending Pareto front number",

            "Descending objective score",

            "Functional verification preference",

            "Ascending configuration change count",

            "Baseline preference",

            "Deterministic candidate ID ordering"
        ],

        "score_precision": SCORE_PRECISION,

        "ranking_summary": summary,

        "comparison_groups": ranked_groups,

        "excluded_configurations": pareto_report[
            "excluded_configurations"
        ],

        "candidate_ranking_status": ranking_status,

        "recommendation_engine_status": "NOT_PERFORMED",

        "final_recommendation_status": "NOT_PERFORMED",

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "limitations": [

            "Ranking is preliminary and relative to "
            "the explored configurations.",

            "Configurations from different parameter "
            "groups cannot be directly ranked together.",

            "Pareto front priority takes precedence "
            "over weighted objective scores.",

            "Functional verification is used as a "
            "tie-breaking criterion, not proof of "
            "functional equivalence.",

            "Equal ranking criteria produce shared ranks.",

            "Conditional and ineligible configurations "
            "are excluded from ranking.",

            "A higher rank does not establish "
            "deployment readiness.",

            "No final optimisation recommendation "
            "has been generated."
        ],

        "run_directory": pareto_report[
            "run_directory"
        ]
    }


def save_ranking_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "candidate_ranking_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "candidate_ranking_status": report[
            "candidate_ranking_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_candidate_ranking_report.json"
    )

    print(
        f"\nCandidate ranking report saved: {report_path}"
    )

    return report_path


def format_score(value):

    if value is None:

        return "N/A"

    return f"{value:.4f}"


def print_ranking_report(report):

    print("\n" + "=" * 65)

    print("FPGA CANDIDATE RANKING")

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
        f"Ranking method: "
        f"{report['ranking_method']}"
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
            f"Ranking status: "
            f"{group['group_ranking_status']}"
        )

        if group["group_ranking_status"] != "COMPLETED":

            print(
                f"Reason: "
                f"{group['group_ranking_reason']}"
            )

            continue

        print("\n--- RANKED CONFIGURATIONS ---")

        for configuration in group[
            "ranked_configurations"
        ]:

            print(
                f"\nRank {configuration['rank']}: "
                f"{configuration['candidate_id']}"
            )

            print(
                f"Pareto front: "
                f"{configuration['pareto_front_number']}"
            )

            print(
                "Objective score: "
                + format_score(
                    configuration["objective_score"]
                )
            )

            print(
                f"Eligibility: "
                f"{configuration['eligibility_classification']}"
            )

            print(
                f"Functional verification: "
                f"{configuration['functional_verification_status']}"
            )

            print(
                f"Tied rank: "
                f"{configuration['tied_rank']}"
            )

            difference = configuration[
                "baseline_objective_score_difference"
            ]

            if difference is not None:

                print(
                    f"Score difference from baseline: "
                    f"{difference:+.4f}"
                )

        print(
            f"\nTop-ranked configurations: "
            f"{group['top_ranked_configurations']}"
        )

        print(
            f"Baseline rank: "
            f"{group['baseline_rank']}"
        )

        print(
            f"Configurations above baseline: "
            f"{group['configurations_above_baseline']}"
        )

        print(
            f"Unranked configurations: "
            f"{group['unranked_configuration_count']}"
        )

    print("\n--- CANDIDATE RANKING SUMMARY ---")

    for key, value in report[
        "ranking_summary"
    ].items():

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print(
        f"\nCandidate ranking: "
        f"{report['candidate_ranking_status']}"
    )

    print("Intelligent recommendation engine: Pending")

    print("Final optimisation recommendation: Pending")

    print("=" * 65)


if __name__ == "__main__":

    report = rank_candidates()

    print_ranking_report(report)

    save_ranking_report(report)