import io
import json
import sys
import time
import tempfile
import threading
import traceback

from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))


from app import create_app

from gui import session_manager as sm
from gui import execution_manager as em

from gui.input_manager import (
    prepare_run_inputs,
    calculate_sha256
)

from gui.pipeline_controller import (
    verify_run_inputs,
    load_run_configuration,
    process_progress_event
)

from gui.configuration_adapter import (
    build_execution_inputs
)

from gui.workspace_manager import (
    create_backend_workspace,
    verify_backend_workspace
)


# ==========================================
# TEST UTILITIES
# ==========================================

RESULTS = []

APP = create_app()

APP.config["TESTING"] = True

CLIENT = APP.test_client()


def require(condition, message):

    if not condition:

        raise AssertionError(message)


def run_test(test_id, name, function):

    try:

        function()

        RESULTS.append({

            "test_id": test_id,
            "name": name,
            "status": "PASS"

        })

        print(f"[PASS] {test_id} - {name}")

    except Exception as error:

        RESULTS.append({

            "test_id": test_id,
            "name": name,
            "status": "FAIL",
            "error": str(error),
            "traceback": traceback.format_exc()

        })

        print(f"[FAIL] {test_id} - {name}")

        print(f"       {error}")


def expect_exception(function):

    try:

        function()

    except Exception:

        return

    raise AssertionError(
        "Expected an exception, but none occurred."
    )


def wait_for_status(run_id, statuses, timeout=15):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        session = sm.load_session(run_id)

        if session["status"] in statuses:

            return session

        time.sleep(0.05)

    raise AssertionError(
        f"Run did not reach {statuses}."
    )


# ==========================================
# TEST CONFIGURATION
# ==========================================

