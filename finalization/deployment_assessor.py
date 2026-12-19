import json
import sys
import re
import math
import shutil

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone

from config.device_registry import DeviceRegistry

from implementation.stage2_report import (
    load_latest_stage2_report
)

from implementation.configuration_recovery import (
    REQUIRED_ARTIFACTS
)

from finalization.handover_manager import (
    load_latest_handover_report,
    write_json_atomic,
    create_file_record,
    validate_file,
    validate_snapshot_id
)


# ==================================================
# PROJECT PATHS
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

STAGE3_DIR = OUTPUT_DIR / "stage3"

DEPLOYMENT_DIR = STAGE3_DIR / "deployment"

LATEST_DEPLOYMENT_REPORT = (
    STAGE3_DIR / "latest_deployment.json"
)


# ==================================================
# SUPPORTED DEVICE FAMILIES
# ==================================================

SUPPORTED_FAMILIES = {
    "ECP5": ".lpf",
    "ICE40": ".pcf"
}

REQUIRED_CHECKS = {
    "acceptance",
    "device",
    "physical_constraints",
    "functional_verification",
    "timing",
    "resources",
    "implementation_artifacts",
    "toolchain"
}


# ==================================================
# VALIDATION HELPERS
# ==================================================

def require(condition, message):

    if not condition:
        raise ValueError(message)


def require_match(actual, expected, label):

    require(
        actual == expected,
        f"{label}: expected {expected!r}, "
        f"received {actual!r}"
    )


def create_check(name, passed, reason):

    return {
        "check_name": name,
        "status": "PASS" if passed else "FAIL",
        "reason": reason
    }


def load_json(path):

    with Path(path).open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def is_positive_number(value):

    return (
        type(value) in (int, float)
        and math.isfinite(value)
        and value > 0
    )


# ==================================================
# 3.2.2 - HANDOVER RETRIEVAL
# ==================================================

def retrieve_handover():

    handover = load_latest_handover_report()

    require_match(
        handover["handover_processing_status"],
        "COMPLETED",
        "Handover processing"
    )

    require_match(
        handover["handover_consistency_status"],
        "PASSED",
        "Handover consistency"
    )

    require_match(
        handover["stage2_report_validation_status"],
        "PASSED",
        "Stage 2 report validation"
    )

    require(
        handover["deployment_ready"] is False,
        "Unexpected previous deployment authorization."
    )

    require(
        handover["bitstream_generation_authorized"]
        is False,
        "Unexpected previous bitstream authorization."
    )

    return handover


# ==================================================
# ACCEPTANCE ASSESSMENT
# ==================================================

def assess_acceptance(handover):

    classification = handover["classification"]

    acceptance = classification[
        "final_acceptance_status"
    ]

    available = classification[
        "accepted_configuration_available"
    ] is True

    configuration = handover.get(
        "accepted_configuration"
    )

    passed = (
        acceptance == "ACCEPTED"

        and available

        and isinstance(configuration, dict)

        and bool(configuration)

        and handover["configuration_validation"][
            "configuration_validation_status"
        ] == "PASSED"
    )

    if passed:

        reason = (
            "Unconditionally accepted configuration "
            "is available and validated."
        )

    elif acceptance == "CONDITIONALLY_ACCEPTED":

        reason = (
            "Conditional acceptance does not establish "
            "unconditional bitstream eligibility."
        )

    else:

        reason = (
            "No unconditionally accepted configuration "
            "is available."
        )

    result = create_check(
        "configuration_acceptance",
        passed,
        reason
    )

    result["final_acceptance_status"] = acceptance

    result["accepted_configuration_available"] = (
        available
    )

    return result


# ==================================================
# 3.2.3 - DEVICE COMPATIBILITY ASSESSMENT
# ==================================================

