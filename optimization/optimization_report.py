from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from optimization.candidate_manager import load_json

from optimization.exploration_engine import save_json

from optimization.eligibility_evaluator import (
    load_latest_exploration_report
)

from optimization.metric_normalizer import (
    load_latest_eligibility_report
)

from optimization.objective_scorer import (
    load_latest_normalization_report
)

from optimization.pareto_analyzer import (
    load_latest_scoring_report
)

from optimization.candidate_ranker import (
    load_latest_pareto_report
)

from optimization.recommendation_engine import (
    load_latest_ranking_report
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


REPORT_DEFINITIONS = {

    "eligibility": (
        "eligibility_report.json",
        "eligibility_evaluation_status",
        ["COMPLETED"]
    ),

    "normalization": (
        "normalization_report.json",
        "normalization_status",
        [
            "COMPLETED",
            "NO_NORMALIZABLE_CONFIGURATIONS"
        ]
    ),

    "scoring": (
        "objective_scoring_report.json",
        "objective_based_scoring_status",
        [
            "COMPLETED",
            "NO_SCORABLE_CONFIGURATIONS"
        ]
    ),

    "pareto": (
        "pareto_analysis_report.json",
        "pareto_analysis_status",
        [
            "COMPLETED",
            "NO_ANALYZABLE_GROUPS"
        ]
    ),

    "ranking": (
        "candidate_ranking_report.json",
        "candidate_ranking_status",
        [
            "COMPLETED",
            "NO_RANKABLE_GROUPS"
        ]
    ),

    "recommendation": (
        "recommendation_report.json",
        "recommendation_engine_status",
        [
            "COMPLETED",
            "NO_RECOMMENDATIONS_AVAILABLE"
        ]
    )
}


def load_latest_recommendation_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_recommendation_report.json"
    )

    report = load_json(
        pointer["report_path"]
    )

    ranking_report = load_latest_ranking_report()

    for field in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if not (
            pointer[field]
            == report[field]
            == ranking_report[field]
        ):

            raise ValueError(
                f"Recommendation report mismatch: {field}"
            )

    if report["recommendation_engine_status"] not in [

        "COMPLETED",

        "NO_RECOMMENDATIONS_AVAILABLE"
    ]:

        raise ValueError(
            "Recommendation generation is incomplete."
        )

    return report


def load_optimization_reports():

    return {

        "exploration": (
            load_latest_exploration_report()
        ),

        "eligibility": (
            load_latest_eligibility_report()
        ),

        "normalization": (
            load_latest_normalization_report()
        ),

        "scoring": (
            load_latest_scoring_report()
        ),

        "pareto": (
            load_latest_pareto_report()
        ),

        "ranking": (
            load_latest_ranking_report()
        ),

        "recommendation": (
            load_latest_recommendation_report()
        )
    }


def index_configurations(
    configurations
):

    indexed = {}

    for configuration in configurations:

        candidate_id = configuration[
            "candidate_id"
        ]

        if candidate_id in indexed:

            raise ValueError(
                f"Duplicate configuration ID: "
                f"{candidate_id}"
            )

        indexed[candidate_id] = configuration

    return indexed


def index_groups(report):

    indexed = {}

    for group in report["comparison_groups"]:

        group_id = group["group_id"]

        if group_id in indexed:

            raise ValueError(
                f"Duplicate comparison group: "
                f"{group_id}"
            )

        indexed[group_id] = group

    return indexed


