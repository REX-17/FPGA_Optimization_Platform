import json
import math
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "implementation"


def analyze_timing(report_path):

    report_path = Path(report_path)

    if not report_path.is_file():

        raise FileNotFoundError(
            f"PnR report not found: {report_path}"
        )

    with open(report_path, "r", encoding="utf-8") as file:

        report = json.load(file)

    if "fmax" not in report or "critical_paths" not in report:

        raise ValueError(
            "Required timing information is missing."
        )

    frequency_data = report["fmax"]
    critical_path_data = report["critical_paths"]

    clock_results = []
    path_results = []

    # ==========================================
    # CLOCK FREQUENCY ANALYSIS
    # ==========================================

    for clock_name, clock_data in frequency_data.items():

        achieved = float(clock_data["achieved"])
        target = float(clock_data["constraint"])

        if (
            not math.isfinite(achieved)
            or not math.isfinite(target)
            or achieved <= 0
            or target <= 0
        ):

            raise ValueError(
                f"Invalid frequency data for clock: {clock_name}"
            )

        target_period = 1000 / target
        achieved_period = 1000 / achieved

        timing_margin = target_period - achieved_period

        status = "PASS" if achieved >= target else "FAIL"

        clock_results.append({
            "clock_name": clock_name,
            "target_frequency_mhz": target,
            "achieved_frequency_mhz": achieved,
            "target_period_ns": target_period,
            "estimated_minimum_period_ns": achieved_period,
            "estimated_timing_margin_ns": timing_margin,
            "frequency_margin_mhz": achieved - target,
            "timing_status": status
        })

    # ==========================================
    # CRITICAL PATH ANALYSIS
    # ==========================================

    for index, path_data in enumerate(critical_path_data):

        source = path_data["from"]
        destination = path_data["to"]

        segments = path_data["path"]

        if source == "<async>" and destination == "<async>":

            path_type = "Input-to-output"

        elif source == "<async>":

            path_type = "Input-to-register"

        elif destination == "<async>":

            path_type = "Register-to-output"

        elif source == destination:

            path_type = "Same-clock register-to-register"

        else:

            path_type = "Cross-clock or cross-edge"

        delay_breakdown = {}
        total_delay = 0

        for segment in segments:

            delay = float(segment["delay"])
            segment_type = segment["type"]

            if not math.isfinite(delay):

                raise ValueError(
                    "Invalid critical path segment delay."
                )

            total_delay += delay

            delay_breakdown[segment_type] = (
                delay_breakdown.get(segment_type, 0)
                + delay
            )

        logic_delay = delay_breakdown.get("logic", 0)

        routing_delay = delay_breakdown.get("routing", 0)

        clock_to_q_delay = delay_breakdown.get(
            "clk-to-q", 0
        )

        setup_delay = delay_breakdown.get("setup", 0)

        other_delay = total_delay - (
            logic_delay
            + routing_delay
            + clock_to_q_delay
            + setup_delay
        )

        if total_delay > 0:

            routing_percentage = (
                routing_delay / total_delay
            ) * 100

            logic_percentage = (
                logic_delay / total_delay
            ) * 100

        else:

            routing_percentage = None
            logic_percentage = None

        path_results.append({
            "path_id": index + 1,
            "path_type": path_type,
            "source": source,
            "destination": destination,
            "total_delay_ns": total_delay,
            "logic_delay_ns": logic_delay,
            "routing_delay_ns": routing_delay,
            "clock_to_q_delay_ns": clock_to_q_delay,
            "setup_delay_ns": setup_delay,
            "other_delay_ns": other_delay,
            "routing_delay_percent": routing_percentage,
            "logic_delay_percent": logic_percentage,
            "delay_breakdown_ns": delay_breakdown,
            "total_segments": len(segments),
            "startpoint": (
                segments[0].get("from")
                if segments else None
            ),
            "endpoint": (
                segments[-1].get("to")
                if segments else None
            ),
            "segments": segments
        })

    # Rank reported paths by total delay

    ranked_paths = sorted(
        path_results,
        key=lambda path: path["total_delay_ns"],
        reverse=True
    )

    # Separate synchronous timing paths

    synchronous_paths = [
        path for path in path_results
        if path["path_type"]
        == "Same-clock register-to-register"
    ]

    longest_reported_path = (
        ranked_paths[0]
        if ranked_paths else None
    )

    critical_synchronous_path = (
        max(
            synchronous_paths,
            key=lambda path: path["total_delay_ns"]
        )
        if synchronous_paths else None
    )

    # ==========================================
    # OVERALL CLOCK TIMING COMPLIANCE
    # ==========================================

    if not clock_results:

        overall_status = "NOT_APPLICABLE"

        minimum_fmax = None

    else:

        minimum_fmax = min(
            clock["achieved_frequency_mhz"]
            for clock in clock_results
        )

        if all(
            clock["timing_status"] == "PASS"
            for clock in clock_results
        ):

            overall_status = "PASS"

        else:

            overall_status = "FAIL"

    return {
        "source_report": str(report_path.resolve()),
        "analysis_type": "Post-route timing estimation",
        "total_clock_domains": len(clock_results),
        "clock_results": clock_results,
        "minimum_reported_fmax_mhz": minimum_fmax,
        "total_reported_critical_paths": len(path_results),
        "critical_paths": ranked_paths,
        "longest_reported_path": longest_reported_path,
        "critical_synchronous_path": critical_synchronous_path,
        "overall_clock_timing_status": overall_status,
        "full_timing_signoff": False
    }


