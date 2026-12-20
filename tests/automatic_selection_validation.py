import json
import re
import sys

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from gui.input_validator import validate_execution_settings
from optimization.configuration_selector import (
    get_automatic_primary_option,
    select_configuration,
    validate_selection_provenance
)
from optimization.candidate_ranker import rank_configurations
from implementation import configuration_recovery
from verification.final_acceptance import evaluate_acceptance
from verification.simulator import get_testbench
from verification import rtl_verifier
from implementation.bitstream_generator import (
    BitstreamGenerationNotAuthorized,
    validate_generation_authorization
)


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def expect_error(function, message):
    try:
        function()
    except (ValueError, KeyError, TypeError):
        return
    raise AssertionError(message)


def make_option(candidate_id, group_id, configuration_type="CANDIDATE"):
    rec = {
        "candidate_id": candidate_id,
        "recommendation_type": "OPTIMIZE_CONFIGURATION",
        "configuration_type": configuration_type,
        "effective_parameters": {"WIDTH": 8},
        "rtl_parameters_changed": False,
        "raw_metrics": {"fmax_mhz": 50.0, "logic_cells": 12},
        "verification_requirements": ["FUNCTIONAL", "IMPLEMENTATION"]
    }
    option = {
        "candidate_id": candidate_id,
        "group_id": group_id,
        "configuration_type": configuration_type,
        "recommendation_type": rec["recommendation_type"],
        "effective_parameters": deepcopy(rec["effective_parameters"]),
        "rtl_parameters_changed": False,
        "expected_raw_metrics": deepcopy(rec["raw_metrics"]),
        "verification_requirements": deepcopy(
            rec["verification_requirements"]
        ),
        "configuration_report": f"reports/{candidate_id}.json",
        "candidate_directory": f"candidates/{candidate_id}",
        "user_confirmation_required": True,
        "verification_status": "PENDING"
    }
    return rec, option


def make_report(multiple_groups=True):
    primary_rec, primary_option = make_option("CAND_A", "GROUP_BASE")
    group = {
        "group_id": "GROUP_BASE",
        "contains_baseline": True,
        "primary_recommendation": primary_rec,
        "alternative_recommendations": []
    }
    comparison_groups = [group]
    options = [primary_option]

    if multiple_groups:
        other_rec, other_option = make_option("CAND_Z", "GROUP_PARAM")
        comparison_groups.append({
            "group_id": "GROUP_PARAM",
            "contains_baseline": False,
            "primary_recommendation": other_rec,
            "alternative_recommendations": []
        })
        options.append(other_option)

    primary_selection = {
        "selection_status": "PROVISIONAL_SELECTION_AVAILABLE",
        "selected_group_id": "GROUP_BASE",
        "selected_candidate_id": "CAND_A",
        "selected_recommendation_type": "OPTIMIZE_CONFIGURATION",
        "selection_reason": "Primary recommendation in baseline group.",
        "user_confirmation_required": True,
        "verification_required": True
    }
    return {
        "optimization_report_status": "COMPLETED",
        "report_consistency_status": "PASSED",
        "exploration_run_id": "EXP_20261219_001",
        "baseline_snapshot_id": "BASE_20261219_001",
        "target": {"family": "iCE40", "device": "HX8K"},
        "optimisation_objective": "BALANCED",
        "analysis_only": True,
        "run_directory": "outputs/exploration/runs/EXP_20261219_001",
        "comparison_groups": comparison_groups,
        "primary_selection": deepcopy(primary_selection),
        "verification_handover": {
            "handover_status": "READY_FOR_USER_SELECTION",
            "primary_selection": deepcopy(primary_selection),
            "verification_options": options,
            "verification_option_count": len(options),
            "exploration_run_id": "EXP_20261219_001",
            "baseline_snapshot_id": "BASE_20261219_001",
            "automatic_execution_allowed": False
        }
    }


def select_auto(report):
    with redirect_stdout(StringIO()):
        return select_configuration(
            deepcopy(report),
            automatic_selection_authorized=True
        )


