import json
import re
import os
import tempfile

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from implementation.stage2_report import (
    load_latest_stage2_report,
    generate_stage3_handover
)

from implementation.configuration_recovery import (
    create_file_record,
    validate_file
)


# ==================================================
# DIRECTORY CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

STAGE3_DIR = OUTPUT_DIR / "stage3"

HANDOVER_DIR = STAGE3_DIR / "handover"

LATEST_HANDOVER_REPORT = (
    STAGE3_DIR / "latest_handover.json"
)


# ==================================================
# HANDOVER DEFINITIONS
# ==================================================

REQUIRED_ARTIFACTS = (
    "mapped_netlist",
    "synthesis_log",
    "routed_netlist",
    "routed_configuration",
    "pnr_report",
    "pnr_log",
    "timing_report",
    "resource_report",
    "primitive_report",
    "resource_constraint_report"
)

ACCEPTANCE_HANDOVER_MAPPING = {
    "ACCEPTED": "AVAILABLE",
    "CONDITIONALLY_ACCEPTED": "CONDITIONALLY_AVAILABLE",
    "INCOMPLETE": "NOT_AVAILABLE",
    "REJECTED": "NOT_AVAILABLE",
    "SKIPPED": "NOT_AVAILABLE",
    "NOT_PERFORMED": "NOT_AVAILABLE"
}


# ==================================================
# GENERAL VALIDATION HELPERS
# ==================================================

def require_condition(condition, message):

    if not condition:
        raise ValueError(message)


def require_match(actual, expected, label):

    if actual != expected:

        raise ValueError(
            f"Handover consistency mismatch: {label}. "
            f"Expected {expected!r}, received {actual!r}."
        )


def validate_snapshot_id(snapshot_id):

    require_condition(
        isinstance(snapshot_id, str)
        and re.fullmatch(
            r"\d{8}_\d{6}_\d{6}",
            snapshot_id
        ) is not None,
        "Invalid baseline snapshot identifier."
    )

    return snapshot_id


def validate_exploration_run_id(run_id):

    require_condition(
        isinstance(run_id, str)
        and re.fullmatch(
            r"EXPLORATION_\d{8}_\d{6}_\d{6}",
            run_id
        ) is not None,
        "Invalid exploration run identifier."
    )

    return run_id


def write_json_atomic(data, file_path):

    file_path = Path(file_path).resolve()

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=file_path.parent,
            suffix=".tmp",
            delete=False
        ) as temporary_file:

            temporary_path = Path(
                temporary_file.name
            )

            json.dump(
                data,
                temporary_file,
                indent=4,
                allow_nan=False
            )

        os.replace(
            temporary_path,
            file_path
        )

    finally:

        if (
            temporary_path is not None
            and temporary_path.exists()
        ):

            temporary_path.unlink()

    return str(file_path)


# ==================================================
# STAGE 2 REPORT RETRIEVAL
# ==================================================

def retrieve_stage2_report():

    report = load_latest_stage2_report()

    require_match(
        report["stage2_report_status"],
        "COMPLETED",
        "Stage 2 report status"
    )

    require_match(
        report["summary_consistency_status"],
        "PASSED",
        "Stage 2 summary consistency"
    )

    require_match(
        report["source_report_consistency_status"],
        "PASSED",
        "Stage 2 source report consistency"
    )

    validate_snapshot_id(
        report["baseline_snapshot_id"]
    )

    run_id = report["exploration_run_id"]

    if run_id is not None:

        validate_exploration_run_id(
            run_id
        )

    require_condition(
        isinstance(
            report["stage3_handover"],
            dict
        ),
        "Stage 3 handover data is invalid."
    )

    return report


# ==================================================
# HANDOVER EXTRACTION AND CONSISTENCY
# ==================================================

