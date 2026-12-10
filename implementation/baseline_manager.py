import shutil
import json
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

BASELINE_DIR = OUTPUT_DIR / "baseline"


def extract_implementation_metrics(implementation_report):

    if implementation_report["pipeline_status"] != "SUCCESS":

        raise ValueError(
            "Cannot extract metrics from an unsuccessful implementation."
        )

    target = implementation_report["target"]

    requirements = implementation_report["requirements"]

    timing = implementation_report["timing_analysis"]

    resources = implementation_report["resource_analysis"]

    primitives = implementation_report["primitive_analysis"]

    constraints = implementation_report[
        "resource_constraint_analysis"
    ]

    # Performance metrics

    fmax = timing["minimum_reported_fmax_mhz"]

    target_frequency = requirements[
        "target_frequency_mhz"
    ]

    target_period = 1000 / target_frequency

    if fmax is not None and fmax > 0:

        minimum_period = 1000 / fmax

        timing_margin = target_period - minimum_period

        frequency_margin = fmax - target_frequency

    else:

        minimum_period = None

        timing_margin = None

        frequency_margin = None

    synchronous_path = timing.get(
        "critical_synchronous_path"
    )

    longest_path = timing.get(
        "longest_reported_path"
    )

    # Native physical resources

    native_resources = {}

    for resource in resources["resources"]:

        native_resources[resource["resource_name"]] = {

            "used": resource["used"],

            "available": resource["available"],

            "remaining": resource["remaining"],

            "utilization_percent": resource[
                "utilization_percent"
            ]
        }

    # Individual mapped primitives

    mapped_resources = deepcopy(
        primitives["mapped_analysis"]["resource_counts"]
    )

    # Routed physical primitives

    routed_resources = deepcopy(
        primitives["routed_analysis"]["physical_resources"]
    )

    # Standardised implementation metrics

    metrics = {

        "target": {

            "family": target["family"],

            "device": target["device"]
        },

        "design": deepcopy(
            implementation_report["design"]
        ),

        "configuration": {

            "optimisation_objective": requirements[
                "optimisation_objective"
            ],

            "rtl_parameters": deepcopy(
                implementation_report["rtl_parameters"]
            ),

            "advanced": deepcopy(
                implementation_report[
                    "advanced_configuration"
                ]
            ),

            "constraints": deepcopy(
                implementation_report["constraints"]
            )
        },

        "performance": {

            "target_frequency_mhz": target_frequency,

            "achieved_fmax_mhz": fmax,

            "target_period_ns": target_period,

            "minimum_clock_period_ns": minimum_period,

            "timing_margin_ns": timing_margin,

            "frequency_margin_mhz": frequency_margin,

            "critical_synchronous_path": deepcopy(
                synchronous_path
            ),

            "longest_reported_path": deepcopy(
                longest_path
            ),

            "clock_results": deepcopy(
                timing["clock_results"]
            )
        },

        "logical_resources": {

            "total_mapped_cells": primitives[
                "mapped_analysis"
            ]["total_mapped_cells"],

            "primitive_counts": mapped_resources
        },

        "physical_resources": {

            "total_routed_cells": primitives[
                "routed_analysis"
            ]["total_routed_cells"],

            "primitive_counts": routed_resources,

            "native_utilization": native_resources
        },

        "resource_constraints": {

            "configured_limits_percent": deepcopy(
                constraints["configured_limits_percent"]
            ),

            "evaluations": deepcopy(
                constraints["constraint_evaluations"]
            )
        },

        "status": {

            "pipeline_status": implementation_report[
                "pipeline_status"
            ],

            "timing_status": implementation_report[
                "timing_status"
            ],

            "resource_status": implementation_report[
                "resource_status"
            ],

            "requirement_status": implementation_report[
                "requirement_status"
            ],

            "physical_capacity_status": resources[
                "overall_capacity_status"
            ]
        },

        "analysis_only": implementation_report[
            "constraints"
        ]["analysis_only"],

        "full_timing_signoff": False
    }

    return metrics


