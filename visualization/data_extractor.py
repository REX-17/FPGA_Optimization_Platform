
import json
import math
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from finalization.final_report import load_latest_final_report
from finalization.artifact_manager import validate_artifact_record


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

VISUALIZATION_DIR = OUTPUT_DIR / "stage3" / "visualization"


def as_dict(value):

    return value if isinstance(value, dict) else {}


def as_list(value):

    return value if isinstance(value, list) else []


def numeric_value(value):

    if isinstance(value, bool):
        return None

    if not isinstance(value, (int, float)):
        return None

    if not math.isfinite(value):
        return None

    return value


def validate_source_report(report):

    if report.get("report_type") != "CONSOLIDATED_FINAL_REPORT":
        raise ValueError("Invalid consolidated report type.")

    if report.get("report_generation_status") != "COMPLETED":
        raise ValueError("Final report generation is incomplete.")

    if report.get("report_consistency_status") != "PASSED":
        raise ValueError("Final report consistency validation failed.")

    if report.get("invalid_sources"):
        raise ValueError("Final report contains invalid sources.")

    if report.get("deployment_ready") is not False:
        raise ValueError("Unexpected deployment authorization.")

    if report.get("automatic_deployment_allowed") is not False:
        raise ValueError("Unexpected automatic deployment authorization.")

    design = as_dict(report.get("design"))

    if not design.get("top_module"):
        raise ValueError("Top module is unavailable.")

    return report


def extract_structural_data(report):

    modules = {}

    structural = as_dict(report.get("structural_analysis"))

    for module_name, module_data in structural.items():

        module_data = as_dict(module_data)

        netlist = as_dict(module_data.get("netlist_analysis"))

        modules[module_name] = {
            "ports": deepcopy(as_list(netlist.get("ports"))),

            "total_cells": netlist.get("total_cells"),

            "cell_counts": deepcopy(
                as_dict(netlist.get("cell_counts"))
            ),

            "registers": deepcopy(
                as_list(netlist.get("registers"))
            ),

            "total_ff_bits": netlist.get("total_ff_bits"),

            "signals": deepcopy(
                as_list(netlist.get("signals"))
            ),

            "connections": deepcopy(
                as_dict(netlist.get("connections"))
            ),

            "path_analysis": deepcopy(
                as_dict(module_data.get("path_analysis"))
            ),

            "depth_analysis": deepcopy(
                as_dict(module_data.get("depth_analysis"))
            ),

            "fanout_analysis": deepcopy(
                as_dict(module_data.get("fanout_analysis"))
            ),

            "clock_domain_analysis": deepcopy(
                as_dict(module_data.get("clock_domain_analysis"))
            )
        }

    return {
        "status": "AVAILABLE" if modules else "NOT_AVAILABLE",
        "top_module": report["design"]["top_module"],
        "modules": modules,

        "generic_synthesis": deepcopy(
            as_dict(report.get("generic_synthesis"))
        ),

        "representation": "LOGICAL_RTL_CONNECTIVITY"
    }


def validate_file_reference(reference, allowed_directory):

    if not isinstance(reference, dict):
        raise ValueError("Invalid artifact reference.")

    record = validate_artifact_record(
        reference,
        allowed_directory
    )

    if record["size_bytes"] <= 0:
        raise ValueError("Artifact is empty.")

    return record


def read_netlist(reference, allowed_directory):

    record = validate_file_reference(
        reference,
        allowed_directory
    )

    path = Path(record["path"])

    if path.suffix.lower() != ".json":
        raise ValueError("Expected a JSON netlist.")

    with path.open("r", encoding="utf-8") as file:
        netlist = json.load(file)

    modules = as_dict(netlist.get("modules"))

    if not modules:
        raise ValueError("Netlist contains no modules.")

    return {
        "status": "AVAILABLE",
        "reference": record,
        "module_names": list(modules),
        "modules": modules
    }


