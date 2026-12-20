
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone
from copy import deepcopy


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


def load_json(file_path):

    file_path = Path(file_path)

    if not file_path.is_file():

        raise FileNotFoundError(
            f"Required report not found: {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:

        return json.load(file)


def load_latest_optimization_report():

    pointer_path = (
        EXPLORATION_DIR
        / "latest_optimization_report.json"
    )

    pointer = load_json(pointer_path)

    report = load_json(pointer["report_path"])

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if pointer[key] != report[key]:

            raise ValueError(
                f"Optimization report mismatch: {key}"
            )

    return report


def validate_selection_source(report):

    if report.get("optimization_report_status") != "COMPLETED":

        raise ValueError(
            "Optimization reporting has not completed."
        )

    if report.get("report_consistency_status") != "PASSED":

        raise ValueError(
            "Optimization report consistency validation failed."
        )

    handover = report["verification_handover"]

    if handover.get("primary_selection") != report.get(
        "primary_selection"
    ):

        raise ValueError(
            "Primary selection differs between optimization "
            "report and verification handover."
        )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id"
    ]:

        if handover[key] != report[key]:

            raise ValueError(
                f"Verification handover mismatch: {key}"
            )

    options = handover["verification_options"]

    if not isinstance(options, list):

        raise ValueError(
            "Invalid verification options."
        )

    if len(options) != handover["verification_option_count"]:

        raise ValueError(
            "Verification option count mismatch."
        )

    candidate_ids = [
        option["candidate_id"]
        for option in options
    ]

    if any(
        not isinstance(candidate_id, str) or not candidate_id
        for candidate_id in candidate_ids
    ):

        raise ValueError("Invalid verification candidate identity.")

    if len(candidate_ids) != len(set(candidate_ids)):

        raise ValueError(
            "Duplicate candidate IDs detected."
        )

    for option in options:

        if not isinstance(option.get("group_id"), str) or not option[
            "group_id"
        ]:

            raise ValueError("Invalid verification comparison group.")

        if option.get("verification_status") != "PENDING":

            raise ValueError(
                "Invalid verification option status."
            )

        if option.get("user_confirmation_required") is not True:

            raise ValueError(
                "Verification option requires user confirmation."
            )

        if option["configuration_type"] != "BASELINE":

            if not option.get("configuration_report"):

                raise ValueError(
                    "Candidate configuration report is missing."
                )

    if options:

        if handover["handover_status"] != "READY_FOR_USER_SELECTION":

            raise ValueError(
                "Verification handover is not ready."
            )

    elif handover.get("handover_status") != "NO_VERIFICATION_CANDIDATES":

        raise ValueError(
            "Empty verification options have an inconsistent handover status."
        )

    return True


def get_selection_options(report):

    validate_selection_source(report)

    return deepcopy(
        report["verification_handover"]["verification_options"]
    )


