from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from implementation.configuration_recovery import (
    load_json,
    save_json,
    require_match,
    validate_file,
    get_run_directory,
    create_file_record,
    load_latest_selection_report
)

from implementation.reimplementation_engine import (
    load_latest_rtl_verification_report
)

from verification.rtl_verifier import (
    load_latest_recovery_report
)

from verification.post_implementation_verifier import (
    load_latest_reimplementation_report
)

from verification.final_acceptance import (
    load_pointed_report,
    load_latest_post_implementation_report,
    load_latest_implementation_validation_report,
    validate_common_identity,
    determine_final_acceptance
)

from optimization.configuration_selector import (
    get_automatic_primary_option,
    validate_selection_provenance
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


# ==================================================
# VERIFICATION REPORT DEFINITIONS
# ==================================================


REPORT_DEFINITIONS = {

    "selection": (
        "2.10.1",
        "configuration_selection_report.json",
        "selection_status"
    ),

    "recovery": (
        "2.10.2",
        "configuration_recovery_report.json",
        "configuration_recovery_status"
    ),

    "rtl_verification": (
        "2.10.3",
        "rtl_verification_report.json",
        "rtl_verification_status"
    ),

    "reimplementation": (
        "2.10.4",
        "final_reimplementation_report.json",
        "reimplementation_status"
    ),

    "post_implementation_verification": (
        "2.10.5",
        "post_implementation_verification_report.json",
        "post_implementation_verification_status"
    ),

    "implementation_validation": (
        "2.10.6",
        "implementation_validation_report.json",
        "implementation_validation_status"
    ),

    "final_acceptance": (
        "2.10.7",
        "final_acceptance_report.json",
        "final_acceptance_status"
    )
}


REPORT_LOADERS = {

    "selection": (
        load_latest_selection_report
    ),

    "recovery": (
        load_latest_recovery_report
    ),

    "rtl_verification": (
        load_latest_rtl_verification_report
    ),

    "reimplementation": (
        load_latest_reimplementation_report
    ),

    "post_implementation_verification": (
        load_latest_post_implementation_report
    ),

    "implementation_validation": (
        load_latest_implementation_validation_report
    )
}


# ==================================================
# LOAD FINAL ACCEPTANCE REPORT
# ==================================================


def load_latest_final_acceptance_report():

    return load_pointed_report(
        "latest_final_acceptance.json",
        "final_acceptance_report.json",
        [
            "exploration_run_id",
            "baseline_snapshot_id",
            "selected_candidate_id",
            "reimplementation_id",
            "final_acceptance_status",
            "acceptance_passed",
            "conditional_acceptance",
            "deployment_ready"
        ]
    )


# ==================================================
# LOAD REQUIRED VERIFICATION REPORTS
# ==================================================


def load_verification_reports():

    acceptance = (
        load_latest_final_acceptance_report()
    )

    timestamps = acceptance[
        "source_report_timestamps"
    ]

    reports = {}

    for name, loader in REPORT_LOADERS.items():

        if name in timestamps:

            reports[name] = loader()

        else:

            reports[name] = None

    reports["final_acceptance"] = acceptance

    return reports


# ==================================================
# VALIDATE OPTIMIZATION HANDOVER
# ==================================================


def validate_optimization_handover(selection):

    optimization = load_pointed_report(
        "latest_optimization_report.json",
        "consolidated_optimization_report.json",
        [
            "exploration_run_id",
            "baseline_snapshot_id",
            "optimization_report_status",
            "final_recommendation_status"
        ]
    )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id",
        "target",
        "analysis_only",
        "optimisation_objective"
    ]:

        require_match(
            selection[key],
            optimization[key],
            f"Optimization handover: {key}"
        )

    require_match(
        optimization["optimization_report_status"],
        "COMPLETED",
        "Optimization report status"
    )

    require_match(
        optimization["report_consistency_status"],
        "PASSED",
        "Optimization report consistency"
    )

    handover = optimization[
        "verification_handover"
    ]

    options = handover[
        "verification_options"
    ]

    require_match(
        len(options),
        handover["verification_option_count"],
        "Verification option count"
    )

    require_match(
        len({
            item["candidate_id"]
            for item in options
        }),
        len(options),
        "Unique verification options"
    )

    selection_method = validate_selection_provenance(
        selection
    )

    if selection["selection_status"] == (
        "SELECTION_CONFIRMED"
    ):

        matches = [
            option
            for option in options
            if option["candidate_id"]
            == selection["selected_candidate_id"]
        ]

        require_match(
            len(matches),
            1,
            "Selected verification option"
        )

        require_match(
            selection["selected_configuration"],
            matches[0],
            "Selected configuration content"
        )

        if selection_method == "MANUAL_CLI":
            require_match(
                selection["user_confirmed"],
                True,
                "User confirmation"
            )
        else:
            require_match(
                selection["user_confirmed"],
                False,
                "Automatic selection provenance"
            )

            require_match(
                selection["automatic_selection_authorized"],
                True,
                "Automatic selection authorization"
            )

            require_match(
                selection["selected_configuration"],
                get_automatic_primary_option(optimization),
                "Authorized primary recommendation"
            )

    elif selection["selection_status"] == (
        "NO_AUTOMATIC_SELECTION_AVAILABLE"
    ):
        if selection_method != "AUTOMATIC_PRIMARY_RECOMMENDATION":
            raise ValueError(
                "No automatic selection outcome has invalid provenance."
            )
        require_match(
            selection["user_confirmed"], False,
            "No-selection confirmation"
        )
        require_match(
            selection["selected_candidate_id"], None,
            "No-selection candidate identity"
        )
        require_match(
            get_automatic_primary_option(optimization), None,
            "No eligible primary recommendation"
        )

    return optimization