def assess_device(handover):

    target = handover.get("target") or {}

    family = target.get("family")

    device = target.get("device")

    configuration = (
        handover.get("accepted_configuration") or {}
    )

    advanced = configuration.get("advanced") or {}

    package = advanced.get("package")

    speed_grade = advanced.get("speed_grade")

    profile = None

    try:

        registry = DeviceRegistry()

        profile = registry.get_device_profile(
            family,
            device
        )

        supported = registry.is_validated(
            family,
            device
        ) is True

        reason = (
            "FPGA model is registered and "
            "software-validated."
            if supported else
            "FPGA model is not software-validated."
        )

    except (ValueError, KeyError, TypeError, OSError):

        supported = False

        reason = (
            "Unsupported FPGA family or model, "
            "or device registry unavailable."
        )

    if configuration:

        config_target = configuration.get(
            "target", {}
        )

        if (
            config_target.get("family") != family
            or config_target.get("device") != device
        ):

            supported = False

            reason = "Configuration target mismatch."

    result = create_check(
        "device_compatibility",
        supported,
        reason
    )

    result.update({

        "family": family,

        "device": device,

        "package": package,

        "speed_grade": speed_grade,

        "device_profile": profile,

        "expected_constraint_extension": (
            profile["toolchain"]["constraint_extension"]
            if profile else None
        ),

        "package_compatibility_verified": False,

        "board_compatibility_verified": False,

        "device_validation_scope": (
            "REGISTERED_MODEL_AND_CONFIGURATION_TARGET"
        )
    })

    return result


# ==================================================
# PHYSICAL CONSTRAINT ASSESSMENT
# ==================================================