def get_automatic_primary_option(report):

    validate_selection_source(report)

    selection = report.get("primary_selection")
    handover = report.get("verification_handover")
    options = handover["verification_options"]

    if not isinstance(selection, dict):
        raise ValueError("Primary selection record is malformed.")

    status = selection.get("selection_status")

    if status in {"USER_SELECTION_REQUIRED", "NO_SELECTION_AVAILABLE"}:
        if any(selection.get(key) is not None for key in (
            "selected_group_id",
            "selected_candidate_id",
            "selected_recommendation_type"
        )):
            raise ValueError(
                "No-selection recommendation contains a candidate identity."
            )

        if selection.get("user_confirmation_required") is not (
            status == "USER_SELECTION_REQUIRED"
        ):
            raise ValueError("No-selection recommendation flags are inconsistent.")

        if selection.get("verification_required") is not (
            status == "USER_SELECTION_REQUIRED"
        ):
            raise ValueError("No-selection verification flags are inconsistent.")

        if status == "NO_SELECTION_AVAILABLE" and options:
            raise ValueError(
                "Recommendation reports no selection but supplies options."
            )

        if status == "USER_SELECTION_REQUIRED" and not options:
            raise ValueError(
                "Recommendation requires user selection but has no options."
            )

        return None

    if status != "PROVISIONAL_SELECTION_AVAILABLE":
        raise ValueError(f"Unsupported primary selection status: {status!r}")

    candidate_id = selection.get("selected_candidate_id")
    group_id = selection.get("selected_group_id")
    recommendation_type = selection.get("selected_recommendation_type")

    if not all(isinstance(value, str) and value for value in (
        candidate_id, group_id, recommendation_type
    )):
        raise ValueError("Primary selection identity is incomplete.")

    if selection.get("user_confirmation_required") is not True:
        raise ValueError("Primary selection confirmation flag is inconsistent.")

    if selection.get("verification_required") is not True:
        raise ValueError("Primary selection verification is not required.")

    groups = report.get("comparison_groups")
    if not isinstance(groups, list):
        raise ValueError("Recommendation comparison groups are malformed.")

    matching_groups = [group for group in groups if group.get("group_id") == group_id]
    if len(matching_groups) != 1:
        raise ValueError("Primary comparison group is missing or duplicated.")

    group_recommendation = matching_groups[0].get("primary_recommendation")
    if not isinstance(group_recommendation, dict):
        raise ValueError("Primary comparison group has no primary recommendation.")

    if (
        group_recommendation.get("candidate_id") != candidate_id
        or group_recommendation.get("recommendation_type") != recommendation_type
    ):
        raise ValueError("Primary selection differs from its group recommendation.")

    matching_options = [
        option for option in options
        if option.get("candidate_id") == candidate_id
        and option.get("group_id") == group_id
    ]
    if len(matching_options) != 1:
        raise ValueError(
            "Primary candidate does not have exactly one matching verification option."
        )

    option = matching_options[0]
    option_matches = {
        "candidate_id": "candidate_id",
        "recommendation_type": "recommendation_type",
        "configuration_type": "configuration_type",
        "effective_parameters": "effective_parameters",
        "rtl_parameters_changed": "rtl_parameters_changed",
        "expected_raw_metrics": "raw_metrics",
        "verification_requirements": "verification_requirements"
    }
    for option_key, recommendation_key in option_matches.items():
        if option.get(option_key) != group_recommendation.get(recommendation_key):
            raise ValueError(
                f"Primary option configuration mismatch: {option_key}"
            )

    return deepcopy(option)


def validate_selection_provenance(selection_report):

    method_present = "selection_method" in selection_report
    authorization_present = (
        "automatic_selection_authorized" in selection_report
    )

    if method_present != authorization_present:
        raise ValueError("Selection provenance fields are incomplete.")

    # Reports produced before this field was introduced remain valid
    # when they follow the original manual confirmation contract.
    if not method_present:
        method = "MANUAL_CLI"
        authorized = False
    else:
        method = selection_report["selection_method"]
        authorized = selection_report[
            "automatic_selection_authorized"
        ]

    if type(authorized) is not bool:
        raise ValueError("Selection authorization is not boolean.")

    status = selection_report.get("selection_status")
    confirmed = selection_report.get("user_confirmed")

    if method == "MANUAL_CLI":
        if authorized is not False:
            raise ValueError("Manual selection cannot carry automatic authorization.")

        if status == "SELECTION_CONFIRMED" and confirmed is not True:
            raise ValueError("Manual selection lacks candidate confirmation.")

        if status != "SELECTION_CONFIRMED" and confirmed is not False:
            raise ValueError("Unselected manual report has invalid confirmation.")

        return method

    if method == "AUTOMATIC_PRIMARY_RECOMMENDATION":
        if authorized is not True:
            raise ValueError("Automatic selection was not authorized.")

        if confirmed is not False:
            raise ValueError(
                "Automatic rule authorization must not be recorded as "
                "manual candidate confirmation."
            )

        if status not in {
            "SELECTION_CONFIRMED",
            "NO_AUTOMATIC_SELECTION_AVAILABLE"
        }:
            raise ValueError("Invalid automatic selection status.")

        return method

    raise ValueError(f"Unknown selection method: {method!r}")


