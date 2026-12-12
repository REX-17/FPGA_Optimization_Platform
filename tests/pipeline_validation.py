import sys
import json
import math
import shutil
import tempfile
import subprocess
import py_compile

from pathlib import Path
from copy import deepcopy


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

sys.path.insert(0, str(PROJECT_ROOT))


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def load_json(path):

    require(
        path.is_file(),
        f"Missing report: {path}"
    )

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def save_json(path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        json.dumps(data, indent=4),
        encoding="utf-8"
    )


# ==================================================
# T1 - PREVIOUS VALIDATION REPORTS
# ==================================================

def test_previous_reports(workspace):

    reports = [

        (
            OUTPUT_DIR
            / "device_validation"
            / "cross_device_metrics_report.json",
            "total_passed",
            "total_failed",
            13
        ),

        (
            OUTPUT_DIR
            / "yosys_regression_report.json",
            "passed",
            "failed",
            4
        ),

        (
            OUTPUT_DIR
            / "configuration_validation_report.json",
            "passed",
            "failed",
            8
        ),

        (
            OUTPUT_DIR
            / "exploration_error_validation_report.json",
            "passed",
            "failed",
            10
        )
    ]

    for path, passed_key, failed_key, expected in reports:

        report = load_json(path)

        require(
            report[passed_key] == expected,
            f"Incorrect passed count: {path.name}"
        )

        require(
            report[failed_key] == 0,
            f"Previous validation failures: {path.name}"
        )

        print(
            f"  {path.name}: "
            f"{expected}/{expected} passed"
        )

    return "All four previous validation reports consistent"


# ==================================================
# T2 - PYTHON SOURCE VALIDATION
# ==================================================

def test_source_syntax(workspace):

    source_directories = [

        "rtl",
        "analysis",
        "config",
        "implementation",
        "optimization",
        "verification",
        "tests"
    ]

    files = list(
        PROJECT_ROOT.glob("*.py")
    )

    for directory in source_directories:

        files.extend(
            (PROJECT_ROOT / directory).rglob("*.py")
        )

    require(
        len(files) > 0,
        "No Python source files found"
    )

    for index, path in enumerate(files):

        py_compile.compile(

            str(path),

            cfile=str(
                workspace
                / "compiled"
                / f"source_{index}.pyc"
            ),

            doraise=True
        )

    return f"{len(files)} Python source files compiled successfully"


# ==================================================
# CONFIGURATION RECOVERY
# ==================================================

def find_validated_configuration(device):

    validation_directory = (
        OUTPUT_DIR / "device_validation"
    )

    candidates = sorted(

        validation_directory.rglob(
            "fpga_configuration.json"
        ),

        key=lambda path: path.stat().st_mtime,

        reverse=True
    )

    for path in candidates:

        configuration = load_json(path)

        if configuration.get(
            "target", {}
        ).get("device") == device:

            implementation_path = (

                path.parent

                / "implementation"

                / "fpga_implementation_report.json"
            )

            if not implementation_path.is_file():
                continue

            implementation = load_json(
                implementation_path
            )

            if implementation.get(
                "pipeline_status"
            ) != "SUCCESS":
                continue

            if implementation.get(
                "requirement_status"
            ) != "PASS":
                continue

            if implementation.get(
                "target"
            ) != configuration.get("target"):
                continue

            if implementation.get(
                "design"
            ) != configuration.get("design"):
                continue

            if implementation.get(
                "requirements"
            ) != configuration.get("requirements"):
                continue

            return configuration

    raise FileNotFoundError(
        f"No successful preserved configuration "
        f"found for {device}"
    )


# ==================================================
# ISOLATED IMPLEMENTATION WORKSPACE
# ==================================================

def prepare_workspace(
    workspace,
    configuration
):

    workspace.mkdir(
        parents=True,
        exist_ok=True
    )

    directories = [

        "config",
        "implementation",
        "rtl",
        "analysis",
        "optimization",
        "verification"
    ]

    for directory in directories:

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

    rtl_directory = workspace / "tests"

    rtl_directory.mkdir(exist_ok=True)

    rtl_source = (

        PROJECT_ROOT

        / "tests"

        / "device_validation.v"
    )

    require(
        rtl_source.is_file(),
        "Device validation RTL not found"
    )

    rtl_destination = (

        rtl_directory

        / "device_validation.v"
    )

    shutil.copy2(
        rtl_source,
        rtl_destination
    )

    configuration = deepcopy(configuration)

    require(

        configuration["design"]["top_module"]
        == "device_validation",

        "Unexpected validation top module"
    )

    configuration["design"]["rtl_files"] = [
        str(rtl_destination.resolve())
    ]

    configuration["advanced"][
        "placement_seed"
    ] = 1

    configuration["constraints"] = {

        "file": None,

        "analysis_only": True
    }

    configuration["target"]["validated"] = True

    save_json(

        workspace
        / "outputs"
        / "fpga_configuration.json",

        configuration
    )

    return configuration


