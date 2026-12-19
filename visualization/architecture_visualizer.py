
from pathlib import Path
from collections import Counter, defaultdict

from graphviz import Digraph, escape


DEFAULT_CELL_LIMIT = 100

DEFAULT_EDGE_LIMIT = 500


COLORS = {
    "input": "#DBEAFE",
    "output": "#DCFCE7",
    "inout": "#E0E7FF",
    "register": "#FDE68A",
    "arithmetic": "#BFDBFE",
    "multiplexer": "#DDD6FE",
    "memory": "#FBCFE8",
    "logic": "#CCFBF1",
    "io": "#D1FAE5",
    "constant": "#E5E7EB",
    "other": "#F1F5F9"
}


def classify_cell(cell_type):

    name = str(cell_type).upper()

    if any(
        token in name
        for token in (
            "DFF", "SDFF", "ADFF",
            "TRELLIS_FF", "LATCH"
        )
    ):
        return "register"

    if any(
        token in name
        for token in (
            "RAM", "BRAM", "MEM",
            "DP16KD", "SP16KD"
        )
    ):
        return "memory"

    if any(
        token in name
        for token in (
            "MULT", "MUL", "DSP",
            "ADD", "SUB", "DIV",
            "ALU", "MAC"
        )
    ):
        return "arithmetic"

    if "MUX" in name:
        return "multiplexer"

    if any(
        token in name
        for token in (
            "TRELLIS_IO", "SB_IO",
            "IOBUF", "IBUF", "OBUF"
        )
    ):
        return "io"

    if any(
        token in name
        for token in (
            "LUT", "AND", "OR",
            "XOR", "NOT", "NAND",
            "NOR", "COMB", "ICESTORM_LC"
        )
    ):
        return "logic"

    return "other"


def shorten_name(name, limit=45):

    name = str(name)

    if len(name) <= limit:
        return name

    return "..." + name[-(limit - 3):]


def create_graph(title):

    graph = Digraph(
        name="hardware_architecture",
        format="svg"
    )

    graph.attr(
        rankdir="LR",
        bgcolor="white",
        label=escape(title),
        labelloc="t",
        fontsize="20",
        fontname="Arial",
        pad="0.3",
        nodesep="0.45",
        ranksep="0.8",
        splines="polyline"
    )

    graph.attr(
        "node",
        shape="box",
        style="rounded,filled",
        fontname="Arial",
        fontsize="11",
        color="#64748B",
        fontcolor="#0F172A",
        margin="0.15,0.10"
    )

    graph.attr(
        "edge",
        color="#64748B",
        fontname="Arial",
        fontsize="9",
        arrowsize="0.7"
    )

    return graph


def normalize_rtl_module(module):

    signal_map = {
        signal["name"]: signal.get("bits", [])
        for signal in module.get("signals", [])
    }

    ports = {}

    for port in module.get("ports", []):

        name = port["name"]

        ports[name] = {
            "direction": port.get("direction"),
            "bits": signal_map.get(name, []),
            "width": port.get("width")
        }

    cells = {}

    for name, cell in module.get(
        "connections", {}
    ).items():

        cells[name] = {
            "type": cell.get("type", "UNKNOWN"),
            "port_directions": cell.get(
                "port_directions", {}
            ),
            "connections": cell.get(
                "connections", {}
            )
        }

    return {
        "ports": ports,
        "cells": cells
    }


def normalize_fpga_module(module):

    ports = {}

    for name, port in module.get(
        "ports", {}
    ).items():

        ports[name] = {
            "direction": port.get("direction"),
            "bits": port.get("bits", []),
            "width": len(port.get("bits", []))
        }

    cells = {}

    for name, cell in module.get(
        "cells", {}
    ).items():

        cells[name] = {
            "type": cell.get("type", "UNKNOWN"),
            "port_directions": cell.get(
                "port_directions", {}
            ),
            "connections": cell.get(
                "connections", {}
            )
        }

    return {
        "ports": ports,
        "cells": cells
    }


def select_netlist_module(
    netlist,
    top_module
):

    modules = netlist.get("modules", {})

    if top_module in modules:
        return top_module, modules[top_module]

    if len(modules) == 1:

        name = next(iter(modules))

        return name, modules[name]

    marked_top = []

    for name, module in modules.items():

        value = module.get(
            "attributes", {}
        ).get("top")

        if value == 1 or value == "1":

            marked_top.append(name)

        elif isinstance(value, str):

            try:

                if int(value, 2) == 1:
                    marked_top.append(name)

            except ValueError:

                pass

    if len(marked_top) == 1:

        name = marked_top[0]

        return name, modules[name]

    raise ValueError(
        f"Unable to identify top module: {top_module}"
    )


