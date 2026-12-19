import builtins
import json
import sys
import traceback

from pathlib import Path


PROGRESS_PREFIX = "GUI_PIPELINE_PROGRESS:"


def report_progress(stage):

    event = {

        "stage": str(stage)

    }

    print(

        PROGRESS_PREFIX + json.dumps(event),

        flush=True

    )


def reject_interactive_input(prompt=""):

    raise RuntimeError(

        f"Unexpected interactive input request: {prompt}"

    )


def execute_pipeline(execution_file):

    execution_file = Path(
        execution_file
    ).resolve()

    with execution_file.open(

        "r",

        encoding="utf-8"

    ) as file:

        execution_inputs = json.load(file)

    workspace = Path(
        __file__
    ).resolve().parent

    sys.path.insert(

        0,

        str(workspace)

    )

    builtins.input = reject_interactive_input

    from main import main

    from finalization_controller import (
        execute_finalization
    )


    # ==========================================
    # STAGE 1 AND STAGE 2
    # ==========================================

    report_progress("BACKEND_INITIALIZATION")

    result = main(

        execution_inputs=execution_inputs,

        progress_callback=report_progress

    )

    if type(result) is not int:

        raise RuntimeError(
            "Unexpected backend return value."
        )

    if result != 0:

        print(

            f"Backend execution failed: {result}",

            flush=True

        )

        return result

    report_progress("STAGE_1_AND_2_COMPLETED")


    # ==========================================
    # STAGE 3
    # ==========================================

    finalization_result = execute_finalization(

        report_progress

    )

    if (

        finalization_result["finalization_status"]

        != "COMPLETED"

    ):

        raise RuntimeError(
            "Stage 3 finalization failed."
        )


    # ==========================================
    # EXECUTION SUMMARY
    # ==========================================

    summary = {

        "schema_version": "1.0",

        "run_id": execution_inputs["run_id"],

        "backend_status": "COMPLETED",

        **finalization_result

    }

    summary_path = (

        execution_file.parent

        / "execution_summary.json"

    )

    from finalization.artifact_manager import (
        write_json_atomic
    )

    write_json_atomic(

        summary,

        summary_path

    )

    report_progress("PIPELINE_COMPLETED")

    print(

        "Complete FPGA pipeline executed successfully.",

        flush=True

    )

    return 0


def main_worker():

    if len(sys.argv) != 2:

        print(

            "Usage: pipeline_worker.py "
            "<execution_inputs.json>"

        )

        return 1

    try:

        return execute_pipeline(sys.argv[1])

    except Exception:

        traceback.print_exc()

        return 1


if __name__ == "__main__":

    sys.exit(main_worker())