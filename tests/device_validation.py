
import argparse
import json
import math
import shutil
import subprocess
import sys

from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

VALIDATION_DIR = (
    PROJECT_ROOT / "outputs" / "device_validation"
)

TARGET_FREQUENCY = 12.0


DEVICE_GROUPS = {
    "ECP5": {
        "family": "ECP5",
        "devices": [
            "LFE5U-12F",
            "LFE5U-25F",
            "LFE5U-45F",
            "LFE5U-85F"
        ]
    },
    "LP": {
        "family": "iCE40",
        "devices": [
            "LP384",
            "LP1K",
            "LP4K",
            "LP8K"
        ]
    },
    "HX": {
        "family": "iCE40",
        "devices": [
            "HX1K",
            "HX4K",
            "HX8K"
        ]
    },
    "UP": {
        "family": "iCE40",
        "devices": [
            "UP3K",
            "UP5K"
        ]
    }
}


def load_json(path):

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def save_json(data, path):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)


def require(condition, message):

    if not condition:
        raise RuntimeError(message)


def prepare_workspace(workspace):

    workspace.mkdir(
        parents=True,
        exist_ok=False
    )

    source_directories = [
        "config",
        "implementation",
        "rtl",
        "analysis",
        "optimization",
        "verification"
    ]

    for directory in source_directories:

        shutil.copytree(
            PROJECT_ROOT / directory,
            workspace / directory,
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc"
            )
        )

    for filename in [
        "error_handler.py",
        "input_handler.py",
        "report_generator.py"
    ]:

        shutil.copy2(
            PROJECT_ROOT / filename,
            workspace / filename
        )

    tests_dir = workspace / "tests"
    tests_dir.mkdir()

    shutil.copy2(
        PROJECT_ROOT / "tests" / "device_validation.v",
        tests_dir / "device_validation.v"
    )

    (workspace / "outputs").mkdir()


def build_configuration(family, device, workspace):

    registry = load_json(
        PROJECT_ROOT / "config" / "fpga_devices.json"
    )

    family_profile = registry[family]

    capabilities = dict(
        family_profile["devices"][device]
    )

    resources = ["LUT", "FF"]

    if capabilities["dsp_supported"]:
        resources.append("DSP")

    if capabilities["bram_supported"]:
        resources.append("BRAM")

    configuration = {
        "target": {
            "family": family,
            "device": device,
            "device_flag": capabilities["device_flag"],
            "validated": capabilities["validated"]
        },

        "toolchain": family_profile["toolchain"],

        "capabilities": capabilities,

        "requirements": {
            "target_frequency_mhz": TARGET_FREQUENCY,
            "target_period_ns": 1000 / TARGET_FREQUENCY,
            "optimisation_objective": "Balanced",
            "resource_limits_percent": {
                resource: 100.0
                for resource in resources
            }
        },

        "rtl_parameters": {
            "overrides": {},
            "exploration_ranges": {}
        },

        "constraints": {
            "file": None,
            "analysis_only": True
        },

        "advanced": {
            "package": None,
            "speed_grade": None,
            "synthesis_strategy": "Default",

            "dsp_mapping": (
                "Auto"
                if capabilities["dsp_supported"]
                else "Unsupported"
            ),

            "bram_mapping": (
                "Auto"
                if capabilities["bram_supported"]
                else "Unsupported"
            ),

            "pnr_effort": "Standard",
            "max_iterations": 20,
            "exploration_strategy": "Quick",
            "placement_seed": 1
        },

        "design": {
            "rtl_files": [
                str(
                    (
                        workspace
                        / "tests"
                        / "device_validation.v"
                    ).resolve()
                )
            ],

            "top_module": "device_validation"
        }
    }

    return configuration


def validate_artifact(path, workspace):

    path = Path(path).resolve()

    require(
        path.is_relative_to(workspace.resolve()),
        f"Artifact outside test workspace: {path}"
    )

    require(
        path.is_file(),
        f"Artifact missing: {path}"
    )

    require(
        path.stat().st_size > 0,
        f"Artifact empty: {path}"
    )

    return {
        "path": str(path),
        "size_bytes": path.stat().st_size
    }


