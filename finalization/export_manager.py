
import csv
import json
import html
import hashlib
import zipfile
import shutil

from pathlib import Path
from datetime import datetime, timezone

from finalization.final_report import (
    load_latest_final_report
)

from finalization.artifact_manager import (
    create_artifact_record,
    validate_artifact_record,
    create_artifact_manifest,
    validate_artifact_manifest,
    write_json_atomic
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

STAGE3_DIR = OUTPUT_DIR / "stage3"

EXPORT_DIR = STAGE3_DIR / "exports"

LATEST_EXPORT_REPORT = (
    STAGE3_DIR / "latest_export.json"
)


EXPORT_SECTIONS = {
    "design": "Design Overview",
    "design_identity": "Design Identity",
    "target": "FPGA Target",
    "requirements": "Design Requirements",
    "structural_analysis": "Structural Analysis",
    "functional_simulation": "Functional Simulation",
    "generic_synthesis": "Generic Synthesis",
    "baseline_implementation": "Baseline Implementation",
    "design_space_exploration": "Design Space Exploration",
    "optimization_results": "Optimization Results",
    "final_verification": "Final Verification",
    "final_implementation_metrics": "Final Implementation Metrics",
    "selected_candidate_id": "Selected Configuration",
    "accepted_configuration": "Accepted Configuration",
    "deployment_assessment": "Deployment Assessment",
    "bitstream_information": "Bitstream Information",
    "source_availability": "Source Report Availability",
    "warnings": "Warnings and Limitations"
}


def require_condition(condition, message):

    if not condition:
        raise ValueError(message)


def read_json(path):

    with Path(path).open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def validate_export_source(report):

    require_condition(
        report["report_consistency_status"] == "PASSED",
        "Cannot export an inconsistent final report."
    )

    require_condition(
        report["report_generation_status"] == "COMPLETED",
        "Final report generation is incomplete."
    )

    for field in (
        "deployment_ready",
        "physical_hardware_validated",
        "automatic_deployment_allowed"
    ):

        require_condition(
            report[field] is False,
            f"Invalid deployment assertion: {field}"
        )

    return True


def create_export_directory():

    EXPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    directory = EXPORT_DIR / f"EXPORT_{timestamp}"

    directory.mkdir(
        parents=False,
        exist_ok=False
    )

    return directory


def export_json(report, directory):

    path = Path(directory) / "final_report.json"

    write_json_atomic(
        report,
        path
    )

    return path


def format_scalar(value):

    if value is None:
        return "Not available"

    if isinstance(value, bool):
        return "True" if value else "False"

    return str(value)


def render_html_value(value):

    if isinstance(value, dict):

        if not value:
            return "<p>Not available</p>"

        rows = []

        for key, item in value.items():

            label = html.escape(
                str(key).replace("_", " ").title()
            )

            rendered = render_html_value(item)

            rows.append(
                f"<tr><th>{label}</th>"
                f"<td>{rendered}</td></tr>"
            )

        return (
            "<table>"
            + "".join(rows)
            + "</table>"
        )

    if isinstance(value, list):

        if not value:
            return "<p>No entries</p>"

        items = []

        for item in value:

            items.append(
                "<li>"
                + render_html_value(item)
                + "</li>"
            )

        return "<ol>" + "".join(items) + "</ol>"

    return html.escape(
        format_scalar(value)
    )


def export_html(report, directory):

    path = Path(directory) / "final_report.html"

    design = report["design"]

    target = report.get("target") or {}

    overview = {
        "Top module": design["top_module"],
        "FPGA family": target.get("family"),
        "FPGA device": target.get("device"),
        "Report scope": report["report_scope"],
        "Generated at": report["generated_at"],
        "Report consistency": report[
            "report_consistency_status"
        ],
        "Physical hardware validated": False,
        "Deployment ready": False
    }

    sections = []

    for key, title in EXPORT_SECTIONS.items():

        content = render_html_value(
            report.get(key)
        )

        sections.append(
            "<details>"
            f"<summary>{html.escape(title)}</summary>"
            f"<div class='section'>{content}</div>"
            "</details>"
        )

    document = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport"
      content="width=device-width, initial-scale=1.0">

<title>FPGA Design Analysis and Optimization Report</title>

<style>

body {
    font-family: Arial, sans-serif;
    background: #f1f5f9;
    color: #1e293b;
    margin: 0;
    line-height: 1.6;
}

.container {
    max-width: 1150px;
    margin: auto;
    padding: 30px;
}

header {
    background: #172554;
    color: white;
    padding: 28px;
    border-radius: 8px;
    margin-bottom: 24px;
}

h1 {
    margin: 0 0 12px;
    font-size: 28px;
}

h2 {
    font-size: 21px;
}

.overview {
    background: white;
    padding: 20px;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    margin-bottom: 24px;
}

.notice {
    background: #fff7ed;
    border-left: 4px solid #c2410c;
    padding: 16px;
    margin: 20px 0;
}

details {
    background: white;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    margin-bottom: 12px;
}

summary {
    cursor: pointer;
    font-weight: bold;
    padding: 15px;
    background: #e2e8f0;
}

.section {
    padding: 16px;
    overflow-x: auto;
}

table {
    border-collapse: collapse;
    width: 100%;
    margin: 8px 0;
    font-size: 14px;
}

th, td {
    border: 1px solid #cbd5e1;
    padding: 9px;
    text-align: left;
    vertical-align: top;
    overflow-wrap: anywhere;
}

th {
    background: #f8fafc;
    min-width: 120px;
}

button {
    padding: 10px 16px;
    border: 0;
    border-radius: 5px;
    background: #1d4ed8;
    color: white;
    cursor: pointer;
    margin: 4px;
}

footer {
    color: #475569;
    font-size: 13px;
    margin-top: 30px;
}

@media print {

    body {
        background: white;
    }

    .container {
        max-width: none;
        padding: 0;
    }

    button {
        display: none;
    }

    header {
        background: white;
        color: black;
    }

    summary {
        background: white;
    }

    table {
        font-size: 11px;
    }

    tr {
        break-inside: avoid;
    }
}

</style>
</head>

<body>
<div class="container">

<header>
<h1>FPGA Design Analysis and Optimization Platform</h1>
<p>Consolidated Final Engineering Report</p>
</header>

<div class="overview">
<h2>Project Overview</h2>
OVERVIEW_CONTENT
</div>

<div class="notice">
This report describes software-based FPGA analysis and
implementation results. Physical hardware validation has
not been performed. Any generated bitstream is provided
for experimental use only.
</div>

<button onclick="expandAll()">Expand all sections</button>

<button onclick="collapseAll()">Collapse all sections</button>

<button onclick="printReport()">Print / Save as PDF</button>

SECTION_CONTENT

<footer>
Generated by the FPGA Design Analysis and Optimization Platform.
</footer>

</div>

<script>

function expandAll() {
    document.querySelectorAll("details").forEach(
        item => item.open = true
    );
}

function collapseAll() {
    document.querySelectorAll("details").forEach(
        item => item.open = false
    );
}

function printReport() {
    expandAll();
    window.print();
}

window.addEventListener("beforeprint", expandAll);

</script>

</body>
</html>
"""

    document = document.replace(
        "OVERVIEW_CONTENT",
        render_html_value(overview),
        1
    )

    document = document.replace(
        "SECTION_CONTENT",
        "".join(sections),
        1
    )

    path.write_text(
        document,
        encoding="utf-8"
    )

    return path


def flatten_values(value, prefix=""):

    rows = []

    if isinstance(value, dict):

        if not value:
            rows.append((prefix, None))

        for key, item in value.items():

            field = (
                f"{prefix}.{key}"
                if prefix
                else str(key)
            )

            rows.extend(
                flatten_values(item, field)
            )

    elif isinstance(value, list):

        if not value:
            rows.append((prefix, None))

        for index, item in enumerate(value):

            field = f"{prefix}[{index}]"

            rows.extend(
                flatten_values(item, field)
            )

    else:

        rows.append(
            (prefix, value)
        )

    return rows


def safe_csv_value(value):

    if value is None:
        return ""

    if isinstance(value, str):

        if value.lstrip().startswith(
            ("=", "+", "-", "@")
        ):

            return "'" + value

    return value


def export_csv(report, directory):

    path = Path(directory) / "engineering_metrics.csv"

    selected_sections = (
        "target",
        "requirements",
        "structural_analysis",
        "generic_synthesis",
        "baseline_implementation",
        "design_space_exploration",
        "optimization_results",
        "final_verification",
        "final_implementation_metrics"
    )

    with path.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.writer(file)

        writer.writerow(
            ["Section", "Metric", "Value"]
        )

        for section in selected_sections:

            values = flatten_values(
                report.get(section)
            )

            for field, value in values:

                writer.writerow(
                    [
                        section,
                        safe_csv_value(field),
                        safe_csv_value(value)
                    ]
                )

    return path


def collect_exportable_artifacts(report):

    artifacts = {}

    sources = report["source_reports"]

    handover = sources["handover"].get(
        "report"
    ) or {}

    collections = {
        "baseline": handover.get(
            "baseline_artifact_validation"
        ) or {},

        "final": handover.get(
            "final_artifact_validation"
        ) or {}
    }

    for group, validation in collections.items():

        if (
            validation.get("artifact_validation_status")
            != "PASSED"
        ):
            continue

        for name, reference in (
            validation.get("artifacts", {}).items()
        ):

            if not isinstance(reference, dict):
                continue

            if reference.get(
                "integrity_status"
            ) != "PASSED":
                continue

            if reference.get(
                "integrity_scope"
            ) == "HANDOVER_TIME_ONLY":
                continue

            actual = validate_artifact_record(
                reference,
                OUTPUT_DIR
            )

            safe_name = "".join(
                character
                if character.isalnum()
                or character in ("_", "-")
                else "_"
                for character in name
            )

            archive_name = (
                f"artifacts/{group}/"
                f"{safe_name}/"
                f"{actual['filename']}"
            )

            require_condition(
                archive_name not in artifacts,
                "Duplicate export artifact name."
            )

            artifacts[archive_name] = actual

    bitstream = report.get(
        "bitstream_information"
    )

    if bitstream is not None:

        require_condition(
            bitstream["bitstream_generation_status"]
            == "COMPLETED",
            "Bitstream generation is incomplete."
        )

        require_condition(
            bitstream["bitstream_integrity_status"]
            == "PASSED",
            "Bitstream integrity validation failed."
        )

        require_condition(
            bitstream["bitstream_generation_scope"]
            == "EXPERIMENTAL_ONLY",
            "Invalid bitstream export scope."
        )

        for field in (
            "deployment_ready",
            "automatic_deployment_allowed",
            "physical_hardware_validated"
        ):

            require_condition(
                bitstream[field] is False,
                f"Invalid bitstream restriction: {field}"
            )

        for field in (
            "bitstream",
            "preserved_configuration",
            "generation_log"
        ):

            actual = validate_artifact_record(
                bitstream[field],
                STAGE3_DIR / "artifacts"
            )

            archive_name = (
                f"artifacts/bitstream/"
                f"{actual['filename']}"
            )

            require_condition(
                archive_name not in artifacts,
                "Duplicate bitstream export name."
            )

            artifacts[archive_name] = actual

    return artifacts


def hash_zip_member(archive, name):

    digest = hashlib.sha256()

    size = 0

    with archive.open(name, "r") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):

            digest.update(chunk)

            size += len(chunk)

    return {
        "sha256": digest.hexdigest(),
        "size_bytes": size
    }


def validate_zip_package(zip_path):

    with zipfile.ZipFile(
        zip_path,
        "r"
    ) as archive:

        require_condition(
            archive.testzip() is None,
            "ZIP archive CRC validation failed."
        )

        names = archive.namelist()

        require_condition(
            len(names) == len(set(names)),
            "Duplicate ZIP archive entries."
        )

        manifest = json.loads(
            archive.read("package_manifest.json")
        )

        require_condition(
            manifest["schema_version"] == "1.0",
            "Invalid ZIP manifest schema."
        )

        entries = manifest["entries"]

        require_condition(
            manifest["entry_count"] == len(entries),
            "ZIP manifest count mismatch."
        )

        require_condition(
            set(names)
            == set(entries) | {"package_manifest.json"},
            "ZIP archive contents mismatch."
        )

        required_reports = {
            "reports/final_report.json",
            "reports/final_report.html",
            "reports/engineering_metrics.csv",
            "README.txt"
        }

        require_condition(
            required_reports.issubset(entries),
            "ZIP package reports are incomplete."
        )

        for name, reference in entries.items():

            actual = hash_zip_member(
                archive,
                name
            )

            require_condition(
                actual == reference,
                f"ZIP artifact integrity mismatch: {name}"
            )

        require_condition(
            manifest["deployment_ready"] is False
            and manifest["physical_hardware_validated"]
            is False,
            "Invalid ZIP deployment restrictions."
        )

        return manifest


def export_zip(report, directory, report_files):

    directory = Path(directory)

    zip_path = directory / "fpga_export_package.zip"

    artifacts = collect_exportable_artifacts(
        report
    )

    entries = {}

    readme = (
        "FPGA DESIGN ANALYSIS AND OPTIMIZATION PLATFORM\n"
        "=============================================\n\n"
        "This package contains consolidated reports and "
        "available validated implementation artifacts.\n\n"
        "Generated bitstreams are experimental only.\n"
        "Physical hardware validation has not been performed.\n"
        "Automatic deployment is not authorized.\n"
        "Deployment ready: False\n\n"
        "The HTML report can be opened in a browser.\n"
        "The CSV report can be opened in spreadsheet software.\n"
        "The JSON report contains structured engineering data.\n"
        "The package manifest contains SHA-256 checksums.\n"
    )

    with zipfile.ZipFile(
        zip_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6
    ) as archive:

        for path in report_files.values():

            path = Path(path)

            record = create_artifact_record(path)

            name = f"reports/{path.name}"

            archive.write(
                path,
                arcname=name
            )

            entries[name] = {
                "sha256": record["sha256"],
                "size_bytes": record["size_bytes"]
            }

        for name, reference in artifacts.items():

            archive.write(
                reference["path"],
                arcname=name
            )

            entries[name] = {
                "sha256": reference["sha256"],
                "size_bytes": reference["size_bytes"]
            }

        readme_bytes = readme.encode("utf-8")

        archive.writestr(
            "README.txt",
            readme_bytes
        )

        entries["README.txt"] = {
            "sha256": hashlib.sha256(
                readme_bytes
            ).hexdigest(),

            "size_bytes": len(readme_bytes)
        }

        manifest = {
            "schema_version": "1.0",

            "source_final_report_generated_at": (
                report["generated_at"]
            ),

            "baseline_snapshot_id": report[
                "baseline_snapshot_id"
            ],

            "exploration_run_id": report[
                "exploration_run_id"
            ],

            "entry_count": len(entries),

            "entries": entries,

            "physical_hardware_validated": False,

            "deployment_ready": False
        }

        archive.writestr(
            "package_manifest.json",
            json.dumps(
                manifest,
                indent=4,
                allow_nan=False
            )
        )

    validate_zip_package(zip_path)

    return zip_path, len(artifacts)


def generate_exports():

    LATEST_EXPORT_REPORT.unlink(
        missing_ok=True
    )

    report = load_latest_final_report()

    validate_export_source(report)

    directory = create_export_directory()

    try:

        files = {
            "json": export_json(
                report,
                directory
            ),

            "html": export_html(
                report,
                directory
            ),

            "csv": export_csv(
                report,
                directory
            )
        }

        zip_path, artifact_count = export_zip(
            report,
            directory,
            files
        )

        files["zip"] = zip_path

        current_report = load_latest_final_report()

        require_condition(
            current_report == report,
            "Final report changed during export."
        )

        export_report = {
            "stage": "3.4",

            "report_type": "FINAL_REPORT_EXPORT",

            "schema_version": "1.0",

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "source_final_report_generated_at": (
                report["generated_at"]
            ),

            "baseline_snapshot_id": report[
                "baseline_snapshot_id"
            ],

            "exploration_run_id": report[
                "exploration_run_id"
            ],

            "target": report["target"],

            "report_scope": report["report_scope"],

            "export_formats": [
                "JSON",
                "HTML",
                "CSV",
                "ZIP"
            ],

            "exported_artifact_count": artifact_count,

            "exported_files": {
                name: create_artifact_record(path)
                for name, path in files.items()
            },

            "export_status": "COMPLETED",

            "export_integrity_status": "PASSED",

            "physical_hardware_validated": False,

            "deployment_ready": False,

            "automatic_deployment_allowed": False
        }

        export_report_path = (
            directory / "export_report.json"
        )

        write_json_atomic(
            export_report,
            export_report_path
        )

        manifest_files = dict(files)

        manifest_files["export_report"] = (
            export_report_path
        )

        manifest_path, _ = create_artifact_manifest(
            directory,
            manifest_files,
            {
                "stage": "3.4",

                "source_final_report_generated_at": (
                    report["generated_at"]
                ),

                "baseline_snapshot_id": report[
                    "baseline_snapshot_id"
                ],

                "exploration_run_id": report[
                    "exploration_run_id"
                ],

                "scope": report["report_scope"]
            }
        )

        validate_artifact_manifest(
            manifest_path
        )

        pointer = {
            "schema_version": "1.0",

            "report_reference": create_artifact_record(
                export_report_path
            ),

            "manifest_reference": create_artifact_record(
                manifest_path
            ),

            "source_final_report_generated_at": (
                report["generated_at"]
            ),

            "export_status": "COMPLETED",

            "deployment_ready": False
        }

        write_json_atomic(
            pointer,
            LATEST_EXPORT_REPORT
        )

        return load_latest_export_report()

    except (Exception, KeyboardInterrupt):

        LATEST_EXPORT_REPORT.unlink(
            missing_ok=True
        )

        shutil.rmtree(
            directory,
            ignore_errors=True
        )

        raise


def load_latest_export_report():

    pointer = read_json(
        LATEST_EXPORT_REPORT
    )

    final_report = load_latest_final_report()

    validate_export_source(final_report)

    require_condition(
        pointer["schema_version"] == "1.0"
        and pointer["export_status"] == "COMPLETED"
        and pointer["deployment_ready"] is False,
        "Invalid export pointer."
    )

    require_condition(
        pointer["source_final_report_generated_at"]
        == final_report["generated_at"],
        "Export package is outdated."
    )

    report_reference = validate_artifact_record(
        pointer["report_reference"],
        EXPORT_DIR
    )

    manifest_reference = validate_artifact_record(
        pointer["manifest_reference"],
        EXPORT_DIR
    )

    report_path = Path(
        report_reference["path"]
    )

    manifest_path = Path(
        manifest_reference["path"]
    )

    directory = report_path.parent

    require_condition(
        directory.parent == EXPORT_DIR.resolve()
        and manifest_path.parent == directory
        and report_path.name == "export_report.json"
        and manifest_path.name == "artifact_manifest.json",
        "Export report and manifest mismatch."
    )

    report = read_json(report_path)

    manifest = validate_artifact_manifest(
        manifest_path
    )

    require_condition(
        report["stage"] == "3.4"
        and report["schema_version"] == "1.0"
        and report["report_type"] == "FINAL_REPORT_EXPORT",
        "Invalid export report schema."
    )

    require_condition(
        report["export_status"] == "COMPLETED"
        and report["export_integrity_status"] == "PASSED",
        "Export generation is incomplete."
    )

    require_condition(
        report["source_final_report_generated_at"]
        == final_report["generated_at"],
        "Export report is outdated."
    )

    for field in (
        "baseline_snapshot_id",
        "exploration_run_id",
        "target",
        "report_scope"
    ):

        require_condition(
            report[field] == final_report[field],
            f"Export identity mismatch: {field}"
        )

    for field in (
        "deployment_ready",
        "automatic_deployment_allowed",
        "physical_hardware_validated"
    ):

        require_condition(
            report[field] is False,
            f"Invalid export restriction: {field}"
        )

    expected_files = {
        "json": "final_report.json",
        "html": "final_report.html",
        "csv": "engineering_metrics.csv",
        "zip": "fpga_export_package.zip"
    }

    require_condition(
        set(report["exported_files"])
        == set(expected_files),
        "Export files are incomplete."
    )

    require_condition(
        set(manifest["artifacts"])
        == set(expected_files) | {"export_report"},
        "Export manifest contents mismatch."
    )

    require_condition(
        manifest["artifacts"]["export_report"]
        == report_reference,
        "Export report reference mismatch."
    )

    for name, filename in expected_files.items():

        reference = report["exported_files"][name]

        actual = validate_artifact_record(
            reference,
            directory
        )

        require_condition(
            actual == manifest["artifacts"][name],
            f"Export manifest mismatch: {name}"
        )

        require_condition(
            Path(actual["path"])
            == directory / filename,
            f"Incorrect export filename: {name}"
        )

        require_condition(
            actual["size_bytes"] > 0,
            f"Empty export file: {name}"
        )

    exported_json = read_json(
        report["exported_files"]["json"]["path"]
    )

    require_condition(
        exported_json == final_report,
        "Exported JSON differs from final report."
    )

    zip_manifest = validate_zip_package(
        report["exported_files"]["zip"]["path"]
    )

    require_condition(
        zip_manifest["source_final_report_generated_at"]
        == final_report["generated_at"],
        "ZIP package is outdated."
    )

    for field in (
        "baseline_snapshot_id",
        "exploration_run_id"
    ):

        require_condition(
            zip_manifest[field] == final_report[field],
            f"ZIP identity mismatch: {field}"
        )

    for name in ("json", "html", "csv"):

        reference = report["exported_files"][name]

        archive_name = (
            "reports/" + reference["filename"]
        )

        require_condition(
            zip_manifest["entries"][archive_name] == {
                "sha256": reference["sha256"],
                "size_bytes": reference["size_bytes"]
            },
            f"ZIP report mismatch: {name}"
        )

    expected_artifacts = collect_exportable_artifacts(
        final_report
    )

    actual_artifacts = {
        name: reference
        for name, reference in (
            zip_manifest["entries"].items()
        )
        if name.startswith("artifacts/")
    }

    require_condition(
        set(actual_artifacts)
        == set(expected_artifacts),
        "ZIP implementation artifact list mismatch."
    )

    for name, reference in expected_artifacts.items():

        require_condition(
            actual_artifacts[name] == {
                "sha256": reference["sha256"],
                "size_bytes": reference["size_bytes"]
            },
            f"ZIP source artifact mismatch: {name}"
        )

    require_condition(
        report["exported_artifact_count"]
        == len(actual_artifacts),
        "Exported artifact count mismatch."
    )

    return report


def print_export_summary(report):

    print("\n" + "=" * 65)

    print("STAGE 3.4 - FINAL REPORT EXPORT")

    print("=" * 65)

    print("FPGA target:", report["target"])

    print("Report scope:", report["report_scope"])

    print("\nExported files:")

    for name, reference in (
        report["exported_files"].items()
    ):

        print(
            f"\n{name.upper()}: "
            f"{reference['filename']}"
        )

        print(
            f"  Size: {reference['size_bytes']} bytes"
        )

        print(
            f"  Path: {reference['path']}"
        )

    print(
        "\nImplementation artifacts:",
        report["exported_artifact_count"]
    )

    print(
        "Export status:",
        report["export_status"]
    )

    print(
        "Integrity status:",
        report["export_integrity_status"]
    )

    print(
        "Physical hardware validated:",
        report["physical_hardware_validated"]
    )

    print(
        "Deployment ready:",
        report["deployment_ready"]
    )

    print("=" * 65)


if __name__ == "__main__":

    try:

        report = generate_exports()

        print_export_summary(report)

    except KeyboardInterrupt:

        print("\nExport interrupted.")

        raise SystemExit(130)

    except Exception as error:

        print("\nExport generation failed.")

        print("Error type:", type(error).__name__)

        print("Reason:", error)

        raise SystemExit(1)
