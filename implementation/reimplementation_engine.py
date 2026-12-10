
import re
import shutil
import time

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from implementation.implementation_engine import (
    run_fpga_synthesis,
    run_fpga_implementation
)

from implementation.baseline_manager import (
    extract_implementation_metrics
)

from implementation.configuration_recovery import (
    load_json,
    save_json,
    require_match,
    validate_file,
    create_file_record,
    get_run_directory
)

from verification.rtl_verifier import (
    load_latest_recovery_report,
    validate_recovery_report,
    validate_file_integrity,
    recover_parameter_information
)

from optimization.exploration_engine import (
    preserve_candidate_artifacts,
    update_preserved_paths,
    preserve_failed_candidate_outputs
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"

IMPLEMENTATION_DIR = OUTPUT_DIR / "implementation"


def load_latest_rtl_verification_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_rtl_verification.json"
    )

    report_path = validate_file(
        pointer["report_path"],
        EXPLORATION_DIR / "runs"
    )

    report = load_json(report_path)

    run_directory = get_run_directory(report)

    require_match(
        Path(report_path).resolve(),
        run_directory / "rtl_verification_report.json",
        "RTL verification report path"
    )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id",
        "selected_candidate_id",
        "rtl_verification_status",
        "verification_passed"
    ]:

        require_match(
            pointer[key],
            report[key],
            key
        )

    return report


def validate_verification_handover(
    recovery_report,
    verification_report
):

    recovery_valid = validate_recovery_report(
        recovery_report
    )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id",
        "selected_candidate_id",
        "target",
        "analysis_only",
        "configuration_recovery_status"
    ]:

        require_match(
            recovery_report[key],
            verification_report[key],
            key
        )

    require_match(
        recovery_report["generated_at"],
        verification_report["source_recovery_generated_at"],
        "Recovery report timestamp"
    )

    require_match(
        get_run_directory(recovery_report),
        get_run_directory(verification_report),
        "Exploration run directory"
    )

    if not recovery_valid:

        return False

    if verification_report[
        "rtl_verification_status"
    ] != "PASS":

        return False

    require_match(
        verification_report["verification_passed"],
        True,
        "RTL verification result"
    )

    for key, expected in [
        ("rtl_integrity_status", "PASSED"),
        ("compilation_status", "SUCCESS"),
        ("simulation_status", "SUCCESS"),
        ("returncode", 0)
    ]:

        require_match(
            verification_report[key],
            expected,
            key
        )

    parameters = recover_parameter_information(
        recovery_report
    )

    require_match(
        verification_report["parameter_overrides"],
        parameters["overrides"],
        "Verified parameter overrides"
    )

    require_match(
        verification_report["effective_parameters"],
        parameters["effective_parameters"],
        "Verified effective parameters"
    )

    expected_parameter_status = (
        "PASSED"
        if parameters["effective_parameters"]
        else "NOT_APPLICABLE"
    )

    require_match(
        verification_report["parameter_validation_status"],
        expected_parameter_status,
        "Parameter verification status"
    )

    verification_directory = Path(
        verification_report["verification_directory"]
    ).resolve()

    allowed_directory = (
        get_run_directory(recovery_report)
        / "rtl_verification"
        / recovery_report["selected_candidate_id"]
    ).resolve()

    if allowed_directory not in verification_directory.parents:

        raise ValueError(
            "Invalid RTL verification directory."
        )

    testbench_path = validate_file_integrity(
        verification_report["testbench"]
    )

    validate_file(
        testbench_path,
        verification_directory
    )

    validate_file(
        verification_report["compile_log"],
        verification_directory
    )

    simulation_log = validate_file(
        verification_report["simulation_log"],
        verification_directory
    )

    validate_file(
        verification_report["simulation_executable"],
        verification_directory
    )

    output_lines = [
        line.strip()
        for line in Path(simulation_log).read_text(
            encoding="utf-8",
            errors="replace"
        ).splitlines()
    ]

    if "VERIFICATION_STATUS: PASS" not in output_lines:

        raise ValueError(
            "Successful verification marker missing."
        )

    if "VERIFICATION_STATUS: FAIL" in output_lines:

        raise ValueError(
            "Functional failure marker detected."
        )

    if parameters["effective_parameters"]:

        validate_file(
            verification_report["parameter_checker"],
            verification_directory
        )

        if "PARAMETER_CHECK_STATUS: PASS" not in output_lines:

            raise ValueError(
                "Parameter verification evidence missing."
            )

        if any(
            line.startswith("PARAMETER_MISMATCH:")
            for line in output_lines
        ):

            raise ValueError(
                "Parameter mismatch detected."
            )

    return True