def assess_physical_constraints(handover):

    configuration = (
        handover.get("accepted_configuration") or {}
    )

    constraints = configuration.get(
        "constraints", {}
    )

    result = create_check(
        "physical_constraints",
        False,
        "Physical constraints are unavailable."
    )

    result.update({

        "analysis_only": handover.get("analysis_only"),

        "expected_constraint_extension": None,

        "constraint_file": None,

        "constraint_file_reference": None,

        "constraint_file_available": False,

        "constraint_integrity_verified": False,

        "physical_constraint_coverage_verified": False,

        "board_compatibility_verified": False,

        "required_ports": [],

        "assigned_ports": [],

        "missing_ports": [],

        "duplicate_ports": [],

        "duplicate_pins": [],

        "unknown_ports": []
    })

    if handover.get("analysis_only") is True:

        result["reason"] = (
            "Implementation is analysis-only."
        )

        return result

    if handover.get("analysis_only") is not False:

        result["reason"] = (
            "Implementation constraint status is unknown."
        )
        path_value = constraints.get("file")

        return result

    if not configuration:

        result["reason"] = (
            "Physical constraint coverage cannot be assessed "
            "because no accepted configuration is available."
        )

        return result

    if constraints.get("analysis_only") is not False:

        result["reason"] = (
            "Accepted configuration does not establish "
            "a physically constrained implementation."
        )

        return result
    path_value = constraints.get("file")

    if not path_value:

        result["reason"] = (
            "No preserved physical constraint file."
        )

        return result

    try:

        family = handover["target"]["family"]

        registry = DeviceRegistry()

        extension = registry.get_toolchain(
            family
        )["constraint_extension"]

        result["expected_constraint_extension"] = (
            extension
        )

        snapshot_id = handover["baseline_snapshot_id"]

        validate_snapshot_id(snapshot_id)

        allowed_directory = (
            OUTPUT_DIR
            / "baseline"
            / snapshot_id
            / "artifacts"
        )

        path = Path(
            validate_file(
                path_value,
                allowed_directory
            )
        )

        result["constraint_file"] = str(path)

        if path.suffix.lower() != extension:

            result["reason"] = (
                "Constraint extension does not "
                "match the FPGA family."
            )

            return result

        result["constraint_file_available"] = True

        # ------------------------------------------
        # Validate preserved constraint integrity
        # ------------------------------------------

        stage2 = load_latest_stage2_report()

        require_match(
            stage2["baseline_snapshot_id"],
            snapshot_id,
            "Constraint snapshot identity"
        )

        require_match(
            stage2["generated_at"],
            handover["source_stage2_generated_at"],
            "Constraint source report identity"
        )

        reference = stage2["baseline_summary"][
            "preserved_constraint_file"
        ]

        require_match(
            create_file_record(path),
            reference,
            "Preserved constraint integrity"
        )

        result["constraint_integrity_verified"] = True

        result["constraint_file_reference"] = (
            deepcopy(reference)
        )

        # ------------------------------------------
        # Validate mapped netlist integrity
        # ------------------------------------------

        artifact = handover[
            "final_artifact_validation"
        ]["artifacts"]["mapped_netlist"]

        require_match(
            artifact["integrity_status"],
            "PASSED",
            "Mapped netlist validation status"
        )

        netlist_path = Path(artifact["path"])

        require_match(
            create_file_record(netlist_path),
            {
                key: artifact[key]

                for key in (
                    "path",
                    "size_bytes",
                    "sha256"
                )
            },
            "Mapped netlist integrity"
        )

        netlist = load_json(netlist_path)

        top = configuration["design"]["top_module"]

        ports = netlist["modules"][top]["ports"]

        # ------------------------------------------
        # Extract required top-level port names
        # ------------------------------------------

        required_ports = set()

        for name, port in ports.items():

            width = len(port["bits"])

            offset = port.get("offset", 0)

            require(
                width > 0,
                f"Invalid port width: {name}"
            )

            if width == 1 and offset == 0:

                required_ports.add(name)

            else:

                for index in range(
                    offset,
                    offset + width
                ):

                    required_ports.add(
                        f"{name}[{index}]"
                    )

        result["required_ports"] = sorted(
            required_ports
        )

        # ------------------------------------------
        # Read and preprocess constraint file
        # ------------------------------------------

        text = path.read_text(encoding="utf-8-sig")

        text = re.sub(
            r"(?m)#.*$",
            "",
            text
        )

        text = re.sub(
            r"(?m)//.*$",
            "",
            text
        )

        assignments = []

        # ------------------------------------------
        # ECP5 LPF pin declarations
        # ------------------------------------------

        if family == "ECP5":

            for statement in text.split(";"):

                statement = statement.strip()

                if not statement:

                    continue

                if statement.upper().startswith(
                    "LOCATE"
                ):

                    match = re.fullmatch(
                        r'LOCATE\s+COMP\s+"([^"]+)"'
                        r'\s+SITE\s+"([^"]+)"',
                        statement,
                        flags=re.IGNORECASE
                    )

                    if not match:

                        raise ValueError(
                            "Unsupported LPF pin declaration."
                        )

                    assignments.append(
                        match.groups()
                    )

        # ------------------------------------------
        # iCE40 PCF pin declarations
        # ------------------------------------------

        elif family == "iCE40":

            for line in text.splitlines():

                line = line.strip()

                if not line:

                    continue

                if line.startswith("set_io"):

                    match = re.fullmatch(
                        r'set_io\s+'
                        r'(?:"([^"]+)"|(\S+))'
                        r'\s+(\S+)',
                        line
                    )

                    if not match:

                        raise ValueError(
                            "Unsupported PCF pin declaration."
                        )

                    port = (
                        match.group(1)
                        or match.group(2)
                    )

                    pin = match.group(3)

                    if port.startswith("-"):

                        raise ValueError(
                            "Unsupported PCF option."
                        )

                    assignments.append(
                        (port, pin)
                    )

        else:

            raise ValueError(
                f"Unsupported constraint family: {family}"
            )

        # ------------------------------------------
        # Validate logical pin assignment coverage
        # ------------------------------------------

        assigned_ports = [
            port for port, pin in assignments
        ]

        assigned_pins = [
            pin.upper() for port, pin in assignments
        ]

        duplicate_ports = sorted({

            port for port in assigned_ports

            if assigned_ports.count(port) > 1
        })

        duplicate_pins = sorted({

            pin for pin in assigned_pins

            if assigned_pins.count(pin) > 1
        })

        missing = required_ports - set(
            assigned_ports
        )

        unknown = set(
            assigned_ports
        ) - required_ports

        result.update({

            "assigned_ports": sorted(
                set(assigned_ports)
            ),

            "missing_ports": sorted(missing),

            "unknown_ports": sorted(unknown),

            "duplicate_ports": duplicate_ports,

            "duplicate_pins": duplicate_pins
        })

        coverage_passed = (
            bool(required_ports)

            and not missing

            and not unknown

            and not duplicate_ports

            and not duplicate_pins
        )

        result[
            "physical_constraint_coverage_verified"
        ] = coverage_passed

        result["status"] = (
            "PASS" if coverage_passed else "FAIL"
        )

        result["reason"] = (
            "Preserved constraints passed integrity "
            "and logical pin coverage checks."

            if coverage_passed else

            "Missing, unknown or duplicate pin "
            "assignments were detected."
        )

    except (
        ValueError,
        KeyError,
        TypeError,
        OSError
    ) as error:

        result["status"] = "FAIL"

        result["reason"] = str(error)

    return result