# ==================================================
# VALIDATE VERIFICATION REPORT CONSISTENCY
# ==================================================


def validate_report_consistency(reports):

    require_match(
        set(reports),
        set(REPORT_DEFINITIONS),
        "Verification report definitions"
    )

    acceptance = reports["final_acceptance"]

    selection = reports["selection"]

    if selection is None:

        raise ValueError(
            "Configuration selection report is missing."
        )

    selection_method = validate_selection_provenance(
        selection
    )

    require_match(
        acceptance.get("selection_method", "MANUAL_CLI"),
        selection_method,
        "Final acceptance selection method"
    )

    require_match(
        acceptance.get("automatic_selection_authorized", False),
        selection.get("automatic_selection_authorized", False),
        "Final acceptance selection authorization"
    )

    run_directory = get_run_directory(
        acceptance
    )

    timestamps = acceptance[
        "source_report_timestamps"
    ]

    for name, definition in (
        REPORT_DEFINITIONS.items()
    ):

        stage, filename, status_field = definition

        report = reports[name]

        if report is None:

            if name in timestamps:

                raise ValueError(
                    f"Required verification report "
                    f"is missing: {name}"
                )

            continue

        validate_common_identity(
            acceptance,
            report
        )

        if (
            name != "rtl_verification"
            or "optimisation_objective" in report
        ):

            require_match(
                report["optimisation_objective"],
                acceptance["optimisation_objective"],
                f"{name} optimization objective"
            )

        if name != "final_acceptance":

            require_match(
                report["generated_at"],
                timestamps[name],
                f"{name} source timestamp"
            )

        report_path = validate_file(
            run_directory / filename,
            run_directory
        )

        require_match(
            load_json(report_path),
            report,
            f"Preserved {name} report"
        )

        if status_field not in report:

            raise ValueError(
                f"Missing status field: "
                f"{name}.{status_field}"
            )

        if name in [
            "reimplementation",
            "post_implementation_verification",
            "implementation_validation"
        ]:

            require_match(
                report.get("reimplementation_id"),
                acceptance.get("reimplementation_id"),
                f"{name} reimplementation ID"
            )

    optimization = (
        validate_optimization_handover(
            selection
        )
    )

    # Re-evaluate the acceptance decision using
    # existing reports without rerunning FPGA tools.

    reconstructed = determine_final_acceptance(
        selection_report=reports["selection"],
        recovery_report=reports["recovery"],
        rtl_report=reports["rtl_verification"],
        reimplementation_report=reports[
            "reimplementation"
        ],
        post_report=reports[
            "post_implementation_verification"
        ],
        validation_report=reports[
            "implementation_validation"
        ]
    )

    # Ignore only the newly generated timestamp.

    expected = deepcopy(acceptance)

    actual = deepcopy(reconstructed)

    expected.pop("generated_at", None)

    actual.pop("generated_at", None)

    require_match(
        actual,
        expected,
        "Reconstructed final acceptance report"
    )

    return optimization


