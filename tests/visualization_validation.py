
import sys
import json
import shutil
import tempfile
import subprocess
import zipfile
import traceback

from pathlib import Path
from datetime import datetime, timezone


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))


from visualization.waveform_visualizer import (
    parse_vcd,
    render_waveform,
    format_bus_value
)

from visualization.architecture_visualizer import (
    render_architecture
)

from visualization.performance_visualizer import (
    calculate_pareto_front
)


OUTPUT_DIR = PROJECT_ROOT / "outputs"

WORKSPACE_ROOT = (
    OUTPUT_DIR
    / "deployment_integration_validation"
    / "validation_jlh_v_ai"
)

REPORT_PATH = (
    OUTPUT_DIR
    / "visualization_validation_report.json"
)

FAMILIES = ("ECP5", "iCE40")

RESULTS = []

FAMILY_REPORTS = {}


def require(condition, message):

    if not condition:

        raise AssertionError(message)


def run_test(test_id, name, function):

    print("\n" + "-" * 70)

    print(f"{test_id} - {name}")

    try:

        details = function()

        result = {
            "test_id": test_id,
            "name": name,
            "status": "PASS",
            "details": details
        }

        print("RESULT: PASS")

    except Exception as error:

        result = {
            "test_id": test_id,
            "name": name,
            "status": "FAIL",
            "error": str(error),
            "traceback": traceback.format_exc()
        }

        print("RESULT: FAIL")

        print(
            f"{type(error).__name__}: {error}"
        )

    RESULTS.append(result)


def run_workspace_command(
    family,
    code,
    label
):

    workspace = WORKSPACE_ROOT / family

    require(
        workspace.is_dir(),
        f"Workspace missing: {workspace}"
    )

    process = subprocess.run(
        [
            sys.executable,
            "-c",
            code
        ],
        cwd=workspace,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600
    )

    log_directory = (
        OUTPUT_DIR
        / "visualization_validation_logs"
    )

    log_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    log_path = (
        log_directory
        / f"{family}_{label}.txt"
    )

    log_path.write_text(
        process.stdout
        + "\n"
        + process.stderr,
        encoding="utf-8"
    )

    require(
        process.returncode == 0,
        (
            f"{family} command failed.\n"
            f"{process.stderr}\n"
            f"{process.stdout}\n"
            f"Log: {log_path}"
        )
    )

    return process.stdout


def test_family_pipeline(family):

    workspace = WORKSPACE_ROOT / family

    require(
        workspace.is_dir(),
        f"Missing validation workspace: {workspace}"
    )

    shutil.copytree(
        PROJECT_ROOT / "visualization",
        workspace / "visualization",
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(
            "__pycache__",
            "*.pyc"
        )
    )

    code = """
import json

from visualization.visualization_manager import (
    generate_visualizations
)

report = generate_visualizations()

print(json.dumps(report))
"""

    output = run_workspace_command(
        family,
        code,
        "generation"
    )

    report = json.loads(
        output.strip().splitlines()[-1]
    )

    require(
        report["target"]["family"] == family,
        "Unexpected FPGA family."
    )

    require(
        report["visualization_generation_status"]
        == "COMPLETED",
        "Visualization generation incomplete."
    )

    require(
        report["visualization_integrity_status"]
        == "PASSED",
        "Visualization integrity failed."
    )

    require(
        report["generated_architecture_count"] == 5,
        "Expected five architecture diagrams."
    )

    require(
        report["generated_performance_count"] > 0,
        "No performance charts generated."
    )

    require(
        report["generated_waveform_count"] >= 3,
        "Expected all three simulation stages."
    )

    FAMILY_REPORTS[family] = report

    print(
        "Architecture diagrams:",
        report["generated_architecture_count"]
    )

    print(
        "Performance charts:",
        report["generated_performance_count"]
    )

    print(
        "Simulation waveforms:",
        report["generated_waveform_count"]
    )

    print(
        "Dashboard:",
        report["dashboard"]["path"]
    )

    return {
        "family": family,
        "total_visualizations":
            report["total_visualization_count"],
        "dashboard":
            report["dashboard"]["path"]
    }


def require_family_reports():

    require(
        all(
            family in FAMILY_REPORTS
            for family in FAMILIES
        ),
        "Both genuine family pipelines must pass first."
    )