# ==================================================
# 3.2.4 - FUNCTIONAL VERIFICATION
# ==================================================

def assess_functional_verification(handover):

    acceptance = handover["classification"][
        "final_acceptance_status"
    ]

    validated = (
        handover["classification"].get(
            "accepted_configuration_available"
        ) is True

        and handover["configuration_validation"].get(
            "configuration_validation_status"
        ) == "PASSED"
    )

    passed = (
        acceptance == "ACCEPTED"

        and validated
    )

    result = create_check(
        "functional_verification",
        passed,
        (
            "Stage 2 mandatory functional "
            "verification requirements passed."

            if passed else

            "Unconditional functional acceptance "
            "has not been established."
        )
    )

    result.update({

        "verification_scope": (
            "TESTBENCH_BASED_FUNCTIONAL_VERIFICATION"
        ),

        "final_acceptance_status": acceptance,

        "formal_equivalence_established": (
            handover.get(
                "functional_equivalence_established"
            ) is True
        )
    })

    return result


# ==================================================
# TIMING ASSESSMENT
# ==================================================

def assess_timing(handover):

    metrics = handover.get(
        "final_implementation_metrics"
    ) or {}

    status = metrics.get("status") or {}

    performance = metrics.get("performance") or {}

    timing_status = status.get("timing_status")

    target_frequency = performance.get(
        "target_frequency_mhz"
    )

    achieved_fmax = performance.get(
        "achieved_fmax_mhz"
    )

    valid_frequencies = (
        is_positive_number(target_frequency)

        and is_positive_number(achieved_fmax)
    )

    frequency_requirement_met = (
        valid_frequencies

        and achieved_fmax >= target_frequency
    )

    passed = (
        timing_status == "PASS"

        and frequency_requirement_met
    )

    if passed:

        reason = (
            "Estimated FPGA timing satisfies "
            "the target frequency requirement."
        )

    elif not valid_frequencies:

        reason = (
            "Valid target and achieved frequency "
            "values are unavailable."
        )

    elif not frequency_requirement_met:

        reason = (
            "Achieved Fmax is below the "
            "target frequency requirement."
        )

    else:

        reason = (
            "Timing analysis has not established "
            "a passing result."
        )

    result = create_check(
        "timing_requirements",
        passed,
        reason
    )

    result.update({

        "timing_status": timing_status,

        "target_frequency_mhz": (
            target_frequency
            if is_positive_number(target_frequency)
            else None
        ),

        "achieved_fmax_mhz": (
            achieved_fmax
            if is_positive_number(achieved_fmax)
            else None
        ),

        "frequency_requirement_met": (
            frequency_requirement_met
        ),

        "full_timing_signoff": (
            handover.get("full_timing_signoff") is True
        ),

        "timing_validation_scope": (
            "ESTIMATED_FPGA_IMPLEMENTATION_TIMING"
        )
    })

    return result


# ==================================================
# RESOURCE ASSESSMENT
# ==================================================