def test_gui_control_and_invalidation():
    html = (PROJECT_ROOT / "templates/components/execution_settings.html").read_text(
        encoding="utf-8"
    )
    js = (PROJECT_ROOT / "static/js/execution_settings.js").read_text(
        encoding="utf-8"
    )
    match = re.search(
        r'<input[^>]*id="automatic-selection-authorized"[^>]*>', html
    )
    check(match is not None, "Automatic authorization control is missing.")
    check("checked" not in match.group(0), "Authorization is not default-unchecked.")
    check(
        "invalidateWorkspaceValidation" in js
        and "automaticSelectionAuthorization" in js,
        "Authorization changes are not wired into workspace invalidation."
    )
    check(
        "final acceptance, bitstream generation or deployment" in html,
        "Authorization scope explanation is missing."
    )
    check(
        'id="dut-instance-path"' in html
        and 'value="dut"' in html,
        "The non-interactive DUT instance setting is missing its safe default."
    )


def test_gui_authorization_validation():
    design = {"testbench_available": True}
    optional = {"rtl_parameters": {"exploration_ranges": {}}}
    base = {
        "run_functional_verification": True,
        "dut_instance": "dut",
        "run_design_exploration": True,
        "automatic_selection_authorized": True
    }

    check(
        validate_execution_settings(base, design, optional)[
            "automatic_selection_authorized"
        ] is True,
        "Valid explicit authorization was not accepted."
    )
    expect_error(
        lambda: validate_execution_settings(
            {**base, "dut_instance": "bad path"}, design, optional
        ),
        "Invalid DUT instance path was accepted."
    )

    for invalid in [
        {"run_functional_verification": True, "run_design_exploration": True},
        {**base, "automatic_selection_authorized": False},
        {**base, "automatic_selection_authorized": "yes"},
        {**base, "automatic_selection_authorized": 1}
    ]:
        expect_error(
            lambda invalid=invalid: validate_execution_settings(
                invalid, design, optional
            ),
            "Invalid or missing authorization was accepted."
        )

    disabled = {
        "run_functional_verification": False,
        "dut_instance": None,
        "run_design_exploration": False,
        "automatic_selection_authorized": False
    }
    check(
        validate_execution_settings(disabled, design, optional)[
            "automatic_selection_authorized"
        ] is False,
        "Exploration-disabled execution should not require authorization."
    )
    expect_error(
        lambda: validate_execution_settings(
            {**disabled, "automatic_selection_authorized": True},
            design,
            optional
        ),
        "Authorization was accepted while exploration was disabled."
    )


def test_primary_selection_and_group_isolation():
    report = make_report(multiple_groups=True)
    option = get_automatic_primary_option(report)
    selection = select_auto(report)

    check(option["candidate_id"] == "CAND_A", "Wrong primary option resolved.")
    check(selection["selected_candidate_id"] == "CAND_A", "Wrong candidate selected.")
    check(
        selection["selected_configuration"]["group_id"] == "GROUP_BASE",
        "Automatic choice crossed comparison groups."
    )
    check(
        selection["selection_method"] == "AUTOMATIC_PRIMARY_RECOMMENDATION"
        and selection["automatic_selection_authorized"] is True
        and selection["user_confirmed"] is False,
        "Automatic selection provenance is incorrect."
    )
    check(
        selection["final_acceptance_status"] == "NOT_PERFORMED"
        and selection["deployment_ready"] is False,
        "Candidate selection changed acceptance or deployment state."
    )


def test_tied_rank_and_recommendation_authority():
    tied = []
    for candidate_id in ("CAND_A", "CAND_B"):
        tied.append({
            "candidate_id": candidate_id,
            "preliminary_ranking_allowed": True,
            "objective_ranking_allowed": True,
            "eligibility_classification": "ELIGIBLE",
            "pareto_status": "PARETO_OPTIMAL",
            "pareto_front_number": 1,
            "objective_score": 0.8,
            "functional_verification_status": "PASS",
            "configuration_changes": []
        })
    ranked = rank_configurations(tied)
    check(
        len({candidate["rank"] for candidate in ranked}) == 1
        and all(candidate["tied_rank"] for candidate in ranked),
        "Controlled tie fixture did not produce a tied rank."
    )

    report = make_report(multiple_groups=True)
    # The selector follows the engine's declared primary even when another
    # comparison group contains another recommendation.
    check(
        select_auto(report)["selected_candidate_id"]
        == report["primary_selection"]["selected_candidate_id"],
        "Automatic selector applied an independent ranking rule."
    )