def validate_report_consistency(reports):

    reference = reports["eligibility"]

    run_directory = Path(
        reference["run_directory"]
    ).resolve()

    if not run_directory.is_dir():

        raise ValueError(
            "Exploration run directory is unavailable."
        )

    for name, report in reports.items():

        for field in [

            "exploration_run_id",

            "baseline_snapshot_id",

            "target",

            "optimisation_objective"
        ]:

            if report[field] != reference[field]:

                raise ValueError(
                    f"{name} report mismatch: {field}"
                )

        if Path(
            report["run_directory"]
        ).resolve() != run_directory:

            raise ValueError(
                f"{name} report run directory mismatch."
            )

    for name, definition in (
        REPORT_DEFINITIONS.items()
    ):

        filename, status_field, valid_statuses = (
            definition
        )

        report = reports[name]

        if report[status_field] not in valid_statuses:

            raise ValueError(
                f"{name} report is incomplete."
            )

        report_path = run_directory / filename

        if not report_path.is_file():

            raise ValueError(
                f"Required report is missing: "
                f"{report_path}"
            )

        if load_json(report_path) != report:

            raise ValueError(
                f"Preserved {name} report differs "
                f"from the loaded report."
            )

    eligibility = index_configurations(

        reference["configuration_results"]
    )

    if "BASELINE" not in eligibility:

        raise ValueError(
            "Baseline eligibility result is missing."
        )

    exploration_ids = {

        candidate["candidate_id"]

        for candidate in reports[
            "exploration"
        ]["candidate_summaries"]
    }

    expected_ids = exploration_ids | {"BASELINE"}

    if set(eligibility) != expected_ids:

        raise ValueError(
            "Exploration and eligibility "
            "configuration IDs differ."
        )

    normalized_groups = index_groups(
        reports["normalization"]
    )

    group_ids = set(normalized_groups)

    for name in [

        "scoring",

        "pareto",

        "ranking",

        "recommendation"
    ]:

        indexed = index_groups(
            reports[name]
        )

        if set(indexed) != group_ids:

            raise ValueError(
                f"Comparison groups differ in "
                f"{name} report."
            )

        for group_id, group in indexed.items():

            original = normalized_groups[group_id]

            for field in [

                "group_signature",

                "effective_parameters",

                "contains_baseline"
            ]:

                if group[field] != original[field]:

                    raise ValueError(
                        f"{name} group mismatch: "
                        f"{group_id}, {field}"
                    )

    normalized_ids = set()

    for group in normalized_groups.values():

        group_configurations = index_configurations(

            group["normalized_configurations"]
        )

        if normalized_ids & set(group_configurations):

            raise ValueError(
                "Configuration appears in multiple "
                "comparison groups."
            )

        normalized_ids.update(
            group_configurations
        )

    excluded_ids = {

        item["candidate_id"]

        for item in reports[
            "normalization"
        ]["excluded_configurations"]
    }

    if normalized_ids & excluded_ids:

        raise ValueError(
            "A configuration is both normalized "
            "and excluded."
        )

    if normalized_ids | excluded_ids != set(eligibility):

        raise ValueError(
            "Normalisation does not account for "
            "all evaluated configurations."
        )

    for group_id, group in normalized_groups.items():

        expected = {

            configuration["candidate_id"]

            for configuration in group[
                "normalized_configurations"
            ]
        }

        scoring_group = index_groups(
            reports["scoring"]
        )[group_id]

        pareto_group = index_groups(
            reports["pareto"]
        )[group_id]

        ranking_group = index_groups(
            reports["ranking"]
        )[group_id]

        recommendation_group = index_groups(
            reports["recommendation"]
        )[group_id]

        scoring_ids = set(
            index_configurations(
                scoring_group["scored_configurations"]
            )
        )

        pareto_ids = set(
            index_configurations(
                pareto_group["analyzed_configurations"]
            )
        )

        ranked_ids = set(
            index_configurations(
                ranking_group["ranked_configurations"]
            )
        )

        unranked_ids = set(
            index_configurations(
                ranking_group["unranked_configurations"]
            )
        )

        if ranked_ids & unranked_ids:

            raise ValueError(
                f"Ranking overlap in {group_id}."
            )

        if not (
            expected
            == scoring_ids
            == pareto_ids
            == ranked_ids | unranked_ids
        ):

            raise ValueError(
                f"Configuration mismatch in {group_id}."
            )

        recommendations = list(

            recommendation_group[
                "alternative_recommendations"
            ]
        )

        primary = recommendation_group[
            "primary_recommendation"
        ]

        if primary is not None:

            recommendations.append(primary)

        recommendation_ids = set(
            index_configurations(recommendations)
        )

        allowed_recommendation_ids = set(ranked_ids)

        # Allow only a valid baseline retention fallback
        # when reliable ranking is unavailable.

        if (
            "BASELINE" in unranked_ids
            and ranking_group["group_ranking_status"] != "COMPLETED"
            and group["contains_baseline"]
            and primary is not None
            and primary["candidate_id"] == "BASELINE"
            and primary["recommendation_type"] == "RETAIN_BASELINE"
            and recommendation_group["group_recommendation_status"]
            == "BASELINE_RETENTION_PROPOSED"
        ):

            baseline = eligibility["BASELINE"]

            if (
                baseline["eligibility_classification"] in (
                    "ELIGIBLE",
                    "PROVISIONALLY_ELIGIBLE"
                )
                and baseline["requirement_status"] == "PASS"
                and baseline["timing_status"] == "PASS"
                and baseline["resource_status"] == "PASS"
                and baseline["functional_verification_status"] != "FAIL"
                and primary["rank"] is None
                and primary["objective_score"] is None
            ):

                allowed_recommendation_ids.add("BASELINE")

        if not recommendation_ids.issubset(
            allowed_recommendation_ids
        ):

            raise ValueError(
                f"Invalid unranked configuration recommended "
                f"in {group_id}."
            )

    selection = reports[
        "recommendation"
    ]["primary_selection"]

    selected_id = selection[
        "selected_candidate_id"
    ]

    selected_group_id = selection[
        "selected_group_id"
    ]

    if selected_id is not None:

        recommendation_groups = index_groups(
            reports["recommendation"]
        )

        if selected_group_id not in recommendation_groups:

            raise ValueError(
                "Selected comparison group is invalid."
            )

        primary = recommendation_groups[
            selected_group_id
        ]["primary_recommendation"]

        if (
            primary is None
            or primary["candidate_id"] != selected_id
        ):

            raise ValueError(
                "Primary selection does not match "
                "the recommendation."
            )

    return True


