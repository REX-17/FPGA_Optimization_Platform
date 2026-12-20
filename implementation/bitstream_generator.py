import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from finalization.deployment_assessor import (
    load_latest_deployment_report
)

from finalization.artifact_manager import (
    OUTPUT_DIR,
    create_artifact_record,
    validate_artifact_record,
    create_artifact_directory,
    create_artifact_manifest,
    validate_artifact_manifest,
    write_json_atomic
)


STAGE3_DIR = OUTPUT_DIR / "stage3"

LATEST_BITSTREAM_REPORT = (
    STAGE3_DIR / "latest_bitstream.json"
)


BITSTREAM_TOOLS = {

    "ECP5": {
        "executable": "ecppack",
        "input_extension": ".config",
        "output_extension": ".bit"
    },

    "iCE40": {
        "executable": "icepack",
        "input_extension": ".asc",
        "output_extension": ".bin"
    }
}


def require_condition(condition, message):

    if not condition:
        raise ValueError(message)


class BitstreamGenerationNotAuthorized(ValueError):

    """A completed deployment assessment explicitly blocks bitstream output."""


def validate_generation_authorization(deployment):

    if not isinstance(deployment, dict):
        raise ValueError("Deployment assessment is malformed.")

    assessment_status = deployment["assessment_status"]
    final_acceptance_status = deployment[
        "final_acceptance_status"
    ]
    analysis_only = deployment["analysis_only"]
    eligible = deployment["bitstream_generation_eligible"]
    authorized = deployment["bitstream_generation_authorized"]
    scope = deployment["bitstream_generation_scope"]
    failed_checks = deployment["failed_checks"]
    checks = deployment["assessment_checks"]

    require_condition(
        assessment_status == "COMPLETED",
        "Deployment assessment is incomplete."
    )

    require_condition(
        type(analysis_only) is bool
        and type(eligible) is bool
        and type(authorized) is bool,
        "Deployment authorization fields are malformed."
    )

    required_checks = {
        "acceptance",
        "device",
        "physical_constraints",
        "functional_verification",
        "timing",
        "resources",
        "implementation_artifacts",
        "toolchain"
    }

    require_condition(
        isinstance(checks, dict)
        and set(checks) == required_checks,
        "Deployment assessment checks are incomplete."
    )

    if not eligible:

        require_condition(
            authorized is False and scope == "NONE",
            "Ineligible deployment authorization fields are inconsistent."
        )

        raise BitstreamGenerationNotAuthorized(
            "Deployment assessment completed without bitstream eligibility."
        )

    require_condition(
        authorized is True
        and final_acceptance_status == "ACCEPTED"
        and analysis_only is False
        and scope == "EXPERIMENTAL_ONLY",
        "Eligible bitstream authorization fields are inconsistent."
    )

    require_condition(
        type(failed_checks) is int and failed_checks == 0,
        "Deployment assessment contains failed checks."
    )

    required_checks = {
        "acceptance",
        "device",
        "physical_constraints",
        "functional_verification",
        "timing",
        "resources",
        "implementation_artifacts",
        "toolchain"
    }

    for name, check in checks.items():

        require_condition(
            isinstance(check, dict)
            and check.get("status") == "PASS",
            f"Deployment check failed or is malformed: {name}"
        )

    return True


def retrieve_source_configuration(deployment):

    handover = deployment["source_handover"]

    validation = handover["final_artifact_validation"]

    require_condition(
        validation["artifact_validation_status"]
        == "PASSED",
        "Final artifact validation has not passed."
    )

    artifacts = validation["artifacts"]

    require_condition(
        "routed_configuration" in artifacts,
        "Final routed configuration is missing."
    )

    reference = artifacts["routed_configuration"]

    require_condition(
        reference["integrity_status"] == "PASSED",
        "Routed configuration integrity is invalid."
    )

    require_condition(
        reference.get("integrity_scope")
        != "HANDOVER_TIME_ONLY",
        "Original routed configuration integrity is unavailable."
    )

    run_id = deployment["exploration_run_id"]

    allowed_directory = (
        OUTPUT_DIR
        / "exploration"
        / "runs"
        / run_id
        / "reimplementation"
    )

    record = validate_artifact_record(
        reference,
        allowed_directory
    )

    require_condition(
        record["size_bytes"] > 0,
        "Routed configuration is empty."
    )

    return record


def resolve_bitstream_tool(family):

    require_condition(
        family in BITSTREAM_TOOLS,
        f"Unsupported FPGA family: {family}"
    )

    profile = BITSTREAM_TOOLS[family]

    executable = shutil.which(
        profile["executable"]
    )

    require_condition(
        executable is not None,
        f"Tool unavailable: {profile['executable']}"
    )

    return executable, profile


