import json
import math
import hashlib

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from optimization.candidate_manager import load_json

from optimization.exploration_engine import save_json

from optimization.eligibility_evaluator import (
    load_latest_exploration_report
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


RESOURCE_DEFINITIONS = {

    "ECP5": {

        "logic_utilization": "TRELLIS_COMB",

        "ff_utilization": "TRELLIS_FF",

        "dsp_multiplier_utilization": "MULT18X18D",

        "dsp_alu_utilization": "ALU54B",

        "bram_utilization": "DP16KD"
    },

    "ICE40": {

        "logic_utilization": "ICESTORM_LC",

        "dsp_utilization": "SB_MAC16",

        "bram_utilization": "ICESTORM_RAM"
    }
}


def load_latest_eligibility_report():

    pointer = load_json(

        EXPLORATION_DIR
        / "latest_eligibility_report.json"
    )

    report = load_json(
        pointer["report_path"]
    )

    exploration_report = (
        load_latest_exploration_report()
    )

    for field in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if not (
            pointer[field]
            == report[field]
            == exploration_report[field]
        ):

            raise ValueError(
                f"Eligibility report mismatch: {field}"
            )

    if (
        report["eligibility_evaluation_status"]
        != "COMPLETED"
    ):

        raise ValueError(
            "Eligibility evaluation is incomplete."
        )

    return report


def is_valid_number(value):

    return (

        isinstance(value, (int, float))

        and not isinstance(value, bool)

        and math.isfinite(value)
    )


def normalize_metric(
    value,
    minimum,
    maximum,
    higher_is_better=True
):

    if not all(

        is_valid_number(item)

        for item in [
            value,
            minimum,
            maximum
        ]
    ):

        return None

    if maximum < minimum:

        raise ValueError(
            "Invalid normalisation range."
        )

    if value < minimum or value > maximum:

        raise ValueError(
            "Metric value is outside its normalisation range."
        )

    if math.isclose(

        maximum,

        minimum,

        rel_tol=1e-9,

        abs_tol=1e-12
    ):

        return 0.5

    if higher_is_better:

        normalized = (

            (value - minimum)

            / (maximum - minimum)
        )

    else:

        normalized = (

            (maximum - value)

            / (maximum - minimum)
        )

    return max(
        0.0,
        min(1.0, normalized)
    )


def get_metric_definitions(family):

    family = family.upper()

    if family not in RESOURCE_DEFINITIONS:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    definitions = {

        "achieved_fmax_mhz": {

            "category": "PERFORMANCE",

            "unit": "MHz",

            "higher_is_better": True,

            "scoring_metric": True
        },

        "minimum_clock_period_ns": {

            "category": "PERFORMANCE",

            "unit": "ns",

            "higher_is_better": False,

            "scoring_metric": False
        },

        "timing_margin_ns": {

            "category": "PERFORMANCE",

            "unit": "ns",

            "higher_is_better": True,

            "scoring_metric": False
        }
    }

    for metric_name, native_resource in (
        RESOURCE_DEFINITIONS[family].items()
    ):

        definitions[metric_name] = {

            "category": "RESOURCE",

            "unit": "%",

            "higher_is_better": False,

            "native_resource": native_resource,

            "scoring_metric": True
        }

    return definitions


def get_resource_utilization(
    metrics,
    resource_name
):

    resources = metrics[
        "physical_resources"
    ]["native_utilization"]

    resource = resources.get(
        resource_name
    )

    if resource is None:

        return None

    used = resource.get("used")

    available = resource.get("available")

    if not (
        is_valid_number(used)
        and is_valid_number(available)
    ):

        return None

    if available <= 0 or used < 0:

        return None

    return (used / available) * 100


def extract_raw_metrics(
    metrics,
    definitions
):

    performance = metrics["performance"]

    raw_metrics = {}

    for metric_name, definition in (
        definitions.items()
    ):

        if definition["category"] == "PERFORMANCE":

            value = performance.get(
                metric_name
            )

            if not is_valid_number(value):

                value = None

            elif metric_name in [

                "achieved_fmax_mhz",

                "minimum_clock_period_ns"
            ] and value <= 0:

                value = None

        else:

            value = get_resource_utilization(

                metrics,

                definition["native_resource"]
            )

        raw_metrics[metric_name] = value

    return raw_metrics


def resolve_baseline_parameters(
    eligibility_report
):

    baseline = next(

        (

            result

            for result in eligibility_report[
                "configuration_results"
            ]

            if result["candidate_id"] == "BASELINE"
        ),

        None
    )

    if baseline is None:

        raise ValueError(
            "Baseline configuration is missing."
        )

    snapshot_id = eligibility_report[
        "baseline_snapshot_id"
    ]

    parameter_report_path = (

        OUTPUT_DIR

        / "baseline"

        / snapshot_id

        / "rtl_parameter_report.json"
    )

    parameter_report = load_json(
        parameter_report_path
    )

    effective_parameters = {}

    for name, parameter in parameter_report[
        "parameters"
    ].items():

        if parameter.get(
            "integer_override_supported"
        ):

            value = parameter.get(
                "decoded_unsigned_value"
            )

            if value is not None:

                effective_parameters[name] = value

    overrides = baseline["metrics"][
        "configuration"
    ]["rtl_parameters"]["overrides"]

    effective_parameters.update(overrides)

    return effective_parameters


def create_group_signature(
    effective_parameters,
    evaluation_scope
):

    group_data = {

        "effective_parameters": effective_parameters,

        "evaluation_scope": evaluation_scope
    }

    serialized = json.dumps(

        group_data,

        sort_keys=True,

        separators=(",", ":")
    )

    return hashlib.sha256(

        serialized.encode("utf-8")

    ).hexdigest()


def prepare_configurations(
    eligibility_report,
    definitions
):

    baseline_parameters = (
        resolve_baseline_parameters(
            eligibility_report
        )
    )

    prepared = []

    excluded = []

    for result in eligibility_report[
        "configuration_results"
    ]:

        candidate_id = result["candidate_id"]

        classification = result[
            "eligibility_classification"
        ]

        if classification == "INELIGIBLE":

            excluded.append({

                "candidate_id": candidate_id,

                "reason": "Configuration is ineligible."
            })

            continue

        metrics = result.get("metrics")

        if metrics is None:

            excluded.append({

                "candidate_id": candidate_id,

                "reason": "Implementation metrics unavailable."
            })

            continue

        if candidate_id == "BASELINE":

            effective_parameters = deepcopy(
                baseline_parameters
            )

        else:

            effective_parameters = deepcopy(
                result["effective_parameters"]
            )

        if classification == "CONDITIONAL":

            evaluation_scope = (
                "CONDITIONAL_ANALYSIS"
            )

        elif result[
            "preliminary_ranking_allowed"
        ]:

            evaluation_scope = (
                "PRELIMINARY_RANKING"
            )

        else:

            excluded.append({

                "candidate_id": candidate_id,

                "reason": "Ranking eligibility unavailable."
            })

            continue

        group_signature = create_group_signature(

            effective_parameters,

            evaluation_scope
        )

        prepared.append({

            "candidate_id": candidate_id,

            "configuration_type": result[
                "configuration_type"
            ],

            "eligibility_classification": classification,

            "effective_parameters": effective_parameters,

            "rtl_parameters_changed": result[
                "rtl_parameters_changed"
            ],

            "configuration_changes": result[
                "configuration_changes"
            ],

            "functional_verification_status": result[
                "functional_verification_status"
            ],

            "preliminary_ranking_allowed": result[
                "preliminary_ranking_allowed"
            ],

            "final_recommendation_allowed": False,

            "evaluation_scope": evaluation_scope,

            "group_signature": group_signature,

            "raw_metrics": extract_raw_metrics(

                metrics,

                definitions
            )
        })

    return prepared, excluded


def group_configurations(configurations):

    groups = {}

    for configuration in configurations:

        signature = configuration[
            "group_signature"
        ]

        if signature not in groups:

            groups[signature] = {

                "group_id": (
                    f"GROUP_{len(groups) + 1:03d}"
                ),

                "group_signature": signature,

                "effective_parameters": configuration[
                    "effective_parameters"
                ],

                "evaluation_scope": configuration[
                    "evaluation_scope"
                ],

                "configurations": []
            }

        groups[signature][
            "configurations"
        ].append(configuration)

    return list(groups.values())


def calculate_metric_ranges(
    configurations,
    definitions
):

    ranges = {}

    for metric_name, definition in (
        definitions.items()
    ):

        values = [

            configuration["raw_metrics"][
                metric_name
            ]

            for configuration in configurations

            if is_valid_number(

                configuration["raw_metrics"][
                    metric_name
                ]
            )
        ]

        available_count = len(values)

        missing_count = (

            len(configurations)

            - available_count
        )

        if not values:

            minimum = None

            maximum = None

            range_status = "UNAVAILABLE"

        else:

            minimum = min(values)

            maximum = max(values)

            if missing_count > 0:

                range_status = "PARTIAL"

            elif math.isclose(

                minimum,

                maximum,

                rel_tol=1e-9,

                abs_tol=1e-12
            ):

                range_status = "CONSTANT"

            else:

                range_status = "VARIABLE"

        scoring_available = (

            definition["scoring_metric"]

            and range_status == "VARIABLE"
        )

        ranges[metric_name] = {

            "minimum": minimum,

            "maximum": maximum,

            "available_count": available_count,

            "missing_count": missing_count,

            "range_status": range_status,

            "higher_is_better": definition[
                "higher_is_better"
            ],

            "scoring_available": scoring_available
        }

    return ranges


def normalize_configuration(
    configuration,
    ranges
):

    result = deepcopy(configuration)

    normalized_metrics = {}

    for metric_name, metric_range in (
        ranges.items()
    ):

        value = configuration[
            "raw_metrics"
        ][metric_name]

        if metric_range["range_status"] in [

            "UNAVAILABLE",

            "PARTIAL"
        ]:

            normalized_value = None

        else:

            normalized_value = normalize_metric(

                value,

                metric_range["minimum"],

                metric_range["maximum"],

                metric_range["higher_is_better"]
            )

        normalized_metrics[
            metric_name
        ] = normalized_value

    result["normalized_metrics"] = (
        normalized_metrics
    )

    result["available_normalized_metrics"] = sum(

        value is not None

        for value in normalized_metrics.values()
    )

    result["scoring_metrics"] = {

        metric_name: normalized_metrics[
            metric_name
        ]

        for metric_name, metric_range in (
            ranges.items()
        )

        if metric_range["scoring_available"]
    }

    return result


def normalize_group(
    group,
    definitions
):

    configurations = group[
        "configurations"
    ]

    ranges = calculate_metric_ranges(

        configurations,

        definitions
    )

    normalized_configurations = [

        normalize_configuration(

            configuration,

            ranges
        )

        for configuration in configurations
    ]

    scoring_metrics = [

        name

        for name, metric_range in ranges.items()

        if metric_range["scoring_available"]
    ]

    performance_metrics = [

        name

        for name in scoring_metrics

        if definitions[name]["category"]
        == "PERFORMANCE"
    ]

    resource_metrics = [

        name

        for name in scoring_metrics

        if definitions[name]["category"]
        == "RESOURCE"
    ]

    if group["evaluation_scope"] == (
        "CONDITIONAL_ANALYSIS"
    ):

        scoring_readiness = (
            "CONDITIONAL_ANALYSIS_ONLY"
        )

    elif len(configurations) < 2:

        scoring_readiness = (
            "SINGLE_CONFIGURATION"
        )

    elif not scoring_metrics:

        scoring_readiness = (
            "NO_DISCRIMINATING_METRICS"
        )

    else:

        scoring_readiness = (
            "READY_FOR_OBJECTIVE_SCORING"
        )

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

        "configuration_count": len(
            configurations
        ),

        "contains_baseline": any(

            configuration["candidate_id"]
            == "BASELINE"

            for configuration in configurations
        ),

        "metric_ranges": ranges,

        "available_scoring_metrics": scoring_metrics,

        "performance_scoring_metrics": performance_metrics,

        "resource_scoring_metrics": resource_metrics,

        "normalized_configurations": (
            normalized_configurations
        ),

        "scoring_readiness_status": scoring_readiness
    }


