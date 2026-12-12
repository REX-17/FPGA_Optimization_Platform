import sys
import json
import math
import tempfile
import io

from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
from contextlib import redirect_stdout


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))


from config.device_registry import DeviceRegistry

from config.configuration_handler import (
    get_fpga_configuration,
    get_number,
    get_resource_limits,
    get_advanced_configuration,
    get_constraint_file,
    get_parameter_overrides,
    get_parameter_ranges
)

from rtl.parameter_handler import (
    detect_parameters,
    validate_parameter_overrides,
    validate_exploration_ranges,
    build_parameter_override_command
)

from implementation.timing_analyzer import (
    analyze_timing
)

from implementation.resource_constraint_evaluator import (
    evaluate_resource_constraints
)


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def expect_error(function, *args):

    try:
        function(*args)

    except (ValueError, FileNotFoundError):
        return

    raise AssertionError(
        f"{function.__name__} did not reject invalid data"
    )


def simulate_input(function, inputs, *args):

    with patch("builtins.input", side_effect=inputs):

        with redirect_stdout(io.StringIO()):

            return function(*args)


def write_json(path, data):

    path.write_text(
        json.dumps(data, indent=4),
        encoding="utf-8"
    )

    return path


# ==================================================
# T1 - FPGA CONFIGURATION GENERATION
# ==================================================

def test_device_configurations(workspace):

    registry = DeviceRegistry()

    families = registry.get_families()

    tested = 0

    for family_index, family in enumerate(
        families, start=1
    ):

        devices = registry.get_devices(family)

        for device_index, device in enumerate(
            devices, start=1
        ):

            configuration = simulate_input(
                get_fpga_configuration,
                [
                    str(family_index),
                    str(device_index),
                    "50",
                    "3",
                    "n",
                    "n",
                    "n",
                    "",
                    "n"
                ]
            )

            profile = registry.get_device_profile(
                family, device
            )

            target = configuration["target"]
            requirements = configuration["requirements"]
            capabilities = configuration["capabilities"]

            require(
                target["family"] == family,
                "Incorrect FPGA family"
            )

            require(
                target["device"] == device,
                "Incorrect FPGA device"
            )

            require(
                target["device_flag"]
                == profile["capabilities"]["device_flag"],
                "Incorrect device flag"
            )

            require(
                configuration["toolchain"]
                == profile["toolchain"],
                "Incorrect toolchain"
            )

            require(
                requirements["target_frequency_mhz"] == 50,
                "Incorrect target frequency"
            )

            require(
                requirements["target_period_ns"] == 20,
                "Incorrect target period"
            )

            require(
                requirements["optimisation_objective"]
                == "Balanced",
                "Incorrect optimisation objective"
            )

            expected_resources = {"LUT", "FF"}

            if capabilities["dsp_supported"]:
                expected_resources.add("DSP")

            if capabilities["bram_supported"]:
                expected_resources.add("BRAM")

            limits = requirements[
                "resource_limits_percent"
            ]

            require(
                set(limits) == expected_resources,
                "Incorrect supported resources"
            )

            require(
                all(value == 100 for value in limits.values()),
                "Incorrect default resource limits"
            )

            require(
                configuration["constraints"]["analysis_only"]
                is True,
                "Incorrect analysis-only status"
            )

            tested += 1

    require(tested == 13, "Expected 13 FPGA models")

    return f"{tested} FPGA configurations validated"


# ==================================================
# T2 - NUMERICAL INPUT VALIDATION
# ==================================================