def build_payload():

    response = CLIENT.get("/api/devices")

    require(
        response.status_code == 200,
        "Device registry unavailable."
    )

    families = response.get_json()["families"]

    family = next(
        item for item in families
        if item["name"] == "iCE40"
    )

    device = next(
        item for item in family["devices"]
        if item["name"] == "HX8K"
    )

    capabilities = device["capabilities"]

    limits = {

        "LUT": 100,
        "FF": 100

    }

    if capabilities.get("dsp_supported"):

        limits["DSP"] = 100

    if capabilities.get("bram_supported"):

        limits["BRAM"] = 100

    return {

        "design": {

            "source": "BUILT_IN_SAMPLE",
            "sample_id": "binary_counter"

        },

        "basic": {

            "family": "iCE40",
            "device": "HX8K",
            "target_frequency_mhz": 50,
            "optimisation_objective": "balanced"

        },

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
                if capabilities.get("dsp_supported")
                else "Unsupported"
            ),

            "bram_mapping": (
                "Auto"
                if capabilities.get("bram_supported")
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


RTL_CONTENT = b"""
module test_design(
    input wire clk,
    output reg q
);

always @(posedge clk)
    q <= ~q;

endmodule
"""


def build_upload_payload():

    payload = build_payload()

    payload["design"] = {

        "source": "UPLOADED_RTL",

        "rtl_files": [

            {

                "name": "test_design.v",
                "size": len(RTL_CONTENT)

            }

        ],

        "testbench": None,

        "top_module": "test_design",

        "testbench_top_module": None

    }

    payload["execution"][
        "run_functional_verification"
    ] = False

    payload["execution"]["dut_instance"] = None

    return payload


def create_ready_session():

    session = sm.create_session()

    sm.update_session(

        session["run_id"],

        status="READY",

        progress_percent=5,

        current_stage="INPUT_PREPARATION",

        message="Test session ready."

    )

    return session["run_id"]


# ==========================================
# TEST 01: SESSION CREATION
# ==========================================

def test_session_creation():

    first = sm.create_session()

    second = sm.create_session()

    require(

        first["run_id"] != second["run_id"],

        "Run IDs are not unique."

    )

    require(

        first["status"] == "CREATED",

        "Incorrect initial status."

    )

    paths = sm.get_session_paths(
        first["run_id"]
    )

    for key in [

        "run_directory",
        "rtl_directory",
        "verification_directory",
        "constraints_directory",
        "configuration_directory",
        "logs_directory"

    ]:

        require(

            paths[key].is_dir(),

            f"Missing directory: {key}"

        )

    require(

        paths["session_file"].is_file(),

        "Session metadata missing."

    )


# ==========================================
# TEST 02: SESSION LIFECYCLE
# ==========================================

def test_session_lifecycle():

    run_id = create_ready_session()

    sm.update_session(
        run_id,
        status="QUEUED"
    )

    sm.update_session(
        run_id,
        status="RUNNING",
        progress_percent=10
    )

    sm.update_session(
        run_id,
        progress_percent=80
    )

    session = sm.update_session(
        run_id,
        status="COMPLETED"
    )

    require(

        session["progress_percent"] == 100,

        "Completed session must reach 100%."

    )

    require(

        session["started_at"] is not None,

        "Missing start timestamp."

    )

    require(

        session["finished_at"] is not None,

        "Missing finish timestamp."

    )

    require(

        session["deployment_ready"] is False,

        "Unexpected deployment authorization."

    )


# ==========================================
# TEST 03: INVALID SESSION OPERATIONS
# ==========================================

def test_invalid_session_operations():

    run_id = create_ready_session()

    expect_exception(

        lambda: sm.update_session(
            run_id,
            status="COMPLETED"
        )

    )

    expect_exception(

        lambda: sm.update_session(
            run_id,
            progress_percent=1
        )

    )

    expect_exception(

        lambda: sm.update_session(
            run_id,
            progress_percent=101
        )

    )

    expect_exception(

        lambda: sm.get_session_paths(
            "../../invalid"
        )

    )


# ==========================================
# TEST 04: BUILT-IN SAMPLE PREPARATION
# ==========================================

def test_sample_preparation():

    prepared = prepare_run_inputs(
        build_payload()
    )

    require(

        prepared["status"] == "READY",

        "Sample preparation failed."

    )

    configuration = prepared["configuration"]

    design = configuration["design"]

    require(

        design["source"] == "BUILT_IN_SAMPLE",

        "Incorrect design source."

    )

    require(

        len(design["rtl_files"]) > 0,

        "Sample RTL files missing."

    )

    require(

        design["testbench"] is not None,

        "Sample testbench missing."

    )

    for record in design["rtl_files"]:

        path = Path(record["path"])

        require(
            path.is_file(),
            "Sample RTL was not copied."
        )

        require(

            calculate_sha256(path) == record["sha256"],

            "Sample RTL hash mismatch."

        )

    verify_run_inputs(

        prepared["run_id"],

        configuration

    )


# ==========================================
# TEST 05: ACTUAL RTL FILE UPLOAD
# ==========================================

def test_uploaded_rtl():

    from werkzeug.datastructures import FileStorage

    uploaded_file = FileStorage(

        stream=io.BytesIO(RTL_CONTENT),

        filename="test_design.v"

    )

    prepared = prepare_run_inputs(

        build_upload_payload(),

        rtl_uploads=[uploaded_file]

    )

    record = prepared["configuration"][
        "design"
    ]["rtl_files"][0]

    path = Path(record["path"])

    require(

        path.read_bytes() == RTL_CONTENT,

        "Uploaded file contents changed."

    )

    require(

        record["size_bytes"] == len(RTL_CONTENT),

        "Incorrect uploaded file size."

    )

    verify_run_inputs(

        prepared["run_id"],

        prepared["configuration"]

    )


# ==========================================
# TEST 06: FILE INTEGRITY PROTECTION
# ==========================================

def test_file_integrity():

    prepared = prepare_run_inputs(
        build_payload()
    )

    configuration = prepared["configuration"]

    record = configuration["design"][
        "rtl_files"
    ][0]

    path = Path(record["path"])

    original = path.read_bytes()

    path.write_bytes(original + b"\n// Modified")

    expect_exception(

        lambda: verify_run_inputs(

            prepared["run_id"],

            configuration

        )

    )


# ==========================================
# TEST 07: BACKEND CONFIGURATION ADAPTER
# ==========================================

def test_configuration_adapter():

    prepared = prepare_run_inputs(
        build_payload()
    )

    configuration = load_run_configuration(
        prepared["run_id"]
    )

    execution = build_execution_inputs(
        configuration
    )

    require(
        configuration["execution"][
            "automatic_selection_authorized"
        ] is True,
        "Run configuration lost automatic selection authorization."
    )

    require(
        execution["automatic_selection_authorized"] is True,
        "Backend execution inputs lost automatic selection authorization."
    )

    backend = execution["fpga_configuration"]

    require(

        backend["target"]["family"] == "iCE40",

        "Incorrect FPGA family."

    )

    require(

        backend["target"]["device"] == "HX8K",

        "Incorrect FPGA device."

    )

    require(

        backend["requirements"][
            "target_period_ns"
        ] == 20.0,

        "Incorrect target clock period."

    )

    require(

        backend["constraints"]["analysis_only"]
        is True,

        "Analysis-only mode not preserved."

    )

    require(

        execution["automatic_deployment_allowed"]
        is False,

        "Unsafe deployment authorization."

    )


# ==========================================
# TEST 08: ISOLATED BACKEND WORKSPACE
# ==========================================

def test_backend_workspace():

    run_id = create_ready_session()

    workspace = create_backend_workspace(
        run_id
    )

    verification = verify_backend_workspace(
        run_id
    )

    require(

        verification["integrity_status"] == "PASSED",

        "Backend integrity verification failed."

    )

    root = Path(workspace["workspace"])

    require(

        (root / "main.py").is_file(),

        "Backend entry point missing."

    )

    require(

        (root / "outputs").is_dir(),

        "Backend output directory missing."

    )

    require(

        root.resolve() != PROJECT_ROOT.resolve(),

        "Backend workspace is not isolated."

    )

    expect_exception(

        lambda: create_backend_workspace(run_id)

    )


# ==========================================
# TEST 09: PROGRESS EVENT PROCESSING
# ==========================================

def test_progress_events():

    run_id = create_ready_session()

    sm.update_session(
        run_id,
        status="QUEUED"
    )

    sm.update_session(
        run_id,
        status="RUNNING",
        progress_percent=8
    )

    stages = [

        ("BACKEND_INITIALIZATION", 10),

        ("STAGE_1_AND_2_COMPLETED", 80),

        ("HANDOVER_COMPLETED", 83),

        ("DEPLOYMENT_ASSESSMENT_COMPLETED", 86),

        ("BITSTREAM_PROCESSING_COMPLETED", 89),

        ("FINAL_REPORT_COMPLETED", 92),

        ("EXPORT_GENERATION_COMPLETED", 95),

        ("VISUALIZATION_COMPLETED", 98),

        ("PIPELINE_COMPLETED", 99)

    ]

    for stage, expected in stages:

        line = (

            "GUI_PIPELINE_PROGRESS:"

            + json.dumps({"stage": stage})

        )

        process_progress_event(
            run_id,
            line
        )

        session = sm.load_session(run_id)

        require(

            session["progress_percent"] == expected,

            f"Incorrect progress for {stage}."

        )


# ==========================================
# TEST 10: BACKGROUND EXECUTION QUEUE
# ==========================================

def test_background_queue():

    first = create_ready_session()

    second = create_ready_session()

    release = threading.Event()

    def simulated_pipeline(run_id):

        sm.update_session(

            run_id,

            status="RUNNING",

            progress_percent=10

        )

        if not release.wait(timeout=10):

            raise RuntimeError(
                "Simulated worker timed out."
            )

        sm.update_session(

            run_id,

            status="COMPLETED"

        )

        return {"status": "COMPLETED"}

    with patch.object(

        em,

        "run_pipeline",

        side_effect=simulated_pipeline

    ):

        try:

            em.submit_run(first)

            wait_for_status(
                first,
                {"RUNNING"}
            )

            em.submit_run(second)

            require(

                sm.load_session(second)["status"]
                == "QUEUED",

                "Second run was not queued."

            )

            expect_exception(

                lambda: em.submit_run(second)

            )

            summary = em.get_execution_queue_summary()

            require(

                summary["running_run_count"] == 1,

                "Incorrect running job count."

            )

            require(

                summary["queued_run_count"] == 1,

                "Incorrect queued job count."

            )

        finally:

            release.set()

            wait_for_status(
                first,
                {"COMPLETED", "FAILED"}
            )

            if sm.load_session(second)["status"] != "READY":

                wait_for_status(
                    second,
                    {"COMPLETED", "FAILED"}
                )

    require(

        sm.load_session(first)["status"]
        == "COMPLETED",

        "First background job failed."

    )

    require(

        sm.load_session(second)["status"]
        == "COMPLETED",

        "Second background job failed."

    )


# ==========================================
# TEST 11: BACKGROUND FAILURE HANDLING
# ==========================================

def test_background_failure():

    run_id = create_ready_session()

    def failing_pipeline(identifier):

        raise RuntimeError(
            "Controlled execution failure."
        )

    with patch.object(

        em,

        "run_pipeline",

        side_effect=failing_pipeline

    ):

        em.submit_run(run_id)

        session = wait_for_status(

            run_id,

            {"FAILED"}

        )

    require(

        "Controlled execution failure"
        in session["error"],

        "Execution error was not preserved."

    )

    paths = sm.get_session_paths(run_id)

    require(

        (
            paths["logs_directory"]
            / "execution_error.log"
        ).is_file(),

        "Background error log missing."

    )


# ==========================================
# TEST 12: STATUS AND LOG APIS
# ==========================================

def test_status_and_log_apis():

    run_id = create_ready_session()

    paths = sm.get_session_paths(run_id)

    log_file = (

        paths["logs_directory"]

        / "pipeline.log"

    )

    log_file.write_text(

        "\n".join(

            f"Log line {number}"

            for number in range(1, 301)

        ),

        encoding="utf-8"

    )

    response = CLIENT.get(

        f"/api/runs/{run_id}/status"

    )

    require(

        response.status_code == 200,

        "Status API failed."

    )

    execution = response.get_json()["execution"]

    require(

        execution["status"] == "READY",

        "Incorrect API session status."

    )

    response = CLIENT.get(

        f"/api/runs/{run_id}/logs?limit=50"

    )

    require(

        response.status_code == 200,

        "Log API failed."

    )

    logs = response.get_json()["logs"]

    require(

        logs["line_count"] == 50,

        "Incorrect log line count."

    )

    require(

        logs["lines"][-1] == "Log line 300",

        "Latest log line missing."

    )

    require(

        logs["truncated"] is True,

        "Log truncation not indicated."

    )

    response = CLIENT.get(

        f"/api/runs/{run_id}/logs?limit=500"

    )

    require(

        response.status_code == 400,

        "Invalid log limit was accepted."

    )

    response = CLIENT.get(

        "/api/runs/invalid/status"

    )

    require(

        response.status_code == 404,

        "Invalid run ID was accepted."

    )


# ==========================================
# TEST 13: PROGRESS PAGE RENDERING
# ==========================================

def test_progress_page():

    run_id = create_ready_session()

    response = CLIENT.get(

        f"/runs/{run_id}/progress"

    )

    require(

        response.status_code == 200,

        "Progress page failed to render."

    )

    html = response.get_data(as_text=True)

    required_elements = [

        "execution-page",

        "execution-progress-bar",

        "execution-status",

        "execution-current-stage",

        "execution-elapsed-time",

        "execution-log-output",

        "execution-error-panel",

        "execution-completion-panel"

    ]

    for element in required_elements:

        require(

            f'id="{element}"' in html,

            f"Missing page element: {element}"

        )

    require(

        "js/execution.js" in html,

        "Execution JavaScript not connected."

    )

    response = CLIENT.get(

        "/static/js/execution.js"

    )

    require(

        response.status_code == 200,

        "Execution JavaScript unavailable."

    )


# ==========================================
# TEST 14: MULTIPART SUBMISSION API
# ==========================================

def test_submission_api():

    def simulated_submission(run_id):

        session = sm.update_session(

            run_id,

            status="QUEUED"

        )

        return {

            "run_id": run_id,

            "submission_status": "SUCCESS",

            "session": session

        }

    with patch(

        "gui.routes.submit_run",

        side_effect=simulated_submission

    ):

        response = CLIENT.post(

            "/api/runs",

            data={

                "configuration":

                    json.dumps(build_payload())

            },

            content_type="multipart/form-data"

        )

        require(

            response.status_code == 202,

            f"Sample submission failed: "
            f"{response.get_json()}"

        )

        sample_result = response.get_json()

        require(

            sample_result["status"] == "SUCCESS",

            "Incorrect submission status."

        )

        exploration_disabled = build_payload()
        exploration_disabled["execution"][
            "run_design_exploration"
        ] = False
        exploration_disabled["execution"][
            "automatic_selection_authorized"
        ] = False
        response = CLIENT.post(
            "/api/runs",
            data={
                "configuration": json.dumps(exploration_disabled)
            },
            content_type="multipart/form-data"
        )
        require(
            response.status_code == 202,
            "Exploration-disabled submission without authorization was rejected."
        )

        response = CLIENT.post(

            "/api/runs",

            data={

                "configuration":

                    json.dumps(build_upload_payload()),

                "rtl_files": (

                    io.BytesIO(RTL_CONTENT),

                    "test_design.v"

                )

            },

            content_type="multipart/form-data"

        )

        require(

            response.status_code == 202,

            f"RTL submission failed: "
            f"{response.get_json()}"

        )

        result = response.get_json()

        configuration = load_run_configuration(

            result["run_id"]

        )

        record = configuration["design"][
            "rtl_files"
        ][0]

        require(

            Path(record["path"]).read_bytes()
            == RTL_CONTENT,

            "Submitted RTL contents mismatch."

        )

        require(

            result["deployment_ready"] is False,

            "Unexpected deployment authorization."

        )


# ==========================================
# TEST 15: INVALID SUBMISSIONS
# ==========================================

def test_invalid_submissions():

    response = CLIENT.post(

        "/api/runs",

        json=build_payload()

    )

    require(

        response.status_code == 400,

        "Non-multipart submission was accepted."

    )

    response = CLIENT.post(

        "/api/runs",

        data={

            "configuration": "{invalid"

        },

        content_type="multipart/form-data"

    )

    require(

        response.status_code == 400,

        "Malformed JSON was accepted."

    )

    unauthorized = build_payload()
    del unauthorized["execution"][
        "automatic_selection_authorized"
    ]
    response = CLIENT.post(
        "/api/runs",
        data={"configuration": json.dumps(unauthorized)},
        content_type="multipart/form-data"
    )
    require(
        response.status_code == 400,
        "Exploration submission without explicit selection authorization was accepted."
    )

    response = CLIENT.post(

        "/api/runs",

        data={

            "configuration":

                json.dumps(build_upload_payload())

        },

        content_type="multipart/form-data"

    )

    require(

        response.status_code == 400,

        "Missing RTL upload was accepted."

    )

    response = CLIENT.post(

        "/api/runs",

        data={

            "configuration":

                json.dumps(build_payload()),

            "rtl_files": (

                io.BytesIO(RTL_CONTENT),

                "unexpected.v"

            )

        },

        content_type="multipart/form-data"

    )

    require(

        response.status_code == 400,

        "Unexpected sample RTL was accepted."

    )


# ==========================================
# MAIN VALIDATION
# ==========================================

def main():

    tests = [

        ("T01", "Session creation",
         test_session_creation),

        ("T02", "Session lifecycle",
         test_session_lifecycle),

        ("T03", "Invalid session operations",
         test_invalid_session_operations),

        ("T04", "Built-in sample preparation",
         test_sample_preparation),

        ("T05", "Actual RTL file upload",
         test_uploaded_rtl),

        ("T06", "File integrity protection",
         test_file_integrity),

        ("T07", "Backend configuration adapter",
         test_configuration_adapter),

        ("T08", "Isolated backend workspace",
         test_backend_workspace),

        ("T09", "Progress event processing",
         test_progress_events),

        ("T10", "Background execution queue",
         test_background_queue),

        ("T11", "Background failure handling",
         test_background_failure),

        ("T12", "Status and log APIs",
         test_status_and_log_apis),

        ("T13", "Progress page rendering",
         test_progress_page),

        ("T14", "Multipart submission API",
         test_submission_api),

        ("T15", "Invalid submissions",
         test_invalid_submissions)

    ]

    print("\n" + "=" * 60)

    print("STAGE 3.6.4 - EXECUTION INFRASTRUCTURE VALIDATION")

    print("=" * 60 + "\n")

    with tempfile.TemporaryDirectory(

        prefix="fpga_execution_validation_"

    ) as temporary_directory:

        test_runs = (

            Path(temporary_directory)

            / "gui_runs"

        )

        with patch.object(

            sm,

            "RUNS_DIRECTORY",

            test_runs

        ):

            for test_id, name, function in tests:

                run_test(

                    test_id,

                    name,

                    function

                )

            em.EXECUTION_POOL.shutdown(
                wait=True
            )

    passed = sum(

        result["status"] == "PASS"

        for result in RESULTS

    )

    failed = len(RESULTS) - passed

    report = {

        "stage": "3.6.4.7",

        "batch": 1,

        "validation_scope":
            "EXECUTION_INFRASTRUCTURE",

        "total_tests": len(RESULTS),

        "passed_tests": passed,

        "failed_tests": failed,

        "validation_status": (

            "PASSED"

            if failed == 0

            else "FAILED"

        ),

        "actual_file_upload_tested": any(

            result["test_id"] == "T14"

            and result["status"] == "PASS"

            for result in RESULTS

        ),

        "simulated_background_execution": True,

        "actual_fpga_execution_tested": False,

        "browser_interaction_tested": False,

        "results": RESULTS

    }

    report_path = (

        PROJECT_ROOT

        / "outputs"

        / "execution_infrastructure_validation.json"

    )

    sm.write_json_atomic(
        report,
        report_path
    )

    print("\n" + "=" * 60)

    print(f"Total Tests : {len(RESULTS)}")

    print(f"Passed      : {passed}")

    print(f"Failed      : {failed}")

    print(
        f"Status      : {report['validation_status']}"
    )

    print(f"\nReport: {report_path}")

    print("=" * 60)

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    raise SystemExit(main())