def validate_implementation(
    report,
    configuration,
    workspace
):

    require(
        report["target"] == configuration["target"],
        "Target configuration mismatch."
    )

    require(
        report["design"] == configuration["design"],
        "RTL design mismatch."
    )

    require(
        report["requirements"]
        == configuration["requirements"],
        "Requirement configuration mismatch."
    )

    require(
        report["pipeline_status"] == "SUCCESS",
        "Implementation pipeline unsuccessful."
    )

    synthesis = report["synthesis_results"]

    implementation = report["implementation_results"]

    require(
        synthesis["status"] == "SUCCESS",
        "FPGA synthesis unsuccessful."
    )

    require(
        implementation["status"] == "SUCCESS",
        "Placement and routing unsuccessful."
    )

    for result in [synthesis, implementation]:

        require(
            result["family"]
            == configuration["target"]["family"],
            "FPGA family mismatch."
        )

        require(
            result["device"]
            == configuration["target"]["device"],
            "FPGA device mismatch."
        )

    require(
        implementation["analysis_only"] is True,
        "Expected analysis-only implementation."
    )

    fmax = report["timing_analysis"][
        "minimum_reported_fmax_mhz"
    ]

    require(
        isinstance(fmax, (int, float))
        and math.isfinite(fmax)
        and fmax > 0,
        "Invalid or missing Fmax."
    )

    artifacts = {}

    artifact_paths = {
        "mapped_netlist": synthesis["mapped_netlist"],
        "synthesis_log": synthesis["synthesis_log"],

        "routed_netlist": implementation["routed_netlist"],

        "routed_configuration": (
            implementation["routed_configuration"]
        ),

        "pnr_report": implementation["pnr_report"],
        "pnr_log": implementation["pnr_log"],

        "timing_report": report["timing_report"],
        "resource_report": report["resource_report"],
        "primitive_report": report["primitive_report"],

        "resource_constraint_report": (
            report["resource_constraint_report"]
        ),

        "implementation_report": (
            workspace
            / "outputs"
            / "implementation"
            / "fpga_implementation_report.json"
        ),

        "synthesis_report": (
            workspace
            / "outputs"
            / "implementation"
            / "fpga_synthesis_report.json"
        )
    }

    for name, path in artifact_paths.items():

        artifacts[name] = validate_artifact(
            path,
            workspace
        )

    raw_pnr_report = load_json(
        implementation["pnr_report"]
    )

    utilization = raw_pnr_report.get(
        "utilization",
        {}
    )

    require(
        isinstance(utilization, dict)
        and bool(utilization),
        "Missing physical resource utilization."
    )

    result = {
        "pipeline_status": report["pipeline_status"],
        "synthesis_status": synthesis["status"],

        "implementation_status": (
            implementation["status"]
        ),

        "timing_status": report["timing_status"],
        "resource_status": report["resource_status"],

        "requirement_status": (
            report["requirement_status"]
        ),

        "target_frequency_mhz": TARGET_FREQUENCY,
        "achieved_fmax_mhz": fmax,

        "frequency_margin_mhz": (
            fmax - TARGET_FREQUENCY
        ),

        "physical_utilization": utilization,

        "resource_analysis": (
            report["resource_analysis"]
        ),

        "primitive_analysis": (
            report["primitive_analysis"]
        ),

        "total_validated_artifacts": len(artifacts),
        "artifacts": artifacts,

        "analysis_only": True,
        "deployment_ready": False
    }

    return result


