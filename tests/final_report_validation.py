
import csv
import json
import sys
import shutil
import zipfile
import tempfile
import subprocess
import unittest

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))

from finalization import final_report as fr
from finalization import export_manager as em

from finalization.artifact_manager import (
    create_artifact_record,
    validate_artifact_record,
    validate_artifact_manifest,
    write_json_atomic
)


WORKSPACE_ROOT = (
    PROJECT_ROOT
    / "outputs"
    / "deployment_integration_validation"
    / "validation_jlh_v_ai"
)

REPORT_PATH = (
    PROJECT_ROOT
    / "outputs"
    / "final_report_validation_report.json"
)

FAMILIES = ("ECP5", "iCE40")


def run_workspace_code(family, code):

    workspace = WORKSPACE_ROOT / family

    if not workspace.is_dir():

        raise FileNotFoundError(
            f"Workspace missing: {workspace}"
        )

    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(workspace),
        capture_output=True,
        text=True,
        errors="replace",
        timeout=900
    )

    if result.returncode != 0:

        raise RuntimeError(
            f"{family} execution failed:\n"
            f"{result.stdout}\n{result.stderr}"
        )

    return result.stdout.strip()


def load_family_report(family):

    output = run_workspace_code(
        family,
        "import json; "
        "from finalization.final_report "
        "import load_latest_final_report; "
        "print(json.dumps(load_latest_final_report()))"
    )

    return json.loads(
        output.splitlines()[-1]
    )


def load_family_export(family):

    output = run_workspace_code(
        family,
        "import json; "
        "from finalization.export_manager "
        "import load_latest_export_report; "
        "print(json.dumps(load_latest_export_report()))"
    )

    return json.loads(
        output.splitlines()[-1]
    )


def generate_family_report(family):

    run_workspace_code(
        family,
        "from finalization.final_report "
        "import process_final_report; "
        "process_final_report()"
    )

    return load_family_report(family)


def generate_family_export(family):

    run_workspace_code(
        family,
        "from finalization.export_manager "
        "import generate_exports; "
        "generate_exports()"
    )

    return load_family_export(family)


def missing_report():

    raise FileNotFoundError(
        "Simulated unavailable optional report."
    )


