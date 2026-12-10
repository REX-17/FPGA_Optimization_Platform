import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "implementation"


def analyze_resources(report_path):

    report_path = Path(report_path)

    if not report_path.is_file():

        raise FileNotFoundError(
            f"PnR report not found: {report_path}"
        )

    with open(report_path, "r", encoding="utf-8") as file:

        report = json.load(file)

    if "utilization" not in report:

        raise ValueError(
            "Resource utilisation information is missing."
        )

    utilization_data = report["utilization"]

    resource_results = []

    for resource_name, resource_data in utilization_data.items():

        used = resource_data["used"]
        available = resource_data["available"]

        # Validate resource information

        if (
            type(used) is not int
            or type(available) is not int
            or used < 0
            or available < 0
        ):

            raise ValueError(
                f"Invalid resource information: {resource_name}"
            )

        remaining = available - used

        if available > 0:

            utilization_percent = (
                used / available
            ) * 100

            remaining_percent = (
                remaining / available
            ) * 100

        else:

            utilization_percent = None
            remaining_percent = None

        # Evaluate physical resource capacity

        if used > available:

            capacity_status = "EXCEEDED"

        elif available == 0:

            capacity_status = "UNAVAILABLE"

        else:

            capacity_status = "WITHIN_CAPACITY"

        # Classify resource utilisation

        if used > available:

            utilization_level = "OVER_CAPACITY"

        elif available == 0:

            utilization_level = "UNAVAILABLE"

        elif utilization_percent >= 90:

            utilization_level = "CRITICAL"

        elif utilization_percent >= 75:

            utilization_level = "HIGH"

        elif utilization_percent >= 50:

            utilization_level = "MODERATE"

        elif used == 0:

            utilization_level = "UNUSED"

        else:

            utilization_level = "LOW"

        resource_results.append({
            "resource_name": resource_name,
            "used": used,
            "available": available,
            "remaining": remaining,
            "utilization_percent": utilization_percent,
            "remaining_percent": remaining_percent,
            "capacity_status": capacity_status,
            "utilization_level": utilization_level
        })

    # Rank resources by utilisation

    ranked_resources = sorted(
        resource_results,
        key=lambda resource: (
            resource["utilization_percent"]
            if resource["utilization_percent"] is not None
            else -1
        ),
        reverse=True
    )

    available_resources = [
        resource
        for resource in ranked_resources
        if resource["available"] > 0
    ]

    most_utilized_resource = (
        available_resources[0]
        if available_resources else None
    )

    high_utilization_resources = [
        resource
        for resource in resource_results
        if resource["utilization_level"] in [
            "HIGH",
            "CRITICAL",
            "OVER_CAPACITY"
        ]
    ]

    unused_resources = [
        resource
        for resource in resource_results
        if resource["used"] == 0
        and resource["available"] > 0
    ]

    exceeded_resources = [
        resource
        for resource in resource_results
        if resource["capacity_status"] == "EXCEEDED"
    ]

    if not resource_results:

        overall_status = "NOT_AVAILABLE"

    elif exceeded_resources:

        overall_status = "FAIL"

    else:

        overall_status = "PASS"

    return {
        "source_report": str(report_path.resolve()),
        "analysis_type": "Post-route native resource analysis",
        "total_resource_types": len(resource_results),
        "resources": ranked_resources,
        "most_utilized_resource": most_utilized_resource,
        "high_utilization_resources": high_utilization_resources,
        "unused_resources": unused_resources,
        "exceeded_resources": exceeded_resources,
        "overall_capacity_status": overall_status,
        "user_constraint_status": "PENDING_ANALYSIS"
    }


def print_resource_report(results):

    print("\n" + "=" * 60)
    print("FPGA RESOURCE UTILISATION REPORT")
    print("=" * 60)

    print(
        f"\nTotal resource types: "
        f"{results['total_resource_types']}"
    )

    for resource in results["resources"]:

        print("\nResource:", resource["resource_name"])

        print(f"Used: {resource['used']}")
        print(f"Available: {resource['available']}")
        print(f"Remaining: {resource['remaining']}")

        utilization = resource["utilization_percent"]

        if utilization is not None:

            print(f"Utilisation: {utilization:.2f}%")

        else:

            print("Utilisation: Not applicable")

        print(
            f"Utilisation level: "
            f"{resource['utilization_level']}"
        )

        print(
            f"Capacity status: "
            f"{resource['capacity_status']}"
        )

    print("\n--- RESOURCE SUMMARY ---")

    most_utilized = results["most_utilized_resource"]

    if most_utilized is not None:

        print(
            f"Most utilised resource: "
            f"{most_utilized['resource_name']}"
        )

        print(
            f"Maximum utilisation: "
            f"{most_utilized['utilization_percent']:.2f}%"
        )

    print(
        f"High utilisation resources: "
        f"{len(results['high_utilization_resources'])}"
    )

    print(
        f"Unused resource types: "
        f"{len(results['unused_resources'])}"
    )

    print(
        f"Overall capacity status: "
        f"{results['overall_capacity_status']}"
    )

    print(
        f"User constraint status: "
        f"{results['user_constraint_status']}"
    )


def save_resource_report(results):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    report_path = OUTPUT_DIR / "fpga_resource_report.json"

    with open(report_path, "w", encoding="utf-8") as file:

        json.dump(results, file, indent=4)

    print(f"\nResource report saved: {report_path}")

    return report_path


if __name__ == "__main__":

    implementation_report_path = (
        OUTPUT_DIR / "fpga_implementation_report.json"
    )

    if not implementation_report_path.is_file():

        raise FileNotFoundError(
            "Implementation report not found. Run main.py first."
        )

    with open(
        implementation_report_path,
        "r",
        encoding="utf-8"
    ) as file:

        implementation_report = json.load(file)

    pnr_report_path = implementation_report[
        "implementation_results"
    ]["pnr_report"]

    results = analyze_resources(pnr_report_path)

    print_resource_report(results)

    save_resource_report(results)


    