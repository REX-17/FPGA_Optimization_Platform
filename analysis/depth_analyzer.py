from collections import Counter


def analyze_depth(path_data):

    paths = path_data.get("paths", [])

    depths = [
        path["logic_depth"]
        for path in paths
    ]

    max_depth = max(depths, default=0)
    min_depth = min(depths, default=0)

    avg_depth = (
        round(sum(depths) / len(depths), 2)
        if depths else 0
    )

    deepest_paths = [
        path for path in paths
        if path["logic_depth"] == max_depth
    ]

    ranked_paths = sorted(
        paths,
        key=lambda path: path["logic_depth"],
        reverse=True
    )

    return {
        "max_depth": max_depth,
        "min_depth": min_depth,
        "avg_depth": avg_depth,
        "total_paths": len(paths),
        "depth_distribution": depths,
        "depth_frequency": dict(
            sorted(Counter(depths).items())
        ),
        "deepest_paths": deepest_paths,
        "ranked_paths": ranked_paths,
        "truncated": path_data.get("truncated", False)
    }


def print_depth_report(depth_results):

    print("\n" + "=" * 50)
    print("LOGIC DEPTH ANALYSIS")
    print("=" * 50)

    print(f"\nTotal Paths: {depth_results['total_paths']}")

    if depth_results["total_paths"] == 0:
        print("No register-to-register paths detected.")
        return

    print(f"Maximum Depth: {depth_results['max_depth']}")
    print(f"Minimum Depth: {depth_results['min_depth']}")
    print(f"Average Depth: {depth_results['avg_depth']}")

    print("\n--- DEPTH DISTRIBUTION ---")

    for depth, count in depth_results["depth_frequency"].items():

        print(f"Depth {depth}: {count} path(s)")

    print("\n--- DEEPEST PATHS ---")

    for index, path in enumerate(
        depth_results["deepest_paths"][:5],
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

    if depth_results["truncated"]:

        print(
            "\nWarning: Path extraction was incomplete."
            "\nDepth statistics represent extracted paths only."
        )