def extract_handover(stage2_report):

    handover = deepcopy(
        stage2_report["stage3_handover"]
    )

    # Reconstruct the expected handover using
    # the existing Stage 2 reporting function.

    expected_handover = generate_stage3_handover(
        stage2_report["baseline_summary"],
        stage2_report["final_verification_summary"]
    )

    # Reports generated without an accepted final configuration can have an
    # empty verification artifact collection even though the baseline RTL
    # snapshot is preserved and independently referenced by Stage 2.
    preserved_rtl = stage2_report.get(
        "baseline_summary", {}
    ).get("preserved_rtl_files")
    for candidate in (handover, expected_handover):
        references = candidate.get("artifact_references")
        if (
            isinstance(references, dict)
            and not references.get("preserved_rtl_files")
            and isinstance(preserved_rtl, list)
            and preserved_rtl
        ):
            references["preserved_rtl_files"] = deepcopy(
                preserved_rtl
            )

    require_match(
        handover,
        expected_handover,
        "Reconstructed Stage 3 handover"
    )

    require_match(
        handover["handover_stage"],
        "Stage 3",
        "Handover destination"
    )

    require_match(
        handover["final_acceptance_status"],
        stage2_report["final_acceptance_status"],
        "Final acceptance status"
    )

    require_match(
        handover["selected_candidate_id"],
        stage2_report["selected_candidate_id"],
        "Selected candidate identity"
    )

    require_match(
        handover["analysis_only"],
        stage2_report["analysis_only"],
        "Analysis-only classification"
    )

    require_match(
        handover["deployment_ready"],
        stage2_report["deployment_ready"],
        "Deployment readiness"
    )

    # Stage 2 must never automatically authorize
    # bitstream generation or physical deployment.

    for field in (
        "bitstream_generation_authorized",
        "automatic_deployment_allowed",
        "deployment_ready"
    ):

        require_condition(
            handover[field] is False,
            f"Unexpected authorization: {field}."
        )

    require_condition(
        handover[
            "deployment_reassessment_required"
        ] is True,
        "Deployment reassessment must be required."
    )

    require_condition(
        handover[
            "reporting_handover_available"
        ] is True,
        "Stage 2 reporting handover is unavailable."
    )

    return handover


# ==================================================
# HANDOVER CLASSIFICATION
# ==================================================

def classify_handover(handover):

    acceptance_status = handover[
        "final_acceptance_status"
    ]

    require_condition(
        acceptance_status
        in ACCEPTANCE_HANDOVER_MAPPING,
        f"Unsupported acceptance status: "
        f"{acceptance_status}"
    )

    expected_status = (
        ACCEPTANCE_HANDOVER_MAPPING[
            acceptance_status
        ]
    )

    require_match(
        handover["handover_status"],
        expected_status,
        "Handover classification"
    )

    configuration_available = (
        expected_status in (
            "AVAILABLE",
            "CONDITIONALLY_AVAILABLE"
        )
    )

    if expected_status == "AVAILABLE":

        processing_mode = (
            "ACCEPTED_CONFIGURATION"
        )

    elif expected_status == (
        "CONDITIONALLY_AVAILABLE"
    ):

        processing_mode = (
            "CONDITIONAL_CONFIGURATION"
        )

    else:

        processing_mode = "REPORTING_ONLY"

    return {

        "handover_status": expected_status,

        "final_acceptance_status": (
            acceptance_status
        ),

        "processing_mode": processing_mode,

        "reporting_available": True,

        "accepted_configuration_available": (
            configuration_available
        ),

        "deployment_assessment_available": (
            configuration_available
        ),

        "deployment_reassessment_required": True,

        "bitstream_generation_authorized": False,

        "automatic_deployment_allowed": False
    }


# ==================================================
# ARTIFACT REFERENCE VALIDATION
# ==================================================

def validate_artifact_reference(
    name,
    reference,
    allowed_directory
):

    require_condition(
        isinstance(reference, dict),
        f"Invalid artifact reference: {name}"
    )

    for field in (
        "path",
        "size_bytes",
        "sha256"
    ):

        require_condition(
            field in reference,
            f"Missing {field} for artifact {name}."
        )

    validated_path = validate_file(
        reference["path"],
        Path(allowed_directory).resolve()
    )

    actual_reference = create_file_record(
        validated_path
    )

    require_match(
        actual_reference,
        reference,
        f"{name} artifact integrity"
    )

    return {

        "artifact_name": name,

        "path": actual_reference["path"],

        "size_bytes": actual_reference[
            "size_bytes"
        ],

        "sha256": actual_reference["sha256"],

        "integrity_status": "PASSED"
    }