def extract_stage_statuses(reports):

    statuses = {}

    for name, definition in (
        REPORT_DEFINITIONS.items()
    ):

        filename, status_field, _ = definition

        statuses[name] = {

            "status": reports[name][status_field],

            "report_file": filename
        }

    return statuses


def extract_stage_summaries(reports):

    return {

        "eligibility": deepcopy(

            reports["eligibility"][
                "eligibility_summary"
            ]
        ),

        "normalization": deepcopy(

            reports["normalization"][
                "normalization_summary"
            ]
        ),

        "scoring": deepcopy(

            reports["scoring"][
                "scoring_summary"
            ]
        ),

        "pareto": deepcopy(

            reports["pareto"][
                "pareto_summary"
            ]
        ),

        "ranking": deepcopy(

            reports["ranking"][
                "ranking_summary"
            ]
        ),

        "recommendation": deepcopy(

            reports["recommendation"][
                "recommendation_summary"
            ]
        )
    }


def extract_baseline_summary(reports):

    eligibility = index_configurations(

        reports["eligibility"][
            "configuration_results"
        ]
    )

    baseline = eligibility["BASELINE"]

    ranking_summary = reports[
        "ranking"
    ]["ranking_summary"]

    return {

        "baseline_snapshot_id": baseline[
            "baseline_snapshot_id"
        ],

        "eligibility_classification": baseline[
            "eligibility_classification"
        ],

        "eligibility_reasons": baseline[
            "eligibility_reasons"
        ],

        "eligibility_warnings": baseline[
            "eligibility_warnings"
        ],

        "functional_verification_status": baseline[
            "functional_verification_status"
        ],

        "post_route_functional_verification": baseline[
            "post_route_functional_verification"
        ],

        "timing_status": baseline[
            "timing_status"
        ],

        "resource_status": baseline[
            "resource_status"
        ],

        "requirement_status": baseline[
            "requirement_status"
        ],

        "baseline_ranked": ranking_summary[
            "baseline_ranked"
        ],

        "baseline_rank": ranking_summary[
            "baseline_rank"
        ],

        "baseline_is_top_ranked": ranking_summary[
            "baseline_is_top_ranked"
        ],

        "metrics": deepcopy(
            baseline["metrics"]
        )
    }