def test_architecture_accuracy():

    require_family_reports()

    code = """
import json

from pathlib import Path
from collections import Counter

from visualization.data_extractor import (
    extract_visualization_data
)

from visualization.architecture_visualizer import (
    normalize_rtl_module,
    select_netlist_module
)

from visualization.visualization_manager import (
    load_latest_visualization_report
)

data = extract_visualization_data()

report = load_latest_visualization_report()

diagrams = report["architecture_summary"]["diagrams"]

top = data["design"]["top_module"]

rtl = data["architecture"]["rtl"]["modules"][top]

normalized = normalize_rtl_module(rtl)

assert len(normalized["cells"]) > 0, (
    "RTL connectivity extraction returned no cells."
)

assert diagrams["rtl_architecture"]["cell_count"] == (
    len(normalized["cells"])
)

assert diagrams["rtl_architecture"]["edge_count"] > 0

for scope in ("baseline", "final"):

    for kind in ("mapped", "routed"):

        source = data["architecture"][scope][
            kind + "_netlist"
        ]

        reference = source["reference"]

        with Path(reference["path"]).open(
            encoding="utf-8"
        ) as file:

            raw = json.load(file)

        _, module = select_netlist_module(
            raw,
            top
        )

        diagram = diagrams[
            f"{scope}_{kind}_architecture"
        ]

        cells = module.get("cells", {})

        expected_counts = dict(
            Counter(
                cell["type"]
                for cell in cells.values()
            )
        )

        assert diagram["cell_count"] == len(cells)

        assert (
            diagram["cell_type_counts"]
            == expected_counts
        )

        assert diagram["port_count"] == len(
            module.get("ports", {})
        )

        assert (
            diagram["physical_routing_fabric_visualized"]
            is False
        )

print("Architecture counts and connectivity validated.")
"""

    for family in FAMILIES:

        run_workspace_command(
            family,
            code,
            "architecture_accuracy"
        )

    return "Both family architecture checks passed."


def test_performance_accuracy():

    require_family_reports()

    code = """
import math

from visualization.data_extractor import (
    extract_visualization_data
)

from visualization.visualization_manager import (
    load_latest_visualization_report
)

from finalization.final_report import (
    load_latest_final_report
)

data = extract_visualization_data()

source = load_latest_final_report()

report = load_latest_visualization_report()

charts = report["performance_summary"]["charts"]

for scope, source_key in (
    ("baseline", "baseline_implementation"),
    ("final", "final_implementation_metrics")
):

    timing = data["timing"][scope]

    assert timing["status"] == "AVAILABLE"

    frequency = timing["achieved_fmax_mhz"]

    assert isinstance(frequency, (int, float))

    assert frequency > 0

    expected = source[source_key]["performance"][
        "achieved_fmax_mhz"
    ]

    assert math.isclose(
        frequency,
        expected,
        rel_tol=1e-9
    )

    resources = data["resources"][scope]

    assert resources["status"] == "AVAILABLE"

    assert resources["native_resources"], (
        f"{scope} native resource extraction is empty."
    )

    for resource in resources["native_resources"]:

        used = resource["used"]

        available = resource["available"]

        if used is not None:

            assert used >= 0

        if available is not None:

            assert available >= 0

    assert charts[
        scope + "_resource_utilization"
    ]["status"] == "COMPLETED"

for name in (
    "frequency_comparison",
    "timing_margin",
    "resource_comparison",
    "physical_primitive_comparison"
):

    assert charts[name]["status"] == "COMPLETED", (
        f"Expected chart unavailable: {name}"
    )

print("Resource and timing source checks passed.")
"""

    for family in FAMILIES:

        run_workspace_command(
            family,
            code,
            "performance_accuracy"
        )

    return "Both family metric checks passed."