def print_baseline_metrics(metrics):

    print("\n" + "=" * 60)

    print("BASELINE IMPLEMENTATION METRICS")

    print("=" * 60)

    print(
        f"\nFPGA family: "
        f"{metrics['target']['family']}"
    )

    print(
        f"FPGA device: "
        f"{metrics['target']['device']}"
    )

    performance = metrics["performance"]

    print("\n--- PERFORMANCE ---")

    for key in [
        "target_frequency_mhz",
        "achieved_fmax_mhz",
        "target_period_ns",
        "minimum_clock_period_ns",
        "timing_margin_ns",
        "frequency_margin_mhz"
    ]:

        value = performance[key]

        name = key.replace("_", " ").title()

        if value is None:

            print(f"{name}: Not applicable")

        else:

            print(f"{name}: {value:.4f}")

    print("\n--- MAPPED PRIMITIVES ---")

    for name, count in metrics[
        "logical_resources"
    ]["primitive_counts"].items():

        print(f"{name}: {count}")

    print("\n--- PHYSICAL RESOURCES ---")

    for name, resource in metrics[
        "physical_resources"
    ]["native_utilization"].items():

        used = resource["used"]

        available = resource["available"]

        utilization = resource["utilization_percent"]

        if utilization is None:

            print(
                f"{name}: {used}/{available} (N/A)"
            )

        else:

            print(
                f"{name}: {used}/{available} "
                f"({utilization:.4f}%)"
            )

    print("\n--- REQUIREMENT STATUS ---")

    for name, status in metrics["status"].items():

        label = name.replace("_", " ").title()

        print(f"{label}: {status}")


def save_baseline_metrics(metrics):

    BASELINE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = BASELINE_DIR / "baseline_metrics.json"

    report = {

        "project": "FPGA Optimization Platform",

        "implementation_type": "BASELINE",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "metrics": metrics
    }

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=4)

    print(f"\nBaseline metrics saved: {report_path}")

    return report_path