# ==================================================
# EXTRACT INDIVIDUAL STAGE STATUSES
# ==================================================


def extract_stage_statuses(reports):

    statuses = {}

    for name, definition in (
        REPORT_DEFINITIONS.items()
    ):

        stage, filename, status_field = definition

        source = reports[name]

        statuses[name] = {

            "stage": stage,

            "status": (
                source[status_field]
                if source is not None
                else "NOT_PERFORMED"
            ),

            "report_available": (
                source is not None
            ),

            "report_file": (
                filename
                if source is not None
                else None
            )
        }

    return statuses


# ==================================================
# EXTRACT SELECTED REPORT FIELDS
# ==================================================


def extract_fields(report, fields):

    if report is None:

        return None

    return {
        key: deepcopy(report[key])
        for key in fields
        if key in report
    }


# ==================================================
# EXTRACT STAGE SUMMARIES
# ==================================================


def extract_stage_summaries(reports):

    summaries = {}

    summaries["selection"] = extract_fields(
        reports["selection"],
        [
            "selection_status",
            "selected_candidate_id",
            "selected_configuration",
            "primary_selection",
            "available_configuration_count",
            "user_confirmed",
            "selection_method",
            "automatic_selection_authorized"
        ]
    )

    summaries["recovery"] = extract_fields(
        reports["recovery"],
        [
            "configuration_recovery_status",
            "configuration_type",
            "configuration_consistency_status",
            "artifact_validation_status",
            "total_validated_artifacts",
            "original_configuration",
            "reimplementation_configuration",
            "effective_parameters",
            "rtl_parameters_changed",
            "preserved_rtl_files",
            "preserved_constraint_file"
        ]
    )

    summaries["rtl_verification"] = extract_fields(
        reports["rtl_verification"],
        [
            "rtl_verification_status",
            "rtl_integrity_status",
            "parameter_validation_status",
            "compilation_status",
            "simulation_status",
            "verification_passed",
            "testbench",
            "testbench_top",
            "dut_instance",
            "effective_parameters",
            "failure_reason",
            "output",
            "errors",
            "compile_log",
            "simulation_log",
            "waveform_files"
        ]
    )

    summaries["reimplementation"] = extract_fields(
        reports["reimplementation"],
        [
            "reimplementation_id",
            "reimplementation_status",
            "handover_validation_status",
            "input_integrity_status",
            "synthesis_status",
            "implementation_status",
            "artifact_preservation_status",
            "workspace_restoration_status",
            "total_preserved_artifacts",
            "effective_parameters",
            "reimplementation_directory",
            "configuration_report",
            "implementation_report",
            "metrics_report",
            "failure_reason"
        ]
    )

    summaries[
        "post_implementation_verification"
    ] = extract_fields(
        reports["post_implementation_verification"],
        [
            "post_implementation_verification_id",
            "post_implementation_verification_status",
            "handover_validation_status",
            "artifact_integrity_status",
            "library_discovery_status",
            "post_synthesis_verification_status",
            "post_route_verification_status",
            "netlist_interface_comparison",
            "unsupported_primitives",
            "post_synthesis_results",
            "post_route_results",
            "simulation_library",
            "testbench",
            "testbench_top",
            "failure_reason",
            "verification_directory"
        ]
    )

    summaries[
        "implementation_validation"
    ] = extract_fields(
        reports["implementation_validation"],
        [
            "implementation_validation_status",
            "handover_validation_status",
            "artifact_integrity_status",
            "metric_consistency_status",
            "performance_validation_status",
            "resource_validation_status",
            "requirement_validation_status",
            "reproducibility_status",
            "improvement_retention_status",
            "validation_passed",
            "performance_validation",
            "resource_validation",
            "reproducibility_validation",
            "improvement_retention"
        ]
    )

    summaries["final_acceptance"] = extract_fields(
        reports["final_acceptance"],
        [
            "final_acceptance_status",
            "report_consistency_status",
            "acceptance_passed",
            "conditional_acceptance",
            "acceptance_reasons",
            "unsupported_primitives",
            "accepted_configuration",
            "effective_parameters",
            "deployment_ready",
            "deployment_blockers",
            "consistency_error"
        ]
    )

    return summaries


# ==================================================
# PERFORMANCE SUMMARY
# ==================================================


