import json
from collections import Counter


def analyze_netlist(netlist_path):

    with open(netlist_path, "r", encoding="utf-8") as file:
        netlist = json.load(file)

    modules = netlist.get("modules", {})
    analysis = {}

    for module_name, module in modules.items():

        ports = module.get("ports", {})
        cells = module.get("cells", {})
        netnames = module.get("netnames", {})

        # Port analysis
        port_details = []

        for name, port in ports.items():

            port_details.append({
                "name": name,
                "direction": port["direction"],
                "width": len(port["bits"])
            })

        # Hardware cell classification
        cell_counts = Counter(
            cell["type"] for cell in cells.values()
        )

        # Register analysis
        registers = []
        total_ff_bits = 0

        for name, cell in cells.items():

            cell_type = cell["type"]

            if cell_type.startswith((
                "$dff", "$adff", "$sdff", "$aldff"
            )):

                width = len(
                    cell["connections"].get("Q", [])
                )

                registers.append({
                    "name": name,
                    "type": cell_type,
                    "width": width
                })

                total_ff_bits += width

        # Internal signal analysis
        signals = []

        for name, signal in netnames.items():

            signals.append({
                "name": name,
                "width": len(signal["bits"]),
                "bits": signal["bits"]
            })

        # Store cell connectivity
        connections = {}

        for name, cell in cells.items():

            connections[name] = {
                "type": cell["type"],
                "port_directions": cell.get(
                    "port_directions", {}
                ),
                "connections": cell.get(
                    "connections", {}
                )
            }

        # Store module information
        analysis[module_name] = {
            "ports": port_details,
            "parameters": module.get(
                "parameter_default_values", {}
            ),
            "total_cells": len(cells),
            "cell_counts": dict(cell_counts),
            "registers": registers,
            "total_ff_bits": total_ff_bits,
            "total_signals": len(netnames),
            "signals": signals,
            "connections": connections
        }

    return analysis


def print_netlist_report(analysis):

    print("\n" + "=" * 50)
    print("RTL STRUCTURAL ANALYSIS")
    print("=" * 50)

    print(f"\nTotal Modules: {len(analysis)}")

    for module_name, data in analysis.items():

        print(f"\nModule: {module_name}")

        print("\n--- PORTS ---")

        for port in data["ports"]:

            print(
                f"{port['name']} | "
                f"{port['direction']} | "
                f"{port['width']} bit(s)"
            )

        print("\n--- PARAMETERS ---")

        if data["parameters"]:

            for name, value in data["parameters"].items():
                print(f"{name}: {value}")

        else:
            print("No parameters detected.")

        print("\n--- HARDWARE CELLS ---")

        print(f"Total Cells: {data['total_cells']}")

        for cell_type, count in data["cell_counts"].items():

            print(f"{cell_type}: {count}")

        print("\n--- REGISTERS ---")

        print(f"Register Cells: {len(data['registers'])}")
        print(f"Flip-Flop Bits: {data['total_ff_bits']}")

        print("\n--- SIGNALS ---")

        print(f"Total Named Signals: {data['total_signals']}")

        for signal in data["signals"]:

            print(
                f"{signal['name']}: "
                f"{signal['width']} bit(s)"
            )


def analyze_synthesized_netlist(netlist_path):

    with open(netlist_path, "r", encoding="utf-8") as file:

        netlist = json.load(file)

    analysis = {}

    for module_name, module in netlist["modules"].items():

        cells = module.get("cells", {})

        cell_counts = Counter(
            cell["type"] for cell in cells.values()
        )

        sequential_cells = 0
        combinational_cells = 0
        other_cells = 0

        for cell_type, count in cell_counts.items():

            if cell_type.startswith((
                "$_DFF",
                "$_SDFF",
                "$_ADFF",
                "$_ALDFF",
                "$_DLATCH",
                "$_SR",
                "$_FF_"
            )):

                sequential_cells += count

            elif cell_type in (
                "$_AND_",
                "$_OR_",
                "$_XOR_",
                "$_XNOR_",
                "$_NOT_",
                "$_NAND_",
                "$_NOR_",
                "$_MUX_",
                "$_ANDNOT_",
                "$_ORNOT_",
                "$_AOI3_",
                "$_OAI3_",
                "$_AOI4_",
                "$_OAI4_",
                "$_BUF_",
                "$_NMUX_"
            ):

                combinational_cells += count

            else:

                other_cells += count

        analysis[module_name] = {
            "total_cells": len(cells),
            "sequential_cells": sequential_cells,
            "combinational_cells": combinational_cells,
            "other_cells": other_cells,
            "cell_counts": dict(cell_counts)
        }

    return analysis


def print_synthesis_report(analysis):

    print("\n" + "=" * 50)
    print("GENERIC SYNTHESIS REPORT")
    print("=" * 50)

    for module_name, data in analysis.items():

        print(f"\nModule: {module_name}")

        print("\n--- HARDWARE STATISTICS ---")

        print(f"Total Cells: {data['total_cells']}")

        print(
            f"Sequential Cells: "
            f"{data['sequential_cells']}"
        )

        print(
            f"Combinational Cells: "
            f"{data['combinational_cells']}"
        )

        print(
            f"Other Cells: "
            f"{data['other_cells']}"
        )

        print("\n--- CELL DISTRIBUTION ---")

        for cell_type, count in sorted(
            data["cell_counts"].items()
        ):

            print(f"{cell_type}: {count}")