def print_timing_report(results):

    print("\n" + "=" * 60)
    print("FPGA TIMING ANALYSIS REPORT")
    print("=" * 60)

    print(
        f"\nTotal clock domains: "
        f"{results['total_clock_domains']}"
    )

    for clock in results["clock_results"]:

        print("\nClock:", clock["clock_name"])

        print(
            f"Target frequency: "
            f"{clock['target_frequency_mhz']:.3f} MHz"
        )

        print(
            f"Achieved Fmax: "
            f"{clock['achieved_frequency_mhz']:.3f} MHz"
        )

        print(
            f"Target period: "
            f"{clock['target_period_ns']:.3f} ns"
        )

        print(
            f"Estimated minimum period: "
            f"{clock['estimated_minimum_period_ns']:.3f} ns"
        )

        print(
            f"Estimated timing margin: "
            f"{clock['estimated_timing_margin_ns']:.3f} ns"
        )

        print(
            f"Timing status: {clock['timing_status']}"
        )

    print("\n--- REPORTED CRITICAL PATHS ---")

    for path in results["critical_paths"]:

        print(f"\nPath ID: {path['path_id']}")
        print(f"Path type: {path['path_type']}")

        print(
            f"Total delay: "
            f"{path['total_delay_ns']:.3f} ns"
        )

        print(
            f"Logic delay: "
            f"{path['logic_delay_ns']:.3f} ns"
        )

        print(
            f"Routing delay: "
            f"{path['routing_delay_ns']:.3f} ns"
        )

        print(
            f"Clock-to-Q delay: "
            f"{path['clock_to_q_delay_ns']:.3f} ns"
        )

        print(
            f"Setup delay: "
            f"{path['setup_delay_ns']:.3f} ns"
        )

        print(
            f"Other delay: "
            f"{path['other_delay_ns']:.3f} ns"
        )

        if path["routing_delay_percent"] is not None:

            print(
                f"Routing contribution: "
                f"{path['routing_delay_percent']:.2f}%"
            )

    print("\n--- TIMING SUMMARY ---")

    print(
        f"Overall clock timing status: "
        f"{results['overall_clock_timing_status']}"
    )

    print(
        "\nNote: These are software-estimated "
        "post-route timing results."
    )

    print(
        "Full external I/O timing compliance "
        "has not been established."
    )


def save_timing_report(results):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    report_path = OUTPUT_DIR / "fpga_timing_report.json"

    with open(report_path, "w", encoding="utf-8") as file:

        json.dump(results, file, indent=4)

    print(f"\nTiming report saved: {report_path}")

    return report_path


if __name__ == "__main__":

    implementation_report_path = (
        OUTPUT_DIR / "fpga_implementation_report.json"
    )

    if not implementation_report_path.is_file():

        raise FileNotFoundError(
            "Implementation report not found. Run main.py first."
        )

    with open(
        implementation_report_path,
        "r",
        encoding="utf-8"
    ) as file:

        implementation_report = json.load(file)

    pnr_report_path = implementation_report[
        "implementation_results"
    ]["pnr_report"]

    results = analyze_timing(pnr_report_path)

    print_timing_report(results)

    save_timing_report(results)