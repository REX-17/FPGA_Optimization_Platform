import sys
import json
import math
import tempfile
import subprocess

from pathlib import Path
from copy import deepcopy
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))


from optimization import candidate_generator as cg
from optimization import exploration_strategy as es
from optimization import exploration_engine as ee
from optimization import candidate_manager as cm
from optimization import eligibility_evaluator as el
from optimization import metric_normalizer as mn
from optimization import objective_scorer as os
from optimization import pareto_analyzer as pa
from optimization import candidate_ranker as cr
from optimization import recommendation_engine as re

from error_handler import (
    run_tool,
    raise_tool_error,
    ToolExecutionError
)


# ==================================================
# COMMON TEST UTILITIES
# ==================================================

def require(condition, message):

    if not condition:
        raise AssertionError(message)


def expect_error(error_type, function, *args, **kwargs):

    try:

        function(*args, **kwargs)

    except error_type:

        return

    raise AssertionError(
        f"{function.__name__} did not raise "
        f"{error_type.__name__}"
    )


def write_json(path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        json.dumps(data, indent=4),
        encoding="utf-8"
    )

    return path


def make_configuration():

    return {

        "target": {
            "family": "ECP5",
            "device": "LFE5U-45F"
        },

        "design": {
            "top_module": "test_design",
            "rtl_files": ["test_design.v"]
        },

        "requirements": {
            "target_frequency_mhz": 50,
            "target_period_ns": 20,
            "optimisation_objective": "Balanced",
            "resource_limits_percent": {
                "LUT": 100,
                "FF": 100,
                "DSP": 100,
                "BRAM": 100
            }
        },

        "constraints": {
            "file": None,
            "analysis_only": True
        },

        "capabilities": {
            "dsp_supported": True,
            "bram_supported": True
        },

        "toolchain": {
            "constraint_extension": ".lpf"
        },

        "rtl_parameters": {
            "overrides": {},
            "exploration_ranges": {
                "WIDTH": [8, 16, 16, 32]
            }
        },

        "advanced": {
            "package": None,
            "speed_grade": None,
            "synthesis_strategy": "Default",
            "dsp_mapping": "Auto",
            "bram_mapping": "Auto",
            "pnr_effort": "Standard",
            "max_iterations": 5,
            "exploration_strategy": "Quick",
            "placement_seed": 1
        }
    }


def make_parameter_report():

    return {

        "top_module": "test_design",

        "total_parameters": 1,

        "parameters": {
            "WIDTH": {
                "name": "WIDTH",
                "raw_default_value": "00010000",
                "decoded_unsigned_value": 16,
                "integer_override_supported": True
            }
        }
    }


def make_candidate_report():

    return cg.generate_candidates(
        make_configuration(),
        make_parameter_report(),
        "20261212_120000_000001"
    )


# ==================================================
# T1 - CANDIDATE GENERATION
# ==================================================

def test_candidate_generation(workspace):

    configuration = make_configuration()

    original = deepcopy(configuration)

    result = cg.generate_candidates(
        configuration,
        make_parameter_report(),
        "20261212_120000_000001"
    )

    require(
        result["generation_status"] == "COMPLETED",
        "Candidate generation unsuccessful"
    )

    require(
        result["parameter_combinations"] == 3,
        "Duplicate parameter values not removed"
    )

    require(
        result["mapping_combinations"] == 4,
        "Incorrect mapping combination count"
    )

    require(
        result["theoretical_combinations"] == 12,
        "Incorrect theoretical search space"
    )

    require(
        result["total_candidates"] == 11,
        "Incorrect generated candidate count"
    )

    require(
        result["excluded_baseline_configurations"] == 1,
        "Baseline configuration not excluded"
    )

    candidates = result["candidates"]

    signatures = [
        candidate["configuration_signature"]
        for candidate in candidates
    ]

    ids = [
        candidate["candidate_id"]
        for candidate in candidates
    ]

    require(
        len(signatures) == len(set(signatures)),
        "Duplicate configuration signatures"
    )

    require(
        len(ids) == len(set(ids)),
        "Duplicate candidate IDs"
    )

    for candidate in candidates:

        cg.validate_fixed_configuration(
            configuration,
            candidate["configuration"]
        )

        require(
            candidate["effective_parameters"]["WIDTH"]
            in [8, 16, 32],
            "Unauthorised parameter value"
        )

        require(
            candidate["implementation_status"] == "PENDING",
            "Incorrect initial implementation status"
        )

    require(
        configuration == original,
        "Baseline configuration was modified"
    )

    repeated = cg.generate_candidates(
        configuration,
        make_parameter_report(),
        "20261212_120000_000001"
    )

    require(
        result == repeated,
        "Candidate generation is not deterministic"
    )

    return "11 unique candidates generated; baseline preserved"