def validate_artifact_collection(
    references,
    allowed_directory,
    require_all=True
):

    require_condition(
        isinstance(references, dict),
        "Artifact collection must be a dictionary."
    )

    if require_all:

        missing_artifacts = [
            name
            for name in REQUIRED_ARTIFACTS
            if name not in references
        ]

        require_condition(
            not missing_artifacts,
            f"Missing required artifacts: "
            f"{missing_artifacts}"
        )

    validated_artifacts = {}

    def validate_and_store(name, reference):

        require_condition(
            name not in validated_artifacts,
            f"Duplicate artifact reference: {name}"
        )

        validated_artifacts[name] = (
            validate_artifact_reference(
                name,
                reference,
                allowed_directory
            )
        )

    for name, reference in references.items():

        if name == "preserved_rtl_files":

            require_condition(
                isinstance(reference, list)
                and bool(reference),
                "Invalid preserved RTL file collection."
            )

            for index, rtl_reference in enumerate(
                reference
            ):

                validate_and_store(
                    f"{name}_{index}",
                    rtl_reference
                )

        elif (
            name == "preserved_constraint_file"
            and reference is None
        ):

            continue

        else:

            validate_and_store(
                name,
                reference
            )

    total_artifacts = len(validated_artifacts)

    return {

        "total_artifacts": total_artifacts,

        "validated_artifacts": len(
            validated_artifacts
        ),

        "artifact_validation_status": (
            "PASSED"
            if validated_artifacts
            else "NOT_APPLICABLE"
        ),

        "artifacts": validated_artifacts
    }# ==================================================
# BASELINE ARTIFACT VALIDATION
# ==================================================

def validate_baseline_artifacts(
    stage2_report,
    handover
):

    snapshot_id = validate_snapshot_id(
        stage2_report["baseline_snapshot_id"]
    )

    baseline_directory = (
        OUTPUT_DIR
        / "baseline"
        / snapshot_id
        / "artifacts"
    )

    return validate_artifact_collection(
        handover["baseline_artifact_references"],
        baseline_directory,
        require_all=True
    )


# ==================================================
# ACCEPTED CONFIGURATION VALIDATION
# ==================================================

def validate_accepted_configuration(
    stage2_report,
    handover,
    classification
):

    configuration = handover[
        "accepted_configuration"
    ]

    metrics = handover[
        "final_implementation_metrics"
    ]

    if not classification[
        "accepted_configuration_available"
    ]:

        require_condition(
            configuration is None,
            "An unavailable handover contains "
            "an accepted configuration."
        )

        return {

            "configuration_validation_status": (
                "NOT_APPLICABLE"
            ),

            "accepted_configuration_available": (
                False
            ),

            "target_consistency_status": (
                "NOT_APPLICABLE"
            ),

            "requirement_consistency_status": (
                "NOT_APPLICABLE"
            )
        }

    require_condition(
        isinstance(configuration, dict)
        and bool(configuration),
        "Accepted configuration is missing."
    )

    require_condition(
        isinstance(metrics, dict)
        and bool(metrics),
        "Final implementation metrics are missing."
    )

    require_condition(
        handover["selected_candidate_id"]
        is not None,
        "Selected candidate identity is missing."
    )

    require_condition(
        stage2_report["exploration_run_id"]
        is not None,
        "Accepted configuration has no "
        "exploration run identifier."
    )

    for field in ("family", "device"):

        require_match(
        configuration["requirements"]["optimisation_objective"],
        stage2_report["optimisation_objective"],
        "Accepted configuration objective"
        )

        require_match(
            metrics["target"][field],
            configuration["target"][field],
            f"Final metrics target {field}"
        )

    require_match(
        configuration["requirements"],
        stage2_report["requirements"],
        "Accepted configuration requirements"
    )

    require_match(
            configuration["requirements"]["optimisation_objective"],
            stage2_report["optimisation_objective"],
            "Accepted configuration objective"
            )

    require_match(
        metrics["analysis_only"],
        handover["analysis_only"],
        "Final metrics analysis-only status"
    )

    require_match(
        metrics["status"]["pipeline_status"],
        "SUCCESS",
        "Final implementation pipeline status"
    )

    require_match(
        metrics["status"]["requirement_status"],
        "PASS",
        "Final implementation requirement status"
    )

    require_match(
        metrics["performance"][
            "target_frequency_mhz"
        ],
        configuration["requirements"][
            "target_frequency_mhz"
        ],
        "Final implementation target frequency"
    )

    return {

        "configuration_validation_status": (
            "PASSED"
        ),

        "accepted_configuration_available": True,

        "target_consistency_status": "PASSED",

        "requirement_consistency_status": "PASSED"
    }


# ==================================================
# FINAL IMPLEMENTATION ARTIFACT VALIDATION
# ==================================================

