from pathlib import Path


class FinalizationControllerError(Exception):

    pass


def validate_report(report, report_name):

    if not isinstance(report, dict) or not report:

        raise FinalizationControllerError(
            f"{report_name} is missing or invalid."
        )

    if report.get("deployment_ready") is True:

        raise FinalizationControllerError(
            f"Unexpected deployment authorization "
            f"in {report_name}."
        )

    if report.get("automatic_deployment_allowed") is True:

        raise FinalizationControllerError(
            f"Unexpected automatic deployment "
            f"authorization in {report_name}."
        )

    return report


def execute_finalization(progress_callback):

    from finalization.handover_manager import (
        process_stage2_handover,
        load_latest_handover_report
    )

    from finalization.deployment_assessor import (
        process_deployment_assessment,
        load_latest_deployment_report
    )

    from implementation.bitstream_generator import (
        generate_bitstream,
        load_latest_bitstream_report
    )

    from finalization.final_report import (
        process_final_report,
        load_latest_final_report
    )

    from finalization.export_manager import (
        generate_exports,
        load_latest_export_report
    )

    from visualization.visualization_manager import (
        generate_visualizations,
        load_latest_visualization_report
    )


    # ==========================================
    # STAGE 3.1 - CONFIGURATION HANDOVER
    # ==========================================

    progress_callback("CONFIGURATION_HANDOVER")

    process_stage2_handover()

    handover = validate_report(

        load_latest_handover_report(),

        "Handover report"

    )

    progress_callback("HANDOVER_COMPLETED")


    # ==========================================
    # STAGE 3.2 - DEPLOYMENT ASSESSMENT
    # ==========================================

    progress_callback("DEPLOYMENT_ASSESSMENT")

    process_deployment_assessment()

    deployment = validate_report(

        load_latest_deployment_report(),

        "Deployment assessment"

    )

    progress_callback("DEPLOYMENT_ASSESSMENT_COMPLETED")


    # ==========================================
    # STAGE 3.3 - BITSTREAM GENERATION
    # ==========================================

    progress_callback("BITSTREAM_ELIGIBILITY_CHECK")

    bitstream = None

    # Reuse the existing backend authorization
    # function rather than duplicating eligibility
    # rules inside the GUI.

    from implementation.bitstream_generator import (
        validate_generation_authorization
    )

    from implementation.bitstream_generator import (
        BitstreamGenerationNotAuthorized
    )

    authorization_error = None

    try:

        validate_generation_authorization(deployment)

    except BitstreamGenerationNotAuthorized as error:

        authorization_error = str(error)

    if authorization_error is None:

        progress_callback("BITSTREAM_GENERATION")

        generate_bitstream()

        bitstream = validate_report(

            load_latest_bitstream_report(),

            "Bitstream report"

        )

        bitstream_status = "COMPLETED"

    else:

        bitstream_status = "SKIPPED"

        print(

            "Bitstream generation skipped: "

            + authorization_error,

            flush=True

        )

    progress_callback("BITSTREAM_PROCESSING_COMPLETED")


    # ==========================================
    # STAGE 3.4 - FINAL REPORT
    # ==========================================

    progress_callback("FINAL_REPORT_GENERATION")

    process_final_report()

    final_report = validate_report(

        load_latest_final_report(),

        "Final report"

    )

    progress_callback("FINAL_REPORT_COMPLETED")


    # ==========================================
    # STAGE 3.4 - EXPORT GENERATION
    # ==========================================

    progress_callback("EXPORT_GENERATION")

    generate_exports()

    export_report = validate_report(

        load_latest_export_report(),

        "Export report"

    )

    progress_callback("EXPORT_GENERATION_COMPLETED")


    # ==========================================
    # STAGE 3.5 - VISUALIZATION
    # ==========================================

    progress_callback("VISUALIZATION_GENERATION")

    generate_visualizations()

    visualization_report = validate_report(

        load_latest_visualization_report(),

        "Visualization report"

    )

    progress_callback("VISUALIZATION_COMPLETED")


    # ==========================================
    # FINALIZATION SUMMARY
    # ==========================================

    return {

        "finalization_status": "COMPLETED",

        "handover_status": "COMPLETED",

        "deployment_assessment_status": "COMPLETED",

        "bitstream_status": bitstream_status,

        "bitstream_skip_reason": authorization_error,

        "final_report_status": "COMPLETED",

        "export_status": "COMPLETED",

        "visualization_status": "COMPLETED",

        "report_scope": final_report.get(
            "report_scope"
        ),

        "output_directory": str(
            Path("outputs").resolve()
        ),

        "deployment_ready": False,

        "automatic_deployment_allowed": False

    }