def test_optimization_visualization():

    require_family_reports()

    points = [
        {
            "candidate_id": "A",
            "resource_count": 10,
            "frequency_mhz": 100
        },
        {
            "candidate_id": "B",
            "resource_count": 12,
            "frequency_mhz": 120
        },
        {
            "candidate_id": "C",
            "resource_count": 15,
            "frequency_mhz": 90
        },
        {
            "candidate_id": "D",
            "resource_count": 20,
            "frequency_mhz": 150
        }
    ]

    frontier = calculate_pareto_front(
        points
    )

    require(
        {
            point["candidate_id"]
            for point in frontier
        } == {"A", "B", "D"},
        "Incorrect Pareto frontier."
    )

    code = """
from visualization.data_extractor import (
    extract_visualization_data
)

from finalization.final_report import (
    load_latest_final_report
)

data = extract_visualization_data()

source = load_latest_final_report()

optimization = data["optimization"]

assert (
    optimization["selected_candidate_id"]
    == source["selected_candidate_id"]
)

expected = source[
    "optimization_results"
].get("comparison_groups", [])

assert optimization["comparison_groups"] == expected

print("Optimization selection and groups validated.")
"""

    for family in FAMILIES:

        run_workspace_command(
            family,
            code,
            "optimization_accuracy"
        )

    return {
        "pareto_frontier": ["A", "B", "D"],
        "ranking_chart_tested_in_this_test": False,
        "note": (
            "Dedicated ranking fixture checked separately in T12."
        )
    }


def create_test_vcd(path):

    content = """$date
    Test fixture
$end
$version
    Visualization validation
$end
$timescale 1ps $end
$scope module tb $end
$var wire 1 ! clk $end
$var wire 4 # data [3:0] $end
$upscope $end
$enddefinitions $end
#0
$dumpvars
0!
b0000 #
$end
#5000
1!
b1010 #
#10000
0!
bx #
#15000
z!
b0011 #
#20000
1!
"""

    path.write_text(
        content,
        encoding="utf-8"
    )


def test_waveform_accuracy():

    require_family_reports()

    with tempfile.TemporaryDirectory() as temp:

        directory = Path(temp)

        vcd_path = directory / "test.vcd"

        create_test_vcd(vcd_path)

        parsed = parse_vcd(vcd_path)

        require(
            parsed["signal_count"] == 2,
            "Incorrect signal count."
        )

        require(
            parsed["end_time_ns"] == 20,
            "Incorrect timescale conversion."
        )

        require(
            parsed["transitions"]["!"] == [
                (0, "0"),
                (5000, "1"),
                (10000, "0"),
                (15000, "z"),
                (20000, "1")
            ],
            "Incorrect scalar transitions."
        )

        require(
            parsed["transitions"]["#"] == [
                (0, "0000"),
                (5000, "1010"),
                (10000, "xxxx"),
                (15000, "0011")
            ],
            "Incorrect bus transitions."
        )

        require(
            format_bus_value("1010", "hex") == "0xA",
            "Incorrect hexadecimal conversion."
        )

        require(
            format_bus_value("1010", "decimal") == "10",
            "Incorrect decimal conversion."
        )

        require(
            format_bus_value("1010", "binary") == "0b1010",
            "Incorrect binary conversion."
        )

        result = render_waveform(
            parsed,
            directory / "test_waveform.html",
            "Waveform validation"
        )

        require(
            result["status"] == "COMPLETED",
            "Waveform rendering failed."
        )

    for family, report in FAMILY_REPORTS.items():

        waveforms = report[
            "waveform_summary"
        ]["waveforms"]

        stages = {
            waveform["simulation_stage"]

            for waveform in waveforms.values()

            if waveform["status"] == "COMPLETED"
        }

        require(
            stages == {
                "RTL_FUNCTIONAL",
                "POST_SYNTHESIS_FUNCTIONAL",
                "POST_ROUTE_FUNCTIONAL"
            },
            f"{family} simulation stages missing."
        )

    return "VCD values, timestamps and rendering passed."