def validate_final_artifacts(
    stage2_report,
    handover,
    classification
):

    references = deepcopy(
        handover["artifact_references"]
    )

    if not references.get("preserved_rtl_files"):
        preserved_rtl = stage2_report.get(
            "baseline_summary", {}
        ).get("preserved_rtl_files")
        if isinstance(preserved_rtl, list) and preserved_rtl:
            references["preserved_rtl_files"] = preserved_rtl

    accepted = classification[
        "accepted_configuration_available"
    ]

    require_condition(
        isinstance(references, dict),
        "Invalid final artifact collection."
    )

    if not references:

        require_condition(
            not accepted,
            "Accepted configuration artifacts are missing."
        )

        return {
            "total_artifacts": 0,
            "validated_artifacts": 0,
            "artifact_validation_status": "NOT_APPLICABLE",
            "artifacts": {}
        }

    snapshot_id = validate_snapshot_id(
        stage2_report["baseline_snapshot_id"]
    )

    raw_run_id = stage2_report.get(
        "exploration_run_id"
    )

    # Analysis-only exploration may legitimately have no run identifier.
    # Require one when accepted final artifacts depend on an exploration run;
    # otherwise preserve the snapshot-only validation path.
    if accepted or any(
        name in references
        for name in REQUIRED_ARTIFACTS
    ):

        run_id = validate_exploration_run_id(
            raw_run_id
        )

    elif raw_run_id is not None:

        run_id = validate_exploration_run_id(
            raw_run_id
        )

    else:

        run_id = None

    snapshot_directory = (
        OUTPUT_DIR / "baseline" / snapshot_id
    )

    run_directory = (
        OUTPUT_DIR / "exploration" / "runs" / run_id
        if run_id is not None
        else snapshot_directory
    )

    reimplementation_directory = (
        run_directory / "reimplementation"
    )

    rtl_verification_directory = (
        run_directory / "rtl_verification"
    )

    validated_artifacts = {}

    def store(name, record):

        require_condition(
            name not in validated_artifacts,
            f"Duplicate artifact: {name}"
        )

        validated_artifacts[name] = record

    def validate_hashed(name, reference, directory):

        store(
            name,
            validate_artifact_reference(
                name,
                reference,
                directory
            )
        )

    def validate_path(name, reference, directory):

        require_condition(
            isinstance(reference, str)
            and bool(reference.strip()),
            f"Invalid artifact path: {name}"
        )

        path = validate_file(
            reference,
            directory
        )

        record = create_file_record(path)

        store(
            name,
            {
                "artifact_name": name,
                "path": record["path"],
                "size_bytes": record["size_bytes"],
                "sha256": record["sha256"],
                "integrity_status": "PASSED",
                "integrity_scope": "HANDOVER_TIME_ONLY"
            }
        )

    def validate_directory(reference, allowed_directory):

        require_condition(
            isinstance(reference, str)
            and bool(reference.strip()),
            "Invalid verification directory."
        )

        path = Path(reference).resolve()

        allowed = Path(
            allowed_directory
        ).resolve()

        require_condition(
            path == allowed or allowed in path.parents,
            f"Directory outside permitted location: {path}"
        )

        require_condition(
            path.is_dir(),
            f"Verification directory missing: {path}"
        )

        return path

    def validate_simulation(name, collection, directory):

        require_condition(
            isinstance(collection, dict),
            f"Invalid simulation collection: {name}"
        )

        verification_directory = directory

        if collection.get("verification_directory"):

            verification_directory = validate_directory(
                collection["verification_directory"],
                directory
            )

        for key, value in collection.items():

            artifact_name = f"{name}.{key}"

            if key == "verification_directory":

                continue

            if value is None:

                continue

            if isinstance(value, list):

                for index, item in enumerate(value):

                    validate_path(
                        f"{artifact_name}_{index}",
                        item,
                        verification_directory
                    )

            elif isinstance(value, dict):

                validate_hashed(
                    artifact_name,
                    value,
                    verification_directory
                )

            else:

                validate_path(
                    artifact_name,
                    value,
                    verification_directory
                )

    implementation_artifacts = references.get(
        "final_implementation_artifacts"
    )

    # Support both the actual nested Stage 2 format
    # and the existing flat regression-test format.

    if implementation_artifacts is None:

        implementation_artifacts = {
            name: references[name]
            for name in REQUIRED_ARTIFACTS
            if name in references
        }

        implementation_directory = run_directory

    else:

        implementation_directory = (
            reimplementation_directory
        )

    implementation_validation = (
        validate_artifact_collection(
            implementation_artifacts,
            implementation_directory,
            require_all=accepted
        )
    )

    for name, record in (
        implementation_validation["artifacts"].items()
    ):

        store(name, record)

    for name, reference in references.items():

        if name == "final_implementation_artifacts":

            continue

        if name in REQUIRED_ARTIFACTS:

            continue

        if name == "preserved_rtl_files":

            require_condition(
                isinstance(reference, list)
                and bool(reference),
                "Invalid preserved RTL file collection."
            )

            for index, item in enumerate(reference):

                validate_hashed(
                    f"preserved_rtl_files_{index}",
                    item,
                    snapshot_directory / "rtl"
                )

        elif name == "preserved_constraint_file":

            if reference is not None:

                validate_hashed(
                    name,
                    reference,
                    snapshot_directory / "artifacts"
                )

        elif name in (
            "final_configuration_report",
            "final_implementation_report",
            "final_metrics_report"
        ):

            if reference is not None:

                validate_path(
                    name,
                    reference,
                    reimplementation_directory
                )

        elif name == "rtl_testbench":

            if reference is not None:

                validate_hashed(
                    name,
                    reference,
                    rtl_verification_directory
                )

        elif name == "rtl_simulation_artifacts":

            if reference is not None:

                validate_simulation(
                    name,
                    reference,
                    rtl_verification_directory
                )

        elif name in (
            "post_synthesis_simulation_artifacts",
            "post_route_simulation_artifacts"
        ):

            if reference is not None:

                validate_simulation(
                    name,
                    reference,
                    reimplementation_directory
                )

        else:

            raise ValueError(
                f"Unsupported final artifact reference: {name}"
            )

    total_artifacts = len(validated_artifacts)

    return {

        "total_artifacts": total_artifacts,

        "validated_artifacts": total_artifacts,

        "artifact_validation_status": (
            "PASSED"
            if validated_artifacts
            else "NOT_APPLICABLE"
        ),

        "artifacts": validated_artifacts
    }
