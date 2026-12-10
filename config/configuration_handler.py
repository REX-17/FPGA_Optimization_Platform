import json
import math
import re
from pathlib import Path

from config.device_registry import DeviceRegistry


def select_option(prompt, options, default=None):

    while True:

        print(f"\n{prompt}")

        for index, option in enumerate(options, start=1):
            suffix = " (Default)" if option == default else ""
            print(f"{index}. {option}{suffix}")

        choice = input("Select option: ").strip()

        if not choice and default is not None:
            return default

        if choice.isdigit():

            index = int(choice) - 1

            if 0 <= index < len(options):
                return options[index]

        print("Invalid selection. Please try again.")


def get_number(prompt, minimum, maximum=None,
               default=None, integer=False):

    while True:

        suffix = f" [Default: {default}]" if default is not None else ""

        value = input(f"{prompt}{suffix}: ").strip()

        if not value and default is not None:
            return default

        try:

            number = int(value) if integer else float(value)

            if not math.isfinite(number):
                raise ValueError

            if number < minimum:
                raise ValueError

            if maximum is not None and number > maximum:
                raise ValueError

            return number

        except ValueError:

            print("Invalid numerical value. Please try again.")


def get_yes_no(prompt, default=False):

    default_text = "Y/n" if default else "y/N"

    while True:

        value = input(f"{prompt} [{default_text}]: ").strip().lower()

        if not value:
            return default

        if value in ["y", "yes"]:
            return True

        if value in ["n", "no"]:
            return False

        print("Please enter yes or no.")


def get_constraint_file(extension):

    while True:

        value = input(
            f"\nEnter constraint file path ({extension}) "
            "(press Enter to skip): "
        ).strip().strip('"')

        if not value:
            return None

        path = Path(value).resolve()

        if not path.is_file():
            print("Constraint file not found.")
            continue

        if path.suffix.lower() != extension:
            print(f"Expected a {extension} constraint file.")
            continue

        if path.stat().st_size == 0:
            print("Constraint file is empty.")
            continue

        return str(path)


def get_parameter_overrides():

    parameters = {}

    print("\nEnter RTL parameter overrides.")
    print("Example: DATA_WIDTH=16")
    print("Press Enter when finished.")

    while True:

        entry = input("Parameter: ").strip()

        if not entry:
            break

        try:

            name, value = entry.split("=", 1)

            name = name.strip()
            value = int(value.strip())

            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_$]*", name):
                raise ValueError

            parameters[name] = value

        except ValueError:

            print("Invalid format. Use PARAMETER=INTEGER.")

    return parameters


def get_parameter_ranges():

    ranges = {}

    print("\nEnter parameters authorised for exploration.")
    print("Example: DATA_WIDTH=8,16,32")
    print("Press Enter when finished.")

    while True:

        entry = input("Exploration values: ").strip()

        if not entry:
            break

        try:

            name, values = entry.split("=", 1)

            name = name.strip()

            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_$]*", name):
                raise ValueError

            values = list(dict.fromkeys(
                int(value.strip())
                for value in values.split(",")
            ))

            if not values:
                raise ValueError

            ranges[name] = values

        except ValueError:

            print("Invalid format. Use PARAMETER=VALUE1,VALUE2.")

    return ranges


def get_resource_limits(capabilities):

    resources = ["LUT", "FF"]

    if capabilities["dsp_supported"]:
        resources.append("DSP")

    if capabilities["bram_supported"]:
        resources.append("BRAM")

    limits = {
        resource: 100.0
        for resource in resources
    }

    if get_yes_no("\nConfigure resource utilisation limits?"):

        for resource in resources:

            limits[resource] = get_number(
                f"Maximum {resource} utilisation (%)",
                minimum=0,
                maximum=100,
                default=100
            )

    return limits