def validate_reimplementation_inputs(
    recovery_report
):

    configuration = recovery_report[
        "reimplementation_configuration"
    ]

    original = deepcopy(
        recovery_report["original_configuration"]
    )

    rtl_paths = []

    for record in recovery_report[
        "preserved_rtl_files"
    ]:

        path = validate_file_integrity(record)

        rtl_paths.append(str(path))

    original["design"]["rtl_files"] = rtl_paths

    constraint_record = recovery_report[
        "preserved_constraint_file"
    ]

    if constraint_record:

        constraint_path = validate_file_integrity(
            constraint_record
        )

        original["constraints"]["file"] = str(
            constraint_path
        )

    else:

        original["constraints"]["file"] = None

    require_match(
        configuration,
        original,
        "Final reimplementation configuration"
    )

    return deepcopy(configuration)


def validate_implementation_report(
    configuration,
    implementation_report
):

    require_match(
        implementation_report["pipeline_status"],
        "SUCCESS",
        "Implementation pipeline status"
    )

    validation_fields = {
        "target": "target",
        "design": "design",
        "requirements": "requirements",
        "rtl_parameters": "rtl_parameters",
        "advanced_configuration": "advanced",
        "constraints": "constraints"
    }

    for report_key, config_key in (
        validation_fields.items()
    ):

        require_match(
            implementation_report[report_key],
            configuration[config_key],
            report_key
        )


def create_reimplementation_directory(
    recovery_report
):

    candidate_id = recovery_report[
        "selected_candidate_id"
    ]

    if not re.fullmatch(
        r"BASELINE|CANDIDATE_\d{5}",
        candidate_id
    ):

        raise ValueError(
            "Invalid selected configuration ID."
        )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    reimplementation_id = (
        f"REIMPLEMENTATION_{timestamp}"
    )

    directory = (
        get_run_directory(recovery_report)
        / "reimplementation"
        / candidate_id
        / reimplementation_id
    )

    directory.mkdir(
        parents=True,
        exist_ok=False
    )

    return directory, reimplementation_id


def preserve_final_artifacts(
    synthesis_report,
    implementation_report,
    directory
):

    artifacts, path_mapping = (
        preserve_candidate_artifacts(
            implementation_report,
            directory
        )
    )

    require_match(
        len(artifacts),
        10,
        "Preserved artifact count"
    )

    require_match(
        len(set(artifacts.values())),
        10,
        "Unique artifact paths"
    )

    preserved_synthesis = update_preserved_paths(
        synthesis_report,
        path_mapping
    )

    preserved_implementation = update_preserved_paths(
        implementation_report,
        path_mapping
    )

    for artifact_name in [
        "timing_report",
        "resource_report",
        "primitive_report",
        "resource_constraint_report"
    ]:

        path = Path(artifacts[artifact_name])

        data = load_json(path)

        updated_data = update_preserved_paths(
            data,
            path_mapping
        )

        save_json(updated_data, path)

    artifact_records = {}

    for name, path in artifacts.items():

        validated_path = validate_file(
            path,
            directory / "artifacts"
        )

        artifact_records[name] = (
            create_file_record(validated_path)
        )

    synthesis_path = save_json(
        preserved_synthesis,
        directory / "final_synthesis_report.json"
    )

    implementation_path = save_json(
        preserved_implementation,
        directory / "final_implementation_report.json"
    )

    metrics = extract_implementation_metrics(
        preserved_implementation
    )

    metrics_path = save_json(
        metrics,
        directory / "final_implementation_metrics.json"
    )

    return {
        "preserved_artifacts": artifact_records,

        "total_preserved_artifacts": len(
            artifact_records
        ),

        "synthesis_report": synthesis_path,

        "implementation_report": implementation_path,

        "metrics_report": metrics_path,

        "implementation_metrics": metrics,

        "artifact_preservation_status": "PASSED"
    }