# ==================================================
# STAGE 3 HANDOVER REPORT GENERATION
# ==================================================

def generate_handover_report():

    stage2_report = retrieve_stage2_report()

    handover = extract_handover(
        stage2_report
    )

    classification = classify_handover(
        handover
    )

    baseline_validation = (
        validate_baseline_artifacts(
            stage2_report,
            handover
        )
    )

    configuration_validation = (
        validate_accepted_configuration(
            stage2_report,
            handover,
            classification
        )
    )

    final_artifact_validation = (
        validate_final_artifacts(
            stage2_report,
            handover,
            classification
        )
    )

    report = {

        "project": (
            "Intelligent FPGA Design Analysis "
            "and Optimisation Platform"
        ),

        "stage": "3.1",

        "report_type": "STAGE3_HANDOVER",

        "schema_version": "1.0",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "source_stage2_generated_at": (
            stage2_report["generated_at"]
        ),

        "baseline_snapshot_id": (
            stage2_report["baseline_snapshot_id"]
        ),

        "exploration_run_id": (
            stage2_report["exploration_run_id"]
        ),

        "target": deepcopy(
            stage2_report["target"]
        ),

        "design": deepcopy(
            stage2_report["design"]
        ),

        "requirements": deepcopy(
            stage2_report["requirements"]
        ),

        "optimisation_objective": (
            stage2_report["optimisation_objective"]
        ),

        "selected_candidate_id": (
            handover["selected_candidate_id"]
        ),

        "classification": classification,

        "accepted_configuration": deepcopy(
            handover["accepted_configuration"]
        ),

        "effective_parameters": deepcopy(
            handover["effective_parameters"]
        ),

        "final_implementation_metrics": deepcopy(
            handover["final_implementation_metrics"]
        ),

        "baseline_artifact_validation": (
            baseline_validation
        ),

        "configuration_validation": (
            configuration_validation
        ),

        "final_artifact_validation": (
            final_artifact_validation
        ),

        "total_validated_artifacts": (
            baseline_validation[
                "validated_artifacts"
            ]
            + final_artifact_validation[
                "validated_artifacts"
            ]
        ),

        "analysis_only": (
            handover["analysis_only"]
        ),

        "functional_equivalence_established": (
            handover[
                "functional_equivalence_established"
            ]
        ),

        "full_timing_signoff": (
            handover["full_timing_signoff"]
        ),

        "deployment_ready": False,

        "deployment_blockers": deepcopy(
            handover["deployment_blockers"]
        ),

        "bitstream_generation_status": (
            "NOT_PERFORMED"
        ),

        "bitstream_generation_authorized": False,

        "automatic_deployment_allowed": False,

        "deployment_reassessment_required": True,

        "handover_reason": (
            handover["handover_reason"]
        ),

        "source_handover": deepcopy(
            handover
        ),

        "stage2_report_validation_status": (
            "PASSED"
        ),

        "handover_consistency_status": "PASSED",

        "handover_processing_status": "COMPLETED"
    }

    return report


