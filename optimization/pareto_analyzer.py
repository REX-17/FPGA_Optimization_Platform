import math

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from optimization.candidate_manager import load_json

from optimization.exploration_engine import save_json

from optimization.objective_scorer import (
    load_latest_normalization_report,
    validate_normalized_value
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"

TOLERANCE = 1e-9


def load_latest_scoring_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_objective_scoring_report.json"
    )

    report = load_json(
        pointer["report_path"]
    )

    normalization_report = (
        load_latest_normalization_report()
    )

    for field in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if not (
            pointer[field]
            == report[field]
            == normalization_report[field]
        ):

            raise ValueError(
                f"Objective scoring report mismatch: {field}"
            )

    if report["objective_based_scoring_status"] not in [
        "COMPLETED",
        "NO_SCORABLE_CONFIGURATIONS"
    ]:

        raise ValueError(
            "Objective scoring is incomplete."
        )

    return report


def dominates(
    metrics_a,
    metrics_b,
    metric_names,
    tolerance=TOLERANCE
):

    if not metric_names:

        return False

    if not math.isfinite(tolerance) or tolerance < 0:

        raise ValueError(
            "Invalid Pareto comparison tolerance."
        )

    strictly_better = False

    for name in metric_names:

        value_a = metrics_a.get(name)

        value_b = metrics_b.get(name)

        if not (
            validate_normalized_value(value_a)
            and validate_normalized_value(value_b)
        ):

            raise ValueError(
                f"Invalid Pareto metric: {name}"
            )

        # A is worse in at least one metric.

        if value_a < value_b - tolerance:

            return False

        # A is better in at least one metric.

        if value_a > value_b + tolerance:

            strictly_better = True

    return strictly_better


def equivalent_metrics(
    metrics_a,
    metrics_b,
    metric_names,
    tolerance=TOLERANCE
):

    if not metric_names:

        return False

    for name in metric_names:

        value_a = metrics_a.get(name)

        value_b = metrics_b.get(name)

        if not (
            validate_normalized_value(value_a)
            and validate_normalized_value(value_b)
        ):

            return False

        if abs(value_a - value_b) > tolerance:

            return False

    return True


def build_dominance_relationships(
    configurations,
    metric_names
):

    relationships = {}

    for configuration in configurations:

        candidate_id = configuration["candidate_id"]

        if candidate_id in relationships:

            raise ValueError(
                f"Duplicate configuration: {candidate_id}"
            )

        relationships[candidate_id] = {
            "dominates": [],
            "dominated_by": [],
            "metric_equivalent_configurations": []
        }

    for index, configuration_a in enumerate(
        configurations
    ):

        id_a = configuration_a["candidate_id"]

        metrics_a = configuration_a["scoring_metrics"]

        for configuration_b in configurations[index + 1:]:

            id_b = configuration_b["candidate_id"]

            metrics_b = configuration_b["scoring_metrics"]

            if dominates(
                metrics_a,
                metrics_b,
                metric_names
            ):

                relationships[id_a]["dominates"].append(
                    id_b
                )

                relationships[id_b]["dominated_by"].append(
                    id_a
                )

            elif dominates(
                metrics_b,
                metrics_a,
                metric_names
            ):

                relationships[id_b]["dominates"].append(
                    id_a
                )

                relationships[id_a]["dominated_by"].append(
                    id_b
                )

            elif equivalent_metrics(
                metrics_a,
                metrics_b,
                metric_names
            ):

                relationships[id_a][
                    "metric_equivalent_configurations"
                ].append(id_b)

                relationships[id_b][
                    "metric_equivalent_configurations"
                ].append(id_a)

    return relationships


def calculate_pareto_fronts(relationships):

    remaining = set(relationships)

    fronts = []

    front_number = 1

    while remaining:

        current_front = sorted(

            candidate_id

            for candidate_id in remaining

            if not (

                set(
                    relationships[candidate_id][
                        "dominated_by"
                    ]
                )

                & remaining
            )
        )

        if not current_front:

            raise RuntimeError(
                "Cyclic dominance relationships detected. "
                "Pareto fronts could not be resolved."
            )

        fronts.append({

            "front_number": front_number,

            "configuration_ids": current_front,

            "configuration_count": len(current_front)
        })

        remaining.difference_update(
            current_front
        )

        front_number += 1

    return fronts


def create_unanalysed_configuration(
    configuration,
    reason
):

    result = deepcopy(configuration)

    result.update({

        "pareto_status": "NOT_EVALUATED",

        "pareto_optimal": None,

        "pareto_front_number": None,

        "dominates": [],

        "dominated_by": [],

        "dominated_configuration_count": None,

        "dominating_configuration_count": None,

        "metric_equivalent_configurations": [],

        "pareto_analysis_reason": reason,

        "final_recommendation_allowed": False
    })

    return result