def test_numerical_inputs(workspace):

    frequency = simulate_input(
        get_number,
        ["abc", "nan", "inf", "-10", "0", "50"],
        "Frequency",
        0.001
    )

    require(
        frequency == 50,
        "Invalid frequency accepted"
    )

    percentage = simulate_input(
        get_number,
        ["-1", "101", "nan", "inf", "75"],
        "Resource limit",
        0,
        100
    )

    require(
        percentage == 75,
        "Invalid resource percentage accepted"
    )

    for boundary in [0, 100]:

        result = simulate_input(
            get_number,
            [str(boundary)],
            "Resource limit",
            0,
            100
        )

        require(
            result == boundary,
            "Valid boundary rejected"
        )

    capabilities = {
        "dsp_supported": True,
        "bram_supported": True
    }

    limits = simulate_input(
        get_resource_limits,
        ["y", "80", "70", "50", "60"],
        capabilities
    )

    require(
        limits == {
            "LUT": 80,
            "FF": 70,
            "DSP": 50,
            "BRAM": 60
        },
        "Incorrect custom resource limits"
    )

    return "Invalid inputs rejected; valid limits accepted"


# ==================================================
# T3 - RTL PARAMETER VALIDATION
# ==================================================

def test_rtl_parameters(workspace):

    netlist = {
        "modules": {
            "parameterized_design": {
                "parameter_default_values": {
                    "WIDTH": "00010000",
                    "DEPTH": "00100000",
                    "MODE": "10x1"
                }
            }
        }
    }

    path = write_json(
        workspace / "parameter_netlist.json",
        netlist
    )

    detected = detect_parameters(
        path,
        "parameterized_design"
    )

    require(
        detected["total_parameters"] == 3,
        "Incorrect parameter count"
    )

    require(
        detected["parameters"]["WIDTH"][
            "decoded_unsigned_value"
        ] == 16,
        "Incorrect parameter decoding"
    )

    overrides = simulate_input(
        get_parameter_overrides,
        ["invalid", "WIDTH=8", "DEPTH=64", ""]
    )

    validated = validate_parameter_overrides(
        detected,
        overrides
    )

    require(
        validated == {"WIDTH": 8, "DEPTH": 64},
        "Incorrect validated overrides"
    )

    ranges = simulate_input(
        get_parameter_ranges,
        ["WIDTH=8,16,8,32", ""]
    )

    validated_ranges = validate_exploration_ranges(
        detected,
        ranges
    )

    require(
        validated_ranges == {"WIDTH": [8, 16, 32]},
        "Incorrect exploration range handling"
    )

    invalid_overrides = [
        {"UNKNOWN": 8},
        {"WIDTH": -1},
        {"WIDTH": 2147483648},
        {"WIDTH": 8.5},
        {"WIDTH": True},
        {"MODE": 1}
    ]

    for invalid in invalid_overrides:

        expect_error(
            validate_parameter_overrides,
            detected,
            invalid
        )

    for invalid in [
        {"WIDTH": []},
        {"WIDTH": [8, -1]},
        {"UNKNOWN": [8, 16]},
        {"WIDTH": "8,16"}
    ]:

        expect_error(
            validate_exploration_ranges,
            detected,
            invalid
        )

    command = build_parameter_override_command(
        "parameterized_design",
        validated
    )

    require(
        command ==
        "chparam -set WIDTH 8 -set DEPTH 64 parameterized_design",
        "Incorrect Yosys parameter command"
    )

    expect_error(
        build_parameter_override_command,
        "invalid;command",
        {"WIDTH": 8}
    )

    return "Parameter detection, overrides and ranges validated"


# ==================================================
# T4 - ADVANCED FPGA CONFIGURATION
# ==================================================

def test_advanced_configuration(workspace):

    supported = {
        "dsp_supported": True,
        "bram_supported": True
    }

    unsupported = {
        "dsp_supported": False,
        "bram_supported": False
    }

    ecp5 = simulate_input(
        get_advanced_configuration,
        [
            "y",
            "CABGA381",
            "3",
            "2",
            "2",
            "10",
            "2",
            "5"
        ],
        "ECP5",
        supported
    )

    expected = {
        "package": "CABGA381",
        "speed_grade": "7",
        "dsp_mapping": "Disabled",
        "bram_mapping": "Disabled",
        "max_iterations": 10,
        "exploration_strategy": "Exhaustive",
        "placement_seed": 5
    }

    for key, value in expected.items():

        require(
            ecp5[key] == value,
            f"Incorrect ECP5 setting: {key}"
        )

    ice40 = simulate_input(
        get_advanced_configuration,
        ["n"],
        "iCE40",
        unsupported
    )

    require(
        ice40["speed_grade"] is None,
        "Unexpected iCE40 speed grade"
    )

    require(
        ice40["dsp_mapping"] == "Unsupported",
        "Unsupported DSP mapping enabled"
    )

    require(
        ice40["bram_mapping"] == "Unsupported",
        "Unsupported BRAM mapping enabled"
    )

    require(
        ice40["max_iterations"] == 20
        and ice40["placement_seed"] == 1,
        "Incorrect advanced defaults"
    )

    return "Family-specific options and defaults validated"