def collect_connectivity(module):

    drivers = defaultdict(set)

    loads = defaultdict(set)

    nodes = {}

    warnings = []

    for index, (name, port) in enumerate(
        module["ports"].items()
    ):

        node_id = f"port_{index}"

        direction = port.get("direction")

        bits = port.get("bits", [])

        nodes[node_id] = {
            "name": name,
            "type": "PORT",
            "category": direction
            if direction in COLORS else "other",
            "width": port.get("width")
        }

        if not bits:

            warnings.append(
                f"No connectivity data for port: {name}"
            )

        for bit in bits:

            if direction in ("input", "inout"):

                drivers[bit].add(
                    (node_id, name)
                )

            if direction in ("output", "inout"):

                loads[bit].add(
                    (node_id, name)
                )

    for index, (name, cell) in enumerate(
        module["cells"].items()
    ):

        node_id = f"cell_{index}"

        cell_type = cell.get(
            "type", "UNKNOWN"
        )

        nodes[node_id] = {
            "name": name,
            "type": cell_type,
            "category": classify_cell(cell_type)
        }

        directions = cell.get(
            "port_directions", {}
        )

        for port_name, bits in cell.get(
            "connections", {}
        ).items():

            direction = directions.get(
                port_name
            )

            if not bits:
                continue

            if direction not in (
                "input", "output", "inout"
            ):

                warnings.append(
                    f"Unknown port direction: "
                    f"{name}.{port_name}"
                )

                continue

            for bit in bits:

                if direction in (
                    "output", "inout"
                ):

                    drivers[bit].add(
                        (node_id, port_name)
                    )

                if direction in (
                    "input", "inout"
                ):

                    loads[bit].add(
                        (node_id, port_name)
                    )

    for bit in ("0", "1", "x", "z"):

        if bit not in loads:
            continue

        node_id = f"constant_{bit}"

        nodes[node_id] = {
            "name": bit.upper(),
            "type": "CONSTANT",
            "category": "constant"
        }

        drivers[bit].add(
            (node_id, "value")
        )

    return nodes, drivers, loads, warnings


def collect_edges(
    drivers,
    loads,
    edge_limit
):

    edges = defaultdict(set)

    for bit, destinations in loads.items():

        sources = drivers.get(bit, set())

        for source in sorted(sources):

            for destination in sorted(
                destinations
            ):

                if source == destination:
                    continue

                key = (
                    source[0],
                    destination[0],
                    source[1],
                    destination[1]
                )

                edges[key].add(bit)

                if len(edges) > edge_limit:

                    return edges, True

    return edges, False


def create_detailed_graph(
    title,
    nodes,
    edges
):

    graph = create_graph(title)

    for node_id, node in nodes.items():

        category = node["category"]

        if node["type"] == "PORT":

            label = (
                f"{node['name']}\n"
                f"{category.upper()}"
            )

            if node.get("width") is not None:

                label += (
                    f"\n{node['width']} bit(s)"
                )

        elif node["type"] == "CONSTANT":

            label = f"Constant {node['name']}"

        else:

            label = (
                f"{node['type']}\n"
                f"{shorten_name(node['name'])}"
            )

        graph.node(
            node_id,
            label=escape(label),
            fillcolor=COLORS.get(
                category,
                COLORS["other"]
            ),
            tooltip=escape(node["name"])
        )

    for key, bits in edges.items():

        source, destination, src_port, dst_port = key

        label = (
            f"{src_port} -> {dst_port}"
        )

        if len(bits) > 1:

            label += f"\n{len(bits)} bits"

        graph.edge(
            source,
            destination,
            label=escape(label)
        )

    return graph


def create_summary_graph(
    title,
    module
):

    graph = create_graph(
        title + "\nCell composition summary"
    )

    counts = Counter(
        cell.get("type", "UNKNOWN")
        for cell in module["cells"].values()
    )

    graph.node(
        "design",
        label=escape(
            f"Design module\n"
            f"{len(module['cells'])} cells"
        ),
        fillcolor="#E2E8F0"
    )

    for index, (cell_type, count) in enumerate(
        counts.most_common()
    ):

        category = classify_cell(cell_type)

        node_id = f"group_{index}"

        graph.node(
            node_id,
            label=escape(
                f"{cell_type}\nCount: {count}"
            ),
            fillcolor=COLORS.get(
                category,
                COLORS["other"]
            )
        )

        graph.edge(
            "design",
            node_id,
            label="contains",
            arrowhead="none",
            style="dashed"
        )

    return graph