def extract_performance_summary(reports):

    validation = reports[
        "implementation_validation"
    ]

    if validation is None:

        return None

    actual = validation.get("actual_metrics")

    expected = validation.get("expected_metrics")

    baseline = validation.get("baseline_metrics")

    if any(
        item is None
        for item in [actual, expected, baseline]
    ):

        return None

    fields = [
        "target_frequency_mhz",
        "achieved_fmax_mhz",
        "target_period_ns",
        "minimum_clock_period_ns",
        "timing_margin_ns",
        "frequency_margin_mhz"
    ]

    return {

        "status": validation[
            "performance_validation_status"
        ],

        "baseline": extract_fields(
            baseline["performance"],
            fields
        ),

        "expected": extract_fields(
            expected["performance"],
            fields
        ),

        "actual": extract_fields(
            actual["performance"],
            fields
        ),

        "clock_results": deepcopy(
            actual["performance"].get(
                "clock_results", []
            )
        ),

        "critical_synchronous_path": deepcopy(
            actual["performance"].get(
                "critical_synchronous_path"
            )
        ),

        "longest_reported_path": deepcopy(
            actual["performance"].get(
                "longest_reported_path"
            )
        ),

        "performance_validation": deepcopy(
            validation["performance_validation"]
        ),

        "measurement_type": (
            "POST_ROUTE_TIMING_ESTIMATION"
        ),

        "full_timing_signoff": False
    }


# ==================================================
# RESOURCE SUMMARY
# ==================================================


def extract_resource_summary(reports):

    validation = reports[
        "implementation_validation"
    ]

    if validation is None:

        return None

    actual = validation.get("actual_metrics")

    expected = validation.get("expected_metrics")

    baseline = validation.get("baseline_metrics")

    if any(
        item is None
        for item in [actual, expected, baseline]
    ):

        return None

    fields = [
        "logical_resources",
        "physical_resources",
        "resource_constraints"
    ]

    return {

        "status": validation[
            "resource_validation_status"
        ],

        "baseline": extract_fields(
            baseline,
            fields
        ),

        "expected": extract_fields(
            expected,
            fields
        ),

        "actual": extract_fields(
            actual,
            fields
        ),

        "resource_validation": deepcopy(
            validation["resource_validation"]
        )
    }


# ==================================================
# REPRODUCIBILITY SUMMARY
# ==================================================


def extract_reproducibility_summary(reports):

    validation = reports[
        "implementation_validation"
    ]

    if validation is None:

        return None

    return deepcopy(
        validation.get(
            "reproducibility_validation"
        )
    )


# ==================================================
# BASELINE IMPROVEMENT SUMMARY
# ==================================================


def extract_improvement_summary(reports):

    validation = reports[
        "implementation_validation"
    ]

    if validation is None:

        return None

    return {

        "status": validation[
            "improvement_retention_status"
        ],

        "expected_baseline_comparison": deepcopy(
            validation[
                "expected_baseline_comparison"
            ]
        ),

        "actual_baseline_comparison": deepcopy(
            validation[
                "actual_baseline_comparison"
            ]
        ),

        "improvement_retention": deepcopy(
            validation["improvement_retention"]
        )
    }


# ==================================================
# COLLECT SOURCE REPORT REFERENCES
# ==================================================


def collect_report_references(reports):

    acceptance = reports["final_acceptance"]

    run_directory = get_run_directory(
        acceptance
    )

    references = {}

    for name, definition in (
        REPORT_DEFINITIONS.items()
    ):

        if reports[name] is None:

            references[name] = None

            continue

        stage, filename, status_field = definition

        path = validate_file(
            run_directory / filename,
            run_directory
        )

        references[name] = create_file_record(
            path
        )

    optimization_path = validate_file(
        run_directory
        / "consolidated_optimization_report.json",
        run_directory
    )

    references["optimization"] = (
        create_file_record(
            optimization_path
        )
    )

    return references


# ==================================================
# COLLECT IMPLEMENTATION ARTIFACT REFERENCES
# ==================================================