# ==================================================
# T5 - PHYSICAL CONSTRAINT FILE VALIDATION
# ==================================================

def test_constraint_files(workspace):

    valid_pcf = workspace / "valid.pcf"
    valid_lpf = workspace / "valid.lpf"
    empty_pcf = workspace / "empty.pcf"
    wrong_file = workspace / "wrong.txt"

    valid_pcf.write_text(
        "set_io clk 1\n",
        encoding="utf-8"
    )

    valid_lpf.write_text(
        'LOCATE COMP "clk" SITE "A1";\n',
        encoding="utf-8"
    )

    empty_pcf.write_text("", encoding="utf-8")

    wrong_file.write_text(
        "invalid extension",
        encoding="utf-8"
    )

    result = simulate_input(
        get_constraint_file,
        [
            str(workspace / "missing.pcf"),
            str(wrong_file),
            str(empty_pcf),
            str(valid_pcf)
        ],
        ".pcf"
    )

    require(
        result == str(valid_pcf.resolve()),
        "Incorrect PCF validation"
    )

    result = simulate_input(
        get_constraint_file,
        [str(valid_pcf), str(valid_lpf)],
        ".lpf"
    )

    require(
        result == str(valid_lpf.resolve()),
        "Incorrect LPF validation"
    )

    skipped = simulate_input(
        get_constraint_file,
        [""],
        ".pcf"
    )

    require(
        skipped is None,
        "Constraint skipping failed"
    )

    return "File existence, extension and size validated"


# ==================================================
# T6 - RESOURCE CONSTRAINT EVALUATION
# ==================================================

def make_resource_data(family):

    if family == "iCE40":

        native = [
            ("ICESTORM_LC", 200, 1000),
            ("ICESTORM_DSP", 2, 8),
            ("ICESTORM_RAM", 4, 20)
        ]

    else:

        native = [
            ("TRELLIS_COMB", 200, 1000),
            ("TRELLIS_FF", 100, 1000),
            ("MULT18X18D", 2, 8),
            ("ALU54B", 1, 4),
            ("DP16KD", 4, 20)
        ]

    return {
        "resources": [
            {
                "resource_name": name,
                "used": used,
                "available": available
            }
            for name, used, available in native
        ],
        "overall_capacity_status": "PASS"
    }