def test_malformed_and_duplicate_recommendations_fail():
    duplicate = make_report()
    duplicate["verification_handover"]["verification_options"].append(
        deepcopy(duplicate["verification_handover"]["verification_options"][0])
    )
    duplicate["verification_handover"]["verification_option_count"] += 1
    expect_error(
        lambda: select_auto(duplicate),
        "Duplicate verification options were accepted."
    )

    wrong_group = make_report()
    wrong_group["verification_handover"]["verification_options"][0][
        "group_id"
    ] = "OTHER_GROUP"
    expect_error(
        lambda: select_auto(wrong_group),
        "Inconsistent comparison group identity was accepted."
    )

    corrupt = make_report()
    corrupt["report_consistency_status"] = "FAILED"
    expect_error(
        lambda: select_auto(corrupt),
        "Corrupted optimization report was treated as no selection."
    )

    corrupt = make_report()
    corrupt["primary_selection"]["selected_candidate_id"] = "MISSING"
    corrupt["verification_handover"]["primary_selection"] = deepcopy(
        corrupt["primary_selection"]
    )
    expect_error(
        lambda: select_auto(corrupt),
        "Unknown primary candidate was accepted."
    )


def test_legitimate_no_selection_outcomes():
    report = make_report(multiple_groups=False)
    report["primary_selection"].update({
        "selection_status": "USER_SELECTION_REQUIRED",
        "selected_group_id": None,
        "selected_candidate_id": None,
        "selected_recommendation_type": None,
        "user_confirmation_required": True,
        "verification_required": True
    })
    report["verification_handover"]["primary_selection"] = deepcopy(
        report["primary_selection"]
    )
    selection = select_auto(report)
    check(
        selection["selection_status"] == "NO_AUTOMATIC_SELECTION_AVAILABLE"
        and selection["selected_configuration"] is None
        and selection["selected_candidate_id"] is None,
        "No-primary recommendation fabricated a selection."
    )
    check(
        validate_selection_provenance(selection)
        == "AUTOMATIC_PRIMARY_RECOMMENDATION",
        "No-selection provenance was not preserved."
    )

    no_candidates = make_report(multiple_groups=False)
    no_candidates["primary_selection"].update({
        "selection_status": "NO_SELECTION_AVAILABLE",
        "selected_group_id": None,
        "selected_candidate_id": None,
        "selected_recommendation_type": None,
        "user_confirmation_required": False,
        "verification_required": False
    })
    no_candidates["comparison_groups"] = []
    no_candidates["verification_handover"].update({
        "primary_selection": deepcopy(no_candidates["primary_selection"]),
        "verification_options": [],
        "verification_option_count": 0,
        "handover_status": "NO_VERIFICATION_CANDIDATES"
    })
    result = select_auto(no_candidates)
    check(
        result["selection_status"] == "NO_AUTOMATIC_SELECTION_AVAILABLE",
        "Legitimate absence of candidates was not reported explicitly."
    )


def test_recovery_provenance_and_identity():
    report = make_report()
    selection = select_auto(report)
    with patch.object(
        configuration_recovery,
        "load_latest_optimization_report",
        return_value=report
    ), patch.object(
        configuration_recovery,
        "get_run_directory",
        side_effect=lambda source: Path(source["run_directory"])
    ):
        check(
            configuration_recovery.validate_selection_report(selection),
            "Authorized selection failed recovery validation."
        )

        wrong_identity = deepcopy(selection)
        wrong_identity["baseline_snapshot_id"] = "BASE_WRONG"
        expect_error(
            lambda: configuration_recovery.validate_selection_report(
                wrong_identity
            ),
            "Recovery accepted a selection from another baseline."
        )

        with patch("builtins.input", side_effect=["1", "y"]):
            with redirect_stdout(StringIO()):
                legacy_manual = select_configuration(deepcopy(report))
        for key in (
            "selection_method",
            "automatic_selection_authorized"
        ):
            legacy_manual.pop(key)
        check(
            validate_selection_provenance(legacy_manual) == "MANUAL_CLI",
            "Legacy manually confirmed selection was not accepted."
        )

        no_primary = deepcopy(report)
        no_primary["primary_selection"].update({
            "selection_status": "USER_SELECTION_REQUIRED",
            "selected_group_id": None,
            "selected_candidate_id": None,
            "selected_recommendation_type": None
        })
        no_primary["verification_handover"]["primary_selection"] = deepcopy(
            no_primary["primary_selection"]
        )
        no_selection_report = select_auto(no_primary)
        with patch.object(
            configuration_recovery,
            "load_latest_optimization_report",
            return_value=no_primary
        ):
            check(
                configuration_recovery.validate_selection_report(
                    no_selection_report
                ) is False,
                "No-selection outcome did not remain unselected in recovery."
            )


