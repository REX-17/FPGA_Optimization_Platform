import json
import os
import shutil
import subprocess
import signal
import sys
import threading

from pathlib import Path

from gui.session_manager import (
    PROJECT_ROOT,
    load_session,
    update_session,
    get_session_paths,
    write_json_atomic
)

from gui.input_manager import calculate_sha256

from gui.configuration_adapter import (
    build_execution_inputs
)

from gui.workspace_manager import (
    create_backend_workspace,
    verify_backend_workspace
)


PROGRESS_PREFIX = "GUI_PIPELINE_PROGRESS:"

CONTROLLER_LOCK = threading.RLock()

ACTIVE_RUNS = set()


class PipelineControllerError(Exception):
    pass


def configure_worker_toolchain_environment(environment):

    configured_root = environment.get(
        "FPGA_OSS_CAD_SUITE_HOME"
    )

    oss_cad_root = (
        Path(configured_root).expanduser().resolve()
        if configured_root
        else None
    )

    if oss_cad_root is None:

        yosys_executable = shutil.which(
            "yosys",
            path=environment.get("PATH")
        )

        if yosys_executable:

            executable_directory = Path(
                yosys_executable
            ).resolve().parent

            if executable_directory.name.lower() in {
                "bin",
                "usr"
            }:

                oss_cad_root = executable_directory.parent

    if oss_cad_root is None:

        return environment

    oss_cad_bin = oss_cad_root / "bin"

    if not oss_cad_bin.is_dir():

        return environment

    path_entries = [
        entry
        for entry in environment.get("PATH", "").split(os.pathsep)
        if entry
    ]

    normalized_entries = {
        os.path.normcase(os.path.abspath(entry))
        for entry in path_entries
    }

    for tool_directory in (
        oss_cad_bin,
        oss_cad_root / "lib"
    ):

        if not tool_directory.is_dir():

            continue

        normalized_directory = os.path.normcase(
            os.path.abspath(str(tool_directory))
        )

        if normalized_directory not in normalized_entries:

            path_entries.insert(0, str(tool_directory))
            normalized_entries.add(normalized_directory)

    environment["PATH"] = os.pathsep.join(path_entries)

    yosys_data_directory = (
        oss_cad_root / "share" / "yosys"
    )

    if (
        yosys_data_directory.is_dir()
        and not environment.get("YOSYS_DATDIR")
    ):

        environment["YOSYS_DATDIR"] = str(
            yosys_data_directory
        )

    return environment


# ==========================================
# CONFIGURATION LOADING
# ==========================================

def load_run_configuration(run_id):

    paths = get_session_paths(run_id)

    configuration_path = (
        paths["configuration_directory"]
        / "run_configuration.json"
    )

    if not configuration_path.is_file():
        raise PipelineControllerError(
            "Run configuration not found."
        )

    with configuration_path.open(
        "r",
        encoding="utf-8"
    ) as file:

        configuration = json.load(file)

    if configuration.get("run_id") != run_id:
        raise PipelineControllerError(
            "Configuration Run ID mismatch."
        )

    return configuration


# ==========================================
# INPUT INTEGRITY VERIFICATION
# ==========================================

def verify_input_record(record, allowed_directory):

    file_path = Path(record["path"]).resolve()

    allowed_directory = Path(
        allowed_directory
    ).resolve()

    if file_path.parent != allowed_directory:
        raise PipelineControllerError(
            "Input file is outside its allowed directory."
        )

    if file_path.name != record["filename"]:
        raise PipelineControllerError(
            "Input filename mismatch."
        )

    if not file_path.is_file():
        raise PipelineControllerError(
            f"Missing input file: {file_path.name}"
        )

    if file_path.stat().st_size != record["size_bytes"]:
        raise PipelineControllerError(
            f"Input file size mismatch: {file_path.name}"
        )

    if calculate_sha256(file_path) != record["sha256"]:
        raise PipelineControllerError(
            f"Input integrity failure: {file_path.name}"
        )


def verify_run_inputs(run_id, configuration):

    paths = get_session_paths(run_id)

    design = configuration["design"]

    rtl_files = design["rtl_files"]

    if not rtl_files:
        raise PipelineControllerError(
            "No RTL files available."
        )

    for record in rtl_files:

        verify_input_record(
            record,
            paths["rtl_directory"]
        )

    if design.get("testbench") is not None:

        verify_input_record(
            design["testbench"],
            paths["verification_directory"]
        )

    if design.get("constraint_file") is not None:

        verify_input_record(
            design["constraint_file"],
            paths["constraints_directory"]
        )

    return True


# ==========================================
# PIPELINE PREPARATION
# ==========================================