# ==================================================
# T2 - EXPLORATION STRATEGIES
# ==================================================

def test_exploration_strategies(workspace):

    report = make_candidate_report()

    for strategy in ["Quick", "Exhaustive"]:

        current = deepcopy(report)

        current["exploration_strategy"] = strategy

        current["maximum_iterations"] = 5

        plan = es.create_exploration_plan(current)

        require(
            plan["plan_status"] == "COMPLETED",
            f"{strategy}: plan generation failed"
        )

        require(
            plan["exploration_strategy"] == strategy,
            "Incorrect exploration strategy"
        )

        require(
            plan["planned_iterations"] == 5,
            "Incorrect planned iteration count"
        )

        require(
            plan["selected_candidate_count"] == 5,
            "Incorrect selected candidate count"
        )

        require(
            plan["unselected_candidate_count"] == 6,
            "Incorrect unselected candidate count"
        )

        require(
            plan["iteration_budget_limited"] is True,
            "Iteration budget limitation not reported"
        )

        selected = plan["selected_candidates"]

        ids = [
            candidate["candidate_id"]
            for candidate in selected
        ]

        require(
            len(ids) == len(set(ids)),
            "Duplicate selected candidates"
        )

        require(
            [
                candidate["execution_order"]
                for candidate in selected
            ] == [1, 2, 3, 4, 5],
            "Incorrect execution order"
        )

        require(
            plan == es.create_exploration_plan(current),
            "Exploration planning is not deterministic"
        )

    return "Quick and Exhaustive strategies validated"


# ==================================================
# T3 - ITERATION AND SEARCH-SPACE LIMITS
# ==================================================

def test_iteration_limits(workspace):

    report = make_candidate_report()

    for budget, expected in [
        (1, 1),
        (5, 5),
        (11, 11),
        (20, 11)
    ]:

        current = deepcopy(report)

        current["maximum_iterations"] = budget

        plan = es.create_exploration_plan(current)

        require(
            plan["planned_iterations"] == expected,
            f"Incorrect iteration count for budget {budget}"
        )

        require(
            plan["remaining_iteration_budget"]
            == budget - expected,
            "Incorrect remaining iteration budget"
        )

    for invalid in [0, -1, 1.5, True]:

        current = deepcopy(report)

        current["maximum_iterations"] = invalid

        expect_error(
            ValueError,
            es.create_exploration_plan,
            current
        )

    invalid_strategy = deepcopy(report)

    invalid_strategy["exploration_strategy"] = "Unknown"

    expect_error(
        ValueError,
        es.create_exploration_plan,
        invalid_strategy
    )

    duplicate = deepcopy(report)

    duplicate["candidates"].append(
        deepcopy(duplicate["candidates"][0])
    )

    duplicate["total_candidates"] += 1

    expect_error(
        ValueError,
        es.create_exploration_plan,
        duplicate
    )

    with patch.object(
        cg,
        "MAX_GENERATED_CANDIDATES",
        2
    ):

        expect_error(
            ValueError,
            cg.generate_candidates,
            make_configuration(),
            make_parameter_report()
        )

    return "Iteration budgets and search-space protection validated"


# ==================================================
# T4 - ELIGIBILITY EVALUATION
# ==================================================