# ==================================================
# HANDOVER REPORT PRESERVATION
# ==================================================

def save_handover_report(report):

    snapshot_id = validate_snapshot_id(
        report["baseline_snapshot_id"]
    )

    require_match(
        report["handover_processing_status"],
        "COMPLETED",
        "Handover report completion"
    )

    report_path = (
        HANDOVER_DIR
        / snapshot_id
        / "stage3_handover_report.json"
    )

    saved_path = write_json_atomic(
        report,
        report_path
    )

    pointer = {

        "report_path": saved_path,

        "report_reference": create_file_record(
            saved_path
        ),

        "baseline_snapshot_id": snapshot_id,

        "exploration_run_id": (
            report["exploration_run_id"]
        ),

        "generated_at": report["generated_at"],

        "source_stage2_generated_at": (
            report["source_stage2_generated_at"]
        ),

        "handover_status": report[
            "classification"
        ]["handover_status"],

        "processing_mode": report[
            "classification"
        ]["processing_mode"],

        "handover_processing_status": (
            report["handover_processing_status"]
        ),

        "deployment_ready": False,

        "bitstream_generation_authorized": False
    }

    write_json_atomic(
        pointer,
        LATEST_HANDOVER_REPORT
    )

    return saved_path


# ==================================================
# SAVED HANDOVER REPORT RETRIEVAL
# ==================================================

def load_latest_handover_report():

    with LATEST_HANDOVER_REPORT.open(
        "r",
        encoding="utf-8"
    ) as file:

        pointer = json.load(file)

    snapshot_id = validate_snapshot_id(
        pointer["baseline_snapshot_id"]
    )

    expected_path = (
        HANDOVER_DIR
        / snapshot_id
        / "stage3_handover_report.json"
    ).resolve()

    actual_path = Path(
        pointer["report_path"]
    ).resolve()

    require_match(
        actual_path,
        expected_path,
        "Stage 3 handover report path"
    )

    validated_path = validate_file(
        actual_path,
        HANDOVER_DIR.resolve()
    )

    require_match(
        create_file_record(validated_path),
        pointer["report_reference"],
        "Saved handover report integrity"
    )

    with Path(validated_path).open(
        "r",
        encoding="utf-8"
    ) as file:

        report = json.load(file)

    for field in (

        "baseline_snapshot_id",

        "exploration_run_id",

        "generated_at",

        "source_stage2_generated_at",

        "handover_processing_status",

        "deployment_ready",

        "bitstream_generation_authorized"
    ):

        require_match(
            report[field],
            pointer[field],
            f"Handover pointer {field}"
        )

    for field in (
        "handover_status",
        "processing_mode"
    ):

        require_match(
            report["classification"][field],
            pointer[field],
            f"Handover pointer {field}"
        )

    # Reject a stale handover if Stage 2 has
    # subsequently produced a different report.

    current_stage2 = retrieve_stage2_report()

    require_match(
        report["baseline_snapshot_id"],
        current_stage2["baseline_snapshot_id"],
        "Current Stage 2 baseline identity"
    )

    require_match(
        report["exploration_run_id"],
        current_stage2["exploration_run_id"],
        "Current Stage 2 exploration identity"
    )

    require_match(
        report["source_stage2_generated_at"],
        current_stage2["generated_at"],
        "Current Stage 2 report generation time"
    )

    # Revalidate the current handover and its
    # referenced artifacts before returning it.

    regenerated_report = (
        generate_handover_report()
    )

    saved_comparison = deepcopy(report)

    regenerated_comparison = deepcopy(
        regenerated_report
    )

    saved_comparison.pop("generated_at")

    regenerated_comparison.pop("generated_at")

    require_match(
        saved_comparison,
        regenerated_comparison,
        "Saved and regenerated handover reports"
    )

    return report