def reimplement_configuration(
    recovery_report=None,
    verification_report=None
):

    if recovery_report is None:

        recovery_report = (
            load_latest_recovery_report()
        )

    if verification_report is None:

        verification_report = (
            load_latest_rtl_verification_report()
        )

    handover_valid = validate_verification_handover(
        recovery_report,
        verification_report
    )

    run_directory = get_run_directory(
        recovery_report
    )

    report = {
        "project": "FPGA Optimization Platform",

        "stage": "2.10.4",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": recovery_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": recovery_report[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": recovery_report[
            "selected_candidate_id"
        ],

        "target": deepcopy(
            recovery_report["target"]
        ),

        "analysis_only": recovery_report[
            "analysis_only"
        ],

        "optimisation_objective": recovery_report[
            "optimisation_objective"
        ],

        "configuration_recovery_status": recovery_report[
            "configuration_recovery_status"
        ],

        "rtl_verification_status": verification_report[
            "rtl_verification_status"
        ],

        "source_recovery_generated_at": recovery_report[
            "generated_at"
        ],

        "source_verification_generated_at": verification_report[
            "generated_at"
        ],

        "handover_validation_status": "NOT_PERFORMED",

        "input_integrity_status": "NOT_PERFORMED",

        "synthesis_status": "NOT_PERFORMED",

        "implementation_status": "NOT_PERFORMED",

        "artifact_preservation_status": "NOT_PERFORMED",

        "workspace_restoration_status": "NOT_PERFORMED",

        "reimplementation_status": "NOT_STARTED",

        "timing_status": "NOT_EVALUATED",

        "resource_status": "NOT_EVALUATED",

        "requirement_status": "NOT_EVALUATED",

        "achieved_fmax_mhz": None,

        "preserved_artifacts": {},

        "total_preserved_artifacts": 0,

        "implementation_metrics": None,

        "post_implementation_verification_status": (
            "NOT_PERFORMED"
        ),

        "performance_validation_status": "NOT_PERFORMED",

        "final_acceptance_status": "NOT_PERFORMED",

        "full_timing_signoff": False,

        "deployment_ready": False,

        "run_directory": str(run_directory),

        "error": None,

        "limitations": [
            "RTL verification is limited to supplied test cases.",
            "Successful implementation does not establish functional equivalence.",
            "Post-implementation functional verification is pending.",
            "Performance reproducibility validation is pending.",
            "Bitstream generation is not performed in this stage.",
            "The implementation workspace must not be used concurrently."
        ]
    }

    if not handover_valid:

        report["handover_validation_status"] = (
            "BLOCKED"
        )

        report["reimplementation_status"] = (
            "SKIPPED_RTL_NOT_VERIFIED"
        )

        return report

    report["handover_validation_status"] = "PASSED"

    configuration = validate_reimplementation_inputs(
        recovery_report
    )

    report["input_integrity_status"] = "PASSED"

    directory, reimplementation_id = (
        create_reimplementation_directory(
            recovery_report
        )
    )

    report["reimplementation_id"] = (
        reimplementation_id
    )

    report["reimplementation_directory"] = str(
        directory
    )

    report["configuration_report"] = save_json(
        configuration,
        directory / "final_configuration.json"
    )

    report["effective_parameters"] = deepcopy(
        recovery_report["effective_parameters"]
    )

    report["expected_implementation_metrics"] = deepcopy(
        recovery_report["expected_implementation_metrics"]
    )

    report["source_rtl_files"] = deepcopy(
        recovery_report["preserved_rtl_files"]
    )

    report["source_constraint_file"] = deepcopy(
        recovery_report["preserved_constraint_file"]
    )

    workspace_backup = (
        directory / "workspace_backup"
    )

    workspace_existed = IMPLEMENTATION_DIR.exists()

    workspace_prepared = False

    workspace_moved = False

    start_time = time.perf_counter()

    current_stage = "Workspace preparation"

    report["reimplementation_status"] = "RUNNING"

    print("\n" + "=" * 60)

    print("FINAL FPGA REIMPLEMENTATION")

    print("=" * 60)

    print(
        f"\nSelected configuration: "
        f"{report['selected_candidate_id']}"
    )

    print(
        f"Target device: "
        f"{configuration['target']['device']}"
    )

    try:

        # Move the existing workspace out of the way.
        # The original directory is restored after execution.

        if workspace_existed:

            if not IMPLEMENTATION_DIR.is_dir():

                raise ValueError(
                    "Implementation workspace is not a directory."
                )

            IMPLEMENTATION_DIR.rename(
                workspace_backup
            )

            workspace_moved = True

        workspace_prepared = True

        IMPLEMENTATION_DIR.mkdir(
            parents=True,
            exist_ok=False
        )

        # ==========================================
        # FRESH FPGA SYNTHESIS
        # ==========================================

        current_stage = "FPGA-specific synthesis"

        report["synthesis_status"] = "RUNNING"

        synthesis_report = run_fpga_synthesis(
            configuration
        )

        require_match(
            synthesis_report["pipeline_status"],
            "SUCCESS",
            "Final synthesis status"
        )

        report["synthesis_status"] = "SUCCESS"

        # ==========================================
        # FRESH PLACEMENT AND ROUTING
        # ==========================================

        current_stage = "FPGA implementation"

        report["implementation_status"] = "RUNNING"

        implementation_report = run_fpga_implementation(
            configuration,
            synthesis_report
        )

        validate_implementation_report(
            configuration,
            implementation_report
        )

        report["implementation_status"] = "SUCCESS"

        # ==========================================
        # RECHECK IMPLEMENTATION INPUTS
        # ==========================================

        current_stage = "Post-run input integrity"

        report["input_integrity_status"] = (
            "RECHECK_PENDING"
        )

        validate_reimplementation_inputs(
            recovery_report
        )

        report["input_integrity_status"] = "PASSED"

        # ==========================================
        # PRESERVE FINAL ARTIFACTS
        # ==========================================

        current_stage = "Final artifact preservation"

        report["artifact_preservation_status"] = (
            "RUNNING"
        )

        preserved_results = preserve_final_artifacts(
            synthesis_report,
            implementation_report,
            directory
        )

        report.update(preserved_results)

        metrics = report["implementation_metrics"]

        report["timing_status"] = metrics[
            "status"
        ]["timing_status"]

        report["resource_status"] = metrics[
            "status"
        ]["resource_status"]

        report["requirement_status"] = metrics[
            "status"
        ]["requirement_status"]

        report["physical_capacity_status"] = metrics[
            "status"
        ]["physical_capacity_status"]

        report["achieved_fmax_mhz"] = metrics[
            "performance"
        ]["achieved_fmax_mhz"]

        report["reimplementation_status"] = (
            "COMPLETED"
        )

    except KeyboardInterrupt:

        report["reimplementation_status"] = (
            "CANCELLED"
        )

        report["error"] = {
            "failed_stage": current_stage,
            "error_type": "KeyboardInterrupt",
            "error_message": "Cancelled by user."
        }

    except Exception as error:

        report["reimplementation_status"] = "FAILED"

        report["error"] = {
            "failed_stage": current_stage,
            "error_type": type(error).__name__,
            "error_message": str(error)
        }

    finally:

        for key in [
            "synthesis_status",
            "implementation_status",
            "artifact_preservation_status"
        ]:

            if report[key] == "RUNNING":

                report[key] = (
                    "CANCELLED"
                    if report["reimplementation_status"] == "CANCELLED"
                    else "FAILED"
                )

        if report["input_integrity_status"] == (
            "RECHECK_PENDING"
        ):

            report["input_integrity_status"] = (
                "FAILED"
            )

        if (
            workspace_prepared
            and report["reimplementation_status"]
            != "COMPLETED"
        ):

            try:

                report["preserved_failed_outputs"] = (
                    preserve_failed_candidate_outputs(
                        directory
                    )
                )

            except Exception as error:

                report["failed_output_preservation_error"] = (
                    str(error)
                )

        # ==========================================
        # RESTORE ORIGINAL IMPLEMENTATION WORKSPACE
        # ==========================================

        try:

            if workspace_prepared:

                if IMPLEMENTATION_DIR.exists():

                    shutil.rmtree(
                        IMPLEMENTATION_DIR
                    )

            if workspace_moved:

                workspace_backup.rename(
                    IMPLEMENTATION_DIR
                )

            report["workspace_restoration_status"] = (
                "SUCCESS"
                if workspace_prepared or workspace_moved
                else "NOT_REQUIRED"
            )

        except Exception as error:

            report["workspace_restoration_status"] = (
                "FAILED"
            )

            report["workspace_restoration_error"] = (
                str(error)
            )

            report["workspace_backup_path"] = str(
                workspace_backup
            )

            report["reimplementation_status"] = (
                "WORKSPACE_RESTORATION_FAILED"
            )

        report["completed_at"] = datetime.now(
            timezone.utc
        ).isoformat()

        report["execution_time_seconds"] = round(
            time.perf_counter() - start_time,
            4
        )

        save_json(
            report,
            directory / "reimplementation_report.json"
        )

    return report


