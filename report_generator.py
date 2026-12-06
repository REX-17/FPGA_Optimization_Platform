import json
from pathlib import Path
from datetime import datetime, timezone

PROJECT_ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_ROOT / "outputs"


def generate_report(
    rtl_files,
    top_module,
    structural_results,
    simulation_results,
    synthesis_results
):

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    report_path = OUTPUT_DIR / "analysis_report.json"

    report = {
        "project": "FPGA Design Analysis and Optimization Platform",
        "stage": "Stage 1 - RTL Analysis and Synthesis",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "design": {
            "rtl_files": [
                str(file) for file in rtl_files
            ],
            "top_module": top_module
        },

        "structural_analysis": structural_results,

        "functional_simulation": (
            simulation_results
            if simulation_results is not None
            else {"verification_status": "SKIPPED"}
        ),

        "generic_synthesis": synthesis_results,

        "pipeline_status": "COMPLETED"
    }

    with open(
        report_path, "w", encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=4)

    print("\n" + "=" * 50)
    print("CONSOLIDATED ANALYSIS REPORT")
    print("=" * 50)

    print("\nReport generated successfully.")
    print(f"Report location: {report_path}")

    return report_path

def generate_error_report(error, current_stage):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = OUTPUT_DIR / "error_report.json"

    report = {
        "project": (
            "FPGA Design Analysis and Optimization Platform"
        ),

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "pipeline_status": "FAILED",

        "failed_stage": current_stage,

        "error_type": type(error).__name__,

        "error_message": str(error)
    }

    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(report, file, indent=4)

    print(f"\nError report saved: {report_path}")

    return report_path