def extract_netlist_collection(
    references,
    allowed_directory
):

    references = as_dict(references)

    result = {}

    for name in ("mapped_netlist", "routed_netlist"):

        reference = references.get(name)

        if reference is None:

            result[name] = {
                "status": "NOT_AVAILABLE"
            }

            continue

        result[name] = read_netlist(
            reference,
            allowed_directory
        )

    return result


def extract_architecture_data(report):

    baseline = as_dict(
        report.get("baseline_implementation")
    )

    verification = as_dict(
        report.get("final_verification")
    )

    artifact_references = as_dict(
        verification.get("artifact_references")
    )

    snapshot_id = report.get("baseline_snapshot_id")

    run_id = report.get("exploration_run_id")

    baseline_netlists = {}

    final_netlists = {}

    if snapshot_id:

        baseline_root = (
            OUTPUT_DIR / "baseline" /
            snapshot_id / "artifacts"
        )

        baseline_netlists = extract_netlist_collection(
            baseline.get("preserved_artifacts"),
            baseline_root
        )

    if run_id:

        final_root = (
            OUTPUT_DIR / "exploration" /
            "runs" / run_id / "reimplementation"
        )

        final_netlists = extract_netlist_collection(
            artifact_references.get(
                "final_implementation_artifacts"
            ),
            final_root
        )

    return {
        "rtl": extract_structural_data(report),

        "baseline": baseline_netlists,

        "final": final_netlists,

        "selected_candidate_id": report.get(
            "selected_candidate_id"
        ),

        "representation": "NETLIST_CONNECTIVITY",

        "physical_routing_fabric_visualized": False
    }


def extract_performance_metrics(source):

    source = as_dict(source)

    performance = as_dict(source.get("performance"))

    if not performance:
        return {"status": "NOT_AVAILABLE"}

    result = {
        "status": "AVAILABLE",

        "measurement_type": "POST_ROUTE_TIMING_ESTIMATION"
    }

    fields = (
        "target_frequency_mhz",
        "achieved_fmax_mhz",
        "target_period_ns",
        "minimum_clock_period_ns",
        "timing_margin_ns",
        "frequency_margin_mhz"
    )

    for field in fields:

        result[field] = numeric_value(
            performance.get(field)
        )

    result["critical_synchronous_path"] = deepcopy(
        as_dict(
            performance.get("critical_synchronous_path")
        )
    )

    result["longest_reported_path"] = deepcopy(
        as_dict(
            performance.get("longest_reported_path")
        )
    )

    result["clock_results"] = deepcopy(
        as_list(performance.get("clock_results"))
    )

    return result


def extract_timing_data(report):

    return {
        "baseline": extract_performance_metrics(
            report.get("baseline_implementation")
        ),

        "final": extract_performance_metrics(
            report.get("final_implementation_metrics")
        ),

        "full_timing_signoff": False
    }


def extract_resource_metrics(source):

    source = as_dict(source)

    logical = as_dict(
        source.get("logical_resources")
    )

    physical = as_dict(
        source.get("physical_resources")
    )

    constraints = as_dict(
        source.get("resource_constraints")
    )

    if not logical and not physical:
        return {"status": "NOT_AVAILABLE"}

    native_resources = []

    for name, values in as_dict(
        physical.get("native_utilization")
    ).items():

        values = as_dict(values)

        native_resources.append({
            "resource": name,

            "used": numeric_value(
                values.get("used")
            ),

            "available": numeric_value(
                values.get("available")
            ),

            "remaining": numeric_value(
                values.get("remaining")
            ),

            "utilization_percent": numeric_value(
                values.get("utilization_percent")
            )
        })

    return {
        "status": "AVAILABLE",

        "total_mapped_cells": logical.get(
            "total_mapped_cells"
        ),

        "logical_primitive_counts": deepcopy(
            as_dict(logical.get("primitive_counts"))
        ),

        "total_routed_cells": physical.get(
            "total_routed_cells"
        ),

        "physical_primitive_counts": deepcopy(
            as_dict(physical.get("primitive_counts"))
        ),

        "native_resources": native_resources,

        "resource_constraints": deepcopy(constraints)
    }