def test_manual_cli_behavior_and_acceptance_gates():
    report = make_report(multiple_groups=False)
    rec_b, option_b = make_option("CAND_B", "GROUP_BASE")
    report["comparison_groups"][0]["alternative_recommendations"] = [rec_b]
    report["verification_handover"]["verification_options"].append(option_b)
    report["verification_handover"]["verification_option_count"] = 2

    with patch("builtins.input", side_effect=["1", "n", "2", "y"]):
        with redirect_stdout(StringIO()) as output:
            manual = select_configuration(deepcopy(report))
    check(
        "1. CAND_A" in output.getvalue(),
        "CLI candidate display was removed."
    )
    check(
        manual["selected_candidate_id"] == "CAND_B"
        and manual["user_confirmed"] is True
        and manual["selection_method"] == "MANUAL_CLI"
        and manual["automatic_selection_authorized"] is False,
        "Manual rejection and reselection behavior changed."
    )

    with patch("builtins.input", side_effect=["0"]):
        with redirect_stdout(StringIO()):
            skipped = select_configuration(deepcopy(report))
    check(
        skipped["selection_status"] == "SKIPPED_BY_USER"
        and skipped["selected_candidate_id"] is None
        and skipped["user_confirmed"] is False,
        "Manual CLI skip behavior changed."
    )

    accepted = evaluate_acceptance(
        selection_status="SELECTION_CONFIRMED",
        user_confirmed=False,
        recovery_status="COMPLETED",
        rtl_status="PASS",
        reimplementation_status="COMPLETED",
        synthesis_status="PASS",
        route_status="PASS",
        interface_status="PASSED",
        implementation_status="PASSED",
        requirement_status="PASS",
        performance_status="PASS",
        resource_status="PASS",
        reproducibility_status="PASSED",
        improvement_status="RETAINED",
        report_consistency_status="PASSED",
        selection_method="AUTOMATIC_PRIMARY_RECOMMENDATION",
        automatic_selection_authorized=True
    )
    check(accepted["status"] == "ACCEPTED", "Fully verified auto-selection could not reach normal acceptance.")

    failed_verification = evaluate_acceptance(
        selection_status="SELECTION_CONFIRMED",
        user_confirmed=False,
        recovery_status="COMPLETED",
        rtl_status="FAIL",
        reimplementation_status="COMPLETED",
        synthesis_status="PASS",
        route_status="PASS",
        interface_status="PASSED",
        implementation_status="PASSED",
        requirement_status="PASS",
        performance_status="PASS",
        resource_status="PASS",
        reproducibility_status="PASSED",
        improvement_status="RETAINED",
        report_consistency_status="PASSED",
        selection_method="AUTOMATIC_PRIMARY_RECOMMENDATION",
        automatic_selection_authorized=True
    )
    check(
        failed_verification["status"] == "REJECTED",
        "Automatic selection bypassed failed functional verification."
    )

    no_selection = evaluate_acceptance(
        selection_status="NO_AUTOMATIC_SELECTION_AVAILABLE",
        user_confirmed=False,
        recovery_status="NOT_PERFORMED",
        rtl_status="NOT_PERFORMED",
        reimplementation_status="NOT_PERFORMED",
        synthesis_status="NOT_PERFORMED",
        route_status="NOT_PERFORMED",
        interface_status="NOT_PERFORMED",
        implementation_status="NOT_PERFORMED",
        requirement_status="NOT_PERFORMED",
        performance_status="NOT_PERFORMED",
        resource_status="NOT_PERFORMED",
        reproducibility_status="NOT_PERFORMED",
        improvement_status="NOT_PERFORMED",
        report_consistency_status="PASSED",
        selection_method="AUTOMATIC_PRIMARY_RECOMMENDATION",
        automatic_selection_authorized=True
    )
    check(no_selection["status"] == "SKIPPED", "No-selection produced acceptance.")


