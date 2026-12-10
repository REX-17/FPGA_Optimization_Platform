import json

from pathlib import Path
from copy import deepcopy


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "exploration"


def load_candidate_report():

    report_path = (
        OUTPUT_DIR / "candidate_configurations.json"
    )

    if not report_path.is_file():

        raise FileNotFoundError(
            "Candidate configuration report not found. "
            "Run candidate_generator.py first."
        )

    with open(
        report_path,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def validate_exploration_settings(candidate_report):

    strategy = candidate_report[
        "exploration_strategy"
    ]

    maximum_iterations = candidate_report[
        "maximum_iterations"
    ]

    if strategy not in [
        "Quick",
        "Exhaustive"
    ]:

        raise ValueError(
            f"Unsupported exploration strategy: {strategy}"
        )

    if (
        type(maximum_iterations) is not int
        or maximum_iterations < 1
    ):

        raise ValueError(
            "Maximum iterations must be a positive integer."
        )

    candidates = candidate_report["candidates"]

    if candidate_report["total_candidates"] != len(candidates):

        raise ValueError(
            "Candidate count does not match the report."
        )

    candidate_ids = [
        candidate["candidate_id"]
        for candidate in candidates
    ]

    if len(candidate_ids) != len(set(candidate_ids)):

        raise ValueError(
            "Duplicate candidate IDs detected."
        )

    signatures = [
        candidate["configuration_signature"]
        for candidate in candidates
    ]

    if len(signatures) != len(set(signatures)):

        raise ValueError(
            "Duplicate candidate signatures detected."
        )

    return strategy, maximum_iterations


def get_candidate_features(candidate):

    features = set()

    # Effective RTL parameter values

    for name, value in candidate[
        "effective_parameters"
    ].items():

        features.add((
            "RTL_PARAMETER",
            name,
            value
        ))

    # FPGA synthesis mapping settings

    advanced = candidate[
        "configuration"
    ]["advanced"]

    for setting in [
        "dsp_mapping",
        "bram_mapping"
    ]:

        features.add((
            "SYNTHESIS_MAPPING",
            setting,
            advanced[setting]
        ))

    return features


def get_change_features(candidate):

    features = set()

    for change in candidate[
        "configuration_changes"
    ]:

        features.add((
            change["category"],
            change["parameter"],
            change["candidate_value"]
        ))

    return features


def calculate_candidate_distance(
    candidate_features,
    selected_features
):

    all_features = (
        candidate_features
        | selected_features
    )

    if not all_features:

        return 0.0

    common_features = (
        candidate_features
        & selected_features
    )

    similarity = (
        len(common_features)
        / len(all_features)
    )

    return 1.0 - similarity


def get_objective_priority(
    candidate,
    objective
):

    mapping_changes = [

        change

        for change in candidate[
            "configuration_changes"
        ]

        if change["category"] == "SYNTHESIS_MAPPING"
    ]

    priority = 0

    for change in mapping_changes:

        if objective == "Performance":

            if change["candidate_value"] == "Auto":

                priority += 1

        elif objective == "Area":

            if change["candidate_value"] == "Auto":

                priority += 1

    # Balanced exploration uses no mapping preference.

    return priority


def select_quick_candidates(
    candidates,
    maximum_iterations,
    objective
):

    if not candidates:

        return []

    selection_limit = min(
        maximum_iterations,
        len(candidates)
    )

    remaining = list(candidates)

    selected = []

    covered_changes = set()

    feature_cache = {

        candidate["candidate_id"]:
        get_candidate_features(candidate)

        for candidate in candidates
    }

    change_cache = {

        candidate["candidate_id"]:
        get_change_features(candidate)

        for candidate in candidates
    }

    # ==========================================
    # PHASE 1: INDIVIDUAL CONFIGURATION CHANGES
    # ==========================================

    single_change_candidates = [

        candidate

        for candidate in remaining

        if candidate["total_changes"] == 1
    ]

    single_change_candidates.sort(

        key=lambda candidate: (

            -get_objective_priority(
                candidate,
                objective
            ),

            candidate["candidate_id"]
        )
    )

    for candidate in single_change_candidates:

        if len(selected) >= selection_limit:

            break

        candidate_id = candidate["candidate_id"]

        selected.append({

            "candidate": candidate,

            "selection_reason": (
                "Individual configuration change"
            )
        })

        covered_changes.update(
            change_cache[candidate_id]
        )

        remaining.remove(candidate)

    # ==========================================
    # PHASE 2: DIVERSE CONFIGURATION COMBINATIONS
    # ==========================================

    while (
        len(selected) < selection_limit
        and remaining
    ):

        best_candidate = None

        best_score = None

        for candidate in remaining:

            candidate_id = candidate[
                "candidate_id"
            ]

            candidate_features = feature_cache[
                candidate_id
            ]

            candidate_changes = change_cache[
                candidate_id
            ]

            # Reward previously unexplored changes

            new_changes = len(
                candidate_changes
                - covered_changes
            )

            # Reward distance from selected candidates

            if selected:

                distances = []

                for item in selected:

                    selected_id = item[
                        "candidate"
                    ]["candidate_id"]

                    distance = (
                        calculate_candidate_distance(

                            candidate_features,

                            feature_cache[selected_id]
                        )
                    )

                    distances.append(distance)

                minimum_distance = min(distances)

            else:

                minimum_distance = 1.0

            objective_priority = (
                get_objective_priority(
                    candidate,
                    objective
                )
            )

            # Lexicographic heuristic ranking

            score = (

                new_changes,

                minimum_distance,

                objective_priority,

                -candidate["total_changes"]
            )

            if (
                best_score is None
                or score > best_score
            ):

                best_candidate = candidate

                best_score = score

        if best_candidate is None:

            break

        best_id = best_candidate[
            "candidate_id"
        ]

        selected.append({

            "candidate": best_candidate,

            "selection_reason": (
                "Configuration diversity and "
                "exploration coverage"
            )
        })

        covered_changes.update(
            change_cache[best_id]
        )

        remaining.remove(best_candidate)

    return selected


def select_exhaustive_candidates(
    candidates,
    maximum_iterations
):

    ordered_candidates = sorted(

        candidates,

        key=lambda candidate: (
            candidate["candidate_id"]
        )
    )

    selected = []

    for candidate in ordered_candidates[
        :maximum_iterations
    ]:

        selected.append({

            "candidate": candidate,

            "selection_reason": (
                "Systematic configuration enumeration"
            )
        })

    return selected


def create_exploration_plan(
    candidate_report
):

    strategy, maximum_iterations = (
        validate_exploration_settings(
            candidate_report
        )
    )

    candidates = candidate_report[
        "candidates"
    ]

    objective = candidate_report[
        "optimisation_objective"
    ]

    total_candidates = len(candidates)

    # ==========================================
    # SELECT EXPLORATION STRATEGY
    # ==========================================

    if strategy == "Quick":

        selection = select_quick_candidates(

            candidates,

            maximum_iterations,

            objective
        )

    else:

        selection = select_exhaustive_candidates(

            candidates,

            maximum_iterations
        )

    # ==========================================
    # PREPARE EXECUTION ORDER
    # ==========================================

    selected_candidates = []

    selected_ids = set()

    for iteration, item in enumerate(
        selection,
        start=1
    ):

        candidate = deepcopy(
            item["candidate"]
        )

        candidate["execution_order"] = iteration

        candidate["selection_reason"] = item[
            "selection_reason"
        ]

        candidate["selection_status"] = "SELECTED"

        candidate["implementation_status"] = (
            "PENDING"
        )

        selected_candidates.append(candidate)

        selected_ids.add(
            candidate["candidate_id"]
        )

    # ==========================================
    # IDENTIFY UNSELECTED CANDIDATES
    # ==========================================

    unselected_candidates = []

    for candidate in candidates:

        if candidate["candidate_id"] not in selected_ids:

            unselected_candidates.append({

                "candidate_id": candidate[
                    "candidate_id"
                ],

                "selection_status": "NOT_SELECTED",

                "reason": "Iteration budget limit"
            })

    selected_count = len(
        selected_candidates
    )

    unselected_count = len(
        unselected_candidates
    )

    # ==========================================
    # SEARCH SPACE COVERAGE
    # ==========================================

    if total_candidates > 0:

        coverage_percent = (

            selected_count
            / total_candidates

        ) * 100

    else:

        coverage_percent = 0.0

    if total_candidates == 0:

        coverage_status = "NO_CANDIDATES"

    elif selected_count == total_candidates:

        coverage_status = "FULL"

    else:

        coverage_status = "PARTIAL"

    # ==========================================
    # EXPLORATION PLAN
    # ==========================================

    return {

        "baseline_snapshot_id": candidate_report[
            "baseline_snapshot_id"
        ],

        "target": deepcopy(
            candidate_report["target"]
        ),

        "optimisation_objective": objective,

        "exploration_strategy": strategy,

        "maximum_iterations": maximum_iterations,

        "total_generated_candidates": (
            total_candidates
        ),

        "selected_candidate_count": (
            selected_count
        ),

        "unselected_candidate_count": (
            unselected_count
        ),

        "planned_iterations": selected_count,

        "remaining_iteration_budget": (

            maximum_iterations
            - selected_count
        ),

        "iteration_budget_limited": (

            selected_count
            < total_candidates
        ),

        "search_space_coverage_percent": (
            round(coverage_percent, 4)
        ),

        "coverage_status": coverage_status,

        "selected_candidates": (
            selected_candidates
        ),

        "unselected_candidates": (
            unselected_candidates
        ),

        "plan_status": "COMPLETED",

        "exploration_execution_status": (
            "NOT_STARTED"
        )
    }


def print_exploration_plan(plan):

    print("\n" + "=" * 60)

    print("FPGA DESIGN SPACE EXPLORATION PLAN")

    print("=" * 60)

    print(
        f"\nBaseline snapshot: "
        f"{plan['baseline_snapshot_id']}"
    )

    print(
        f"Target FPGA: "
        f"{plan['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{plan['optimisation_objective']}"
    )

    print(
        f"Exploration strategy: "
        f"{plan['exploration_strategy']}"
    )

    print(
        f"\nTotal generated candidates: "
        f"{plan['total_generated_candidates']}"
    )

    print(
        f"Maximum iterations: "
        f"{plan['maximum_iterations']}"
    )

    print(
        f"Selected candidates: "
        f"{plan['selected_candidate_count']}"
    )

    print(
        f"Unselected candidates: "
        f"{plan['unselected_candidate_count']}"
    )

    print(
        f"Planned iterations: "
        f"{plan['planned_iterations']}"
    )

    print(
        f"Remaining iteration budget: "
        f"{plan['remaining_iteration_budget']}"
    )

    print(
        f"Planned search space coverage: "
        f"{plan['search_space_coverage_percent']:.2f}%"
    )

    print(
        f"Coverage status: "
        f"{plan['coverage_status']}"
    )

    if plan["iteration_budget_limited"]:

        print(
            "\nWarning: The iteration budget does not "
            "permit evaluation of every candidate."
        )

    if not plan["selected_candidates"]:

        print("\nNo candidates available for exploration.")

        return

    print("\n--- PLANNED EXECUTION ORDER ---")

    display_limit = 20

    for candidate in plan[
        "selected_candidates"
    ][:display_limit]:

        print("\n" + "-" * 50)

        print(
            f"Iteration: "
            f"{candidate['execution_order']}"
        )

        print(
            f"Candidate ID: "
            f"{candidate['candidate_id']}"
        )

        print(
            f"Selection reason: "
            f"{candidate['selection_reason']}"
        )

        print(
            f"Effective RTL parameters: "
            f"{candidate['effective_parameters']}"
        )

        for change in candidate[
            "configuration_changes"
        ]:

            print(

                f"  {change['parameter']}: "

                f"{change['baseline_value']} -> "

                f"{change['candidate_value']}"
            )

        print(
            f"Implementation status: "
            f"{candidate['implementation_status']}"
        )

    remaining = (

        plan["selected_candidate_count"]

        - display_limit
    )

    if remaining > 0:

        print(
            f"\nAdditional selected candidates "
            f"in JSON report: {remaining}"
        )

    print("\nExploration planning completed successfully.")

    print("Candidate implementation has not started.")


def save_exploration_plan(plan):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = (
        OUTPUT_DIR / "exploration_plan.json"
    )

    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            plan,
            file,
            indent=4
        )

    print(
        f"\nExploration plan saved: "
        f"{report_path}"
    )

    return str(report_path)


if __name__ == "__main__":

    candidate_report = load_candidate_report()

    exploration_plan = create_exploration_plan(
        candidate_report
    )

    print_exploration_plan(
        exploration_plan
    )

    save_exploration_plan(
        exploration_plan
    )