# ==================================================
# IMPLEMENTATION EXECUTION
# ==================================================

def run_implementation(
    workspace,
    configuration
):

    prepared_configuration = prepare_workspace(
        workspace,
        configuration
    )

    command = [

        sys.executable,

        "-m",

        "implementation.implementation_engine"
    ]

    result = subprocess.run(

        command,

        cwd=workspace,

        capture_output=True,

        text=True,

        errors="replace",

        timeout=1200
    )

    log_path = workspace / "execution_log.txt"

    log_path.write_text(

        result.stdout + "\n" + result.stderr,

        encoding="utf-8"
    )

    require(

        result.returncode == 0,

        "Implementation execution failed:\n"
        + (result.stdout + "\n" + result.stderr)[-3000:]
    )

    report_path = (

        workspace

        / "outputs"

        / "implementation"

        / "fpga_implementation_report.json"
    )

    report = load_json(report_path)

    require(

        report["pipeline_status"] == "SUCCESS",

        "Implementation pipeline unsuccessful"
    )

    require(

        report["target"]
        == prepared_configuration["target"],

        "Target configuration mismatch"
    )

    require(

        report["design"]
        == prepared_configuration["design"],

        "Design configuration mismatch"
    )

    require(

        report["requirements"]
        == prepared_configuration["requirements"],

        "Implementation requirements mismatch"
    )

    require(

        report["timing_status"] == "PASS",

        "Timing requirements not satisfied"
    )

    require(

        report["resource_status"] == "PASS",

        "Resource requirements not satisfied"
    )

    require(

        report["requirement_status"] == "PASS",

        "Overall requirements not satisfied"
    )

    return report


# ==================================================
# METRIC EXTRACTION
# ==================================================

def extract_metrics(report):

    timing = report["timing_analysis"]

    fmax = timing[
        "minimum_reported_fmax_mhz"
    ]

    require(

        isinstance(fmax, (int, float))

        and math.isfinite(fmax)

        and fmax > 0,

        "Invalid reported Fmax"
    )

    raw_report = load_json(

        Path(
            report["implementation_results"][
                "pnr_report"
            ]
        )
    )

    utilization = raw_report["utilization"]

    resources = {}

    for name, details in utilization.items():

        resources[name] = {

            "used": details["used"],

            "available": details["available"]
        }

    return {

        "fmax_mhz": fmax,

        "native_resources": resources,

        "timing_status":
            report["timing_status"],

        "resource_status":
            report["resource_status"],

        "requirement_status":
            report["requirement_status"]
    }


# ==================================================
# T3 AND T4 - REPRODUCIBILITY
# ==================================================

def test_reproducibility(
    workspace,
    device,
    collected_reports
):

    configuration = find_validated_configuration(
        device
    )

    print(f"  Target: {device}")

    print("  Executing implementation 1/2...")

    first = run_implementation(

        workspace / device / "run_1",

        configuration
    )

    print("  Executing implementation 2/2...")

    second = run_implementation(

        workspace / device / "run_2",

        configuration
    )

    first_metrics = extract_metrics(first)

    second_metrics = extract_metrics(second)

    require(

        math.isclose(

            first_metrics["fmax_mhz"],

            second_metrics["fmax_mhz"],

            rel_tol=1e-6,

            abs_tol=1e-6
        ),

        "Fmax reproducibility mismatch: "
        f"{first_metrics['fmax_mhz']} vs "
        f"{second_metrics['fmax_mhz']}"
    )

    require(

        first_metrics["native_resources"]

        == second_metrics["native_resources"],

        "Resource utilization reproducibility mismatch"
    )

    for key in [

        "timing_status",

        "resource_status",

        "requirement_status"
    ]:

        require(

            first_metrics[key] == second_metrics[key],

            f"Status reproducibility mismatch: {key}"
        )

    collected_reports[device] = [

        first,

        second
    ]

    print(

        f"  Run 1 Fmax: "
        f"{first_metrics['fmax_mhz']:.6f} MHz"
    )

    print(

        f"  Run 2 Fmax: "
        f"{second_metrics['fmax_mhz']:.6f} MHz"
    )

    return {

        "device": device,

        "placement_seed": 1,

        "run_1": first_metrics,

        "run_2": second_metrics,

        "reproducibility_status": "PASS"
    }


# ==================================================
# T5 - ARTIFACT VALIDATION
# ==================================================

