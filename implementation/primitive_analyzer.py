import json
from pathlib import Path
from collections import Counter


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "implementation"


def load_netlist(netlist_path):

    netlist_path = Path(netlist_path)

    if not netlist_path.is_file():

        raise FileNotFoundError(
            f"Netlist not found: {netlist_path}"
        )

    with open(netlist_path, "r", encoding="utf-8") as file:

        return json.load(file)


def get_module_cells(netlist, module_name):

    modules = netlist.get("modules", {})

    if module_name not in modules:

        raise ValueError(
            f"Module not found: {module_name}"
        )

    return modules[module_name].get("cells", {})


def parameter_enabled(value):

    if isinstance(value, int):

        return value != 0

    if isinstance(value, str):

        value = value.strip()

        if value and all(bit in "01" for bit in value):

            return int(value, 2) != 0

    raise ValueError(
        f"Invalid binary parameter: {value}"
    )


def classify_primitive(cell_type, family):

    if family == "iCE40":

        if cell_type == "SB_LUT4":

            return "LUT"

        if cell_type.startswith("SB_DFF"):

            return "FF"

        if cell_type == "SB_MAC16":

            return "DSP"

        if cell_type.startswith("SB_RAM40_4K"):

            return "BRAM"

        if cell_type == "SB_CARRY":

            return "CARRY"

        if cell_type in [
            "SB_IO",
            "SB_GB_IO",
            "SB_IO_OD"
        ]:

            return "IO"

    elif family == "ECP5":

        if cell_type == "LUT4":

            return "LUT"

        if cell_type == "TRELLIS_FF":

            return "FF"

        if cell_type in [
            "MULT18X18D",
            "ALU54B"
        ]:

            return "DSP"

        if cell_type in [
            "DP16KD",
            "PDPW16KD"
        ]:

            return "BRAM"

        if cell_type == "CCU2C":

            return "CARRY"

        if cell_type == "TRELLIS_IO":

            return "IO"

    else:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    return "OTHER"


def analyze_mapped_primitives(
    mapped_netlist_path,
    top_module,
    family
):

    netlist = load_netlist(mapped_netlist_path)

    cells = get_module_cells(netlist, top_module)

    cell_counts = Counter(
        cell["type"]
        for cell in cells.values()
    )

    resource_counts = {
        "LUT": 0,
        "FF": 0,
        "DSP": 0,
        "BRAM": 0,
        "CARRY": 0,
        "IO": 0,
        "OTHER": 0
    }

    other_cell_types = {}

    for cell_type, count in cell_counts.items():

        category = classify_primitive(
            cell_type,
            family
        )

        resource_counts[category] += count

        if category == "OTHER":

            other_cell_types[cell_type] = count

    return {
        "source_netlist": str(
            Path(mapped_netlist_path).resolve()
        ),
        "top_module": top_module,
        "total_mapped_cells": len(cells),
        "resource_counts": resource_counts,
        "cell_type_counts": dict(cell_counts),
        "other_cell_types": other_cell_types
    }


def analyze_routed_primitives(
    routed_netlist_path,
    family
):

    netlist = load_netlist(routed_netlist_path)

    modules = netlist.get("modules", {})

    if "top" in modules:

        routed_module = "top"

    elif len(modules) == 1:

        routed_module = next(iter(modules))

    else:

        raise ValueError(
            "Unable to identify routed top module."
        )

    cells = get_module_cells(
        netlist,
        routed_module
    )

    cell_counts = Counter(
        cell["type"]
        for cell in cells.values()
    )

    if family == "iCE40":

        packed_logic_cells = 0

        enabled_flip_flops = 0

        enabled_carry_units = 0

        ff_and_carry_enabled = 0

        ff_only_enabled = 0

        carry_only_enabled = 0

        neither_enabled = 0

        for cell in cells.values():

            if cell["type"] != "ICESTORM_LC":

                continue

            packed_logic_cells += 1

            parameters = cell.get("parameters", {})

            ff_enabled = parameter_enabled(
                parameters["DFF_ENABLE"]
            )

            carry_enabled = parameter_enabled(
                parameters["CARRY_ENABLE"]
            )

            if ff_enabled:

                enabled_flip_flops += 1

            if carry_enabled:

                enabled_carry_units += 1

            if ff_enabled and carry_enabled:

                ff_and_carry_enabled += 1

            elif ff_enabled:

                ff_only_enabled += 1

            elif carry_enabled:

                carry_only_enabled += 1

            else:

                neither_enabled += 1

        physical_resources = {
            "packed_logic_cells": packed_logic_cells,
            "enabled_flip_flops": enabled_flip_flops,
            "enabled_carry_units": enabled_carry_units,
            "ff_and_carry_enabled": ff_and_carry_enabled,
            "ff_only_enabled": ff_only_enabled,
            "carry_only_enabled": carry_only_enabled,
            "neither_enabled": neither_enabled,
            "dsp_blocks": cell_counts.get(
                "SB_MAC16", 0
            ),
            "bram_blocks": cell_counts.get(
                "ICESTORM_RAM", 0
            ),
            "io_blocks": cell_counts.get(
                "SB_IO", 0
            ),
            "global_buffers": cell_counts.get(
                "SB_GB", 0
            )
        }

    elif family == "ECP5":

        physical_resources = {
            "packed_combinational_cells": cell_counts.get(
                "TRELLIS_COMB", 0
            ),
            "flip_flops": cell_counts.get(
                "TRELLIS_FF", 0
            ),
            "multipliers": cell_counts.get(
                "MULT18X18D", 0
            ),
            "dsp_alu_blocks": cell_counts.get(
                "ALU54B", 0
            ),
            "bram_blocks": cell_counts.get(
                "DP16KD", 0
            ),
            "io_blocks": cell_counts.get(
                "TRELLIS_IO", 0
            )
        }

    else:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    return {
        "source_netlist": str(
            Path(routed_netlist_path).resolve()
        ),
        "routed_module": routed_module,
        "total_routed_cells": len(cells),
        "physical_resources": physical_resources,
        "cell_type_counts": dict(cell_counts)
    }


