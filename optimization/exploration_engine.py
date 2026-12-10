import json
import shutil
import time

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from implementation.implementation_engine import (
    run_fpga_synthesis,
    run_fpga_implementation
)

from implementation.baseline_manager import (
    extract_implementation_metrics
)

from optimization.candidate_generator import (
    load_baseline_configuration,
    validate_fixed_configuration
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"

IMPLEMENTATION_DIR = OUTPUT_DIR / "implementation"


def save_json(data, path):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4
        )

    return str(path)


def load_exploration_plan():

    plan_path = (
        EXPLORATION_DIR / "exploration_plan.json"
    )

    if not plan_path.is_file():

        raise FileNotFoundError(
            "Exploration plan not found. "
            "Run exploration_strategy.py first."
        )

    with open(
        plan_path,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def validate_exploration_plan(
    plan,
    baseline
):

    if plan["plan_status"] != "COMPLETED":

        raise ValueError(
            "Exploration planning is incomplete."
        )

    if (
        plan["baseline_snapshot_id"]
        != baseline["snapshot_id"]
    ):

        raise ValueError(
            "Exploration plan belongs to a different "
            "baseline snapshot. Regenerate the candidates "
            "and exploration plan."
        )

    baseline_configuration = baseline[
        "configuration"
    ]

    if plan["target"] != baseline_configuration["target"]:

        raise ValueError(
            "Exploration target does not match baseline."
        )

    candidates = plan[
        "selected_candidates"
    ]

    if len(candidates) != plan["selected_candidate_count"]:

        raise ValueError(
            "Selected candidate count mismatch."
        )

    if len(candidates) > plan["maximum_iterations"]:

        raise ValueError(
            "Exploration exceeds the iteration budget."
        )

    candidate_ids = set()

    for iteration, candidate in enumerate(
        candidates,
        start=1
    ):

        candidate_id = candidate[
            "candidate_id"
        ]

        if candidate_id != f"CANDIDATE_{int(candidate_id.split('_')[-1]):05d}":

            raise ValueError(
                f"Invalid candidate ID: {candidate_id}"
            )

        if candidate_id in candidate_ids:

            raise ValueError(
                f"Duplicate candidate ID: {candidate_id}"
            )

        candidate_ids.add(candidate_id)

        if candidate["execution_order"] != iteration:

            raise ValueError(
                "Invalid candidate execution order."
            )

        if (
            candidate["baseline_snapshot_id"]
            != baseline["snapshot_id"]
        ):

            raise ValueError(
                f"Baseline mismatch for {candidate_id}"
            )

        validate_fixed_configuration(

            baseline_configuration,

            candidate["configuration"]
        )


def create_exploration_directory(
    baseline_snapshot_id
):

    timestamp = datetime.now(
        timezone.utc
    ).strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    run_id = f"EXPLORATION_{timestamp}"

    run_directory = (
        EXPLORATION_DIR
        / "runs"
        / run_id
    )

    run_directory.mkdir(
        parents=True,
        exist_ok=False
    )

    candidates_directory = (
        run_directory / "candidates"
    )

    candidates_directory.mkdir()

    return {

        "run_id": run_id,

        "baseline_snapshot_id": (
            baseline_snapshot_id
        ),

        "run_directory": run_directory,

        "candidates_directory": (
            candidates_directory
        )
    }


def clear_implementation_workspace():

    generated_reports = [

        "fpga_synthesis_report.json",

        "fpga_implementation_report.json",

        "fpga_timing_report.json",

        "fpga_resource_report.json",

        "fpga_primitive_report.json",

        "fpga_resource_constraint_report.json"
    ]

    for filename in generated_reports:

        (
            IMPLEMENTATION_DIR / filename
        ).unlink(missing_ok=True)

    family_outputs = {

        "ecp5": [

            "ecp5_mapped_netlist.json",

            "ecp5_synthesis_log.txt",

            "ecp5_routed.config",

            "ecp5_routed_netlist.json",

            "ecp5_pnr_report.json",

            "ecp5_pnr_log.txt"
        ],

        "ice40": [

            "ice40_mapped_netlist.json",

            "ice40_synthesis_log.txt",

            "ice40_routed.asc",

            "ice40_routed_netlist.json",

            "ice40_pnr_report.json",

            "ice40_pnr_log.txt"
        ]
    }

    for family, filenames in family_outputs.items():

        for filename in filenames:

            (
                IMPLEMENTATION_DIR
                / family
                / filename

            ).unlink(missing_ok=True)


def preserve_candidate_artifacts(
    implementation_report,
    candidate_directory
):

    artifacts_directory = (
        candidate_directory / "artifacts"
    )

    artifacts_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    synthesis = implementation_report[
        "synthesis_results"
    ]

    implementation = implementation_report[
        "implementation_results"
    ]

    artifact_sources = {

        "mapped_netlist": synthesis[
            "mapped_netlist"
        ],

        "synthesis_log": synthesis[
            "synthesis_log"
        ],

        "routed_netlist": implementation[
            "routed_netlist"
        ],

        "routed_configuration": implementation[
            "routed_configuration"
        ],

        "pnr_report": implementation[
            "pnr_report"
        ],

        "pnr_log": implementation[
            "pnr_log"
        ],

        "timing_report": implementation_report[
            "timing_report"
        ],

        "resource_report": implementation_report[
            "resource_report"
        ],

        "primitive_report": implementation_report[
            "primitive_report"
        ],

        "resource_constraint_report": implementation_report[
            "resource_constraint_report"
        ]
    }

    preserved_artifacts = {}

    path_mapping = {}

    for artifact_name, source_path in artifact_sources.items():

        source = Path(source_path).resolve()

        if not source.is_file():

            raise FileNotFoundError(
                f"Candidate artifact missing: {source}"
            )

        destination = (
            artifacts_directory / source.name
        )

        shutil.copy2(
            source,
            destination
        )

        preserved_artifacts[artifact_name] = str(
            destination.resolve()
        )

        path_mapping[str(source)] = str(
            destination.resolve()
        )

    return preserved_artifacts, path_mapping


def update_preserved_paths(
    data,
    path_mapping
):

    if isinstance(data, dict):

        return {

            key: update_preserved_paths(
                value,
                path_mapping
            )

            for key, value in data.items()
        }

    if isinstance(data, list):

        return [

            update_preserved_paths(
                item,
                path_mapping
            )

            for item in data
        ]

    if isinstance(data, str):

        if data in path_mapping:

            return path_mapping[data]

        try:

            resolved_path = str(
                Path(data).resolve()
            )

            return path_mapping.get(
                resolved_path,
                data
            )

        except (OSError, ValueError):

            return data

    return data


def preserve_failed_candidate_outputs(
    candidate_directory
):

    failed_outputs_directory = (
        candidate_directory / "failed_outputs"
    )

    failed_outputs_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    preserved_files = []

    if not IMPLEMENTATION_DIR.is_dir():

        return preserved_files

    for source in IMPLEMENTATION_DIR.rglob("*"):

        if not source.is_file():

            continue

        relative_path = source.relative_to(
            IMPLEMENTATION_DIR
        )

        destination = (
            failed_outputs_directory
            / relative_path
        )

        destination.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(
            source,
            destination
        )

        preserved_files.append(
            str(destination.resolve())
        )

    return preserved_files


def execute_candidate(
    candidate,
    candidates_directory
):

    candidate_id = candidate[
        "candidate_id"
    ]

    configuration = deepcopy(
        candidate["configuration"]
    )

    candidate_directory = (
        candidates_directory
        / candidate_id
    )

    candidate_directory.mkdir(
        parents=True,
        exist_ok=False
    )

    configuration_path = save_json(

        configuration,

        candidate_directory
        / "candidate_configuration.json"
    )

    start_time = time.perf_counter()

    current_stage = "Workspace preparation"

    synthesis_status = "NOT_STARTED"

    implementation_status = "NOT_STARTED"

    print("\n" + "=" * 60)

    print(f"EXECUTING {candidate_id}")

    print("=" * 60)

    print(
        f"Iteration: "
        f"{candidate['execution_order']}"
    )

    print(
        f"Effective parameters: "
        f"{candidate['effective_parameters']}"
    )

    for change in candidate[
        "configuration_changes"
    ]:

        print(

            f"{change['parameter']}: "

            f"{change['baseline_value']} -> "

            f"{change['candidate_value']}"
        )

    result = {

        "candidate_id": candidate_id,

        "baseline_snapshot_id": candidate[
            "baseline_snapshot_id"
        ],

        "execution_order": candidate[
            "execution_order"
        ],

        "configuration_signature": candidate[
            "configuration_signature"
        ],

        "effective_parameters": candidate[
            "effective_parameters"
        ],

        "configuration_changes": candidate[
            "configuration_changes"
        ],

        "rtl_parameters_changed": candidate[
            "rtl_parameters_changed"
        ],

        "functional_verification_status": (
            "UNVERIFIED"
        ),

        "post_route_functional_verification": (
            "NOT_PERFORMED"
        ),

        "configuration_report": configuration_path,

        "candidate_directory": str(
            candidate_directory
        )
    }

    try:

        # Prevent stale outputs from previous candidates

        clear_implementation_workspace()

        # ==========================================
        # FPGA-SPECIFIC SYNTHESIS
        # ==========================================

        current_stage = "FPGA-specific synthesis"

        synthesis_status = "RUNNING"

        synthesis_report = run_fpga_synthesis(
            configuration
        )

        if synthesis_report["pipeline_status"] != "SUCCESS":

            raise RuntimeError(
                "Candidate synthesis unsuccessful."
            )

        synthesis_status = "SUCCESS"

        save_json(

            synthesis_report,

            candidate_directory
            / "candidate_synthesis_report.json"
        )

        # ==========================================
        # PACKING, PLACEMENT AND ROUTING
        # ==========================================

        current_stage = "FPGA implementation"

        implementation_status = "RUNNING"

        implementation_report = run_fpga_implementation(

            configuration,

            synthesis_report
        )

        if implementation_report["pipeline_status"] != "SUCCESS":

            raise RuntimeError(
                "Candidate implementation unsuccessful."
            )

        implementation_status = "SUCCESS"

        # ==========================================
        # PRESERVE IMPLEMENTATION ARTIFACTS
        # ==========================================

        current_stage = "Candidate artifact preservation"

        preserved_artifacts, path_mapping = (
            preserve_candidate_artifacts(

                implementation_report,

                candidate_directory
            )
        )

        preserved_synthesis_report = (
            update_preserved_paths(

                synthesis_report,

                path_mapping
            )
        )

        preserved_implementation_report = (
            update_preserved_paths(

                implementation_report,

                path_mapping
            )
        )

        synthesis_report_path = save_json(

            preserved_synthesis_report,

            candidate_directory
            / "candidate_synthesis_report.json"
        )

        implementation_report_path = save_json(

            preserved_implementation_report,

            candidate_directory
            / "candidate_implementation_report.json"
        )

        # Update source paths inside copied JSON reports

        for artifact_name in [

            "timing_report",

            "resource_report",

            "primitive_report",

            "resource_constraint_report"
        ]:

            report_path = Path(
                preserved_artifacts[artifact_name]
            )

            with open(
                report_path,
                "r",
                encoding="utf-8"
            ) as file:

                artifact_report = json.load(file)

            updated_report = update_preserved_paths(

                artifact_report,

                path_mapping
            )

            save_json(
                updated_report,
                report_path
            )

        # ==========================================
        # EXTRACT IMPLEMENTATION METRICS
        # ==========================================

        current_stage = "Candidate metric extraction"

        metrics = extract_implementation_metrics(
            preserved_implementation_report
        )

        metrics_report_path = save_json(

            metrics,

            candidate_directory
            / "candidate_metrics.json"
        )

        # ==========================================
        # SUCCESSFUL CANDIDATE RESULT
        # ==========================================

        result.update({

            "synthesis_status": synthesis_status,

            "implementation_status": (
                implementation_status
            ),

            "execution_status": "SUCCESS",

            "timing_status": implementation_report[
                "timing_status"
            ],

            "resource_status": implementation_report[
                "resource_status"
            ],

            "requirement_status": implementation_report[
                "requirement_status"
            ],

            "achieved_fmax_mhz": implementation_report[
                "timing_analysis"
            ]["minimum_reported_fmax_mhz"],

            "synthesis_report": synthesis_report_path,

            "implementation_report": (
                implementation_report_path
            ),

            "metrics_report": metrics_report_path,

            "preserved_artifacts": preserved_artifacts,

            "total_preserved_artifacts": len(
                preserved_artifacts
            ),

            "error": None
        })

        print(
            f"\n{candidate_id}: "
            "Implementation completed successfully."
        )

    except Exception as error:

        if synthesis_status == "RUNNING":

            synthesis_status = "FAILED"

        if implementation_status == "RUNNING":

            implementation_status = "FAILED"

        error_details = {

            "failed_stage": current_stage,

            "error_type": type(error).__name__,

            "error_message": str(error)
        }

        try:

            preserved_files = (
                preserve_failed_candidate_outputs(
                    candidate_directory
                )
            )

        except Exception as preservation_error:

            preserved_files = []

            error_details[
                "artifact_preservation_error"
            ] = str(preservation_error)

        result.update({

            "synthesis_status": synthesis_status,

            "implementation_status": (
                implementation_status
            ),

            "execution_status": "FAILED",

            "timing_status": "NOT_AVAILABLE",

            "resource_status": "NOT_AVAILABLE",

            "requirement_status": "NOT_EVALUATED",

            "achieved_fmax_mhz": None,

            "error": error_details,

            "preserved_failed_outputs": (
                preserved_files
            )
        })

        save_json(

            error_details,

            candidate_directory
            / "candidate_error_report.json"
        )

        print(f"\n{candidate_id}: FAILED")

        print(f"Failed stage: {current_stage}")

        print(f"Error: {error}")

        print(
            "Continuing with the next candidate."
        )

    result["execution_time_seconds"] = round(

        time.perf_counter() - start_time,

        4
    )

    result_path = (

        candidate_directory
        / "candidate_result.json"
    )

    save_json(
        result,
        result_path
    )

    return result


def update_execution_summary(report):

    results = report[
        "candidate_results"
    ]

    successful = [

        result

        for result in results

        if result["execution_status"] == "SUCCESS"
    ]

    failed = [

        result

        for result in results

        if result["execution_status"] == "FAILED"
    ]

    requirement_passed = [

        result

        for result in successful

        if result["requirement_status"] == "PASS"
    ]

    requirement_failed = [

        result

        for result in successful

        if result["requirement_status"] == "FAIL"
    ]

    requirement_incomplete = [

        result

        for result in successful

        if result["requirement_status"] not in [
            "PASS",
            "FAIL"
        ]
    ]

    report["attempted_candidates"] = len(results)

    report["successful_candidates"] = len(
        successful
    )

    report["failed_candidates"] = len(
        failed
    )

    report["requirement_passed_candidates"] = len(
        requirement_passed
    )

    report["requirement_failed_candidates"] = len(
        requirement_failed
    )

    report["requirement_incomplete_candidates"] = len(
        requirement_incomplete
    )

    report["remaining_candidates"] = (

        report["planned_iterations"]

        - len(results)
    )

    total_generated = report[
        "total_generated_candidates"
    ]

    if total_generated > 0:

        report["attempted_coverage_percent"] = round(

            len(results)
            / total_generated
            * 100,

            4
        )

        report["successful_coverage_percent"] = round(

            len(successful)
            / total_generated
            * 100,

            4
        )

    else:

        report["attempted_coverage_percent"] = 0.0

        report["successful_coverage_percent"] = 0.0


def execute_exploration(plan):

    baseline = load_baseline_configuration()

    validate_exploration_plan(
        plan,
        baseline
    )

    directories = create_exploration_directory(
        baseline["snapshot_id"]
    )

    run_directory = directories[
        "run_directory"
    ]

    candidates_directory = directories[
        "candidates_directory"
    ]

    execution_report_path = (

        run_directory
        / "exploration_execution_report.json"
    )

    save_json(

        plan,

        run_directory
        / "exploration_plan.json"
    )

    save_json(

        baseline["configuration"],

        run_directory
        / "baseline_configuration.json"
    )

    report = {

        "exploration_run_id": directories[
            "run_id"
        ],

        "baseline_snapshot_id": baseline[
            "snapshot_id"
        ],

        "target": deepcopy(
            plan["target"]
        ),

        "optimisation_objective": plan[
            "optimisation_objective"
        ],

        "exploration_strategy": plan[
            "exploration_strategy"
        ],

        "maximum_iterations": plan[
            "maximum_iterations"
        ],

        "total_generated_candidates": plan[
            "total_generated_candidates"
        ],

        "planned_iterations": plan[
            "planned_iterations"
        ],

        "started_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "run_directory": str(run_directory),

        "execution_status": "RUNNING",

        "candidate_results": []
    }

    start_time = time.perf_counter()

    update_execution_summary(report)

    save_json(
        report,
        execution_report_path
    )

    # Back up the current implementation workspace
    # so exploration does not replace its contents.

    workspace_backup = (
        run_directory / "workspace_backup"
    )

    workspace_existed = IMPLEMENTATION_DIR.is_dir()

    if workspace_existed:

        shutil.copytree(

            IMPLEMENTATION_DIR,

            workspace_backup
        )

    print("\n" + "=" * 60)

    print("AUTOMATED FPGA DESIGN SPACE EXPLORATION")

    print("=" * 60)

    print(
        f"\nExploration run: "
        f"{directories['run_id']}"
    )

    print(
        f"Baseline snapshot: "
        f"{baseline['snapshot_id']}"
    )

    print(
        f"Planned iterations: "
        f"{plan['planned_iterations']}"
    )

    try:

        for candidate in plan[
            "selected_candidates"
        ]:

            result = execute_candidate(

                candidate,

                candidates_directory
            )

            report["candidate_results"].append(
                result
            )

            update_execution_summary(report)

            # Save progress after every candidate

            save_json(

                report,

                execution_report_path
            )

        if report["attempted_candidates"] == 0:

            report["execution_status"] = (
                "NO_CANDIDATES"
            )

        elif report["failed_candidates"] == 0:

            report["execution_status"] = (
                "COMPLETED"
            )

        elif report["successful_candidates"] == 0:

            report["execution_status"] = (
                "ALL_CANDIDATES_FAILED"
            )

        else:

            report["execution_status"] = (
                "COMPLETED_WITH_FAILURES"
            )

    except KeyboardInterrupt:

        report["execution_status"] = "CANCELLED"

        print("\nExploration cancelled by user.")

    except Exception as error:

        report["execution_status"] = "FAILED"

        report["exploration_error"] = {

            "error_type": type(error).__name__,

            "error_message": str(error)
        }

        print(f"\nExploration failed: {error}")

    finally:

        # Restore the original implementation workspace

        try:

            if IMPLEMENTATION_DIR.exists():

                shutil.rmtree(
                    IMPLEMENTATION_DIR
                )

            if workspace_existed:

                shutil.copytree(

                    workspace_backup,

                    IMPLEMENTATION_DIR
                )

                shutil.rmtree(
                    workspace_backup
                )

            report["workspace_restoration_status"] = (
                "SUCCESS"
            )

        except Exception as error:

            report["workspace_restoration_status"] = (
                "FAILED"
            )

            report["workspace_restoration_error"] = str(
                error
            )

            report["execution_status"] = (
                "WORKSPACE_RESTORATION_FAILED"
            )

        report["completed_at"] = datetime.now(
            timezone.utc
        ).isoformat()

        report["total_execution_time_seconds"] = round(

            time.perf_counter() - start_time,

            4
        )

        update_execution_summary(report)

        save_json(

            report,

            execution_report_path
        )

        latest_exploration = {

            "exploration_run_id": directories[
                "run_id"
            ],

            "baseline_snapshot_id": baseline[
                "snapshot_id"
            ],

            "run_directory": str(run_directory),

            "execution_report": str(
                execution_report_path
            ),

            "execution_status": report[
                "execution_status"
            ]
        }

        save_json(

            latest_exploration,

            EXPLORATION_DIR
            / "latest_exploration.json"
        )

    return report


def print_execution_summary(report):

    print("\n" + "=" * 60)

    print("EXPLORATION EXECUTION SUMMARY")

    print("=" * 60)

    print(
        f"\nExploration run: "
        f"{report['exploration_run_id']}"
    )

    print(
        f"Target FPGA: "
        f"{report['target']['device']}"
    )

    print(
        f"Exploration strategy: "
        f"{report['exploration_strategy']}"
    )

    print(
        f"\nGenerated candidates: "
        f"{report['total_generated_candidates']}"
    )

    print(
        f"Planned iterations: "
        f"{report['planned_iterations']}"
    )

    print(
        f"Attempted candidates: "
        f"{report['attempted_candidates']}"
    )

    print(
        f"Successful candidates: "
        f"{report['successful_candidates']}"
    )

    print(
        f"Failed candidates: "
        f"{report['failed_candidates']}"
    )

    print(
        f"Remaining candidates: "
        f"{report['remaining_candidates']}"
    )

    print(
        f"\nRequirements passed: "
        f"{report['requirement_passed_candidates']}"
    )

    print(
        f"Requirements failed: "
        f"{report['requirement_failed_candidates']}"
    )

    print(
        f"Requirements incompletely evaluated: "
        f"{report['requirement_incomplete_candidates']}"
    )

    print(
        f"\nAttempted coverage: "
        f"{report['attempted_coverage_percent']:.2f}%"
    )

    print(
        f"Successful coverage: "
        f"{report['successful_coverage_percent']:.2f}%"
    )

    print("\n--- CANDIDATE RESULTS ---")

    for result in report[
        "candidate_results"
    ]:

        print("\n" + "-" * 50)

        print(
            f"Candidate: "
            f"{result['candidate_id']}"
        )

        print(
            f"Effective parameters: "
            f"{result['effective_parameters']}"
        )

        print(
            f"Execution status: "
            f"{result['execution_status']}"
        )

        print(
            f"Timing status: "
            f"{result['timing_status']}"
        )

        print(
            f"Resource status: "
            f"{result['resource_status']}"
        )

        print(
            f"Requirement status: "
            f"{result['requirement_status']}"
        )

        fmax = result["achieved_fmax_mhz"]

        if fmax is not None:

            print(
                f"Achieved Fmax: "
                f"{fmax:.3f} MHz"
            )

        else:

            print("Achieved Fmax: Not available")

        print(
            f"Execution time: "
            f"{result['execution_time_seconds']:.2f} seconds"
        )

    print(
        f"\nTotal execution time: "
        f"{report['total_execution_time_seconds']:.2f} seconds"
    )

    print(
        f"Workspace restoration: "
        f"{report['workspace_restoration_status']}"
    )

    print(
        f"Exploration status: "
        f"{report['execution_status']}"
    )

    print(
        f"\nExploration results directory: "
        f"{report['run_directory']}"
    )

    print(
        "\nCandidate comparison and ranking: Pending"
    )


if __name__ == "__main__":

    exploration_plan = load_exploration_plan()

    execution_report = execute_exploration(
        exploration_plan
    )

    print_execution_summary(
        execution_report
    )