def create_configuration_summary(
    eligibility,
    normalized=None,
    scored=None,
    pareto=None,
    ranked=None,
    recommendation=None
):

    result = {

        "candidate_id": eligibility[
            "candidate_id"
        ],

        "configuration_type": eligibility[
            "configuration_type"
        ],

        "configuration_report": eligibility.get(
            "configuration_report"
        ),

        "candidate_directory": eligibility.get(
            "candidate_directory"
        ),

        "eligibility_classification": eligibility[
            "eligibility_classification"
        ],

        "eligibility_reasons": eligibility[
            "eligibility_reasons"
        ],

        "eligibility_warnings": eligibility[
            "eligibility_warnings"
        ],

        "timing_status": eligibility[
            "timing_status"
        ],

        "resource_status": eligibility[
            "resource_status"
        ],

        "requirement_status": eligibility[
            "requirement_status"
        ],

        "functional_verification_status": eligibility[
            "functional_verification_status"
        ],

        "post_route_functional_verification": eligibility[
            "post_route_functional_verification"
        ],

        "rtl_parameters_changed": eligibility[
            "rtl_parameters_changed"
        ],

        "configuration_changes": eligibility[
            "configuration_changes"
        ],

        "effective_parameters": eligibility.get(
            "effective_parameters"
        ),

        "raw_metrics": None,

        "normalized_metrics": None,

        "performance_score": None,

        "resource_efficiency_score": None,

        "objective_score": None,

        "score_status": "NOT_EVALUATED",

        "pareto_status": "NOT_EVALUATED",

        "pareto_front_number": None,

        "dominates": [],

        "dominated_by": [],

        "rank": None,

        "ranking_status": "NOT_RANKED",

        "ranking_reason": None,

        "recommendation_type": None,

        "recommendation_status": "NOT_RECOMMENDED",

        "recommendation_reasons": [],

        "recommendation_warnings": [],

        "baseline_comparison": {},

        "verification_requirements": [],

        "error": eligibility.get("error"),

        "final_recommendation_allowed": False
    }

    if normalized is not None:

        for field in [

            "effective_parameters",

            "raw_metrics",

            "normalized_metrics"
        ]:

            result[field] = deepcopy(
                normalized[field]
            )

    if scored is not None:

        for field in [

            "performance_score",

            "resource_efficiency_score",

            "objective_score",

            "score_status",

            "effective_objective_weights",

            "scoring_warnings"
        ]:

            result[field] = deepcopy(
                scored[field]
            )

    if pareto is not None:

        for field in [

            "pareto_status",

            "pareto_front_number",

            "dominates",

            "dominated_by",

            "metric_equivalent_configurations"
        ]:

            result[field] = deepcopy(
                pareto[field]
            )

    if ranked is not None:

        for field in [

            "rank",

            "ranking_status",

            "ranking_reason",

            "tied_rank",

            "baseline_objective_score_difference",

            "baseline_rank_difference"
        ]:

            result[field] = deepcopy(
                ranked[field]
            )

    if recommendation is not None:

        for field in [

            "recommendation_type",

            "recommendation_status",

            "recommendation_reasons",

            "recommendation_warnings",

            "baseline_comparison",

            "baseline_comparison_summary",

            "verification_requirements"
        ]:

            result[field] = deepcopy(
                recommendation[field]
            )

    return result