def generate_normalization_summary(
    groups,
    excluded
):

    return {

        "total_comparison_groups": len(groups),

        "total_normalized_configurations": sum(

            group["configuration_count"]

            for group in groups
        ),

        "preliminary_ranking_groups": sum(

            group["evaluation_scope"]
            == "PRELIMINARY_RANKING"

            for group in groups
        ),

        "conditional_analysis_groups": sum(

            group["evaluation_scope"]
            == "CONDITIONAL_ANALYSIS"

            for group in groups
        ),

        "groups_ready_for_scoring": sum(

            group["scoring_readiness_status"]
            == "READY_FOR_OBJECTIVE_SCORING"

            for group in groups
        ),

        "single_configuration_groups": sum(

            group["scoring_readiness_status"]
            == "SINGLE_CONFIGURATION"

            for group in groups
        ),

        "excluded_configurations_count": len(
            excluded
        )
    }


def normalize_metrics(
    eligibility_report=None
):

    if eligibility_report is None:

        eligibility_report = (
            load_latest_eligibility_report()
        )

    if (
        eligibility_report[
            "eligibility_evaluation_status"
        ] != "COMPLETED"
    ):

        raise ValueError(
            "Eligibility evaluation is incomplete."
        )

    family = eligibility_report[
        "target"
    ]["family"]

    definitions = get_metric_definitions(
        family
    )

    prepared, excluded = (
        prepare_configurations(

            eligibility_report,

            definitions
        )
    )

    groups = group_configurations(
        prepared
    )

    normalized_groups = [

        normalize_group(

            group,

            definitions
        )

        for group in groups
    ]

    summary = generate_normalization_summary(

        normalized_groups,

        excluded
    )

    if not normalized_groups:

        normalization_status = (
            "NO_NORMALIZABLE_CONFIGURATIONS"
        )

    else:

        normalization_status = "COMPLETED"

    return {

        "project": "FPGA Optimization Platform",

        "stage": "Metric Normalisation",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": eligibility_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": eligibility_report[
            "baseline_snapshot_id"
        ],

        "target": eligibility_report[
            "target"
        ],

        "optimisation_objective": eligibility_report[
            "optimisation_objective"
        ],

        "analysis_only": eligibility_report[
            "analysis_only"
        ],

        "normalization_method": "MIN_MAX",

        "normalization_range": [0.0, 1.0],

        "constant_metric_value": 0.5,

        "metric_definitions": definitions,

        "normalization_summary": summary,

        "comparison_groups": normalized_groups,

        "excluded_configurations": excluded,

        "normalization_status": normalization_status,

        "objective_based_scoring_status": (
            "NOT_PERFORMED"
        ),

        "final_recommendation_status": (
            "NOT_PERFORMED"
        ),

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "limitations": [

            "Normalized scores are relative to each "
            "comparison group.",

            "Scores from different parameter groups "
            "must not be directly compared.",

            "Missing metrics are not treated as zero.",

            "Partially available metrics are excluded "
            "from group scoring.",

            "Constant metrics do not contribute "
            "to objective scoring.",

            "Native resource utilization is a resource "
            "efficiency indicator, not physical silicon area.",

            "Conditional configurations are not eligible "
            "for preliminary ranking."
        ],

        "run_directory": eligibility_report[
            "run_directory"
        ]
    }