def preserve_baseline(configuration, implementation_report):

    if implementation_report["pipeline_status"] != "SUCCESS":

        raise ValueError(
            "Cannot preserve an unsuccessful implementation."
        )

    validation_fields = {
        "target": "target",
        "design": "design",
        "requirements": "requirements",
        "rtl_parameters": "rtl_parameters",
        "advanced_configuration": "advanced",
        "constraints": "constraints"
    }

    for report_key, config_key in validation_fields.items():

        if (
            implementation_report[report_key]
            != configuration[config_key]
        ):

            raise ValueError(
                f"Baseline configuration mismatch: {report_key}"
            )

    metrics = extract_implementation_metrics(
        implementation_report
    )

    synthesis = implementation_report["synthesis_results"]

    implementation = implementation_report[
        "implementation_results"
    ]

    artifact_sources = {

        "mapped_netlist": synthesis["mapped_netlist"],

        "synthesis_log": synthesis["synthesis_log"],

        "routed_netlist": implementation["routed_netlist"],

        "routed_configuration": implementation[
            "routed_configuration"
        ],

        "pnr_report": implementation["pnr_report"],

        "pnr_log": implementation["pnr_log"],

        "timing_report": implementation_report["timing_report"],

        "resource_report": implementation_report["resource_report"],

        "primitive_report": implementation_report["primitive_report"],

        "resource_constraint_report": implementation_report[
            "resource_constraint_report"
        ]
    }

    for name, source in artifact_sources.items():

        if not Path(source).is_file():

            raise FileNotFoundError(
                f"Missing baseline artifact: {name}: {source}"
            )

    # Preserve each snapshot in a separate directory.

    snapshot_id = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    snapshot_dir = BASELINE_DIR / snapshot_id

    artifacts_dir = snapshot_dir / "artifacts"

    artifacts_dir.mkdir(
        parents=True,
        exist_ok=False
    )

    preserved_artifacts = {}

    for name, source in artifact_sources.items():

        source_path = Path(source)

        destination = artifacts_dir / source_path.name

        shutil.copy2(source_path, destination)

        preserved_artifacts[name] = str(
            destination.resolve()
        )

    # Preserve original RTL files.

    rtl_dir = snapshot_dir / "rtl"

    rtl_dir.mkdir()

    preserved_rtl_files = []

    for index, source in enumerate(
        configuration["design"]["rtl_files"]
    ):

        source_path = Path(source)

        destination = rtl_dir / (
            f"{index}_{source_path.name}"
        )

        shutil.copy2(source_path, destination)

        preserved_rtl_files.append(
            str(destination.resolve())
        )

    # Preserve the physical constraint file, if supplied.

    preserved_constraint = None

    constraint_file = configuration[
        "constraints"
    ]["file"]

    if constraint_file:

        source_path = Path(constraint_file)

        destination = artifacts_dir / source_path.name

        shutil.copy2(source_path, destination)

        preserved_constraint = str(
            destination.resolve()
        )

    # Preserve configuration.

    configuration_path = (
        snapshot_dir / "baseline_configuration.json"
    )

    with open(
        configuration_path, "w", encoding="utf-8"
    ) as file:

        json.dump(configuration, file, indent=4)

    # Preserve complete implementation report.

    implementation_path = (
        snapshot_dir / "baseline_implementation_report.json"
    )

    with open(
        implementation_path, "w", encoding="utf-8"
    ) as file:

        json.dump(
            implementation_report,
            file,
            indent=4
        )

    # Preserve standardised metrics.

    metrics_path = snapshot_dir / "baseline_metrics.json"

    baseline_report = {

        "project": "FPGA Optimization Platform",

        "implementation_type": "BASELINE",

        "snapshot_id": snapshot_id,

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "metrics": metrics,

        "preserved_artifacts": preserved_artifacts,

        "preserved_rtl_files": preserved_rtl_files,

        "preserved_constraint_file": preserved_constraint
    }

    with open(
        metrics_path, "w", encoding="utf-8"
    ) as file:

        json.dump(
            baseline_report,
            file,
            indent=4
        )

    # Maintain a pointer to the latest baseline.

    latest_path = BASELINE_DIR / "latest_baseline.json"

    with open(
        latest_path, "w", encoding="utf-8"
    ) as file:

        json.dump({

            "snapshot_id": snapshot_id,

            "snapshot_directory": str(
                snapshot_dir.resolve()
            ),

            "metrics_report": str(
                metrics_path.resolve()
            ),

            "configuration_report": str(
                configuration_path.resolve()
            ),

            "implementation_report": str(
                implementation_path.resolve()
            )

        }, file, indent=4)

    print("\n" + "=" * 60)

    print("BASELINE SNAPSHOT PRESERVED")

    print("=" * 60)

    print(f"Snapshot ID: {snapshot_id}")

    print(f"Snapshot directory: {snapshot_dir}")

    print(
        f"Implementation artifacts preserved: "
        f"{len(preserved_artifacts)}"
    )

    print(
        f"RTL files preserved: "
        f"{len(preserved_rtl_files)}"
    )

    return baseline_report

if __name__ == "__main__":

    configuration_path = (
        OUTPUT_DIR / "fpga_configuration.json"
    )

    implementation_report_path = (
        OUTPUT_DIR
        / "implementation"
        / "fpga_implementation_report.json"
    )

    with open(
        configuration_path, "r", encoding="utf-8"
    ) as file:

        configuration = json.load(file)

    with open(
        implementation_report_path,
        "r",
        encoding="utf-8"
    ) as file:

        implementation_report = json.load(file)

    metrics = extract_implementation_metrics(
        implementation_report
    )

    print_baseline_metrics(metrics)

    preserve_baseline(
        configuration,
        implementation_report
    )