def test_noninteractive_verification_inputs():
    testbench_path = PROJECT_ROOT / "samples/binary_counter/counter_tb.v"
    with patch("builtins.input", side_effect=AssertionError("prompted")):
        check(
            get_testbench(testbench_path) == testbench_path.resolve(),
            "Provided GUI testbench path was not used."
        )
        check(
            rtl_verifier.get_module_name("prompt", "counter_tb")
            == "counter_tb",
            "Provided testbench top was not used."
        )
        check(
            rtl_verifier.get_dut_instance("top.dut") == "top.dut",
            "Provided hierarchical DUT instance was not used."
        )

    with patch("builtins.input", return_value=str(testbench_path)):
        check(
            get_testbench() == testbench_path.resolve(),
            "Interactive CLI testbench prompt behavior changed."
        )

    with patch("builtins.input", return_value="dut"):
        check(
            rtl_verifier.get_dut_instance() == "dut",
            "Interactive CLI DUT prompt behavior changed."
        )

    with patch.object(rtl_verifier, "validate_recovery_report", return_value=True), \
         patch.object(rtl_verifier, "get_run_directory", return_value=Path(".")), \
         patch.object(
             rtl_verifier,
             "recover_parameter_information",
             return_value={"overrides": {}, "effective_parameters": {}}
         ), \
         patch("builtins.input", side_effect=AssertionError("prompted")):
        result = rtl_verifier.verify_rtl(
            recovery_report={
                "exploration_run_id": "EXP_A",
                "baseline_snapshot_id": "BASE_A",
                "selected_candidate_id": "CAND_A",
                "target": {"family": "iCE40", "device": "HX8K"},
                "analysis_only": True,
                "configuration_recovery_status": "COMPLETED",
                "generated_at": "2026-12-19T00:00:00+00:00"
            },
            functional_verification_enabled=False,
            non_interactive=True
        )
    check(
        result["rtl_verification_status"] == "SKIPPED_DISABLED"
        and result["verification_passed"] is False,
        "Disabled verification did not produce an explicit skipped result."
    )


def test_bitstream_authorization_errors_are_distinguished():
    check_names = {
        "acceptance",
        "device",
        "physical_constraints",
        "functional_verification",
        "timing",
        "resources",
        "implementation_artifacts",
        "toolchain"
    }
    ineligible = {
        "assessment_status": "COMPLETED",
        "final_acceptance_status": "INCOMPLETE",
        "analysis_only": True,
        "bitstream_generation_eligible": False,
        "bitstream_generation_authorized": False,
        "bitstream_generation_scope": "NONE",
        "failed_checks": 8,
        "assessment_checks": {
            name: {"status": "FAIL"} for name in check_names
        }
    }
    try:
        validate_generation_authorization(ineligible)
    except BitstreamGenerationNotAuthorized:
        pass
    else:
        raise AssertionError("Expected an ordinary eligibility skip.")

    malformed = deepcopy(ineligible)
    del malformed["assessment_checks"]["toolchain"]
    expect_error(
        lambda: validate_generation_authorization(malformed),
        "Malformed authorization report was silently skipped."
    )

    eligible = {
        **ineligible,
        "final_acceptance_status": "ACCEPTED",
        "analysis_only": False,
        "bitstream_generation_eligible": True,
        "bitstream_generation_authorized": True,
        "bitstream_generation_scope": "EXPERIMENTAL_ONLY",
        "failed_checks": 0,
        "assessment_checks": {
            name: {"status": "PASS"} for name in check_names
        }
    }
    check(
        validate_generation_authorization(eligible) is True,
        "Eligible experimental bitstream authorization was rejected."
    )


TESTS = [
    ("A01", "GUI opt-in and validation invalidation", test_gui_control_and_invalidation),
    ("A02", "GUI authorization validation", test_gui_authorization_validation),
    ("A03", "Primary selection and comparison groups", test_primary_selection_and_group_isolation),
    ("A04", "Tied rankings and recommendation authority", test_tied_rank_and_recommendation_authority),
    ("A05", "Malformed and duplicate recommendations", test_malformed_and_duplicate_recommendations_fail),
    ("A06", "Legitimate no-selection outcomes", test_legitimate_no_selection_outcomes),
    ("A07", "Recovery provenance and identity", test_recovery_provenance_and_identity),
    ("A08", "Manual CLI and acceptance gates", test_manual_cli_behavior_and_acceptance_gates),
    ("B01", "Non-interactive verification inputs", test_noninteractive_verification_inputs),
    ("D01", "Bitstream authorization error classification", test_bitstream_authorization_errors_are_distinguished)
]


def main():
    failures = []
    for test_id, name, function in TESTS:
        try:
            function()
            print(f"PASS {test_id}: {name}")
        except Exception as error:
            failures.append((test_id, name, str(error)))
            print(f"FAIL {test_id}: {name}: {error}")

    print(f"\nCorrective validation: {len(TESTS) - len(failures)}/{len(TESTS)} passed")
    if failures:
        for test_id, name, error in failures:
            print(f"  {test_id} {name}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
