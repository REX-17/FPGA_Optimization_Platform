import sys
import json
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))

from rtl import yosys_runner


def run_test(name, files, top_module, expected_top):

    print("\n" + "=" * 60)
    print(name)
    print("=" * 60)

    try:

        netlist = yosys_runner.generate_netlist(
            files,
            top_module
        )

        with open(netlist, encoding="utf-8") as file:
            rtl_data = json.load(file)

        assert expected_top in rtl_data["modules"], (
            "Expected top module missing from RTL netlist"
        )

        synthesized = yosys_runner.synthesize_rtl(
            files,
            top_module
        )

        with open(synthesized, encoding="utf-8") as file:
            synth_data = json.load(file)

        assert expected_top in synth_data["modules"], (
            "Expected top module missing after synthesis"
        )

        print(f"\n{name}: PASS")

        return {
            "test": name,
            "status": "PASS"
        }

    except Exception as error:

        print(f"\n{name}: FAIL")
        print(f"Reason: {error}")

        return {
            "test": name,
            "status": "FAIL",
            "error": str(error)
        }


def main():

    results = []

    original_output_dir = yosys_runner.OUTPUT_DIR

    with tempfile.TemporaryDirectory() as directory:

        workspace = Path(directory)

        yosys_runner.OUTPUT_DIR = workspace / "outputs"

        try:

            single_v = workspace / "single.v"

            single_v.write_text(
                """
module single_v (
    input a,
    input b,
    output y
);
    assign y = a & b;
endmodule
""",
                encoding="utf-8"
            )

            child_v = workspace / "child.v"

            child_v.write_text(
                """
module child_v (
    input a,
    input b,
    output y
);
    assign y = a ^ b;
endmodule
""",
                encoding="utf-8"
            )

            parent_v = workspace / "parent.v"

            parent_v.write_text(
                """
module parent_v (
    input a,
    input b,
    output y
);
    child_v dut (
        .a(a),
        .b(b),
        .y(y)
    );
endmodule
""",
                encoding="utf-8"
            )

            single_sv = workspace / "single.sv"

            single_sv.write_text(
                """
module single_sv (
    input logic clk,
    input logic a,
    output logic y
);
    always_ff @(posedge clk)
        y <= a;
endmodule
""",
                encoding="utf-8"
            )

            results.append(
                run_test(
                    "R1 - Single-file Verilog",
                    [single_v],
                    "single_v",
                    "single_v"
                )
            )

            results.append(
                run_test(
                    "R2 - Multiple-file Verilog",
                    [child_v, parent_v],
                    "parent_v",
                    "parent_v"
                )
            )

            results.append(
                run_test(
                    "R3 - Single-file SystemVerilog",
                    [single_sv],
                    "single_sv",
                    "single_sv"
                )
            )

            results.append(
                run_test(
                    "R4 - Automatic top detection",
                    [child_v, parent_v],
                    None,
                    "parent_v"
                )
            )

        finally:

            yosys_runner.OUTPUT_DIR = original_output_dir

    passed = sum(
        item["status"] == "PASS"
        for item in results
    )

    failed = len(results) - passed

    report = {
        "total_tests": len(results),
        "passed": passed,
        "failed": failed,
        "overall_status": (
            "PASS" if failed == 0 else "FAIL"
        ),
        "results": results
    }

    report_path = (
        PROJECT_ROOT
        / "outputs"
        / "yosys_regression_report.json"
    )

    report_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    print("\n" + "=" * 60)
    print("YOSYS REGRESSION SUMMARY")
    print("=" * 60)

    for item in results:
        print(f"{item['test']}: {item['status']}")

    print(f"\nTotal tests: {len(results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Overall status: {report['overall_status']}")
    print(f"Report saved: {report_path}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    sys.exit(main())