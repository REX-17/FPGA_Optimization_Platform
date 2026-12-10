import math

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from optimization.candidate_manager import load_json

from optimization.exploration_engine import save_json

from optimization.metric_normalizer import (
    load_latest_eligibility_report
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


OBJECTIVE_WEIGHTS = {

    "PERFORMANCE": {

        "performance": 0.8,

        "resource": 0.2
    },

    "AREA": {

        "performance": 0.2,

        "resource": 0.8
    },

    "BALANCED": {

        "performance": 0.5,

        "resource": 0.5
    }
}


def load_latest_normalization_report():

    pointer = load_json(

        EXPLORATION_DIR
        / "latest_normalization_report.json"
    )

    report = load_json(
        pointer["report_path"]
    )

    eligibility_report = (
        load_latest_eligibility_report()
    )

    for field in [

        "exploration_run_id",

        "baseline_snapshot_id"
    ]:

        if not (

            pointer[field]

            == report[field]

            == eligibility_report[field]
        ):

            raise ValueError(
                f"Normalisation report mismatch: {field}"
            )

    if report["normalization_status"] not in [

        "COMPLETED",

        "NO_NORMALIZABLE_CONFIGURATIONS"
    ]:

        raise ValueError(
            "Normalisation report is incomplete."
        )

    return report


def get_objective_weights(objective):

    objective = objective.strip().upper()

    if objective not in OBJECTIVE_WEIGHTS:

        raise ValueError(
            f"Unsupported optimisation objective: "
            f"{objective}"
        )

    return deepcopy(
        OBJECTIVE_WEIGHTS[objective]
    )


def validate_normalized_value(value):

    return (

        isinstance(value, (int, float))

        and not isinstance(value, bool)

        and math.isfinite(value)

        and 0.0 <= value <= 1.0
    )


def calculate_category_score(
    scoring_metrics,
    metric_names
):

    if not metric_names:

        return None

    values = []

    for name in metric_names:

        value = scoring_metrics.get(name)

        if not validate_normalized_value(value):

            raise ValueError(
                f"Invalid normalised metric: {name}"
            )

        values.append(value)

    return sum(values) / len(values)


def calculate_objective_score(
    performance_score,
    resource_score,
    weights
):

    for score in [
        performance_score,
        resource_score
    ]:

        if (
            score is not None
            and not validate_normalized_value(score)
        ):

            raise ValueError(
                "Category score must be between 0 and 1."
            )

    if not all(

        validate_normalized_value(
            weights.get(name)
        )

        for name in [
            "performance",
            "resource"
        ]
    ):

        raise ValueError(
            "Invalid objective weights."
        )

    if not math.isclose(

        weights["performance"]
        + weights["resource"],

        1.0,

        abs_tol=1e-9
    ):

        raise ValueError(
            "Objective weights must sum to 1."
        )

    # Both categories unavailable.

    if (
        performance_score is None
        and resource_score is None
    ):

        return {

            "objective_score": None,

            "effective_weights": {

                "performance": 0.0,

                "resource": 0.0
            },

            "score_status": "NOT_AVAILABLE"
        }

    # Performance category unavailable
    # or non-discriminating.

    if performance_score is None:

        return {

            "objective_score": resource_score,

            "effective_weights": {

                "performance": 0.0,

                "resource": 1.0
            },

            "score_status": "RESOURCE_ONLY"
        }

    # Resource category unavailable
    # or non-discriminating.

    if resource_score is None:

        return {

            "objective_score": performance_score,

            "effective_weights": {

                "performance": 1.0,

                "resource": 0.0
            },

            "score_status": "PERFORMANCE_ONLY"
        }

    objective_score = (

        weights["performance"]
        * performance_score

        + weights["resource"]
        * resource_score
    )

    return {

        "objective_score": objective_score,

        "effective_weights": deepcopy(weights),

        "score_status": "WEIGHTED_SCORE"
    }


def identify_category_status(
    group,
    definitions,
    category
):

    ranges = group["metric_ranges"]

    relevant_metrics = [

        name

        for name, definition in definitions.items()

        if (

            definition["category"] == category

            and definition["scoring_metric"]
        )
    ]

    variable_metrics = [

        name

        for name in relevant_metrics

        if ranges[name]["range_status"] == "VARIABLE"
    ]

    constant_metrics = [

        name

        for name in relevant_metrics

        if ranges[name]["range_status"] == "CONSTANT"
    ]

    missing_metrics = [

        name

        for name in relevant_metrics

        if ranges[name]["range_status"] in [

            "UNAVAILABLE",

            "PARTIAL"
        ]
    ]

    if variable_metrics:

        status = "DISCRIMINATING"

    elif constant_metrics:

        status = "NON_DISCRIMINATING"

    else:

        status = "UNAVAILABLE"

    return {

        "category_status": status,

        "variable_metrics": variable_metrics,

        "constant_metrics": constant_metrics,

        "missing_metrics": missing_metrics
    }


def score_configuration(
    configuration,
    group,
    weights,
    category_status
):

    result = deepcopy(configuration)

    scoring_metrics = configuration[
        "scoring_metrics"
    ]

    performance_metrics = group[
        "performance_scoring_metrics"
    ]

    resource_metrics = group[
        "resource_scoring_metrics"
    ]

    performance_score = calculate_category_score(

        scoring_metrics,

        performance_metrics
    )

    resource_score = calculate_category_score(

        scoring_metrics,

        resource_metrics
    )

    objective_result = calculate_objective_score(

        performance_score,

        resource_score,

        weights
    )

    warnings = []

    performance_status = category_status[
        "performance"
    ]["category_status"]

    resource_status = category_status[
        "resource"
    ]["category_status"]

    if performance_status == "UNAVAILABLE":

        warnings.append(
            "Performance scoring metrics are unavailable."
        )

    elif performance_status == "NON_DISCRIMINATING":

        warnings.append(
            "Performance metrics do not distinguish "
            "configurations in this group."
        )

    if resource_status == "UNAVAILABLE":

        warnings.append(
            "Resource scoring metrics are unavailable."
        )

    elif resource_status == "NON_DISCRIMINATING":

        warnings.append(
            "Resource metrics do not distinguish "
            "configurations in this group."
        )

    if objective_result["score_status"] in [

        "RESOURCE_ONLY",

        "PERFORMANCE_ONLY"
    ]:

        warnings.append(
            "Objective weights were redistributed "
            "to the available discriminating category."
        )

    if category_status["resource"]["missing_metrics"]:

        warnings.append(
            "Some resource metrics were excluded "
            "because comparable values were unavailable."
        )

    if configuration["rtl_parameters_changed"]:

        warnings.append(
            "RTL parameters differ from the baseline. "
            "Scores are valid only within this parameter group."
        )

    if (
        configuration["functional_verification_status"]
        != "PASS"
    ):

        warnings.append(
            "Functional verification remains pending."
        )

    ranking_allowed = (

        configuration["preliminary_ranking_allowed"]

        and group["evaluation_scope"]
        == "PRELIMINARY_RANKING"

        and group["configuration_count"] >= 2

        and objective_result["objective_score"]
        is not None

        and performance_status != "UNAVAILABLE"

        and resource_status != "UNAVAILABLE"
    )

    result.update({

        "performance_score": performance_score,

        "resource_efficiency_score": resource_score,

        "objective_score": objective_result[
            "objective_score"
        ],

        "objective_score_percent": (

            objective_result["objective_score"] * 100

            if objective_result["objective_score"]
            is not None

            else None
        ),

        "requested_objective_weights": deepcopy(
            weights
        ),

        "effective_objective_weights": objective_result[
            "effective_weights"
        ],

        "score_status": objective_result[
            "score_status"
        ],

        "performance_metrics_used": performance_metrics,

        "resource_metrics_used": resource_metrics,

        "objective_ranking_allowed": ranking_allowed,

        "final_recommendation_allowed": False,

        "scoring_warnings": warnings
    })

    return result


def score_group(
    group,
    definitions,
    weights
):

    category_status = {

        "performance": identify_category_status(

            group,

            definitions,

            "PERFORMANCE"
        ),

        "resource": identify_category_status(

            group,

            definitions,

            "RESOURCE"
        )
    }

    scored_configurations = [

        score_configuration(

            configuration,

            group,

            weights,

            category_status
        )

        for configuration in group[
            "normalized_configurations"
        ]
    ]

    rankable_configurations = [

        configuration["candidate_id"]

        for configuration in scored_configurations

        if configuration["objective_ranking_allowed"]
    ]

    if group["evaluation_scope"] == (
        "CONDITIONAL_ANALYSIS"
    ):

        group_status = "CONDITIONAL_ANALYSIS_ONLY"

    elif group["configuration_count"] < 2:

        group_status = "SINGLE_CONFIGURATION"

    elif not group["available_scoring_metrics"]:

        group_status = "NO_DISCRIMINATING_METRICS"

    elif not rankable_configurations:

        group_status = "INCOMPLETE_OBJECTIVE_METRICS"

    else:

        group_status = "READY_FOR_RANKING"

    return {

        "group_id": group["group_id"],

        "group_signature": group[
            "group_signature"
        ],

        "effective_parameters": group[
            "effective_parameters"
        ],

        "evaluation_scope": group[
            "evaluation_scope"
        ],

        "contains_baseline": group[
            "contains_baseline"
        ],

        "configuration_count": group[
            "configuration_count"
        ],

        "metric_ranges": group[
            "metric_ranges"
        ],

        "category_status": category_status,

        "requested_objective_weights": deepcopy(
            weights
        ),

        "available_scoring_metrics": group[
            "available_scoring_metrics"
        ],

        "scored_configurations": scored_configurations,

        "rankable_configurations": (
            rankable_configurations
        ),

        "rankable_configuration_count": len(
            rankable_configurations
        ),

        "group_scoring_status": group_status
    }


def generate_scoring_summary(groups):

    configurations = [

        configuration

        for group in groups

        for configuration in group[
            "scored_configurations"
        ]
    ]

    return {

        "total_comparison_groups": len(groups),

        "total_processed_configurations": len(
            configurations
        ),

        "configurations_with_objective_scores": sum(

            configuration["objective_score"]
            is not None

            for configuration in configurations
        ),

        "configurations_without_objective_scores": sum(

            configuration["objective_score"]
            is None

            for configuration in configurations
        ),

        "weighted_score_count": sum(

            configuration["score_status"]
            == "WEIGHTED_SCORE"

            for configuration in configurations
        ),

        "performance_only_score_count": sum(

            configuration["score_status"]
            == "PERFORMANCE_ONLY"

            for configuration in configurations
        ),

        "resource_only_score_count": sum(

            configuration["score_status"]
            == "RESOURCE_ONLY"

            for configuration in configurations
        ),

        "groups_ready_for_ranking": sum(

            group["group_scoring_status"]
            == "READY_FOR_RANKING"

            for group in groups
        ),

        "conditional_analysis_groups": sum(

            group["group_scoring_status"]
            == "CONDITIONAL_ANALYSIS_ONLY"

            for group in groups
        ),

        "rankable_configuration_count": sum(

            configuration["objective_ranking_allowed"]

            for configuration in configurations
        )
    }


def score_objectives(normalization_report=None):

    if normalization_report is None:

        normalization_report = (
            load_latest_normalization_report()
        )

    if normalization_report[
        "normalization_status"
    ] not in [

        "COMPLETED",

        "NO_NORMALIZABLE_CONFIGURATIONS"
    ]:

        raise ValueError(
            "Normalisation is incomplete."
        )

    objective = normalization_report[
        "optimisation_objective"
    ]

    weights = get_objective_weights(
        objective
    )

    definitions = normalization_report[
        "metric_definitions"
    ]

    scored_groups = [

        score_group(

            group,

            definitions,

            weights
        )

        for group in normalization_report[
            "comparison_groups"
        ]
    ]

    summary = generate_scoring_summary(
        scored_groups
    )

    if not scored_groups:

        scoring_status = "NO_SCORABLE_CONFIGURATIONS"

    else:

        scoring_status = "COMPLETED"

    return {

        "project": "FPGA Optimization Platform",

        "stage": "Objective-Based Scoring",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": normalization_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": normalization_report[
            "baseline_snapshot_id"
        ],

        "target": normalization_report[
            "target"
        ],

        "optimisation_objective": objective,

        "analysis_only": normalization_report[
            "analysis_only"
        ],

        "scoring_method": "WEIGHTED_SUM",

        "objective_weights": weights,

        "metric_definitions": definitions,

        "scoring_summary": summary,

        "comparison_groups": scored_groups,

        "excluded_configurations": normalization_report[
            "excluded_configurations"
        ],

        "objective_based_scoring_status": scoring_status,

        "pareto_analysis_status": "NOT_PERFORMED",

        "candidate_ranking_status": "NOT_PERFORMED",

        "final_recommendation_status": "NOT_PERFORMED",

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "limitations": [

            "Objective weights are configurable "
            "heuristic preferences.",

            "Resource metrics receive equal weight "
            "within the resource category.",

            "Resource efficiency is not a direct "
            "measurement of physical silicon area.",

            "Constant metrics do not distinguish "
            "configurations.",

            "Single-category scores are descriptive "
            "when another category is unavailable.",

            "Conditional configurations cannot "
            "participate in objective ranking.",

            "Scores are relative to their comparison "
            "groups and cannot be compared across groups.",

            "A high objective score does not establish "
            "functional correctness or equivalence."
        ],

        "run_directory": normalization_report[
            "run_directory"
        ]
    }


def save_scoring_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "objective_scoring_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "objective_based_scoring_status": report[
            "objective_based_scoring_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_objective_scoring_report.json"
    )

    print(
        f"\nObjective scoring report saved: {report_path}"
    )

    return report_path


