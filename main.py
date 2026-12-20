import json
from copy import deepcopy
import subprocess
import sys
from pathlib import Path

from input_handler import (
    get_rtl_files,
    get_top_module
)

from implementation.baseline_manager import (
    preserve_baseline
)

from rtl.parameter_handler import (
    detect_parameters,
    validate_parameter_overrides,
    validate_exploration_ranges,
    print_parameter_report,
    save_parameter_report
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

from config.configuration_handler import (
    get_fpga_configuration,
    print_configuration,
    save_configuration
)

from implementation.implementation_engine import (
    run_fpga_synthesis,
    run_fpga_implementation
)

from optimization.candidate_generator import (
    generate_candidates,
    print_candidate_report,
    save_candidate_report
)

from optimization.exploration_strategy import (
    create_exploration_plan,
    print_exploration_plan,
    save_exploration_plan
)

from optimization.exploration_engine import (
    execute_exploration,
    print_execution_summary,
    save_json
)

from optimization.candidate_manager import (
    manage_candidates,
    print_management_summary
)

from optimization.exploration_report import (
    generate_exploration_report,
    print_exploration_report,
    save_exploration_report
)


from implementation.stage2_report import (
    generate_stage2_report,
    print_stage2_report,
    save_stage2_report,
    LATEST_STAGE2_REPORT
)


PROJECT_ROOT = Path(__file__).resolve().parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"


def clear_stage2_outputs():

    generated_files = [

        "latest_stage2_report.json",

        "fpga_configuration.json",

        "rtl_parameter_report.json",

        "fpga_verification_scope.json",

        "comparison/implementation_comparison.json",

        "implementation/fpga_resource_report.json",

        "implementation/fpga_primitive_report.json",

        "implementation/fpga_resource_constraint_report.json",

        "implementation/fpga_synthesis_report.json",

        "implementation/fpga_implementation_report.json",

        "implementation/fpga_timing_report.json",

        "implementation/ecp5/ecp5_mapped_netlist.json",

        "implementation/ecp5/ecp5_synthesis_log.txt",

        "implementation/ecp5/ecp5_routed.config",

        "implementation/ecp5/ecp5_routed_netlist.json",

        "implementation/ecp5/ecp5_pnr_report.json",

        "implementation/ecp5/ecp5_pnr_log.txt",

        "implementation/ice40/ice40_mapped_netlist.json",

        "implementation/ice40/ice40_synthesis_log.txt",

        "implementation/ice40/ice40_routed.asc",

        "implementation/ice40/ice40_routed_netlist.json",

        "implementation/ice40/ice40_pnr_report.json",

        "implementation/ice40/ice40_pnr_log.txt",

        "baseline/latest_baseline.json",

        "exploration/candidate_configurations.json",

        "exploration/exploration_plan.json",

        "exploration/latest_exploration.json",

        "exploration/latest_candidate_management.json",

        "exploration/latest_exploration_report.json",

        "exploration/exploration_session_status.json",

        "exploration/latest_eligibility_report.json",

        "exploration/latest_normalization_report.json",

        "exploration/latest_objective_scoring_report.json",

        "exploration/latest_pareto_analysis_report.json",

        "exploration/latest_candidate_ranking_report.json",

        "exploration/latest_recommendation_report.json",

        "exploration/latest_optimization_report.json",
        "exploration/latest_configuration_selection.json",
        "exploration/latest_configuration_recovery.json",
        "exploration/latest_rtl_verification.json",
        "exploration/latest_reimplementation.json",
        "exploration/latest_post_implementation_verification.json",
        "exploration/latest_implementation_validation.json",
        "exploration/latest_final_acceptance.json",
        "exploration/latest_verification.json",
    ]

    for filename in generated_files:

        (OUTPUT_DIR / filename).unlink(
            missing_ok=True
        )

    print(
        "Stage 2 output workspace prepared successfully."
    )

    print(
        "Previous baseline and exploration snapshots preserved."
    )


def get_exploration_confirmation(configuration):

    print("\n" + "=" * 60)

    print("DESIGN SPACE EXPLORATION")

    print("=" * 60)

    print(
        "\nDesign space exploration evaluates alternative "
        "FPGA implementation configurations."
    )

    print(
        "\nRTL parameter exploration ranges: "
        f"{configuration['rtl_parameters']['exploration_ranges']}"
    )

    print(
        f"Exploration strategy: "
        f"{configuration['advanced']['exploration_strategy']}"
    )

    print(
        f"Maximum candidate iterations: "
        f"{configuration['advanced']['max_iterations']}"
    )

    capabilities = configuration["capabilities"]

    if capabilities["dsp_supported"]:

        print(
            "DSP mapping exploration: Auto / Disabled"
        )

    else:

        print("DSP mapping exploration: Unsupported")

    if capabilities["bram_supported"]:

        print(
            "BRAM mapping exploration: Auto / Disabled"
        )

    else:

        print("BRAM mapping exploration: Unsupported")

    print(
        "\nSupported DSP and BRAM mapping settings "
        "may be varied from their baseline values."
    )

    print(
        "Target device, clock requirement and "
        "resource limits will remain fixed."
    )

    print(
        "Alternative RTL parameter values may change "
        "functionality, precision or interfaces."
    )

    print(
        "Candidate functional verification is not "
        "performed automatically at this stage."
    )

    print(
        "Exploration may require several synthesis "
        "and implementation runs."
    )

    while True:

        choice = input(
            "\nEnable design space exploration? (y/N): "
        ).strip().lower()

        if choice in ["y", "yes"]:

            return True

        if choice in ["", "n", "no"]:

            return False

        print("Please enter y or n.")


def run_verification_stage(
    module,
    pointer_name,
    report_name,
    session,
    module_args=()
):
    print("\n" + "=" * 60)
    print(module)
    result = subprocess.run(
        [sys.executable, "-m", module, *module_args],
        cwd=PROJECT_ROOT
    )
    if result.returncode in (130, -2):
        raise KeyboardInterrupt
    if result.returncode not in (0, 1):
        raise RuntimeError(f"Unexpected exit code from {module}: {result.returncode}")
    pointer_path = OUTPUT_DIR / "exploration" / pointer_name
    with pointer_path.open(encoding="utf-8") as file:
        pointer = json.load(file)
    run_dir = OUTPUT_DIR / "exploration" / "runs" / session["exploration_run_id"]
    path = Path(pointer["report_path"]).resolve()
    if path != (run_dir / report_name).resolve():
        raise ValueError(f"Verification report path mismatch: {module}")
    with path.open(encoding="utf-8") as file:
        report = json.load(file)
    for key in ("exploration_run_id", "baseline_snapshot_id"):
        if not (pointer[key] == report[key] == session[key]):
            raise ValueError(f"Verification identity mismatch: {key}")
    return report, result.returncode


def main(execution_inputs=None, progress_callback=None):

    def notify(stage):
        if progress_callback is not None:
            progress_callback(stage)

    gui_mode = execution_inputs is not None

    if gui_mode:
        automatic_selection_authorized = execution_inputs.get(
            "automatic_selection_authorized"
        )
        exploration_enabled = execution_inputs.get(
            "run_design_exploration"
        )

        if (
            type(automatic_selection_authorized) is not bool
            or type(exploration_enabled) is not bool
            or (exploration_enabled and not automatic_selection_authorized)
            or (not exploration_enabled and automatic_selection_authorized)
        ):
            raise ValueError(
                "GUI automatic selection authorization is invalid."
            )

    print("=" * 60)

    print("FPGA DESIGN ANALYSIS AND OPTIMIZATION PLATFORM")

    print("=" * 60)

    current_stage = "Initialisation"
    notify(current_stage)

    optimization_status = "NOT_STARTED"
    optimization_report = None
    verification_status = "NOT_STARTED"
    final_verification = None

    exploration_status = "NOT_STARTED"

    exploration_execution = None

    exploration_management = None

    consolidated_exploration = None

    exploration_report_path = None

    exploration_session = None

    session_status_path = (
        OUTPUT_DIR
        / "exploration"
        / "exploration_session_status.json"
    )

    try:

        # ==========================================
        # OUTPUT PREPARATION
        # ==========================================

        current_stage = "Output preparation"
        notify(current_stage)

        LATEST_STAGE2_REPORT.unlink(missing_ok=True)

        prepare_outputs()

        clear_stage2_outputs()

        # ==========================================
        # STAGE 1: RTL ANALYSIS AND SYNTHESIS
        # ==========================================

        print("\n" + "=" * 60)

        print("STAGE 1: RTL ANALYSIS AND SYNTHESIS")

        print("=" * 60)

        current_stage = "Yosys connectivity"
        notify(current_stage)

        check_yosys()

        # RTL input

        current_stage = "RTL input validation"
        notify(current_stage)

        rtl_files = (
            [Path(file).resolve() for file in execution_inputs["rtl_files"]]
            if gui_mode else get_rtl_files()
        )

        rtl_top_module = (execution_inputs["top_module"]
                          if gui_mode else get_top_module())

        # Intermediate netlist generation

        current_stage = "RTL netlist generation"
        notify(current_stage)

        netlist_path = generate_netlist(

            rtl_files,

            rtl_top_module
        )

        # Netlist analysis

        current_stage = "Netlist analysis"
        notify(current_stage)

        analysis = analyze_netlist(
            netlist_path
        )

        print_netlist_report(analysis)

        structural_results = {}

        simulation_results = None

        for module_name, module_data in analysis.items():

            print(
                f"\nAnalyzing module: {module_name}"
            )

            # Hardware path analysis

            current_stage = (
                f"Hardware path analysis: {module_name}"
            )
            notify(current_stage)

            path_data = extract_paths(
                module_data
            )

            print_path_report(path_data)

            # Logic depth analysis

            current_stage = (
                f"Logic depth analysis: {module_name}"
            )
            notify(current_stage)

            depth_results = analyze_depth(
                path_data
            )

            print_depth_report(depth_results)

            # Fanout analysis

            current_stage = (
                f"Fanout analysis: {module_name}"
            )
            notify(current_stage)

            fanout_results = analyze_fanout(
                module_data
            )

            print_fanout_report(fanout_results)

            # Clock domain analysis

            current_stage = (
                f"Clock domain analysis: {module_name}"
            )
            notify(current_stage)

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

        # ==========================================
        # FUNCTIONAL SIMULATION
        # ==========================================

        current_stage = "Testbench input validation"
        notify(current_stage)

        testbench = (
            Path(execution_inputs["testbench"]).resolve()
            if gui_mode and execution_inputs["run_functional_verification"]
            else None if gui_mode else get_testbench()
        )

        if testbench is not None:

            current_stage = "Icarus Verilog connectivity"
            notify(current_stage)

            check_iverilog()

            tb_top_module = (
                execution_inputs["testbench_top_module"] if gui_mode
                else input("Enter testbench module name: ").strip()
            )

            if not tb_top_module:

                raise ValueError(
                    "Testbench module name is required."
                )

            current_stage = "Functional simulation"
            notify(current_stage)

            simulation_results = run_simulation(

                rtl_files,

                testbench,

                tb_top_module
            )

            print_simulation_report(
                simulation_results
            )

            current_stage = "Functional verification"
            notify(current_stage)

            if simulation_results[
                "verification_status"
            ] == "FAIL":

                raise RuntimeError(
                    "Simulation or functional verification failed."
                )

            elif simulation_results[
                "verification_status"
            ] == "UNVERIFIED":

                print(
                    "\nWarning: Functional correctness "
                    "has not been verified."
                )

        else:

            print("\nFunctional simulation skipped.")

        # ==========================================
        # GENERIC SYNTHESIS
        # ==========================================

        current_stage = "Generic logic synthesis"
        notify(current_stage)

        synthesized_path = synthesize_rtl(

            rtl_files,

            rtl_top_module
        )

        current_stage = "Synthesized netlist analysis"
        notify(current_stage)

        synthesis_results = analyze_synthesized_netlist(
            synthesized_path
        )

        print_synthesis_report(
            synthesis_results
        )

        # Resolve RTL top module

        resolved_top_module = rtl_top_module

        if resolved_top_module is None:

            if len(synthesis_results) == 1:

                resolved_top_module = next(
                    iter(synthesis_results)
                )

        # Consolidated Stage 1 report

        current_stage = "Stage 1 report generation"
        notify(current_stage)

        generate_report(

            rtl_files,

            resolved_top_module,

            structural_results,

            simulation_results,

            synthesis_results
        )

        print("\nStage 1 completed successfully.")

        # ==========================================
        # STAGE 2: FPGA IMPLEMENTATION AND OPTIMIZATION
        # ==========================================

        print("\n" + "=" * 60)

        print("STAGE 2: FPGA IMPLEMENTATION AND OPTIMIZATION")

        print("=" * 60)

        current_stage = (
            "FPGA implementation top module validation"
        )
        notify(current_stage)

        if resolved_top_module is None:

            raise ValueError(
                "Could not resolve the RTL top module. "
                "Please rerun with an explicit top module name."
            )

        # ==========================================
        # RTL PARAMETER DETECTION
        # ==========================================

        current_stage = "RTL parameter detection"
        notify(current_stage)

        parameter_results = detect_parameters(

            netlist_path,

            resolved_top_module
        )

        print_parameter_report(
            parameter_results
        )

        save_parameter_report(
            parameter_results
        )

        # ==========================================
        # FPGA CONFIGURATION
        # ==========================================

        current_stage = "FPGA configuration input"
        notify(current_stage)

        fpga_configuration = (deepcopy(execution_inputs["fpga_configuration"])
                              if gui_mode else get_fpga_configuration())

        fpga_configuration["design"] = {

            "rtl_files": [

                str(Path(file).resolve())

                for file in rtl_files
            ],

            "top_module": resolved_top_module
        }

        # ==========================================
        # RTL PARAMETER VALIDATION
        # ==========================================

        current_stage = "RTL parameter validation"
        notify(current_stage)

        parameters = fpga_configuration[
            "rtl_parameters"
        ]

        parameters["overrides"] = (
            validate_parameter_overrides(

                parameter_results,

                parameters["overrides"]
            )
        )

        parameters["exploration_ranges"] = (
            validate_exploration_ranges(

                parameter_results,

                parameters["exploration_ranges"]
            )
        )

        # ==========================================
        # FUNCTIONAL VERIFICATION SCOPE
        # ==========================================

        original_status = (

            simulation_results["verification_status"]

            if simulation_results is not None

            else "SKIPPED"
        )

        fpga_verification_status = (

            "UNVERIFIED"

            if parameters["overrides"]

            else original_status
        )

        verification_scope = {

            "stage1_parameter_scope": "ORIGINAL_DEFAULTS",

            "stage1_verification_status": original_status,

            "fpga_rtl_parameter_overrides": parameters[
                "overrides"
            ],

            "fpga_rtl_verification_status": (
                fpga_verification_status
            ),

            "post_route_functional_verification": (
                "NOT_PERFORMED"
            )
        }

        verification_report_path = (
            OUTPUT_DIR
            / "fpga_verification_scope.json"
        )

        save_json(

            verification_scope,

            verification_report_path
        )

        if parameters["overrides"]:

            print(
                "\nWarning: Stage 1 results describe "
                "the original RTL."
            )

            print(
                "Parameter-overridden RTL has not "
                "been functionally verified."
            )

        # Display and preserve configuration

        current_stage = "FPGA configuration summary"
        notify(current_stage)

        print_configuration(
            fpga_configuration
        )

        current_stage = "FPGA configuration storage"
        notify(current_stage)

        save_configuration(
            fpga_configuration
        )

        print(
            "\nFPGA configuration collected successfully."
        )

        # ==========================================
        # FPGA-SPECIFIC SYNTHESIS
        # ==========================================

        current_stage = "FPGA-specific synthesis"
        notify(current_stage)

        fpga_synthesis_results = run_fpga_synthesis(
            fpga_configuration
        )

        print(
            "\nFPGA-specific synthesis completed successfully."
        )

        # ==========================================
        # PACKING, PLACEMENT AND ROUTING
        # ==========================================

        current_stage = (
            "FPGA packing, placement and routing"
        )
        notify(current_stage)

        fpga_implementation_results = (
            run_fpga_implementation(

                fpga_configuration,

                fpga_synthesis_results
            )
        )

        # ==========================================
        # STAGE 2.7: BASELINE PRESERVATION
        # ==========================================

        current_stage = (
            "Baseline implementation preservation"
        )
        notify(current_stage)

        baseline_report = preserve_baseline(

            fpga_configuration,

            fpga_implementation_results
        )

        latest_baseline_path = (

            OUTPUT_DIR

            / "baseline"

            / "latest_baseline.json"
        )

        with open(

            latest_baseline_path,

            "r",

            encoding="utf-8"

        ) as file:

            baseline_pointer = json.load(file)

        snapshot_dir = Path(
            baseline_pointer["snapshot_directory"]
        )

        # Preserve verification scope

        save_json(

            verification_scope,

            snapshot_dir
            / "fpga_verification_scope.json"
        )

        # Preserve detected RTL parameters

        save_json(

            parameter_results,

            snapshot_dir
            / "rtl_parameter_report.json"
        )

        print(
            "\nFPGA implementation completed successfully."
        )

        # ==========================================
        # STAGE 2.8: DESIGN SPACE EXPLORATION
        # ==========================================

        current_stage = "Exploration confirmation"
        notify(current_stage)

        exploration_session = {

            "baseline_snapshot_id": baseline_report[
                "snapshot_id"
            ],

            "exploration_enabled": None,

            "exploration_status": "AWAITING_CONFIRMATION",

            "exploration_run_id": None,

            "consolidated_report": None,
            "optimization_status": "NOT_STARTED",
            "optimization_report": None,
            "verification_status": "NOT_STARTED",
            "verification_report": None
        }

        save_json(

            exploration_session,

            session_status_path
        )

        exploration_enabled = (
            execution_inputs["run_design_exploration"] if gui_mode
            else get_exploration_confirmation(fpga_configuration)
        )

        exploration_session[
            "exploration_enabled"
        ] = exploration_enabled

        if exploration_enabled:

            exploration_status = "RUNNING"

            exploration_session[
                "exploration_status"
            ] = exploration_status

            save_json(

                exploration_session,

                session_status_path
            )

            # ======================================
            # STAGE 2.8.2: CANDIDATE GENERATION
            # ======================================

            current_stage = (
                "Candidate configuration generation"
            )
            notify(current_stage)

            candidate_report = generate_candidates(

                baseline_configuration=fpga_configuration,

                parameter_report=parameter_results,

                baseline_snapshot_id=baseline_report[
                    "snapshot_id"
                ]
            )

            print_candidate_report(
                candidate_report
            )

            save_candidate_report(
                candidate_report
            )

            # ======================================
            # STAGE 2.8.3: EXPLORATION PLANNING
            # ======================================

            current_stage = "Exploration planning"
            notify(current_stage)

            exploration_plan = create_exploration_plan(
                candidate_report
            )

            print_exploration_plan(
                exploration_plan
            )

            save_exploration_plan(
                exploration_plan
            )

            # ======================================
            # STAGE 2.8.4: CANDIDATE IMPLEMENTATION
            # ======================================

            current_stage = (
                "Automated candidate implementation"
            )
            notify(current_stage)

            exploration_execution = execute_exploration(
                exploration_plan
            )

            print_execution_summary(
                exploration_execution
            )

            exploration_session[
                "exploration_run_id"
            ] = exploration_execution[
                "exploration_run_id"
            ]

            execution_status = exploration_execution[
                "execution_status"
            ]

            exploration_session[
                "execution_status"
            ] = execution_status

            save_json(

                exploration_session,

                session_status_path
            )

            # Check workspace restoration

            if exploration_execution[
                "workspace_restoration_status"
            ] != "SUCCESS":

                raise RuntimeError(
                    "Implementation workspace restoration "
                    "failed. Inspect the exploration report "
                    "and workspace backup before continuing."
                )

            if execution_status in [

                "FAILED",

                "WORKSPACE_RESTORATION_FAILED"
            ]:

                raise RuntimeError(
                    f"Exploration execution failed: "
                    f"{execution_status}"
                )

            if execution_status == "CANCELLED":

                exploration_status = "CANCELLED"

                exploration_session[
                    "exploration_status"
                ] = exploration_status

                save_json(

                    exploration_session,

                    session_status_path
                )

                print(
                    "\nExploration cancelled. "
                    "Completed candidate results preserved."
                )

                return 130

            # ======================================
            # STAGE 2.8.5: CANDIDATE COMPARISON
            # ======================================

            current_stage = (
                "Candidate management and comparison"
            )
            notify(current_stage)

            exploration_management = manage_candidates(
                exploration_execution
            )

            print_management_summary(
                exploration_management
            )

            # ======================================
            # STAGE 2.8.6: EXPLORATION REPORTING
            # ======================================

            current_stage = (
                "Consolidated exploration reporting"
            )
            notify(current_stage)

            consolidated_exploration = (
                generate_exploration_report(

                    execution_report=exploration_execution,

                    management_report=exploration_management
                )
            )

            print_exploration_report(
                consolidated_exploration
            )

            exploration_report_path = (
                save_exploration_report(
                    consolidated_exploration
                )
            )

            # Determine overall exploration status

            management_summary = exploration_management[
                "management_summary"
            ]

            if execution_status == "NO_CANDIDATES":

                exploration_status = "NO_CANDIDATES"

            elif execution_status == "ALL_CANDIDATES_FAILED":

                exploration_status = "ALL_CANDIDATES_FAILED"

            elif management_summary[
                "successfully_compared_candidates"
            ] == 0:

                exploration_status = (
                    "NO_SUCCESSFUL_COMPARISONS"
                )

            elif (

                exploration_execution["failed_candidates"] > 0

                or management_summary["failed_comparisons"] > 0

                or management_summary["skipped_comparisons"] > 0
            ):

                exploration_status = (
                    "COMPLETED_WITH_FAILURES"
                )

            else:

                exploration_status = "COMPLETED"

            exploration_session.update({

                "exploration_status": exploration_status,

                "management_status": exploration_management[
                    "management_status"
                ],

                "consolidated_report": str(
                    exploration_report_path
                )
            })

            save_json(

                exploration_session,

                session_status_path
            )

            print(
                f"\nDesign space exploration status: "
                f"{exploration_status}"
            )

            # STAGE 2.9: INTELLIGENT OPTIMISATION
            optimization_status = "RUNNING"
            exploration_session["optimization_status"] = optimization_status
            save_json(exploration_session, session_status_path)

            stages = [
                ("2.9.1 Eligibility evaluation", "eligibility_evaluator"),
                ("2.9.2 Metric normalisation", "metric_normalizer"),
                ("2.9.3 Objective scoring", "objective_scorer"),
                ("2.9.4 Pareto analysis", "pareto_analyzer"),
                ("2.9.5 Candidate ranking", "candidate_ranker"),
                ("2.9.6 Recommendation engine", "recommendation_engine"),
                ("2.9.7 Optimisation reporting", "optimization_report")
            ]
            for current_stage, module_name in stages:
                notify(current_stage)
                print("\n" + "=" * 60)
                print(current_stage)
                # Execute the same module entry point tested individually.
                subprocess.run(
                    [sys.executable, "-m", "optimization." + module_name],
                    cwd=PROJECT_ROOT, check=True
                )

            current_stage = "Optimisation report validation"
            notify(current_stage)
            pointer_path = OUTPUT_DIR / "exploration" / "latest_optimization_report.json"
            with pointer_path.open(encoding="utf-8") as file:
                pointer = json.load(file)
            report_path = Path(pointer["report_path"]).resolve()
            expected_path = (Path(exploration_execution["run_directory"]) /
                             "consolidated_optimization_report.json").resolve()
            if report_path != expected_path:
                raise ValueError("Optimisation report path mismatch.")
            with report_path.open(encoding="utf-8") as file:
                optimization_report = json.load(file)
            for field in ("exploration_run_id", "baseline_snapshot_id"):
                if not (pointer[field] == optimization_report[field] == exploration_session[field]):
                    raise ValueError(f"Optimisation report mismatch: {field}")
            if optimization_report["optimization_report_status"] != "COMPLETED":
                raise ValueError("Optimisation report incomplete.")
            if optimization_report["report_consistency_status"] != "PASSED":
                raise ValueError("Optimisation report consistency failed.")
            optimization_status = "COMPLETED"
            exploration_session.update({
                "optimization_status": optimization_status,
                "optimization_report": str(report_path),
                "final_recommendation_status": optimization_report["final_recommendation_status"]
            })
            save_json(exploration_session, session_status_path)

            # STAGE 2.10: SELECTED CONFIGURATION VERIFICATION
            verification_status = "RUNNING"
            exploration_session["verification_status"] = verification_status
            save_json(exploration_session, session_status_path)
            stages = [
                ("optimization.configuration_selector", "latest_configuration_selection.json", "configuration_selection_report.json", "selection_status", "SELECTION_CONFIRMED"),
                ("implementation.configuration_recovery", "latest_configuration_recovery.json", "configuration_recovery_report.json", "configuration_recovery_status", "COMPLETED"),
                ("verification.rtl_verifier", "latest_rtl_verification.json", "rtl_verification_report.json", "rtl_verification_status", "PASS"),
                ("implementation.reimplementation_engine", "latest_reimplementation.json", "final_reimplementation_report.json", "reimplementation_status", "COMPLETED"),
                ("verification.post_implementation_verifier", "latest_post_implementation_verification.json", "post_implementation_verification_report.json", None, None),
                ("verification.implementation_validator", "latest_implementation_validation.json", "implementation_validation_report.json", None, None)
            ]
            for module, pointer, filename, status_key, expected in stages:
                current_stage = module
                notify(current_stage)
                module_args = ()
                if (
                    module == "optimization.configuration_selector"
                    and gui_mode
                    and execution_inputs[
                        "automatic_selection_authorized"
                    ]
                ):
                    module_args = (
                        "--automatic-selection-authorized",
                    )

                if module == "verification.rtl_verifier" and gui_mode:
                    module_args = ("--non-interactive",)
                    if execution_inputs[
                        "run_functional_verification"
                    ]:
                        for name, value in (
                            ("--testbench-path", execution_inputs["testbench"]),
                            ("--testbench-top", execution_inputs["testbench_top_module"]),
                            ("--dut-instance", execution_inputs["dut_instance"])
                        ):
                            if not value:
                                raise ValueError(
                                    f"Missing GUI verification input: {name}"
                                )
                            module_args += (name, str(value))
                    else:
                        module_args += (
                            "--skip-functional-verification",
                        )

                stage_report, code = run_verification_stage(
                    module,
                    pointer,
                    filename,
                    exploration_session,
                    module_args=module_args
                )
                if stage_report.get("reimplementation_status") == "WORKSPACE_RESTORATION_FAILED":
                    raise RuntimeError("Reimplementation workspace restoration failed.")
                authorized_no_selection = (
                    module == "optimization.configuration_selector"
                    and execution_inputs is not None
                    and execution_inputs.get(
                        "automatic_selection_authorized"
                    ) is True
                    and stage_report.get("selection_status")
                    == "NO_AUTOMATIC_SELECTION_AVAILABLE"
                )

                if authorized_no_selection:
                    break

                if (
                    status_key is not None
                    and stage_report[status_key] != expected
                ):
                    break
                if code != 0 and status_key is not None:
                    raise RuntimeError(f"Unexpected failure in {module}")
                if module == "verification.post_implementation_verifier" and "FAIL" in (stage_report.get("post_synthesis_verification_status"), stage_report.get("post_route_verification_status")):
                    break

            current_stage = "Final configuration acceptance"
            notify(current_stage)
            acceptance, _ = run_verification_stage(
                "verification.final_acceptance", "latest_final_acceptance.json",
                "final_acceptance_report.json", exploration_session)
            current_stage = "Consolidated verification reporting"
            notify(current_stage)
            final_verification, code = run_verification_stage(
                "verification.verification_report", "latest_verification.json",
                "consolidated_verification_report.json", exploration_session)
            if code != 0 or final_verification["verification_report_status"] != "COMPLETED" or final_verification["report_consistency_status"] != "PASSED":
                raise RuntimeError("Consolidated verification report failed consistency validation.")
            verification_status = "COMPLETED"
            exploration_session.update({
                "verification_status": verification_status,
                "verification_report": str(Path(final_verification["run_directory"]) / "consolidated_verification_report.json"),
                "final_acceptance_status": final_verification["final_acceptance_status"],
                "deployment_ready": final_verification["deployment_ready"]
            })
            save_json(exploration_session, session_status_path)

        else:

            verification_status = "SKIPPED"
            exploration_session["verification_status"] = verification_status
            optimization_status = "SKIPPED"
            exploration_session["optimization_status"] = optimization_status
            exploration_status = "SKIPPED"

            exploration_session[
                "exploration_status"
            ] = exploration_status

            save_json(

                exploration_session,

                session_status_path
            )

            exploration_session.update({
                "final_recommendation_status": "NOT_PERFORMED",
                "final_acceptance_status": "NOT_PERFORMED",
                "deployment_ready": False
            })
            save_json(exploration_session, session_status_path)

            print(
                "\nDesign space exploration skipped."
            )

        # ==========================================
        # FINAL PIPELINE SUMMARY
        # ==========================================

        current_stage = "Consolidated Stage 2 reporting"
        notify(current_stage)

        stage2_report = generate_stage2_report()
        print_stage2_report(stage2_report)
        stage2_report_path = save_stage2_report(stage2_report)

        current_stage = "Pipeline summary"
        notify(current_stage)

        print("\n" + "=" * 60)

        print("CURRENT PIPELINE EXECUTION SUMMARY")

        print("=" * 60)

        print("\nStage 1: Completed")

        print("Stage 2 configuration: Completed")

        print("FPGA-specific synthesis: Completed")

        print("Packing: Completed")

        print("Placement: Completed")

        print("Routing: Completed")

        print(
            f"\nTarget FPGA: "
            f"{fpga_configuration['target']['device']}"
        )

        print(
            f"Target frequency: "
            f"{fpga_configuration['requirements']['target_frequency_mhz']} MHz"
        )

        print(
            f"Synthesis status: "
            f"{fpga_synthesis_results['pipeline_status']}"
        )

        print(
            f"Implementation status: "
            f"{fpga_implementation_results['pipeline_status']}"
        )

        print(
            f"Baseline timing status: "
            f"{fpga_implementation_results['timing_status']}"
        )

        print(
            f"Baseline resource status: "
            f"{fpga_implementation_results['resource_status']}"
        )

        print(
            f"Baseline requirement status: "
            f"{fpga_implementation_results['requirement_status']}"
        )

        # Implementation mode

        if fpga_configuration[
            "constraints"
        ]["analysis_only"]:

            print("\nImplementation mode: Analysis only")

            print("No physical pin constraints supplied.")

        else:

            print(
                "\nImplementation mode: Constraint file supplied"
            )

            print(
                "Board compatibility has not yet been verified."
            )

        # Functional verification

        print(
            f"\nOriginal RTL verification: "
            f"{original_status}"
        )

        print(
            f"FPGA RTL verification: "
            f"{fpga_verification_status}"
        )

        print(
            "Selected configuration post-route functional verification: "
            + (final_verification["verification_summary"]["post_route_verification_status"] if final_verification is not None else "NOT_PERFORMED")
        )

        # Baseline preservation

        print("\nBaseline preservation: COMPLETED")

        print(
            f"Baseline snapshot ID: "
            f"{baseline_report['snapshot_id']}"
        )

        # Exploration summary

        print(
            f"\nDesign space exploration: "
            f"{exploration_status}"
        )

        if consolidated_exploration is not None:

            statistics = consolidated_exploration[
                "exploration_statistics"
            ]

            requirements = consolidated_exploration[
                "requirement_summary"
            ]

            print(
                f"Generated candidates: "
                f"{statistics['total_generated_candidates']}"
            )

            print(
                f"Selected candidates: "
                f"{statistics['selected_candidates']}"
            )

            print(
                f"Attempted candidates: "
                f"{statistics['attempted_candidates']}"
            )

            print(
                f"Successful implementations: "
                f"{statistics['successful_implementations']}"
            )

            print(
                f"Failed implementations: "
                f"{statistics['failed_implementations']}"
            )

            print(
                f"Successful comparisons: "
                f"{statistics['successfully_compared_candidates']}"
            )

            print(
                f"Failed comparisons: "
                f"{statistics['failed_comparisons']}"
            )

            print(
                f"Requirements passed: "
                f"{requirements['requirements_passed_count']}"
            )

            print(
                f"Requirements failed: "
                f"{requirements['requirements_failed_count']}"
            )

            print(
                f"Requirements incomplete: "
                f"{requirements['requirements_incomplete_count']}"
            )

            print(
                f"Successful search space coverage: "
                f"{statistics['successful_coverage_percent']:.2f}%"
            )

            print(
                f"Exploration report: "
                f"{exploration_report_path}"
            )

        print(f"\nIntelligent optimisation: {optimization_status}")
        if optimization_report is not None:
            print("Candidate ranking:", optimization_report["stage_statuses"]["ranking"]["status"])
            print("Recommendation engine:", optimization_report["recommendation_engine_status"])
            print("Final recommendation:", optimization_report["final_recommendation_status"])
            print("Primary recommendation:", (optimization_report.get("primary_selection") or {}).get("selected_candidate_id"))
            print("Optimisation report:", exploration_session["optimization_report"])
        print("Stage 2 report:", stage2_report["stage2_report_status"])
        print("Stage 2 report path:", stage2_report_path)
        print("Stage 3 handover:", stage2_report["stage3_handover"]["handover_status"])
        print("Selected configuration verification:", verification_status)
        if final_verification is not None:
            print("Selected configuration:", final_verification["selected_candidate_id"])
            print("Final acceptance:", final_verification["final_acceptance_status"])
            print("Deployment ready:", final_verification["deployment_ready"])
            print("Verification report:", exploration_session["verification_report"])
            if final_verification["final_acceptance_status"] in ("REJECTED", "INCOMPLETE"):
                return 1

        print("Bitstream generation: Pending")

        if exploration_status in [

            "ALL_CANDIDATES_FAILED",

            "NO_SUCCESSFUL_COMPARISONS"
        ]:

            print(
                "\nBaseline completed, but no usable "
                "candidate comparisons were produced."
            )

            return 1

        if exploration_status == "COMPLETED_WITH_FAILURES":

            print(
                "\nPipeline completed with candidate-level failures. "
                "Inspect the exploration report."
            )

            return 0

        return 0

    # ==========================================
    # ERROR HANDLING
    # ==========================================

    except Exception as error:

        print("\n" + "=" * 60)

        print("PIPELINE EXECUTION FAILED")

        print("=" * 60)

        print(
            f"\nFailed Stage: {current_stage}"
        )

        print(
            f"Error Type: {type(error).__name__}"
        )

        print(
            f"Error Details: {error}"
        )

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

        if current_stage == "Consolidated Stage 2 reporting":
            LATEST_STAGE2_REPORT.unlink(missing_ok=True)

        if exploration_session is not None and current_stage not in (
            "Consolidated Stage 2 reporting", "Pipeline summary"
        ):

            try:

                exploration_session.update({

                    "exploration_status": (exploration_status if optimization_status == "RUNNING" or verification_status == "RUNNING" else "FAILED"),
                    "verification_status": ("FAILED" if verification_status == "RUNNING" else verification_status),
                    "optimization_status": ("FAILED" if optimization_status == "RUNNING" else optimization_status),

                    "failed_stage": current_stage,

                    "error_type": type(error).__name__,

                    "error_message": str(error)
                })

                save_json(

                    exploration_session,

                    session_status_path
                )

            except Exception as session_error:

                print(
                    f"Could not save exploration status: "
                    f"{session_error}"
                )

        return 1

    except KeyboardInterrupt:

        print("\nExecution cancelled by user.")

        if current_stage == "Consolidated Stage 2 reporting":
            LATEST_STAGE2_REPORT.unlink(missing_ok=True)

        if exploration_session is not None and current_stage not in (
            "Consolidated Stage 2 reporting", "Pipeline summary"
        ):

            try:

                if verification_status == "RUNNING":
                    exploration_session["verification_status"] = "CANCELLED"
                elif optimization_status == "RUNNING":
                    exploration_session["optimization_status"] = "CANCELLED"
                else:
                    exploration_session["exploration_status"] = "CANCELLED"

                save_json(

                    exploration_session,

                    session_status_path
                )

            except Exception as session_error:

                print(
                    f"Could not save exploration status: "
                    f"{session_error}"
                )

        return 130


if __name__ == "__main__":

    raise SystemExit(main())