def test_visualization_limits():

    with tempfile.TemporaryDirectory() as temp:

        directory = Path(temp)

        module = {
            "ports": {},
            "cells": {
                f"cell_{index}": {
                    "type": "SB_LUT4",
                    "connections": {},
                    "port_directions": {}
                }

                for index in range(150)
            }
        }

        architecture = render_architecture(
            module,
            "Large design",
            directory / "large_design.svg",
            cell_limit=100
        )

        require(
            architecture["visualization_mode"]
            == "SUMMARY",
            "Large design was not summarized."
        )

        require(
            architecture["cell_count"] == 150,
            "Large design cell count incorrect."
        )

        vcd_path = directory / "test.vcd"

        create_test_vcd(vcd_path)

        parsed = parse_vcd(
            vcd_path,
            transition_limit=3
        )

        require(
            parsed["truncated"] is True,
            "Transition limit was not enforced."
        )

        require(
            parsed["transition_count"] == 3,
            "Incorrect transition limit."
        )

        waveform = render_waveform(
            parsed,
            directory / "partial.html",
            "Partial waveform",
            signal_limit=1
        )

        require(
            waveform["displayed_signal_count"] == 1,
            "Signal limit was not enforced."
        )

        require(
            waveform["displayed_end_time_ns"]
            < waveform["simulation_end_time_ns"],
            "Partial waveform extends beyond recorded data."
        )

        try:

            parse_vcd(
                vcd_path,
                file_size_limit=1
            )

        except ValueError:

            pass

        else:

            raise AssertionError(
                "File size limit was not enforced."
            )

    return "Architecture and waveform limits passed."


def test_optional_data():

    from visualization.data_extractor import (
        extract_architecture_data,
        extract_timing_data,
        extract_resource_data,
        extract_optimization_data,
        extract_waveform_data
    )

    from visualization.performance_visualizer import (
        generate_performance_visualizations
    )

    from visualization.waveform_visualizer import (
        generate_waveform_visualizations
    )

    source = {
        "design": {
            "top_module": "rtl_only"
        },
        "structural_analysis": {},
        "generic_synthesis": {},
        "functional_simulation": {
            "verification_status": "SKIPPED"
        }
    }

    data = {
        "design": source["design"],
        "architecture":
            extract_architecture_data(source),
        "timing":
            extract_timing_data(source),
        "resources":
            extract_resource_data(source),
        "optimization":
            extract_optimization_data(source),
        "waveforms":
            extract_waveform_data(source)
    }

    require(
        data["timing"]["baseline"]["status"]
        == "NOT_AVAILABLE",
        "Missing timing incorrectly reported."
    )

    require(
        data["resources"]["final"]["status"]
        == "NOT_AVAILABLE",
        "Missing resources incorrectly reported."
    )

    require(
        data["waveforms"]["waveform_count"] == 0,
        "Unexpected waveform reference."
    )

    with tempfile.TemporaryDirectory() as temp:

        directory = Path(temp)

        performance = (
            generate_performance_visualizations(
                data,
                directory / "performance"
            )
        )

        waveforms = (
            generate_waveform_visualizations(
                data,
                directory / "waveforms"
            )
        )

        require(
            performance["generated_chart_count"] == 0,
            "Charts generated without metrics."
        )

        require(
            waveforms["generated_waveform_count"] == 0,
            "Waveforms generated without source data."
        )

    return {
        "missing_optional_data_handling": "PASSED",
        "full_rtl_only_pipeline_tested": False
    }


def test_dashboard_and_package():

    require_family_reports()

    code = """
import json
import zipfile

from pathlib import Path

from visualization.visualization_manager import (
    load_latest_visualization_report,
    validate_visualization_package
)

report = load_latest_visualization_report()

dashboard = Path(
    report["dashboard"]["path"]
)

assert dashboard.is_file()

content = dashboard.read_text(
    encoding="utf-8"
)

assert "FPGA Design Visualization Dashboard" in content

manifest = json.loads(
    Path(
        report["manifest"]["path"]
    ).read_text(encoding="utf-8")
)

for record in report[
    "visualization_artifacts"
].values():

    assert record["relative_path"] in content

package = report[
    "visualization_package"
]["path"]

assert validate_visualization_package(
    package,
    manifest
)

with zipfile.ZipFile(package) as archive:

    assert "visualization_dashboard.html" in (
        archive.namelist()
    )

    assert "visualization_manifest.json" in (
        archive.namelist()
    )

    assert len(archive.namelist()) == (
        report["total_visualization_count"] + 2
    )

print("Dashboard and ZIP package validated.")
"""

    for family in FAMILIES:

        run_workspace_command(
            family,
            code,
            "dashboard_package"
        )

    return "Dashboard and ZIP integrity passed."


