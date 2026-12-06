from collections import defaultdict


def analyze_fanout(module_data, high_fanout_threshold=5):

    cells = module_data["connections"]
    signals = module_data["signals"]

    loads = defaultdict(list)

    # Identify input pins connected to each net bit
    for cell_name, cell in cells.items():

        directions = cell["port_directions"]

        for port, bits in cell["connections"].items():

            if directions.get(port) != "input":
                continue

            for index, bit in enumerate(bits):

                # Ignore constant values
                if not isinstance(bit, int):
                    continue

                loads[bit].append({
                    "cell": cell_name,
                    "port": port,
                    "pin_index": index
                })

    # Calculate fanout for individual net bits
    bit_fanout = {
        bit: len(pins)
        for bit, pins in loads.items()
    }

    # Associate net bits with signal names
    fanout_map = {}

    for signal in signals:

        name = signal["name"]

        fanouts = [
            bit_fanout.get(bit, 0)
            for bit in signal["bits"]
            if isinstance(bit, int)
        ]

        fanout_map[name] = max(fanouts, default=0)

    max_fanout = max(bit_fanout.values(), default=0)

    high_fanout_signals = [
        {
            "signal": name,
            "fanout": count
        }
        for name, count in fanout_map.items()
        if count >= high_fanout_threshold
    ]

    high_fanout_signals.sort(
        key=lambda item: item["fanout"],
        reverse=True
    )

    return {
        "fanout_map": fanout_map,
        "bit_fanout": bit_fanout,
        "max_fanout": max_fanout,
        "high_fanout_signals": high_fanout_signals,
        "high_fanout_threshold": high_fanout_threshold,
        "loads": dict(loads)
    }


def print_fanout_report(fanout_results):

    print("\n" + "=" * 50)
    print("FANOUT ANALYSIS")
    print("=" * 50)

    print("\n--- SIGNAL FANOUT ---")

    for name, count in sorted(
        fanout_results["fanout_map"].items(),
        key=lambda item: item[1],
        reverse=True
    ):

        print(f"{name}: {count}")

    print(
        f"\nMaximum Fanout: "
        f"{fanout_results['max_fanout']}"
    )

    print(
        f"High Fanout Threshold: "
        f"{fanout_results['high_fanout_threshold']}"
    )

    print("\n--- HIGH FANOUT SIGNALS ---")

    if not fanout_results["high_fanout_signals"]:

        print("No high fanout signals detected.")

    else:

        for signal in fanout_results["high_fanout_signals"]:

            print(
                f"{signal['signal']}: "
                f"{signal['fanout']}"
            )