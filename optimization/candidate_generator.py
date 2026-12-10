import json
import hashlib

from pathlib import Path
from copy import deepcopy
from itertools import product


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "exploration"

BASELINE_DIR = PROJECT_ROOT / "outputs" / "baseline"


# Maximum candidate generation safety limit

MAX_GENERATED_CANDIDATES = 100000


def load_baseline_configuration():

    pointer_path = BASELINE_DIR / "latest_baseline.json"

    if not pointer_path.is_file():

        raise FileNotFoundError(
            "No baseline snapshot found. Run main.py first."
        )

    with open(
        pointer_path,
        "r",
        encoding="utf-8"
    ) as file:

        baseline_pointer = json.load(file)

    configuration_path = Path(
        baseline_pointer["configuration_report"]
    )

    if not configuration_path.is_file():

        raise FileNotFoundError(
            "Baseline configuration report not found."
        )

    with open(
        configuration_path,
        "r",
        encoding="utf-8"
    ) as file:

        configuration = json.load(file)

    return {
        "snapshot_id": baseline_pointer["snapshot_id"],
        "configuration": configuration
    }


def load_detected_parameters():

    report_path = (
        PROJECT_ROOT
        / "outputs"
        / "rtl_parameter_report.json"
    )

    if not report_path.is_file():

        raise FileNotFoundError(
            "RTL parameter report not found. Run main.py first."
        )

    with open(
        report_path,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def get_parameter_defaults(parameter_report):

    defaults = {}

    for name, details in parameter_report[
        "parameters"
    ].items():

        if details["integer_override_supported"]:

            defaults[name] = details[
                "decoded_unsigned_value"
            ]

    return defaults


def get_effective_parameters(
    configuration,
    parameter_defaults
):

    effective_parameters = deepcopy(
        parameter_defaults
    )

    effective_parameters.update(
        configuration["rtl_parameters"]["overrides"]
    )

    return effective_parameters


def generate_parameter_combinations(
    configuration,
    parameter_defaults
):

    baseline_overrides = deepcopy(
        configuration["rtl_parameters"]["overrides"]
    )

    exploration_ranges = configuration[
        "rtl_parameters"
    ]["exploration_ranges"]

    # No parameter exploration requested

    if not exploration_ranges:

        return [baseline_overrides]

    parameter_names = sorted(
        exploration_ranges.keys()
    )

    parameter_values = []

    combination_count = 1

    for name in parameter_names:

        if name not in parameter_defaults:

            raise ValueError(
                f"Unsupported exploration parameter: {name}"
            )

        values = exploration_ranges[name]

        if not isinstance(values, list) or not values:

            raise ValueError(
                f"Invalid exploration range for {name}."
            )

        unique_values = []

        for value in values:

            if type(value) is not int:

                raise ValueError(
                    f"Non-integer parameter value for {name}."
                )

            if not 0 <= value <= 2147483647:

                raise ValueError(
                    f"Parameter value out of range: {name}"
                )

            if value not in unique_values:

                unique_values.append(value)

        parameter_values.append(unique_values)

        combination_count *= len(unique_values)

        if combination_count > MAX_GENERATED_CANDIDATES:

            raise ValueError(
                "Parameter search space is too large. "
                "Reduce the exploration ranges."
            )

    combinations = []

    for values in product(*parameter_values):

        overrides = deepcopy(
            baseline_overrides
        )

        for name, value in zip(
            parameter_names,
            values
        ):

            overrides[name] = value

        combinations.append(overrides)

    return combinations


def generate_mapping_options(configuration):

    capabilities = configuration["capabilities"]

    advanced = configuration["advanced"]

    # DSP mapping options

    if capabilities["dsp_supported"]:

        dsp_options = [
            "Auto",
            "Disabled"
        ]

    else:

        dsp_options = [
            advanced["dsp_mapping"]
        ]

    # BRAM mapping options

    if capabilities["bram_supported"]:

        bram_options = [
            "Auto",
            "Disabled"
        ]

    else:

        bram_options = [
            advanced["bram_mapping"]
        ]

    mapping_options = []

    for dsp, bram in product(
        dsp_options,
        bram_options
    ):

        mapping_options.append({
            "dsp_mapping": dsp,
            "bram_mapping": bram
        })

    return mapping_options


def get_configuration_signature(
    configuration,
    parameter_defaults
):

    signature_data = {

        "target": configuration["target"],

        "design": configuration["design"],

        "requirements": configuration["requirements"],

        "constraints": configuration["constraints"],

        "effective_parameters": get_effective_parameters(
            configuration,
            parameter_defaults
        ),

        "advanced": configuration["advanced"]
    }

    serialized = json.dumps(
        signature_data,
        sort_keys=True,
        separators=(",", ":")
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


def identify_configuration_changes(
    baseline_configuration,
    candidate_configuration,
    parameter_defaults
):

    changes = []

    baseline_parameters = get_effective_parameters(
        baseline_configuration,
        parameter_defaults
    )

    candidate_parameters = get_effective_parameters(
        candidate_configuration,
        parameter_defaults
    )

    # RTL parameter changes

    parameter_names = sorted(
        set(baseline_parameters)
        | set(candidate_parameters)
    )

    for name in parameter_names:

        baseline_value = baseline_parameters.get(name)

        candidate_value = candidate_parameters.get(name)

        if baseline_value != candidate_value:

            changes.append({

                "category": "RTL_PARAMETER",

                "parameter": name,

                "baseline_value": baseline_value,

                "candidate_value": candidate_value
            })

    # Mapping configuration changes

    for setting in [
        "dsp_mapping",
        "bram_mapping"
    ]:

        baseline_value = baseline_configuration[
            "advanced"
        ][setting]

        candidate_value = candidate_configuration[
            "advanced"
        ][setting]

        if baseline_value != candidate_value:

            changes.append({

                "category": "SYNTHESIS_MAPPING",

                "parameter": setting,

                "baseline_value": baseline_value,

                "candidate_value": candidate_value
            })

    return changes


def validate_fixed_configuration(
    baseline_configuration,
    candidate_configuration
):

    fixed_sections = [

        "target",

        "design",

        "requirements",

        "constraints",

        "capabilities",

        "toolchain"
    ]

    for section in fixed_sections:

        if (
            baseline_configuration[section]
            != candidate_configuration[section]
        ):

            raise ValueError(
                f"Candidate modified fixed section: {section}"
            )

    allowed_advanced_changes = {

        "dsp_mapping",

        "bram_mapping"
    }

    for setting, value in baseline_configuration[
        "advanced"
    ].items():

        if setting in allowed_advanced_changes:

            continue

        if candidate_configuration[
            "advanced"
        ][setting] != value:

            raise ValueError(
                f"Candidate modified fixed setting: {setting}"
            )

    if (
        baseline_configuration["rtl_parameters"][
            "exploration_ranges"
        ]
        != candidate_configuration["rtl_parameters"][
            "exploration_ranges"
        ]
    ):

        raise ValueError(
            "Candidate modified the exploration ranges."
        )


def generate_candidates(
    baseline_configuration,
    parameter_report,
    baseline_snapshot_id=None
):

    if parameter_report["top_module"] != (
        baseline_configuration["design"]["top_module"]
    ):

        raise ValueError(
            "RTL parameter report does not match "
            "the baseline top module."
        )

    parameter_defaults = get_parameter_defaults(
        parameter_report
    )

    parameter_combinations = (
        generate_parameter_combinations(
            baseline_configuration,
            parameter_defaults
        )
    )

    mapping_options = generate_mapping_options(
        baseline_configuration
    )

    theoretical_combinations = (

        len(parameter_combinations)

        * len(mapping_options)
    )

    if theoretical_combinations > MAX_GENERATED_CANDIDATES:

        raise ValueError(
            "Candidate search space is too large. "
            "Reduce the exploration ranges."
        )

    baseline_signature = get_configuration_signature(
        baseline_configuration,
        parameter_defaults
    )

    seen_signatures = {
        baseline_signature
    }

    candidates = []

    excluded_baseline_count = 0

    excluded_duplicate_count = 0

    for overrides in parameter_combinations:

        for mapping in mapping_options:

            # Preserve original baseline configuration

            candidate_configuration = deepcopy(
                baseline_configuration
            )

            # Apply RTL parameter overrides

            candidate_configuration[
                "rtl_parameters"
            ]["overrides"] = deepcopy(overrides)

            # Apply mapping options

            candidate_configuration[
                "advanced"
            ]["dsp_mapping"] = mapping["dsp_mapping"]

            candidate_configuration[
                "advanced"
            ]["bram_mapping"] = mapping["bram_mapping"]

            # Ensure fixed requirements are preserved

            validate_fixed_configuration(
                baseline_configuration,
                candidate_configuration
            )

            # Generate configuration signature

            signature = get_configuration_signature(
                candidate_configuration,
                parameter_defaults
            )

            # Exclude baseline-equivalent configurations

            if signature == baseline_signature:

                excluded_baseline_count += 1

                continue

            # Exclude duplicate configurations

            if signature in seen_signatures:

                excluded_duplicate_count += 1

                continue

            seen_signatures.add(signature)

            changes = identify_configuration_changes(
                baseline_configuration,
                candidate_configuration,
                parameter_defaults
            )

            parameter_changed = any(

                change["category"] == "RTL_PARAMETER"

                for change in changes
            )

            candidate_id = (
                f"CANDIDATE_{len(candidates) + 1:05d}"
            )

            candidate = {

                "candidate_id": candidate_id,

                "baseline_snapshot_id": (
                    baseline_snapshot_id
                ),

                "configuration_signature": signature,

                "configuration": candidate_configuration,

                "effective_parameters": (
                    get_effective_parameters(
                        candidate_configuration,
                        parameter_defaults
                    )
                ),

                "configuration_changes": changes,

                "total_changes": len(changes),

                "rtl_parameters_changed": (
                    parameter_changed
                ),

                "functional_verification_status": (
                    "UNVERIFIED"
                ),

                "implementation_status": "PENDING"
            }

            candidates.append(candidate)

    return {

        "baseline_snapshot_id": baseline_snapshot_id,

        "target": deepcopy(
            baseline_configuration["target"]
        ),

        "optimisation_objective": (
            baseline_configuration["requirements"][
                "optimisation_objective"
            ]
        ),

        "parameter_defaults": parameter_defaults,

        "parameter_exploration_ranges": deepcopy(
            baseline_configuration["rtl_parameters"][
                "exploration_ranges"
            ]
        ),

        "parameter_combinations": len(
            parameter_combinations
        ),

        "mapping_combinations": len(
            mapping_options
        ),

        "theoretical_combinations": (
            theoretical_combinations
        ),

        "excluded_baseline_configurations": (
            excluded_baseline_count
        ),

        "excluded_duplicate_configurations": (
            excluded_duplicate_count
        ),

        "total_candidates": len(candidates),

        "maximum_iterations": (
            baseline_configuration["advanced"][
                "max_iterations"
            ]
        ),

        "exploration_strategy": (
            baseline_configuration["advanced"][
                "exploration_strategy"
            ]
        ),

        "candidates": candidates,

        "generation_status": "COMPLETED"
    }


def print_candidate_report(results):

    print("\n" + "=" * 60)

    print("CANDIDATE CONFIGURATION GENERATION")

    print("=" * 60)

    print(
        f"\nBaseline snapshot: "
        f"{results['baseline_snapshot_id']}"
    )

    print(
        f"Target FPGA: "
        f"{results['target']['device']}"
    )

    print(
        f"Optimisation objective: "
        f"{results['optimisation_objective']}"
    )

    print(
        f"\nParameter combinations: "
        f"{results['parameter_combinations']}"
    )

    print(
        f"Mapping combinations: "
        f"{results['mapping_combinations']}"
    )

    print(
        f"Theoretical combinations: "
        f"{results['theoretical_combinations']}"
    )

    print(
        f"Excluded baseline configurations: "
        f"{results['excluded_baseline_configurations']}"
    )

    print(
        f"Excluded duplicate configurations: "
        f"{results['excluded_duplicate_configurations']}"
    )

    print(
        f"Total generated candidates: "
        f"{results['total_candidates']}"
    )

    print(
        f"Maximum implementation iterations: "
        f"{results['maximum_iterations']}"
    )

    print(
        f"Exploration strategy: "
        f"{results['exploration_strategy']}"
    )

    if not results["candidates"]:

        print("\nNo alternative configurations generated.")

        return

    print("\n--- GENERATED CANDIDATES ---")

    # Limit terminal output for large search spaces

    display_limit = 20

    for candidate in results["candidates"][:display_limit]:

        print("\n" + "-" * 50)

        print(
            f"Candidate ID: "
            f"{candidate['candidate_id']}"
        )

        print(
            f"Total changes: "
            f"{candidate['total_changes']}"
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
        results["total_candidates"] - display_limit
    )

    if remaining > 0:

        print(
            f"\nAdditional candidates in JSON report: "
            f"{remaining}"
        )

    print("\nCandidate generation completed successfully.")


def save_candidate_report(results):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = (
        OUTPUT_DIR / "candidate_configurations.json"
    )

    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            results,
            file,
            indent=4
        )

    print(
        f"\nCandidate configuration report saved: "
        f"{report_path}"
    )

    return str(report_path)


if __name__ == "__main__":

    baseline = load_baseline_configuration()

    parameter_report = load_detected_parameters()

    results = generate_candidates(

        baseline_configuration=baseline[
            "configuration"
        ],

        parameter_report=parameter_report,

        baseline_snapshot_id=baseline[
            "snapshot_id"
        ]
    )

    print_candidate_report(results)

    save_candidate_report(results)