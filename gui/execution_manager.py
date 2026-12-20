import threading
import os
import traceback

from concurrent.futures import ThreadPoolExecutor

from gui.session_manager import (
    load_session,
    update_session,
    get_session_paths
)

from gui.pipeline_controller import (
    run_pipeline,
    is_run_active
)


# ==========================================
# EXECUTION CONFIGURATION
# ==========================================

MAX_CONCURRENT_RUNS = 1

MAX_LOG_LINES = 200

MAX_LOG_READ_BYTES = 256 * 1024

EXECUTION_LOCK = threading.RLock()

EXECUTION_POOL = ThreadPoolExecutor(
    max_workers=MAX_CONCURRENT_RUNS,
    thread_name_prefix="FPGA_RUN"
)

RUN_FUTURES = {}


class ExecutionManagerError(Exception):
    pass


# ==========================================
# BACKGROUND EXECUTION
# ==========================================

def execute_background_run(run_id):

    try:

        return run_pipeline(run_id)

    except Exception as error:

        paths = get_session_paths(run_id)

        error_log = (
            paths["logs_directory"]
            / "execution_error.log"
        )

        try:

            with error_log.open(
                "a",
                encoding="utf-8"
            ) as file:

                file.write(
                    traceback.format_exc()
                )

                file.write("\n")

        except OSError:

            pass

        session = load_session(run_id)

        if session["status"] in {
            "READY",
            "QUEUED",
            "RUNNING"
        }:

            update_session(

                run_id,

                status="FAILED",

                current_stage="BACKGROUND_EXECUTION_FAILURE",

                message="Background execution failed.",

                error=str(error)

            )

        raise


# ==========================================
# COMPLETED FUTURE CLEANUP
# ==========================================

def cleanup_completed_run(run_id, future):

    with EXECUTION_LOCK:

        registered_future = RUN_FUTURES.get(
            run_id
        )

        if registered_future is future:

            RUN_FUTURES.pop(
                run_id,
                None
            )


# ==========================================
# SUBMIT RUN FOR EXECUTION
# ==========================================

def submit_run(run_id):

    with EXECUTION_LOCK:

        try:
            queue_limit = max(0, int(os.environ.get("FPGA_QUEUE_LIMIT", "0")))
        except ValueError:
            queue_limit = 0
        if queue_limit and len(RUN_FUTURES) >= MAX_CONCURRENT_RUNS + queue_limit:
            raise ExecutionManagerError("The hosted execution queue is full. Please try again later.")

        if run_id in RUN_FUTURES:

            raise ExecutionManagerError(
                "Run has already been submitted."
            )

        if is_run_active(run_id):

            raise ExecutionManagerError(
                "Run is already executing."
            )

        session = load_session(run_id)

        if session["status"] != "READY":

            raise ExecutionManagerError(
                "Only READY sessions can be submitted."
            )

        update_session(

            run_id,

            status="QUEUED",

            current_stage="EXECUTION_QUEUE",

            message="Waiting for background execution."

        )

        try:

            future = EXECUTION_POOL.submit(

                execute_background_run,

                run_id

            )

            RUN_FUTURES[run_id] = future

            future.add_done_callback(

                lambda completed_future:
                    cleanup_completed_run(
                        run_id,
                        completed_future
                    )

            )

        except Exception as error:

            session = load_session(run_id)

            if session["status"] in {
                "QUEUED",
                "RUNNING"
            }:

                update_session(

                    run_id,

                    status="FAILED",

                    current_stage="QUEUE_SUBMISSION_FAILURE",

                    message="Unable to submit execution.",

                    error=str(error)

                )

            raise

        return {

            "run_id": run_id,

            "submission_status": "SUCCESS",

            "session": load_session(run_id),

            "deployment_ready": False,

            "automatic_deployment_allowed": False

        }


# ==========================================
# EXECUTION STATE RETRIEVAL
# ==========================================

def get_execution_status(run_id):

    with EXECUTION_LOCK:

        session = load_session(run_id)

        future = RUN_FUTURES.get(run_id)

        registered = future is not None

        waiting = (
            registered
            and not future.running()
            and not future.done()
        )

        executing = is_run_active(run_id)

        terminal = session["status"] in {
            "COMPLETED",
            "FAILED"
        }

        return {

            "run_id": run_id,

            "status": session["status"],

            "progress_percent":
                session["progress_percent"],

            "current_stage":
                session["current_stage"],

            "message":
                session["message"],

            "error":
                session["error"],

            "created_at":
                session["created_at"],

            "updated_at":
                session["updated_at"],

            "started_at":
                session["started_at"],

            "finished_at":
                session["finished_at"],

            "background_task_registered":
                registered,

            "waiting_in_queue":
                waiting,

            "execution_active":
                executing,

            "terminal_status":
                terminal,

            "deployment_ready": False,

            "automatic_deployment_allowed": False

        }


# ==========================================
# EXECUTION LOG RETRIEVAL
# ==========================================

def get_execution_logs(
    run_id,
    max_lines=100
):

    load_session(run_id)

    if type(max_lines) is not int:

        raise ExecutionManagerError(
            "Log line limit must be an integer."
        )

    if not 1 <= max_lines <= MAX_LOG_LINES:

        raise ExecutionManagerError(
            f"Log line limit must be between "
            f"1 and {MAX_LOG_LINES}."
        )

    paths = get_session_paths(run_id)

    log_path = (

        paths["logs_directory"]

        / "pipeline.log"

    )

    if not log_path.is_file():

        return {

            "run_id": run_id,

            "log_available": False,

            "line_count": 0,

            "lines": [],

            "truncated": False

        }

    with log_path.open("rb") as file:

        file.seek(0, 2)

        file_size = file.tell()

        start_position = max(

            0,

            file_size - MAX_LOG_READ_BYTES

        )

        file.seek(start_position)

        raw_data = file.read(
            MAX_LOG_READ_BYTES
        )

    if start_position > 0:

        first_newline = raw_data.find(b"\n")

        if first_newline >= 0:

            raw_data = raw_data[
                first_newline + 1:
            ]

    content = raw_data.decode(

        "utf-8",

        errors="replace"

    )

    lines = content.splitlines()

    selected_lines = lines[-max_lines:]

    return {

        "run_id": run_id,

        "log_available": True,

        "line_count": len(selected_lines),

        "lines": selected_lines,

        "log_size_bytes": file_size,

        "truncated": (
            start_position > 0
            or len(lines) > max_lines
        )

    }


# ==========================================
# EXECUTION QUEUE SUMMARY
# ==========================================

def get_execution_queue_summary():

    with EXECUTION_LOCK:

        queued_runs = []

        running_runs = []

        for run_id, future in RUN_FUTURES.items():

            if future.done():

                continue

            if future.running():

                running_runs.append(run_id)

            else:

                queued_runs.append(run_id)

        return {

            "maximum_concurrent_runs":
                MAX_CONCURRENT_RUNS,

            "queued_run_count":
                len(queued_runs),

            "running_run_count":
                len(running_runs),

            "queued_runs":
                queued_runs,

            "running_runs":
                running_runs,

            "queue_status":
                "BUSY" if running_runs else "IDLE"

        }