def prepare_pipeline(run_id):

    configuration = load_run_configuration(run_id)

    verify_run_inputs(
        run_id,
        configuration
    )

    workspace_data = create_backend_workspace(
        run_id
    )

    verify_backend_workspace(run_id)

    workspace = workspace_data["workspace"]

    paths = get_session_paths(run_id)

    execution_inputs = build_execution_inputs(
        configuration
    )

    execution_file = (
        paths["configuration_directory"]
        / "execution_inputs.json"
    )

    write_json_atomic(
        execution_inputs,
        execution_file
    )

    worker_source = (
        PROJECT_ROOT
        / "gui"
        / "pipeline_worker.py"
    )

    worker_destination = (
        workspace
        / "pipeline_worker.py"
    )

    if not worker_source.is_file():
        raise PipelineControllerError(
            "Pipeline worker source not found."
        )

    shutil.copy2(
        worker_source,
        worker_destination
    )

    # Copy Stage 3 finalization controller.

    finalization_source = (
        PROJECT_ROOT
        / "gui"
        / "finalization_controller.py"
    )

    if not finalization_source.is_file():
        raise PipelineControllerError(
            "Finalization controller not found."
        )

    shutil.copy2(
        finalization_source,
        workspace / "finalization_controller.py"
    )

    return {

        "workspace": workspace,

        "worker_file": worker_destination,

        "execution_file": execution_file,

        "output_directory":
            workspace_data["output_directory"],

        "log_file":
            paths["logs_directory"] / "pipeline.log"

    }


# ==========================================
# PROGRESS EVENT HANDLING
# ==========================================

def process_progress_event(run_id, line):

    if not line.startswith(PROGRESS_PREFIX):
        return

    raw_event = line[
        len(PROGRESS_PREFIX):
    ].strip()

    try:
        event = json.loads(raw_event)

    except json.JSONDecodeError:
        return

    if not isinstance(event, dict):
        return

    stage = event.get("stage")

    if not isinstance(stage, str) or not stage:
        return

    milestones = {

        "BACKEND_INITIALIZATION": 10,

        "STAGE_1_AND_2_COMPLETED": 80,

        "CONFIGURATION_HANDOVER": 81,

        "HANDOVER_COMPLETED": 83,

        "DEPLOYMENT_ASSESSMENT": 84,

        "DEPLOYMENT_ASSESSMENT_COMPLETED": 86,

        "BITSTREAM_ELIGIBILITY_CHECK": 87,

        "BITSTREAM_GENERATION": 88,

        "BITSTREAM_PROCESSING_COMPLETED": 89,

        "FINAL_REPORT_GENERATION": 90,

        "FINAL_REPORT_COMPLETED": 92,

        "EXPORT_GENERATION": 93,

        "EXPORT_GENERATION_COMPLETED": 95,

        "VISUALIZATION_GENERATION": 96,

        "VISUALIZATION_COMPLETED": 98,

        "PIPELINE_COMPLETED": 99

    }

    session = load_session(run_id)

    progress = max(

        session["progress_percent"],

        milestones.get(
            stage,
            session["progress_percent"]
        )

    )

    update_session(

        run_id,

        current_stage=stage,

        progress_percent=progress,

        message=stage.replace("_", " ").title()

    )


# ==========================================
# WORKER PROCESS EXECUTION
# ==========================================

def execute_worker(run_id, prepared):

    # Flask may be launched without an activated EDA environment. Propagate
    # the configured or PATH-discovered suite to the worker and tool processes.
    environment = configure_worker_toolchain_environment(
        os.environ.copy()
    )

    environment["PYTHONUNBUFFERED"] = "1"

    environment["PYTHONIOENCODING"] = "utf-8"

    environment["PYTHONNOUSERSITE"] = "1"

    environment.pop("PYTHONPATH", None)

    command = [

        sys.executable,

        "-u",

        str(prepared["worker_file"]),

        str(prepared["execution_file"])

    ]

    try:
        timeout_seconds = max(0, int(os.environ.get("FPGA_RUN_TIMEOUT_SECONDS", "0")))
    except ValueError:
        timeout_seconds = 0
    timed_out = threading.Event()

    with prepared["log_file"].open(
        "w",
        encoding="utf-8"
    ) as log:

        with subprocess.Popen(

            command,

            cwd=str(prepared["workspace"]),

            env=environment,

            stdin=subprocess.DEVNULL,

            stdout=subprocess.PIPE,

            stderr=subprocess.STDOUT,

            text=True,

            encoding="utf-8",

            errors="replace",

            bufsize=1,

            shell=False,
            start_new_session=(os.name == "posix")

        ) as process:

            timer = None
            if timeout_seconds:
                def terminate_worker_group():
                    timed_out.set()
                    try:
                        if os.name == "posix":
                            os.killpg(process.pid, signal.SIGKILL)
                        else:
                            process.kill()
                    except OSError:
                        pass
                timer = threading.Timer(timeout_seconds, terminate_worker_group)
                timer.daemon = True
                timer.start()

            try:

                for line in process.stdout:

                    log.write(line)

                    log.flush()

                    process_progress_event(
                        run_id,
                        line.strip()
                    )

                return_code = process.wait()

            except Exception:

                process.kill()

                process.wait()

                raise
            finally:
                if timer is not None:
                    timer.cancel()

    if timed_out.is_set():
        raise PipelineControllerError(f"Backend exceeded the configured {timeout_seconds}-second execution limit.")

    if return_code != 0:

        raise PipelineControllerError(

            f"Backend exited with code {return_code}. "

            "Check pipeline.log for details."

        )

    return return_code