def save_normalization_report(report):

    run_directory = Path(
        report["run_directory"]
    )

    report_path = save_json(

        report,

        run_directory
        / "normalization_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": report_path,

        "normalization_status": report[
            "normalization_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_normalization_report.json"
    )

    print(
        f"\nNormalisation report saved: {report_path}"
    )

    return report_path


def print_normalization_report(report):

    print("\n" + "=" * 65)

    print("FPGA METRIC NORMALISATION")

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
        f"Normalisation method: "
        f"{report['normalization_method']}"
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

        print(
            f"Configurations: "
            f"{group['configuration_count']}"
        )

        print(
            f"Contains baseline: "
            f"{group['contains_baseline']}"
        )

        print("\nMetric ranges:")

        for name, metric_range in (
            group["metric_ranges"].items()
        ):

            print(
                f"  {name}: "
                f"Min={metric_range['minimum']}, "
                f"Max={metric_range['maximum']}, "
                f"Status={metric_range['range_status']}"
            )

        for configuration in group[
            "normalized_configurations"
        ]:

            print(
                f"\nConfiguration: "
                f"{configuration['candidate_id']}"
            )

            for name, value in configuration[
                "normalized_metrics"
            ].items():

                formatted = (

                    f"{value:.4f}"

                    if value is not None

                    else "N/A"
                )

                print(
                    f"  {name}: {formatted}"
                )

        print(
            f"\nScoring metrics: "
            f"{group['available_scoring_metrics']}"
        )

        print(
            f"Scoring readiness: "
            f"{group['scoring_readiness_status']}"
        )

    print("\n--- NORMALISATION SUMMARY ---")

    for key, value in report[
        "normalization_summary"
    ].items():

        label = key.replace(
            "_", " "
        ).title()

        print(f"{label}: {value}")

    print(
        f"\nNormalisation status: "
        f"{report['normalization_status']}"
    )

    print("Objective-based scoring: Pending")

    print("Final optimisation recommendation: Pending")

    print("=" * 65)


if __name__ == "__main__":

    report = normalize_metrics()

    print_normalization_report(report)

    save_normalization_report(report)