def print_reimplementation_report(report):

    print("\n" + "=" * 60)

    print("STAGE 2.10.4: FINAL FPGA REIMPLEMENTATION")

    print("=" * 60)

    fields = {
        "Selected configuration": "selected_candidate_id",

        "RTL verification": "rtl_verification_status",

        "Handover validation": "handover_validation_status",

        "Input integrity": "input_integrity_status",

        "Synthesis": "synthesis_status",

        "Implementation": "implementation_status",

        "Artifact preservation": "artifact_preservation_status",

        "Preserved artifacts": "total_preserved_artifacts",

        "Workspace restoration": "workspace_restoration_status",

        "Timing status": "timing_status",

        "Resource status": "resource_status",

        "Requirement status": "requirement_status",

        "Reimplementation": "reimplementation_status",

        "Post-implementation verification": (
            "post_implementation_verification_status"
        ),

        "Final acceptance": "final_acceptance_status",

        "Deployment ready": "deployment_ready"
    }

    for label, key in fields.items():

        print(f"{label}: {report[key]}")

    fmax = report["achieved_fmax_mhz"]

    if fmax is not None:

        print(f"\nAchieved Fmax: {fmax:.4f} MHz")

    if report.get("execution_time_seconds") is not None:

        print(
            f"Execution time: "
            f"{report['execution_time_seconds']:.4f} seconds"
        )

    if report.get("error"):

        print("\n--- REIMPLEMENTATION ERROR ---")

        for key, value in report["error"].items():

            print(f"{key}: {value}")

    if report.get("workspace_restoration_error"):

        print(
            "\nWorkspace restoration error: "
            + report["workspace_restoration_error"]
        )

        print(
            "Original workspace backup: "
            + report["workspace_backup_path"]
        )

    if report.get("reimplementation_directory"):

        print(
            "\nFinal implementation directory: "
            + report["reimplementation_directory"]
        )


def save_reimplementation_report(report):

    run_directory = get_run_directory(report)

    report_path = save_json(
        report,
        run_directory / "final_reimplementation_report.json"
    )

    pointer = {
        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": report[
            "selected_candidate_id"
        ],

        "reimplementation_id": report.get(
            "reimplementation_id"
        ),

        "report_path": report_path,

        "reimplementation_status": report[
            "reimplementation_status"
        ]
    }

    save_json(
        pointer,
        EXPLORATION_DIR
        / "latest_reimplementation.json"
    )

    print(
        f"\nReimplementation report saved: {report_path}"
    )

    return report_path


if __name__ == "__main__":

    pointer_path = (
        EXPLORATION_DIR
        / "latest_reimplementation.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        report = reimplement_configuration()

        print_reimplementation_report(report)

        save_reimplementation_report(report)

        status = report["reimplementation_status"]

        if status == "CANCELLED":

            raise SystemExit(130)

        if status in [
            "FAILED",
            "WORKSPACE_RESTORATION_FAILED"
        ]:

            raise SystemExit(1)

    except KeyboardInterrupt:

        print("\nReimplementation cancelled.")

        raise SystemExit(130)

    except Exception as error:

        print(f"\nReimplementation failed: {error}")

        raise SystemExit(1)