def test_eligibility(workspace):

    cases = [

        (
            True, True,
            "REQUIREMENTS_PASSED",
            "PASS", False,
            "PASS",
            "ELIGIBLE", True
        ),

        (
            True, True,
            "REQUIREMENTS_PASSED",
            "UNVERIFIED", False,
            "NOT_PERFORMED",
            "PROVISIONALLY_ELIGIBLE", True
        ),

        (
            True, True,
            "REQUIREMENTS_PASSED",
            "PASS", True,
            "PASS",
            "PROVISIONALLY_ELIGIBLE", True
        ),

        (
            True, True,
            "REQUIREMENTS_INCOMPLETE",
            "PASS", False,
            "NOT_PERFORMED",
            "CONDITIONAL", False
        ),

        (
            True, True,
            "REQUIREMENTS_FAILED",
            "PASS", False,
            "PASS",
            "INELIGIBLE", False
        ),

        (
            False, False,
            "REQUIREMENTS_PASSED",
            "PASS", False,
            "PASS",
            "INELIGIBLE", False
        ),

        (
            True, True,
            "REQUIREMENTS_PASSED",
            "FAIL", False,
            "PASS",
            "INELIGIBLE", False
        ),

        (
            True, True,
            "REQUIREMENTS_PASSED",
            "PASS", False,
            "FAIL",
            "INELIGIBLE", False
        )
    ]

    for case in cases:

        result = el.classify_eligibility(
            *case[:6]
        )

        require(
            result["eligibility_classification"]
            == case[6],
            f"Incorrect eligibility classification: {case}"
        )

        require(
            result["preliminary_ranking_allowed"]
            is case[7],
            "Incorrect preliminary ranking permission"
        )

        require(
            result["final_recommendation_allowed"]
            is False,
            "Premature final recommendation allowed"
        )

    return "All four eligibility classifications validated"


# ==================================================
# T5 - NORMALISATION AND OBJECTIVE SCORING
# ==================================================

def test_normalisation_scoring(workspace):

    require(
        mn.normalize_metric(50, 0, 100) == 0.5,
        "Incorrect normalised midpoint"
    )

    require(
        mn.normalize_metric(100, 0, 100) == 1.0,
        "Incorrect maximum normalisation"
    )

    require(
        mn.normalize_metric(0, 0, 100) == 0.0,
        "Incorrect minimum normalisation"
    )

    require(
        mn.normalize_metric(
            25, 0, 100,
            higher_is_better=False
        ) == 0.75,
        "Incorrect lower-is-better normalisation"
    )

    require(
        mn.normalize_metric(10, 10, 10) == 0.5,
        "Identical metric normalisation failed"
    )

    require(
        mn.normalize_metric(None, 0, 100) is None,
        "Missing metric not handled"
    )

    require(
        mn.normalize_metric(
            float("nan"), 0, 100
        ) is None,
        "Non-finite metric accepted"
    )

    expect_error(
        ValueError,
        mn.normalize_metric,
        120, 0, 100
    )

    expect_error(
        ValueError,
        mn.normalize_metric,
        50, 100, 0
    )

    objectives = [

        ("Performance", 0.8, 0.2, 0.68),

        ("Area", 0.2, 0.8, 0.32),

        ("Balanced", 0.5, 0.5, 0.50)
    ]

    for objective, performance, resource, expected in objectives:

        weights = os.get_objective_weights(objective)

        require(
            math.isclose(
                weights["performance"],
                performance
            ),
            "Incorrect performance weight"
        )

        require(
            math.isclose(
                weights["resource"],
                resource
            ),
            "Incorrect resource weight"
        )

        result = os.calculate_objective_score(
            0.8,
            0.2,
            weights
        )

        require(
            math.isclose(
                result["objective_score"],
                expected
            ),
            f"Incorrect {objective} objective score"
        )

    weights = os.get_objective_weights("Balanced")

    result = os.calculate_objective_score(
        None,
        0.7,
        weights
    )

    require(
        result["objective_score"] == 0.7,
        "Resource-only score incorrect"
    )

    result = os.calculate_objective_score(
        0.8,
        None,
        weights
    )

    require(
        result["objective_score"] == 0.8,
        "Performance-only score incorrect"
    )

    result = os.calculate_objective_score(
        None,
        None,
        weights
    )

    require(
        result["objective_score"] is None,
        "Unavailable score incorrectly calculated"
    )

    expect_error(
        ValueError,
        os.calculate_objective_score,
        1.5,
        0.5,
        weights
    )

    expect_error(
        ValueError,
        os.get_objective_weights,
        "Unknown"
    )

    return "Normalisation and all three objective scores validated"


