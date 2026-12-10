import json
from pathlib import Path

from implementation.ecp5_runner import (
    synthesize_ecp5,
    implement_ecp5
)

from implementation.ice40_runner import (
    synthesize_ice40,
    implement_ice40
)

from implementation.timing_analyzer import (
    analyze_timing,
    print_timing_report,
    save_timing_report
)

from implementation.resource_analyzer import (
    analyze_resources,
    print_resource_report,
    save_resource_report
)

from implementation.primitive_analyzer import (
    analyze_primitives,
    print_primitive_report,
    save_primitive_report
)

from implementation.resource_constraint_evaluator import (
    evaluate_resource_constraints,
    print_constraint_report,
    save_constraint_report
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "implementation"


SYNTHESIS_RUNNERS = {
    "ECP5": synthesize_ecp5,
    "iCE40": synthesize_ice40
}


IMPLEMENTATION_RUNNERS = {
    "ECP5": implement_ecp5,
    "iCE40": implement_ice40
}


ANALYSIS_REPORTS = [
    "fpga_implementation_report.json",
    "fpga_timing_report.json",
    "fpga_resource_report.json",
    "fpga_primitive_report.json",
    "fpga_resource_constraint_report.json"
]


def clear_analysis_reports():

    for filename in ANALYSIS_REPORTS:

        (OUTPUT_DIR / filename).unlink(
            missing_ok=True
        )


def run_fpga_synthesis(configuration):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = (
        OUTPUT_DIR / "fpga_synthesis_report.json"
    )

    report_path.unlink(missing_ok=True)

    clear_analysis_reports()

    family = configuration["target"]["family"]

    if family not in SYNTHESIS_RUNNERS:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    synthesis_runner = SYNTHESIS_RUNNERS[family]

    synthesis_results = synthesis_runner(
        configuration
    )

    report = {
        "stage": "FPGA-specific synthesis",
        "target": configuration["target"],
        "design": configuration["design"],
        "requirements": configuration["requirements"],
        "advanced_configuration": configuration["advanced"],
        "rtl_parameters": configuration["rtl_parameters"],
        "synthesis_results": synthesis_results,
        "pipeline_status": "SUCCESS"
    }

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=4)

    print(
        f"\nFPGA synthesis report saved: {report_path}"
    )

    return report