def test_resource_constraints(workspace):

    primitives = {
        "mapped_analysis": {
            "resource_counts": {
                "LUT": 200
            }
        },
        "routed_analysis": {
            "physical_resources": {
                "enabled_flip_flops": 100
            }
        }
    }

    for family, device in [
        ("iCE40", "UP5K"),
        ("ECP5", "LFE5U-45F")
    ]:

        configuration = {
            "target": {
                "family": family,
                "device": device
            },
            "requirements": {
                "resource_limits_percent": {
                    "LUT": 20,
                    "FF": 10,
                    "DSP": 25,
                    "BRAM": 20
                }
            }
        }

        resources = make_resource_data(family)

        result = evaluate_resource_constraints(
            configuration,
            resources,
            primitives
        )

        require(
            result["overall_constraint_status"] == "PASS",
            f"{family}: valid resource limits failed"
        )

        strict = deepcopy(configuration)

        strict["requirements"][
            "resource_limits_percent"
        ]["DSP"] = 10

        result = evaluate_resource_constraints(
            strict,
            resources,
            primitives
        )

        require(
            result["overall_constraint_status"] == "FAIL",
            f"{family}: DSP limit violation not detected"
        )

        require(
            any(
                item["resource_category"] == "DSP"
                for item in result["failed_constraints"]
            ),
            "DSP failure missing from report"
        )

        missing = deepcopy(resources)

        missing["resources"] = [
            item for item in missing["resources"]
            if item["resource_name"]
            not in ["ICESTORM_RAM", "DP16KD"]
        ]

        result = evaluate_resource_constraints(
            configuration,
            missing,
            primitives
        )

        require(
            result["overall_constraint_status"]
            == "INCOMPLETE",
            "Missing resource data not detected"
        )

        overflow = deepcopy(resources)

        overflow["overall_capacity_status"] = "FAIL"

        result = evaluate_resource_constraints(
            configuration,
            overflow,
            primitives
        )

        require(
            result["overall_constraint_status"] == "FAIL",
            "Physical capacity failure ignored"
        )

        for value in [-1, 101, float("nan")]:

            invalid = deepcopy(configuration)

            invalid["requirements"][
                "resource_limits_percent"
            ]["LUT"] = value

            expect_error(
                evaluate_resource_constraints,
                invalid,
                resources,
                primitives
            )

    return "Both FPGA families: PASS, FAIL and INCOMPLETE validated"


# ==================================================
# T7 - TIMING REQUIREMENT VALIDATION
# ==================================================

def test_timing_requirements(workspace):

    report_path = workspace / "timing_test.json"

    cases = [
        (100, 50, "PASS"),
        (50, 50, "PASS"),
        (25, 50, "FAIL")
    ]

    for achieved, target, expected in cases:

        report = {
            "fmax": {
                "clk": {
                    "achieved": achieved,
                    "constraint": target
                }
            },
            "critical_paths": []
        }

        write_json(report_path, report)

        result = analyze_timing(report_path)

        require(
            result["overall_clock_timing_status"] == expected,
            "Incorrect timing status"
        )

        margin = 1000 / target - 1000 / achieved

        require(
            math.isclose(
                result["clock_results"][0][
                    "estimated_timing_margin_ns"
                ],
                margin,
                abs_tol=1e-9
            ),
            "Incorrect timing margin"
        )

    report = {
        "fmax": {
            "clk1": {
                "achieved": 100,
                "constraint": 50
            },
            "clk2": {
                "achieved": 25,
                "constraint": 50
            }
        },
        "critical_paths": []
    }

    write_json(report_path, report)

    result = analyze_timing(report_path)

    require(
        result["overall_clock_timing_status"] == "FAIL",
        "Multi-clock timing failure ignored"
    )

    require(
        result["minimum_reported_fmax_mhz"] == 25,
        "Incorrect minimum Fmax"
    )

    write_json(
        report_path,
        {
            "fmax": {},
            "critical_paths": [
                {
                    "from": "<async>",
                    "to": "posedge clk",
                    "path": [
                        {"type": "logic", "delay": 3},
                        {"type": "routing", "delay": 5},
                        {"type": "setup", "delay": 1}
                    ]
                }
            ]
        }
    )

    result = analyze_timing(report_path)

    require(
        result["overall_clock_timing_status"]
        == "NOT_APPLICABLE",
        "Incorrect no-Fmax timing status"
    )

    require(
        result["minimum_reported_fmax_mhz"] is None,
        "Unexpected Fmax"
    )

    require(
        result["longest_reported_path"][
            "total_delay_ns"
        ] == 9,
        "Incorrect critical path delay"
    )

    require(
        result["critical_synchronous_path"] is None,
        "Asynchronous path incorrectly classified"
    )

    for invalid_frequency in [0, -1, float("nan")]:

        write_json(
            report_path,
            {
                "fmax": {
                    "clk": {
                        "achieved": invalid_frequency,
                        "constraint": 50
                    }
                },
                "critical_paths": []
            }
        )

        expect_error(analyze_timing, report_path)

    return "Timing PASS, FAIL and NOT_APPLICABLE validated"