def consolidate_comparison_groups(reports):

    eligibility = index_configurations(

        reports["eligibility"][
            "configuration_results"
        ]
    )

    normalization_groups = index_groups(
        reports["normalization"]
    )

    scoring_groups = index_groups(
        reports["scoring"]
    )

    pareto_groups = index_groups(
        reports["pareto"]
    )

    ranking_groups = index_groups(
        reports["ranking"]
    )

    recommendation_groups = index_groups(
        reports["recommendation"]
    )

    consolidated = []

    for group_id, normalization in (
        normalization_groups.items()
    ):

        scoring = scoring_groups[group_id]

        pareto = pareto_groups[group_id]

        ranking = ranking_groups[group_id]

        recommendation = recommendation_groups[
            group_id
        ]

        normalized_index = index_configurations(

            normalization[
                "normalized_configurations"
            ]
        )

        scored_index = index_configurations(

            scoring["scored_configurations"]
        )

        pareto_index = index_configurations(

            pareto["analyzed_configurations"]
        )

        ranking_index = index_configurations(

            ranking["ranked_configurations"]

            + ranking["unranked_configurations"]
        )

        recommended = list(

            recommendation[
                "alternative_recommendations"
            ]
        )

        if recommendation[
            "primary_recommendation"
        ] is not None:

            recommended.append(

                recommendation[
                    "primary_recommendation"
                ]
            )

        recommendation_index = (
            index_configurations(recommended)
        )

        configurations = []

        for candidate_id in ranking_index:

            configurations.append(

                create_configuration_summary(

                    eligibility[candidate_id],

                    normalized_index[candidate_id],

                    scored_index[candidate_id],

                    pareto_index[candidate_id],

                    ranking_index[candidate_id],

                    recommendation_index.get(
                        candidate_id
                    )
                )
            )

        consolidated.append({

            "group_id": group_id,

            "group_signature": normalization[
                "group_signature"
            ],

            "effective_parameters": normalization[
                "effective_parameters"
            ],

            "evaluation_scope": normalization[
                "evaluation_scope"
            ],

            "contains_baseline": normalization[
                "contains_baseline"
            ],

            "configuration_count": len(
                configurations
            ),

            "metric_ranges": normalization[
                "metric_ranges"
            ],

            "available_scoring_metrics": normalization[
                "available_scoring_metrics"
            ],

            "category_status": scoring[
                "category_status"
            ],

            "group_scoring_status": scoring[
                "group_scoring_status"
            ],

            "pareto_analysis_status": pareto[
                "pareto_analysis_status"
            ],

            "pareto_fronts": pareto[
                "pareto_fronts"
            ],

            "group_ranking_status": ranking[
                "group_ranking_status"
            ],

            "baseline_rank": ranking[
                "baseline_rank"
            ],

            "top_ranked_configurations": ranking[
                "top_ranked_configurations"
            ],

            "group_recommendation_status": recommendation[
                "group_recommendation_status"
            ],

            "recommendation_reason": recommendation[
                "recommendation_reason"
            ],

            "primary_recommendation": recommendation[
                "primary_recommendation"
            ],

            "alternative_recommendations": recommendation[
                "alternative_recommendations"
            ],

            "configurations": configurations
        })

    return consolidated


def consolidate_excluded_configurations(reports):

    eligibility = index_configurations(

        reports["eligibility"][
            "configuration_results"
        ]
    )

    excluded = []

    for item in reports[
        "normalization"
    ]["excluded_configurations"]:

        candidate_id = item["candidate_id"]

        result = create_configuration_summary(

            eligibility[candidate_id]
        )

        result["exclusion_reason"] = item[
            "reason"
        ]

        excluded.append(result)

    return excluded


def generate_verification_handover(reports):

    recommendation = reports["recommendation"]

    selection = recommendation[
        "primary_selection"
    ]

    eligibility = index_configurations(

        reports["eligibility"][
            "configuration_results"
        ]
    )

    verification_options = []

    for group in recommendation[
        "comparison_groups"
    ]:

        options = list(
            group["alternative_recommendations"]
        )

        primary = group["primary_recommendation"]

        if primary is not None:

            options.insert(0, primary)

        for option in options:

            candidate_id = option["candidate_id"]

            eligibility_result = eligibility[
                candidate_id
            ]

            verification_options.append({

                "candidate_id": candidate_id,

                "group_id": group["group_id"],

                "configuration_type": option[
                    "configuration_type"
                ],

                "recommendation_type": option[
                    "recommendation_type"
                ],

                "effective_parameters": option[
                    "effective_parameters"
                ],

                "rtl_parameters_changed": option[
                    "rtl_parameters_changed"
                ],

                "configuration_report": (
                    eligibility_result.get(
                        "configuration_report"
                    )
                ),

                "candidate_directory": (
                    eligibility_result.get(
                        "candidate_directory"
                    )
                ),

                "expected_raw_metrics": option[
                    "raw_metrics"
                ],

                "verification_requirements": option[
                    "verification_requirements"
                ],

                "user_confirmation_required": True,

                "verification_status": "PENDING"
            })

    if verification_options:

        handover_status = (
            "READY_FOR_USER_SELECTION"
        )

    else:

        handover_status = (
            "NO_VERIFICATION_CANDIDATES"
        )

    return {

        "handover_stage": (
            "Stage 2.10 - Reimplementation "
            "and Verification"
        ),

        "handover_status": handover_status,

        "primary_selection": deepcopy(
            selection
        ),

        "verification_options": verification_options,

        "verification_option_count": len(
            verification_options
        ),

        "baseline_snapshot_id": recommendation[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": recommendation[
            "exploration_run_id"
        ],

        "automatic_execution_allowed": False,

        "final_verification_status": "NOT_PERFORMED",

        "deployment_ready": False
    }


