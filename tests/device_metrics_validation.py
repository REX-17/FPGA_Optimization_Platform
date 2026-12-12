
import json
import math

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

VALIDATION_DIR = (
    PROJECT_ROOT / "outputs" / "device_validation"
)

REGISTRY_PATH = (
    PROJECT_ROOT / "config" / "fpga_devices.json"
)


def load_json(path):

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def require(condition, message):

    if not condition:
        raise RuntimeError(message)


def collect_latest_results():

    results = {}

    summary_files = sorted(
        VALIDATION_DIR.glob(
            "*/device_validation_summary.json"
        )
    )

    for path in summary_files:

        summary = load_json(path)

        for result in summary["device_results"]:

            key = (
                result["family"],
                result["device"]
            )

            results[key] = result

    return results


def validate_metrics(result):

    require(
        result["validation_status"] == "PASS",
        "Original device validation failed."
    )

    require(
        result["pipeline_status"] == "SUCCESS",
        "Pipeline unsuccessful."
    )

    require(
        result["synthesis_status"] == "SUCCESS",
        "Synthesis unsuccessful."
    )

    require(
        result["implementation_status"] == "SUCCESS",
        "Implementation unsuccessful."
    )

    require(
        result["timing_status"] == "PASS",
        "Timing validation failed."
    )

    require(
        result["resource_status"] == "PASS",
        "Resource validation failed."
    )

    require(
        result["requirement_status"] == "PASS",
        "Requirements not satisfied."
    )

    target = result["target_frequency_mhz"]
    fmax = result["achieved_fmax_mhz"]
    margin = result["frequency_margin_mhz"]

    require(
        math.isfinite(target)
        and target == 12.0,
        "Unexpected target frequency."
    )

    require(
        math.isfinite(fmax)
        and fmax >= target,
        "Invalid achieved Fmax."
    )

    require(
        math.isclose(
            margin,
            fmax - target,
            rel_tol=1e-9,
            abs_tol=1e-9
        ),
        "Frequency margin mismatch."
    )

    utilization = result["physical_utilization"]

    require(
        isinstance(utilization, dict)
        and bool(utilization),
        "Missing resource utilization."
    )

    total_resources = 0

    for name, resource in utilization.items():

        used = resource["used"]
        available = resource["available"]

        require(
            isinstance(used, (int, float))
            and math.isfinite(used)
            and used >= 0,
            f"Invalid used capacity: {name}"
        )

        require(
            isinstance(available, (int, float))
            and math.isfinite(available)
            and available >= 0,
            f"Invalid available capacity: {name}"
        )

        require(
            used <= available,
            f"Resource capacity exceeded: {name}"
        )

        total_resources += used

    require(
        total_resources > 0,
        "No physical resources utilized."
    )

    artifacts = result["artifacts"]

    require(
        len(artifacts) == 12,
        "Unexpected artifact count."
    )

    require(
        result["total_validated_artifacts"]
        == len(artifacts),
        "Artifact count mismatch."
    )

    workspace = Path(result["workspace"]).resolve()

    for name, artifact in artifacts.items():

        path = Path(artifact["path"]).resolve()

        require(
            path.is_relative_to(workspace),
            f"Artifact outside workspace: {name}"
        )

        require(
            path.is_file(),
            f"Missing artifact: {name}"
        )

        require(
            path.stat().st_size > 0,
            f"Empty artifact: {name}"
        )

        require(
            path.stat().st_size
            == artifact["size_bytes"],
            f"Artifact size mismatch: {name}"
        )

    pnr_report = load_json(
        artifacts["pnr_report"]["path"]
    )

    require(
        pnr_report["utilization"] == utilization,
        "Physical utilization report mismatch."
    )

    implementation_report = load_json(
        artifacts["implementation_report"]["path"]
    )

    require(
        implementation_report["target"]["family"]
        == result["family"],
        "FPGA family mismatch."
    )

    require(
        implementation_report["target"]["device"]
        == result["device"],
        "FPGA device mismatch."
    )

    require(
        implementation_report["timing_analysis"][
            "minimum_reported_fmax_mhz"
        ] == fmax,
        "Fmax report mismatch."
    )

    require(
        result["analysis_only"] is True,
        "Unexpected implementation mode."
    )

    require(
        result["deployment_ready"] is False,
        "Incorrect deployment status."
    )

    return {
        "target_frequency_mhz": target,
        "achieved_fmax_mhz": fmax,
        "frequency_margin_mhz": margin,
        "resource_types_checked": len(utilization),
        "artifacts_checked": len(artifacts)
    }


def main():

    registry = load_json(REGISTRY_PATH)

    latest_results = collect_latest_results()

    final_results = []

    print("=" * 65)
    print("CROSS-DEVICE METRICS VALIDATION")
    print("=" * 65)

    for family, profile in registry.items():

        for device in profile["devices"]:

            key = (family, device)

            entry = {
                "family": family,
                "device": device,
                "metrics_validation_status": "FAIL",
                "error": None
            }

            try:

                require(
                    key in latest_results,
                    "Device validation result missing."
                )

                result = latest_results[key]

                metrics = validate_metrics(result)

                entry.update(metrics)

                entry["metrics_validation_status"] = "PASS"

                print(
                    f"{device:<15} PASS   "
                    f"Fmax: "
                    f"{metrics['achieved_fmax_mhz']:.3f} MHz"
                )

            except Exception as error:

                entry["error"] = str(error)

                print(
                    f"{device:<15} FAIL   "
                    f"{error}"
                )

            final_results.append(entry)

    passed = sum(
        item["metrics_validation_status"] == "PASS"
        for item in final_results
    )

    failed = len(final_results) - passed

    report = {
        "total_registered_devices": len(final_results),
        "total_passed": passed,
        "total_failed": failed,
        "analysis_only": True,
        "deployment_ready": False,
        "device_results": final_results
    }

    output_path = (
        VALIDATION_DIR
        / "cross_device_metrics_report.json"
    )

    with open(
        output_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=4)

    print("\nTotal devices:", len(final_results))
    print("Total passed:", passed)
    print("Total failed:", failed)

    print(f"\nReport saved: {output_path}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
