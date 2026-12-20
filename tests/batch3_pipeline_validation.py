"""Genuine Stage 3.6.4.7 Batch 3 runs via the GUI multipart endpoint."""

import io
import json
import os
import sys
import time
import traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app
from gui.session_manager import get_session_paths, load_session


REPORT_PATH = PROJECT_ROOT / "outputs" / "batch3_pipeline_validation.json"
INVALID_RTL = b"module invalid_top; this is not valid RTL; endmodule\n"
CASES = [
    ("T01", "binary_counter", "iCE40", "HX8K", True, True),
    ("T02", "alu", "ECP5", "LFE5U-45F", True, True),
    ("T03", "parameterized_multiplier", "iCE40", "UP5K", True, True),
    ("T04", "hierarchical_design", "ECP5", "LFE5U-45F", True, True),
    ("T05", "binary_counter", "iCE40", "HX8K", False, False),
]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def get_capabilities(client, family, device):
    response = client.get("/api/devices")
    require(response.status_code == 200, "Device registry API failed.")
    families = response.get_json()["families"]
    family_data = next(item for item in families if item["name"] == family)
    device_data = next(item for item in family_data["devices"] if item["name"] == device)
    return device_data["capabilities"]


def make_configuration(client, sample_id, family, device, verification, exploration):
    caps = get_capabilities(client, family, device)
    limits = {"LUT": 100, "FF": 100}
    if caps.get("dsp_supported"):
        limits["DSP"] = 100
    if caps.get("bram_supported"):
        limits["BRAM"] = 100
    return {
        "design": {"source": "BUILT_IN_SAMPLE", "sample_id": sample_id},
        "basic": {
            "family": family,
            "device": device,
            "target_frequency_mhz": 50,
            "optimisation_objective": "balanced",
        },
        "optional": {
            "rtl_parameters": {"overrides": {}, "exploration_ranges": {}},
            "resource_limits_percent": limits,
            "constraint_file": None,
            "analysis_only": True,
        },
        "advanced": {
            "package": None,
            "speed_grade": None,
            "synthesis_strategy": "Default",
            "dsp_mapping": "Auto" if caps.get("dsp_supported") else "Unsupported",
            "bram_mapping": "Auto" if caps.get("bram_supported") else "Unsupported",
            "pnr_effort": "Standard",
            "max_iterations": 20,
            "exploration_strategy": "Quick",
            "placement_seed": 1,
        },
        "execution": {
            "run_functional_verification": verification,
            "dut_instance": "dut" if verification else None,
            "run_design_exploration": exploration,
            "automatic_selection_authorized": exploration,
        },
    }


def submit(client, configuration, invalid_upload=False):
    data = {"configuration": json.dumps(configuration)}
    if invalid_upload:
        configuration["design"] = {
            "source": "UPLOADED_RTL",
            "rtl_files": [{"name": "invalid_top.v", "size": len(INVALID_RTL)}],
            "testbench": None,
            "top_module": "invalid_top",
            "testbench_top_module": None,
        }
        data["configuration"] = json.dumps(configuration)
        data["rtl_files"] = [(io.BytesIO(INVALID_RTL), "invalid_top.v")]
    response = client.post("/api/runs", data=data, content_type="multipart/form-data")
    require(response.status_code == 202, f"GUI submission failed ({response.status_code}): {response.get_data(as_text=True)}")
    body = response.get_json()
    require(body.get("status") == "SUCCESS", "GUI did not accept the run.")
    return body["run_id"]


def wait_terminal(run_id, timeout_seconds=3600):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        session = load_session(run_id)
        if session["status"] in {"COMPLETED", "FAILED"}:
            return session
        time.sleep(2)
    raise TimeoutError(f"{run_id} did not finish within {timeout_seconds} seconds.")


