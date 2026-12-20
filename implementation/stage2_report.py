import re
from pathlib import Path
from datetime import datetime, timezone
from copy import deepcopy
from implementation.configuration_recovery import save_json
from implementation.baseline_manager import (
    extract_implementation_metrics
)

from implementation.configuration_recovery import (
    load_json,
    require_match,
    validate_file,
    create_file_record,
    get_run_directory
)

from optimization.exploration_report import (
    extract_baseline_summary
)

from verification.verification_report import (
    load_latest_verification_report
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

BASELINE_DIR = OUTPUT_DIR / "baseline"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


# ==================================================
# REPORT DEFINITIONS
# ==================================================


REPORT_DEFINITIONS = {

    "exploration": (
        "latest_exploration_report.json",
        "consolidated_exploration_report.json",
        "consolidated_report",
        "report_generation_status"
    ),

    "optimization": (
        "latest_optimization_report.json",
        "consolidated_optimization_report.json",
        "optimization_report",
        "optimization_report_status"
    ),

    "verification": (
        "latest_verification.json",
        "consolidated_verification_report.json",
        "verification_report",
        "verification_report_status"
    )
}


# ==================================================
# LOAD REPORT AND RECORD SOURCE
# ==================================================


def load_report_source(path, allowed_directory):

    path = validate_file(
        path,
        allowed_directory
    )

    report = load_json(path)

    if not isinstance(report, dict):

        raise ValueError(
            f"Invalid report structure: {path}"
        )

    return report, create_file_record(path)


# ==================================================
# LOAD BASELINE SNAPSHOT
# ==================================================


def load_baseline_snapshot():

    pointer = load_json(
        BASELINE_DIR / "latest_baseline.json"
    )

    snapshot_id = pointer["snapshot_id"]

    if not re.fullmatch(
        r"\d{8}_\d{6}_\d{6}",
        snapshot_id
    ):

        raise ValueError(
            "Invalid baseline snapshot ID."
        )

    snapshot_directory = (
        BASELINE_DIR / snapshot_id
    ).resolve()

    require_match(
        Path(pointer["snapshot_directory"]).resolve(),
        snapshot_directory,
        "Baseline snapshot directory"
    )

    if not snapshot_directory.is_dir():

        raise FileNotFoundError(
            "Baseline snapshot directory is missing."
        )

    definitions = {

        "baseline_configuration": (
            "configuration_report",
            "baseline_configuration.json"
        ),

        "baseline_implementation": (
            "implementation_report",
            "baseline_implementation_report.json"
        ),

        "baseline_metrics": (
            "metrics_report",
            "baseline_metrics.json"
        )
    }

    reports = {}

    references = {}

    for name, definition in definitions.items():

        pointer_key, filename = definition

        expected_path = (
            snapshot_directory / filename
        ).resolve()

        require_match(
            Path(pointer[pointer_key]).resolve(),
            expected_path,
            f"Baseline report path: {name}"
        )

        report, reference = load_report_source(
            expected_path,
            snapshot_directory
        )

        reports[name] = report

        references[name] = reference

    require_match(
        reports["baseline_metrics"]["snapshot_id"],
        snapshot_id,
        "Baseline snapshot identity"
    )

    return reports, references


# ==================================================
# LOAD EXPLORATION SESSION
# ==================================================


def load_stage2_session():

    session, reference = load_report_source(
        EXPLORATION_DIR
        / "exploration_session_status.json",
        EXPLORATION_DIR
    )

    if session["exploration_enabled"] not in (
        True,
        False
    ):

        raise ValueError(
            "Exploration confirmation is incomplete."
        )

    return session, reference


# ==================================================
# LOAD CONSOLIDATED REPORT
# ==================================================


def load_consolidated_report(name, session):

    definition = REPORT_DEFINITIONS[name]

    (
        pointer_filename,
        report_filename,
        session_path_key,
        status_key
    ) = definition

    pointer = load_json(
        EXPLORATION_DIR / pointer_filename
    )

    run_directory = get_run_directory(
        {
            "exploration_run_id": session["exploration_run_id"],
            "run_directory": str(
                Path(session["consolidated_report"]).resolve().parent
            )
        }
    )

    expected_path = (
        run_directory / report_filename
    ).resolve()

    require_match(
        Path(pointer["report_path"]).resolve(),
        expected_path,
        f"{name} pointer path"
    )

    require_match(
        Path(session[session_path_key]).resolve(),
        expected_path,
        f"{name} session report path"
    )

    report, reference = load_report_source(
        expected_path,
        run_directory
    )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        require_match(
            pointer[key],
            session[key],
            f"{name} pointer identity: {key}"
        )

        require_match(
            report[key],
            session[key],
            f"{name} report identity: {key}"
        )

    require_match(
        Path(report["run_directory"]).resolve(),
        run_directory.resolve(),
        f"{name} run directory"
    )

    require_match(
        pointer[status_key],
        report[status_key],
        f"{name} pointer status"
    )

    require_match(
        report[status_key],
        "COMPLETED",
        f"{name} report completion"
    )

    if name in ["optimization", "verification"]:

        require_match(
            report["report_consistency_status"],
            "PASSED",
            f"{name} report consistency"
        )

    if name == "verification":

        require_match(
            load_latest_verification_report(),
            report,
            "Verification pointer consistency"
        )

    return report, reference


# ==================================================
# COLLECT STAGE 2 REPORTS
# ==================================================


def collect_stage2_reports():

    reports = {}

    references = {}

    definitions = {

        "configuration": (
            OUTPUT_DIR / "fpga_configuration.json"
        ),

        "implementation": (
            OUTPUT_DIR
            / "implementation"
            / "fpga_implementation_report.json"
        ),

        "rtl_parameters": (
            OUTPUT_DIR / "rtl_parameter_report.json"
        ),

        "verification_scope": (
            OUTPUT_DIR / "fpga_verification_scope.json"
        )
    }

    for name, path in definitions.items():

        report, reference = load_report_source(
            path,
            OUTPUT_DIR
        )

        reports[name] = report

        references[name] = reference

    baseline_reports, baseline_references = (
        load_baseline_snapshot()
    )

    reports.update(baseline_reports)

    references.update(baseline_references)

    session, session_reference = (
        load_stage2_session()
    )

    reports["session"] = session

    references["session"] = session_reference

    for name in REPORT_DEFINITIONS:

        reports[name] = None

        references[name] = None

    if session["exploration_enabled"] is True:

        for name in REPORT_DEFINITIONS:

            report, reference = (
                load_consolidated_report(
                    name,
                    session
                )
            )

            reports[name] = report

            references[name] = reference

    else:

        # Intentionally skipped stages must not
        # contain stale consolidated report pointers.

        for name, definition in (
            REPORT_DEFINITIONS.items()
        ):

            pointer_filename = definition[0]

            pointer_path = (
                EXPLORATION_DIR / pointer_filename
            )

            if pointer_path.exists():

                raise ValueError(
                    f"Unexpected stale {name} pointer "
                    "in a skipped exploration session."
                )

    return reports, references


# ==================================================
# VALIDATE BASELINE CONSISTENCY
# ==================================================


def validate_baseline_consistency(reports):

    configuration = reports["configuration"]

    implementation = reports["implementation"]

    baseline_configuration = reports[
        "baseline_configuration"
    ]

    baseline_implementation = reports[
        "baseline_implementation"
    ]

    baseline = reports["baseline_metrics"]

    session = reports["session"]

    require_match(
        configuration,
        baseline_configuration,
        "Current and preserved configuration"
    )

    require_match(
        implementation,
        baseline_implementation,
        "Current and preserved implementation"
    )

    require_match(
        implementation["pipeline_status"],
        "SUCCESS",
        "Baseline implementation status"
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
            implementation[report_key],
            configuration[config_key],
            f"Implementation configuration: {report_key}"
        )

    reconstructed_metrics = (
        extract_implementation_metrics(
            baseline_implementation
        )
    )

    require_match(
        reconstructed_metrics,
        baseline["metrics"],
        "Reconstructed baseline metrics"
    )

    require_match(
        baseline["snapshot_id"],
        session["baseline_snapshot_id"],
        "Session baseline snapshot ID"
    )

    snapshot_directory = (
        BASELINE_DIR / baseline["snapshot_id"]
    ).resolve()

    for path in baseline[
        "preserved_artifacts"
    ].values():

        validate_file(
            path,
            snapshot_directory
        )

    for path in baseline[
        "preserved_rtl_files"
    ]:

        validate_file(
            path,
            snapshot_directory
        )

    require_match(
        len(baseline["preserved_rtl_files"]),
        len(configuration["design"]["rtl_files"]),
        "Preserved RTL file count"
    )

    constraint_file = baseline[
        "preserved_constraint_file"
    ]

    require_match(
        bool(constraint_file),
        bool(configuration["constraints"]["file"]),
        "Preserved constraint availability"
    )

    if constraint_file:

        validate_file(
            constraint_file,
            snapshot_directory
        )

    for name, filename in [

        (
            "rtl_parameters",
            "rtl_parameter_report.json"
        ),

        (
            "verification_scope",
            "fpga_verification_scope.json"
        )
    ]:

        preserved_report = load_json(
            snapshot_directory / filename
        )

        require_match(
            reports[name],
            preserved_report,
            f"Preserved {name} report"
        )


# ==================================================
# VALIDATE EXPLORATION AND OPTIMIZATION
# ==================================================


def validate_exploration_consistency(reports):

    configuration = reports["configuration"]

    baseline = reports["baseline_metrics"]

    session = reports["session"]

    exploration = reports["exploration"]

    optimization = reports["optimization"]

    verification = reports["verification"]

    if session["exploration_enabled"] is False:

        for key in [

            "exploration_status",

            "optimization_status",

            "verification_status"
        ]:

            require_match(
                session[key],
                "SKIPPED",
                f"Skipped session: {key}"
            )

        for key in [

            "exploration_run_id",

            "consolidated_report",

            "optimization_report",

            "verification_report"
        ]:

            require_match(
                session[key],
                None,
                f"Skipped session: {key}"
            )

        for name in REPORT_DEFINITIONS:

            require_match(
                reports[name],
                None,
                f"Skipped report: {name}"
            )

        return

    valid_exploration_statuses = [

        "COMPLETED",

        "COMPLETED_WITH_FAILURES",

        "NO_CANDIDATES",

        "ALL_CANDIDATES_FAILED",

        "NO_SUCCESSFUL_COMPARISONS"
    ]

    if session["exploration_status"] not in (
        valid_exploration_statuses
    ):

        raise ValueError(
            "Exploration session is incomplete."
        )

    for key in [
        "optimization_status",
        "verification_status"
    ]:

        require_match(
            session[key],
            "COMPLETED",
            f"Session status: {key}"
        )

    for name in REPORT_DEFINITIONS:

        report = reports[name]

        if report is None:

            raise ValueError(
                f"Required report is missing: {name}"
            )

        require_match(
            report["target"],
            configuration["target"],
            f"{name} FPGA target"
        )

        require_match(
            report["optimisation_objective"],
            configuration["requirements"][
                "optimisation_objective"
            ],
            f"{name} optimization objective"
        )

        require_match(
            report["baseline_snapshot_id"],
            baseline["snapshot_id"],
            f"{name} baseline identity"
        )

        require_match(
            report["exploration_run_id"],
            session["exploration_run_id"],
            f"{name} exploration identity"
        )

    require_match(
        exploration["baseline_summary"],
        extract_baseline_summary(baseline),
        "Exploration baseline summary"
    )

    require_match(
        optimization["exploration_statistics"],
        exploration["exploration_statistics"],
        "Optimization exploration statistics"
    )

    for report in [
        optimization,
        verification
    ]:

        require_match(
            report["analysis_only"],
            configuration["constraints"][
                "analysis_only"
            ],
            "Analysis-only configuration"
        )

    require_match(
        optimization["final_recommendation_status"],
        session["final_recommendation_status"],
        "Session recommendation status"
    )


# ==================================================
# VALIDATE FINAL VERIFICATION HANDOVER
# ==================================================


def validate_verification_consistency(reports):

    verification = reports["verification"]

    optimization = reports["optimization"]

    session = reports["session"]

    if verification is None:

        return

    optimization_summary = verification[
        "optimization_summary"
    ]

    for key in [

        "optimization_method",

        "optimization_report_status",

        "recommendation_engine_status",

        "final_recommendation_status",

        "primary_selection",

        "objective_weights",

        "verification_handover"
    ]:

        require_match(
            optimization_summary[key],
            optimization[key],
            f"Verification optimization handover: {key}"
        )

    selection = verification[
        "stage_summaries"
    ]["selection"]

    selected_id = verification[
        "selected_candidate_id"
    ]

    require_match(
        selection["selected_candidate_id"],
        selected_id,
        "Selected configuration identity"
    )

    if selection["selection_status"] == (
        "SELECTION_CONFIRMED"
    ):

        if selection.get("selection_method", "MANUAL_CLI") == "MANUAL_CLI":
            require_match(
                selection["user_confirmed"],
                True,
                "Configuration confirmation"
            )
        else:
            require_match(
                selection.get("selection_method"),
                "AUTOMATIC_PRIMARY_RECOMMENDATION",
                "Automatic selection method"
            )
            require_match(
                selection.get("automatic_selection_authorized"),
                True,
                "Automatic selection authorization"
            )
            require_match(
                selection["user_confirmed"],
                False,
                "Automatic selection provenance"
            )

        options = optimization[
            "verification_handover"
        ]["verification_options"]

        matches = [

            option

            for option in options

            if option["candidate_id"] == selected_id
        ]

        require_match(
            len(matches),
            1,
            "Selected verification option count"
        )

        require_match(
            selection["selected_configuration"],
            matches[0],
            "Selected verification configuration"
        )

    else:

        require_match(
            selected_id,
            None,
            "Unselected configuration identity"
        )

    require_match(
        verification["final_acceptance_status"],
        session["final_acceptance_status"],
        "Session final acceptance"
    )

    require_match(
        verification["deployment_ready"],
        session["deployment_ready"],
        "Session deployment readiness"
    )

    acceptance_status = verification[
        "final_acceptance_status"
    ]

    require_match(
        verification["acceptance_passed"],
        acceptance_status == "ACCEPTED",
        "Final acceptance flag"
    )

    require_match(
        verification["conditional_acceptance"],
        acceptance_status == "CONDITIONALLY_ACCEPTED",
        "Conditional acceptance flag"
    )

    # Stage 2 does not establish physical deployment.

    require_match(
        verification["deployment_ready"],
        False,
        "Stage 2 deployment readiness"
    )

    require_match(
        verification["full_timing_signoff"],
        False,
        "Stage 2 timing signoff limitation"
    )

    require_match(
        verification["physical_hardware_validation_performed"],
        False,
        "Stage 2 hardware validation limitation"
    )

    require_match(
        verification["bitstream_generation_status"],
        "NOT_PERFORMED",
        "Stage 2 bitstream generation limitation"
    )


# ==================================================
# VALIDATE COMPLETE REPORT COLLECTION
# ==================================================


def validate_stage2_report_consistency(reports):

    validate_baseline_consistency(
        reports
    )

    validate_exploration_consistency(
        reports
    )

    validate_verification_consistency(
        reports
    )

    return "PASSED"


# ==================================================
# PREPARE VALIDATED REPORT COLLECTION
# ==================================================


def prepare_stage2_report_collection():

    reports, references = (
        collect_stage2_reports()
    )

    consistency_status = (
        validate_stage2_report_consistency(
            reports
        )
    )

    available_reports = [

        name

        for name, report in reports.items()

        if report is not None
    ]

    unavailable_reports = [

        name

        for name, report in reports.items()

        if report is None
    ]

    return {

        "reports": reports,

        "source_report_references": references,

        "available_reports": available_reports,

        "unavailable_reports": unavailable_reports,

        "total_available_reports": len(
            available_reports
        ),

        "total_expected_report_types": len(
            reports
        ),

        "report_collection_status": "COMPLETED",

        "report_consistency_status": (
            consistency_status
        )
    }


# ==================================================
# PRINT COLLECTION SUMMARY
# ==================================================


def print_collection_summary(collection):

    reports = collection["reports"]

    session = reports["session"]

    configuration = reports["configuration"]

    print("\n" + "=" * 65)

    print("STAGE 2.11.1: REPORT COLLECTION AND VALIDATION")

    print("=" * 65)

    print(
        f"\nFPGA family: "
        f"{configuration['target']['family']}"
    )

    print(
        f"FPGA device: "
        f"{configuration['target']['device']}"
    )

    print(
        f"Baseline snapshot: "
        f"{session['baseline_snapshot_id']}"
    )

    print(
        f"Exploration run: "
        f"{session['exploration_run_id']}"
    )

    print("\n--- SOURCE REPORTS ---")

    for name, report in reports.items():

        status = (
            "AVAILABLE"
            if report is not None
            else "NOT_PERFORMED"
        )

        print(f"{name}: {status}")

    print("\n--- SESSION STATUS ---")

    for key in [

        "exploration_status",

        "optimization_status",

        "verification_status"
    ]:

        print(f"{key}: {session[key]}")

    verification = reports["verification"]

    if verification is not None:

        print(
            f"Selected configuration: "
            f"{verification['selected_candidate_id']}"
        )

        print(
            f"Final acceptance: "
            f"{verification['final_acceptance_status']}"
        )

    else:

        print("Final acceptance: NOT_PERFORMED")

    print("\n--- COLLECTION STATUS ---")

    print(
        f"Available reports: "
        f"{collection['total_available_reports']}/"
        f"{collection['total_expected_report_types']}"
    )

    print(
        f"Report collection: "
        f"{collection['report_collection_status']}"
    )

    print(
        f"Report consistency: "
        f"{collection['report_consistency_status']}"
    )

    print("=" * 65)

# ==================================================
# STAGE 2.11.2: BASELINE IMPLEMENTATION SUMMARY
# ==================================================


def generate_baseline_summary(collection):

    require_match(
        collection["report_collection_status"],
        "COMPLETED",
        "Report collection status"
    )

    require_match(
        collection["report_consistency_status"],
        "PASSED",
        "Report consistency status"
    )

    reports = collection["reports"]

    baseline = reports["baseline_metrics"]

    configuration = reports["baseline_configuration"]

    metrics = baseline["metrics"]

    snapshot_directory = (
        BASELINE_DIR / baseline["snapshot_id"]
    ).resolve()

    # Collect preserved implementation artifacts.

    artifact_references = {}

    for name, path in baseline[
        "preserved_artifacts"
    ].items():

        validated_path = validate_file(
            path,
            snapshot_directory
        )

        artifact_references[name] = (
            create_file_record(validated_path)
        )

    # Collect preserved RTL references.

    rtl_references = []

    for path in baseline["preserved_rtl_files"]:

        validated_path = validate_file(
            path,
            snapshot_directory
        )

        rtl_references.append(
            create_file_record(validated_path)
        )

    # Collect the preserved constraint reference.

    constraint_reference = None

    if baseline["preserved_constraint_file"]:

        validated_path = validate_file(
            baseline["preserved_constraint_file"],
            snapshot_directory
        )

        constraint_reference = (
            create_file_record(validated_path)
        )

    # Construct the standardized baseline summary.

    summary = {

        "baseline_snapshot_id": baseline[
            "snapshot_id"
        ],

        "snapshot_directory": str(
            snapshot_directory
        ),

        "target": deepcopy(
            configuration["target"]
        ),

        "design": deepcopy(
            configuration["design"]
        ),

        "requirements": deepcopy(
            configuration["requirements"]
        ),

        "rtl_parameters": deepcopy(
            configuration["rtl_parameters"]
        ),

        "advanced_configuration": deepcopy(
            configuration["advanced"]
        ),

        "constraints": deepcopy(
            configuration["constraints"]
        ),

        "performance": deepcopy(
            metrics["performance"]
        ),

        "logical_resources": deepcopy(
            metrics["logical_resources"]
        ),

        "physical_resources": deepcopy(
            metrics["physical_resources"]
        ),

        "resource_constraints": deepcopy(
            metrics["resource_constraints"]
        ),

        "implementation_status": deepcopy(
            metrics["status"]
        ),

        "requirements_satisfied": (
            metrics["status"]["requirement_status"]
            == "PASS"
        ),

        "preserved_artifacts": artifact_references,

        "preserved_rtl_files": rtl_references,

        "preserved_constraint_file": (
            constraint_reference
        ),

        "total_preserved_artifacts": len(
            artifact_references
        ),

        "total_preserved_rtl_files": len(
            rtl_references
        ),

        "source_report_references": {

            name: deepcopy(
                collection["source_report_references"][name]
            )

            for name in [

                "baseline_configuration",

                "baseline_implementation",

                "baseline_metrics"
            ]
        },

        "analysis_only": metrics["analysis_only"],

        "measurement_type": (
            "POST_ROUTE_TIMING_ESTIMATION"
        ),

        "full_timing_signoff": False,

        "physical_hardware_validation_performed": False,

        "deployment_ready": False,

        "limitations": [

            "Baseline performance is derived from "
            "FPGA implementation timing estimates.",

            "Resource utilization is specific to "
            "the selected FPGA target.",

            "Requirement satisfaction does not "
            "establish functional equivalence.",

            "Physical hardware validation has "
            "not been performed.",

            "Full timing signoff has not "
            "been established.",

            "Artifact hashes represent file "
            "contents at report collection time."
        ],

        "baseline_summary_status": "COMPLETED"
    }

    return summary


# ==================================================
# PRINT BASELINE IMPLEMENTATION SUMMARY
# ==================================================


def print_baseline_summary(summary):

    print("\n" + "=" * 65)

    print("STAGE 2.11.2: BASELINE IMPLEMENTATION SUMMARY")

    print("=" * 65)

    print(
        f"\nBaseline snapshot: "
        f"{summary['baseline_snapshot_id']}"
    )

    print(
        f"FPGA family: "
        f"{summary['target']['family']}"
    )

    print(
        f"FPGA device: "
        f"{summary['target']['device']}"
    )

    print(
        f"Optimization objective: "
        f"{summary['requirements']['optimisation_objective']}"
    )

    print("\n--- PERFORMANCE ---")

    performance = summary["performance"]

    for key in [

        "target_frequency_mhz",

        "achieved_fmax_mhz",

        "target_period_ns",

        "minimum_clock_period_ns",

        "timing_margin_ns",

        "frequency_margin_mhz"
    ]:

        value = performance[key]

        label = key.replace("_", " ").title()

        if value is None:

            print(f"{label}: N/A")

        else:

            print(f"{label}: {value:.4f}")

    print("\n--- LOGICAL RESOURCES ---")

    logical = summary["logical_resources"]

    print(
        f"Total mapped cells: "
        f"{logical['total_mapped_cells']}"
    )

    for name, count in logical[
        "primitive_counts"
    ].items():

        print(f"{name}: {count}")

    print("\n--- PHYSICAL RESOURCES ---")

    physical = summary["physical_resources"]

    print(
        f"Total routed cells: "
        f"{physical['total_routed_cells']}"
    )

    for name, resource in physical[
        "native_utilization"
    ].items():

        used = resource["used"]

        available = resource["available"]

        utilization = resource[
            "utilization_percent"
        ]

        if utilization is None:

            formatted = "N/A"

        else:

            formatted = f"{utilization:.4f}%"

        print(
            f"{name}: {used}/{available} "
            f"({formatted})"
        )

    print("\n--- IMPLEMENTATION STATUS ---")

    for key, value in summary[
        "implementation_status"
    ].items():

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print("\n--- PRESERVED ARTIFACTS ---")

    print(
        f"Implementation artifacts: "
        f"{summary['total_preserved_artifacts']}"
    )

    print(
        f"Preserved RTL files: "
        f"{summary['total_preserved_rtl_files']}"
    )

    print(
        f"Constraint file available: "
        f"{summary['preserved_constraint_file'] is not None}"
    )

    print("\n--- BASELINE SUMMARY STATUS ---")

    print(
        f"Requirements satisfied: "
        f"{summary['requirements_satisfied']}"
    )

    print(
        f"Analysis only: "
        f"{summary['analysis_only']}"
    )

    print(
        f"Full timing signoff: "
        f"{summary['full_timing_signoff']}"
    )

    print(
        f"Deployment ready: "
        f"{summary['deployment_ready']}"
    )

    print(
        f"Baseline summary: "
        f"{summary['baseline_summary_status']}"
    )

    print("=" * 65)

# ==================================================
# STAGE 2.11.3: DESIGN SPACE EXPLORATION SUMMARY
# ==================================================


def generate_exploration_summary(collection):

    require_match(
        collection["report_collection_status"],
        "COMPLETED",
        "Report collection status"
    )

    require_match(
        collection["report_consistency_status"],
        "PASSED",
        "Report consistency status"
    )

    reports = collection["reports"]

    session = reports["session"]

    exploration = reports["exploration"]

    summary = {

        "baseline_snapshot_id": session[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": session[
            "exploration_run_id"
        ],

        "exploration_enabled": session[
            "exploration_enabled"
        ],

        "exploration_status": session[
            "exploration_status"
        ],

        "target": deepcopy(
            reports["baseline_configuration"]["target"]
        ),

        "optimisation_objective": deepcopy(
            reports["baseline_configuration"]
            ["requirements"]["optimisation_objective"]
        ),

        "exploration_statistics": None,

        "requirement_summary": None,

        "candidate_summaries": [],

        "total_reported_candidates": 0,

        "source_report_references": {

            "session": deepcopy(
                collection["source_report_references"]
                ["session"]
            ),

            "exploration": deepcopy(
                collection["source_report_references"]
                ["exploration"]
            )
        },

        "analysis_only": reports[
            "baseline_metrics"
        ]["metrics"]["analysis_only"],

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "deployment_ready": False,

        "limitations": [],

        "exploration_summary_status": "NOT_STARTED"
    }

    # Handle intentionally skipped exploration.

    if session["exploration_enabled"] is False:

        require_match(
            exploration,
            None,
            "Skipped exploration report"
        )

        summary["limitations"] = [

            "Design space exploration was "
            "intentionally skipped.",

            "No alternative configurations "
            "were evaluated.",

            "No candidate improvement or "
            "functional equivalence is established."
        ]

        summary[
            "exploration_summary_status"
        ] = "SKIPPED"

        return summary

    # An enabled exploration requires a source report.

    if exploration is None:

        raise ValueError(
            "Exploration is enabled but the "
            "consolidated exploration report is missing."
        )

    require_match(
        exploration["exploration_run_id"],
        session["exploration_run_id"],
        "Exploration summary run identity"
    )

    require_match(
        exploration["baseline_snapshot_id"],
        session["baseline_snapshot_id"],
        "Exploration summary baseline identity"
    )

    statistics = deepcopy(
        exploration["exploration_statistics"]
    )

    requirements = deepcopy(
        exploration["requirement_summary"]
    )

    candidates = deepcopy(
        exploration["candidate_summaries"]
    )

    # Validate candidate identities.

    candidate_ids = [

        candidate["candidate_id"]

        for candidate in candidates
    ]

    if len(candidate_ids) != len(set(candidate_ids)):

        raise ValueError(
            "Duplicate candidate identities detected "
            "in the exploration summary."
        )

    # Preserve the existing exploration results.

    summary["exploration_statistics"] = statistics

    summary["requirement_summary"] = requirements

    summary["candidate_summaries"] = candidates

    summary["total_reported_candidates"] = len(
        candidates
    )

    summary["target"] = deepcopy(
        exploration["target"]
    )

    summary["optimisation_objective"] = (
        exploration["optimisation_objective"]
    )

    # Preserve existing limitations.

    limitations = deepcopy(
        exploration.get("limitations", [])
    )

    additional_limitations = [

        "Exploration is limited to generated "
        "and selected candidate configurations.",

        "Exploration coverage refers to the "
        "generated candidate space, not every "
        "possible hardware configuration.",

        "Candidate performance is based on "
        "post-route timing estimates.",

        "Resource reduction alone does not "
        "establish overall design superiority.",

        "Requirement satisfaction does not "
        "establish functional equivalence.",

        "Exploration results are not final "
        "configuration recommendations.",

        "Physical hardware validation has "
        "not been performed."
    ]

    for limitation in additional_limitations:

        if limitation not in limitations:

            limitations.append(limitation)

    summary["limitations"] = limitations

    summary[
        "exploration_summary_status"
    ] = "COMPLETED"

    return summary


# ==================================================
# PRINT DESIGN SPACE EXPLORATION SUMMARY
# ==================================================


def print_exploration_summary(summary):

    print("\n" + "=" * 65)

    print("STAGE 2.11.3: DESIGN SPACE EXPLORATION SUMMARY")

    print("=" * 65)

    print(
        f"\nBaseline snapshot: "
        f"{summary['baseline_snapshot_id']}"
    )

    print(
        f"Exploration run: "
        f"{summary['exploration_run_id']}"
    )

    print(
        f"Exploration enabled: "
        f"{summary['exploration_enabled']}"
    )

    print(
        f"Exploration status: "
        f"{summary['exploration_status']}"
    )

    if summary["exploration_summary_status"] == "SKIPPED":

        print("\nDesign space exploration was skipped.")

        print("Exploration summary: SKIPPED")

        print("=" * 65)

        return

    statistics = summary["exploration_statistics"]

    requirements = summary["requirement_summary"]

    print("\n--- EXPLORATION STATISTICS ---")

    for key, value in statistics.items():

        label = key.replace("_", " ").title()

        if isinstance(value, float):

            print(f"{label}: {value:.4f}")

        else:

            print(f"{label}: {value}")

    print("\n--- REQUIREMENT SUMMARY ---")

    for key, value in requirements.items():

        if isinstance(value, list):

            continue

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print("\n--- CANDIDATE SUMMARIES ---")

    for candidate in summary["candidate_summaries"]:

        print("\n" + "-" * 50)

        print(
            f"Candidate: "
            f"{candidate['candidate_id']}"
        )

        print(
            f"Execution status: "
            f"{candidate.get('execution_status', 'N/A')}"
        )

        print(
            f"Comparison status: "
            f"{candidate.get('comparison_status', 'N/A')}"
        )

        print(
            f"Effective parameters: "
            f"{candidate.get('effective_parameters', {})}"
        )

        print(
            f"RTL parameters changed: "
            f"{candidate.get('rtl_parameters_changed', 'N/A')}"
        )

        print("Configuration changes:")

        changes = candidate.get(
            "configuration_changes", []
        )

        if not changes:

            print("  None")

        for change in changes:

            print(
                f"  {change['parameter']}: "
                f"{change['baseline_value']} -> "
                f"{change['candidate_value']}"
            )

        fmax = candidate.get(
            "achieved_fmax_mhz"
        )

        if fmax is None:

            print("Achieved Fmax: N/A")

        else:

            print(f"Achieved Fmax: {fmax:.4f} MHz")

        logical = candidate.get(
            "logical_resources"
        )

        physical = candidate.get(
            "physical_resources"
        )

        if logical is not None:

            print(
                f"Total mapped cells: "
                f"{logical['total_mapped_cells']}"
            )

        if physical is not None:

            print(
                f"Total routed cells: "
                f"{physical['total_routed_cells']}"
            )

        print(
            f"Timing status: "
            f"{candidate.get('timing_status', 'N/A')}"
        )

        print(
            f"Resource status: "
            f"{candidate.get('resource_status', 'N/A')}"
        )

        print(
            f"Requirement status: "
            f"{candidate.get('requirement_status', 'N/A')}"
        )

        print(
            f"Functional verification: "
            f"{candidate.get('functional_verification_status', 'N/A')}"
        )

        if candidate.get("error"):

            print(
                f"Candidate error: "
                f"{candidate['error']}"
            )

    print("\n--- EXPLORATION SUMMARY STATUS ---")

    print(
        f"Total reported candidates: "
        f"{summary['total_reported_candidates']}"
    )

    print(
        f"Functional equivalence established: "
        f"{summary['functional_equivalence_established']}"
    )

    print(
        f"Deployment ready: "
        f"{summary['deployment_ready']}"
    )

    print(
        f"Exploration summary: "
        f"{summary['exploration_summary_status']}"
    )

    print("=" * 65)

# ==================================================
# STAGE 2.11.4: OPTIMIZATION AND RECOMMENDATION SUMMARY
# ==================================================


def generate_optimization_summary(collection):

    require_match(
        collection["report_collection_status"],
        "COMPLETED",
        "Report collection status"
    )

    require_match(
        collection["report_consistency_status"],
        "PASSED",
        "Report consistency status"
    )

    reports = collection["reports"]

    session = reports["session"]

    optimization = reports["optimization"]

    summary = {

        "baseline_snapshot_id": session[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": session[
            "exploration_run_id"
        ],

        "exploration_enabled": session[
            "exploration_enabled"
        ],

        "optimization_status": session[
            "optimization_status"
        ],

        "target": deepcopy(
            reports["baseline_configuration"]["target"]
        ),

        "optimisation_objective": deepcopy(
            reports["baseline_configuration"]
            ["requirements"]["optimisation_objective"]
        ),

        "optimization_method": None,

        "objective_weights": None,

        "exploration_statistics": None,

        "baseline_summary": None,

        "stage_statuses": {},

        "stage_summaries": {},

        "metric_definitions": {},

        "ranking_criteria": [],

        "comparison_groups": [],

        "excluded_configurations": [],

        "total_comparison_groups": 0,

        "total_reported_configurations": 0,

        "primary_selection": None,

        "verification_handover": None,

        "verification_option_count": 0,

        "recommendation_engine_status": "NOT_PERFORMED",

        "final_recommendation_status": "NOT_PERFORMED",

        "source_optimization_report_status": "NOT_PERFORMED",

        "source_report_consistency_status": "NOT_PERFORMED",

        "source_report_references": {

            "session": deepcopy(
                collection["source_report_references"]
                ["session"]
            ),

            "exploration": deepcopy(
                collection["source_report_references"]
                ["exploration"]
            ),

            "optimization": deepcopy(
                collection["source_report_references"]
                ["optimization"]
            )
        },

        "analysis_only": reports[
            "baseline_metrics"
        ]["metrics"]["analysis_only"],

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "deployment_ready": False,

        "limitations": [],

        "optimization_summary_status": "NOT_STARTED"
    }

    # Handle intentionally skipped optimization.

    if session["exploration_enabled"] is False:

        require_match(
            optimization,
            None,
            "Skipped optimization report"
        )

        summary["limitations"] = [

            "Optimization was not performed because "
            "design space exploration was skipped.",

            "No alternative configurations were ranked.",

            "No optimization recommendation was generated.",

            "No final verification handover was generated."
        ]

        summary[
            "optimization_summary_status"
        ] = "SKIPPED"

        return summary

    # Enabled exploration requires an optimization report.

    if optimization is None:

        raise ValueError(
            "Exploration is enabled but the "
            "consolidated optimization report is missing."
        )

    # Validate report identities and completion status.

    require_match(
        optimization["exploration_run_id"],
        session["exploration_run_id"],
        "Optimization summary run identity"
    )

    require_match(
        optimization["baseline_snapshot_id"],
        session["baseline_snapshot_id"],
        "Optimization summary baseline identity"
    )

    require_match(
        optimization["optimization_report_status"],
        "COMPLETED",
        "Source optimization report status"
    )

    require_match(
        optimization["report_consistency_status"],
        "PASSED",
        "Source optimization report consistency"
    )

    # Preserve optimization results.

    preserved_fields = [

        "target",

        "optimisation_objective",

        "optimization_method",

        "objective_weights",

        "exploration_statistics",

        "baseline_summary",

        "stage_statuses",

        "stage_summaries",

        "metric_definitions",

        "ranking_criteria",

        "comparison_groups",

        "excluded_configurations",

        "total_reported_configurations",

        "primary_selection",

        "verification_handover",

        "recommendation_engine_status",

        "final_recommendation_status",

        "analysis_only",

        "functional_equivalence_established",

        "full_timing_signoff",

        "deployment_ready"
    ]

    for field in preserved_fields:

        summary[field] = deepcopy(
            optimization[field]
        )

    # Validate comparison group identities.

    groups = summary["comparison_groups"]

    group_ids = [

        group["group_id"]

        for group in groups
    ]

    if len(group_ids) != len(set(group_ids)):

        raise ValueError(
            "Duplicate comparison group identities "
            "detected in the optimization summary."
        )

    summary["total_comparison_groups"] = len(
        groups
    )

    # Validate verification handover.

    handover = summary["verification_handover"]

    if handover is not None:

        require_match(
            handover["exploration_run_id"],
            session["exploration_run_id"],
            "Verification handover run identity"
        )

        require_match(
            handover["baseline_snapshot_id"],
            session["baseline_snapshot_id"],
            "Verification handover baseline identity"
        )

        options = handover["verification_options"]

        require_match(
            handover["verification_option_count"],
            len(options),
            "Verification handover option count"
        )

        summary["verification_option_count"] = len(
            options
        )

    # Preserve source report status.

    summary["source_optimization_report_status"] = (
        optimization["optimization_report_status"]
    )

    summary["source_report_consistency_status"] = (
        optimization["report_consistency_status"]
    )

    # Preserve existing limitations.

    limitations = deepcopy(
        optimization.get("limitations", [])
    )

    additional_limitations = [

        "The optimization summary consolidates "
        "previously generated analytical results.",

        "Optimization scores and rankings are "
        "not independently recalculated.",

        "Recommendations remain relative to "
        "the explored configuration space.",

        "A recommended configuration is not "
        "necessarily an accepted configuration.",

        "Final acceptance must be obtained from "
        "the subsequent verification stage.",

        "Optimization results alone do not "
        "establish deployment readiness."
    ]

    for limitation in additional_limitations:

        if limitation not in limitations:

            limitations.append(limitation)

    summary["limitations"] = limitations

    summary[
        "optimization_summary_status"
    ] = "COMPLETED"

    return summary


# ==================================================
# PRINT OPTIMIZATION AND RECOMMENDATION SUMMARY
# ==================================================


def print_optimization_summary(summary):

    print("\n" + "=" * 65)

    print("STAGE 2.11.4: OPTIMIZATION AND RECOMMENDATION SUMMARY")

    print("=" * 65)

    print(
        f"\nBaseline snapshot: "
        f"{summary['baseline_snapshot_id']}"
    )

    print(
        f"Exploration run: "
        f"{summary['exploration_run_id']}"
    )

    print(
        f"Optimization status: "
        f"{summary['optimization_status']}"
    )

    if summary["optimization_summary_status"] == "SKIPPED":

        print("\nOptimization was intentionally skipped.")

        print("Optimization summary: SKIPPED")

        print("=" * 65)

        return

    print("\n--- OPTIMIZATION CONFIGURATION ---")

    print(
        f"Optimization method: "
        f"{summary['optimization_method']}"
    )

    print(
        f"Optimization objective: "
        f"{summary['optimisation_objective']}"
    )

    for category, weight in summary[
        "objective_weights"
    ].items():

        print(
            f"{category.title()} weight: "
            f"{weight:.4f}"
        )

    print("\n--- ANALYTICAL STAGE STATUSES ---")

    for name, status in summary[
        "stage_statuses"
    ].items():

        print(f"{name.title()}: {status}")

    print("\n--- BASELINE ELIGIBILITY ---")

    baseline = summary["baseline_summary"]

    print(
        f"Eligibility classification: "
        f"{baseline['eligibility_classification']}"
    )

    print(
        f"Baseline ranked: "
        f"{baseline['baseline_ranked']}"
    )

    print(
        f"Baseline rank: "
        f"{baseline['baseline_rank']}"
    )

    print(
        f"Baseline requirement status: "
        f"{baseline['requirement_status']}"
    )

    print("\n--- COMPARISON GROUPS ---")

    print(
        f"Total comparison groups: "
        f"{summary['total_comparison_groups']}"
    )

    for group in summary["comparison_groups"]:

        print("\n" + "-" * 50)

        print(
            f"Group: "
            f"{group['group_id']}"
        )

        print(
            f"Effective parameters: "
            f"{group['effective_parameters']}"
        )

        print(
            f"Evaluation scope: "
            f"{group['evaluation_scope']}"
        )

        print(
            f"Contains baseline: "
            f"{group['contains_baseline']}"
        )

        print(
            f"Configuration count: "
            f"{group['configuration_count']}"
        )

        print(
            f"Scoring status: "
            f"{group['group_scoring_status']}"
        )

        print(
            f"Pareto analysis status: "
            f"{group['pareto_analysis_status']}"
        )

        print(
            f"Ranking status: "
            f"{group['group_ranking_status']}"
        )

        print(
            f"Baseline rank: "
            f"{group['baseline_rank']}"
        )

        print(
            f"Recommendation status: "
            f"{group['group_recommendation_status']}"
        )

        print(
            f"Recommendation reason: "
            f"{group['recommendation_reason']}"
        )

        primary = group["primary_recommendation"]

        if primary is not None:

            print(
                f"Primary recommendation: "
                f"{primary.get('candidate_id', 'N/A')}"
            )

        else:

            print("Primary recommendation: None")

        print(
            f"Alternative recommendations: "
            f"{len(group['alternative_recommendations'])}"
        )

    print("\n--- PRIMARY SELECTION ---")

    selection = summary["primary_selection"]

    if selection is not None:

        print(
            f"Selection status: "
            f"{selection['selection_status']}"
        )

        print(
            f"Selected candidate: "
            f"{selection['selected_candidate_id']}"
        )

        print(
            f"Selected group: "
            f"{selection['selected_group_id']}"
        )

        print(
            f"Recommendation type: "
            f"{selection['selected_recommendation_type']}"
        )

        print(
            f"Selection reason: "
            f"{selection['selection_reason']}"
        )

        print(
            f"User confirmation required: "
            f"{selection['user_confirmation_required']}"
        )

        print(
            f"Verification required: "
            f"{selection['verification_required']}"
        )

    else:

        print("No primary selection available.")

    print("\n--- VERIFICATION HANDOVER ---")

    handover = summary["verification_handover"]

    if handover is not None:

        print(
            f"Handover status: "
            f"{handover['handover_status']}"
        )

        print(
            f"Verification options: "
            f"{summary['verification_option_count']}"
        )

        print(
            f"Automatic execution allowed: "
            f"{handover['automatic_execution_allowed']}"
        )

        print(
            f"Final verification status: "
            f"{handover['final_verification_status']}"
        )

    else:

        print("No verification handover available.")

    print("\n--- OPTIMIZATION SUMMARY STATUS ---")

    print(
        f"Total reported configurations: "
        f"{summary['total_reported_configurations']}"
    )

    print(
        f"Excluded configurations: "
        f"{len(summary['excluded_configurations'])}"
    )

    print(
        f"Recommendation engine: "
        f"{summary['recommendation_engine_status']}"
    )

    print(
        f"Final recommendation status: "
        f"{summary['final_recommendation_status']}"
    )

    print(
        f"Functional equivalence established: "
        f"{summary['functional_equivalence_established']}"
    )

    print(
        f"Full timing signoff: "
        f"{summary['full_timing_signoff']}"
    )

    print(
        f"Deployment ready: "
        f"{summary['deployment_ready']}"
    )

    print(
        f"Optimization summary: "
        f"{summary['optimization_summary_status']}"
    )

    print("=" * 65)

# ==================================================
# STAGE 2.11.5: FINAL CONFIGURATION AND VERIFICATION
# ==================================================


def generate_final_verification_summary(collection):

    require_match(
        collection["report_collection_status"],
        "COMPLETED",
        "Report collection status"
    )

    require_match(
        collection["report_consistency_status"],
        "PASSED",
        "Report consistency status"
    )

    reports = collection["reports"]

    session = reports["session"]

    verification = reports["verification"]

    summary = {

        "baseline_snapshot_id": session[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": session[
            "exploration_run_id"
        ],

        "exploration_enabled": session[
            "exploration_enabled"
        ],

        "verification_status": session[
            "verification_status"
        ],

        "selected_candidate_id": None,

        "reimplementation_id": None,

        "target": deepcopy(
            reports["baseline_configuration"]["target"]
        ),

        "optimisation_objective": deepcopy(
            reports["baseline_configuration"]
            ["requirements"]["optimisation_objective"]
        ),

        "source_acceptance_generated_at": None,

        "source_report_timestamps": {},

        "stage_statuses": {},

        "stage_summaries": {},

        "verification_summary": {},

        "optimization_summary": None,

        "performance_summary": None,

        "resource_summary": None,

        "reproducibility_summary": None,

        "improvement_summary": None,

        "deployment_summary": None,

        "accepted_configuration": None,

        "effective_parameters": None,

        "final_implementation_metrics": None,

        "unsupported_primitives": [],

        "acceptance_reasons": [],

        "deployment_blockers": [],

        "total_verification_stages": 7,

        "available_verification_reports": 0,

        "missing_verification_reports": [],

        "source_verification_report_status": (
            "NOT_PERFORMED"
        ),

        "source_report_consistency_status": (
            "NOT_PERFORMED"
        ),

        "source_final_acceptance_status": (
            "NOT_PERFORMED"
        ),

        "final_acceptance_status": (
            "NOT_PERFORMED"
        ),

        "acceptance_passed": False,

        "conditional_acceptance": False,

        "analysis_only": reports[
            "baseline_metrics"
        ]["metrics"]["analysis_only"],

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "post_route_timing_simulation_performed": False,

        "physical_hardware_validation_performed": False,

        "bitstream_generation_status": (
            "NOT_PERFORMED"
        ),

        "deployment_ready": False,

        "artifact_references": {},

        "verification_source_report_references": {},

        "source_report_references": {

            name: deepcopy(
                collection["source_report_references"][name]
            )

            for name in [

                "session",

                "exploration",

                "optimization",

                "verification"
            ]
        },

        "limitations": [],

        "final_verification_summary_status": (
            "NOT_STARTED"
        )
    }

    # Handle intentionally skipped verification.

    if session["exploration_enabled"] is False:

        require_match(
            verification,
            None,
            "Skipped verification report"
        )

        summary["final_acceptance_status"] = (
            session.get(
                "final_acceptance_status",
                "NOT_PERFORMED"
            )
        )

        summary["deployment_blockers"] = [

            "Final configuration verification "
            "was not performed.",

            "Final configuration acceptance "
            "has not been established.",

            "Full timing signoff is unavailable.",

            "Final bitstream has not been generated.",

            "Physical hardware validation "
            "has not been performed."
        ]

        summary["limitations"] = [

            "Final verification was not performed "
            "because exploration was skipped.",

            "No selected configuration was "
            "independently reimplemented.",

            "No final configuration acceptance "
            "or functional equivalence is established."
        ]

        summary[
            "final_verification_summary_status"
        ] = "SKIPPED"

        return summary

    # Enabled exploration requires a verification report.

    if verification is None:

        raise ValueError(
            "Exploration is enabled but the "
            "consolidated verification report is missing."
        )

    # Validate source report identities.

    require_match(
        verification["exploration_run_id"],
        session["exploration_run_id"],
        "Verification summary run identity"
    )

    require_match(
        verification["baseline_snapshot_id"],
        session["baseline_snapshot_id"],
        "Verification summary baseline identity"
    )

    require_match(
        verification["verification_report_status"],
        "COMPLETED",
        "Source verification report status"
    )

    require_match(
        verification["report_consistency_status"],
        "PASSED",
        "Source verification report consistency"
    )

    require_match(
        verification["final_acceptance_status"],
        session["final_acceptance_status"],
        "Final acceptance consistency"
    )

    require_match(
        verification["deployment_ready"],
        session["deployment_ready"],
        "Deployment readiness consistency"
    )

    # Preserve the complete verification results.

    preserved_fields = [

        "selected_candidate_id",

        "reimplementation_id",

        "target",

        "optimisation_objective",

        "source_acceptance_generated_at",

        "source_report_timestamps",

        "stage_statuses",

        "stage_summaries",

        "verification_summary",

        "optimization_summary",

        "performance_summary",

        "resource_summary",

        "reproducibility_summary",

        "improvement_summary",

        "deployment_summary",

        "accepted_configuration",

        "effective_parameters",

        "final_implementation_metrics",

        "unsupported_primitives",

        "acceptance_reasons",

        "deployment_blockers",

        "total_verification_stages",

        "available_verification_reports",

        "missing_verification_reports",

        "source_final_acceptance_status",

        "final_acceptance_status",

        "acceptance_passed",

        "conditional_acceptance",

        "analysis_only",

        "functional_equivalence_established",

        "full_timing_signoff",

        "post_route_timing_simulation_performed",

        "physical_hardware_validation_performed",

        "bitstream_generation_status",

        "deployment_ready",

        "artifact_references"
    ]

    for field in preserved_fields:

        summary[field] = deepcopy(
            verification[field]
        )

    # Preserve internal verification report references.

    summary[
        "verification_source_report_references"
    ] = deepcopy(
        verification["source_report_references"]
    )

    summary[
        "source_verification_report_status"
    ] = verification["verification_report_status"]

    summary[
        "source_report_consistency_status"
    ] = verification["report_consistency_status"]

    # Validate verification report availability.

    require_match(
        len(summary["stage_statuses"]),
        summary["total_verification_stages"],
        "Total verification stage count"
    )

    require_match(
        summary["available_verification_reports"]
        + len(summary["missing_verification_reports"]),
        summary["total_verification_stages"],
        "Verification report availability count"
    )

    # Validate final acceptance preservation.

    require_match(
        summary["source_final_acceptance_status"],
        summary["final_acceptance_status"],
        "Source final acceptance status"
    )

    require_match(
        summary["acceptance_passed"],
        summary["final_acceptance_status"] == "ACCEPTED",
        "Unconditional acceptance status"
    )

    require_match(
        summary["conditional_acceptance"],
        summary["final_acceptance_status"]
        == "CONDITIONALLY_ACCEPTED",
        "Conditional acceptance status"
    )

    # Validate the deployment summary, if available.

    deployment = summary["deployment_summary"]

    if deployment is not None:

        deployment_fields = [

            "analysis_only",

            "final_acceptance_status",

            "functional_equivalence_established",

            "full_timing_signoff",

            "post_route_timing_simulation_performed",

            "physical_hardware_validation_performed",

            "bitstream_generation_status",

            "deployment_ready",

            "deployment_blockers"
        ]

        for field in deployment_fields:

            require_match(
                deployment[field],
                summary[field],
                f"Deployment summary {field}"
            )

    # Preserve existing verification limitations.

    limitations = deepcopy(
        verification.get("limitations", [])
    )

    additional_limitations = [

        "The final verification summary consolidates "
        "previously generated verification evidence.",

        "No functional simulations or FPGA "
        "implementation tools are independently rerun.",

        "Conditional acceptance is not equivalent "
        "to unconditional acceptance.",

        "Unsupported simulation primitives must "
        "not be interpreted as successful verification.",

        "Matching implementation metrics do not "
        "establish formal functional equivalence.",

        "Missing verification reports must not "
        "be interpreted as successful verification.",

        "Final acceptance and deployment readiness "
        "are separate classifications.",

        "Artifact references preserve existing "
        "evidence and are not independent certifications."
    ]

    for limitation in additional_limitations:

        if limitation not in limitations:

            limitations.append(limitation)

    summary["limitations"] = limitations

    summary[
        "final_verification_summary_status"
    ] = "COMPLETED"

    return summary


# ==================================================
# PRINT FINAL CONFIGURATION AND VERIFICATION SUMMARY
# ==================================================


def print_final_verification_summary(summary):

    print("\n" + "=" * 65)

    print("STAGE 2.11.5: FINAL CONFIGURATION AND VERIFICATION")

    print("=" * 65)

    print(
        f"\nBaseline snapshot: "
        f"{summary['baseline_snapshot_id']}"
    )

    print(
        f"Exploration run: "
        f"{summary['exploration_run_id']}"
    )

    print(
        f"Verification status: "
        f"{summary['verification_status']}"
    )

    if (
        summary["final_verification_summary_status"]
        == "SKIPPED"
    ):

        print("\nFinal verification was skipped.")

        print(
            f"Final acceptance: "
            f"{summary['final_acceptance_status']}"
        )

        print("Final verification summary: SKIPPED")

        print("=" * 65)

        return

    print("\n--- SELECTED CONFIGURATION ---")

    print(
        f"Selected candidate: "
        f"{summary['selected_candidate_id']}"
    )

    print(
        f"Reimplementation ID: "
        f"{summary['reimplementation_id']}"
    )

    print(
        f"FPGA family: "
        f"{summary['target']['family']}"
    )

    print(
        f"FPGA device: "
        f"{summary['target']['device']}"
    )

    print(
        f"Effective RTL parameters: "
        f"{summary['effective_parameters']}"
    )

    print(
        f"Accepted configuration available: "
        f"{summary['accepted_configuration'] is not None}"
    )

    print("\n--- VERIFICATION STAGE STATUSES ---")

    for key, value in summary[
        "verification_summary"
    ].items():

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print("\n--- VERIFICATION REPORT AVAILABILITY ---")

    print(
        f"Available verification reports: "
        f"{summary['available_verification_reports']}/"
        f"{summary['total_verification_stages']}"
    )

    print(
        f"Missing verification reports: "
        f"{summary['missing_verification_reports']}"
    )

    print("\n--- PERFORMANCE VALIDATION ---")

    performance = summary["performance_summary"]

    if performance is not None:

        print(
            f"Performance validation: "
            f"{performance['status']}"
        )

        for category in [
            "baseline",
            "expected",
            "actual"
        ]:

            metrics = performance.get(category)

            if metrics is None:

                print(f"\n{category.title()}: N/A")

                continue

            print(f"\n{category.title()}:")

            for key in [

                "target_frequency_mhz",

                "achieved_fmax_mhz",

                "target_period_ns",

                "minimum_clock_period_ns",

                "timing_margin_ns",

                "frequency_margin_mhz"
            ]:

                value = metrics.get(key)

                label = key.replace("_", " ").title()

                if value is None:

                    print(f"  {label}: N/A")

                else:

                    print(f"  {label}: {value:.4f}")

    else:

        print("Performance validation unavailable.")

    print("\n--- RESOURCE VALIDATION ---")

    resources = summary["resource_summary"]

    if resources is not None:

        print(
            f"Resource validation: "
            f"{resources['status']}"
        )

        for category in [
            "baseline",
            "expected",
            "actual"
        ]:

            metrics = resources.get(category)

            if metrics is None:

                continue

            print(f"\n{category.title()}:")

            logical = metrics.get(
                "logical_resources"
            )

            physical = metrics.get(
                "physical_resources"
            )

            if logical is not None:

                print(
                    f"  Total mapped cells: "
                    f"{logical['total_mapped_cells']}"
                )

            if physical is not None:

                print(
                    f"  Total routed cells: "
                    f"{physical['total_routed_cells']}"
                )

    else:

        print("Resource validation unavailable.")

    print("\n--- REPRODUCIBILITY VALIDATION ---")

    reproducibility = summary[
        "reproducibility_summary"
    ]

    if reproducibility is not None:

        print(
            f"Reproducibility status: "
            f"{reproducibility['status']}"
        )

        print(
            f"Total mismatches: "
            f"{reproducibility['total_mismatches']}"
        )

    else:

        print("Reproducibility validation unavailable.")

    print("\n--- IMPROVEMENT RETENTION ---")

    improvement = summary["improvement_summary"]

    if improvement is not None:

        print(
            f"Improvement retention status: "
            f"{improvement['status']}"
        )

    else:

        print("Improvement retention unavailable.")

    print("\n--- UNSUPPORTED PRIMITIVES ---")

    if summary["unsupported_primitives"]:

        for primitive in summary[
            "unsupported_primitives"
        ]:

            print(f"  - {primitive}")

    else:

        print("None reported.")

    print("\n--- FINAL ACCEPTANCE ---")

    print(
        f"Final acceptance status: "
        f"{summary['final_acceptance_status']}"
    )

    print(
        f"Acceptance passed: "
        f"{summary['acceptance_passed']}"
    )

    print(
        f"Conditional acceptance: "
        f"{summary['conditional_acceptance']}"
    )

    print("\nAcceptance reasons:")

    for reason in summary["acceptance_reasons"]:

        print(f"  - {reason}")

    print("\n--- DEPLOYMENT STATUS ---")

    deployment_fields = [

        "analysis_only",

        "functional_equivalence_established",

        "full_timing_signoff",

        "post_route_timing_simulation_performed",

        "physical_hardware_validation_performed",

        "bitstream_generation_status",

        "deployment_ready"
    ]

    for field in deployment_fields:

        label = field.replace("_", " ").title()

        print(f"{label}: {summary[field]}")

    print("\nDeployment blockers:")

    for blocker in summary["deployment_blockers"]:

        print(f"  - {blocker}")

    print("\n--- ARTIFACT REFERENCES ---")

    for name, reference in summary[
        "artifact_references"
    ].items():

        label = name.replace("_", " ").title()

        print(
            f"{label} available: "
            f"{bool(reference)}"
        )

    print("\n--- FINAL VERIFICATION SUMMARY STATUS ---")

    print(
        f"Source verification report: "
        f"{summary['source_verification_report_status']}"
    )

    print(
        f"Source report consistency: "
        f"{summary['source_report_consistency_status']}"
    )

    print(
        f"Final verification summary: "
        f"{summary['final_verification_summary_status']}"
    )

    print("=" * 65)

# ==================================================
# STAGE 2.11.6: CONSOLIDATED STAGE 2 REPORT
# ==================================================


STAGE2_REPORT_DIR = OUTPUT_DIR / "stage2" / "reports"

LATEST_STAGE2_REPORT = (
    OUTPUT_DIR / "latest_stage2_report.json"
)


# ==================================================
# CROSS-SUMMARY CONSISTENCY VALIDATION
# ==================================================


def validate_stage2_summaries(
    collection,
    baseline,
    exploration,
    optimization,
    verification
):

    reports = collection["reports"]

    session = reports["session"]

    snapshot_id = session["baseline_snapshot_id"]

    run_id = session["exploration_run_id"]

    exploration_enabled = session["exploration_enabled"]

    require_match(
        baseline["baseline_summary_status"],
        "COMPLETED",
        "Baseline summary completion"
    )

    summaries = {

        "baseline": baseline,

        "exploration": exploration,

        "optimization": optimization,

        "verification": verification
    }

    # Validate common baseline and target identities.

    for name, summary in summaries.items():

        require_match(
            summary["baseline_snapshot_id"],
            snapshot_id,
            f"{name} baseline snapshot identity"
        )

        for field in ["family", "device"]:

            require_match(
                summary["target"][field],
                baseline["target"][field],
                f"{name} target {field}"
            )

        require_match(
            summary["analysis_only"],
            baseline["analysis_only"],
            f"{name} analysis-only status"
        )

    # Validate exploration-related identities.

    for name in [
        "exploration",
        "optimization",
        "verification"
    ]:

        summary = summaries[name]

        require_match(
            summary["exploration_run_id"],
            run_id,
            f"{name} exploration run identity"
        )

        require_match(
            summary["exploration_enabled"],
            exploration_enabled,
            f"{name} exploration enabled status"
        )

        require_match(
            summary["optimisation_objective"],
            baseline["requirements"]
            ["optimisation_objective"],
            f"{name} optimization objective"
        )

    # Validate summary completion states.

    expected_status = (
        "COMPLETED"
        if exploration_enabled
        else "SKIPPED"
    )

    require_match(
        exploration["exploration_summary_status"],
        expected_status,
        "Exploration summary completion"
    )

    require_match(
        optimization["optimization_summary_status"],
        expected_status,
        "Optimization summary completion"
    )

    require_match(
        verification["final_verification_summary_status"],
        expected_status,
        "Verification summary completion"
    )

    # Validate source execution statuses.

    require_match(
        exploration["exploration_status"],
        session["exploration_status"],
        "Exploration execution status"
    )

    require_match(
        optimization["optimization_status"],
        session["optimization_status"],
        "Optimization execution status"
    )

    require_match(
        verification["verification_status"],
        session["verification_status"],
        "Verification execution status"
    )

    # Validate final acceptance and deployment status.

    require_match(
        verification["final_acceptance_status"],
        session["final_acceptance_status"],
        "Final acceptance status"
    )

    require_match(
        verification["deployment_ready"],
        session["deployment_ready"],
        "Deployment readiness"
    )

    if exploration_enabled:

        require_match(
            exploration["exploration_statistics"],
            optimization["exploration_statistics"],
            "Exploration statistics consistency"
        )

        require_match(
            optimization["final_recommendation_status"],
            session["final_recommendation_status"],
            "Final recommendation status"
        )

        # Verify that the selected configuration was
        # included in the optimization handover.

        selected_id = verification[
            "selected_candidate_id"
        ]

        selection = verification[
            "stage_summaries"
        ].get("selection")

        if (
            selected_id is not None
            and selection is not None
            and (
                selection.get("user_confirmed") is True
                or (
                    selection.get("selection_method")
                    == "AUTOMATIC_PRIMARY_RECOMMENDATION"
                    and selection.get(
                        "automatic_selection_authorized"
                    ) is True
                )
            )
        ):

            handover = optimization[
                "verification_handover"
            ]

            if handover is None:

                raise ValueError(
                    "Selected configuration has no "
                    "optimization verification handover."
                )

            available_ids = [

                option["candidate_id"]

                for option in handover[
                    "verification_options"
                ]
            ]

            if selected_id not in available_ids:

                raise ValueError(
                    "Selected configuration was not "
                    "included in the verification handover."
                )

        # Validate baseline performance preservation.

        performance = verification[
            "performance_summary"
        ]

        if performance is not None:

            for field, value in performance[
                "baseline"
            ].items():

                require_match(
                    value,
                    baseline["performance"][field],
                    f"Baseline performance {field}"
                )

        # Validate baseline resource preservation.

        resources = verification[
            "resource_summary"
        ]

        if resources is not None:

            for field in [

                "logical_resources",

                "physical_resources",

                "resource_constraints"
            ]:

                require_match(
                    resources["baseline"][field],
                    baseline[field],
                    f"Baseline resources {field}"
                )

    return "PASSED"


# ==================================================
# CONSOLIDATE STAGE 2 LIMITATIONS
# ==================================================


def collect_stage2_limitations(*summaries):

    limitations = []

    for summary in summaries:

        for limitation in summary.get(
            "limitations", []
        ):

            if limitation not in limitations:

                limitations.append(limitation)

    additional_limitations = [

        "The consolidated Stage 2 report "
        "preserves existing analytical and "
        "verification results.",

        "Report generation does not independently "
        "rerun synthesis, placement, routing "
        "or functional simulation.",

        "Successful report generation does not "
        "imply successful final configuration "
        "acceptance.",

        "FPGA timing estimates are not physical "
        "hardware performance measurements.",

        "Final acceptance does not automatically "
        "establish deployment readiness.",

        "Bitstream generation and deployment "
        "evaluation are outside Stage 2 reporting."
    ]

    for limitation in additional_limitations:

        if limitation not in limitations:

            limitations.append(limitation)

    return limitations


# ==================================================
# STAGE 3 HANDOVER INFORMATION
# ==================================================


def generate_stage3_handover(
    baseline,
    verification
):

    acceptance_status = verification[
        "final_acceptance_status"
    ]

    accepted_configuration = verification[
        "accepted_configuration"
    ]

    final_metrics = verification[
        "final_implementation_metrics"
    ]

    handover = {

        "handover_stage": "Stage 3",

        "handover_status": "NOT_AVAILABLE",

        "reporting_handover_available": True,

        "selected_candidate_id": verification[
            "selected_candidate_id"
        ],

        "final_acceptance_status": acceptance_status,

        "accepted_configuration": deepcopy(
            accepted_configuration
        ),

        "effective_parameters": deepcopy(
            verification["effective_parameters"]
        ),

        "final_implementation_metrics": deepcopy(
            final_metrics
        ),

        "artifact_references": deepcopy(
            verification["artifact_references"]
        ),

        "baseline_artifact_references": deepcopy(
            baseline["preserved_artifacts"]
        ),

        "analysis_only": verification[
            "analysis_only"
        ],

        "functional_equivalence_established": (
            verification[
                "functional_equivalence_established"
            ]
        ),

        "full_timing_signoff": verification[
            "full_timing_signoff"
        ],

        "deployment_ready": verification[
            "deployment_ready"
        ],

        "deployment_blockers": deepcopy(
            verification["deployment_blockers"]
        ),

        "bitstream_generation_status": verification[
            "bitstream_generation_status"
        ],

        "bitstream_generation_authorized": False,

        "automatic_deployment_allowed": False,

        "deployment_reassessment_required": True,

        "handover_reason": None
    }

    if (
        acceptance_status == "ACCEPTED"
        and accepted_configuration is not None
        and final_metrics is not None
    ):

        handover["handover_status"] = "AVAILABLE"

        handover["handover_reason"] = (
            "An accepted configuration is available "
            "for Stage 3 output processing. "
            "Deployment requirements must be "
            "evaluated separately."
        )

    elif (
        acceptance_status == "CONDITIONALLY_ACCEPTED"
        and accepted_configuration is not None
        and final_metrics is not None
    ):

        handover["handover_status"] = (
            "CONDITIONALLY_AVAILABLE"
        )

        handover["handover_reason"] = (
            "A conditionally accepted configuration "
            "is available for Stage 3 reporting and "
            "further evaluation. Deployment is "
            "not authorized."
        )

    else:

        handover["handover_reason"] = (
            "No accepted final configuration "
            "is available. Stage 3 may still "
            "present existing analytical results."
        )

    return handover


# ==================================================
# GENERATE CONSOLIDATED STAGE 2 REPORT
# ==================================================


def generate_stage2_report(collection=None):

    if collection is None:

        collection = (
            prepare_stage2_report_collection()
        )

    require_match(
        collection["report_collection_status"],
        "COMPLETED",
        "Stage 2 report collection"
    )

    require_match(
        collection["report_consistency_status"],
        "PASSED",
        "Stage 2 source report consistency"
    )

    reports = collection["reports"]

    session = reports["session"]

    # Generate individual summaries.

    baseline = generate_baseline_summary(
        collection
    )

    exploration = generate_exploration_summary(
        collection
    )

    optimization = generate_optimization_summary(
        collection
    )

    verification = generate_final_verification_summary(
        collection
    )

    # Validate cross-summary consistency.

    consistency_status = validate_stage2_summaries(

        collection,

        baseline,

        exploration,

        optimization,

        verification
    )

    # Consolidate source report availability.

    references = deepcopy(
        collection["source_report_references"]
    )

    available_reports = [

        name

        for name, reference in references.items()

        if reference is not None
    ]

    unavailable_reports = [

        name

        for name, reference in references.items()

        if reference is None
    ]

    # Generate Stage 3 handover.

    handover = generate_stage3_handover(

        baseline,

        verification
    )

    # Generate overall execution summary.

    execution_summary = {

        "baseline_summary_status": baseline[
            "baseline_summary_status"
        ],

        "baseline_pipeline_status": baseline[
            "implementation_status"
        ]["pipeline_status"],

        "baseline_requirement_status": baseline[
            "implementation_status"
        ]["requirement_status"],

        "exploration_enabled": session[
            "exploration_enabled"
        ],

        "exploration_status": session[
            "exploration_status"
        ],

        "exploration_summary_status": exploration[
            "exploration_summary_status"
        ],

        "optimization_status": session[
            "optimization_status"
        ],

        "optimization_summary_status": optimization[
            "optimization_summary_status"
        ],

        "verification_status": session[
            "verification_status"
        ],

        "final_verification_summary_status": verification[
            "final_verification_summary_status"
        ],

        "final_recommendation_status": optimization[
            "final_recommendation_status"
        ],

        "selected_candidate_id": verification[
            "selected_candidate_id"
        ],

        "final_acceptance_status": verification[
            "final_acceptance_status"
        ],

        "acceptance_passed": verification[
            "acceptance_passed"
        ],

        "conditional_acceptance": verification[
            "conditional_acceptance"
        ],

        "deployment_ready": verification[
            "deployment_ready"
        ]
    }

    # Construct the final consolidated report.

    report = {

        "project": "FPGA Optimization Platform",

        "stage": "Stage 2",

        "report_type": "CONSOLIDATED_STAGE2_REPORT",

        "schema_version": "1.0",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "baseline_snapshot_id": session[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": session[
            "exploration_run_id"
        ],

        "target": deepcopy(
            baseline["target"]
        ),

        "design": deepcopy(
            baseline["design"]
        ),

        "optimisation_objective": baseline[
            "requirements"
        ]["optimisation_objective"],

        "requirements": deepcopy(
            baseline["requirements"]
        ),

        "execution_summary": execution_summary,

        "baseline_summary": baseline,

        "exploration_summary": exploration,

        "optimization_summary": optimization,

        "final_verification_summary": verification,

        "stage3_handover": handover,

        "source_report_references": references,

        "total_source_reports": len(
            references
        ),

        "available_source_reports": len(
            available_reports
        ),

        "available_source_report_names": (
            available_reports
        ),

        "unavailable_source_report_names": (
            unavailable_reports
        ),

        "selected_candidate_id": verification[
            "selected_candidate_id"
        ],

        "final_acceptance_status": verification[
            "final_acceptance_status"
        ],

        "acceptance_passed": verification[
            "acceptance_passed"
        ],

        "conditional_acceptance": verification[
            "conditional_acceptance"
        ],

        "analysis_only": verification[
            "analysis_only"
        ],

        "functional_equivalence_established": (
            verification[
                "functional_equivalence_established"
            ]
        ),

        "full_timing_signoff": verification[
            "full_timing_signoff"
        ],

        "physical_hardware_validation_performed": (
            verification[
                "physical_hardware_validation_performed"
            ]
        ),

        "post_route_timing_simulation_performed": (
            verification[
                "post_route_timing_simulation_performed"
            ]
        ),

        "bitstream_generation_status": verification[
            "bitstream_generation_status"
        ],

        "deployment_ready": verification[
            "deployment_ready"
        ],

        "deployment_blockers": deepcopy(
            verification["deployment_blockers"]
        ),

        "limitations": collect_stage2_limitations(

            baseline,

            exploration,

            optimization,

            verification
        ),

        "report_collection_status": collection[
            "report_collection_status"
        ],

        "source_report_consistency_status": collection[
            "report_consistency_status"
        ],

        "summary_consistency_status": (
            consistency_status
        ),

        "stage2_report_status": "COMPLETED"
    }

    return report


# ==================================================
# PRINT CONSOLIDATED STAGE 2 REPORT
# ==================================================


def print_stage2_report(report):

    print("\n" + "=" * 70)

    print("CONSOLIDATED STAGE 2 REPORT")

    print("=" * 70)

    print(
        f"\nBaseline snapshot: "
        f"{report['baseline_snapshot_id']}"
    )

    print(
        f"Exploration run: "
        f"{report['exploration_run_id']}"
    )

    print(
        f"FPGA family: "
        f"{report['target']['family']}"
    )

    print(
        f"FPGA device: "
        f"{report['target']['device']}"
    )

    print(
        f"Top module: "
        f"{report['design']['top_module']}"
    )

    print(
        f"Optimization objective: "
        f"{report['optimisation_objective']}"
    )

    print("\n--- STAGE 2 EXECUTION SUMMARY ---")

    for key, value in report[
        "execution_summary"
    ].items():

        label = key.replace("_", " ").title()

        print(f"{label}: {value}")

    print("\n--- PERFORMANCE SUMMARY ---")

    baseline = report[
        "baseline_summary"
    ]["performance"]

    final_metrics = report[
        "final_verification_summary"
    ]["final_implementation_metrics"]

    print(
        f"Target frequency: "
        f"{baseline['target_frequency_mhz']} MHz"
    )

    baseline_fmax = baseline[
        "achieved_fmax_mhz"
    ]

    if baseline_fmax is not None:

        print(
            f"Baseline Fmax: "
            f"{baseline_fmax:.4f} MHz"
        )

    else:

        print("Baseline Fmax: N/A")

    if final_metrics is not None:

        final_fmax = final_metrics[
            "performance"
        ]["achieved_fmax_mhz"]

        if final_fmax is not None:

            print(
                f"Final Fmax: "
                f"{final_fmax:.4f} MHz"
            )

        else:

            print("Final Fmax: N/A")

    else:

        print("Final Fmax: N/A")

    print("\n--- REPORT AVAILABILITY ---")

    print(
        f"Available source reports: "
        f"{report['available_source_reports']}/"
        f"{report['total_source_reports']}"
    )

    print(
        f"Unavailable reports: "
        f"{report['unavailable_source_report_names']}"
    )

    print("\n--- FINAL ACCEPTANCE AND DEPLOYMENT ---")

    fields = [

        "final_acceptance_status",

        "acceptance_passed",

        "conditional_acceptance",

        "analysis_only",

        "functional_equivalence_established",

        "full_timing_signoff",

        "bitstream_generation_status",

        "deployment_ready"
    ]

    for field in fields:

        label = field.replace("_", " ").title()

        print(f"{label}: {report[field]}")

    print("\nDeployment blockers:")

    for blocker in report[
        "deployment_blockers"
    ]:

        print(f"  - {blocker}")

    print("\n--- STAGE 3 HANDOVER ---")

    handover = report["stage3_handover"]

    print(
        f"Handover status: "
        f"{handover['handover_status']}"
    )

    print(
        f"Reporting handover available: "
        f"{handover['reporting_handover_available']}"
    )

    print(
        f"Bitstream generation authorized: "
        f"{handover['bitstream_generation_authorized']}"
    )

    print(
        f"Handover reason: "
        f"{handover['handover_reason']}"
    )

    print("\n--- CONSOLIDATED REPORT STATUS ---")

    print(
        f"Report collection: "
        f"{report['report_collection_status']}"
    )

    print(
        f"Source report consistency: "
        f"{report['source_report_consistency_status']}"
    )

    print(
        f"Summary consistency: "
        f"{report['summary_consistency_status']}"
    )

    print(
        f"Stage 2 report: "
        f"{report['stage2_report_status']}"
    )

    print("=" * 70)


# ==================================================
# RESOLVE CONSOLIDATED REPORT PATH
# ==================================================


def get_stage2_report_path(snapshot_id):

    import re

    if not isinstance(snapshot_id, str):

        raise ValueError(
            "Invalid baseline snapshot identity."
        )

    if re.fullmatch(
        r"\d{8}_\d{6}_\d{6}",
        snapshot_id
    ) is None:

        raise ValueError(
            "Invalid baseline snapshot ID format."
        )

    return (

        STAGE2_REPORT_DIR

        / snapshot_id

        / "consolidated_stage2_report.json"

    ).resolve()


# ==================================================
# SAVE CONSOLIDATED STAGE 2 REPORT
# ==================================================


def save_stage2_report(report):

    require_match(
        report["stage2_report_status"],
        "COMPLETED",
        "Stage 2 report completion"
    )

    require_match(
        report["summary_consistency_status"],
        "PASSED",
        "Stage 2 summary consistency"
    )

    report_path = get_stage2_report_path(
        report["baseline_snapshot_id"]
    )

    report_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    save_json(
        report,
        report_path
    )

    # Validate the saved report before publishing
    # its latest-report pointer.

    require_match(
        load_json(report_path),
        report,
        "Saved Stage 2 report"
    )

    pointer = {

        "report_path": str(report_path),

        "report_reference": create_file_record(
            str(report_path)
        ),

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "generated_at": report[
            "generated_at"
        ],

        "stage2_report_status": report[
            "stage2_report_status"
        ],

        "summary_consistency_status": report[
            "summary_consistency_status"
        ],

        "final_acceptance_status": report[
            "final_acceptance_status"
        ],

        "deployment_ready": report[
            "deployment_ready"
        ],

        "stage3_handover_status": report[
            "stage3_handover"
        ]["handover_status"]
    }

    save_json(
        pointer,
        LATEST_STAGE2_REPORT
    )

    print(
        f"\nConsolidated Stage 2 report saved: "
        f"{report_path}"
    )

    print(
        f"Latest Stage 2 report pointer saved: "
        f"{LATEST_STAGE2_REPORT}"
    )

    return str(report_path)


# ==================================================
# LOAD LATEST CONSOLIDATED STAGE 2 REPORT
# ==================================================


def load_latest_stage2_report():

    pointer = load_json(
        LATEST_STAGE2_REPORT
    )

    expected_path = get_stage2_report_path(
        pointer["baseline_snapshot_id"]
    )

    actual_path = Path(
        pointer["report_path"]
    ).resolve()

    require_match(
        actual_path,
        expected_path,
        "Stage 2 report pointer path"
    )

    validated_path = validate_file(
        actual_path,
        STAGE2_REPORT_DIR.resolve()
    )

    require_match(
        create_file_record(validated_path),
        pointer["report_reference"],
        "Stage 2 report file integrity"
    )

    report = load_json(
        validated_path
    )

    fields = [

        "baseline_snapshot_id",

        "exploration_run_id",

        "generated_at",

        "stage2_report_status",

        "summary_consistency_status",

        "final_acceptance_status",

        "deployment_ready"
    ]

    for field in fields:

        require_match(
            report[field],
            pointer[field],
            f"Stage 2 report pointer {field}"
        )

    require_match(
        report["stage3_handover"]["handover_status"],
        pointer["stage3_handover_status"],
        "Stage 3 handover pointer status"
    )

    require_match(
        report["stage2_report_status"],
        "COMPLETED",
        "Loaded Stage 2 report completion"
    )

    require_match(
        report["summary_consistency_status"],
        "PASSED",
        "Loaded Stage 2 summary consistency"
    )

    return report

# ==================================================
# STANDALONE EXECUTION
# ==================================================


if __name__ == "__main__":

    try:

        collection = (
            prepare_stage2_report_collection()
        )

        print_collection_summary(
            collection
        )

    except KeyboardInterrupt:

        print("\nReport collection interrupted.")

        raise SystemExit(130)

    except Exception as error:

        print("\nStage 2 report collection failed.")

        print(f"Error type: {type(error).__name__}")

        print(f"Error: {error}")

        raise SystemExit(1)