def collect_report_limitations(reports):

    limitations = []

    for report in reports.values():

        for limitation in report.get(
            "limitations", []
        ):

            if limitation not in limitations:

                limitations.append(limitation)

    additional_limitations = [

        "The consolidated report preserves "
        "previous analytical results and does "
        "not independently rerun FPGA tools.",

        "Successful report generation does not "
        "imply that a suitable optimisation exists.",

        "Verification handover options require "
        "user confirmation before execution."
    ]

    for limitation in additional_limitations:

        if limitation not in limitations:

            limitations.append(limitation)

    return limitations


def generate_optimization_report(reports=None):

    if reports is None:

        reports = load_optimization_reports()

    validate_report_consistency(reports)

    exploration = reports["exploration"]

    recommendation = reports["recommendation"]

    groups = consolidate_comparison_groups(
        reports
    )

    excluded = consolidate_excluded_configurations(
        reports
    )

    handover = generate_verification_handover(
        reports
    )

    summaries = extract_stage_summaries(
        reports
    )

    configuration_count = (

        sum(

            group["configuration_count"]

            for group in groups
        )

        + len(excluded)
    )

    expected_count = summaries[
        "eligibility"
    ]["total_evaluated_configurations"]

    if configuration_count != expected_count:

        raise ValueError(
            "Consolidated configuration count mismatch."
        )

    return {

        "project": "FPGA Optimization Platform",

        "stage": "Intelligent Optimisation",

        "report_type": (
            "CONSOLIDATED_OPTIMIZATION_REPORT"
        ),

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": recommendation[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": recommendation[
            "baseline_snapshot_id"
        ],

        "target": recommendation[
            "target"
        ],

        "optimisation_objective": recommendation[
            "optimisation_objective"
        ],

        "analysis_only": recommendation[
            "analysis_only"
        ],

        "objective_weights": recommendation[
            "objective_weights"
        ],

        "optimization_method": (
            "EXPLAINABLE_MULTI_OBJECTIVE_SELECTION"
        ),

        "exploration_statistics": deepcopy(

            exploration["exploration_statistics"]
        ),

        "baseline_summary": extract_baseline_summary(
            reports
        ),

        "stage_statuses": extract_stage_statuses(
            reports
        ),

        "stage_summaries": summaries,

        "metric_definitions": deepcopy(

            reports["normalization"][
                "metric_definitions"
            ]
        ),

        "ranking_criteria": deepcopy(

            reports["ranking"][
                "ranking_criteria"
            ]
        ),

        "comparison_groups": groups,

        "excluded_configurations": excluded,

        "total_reported_configurations": (
            configuration_count
        ),

        "primary_selection": deepcopy(

            recommendation["primary_selection"]
        ),

        "verification_handover": handover,

        "report_consistency_status": "PASSED",

        "optimization_report_status": "COMPLETED",

        "recommendation_engine_status": recommendation[
            "recommendation_engine_status"
        ],

        "final_recommendation_status": recommendation[
            "final_recommendation_status"
        ],

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "deployment_ready": False,

        "limitations": collect_report_limitations(
            reports
        ),

        "run_directory": recommendation[
            "run_directory"
        ]
    }


def save_optimization_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "consolidated_optimization_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "optimization_report_status": report[
            "optimization_report_status"
        ],

        "final_recommendation_status": report[
            "final_recommendation_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_optimization_report.json"
    )

    print(
        f"\nOptimisation report saved: {report_path}"
    )

    return report_path