def validate_success(run_id, expected_sample, verification, exploration):
    paths = get_session_paths(run_id)
    session = load_session(run_id)
    config_path = paths["configuration_directory"] / "run_configuration.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    require(config["run_id"] == run_id, "Stored configuration run ID mismatch.")
    require(config["design"]["sample_id"] == expected_sample, "Stored sample identity mismatch.")
    require(config["execution"]["run_functional_verification"] is verification, "Verification setting changed.")
    require(config["execution"]["run_design_exploration"] is exploration, "Exploration setting changed.")
    backend_outputs = paths["run_directory"] / "backend" / "outputs"
    summary_path = paths["configuration_directory"] / "execution_summary.json"
    require(summary_path.is_file(), "Execution summary missing.")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    require(summary.get("run_id") == run_id, "Execution summary run ID mismatch.")
    require(summary.get("backend_status") == "COMPLETED", "Backend did not complete.")
    require(summary.get("finalization_status") == "COMPLETED", "Finalization did not complete.")
    require(summary.get("output_directory") == str(backend_outputs.resolve()), "Authoritative output directory mismatch.")
    require(summary.get("bitstream_status") == "SKIPPED", "No-constraint run should skip bitstream generation.")
    require(bool(summary.get("bitstream_skip_reason")), "Bitstream skip reason missing.")
    require(summary.get("deployment_ready") is False, "Deployment readiness safety flag changed.")
    require(summary.get("automatic_deployment_allowed") is False, "Automatic deployment safety flag changed.")
    require(summary.get("report_scope") in {"RTL_ANALYSIS_ONLY", "FPGA_IMPLEMENTATION_REPORT", "BITSTREAM_GENERATED"}, "Invalid final report scope.")
    require(backend_outputs.is_dir(), "Per-run backend output directory missing.")
    artifacts = [path for path in backend_outputs.rglob("*") if path.is_file()]
    require(artifacts, "No generated backend artifacts.")
    require(not list(backend_outputs.rglob("*.bin")) and not list(backend_outputs.rglob("*.bit")), "Unexpected bitstream produced without constraints.")
    require(session["status"] == "COMPLETED", "Session is not COMPLETED.")
    required_reports = [
        backend_outputs / "stage3" / "latest_final_report.json",
        backend_outputs / "stage3" / "latest_export.json",
        backend_outputs / "stage3" / "latest_visualization_report.json",
    ]
    missing = [str(path) for path in required_reports if not path.is_file()]
    require(not missing, "Finalization artifacts missing: " + ", ".join(missing))
    return {
        "status": "PASS",
        "session_status": session["status"],
        "summary": summary,
        "artifact_file_count": len(artifacts),
        "backend_outputs": str(backend_outputs.resolve()),
        "run_configuration": str(config_path.resolve()),
        "input_manifest": str((paths["configuration_directory"] / "input_manifest.json").resolve()),
        "pipeline_log": str((paths["logs_directory"] / "pipeline.log").resolve()),
    }


def main():
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    results = []
    run_ids = []

    selected_cases = {
        value.strip().upper()
        for value in os.environ.get(
            "FPGA_BATCH3_CASES",
            ",".join(case[0] for case in CASES) + ",T06"
        ).split(",")
        if value.strip()
    }
    invalid_cases = selected_cases - {case[0] for case in CASES} - {"T06"}
    require(not invalid_cases, f"Unknown Batch 3 cases: {sorted(invalid_cases)}")

    for test_id, sample, family, device, verification, exploration in CASES:
        if test_id not in selected_cases:
            continue
        print(f"\n[{test_id}] Submitting {sample} on {family} {device}", flush=True)
        case = {"test_id": test_id, "sample": sample}
        try:
            run_id = submit(client, make_configuration(client, sample, family, device, verification, exploration))
            run_ids.append(run_id)
            session = wait_terminal(run_id)
            if session["status"] != "COMPLETED":
                raise RuntimeError(f"Run failed: {session.get('error')}")
            case.update({"run_id": run_id, **validate_success(run_id, sample, verification, exploration)})
        except Exception as error:
            case.update({"status": "FAIL", "error": f"{type(error).__name__}: {error}", "traceback": traceback.format_exc()})
        results.append(case)
        print(f"[{test_id}] {case['status']}", flush=True)

    if "T06" in selected_cases:
        print("\n[T06] Submitting invalid uploaded RTL for controlled failure", flush=True)
        case = {"test_id": "T06", "sample": None}
        try:
            config = make_configuration(client, "binary_counter", "iCE40", "HX8K", False, False)
            run_id = submit(client, config, invalid_upload=True)
            run_ids.append(run_id)
            session = wait_terminal(run_id)
            paths = get_session_paths(run_id)
            log_path = paths["logs_directory"] / "pipeline.log"
            error_path = paths["logs_directory"] / "execution_error.log"
            logs = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in (log_path, error_path) if path.is_file())
            require(session["status"] == "FAILED", f"Invalid RTL session status was {session['status']}.")
            require(bool(session.get("error")), "Controlled failure did not preserve an error summary.")
            require("PIPELINE EXECUTION FAILED" in logs or "Error Type:" in logs or "Backend exited with code" in logs, "Failure logs do not identify a controlled backend failure.")
            case.update({"run_id": run_id, "status": "PASS", "session_status": session["status"], "error": session.get("error"), "pipeline_log": str(log_path.resolve()), "execution_error_log": str(error_path.resolve())})
        except Exception as error:
            case.update({"status": "FAIL", "error": f"{type(error).__name__}: {error}", "traceback": traceback.format_exc()})
        results.append(case)
        print(f"[T06] {case['status']}", flush=True)

    require(len(run_ids) == len(set(run_ids)), "Run IDs are not unique; isolation failed.")
    output_paths = [str((get_session_paths(run_id)["run_directory"] / "backend" / "outputs").resolve()) for run_id in run_ids]
    require(len(output_paths) == len(set(output_paths)), "Backend output directories are not isolated.")
    for result in results:
        result["run_ids_unique"] = True
        result["backend_output_paths_unique"] = True
    report = {"schema_version": "1.0", "validation_type": "GENUINE_GUI_PIPELINE", "cases": results, "passed": sum(item["status"] == "PASS" for item in results), "failed": sum(item["status"] != "PASS" for item in results), "run_ids": run_ids}
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nBatch 3: {report['passed']}/{len(results)} passed; {report['failed']} failed.")
    print(f"Report: {REPORT_PATH}")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