def collect_artifact_references(reports):

    recovery = reports["recovery"]

    reimplementation = reports[
        "reimplementation"
    ]

    rtl = reports["rtl_verification"]

    post = reports[
        "post_implementation_verification"
    ]

    artifacts = {

        "preserved_rtl_files": [],

        "preserved_constraint_file": None,

        "final_implementation_artifacts": {},

        "final_configuration_report": None,

        "final_implementation_report": None,

        "final_metrics_report": None,

        "rtl_testbench": None,

        "rtl_simulation_artifacts": None,

        "post_synthesis_simulation_artifacts": None,

        "post_route_simulation_artifacts": None
    }

    if recovery is not None:

        artifacts["preserved_rtl_files"] = (
            deepcopy(
                recovery.get(
                    "preserved_rtl_files", []
                )
            )
        )

        artifacts["preserved_constraint_file"] = (
            deepcopy(
                recovery.get(
                    "preserved_constraint_file"
                )
            )
        )

    if reimplementation is not None:

        artifacts[
            "final_implementation_artifacts"
        ] = deepcopy(
            reimplementation.get(
                "preserved_artifacts", {}
            )
        )

        for source_key, output_key in [
            (
                "configuration_report",
                "final_configuration_report"
            ),
            (
                "implementation_report",
                "final_implementation_report"
            ),
            (
                "metrics_report",
                "final_metrics_report"
            )
        ]:

            artifacts[output_key] = (
                reimplementation.get(source_key)
            )

    simulation_fields = [
        "simulation_executable",
        "verilog_netlist",
        "conversion_log",
        "compile_log",
        "simulation_log",
        "waveform_files",
        "verification_directory"
    ]

    if rtl is not None:

        artifacts["rtl_testbench"] = (
            deepcopy(rtl.get("testbench"))
        )

        artifacts["rtl_simulation_artifacts"] = (
            extract_fields(
                rtl,
                simulation_fields
            )
        )

    if post is not None:

        for prefix in [
            "post_synthesis",
            "post_route"
        ]:

            artifacts[
                f"{prefix}_simulation_artifacts"
            ] = extract_fields(
                post.get(f"{prefix}_results"),
                simulation_fields
            )

    return artifacts


# ==================================================
# COLLECT REPORT LIMITATIONS
# ==================================================


def collect_report_limitations(
    reports,
    optimization=None
):

    limitations = []

    sources = list(reports.values())

    if optimization is not None:

        sources.append(optimization)

    for source in sources:

        if source is None:

            continue

        for limitation in source.get(
            "limitations", []
        ):

            if limitation not in limitations:

                limitations.append(limitation)

    additional = [

        "The consolidated verification report "
        "does not independently rerun FPGA tools.",

        "Successful report generation does not "
        "imply unconditional configuration acceptance.",

        "Conditional acceptance does not establish "
        "complete netlist functional correctness.",

        "Missing downstream reports are not "
        "treated as successful verification.",

        "Source report hashes identify the files "
        "at the time of report generation.",

        "Simulation artifact references are "
        "not independent simulation certifications."
    ]

    for limitation in additional:

        if limitation not in limitations:

            limitations.append(limitation)

    return limitations


# ==================================================
# EXTRACT DEPLOYMENT SUMMARY
# ==================================================