def execute_bitstream_tool(
    executable,
    source_path,
    output_path,
    log_path,
    timeout=300
):
    source_path = Path(source_path).resolve()
    output_path = Path(output_path).resolve()
    log_path = Path(log_path).resolve()

    output_path.unlink(missing_ok=True)

    with tempfile.TemporaryDirectory(
        prefix="fpga_pack_"
    ) as temp_dir:

        workspace = Path(temp_dir)

        local_source = workspace / (
            "design" + source_path.suffix
        )

        local_output = workspace / (
            "design" + output_path.suffix
        )

        shutil.copy2(source_path, local_source)

        command = [
            str(executable),
            local_source.name,
            local_output.name
        ]

        with log_path.open(
            "w",
            encoding="utf-8"
        ) as log:

            log.write(
                "Command: " + " ".join(command) + "\n"
            )

            log.write(
                f"Working directory: {workspace}\n\n"
            )

            log.flush()

            try:
                result = subprocess.run(
                    command,
                    cwd=str(workspace),
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    timeout=timeout
                )

            except subprocess.TimeoutExpired as exc:
                log.write("\nPacking tool timed out.\n")

                raise RuntimeError(
                    f"Bitstream generation timed out. "
                    f"See: {log_path}"
                ) from exc

            log.write(
                f"\nReturn code: {result.returncode}\n"
            )

        if result.returncode != 0:
            raise RuntimeError(
                f"Bitstream generation failed. "
                f"See: {log_path}"
            )

        if (
            not local_output.is_file()
            or local_output.stat().st_size == 0
        ):
            raise RuntimeError(
                "Packing tool did not generate "
                "a valid non-empty bitstream."
            )

        shutil.copy2(local_output, output_path)

        if (
            not output_path.is_file()
            or output_path.stat().st_size
            != local_output.stat().st_size
        ):
            output_path.unlink(missing_ok=True)

            raise RuntimeError(
                "Generated bitstream preservation failed."
            )

    return command
def generate_bitstream():

    if LATEST_BITSTREAM_REPORT.exists():

        LATEST_BITSTREAM_REPORT.unlink()

    deployment = load_latest_deployment_report()

    validate_generation_authorization(
        deployment
    )

    source = retrieve_source_configuration(
        deployment
    )

    family = deployment["target"]["family"]

    executable, profile = resolve_bitstream_tool(
        family
    )

    source_path = Path(source["path"])

    require_condition(
        source_path.suffix.lower()
        == profile["input_extension"],
        "Incorrect routed configuration format."
    )

    directory = create_artifact_directory(
        deployment["baseline_snapshot_id"]
    )

    copied_source = (
        directory
        / f"routed_configuration{profile['input_extension']}"
    )

    bitstream_path = (
        directory
        / f"final_bitstream{profile['output_extension']}"
    )

    log_path = directory / "bitstream_generation.log"

    report_path = directory / "bitstream_report.json"

    try:

        shutil.copy2(
            source_path,
            copied_source
        )

        copied_record = create_artifact_record(
            copied_source
        )

        require_condition(
            copied_record["sha256"] == source["sha256"]
            and copied_record["size_bytes"]
            == source["size_bytes"],
            "Copied configuration integrity mismatch."
        )

        command = execute_bitstream_tool(
            executable,
            copied_source,
            bitstream_path,
            log_path
        )

        validate_artifact_record(
            copied_record,
            directory
        )

        # Confirm that the source assessment remains current.

        current_deployment = (
            load_latest_deployment_report()
        )

        require_condition(
            current_deployment == deployment,
            "Deployment assessment changed during generation."
        )

        bitstream_record = create_artifact_record(
            bitstream_path
        )

        report = {

            "stage": "3.3",

            "report_type": "BITSTREAM_GENERATION",

            "schema_version": "1.0",

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "source_deployment_generated_at": (
                deployment["generated_at"]
            ),

            "baseline_snapshot_id": (
                deployment["baseline_snapshot_id"]
            ),

            "exploration_run_id": (
                deployment["exploration_run_id"]
            ),

            "target": deployment["target"],

            "selected_candidate_id": (
                deployment["selected_candidate_id"]
            ),

            "source_configuration": source,

            "preserved_configuration": copied_record,

            "bitstream": bitstream_record,

            "generation_log": create_artifact_record(
                log_path
            ),

            "tool": profile["executable"],

            "command": command,

            "bitstream_generation_status": "COMPLETED",

            "bitstream_generation_scope": (
                "EXPERIMENTAL_ONLY"
            ),

            "bitstream_integrity_status": "PASSED",

            "physical_hardware_validated": False,

            "deployment_ready": False,

            "automatic_deployment_allowed": False
        }

        write_json_atomic(
            report,
            report_path
        )

        manifest_path, manifest = (
            create_artifact_manifest(
                directory,

                {
                    "routed_configuration": copied_source,
                    "bitstream": bitstream_path,
                    "generation_log": log_path,
                    "generation_report": report_path
                },

                {
                    "stage": "3.3",

                    "target": deployment["target"],

                    "baseline_snapshot_id": (
                        deployment["baseline_snapshot_id"]
                    ),

                    "exploration_run_id": (
                        deployment["exploration_run_id"]
                    ),

                    "scope": "EXPERIMENTAL_ONLY"
                }
            )
        )

        validate_artifact_manifest(
            manifest_path
        )

        pointer = {

            "report_reference": create_artifact_record(
                report_path
            ),

            "manifest_reference": create_artifact_record(
                manifest_path
            ),

            "baseline_snapshot_id": (
                deployment["baseline_snapshot_id"]
            ),

            "exploration_run_id": (
                deployment["exploration_run_id"]
            ),

            "source_deployment_generated_at": (
                deployment["generated_at"]
            ),

            "bitstream_generation_status": "COMPLETED",

            "deployment_ready": False
        }

        write_json_atomic(
            pointer,
            LATEST_BITSTREAM_REPORT
        )

        return load_latest_bitstream_report()

    except (Exception, KeyboardInterrupt) as error:

        if bitstream_path.exists():

            bitstream_path.unlink()

        if LATEST_BITSTREAM_REPORT.exists():

            LATEST_BITSTREAM_REPORT.unlink()

        report_path.unlink(missing_ok=True)

        (
            directory / "artifact_manifest.json"
        ).unlink(missing_ok=True)

        write_json_atomic(
            {
                "stage": "3.3",

                "bitstream_generation_status": "FAILED",

                "error_type": type(error).__name__,

                "reason": str(error),

                "deployment_ready": False
            },

            directory / "generation_failure.json"
        )

        raise