def get_advanced_configuration(family, capabilities):

    advanced = {
        "package": None,
        "speed_grade": None,
        "synthesis_strategy": "Default",
        "dsp_mapping": (
            "Auto" if capabilities["dsp_supported"]
            else "Unsupported"
        ),
        "bram_mapping": (
            "Auto" if capabilities["bram_supported"]
            else "Unsupported"
        ),
        "pnr_effort": "Standard",
        "max_iterations": 20,
        "exploration_strategy": "Quick",
        "placement_seed": 1
    }

    if not get_yes_no("\nModify advanced configurations?"):
        return advanced

    package = input(
        "\nFPGA package (press Enter to use tool default): "
    ).strip()

    if package:
        advanced["package"] = package

    if family == "ECP5":

        advanced["speed_grade"] = select_option(
            "Select FPGA speed grade:",
            ["Tool default", "6", "7", "8"],
            default="Tool default"
        )

        if advanced["speed_grade"] == "Tool default":
            advanced["speed_grade"] = None

    if capabilities["dsp_supported"]:

        advanced["dsp_mapping"] = select_option(
            "DSP mapping:",
            ["Auto", "Disabled"],
            default="Auto"
        )

    if capabilities["bram_supported"]:

        advanced["bram_mapping"] = select_option(
            "BRAM mapping:",
            ["Auto", "Disabled"],
            default="Auto"
        )

    advanced["max_iterations"] = get_number(
        "\nMaximum optimisation iterations",
        minimum=1,
        default=20,
        integer=True
    )

    advanced["exploration_strategy"] = select_option(
        "Exploration strategy:",
        ["Quick", "Exhaustive"],
        default="Quick"
    )

    advanced["placement_seed"] = get_number(
        "\nPlacement seed",
        minimum=1,
        maximum=2147483647,
        default=1,
        integer=True
    )

    return advanced


def get_fpga_configuration():

    registry = DeviceRegistry()

    print("\n" + "=" * 60)
    print("FPGA IMPLEMENTATION CONFIGURATION")
    print("=" * 60)

    # Mandatory configurations

    family = select_option(
        "Select FPGA family:",
        registry.get_families()
    )

    device = select_option(
        "Select FPGA device:",
        registry.get_devices(family)
    )

    profile = registry.get_device_profile(family, device)

    capabilities = profile["capabilities"]
    toolchain = profile["toolchain"]

    if not registry.is_validated(family, device):

        print(
            "\nWarning: This device has not yet been "
            "implementation-tested by our platform."
        )

    target_frequency = get_number(
        "\nTarget clock frequency (MHz)",
        minimum=0.001
    )

    objective = select_option(
        "Select optimisation objective:",
        ["Performance", "Area", "Balanced"]
    )

    # Optional configurations

    print("\n--- OPTIONAL CONFIGURATIONS ---")

    resource_limits = get_resource_limits(capabilities)

    parameter_overrides = {}

    if get_yes_no("\nOverride RTL parameter values?"):
        parameter_overrides = get_parameter_overrides()

    parameter_ranges = {}

    if get_yes_no("\nEnable RTL parameter exploration?"):
        parameter_ranges = get_parameter_ranges()

    constraint_file = get_constraint_file(
        toolchain["constraint_extension"]
    )

    # Advanced configurations

    print("\n--- ADVANCED CONFIGURATIONS ---")

    advanced = get_advanced_configuration(
        family,
        capabilities
    )

    configuration = {
        "target": {
            "family": family,
            "device": device,
            "device_flag": capabilities["device_flag"],
            "validated": capabilities["validated"]
        },
        "toolchain": toolchain,
        "capabilities": capabilities,
        "requirements": {
            "target_frequency_mhz": target_frequency,
            "target_period_ns": 1000 / target_frequency,
            "optimisation_objective": objective,
            "resource_limits_percent": resource_limits
        },
        "rtl_parameters": {
            "overrides": parameter_overrides,
            "exploration_ranges": parameter_ranges
        },
        "constraints": {
            "file": constraint_file,
            "analysis_only": constraint_file is None
        },
        "advanced": advanced
    }

    return configuration


def print_configuration(configuration):

    print("\n" + "=" * 60)
    print("FPGA CONFIGURATION SUMMARY")
    print("=" * 60)

    print(json.dumps(configuration, indent=4))

def save_configuration(configuration):

    project_root = Path(__file__).resolve().parent.parent

    output_dir = project_root / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / "fpga_configuration.json"

    with open(output_path, "w", encoding="utf-8") as file:

        json.dump(configuration, file, indent=4)

    print(f"\nFPGA configuration saved: {output_path}")

    return output_path


if __name__ == "__main__":

    configuration = get_fpga_configuration()

    print_configuration(configuration)

    print("\nConfiguration collected successfully.")