def assess_resources(handover):

    metrics = handover.get(
        "final_implementation_metrics"
    ) or {}

    status = metrics.get("status") or {}

    passed = (
        status.get("resource_status") == "PASS"

        and status.get("requirement_status") == "PASS"

        and status.get(
            "physical_capacity_status"
        ) == "PASS"
    )

    result = create_check(
        "resource_requirements",
        passed,
        (
            "Resource and physical capacity "
            "requirements are satisfied."

            if passed else

            "Resource or physical capacity requirements "
            "have not been established."
        )
    )

    result["resource_status"] = status.get(
        "resource_status"
    )

    result["physical_capacity_status"] = status.get(
        "physical_capacity_status"
    )

    result["requirement_status"] = status.get(
        "requirement_status"
    )

    return result


# ==================================================
# IMPLEMENTATION AND ARTIFACT ASSESSMENT
# ==================================================

def assess_implementation_artifacts(handover):

    validation = handover.get(
        "final_artifact_validation"
    ) or {}

    metrics = handover.get(
        "final_implementation_metrics"
    ) or {}

    status = metrics.get("status") or {}

    artifacts = validation.get("artifacts") or {}

    total = validation.get("total_artifacts", 0)

    validated = validation.get(
        "validated_artifacts", 0
    )

    missing = sorted(
        set(REQUIRED_ARTIFACTS) - set(artifacts)
    )

    failed_artifacts = [

        name

        for name, record in artifacts.items()

        if record.get("integrity_status") != "PASSED"
    ]

    passed = (
        validation.get(
            "artifact_validation_status"
        ) == "PASSED"

        and total == len(artifacts)

        and validated == total

        and not missing

        and not failed_artifacts

        and status.get("pipeline_status") == "SUCCESS"
    )

    result = create_check(
        "implementation_artifacts",
        passed,
        (
            "All required final implementation "
            "artifacts are integrity-validated."

            if passed else

            "Required implementation artifacts "
            "are missing or unverified."
        )
    )

    result.update({

        "total_artifacts": total,

        "validated_artifacts": validated,

        "missing_artifacts": missing,

        "failed_artifacts": failed_artifacts,

        "pipeline_status": status.get(
            "pipeline_status"
        )
    })

    return result


# ==================================================
# TOOLCHAIN AVAILABILITY
# ==================================================

def assess_toolchain(handover):

    family = str(
        handover.get("target", {}).get(
            "family", ""
        )
    ).upper()

    required_tools = {

        "ECP5": [
            "yosys",
            "nextpnr-ecp5",
            "ecppack"
        ],

        "ICE40": [
            "yosys",
            "nextpnr-ice40",
            "icepack"
        ]

    }.get(family, [])

    tools = {}

    for tool in required_tools:

        executable = shutil.which(tool)

        tools[tool] = {

            "available": executable is not None,

            "executable": executable
        }

    passed = (
        bool(required_tools)

        and all(
            item["available"]
            for item in tools.values()
        )
    )

    result = create_check(
        "toolchain_availability",
        passed,
        (
            "Required FPGA executables are available."

            if passed else

            "One or more required FPGA executables "
            "are unavailable."
        )
    )

    result["tools"] = tools

    result["toolchain_validation_scope"] = (
        "EXECUTABLE_DISCOVERY"
    )

    return result


# ==================================================
# 3.2.5 - ELIGIBILITY DETERMINATION
# ==================================================

