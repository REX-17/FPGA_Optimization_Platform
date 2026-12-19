
import json

from pathlib import Path
from datetime import datetime, timezone

from implementation.stage2_report import (
    load_latest_stage2_report
)

from finalization.handover_manager import (
    load_latest_handover_report
)

from finalization.deployment_assessor import (
    load_latest_deployment_report
)

from implementation.bitstream_generator import (
    load_latest_bitstream_report
)

from finalization.artifact_manager import (
    create_artifact_record,
    validate_artifact_record,
    write_json_atomic
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

STAGE3_DIR = OUTPUT_DIR / "stage3"

FINAL_REPORT_DIR = STAGE3_DIR / "final_reports"

LATEST_FINAL_REPORT = (
    STAGE3_DIR / "latest_final_report.json"
)

STAGE1_REPORT = OUTPUT_DIR / "analysis_report.json"


def require_condition(condition, message):

    if not condition:
        raise ValueError(message)


def read_json(path):

    with Path(path).open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def normalize_design(design):

    return {
        "top_module": design.get("top_module"),

        "rtl_files": sorted(
            str(Path(path).resolve())
            for path in design.get("rtl_files", [])
        )
    }


def load_stage1_report():

    report = read_json(STAGE1_REPORT)

    require_condition(
        report["pipeline_status"] == "COMPLETED",
        "Stage 1 analysis is incomplete."
    )

    required_fields = {
        "generated_at",
        "design",
        "structural_analysis",
        "functional_simulation",
        "generic_synthesis"
    }

    require_condition(
        required_fields.issubset(report),
        "Stage 1 report is incomplete."
    )

    design = normalize_design(report["design"])

    require_condition(
        bool(design["top_module"])
        and bool(design["rtl_files"]),
        "Stage 1 design identity is incomplete."
    )

    return report


def retrieve_optional_report(loader):

    try:

        report = loader()

        return {
            "status": "AVAILABLE",
            "report": report,
            "reason": None
        }

    except FileNotFoundError as error:

        return {
            "status": "NOT_AVAILABLE",
            "report": None,
            "reason": str(error)
        }

    except Exception as error:

        return {
            "status": "INVALID",
            "report": None,
            "reason": (
                f"{type(error).__name__}: {error}"
            )
        }


def unavailable_section(reason):

    return {
        "status": "NOT_AVAILABLE",
        "report": None,
        "reason": reason
    }


def validate_design_identity(stage1, stage2):

    design1 = normalize_design(stage1["design"])

    design2 = normalize_design(stage2["design"])

    require_condition(
        design1["top_module"] == design2["top_module"],
        "Stage 1 and Stage 2 top modules differ."
    )

    require_condition(
        design1["rtl_files"] == design2["rtl_files"],
        "Stage 1 and Stage 2 RTL file lists differ."
    )

    return {
        "status": "DESIGN_MATCHED",
        "top_module_matched": True,
        "rtl_file_paths_matched": True,
        "cryptographic_run_identity_established": False
    }


def validate_run_identity(report, reference):

    for field in (
        "baseline_snapshot_id",
        "exploration_run_id"
    ):

        require_condition(
            report[field] == reference[field],
            f"Report run identity mismatch: {field}"
        )

    require_condition(
        report["target"] == reference["target"],
        "Report FPGA target mismatch."
    )

    return True


def validate_safety_restrictions(report):

    for field in (
        "deployment_ready",
        "automatic_deployment_allowed",
        "physical_hardware_validated"
    ):

        if field in report:

            require_condition(
                report[field] is False,
                f"Unsupported safety assertion: {field}"
            )


def collect_source_reports():

    stage1 = load_stage1_report()

    stage2 = retrieve_optional_report(
        load_latest_stage2_report
    )

    handover = unavailable_section(
        "Stage 2 report unavailable."
    )

    deployment = unavailable_section(
        "Stage 3 handover unavailable."
    )

    bitstream = unavailable_section(
        "Deployment assessment unavailable."
    )

    design_identity = {
        "status": "NOT_APPLICABLE",
        "cryptographic_run_identity_established": False
    }

    if stage2["status"] == "AVAILABLE":

        stage2_report = stage2["report"]

        design_identity = validate_design_identity(
            stage1,
            stage2_report
        )

        validate_safety_restrictions(stage2_report)

        handover = retrieve_optional_report(
            load_latest_handover_report
        )

        if handover["status"] == "AVAILABLE":

            handover_report = handover["report"]

            validate_run_identity(
                handover_report,
                stage2_report
            )

            require_condition(
                handover_report[
                    "source_stage2_generated_at"
                ] == stage2_report["generated_at"],
                "Stage 3 handover is outdated."
            )

            validate_safety_restrictions(
                handover_report
            )

            deployment = retrieve_optional_report(
                load_latest_deployment_report
            )

            if deployment["status"] == "AVAILABLE":

                deployment_report = deployment["report"]

                validate_run_identity(
                    deployment_report,
                    handover_report
                )

                require_condition(
                    deployment_report[
                        "source_handover_generated_at"
                    ] == handover_report["generated_at"],
                    "Deployment assessment is outdated."
                )

                validate_safety_restrictions(
                    deployment_report
                )

                if (
                    deployment_report[
                        "bitstream_generation_authorized"
                    ] is True
                ):

                    bitstream = retrieve_optional_report(
                        load_latest_bitstream_report
                    )

                    if bitstream["status"] == "AVAILABLE":

                        bitstream_report = bitstream["report"]

                        validate_run_identity(
                            bitstream_report,
                            deployment_report
                        )

                        require_condition(
                            bitstream_report[
                                "source_deployment_generated_at"
                            ] == deployment_report["generated_at"],
                            "Bitstream report is outdated."
                        )

                        validate_safety_restrictions(
                            bitstream_report
                        )

                else:

                    bitstream = {
                        "status": "NOT_AUTHORIZED",
                        "report": None,
                        "reason": (
                            "Deployment assessment does not "
                            "authorize bitstream generation."
                        )
                    }

    return {
        "stage1": {
            "status": "AVAILABLE",
            "report": stage1,
            "reason": None
        },

        "stage2": stage2,

        "handover": handover,

        "deployment": deployment,

        "bitstream": bitstream,

        "design_identity": design_identity
    }


def determine_report_scope(sources):

    if sources["bitstream"]["status"] == "AVAILABLE":

        return "BITSTREAM_GENERATED"

    if sources["stage2"]["status"] == "AVAILABLE":

        return "FPGA_IMPLEMENTATION_REPORT"

    return "RTL_ANALYSIS_ONLY"


def generate_final_report():

    sources = collect_source_reports()

    stage1 = sources["stage1"]["report"]

    stage2 = sources["stage2"]["report"] or {}

    handover = sources["handover"]["report"] or {}

    deployment = sources["deployment"]["report"] or {}

    bitstream = sources["bitstream"]["report"] or {}

    warnings = []

    for name in (
        "stage2",
        "handover",
        "deployment",
        "bitstream"
    ):

        section = sources[name]

        if section["status"] != "AVAILABLE":

            warnings.append(
                {
                    "section": name,
                    "status": section["status"],
                    "reason": section["reason"]
                }
            )

    warnings.append(
        {
            "section": "stage1_identity",
            "status": "LIMITATION",
            "reason": (
                "Stage 1 does not contain a cryptographic "
                "baseline or exploration run identifier."
            )
        }
    )

    invalid_sources = [
        name
        for name in (
            "stage2",
            "handover",
            "deployment",
            "bitstream"
        )
        if sources[name]["status"] == "INVALID"
    ]

    report = {

        "project": (
            "FPGA Design Analysis and Optimization Platform"
        ),

        "stage": "3.4",

        "report_type": "CONSOLIDATED_FINAL_REPORT",

        "schema_version": "1.0",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "report_scope": determine_report_scope(
            sources
        ),

        "design": stage1["design"],

        "design_identity": sources["design_identity"],

        "baseline_snapshot_id": stage2.get(
            "baseline_snapshot_id"
        ),

        "exploration_run_id": stage2.get(
            "exploration_run_id"
        ),

        "target": stage2.get("target"),

        "requirements": stage2.get("requirements"),

        "structural_analysis": stage1[
            "structural_analysis"
        ],

        "functional_simulation": stage1[
            "functional_simulation"
        ],

        "generic_synthesis": stage1[
            "generic_synthesis"
        ],

        "baseline_implementation": stage2.get(
            "baseline_summary"
        ),

        "design_space_exploration": stage2.get(
            "exploration_summary"
        ),

        "optimization_results": stage2.get(
            "optimization_summary"
        ),

        "final_verification": stage2.get(
            "final_verification_summary"
        ),

        "final_implementation_metrics": handover.get(
            "final_implementation_metrics"
        ),

        "selected_candidate_id": handover.get(
            "selected_candidate_id"
        ),

        "accepted_configuration": handover.get(
            "accepted_configuration"
        ),

        "deployment_assessment": (
            deployment if deployment else None
        ),

        "bitstream_information": (
            bitstream if bitstream else None
        ),

        "analysis_only": handover.get(
            "analysis_only"
        ),

        "source_reports": sources,

        "source_availability": {
            name: sources[name]["status"]
            for name in (
                "stage1",
                "stage2",
                "handover",
                "deployment",
                "bitstream"
            )
        },

        "warnings": warnings,

        "invalid_sources": invalid_sources,

        "report_consistency_status": (
            "FAILED"
            if invalid_sources
            else "PASSED"
        ),

        "report_generation_status": "COMPLETED",

        "physical_hardware_validated": False,

        "deployment_ready": False,

        "automatic_deployment_allowed": False
    }

    return report


def save_final_report(report):

    validate_safety_restrictions(report)

    require_condition(
        report["report_consistency_status"] == "PASSED",
        "Cannot publish an inconsistent final report."
    )

    require_condition(
        report["report_generation_status"] == "COMPLETED",
        "Final report generation is incomplete."
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    directory = (
        FINAL_REPORT_DIR
        / f"FINAL_REPORT_{timestamp}"
    )

    directory.mkdir(
        parents=True,
        exist_ok=False
    )

    report_path = directory / "final_report.json"

    write_json_atomic(
        report,
        report_path
    )

    pointer = {
        "schema_version": "1.0",

        "report_reference": create_artifact_record(
            report_path
        ),

        "generated_at": report["generated_at"],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "report_scope": report["report_scope"],

        "deployment_ready": False
    }

    write_json_atomic(
        pointer,
        LATEST_FINAL_REPORT
    )

    return report_path


def load_latest_final_report():

    pointer = read_json(LATEST_FINAL_REPORT)

    require_condition(
        pointer["schema_version"] == "1.0",
        "Unsupported final report pointer schema."
    )

    require_condition(
        pointer["deployment_ready"] is False,
        "Invalid final report deployment authorization."
    )

    reference = validate_artifact_record(
        pointer["report_reference"],
        FINAL_REPORT_DIR
    )

    path = Path(reference["path"])

    require_condition(
        path.name == "final_report.json",
        "Incorrect final report filename."
    )

    report = read_json(path)

    require_condition(
        report["schema_version"] == "1.0"
        and report["stage"] == "3.4"
        and report["report_type"]
        == "CONSOLIDATED_FINAL_REPORT",
        "Invalid final report schema."
    )

    validate_safety_restrictions(report)

    for field in (
        "generated_at",
        "baseline_snapshot_id",
        "exploration_run_id",
        "report_scope"
    ):

        require_condition(
            pointer[field] == report[field],
            f"Final report pointer mismatch: {field}"
        )

    current = generate_final_report()

    require_condition(
        current["report_consistency_status"] == "PASSED",
        "Current source reports are inconsistent."
    )

    stored_comparison = dict(report)

    current_comparison = dict(current)

    stored_comparison.pop("generated_at")

    current_comparison.pop("generated_at")

    require_condition(
        stored_comparison == current_comparison,
        "Final report is outdated or inconsistent."
    )

    return report


def print_final_report_summary(report):

    print("\n" + "=" * 65)

    print("STAGE 3.4 - CONSOLIDATED FINAL REPORT")

    print("=" * 65)

    print(
        "Top module:",
        report["design"]["top_module"]
    )

    print("FPGA target:", report["target"])

    print("Report scope:", report["report_scope"])

    print(
        "Baseline snapshot:",
        report["baseline_snapshot_id"]
    )

    print(
        "Exploration run:",
        report["exploration_run_id"]
    )

    print("\nSource report availability:")

    for name, status in (
        report["source_availability"].items()
    ):

        print(f"  {name}: {status}")

    print(
        "\nSelected candidate:",
        report["selected_candidate_id"]
    )

    print(
        "Report consistency:",
        report["report_consistency_status"]
    )

    print(
        "Generation status:",
        report["report_generation_status"]
    )

    print(
        "Physical hardware validated:",
        report["physical_hardware_validated"]
    )

    print(
        "Deployment ready:",
        report["deployment_ready"]
    )

    print("=" * 65)


def process_final_report():

    LATEST_FINAL_REPORT.unlink(
        missing_ok=True
    )

    try:

        report = generate_final_report()

        path = save_final_report(report)

        validated_report = load_latest_final_report()

        print_final_report_summary(
            validated_report
        )

        print("\nFinal report saved:", path)

        return validated_report

    except (Exception, KeyboardInterrupt):

        LATEST_FINAL_REPORT.unlink(
            missing_ok=True
        )

        raise


if __name__ == "__main__":

    try:

        process_final_report()

    except KeyboardInterrupt:

        print("\nFinal report generation interrupted.")

        raise SystemExit(130)

    except Exception as error:

        print("\nFinal report generation failed.")

        print("Error type:", type(error).__name__)

        print("Reason:", error)

        raise SystemExit(1)