def format_score(value):

    if value is None:

        return "N/A"

    return f"{value:.4f}"


def print_scoring_report(report):

    print("\n" + "=" * 65)

    print("FPGA OBJECTIVE-BASED SCORING")

    print("=" * 65)

    print(
        f"\nTarget FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{report['optimisation_objective']}"
    )

    weights = report["objective_weights"]

    print(
        f"Performance weight: "
        f"{weights['performance'] * 100:.1f}%"
    )

    print(
        f"Resource efficiency weight: "
        f"{weights['resource'] * 100:.1f}%"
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
            f"Evaluation scope: "
            f"{group['evaluation_scope']}"
        )

        for configuration in group[
            "scored_configurations"
        ]:

            print(
                f"\nConfiguration: "
                f"{configuration['candidate_id']}"
            )

            print(
                "Performance score: "
                + format_score(
                    configuration["performance_score"]
                )
            )

            print(
                "Resource efficiency score: "
                + format_score(
                    configuration[
                        "resource_efficiency_score"
                    ]
                )
            )

            print(
                "Objective score: "
                + format_score(
                    configuration["objective_score"]
                )
            )

            print(
                f"Score status: "
                f"{configuration['score_status']}"
            )

            print(
                f"Ranking allowed: "
                f"{configuration['objective_ranking_allowed']}"
            )

            for warning in configuration[
                "scoring_warnings"
            ]:

                print(f"Warning: {warning}")

        print(
            f"\nGroup scoring status: "
            f"{group['group_scoring_status']}"
        )

    print("\n--- OBJECTIVE SCORING SUMMARY ---")

    for key, value in report[
        "scoring_summary"
    ].items():

        label = key.replace(
            "_", " "
        ).title()

        print(f"{label}: {value}")

    print(
        f"\nObjective-based scoring: "
        f"{report['objective_based_scoring_status']}"
    )

    print("Pareto analysis: Pending")

    print("Candidate ranking: Pending")

    print("Final optimisation recommendation: Pending")

    print("=" * 65)


if __name__ == "__main__":

    report = score_objectives()

    print_scoring_report(report)

    save_scoring_report(report)