def test_integrity_and_safety():

    require_family_reports()

    code = """
import copy

from pathlib import Path

from visualization.visualization_manager import (
    load_latest_visualization_report,
    validate_source_identity
)

from finalization.final_report import (
    load_latest_final_report
)

report = load_latest_visualization_report()

source = load_latest_final_report()

for field in (
    "physical_hardware_validated",
    "deployment_ready",
    "automatic_deployment_allowed",
    "full_timing_signoff"
):

    assert report[field] is False

stale = copy.deepcopy(report)

stale["source_report_generated_at"] = "STALE"

try:

    validate_source_identity(stale, source)

except ValueError:

    pass

else:

    raise AssertionError(
        "Stale source identity accepted."
    )

unsafe = copy.deepcopy(report)

unsafe["deployment_ready"] = True

try:

    validate_source_identity(unsafe, source)

except ValueError:

    pass

else:

    raise AssertionError(
        "Unsafe deployment status accepted."
    )

# Temporarily modify a generated visualization,
# then restore its original bytes.

artifact = next(
    iter(report["visualization_artifacts"].values())
)

path = Path(artifact["path"])

original = path.read_bytes()

try:

    path.write_bytes(
        original + b"CORRUPTION_TEST"
    )

    rejected = False

    try:

        load_latest_visualization_report()

    except Exception:

        rejected = True

    assert rejected, (
        "Corrupted visualization was accepted."
    )

finally:

    path.write_bytes(original)

restored = load_latest_visualization_report()

assert restored == report

print("Stale source, corruption and safety checks passed.")
"""

    for family in FAMILIES:

        run_workspace_command(
            family,
            code,
            "integrity_safety"
        )

    return "Both family integrity and safety checks passed."


def test_new_chart_accuracy():
    from visualization.performance_visualizer import (
        generate_candidate_ranking, generate_pareto_visualizations,
        generate_critical_path
    )
    from unittest.mock import patch
    captured = {}
    def capture(figure, output_path, title, metadata=None):
        captured[Path(output_path).stem] = figure.to_plotly_json()
        return {'status': 'COMPLETED', 'metadata': metadata}
    candidates = [dict(candidate_id=n, achieved_fmax_mhz=f,
                       resources={'total_mapped_cells': r}, requirement_status='PASS')
                  for n,r,f in [('A',10,100),('B',12,120),('C',15,90)]]
    rows = [dict(candidate_id='A',rank=2,objective_score=.4),
            dict(candidate_id='B',rank=1,objective_score=.8),
            dict(candidate_id='C',rank=None,objective_score=None)]
    data = {'optimization': {'candidates': candidates, 'selected_candidate_id':'B',
            'comparison_groups':[{'configurations':rows}]},
            'timing': {'baseline': {'critical_synchronous_path': {
                'segments':[{'type':'logic','delay_ns':.25},{'type':'routing','delay_ns':.75}],
                'total_delay_ns':1.0}}}}
    with tempfile.TemporaryDirectory() as temp, patch('visualization.performance_visualizer.save_figure', side_effect=capture):
        ranking = generate_candidate_ranking(data,temp)['candidate_ranking_group_1']
        actual = {r['candidate_id']:r['rank'] for r in ranking['metadata']['candidates']}
        require(actual == {'A':2,'B':1,'C':None}, 'Ranking mismatch')
        table = captured['candidate_ranking_group_1']['data'][0]['cells']['values']
        require(dict(zip(table[0],table[1])) == {'A':2,'B':1,'C':'Not ranked'}, 'Ranking table mismatch')
        pareto = generate_pareto_visualizations(data,temp)
        require(len(pareto)==1,'Expected one Pareto chart')
        meta = next(iter(pareto.values()))['metadata']
        require(set(meta['frontier_candidate_ids'])=={'A','B'},'Pareto frontier mismatch')
        require({(p['candidate_id'],p['resource_count'],p['frequency_mhz']) for p in meta['plotted_points']} == {('A',10,100),('B',12,120),('C',15,90)},'Pareto coordinates mismatch')
        critical = generate_critical_path(data,'baseline',Path(temp)/'critical.html')
        require(list(captured['critical']['data'][0]['y'])==[.25,.75],'Critical path bar values mismatch')
        require(critical['metadata']['plotted_delay_sum_ns']==1.0,'Critical path sum mismatch')
    return 'Synthetic ranking, Pareto coordinates and critical path figure values checked.'


