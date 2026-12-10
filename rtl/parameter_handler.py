import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"


def decode_parameter_value(raw_value):

    if type(raw_value) is int:

        return raw_value

    if isinstance(raw_value, str):

        if raw_value and all(
            bit in "01" for bit in raw_value
        ):

            return int(raw_value, 2)

    return None


def detect_parameters(netlist_path, top_module):

    netlist_path = Path(netlist_path)

    if not netlist_path.is_file():

        raise FileNotFoundError(
            f"RTL netlist not found: {netlist_path}"
        )

    with open(
        netlist_path, "r", encoding="utf-8"
    ) as file:

        netlist = json.load(file)

    modules = netlist.get("modules", {})

    if top_module not in modules:

        raise ValueError(
            f"Top module not found: {top_module}"
        )

    module = modules[top_module]

    raw_parameters = module.get(
        "parameter_default_values", {}
    )

    detected_parameters = {}

    for name, raw_value in raw_parameters.items():

        decoded_value = decode_parameter_value(
            raw_value
        )

        supported_name = bool(
            re.fullmatch(
                r"[a-zA-Z_][a-zA-Z0-9_$]*",
                name
            )
        )

        detected_parameters[name] = {

            "name": name,

            "raw_default_value": raw_value,

            "decoded_unsigned_value": decoded_value,

            "integer_override_supported": (
                decoded_value is not None
                and supported_name
            )
        }

    return {
        "top_module": top_module,

        "total_parameters": len(
            detected_parameters
        ),

        "parameters": detected_parameters
    }


def validate_parameter_value(name, value):

    if type(value) is not int:

        raise ValueError(
            f"Parameter {name} must be an integer."
        )

    if not 0 <= value <= 2147483647:

        raise ValueError(
            f"Parameter {name} must be between "
            "0 and 2147483647."
        )


def validate_parameter_overrides(
    detected_parameters,
    overrides
):

    available = detected_parameters["parameters"]

    validated = {}

    for name, value in overrides.items():

        if name not in available:

            raise ValueError(
                f"Unknown RTL parameter: {name}"
            )

        if not available[name][
            "integer_override_supported"
        ]:

            raise ValueError(
                f"Unsupported parameter: {name}"
            )

        validate_parameter_value(name, value)

        validated[name] = value

    return validated


def validate_exploration_ranges(
    detected_parameters,
    exploration_ranges
):

    validated_ranges = {}

    for name, values in exploration_ranges.items():

        if not isinstance(values, list) or not values:

            raise ValueError(
                f"Empty or invalid exploration range: {name}"
            )

        unique_values = []

        for value in values:

            validate_parameter_overrides(
                detected_parameters,
                {name: value}
            )

            if value not in unique_values:

                unique_values.append(value)

        validated_ranges[name] = unique_values

    return validated_ranges


def build_parameter_override_command(
    top_module,
    validated_overrides
):

    if not re.fullmatch(
        r"[a-zA-Z_][a-zA-Z0-9_$]*",
        top_module
    ):

        raise ValueError(
            "Invalid top module name."
        )

    if not validated_overrides:

        return ""

    command_parts = ["chparam"]

    for name, value in validated_overrides.items():

        if not re.fullmatch(
            r"[a-zA-Z_][a-zA-Z0-9_$]*",
            name
        ):

            raise ValueError(
                f"Invalid parameter name: {name}"
            )

        validate_parameter_value(name, value)

        command_parts.extend([
            "-set",
            name,
            str(value)
        ])

    command_parts.append(top_module)

    return " ".join(command_parts)


def print_parameter_report(results):

    print("\n" + "=" * 60)
    print("RTL PARAMETER ANALYSIS")
    print("=" * 60)

    print(
        f"\nTop module: {results['top_module']}"
    )

    print(
        f"Total parameters: "
        f"{results['total_parameters']}"
    )

    if not results["parameters"]:

        print(
            "\nNo configurable parameters detected."
        )

        return

    for name, parameter in results[
        "parameters"
    ].items():

        print(f"\nParameter: {name}")

        print(
            f"Raw default value: "
            f"{parameter['raw_default_value']}"
        )

        print(
            f"Decoded unsigned value: "
            f"{parameter['decoded_unsigned_value']}"
        )

        print(
            f"Integer override supported: "
            f"{parameter['integer_override_supported']}"
        )


def save_parameter_report(results):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = (
        OUTPUT_DIR / "rtl_parameter_report.json"
    )

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:

        json.dump(results, file, indent=4)

    print(
        f"\nParameter report saved: {report_path}"
    )

    return report_path


if __name__ == "__main__":

    netlist_path = OUTPUT_DIR / "rtl_netlist.json"

    configuration_path = (
        OUTPUT_DIR / "fpga_configuration.json"
    )

    with open(
        configuration_path, "r", encoding="utf-8"
    ) as file:

        configuration = json.load(file)

    top_module = configuration["design"]["top_module"]

    results = detect_parameters(
        netlist_path,
        top_module
    )

    print_parameter_report(results)

    save_parameter_report(results)