import sys
import json
import re

from copy import deepcopy

from pathlib import Path

from datetime import datetime, timezone


PROJECT_ROOT = Path(
    __file__
).resolve().parents[1]

sys.path.insert(
    0,
    str(PROJECT_ROOT)
)


from app import create_app


OUTPUT_DIR = PROJECT_ROOT / "outputs"

REPORT_PATH = (
    OUTPUT_DIR
    / "workspace_validation_report.json"
)


app = create_app()

app.config["TESTING"] = True

client = app.test_client()


def check(condition, message):

    if not condition:

        raise AssertionError(message)


def get_json(url):

    response = client.get(url)

    check(

        response.status_code == 200,

        f"{url}: HTTP {response.status_code}; "
        f"{response.get_data(as_text=True)[:500]}"

    )

    return response.get_json()


def validate(payload, expected_status=200):

    response = client.post(

        "/api/validate-configuration",

        json=payload

    )

    check(

        response.status_code == expected_status,

        f"Expected HTTP {expected_status}, "
        f"received {response.status_code}: "
        f"{response.get_data(as_text=True)[:500]}"

    )

    data = response.get_json()

    check(

        data["status"] == (

            "SUCCESS"

            if expected_status == 200

            else "ERROR"

        ),

        "Unexpected validation status."

    )

    return data