def format_score(value):

    if value is None:

        return "N/A"

    return f"{value:.4f}"


def print_optimization_report(report):

    print("\n" + "=" * 70)

    print("CONSOLIDATED FPGA OPTIMISATION REPORT")

    print("=" * 70)

    print(
        f"\nTarget FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{report['optimisation_objective']}"
    )

    print(
        f"Baseline snapshot: "
        f"{report['baseline_snapshot_id']}"
    )

    print(
        f"Exploration run: "
        f"{report['exploration_run_id']}"
    )

    print("\n--- OPTIMISATION PIPELINE STATUS ---")

    for stage, information in (
        report["stage_statuses"].items()
    ):

        print(
            f"{stage.title()}: "
            f"{information['status']}"
        )

    print("\n--- BASELINE SUMMARY ---")

    baseline = report["baseline_summary"]

    for field in [

        "eligibility_classification",

        "timing_status",

        "resource_status",

        "requirement_status",

        "functional_verification_status",

        "baseline_rank"
    ]:

        label = field.replace(
            "_", " "
        ).title()

        print(
            f"{label}: {baseline[field]}"
        )

    print("\n--- COMPARISON GROUPS ---")

    for group in report["comparison_groups"]:

        print("\n" + "-" * 65)

        print(
            f"Group: {group['group_id']}"
        )

        print(
            f"Effective parameters: "
            f"{group['effective_parameters']}"
        )

        print(
            f"Configurations: "
            f"{group['configuration_count']}"
        )

        print(
            f"Ranking status: "
            f"{group['group_ranking_status']}"
        )

        for configuration in group[
            "configurations"
        ]:

            print(
                f"\nConfiguration: "
                f"{configuration['candidate_id']}"
            )

            print(
                f"  Eligibility: "
                f"{configuration['eligibility_classification']}"
            )

            print(
                f"  Objective score: "
                f"{format_score(configuration['objective_score'])}"
            )

            print(
                f"  Pareto front: "
                f"{configuration['pareto_front_number']}"
            )

            print(
                f"  Rank: "
                f"{configuration['rank']}"
            )

            print(
                f"  Recommendation: "
                f"{configuration['recommendation_status']}"
            )

        print(
            f"\nGroup recommendation: "
            f"{group['group_recommendation_status']}"
        )

        print(
            f"Reason: "
            f"{group['recommendation_reason']}"
        )

    print("\n--- EXCLUDED CONFIGURATIONS ---")

    excluded = report[
        "excluded_configurations"
    ]

    if not excluded:

        print("None")

    for configuration in excluded:

        print(
            f"\n{configuration['candidate_id']}: "
            f"{configuration['exclusion_reason']}"
        )

        for reason in configuration[
            "eligibility_reasons"
        ]:

            print(f"  - {reason}")

    print("\n--- PRIMARY SELECTION ---")

    selection = report["primary_selection"]

    for key, value in selection.items():

        label = key.replace(
            "_", " "
        ).title()

        print(f"{label}: {value}")

    print("\n--- VERIFICATION HANDOVER ---")

    handover = report["verification_handover"]

    print(
        f"Handover status: "
        f"{handover['handover_status']}"
    )

    print(
        f"Verification options: "
        f"{handover['verification_option_count']}"
    )

    for option in handover[
        "verification_options"
    ]:

        print(
            f"  - {option['candidate_id']} "
            f"({option['recommendation_type']})"
        )

    print("\n--- FINAL REPORT STATUS ---")

    print(
        f"Total reported configurations: "
        f"{report['total_reported_configurations']}"
    )

    print(
        f"Report consistency: "
        f"{report['report_consistency_status']}"
    )

    print(
        f"Optimisation report: "
        f"{report['optimization_report_status']}"
    )

    print(
        f"Recommendation engine: "
        f"{report['recommendation_engine_status']}"
    )

    print(
        f"Final recommendation: "
        f"{report['final_recommendation_status']}"
    )

    print("Deployment ready: False")

    print("=" * 70)


if __name__ == "__main__":

    report = generate_optimization_report()

    print_optimization_report(report)

    save_optimization_report(report)