def load_latest_bitstream_report():

    with LATEST_BITSTREAM_REPORT.open(
        "r",
        encoding="utf-8"
    ) as file:

        pointer = json.load(file)

    deployment = load_latest_deployment_report()

    validate_generation_authorization(deployment)

    require_condition(
        pointer["bitstream_generation_status"]
        == "COMPLETED",
        "Bitstream generation is incomplete."
    )

    require_condition(
        pointer["deployment_ready"] is False,
        "Invalid deployment authorization."
    )

    for field in (
        "baseline_snapshot_id",
        "exploration_run_id"
    ):

        require_condition(
            pointer[field] == deployment[field],
            f"Stale bitstream pointer: {field}"
        )

    require_condition(
        pointer["source_deployment_generated_at"]
        == deployment["generated_at"],
        "Bitstream deployment assessment is outdated."
    )

    artifact_root = (
        STAGE3_DIR
        / "artifacts"
        / deployment["baseline_snapshot_id"]
    ).resolve()

    report_reference = validate_artifact_record(
        pointer["report_reference"],
        artifact_root
    )

    manifest_reference = validate_artifact_record(
        pointer["manifest_reference"],
        artifact_root
    )

    report_path = Path(report_reference["path"])

    manifest_path = Path(manifest_reference["path"])

    directory = report_path.parent

    require_condition(
        directory.parent == artifact_root
        and re.fullmatch(
            r"BITSTREAM_\d{8}_\d{6}_\d{6}",
            directory.name
        ),
        "Invalid bitstream artifact directory."
    )

    require_condition(
        report_path.name == "bitstream_report.json"
        and manifest_path.name == "artifact_manifest.json"
        and manifest_path.parent == directory,
        "Bitstream report and manifest mismatch."
    )

    require_condition(
        not (directory / "generation_failure.json").exists(),
        "Bitstream generation failure recorded."
    )

    with report_path.open(
        "r",
        encoding="utf-8"
    ) as file:

        report = json.load(file)

    manifest = validate_artifact_manifest(
        manifest_path
    )

    require_condition(
        report["stage"] == "3.3"
        and report["schema_version"] == "1.0"
        and report["report_type"] == "BITSTREAM_GENERATION",
        "Invalid bitstream report schema."
    )

    require_condition(
        manifest["schema_version"] == "1.0",
        "Invalid artifact manifest schema."
    )

    for field in (
        "baseline_snapshot_id",
        "exploration_run_id",
        "target",
        "selected_candidate_id"
    ):

        require_condition(
            report[field] == deployment[field],
            f"Bitstream report mismatch: {field}"
        )

    require_condition(
        report["source_deployment_generated_at"]
        == deployment["generated_at"],
        "Bitstream report is outdated."
    )

    expected_metadata = {
        "stage": "3.3",
        "target": deployment["target"],
        "baseline_snapshot_id": (
            deployment["baseline_snapshot_id"]
        ),
        "exploration_run_id": (
            deployment["exploration_run_id"]
        ),
        "scope": "EXPERIMENTAL_ONLY"
    }

    require_condition(
        manifest["metadata"] == expected_metadata,
        "Artifact manifest metadata mismatch."
    )

    expected_artifacts = {
        "routed_configuration",
        "bitstream",
        "generation_log",
        "generation_report"
    }

    require_condition(
        set(manifest["artifacts"])
        == expected_artifacts,
        "Artifact manifest contents are incomplete."
    )

    require_condition(
        manifest["artifact_count"] == 4,
        "Incorrect artifact count."
    )

    expected_records = {
        "routed_configuration": (
            report["preserved_configuration"]
        ),
        "bitstream": report["bitstream"],
        "generation_log": report["generation_log"],
        "generation_report": report_reference
    }

    for name, reference in expected_records.items():

        require_condition(
            manifest["artifacts"][name] == reference,
            f"Manifest reference mismatch: {name}"
        )

        validate_artifact_record(
            reference,
            directory
        )

    source = retrieve_source_configuration(
        deployment
    )

    require_condition(
        source == report["source_configuration"],
        "Original routed configuration has changed."
    )

    preserved = report["preserved_configuration"]

    require_condition(
        preserved["sha256"] == source["sha256"]
        and preserved["size_bytes"] == source["size_bytes"],
        "Preserved configuration integrity mismatch."
    )

    family = deployment["target"]["family"]

    require_condition(
        family in BITSTREAM_TOOLS,
        "Unsupported FPGA family."
    )

    profile = BITSTREAM_TOOLS[family]

    require_condition(
        report["tool"] == profile["executable"],
        "Incorrect bitstream generation tool."
    )

    expected_filenames = {
        "routed_configuration": (
            "routed_configuration"
            + profile["input_extension"]
        ),
        "bitstream": (
            "final_bitstream"
            + profile["output_extension"]
        ),
        "generation_log": "bitstream_generation.log",
        "generation_report": "bitstream_report.json"
    }

    for name, filename in expected_filenames.items():

        reference = manifest["artifacts"][name]

        require_condition(
            Path(reference["path"])
            == directory / filename
            and reference["filename"] == filename,
            f"Incorrect artifact filename: {name}"
        )

    require_condition(
        report["bitstream"]["size_bytes"] > 0,
        "Generated bitstream is empty."
    )

    require_condition(
        report["bitstream_generation_status"]
        == "COMPLETED"
        and report["bitstream_integrity_status"]
        == "PASSED"
        and report["bitstream_generation_scope"]
        == "EXPERIMENTAL_ONLY",
        "Invalid bitstream generation status."
    )

    for field in (
        "physical_hardware_validated",
        "deployment_ready",
        "automatic_deployment_allowed"
    ):

        require_condition(
            report[field] is False,
            f"Invalid deployment restriction: {field}"
        )

    return report
def print_bitstream_summary(report):

    print("\n" + "=" * 65)

    print("STAGE 3.3 - BITSTREAM GENERATION")

    print("=" * 65)

    print("FPGA target:", report["target"])

    print("Generation tool:", report["tool"])

    print("Bitstream:", report["bitstream"]["path"])

    print(
        "Bitstream size:",
        report["bitstream"]["size_bytes"],
        "bytes"
    )

    print(
        "SHA-256:",
        report["bitstream"]["sha256"]
    )

    print(
        "Generation status:",
        report["bitstream_generation_status"]
    )

    print(
        "Integrity status:",
        report["bitstream_integrity_status"]
    )

    print(
        "Generation scope:",
        report["bitstream_generation_scope"]
    )

    print(
        "Deployment ready:",
        report["deployment_ready"]
    )

    print("=" * 65)


if __name__ == "__main__":

    try:

        report = generate_bitstream()

        print_bitstream_summary(report)

    except KeyboardInterrupt:

        print("\nBitstream generation interrupted.")

        raise SystemExit(130)

    except Exception as error:

        print("\nBitstream generation blocked or failed.")

        print(f"Error type: {type(error).__name__}")

        print(f"Reason: {error}")

        raise SystemExit(1)