def run_fpga_implementation(
    configuration,
    synthesis_report
):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    clear_analysis_reports()

    report_path = (
        OUTPUT_DIR / "fpga_implementation_report.json"
    )

    if synthesis_report["pipeline_status"] != "SUCCESS":

        raise RuntimeError(
            "FPGA synthesis was unsuccessful."
        )

    validation_fields = {
        "target": "target",
        "design": "design",
        "advanced_configuration": "advanced",
        "rtl_parameters": "rtl_parameters"
    }

    for report_key, config_key in validation_fields.items():

        if (
            synthesis_report[report_key]
            != configuration[config_key]
        ):

            raise ValueError(
                f"Synthesis configuration mismatch: "
                f"{report_key}"
            )

    family = configuration["target"]["family"]

    if family not in IMPLEMENTATION_RUNNERS:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    implementation_runner = IMPLEMENTATION_RUNNERS[
        family
    ]

    synthesis_results = synthesis_report[
        "synthesis_results"
    ]

    # Packing, placement and routing

    implementation_results = implementation_runner(
        configuration,
        synthesis_results
    )

    pnr_report_path = implementation_results[
        "pnr_report"
    ]

    mapped_netlist_path = synthesis_results[
        "mapped_netlist"
    ]

    routed_netlist_path = implementation_results[
        "routed_netlist"
    ]

    top_module = configuration["design"]["top_module"]

    # Post-route timing analysis

    timing_results = analyze_timing(
        pnr_report_path
    )

    print_timing_report(timing_results)

    timing_report_path = save_timing_report(
        timing_results
    )

    # Native physical resource analysis

    resource_results = analyze_resources(
        pnr_report_path
    )

    # Individual hardware primitive analysis

    primitive_results = analyze_primitives(
        mapped_netlist_path,
        routed_netlist_path,
        top_module,
        family
    )

    print_primitive_report(primitive_results)

    primitive_report_path = save_primitive_report(
        primitive_results
    )

    # User-defined resource constraint evaluation

    constraint_results = evaluate_resource_constraints(
        configuration,
        resource_results,
        primitive_results
    )

    resource_results["user_constraint_status"] = (
        constraint_results["overall_constraint_status"]
    )

    print_resource_report(resource_results)

    resource_report_path = save_resource_report(
        resource_results
    )

    print_constraint_report(constraint_results)

    constraint_report_path = save_constraint_report(
        constraint_results
    )

    # Consolidated implementation status

    timing_status = timing_results[
        "overall_clock_timing_status"
    ]

    resource_status = constraint_results[
        "overall_constraint_status"
    ]

    if (
        timing_status == "FAIL"
        or resource_status == "FAIL"
    ):

        requirement_status = "FAIL"

    elif (
        timing_status == "PASS"
        and resource_status == "PASS"
    ):

        requirement_status = "PASS"

    elif (
        timing_status == "NOT_APPLICABLE"
        and resource_status == "PASS"
    ):

        requirement_status = "PASS_WITHOUT_CLOCK_TIMING"

    else:

        requirement_status = "INCOMPLETE"

    # Consolidated implementation report

    report = {
        "stage": "FPGA implementation",

        "target": configuration["target"],

        "design": configuration["design"],

        "requirements": configuration["requirements"],

        "constraints": configuration["constraints"],

        "advanced_configuration": configuration["advanced"],

        "rtl_parameters": configuration["rtl_parameters"],

        "synthesis_results": synthesis_results,

        "implementation_results": implementation_results,

        "timing_analysis": timing_results,

        "resource_analysis": resource_results,

        "primitive_analysis": primitive_results,

        "resource_constraint_analysis": constraint_results,

        "timing_report": str(timing_report_path),

        "resource_report": str(resource_report_path),

        "primitive_report": str(primitive_report_path),

        "resource_constraint_report": str(
            constraint_report_path
        ),

        "timing_status": timing_status,

        "resource_status": resource_status,

        "requirement_status": requirement_status,

        "pipeline_status": "SUCCESS"
    }

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=4)

    # Final implementation summary

    print("\n" + "=" * 60)

    print("FPGA IMPLEMENTATION SUMMARY")

    print("=" * 60)

    print(f"\nFPGA family: {family}")

    print(
        f"Target device: "
        f"{configuration['target']['device']}"
    )

    print("Synthesis status: SUCCESS")

    print("Implementation status: SUCCESS")

    print(f"Timing status: {timing_status}")

    print(f"Resource status: {resource_status}")

    print(
        f"Requirement status: {requirement_status}"
    )

    fmax = timing_results[
        "minimum_reported_fmax_mhz"
    ]

    if fmax is not None:

        print(f"Minimum reported Fmax: {fmax:.3f} MHz")

    else:

        print("Minimum reported Fmax: Not applicable")

    print("\nGenerated reports:")

    print(f"Timing report: {timing_report_path}")

    print(f"Resource report: {resource_report_path}")

    print(f"Primitive report: {primitive_report_path}")

    print(
        f"Resource constraint report: "
        f"{constraint_report_path}"
    )

    print(f"Implementation report: {report_path}")

    return report


def run_fpga_pipeline(configuration):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    synthesis_report = run_fpga_synthesis(
        configuration
    )

    implementation_report = run_fpga_implementation(
        configuration,
        synthesis_report
    )

    return implementation_report


if __name__ == "__main__":

    configuration_path = (
        PROJECT_ROOT
        / "outputs"
        / "fpga_configuration.json"
    )

    if not configuration_path.is_file():

        raise FileNotFoundError(
            "FPGA configuration not found. "
            "Run main.py first."
        )

    with open(
        configuration_path,
        "r",
        encoding="utf-8"
    ) as file:

        configuration = json.load(file)

    run_fpga_pipeline(configuration)