def analyze_group(group):

    configurations = group[
        "scored_configurations"
    ]

    metric_names = group[
        "available_scoring_metrics"
    ]

    rankable = [

        configuration

        for configuration in configurations

        if configuration["objective_ranking_allowed"]
    ]

    if group["evaluation_scope"] == (
        "CONDITIONAL_ANALYSIS"
    ):

        analysis_status = "CONDITIONAL_ANALYSIS_ONLY"

        reason = (
            "Mandatory requirements were not fully evaluated."
        )

    elif len(configurations) < 2:

        analysis_status = "SINGLE_CONFIGURATION"

        reason = (
            "At least two comparable configurations "
            "are required."
        )

    elif not metric_names:

        analysis_status = "NO_DISCRIMINATING_METRICS"

        reason = (
            "No variable and fully available scoring "
            "metrics exist."
        )

    elif len(rankable) < 2:

        analysis_status = "INSUFFICIENT_RANKABLE_CONFIGURATIONS"

        reason = (
            "Fewer than two configurations are eligible "
            "for objective ranking."
        )

    else:

        analysis_status = "COMPLETED"

        reason = None

    fronts = []

    pareto_optimal_ids = []

    dominated_ids = []

    analyzed_configurations = []

    if analysis_status != "COMPLETED":

        analyzed_configurations = [

            create_unanalysed_configuration(
                configuration,
                reason
            )

            for configuration in configurations
        ]

    else:

        relationships = (
            build_dominance_relationships(
                rankable,
                metric_names
            )
        )

        fronts = calculate_pareto_fronts(
            relationships
        )

        front_lookup = {}

        for front in fronts:

            for candidate_id in front[
                "configuration_ids"
            ]:

                front_lookup[candidate_id] = front[
                    "front_number"
                ]

        pareto_optimal_ids = fronts[0][
            "configuration_ids"
        ]

        dominated_ids = sorted(

            candidate_id

            for candidate_id in relationships

            if front_lookup[candidate_id] > 1
        )

        for configuration in configurations:

            candidate_id = configuration[
                "candidate_id"
            ]

            if candidate_id not in relationships:

                result = create_unanalysed_configuration(

                    configuration,

                    "Configuration is not eligible "
                    "for objective ranking."
                )

                analyzed_configurations.append(
                    result
                )

                continue

            relationship = relationships[
                candidate_id
            ]

            front_number = front_lookup[
                candidate_id
            ]

            pareto_optimal = front_number == 1

            result = deepcopy(configuration)

            result.update({

                "pareto_status": (

                    "PARETO_OPTIMAL"

                    if pareto_optimal

                    else "DOMINATED"
                ),

                "pareto_optimal": pareto_optimal,

                "pareto_front_number": front_number,

                "dominates": relationship[
                    "dominates"
                ],

                "dominated_by": relationship[
                    "dominated_by"
                ],

                "dominated_configuration_count": len(
                    relationship["dominates"]
                ),

                "dominating_configuration_count": len(
                    relationship["dominated_by"]
                ),

                "metric_equivalent_configurations": (
                    relationship[
                        "metric_equivalent_configurations"
                    ]
                ),

                "pareto_analysis_reason": (

                    "No analyzed configuration dominates "
                    "this configuration."

                    if pareto_optimal

                    else "At least one analyzed configuration "
                         "dominates this configuration."
                ),

                "final_recommendation_allowed": False
            })

            analyzed_configurations.append(
                result
            )

    baseline_result = next(

        (

            configuration

            for configuration in analyzed_configurations

            if configuration["candidate_id"] == "BASELINE"
        ),

        None
    )

    baseline_pareto_status = (

        baseline_result["pareto_status"]

        if baseline_result is not None

        else "NOT_IN_GROUP"
    )

    result = deepcopy(group)

    result.update({

        "pareto_metrics_used": metric_names,

        "pareto_analysis_method": (
            "NON_DOMINATED_SORTING"
        ),

        "pareto_analysis_status": analysis_status,

        "pareto_analysis_reason": reason,

        "pareto_fronts": fronts,

        "total_pareto_fronts": len(fronts),

        "pareto_optimal_configurations": (
            pareto_optimal_ids
        ),

        "pareto_optimal_count": len(
            pareto_optimal_ids
        ),

        "dominated_configurations": dominated_ids,

        "dominated_configuration_count": len(
            dominated_ids
        ),

        "baseline_pareto_status": baseline_pareto_status,

        "analyzed_configurations": (
            analyzed_configurations
        )
    })

    return result


def generate_pareto_summary(groups):

    configurations = [

        configuration

        for group in groups

        for configuration in group[
            "analyzed_configurations"
        ]
    ]

    return {

        "total_comparison_groups": len(groups),

        "groups_analyzed": sum(

            group["pareto_analysis_status"]
            == "COMPLETED"

            for group in groups
        ),

        "groups_not_analyzed": sum(

            group["pareto_analysis_status"]
            != "COMPLETED"

            for group in groups
        ),

        "total_processed_configurations": len(
            configurations
        ),

        "pareto_optimal_count": sum(

            configuration["pareto_status"]
            == "PARETO_OPTIMAL"

            for configuration in configurations
        ),

        "dominated_configuration_count": sum(

            configuration["pareto_status"]
            == "DOMINATED"

            for configuration in configurations
        ),

        "unevaluated_configuration_count": sum(

            configuration["pareto_status"]
            == "NOT_EVALUATED"

            for configuration in configurations
        ),

        "baseline_is_pareto_optimal": any(

            configuration["candidate_id"] == "BASELINE"

            and configuration["pareto_optimal"] is True

            for configuration in configurations
        ),

        "baseline_is_dominated": any(

            configuration["candidate_id"] == "BASELINE"

            and configuration["pareto_status"]
            == "DOMINATED"

            for configuration in configurations
        )
    }


