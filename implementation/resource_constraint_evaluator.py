import json
import math
from pathlib import Path

from implementation.resource_analyzer import analyze_resources
from implementation.primitive_analyzer import analyze_primitives


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "implementation"


def evaluate_resource_constraints(
    configuration,
    resource_results,
    primitive_results
):

    family = configuration["target"]["family"]

    limits = configuration[
        "requirements"
    ]["resource_limits_percent"]

    native_resources = {
        resource["resource_name"]: resource
        for resource in resource_results["resources"]
    }

    mapped = primitive_results[
        "mapped_analysis"
    ]["resource_counts"]

    routed = primitive_results[
        "routed_analysis"
    ]["physical_resources"]

    evaluations = []

    def evaluate(
        category,
        native_name,
        used_override=None,
        basis="Post-route utilisation"
    ):

        limit = float(limits[category])

        if not math.isfinite(limit) or not 0 <= limit <= 100:

            raise ValueError(
                f"Invalid resource limit: {category}"
            )

        native = native_resources.get(native_name)

        if native is None:

            used = None
            available = None
            utilization = None
            margin = None
            status = "NOT_AVAILABLE"

        else:

            used = (
                native["used"]
                if used_override is None
                else used_override
            )

            available = native["available"]

            if available == 0:

                utilization = None
                margin = None

                status = (
                    "NOT_APPLICABLE"
                    if used == 0
                    else "FAIL"
                )

            else:

                utilization = (
                    used / available
                ) * 100

                margin = limit - utilization

                status = (
                    "PASS"
                    if utilization <= limit
                    else "FAIL"
                )

        evaluations.append({
            "resource_category": category,
            "native_resource": native_name,
            "measurement_basis": basis,
            "used": used,
            "available": available,
            "utilization_percent": utilization,
            "maximum_allowed_percent": limit,
            "margin_percentage_points": margin,
            "status": status
        })

    if family == "iCE40":

        if "LUT" in limits:

            evaluate(
                "LUT",
                "ICESTORM_LC",
                used_override=mapped["LUT"],
                basis="Mapped LUT count / LC capacity (estimate)"
            )

        if "FF" in limits:

            evaluate(
                "FF",
                "ICESTORM_LC",
                used_override=routed["enabled_flip_flops"],
                basis="Enabled flip-flops / LC capacity"
            )

        if "DSP" in limits:

            evaluate(
                "DSP",
                "ICESTORM_DSP"
            )

        if "BRAM" in limits:

            evaluate(
                "BRAM",
                "ICESTORM_RAM"
            )

    elif family == "ECP5":

        if "LUT" in limits:

            evaluate(
                "LUT",
                "TRELLIS_COMB",
                basis="Packed combinational cell utilisation"
            )

        if "FF" in limits:

            evaluate(
                "FF",
                "TRELLIS_FF"
            )

        if "DSP" in limits:

            evaluate(
                "DSP",
                "MULT18X18D"
            )

            evaluate(
                "DSP",
                "ALU54B"
            )

        if "BRAM" in limits:

            evaluate(
                "BRAM",
                "DP16KD"
            )

    else:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    failed_constraints = [
        item
        for item in evaluations
        if item["status"] == "FAIL"
    ]

    unavailable_constraints = [
        item
        for item in evaluations
        if item["status"] == "NOT_AVAILABLE"
    ]

    passed_constraints = [
        item
        for item in evaluations
        if item["status"] == "PASS"
    ]

    physical_status = resource_results[
        "overall_capacity_status"
    ]

    if failed_constraints or physical_status == "FAIL":

        overall_status = "FAIL"

    elif (
        unavailable_constraints
        or physical_status != "PASS"
    ):

        overall_status = "INCOMPLETE"

    elif passed_constraints:

        overall_status = "PASS"

    else:

        overall_status = "NOT_APPLICABLE"

    return {
        "family": family,
        "device": configuration["target"]["device"],
        "configured_limits_percent": limits,
        "constraint_evaluations": evaluations,
        "total_evaluations": len(evaluations),
        "passed_constraints": passed_constraints,
        "failed_constraints": failed_constraints,
        "unavailable_constraints": unavailable_constraints,
        "physical_capacity_status": physical_status,
        "overall_constraint_status": overall_status
    }


def print_constraint_report(results):

    print("\n" + "=" * 60)
    print("FPGA RESOURCE CONSTRAINT REPORT")
    print("=" * 60)

    print(f"\nTarget device: {results['device']}")

    for item in results["constraint_evaluations"]:

        print(
            f"\nResource: {item['resource_category']}"
        )

        print(
            f"Native resource: {item['native_resource']}"
        )

        print(
            f"Measurement: {item['measurement_basis']}"
        )

        print(f"Used: {item['used']}")
        print(f"Available: {item['available']}")

        utilization = item["utilization_percent"]

        if utilization is not None:

            print(f"Utilisation: {utilization:.4f}%")

            print(
                f"Remaining margin: "
                f"{item['margin_percentage_points']:.4f}"
                f" percentage points"
            )

        else:

            print("Utilisation: Not available")

        print(
            f"Maximum allowed: "
            f"{item['maximum_allowed_percent']:.2f}%"
        )

        print(f"Status: {item['status']}")

    print("\n--- CONSTRAINT SUMMARY ---")

    print(
        f"Total evaluations: "
        f"{results['total_evaluations']}"
    )

    print(
        f"Passed: "
        f"{len(results['passed_constraints'])}"
    )

    print(
        f"Failed: "
        f"{len(results['failed_constraints'])}"
    )

    print(
        f"Unavailable: "
        f"{len(results['unavailable_constraints'])}"
    )

    print(
        f"Physical capacity status: "
        f"{results['physical_capacity_status']}"
    )

    print(
        f"Overall constraint status: "
        f"{results['overall_constraint_status']}"
    )


def save_constraint_report(results):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    report_path = (
        OUTPUT_DIR / "fpga_resource_constraint_report.json"
    )

    with open(report_path, "w", encoding="utf-8") as file:

        json.dump(results, file, indent=4)

    print(f"\nConstraint report saved: {report_path}")

    return report_path


if __name__ == "__main__":

    configuration_path = (
        PROJECT_ROOT / "outputs" / "fpga_configuration.json"
    )

    implementation_report_path = (
        OUTPUT_DIR / "fpga_implementation_report.json"
    )

    with open(
        configuration_path, "r", encoding="utf-8"
    ) as file:

        configuration = json.load(file)

    with open(
        implementation_report_path, "r", encoding="utf-8"
    ) as file:

        implementation_report = json.load(file)

    if (
        configuration["target"] != implementation_report["target"]
        or configuration["design"] != implementation_report["design"]
        or configuration["requirements"] != implementation_report["requirements"]
    ):

        raise ValueError(
            "Configuration and implementation report do not match."
        )

    resource_results = analyze_resources(
        implementation_report[
            "implementation_results"
        ]["pnr_report"]
    )

    primitive_results = analyze_primitives(
        implementation_report[
            "synthesis_results"
        ]["mapped_netlist"],

        implementation_report[
            "implementation_results"
        ]["routed_netlist"],

        configuration["design"]["top_module"],

        configuration["target"]["family"]
    )

    results = evaluate_resource_constraints(
        configuration,
        resource_results,
        primitive_results
    )

    print_constraint_report(results)

    save_constraint_report(results)