
import json
import re
import hashlib

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from implementation.baseline_manager import (
    extract_implementation_metrics
)

from optimization.candidate_generator import (
    validate_fixed_configuration
)

from optimization.configuration_selector import (
    load_latest_optimization_report,
    get_selection_options,
    get_automatic_primary_option,
    validate_selection_provenance
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

BASELINE_DIR = OUTPUT_DIR / "baseline"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"

REQUIRED_ARTIFACTS = [
    "mapped_netlist",
    "synthesis_log",
    "routed_netlist",
    "routed_configuration",
    "pnr_report",
    "pnr_log",
    "timing_report",
    "resource_report",
    "primitive_report",
    "resource_constraint_report"
]

def load_json(file_path):

    file_path = Path(file_path)

    if not file_path.is_file():

        raise FileNotFoundError(
            f"Required file not found: {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:

        return json.load(file)

def save_json(data, file_path):

    file_path = Path(file_path)

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(file_path, "w", encoding="utf-8") as file:

        json.dump(data, file, indent=4)

    return str(file_path.resolve())

def require_match(actual, expected, label):

    if actual != expected:

        raise ValueError(
            f"Configuration consistency mismatch: {label}"
        )

def validate_file(file_path, allowed_directory):

    path = Path(file_path).resolve()

    allowed_directory = Path(
        allowed_directory
    ).resolve()

    if allowed_directory not in path.parents:

        raise ValueError(
            f"File outside permitted directory: {path}"
        )

    if not path.is_file():

        raise FileNotFoundError(
            f"Required preserved file missing: {path}"
        )

    if path.stat().st_size == 0:

        raise ValueError(
            f"Preserved file is empty: {path}"
        )

    return str(path)

def calculate_file_hash(file_path):

    digest = hashlib.sha256()

    with open(file_path, "rb") as file:

        for chunk in iter(
            lambda: file.read(65536),
            b""
        ):

            digest.update(chunk)

    return digest.hexdigest()

def create_file_record(file_path):

    path = Path(file_path).resolve()

    return {

        "path": str(path),

        "size_bytes": path.stat().st_size,

        "sha256": calculate_file_hash(path)
    }

def get_run_directory(report):

    run_id = report["exploration_run_id"]

    if not re.fullmatch(
        r"EXPLORATION_\d{8}_\d{6}_\d{6}",
        run_id
    ):

        raise ValueError(
            "Invalid exploration run ID."
        )

    expected_directory = (
        EXPLORATION_DIR / "runs" / run_id
    ).resolve()

    actual_directory = Path(
        report["run_directory"]
    ).resolve()

    require_match(
        actual_directory,
        expected_directory,
        "Exploration run directory"
    )

    if not expected_directory.is_dir():

        raise FileNotFoundError(
            "Exploration run directory is missing."
        )

    return expected_directory

def load_latest_selection_report():

    pointer = load_json(

        EXPLORATION_DIR
        / "latest_configuration_selection.json"
    )

    report_path = validate_file(

        pointer["report_path"],

        EXPLORATION_DIR / "runs"
    )

    report = load_json(report_path)

    run_directory = get_run_directory(report)

    require_match(

        Path(report_path).resolve(),

        run_directory
        / "configuration_selection_report.json",

        "Selection report path"
    )

    for key in [

        "exploration_run_id",

        "baseline_snapshot_id",

        "selected_candidate_id",

        "selection_status"
    ]:

        require_match(
            pointer[key],
            report[key],
            key
        )

    for key, default in [
        ("selection_method", "MANUAL_CLI"),
        ("automatic_selection_authorized", False)
    ]:
        if key in pointer:
            require_match(
                pointer[key],
                report.get(key, default),
                key
            )

    return report

def validate_selection_report(selection_report):

    run_directory = get_run_directory(
        selection_report
    )

    optimization_report = (
        load_latest_optimization_report()
    )

    for key in [

        "exploration_run_id",

        "baseline_snapshot_id",

        "target",

        "optimisation_objective",

        "analysis_only"
    ]:

        require_match(

            selection_report[key],

            optimization_report[key],

            key
        )

    require_match(

        run_directory,

        get_run_directory(optimization_report),

        "Optimization run directory"
    )

    options = get_selection_options(
        optimization_report
    )

    selection_method = validate_selection_provenance(
        selection_report
    )

    require_match(

        selection_report[
            "available_configuration_ids"
        ],

        [
            option["candidate_id"]
            for option in options
        ],

        "Available configuration IDs"
    )

    require_match(

        selection_report[
            "available_configuration_count"
        ],

        len(options),

        "Available configuration count"
    )

    status = selection_report[
        "selection_status"
    ]

    if status in [

        "SKIPPED_BY_USER",

        "NO_CONFIGURATIONS_AVAILABLE",

        "NO_AUTOMATIC_SELECTION_AVAILABLE"
    ]:

        require_match(

            selection_report["user_confirmed"],

            False,

            "User confirmation"
        )

        require_match(

            selection_report[
                "selected_configuration"
            ],

            None,

            "Unconfirmed configuration"
        )

        require_match(

            selection_report[
                "selected_candidate_id"
            ],

            None,

            "Unconfirmed candidate ID"
        )

        if status == "NO_AUTOMATIC_SELECTION_AVAILABLE":

            if selection_method != "AUTOMATIC_PRIMARY_RECOMMENDATION":
                raise ValueError(
                    "No automatic selection report has invalid provenance."
                )

            if get_automatic_primary_option(
                optimization_report
            ) is not None:
                raise ValueError(
                    "Automatic selection was omitted despite an eligible "
                    "primary recommendation."
                )

        return False

    if status != "SELECTION_CONFIRMED":

        raise ValueError(
            "Configuration selection is incomplete."
        )

    if (
        selection_method == "MANUAL_CLI"
        and selection_report["user_confirmed"] is not True
    ):

        raise ValueError(
            "Configuration selection is not confirmed."
        )

    selected_id = selection_report[
        "selected_candidate_id"
    ]

    selected_option = selection_report[
        "selected_configuration"
    ]

    matching_options = [

        option

        for option in options

        if option["candidate_id"] == selected_id
    ]

    if len(matching_options) != 1:

        raise ValueError(
            "Selected configuration is not available."
        )

    require_match(

        selected_option,

        matching_options[0],

        "Selected verification option"
    )

    if selection_method == "AUTOMATIC_PRIMARY_RECOMMENDATION":

        automatic_option = get_automatic_primary_option(
            optimization_report
        )

        if automatic_option is None:
            raise ValueError(
                "Automatic selection has no eligible primary recommendation."
            )

        require_match(
            selected_id,
            optimization_report["primary_selection"][
                "selected_candidate_id"
            ],
            "Primary candidate identity"
        )

        require_match(
            selected_option,
            automatic_option,
            "Authorized primary recommendation"
        )

    return True

def validate_implementation_configuration(
    configuration,
    implementation_report
):

    if implementation_report[
        "pipeline_status"
    ] != "SUCCESS":

        raise ValueError(
            "Preserved implementation was unsuccessful."
        )

    fields = {

        "target": "target",

        "design": "design",

        "requirements": "requirements",

        "rtl_parameters": "rtl_parameters",

        "advanced_configuration": "advanced",

        "constraints": "constraints"
    }

    for report_key, config_key in fields.items():

        require_match(

            implementation_report[report_key],

            configuration[config_key],

            report_key
        )

def validate_preserved_artifacts(
    artifacts,
    artifacts_directory
):

    validated_artifacts = {}

    for name in REQUIRED_ARTIFACTS:

        if name not in artifacts:

            raise ValueError(
                f"Required artifact not registered: {name}"
            )

        validated_path = validate_file(

            artifacts[name],

            artifacts_directory
        )

        validated_artifacts[name] = (
            create_file_record(validated_path)
        )

    paths = [

        record["path"]

        for record in validated_artifacts.values()
    ]

    if len(paths) != len(set(paths)):

        raise ValueError(
            "Duplicate preserved artifact paths."
        )

    return validated_artifacts

def recover_baseline_snapshot(
    selection_report,
    run_directory
):

    snapshot_id = selection_report[
        "baseline_snapshot_id"
    ]

    if not re.fullmatch(
        r"\d{8}_\d{6}_\d{6}",
        snapshot_id
    ):

        raise ValueError(
            "Invalid baseline snapshot ID."
        )

    snapshot_directory = (
        BASELINE_DIR / snapshot_id
    ).resolve()

    configuration_path = (

        snapshot_directory
        / "baseline_configuration.json"
    )

    implementation_path = (

        snapshot_directory
        / "baseline_implementation_report.json"
    )

    metrics_path = (

        snapshot_directory
        / "baseline_metrics.json"
    )

    configuration = load_json(
        configuration_path
    )

    implementation_report = load_json(
        implementation_path
    )

    baseline_report = load_json(
        metrics_path
    )

    require_match(

        baseline_report["snapshot_id"],

        snapshot_id,

        "Baseline snapshot ID"
    )

    require_match(

        baseline_report["implementation_type"],

        "BASELINE",

        "Baseline implementation type"
    )

    require_match(

        configuration,

        load_json(
            run_directory
            / "baseline_configuration.json"
        ),

        "Exploration baseline configuration"
    )

    require_match(

        configuration["target"],

        selection_report["target"],

        "Baseline FPGA target"
    )

    validate_implementation_configuration(

        configuration,

        implementation_report
    )

    metrics = baseline_report["metrics"]

    require_match(

        metrics,

        extract_implementation_metrics(
            implementation_report
        ),

        "Baseline implementation metrics"
    )

    rtl_files = baseline_report[
        "preserved_rtl_files"
    ]

    require_match(

        len(rtl_files),

        len(configuration["design"]["rtl_files"]),

        "Preserved RTL file count"
    )

    if not rtl_files:

        raise ValueError(
            "No preserved RTL files available."
        )

    validated_rtl = []

    original_rtl = configuration[
        "design"
    ]["rtl_files"]

    for index, file_path in enumerate(rtl_files):

        path = validate_file(

            file_path,

            snapshot_directory / "rtl"
        )

        expected_name = (

            f"{index}_"

            f"{Path(original_rtl[index]).name}"
        )

        require_match(

            Path(path).name,

            expected_name,

            "Preserved RTL filename"
        )

        validated_rtl.append(
            create_file_record(path)
        )

    constraint_file = baseline_report[
        "preserved_constraint_file"
    ]

    original_constraint = configuration[
        "constraints"
    ]["file"]

    if bool(constraint_file) != bool(original_constraint):

        raise ValueError(
            "Preserved constraint availability mismatch."
        )

    constraint_record = None

    if constraint_file:

        constraint_path = validate_file(

            constraint_file,

            snapshot_directory / "artifacts"
        )

        constraint_record = create_file_record(
            constraint_path
        )

    return {

        "snapshot_directory": str(
            snapshot_directory
        ),

        "configuration": configuration,

        "configuration_report": str(
            configuration_path
        ),

        "implementation_report": implementation_report,

        "implementation_report_path": str(
            implementation_path
        ),

        "metrics": metrics,

        "metrics_report": str(metrics_path),

        "preserved_artifacts": baseline_report[
            "preserved_artifacts"
        ],

        "artifacts_directory": str(
            snapshot_directory / "artifacts"
        ),

        "preserved_rtl_files": validated_rtl,

        "preserved_constraint_file": constraint_record
    }

def recover_candidate(
    selection_report,
    baseline,
    run_directory
):

    selected_id = selection_report[
        "selected_candidate_id"
    ]

    selected_option = selection_report[
        "selected_configuration"
    ]

    if not re.fullmatch(
        r"CANDIDATE_\d{5,}",
        selected_id
    ):

        raise ValueError(
            "Invalid selected candidate ID."
        )

    candidate_directory = (

        run_directory

        / "candidates"

        / selected_id

    ).resolve()

    require_match(

        Path(
            selected_option["candidate_directory"]
        ).resolve(),

        candidate_directory,

        "Candidate directory"
    )

    configuration_path = (

        candidate_directory
        / "candidate_configuration.json"
    )

    require_match(

        Path(
            selected_option["configuration_report"]
        ).resolve(),

        configuration_path,

        "Candidate configuration report"
    )

    result = load_json(

        candidate_directory
        / "candidate_result.json"
    )

    require_match(

        result["candidate_id"],

        selected_id,

        "Candidate result ID"
    )

    require_match(

        result["baseline_snapshot_id"],

        selection_report["baseline_snapshot_id"],

        "Candidate baseline snapshot"
    )

    require_match(

        result["execution_status"],

        "SUCCESS",

        "Candidate execution status"
    )

    for key in [

        "effective_parameters",

        "rtl_parameters_changed"
    ]:

        require_match(

            result[key],

            selected_option[key],

            key
        )

    execution_report = load_json(

        run_directory
        / "exploration_execution_report.json"
    )

    for key in [

        "exploration_run_id",

        "baseline_snapshot_id",

        "target"
    ]:

        require_match(

            execution_report[key],

            selection_report[key],

            key
        )

    matching_results = [

        item

        for item in execution_report[
            "candidate_results"
        ]

        if item["candidate_id"] == selected_id
    ]

    if len(matching_results) != 1:

        raise ValueError(
            "Candidate execution record is missing."
        )

    require_match(

        result,

        matching_results[0],

        "Candidate execution record"
    )

    configuration = load_json(
        configuration_path
    )

    validate_fixed_configuration(

        baseline["configuration"],

        configuration
    )

    plan = load_json(

        run_directory
        / "exploration_plan.json"
    )

    planned_candidates = [

        item

        for item in plan["selected_candidates"]

        if item["candidate_id"] == selected_id
    ]

    if len(planned_candidates) != 1:

        raise ValueError(
            "Candidate exploration plan is missing."
        )

    require_match(

        configuration,

        planned_candidates[0]["configuration"],

        "Planned candidate configuration"
    )

    require_match(

        result["configuration_signature"],

        planned_candidates[0][
            "configuration_signature"
        ],

        "Candidate configuration signature"
    )

    implementation_path = validate_file(

        result["implementation_report"],

        candidate_directory
    )

    metrics_path = validate_file(

        result["metrics_report"],

        candidate_directory
    )

    implementation_report = load_json(
        implementation_path
    )

    metrics = load_json(metrics_path)

    validate_implementation_configuration(

        configuration,

        implementation_report
    )

    require_match(

        metrics,

        extract_implementation_metrics(
            implementation_report
        ),

        "Candidate implementation metrics"
    )

    return {

        "configuration": configuration,

        "configuration_report": str(
            configuration_path
        ),

        "implementation_report": implementation_report,

        "implementation_report_path": implementation_path,

        "metrics": metrics,

        "metrics_report": metrics_path,

        "preserved_artifacts": result[
            "preserved_artifacts"
        ],

        "artifacts_directory": str(

            candidate_directory / "artifacts"
        ),

        "candidate_directory": str(
            candidate_directory
        )
    }

def validate_selected_requirements(metrics):

    status = metrics["status"]

    require_match(

        status["pipeline_status"],

        "SUCCESS",

        "Implementation pipeline status"
    )

    for key in [

        "timing_status",

        "resource_status",

        "requirement_status",

        "physical_capacity_status"
    ]:

        require_match(

            status[key],

            "PASS",

            key
        )

def validate_expected_metrics(
    selected_option,
    metrics
):

    expected_metrics = selected_option[
        "expected_raw_metrics"
    ]

    performance = metrics["performance"]

    for key in [

        "achieved_fmax_mhz",

        "minimum_clock_period_ns",

        "timing_margin_ns"
    ]:

        if key in expected_metrics:

            require_match(

                performance[key],

                expected_metrics[key],

                f"Expected metric: {key}"
            )

    resource_names = {

        "ECP5": {

            "logic_utilization": "TRELLIS_COMB",

            "ff_utilization": "TRELLIS_FF",

            "dsp_multiplier_utilization": "MULT18X18D",

            "dsp_alu_utilization": "ALU54B",

            "bram_utilization": "DP16KD"
        },

        "iCE40": {

            "logic_utilization": "ICESTORM_LC",

            "dsp_utilization": "SB_MAC16",

            "bram_utilization": "ICESTORM_RAM"
        }
    }

    native_resources = metrics[
        "physical_resources"
    ]["native_utilization"]

    family = metrics["target"]["family"]

    for metric_name, resource_name in (
        resource_names.get(family, {}).items()
    ):

        if metric_name not in expected_metrics:

            continue

        resource = native_resources.get(
            resource_name
        )

        actual = None

        if resource and resource["available"] > 0:

            actual = (

                resource["used"]

                / resource["available"]

                * 100
            )

        expected = expected_metrics[metric_name]

        if actual is None or expected is None:

            require_match(
                actual,
                expected,
                metric_name
            )

        elif abs(actual - expected) > 1e-9:

            raise ValueError(
                f"Expected resource metric mismatch: "
                f"{metric_name}"
            )

def create_reimplementation_configuration(
    configuration,
    baseline
):

    recovered_configuration = deepcopy(
        configuration
    )

    recovered_configuration["design"]["rtl_files"] = [

        record["path"]

        for record in baseline[
            "preserved_rtl_files"
        ]
    ]

    constraint_record = baseline[
        "preserved_constraint_file"
    ]

    recovered_configuration["constraints"]["file"] = (

        constraint_record["path"]

        if constraint_record

        else None
    )

    return recovered_configuration

def recover_configuration(selection_report=None):

    if selection_report is None:

        selection_report = (
            load_latest_selection_report()
        )

    selection_valid = validate_selection_report(
        selection_report
    )

    run_directory = get_run_directory(
        selection_report
    )

    report = {

        "project": "FPGA Optimization Platform",

        "stage": "2.10.2",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": selection_report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": selection_report[
            "baseline_snapshot_id"
        ],

        "target": deepcopy(
            selection_report["target"]
        ),

        "optimisation_objective": selection_report[
            "optimisation_objective"
        ],

        "analysis_only": selection_report[
            "analysis_only"
        ],

        "selected_candidate_id": selection_report[
            "selected_candidate_id"
        ],

        "selection_status": selection_report[
            "selection_status"
        ],

        "user_confirmed": selection_report[
            "user_confirmed"
        ],

        "selection_method": selection_report.get(
            "selection_method", "MANUAL_CLI"
        ),

        "automatic_selection_authorized": selection_report.get(
            "automatic_selection_authorized", False
        ),

        "configuration_type": None,

        "original_configuration": None,

        "reimplementation_configuration": None,

        "expected_implementation_metrics": None,

        "preserved_artifacts": {},

        "preserved_rtl_files": [],

        "preserved_constraint_file": None,

        "total_validated_artifacts": 0,

        "configuration_consistency_status": (
            "NOT_PERFORMED"
        ),

        "artifact_validation_status": (
            "NOT_PERFORMED"
        ),

        "configuration_recovery_status": (
            "NOT_STARTED"
        ),

        "rtl_verification_status": "NOT_PERFORMED",

        "reimplementation_status": "NOT_PERFORMED",

        "final_acceptance_status": "NOT_PERFORMED",

        "deployment_ready": False,

        "run_directory": str(run_directory),

        "limitations": [

            "File hashes are recorded at recovery time.",

            "Historical file integrity cannot be proven "
            "without hashes recorded during exploration.",

            "Functional verification and fresh "
            "implementation remain pending."
        ]
    }

    if not selection_valid:

        report["configuration_recovery_status"] = (
            "SKIPPED_NO_CONFIRMED_SELECTION"
        )

        return report

    baseline = recover_baseline_snapshot(

        selection_report,

        run_directory
    )

    selected_option = selection_report[
        "selected_configuration"
    ]

    selected_id = selection_report[
        "selected_candidate_id"
    ]

    if selected_id == "BASELINE":

        require_match(

            selected_option["configuration_type"],

            "BASELINE",

            "Configuration type"
        )

        recovered = baseline

        configuration_type = "BASELINE"

    else:

        require_match(

            selected_option["configuration_type"],

            "CANDIDATE",

            "Configuration type"
        )

        recovered = recover_candidate(

            selection_report,

            baseline,

            run_directory
        )

        configuration_type = "CANDIDATE"

    configuration = recovered["configuration"]

    metrics = recovered["metrics"]

    require_match(

        configuration["target"],

        selection_report["target"],

        "Selected FPGA target"
    )

    require_match(

        configuration["requirements"][
            "optimisation_objective"
        ],

        selection_report["optimisation_objective"],

        "Optimization objective"
    )

    require_match(

        configuration["constraints"]["analysis_only"],

        selection_report["analysis_only"],

        "Analysis-only status"
    )

    validate_selected_requirements(metrics)

    validate_expected_metrics(

        selected_option,

        metrics
    )

    artifacts = validate_preserved_artifacts(

        recovered["preserved_artifacts"],

        recovered["artifacts_directory"]
    )

    reimplementation_configuration = (
        create_reimplementation_configuration(

            configuration,

            baseline
        )
    )

    report.update({

        "configuration_type": configuration_type,

        "selected_configuration": deepcopy(
            selected_option
        ),

        "original_configuration": deepcopy(
            configuration
        ),

        "reimplementation_configuration": (
            reimplementation_configuration
        ),

        "effective_parameters": deepcopy(

            selected_option["effective_parameters"]
        ),

        "rtl_parameters_changed": selected_option[
            "rtl_parameters_changed"
        ],

        "expected_implementation_metrics": deepcopy(
            metrics
        ),

        "expected_raw_metrics": deepcopy(

            selected_option["expected_raw_metrics"]
        ),

        "source_configuration_report": recovered[
            "configuration_report"
        ],

        "source_implementation_report": recovered[
            "implementation_report_path"
        ],

        "source_metrics_report": recovered[
            "metrics_report"
        ],

        "baseline_snapshot_directory": baseline[
            "snapshot_directory"
        ],

        "preserved_artifacts": artifacts,

        "preserved_rtl_files": baseline[
            "preserved_rtl_files"
        ],

        "preserved_constraint_file": baseline[
            "preserved_constraint_file"
        ],

        "total_validated_artifacts": len(artifacts),

        "configuration_consistency_status": "PASSED",

        "artifact_validation_status": "PASSED",

        "configuration_recovery_status": "COMPLETED"
    })

    return report

def print_recovery_report(report):

    print("\n" + "=" * 60)

    print("STAGE 2.10.2: CONFIGURATION RECOVERY")

    print("=" * 60)

    fields = {

        "Selected configuration": "selected_candidate_id",

        "Configuration type": "configuration_type",

        "User confirmation": "user_confirmed",

        "Configuration consistency": (
            "configuration_consistency_status"
        ),

        "Artifact validation": (
            "artifact_validation_status"
        ),

        "Validated implementation artifacts": (
            "total_validated_artifacts"
        ),

        "Configuration recovery": (
            "configuration_recovery_status"
        ),

        "RTL verification": "rtl_verification_status",

        "Reimplementation": "reimplementation_status",

        "Final acceptance": "final_acceptance_status",

        "Deployment ready": "deployment_ready"
    }

    for label, key in fields.items():

        print(f"{label}: {report[key]}")

    print(

        f"Preserved RTL files: "

        f"{len(report['preserved_rtl_files'])}"
    )

    if report[
        "configuration_recovery_status"
    ] == "COMPLETED":

        print("\nRecovered FPGA configuration:")

        configuration = report[
            "reimplementation_configuration"
        ]

        print(

            f"FPGA family: "

            f"{configuration['target']['family']}"
        )

        print(

            f"FPGA device: "

            f"{configuration['target']['device']}"
        )

        print(

            f"Effective RTL parameters: "

            f"{report['effective_parameters']}"
        )

        print(

            f"DSP mapping: "

            f"{configuration['advanced']['dsp_mapping']}"
        )

        print(

            f"BRAM mapping: "

            f"{configuration['advanced']['bram_mapping']}"
        )

def save_recovery_report(report):

    run_directory = get_run_directory(report)

    report_path = save_json(

        report,

        run_directory
        / "configuration_recovery_report.json"
    )

    pointer = {

        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": report[
            "selected_candidate_id"
        ],

        "report_path": report_path,

        "configuration_recovery_status": report[
            "configuration_recovery_status"
        ]
    }

    save_json(

        pointer,

        EXPLORATION_DIR
        / "latest_configuration_recovery.json"
    )

    print(

        f"\nConfiguration recovery report saved: "

        f"{report_path}"
    )

    return report_path

if __name__ == "__main__":

    pointer_path = (

        EXPLORATION_DIR
        / "latest_configuration_recovery.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        recovery_report = recover_configuration()

        print_recovery_report(recovery_report)

        save_recovery_report(recovery_report)

    except KeyboardInterrupt:

        print("\nConfiguration recovery cancelled.")

        raise SystemExit(130)

    except Exception as error:

        print(

            f"\nConfiguration recovery failed: {error}"
        )

        raise SystemExit(1)