# ==================================================
# CONSOLE REPORTING
# ==================================================

def print_handover_summary(report):

    classification = report["classification"]

    baseline = report[
        "baseline_artifact_validation"
    ]

    final_artifacts = report[
        "final_artifact_validation"
    ]

    print("\n" + "=" * 65)

    print("STAGE 3.1 - HANDOVER PROCESSING")

    print("=" * 65)

    print("\n--- SOURCE REPORT ---")

    print(
        "Baseline snapshot:",
        report["baseline_snapshot_id"]
    )

    print(
        "Exploration run:",
        report["exploration_run_id"]
    )

    print(
        "FPGA family:",
        report["target"]["family"]
    )

    print(
        "FPGA device:",
        report["target"]["device"]
    )

    print("\n--- HANDOVER CLASSIFICATION ---")

    print(
        "Final acceptance:",
        classification[
            "final_acceptance_status"
        ]
    )

    print(
        "Handover status:",
        classification["handover_status"]
    )

    print(
        "Processing mode:",
        classification["processing_mode"]
    )

    print(
        "Reporting available:",
        classification["reporting_available"]
    )

    print(
        "Accepted configuration available:",
        classification[
            "accepted_configuration_available"
        ]
    )

    print(
        "Deployment assessment available:",
        classification[
            "deployment_assessment_available"
        ]
    )

    print("\n--- ARTIFACT VALIDATION ---")

    print(
        "Baseline artifacts:",
        f"{baseline['validated_artifacts']}/"
        f"{baseline['total_artifacts']}"
    )

    print(
        "Baseline artifact validation:",
        baseline["artifact_validation_status"]
    )

    print(
        "Final implementation artifacts:",
        f"{final_artifacts['validated_artifacts']}/"
        f"{final_artifacts['total_artifacts']}"
    )

    print(
        "Final artifact validation:",
        final_artifacts[
            "artifact_validation_status"
        ]
    )

    print(
        "Total validated artifacts:",
        report["total_validated_artifacts"]
    )

    print(
        "Configuration validation:",
        report["configuration_validation"][
            "configuration_validation_status"
        ]
    )

    print("\n--- DEPLOYMENT RESTRICTIONS ---")

    print(
        "Analysis only:",
        report["analysis_only"]
    )

    print(
        "Deployment ready:",
        report["deployment_ready"]
    )

    print(
        "Bitstream generation authorized:",
        report["bitstream_generation_authorized"]
    )

    print(
        "Deployment reassessment required:",
        report["deployment_reassessment_required"]
    )

    print("\nDeployment blockers:")

    for blocker in report[
        "deployment_blockers"
    ]:

        print(f"  - {blocker}")

    print("\n--- HANDOVER PROCESSING STATUS ---")

    print(
        "Stage 2 report validation:",
        report["stage2_report_validation_status"]
    )

    print(
        "Handover consistency:",
        report["handover_consistency_status"]
    )

    print(
        "Handover processing:",
        report["handover_processing_status"]
    )

    print("=" * 65)


# ==================================================
# COMPLETE HANDOVER WORKFLOW
# ==================================================

def process_stage2_handover():

    # Invalidate the previous latest pointer
    # before attempting a new handover.

    if LATEST_HANDOVER_REPORT.exists():

        LATEST_HANDOVER_REPORT.unlink()

    report = generate_handover_report()

    try:

        report_path = save_handover_report(
            report
        )

        # Confirm that the saved report can be
        # retrieved and independently revalidated.

        load_latest_handover_report()

    except Exception:

        if LATEST_HANDOVER_REPORT.exists():

            LATEST_HANDOVER_REPORT.unlink()

        raise

    print_handover_summary(report)

    print(
        "\nHandover report saved to:",
        report_path
    )

    print(
        "Latest handover pointer:",
        LATEST_HANDOVER_REPORT
    )

    return report


# ==================================================
# STANDALONE EXECUTION
# ==================================================

if __name__ == "__main__":

    try:

        process_stage2_handover()

    except KeyboardInterrupt:

        print(
            "\nStage 3 handover processing "
            "interrupted."
        )

        raise SystemExit(130)

    except Exception as error:

        print(
            "\nStage 3 handover processing failed."
        )

        print(
            f"Error type: {type(error).__name__}"
        )

        print(f"Error: {error}")

        raise SystemExit(1)
