import json
from pathlib import Path
from datetime import datetime, timezone

from implementation.baseline_manager import (
    extract_implementation_metrics
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

BASELINE_DIR = OUTPUT_DIR / "baseline"

COMPARISON_DIR = OUTPUT_DIR / "comparison"


def compare_metric(
    name,
    baseline_value,
    candidate_value,
    higher_is_better
):

    if baseline_value is None or candidate_value is None:

        return {

            "metric": name,

            "baseline": baseline_value,

            "candidate": candidate_value,

            "absolute_change": None,

            "percentage_improvement": None,

            "status": "NOT_AVAILABLE"
        }

    absolute_change = (
        candidate_value - baseline_value
    )

    if higher_is_better:

        improvement = absolute_change

    else:

        improvement = -absolute_change

    if baseline_value != 0:

        percentage_improvement = (
            improvement / abs(baseline_value)
        ) * 100

    elif candidate_value == baseline_value:

        percentage_improvement = 0.0

    else:

        percentage_improvement = None

    if abs(improvement) < 1e-9:

        status = "UNCHANGED"

    elif improvement > 0:

        status = "IMPROVED"

    else:

        status = "DEGRADED"

    return {

        "metric": name,

        "baseline": baseline_value,

        "candidate": candidate_value,

        "absolute_change": absolute_change,

        "percentage_improvement": percentage_improvement,

        "status": status
    }


def compare_implementations(
    baseline_metrics,
    candidate_metrics
):

    # Ensure comparable target devices.

    if (
        baseline_metrics["target"]
        != candidate_metrics["target"]
    ):

        raise ValueError(
            "Cannot directly compare different FPGA devices."
        )

    if (
        baseline_metrics["design"]
        != candidate_metrics["design"]
    ):

        raise ValueError(
            "Baseline and candidate design information differs."
        )

    baseline_performance = baseline_metrics[
        "performance"
    ]

    candidate_performance = candidate_metrics[
        "performance"
    ]

    if (
        baseline_performance["target_frequency_mhz"]
        != candidate_performance["target_frequency_mhz"]
    ):

        raise ValueError(
            "Target clock frequencies do not match."
        )

    if (
        baseline_metrics["resource_constraints"][
            "configured_limits_percent"
        ]
        != candidate_metrics["resource_constraints"][
            "configured_limits_percent"
        ]
    ):

        raise ValueError(
            "Resource constraints do not match."
        )

    for setting in ["package", "speed_grade"]:

        if (
            baseline_metrics["configuration"]["advanced"].get(setting)
            != candidate_metrics["configuration"]["advanced"].get(setting)
        ):

            raise ValueError(
                f"Target setting mismatch: {setting}"
            )

    if (
        baseline_metrics["configuration"]["constraints"]
        != candidate_metrics["configuration"]["constraints"]
    ):

        raise ValueError(
            "Physical constraint configurations differ."
        )

    # Performance comparison.

    performance_comparison = []

    performance_definitions = {

        "achieved_fmax_mhz": True,

        "minimum_clock_period_ns": False,

        "timing_margin_ns": True,

        "frequency_margin_mhz": True
    }

    for metric, higher_is_better in (
        performance_definitions.items()
    ):

        result = compare_metric(

            metric,

            baseline_performance.get(metric),

            candidate_performance.get(metric),

            higher_is_better
        )

        # Percentage changes in signed margins can be misleading.

        if metric in [
            "timing_margin_ns",
            "frequency_margin_mhz"
        ]:

            result["percentage_improvement"] = None

        performance_comparison.append(result)

    # Logical resource comparison.

    baseline_logical = baseline_metrics[
        "logical_resources"
    ]["primitive_counts"]

    candidate_logical = candidate_metrics[
        "logical_resources"
    ]["primitive_counts"]

    logical_comparison = []

    resource_names = sorted(

        set(baseline_logical)
        | set(candidate_logical)
    )

    for name in resource_names:

        logical_comparison.append(

            compare_metric(

                name,

                baseline_logical.get(name),

                candidate_logical.get(name),

                False
            )
        )

    # Physical resource comparison.

    baseline_physical = baseline_metrics[
        "physical_resources"
    ]["native_utilization"]

    candidate_physical = candidate_metrics[
        "physical_resources"
    ]["native_utilization"]

    physical_comparison = []

    physical_names = sorted(

        set(baseline_physical)
        | set(candidate_physical)
    )

    for name in physical_names:

        baseline_resource = baseline_physical.get(name)

        candidate_resource = candidate_physical.get(name)

        if (
            baseline_resource is not None
            and candidate_resource is not None
        ):

            if (
                baseline_resource["available"]
                != candidate_resource["available"]
            ):

                raise ValueError(
                    f"Resource capacity mismatch: {name}"
                )

        baseline_used = (

            baseline_resource["used"]

            if baseline_resource is not None

            else None
        )

        candidate_used = (

            candidate_resource["used"]

            if candidate_resource is not None

            else None
        )

        comparison = compare_metric(

            name,

            baseline_used,

            candidate_used,

            False
        )

        baseline_utilization = (

            baseline_resource["utilization_percent"]

            if baseline_resource is not None

            else None
        )

        candidate_utilization = (

            candidate_resource["utilization_percent"]

            if candidate_resource is not None

            else None
        )

        comparison["baseline_utilization_percent"] = (
            baseline_utilization
        )

        comparison["candidate_utilization_percent"] = (
            candidate_utilization
        )

        if (
            baseline_utilization is not None
            and candidate_utilization is not None
        ):

            comparison["utilization_change_percentage_points"] = (

                candidate_utilization
                - baseline_utilization
            )

        else:

            comparison[
                "utilization_change_percentage_points"
            ] = None

        physical_comparison.append(comparison)

    # Requirement status comparison.

    baseline_status = baseline_metrics["status"]

    candidate_status = candidate_metrics["status"]

    status_comparison = {}

    for name in [

        "timing_status",

        "resource_status",

        "requirement_status",

        "physical_capacity_status"
    ]:

        status_comparison[name] = {

            "baseline": baseline_status[name],

            "candidate": candidate_status[name]
        }

    # Summarise performance and resource changes.

    all_comparisons = (

        performance_comparison

        + logical_comparison

        + physical_comparison
    )

    summary = {

        "improved_metrics": sum(

            item["status"] == "IMPROVED"

            for item in all_comparisons
        ),

        "degraded_metrics": sum(

            item["status"] == "DEGRADED"

            for item in all_comparisons
        ),

        "unchanged_metrics": sum(

            item["status"] == "UNCHANGED"

            for item in all_comparisons
        ),

        "unavailable_metrics": sum(

            item["status"] == "NOT_AVAILABLE"

            for item in all_comparisons
        )
    }

    return {

        "target": baseline_metrics["target"],

        "optimisation_objective": baseline_metrics[
            "configuration"
        ]["optimisation_objective"],

        "baseline_configuration": baseline_metrics[
            "configuration"
        ],

        "candidate_configuration": candidate_metrics[
            "configuration"
        ],

        "performance_comparison": performance_comparison,

        "logical_resource_comparison": logical_comparison,

        "physical_resource_comparison": physical_comparison,

        "requirement_comparison": status_comparison,

        "comparison_summary": summary
    }


def print_comparison_report(results):

    print("\n" + "=" * 60)

    print("FPGA IMPLEMENTATION COMPARISON")

    print("=" * 60)

    print(
        f"\nTarget device: "
        f"{results['target']['device']}"
    )

    sections = {

        "PERFORMANCE":
            results["performance_comparison"],

        "LOGICAL RESOURCES":
            results["logical_resource_comparison"],

        "PHYSICAL RESOURCES":
            results["physical_resource_comparison"]
    }

    for section_name, comparisons in sections.items():

        print(f"\n--- {section_name} ---")

        for item in comparisons:

            print(f"\nMetric: {item['metric']}")

            print(f"Baseline: {item['baseline']}")

            print(f"Candidate: {item['candidate']}")

            print(f"Change: {item['absolute_change']}")

            improvement = item["percentage_improvement"]

            if improvement is not None:

                print(
                    f"Improvement: {improvement:.4f}%"
                )

            else:

                print("Percentage improvement: N/A")

            print(f"Status: {item['status']}")

    print("\n--- REQUIREMENT COMPARISON ---")

    for name, status in results[
        "requirement_comparison"
    ].items():

        print(

            f"{name}: "

            f"{status['baseline']} -> "

            f"{status['candidate']}"
        )

    print("\n--- COMPARISON SUMMARY ---")

    for name, count in results[
        "comparison_summary"
    ].items():

        print(
            f"{name.replace('_', ' ').title()}: {count}"
        )


def save_comparison_report(results):

    COMPARISON_DIR.mkdir(

        parents=True,

        exist_ok=True
    )

    report_path = (

        COMPARISON_DIR / "implementation_comparison.json"
    )

    report = {

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "comparison": results
    }

    with open(

        report_path, "w", encoding="utf-8"

    ) as file:

        json.dump(report, file, indent=4)

    print(f"\nComparison report saved: {report_path}")

    return report_path


if __name__ == "__main__":

    latest_baseline_path = (

        BASELINE_DIR / "latest_baseline.json"
    )

    if not latest_baseline_path.is_file():

        raise FileNotFoundError(

            "Baseline snapshot not found. "

            "Run baseline_manager first."
        )

    with open(

        latest_baseline_path,

        "r",

        encoding="utf-8"

    ) as file:

        baseline_pointer = json.load(file)

    with open(

        baseline_pointer["metrics_report"],

        "r",

        encoding="utf-8"

    ) as file:

        baseline_report = json.load(file)

    baseline_metrics = baseline_report["metrics"]

    candidate_report_path = (

        OUTPUT_DIR

        / "implementation"

        / "fpga_implementation_report.json"
    )

    with open(

        candidate_report_path,

        "r",

        encoding="utf-8"

    ) as file:

        candidate_report = json.load(file)

    candidate_metrics = extract_implementation_metrics(

        candidate_report
    )

    results = compare_implementations(

        baseline_metrics,

        candidate_metrics
    )

    results["baseline_snapshot_id"] = (
        baseline_report["snapshot_id"]
    )

    print_comparison_report(results)

    save_comparison_report(results)