# ==================================================
# T6 - PARETO ANALYSIS AND RANKING
# ==================================================

def test_pareto_ranking(workspace):

    metrics = ["performance", "resource"]

    a = {
        "performance": 0.9,
        "resource": 0.8
    }

    b = {
        "performance": 0.5,
        "resource": 0.5
    }

    c = {
        "performance": 0.7,
        "resource": 0.9
    }

    require(
        pa.dominates(a, b, metrics),
        "Expected Pareto dominance not detected"
    )

    require(
        not pa.dominates(b, a, metrics),
        "Incorrect reverse dominance"
    )

    require(
        not pa.dominates(a, c, metrics),
        "Trade-off incorrectly classified as dominance"
    )

    require(
        pa.equivalent_metrics(a, deepcopy(a), metrics),
        "Identical metrics not recognised"
    )

    require(
        not pa.dominates(a, deepcopy(a), metrics),
        "Identical metrics incorrectly dominate"
    )

    configurations = [

        {
            "candidate_id": "A",
            "scoring_metrics": a
        },

        {
            "candidate_id": "B",
            "scoring_metrics": b
        },

        {
            "candidate_id": "C",
            "scoring_metrics": c
        }
    ]

    relationships = pa.build_dominance_relationships(
        configurations,
        metrics
    )

    fronts = pa.calculate_pareto_fronts(
        relationships
    )

    require(
        set(fronts[0]["configuration_ids"])
        == {"A", "C"},
        "Incorrect first Pareto front"
    )

    require(
        fronts[1]["configuration_ids"] == ["B"],
        "Incorrect second Pareto front"
    )

    def make_rankable(candidate_id, front, score):

        return {

            "candidate_id": candidate_id,

            "preliminary_ranking_allowed": True,

            "objective_ranking_allowed": True,

            "eligibility_classification":
                "PROVISIONALLY_ELIGIBLE",

            "pareto_status": (
                "PARETO_OPTIMAL"
                if front == 1
                else "DOMINATED"
            ),

            "pareto_front_number": front,

            "objective_score": score,

            "functional_verification_status":
                "UNVERIFIED",

            "configuration_changes": []
        }

    ranked = cr.rank_configurations([

        make_rankable("BASELINE", 1, 0.6),

        make_rankable("CANDIDATE_00001", 1, 0.9),

        make_rankable("CANDIDATE_00002", 2, 0.95)
    ])

    require(
        ranked[0]["candidate_id"]
        == "CANDIDATE_00001",
        "Incorrect first-ranked configuration"
    )

    require(
        ranked[0]["rank"] == 1,
        "Incorrect first rank"
    )

    require(
        ranked[-1]["candidate_id"]
        == "CANDIDATE_00002",
        "Pareto front priority ignored"
    )

    ineligible = make_rankable(
        "CANDIDATE_00003", 1, 1.0
    )

    ineligible["preliminary_ranking_allowed"] = False

    require(
        not cr.is_rankable(ineligible),
        "Ineligible candidate allowed into ranking"
    )

    tied = cr.rank_configurations([

        make_rankable("CANDIDATE_00004", 1, 0.8),

        make_rankable("CANDIDATE_00005", 1, 0.8)
    ])

    require(
        tied[0]["rank"] == tied[1]["rank"],
        "Equivalent candidates assigned different ranks"
    )

    require(
        all(item["tied_rank"] for item in tied),
        "Tied ranking not reported"
    )

    return "Pareto fronts, ranking priority and tied ranks validated"


# ==================================================
# T7 - RECOMMENDATION AND BASELINE FALLBACK
# ==================================================