def determine_eligibility(handover, checks):

    blockers = []

    # ----------------------------------------------
    # Collect failed assessment checks
    # ----------------------------------------------

    for check in checks.values():

        if check["status"] != "PASS":

            blockers.append({

                "source": check["check_name"],

                "reason": check["reason"]
            })

    # ----------------------------------------------
    # Analysis-only restriction
    # ----------------------------------------------

    if handover.get("analysis_only") is not False:

        blockers.append({

            "source": "implementation_mode",

            "reason": (
                "Analysis-only configurations cannot "
                "be authorized for bitstream generation."
            )
        })

    # ----------------------------------------------
    # Assessment completeness
    # ----------------------------------------------

    missing_checks = REQUIRED_CHECKS - set(checks)

    unexpected_checks = set(checks) - REQUIRED_CHECKS

    if missing_checks:

        blockers.append({

            "source": "assessment_completeness",

            "reason": (
                "Missing mandatory assessments: "
                + ", ".join(sorted(missing_checks))
            )
        })

    if unexpected_checks:

        blockers.append({

            "source": "assessment_completeness",

            "reason": (
                "Unexpected assessment entries: "
                + ", ".join(sorted(unexpected_checks))
            )
        })

    # ----------------------------------------------
    # Independent acceptance restrictions
    # ----------------------------------------------

    acceptance = handover["classification"][
        "final_acceptance_status"
    ]

    if acceptance != "ACCEPTED":

        blockers.append({

            "source": "final_acceptance",

            "reason": (
                "Unconditional acceptance is required."
            )
        })

    available = handover["classification"].get(
        "accepted_configuration_available"
    ) is True

    if not available:

        blockers.append({

            "source": "accepted_configuration",

            "reason": (
                "No accepted configuration is available."
            )
        })

    configuration = handover.get(
        "accepted_configuration"
    )

    if not isinstance(configuration, dict) or not configuration:

        blockers.append({

            "source": "accepted_configuration",

            "reason": (
                "Accepted configuration data is missing."
            )
        })

    if handover.get(
        "configuration_validation", {}
    ).get(
        "configuration_validation_status"
    ) != "PASSED":

        blockers.append({

            "source": "configuration_validation",

            "reason": (
                "Accepted configuration validation "
                "has not passed."
            )
        })

    # ----------------------------------------------
    # Determine bitstream generation eligibility
    # ----------------------------------------------

    eligible = not blockers

    if eligible:

        readiness_status = (
            "BITSTREAM_GENERATION_ELIGIBLE"
        )

    elif not available:

        readiness_status = "REPORTING_ONLY"

    else:

        readiness_status = "NOT_ELIGIBLE"

    # ----------------------------------------------
    # Independent physical deployment restrictions
    # ----------------------------------------------

    physical_blockers = deepcopy(blockers)

    if handover.get(
        "functional_equivalence_established"
    ) is not True:

        physical_blockers.append({

            "source": "formal_equivalence",

            "reason": (
                "Formal functional equivalence "
                "has not been established."
            )
        })

    if handover.get("full_timing_signoff") is not True:

        physical_blockers.append({

            "source": "timing_signoff",

            "reason": (
                "Full timing signoff is unavailable."
            )
        })

    physical_blockers.append({

        "source": "board_compatibility",

        "reason": (
            "Physical board compatibility, electrical "
            "requirements and package-specific pin "
            "assignments have not been independently "
            "validated."
        )
    })

    physical_blockers.extend([

        {
            "source": "bitstream_generation",

            "reason": (
                "Bitstream generation has not "
                "been performed."
            )
        },

        {
            "source": "hardware_validation",

            "reason": (
                "Physical hardware validation has "
                "not been performed."
            )
        }
    ])

    return {

        "deployment_readiness_status": (
            readiness_status
        ),

        "bitstream_generation_eligible": eligible,

        "bitstream_generation_authorized": eligible,

        "bitstream_generation_status": "NOT_PERFORMED",

        "bitstream_generation_scope": (
            "EXPERIMENTAL_ONLY"
            if eligible else "NONE"
        ),

        "bitstream_generation_blockers": blockers,

        "board_compatibility_verified": False,

        "package_compatibility_verified": False,

        "deployment_ready": False,

        "physical_hardware_validation_performed": False,

        "automatic_deployment_allowed": False,

        "deployment_blockers": physical_blockers
    }


# ==================================================
# 3.2.6 - REPORT GENERATION
# ==================================================