def render_architecture(
    module,
    title,
    output_path,
    cell_limit=DEFAULT_CELL_LIMIT,
    edge_limit=DEFAULT_EDGE_LIMIT
):

    if cell_limit < 1 or edge_limit < 1:

        raise ValueError(
            "Visualization limits must be positive."
        )

    output_path = Path(output_path)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    cell_count = len(module["cells"])

    port_count = len(module["ports"])

    warnings = []

    edge_count = None

    if cell_count + port_count > cell_limit:

        mode = "SUMMARY"

        graph = create_summary_graph(
            title,
            module
        )

        warnings.append(
            "Detailed diagram exceeds node limit."
        )

    else:

        nodes, drivers, loads, warnings = (
            collect_connectivity(module)
        )

        edges, exceeded = collect_edges(
            drivers,
            loads,
            edge_limit
        )

        if exceeded:

            mode = "SUMMARY"

            graph = create_summary_graph(
                title,
                module
            )

            warnings.append(
                "Detailed diagram exceeds edge limit."
            )

        else:

            mode = "DETAILED"

            edge_count = len(edges)

            graph = create_detailed_graph(
                title,
                nodes,
                edges
            )

    svg_data = graph.pipe(
        format="svg"
    )

    output_path.write_bytes(svg_data)

    if output_path.stat().st_size == 0:

        raise RuntimeError(
            "Generated architecture SVG is empty."
        )

    return {
        "status": "COMPLETED",

        "title": title,

        "path": str(output_path.resolve()),

        "format": "SVG",

        "visualization_mode": mode,

        "cell_count": cell_count,

        "port_count": port_count,

        "edge_count": edge_count,

        "cell_type_counts": dict(
            Counter(
                cell.get("type", "UNKNOWN")
                for cell in module["cells"].values()
            )
        ),

        "warnings": warnings,

        "physical_routing_fabric_visualized": False
    }


def generate_architecture_visualizations(
    data,
    output_directory,
    cell_limit=DEFAULT_CELL_LIMIT,
    edge_limit=DEFAULT_EDGE_LIMIT
):

    output_directory = Path(
        output_directory
    )

    output_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    architecture = data["architecture"]

    top_module = data["design"]["top_module"]

    results = {}

    rtl = architecture.get("rtl", {})

    rtl_modules = rtl.get("modules", {})

    if top_module in rtl_modules:

        module = normalize_rtl_module(
            rtl_modules[top_module]
        )

        results["rtl_architecture"] = (
            render_architecture(
                module,
                f"RTL Architecture - {top_module}",
                output_directory /
                "rtl_architecture.svg",
                cell_limit,
                edge_limit
            )
        )

    else:

        results["rtl_architecture"] = {
            "status": "NOT_AVAILABLE"
        }

    for scope in ("baseline", "final"):

        collection = architecture.get(
            scope, {}
        )

        for netlist_type in (
            "mapped_netlist",
            "routed_netlist"
        ):

            short_type = netlist_type.replace(
                "_netlist", ""
            )

            name = (
                f"{scope}_{short_type}_architecture"
            )

            netlist = collection.get(
                netlist_type, {}
            )

            if netlist.get("status") != "AVAILABLE":

                results[name] = {
                    "status": "NOT_AVAILABLE"
                }

                continue

            module_name, raw_module = (
                select_netlist_module(
                    netlist,
                    top_module
                )
            )

            module = normalize_fpga_module(
                raw_module
            )

            title = (
                f"{scope.title()} "
                f"{short_type.title()} Architecture"
                f" - {module_name}"
            )

            result = render_architecture(
                module,
                title,
                output_directory / f"{name}.svg",
                cell_limit,
                edge_limit
            )

            result["module_name"] = module_name

            result["source_reference"] = (
                netlist.get("reference")
            )

            results[name] = result

    completed = sum(
        result.get("status") == "COMPLETED"
        for result in results.values()
    )

    return {
        "status": "COMPLETED"
        if completed else "NOT_AVAILABLE",

        "generated_diagram_count": completed,

        "diagrams": results,

        "representation": "NETLIST_CONNECTIVITY",

        "physical_routing_fabric_visualized": False,

        "physical_hardware_validated": False
    }


def print_architecture_summary(result):

    print("\n" + "=" * 65)

    print("HARDWARE ARCHITECTURE VISUALIZATION")

    print("=" * 65)

    for name, diagram in result["diagrams"].items():

        print(f"\n{name}:")

        print("  Status:", diagram["status"])

        if diagram["status"] == "COMPLETED":

            print(
                "  Mode:",
                diagram["visualization_mode"]
            )

            print(
                "  Cells:",
                diagram["cell_count"]
            )

            print(
                "  File:",
                diagram["path"]
            )

    print(
        "\nGenerated diagrams:",
        result["generated_diagram_count"]
    )

    print("=" * 65)
