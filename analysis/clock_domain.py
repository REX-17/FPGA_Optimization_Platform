from collections import defaultdict

from analysis.path_extractor import is_register


def analyze_clock_domains(module_data):

    cells = module_data["connections"]
    signals = module_data["signals"]

    clock_groups = defaultdict(list)
    unresolved_registers = []

    # Map net bits to signal names
    bit_names = defaultdict(list)

    for signal in signals:

        for bit in signal["bits"]:

            if isinstance(bit, int):
                bit_names[bit].append(signal["name"])

    # Identify clock connections of register cells
    for cell_name, cell in cells.items():

        if not is_register(cell["type"]):
            continue

        clock_bits = cell["connections"].get("CLK", [])

        if len(clock_bits) != 1:
            unresolved_registers.append(cell_name)
            continue

        clock_bit = clock_bits[0]

        if not isinstance(clock_bit, int):
            unresolved_registers.append(cell_name)
            continue

        register_width = len(
            cell["connections"].get("Q", [])
        )

        clock_groups[clock_bit].append({
            "name": cell_name,
            "type": cell["type"],
            "width": register_width
        })

    # Generate clock domain information
    domains = []

    for clock_bit, registers in clock_groups.items():

        aliases = sorted(
            bit_names.get(clock_bit, []),
            key=lambda name: (
                name.startswith("$"),
                len(name),
                name
            )
        )

        clock_name = (
            aliases[0]
            if aliases
            else f"net_{clock_bit}"
        )

        domains.append({
            "clock_name": clock_name,
            "clock_bit": clock_bit,
            "aliases": aliases,
            "register_count": len(registers),
            "total_ff_bits": sum(
                reg["width"] for reg in registers
            ),
            "registers": registers
        })

    total_domains = len(domains)

    if total_domains == 0:
        status = "No clock detected"

    elif total_domains == 1:
        status = "Single clock net detected"

    else:
        status = "Multiple clock nets detected"

    return {
        "clock_domains": [
            domain["clock_name"]
            for domain in domains
        ],
        "total_clock_domains": total_domains,
        "domains": domains,
        "status": status,
        "unresolved_registers": unresolved_registers
    }


def print_clock_domain_report(clock_results):

    print("\n" + "=" * 50)
    print("CLOCK DOMAIN ANALYSIS")
    print("=" * 50)

    print(
        f"\nTotal Detected Clock Nets: "
        f"{clock_results['total_clock_domains']}"
    )

    print(f"Status: {clock_results['status']}")

    for index, domain in enumerate(
        clock_results["domains"],
        start=1
    ):

        print(f"\n--- CLOCK GROUP {index} ---")

        print(f"Clock Signal: {domain['clock_name']}")

        print(
            f"Register Cells: "
            f"{domain['register_count']}"
        )

        print(
            f"Flip-Flop Bits: "
            f"{domain['total_ff_bits']}"
        )

        print("\nConnected Registers:")

        for register in domain["registers"]:

            print(
                f"{register['name']} | "
                f"{register['width']} bit(s)"
            )

    if clock_results["total_clock_domains"] > 1:

        print(
            "\nRecommendation: Investigate clock "
            "relationships and perform CDC verification."
        )

    if clock_results["unresolved_registers"]:

        print(
            "\nWarning: Some register clock "
            "connections could not be resolved."
        )