def analyze_primitives(
    mapped_netlist_path,
    routed_netlist_path,
    top_module,
    family
):

    mapped_results = analyze_mapped_primitives(
        mapped_netlist_path,
        top_module,
        family
    )

    routed_results = analyze_routed_primitives(
        routed_netlist_path,
        family
    )

    return {
        "family": family,
        "top_module": top_module,
        "mapped_analysis": mapped_results,
        "routed_analysis": routed_results,
        "analysis_status": "COMPLETED"
    }


def print_primitive_report(results):

    print("\n" + "=" * 60)
    print("FPGA INDIVIDUAL RESOURCE ANALYSIS")
    print("=" * 60)

    print(f"\nFPGA family: {results['family']}")

    print(f"RTL top module: {results['top_module']}")

    mapped = results["mapped_analysis"]

    routed = results["routed_analysis"]

    print("\n--- MAPPED HARDWARE PRIMITIVES ---")

    print(
        f"Total mapped cells: "
        f"{mapped['total_mapped_cells']}"
    )

    for resource, count in mapped[
        "resource_counts"
    ].items():

        print(f"{resource}: {count}")

    print("\n--- MAPPED CELL TYPES ---")

    for cell_type, count in mapped[
        "cell_type_counts"
    ].items():

        print(f"{cell_type}: {count}")

    print("\n--- ROUTED PHYSICAL RESOURCES ---")

    print(
        f"Total routed cells: "
        f"{routed['total_routed_cells']}"
    )

    for resource, count in routed[
        "physical_resources"
    ].items():

        name = resource.replace("_", " ").title()

        print(f"{name}: {count}")

    print("\n--- ROUTED CELL TYPES ---")

    for cell_type, count in routed[
        "cell_type_counts"
    ].items():

        print(f"{cell_type}: {count}")

    if mapped["other_cell_types"]:

        print("\n--- OTHER MAPPED CELL TYPES ---")

        for cell_type, count in mapped[
            "other_cell_types"
        ].items():

            print(f"{cell_type}: {count}")

    print(
        "\nNote: Mapped primitive counts and packed "
        "physical resource counts are separate metrics."
    )


def save_primitive_report(results):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = (
        OUTPUT_DIR / "fpga_primitive_report.json"
    )

    with open(report_path, "w", encoding="utf-8") as file:

        json.dump(results, file, indent=4)

    print(f"\nPrimitive report saved: {report_path}")

    return report_path


if __name__ == "__main__":

    implementation_report_path = (
        OUTPUT_DIR / "fpga_implementation_report.json"
    )

    if not implementation_report_path.is_file():

        raise FileNotFoundError(
            "Implementation report not found. "
            "Run main.py first."
        )

    with open(
        implementation_report_path,
        "r",
        encoding="utf-8"
    ) as file:

        implementation_report = json.load(file)

    family = implementation_report["target"]["family"]

    top_module = implementation_report[
        "design"
    ]["top_module"]

    mapped_netlist_path = implementation_report[
        "synthesis_results"
    ]["mapped_netlist"]

    routed_netlist_path = implementation_report[
        "implementation_results"
    ]["routed_netlist"]

    results = analyze_primitives(
        mapped_netlist_path,
        routed_netlist_path,
        top_module,
        family
    )

    print_primitive_report(results)

    save_primitive_report(results)