class FinalReportValidation(unittest.TestCase):

    def test_01_rtl_analysis_only(self):

        with tempfile.TemporaryDirectory() as temp:

            directory = Path(temp)

            stage1_path = (
                directory / "analysis_report.json"
            )

            stage1 = {
                "project": "FPGA Test Design",

                "generated_at": "TEST_TIMESTAMP",

                "design": {
                    "top_module": "counter",
                    "rtl_files": [
                        str(directory / "counter.v")
                    ]
                },

                "structural_analysis": {
                    "logic_depth": 2,
                    "fanout": 4
                },

                "functional_simulation": {
                    "verification_status": "SKIPPED"
                },

                "generic_synthesis": {
                    "status": "SUCCESS"
                },

                "pipeline_status": "COMPLETED"
            }

            write_json_atomic(
                stage1,
                stage1_path
            )

            with (
                patch.object(
                    fr,
                    "STAGE1_REPORT",
                    stage1_path
                ),
                patch.object(
                    fr,
                    "load_latest_stage2_report",
                    side_effect=missing_report
                ),
                patch.object(
                    fr,
                    "FINAL_REPORT_DIR",
                    directory / "final_reports"
                ),
                patch.object(
                    fr,
                    "LATEST_FINAL_REPORT",
                    directory / "latest_final_report.json"
                )
            ):

                report = fr.generate_final_report()

                self.assertEqual(
                    report["report_scope"],
                    "RTL_ANALYSIS_ONLY"
                )

                self.assertEqual(
                    report["source_availability"]["stage1"],
                    "AVAILABLE"
                )

                self.assertEqual(
                    report["source_availability"]["stage2"],
                    "NOT_AVAILABLE"
                )

                self.assertIsNone(
                    report["bitstream_information"]
                )

                self.assertEqual(
                    report["report_consistency_status"],
                    "PASSED"
                )

                path = fr.save_final_report(report)

                self.assertTrue(path.is_file())

                self.assertEqual(
                    fr.load_latest_final_report(),
                    report
                )

                # Confirm export works without FPGA artifacts.

                with (
                    patch.object(
                        em,
                        "EXPORT_DIR",
                        directory / "exports"
                    ),
                    patch.object(
                        em,
                        "LATEST_EXPORT_REPORT",
                        directory / "latest_export.json"
                    ),
                    patch.object(
                        em,
                        "load_latest_final_report",
                        return_value=report
                    )
                ):

                    exported = em.generate_exports()

                    self.assertEqual(
                        exported["export_status"],
                        "COMPLETED"
                    )

                    self.assertEqual(
                        exported["exported_artifact_count"],
                        0
                    )

                    self.assertEqual(
                        exported["report_scope"],
                        "RTL_ANALYSIS_ONLY"
                    )

    def test_02_ecp5_final_report(self):

        report = generate_family_report("ECP5")

        self.assertEqual(
            report["target"]["family"],
            "ECP5"
        )

        self.assertEqual(
            report["report_scope"],
            "BITSTREAM_GENERATED"
        )

        self.assertEqual(
            report["report_consistency_status"],
            "PASSED"
        )

        self.assertEqual(
            report["report_generation_status"],
            "COMPLETED"
        )

        self.assertIsNotNone(
            report["bitstream_information"]
        )

    def test_03_ice40_final_report(self):

        report = generate_family_report("iCE40")

        self.assertEqual(
            report["target"]["family"],
            "iCE40"
        )

        self.assertEqual(
            report["report_scope"],
            "BITSTREAM_GENERATED"
        )

        self.assertEqual(
            report["report_consistency_status"],
            "PASSED"
        )

        self.assertEqual(
            report["report_generation_status"],
            "COMPLETED"
        )

        self.assertIsNotNone(
            report["bitstream_information"]
        )

    def test_04_source_consistency(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                report = load_family_report(family)

                sources = report["source_reports"]

                stage1 = sources["stage1"]["report"]

                stage2 = sources["stage2"]["report"]

                handover = sources["handover"]["report"]

                deployment = sources["deployment"]["report"]

                bitstream = sources["bitstream"]["report"]

                for name in (
                    "stage1",
                    "stage2",
                    "handover",
                    "deployment",
                    "bitstream"
                ):

                    self.assertEqual(
                        sources[name]["status"],
                        "AVAILABLE"
                    )

                identity = fr.validate_design_identity(
                    stage1,
                    stage2
                )

                self.assertEqual(
                    identity["status"],
                    "DESIGN_MATCHED"
                )

                self.assertIs(
                    identity[
                        "cryptographic_run_identity_established"
                    ],
                    False
                )

                for source in (
                    handover,
                    deployment,
                    bitstream
                ):

                    self.assertTrue(
                        fr.validate_run_identity(
                            source,
                            stage2
                        )
                    )

                invalid = deepcopy(stage2)

                invalid["design"]["top_module"] = (
                    "INVALID_TOP_MODULE"
                )

                with self.assertRaises(ValueError):

                    fr.validate_design_identity(
                        stage1,
                        invalid
                    )

                invalid = deepcopy(bitstream)

                invalid["exploration_run_id"] = (
                    "INVALID_RUN"
                )

                with self.assertRaises(ValueError):

                    fr.validate_run_identity(
                        invalid,
                        stage2
                    )

                self.assertEqual(
                    handover["source_stage2_generated_at"],
                    stage2["generated_at"]
                )

                self.assertEqual(
                    deployment["source_handover_generated_at"],
                    handover["generated_at"]
                )

                self.assertEqual(
                    bitstream[
                        "source_deployment_generated_at"
                    ],
                    deployment["generated_at"]
                )

    def test_05_optional_outputs(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                original = load_family_report(family)

                sources = original["source_reports"]

                stage1 = sources["stage1"]["report"]

                stage2 = sources["stage2"]["report"]

                handover = sources["handover"]["report"]

                deployment = deepcopy(
                    sources["deployment"]["report"]
                )

                deployment[
                    "bitstream_generation_authorized"
                ] = False

                deployment[
                    "bitstream_generation_eligible"
                ] = False

                deployment[
                    "bitstream_generation_scope"
                ] = "NONE"

                with (
                    patch.object(
                        fr,
                        "load_stage1_report",
                        return_value=stage1
                    ),
                    patch.object(
                        fr,
                        "load_latest_stage2_report",
                        return_value=stage2
                    ),
                    patch.object(
                        fr,
                        "load_latest_handover_report",
                        return_value=handover
                    ),
                    patch.object(
                        fr,
                        "load_latest_deployment_report",
                        return_value=deployment
                    ),
                    patch.object(
                        fr,
                        "load_latest_bitstream_report"
                    ) as loader
                ):

                    report = fr.generate_final_report()

                    loader.assert_not_called()

                    self.assertEqual(
                        report["source_availability"][
                            "bitstream"
                        ],
                        "NOT_AUTHORIZED"
                    )

                    self.assertIsNone(
                        report["bitstream_information"]
                    )

                    self.assertEqual(
                        report["report_scope"],
                        "FPGA_IMPLEMENTATION_REPORT"
                    )

                    self.assertEqual(
                        report["report_consistency_status"],
                        "PASSED"
                    )

                # Test missing and invalid optional reports.

                missing = fr.retrieve_optional_report(
                    missing_report
                )

                self.assertEqual(
                    missing["status"],
                    "NOT_AVAILABLE"
                )

                def invalid_report():

                    raise ValueError(
                        "Simulated integrity failure."
                    )

                invalid = fr.retrieve_optional_report(
                    invalid_report
                )

                self.assertEqual(
                    invalid["status"],
                    "INVALID"
                )

    def test_06_json_and_html_export(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                exported = generate_family_export(
                    family
                )

                original = load_family_report(family)

                files = exported["exported_files"]

                json_path = Path(
                    files["json"]["path"]
                )

                html_path = Path(
                    files["html"]["path"]
                )

                actual = json.loads(
                    json_path.read_text(
                        encoding="utf-8"
                    )
                )

                self.assertEqual(
                    actual,
                    original
                )

                html_text = html_path.read_text(
                    encoding="utf-8"
                )

                self.assertIn(
                    "<!DOCTYPE html>",
                    html_text
                )

                self.assertIn(
                    "Consolidated Final Engineering Report",
                    html_text
                )

                self.assertIn(
                    "Physical hardware validation",
                    html_text
                )

                self.assertIn(
                    "Print / Save as PDF",
                    html_text
                )

                self.assertIn(
                    "<details>",
                    html_text
                )

                # Confirm HTML escaping.

                rendered = em.render_html_value(
                    "<script>test</script>"
                )

                self.assertNotIn(
                    "<script>",
                    rendered
                )

                self.assertIn(
                    "&lt;script&gt;",
                    rendered
                )

    def test_07_csv_export(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                exported = load_family_export(family)

                path = Path(
                    exported["exported_files"]["csv"]["path"]
                )

                with path.open(
                    "r",
                    encoding="utf-8-sig",
                    newline=""
                ) as file:

                    rows = list(csv.reader(file))

                self.assertEqual(
                    rows[0],
                    ["Section", "Metric", "Value"]
                )

                self.assertGreater(
                    len(rows),
                    1
                )

                sections = {
                    row[0]
                    for row in rows[1:]
                }

                self.assertIn(
                    "structural_analysis",
                    sections
                )

                self.assertIn(
                    "baseline_implementation",
                    sections
                )

                self.assertIn(
                    "final_implementation_metrics",
                    sections
                )

                for row in rows:

                    self.assertEqual(len(row), 3)

                self.assertEqual(
                    em.safe_csv_value("=1+1"),
                    "'=1+1"
                )

                self.assertEqual(
                    em.safe_csv_value(100),
                    100
                )

    def test_08_zip_and_artifact_integrity(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                exported = load_family_export(family)

                files = exported["exported_files"]

                zip_path = Path(
                    files["zip"]["path"]
                )

                directory = zip_path.parent

                manifest = validate_artifact_manifest(
                    directory / "artifact_manifest.json"
                )

                self.assertEqual(
                    manifest["artifact_count"],
                    5
                )

                for record in files.values():

                    actual = validate_artifact_record(
                        record,
                        directory
                    )

                    self.assertEqual(
                        actual,
                        record
                    )

                package = em.validate_zip_package(
                    zip_path
                )

                entries = package["entries"]

                for filename in (
                    "reports/final_report.json",
                    "reports/final_report.html",
                    "reports/engineering_metrics.csv",
                    "README.txt"
                ):

                    self.assertIn(
                        filename,
                        entries
                    )

                extension = (
                    ".bit"
                    if family == "ECP5"
                    else ".bin"
                )

                bitstream_name = (
                    "artifacts/bitstream/"
                    "final_bitstream"
                    + extension
                )

                self.assertIn(
                    bitstream_name,
                    entries
                )

                artifact_entries = [
                    name
                    for name in entries
                    if name.startswith("artifacts/")
                ]

                self.assertEqual(
                    len(artifact_entries),
                    exported["exported_artifact_count"]
                )

                self.assertGreater(
                    len(artifact_entries),
                    0
                )

    def test_09_corruption_and_stale_reports(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                exported = load_family_export(family)

                original_zip = Path(
                    exported["exported_files"]["zip"]["path"]
                )

                with tempfile.TemporaryDirectory() as temp:

                    directory = Path(temp)

                    copied_zip = (
                        directory / "test_package.zip"
                    )

                    shutil.copy2(
                        original_zip,
                        copied_zip
                    )

                    record = create_artifact_record(
                        copied_zip
                    )

                    with copied_zip.open("ab") as file:

                        file.write(b"CORRUPTION")

                    with self.assertRaises(ValueError):

                        validate_artifact_record(
                            record,
                            directory
                        )

                    copied_zip.unlink()

                    with self.assertRaises(FileNotFoundError):

                        validate_artifact_record(
                            record,
                            directory
                        )

                    # Rebuild ZIP with modified member but
                    # retain the original package manifest.

                    with (
                        zipfile.ZipFile(
                            original_zip,
                            "r"
                        ) as source,
                        zipfile.ZipFile(
                            copied_zip,
                            "w"
                        ) as destination
                    ):

                        for name in source.namelist():

                            data = source.read(name)

                            if name == "README.txt":

                                data += b"\nMODIFIED"

                            destination.writestr(
                                name,
                                data
                            )

                    with self.assertRaises(ValueError):

                        em.validate_zip_package(
                            copied_zip
                        )

                code = """
import json
import tempfile

from pathlib import Path
from copy import deepcopy
from unittest.mock import patch

from finalization import final_report as fr
from finalization import export_manager as em

from finalization.artifact_manager import (
    write_json_atomic
)

original_final = fr.load_latest_final_report()

original_export = em.load_latest_export_report()

with tempfile.TemporaryDirectory() as temp:

    directory = Path(temp)

    final_pointer = directory / "latest_final.json"

    export_pointer = directory / "latest_export.json"

    pointer = json.loads(
        fr.LATEST_FINAL_REPORT.read_text(
            encoding="utf-8"
        )
    )

    pointer["generated_at"] = "OUTDATED"

    write_json_atomic(pointer, final_pointer)

    with patch.object(
        fr,
        "LATEST_FINAL_REPORT",
        final_pointer
    ):

        try:

            fr.load_latest_final_report()

        except ValueError:

            pass

        else:

            raise AssertionError(
                "Invalid final report pointer accepted."
            )

    pointer = json.loads(
        em.LATEST_EXPORT_REPORT.read_text(
            encoding="utf-8"
        )
    )

    pointer[
        "source_final_report_generated_at"
    ] = "OUTDATED"

    write_json_atomic(pointer, export_pointer)

    with patch.object(
        em,
        "LATEST_EXPORT_REPORT",
        export_pointer
    ):

        try:

            em.load_latest_export_report()

        except ValueError:

            pass

        else:

            raise AssertionError(
                "Outdated export pointer accepted."
            )

    newer = deepcopy(original_final)

    newer["generated_at"] = "NEW_REPORT"

    with patch.object(
        em,
        "load_latest_final_report",
        return_value=newer
    ):

        try:

            em.load_latest_export_report()

        except ValueError:

            pass

        else:

            raise AssertionError(
                "Stale export package accepted."
            )

assert fr.load_latest_final_report() == original_final

assert em.load_latest_export_report() == original_export

print("STALE REPORT TESTS PASSED")
"""

                output = run_workspace_code(
                    family,
                    code
                )

                self.assertIn(
                    "STALE REPORT TESTS PASSED",
                    output
                )

    def test_10_deployment_restrictions(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                report = load_family_report(family)

                exported = load_family_export(family)

                for source in (report, exported):

                    for field in (
                        "deployment_ready",
                        "physical_hardware_validated",
                        "automatic_deployment_allowed"
                    ):

                        self.assertIs(
                            source[field],
                            False
                        )

                self.assertEqual(
                    report["bitstream_information"][
                        "bitstream_generation_scope"
                    ],
                    "EXPERIMENTAL_ONLY"
                )

                self.assertTrue(
                    em.validate_export_source(report)
                )

                for field in (
                    "deployment_ready",
                    "physical_hardware_validated",
                    "automatic_deployment_allowed"
                ):

                    invalid = deepcopy(report)

                    invalid[field] = True

                    with self.assertRaises(ValueError):

                        fr.validate_safety_restrictions(
                            invalid
                        )

                    with self.assertRaises(ValueError):

                        em.validate_export_source(
                            invalid
                        )


class ValidationResult(unittest.TextTestResult):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.records = {}

    def startTest(self, test):

        super().startTest(test)

        self.records[test.id()] = {
            "test": test._testMethodName,
            "status": "RUNNING"
        }

    def addSuccess(self, test):

        super().addSuccess(test)

        self.records[test.id()]["status"] = "PASS"

    def addFailure(self, test, err):

        super().addFailure(test, err)

        self.records[test.id()]["status"] = "FAIL"

        self.records[test.id()]["error"] = str(err[1])

    def addError(self, test, err):

        super().addError(test, err)

        self.records[test.id()]["status"] = "ERROR"

        self.records[test.id()]["error"] = str(err[1])

    def addSubTest(self, test, subtest, err):

        super().addSubTest(test, subtest, err)

        if err is not None:

            self.records[test.id()]["status"] = "FAIL"

            self.records[test.id()].setdefault(
                "subtest_errors",
                []
            ).append(
                {
                    "subtest": str(subtest),
                    "error": str(err[1])
                }
            )


def main():

    print("\n" + "=" * 65)

    print(
        "STAGE 3.4 - FINAL REPORT AND EXPORT VALIDATION"
    )

    print("=" * 65 + "\n")

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        FinalReportValidation
    )

    runner = unittest.TextTestRunner(
        verbosity=2,
        resultclass=ValidationResult
    )

    result = runner.run(suite)

    records = list(result.records.values())

    passed = sum(
        record["status"] == "PASS"
        for record in records
    )

    total = result.testsRun

    failed = total - passed

    overall = (
        "PASSED"
        if result.wasSuccessful()
        and total == 10
        and passed == 10
        else "FAILED"
    )

    report = {
        "stage": "3.4",

        "report_type": (
            "FINAL_REPORT_EXPORT_REGRESSION_VALIDATION"
        ),

        "schema_version": "1.0",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "families": list(FAMILIES),

        "total_tests": total,

        "passed_tests": passed,

        "failed_tests": failed,

        "test_results": records,

        "overall_validation_status": overall,

        "physical_hardware_validated": False,

        "deployment_ready": False
    }

    write_json_atomic(
        report,
        REPORT_PATH
    )

    print("\n" + "=" * 65)

    print("FINAL VALIDATION SUMMARY")

    print("=" * 65)

    for index, record in enumerate(
        records,
        start=1
    ):

        print(
            f"T{index:02d} | "
            f"{record['test']} | "
            f"{record['status']}"
        )

    print("-" * 65)

    print("Total tests:", total)

    print("Passed:", passed)

    print("Failed:", failed)

    print("Overall validation status:", overall)

    print("Physical hardware validated: False")

    print("Deployment ready: False")

    print("=" * 65)

    print("\nValidation report:", REPORT_PATH)

    return 0 if overall == "PASSED" else 1


if __name__ == "__main__":

    raise SystemExit(main())
