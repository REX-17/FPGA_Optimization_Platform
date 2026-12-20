from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from implementation.configuration_recovery import (
    load_json,
    save_json,
    require_match,
    validate_file,
    get_run_directory,
    load_latest_selection_report,
    validate_selection_report
)

from implementation.reimplementation_engine import (
    load_latest_rtl_verification_report
)

from verification.rtl_verifier import (
    load_latest_recovery_report,
    validate_recovery_report,
    validate_file_integrity
)

from verification.post_implementation_verifier import (
    load_latest_reimplementation_report,
    validate_reimplementation_handover,
    validate_final_artifacts,
    determine_overall_status
)

from verification.implementation_validator import (
    load_final_metrics
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


COMMON_KEYS = [
    "exploration_run_id",
    "baseline_snapshot_id",
    "selected_candidate_id",
    "target",
    "analysis_only"
]


# ==================================================
# LOAD AND VALIDATE REPORT POINTERS
# ==================================================


def load_pointed_report(
    pointer_filename,
    report_filename,
    pointer_keys
):

    pointer = load_json(
        EXPLORATION_DIR / pointer_filename
    )

    report_path = validate_file(
        pointer["report_path"],
        EXPLORATION_DIR / "runs"
    )

    report = load_json(report_path)

    run_directory = get_run_directory(report)

    require_match(
        Path(report_path).resolve(),
        (run_directory / report_filename).resolve(),
        "Report path"
    )

    for key in pointer_keys:

        require_match(
            pointer.get(key),
            report.get(key),
            key
        )

    return report


def load_latest_post_implementation_report():

    return load_pointed_report(
        "latest_post_implementation_verification.json",
        "post_implementation_verification_report.json",
        [
            "exploration_run_id",
            "baseline_snapshot_id",
            "selected_candidate_id",
            "reimplementation_id",
            "post_implementation_verification_id",
            "post_synthesis_verification_status",
            "post_route_verification_status",
            "post_implementation_verification_status"
        ]
    )


def load_latest_implementation_validation_report():

    return load_pointed_report(
        "latest_implementation_validation.json",
        "implementation_validation_report.json",
        [
            "exploration_run_id",
            "baseline_snapshot_id",
            "selected_candidate_id",
            "reimplementation_id",
            "implementation_validation_status",
            "validation_passed"
        ]
    )


# ==================================================
# REPORT CONSISTENCY VALIDATION
# ==================================================


def validate_common_identity(
    reference,
    report
):

    for key in COMMON_KEYS:

        require_match(
            report[key],
            reference[key],
            key
        )

    require_match(
        get_run_directory(report),
        get_run_directory(reference),
        "Exploration run directory"
    )


def validate_post_implementation_report(
    post_report,
    reimplementation_report,
    rtl_report
):

    validate_common_identity(
        reimplementation_report,
        post_report
    )

    require_match(
        post_report["reimplementation_id"],
        reimplementation_report["reimplementation_id"],
        "Reimplementation ID"
    )

    require_match(
        post_report[
            "source_reimplementation_generated_at"
        ],
        reimplementation_report["generated_at"],
        "Reimplementation timestamp"
    )

    require_match(
        post_report[
            "source_verification_generated_at"
        ],
        rtl_report["generated_at"],
        "RTL verification timestamp"
    )

    require_match(
        post_report["rtl_verification_status"],
        rtl_report["rtl_verification_status"],
        "RTL verification status"
    )

    require_match(
        post_report["reimplementation_status"],
        reimplementation_report[
            "reimplementation_status"
        ],
        "Reimplementation status"
    )

    if post_report[
        "handover_validation_status"
    ] != "PASSED":

        return False

    require_match(
        post_report["artifact_integrity_status"],
        "PASSED",
        "Post-implementation artifact integrity"
    )

    artifacts = validate_final_artifacts(
        reimplementation_report
    )

    testbench = post_report.get("testbench")

    if testbench is not None:

        validate_file_integrity(testbench)

        validate_file_integrity(
            rtl_report["testbench"]
        )

        require_match(
            testbench["sha256"],
            rtl_report["testbench"]["sha256"],
            "Testbench content"
        )

        require_match(
            post_report["testbench_top"],
            rtl_report["testbench_top"],
            "Testbench top module"
        )

        require_match(
            post_report["effective_parameters"],
            rtl_report["effective_parameters"],
            "Effective RTL parameters"
        )

    if post_report[
        "library_discovery_status"
    ] != "SUCCESS":

        return False

    verification_directory = Path(
        post_report["verification_directory"]
    ).resolve()

    expected_directory = (
        Path(
            reimplementation_report[
                "reimplementation_directory"
            ]
        )
        / "post_implementation_verification"
        / post_report[
            "post_implementation_verification_id"
        ]
    ).resolve()

    require_match(
        verification_directory,
        expected_directory,
        "Post-implementation verification directory"
    )

    for prefix, artifact_name, level in [
        (
            "post_synthesis",
            "mapped_netlist",
            "POST_SYNTHESIS_FUNCTIONAL"
        ),
        (
            "post_route",
            "routed_netlist",
            "POST_ROUTE_FUNCTIONAL"
        )
    ]:

        result = post_report[
            f"{prefix}_results"
        ]

        if not isinstance(result, dict):

            raise ValueError(
                f"Missing {prefix} results."
            )

        require_match(
            result["verification_level"],
            level,
            "Verification level"
        )

        require_match(
            result["verification_status"],
            post_report[
                f"{prefix}_verification_status"
            ],
            f"{prefix} verification status"
        )

        require_match(
            Path(
                result["netlist_analysis"][
                    "netlist_path"
                ]
            ).resolve(),
            Path(
                artifacts[artifact_name]
            ).resolve(),
            f"{prefix} netlist path"
        )

        result_path = validate_file(
            verification_directory
            / prefix
            / "netlist_verification_report.json",
            verification_directory
        )

        require_match(
            load_json(result_path),
            result,
            f"{prefix} saved verification results"
        )

        status = result["verification_status"]

        if status == "PASS":

            for key in [
                "conversion_status",
                "compilation_status",
                "simulation_status"
            ]:

                require_match(
                    result[key],
                    "SUCCESS",
                    f"{prefix} {key}"
                )

            output_lines = [
                line.strip()
                for line in result.get(
                    "output", ""
                ).splitlines()
            ]

            if (
                "VERIFICATION_STATUS: PASS"
                not in output_lines
                or "VERIFICATION_STATUS: FAIL"
                in output_lines
            ):

                raise ValueError(
                    f"Invalid {prefix} PASS verdict."
                )

            require_match(
                result["returncode"],
                0,
                f"{prefix} simulation return code"
            )

        elif status == "UNSUPPORTED":

            if not result[
                "primitive_compatibility"
            ]["unsupported_primitives"]:

                raise ValueError(
                    f"Unsupported {prefix} status "
                    "has no identified unsupported primitives."
                )

    expected_status = determine_overall_status(
        post_report[
            "post_synthesis_verification_status"
        ],
        post_report[
            "post_route_verification_status"
        ]
    )

    require_match(
        post_report[
            "post_implementation_verification_status"
        ],
        expected_status,
        "Overall post-implementation status"
    )

    return True


# ==================================================
# IMPLEMENTATION VALIDATION REPORT CHECK
# ==================================================


def validate_implementation_validation_report(
    validation_report,
    reimplementation_report,
    recovery_report
):

    validate_common_identity(
        reimplementation_report,
        validation_report
    )

    require_match(
        validation_report["reimplementation_id"],
        reimplementation_report["reimplementation_id"],
        "Validation reimplementation ID"
    )

    require_match(
        validation_report[
            "source_reimplementation_generated_at"
        ],
        reimplementation_report["generated_at"],
        "Validation source timestamp"
    )

    require_match(
        validation_report["reimplementation_status"],
        reimplementation_report[
            "reimplementation_status"
        ],
        "Validation source implementation status"
    )

    if validation_report[
        "handover_validation_status"
    ] != "PASSED":

        return False

    for key in [
        "artifact_integrity_status",
        "metric_consistency_status"
    ]:

        require_match(
            validation_report[key],
            "PASSED",
            key
        )

    actual_metrics = load_final_metrics(
        recovery_report,
        reimplementation_report
    )

    require_match(
        validation_report["actual_metrics"],
        actual_metrics,
        "Actual implementation metrics"
    )

    require_match(
        validation_report["expected_metrics"],
        recovery_report[
            "expected_implementation_metrics"
        ],
        "Expected implementation metrics"
    )

    for status_key, result_key in [
        (
            "performance_validation_status",
            "performance_validation"
        ),
        (
            "resource_validation_status",
            "resource_validation"
        ),
        (
            "reproducibility_status",
            "reproducibility_validation"
        ),
        (
            "improvement_retention_status",
            "improvement_retention"
        )
    ]:

        require_match(
            validation_report[status_key],
            validation_report[result_key]["status"],
            status_key
        )

    expected_pass = (
        validation_report[
            "requirement_validation_status"
        ] == "PASS"

        and validation_report[
            "performance_validation_status"
        ] == "PASS"

        and validation_report[
            "resource_validation_status"
        ] == "PASS"

        and validation_report[
            "reproducibility_status"
        ] == "PASSED"

        and validation_report[
            "improvement_retention_status"
        ] in [
            "RETAINED",
            "NOT_APPLICABLE"
        ]
    )

    require_match(
        validation_report["validation_passed"],
        expected_pass,
        "Implementation validation verdict"
    )

    require_match(
        validation_report[
            "implementation_validation_status"
        ] == "PASSED",
        expected_pass,
        "Overall implementation validation status"
    )

    return True


# ==================================================
# ACCEPTANCE DECISION ENGINE
# ==================================================


def evaluate_acceptance(
    selection_status,
    user_confirmed,
    recovery_status,
    rtl_status,
    reimplementation_status,
    synthesis_status,
    route_status,
    interface_status,
    implementation_status,
    requirement_status,
    performance_status,
    resource_status,
    reproducibility_status,
    improvement_status,
    report_consistency_status,
    selection_method="MANUAL_CLI",
    automatic_selection_authorized=False
):

    reasons = []

    if report_consistency_status != "PASSED":

        return {
            "status": "INCOMPLETE",
            "reasons": [
                "Verification report consistency "
                "could not be established."
            ]
        }

    if (
        selection_status in [
            "NO_CONFIGURATIONS_AVAILABLE",
            "SKIPPED_BY_USER",
            "NO_AUTOMATIC_SELECTION_AVAILABLE"
        ]
        and user_confirmed is False
    ):

        return {
            "status": "SKIPPED",
            "reasons": [
                "No configuration was confirmed "
                "for final verification."
            ]
        }

    manual_selection = (
        selection_method == "MANUAL_CLI"
        and automatic_selection_authorized is False
        and user_confirmed is True
    )
    automatic_selection = (
        selection_method == "AUTOMATIC_PRIMARY_RECOMMENDATION"
        and automatic_selection_authorized is True
        and user_confirmed is False
    )

    if (
        selection_status != "SELECTION_CONFIRMED"
        or not (manual_selection or automatic_selection)
    ):

        return {
            "status": "INCOMPLETE",
            "reasons": [
                "Configuration selection "
                "could not be confirmed."
            ]
        }

    # Explicit functional failures.

    for label, status in [
        ("RTL functional verification", rtl_status),
        ("Post-synthesis verification", synthesis_status),
        ("Post-route verification", route_status)
    ]:

        if status == "FAIL":

            reasons.append(
                f"{label} failed."
            )

    # Explicit implementation failures.

    for label, status in [
        ("Configuration recovery", recovery_status),
        ("FPGA reimplementation", reimplementation_status),
        ("Netlist interface comparison", interface_status),
        ("Implementation validation", implementation_status),
        ("Requirement validation", requirement_status),
        ("Performance validation", performance_status),
        ("Resource validation", resource_status),
        ("Implementation reproducibility", reproducibility_status)
    ]:

        if status in ["FAIL", "FAILED"]:

            reasons.append(
                f"{label} failed."
            )

    if improvement_status == "NOT_FULLY_RETAINED":

        reasons.append(
            "Expected improvements over the "
            "baseline were not fully retained."
        )

    if reasons:

        return {
            "status": "REJECTED",
            "reasons": reasons
        }

    # Mandatory verification requirements.

    mandatory_checks = [
        (
            "Configuration recovery",
            recovery_status,
            "COMPLETED"
        ),
        (
            "RTL functional verification",
            rtl_status,
            "PASS"
        ),
        (
            "Final FPGA reimplementation",
            reimplementation_status,
            "COMPLETED"
        ),
        (
            "Netlist interface comparison",
            interface_status,
            "PASSED"
        ),
        (
            "Implementation validation",
            implementation_status,
            "PASSED"
        ),
        (
            "Requirement validation",
            requirement_status,
            "PASS"
        ),
        (
            "Performance validation",
            performance_status,
            "PASS"
        ),
        (
            "Resource validation",
            resource_status,
            "PASS"
        ),
        (
            "Implementation reproducibility",
            reproducibility_status,
            "PASSED"
        )
    ]

    for label, actual, expected in mandatory_checks:

        if actual != expected:

            reasons.append(
                f"{label} is incomplete: {actual}."
            )

    if improvement_status not in [
        "RETAINED",
        "NOT_APPLICABLE"
    ]:

        reasons.append(
            "Baseline improvement retention "
            "could not be established."
        )

    if reasons:

        return {
            "status": "INCOMPLETE",
            "reasons": reasons
        }

    # Distinguish unsupported simulations from
    # inconclusive or unsuccessful verification.

    for label, status in [
        ("Post-synthesis verification", synthesis_status),
        ("Post-route verification", route_status)
    ]:

        if status not in ["PASS", "UNSUPPORTED"]:

            reasons.append(
                f"{label} remains inconclusive: "
                f"{status}."
            )

    if reasons:

        return {
            "status": "INCOMPLETE",
            "reasons": reasons
        }

    if (
        synthesis_status == "PASS"
        and route_status == "PASS"
    ):

        return {
            "status": "ACCEPTED",
            "reasons": [
                "All mandatory implementation "
                "validation checks passed.",
                "Both netlist functional "
                "simulations passed."
            ]
        }

    for label, status in [
        ("Post-synthesis", synthesis_status),
        ("Post-route", route_status)
    ]:

        if status == "UNSUPPORTED":

            reasons.append(
                f"{label} functional verification "
                "is unsupported by the available "
                "simulation models."
            )

    return {
        "status": "CONDITIONALLY_ACCEPTED",
        "reasons": [
            "All mandatory implementation "
            "validation checks passed."
        ] + reasons
    }


# ==================================================
# CREATE FINAL ACCEPTANCE REPORT
# ==================================================


def determine_final_acceptance(
    selection_report=None,
    recovery_report=None,
    rtl_report=None,
    reimplementation_report=None,
    post_report=None,
    validation_report=None
):

    if selection_report is None:

        selection_report = (
            load_latest_selection_report()
        )

    source = selection_report

    report = {
        "project": "FPGA Optimization Platform",

        "stage": "2.10.7",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": source[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": source[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": source.get(
            "selected_candidate_id"
        ),

        "reimplementation_id": None,

        "target": deepcopy(source["target"]),

        "analysis_only": source["analysis_only"],

        "optimisation_objective": source[
            "optimisation_objective"
        ],

        "selection_status": source[
            "selection_status"
        ],

        "user_confirmed": source[
            "user_confirmed"
        ],

        "selection_method": source.get(
            "selection_method", "MANUAL_CLI"
        ),

        "automatic_selection_authorized": source.get(
            "automatic_selection_authorized", False
        ),

        "configuration_recovery_status":
            "NOT_PERFORMED",

        "rtl_verification_status":
            "NOT_PERFORMED",

        "reimplementation_status":
            "NOT_PERFORMED",

        "post_synthesis_verification_status":
            "NOT_PERFORMED",

        "post_route_verification_status":
            "NOT_PERFORMED",

        "post_implementation_verification_status":
            "NOT_PERFORMED",

        "netlist_interface_status":
            "NOT_PERFORMED",

        "implementation_validation_status":
            "NOT_PERFORMED",

        "requirement_validation_status":
            "NOT_PERFORMED",

        "performance_validation_status":
            "NOT_PERFORMED",

        "resource_validation_status":
            "NOT_PERFORMED",

        "reproducibility_status":
            "NOT_PERFORMED",

        "improvement_retention_status":
            "NOT_PERFORMED",

        "report_consistency_status":
            "NOT_PERFORMED",

        "final_acceptance_status":
            "NOT_STARTED",

        "acceptance_reasons": [],

        "unsupported_primitives": [],

        "source_report_timestamps": {
            "selection": source["generated_at"]
        },

        "accepted_configuration": None,

        "effective_parameters": None,

        "final_implementation_metrics": None,

        "acceptance_passed": False,

        "conditional_acceptance": False,

        "functional_equivalence_established": False,

        "full_timing_signoff": False,

        "post_route_timing_simulation_performed":
            False,

        "physical_hardware_validation_performed":
            False,

        "bitstream_generation_status":
            "NOT_PERFORMED",

        "deployment_ready": False,

        "deployment_blockers": [],

        "run_directory": str(
            get_run_directory(source)
        ),

        "limitations": [
            "Acceptance is limited to the "
            "available verification evidence.",

            "Testbench simulation does not "
            "establish formal functional equivalence.",

            "Post-route timing simulation "
            "is not performed.",

            "Estimated FPGA timing is not "
            "full timing signoff.",

            "Physical hardware validation "
            "is not performed.",

            "Final bitstream generation is "
            "outside this acceptance stage."
        ]
    }

    try:

        selection_valid = (
            validate_selection_report(
                selection_report
            )
        )

        if not selection_valid:

            report[
                "report_consistency_status"
            ] = "PASSED"

            return finalize_acceptance(report)

        # ------------------------------------------
        # Configuration recovery
        # ------------------------------------------

        if recovery_report is None:

            recovery_report = (
                load_latest_recovery_report()
            )

        validate_common_identity(
            source,
            recovery_report
        )

        recovery_valid = (
            validate_recovery_report(
                recovery_report
            )
        )

        report[
            "configuration_recovery_status"
        ] = recovery_report[
            "configuration_recovery_status"
        ]

        report["source_report_timestamps"][
            "recovery"
        ] = recovery_report["generated_at"]

        if not recovery_valid:

            report[
                "report_consistency_status"
            ] = "PASSED"

            return finalize_acceptance(report)

        report["effective_parameters"] = deepcopy(
            recovery_report["effective_parameters"]
        )

        # ------------------------------------------
        # RTL functional verification
        # ------------------------------------------

        if rtl_report is None:

            rtl_report = (
                load_latest_rtl_verification_report()
            )

        validate_common_identity(
            source,
            rtl_report
        )

        require_match(
            rtl_report[
                "source_recovery_generated_at"
            ],
            recovery_report["generated_at"],
            "RTL verification recovery timestamp"
        )

        report[
            "rtl_verification_status"
        ] = rtl_report[
            "rtl_verification_status"
        ]

        report["source_report_timestamps"][
            "rtl_verification"
        ] = rtl_report["generated_at"]

        if report[
            "rtl_verification_status"
        ] != "PASS":

            report[
                "report_consistency_status"
            ] = "PASSED"

            return finalize_acceptance(report)

        # ------------------------------------------
        # Final FPGA reimplementation
        # ------------------------------------------

        if reimplementation_report is None:

            reimplementation_report = (
                load_latest_reimplementation_report()
            )

        validate_common_identity(
            source,
            reimplementation_report
        )

        report["reimplementation_id"] = (
            reimplementation_report.get(
                "reimplementation_id"
            )
        )

        report["reimplementation_status"] = (
            reimplementation_report[
                "reimplementation_status"
            ]
        )

        report["source_report_timestamps"][
            "reimplementation"
        ] = reimplementation_report["generated_at"]

        handover_valid = (
            validate_reimplementation_handover(
                reimplementation_report,
                recovery_report,
                rtl_report
            )
        )

        if not handover_valid:

            report[
                "report_consistency_status"
            ] = "PASSED"

            return finalize_acceptance(report)

        validate_final_artifacts(
            reimplementation_report
        )

        # ------------------------------------------
        # Post-implementation verification
        # ------------------------------------------

        if post_report is None:

            post_report = (
                load_latest_post_implementation_report()
            )

        post_valid = (
            validate_post_implementation_report(
                post_report,
                reimplementation_report,
                rtl_report
            )
        )

        for key in [
            "post_synthesis_verification_status",
            "post_route_verification_status",
            "post_implementation_verification_status"
        ]:

            report[key] = post_report[key]

        report["netlist_interface_status"] = (
            post_report.get(
                "netlist_interface_comparison", {}
            ).get(
                "status",
                "NOT_PERFORMED"
            )
        )

        report["unsupported_primitives"] = (
            deepcopy(
                post_report.get(
                    "unsupported_primitives", []
                )
            )
        )

        report["source_report_timestamps"][
            "post_implementation_verification"
        ] = post_report["generated_at"]

        # A confirmed functional failure is enough
        # to reject the configuration.

        if post_valid and "FAIL" in [
            report[
                "post_synthesis_verification_status"
            ],
            report[
                "post_route_verification_status"
            ]
        ]:

            report[
                "report_consistency_status"
            ] = "PASSED"

            return finalize_acceptance(report)

        if not post_valid:

            report[
                "post_synthesis_verification_status"
            ] = "UNVERIFIED"

            report[
                "post_route_verification_status"
            ] = "UNVERIFIED"

        # ------------------------------------------
        # Performance and resource validation
        # ------------------------------------------

        if validation_report is None:

            validation_report = (
                load_latest_implementation_validation_report()
            )

        validation_valid = (
            validate_implementation_validation_report(
                validation_report,
                reimplementation_report,
                recovery_report
            )
        )

        if not validation_valid:

            raise ValueError(
                "Implementation validation handover "
                "could not be established."
            )

        for key in [
            "implementation_validation_status",
            "requirement_validation_status",
            "performance_validation_status",
            "resource_validation_status",
            "reproducibility_status",
            "improvement_retention_status"
        ]:

            report[key] = validation_report[key]

        report["final_implementation_metrics"] = (
            deepcopy(
                validation_report["actual_metrics"]
            )
        )

        report["source_report_timestamps"][
            "implementation_validation"
        ] = validation_report["generated_at"]

        report[
            "report_consistency_status"
        ] = "PASSED"

    except Exception as error:

        report[
            "report_consistency_status"
        ] = "FAILED"

        report["consistency_error"] = str(error)

        report["error_type"] = (
            type(error).__name__
        )

    report = finalize_acceptance(report)

    if report["final_acceptance_status"] in [
        "ACCEPTED",
        "CONDITIONALLY_ACCEPTED"
    ]:

        report["accepted_configuration"] = (
            deepcopy(
                recovery_report[
                    "reimplementation_configuration"
                ]
            )
        )

    return report


# ==================================================
# FINALIZE ACCEPTANCE AND DEPLOYMENT STATUS
# ==================================================


def finalize_acceptance(report):

    decision = evaluate_acceptance(
        selection_status=report[
            "selection_status"
        ],

        user_confirmed=report[
            "user_confirmed"
        ],

        recovery_status=report[
            "configuration_recovery_status"
        ],

        rtl_status=report[
            "rtl_verification_status"
        ],

        reimplementation_status=report[
            "reimplementation_status"
        ],

        synthesis_status=report[
            "post_synthesis_verification_status"
        ],

        route_status=report[
            "post_route_verification_status"
        ],

        interface_status=report[
            "netlist_interface_status"
        ],

        implementation_status=report[
            "implementation_validation_status"
        ],

        requirement_status=report[
            "requirement_validation_status"
        ],

        performance_status=report[
            "performance_validation_status"
        ],

        resource_status=report[
            "resource_validation_status"
        ],

        reproducibility_status=report[
            "reproducibility_status"
        ],

        improvement_status=report[
            "improvement_retention_status"
        ],

        report_consistency_status=report[
            "report_consistency_status"
        ],

        selection_method=report.get(
            "selection_method", "MANUAL_CLI"
        ),

        automatic_selection_authorized=report.get(
            "automatic_selection_authorized", False
        )
    )

    report["final_acceptance_status"] = (
        decision["status"]
    )

    report["acceptance_reasons"] = (
        decision["reasons"]
    )

    if report.get("consistency_error"):

        report["acceptance_reasons"].append(
            report["consistency_error"]
        )

    report["acceptance_passed"] = (
        decision["status"] == "ACCEPTED"
    )

    report["conditional_acceptance"] = (
        decision["status"]
        == "CONDITIONALLY_ACCEPTED"
    )

    blockers = []

    if report["analysis_only"]:

        blockers.append(
            "Implementation is analysis-only."
        )

    if decision["status"] != "ACCEPTED":

        blockers.append(
            "Unconditional configuration "
            "acceptance has not been established."
        )

    if not report["full_timing_signoff"]:

        blockers.append(
            "Full timing signoff is unavailable."
        )

    if not report[
        "post_route_timing_simulation_performed"
    ]:

        blockers.append(
            "Post-route timing simulation "
            "has not been performed."
        )

    if report[
        "bitstream_generation_status"
    ] != "SUCCESS":

        blockers.append(
            "Final bitstream has not been generated."
        )

    if not report[
        "physical_hardware_validation_performed"
    ]:

        blockers.append(
            "Physical hardware validation "
            "has not been performed."
        )

    report["deployment_blockers"] = blockers

    report["deployment_ready"] = False

    return report


# ==================================================
# PRINT FINAL ACCEPTANCE REPORT
# ==================================================


def print_final_acceptance_report(report):

    print("\n" + "=" * 60)

    print(
        "STAGE 2.10.7: FINAL CONFIGURATION ACCEPTANCE"
    )

    print("=" * 60)

    fields = {
        "Selected configuration":
            "selected_candidate_id",

        "Configuration selection":
            "selection_status",

        "Configuration recovery":
            "configuration_recovery_status",

        "RTL functional verification":
            "rtl_verification_status",

        "Final FPGA reimplementation":
            "reimplementation_status",

        "Post-synthesis verification":
            "post_synthesis_verification_status",

        "Post-route verification":
            "post_route_verification_status",

        "Netlist interface":
            "netlist_interface_status",

        "Implementation validation":
            "implementation_validation_status",

        "Requirement validation":
            "requirement_validation_status",

        "Performance validation":
            "performance_validation_status",

        "Resource validation":
            "resource_validation_status",

        "Reproducibility":
            "reproducibility_status",

        "Improvement retention":
            "improvement_retention_status",

        "Report consistency":
            "report_consistency_status",

        "Final acceptance":
            "final_acceptance_status",

        "Acceptance passed":
            "acceptance_passed",

        "Conditional acceptance":
            "conditional_acceptance",

        "Analysis only":
            "analysis_only",

        "Deployment ready":
            "deployment_ready"
    }

    for label, key in fields.items():

        print(
            f"{label}: {report[key]}"
        )

    print("\nAcceptance reasons:")

    for reason in report["acceptance_reasons"]:

        print(f"  - {reason}")

    if report["unsupported_primitives"]:

        print("\nUnsupported primitives:")

        for primitive in report[
            "unsupported_primitives"
        ]:

            print(f"  - {primitive}")

    metrics = report.get(
        "final_implementation_metrics"
    )

    if metrics:

        performance = metrics["performance"]

        print("\nFinal performance:")

        print(
            "  Target frequency: "
            f"{performance['target_frequency_mhz']} MHz"
        )

        print(
            "  Achieved Fmax: "
            f"{performance['achieved_fmax_mhz']} MHz"
        )

        print(
            "  Timing margin: "
            f"{performance['timing_margin_ns']} ns"
        )

    print("\nDeployment blockers:")

    for blocker in report["deployment_blockers"]:

        print(f"  - {blocker}")


# ==================================================
# SAVE FINAL ACCEPTANCE REPORT
# ==================================================


def save_final_acceptance_report(report):

    run_directory = get_run_directory(report)

    report_path = save_json(
        report,
        run_directory
        / "final_acceptance_report.json"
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
        / "latest_final_acceptance.json"
    )

    print(
        f"\nFinal acceptance report saved: "
        f"{report_path}"
    )

    return report_path


# ==================================================
# STANDALONE EXECUTION
# ==================================================


if __name__ == "__main__":

    pointer_path = (
        EXPLORATION_DIR
        / "latest_final_acceptance.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        report = determine_final_acceptance()

        print_final_acceptance_report(report)

        save_final_acceptance_report(report)

        if report["final_acceptance_status"] in [
            "REJECTED",
            "INCOMPLETE"
        ]:

            raise SystemExit(1)

    except KeyboardInterrupt:

        print(
            "\nFinal configuration acceptance "
            "cancelled."
        )

        raise SystemExit(130)

    except Exception as error:

        print(
            "\nFinal configuration acceptance "
            f"failed: {error}"
        )

        raise SystemExit(1)