def test_recommendation_fallback(workspace):

    baseline = {

        "candidate_id": "BASELINE",

        "configuration_type": "BASELINE",

        "eligibility_classification":
            "PROVISIONALLY_ELIGIBLE",

        "preliminary_ranking_allowed": True,

        "functional_verification_status":
            "UNVERIFIED",

        "rank": None,

        "objective_score": None,

        "pareto_front_number": None,

        "pareto_status": "NOT_ANALYSED",

        "performance_score": None,

        "resource_efficiency_score": None,

        "effective_parameters": {
            "WIDTH": 16
        },

        "rtl_parameters_changed": False,

        "configuration_changes": [],

        "raw_metrics": {
            "achieved_fmax_mhz": 70.0
        },

        "scoring_warnings": []
    }

    group = {

        "group_id": "GROUP_00001",

        "group_signature": "test_signature",

        "effective_parameters": {
            "WIDTH": 16
        },

        "contains_baseline": True,

        "group_ranking_status": "NOT_RANKABLE",

        "group_ranking_reason":
            "No discriminating metrics",

        "ranked_configurations": [],

        "unranked_configurations": [
            baseline
        ]
    }

    result = re.recommend_group(
        group,
        {},
        True
    )

    require(
        result["group_recommendation_status"]
        == "BASELINE_RETENTION_PROPOSED",
        "Baseline fallback regression detected"
    )

    recommendation = result[
        "primary_recommendation"
    ]

    require(
        recommendation["candidate_id"] == "BASELINE",
        "Incorrect fallback recommendation"
    )

    require(
        recommendation["recommendation_type"]
        == "RETAIN_BASELINE",
        "Incorrect recommendation type"
    )

    require(
        recommendation["rank"] is None,
        "Artificial rank assigned to baseline"
    )

    require(
        recommendation["objective_score"] is None,
        "Artificial objective score assigned"
    )

    require(
        recommendation["final_recommendation_allowed"]
        is False,
        "Premature final recommendation"
    )

    require(
        recommendation["deployment_ready"] is False,
        "Unverified baseline marked deployable"
    )

    invalid = deepcopy(group)

    invalid["unranked_configurations"][0][
        "functional_verification_status"
    ] = "FAIL"

    result = re.recommend_group(
        invalid,
        {},
        True
    )

    require(
        result["group_recommendation_status"]
        == "NO_RECOMMENDATION",
        "Functionally failed baseline recommended"
    )

    empty = deepcopy(group)

    empty["contains_baseline"] = False

    empty["unranked_configurations"] = []

    result = re.recommend_group(
        empty,
        {},
        True
    )

    require(
        result["primary_recommendation"] is None,
        "Recommendation generated without configurations"
    )

    return "Identical-metric baseline fallback regression passed"


# ==================================================
# T8 - INVALID CONFIGURATION AND TOOL ERRORS
# ==================================================

def test_invalid_inputs_tool_errors(workspace):

    for ranges in [

        {"UNKNOWN": [8, 16]},

        {"WIDTH": []},

        {"WIDTH": [-1]},

        {"WIDTH": [1.5]},

        {"WIDTH": [True]},

        {"WIDTH": [2147483648]}
    ]:

        configuration = make_configuration()

        configuration["rtl_parameters"][
            "exploration_ranges"
        ] = ranges

        expect_error(
            ValueError,
            cg.generate_candidates,
            configuration,
            make_parameter_report()
        )

    parameter_report = make_parameter_report()

    parameter_report["top_module"] = "wrong_top"

    expect_error(
        ValueError,
        cg.generate_candidates,
        make_configuration(),
        parameter_report
    )

    baseline = make_configuration()

    modified = deepcopy(baseline)

    modified["requirements"][
        "target_frequency_mhz"
    ] = 100

    expect_error(
        ValueError,
        cg.validate_fixed_configuration,
        baseline,
        modified
    )

    modified = deepcopy(baseline)

    modified["advanced"]["placement_seed"] = 5

    expect_error(
        ValueError,
        cg.validate_fixed_configuration,
        baseline,
        modified
    )

    log_path = workspace / "tool_test.log"

    success = subprocess.CompletedProcess(
        args=["test_tool"],
        returncode=0,
        stdout="Execution successful",
        stderr=""
    )

    with patch(
        "error_handler.subprocess.run",
        return_value=success
    ):

        result = run_tool(
            ["test_tool"],
            log_path,
            "Test tool"
        )

        require(
            result.returncode == 0,
            "Successful tool execution mishandled"
        )

        raise_tool_error(
            result,
            "Test tool",
            log_path
        )

        require(
            "Execution successful"
            in log_path.read_text(encoding="utf-8"),
            "Successful execution log missing"
        )

    with patch(
        "error_handler.subprocess.run",
        side_effect=FileNotFoundError()
    ):

        expect_error(
            ToolExecutionError,
            run_tool,
            ["missing_tool"],
            log_path,
            "Missing tool"
        )

        require(
            "not found"
            in log_path.read_text(encoding="utf-8"),
            "Missing-tool diagnostic not recorded"
        )

    with patch(
        "error_handler.subprocess.run",
        side_effect=subprocess.TimeoutExpired(
            cmd=["test_tool"],
            timeout=1,
            output=b"Partial output",
            stderr=b""
        )
    ):

        expect_error(
            ToolExecutionError,
            run_tool,
            ["test_tool"],
            log_path,
            "Test tool",
            1
        )

        require(
            "timeout"
            in log_path.read_text(encoding="utf-8"),
            "Timeout diagnostic not recorded"
        )

    failed = subprocess.CompletedProcess(
        args=["test_tool"],
        returncode=1,
        stdout="",
        stderr="ERROR: Invalid RTL syntax"
    )

    expect_error(
        ToolExecutionError,
        raise_tool_error,
        failed,
        "Test tool",
        log_path
    )

    return "Invalid configurations, missing tools and timeouts handled"