def test_artifacts(
    workspace,
    collected_reports
):

    require(

        len(collected_reports) == 2,

        "Both reproducibility tests must pass first"
    )

    total_artifacts = 0

    for device, reports in collected_reports.items():

        for report in reports:

            synthesis = report["synthesis_results"]

            implementation = report[
                "implementation_results"
            ]

            artifacts = {

                "mapped_netlist":
                    synthesis["mapped_netlist"],

                "synthesis_log":
                    synthesis["synthesis_log"],

                "routed_netlist":
                    implementation["routed_netlist"],

                "routed_configuration":
                    implementation["routed_configuration"],

                "pnr_report":
                    implementation["pnr_report"],

                "pnr_log":
                    implementation["pnr_log"],

                "timing_report":
                    report["timing_report"],

                "resource_report":
                    report["resource_report"],

                "primitive_report":
                    report["primitive_report"],

                "resource_constraint_report":
                    report["resource_constraint_report"]
            }

            for name, value in artifacts.items():

                path = Path(value).resolve()

                require(

                    path.is_relative_to(
                        workspace.resolve()
                    ),

                    f"Artifact outside isolated workspace: {name}"
                )

                require(

                    path.is_file(),

                    f"Missing artifact: {name}"
                )

                require(

                    path.stat().st_size > 0,

                    f"Empty artifact: {name}"
                )

                if path.suffix.lower() == ".json":

                    load_json(path)

                total_artifacts += 1

            require(

                implementation["analysis_only"] is True,

                "Analysis-only restriction not preserved"
            )

    require(

        total_artifacts == 40,

        "Unexpected total artifact count"
    )

    return (

        f"{total_artifacts} artifacts validated "
        "across four implementations"
    )


# ==================================================
# MAIN VALIDATION
# ==================================================

def main():

    results = []

    collected_reports = {}

    print("\n" + "=" * 65)

    print("STAGE 2.12.6 - PIPELINE VALIDATION")

    print("=" * 65)

    validation_root = (

        OUTPUT_DIR

        / "pipeline_validation"
    )

    validation_root.mkdir(

        parents=True,

        exist_ok=True
    )

    workspace = Path(

        tempfile.mkdtemp(

            prefix="validation_",

            dir=validation_root
        )
    )

    tests = [

        (

            "T1 - Previous validation reports",

            lambda: test_previous_reports(
                workspace
            )
        ),

        (

            "T2 - Python source syntax",

            lambda: test_source_syntax(
                workspace
            )
        ),

        (

            "T3 - ECP5 reproducibility",

            lambda: test_reproducibility(

                workspace,

                "LFE5U-45F",

                collected_reports
            )
        ),

        (

            "T4 - iCE40 reproducibility",

            lambda: test_reproducibility(

                workspace,

                "HX8K",

                collected_reports
            )
        ),

        (

            "T5 - Generated artifacts",

            lambda: test_artifacts(

                workspace,

                collected_reports
            )
        )
    ]

    for name, function in tests:

        print(f"\n{name}")

        try:

            details = function()

            results.append({

                "test": name,

                "status": "PASS",

                "details": details
            })

            print("PASS")

            if isinstance(details, str):

                print(f"  {details}")

        except Exception as error:

            results.append({

                "test": name,

                "status": "FAIL",

                "error_type":
                    type(error).__name__,

                "error": str(error)
            })

            print(

                f"FAIL: "
                f"{type(error).__name__}: {error}"
            )

    passed = sum(

        item["status"] == "PASS"

        for item in results
    )

    failed = len(results) - passed

    report = {

        "stage": "2.12.6",

        "validation_type":
            "AUTOMATED_PIPELINE_REGRESSION",

        "workspace": str(workspace),

        "total_tests": len(results),

        "passed": passed,

        "failed": failed,

        "overall_status": (

            "PASS"

            if failed == 0

            else "FAIL"
        ),

        "integrated_pipeline_tests":
            "PENDING",

        "results": results
    }

    report_path = (

        OUTPUT_DIR

        / "pipeline_validation_report.json"
    )

    save_json(

        report_path,

        report
    )

    print("\n" + "=" * 65)

    print("PIPELINE VALIDATION SUMMARY")

    print("=" * 65)

    for item in results:

        print(

            f"{item['test']}: "
            f"{item['status']}"
        )

    print(f"\nTotal tests: {len(results)}")

    print(f"Passed: {passed}")

    print(f"Failed: {failed}")

    print(

        f"Overall status: "
        f"{report['overall_status']}"
    )

    print(f"Report saved: {report_path}")

    print(f"Preserved workspace: {workspace}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    sys.exit(main())