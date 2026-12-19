
import json
import html
import shutil
import zipfile

from pathlib import Path
from datetime import datetime, timezone

from finalization.final_report import (
    load_latest_final_report
)

from finalization.artifact_manager import (
    create_artifact_record,
    validate_artifact_record,
    write_json_atomic
)

from visualization.data_extractor import (
    extract_visualization_data
)

from visualization.architecture_visualizer import (
    generate_architecture_visualizations
)

from visualization.performance_visualizer import (
    generate_performance_visualizations
)

from visualization.waveform_visualizer import (
    generate_waveform_visualizations
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

STAGE3_DIR = OUTPUT_DIR / "stage3"

VISUALIZATION_DIR = STAGE3_DIR / "visualization"

LATEST_VISUALIZATION_REPORT = (
    STAGE3_DIR / "latest_visualization_report.json"
)


def utc_timestamp():

    return datetime.now(
        timezone.utc
    ).isoformat()


def create_visualization_directory():

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    directory = (
        VISUALIZATION_DIR
        / f"VISUALIZATION_{timestamp}"
    )

    directory.mkdir(
        parents=True,
        exist_ok=False
    )

    return directory


def read_json(path):

    with Path(path).open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def require_condition(condition, message):

    if not condition:

        raise ValueError(message)


def validate_source_identity(data, source):

    fields = (
        "baseline_snapshot_id",
        "exploration_run_id",
        "target",
        "design",
        "report_scope"
    )

    for field in fields:

        require_condition(
            data.get(field) == source.get(field),
            f"Visualization source mismatch: {field}"
        )

    require_condition(
        data.get("source_report_generated_at")
        == source.get("generated_at"),

        "Visualization source report is stale."
    )

    require_condition(
        source.get("report_consistency_status")
        == "PASSED",

        "Source report consistency validation failed."
    )

    require_condition(
        source.get("report_generation_status")
        == "COMPLETED",

        "Source report generation is incomplete."
    )

    for field in (
        "deployment_ready",
        "automatic_deployment_allowed",
        "physical_hardware_validated"
    ):

        require_condition(
            data.get(field) is False,

            f"Unexpected visualization safety status: {field}"
        )

        require_condition(
            source.get(field) is False,

            f"Unexpected source safety status: {field}"
        )


def collect_visualization_results(
    architecture,
    performance,
    waveforms
):

    results = {}

    collections = (
        (
            "architecture",
            architecture.get("diagrams", {})
        ),

        (
            "performance",
            performance.get("charts", {})
        ),

        (
            "waveforms",
            waveforms.get("waveforms", {})
        )
    )

    for category, collection in collections:

        for name, result in collection.items():

            key = f"{category}/{name}"

            require_condition(
                key not in results,

                f"Duplicate visualization: {key}"
            )

            require_condition(
                result.get("status") in (
                    "COMPLETED",
                    "NOT_AVAILABLE"
                ),

                f"Invalid visualization status: {key}"
            )

            results[key] = {
                "category": category,

                "name": name,

                **result
            }

    return results


def validate_generated_visualizations(
    results,
    directory
):

    artifacts = {}

    used_paths = set()

    for name, result in results.items():

        if result["status"] != "COMPLETED":
            continue

        path = Path(
            result["path"]
        ).resolve()

        require_condition(
            path not in used_paths,

            f"Duplicate visualization path: {path}"
        )

        used_paths.add(path)

        record = create_artifact_record(path)

        validate_artifact_record(
            record,
            directory
        )

        require_condition(
            record["size_bytes"] > 0,

            f"Empty visualization: {name}"
        )

        expected_suffix = {
            "SVG": ".svg",
            "HTML": ".html"
        }.get(result.get("format"))

        require_condition(
            expected_suffix is not None
            and path.suffix.lower()
            == expected_suffix,

            f"Invalid visualization format: {name}"
        )

        if expected_suffix == ".svg":

            with path.open(
                "r",
                encoding="utf-8"
            ) as file:

                content = file.read(4096)

            require_condition(
                "<svg" in content,

                f"Invalid SVG content: {name}"
            )

        elif expected_suffix == ".html":

            with path.open(
                "r",
                encoding="utf-8"
            ) as file:

                content = file.read(4096).lower()

            require_condition(
                "<html" in content,

                f"Invalid HTML content: {name}"
            )

        artifacts[name] = {
            **record,

            "integrity_status": "PASSED",

            "category": result["category"],

            "format": result["format"],

            "relative_path": path.relative_to(
                directory.resolve()
            ).as_posix()
        }

    return artifacts


def escape_text(value):

    if value is None:

        return "Not available"

    return html.escape(
        str(value),
        quote=True
    )


def generate_dashboard(
    data,
    results,
    artifacts,
    directory
):

    directory = Path(directory).resolve()

    dashboard_path = (
        directory / "visualization_dashboard.html"
    )

    design = data.get("design", {})

    target = data.get("target") or {}

    optimization = data.get(
        "optimization", {}
    )

    completed = len(artifacts)

    unavailable = sum(
        result["status"] == "NOT_AVAILABLE"

        for result in results.values()
    )

    sections = []

    categories = (
        ("architecture", "Hardware Architecture"),

        ("performance", "Performance and Optimization"),

        ("waveforms", "Simulation Waveforms")
    )

    for category, title in categories:

        cards = []

        for key, result in results.items():

            if result["category"] != category:
                continue

            name = escape_text(
                result.get(
                    "title",
                    result["name"].replace(
                        "_", " "
                    ).title()
                )
            )

            if result["status"] != "COMPLETED":

                reason = escape_text(
                    result.get(
                        "reason",
                        "Source data unavailable."
                    )
                )

                cards.append(
                    f"""
                    <article class="card">
                        <h3>{name}</h3>
                        <p class="unavailable">
                            Not available
                        </p>
                        <p>{reason}</p>
                    </article>
                    """
                )

                continue

            artifact = artifacts[key]

            relative_path = escape_text(
                artifact["relative_path"]
            )

            details = []

            if result.get("visualization_mode"):

                details.append(
                    "Mode: "
                    + escape_text(
                        result["visualization_mode"]
                    )
                )

            if result.get("cell_count") is not None:

                details.append(
                    "Cells: "
                    + escape_text(
                        result["cell_count"]
                    )
                )

            if result.get(
                "displayed_signal_count"
            ) is not None:

                details.append(
                    "Displayed signals: "
                    + escape_text(
                        result["displayed_signal_count"]
                    )
                )

            if result.get("truncated"):

                details.append(
                    "Partial waveform"
                )

            detail_text = " | ".join(details)

            warnings = result.get(
                "warnings", []
            )

            warning_html = "".join(
                f'<p class="warning">'
                f'{escape_text(warning)}</p>'

                for warning in warnings
            )

            if result["format"] == "SVG":

                preview = (
                    f'<img loading="lazy" '
                    f'src="{relative_path}" '
                    f'alt="{name}">'
                )

            else:

                preview = (
                    f'<iframe loading="lazy" '
                    f'src="{relative_path}" '
                    f'title="{name}"></iframe>'
                )

            cards.append(
                f"""
                <article class="card">
                    <h3>{name}</h3>

                    <p class="success">
                        Generated and integrity checked
                    </p>

                    <p>{detail_text}</p>

                    {warning_html}

                    <a href="{relative_path}"
                       target="_blank"
                       rel="noopener noreferrer">
                        Open full visualization
                    </a>

                    <details>
                        <summary>Preview</summary>
                        {preview}
                    </details>
                </article>
                """
            )

        if not cards:

            cards.append(
                """
                <article class="card">
                    <p>No visualization data available.</p>
                </article>
                """
            )

        sections.append(
            f"""
            <section>
                <h2>{title}</h2>
                <div class="grid">
                    {''.join(cards)}
                </div>
            </section>
            """
        )

    document = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">

    <meta name="viewport"
          content="width=device-width, initial-scale=1">

    <title>FPGA Visualization Dashboard</title>

    <style>

        * {{
            box-sizing: border-box;
        }}

        body {{
            font-family: Arial, sans-serif;
            background: #F1F5F9;
            color: #0F172A;
            margin: 0;
        }}

        header {{
            background: #0F172A;
            color: white;
            padding: 32px;
        }}

        header h1 {{
            margin: 0 0 12px;
            font-size: 28px;
        }}

        main {{
            max-width: 1500px;
            margin: auto;
            padding: 24px;
        }}

        .grid {{
            display: grid;
            grid-template-columns:
                repeat(auto-fit, minmax(320px, 1fr));
            gap: 18px;
        }}

        .card {{
            background: white;
            border: 1px solid #CBD5E1;
            border-radius: 10px;
            padding: 20px;
            min-width: 0;
            overflow-wrap: anywhere;
        }}

        .card h3 {{
            margin-top: 0;
        }}

        .summary {{
            display: grid;
            grid-template-columns:
                repeat(auto-fit, minmax(180px, 1fr));
            gap: 14px;
        }}

        .metric {{
            background: white;
            padding: 18px;
            border-radius: 8px;
            border: 1px solid #CBD5E1;
        }}

        .metric strong {{
            display: block;
            font-size: 20px;
            margin-top: 8px;
            overflow-wrap: anywhere;
        }}

        .success {{
            color: #047857;
        }}

        .unavailable {{
            color: #64748B;
        }}

        .warning {{
            color: #92400E;
        }}

        .notice {{
            background: #FFF7ED;
            border-left: 4px solid #D97706;
            padding: 16px;
            margin: 20px 0;
        }}

        a {{
            color: #2563EB;
            text-decoration: none;
        }}

        details {{
            margin-top: 15px;
        }}

        summary {{
            cursor: pointer;
        }}

        img {{
            max-width: 100%;
            margin-top: 15px;
        }}

        iframe {{
            width: 100%;
            height: 550px;
            border: none;
            margin-top: 15px;
        }}

        section {{
            margin-top: 32px;
        }}

        footer {{
            padding: 24px;
            text-align: center;
            color: #64748B;
        }}

    </style>
</head>

<body>

<header>
    <h1>FPGA Design Visualization Dashboard</h1>

    <p>
        Intelligent FPGA Design Analysis
        and Optimization Platform
    </p>
</header>

<main>

    <div class="summary">

        <div class="metric">
            Top module
            <strong>
                {escape_text(design.get("top_module"))}
            </strong>
        </div>

        <div class="metric">
            FPGA family
            <strong>
                {escape_text(target.get("family"))}
            </strong>
        </div>

        <div class="metric">
            FPGA device
            <strong>
                {escape_text(target.get("device"))}
            </strong>
        </div>

        <div class="metric">
            Generated visualizations
            <strong>{completed}</strong>
        </div>

        <div class="metric">
            Unavailable visualizations
            <strong>{unavailable}</strong>
        </div>

        <div class="metric">
            Selected configuration
            <strong>
                {escape_text(
                    optimization.get("selected_candidate_id")
                )}
            </strong>
        </div>

    </div>

    <div class="notice">

        <strong>Engineering limitations</strong>

        <p>
            Timing results are implementation estimates.
            Architecture diagrams represent netlist connectivity.
            Simulation waveforms represent functional verification.
            Full timing signoff and physical hardware validation
            have not been established.
        </p>

        <p>
            These visualizations do not authorize deployment
            or FPGA programming.
        </p>

    </div>

    {''.join(sections)}

</main>

<footer>
    Generated: {escape_text(utc_timestamp())}
</footer>

</body>
</html>
"""

    dashboard_path.write_text(
        document,
        encoding="utf-8"
    )

    return dashboard_path


def create_visualization_manifest(
    directory,
    artifacts,
    dashboard_record,
    data
):

    manifest = {
        "schema_version": "1.0",

        "generated_at": utc_timestamp(),

        "source_report_generated_at":
            data["source_report_generated_at"],

        "baseline_snapshot_id":
            data.get("baseline_snapshot_id"),

        "exploration_run_id":
            data.get("exploration_run_id"),

        "artifact_count":
            len(artifacts) + 1,

        "artifacts": {
            **artifacts,

            "dashboard": dashboard_record
        },

        "integrity_status": "PASSED",

        "physical_hardware_validated": False,

        "deployment_ready": False,

        "automatic_deployment_allowed": False
    }

    path = (
        directory
        / "visualization_manifest.json"
    )

    write_json_atomic(
        manifest,
        path
    )

    return path, manifest


def create_visualization_package(
    directory,
    manifest_path,
    manifest
):

    directory = Path(directory).resolve()

    package_path = (
        directory / "visualization_package.zip"
    )

    with zipfile.ZipFile(
        package_path,

        mode="w",

        compression=zipfile.ZIP_DEFLATED,

        compresslevel=6

    ) as archive:

        for name, record in manifest[
            "artifacts"
        ].items():

            validate_artifact_record(
                record,
                directory
            )

            path = Path(
                record["path"]
            ).resolve()

            relative_path = path.relative_to(
                directory
            ).as_posix()

            archive.write(
                path,
                arcname=relative_path
            )

        archive.write(
            manifest_path,

            arcname="visualization_manifest.json"
        )

    validate_visualization_package(
        package_path,
        manifest
    )

    return package_path


def validate_visualization_package(
    package_path,
    manifest
):

    import hashlib

    expected = {}

    for record in manifest[
        "artifacts"
    ].values():

        relative_path = record[
            "relative_path"
        ]

        require_condition(
            relative_path not in expected,

            "Duplicate package artifact."
        )

        expected[relative_path] = record

    with zipfile.ZipFile(
        package_path,
        "r"
    ) as archive:

        names = archive.namelist()

        require_condition(
            len(names) == len(set(names)),

            "Duplicate ZIP entries detected."
        )

        require_condition(
            archive.testzip() is None,

            "Visualization ZIP CRC validation failed."
        )

        require_condition(
            set(names) == (
                set(expected)
                | {"visualization_manifest.json"}
            ),

            "Unexpected visualization ZIP contents."
        )

        packaged_manifest = json.loads(
            archive.read(
                "visualization_manifest.json"
            )
        )

        require_condition(
            packaged_manifest == manifest,

            "Packaged visualization manifest mismatch."
        )

        for name, record in expected.items():

            digest = hashlib.sha256()

            size = 0

            with archive.open(name) as file:

                while True:

                    chunk = file.read(
                        1024 * 1024
                    )

                    if not chunk:
                        break

                    digest.update(chunk)

                    size += len(chunk)

            require_condition(
                size == record["size_bytes"],

                f"ZIP artifact size mismatch: {name}"
            )

            require_condition(
                digest.hexdigest()
                == record["sha256"],

                f"ZIP artifact hash mismatch: {name}"
            )

    return True


def generate_visualizations():

    LATEST_VISUALIZATION_REPORT.unlink(
        missing_ok=True
    )

    directory = None

    try:

        data = extract_visualization_data()

        source = load_latest_final_report()

        validate_source_identity(
            data,
            source
        )

        directory = (
            create_visualization_directory()
        )

        architecture = (
            generate_architecture_visualizations(
                data,

                directory / "architecture"
            )
        )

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

        results = collect_visualization_results(
            architecture,
            performance,
            waveforms
        )

        artifacts = (
            validate_generated_visualizations(
                results,
                directory
            )
        )

        require_condition(
            len(artifacts) > 0,

            "No visualizations were generated."
        )

        dashboard_path = generate_dashboard(
            data,
            results,
            artifacts,
            directory
        )

        dashboard_record = {
            **create_artifact_record(
                dashboard_path
            ),

            "relative_path":
                dashboard_path.relative_to(
                    directory
                ).as_posix(),

            "format": "HTML",

            "integrity_status": "PASSED"
        }

        manifest_path, manifest = (
            create_visualization_manifest(
                directory,

                artifacts,

                dashboard_record,

                data
            )
        )

        package_path = (
            create_visualization_package(
                directory,

                manifest_path,

                manifest
            )
        )

        # Ensure that the source report has not
        # changed during visualization generation.

        current_source = (
            load_latest_final_report()
        )

        require_condition(
            current_source == source,

            "Source report changed during visualization."
        )

        report = {
            "project": data["project"],

            "stage": "3.5",

            "report_type":
                "VISUALIZATION_REPORT",

            "schema_version": "1.0",

            "generated_at": utc_timestamp(),

            "source_report_generated_at":
                data["source_report_generated_at"],

            "baseline_snapshot_id":
                data.get("baseline_snapshot_id"),

            "exploration_run_id":
                data.get("exploration_run_id"),

            "report_scope":
                data.get("report_scope"),

            "design": data["design"],

            "target": data.get("target"),

            "architecture_summary":
                architecture,

            "performance_summary":
                performance,

            "waveform_summary":
                waveforms,

            "generated_architecture_count":
                architecture[
                    "generated_diagram_count"
                ],

            "generated_performance_count":
                performance[
                    "generated_chart_count"
                ],

            "generated_waveform_count":
                waveforms[
                    "generated_waveform_count"
                ],

            "total_visualization_count":
                len(artifacts),

            "visualization_artifacts":
                artifacts,

            "dashboard":
                dashboard_record,

            "manifest":
                create_artifact_record(
                    manifest_path
                ),

            "visualization_package":
                create_artifact_record(
                    package_path
                ),

            "source_consistency_status":
                "PASSED",

            "visualization_integrity_status":
                "PASSED",

            "visualization_generation_status":
                "COMPLETED",

            "full_timing_signoff": False,

            "physical_hardware_validated": False,

            "deployment_ready": False,

            "automatic_deployment_allowed": False
        }

        report_path = (
            directory / "visualization_report.json"
        )

        write_json_atomic(
            report,
            report_path
        )

        pointer = {
            "schema_version": "1.0",

            "generated_at":
                report["generated_at"],

            "source_report_generated_at":
                report["source_report_generated_at"],

            "baseline_snapshot_id":
                report["baseline_snapshot_id"],

            "exploration_run_id":
                report["exploration_run_id"],

            "report_reference":
                create_artifact_record(
                    report_path
                ),

            "visualization_generation_status":
                "COMPLETED",

            "deployment_ready": False
        }

        write_json_atomic(
            pointer,

            LATEST_VISUALIZATION_REPORT
        )

        return load_latest_visualization_report()

    except BaseException:

        LATEST_VISUALIZATION_REPORT.unlink(
            missing_ok=True
        )

        if directory is not None:

            shutil.rmtree(
                directory,

                ignore_errors=True
            )

        raise


def load_latest_visualization_report():

    if not LATEST_VISUALIZATION_REPORT.is_file():

        raise FileNotFoundError(
            "No latest visualization report available."
        )

    pointer = read_json(
        LATEST_VISUALIZATION_REPORT
    )

    require_condition(
        pointer.get("schema_version") == "1.0",

        "Unsupported visualization pointer schema."
    )

    require_condition(
        pointer.get(
            "visualization_generation_status"
        ) == "COMPLETED",

        "Visualization generation is incomplete."
    )

    require_condition(
        pointer.get("deployment_ready") is False,

        "Invalid visualization pointer safety status."
    )

    reference = pointer["report_reference"]

    validate_artifact_record(
        reference,

        VISUALIZATION_DIR
    )

    report_path = Path(
        reference["path"]
    ).resolve()

    directory = report_path.parent

    report = read_json(report_path)

    require_condition(
        report.get("schema_version") == "1.0",

        "Unsupported visualization report schema."
    )

    require_condition(
        report.get("report_type")
        == "VISUALIZATION_REPORT",

        "Invalid visualization report type."
    )

    for field in (
        "generated_at",
        "source_report_generated_at",
        "baseline_snapshot_id",
        "exploration_run_id"
    ):

        require_condition(
            pointer.get(field)
            == report.get(field),

            f"Visualization pointer mismatch: {field}"
        )

    source = load_latest_final_report()

    validate_source_identity(
        report,
        source
    )

    for field, expected in (
        (
            "source_consistency_status",
            "PASSED"
        ),

        (
            "visualization_integrity_status",
            "PASSED"
        ),

        (
            "visualization_generation_status",
            "COMPLETED"
        )
    ):

        require_condition(
            report.get(field) == expected,

            f"Invalid visualization status: {field}"
        )

    artifacts = report[
        "visualization_artifacts"
    ]

    require_condition(
        len(artifacts)
        == report["total_visualization_count"],

        "Visualization artifact count mismatch."
    )

    require_condition(
        report["total_visualization_count"]
        == (
            report["generated_architecture_count"]

            + report["generated_performance_count"]

            + report["generated_waveform_count"]
        ),

        "Visualization category count mismatch."
    )

    for name, record in artifacts.items():

        validate_artifact_record(
            record,
            directory
        )

        require_condition(
            record.get("integrity_status")
            == "PASSED",

            f"Invalid artifact integrity status: {name}"
        )

    for field in (
        "dashboard",
        "manifest",
        "visualization_package"
    ):

        validate_artifact_record(
            report[field],
            directory
        )

    manifest = read_json(
        report["manifest"]["path"]
    )

    require_condition(
        manifest.get("integrity_status")
        == "PASSED",

        "Visualization manifest validation failed."
    )

    require_condition(
        manifest["artifact_count"]
        == len(artifacts) + 1,

        "Visualization manifest count mismatch."
    )

    require_condition(
        manifest["artifacts"]
        == {
            **artifacts,

            "dashboard": report["dashboard"]
        },

        "Visualization manifest artifact mismatch."
    )

    for field in (
        "source_report_generated_at",
        "baseline_snapshot_id",
        "exploration_run_id"
    ):

        require_condition(
            manifest.get(field)
            == report.get(field),

            f"Visualization manifest mismatch: {field}"
        )

    for field in (
        "deployment_ready",
        "automatic_deployment_allowed",
        "physical_hardware_validated"
    ):

        require_condition(
            manifest.get(field) is False,

            f"Invalid manifest safety status: {field}"
        )

    for record in manifest[
        "artifacts"
    ].values():

        path = Path(
            record["path"]
        ).resolve()

        require_condition(
            path.relative_to(
                directory
            ).as_posix()
            == record["relative_path"],

            "Visualization relative path mismatch."
        )

    validate_visualization_package(
        report["visualization_package"]["path"],

        manifest
    )

    return report


def print_visualization_report(report):

    print("\n" + "=" * 70)

    print("STAGE 3.5 - VISUALIZATION REPORT")

    print("=" * 70)

    print(
        "Design:",
        report["design"]["top_module"]
    )

    print(
        "Target:",
        report["target"]
    )

    print(
        "Report scope:",
        report["report_scope"]
    )

    print(
        "\nArchitecture diagrams:",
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
        "Total visualizations:",
        report["total_visualization_count"]
    )

    print(
        "\nDashboard:",
        report["dashboard"]["path"]
    )

    print(
        "\nZIP package:",
        report["visualization_package"]["path"]
    )

    print(
        "\nSource consistency:",
        report["source_consistency_status"]
    )

    print(
        "Artifact integrity:",
        report["visualization_integrity_status"]
    )

    print(
        "Generation status:",
        report["visualization_generation_status"]
    )

    print(
        "Physical hardware validated:",
        report["physical_hardware_validated"]
    )

    print(
        "Deployment ready:",
        report["deployment_ready"]
    )

    print("=" * 70)


def process_visualizations():

    report = generate_visualizations()

    print_visualization_report(report)

    return report


if __name__ == "__main__":

    try:

        process_visualizations()

    except KeyboardInterrupt:

        print("\nVisualization generation interrupted.")

        raise SystemExit(130)

    except Exception as error:

        print("\nVisualization generation failed.")

        print(
            f"{type(error).__name__}: {error}"
        )

        raise SystemExit(1)