def analyze_pareto(scoring_report=None):

    if scoring_report is None:

        scoring_report = (
            load_latest_scoring_report()
        )

    if scoring_report[
        "objective_based_scoring_status"
    ] not in [

        "COMPLETED",

        "NO_SCORABLE_CONFIGURATIONS"
    ]:

        raise ValueError(
            "Objective scoring is incomplete."
        )

    analyzed_groups = [

        analyze_group(group)

        for group in scoring_report[
            "comparison_groups"
        ]
    ]

    summary = generate_pareto_summary(
        analyzed_groups
    )

    if summary["groups_analyzed"] == 0:

        analysis_status = "NO_ANALYZABLE_GROUPS"

    else:

        analysis_status = "COMPLETED"

    return {

        "project": "FPGA Optimization Platform",

        "stage": "Pareto Analysis",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": scoring_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": scoring_report[
            "baseline_snapshot_id"
        ],

        "target": scoring_report["target"],

        "optimisation_objective": scoring_report[
            "optimisation_objective"
        ],

        "analysis_only": scoring_report[
            "analysis_only"
        ],

        "objective_weights": scoring_report[
            "objective_weights"
        ],

        "metric_definitions": scoring_report[
            "metric_definitions"
        ],

        "pareto_analysis_method": (
            "NON_DOMINATED_SORTING"
        ),

        "comparison_tolerance": TOLERANCE,

        "objective_weights_used_for_dominance": False,

        "pareto_summary": summary,

        "comparison_groups": analyzed_groups,

        "excluded_configurations": scoring_report[
            "excluded_configurations"
        ],

        "pareto_analysis_status": analysis_status,

        "candidate_ranking_status": "NOT_PERFORMED",

        "final_recommendation_status": "NOT_PERFORMED",

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "limitations": [

            "Pareto optimality is relative to the "
            "explored configurations.",

            "Dominance is evaluated using individual "
            "normalized scoring metrics.",

            "Constant and partially available metrics "
            "are excluded from dominance evaluation.",

            "Configurations with different RTL parameter "
            "values are not directly compared.",

            "Conditional and ineligible configurations "
            "are excluded from Pareto ranking.",

            "Equivalent metric values do not establish "
            "identical hardware implementations.",

            "Pareto optimality does not establish "
            "functional correctness or equivalence.",

            "Pareto analysis does not constitute "
            "a final optimisation recommendation."
        ],

        "run_directory": scoring_report[
            "run_directory"
        ]
    }


def save_pareto_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "pareto_analysis_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "pareto_analysis_status": report[
            "pareto_analysis_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_pareto_analysis_report.json"
    )

    print(
        f"\nPareto analysis report saved: {report_path}"
    )

    return report_path


def print_pareto_report(report):

    print("\n" + "=" * 65)

    print("FPGA PARETO ANALYSIS")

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
        f"Analysis method: "
        f"{report['pareto_analysis_method']}"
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
            f"Metrics considered: "
            f"{group['pareto_metrics_used']}"
        )

        print(
            f"Analysis status: "
            f"{group['pareto_analysis_status']}"
        )

        if group["pareto_analysis_status"] != "COMPLETED":

            print(
                f"Reason: "
                f"{group['pareto_analysis_reason']}"
            )

            continue

        print("\nPareto fronts:")

        for front in group["pareto_fronts"]:

            print(
                f"  Front {front['front_number']}: "
                f"{front['configuration_ids']}"
            )

        for configuration in group[
            "analyzed_configurations"
        ]:

            print(
                f"\nConfiguration: "
                f"{configuration['candidate_id']}"
            )

            print(
                f"Pareto status: "
                f"{configuration['pareto_status']}"
            )

            print(
                f"Pareto front: "
                f"{configuration['pareto_front_number']}"
            )

            print(
                f"Dominates: "
                f"{configuration['dominates']}"
            )

            print(
                f"Dominated by: "
                f"{configuration['dominated_by']}"
            )

            print(
                f"Metric-equivalent configurations: "
                f"{configuration['metric_equivalent_configurations']}"
            )

        print(
            f"\nBaseline Pareto status: "
            f"{group['baseline_pareto_status']}"
        )

    print("\n--- PARETO ANALYSIS SUMMARY ---")

    for key, value in report[
        "pareto_summary"
    ].items():

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print(
        f"\nPareto analysis: "
        f"{report['pareto_analysis_status']}"
    )

    print("Candidate ranking: Pending")

    print("Final optimisation recommendation: Pending")

    print("=" * 65)


if __name__ == "__main__":

    report = analyze_pareto()

    print_pareto_report(report)

    save_pareto_report(report)