def print_selection_options(options, primary_selection):

    print("\n" + "=" * 60)

    print("STAGE 2.10.1: CONFIGURATION SELECTION")

    print("=" * 60)

    if not options:

        print("\nNo configurations available for verification.")

        return

    primary_id = primary_selection.get(
        "selected_candidate_id"
    )

    for index, option in enumerate(options, start=1):

        candidate_id = option["candidate_id"]

        recommended = (
            " [PRIMARY RECOMMENDATION]"
            if candidate_id == primary_id
            else ""
        )

        print(
            f"\n{index}. {candidate_id}{recommended}"
        )

        print(
            f"   Configuration type: "
            f"{option['configuration_type']}"
        )

        print(
            f"   Recommendation type: "
            f"{option['recommendation_type']}"
        )

        print(
            f"   Comparison group: "
            f"{option['group_id']}"
        )

        print(
            f"   RTL parameters: "
            f"{option['effective_parameters']}"
        )

        metrics = option.get(
            "expected_raw_metrics", {}
        )

        fmax = metrics.get("achieved_fmax_mhz")

        if fmax is not None:

            print(
                f"   Expected Fmax: {fmax:.3f} MHz"
            )

        else:

            print("   Expected Fmax: Not available")

        if option.get("rtl_parameters_changed"):

            print(
                "   Warning: RTL parameters differ "
                "from the baseline."
            )

            print(
                "   Functionality or interfaces may differ."
            )

        print(
            "   Verification status: PENDING"
        )

    print("\n0. Skip final configuration verification")

    print(
        "\nAll recommendations are provisional."
    )


def get_user_selection(options):

    while True:

        choice = input(
            "\nSelect configuration number: "
        ).strip()

        try:

            selected_number = int(choice)

        except ValueError:

            print("Please enter a valid number.")

            continue

        if selected_number == 0:

            return None

        if not 1 <= selected_number <= len(options):

            print("Invalid configuration number.")

            continue

        selected_option = deepcopy(
            options[selected_number - 1]
        )

        print(
            f"\nSelected configuration: "
            f"{selected_option['candidate_id']}"
        )

        if selected_option.get("rtl_parameters_changed"):

            print(
                "Warning: This configuration may have "
                "different functional behaviour."
            )

        while True:

            confirmation = input(
                "Confirm configuration selection? (y/N): "
            ).strip().lower()

            if confirmation in ["y", "yes"]:

                return selected_option

            if confirmation in ["", "n", "no"]:

                print("Selection not confirmed.")

                break

            print("Please enter y or n.")


def select_configuration(
    optimization_report=None,
    automatic_selection_authorized=False
):

    if type(automatic_selection_authorized) is not bool:
        raise ValueError("Automatic selection authorization must be boolean.")

    if optimization_report is None:

        optimization_report = (
            load_latest_optimization_report()
        )

    options = get_selection_options(
        optimization_report
    )

    primary_selection = optimization_report[
        "primary_selection"
    ]

    if not automatic_selection_authorized:
        print_selection_options(options, primary_selection)

    selection_report = {

        "project": (
            "Intelligent FPGA Design Analysis "
            "and Optimisation Platform"
        ),

        "stage": "2.10.1",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": optimization_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": optimization_report[
            "baseline_snapshot_id"
        ],

        "target": deepcopy(
            optimization_report["target"]
        ),

        "optimisation_objective": optimization_report[
            "optimisation_objective"
        ],

        "analysis_only": optimization_report[
            "analysis_only"
        ],

        "primary_selection": deepcopy(
            primary_selection
        ),

        "available_configuration_count": len(options),

        "available_configuration_ids": [
            option["candidate_id"]
            for option in options
        ],

        "selected_candidate_id": None,

        "selected_configuration": None,

        "selection_method": (
            "AUTOMATIC_PRIMARY_RECOMMENDATION"
            if automatic_selection_authorized else "MANUAL_CLI"
        ),

        "automatic_selection_authorized": (
            automatic_selection_authorized
        ),

        "user_confirmed": False,

        "selection_status": "NOT_STARTED",

        "configuration_recovery_status": "NOT_PERFORMED",

        "rtl_verification_status": "NOT_PERFORMED",

        "reimplementation_status": "NOT_PERFORMED",

        "post_implementation_verification_status": (
            "NOT_PERFORMED"
        ),

        "final_acceptance_status": "NOT_PERFORMED",

        "deployment_ready": False,

        "run_directory": optimization_report[
            "run_directory"
        ]
    }

    if automatic_selection_authorized:

        selected_option = get_automatic_primary_option(
            optimization_report
        )

        if selected_option is None:

            selection_report["selection_status"] = (
                "NO_AUTOMATIC_SELECTION_AVAILABLE"
            )

            return selection_report

        selection_report.update({
            "selected_candidate_id": selected_option["candidate_id"],
            "selected_configuration": selected_option,
            "selection_status": "SELECTION_CONFIRMED"
        })

        return selection_report

    if not options:

        selection_report["selection_status"] = (
            "NO_CONFIGURATIONS_AVAILABLE"
        )

        return selection_report

    selected_option = get_user_selection(options)

    if selected_option is None:

        selection_report["selection_status"] = (
            "SKIPPED_BY_USER"
        )

        return selection_report

    selection_report.update({

        "selected_candidate_id": selected_option[
            "candidate_id"
        ],

        "selected_configuration": selected_option,

        "user_confirmed": True,

        "selection_status": "SELECTION_CONFIRMED"
    })

    return selection_report