def extract_deployment_summary(acceptance):

    return extract_fields(
        acceptance,
        [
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
    )


# ==================================================
# GENERATE CONSOLIDATED VERIFICATION REPORT
# ==================================================


def generate_verification_report(reports=None):

    if reports is None:

        reports = load_verification_reports()

    acceptance = reports["final_acceptance"]

    report = {

        "project": "FPGA Optimization Platform",

        "stage": "2.10.8",

        "report_type": (
            "CONSOLIDATED_VERIFICATION_REPORT"
        ),

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": acceptance[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": acceptance[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": acceptance[
            "selected_candidate_id"
        ],

        "reimplementation_id": acceptance[
            "reimplementation_id"
        ],

        "target": deepcopy(
            acceptance["target"]
        ),

        "optimisation_objective": acceptance[
            "optimisation_objective"
        ],

        "analysis_only": acceptance[
            "analysis_only"
        ],

        "source_acceptance_generated_at": (
            acceptance["generated_at"]
        ),

        "source_report_timestamps": deepcopy(
            acceptance["source_report_timestamps"]
        ),

        "stage_statuses": {},

        "stage_summaries": {},

        "verification_summary": {},

        "optimization_summary": None,

        "performance_summary": None,

        "resource_summary": None,

        "reproducibility_summary": None,

        "improvement_summary": None,

        "deployment_summary": None,

        "source_report_references": {},

        "artifact_references": {},

        "accepted_configuration": None,

        "effective_parameters": None,

        "final_implementation_metrics": None,

        "unsupported_primitives": [],

        "acceptance_reasons": [],

        "deployment_blockers": [],

        "total_verification_stages": len(
            REPORT_DEFINITIONS
        ),

        "available_verification_reports": 0,

        "missing_verification_reports": [],

        "report_consistency_status":
            "NOT_PERFORMED",

        "verification_report_status":
            "NOT_STARTED",

        "source_final_acceptance_status": (
            acceptance["final_acceptance_status"]
        ),

        "final_acceptance_status":
            "INCOMPLETE",

        "acceptance_passed": False,

        "conditional_acceptance": False,

        "functional_equivalence_established":
            False,

        "full_timing_signoff": False,

        "post_route_timing_simulation_performed":
            False,

        "physical_hardware_validation_performed":
            False,

        "bitstream_generation_status":
            "NOT_PERFORMED",

        "deployment_ready": False,

        "limitations": [],

        "run_directory": str(
            get_run_directory(acceptance)
        )
    }

    try:

        optimization = (
            validate_report_consistency(
                reports
            )
        )

        report["stage_statuses"] = (
            extract_stage_statuses(reports)
        )

        report["stage_summaries"] = (
            extract_stage_summaries(reports)
        )

        report["available_verification_reports"] = (
            sum(
                source is not None
                for source in reports.values()
            )
        )

        report["missing_verification_reports"] = [
            name
            for name, source in reports.items()
            if source is None
        ]

        report["optimization_summary"] = (
            extract_fields(
                optimization,
                [
                    "optimization_method",
                    "optimization_report_status",
                    "recommendation_engine_status",
                    "final_recommendation_status",
                    "primary_selection",
                    "objective_weights",
                    "verification_handover"
                ]
            )
        )

        report["verification_summary"] = (
            extract_fields(
                acceptance,
                [
                    "selection_status",
                    "selection_method",
                    "automatic_selection_authorized",
                    "configuration_recovery_status",
                    "rtl_verification_status",
                    "reimplementation_status",
                    "post_synthesis_verification_status",
                    "post_route_verification_status",
                    "post_implementation_verification_status",
                    "netlist_interface_status",
                    "implementation_validation_status",
                    "requirement_validation_status",
                    "performance_validation_status",
                    "resource_validation_status",
                    "reproducibility_status",
                    "improvement_retention_status",
                    "final_acceptance_status"
                ]
            )
        )

        report["performance_summary"] = (
            extract_performance_summary(reports)
        )

        report["resource_summary"] = (
            extract_resource_summary(reports)
        )

        report["reproducibility_summary"] = (
            extract_reproducibility_summary(
                reports
            )
        )

        report["improvement_summary"] = (
            extract_improvement_summary(reports)
        )

        report["deployment_summary"] = (
            extract_deployment_summary(
                acceptance
            )
        )

        report["source_report_references"] = (
            collect_report_references(reports)
        )

        report["artifact_references"] = (
            collect_artifact_references(reports)
        )

        report["limitations"] = (
            collect_report_limitations(
                reports,
                optimization
            )
        )

        # Preserve the final acceptance decision.
        # Do not independently upgrade its verdict.

        for key in [
            "accepted_configuration",
            "effective_parameters",
            "final_implementation_metrics",
            "unsupported_primitives",
            "acceptance_reasons",
            "deployment_blockers",
            "final_acceptance_status",
            "acceptance_passed",
            "conditional_acceptance",
            "functional_equivalence_established",
            "full_timing_signoff",
            "post_route_timing_simulation_performed",
            "physical_hardware_validation_performed",
            "bitstream_generation_status",
            "deployment_ready"
        ]:

            report[key] = deepcopy(
                acceptance[key]
            )

        report["report_consistency_status"] = (
            "PASSED"
        )

        report["verification_report_status"] = (
            "COMPLETED"
        )

    except Exception as error:

        report["report_consistency_status"] = (
            "FAILED"
        )

        report["verification_report_status"] = (
            "FAILED"
        )

        report["consistency_error"] = str(error)

        report["error_type"] = (
            type(error).__name__
        )

        report["final_acceptance_status"] = (
            "INCOMPLETE"
        )

        report["acceptance_passed"] = False

        report["conditional_acceptance"] = False

        report["accepted_configuration"] = None

        report["deployment_ready"] = False

        report["acceptance_reasons"] = [
            "Consolidated report consistency "
            "could not be established."
        ]

        report["deployment_blockers"] = [
            "Verification report validation failed."
        ]

        report["limitations"] = (
            collect_report_limitations(reports)
        )

    return report


# ==================================================
# FORMAT NUMERICAL VALUES
# ==================================================


def format_metric(value, unit=""):

    if value is None:

        return "N/A"

    if isinstance(value, (int, float)):

        return (
            f"{value:.4f} {unit}"
        ).strip()

    return f"{value} {unit}".strip()


# ==================================================
# PRINT PERFORMANCE SUMMARY
# ==================================================


def print_performance_summary(summary):

    if summary is None:

        print("\nPerformance summary: unavailable")

        return

    print("\n--- PERFORMANCE SUMMARY ---")

    baseline = summary["baseline"]

    expected = summary["expected"]

    actual = summary["actual"]

    print(
        "Target frequency: "
        + format_metric(
            actual["target_frequency_mhz"],
            "MHz"
        )
    )

    print(
        "Baseline Fmax: "
        + format_metric(
            baseline["achieved_fmax_mhz"],
            "MHz"
        )
    )

    print(
        "Expected Fmax: "
        + format_metric(
            expected["achieved_fmax_mhz"],
            "MHz"
        )
    )

    print(
        "Actual Fmax: "
        + format_metric(
            actual["achieved_fmax_mhz"],
            "MHz"
        )
    )

    print(
        "Minimum clock period: "
        + format_metric(
            actual["minimum_clock_period_ns"],
            "ns"
        )
    )

    print(
        "Timing margin: "
        + format_metric(
            actual["timing_margin_ns"],
            "ns"
        )
    )

    print(
        "Frequency margin: "
        + format_metric(
            actual["frequency_margin_mhz"],
            "MHz"
        )
    )

    print(
        f"Performance validation: "
        f"{summary['status']}"
    )


# ==================================================
# PRINT RESOURCE SUMMARY
# ==================================================


def print_resource_summary(summary):

    if summary is None:

        print("\nResource summary: unavailable")

        return

    print("\n--- RESOURCE SUMMARY ---")

    actual = summary["actual"]

    logical = actual["logical_resources"]

    physical = actual["physical_resources"]

    print(
        f"Total mapped cells: "
        f"{logical['total_mapped_cells']}"
    )

    print(
        f"Total routed cells: "
        f"{physical['total_routed_cells']}"
    )

    print("\nNative FPGA resource utilization:")

    for name, resource in sorted(
        physical["native_utilization"].items()
    ):

        used = resource["used"]

        available = resource["available"]

        utilization = resource.get(
            "utilization_percent"
        )

        print(
            f"  {name}: "
            f"{used}/{available} "
            f"({format_metric(utilization, '%')})"
        )

    print(
        f"\nResource validation: "
        f"{summary['status']}"
    )


# ==================================================
# PRINT CONSOLIDATED VERIFICATION REPORT
# ==================================================


def print_verification_report(report):

    print("\n" + "=" * 70)

    print(
        "CONSOLIDATED FPGA VERIFICATION REPORT"
    )

    print("=" * 70)

    print(
        f"\nTarget FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Selected configuration: "
        f"{report['selected_candidate_id']}"
    )

    print(
        f"Optimization objective: "
        f"{report['optimisation_objective']}"
    )

    print(
        f"Analysis only: "
        f"{report['analysis_only']}"
    )

    print("\n--- VERIFICATION STAGES ---")

    for name, stage in report[
        "stage_statuses"
    ].items():

        label = name.replace(
            "_", " "
        ).title()

        print(
            f"{stage['stage']} "
            f"{label}: "
            f"{stage['status']}"
        )

    print(
        "\nAvailable verification reports: "
        f"{report['available_verification_reports']}"
        "/"
        f"{report['total_verification_stages']}"
    )

    if report["missing_verification_reports"]:

        print("\nMissing verification reports:")

        for name in report[
            "missing_verification_reports"
        ]:

            print(f"  - {name}")

    print_performance_summary(
        report["performance_summary"]
    )

    print_resource_summary(
        report["resource_summary"]
    )

    reproducibility = report[
        "reproducibility_summary"
    ]

    if reproducibility is not None:

        print("\n--- REPRODUCIBILITY ---")

        print(
            f"Status: "
            f"{reproducibility['status']}"
        )

        print(
            f"Metric mismatches: "
            f"{reproducibility['total_mismatches']}"
        )

        for name in reproducibility[
            "mismatched_metrics"
        ]:

            print(f"  Mismatch: {name}")

    improvement = report[
        "improvement_summary"
    ]

    if improvement is not None:

        print("\n--- BASELINE IMPROVEMENT ---")

        print(
            f"Improvement retention: "
            f"{improvement['status']}"
        )

        retention = improvement.get(
            "improvement_retention"
        )

        if retention is not None:

            print(
                "Expected improvements: "
                f"{retention['total_expected_improvements']}"
            )

    if report["unsupported_primitives"]:

        print("\n--- UNSUPPORTED PRIMITIVES ---")

        for primitive in report[
            "unsupported_primitives"
        ]:

            print(f"  - {primitive}")

    print("\n--- FINAL ACCEPTANCE ---")

    print(
        f"Final acceptance: "
        f"{report['final_acceptance_status']}"
    )

    print(
        f"Acceptance passed: "
        f"{report['acceptance_passed']}"
    )

    print(
        f"Conditional acceptance: "
        f"{report['conditional_acceptance']}"
    )

    print("\nAcceptance reasons:")

    for reason in report["acceptance_reasons"]:

        print(f"  - {reason}")

    print("\n--- DEPLOYMENT STATUS ---")

    print(
        "Functional equivalence established: "
        f"{report['functional_equivalence_established']}"
    )

    print(
        f"Full timing signoff: "
        f"{report['full_timing_signoff']}"
    )

    print(
        f"Bitstream generation: "
        f"{report['bitstream_generation_status']}"
    )

    print(
        f"Deployment ready: "
        f"{report['deployment_ready']}"
    )

    print("\nDeployment blockers:")

    for blocker in report["deployment_blockers"]:

        print(f"  - {blocker}")

    print("\n--- FINAL REPORT STATUS ---")

    print(
        f"Report consistency: "
        f"{report['report_consistency_status']}"
    )

    print(
        f"Verification report: "
        f"{report['verification_report_status']}"
    )

    if report.get("consistency_error"):

        print(
            f"Consistency error: "
            f"{report['consistency_error']}"
        )

    print("=" * 70)


# ==================================================
# SAVE CONSOLIDATED VERIFICATION REPORT
# ==================================================


def save_verification_report(report):

    run_directory = get_run_directory(report)

    report_path = save_json(
        report,
        run_directory
        / "consolidated_verification_report.json"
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

        "reimplementation_id": report[
            "reimplementation_id"
        ],

        "report_path": report_path,

        "verification_report_status": report[
            "verification_report_status"
        ],

        "report_consistency_status": report[
            "report_consistency_status"
        ],

        "final_acceptance_status": report[
            "final_acceptance_status"
        ],

        "acceptance_passed": report[
            "acceptance_passed"
        ],

        "conditional_acceptance": report[
            "conditional_acceptance"
        ],

        "deployment_ready": report[
            "deployment_ready"
        ]
    }

    save_json(
        pointer,
        EXPLORATION_DIR
        / "latest_verification.json"
    )

    print(
        f"\nConsolidated verification report "
        f"saved: {report_path}"
    )

    return report_path


# ==================================================
# LOAD LATEST CONSOLIDATED REPORT
# ==================================================


def load_latest_verification_report():

    return load_pointed_report(
        "latest_verification.json",
        "consolidated_verification_report.json",
        [
            "exploration_run_id",
            "baseline_snapshot_id",
            "selected_candidate_id",
            "reimplementation_id",
            "verification_report_status",
            "report_consistency_status",
            "final_acceptance_status",
            "acceptance_passed",
            "conditional_acceptance",
            "deployment_ready"
        ]
    )


# ==================================================
# STANDALONE EXECUTION
# ==================================================


if __name__ == "__main__":

    pointer_path = (
        EXPLORATION_DIR
        / "latest_verification.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        report = generate_verification_report()

        print_verification_report(report)

        save_verification_report(report)

        if report["verification_report_status"] != (
            "COMPLETED"
        ):

            raise SystemExit(1)

    except KeyboardInterrupt:

        print(
            "\nVerification report generation "
            "cancelled."
        )

        raise SystemExit(130)

    except Exception as error:

        print(
            "\nVerification report generation "
            f"failed: {error}"
        )

        raise SystemExit(1)