# ==================================================
# T8 - EXISTING IMPLEMENTATION REPORT CONSISTENCY
# ==================================================

def test_requirement_consistency(workspace):

    output_dir = PROJECT_ROOT / "outputs"

    configuration_path = (
        output_dir / "fpga_configuration.json"
    )

    report_path = (
        output_dir
        / "implementation"
        / "fpga_implementation_report.json"
    )

    require(
        configuration_path.is_file(),
        "Existing FPGA configuration missing"
    )

    require(
        report_path.is_file(),
        "Existing implementation report missing"
    )

    configuration = json.loads(
        configuration_path.read_text(encoding="utf-8")
    )

    report = json.loads(
        report_path.read_text(encoding="utf-8")
    )

    for key in ["target", "design", "requirements"]:

        require(
            configuration[key] == report[key],
            f"Configuration mismatch: {key}"
        )

    require(
        report["pipeline_status"] == "SUCCESS",
        "Existing implementation was unsuccessful"
    )

    timing = report["timing_analysis"][
        "overall_clock_timing_status"
    ]

    resources = report["resource_constraint_analysis"][
        "overall_constraint_status"
    ]

    require(
        report["timing_status"] == timing,
        "Timing status mismatch"
    )

    require(
        report["resource_status"] == resources,
        "Resource status mismatch"
    )

    if timing == "FAIL" or resources == "FAIL":

        expected = "FAIL"

    elif timing == "PASS" and resources == "PASS":

        expected = "PASS"

    elif (
        timing == "NOT_APPLICABLE"
        and resources == "PASS"
    ):

        expected = "PASS_WITHOUT_CLOCK_TIMING"

    else:

        expected = "INCOMPLETE"

    require(
        report["requirement_status"] == expected,
        "Overall requirement status mismatch"
    )

    return f"Existing requirement status verified: {expected}"


# ==================================================
# TEST EXECUTION
# ==================================================

def main():

    tests = [
        ("T1 - FPGA configurations", test_device_configurations),
        ("T2 - Numerical inputs", test_numerical_inputs),
        ("T3 - RTL parameters", test_rtl_parameters),
        ("T4 - Advanced configuration", test_advanced_configuration),
        ("T5 - Constraint files", test_constraint_files),
        ("T6 - Resource constraints", test_resource_constraints),
        ("T7 - Timing requirements", test_timing_requirements),
        ("T8 - Requirement consistency", test_requirement_consistency)
    ]

    results = []

    print("\n" + "=" * 65)
    print("STAGE 2.12.3 - CONFIGURATION VALIDATION")
    print("=" * 65)

    with tempfile.TemporaryDirectory() as directory:

        workspace = Path(directory)

        for name, function in tests:

            print(f"\n{name}")

            try:

                details = function(workspace)

                results.append({
                    "test": name,
                    "status": "PASS",
                    "details": details
                })

                print(f"PASS: {details}")

            except Exception as error:

                results.append({
                    "test": name,
                    "status": "FAIL",
                    "error_type": type(error).__name__,
                    "error": str(error)
                })

                print(f"FAIL: {type(error).__name__}: {error}")

    passed = sum(
        item["status"] == "PASS"
        for item in results
    )

    failed = len(results) - passed

    report = {
        "stage": "2.12.3",
        "total_tests": len(results),
        "passed": passed,
        "failed": failed,
        "overall_status": "PASS" if failed == 0 else "FAIL",
        "results": results
    }

    report_path = (
        PROJECT_ROOT
        / "outputs"
        / "configuration_validation_report.json"
    )

    report_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    write_json(report_path, report)

    print("\n" + "=" * 65)
    print("CONFIGURATION VALIDATION SUMMARY")
    print("=" * 65)

    for item in results:

        print(f"{item['test']}: {item['status']}")

    print(f"\nTotal tests: {len(results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Overall status: {report['overall_status']}")
    print(f"Report saved: {report_path}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    sys.exit(main())
    