def print_selection_report(report):

    print("\n" + "=" * 60)

    print("CONFIGURATION SELECTION REPORT")

    print("=" * 60)

    print(
        f"\nAvailable configurations: "
        f"{report['available_configuration_count']}"
    )

    print(
        f"Selection status: "
        f"{report['selection_status']}"
    )

    print(
        f"Selected configuration: "
        f"{report['selected_candidate_id']}"
    )

    print(
        f"User confirmation: "
        f"{report['user_confirmed']}"
    )

    print(
        f"Selection method: "
        f"{report.get('selection_method', 'LEGACY_MANUAL_CLI')}"
    )

    print(
        "Automatic selection authorized: "
        f"{report.get('automatic_selection_authorized', False)}"
    )

    print(
        f"Configuration recovery: "
        f"{report['configuration_recovery_status']}"
    )

    print(
        f"Final acceptance: "
        f"{report['final_acceptance_status']}"
    )

    print(
        f"Deployment ready: "
        f"{report['deployment_ready']}"
    )


def save_selection_report(report):

    run_directory = Path(
        report["run_directory"]
    ).resolve()

    runs_root = (
        EXPLORATION_DIR / "runs"
    ).resolve()

    if runs_root not in run_directory.parents:

        raise ValueError(
            "Invalid exploration run directory."
        )

    if not run_directory.is_dir():

        raise FileNotFoundError(
            "Exploration run directory does not exist."
        )

    report_path = (
        run_directory
        / "configuration_selection_report.json"
    )

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=4)

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "report_path": str(report_path),

        "selected_candidate_id": report[
            "selected_candidate_id"
        ],

        "selection_status": report[
            "selection_status"
        ],

        "selection_method": report[
            "selection_method"
        ],

        "automatic_selection_authorized": report[
            "automatic_selection_authorized"
        ]
    }

    pointer_path = (
        EXPLORATION_DIR
        / "latest_configuration_selection.json"
    )

    with open(
        pointer_path, "w", encoding="utf-8"
    ) as file:

        json.dump(pointer, file, indent=4)

    print(
        f"\nConfiguration selection report saved: "
        f"{report_path}"
    )

    return str(report_path)


if __name__ == "__main__":

    argument_parser = argparse.ArgumentParser()
    argument_parser.add_argument(
        "--automatic-selection-authorized",
        action="store_true",
        help="Select only the recommendation engine's primary option."
    )
    arguments = argument_parser.parse_args()

    pointer_path = (
        EXPLORATION_DIR
        / "latest_configuration_selection.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        selection_report = select_configuration(
            automatic_selection_authorized=(
                arguments.automatic_selection_authorized
            )
        )

        print_selection_report(
            selection_report
        )

        save_selection_report(
            selection_report
        )

    except KeyboardInterrupt:

        print("\nConfiguration selection cancelled.")

        raise SystemExit(130)

    except Exception as error:

        print(
            f"\nConfiguration selection failed: {error}"
        )

        raise SystemExit(1)