def generate_deployment_report():

    handover = retrieve_handover()

    checks = {

        "acceptance": assess_acceptance(handover),

        "device": assess_device(handover),

        "physical_constraints": (
            assess_physical_constraints(handover)
        ),

        "functional_verification": (
            assess_functional_verification(handover)
        ),

        "timing": assess_timing(handover),

        "resources": assess_resources(handover),

        "implementation_artifacts": (
            assess_implementation_artifacts(handover)
        ),

        "toolchain": assess_toolchain(handover)
    }

    eligibility = determine_eligibility(
        handover,
        checks
    )

    passed = sum(

        check["status"] == "PASS"

        for check in checks.values()
    )

    failed = len(checks) - passed

    report = {

        "project": (
            "Intelligent FPGA Design Analysis "
            "and Optimisation Platform"
        ),

        "stage": "3.2",

        "report_type": "DEPLOYMENT_READINESS",

        "schema_version": "1.0",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "source_handover_generated_at": (
            handover["generated_at"]
        ),

        "source_stage2_generated_at": (
            handover["source_stage2_generated_at"]
        ),

        "baseline_snapshot_id": (
            handover["baseline_snapshot_id"]
        ),

        "exploration_run_id": (
            handover["exploration_run_id"]
        ),

        "target": deepcopy(handover["target"]),

        "design": deepcopy(handover["design"]),

        "selected_candidate_id": (
            handover["selected_candidate_id"]
        ),

        "final_acceptance_status": (
            handover["classification"][
                "final_acceptance_status"
            ]
        ),

        "analysis_only": handover["analysis_only"],

        "assessment_checks": checks,

        "total_checks": len(checks),

        "passed_checks": passed,

        "failed_checks": failed,

        "source_handover": deepcopy(handover),

        "assessment_status": "COMPLETED"
    }

    report.update(eligibility)

    return report


# ==================================================
# REPORT PRESERVATION
# ==================================================

def get_deployment_report_path(snapshot_id):

    validate_snapshot_id(snapshot_id)

    return (
        DEPLOYMENT_DIR

        / snapshot_id

        / "deployment_readiness_report.json"
    )


def save_deployment_report(report):

    require_match(
        report["assessment_status"],
        "COMPLETED",
        "Deployment assessment"
    )

    require(
        report["deployment_ready"] is False,
        "Physical deployment cannot be authorized."
    )

    require(
        report["automatic_deployment_allowed"] is False,
        "Automatic deployment cannot be authorized."
    )

    report_path = get_deployment_report_path(
        report["baseline_snapshot_id"]
    )

    write_json_atomic(
        report,
        report_path
    )

    pointer = {

        "report_path": str(report_path.resolve()),

        "report_reference": create_file_record(
            report_path
        ),

        "baseline_snapshot_id": (
            report["baseline_snapshot_id"]
        ),

        "exploration_run_id": (
            report["exploration_run_id"]
        ),

        "generated_at": report["generated_at"],

        "source_handover_generated_at": (
            report["source_handover_generated_at"]
        ),

        "deployment_readiness_status": (
            report["deployment_readiness_status"]
        ),

        "bitstream_generation_authorized": (
            report["bitstream_generation_authorized"]
        ),

        "deployment_ready": False,

        "assessment_status": "COMPLETED"
    }

    write_json_atomic(
        pointer,
        LATEST_DEPLOYMENT_REPORT
    )

    return str(report_path.resolve())


# ==================================================
# REPORT RETRIEVAL AND INTEGRITY
# ==================================================

def load_latest_deployment_report():

    pointer = load_json(
        LATEST_DEPLOYMENT_REPORT
    )

    expected_path = get_deployment_report_path(
        pointer["baseline_snapshot_id"]
    ).resolve()

    actual_path = Path(
        pointer["report_path"]
    ).resolve()

    require_match(
        actual_path,
        expected_path,
        "Deployment report path"
    )

    validate_file(
        actual_path,
        DEPLOYMENT_DIR
    )

    require_match(
        create_file_record(actual_path),
        pointer["report_reference"],
        "Deployment report integrity"
    )

    report = load_json(actual_path)

    for field in (

        "baseline_snapshot_id",

        "exploration_run_id",

        "generated_at",

        "source_handover_generated_at",

        "deployment_readiness_status",

        "bitstream_generation_authorized",

        "deployment_ready",

        "assessment_status"
    ):

        require_match(
            report[field],
            pointer[field],
            field
        )

    require_match(
        report["assessment_status"],
        "COMPLETED",
        "Assessment status"
    )

    current_handover = retrieve_handover()

    require_match(
        report["source_handover"],
        current_handover,
        "Current handover consistency"
    )

    regenerated = generate_deployment_report()

    saved = deepcopy(report)

    saved.pop("generated_at")

    regenerated.pop("generated_at")

    require_match(
        saved,
        regenerated,
        "Deployment report reproducibility"
    )

    return report


