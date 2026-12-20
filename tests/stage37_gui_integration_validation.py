"""Stage 3.7 genuine GUI upload, multi-file, constraint and download checks."""
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app
from gui.session_manager import get_session_paths, load_session


RTL_TOP = b"module top(input wire clk, input wire rst, output wire [1:0] q); counter u_counter(.clk(clk), .rst(rst), .q(q)); endmodule\n"
RTL_CHILD = b"module counter(input wire clk, input wire rst, output reg [1:0] q); always @(posedge clk) if (rst) q <= 0; else q <= q + 1'b1; endmodule\n"
TB = b"`timescale 1ns/1ps\nmodule counter_tb; reg clk=0; reg rst=1; wire [1:0] q; top dut(.clk(clk),.rst(rst),.q(q)); always #5 clk=~clk; initial begin repeat(2) @(posedge clk); #1; if(q!==0) $fatal(1,\"reset failed\"); @(negedge clk); rst=0; repeat(3) begin @(posedge clk); #1; end if(q!==3) $fatal(1,\"count failed\"); $display(\"VERIFICATION_STATUS: PASS\"); $finish; end endmodule\n"
CASES = [
    ("ECP5", "LFE5U-45F", "CABGA381", "6", ".lpf", 'LOCATE COMP "clk" SITE "A10";\nLOCATE COMP "rst" SITE "A11";\nLOCATE COMP "q[0]" SITE "A12";\nLOCATE COMP "q[1]" SITE "A13";\n'),
    ("iCE40", "HX8K", "ct256", None, ".pcf", "set_io clk A1\nset_io rst A10\nset_io q[0] A11\nset_io q[1] A15\n"),
]


def require(value, message):
    if not value:
        raise AssertionError(message)


def config(client, family, device, package, speed):
    groups = client.get("/api/devices").get_json()["families"]
    dev = next(d for f in groups if f["name"] == family for d in f["devices"] if d["name"] == device)
    caps = dev["capabilities"]
    limits = {"LUT": 100, "FF": 100}
    if caps.get("dsp_supported"):
        limits["DSP"] = 100
    if caps.get("bram_supported"):
        limits["BRAM"] = 100
    return {
        "design": {"source": "UPLOADED_RTL", "rtl_files": [{"name": "top.v", "size": len(RTL_TOP)}, {"name": "counter.v", "size": len(RTL_CHILD)}], "testbench": {"name": "counter_tb.v", "size": len(TB)}, "top_module": "top", "testbench_top_module": "counter_tb"},
        "basic": {"family": family, "device": device, "target_frequency_mhz": 20, "optimisation_objective": "balanced"},
        "optional": {"rtl_parameters": {"overrides": {}, "exploration_ranges": {}}, "resource_limits_percent": limits, "constraint_file": None, "analysis_only": False},
        "advanced": {"package": package, "speed_grade": speed, "synthesis_strategy": "Default", "dsp_mapping": "Auto" if caps.get("dsp_supported") else "Unsupported", "bram_mapping": "Auto" if caps.get("bram_supported") else "Unsupported", "pnr_effort": "Standard", "max_iterations": 20, "exploration_strategy": "Quick", "placement_seed": 1},
        "execution": {"run_functional_verification": True, "dut_instance": "dut", "run_design_exploration": False, "automatic_selection_authorized": False},
    }


def main():
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    cases = []
    runs = []
    for family, device, package, speed, extension, constraint in CASES:
        entry = {"family": family, "device": device}
        try:
            cfg = config(client, family, device, package, speed)
            cfg["optional"]["constraint_file"] = {"name": "constraints" + extension, "size": len(constraint.encode())}
            data = {"configuration": json.dumps(cfg), "rtl_files": [(io.BytesIO(RTL_TOP), "top.v"), (io.BytesIO(RTL_CHILD), "counter.v")], "testbench": (io.BytesIO(TB), "counter_tb.v"), "constraint_file": (io.BytesIO(constraint.encode()), "constraints" + extension)}
            response = client.post("/api/runs", data=data, content_type="multipart/form-data")
            require(response.status_code == 202, f"submission {response.status_code}: {response.get_data(as_text=True)}")
            run_id = response.get_json()["run_id"]
            runs.append(run_id)
            deadline = time.monotonic() + 1800
            session = load_session(run_id)
            while session["status"] not in {"COMPLETED", "FAILED"} and time.monotonic() < deadline:
                time.sleep(2)
                session = load_session(run_id)
            require(session["status"] == "COMPLETED", f"pipeline {session['status']}: {session.get('error')}")
            paths = get_session_paths(run_id)
            outputs = paths["run_directory"] / "backend" / "outputs"
            summary = json.loads((paths["configuration_directory"] / "execution_summary.json").read_text(encoding="utf-8"))
            require(summary["bitstream_status"] == "SKIPPED", "unaccepted configuration must not generate a bitstream")
            require(summary["report_scope"] == "FPGA_IMPLEMENTATION_REPORT", "wrong report scope")
            require(summary["deployment_ready"] is False and summary["automatic_deployment_allowed"] is False, "deployment safety flags changed")
            require(not list(outputs.rglob("*.bit")) and not list(outputs.rglob("*.bin")), "unaccepted configuration generated a bitstream")
            for pointer in ("latest_final_report.json", "latest_export.json", "latest_visualization_report.json"):
                require((outputs / "stage3" / pointer).is_file(), f"missing {pointer}")
            page = client.get(f"/runs/{run_id}/results")
            downloads = client.get(f"/runs/{run_id}/downloads")
            require(page.status_code == 200 and b"Results Dashboard" in page.data, "results page failed")
            require(downloads.status_code == 200 and b"Available artifacts" in downloads.data, "downloads page failed")
            artifact = client.get(f"/runs/{run_id}/artifacts/final_report.json")
            require(artifact.status_code == 200, "indexed final report download failed")
            manifest = json.loads((paths["configuration_directory"] / "input_manifest.json").read_text(encoding="utf-8"))
            require(len(manifest["rtl_files"]) == 2, "multi-file input manifest mismatch")
            entry.update({"status": "PASS", "run_id": run_id, "bitstream_status": summary["bitstream_status"], "report_scope": summary["report_scope"], "artifact_count": sum(p.is_file() for p in outputs.rglob("*")), "verification_enabled": True, "uploaded_multi_file_rtl": True, "constraint_extension": extension, "results_download_pages": "PASS"})
        except Exception as error:
            entry.update({"status": "FAIL", "error": f"{type(error).__name__}: {error}"})
        cases.append(entry)
        print(f"{family}: {entry['status']} {entry.get('error', '')}", flush=True)
    require(len(runs) == len(set(runs)), "run IDs collided")
    outputs = [str((get_session_paths(run)["run_directory"] / "backend" / "outputs").resolve()) for run in runs]
    require(len(outputs) == len(set(outputs)), "backend output directories collided")
    report = {"stage": "3.7", "validation_type": "GUI_UPLOADED_MULTIFILE_CONSTRAINT_INTEGRATION", "cases": cases, "passed": sum(c["status"] == "PASS" for c in cases), "failed": sum(c["status"] != "PASS" for c in cases), "run_isolation": "PASS" if len(outputs) == len(runs) else "FAIL"}
    path = ROOT / "outputs" / "stage37_gui_integration_validation.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"GUI integration: {report['passed']}/{len(cases)} PASS; report={path}")
    return 0 if report["failed"] == 0 and len(runs) == 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
