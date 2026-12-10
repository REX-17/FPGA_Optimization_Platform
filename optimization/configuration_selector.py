
import json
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

    if len(candidate_ids) != len(set(candidate_ids)):

        raise ValueError(
            "Duplicate candidate IDs detected."
        )

    for option in options:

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

    return True


def get_selection_options(report):

    validate_selection_source(report)

    return deepcopy(
        report["verification_handover"]["verification_options"]
    )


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


def select_configuration(optimization_report=None):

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

    print_selection_options(
        options,
        primary_selection
    )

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

    pointer_path = (
        EXPLORATION_DIR
        / "latest_configuration_selection.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        selection_report = select_configuration()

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