# ==================================================
# CONSOLE SUMMARY
# ==================================================

def print_deployment_summary(report):

    print("\n" + "=" * 65)

    print("STAGE 3.2 - DEPLOYMENT READINESS ASSESSMENT")

    print("=" * 65)

    print(
        "\nBaseline snapshot:",
        report["baseline_snapshot_id"]
    )

    print(
        "FPGA target:",
        report["target"]
    )

    print(
        "Final acceptance:",
        report["final_acceptance_status"]
    )

    print(
        "Analysis only:",
        report["analysis_only"]
    )

    print("\nASSESSMENT CHECKS")

    print("-" * 65)

    for name, check in (
        report["assessment_checks"].items()
    ):

        print(
            f"{name}: {check['status']}"
        )

        print(
            f"  {check['reason']}"
        )

    print("\nASSESSMENT SUMMARY")

    print("-" * 65)

    print(
        "Total checks:",
        report["total_checks"]
    )

    print(
        "Passed checks:",
        report["passed_checks"]
    )

    print(
        "Failed checks:",
        report["failed_checks"]
    )

    print(
        "\nReadiness status:",
        report["deployment_readiness_status"]
    )

    print(
        "Bitstream generation eligible:",
        report["bitstream_generation_eligible"]
    )

    print(
        "Bitstream generation authorized:",
        report["bitstream_generation_authorized"]
    )

    print(
        "Bitstream generation scope:",
        report["bitstream_generation_scope"]
    )

    print(
        "Bitstream generation status:",
        report["bitstream_generation_status"]
    )

    print(
        "Package compatibility verified:",
        report["package_compatibility_verified"]
    )

    print(
        "Board compatibility verified:",
        report["board_compatibility_verified"]
    )

    print(
        "Deployment ready:",
        report["deployment_ready"]
    )

    print(
        "Automatic deployment allowed:",
        report["automatic_deployment_allowed"]
    )

    print("\nBITSTREAM GENERATION BLOCKERS")

    print("-" * 65)

    if not report["bitstream_generation_blockers"]:

        print("No bitstream generation blockers.")

    else:

        for index, blocker in enumerate(

            report["bitstream_generation_blockers"],

            start=1
        ):

            print(
                f"{index}. {blocker['reason']}"
            )

    print("\nPHYSICAL DEPLOYMENT BLOCKERS")

    print("-" * 65)

    for index, blocker in enumerate(

        report["deployment_blockers"],

        start=1
    ):

        print(
            f"{index}. {blocker['reason']}"
        )

    print(
        "\nAssessment status:",
        report["assessment_status"]
    )

    print("=" * 65)


# ==================================================
# MAIN ASSESSMENT PIPELINE
# ==================================================

def process_deployment_assessment():

    LATEST_DEPLOYMENT_REPORT.unlink(
        missing_ok=True
    )

    try:

        report = generate_deployment_report()

        report_path = save_deployment_report(
            report
        )

        verified_report = (
            load_latest_deployment_report()
        )

        print_deployment_summary(
            verified_report
        )

        print(
            "\nDeployment report:",
            report_path
        )

        print(
            "Latest deployment pointer:",
            LATEST_DEPLOYMENT_REPORT
        )

        return verified_report

    except BaseException:

        LATEST_DEPLOYMENT_REPORT.unlink(
            missing_ok=True
        )

        raise


# ==================================================
# COMMAND-LINE EXECUTION
# ==================================================

if __name__ == "__main__":

    try:

        process_deployment_assessment()

        sys.exit(0)

    except KeyboardInterrupt:

        print("\nDeployment assessment cancelled.")

        sys.exit(130)

    except Exception as error:

        print(
            f"\nDeployment assessment failed: "
            f"{type(error).__name__}: {error}"
        )

        sys.exit(1)