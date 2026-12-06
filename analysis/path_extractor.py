from collections import defaultdict


def is_register(cell_type):

    return cell_type.startswith((
        "$dff",
        "$adff",
        "$sdff",
        "$aldff"
    ))


def is_combinational(cell_type):

    return cell_type in {
        "$add", "$sub", "$mul", "$div", "$mod",
        "$and", "$or", "$xor", "$xnor", "$not",
        "$logic_and", "$logic_or", "$logic_not",
        "$reduce_and", "$reduce_or", "$reduce_xor",
        "$reduce_xnor", "$reduce_bool",
        "$mux", "$pmux", "$bmux", "$demux",
        "$eq", "$ne", "$eqx", "$nex",
        "$lt", "$le", "$gt", "$ge",
        "$shl", "$shr", "$sshl", "$sshr",
        "$shift", "$shiftx",
        "$neg", "$pos", "$concat", "$slice",
        "$pow", "$divfloor", "$modfloor"
    }


def build_graph(module_data):

    connections = module_data["connections"]

    drivers = defaultdict(set)
    loads = defaultdict(set)

    for cell_name, cell in connections.items():

        cell_type = cell["type"]
        directions = cell["port_directions"]

        register = is_register(cell_type)

        # Do not traverse unsupported cells
        if not register and not is_combinational(cell_type):
            continue

        for port, bits in cell["connections"].items():

            direction = directions.get(port)

            # Registers: only Q output and D input
            if register:

                if direction == "output" and port != "Q":
                    continue

                if direction == "input" and port != "D":
                    continue

            for bit in bits:

                if not isinstance(bit, int):
                    continue

                if direction == "output":

                    drivers[bit].add(cell_name)

                elif direction == "input":

                    loads[bit].add(cell_name)

    graph = {
        name: set()
        for name in connections
    }

    for bit, source_cells in drivers.items():

        for source in source_cells:

            for destination in loads.get(bit, set()):

                graph[source].add(destination)

    return graph


def extract_paths(
    module_data,
    max_paths=10000,
    max_depth=500,
    max_steps=200000
):

    graph = build_graph(module_data)
    cells = module_data["connections"]

    registers = {
        name
        for name, cell in cells.items()
        if is_register(cell["type"])
    }

    unsupported_cells = [
        name
        for name, cell in cells.items()
        if not is_register(cell["type"])
        and not is_combinational(cell["type"])
    ]

    paths = []
    truncated = False
    loop_detected = False
    steps = 0

    def trace_path(start, current, path, visited):

        nonlocal truncated, loop_detected, steps

        steps += 1

        if len(paths) >= max_paths or steps > max_steps:

            truncated = True
            return

        # Stop at destination register
        if current in registers and len(path) > 1:

            paths.append({
                "start_ff": start,
                "end_ff": current,
                "logic_depth": len(path) - 2,
                "path_nodes": list(path)
            })

            return

        # Detect combinational loops
        if current in visited:

            loop_detected = True
            return

        # Limit traversal depth
        if len(path) - 1 > max_depth:

            truncated = True
            return

        visited = visited | {current}

        for next_cell in sorted(graph.get(current, [])):

            if len(paths) >= max_paths or steps >= max_steps:

                truncated = True
                break

            trace_path(
                start,
                next_cell,
                path + [next_cell],
                visited
            )

    for register in sorted(registers):

        if len(paths) >= max_paths or steps >= max_steps:

            truncated = True
            break

        trace_path(
            register,
            register,
            [register],
            set()
        )

    return {
        "paths": paths,
        "total_paths": len(paths),
        "truncated": truncated,
        "loop_detected": loop_detected,
        "unsupported_cells": unsupported_cells,
        "graph": {
            name: sorted(destinations)
            for name, destinations in graph.items()
        }
    }


def print_path_report(path_data):

    print("\n" + "=" * 50)
    print("HARDWARE PATH ANALYSIS")
    print("=" * 50)

    print(
        f"\nTotal Register-to-Register Data Paths: "
        f"{path_data['total_paths']}"
    )

    for index, path in enumerate(
        path_data["paths"][:10],
        start=1
    ):

        print(f"\nPath {index}:")

        print(f"Start Register: {path['start_ff']}")
        print(f"End Register: {path['end_ff']}")
        print(f"Logic Depth: {path['logic_depth']}")

        print(
            "Path: " +
            " -> ".join(path["path_nodes"])
        )

    if path_data["truncated"]:

        print("\nWarning: Path traversal limit reached.")

    if path_data["loop_detected"]:

        print("\nWarning: Possible combinational loop detected.")

    if path_data["unsupported_cells"]:

        print(
            "\nWarning: Some unsupported cells were "
            "excluded from path traversal."
        )

        print(
            f"Excluded Cells: "
            f"{len(path_data['unsupported_cells'])}"
        )