def test_device(family, device, run_directory):

    workspace = run_directory / device

    result = {
        "family": family,
        "device": device,
        "validation_status": "FAIL",
        "workspace": str(workspace),
        "pipeline_status": "NOT_CONFIRMED",
        "error": None
    }

    print("\n" + "=" * 60)
    print(f"TESTING DEVICE: {family} / {device}")
    print("=" * 60)

    try:

        prepare_workspace(workspace)

        configuration = build_configuration(
            family,
            device,
            workspace
        )

        configuration_path = (
            workspace
            / "outputs"
            / "fpga_configuration.json"
        )

        save_json(
            configuration,
            configuration_path
        )

        log_path = workspace / "execution_log.txt"

        result["execution_log"] = str(log_path)

        with open(
            log_path,
            "w",
            encoding="utf-8"
        ) as log:

            process = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "implementation.implementation_engine"
                ],

                cwd=workspace,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=1200
            )

        result["return_code"] = process.returncode

        require(
            process.returncode == 0,
            f"Pipeline exited with code "
            f"{process.returncode}. Check execution log."
        )

        report_path = (
            workspace
            / "outputs"
            / "implementation"
            / "fpga_implementation_report.json"
        )

        report = load_json(report_path)

        metrics = validate_implementation(
            report,
            configuration,
            workspace
        )

        result.update(metrics)

        require(
            result["timing_status"] == "PASS",
            "Target clock timing requirement not met."
        )

        require(
            result["resource_status"] == "PASS",
            "Resource requirements not met."
        )

        require(
            result["requirement_status"] == "PASS",
            "Overall requirements not met."
        )

        require(
            result["achieved_fmax_mhz"]
            >= TARGET_FREQUENCY,
            "Achieved Fmax below target frequency."
        )

        result["validation_status"] = "PASS"

        print(f"Device: {device}")
        print("Synthesis: SUCCESS")
        print("Placement and routing: SUCCESS")

        print(
            f"Fmax: "
            f"{result['achieved_fmax_mhz']:.3f} MHz"
        )

        print(
            f"Timing: {result['timing_status']}"
        )

        print(
            f"Resources: {result['resource_status']}"
        )

        print(
            f"Validated artifacts: "
            f"{result['total_validated_artifacts']}"
        )

        print("DEVICE VALIDATION: PASS")

    except Exception as error:

        result["error"] = str(error)
        result["error_type"] = type(error).__name__

        print(f"DEVICE VALIDATION: FAIL")
        print(f"Reason: {error}")

    save_json(
        result,
        workspace / "device_validation_result.json"
    )

    return result


def run_validation(group_names):

    run_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    run_directory = VALIDATION_DIR / run_id

    run_directory.mkdir(
        parents=True,
        exist_ok=False
    )

    results = []

    summary_path = (
        run_directory
        / "device_validation_summary.json"
    )

    for group_name in group_names:

        group = DEVICE_GROUPS[group_name]

        print("\n" + "#" * 60)
        print(f"DEVICE GROUP: {group_name}")
        print("#" * 60)

        for device in group["devices"]:

            result = test_device(
                group["family"],
                device,
                run_directory
            )

            results.append(result)

            passed = sum(
                item["validation_status"] == "PASS"
                for item in results
            )

            failed = len(results) - passed

            summary = {
                "run_id": run_id,
                "groups": group_names,
                "target_frequency_mhz": TARGET_FREQUENCY,
                "analysis_only": True,
                "total_tested": len(results),
                "total_passed": passed,
                "total_failed": failed,
                "device_results": results
            }

            save_json(summary, summary_path)

    print("\n" + "=" * 60)
    print("CONSOLIDATED DEVICE VALIDATION SUMMARY")
    print("=" * 60)

    for result in results:

        fmax = result.get("achieved_fmax_mhz")

        frequency = (
            f"{fmax:.3f} MHz"
            if fmax is not None
            else "Unavailable"
        )

        print(
            f"{result['device']:<15} "
            f"{result['validation_status']:<8} "
            f"Fmax: {frequency}"
        )

    print("\nTotal tested:", len(results))
    print("Total passed:", passed)
    print("Total failed:", failed)

    print(f"\nSummary report: {summary_path}")

    return 0 if failed == 0 else 1


def main():

    parser = argparse.ArgumentParser(
        description="Stage 2 FPGA device validation"
    )

    parser.add_argument(
        "group",
        choices=[
            "ECP5",
            "LP",
            "HX",
            "UP",
            "ALL"
        ]
    )

    arguments = parser.parse_args()

    groups = (
        list(DEVICE_GROUPS)
        if arguments.group == "ALL"
        else [arguments.group]
    )

    return run_validation(groups)


if __name__ == "__main__":
    sys.exit(main())
