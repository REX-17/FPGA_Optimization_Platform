from input_handler import (
    get_rtl_files,
    get_top_module
)

from rtl.yosys_runner import (
    check_yosys,
    generate_netlist,
    synthesize_rtl
)

from rtl.netlist_analyzer import (
    analyze_netlist,
    print_netlist_report,
    analyze_synthesized_netlist,
    print_synthesis_report
)

from analysis.path_extractor import (
    extract_paths,
    print_path_report
)

from analysis.depth_analyzer import (
    analyze_depth,
    print_depth_report
)

from analysis.fanout_analyzer import (
    analyze_fanout,
    print_fanout_report
)

from analysis.clock_domain import (
    analyze_clock_domains,
    print_clock_domain_report
)

from verification.simulator import (
    check_iverilog,
    get_testbench,
    run_simulation,
    print_simulation_report
)

from report_generator import (
    generate_report,
    generate_error_report
)

from error_handler import prepare_outputs


def main():

    print("=" * 50)
    print("FPGA DESIGN ANALYSIS AND OPTIMIZATION PLATFORM")
    print("Stage 1: RTL Analysis and Synthesis")
    print("=" * 50)

    current_stage = "Initialisation"

    try:

        # Prepare output directory
        current_stage = "Output preparation"

        prepare_outputs()

        # Check Yosys connectivity
        current_stage = "Yosys connectivity"

        check_yosys()

        # RTL input
        current_stage = "RTL input validation"

        rtl_files = get_rtl_files()
        rtl_top_module = get_top_module()

        # Intermediate netlist generation
        current_stage = "RTL netlist generation"

        netlist_path = generate_netlist(
            rtl_files,
            rtl_top_module
        )

        # Netlist analysis
        current_stage = "Netlist analysis"

        analysis = analyze_netlist(netlist_path)

        print_netlist_report(analysis)

        structural_results = {}
        simulation_results = None

        for module_name, module_data in analysis.items():

            print(f"\nAnalyzing module: {module_name}")

            # Hardware path analysis
            current_stage = (
                f"Hardware path analysis: {module_name}"
            )

            path_data = extract_paths(module_data)
            print_path_report(path_data)

            # Logic depth analysis
            current_stage = (
                f"Logic depth analysis: {module_name}"
            )

            depth_results = analyze_depth(path_data)
            print_depth_report(depth_results)

            # Fanout analysis
            current_stage = (
                f"Fanout analysis: {module_name}"
            )

            fanout_results = analyze_fanout(module_data)
            print_fanout_report(fanout_results)

            # Clock domain analysis
            current_stage = (
                f"Clock domain analysis: {module_name}"
            )

            clock_results = analyze_clock_domains(
                module_data
            )

            print_clock_domain_report(clock_results)

            structural_results[module_name] = {
                "netlist_analysis": module_data,
                "path_analysis": path_data,
                "depth_analysis": depth_results,
                "fanout_analysis": fanout_results,
                "clock_domain_analysis": clock_results
            }

        # Functional simulation
        current_stage = "Testbench input validation"

        testbench = get_testbench()

        if testbench is not None:

            current_stage = "Icarus Verilog connectivity"

            check_iverilog()

            tb_top_module = input(
                "Enter testbench module name: "
            ).strip()

            if not tb_top_module:

                raise ValueError(
                    "Testbench module name is required."
                )

            current_stage = "Functional simulation"

            simulation_results = run_simulation(
                rtl_files,
                testbench,
                tb_top_module
            )

            print_simulation_report(simulation_results)

            current_stage = "Functional verification"

            if simulation_results["verification_status"] == "FAIL":

                raise RuntimeError(
                    "Simulation or functional verification failed."
                )

            elif simulation_results["verification_status"] == "UNVERIFIED":

                print(
                    "\nWarning: Functional correctness "
                    "has not been verified."
                )

        else:

            print("\nFunctional simulation skipped.")

        # Generic synthesis
        current_stage = "Generic logic synthesis"

        synthesized_path = synthesize_rtl(
            rtl_files,
            rtl_top_module
        )

        # Synthesised netlist analysis
        current_stage = "Synthesized netlist analysis"

        synthesis_results = analyze_synthesized_netlist(
            synthesized_path
        )

        print_synthesis_report(synthesis_results)

        resolved_top_module = rtl_top_module

        if resolved_top_module is None:

            if len(synthesis_results) == 1:

                resolved_top_module = next(
                    iter(synthesis_results)
                )

        # Consolidated report
        current_stage = "Report generation"

        generate_report(
            rtl_files,
            resolved_top_module,
            structural_results,
            simulation_results,
            synthesis_results
        )

        print("\nRTL processing completed successfully.")

        return 0

    except Exception as error:

        print("\n" + "=" * 50)
        print("PIPELINE EXECUTION FAILED")
        print("=" * 50)

        print(f"\nFailed Stage: {current_stage}")
        print(f"Error Type: {type(error).__name__}")
        print(f"Error Details: {error}")

        try:

            generate_error_report(
                error,
                current_stage
            )

        except Exception as report_error:

            print(
                f"\nCould not save error report: "
                f"{report_error}"
            )

        return 1

    except KeyboardInterrupt:

        print("\nExecution cancelled by user.")

        return 130


if __name__ == "__main__":

    raise SystemExit(main())