# ==========================================
# EXECUTION SUMMARY VALIDATION
# ==========================================

def validate_execution_summary(run_id, prepared):

    paths = get_session_paths(run_id)

    summary_path = (
        paths["configuration_directory"]
        / "execution_summary.json"
    )

    if not summary_path.is_file():

        raise PipelineControllerError(
            "Execution summary was not generated."
        )

    with summary_path.open(
        "r",
        encoding="utf-8"
    ) as file:

        summary = json.load(file)

    if not isinstance(summary, dict):

        raise PipelineControllerError(
            "Invalid execution summary."
        )

    if summary.get("run_id") != run_id:

        raise PipelineControllerError(
            "Execution summary Run ID mismatch."
        )

    required_statuses = (

        "backend_status",

        "finalization_status",

        "handover_status",

        "deployment_assessment_status",

        "final_report_status",

        "export_status",

        "visualization_status"

    )

    for key in required_statuses:

        if summary.get(key) != "COMPLETED":

            raise PipelineControllerError(
                f"Incomplete execution: {key}"
            )

    if summary.get("bitstream_status") not in {

        "COMPLETED",

        "SKIPPED"

    }:

        raise PipelineControllerError(
            "Invalid bitstream execution status."
        )

    if summary.get("deployment_ready") is not False:

        raise PipelineControllerError(
            "Invalid deployment status."
        )

    if summary.get(
        "automatic_deployment_allowed"
    ) is not False:

        raise PipelineControllerError(
            "Invalid automatic deployment status."
        )

    reported_output = summary.get("output_directory")

    if not isinstance(reported_output, str):

        raise PipelineControllerError(
            "Execution output directory is missing."
        )

    expected_output = Path(
        prepared["output_directory"]
    ).resolve()

    if Path(reported_output).resolve() != expected_output:

        raise PipelineControllerError(
            "Execution output directory mismatch."
        )

    return summary


# ==========================================
# COMPLETE PIPELINE CONTROLLER
# ==========================================

def run_pipeline(run_id):

    with CONTROLLER_LOCK:

        if run_id in ACTIVE_RUNS:

            raise PipelineControllerError(
                "Run is already executing."
            )

        session = load_session(run_id)

        if session["status"] not in {

            "READY",

            "QUEUED"

        }:

            raise PipelineControllerError(
                "Run is not ready for execution."
            )

        if session["status"] == "READY":

            update_session(

                run_id,

                status="QUEUED",

                current_stage="EXECUTION_QUEUE",

                message="Run queued for execution."

            )

        ACTIVE_RUNS.add(run_id)

    try:

        update_session(

            run_id,

            status="RUNNING",

            progress_percent=6,

            current_stage="WORKSPACE_PREPARATION",

            message="Preparing isolated backend workspace."

        )

        prepared = prepare_pipeline(run_id)

        update_session(

            run_id,

            progress_percent=8,

            current_stage="BACKEND_EXECUTION",

            message="Launching FPGA processing pipeline."

        )

        # Execute all three backend stages.

        execute_worker(
            run_id,
            prepared
        )

        # Verify the final execution summary.

        summary = validate_execution_summary(
            run_id,
            prepared
        )

        # Mark the session as completed only
        # after successful finalization.

        update_session(

            run_id,

            status="COMPLETED",

            progress_percent=100,

            current_stage="PIPELINE_COMPLETED",

            message=(
                "FPGA analysis and finalization "
                "completed successfully."
            )

        )

        return {

            **summary,

            "output_directory":
                str(prepared["output_directory"]),

            "log_file":
                str(prepared["log_file"])

        }

    except Exception as error:

        update_session(

            run_id,

            status="FAILED",

            current_stage="PIPELINE_FAILURE",

            message="Pipeline execution failed.",

            error=str(error)

        )

        raise

    finally:

        with CONTROLLER_LOCK:

            ACTIVE_RUNS.discard(run_id)


# ==========================================
# ACTIVE RUN STATUS
# ==========================================

def is_run_active(run_id):

    with CONTROLLER_LOCK:

        return run_id in ACTIVE_RUNS