def extract_resource_data(report):

    return {
        "target": deepcopy(report.get("target")),

        "baseline": extract_resource_metrics(
            report.get("baseline_implementation")
        ),

        "final": extract_resource_metrics(
            report.get("final_implementation_metrics")
        )
    }


def extract_optimization_data(report):

    exploration = as_dict(
        report.get("design_space_exploration")
    )

    optimization = as_dict(
        report.get("optimization_results")
    )

    candidates = []

    for candidate in as_list(
        exploration.get("candidate_summaries")
    ):

        candidates.append({
            "candidate_id": candidate.get("candidate_id"),

            "execution_status": candidate.get(
                "execution_status"
            ),

            "comparison_status": candidate.get(
                "comparison_status"
            ),

            "achieved_fmax_mhz": numeric_value(
                candidate.get("achieved_fmax_mhz")
            ),

            "timing_status": candidate.get("timing_status"),

            "resource_status": candidate.get("resource_status"),

            "requirement_status": candidate.get(
                "requirement_status"
            ),

            "functional_verification_status": candidate.get(
                "functional_verification_status"
            ),

            "effective_parameters": deepcopy(
                candidate.get("effective_parameters")
            ),

            "configuration_changes": deepcopy(
                candidate.get("configuration_changes")
            ),

            "resources": extract_resource_metrics(candidate),

            "comparison_summary": deepcopy(
                candidate.get("comparison_summary")
            )
        })

    groups = deepcopy(
        as_list(optimization.get("comparison_groups"))
    )

    return {
        "status": "AVAILABLE" if candidates or groups
        else "NOT_AVAILABLE",

        "objective": optimization.get(
            "optimisation_objective"
        ),

        "exploration_statistics": deepcopy(
            as_dict(exploration.get("exploration_statistics"))
        ),

        "candidates": candidates,

        "comparison_groups": groups,

        "primary_selection": deepcopy(
            optimization.get("primary_selection")
        ),

        "selected_candidate_id": report.get(
            "selected_candidate_id"
        ),

        "final_acceptance_status": as_dict(
            report.get("final_verification")
        ).get("final_acceptance_status"),

        "recommendation_status": optimization.get(
            "final_recommendation_status"
        )
    }


def extract_waveform_data(report):

    verification = as_dict(
        report.get("final_verification")
    )

    references = as_dict(
        verification.get("artifact_references")
    )

    simulation = as_dict(
        report.get("functional_simulation")
    )

    run_id = report.get("exploration_run_id")

    waveforms = []

    stages = {
        "rtl_simulation_artifacts": "RTL_FUNCTIONAL",

        "post_synthesis_simulation_artifacts":
            "POST_SYNTHESIS_FUNCTIONAL",

        "post_route_simulation_artifacts":
            "POST_ROUTE_FUNCTIONAL"
    }

    if run_id:

        for key, stage in stages.items():

            allowed_directory = (
                OUTPUT_DIR / "exploration" / "runs" / run_id /
                ("rtl_verification" if stage == "RTL_FUNCTIONAL"
                 else "reimplementation")
            )

            artifacts = as_dict(references.get(key))

            for reference in as_list(
                artifacts.get("waveform_files")
            ):

                if isinstance(reference, str):
                    handover = as_dict(as_dict(as_dict(
                        report.get("source_reports")
                    ).get("handover")).get("report"))
                    validation = as_dict(
                        handover.get("final_artifact_validation")
                    )
                    if validation.get("artifact_validation_status") != "PASSED":
                        raise ValueError("Waveform handover validation unavailable.")

                    waveform_path = Path(reference).resolve()
                    matching_records = [
                        artifact
                        for artifact in as_dict(validation.get("artifacts")).values()
                        if isinstance(artifact, dict)
                        and artifact.get("path")
                        and Path(artifact["path"]).resolve() == waveform_path
                        and artifact.get("integrity_status") == "PASSED"
                    ]
                    if len(matching_records) != 1:
                        raise ValueError(
                            f"Missing or ambiguous waveform integrity record: {reference}"
                        )
                    reference = matching_records[0]

                record = validate_file_reference(
                    reference,
                    allowed_directory
                )

                if Path(record["path"]).suffix.lower() != ".vcd":
                    continue

                waveforms.append({
                    "simulation_stage": stage,

                    "format": "VCD",

                    "integrity_status": "PASSED",

                    "reference": record
                })

    elif report.get("report_scope") == "RTL_ANALYSIS_ONLY":

        if simulation.get("waveform_status") == "AVAILABLE":
            if simulation.get("success") is not True:
                raise ValueError("Waveform simulation did not complete.")

            records = simulation.get("waveform_files")
            if not isinstance(records, list) or len(records) != 1:
                raise ValueError("Invalid Stage 1 waveform records.")
            if simulation.get("waveform_count") != len(records):
                raise ValueError("Stage 1 waveform count mismatch.")

            for reference in records:
                record = validate_file_reference(reference, OUTPUT_DIR)
                if Path(record["path"]).resolve() != (OUTPUT_DIR / "waveform.vcd").resolve():
                    raise ValueError("Unexpected Stage 1 waveform path.")
                waveforms.append({
                    "simulation_stage": "RTL_FUNCTIONAL",
                    "format": "VCD",
                    "integrity_status": "PASSED",
                    "reference": record
                })

    return {
        "status": "AVAILABLE" if waveforms
        else "NOT_AVAILABLE",

        "functional_simulation_status": simulation.get(
            "verification_status"
        ),

        "waveforms": waveforms,

        "waveform_count": len(waveforms),

        "post_route_timing_simulation_performed": False
    }