# ==================================================
# T9 - FAILED AND EMPTY EXPLORATION SCENARIOS
# ==================================================

def test_failed_empty_candidates(workspace):

    configuration = make_configuration()

    configuration["capabilities"] = {
        "dsp_supported": False,
        "bram_supported": False
    }

    configuration["advanced"]["dsp_mapping"] = (
        "Unsupported"
    )

    configuration["advanced"]["bram_mapping"] = (
        "Unsupported"
    )

    configuration["rtl_parameters"][
        "exploration_ranges"
    ] = {}

    generated = cg.generate_candidates(
        configuration,
        make_parameter_report()
    )

    require(
        generated["total_candidates"] == 0,
        "Unexpected alternative configurations"
    )

    plan = es.create_exploration_plan(generated)

    require(
        plan["planned_iterations"] == 0,
        "Empty exploration incorrectly scheduled"
    )

    require(
        plan["selected_candidates"] == [],
        "Unexpected selected candidates"
    )

    report = {

        "candidate_results": [

            {
                "execution_status": "SUCCESS",
                "requirement_status": "PASS"
            },

            {
                "execution_status": "SUCCESS",
                "requirement_status": "FAIL"
            },

            {
                "execution_status": "SUCCESS",
                "requirement_status": "INCOMPLETE"
            },

            {
                "execution_status": "FAILED"
            }
        ],

        "planned_iterations": 5,

        "total_generated_candidates": 10
    }

    ee.update_execution_summary(report)

    expected = {

        "attempted_candidates": 4,

        "successful_candidates": 3,

        "failed_candidates": 1,

        "requirement_passed_candidates": 1,

        "requirement_failed_candidates": 1,

        "requirement_incomplete_candidates": 1,

        "remaining_candidates": 1,

        "attempted_coverage_percent": 40.0,

        "successful_coverage_percent": 30.0
    }

    for key, value in expected.items():

        require(
            report[key] == value,
            f"Incorrect execution summary: {key}"
        )

    all_failed = {

        "candidate_results": [

            {"execution_status": "FAILED"},

            {"execution_status": "FAILED"}
        ],

        "planned_iterations": 2,

        "total_generated_candidates": 2
    }

    ee.update_execution_summary(all_failed)

    require(
        all_failed["successful_candidates"] == 0,
        "Failed candidates counted as successful"
    )

    require(
        all_failed["failed_candidates"] == 2,
        "Incorrect failed candidate count"
    )

    empty = {

        "candidate_results": [],

        "planned_iterations": 0,

        "total_generated_candidates": 0
    }

    ee.update_execution_summary(empty)

    require(
        empty["attempted_coverage_percent"] == 0.0,
        "Incorrect empty exploration coverage"
    )

    require(
        empty["successful_coverage_percent"] == 0.0,
        "Incorrect empty successful coverage"
    )

    failed_candidate = {

        "candidate_id": "CANDIDATE_00001",

        "execution_order": 1,

        "effective_parameters": {
            "WIDTH": 16
        },

        "configuration_changes": [],

        "rtl_parameters_changed": False,

        "execution_status": "FAILED",

        "functional_verification_status": "UNVERIFIED",

        "post_route_functional_verification":
            "NOT_PERFORMED",

        "execution_time_seconds": 0.1,

        "candidate_directory": str(workspace),

        "error": "Simulated implementation failure"
    }

    baseline = {
        "snapshot_id": "20261212_120000_000001"
    }

    comparison = cm.compare_candidate(
        failed_candidate,
        baseline
    )

    require(
        comparison["comparison_status"] == "SKIPPED",
        "Failed candidate was compared"
    )

    require(
        comparison["recommendation_status"]
        == "NOT_ELIGIBLE",
        "Failed candidate considered for recommendation"
    )

    return "Empty exploration and failed candidate handling validated"