def build_payload(sample_id="binary_counter"):

    sample = get_json(

        f"/api/samples/{sample_id}"

    )["sample"]

    settings = sample["recommended_settings"]

    families = get_json(
        "/api/devices"
    )["families"]

    family = next(

        item

        for item in families

        if item["name"] == settings["family"]

    )

    device = next(

        item

        for item in family["devices"]

        if item["name"] == settings["device"]

    )

    capabilities = device["capabilities"]

    limits = {

        "LUT": 100,

        "FF": 100

    }

    if capabilities["dsp_supported"]:

        limits["DSP"] = 100

    if capabilities["bram_supported"]:

        limits["BRAM"] = 100

    return {

        "design": {

            "source": "BUILT_IN_SAMPLE",

            "sample_id": sample_id

        },

        "basic": deepcopy(settings),

        "optional": {

            "rtl_parameters": {

                "overrides": {},

                "exploration_ranges": {}

            },

            "resource_limits_percent": limits,

            "constraint_file": None,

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

        "execution": {

            "run_functional_verification": True,

            "dut_instance": "dut",

            "run_design_exploration": True,

            "automatic_selection_authorized": True

        }

    }


def build_upload_payload():

    payload = build_payload()

    payload["design"] = {

        "source": "UPLOADED_RTL",

        "rtl_files": [

            {

                "name": "top.v",

                "size": 1024

            },

            {

                "name": "controller.sv",

                "size": 512

            }

        ],

        "top_module": "top",

        "testbench": {

            "name": "top_tb.v",

            "size": 2048

        },

        "testbench_top_module": "top_tb"

    }

    return payload


def test_health():

    data = get_json("/api/health")

    check(

        data["application_status"]
        == "AVAILABLE",

        "Application unavailable."

    )


def test_workspace():

    response = client.get("/")

    check(

        response.status_code == 200,

        "Workspace rendering failed."

    )

    html = response.get_data(as_text=True)

    required_ids = [

        "rtl-files",

        "sample-select",

        "fpga-family",

        "fpga-device",

        "target-frequency",

        "optimization-goal",

        "parameter-overrides",

        "parameter-ranges",

        "constraint-file",

        "placement-seed",

        "maximum-iterations",

        "run-functional-verification",

        "dut-instance-path",

        "run-design-exploration",

        "automatic-selection-authorized",

        "validate-configuration",

        "run-analysis"

    ]

    for element_id in required_ids:

        check(

            html.count(
                f'id="{element_id}"'
            ) == 1,

            f"Missing or duplicate ID: {element_id}"

        )

    authorization_input = re.search(
        r'<input[^>]*id="automatic-selection-authorized"[^>]*>',
        html
    )

    check(
        authorization_input is not None
        and "checked" not in authorization_input.group(0),
        "Automatic selection authorization must default to unchecked."
    )

    for script in [

        "workspace.js",

        "basic_settings.js",

        "advanced_settings.js",

        "execution_settings.js"

    ]:

        check(

            html.count(
                f"/static/js/{script}"
            ) == 1,

            f"Missing or duplicate script: {script}"

        )

    check(

        "/configuration-guide" in html,

        "Configuration Guide link missing."

    )


def test_guide():

    response = client.get(
        "/configuration-guide"
    )

    check(

        response.status_code == 200,

        "Configuration Guide rendering failed."

    )

    html = response.get_data(as_text=True)

    for section in [

        "getting-started",

        "design-input",

        "fpga-selection",

        "basic-settings",

        "rtl-parameters",

        "resource-limits",

        "physical-constraints",

        "advanced-settings",

        "execution",

        "results",

        "limitations",

        "troubleshooting"

    ]:

        check(

            f'id="{section}"' in html,

            f"Guide section missing: {section}"

        )


def test_static_files():

    files = [

        "/static/css/style.css",

        "/static/js/workspace.js",

        "/static/js/basic_settings.js",

        "/static/js/advanced_settings.js",

        "/static/js/execution_settings.js"

    ]

    for url in files:

        response = client.get(url)

        check(

            response.status_code == 200
            and len(response.data) > 0,

            f"Static file unavailable: {url}"

        )


def test_sample_library():

    data = get_json("/api/samples")

    samples = data["samples"]

    check(

        len(samples) == 8,

        "Expected eight built-in samples."

    )

    check(

        len({
            sample["id"]
            for sample in samples
        }) == 8,

        "Duplicate sample IDs."

    )

    difficulties = {}

    for sample in samples:

        level = sample["difficulty"].lower()

        difficulties[level] = (

            difficulties.get(level, 0) + 1

        )

    check(

        difficulties == {

            "beginner": 3,

            "intermediate": 3,

            "advanced": 2

        },

        "Incorrect sample difficulty distribution."

    )


def test_sample_details():

    samples = get_json(
        "/api/samples"
    )["samples"]

    for item in samples:

        sample = get_json(

            f"/api/samples/{item['id']}"

        )["sample"]

        check(

            sample["id"] == item["id"],

            "Sample identity mismatch."

        )

        for key in [

            "rtl_files",

            "testbench",

            "top_module",

            "testbench_top_module",

            "recommended_settings",

            "parameters"

        ]:

            check(

                key in sample,

                f"Missing sample field: {key}"

            )

    response = client.get(
        "/api/samples/nonexistent_sample"
    )

    check(

        response.status_code == 400,

        "Invalid sample ID was not rejected."

    )


def test_devices():

    data = get_json("/api/devices")

    check(

        data["family_count"] == 2,

        "Incorrect FPGA family count."

    )

    check(

        data["device_count"] == 13,

        "Incorrect FPGA device count."

    )

    counts = {

        family["name"]: len(family["devices"])

        for family in data["families"]

    }

    check(

        counts == {

            "ECP5": 4,

            "iCE40": 9

        },

        "Incorrect device distribution."

    )

    for family in data["families"]:

        for device in family["devices"]:

            check(

                "dsp_supported"
                in device["capabilities"]

                and "bram_supported"
                in device["capabilities"],

                "Missing device capabilities."

            )


def test_valid_samples():

    samples = get_json(
        "/api/samples"
    )["samples"]

    for sample in samples:

        payload = build_payload(
            sample["id"]
        )

        result = validate(payload)[
            "validation"
        ]

        check(

            result["validation_status"]
            == "PASSED",

            "Sample validation failed."

        )

        check(

            result["design"]["sample_id"]
            == sample["id"],

            "Incorrect sample identity."

        )


def test_valid_upload():

    result = validate(

        build_upload_payload()

    )["validation"]

    check(

        result["design"]["rtl_file_count"]
        == 2,

        "Multiple RTL files not recognized."

    )

    check(

        result["design"]["testbench_available"],

        "Testbench not recognized."

    )

    payload = build_upload_payload()

    payload["design"]["testbench"] = None

    payload["design"][
        "testbench_top_module"
    ] = ""

    payload["execution"][
        "run_functional_verification"
    ] = False

    payload["execution"]["dut_instance"] = None

    validate(payload)


def test_invalid_design():

    cases = []

    payload = build_upload_payload()

    payload["design"]["rtl_files"] = []

    cases.append(payload)

    payload = build_upload_payload()

    payload["design"]["top_module"] = "123top"

    cases.append(payload)

    payload = build_upload_payload()

    payload["design"]["rtl_files"][0][
        "name"
    ] = "invalid.txt"

    cases.append(payload)

    payload = build_upload_payload()

    payload["design"]["rtl_files"][0][
        "size"
    ] = 0

    cases.append(payload)

    payload = build_upload_payload()

    payload["design"]["rtl_files"][1][
        "name"
    ] = "TOP.V"

    cases.append(payload)

    payload = build_upload_payload()

    payload["design"]["rtl_files"][0][
        "name"
    ] = "../top.v"

    cases.append(payload)

    payload = build_payload()

    payload["design"]["sample_id"] = "invalid"

    cases.append(payload)

    for payload in cases:

        validate(payload, 400)


def test_invalid_basic():

    cases = [

        ("family", "Unknown"),

        ("device", "Unknown"),

        ("target_frequency_mhz", 0),

        ("target_frequency_mhz", -50),

        ("target_frequency_mhz", True),

        ("target_frequency_mhz", "50"),

        ("optimisation_objective", "invalid")

    ]

    for key, value in cases:

        payload = build_payload()

        payload["basic"][key] = value

        validate(payload, 400)


def test_invalid_extended():

    payload = build_payload()

    payload["optional"][
        "resource_limits_percent"
    ]["LUT"] = 101

    validate(payload, 400)

    payload = build_payload()

    payload["optional"]["rtl_parameters"][
        "overrides"
    ] = {"WIDTH": 2.5}

    validate(payload, 400)

    payload = build_payload()

    payload["optional"]["rtl_parameters"][
        "exploration_ranges"
    ] = {"WIDTH": [8, 8]}

    validate(payload, 400)

    payload = build_payload()

    payload["optional"]["constraint_file"] = {

        "name": "invalid.lpf",

        "size": 100

    }

    validate(payload, 400)

    for key, value in [

        ("placement_seed", 0),

        ("max_iterations", 1001),

        ("exploration_strategy", "invalid"),

        ("speed_grade", "8"),

        ("dsp_mapping", "invalid"),

        ("package", "invalid;package")

    ]:

        payload = build_payload()

        payload["advanced"][key] = value

        validate(payload, 400)


def test_execution():

    payload = build_upload_payload()

    payload["design"]["testbench"] = None

    validate(payload, 400)

    payload = build_payload()

    payload["execution"][
        "automatic_selection_authorized"
    ] = False

    validate(payload, 400)

    payload = build_payload()

    payload["execution"][
        "automatic_selection_authorized"
    ] = "yes"

    validate(payload, 400)

    payload = build_payload()

    del payload["execution"][
        "automatic_selection_authorized"
    ]

    validate(payload, 400)

    payload = build_payload()

    payload["execution"][
        "run_design_exploration"
    ] = False

    payload["execution"][
        "automatic_selection_authorized"
    ] = True

    validate(payload, 400)

    payload = build_payload()

    payload["execution"][
        "run_design_exploration"
    ] = False

    payload["execution"][
        "automatic_selection_authorized"
    ] = False

    payload["optional"]["rtl_parameters"][
        "exploration_ranges"
    ] = {"WIDTH": [8, 16]}

    validate(payload, 400)

    payload = build_payload()

    payload["execution"][
        "run_design_exploration"
    ] = "yes"

    validate(payload, 400)

    payload = build_payload()

    payload["execution"][
        "run_design_exploration"
    ] = False

    payload["execution"][
        "automatic_selection_authorized"
    ] = False

    validate(payload)


def test_safety():

    payload = build_payload()

    payload["optional"]["analysis_only"] = False

    result = validate(payload)[
        "validation"
    ]

    check(

        result["optional"]["analysis_only"]
        is True,

        "Analysis-only mode was bypassed."

    )

    for key in [

        "file_contents_validated",

        "pipeline_started",

        "deployment_ready",

        "automatic_deployment_allowed"

    ]:

        check(

            result[key] is False,

            f"Invalid safety status: {key}"

        )

    payload = build_upload_payload()

    payload["design"]["rtl_files"][0][
        "size"
    ] = 50 * 1024 * 1024

    validate(payload, 400)

    payload = build_payload()

    payload["optional"]["constraint_file"] = {

        "name": "board.pcf",

        "size": 100

    }

    result = validate(payload)[
        "validation"
    ]

    check(

        result["optional"]["analysis_only"]
        is False,

        "Constraint metadata not recognized."

    )

    check(

        result["deployment_ready"] is False,

        "Constraint metadata incorrectly "
        "established deployment readiness."

    )


TESTS = [

    ("T01", "Flask health API", test_health),

    ("T02", "Workspace rendering", test_workspace),

    ("T03", "Configuration Guide", test_guide),

    ("T04", "Static files", test_static_files),

    ("T05", "Sample library", test_sample_library),

    ("T06", "Sample details", test_sample_details),

    ("T07", "FPGA device registry", test_devices),

    ("T08", "Valid sample configurations", test_valid_samples),

    ("T09", "Valid uploaded RTL metadata", test_valid_upload),

    ("T10", "Invalid design inputs", test_invalid_design),

    ("T11", "Invalid basic settings", test_invalid_basic),

    ("T12", "Invalid extended settings", test_invalid_extended),

    ("T13", "Execution settings", test_execution),

    ("T14", "Safety restrictions", test_safety)

]


def main():

    print("\n" + "=" * 65)

    print("STAGE 3.6.3: WORKSPACE VALIDATION")

    print("=" * 65)

    results = []

    for test_id, name, function in TESTS:

        try:

            function()

            status = "PASS"

            error = None

        except Exception as exception:

            status = "FAIL"

            error = str(exception)

        print(

            f"\n[{test_id}] {name}: {status}"

        )

        if error:

            print(f"  Reason: {error}")

        results.append({

            "test_id": test_id,

            "name": name,

            "status": status,

            "error": error

        })

    passed = sum(

        result["status"] == "PASS"

        for result in results

    )

    failed = len(results) - passed

    report = {

        "stage": "3.6.3",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_tests": len(results),

        "passed_tests": passed,

        "failed_tests": failed,

        "validation_status": (

            "PASSED"

            if failed == 0

            else "FAILED"

        ),

        "browser_interaction_tested": False,

        "pipeline_execution_tested": False,

        "actual_upload_contents_tested": False,

        "results": results

    }

    OUTPUT_DIR.mkdir(

        parents=True,

        exist_ok=True

    )

    REPORT_PATH.write_text(

        json.dumps(
            report,
            indent=4
        ),

        encoding="utf-8"

    )

    print("\n" + "=" * 65)

    print("WORKSPACE VALIDATION SUMMARY")

    print("=" * 65)

    print(f"Total tests : {len(results)}")

    print(f"Passed      : {passed}")

    print(f"Failed      : {failed}")

    print(

        "Status      : "

        + report["validation_status"]

    )

    print(f"\nReport saved: {REPORT_PATH}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    sys.exit(main())