def test_standalone_waveform():
    from unittest.mock import patch
    from visualization import data_extractor as extractor
    from visualization import waveform_visualizer as renderer
    from finalization.artifact_manager import create_artifact_record
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        outputs=root/'outputs'
        outputs.mkdir()
        path=outputs/'waveform.vcd'
        create_test_vcd(path)
        source={'report_scope':'RTL_ANALYSIS_ONLY','functional_simulation':{
            'success':True,'verification_status':'PASS','waveform_status':'AVAILABLE',
            'waveform_count':1,'waveform_files':[create_artifact_record(path)]}}
        with patch.object(extractor,'OUTPUT_DIR',outputs), patch.object(renderer,'__file__',str(root/'visualization'/'waveform_visualizer.py')):
            data=extractor.extract_waveform_data(source)
            require(data['waveform_count']==1,'Standalone waveform missing')
            result=renderer.generate_waveform_visualizations({'report_scope':'RTL_ANALYSIS_ONLY','waveforms':data},root/'charts')
            require(result['generated_waveform_count']==1,'Standalone rendering failed')
            path.write_text('corrupted',encoding='utf-8')
            try:
                extractor.extract_waveform_data(source)
            except (ValueError,RuntimeError):
                pass
            else:
                raise AssertionError('Corrupted waveform accepted')
    return 'Standalone RTL waveform extraction, rendering and corruption rejection checked using fixture.'


def main():

    print("=" * 70)

    print("STAGE 3.5 - CONSOLIDATED VISUALIZATION VALIDATION")

    print("=" * 70)

    run_test(
        "T01",
        "Genuine ECP5 visualization pipeline",
        lambda: test_family_pipeline("ECP5")
    )

    run_test(
        "T02",
        "Genuine iCE40 visualization pipeline",
        lambda: test_family_pipeline("iCE40")
    )

    run_test(
        "T03",
        "RTL and FPGA architecture accuracy",
        test_architecture_accuracy
    )

    run_test(
        "T04",
        "Resource and timing chart source accuracy",
        test_performance_accuracy
    )

    run_test(
        "T05",
        "Optimization identity and Pareto calculation",
        test_optimization_visualization
    )

    run_test(
        "T06",
        "VCD parsing and waveform generation",
        test_waveform_accuracy
    )

    run_test(
        "T07",
        "Large-design and waveform limits",
        test_visualization_limits
    )

    run_test(
        "T08",
        "Missing optional data handling",
        test_optional_data
    )

    run_test(
        "T09",
        "Dashboard, ZIP and artifact integrity",
        test_dashboard_and_package
    )

    run_test(
        "T10",
        "Stale source, corruption and safety",
        test_integrity_and_safety
    )

    run_test("T11", "Standalone RTL waveform", test_standalone_waveform)
    run_test("T12", "Ranking, Pareto and critical path accuracy", test_new_chart_accuracy)

    passed = sum(
        result["status"] == "PASS"

        for result in RESULTS
    )

    failed = len(RESULTS) - passed

    report = {
        "stage": "3.5",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_tests": len(RESULTS),

        "passed_tests": passed,

        "failed_tests": failed,

        "validation_status":
            "PASSED" if failed == 0 else "FAILED",

        "results": RESULTS,

        "remaining_coverage": [
            "Full RTL-only visualization pipeline",
            "Genuine report chart numerical cross-checks",
            "Browser-level visual inspection"
        ],

        "physical_hardware_validated": False,

        "deployment_ready": False
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    REPORT_PATH.write_text(
        json.dumps(
            report,
            indent=2
        ),
        encoding="utf-8"
    )

    print("\n" + "=" * 70)

    print("FINAL VALIDATION SUMMARY")

    print("=" * 70)

    for result in RESULTS:

        print(
            f"{result['test_id']} | "
            f"{result['status']:4} | "
            f"{result['name']}"
        )

    print("\nTotal tests:", len(RESULTS))

    print("Passed:", passed)

    print("Failed:", failed)

    print(
        "Validation status:",
        report["validation_status"]
    )

    print("Report:", REPORT_PATH)

    print("=" * 70)

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    raise SystemExit(main())