def extract_visualization_data():

    report = validate_source_report(
        load_latest_final_report()
    )

    return {
        "project": report["project"],

        "stage": "3.5.1",

        "schema_version": "1.0",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "source_report_generated_at": report["generated_at"],

        "report_scope": report.get("report_scope"),

        "design": deepcopy(report["design"]),

        "target": deepcopy(report.get("target")),

        "requirements": deepcopy(report.get("requirements")),

        "baseline_snapshot_id": report.get(
            "baseline_snapshot_id"
        ),

        "exploration_run_id": report.get(
            "exploration_run_id"
        ),

        "architecture": extract_architecture_data(report),

        "timing": extract_timing_data(report),

        "resources": extract_resource_data(report),

        "optimization": extract_optimization_data(report),

        "waveforms": extract_waveform_data(report),

        "source_report_consistency_status": "PASSED",

        "data_extraction_status": "COMPLETED",

        "physical_hardware_validated": False,

        "deployment_ready": False,

        "automatic_deployment_allowed": False
    }


def print_extraction_summary(data):

    architecture = data["architecture"]

    print("\n" + "=" * 65)
    print("STAGE 3.5.1 - VISUALIZATION DATA EXTRACTION")
    print("=" * 65)

    print("Design:", data["design"]["top_module"])

    print("Target:", data["target"])

    print("Report scope:", data["report_scope"])

    print(
        "RTL modules:",
        len(architecture["rtl"]["modules"])
    )

    for scope in ("baseline", "final"):

        for name, netlist in architecture[scope].items():

            print(
                f"{scope} {name}:",
                netlist["status"]
            )

        print(
            f"{scope} timing:",
            data["timing"][scope]["status"]
        )

        print(
            f"{scope} resources:",
            data["resources"][scope]["status"]
        )

    print(
        "Optimization candidates:",
        len(data["optimization"]["candidates"])
    )

    print(
        "Comparison groups:",
        len(data["optimization"]["comparison_groups"])
    )

    print(
        "Available waveforms:",
        data["waveforms"]["waveform_count"]
    )

    print(
        "Source consistency:",
        data["source_report_consistency_status"]
    )

    print(
        "Extraction status:",
        data["data_extraction_status"]
    )

    print("=" * 65)


if __name__ == "__main__":

    try:

        data = extract_visualization_data()

        print_extraction_summary(data)

    except KeyboardInterrupt:

        print("\nData extraction interrupted.")

        raise SystemExit(130)

    except Exception as error:

        print("\nVisualization data extraction failed.")

        print(f"{type(error).__name__}: {error}")

        raise SystemExit(1)
