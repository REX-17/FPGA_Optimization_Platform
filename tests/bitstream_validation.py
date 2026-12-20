
import json
import sys
import subprocess
import tempfile
import unittest

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))

from implementation import bitstream_generator as bg

from finalization.artifact_manager import (
    create_artifact_record,
    validate_artifact_record,
    create_artifact_manifest,
    validate_artifact_manifest,
    write_json_atomic
)


def get_eligible_validation_workspace():
    report_path = (
        PROJECT_ROOT
        / "outputs"
        / "deployment_integration_validation_report.json"
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    workspace = Path(report["workspace"]).resolve()
    allowed_root = (
        PROJECT_ROOT / "outputs" / "deployment_integration_validation"
    ).resolve()
    if (
        allowed_root not in workspace.parents
        or not all((workspace / family).is_dir() for family in ("ECP5", "iCE40"))
    ):
        raise ValueError(
            "Latest deployment validation workspace is missing or outside outputs."
        )
    return workspace


WORKSPACE_ROOT = get_eligible_validation_workspace()

REPORT_PATH = (
    PROJECT_ROOT
    / "outputs"
    / "bitstream_validation_report.json"
)

FAMILIES = ("ECP5", "iCE40")

EXPECTED_EXTENSIONS = {
    "ECP5": ".bit",
    "iCE40": ".bin"
}

EXPECTED_TOOLS = {
    "ECP5": "ecppack",
    "iCE40": "icepack"
}


def run_workspace_code(family, code):

    workspace = WORKSPACE_ROOT / family

    if not workspace.is_dir():
        raise FileNotFoundError(
            f"Testing workspace missing: {workspace}"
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
        "from implementation.bitstream_generator "
        "import load_latest_bitstream_report; "
        "print(json.dumps(load_latest_bitstream_report()))"
    )

    return json.loads(output.splitlines()[-1])


def load_family_deployment(family):

    output = run_workspace_code(
        family,
        "import json; "
        "from finalization.deployment_assessor "
        "import load_latest_deployment_report; "
        "print(json.dumps(load_latest_deployment_report()))"
    )

    return json.loads(output.splitlines()[-1])


class BitstreamValidation(unittest.TestCase):

    def test_01_ecp5_generation(self):

        run_workspace_code(
            "ECP5",
            "from implementation.bitstream_generator "
            "import generate_bitstream; "
            "generate_bitstream()"
        )

        report = load_family_report("ECP5")

        self.assertEqual(
            report["bitstream_generation_status"],
            "COMPLETED"
        )

        self.assertEqual(report["tool"], "ecppack")

    def test_02_ice40_generation(self):

        run_workspace_code(
            "iCE40",
            "from implementation.bitstream_generator "
            "import generate_bitstream; "
            "generate_bitstream()"
        )

        report = load_family_report("iCE40")

        self.assertEqual(
            report["bitstream_generation_status"],
            "COMPLETED"
        )

        self.assertEqual(report["tool"], "icepack")

    def test_03_bitstream_format_and_size(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                report = load_family_report(family)

                record = report["bitstream"]

                path = Path(record["path"])

                self.assertTrue(path.is_file())

                self.assertEqual(
                    path.suffix,
                    EXPECTED_EXTENSIONS[family]
                )

                self.assertGreater(
                    path.stat().st_size,
                    0
                )

                self.assertEqual(
                    path.stat().st_size,
                    record["size_bytes"]
                )

                self.assertEqual(
                    report["tool"],
                    EXPECTED_TOOLS[family]
                )

    def test_04_manifest_and_integrity(self):

        expected_artifacts = {
            "routed_configuration",
            "bitstream",
            "generation_log",
            "generation_report"
        }

        for family in FAMILIES:

            with self.subTest(family=family):

                report = load_family_report(family)

                directory = Path(
                    report["bitstream"]["path"]
                ).parent

                manifest = validate_artifact_manifest(
                    directory / "artifact_manifest.json"
                )

                self.assertEqual(
                    manifest["integrity_status"],
                    "PASSED"
                )

                self.assertEqual(
                    manifest["artifact_count"],
                    4
                )

                self.assertEqual(
                    set(manifest["artifacts"]),
                    expected_artifacts
                )

                for record in manifest["artifacts"].values():

                    actual = create_artifact_record(
                        record["path"]
                    )

                    self.assertEqual(
                        actual["sha256"],
                        record["sha256"]
                    )

                    self.assertEqual(
                        actual["size_bytes"],
                        record["size_bytes"]
                    )

    def test_05_configuration_preservation(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                report = load_family_report(family)

                source = report["source_configuration"]

                preserved = report[
                    "preserved_configuration"
                ]

                actual_source = create_artifact_record(
                    source["path"]
                )

                actual_preserved = create_artifact_record(
                    preserved["path"]
                )

                self.assertEqual(
                    actual_source,
                    source
                )

                self.assertEqual(
                    actual_preserved,
                    preserved
                )

                self.assertEqual(
                    source["sha256"],
                    preserved["sha256"]
                )

                self.assertEqual(
                    source["size_bytes"],
                    preserved["size_bytes"]
                )

                self.assertNotEqual(
                    source["path"],
                    preserved["path"]
                )

    def test_06_unauthorized_generation(self):

        invalid_cases = {
            "assessment_status": "INCOMPLETE",
            "final_acceptance_status": "INCOMPLETE",
            "analysis_only": True,
            "bitstream_generation_eligible": False,
            "bitstream_generation_authorized": False,
            "bitstream_generation_scope": "NONE",
            "failed_checks": 1
        }

        for family in FAMILIES:

            valid = load_family_deployment(family)

            self.assertTrue(
                bg.validate_generation_authorization(valid)
            )

            for field, value in invalid_cases.items():

                with self.subTest(
                    family=family,
                    field=field
                ):

                    invalid = deepcopy(valid)

                    invalid[field] = value

                    with tempfile.TemporaryDirectory() as temp:

                        pointer = (
                            Path(temp) / "latest_bitstream.json"
                        )

                        with (
                            patch.object(
                                bg,
                                "LATEST_BITSTREAM_REPORT",
                                pointer
                            ),
                            patch.object(
                                bg,
                                "load_latest_deployment_report",
                                return_value=invalid
                            ),
                            patch.object(
                                bg,
                                "execute_bitstream_tool"
                            ) as packer
                        ):

                            with self.assertRaises(ValueError):

                                bg.generate_bitstream()

                            packer.assert_not_called()

                            self.assertFalse(pointer.exists())

            invalid = deepcopy(valid)

            invalid["assessment_checks"]["timing"][
                "status"
            ] = "FAIL"

            with self.assertRaises(ValueError):

                bg.validate_generation_authorization(
                    invalid
                )

            invalid = deepcopy(valid)

            del invalid["assessment_checks"]["timing"]

            with self.assertRaises(ValueError):

                bg.validate_generation_authorization(
                    invalid
                )

    def test_07_modified_and_missing_artifacts(self):

        with tempfile.TemporaryDirectory() as temp:

            directory = Path(temp)

            artifact = directory / "test.bin"

            artifact.write_bytes(b"ORIGINAL_BITSTREAM")

            record = create_artifact_record(artifact)

            manifest_path, _ = create_artifact_manifest(
                directory,
                {"bitstream": artifact},
                {"test": True}
            )

            validate_artifact_manifest(manifest_path)

            # Same-size corruption: must be detected by hash.

            artifact.write_bytes(b"MODIFIED_BITSTREAM")

            with self.assertRaises(ValueError):

                validate_artifact_record(
                    record,
                    directory
                )

            with self.assertRaises(ValueError):

                validate_artifact_manifest(
                    manifest_path
                )

            # Restore and then delete the artifact.

            artifact.write_bytes(b"ORIGINAL_BITSTREAM")

            validate_artifact_manifest(manifest_path)

            artifact.unlink()

            with self.assertRaises(FileNotFoundError):

                validate_artifact_manifest(
                    manifest_path
                )

            # Reject an artifact outside its allowed root.

            outside = directory / "outside.bin"

            outside.write_bytes(b"TEST")

            allowed = directory / "allowed"

            allowed.mkdir()

            with self.assertRaises(ValueError):

                validate_artifact_record(
                    create_artifact_record(outside),
                    allowed
                )

    def test_08_tool_failure_and_timeout(self):

        with tempfile.TemporaryDirectory() as temp:

            directory = Path(temp)

            source = directory / "design.config"

            source.write_text(
                "TEST_CONFIGURATION",
                encoding="utf-8"
            )

            output = directory / "design.bit"

            log = directory / "generation.log"

            original = create_artifact_record(source)

            # Non-zero tool return code.

            with patch.object(
                bg.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    args=["ecppack"],
                    returncode=1
                )
            ):

                with self.assertRaises(RuntimeError):

                    bg.execute_bitstream_tool(
                        "ecppack",
                        source,
                        output,
                        log
                    )

            self.assertFalse(output.exists())

            self.assertIn(
                "Return code: 1",
                log.read_text(encoding="utf-8")
            )

            # Tool timeout.

            with patch.object(
                bg.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(
                    cmd=["ecppack"],
                    timeout=1
                )
            ):

                with self.assertRaises(RuntimeError):

                    bg.execute_bitstream_tool(
                        "ecppack",
                        source,
                        output,
                        log,
                        timeout=1
                    )

            self.assertFalse(output.exists())

            self.assertIn(
                "timed out",
                log.read_text(encoding="utf-8")
            )

            # Tool reports success but produces no file.

            with patch.object(
                bg.subprocess,
                "run",
                return_value=subprocess.CompletedProcess(
                    args=["ecppack"],
                    returncode=0
                )
            ):

                with self.assertRaises(RuntimeError):

                    bg.execute_bitstream_tool(
                        "ecppack",
                        source,
                        output,
                        log
                    )

            self.assertFalse(output.exists())

            self.assertEqual(
                create_artifact_record(source),
                original
            )

    def test_09_stale_report_and_pointer(self):

        for family in FAMILIES:

            with self.subTest(family=family):

                code = """
import json
import tempfile

from pathlib import Path
from copy import deepcopy
from unittest.mock import patch

from implementation import bitstream_generator as bg

from finalization.artifact_manager import (
    write_json_atomic
)

deployment = bg.load_latest_deployment_report()

original = json.loads(
    bg.LATEST_BITSTREAM_REPORT.read_text(
        encoding="utf-8"
    )
)

cases = {
    "baseline_snapshot_id": "INVALID_SNAPSHOT",
    "exploration_run_id": "INVALID_RUN",
    "source_deployment_generated_at": "OUTDATED",
    "bitstream_generation_status": "FAILED",
    "deployment_ready": True
}

with tempfile.TemporaryDirectory() as temp:

    pointer = Path(temp) / "latest_bitstream.json"

    for field, value in cases.items():

        invalid = deepcopy(original)

        invalid[field] = value

        write_json_atomic(invalid, pointer)

        with patch.object(
            bg,
            "LATEST_BITSTREAM_REPORT",
            pointer
        ):

            try:
                bg.load_latest_bitstream_report()

            except ValueError:
                pass

            else:
                raise AssertionError(
                    "Invalid pointer accepted: " + field
                )

    # Reject a valid pointer against a newer assessment.

    write_json_atomic(original, pointer)

    newer = deepcopy(deployment)

    newer["generated_at"] = "NEW_ASSESSMENT"

    with (
        patch.object(
            bg,
            "LATEST_BITSTREAM_REPORT",
            pointer
        ),
        patch.object(
            bg,
            "load_latest_deployment_report",
            return_value=newer
        )
    ):

        try:
            bg.load_latest_bitstream_report()

        except ValueError:
            pass

        else:
            raise AssertionError(
                "Outdated bitstream report accepted."
            )

# Confirm original report remains valid.

bg.load_latest_bitstream_report()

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

                deployment = load_family_deployment(
                    family
                )

                self.assertEqual(
                    report["bitstream_generation_scope"],
                    "EXPERIMENTAL_ONLY"
                )

                self.assertIs(
                    report["physical_hardware_validated"],
                    False
                )

                self.assertIs(
                    report["deployment_ready"],
                    False
                )

                self.assertIs(
                    report["automatic_deployment_allowed"],
                    False
                )

                self.assertIs(
                    deployment["deployment_ready"],
                    False
                )

                self.assertIs(
                    deployment["automatic_deployment_allowed"],
                    False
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
        "STAGE 3.3 - CONSOLIDATED REGRESSION VALIDATION"
    )

    print("=" * 65 + "\n")

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        BitstreamValidation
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
        "stage": "3.3",
        "report_type": "BITSTREAM_REGRESSION_VALIDATION",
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

    for index, record in enumerate(records, start=1):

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