# ==================================================
# T10 - REPORT AND ARTIFACT ERROR HANDLING
# ==================================================

def test_report_errors(workspace):

    missing = workspace / "missing.json"

    expect_error(
        FileNotFoundError,
        cm.load_json,
        missing
    )

    corrupted = workspace / "corrupted.json"

    corrupted.write_text(
        "{ invalid JSON",
        encoding="utf-8"
    )

    expect_error(
        json.JSONDecodeError,
        cm.load_json,
        corrupted
    )

    expect_error(
        ValueError,
        cm.load_baseline_metrics,
        "../invalid_snapshot"
    )

    baseline = {

        "snapshot_id": "20261212_120000_000001",

        "metrics": {

            "target": {
                "family": "ECP5",
                "device": "LFE5U-45F"
            },

            "configuration": {
                "optimisation_objective": "Balanced"
            }
        }
    }

    execution = {

        "execution_status": "NO_CANDIDATES",

        "workspace_restoration_status": "SUCCESS",

        "baseline_snapshot_id":
            baseline["snapshot_id"],

        "target": deepcopy(
            baseline["metrics"]["target"]
        ),

        "optimisation_objective": "Balanced",

        "candidate_results": [],

        "attempted_candidates": 0
    }

    cm.validate_execution_report(
        execution,
        baseline
    )

    for key, value in [

        ("execution_status", "FAILED"),

        ("workspace_restoration_status", "FAILED"),

        ("baseline_snapshot_id", "incorrect"),

        ("optimisation_objective", "Area"),

        ("attempted_candidates", 1)
    ]:

        invalid = deepcopy(execution)

        invalid[key] = value

        expect_error(
            ValueError,
            cm.validate_execution_report,
            invalid,
            baseline
        )

    candidate_directory = workspace / "candidate"

    candidate_directory.mkdir(exist_ok=True)

    required_artifacts = [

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

    artifacts = {}

    for name in required_artifacts:

        path = candidate_directory / f"{name}.txt"

        path.write_text(
            "Test artifact",
            encoding="utf-8"
        )

        artifacts[name] = str(path)

    candidate = {

        "candidate_directory":
            str(candidate_directory),

        "preserved_artifacts": artifacts
    }

    result = cm.validate_preserved_artifacts(
        candidate
    )

    require(
        result["artifact_validation_status"] == "PASS",
        "Valid artifacts rejected"
    )

    require(
        result["total_validated_artifacts"] == 10,
        "Incorrect artifact count"
    )

    invalid = deepcopy(candidate)

    del invalid["preserved_artifacts"]["mapped_netlist"]

    expect_error(
        FileNotFoundError,
        cm.validate_preserved_artifacts,
        invalid
    )

    outside = workspace / "outside.txt"

    outside.write_text(
        "Outside candidate directory",
        encoding="utf-8"
    )

    invalid = deepcopy(candidate)

    invalid["preserved_artifacts"][
        "mapped_netlist"
    ] = str(outside)

    expect_error(
        ValueError,
        cm.validate_preserved_artifacts,
        invalid
    )

    with patch.object(
        cg,
        "BASELINE_DIR",
        workspace / "missing_baseline"
    ):

        expect_error(
            FileNotFoundError,
            cg.load_baseline_configuration
        )

    return "Missing, corrupted and inconsistent reports rejected"


# ==================================================
# TEST EXECUTION
# ==================================================

def main():

    tests = [

        (
            "T1 - Candidate generation",
            "2.12.4",
            test_candidate_generation
        ),

        (
            "T2 - Exploration strategies",
            "2.12.4",
            test_exploration_strategies
        ),

        (
            "T3 - Iteration limits",
            "2.12.4",
            test_iteration_limits
        ),

        (
            "T4 - Eligibility evaluation",
            "2.12.4",
            test_eligibility
        ),

        (
            "T5 - Normalisation and scoring",
            "2.12.4",
            test_normalisation_scoring
        ),

        (
            "T6 - Pareto analysis and ranking",
            "2.12.4",
            test_pareto_ranking
        ),

        (
            "T7 - Recommendation fallback",
            "2.12.4",
            test_recommendation_fallback
        ),

        (
            "T8 - Invalid inputs and tool errors",
            "2.12.5",
            test_invalid_inputs_tool_errors
        ),

        (
            "T9 - Failed and empty candidates",
            "2.12.5",
            test_failed_empty_candidates
        ),

        (
            "T10 - Report and artifact errors",
            "2.12.5",
            test_report_errors
        )
    ]

    results = []

    print("\n" + "=" * 65)

    print("STAGE 2.12.4 AND 2.12.5 - COMBINED VALIDATION")

    print("=" * 65)

    with tempfile.TemporaryDirectory() as directory:

        workspace = Path(directory)

        for name, stage, function in tests:

            print(f"\n{name}")

            try:

                details = function(workspace)

                results.append({

                    "test": name,

                    "stage": stage,

                    "status": "PASS",

                    "details": details
                })

                print(f"PASS: {details}")

            except Exception as error:

                results.append({

                    "test": name,

                    "stage": stage,

                    "status": "FAIL",

                    "error_type": type(error).__name__,

                    "error": str(error)
                })

                print(
                    f"FAIL: {type(error).__name__}: {error}"
                )

    passed = sum(
        item["status"] == "PASS"
        for item in results
    )

    failed = len(results) - passed

    stage_summary = {}

    for stage in ["2.12.4", "2.12.5"]:

        stage_results = [

            item

            for item in results

            if item["stage"] == stage
        ]

        stage_passed = sum(

            item["status"] == "PASS"

            for item in stage_results
        )

        stage_failed = (
            len(stage_results) - stage_passed
        )

        stage_summary[stage] = {

            "total_tests": len(stage_results),

            "passed": stage_passed,

            "failed": stage_failed,

            "status": (
                "PASS"
                if stage_failed == 0
                else "FAIL"
            )
        }

    report = {

        "stages": ["2.12.4", "2.12.5"],

        "total_tests": len(results),

        "passed": passed,

        "failed": failed,

        "overall_status": (
            "PASS"
            if failed == 0
            else "FAIL"
        ),

        "stage_summary": stage_summary,

        "results": results
    }

    report_path = (

        PROJECT_ROOT

        / "outputs"

        / "exploration_error_validation_report.json"
    )

    write_json(report_path, report)

    print("\n" + "=" * 65)

    print("COMBINED VALIDATION SUMMARY")

    print("=" * 65)

    for item in results:

        print(
            f"{item['test']}: {item['status']}"
        )

    print("\n--- SUBSTAGE SUMMARY ---")

    for stage, summary in stage_summary.items():

        print(
            f"{stage}: "
            f"{summary['passed']}/"
            f"{summary['total_tests']} passed - "
            f"{summary['status']}"
        )

    print(f"\nTotal tests: {len(results)}")

    print(f"Passed: {passed}")

    print(f"Failed: {failed}")

    print(f"Overall status: {report['overall_status']}")

    print(f"Report saved: {report_path}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    sys.exit(main())