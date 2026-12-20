import math
import re

from pathlib import Path

from config.device_registry import DeviceRegistry

from samples.sample_manager import get_sample


MODULE_PATTERN = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_$]*$"
)

PACKAGE_PATTERN = re.compile(
    r"^[A-Za-z0-9_-]+$"
)

RTL_EXTENSIONS = {".v", ".sv"}

MAX_UPLOAD_SIZE = 50 * 1024 * 1024

MAX_SAFE_INTEGER = 9007199254740991


class InputValidationError(ValueError):

    pass


def require(condition, message):

    if not condition:

        raise InputValidationError(message)


def validate_module_name(value, label):

    require(

        isinstance(value, str)
        and MODULE_PATTERN.fullmatch(value),

        f"Invalid {label}."

    )

    return value


def validate_number(
    value,
    label,
    minimum=None,
    maximum=None
):

    require(

        type(value) in (int, float)
        and math.isfinite(value),

        f"{label} must be a finite number."

    )

    if minimum is not None:

        require(
            value >= minimum,
            f"{label} must be at least {minimum}."
        )

    if maximum is not None:

        require(
            value <= maximum,
            f"{label} must not exceed {maximum}."
        )

    return value


def validate_integer(
    value,
    label,
    minimum,
    maximum
):

    require(

        type(value) is int,

        f"{label} must be an integer."

    )

    return validate_number(
        value,
        label,
        minimum,
        maximum
    )


def validate_file_metadata(
    metadata,
    extensions,
    label
):

    require(

        isinstance(metadata, dict),

        f"Invalid {label} metadata."

    )

    name = metadata.get("name")

    size = metadata.get("size")

    require(

        isinstance(name, str)
        and bool(name.strip())
        and "/" not in name
        and "\\" not in name
        and ":" not in name
        and not any(ord(c) < 32 for c in name)
        and name not in (".", ".."),

        f"Invalid {label} filename."

    )

    require(

        Path(name).suffix.lower() in extensions,

        f"Unsupported {label} file extension."

    )

    validate_integer(
        size,
        f"{label} file size",
        1,
        MAX_UPLOAD_SIZE
    )

    return {

        "name": name,

        "size": size

    }


def validate_design(design):

    require(

        isinstance(design, dict),

        "Design configuration is missing."

    )

    source = design.get("source")

    require(

        source in (
            "BUILT_IN_SAMPLE",
            "UPLOADED_RTL"
        ),

        "Invalid design source."

    )

    if source == "BUILT_IN_SAMPLE":

        sample_id = design.get("sample_id")

        require(

            isinstance(sample_id, str),

            "Select a built-in sample."

        )

        try:

            sample = get_sample(sample_id)

        except ValueError as error:

            raise InputValidationError(
                str(error)
            ) from error

        return {

            "source": source,

            "sample_id": sample_id,

            "top_module": sample["top_module"],

            "testbench_top_module":
                sample["testbench_top_module"],

            "rtl_file_count":
                len(sample["rtl_files"]),

            "testbench_available": True,

            "upload_size": 0

        }


    files = design.get("rtl_files")

    require(

        isinstance(files, list)
        and len(files) > 0,

        "Select at least one RTL source file."

    )

    validated_files = [

        validate_file_metadata(
            file,
            RTL_EXTENSIONS,
            "RTL"
        )

        for file in files

    ]

    names = [

        file["name"].casefold()

        for file in validated_files

    ]

    require(

        len(names) == len(set(names)),

        "Duplicate RTL filenames are not allowed."

    )

    top_module = validate_module_name(

        design.get("top_module"),

        "RTL top module"

    )

    testbench = design.get("testbench")

    testbench_top = None

    if testbench is not None:

        testbench = validate_file_metadata(

            testbench,

            RTL_EXTENSIONS,

            "testbench"

        )

        require(

            testbench["name"].casefold()
            not in names,

            "The testbench must be separate "
            "from the RTL source files."

        )

        testbench_top = validate_module_name(

            design.get("testbench_top_module"),

            "testbench top module"

        )

    upload_size = sum(

        file["size"]

        for file in validated_files

    )

    if testbench:

        upload_size += testbench["size"]

    return {

        "source": source,

        "rtl_files": validated_files,

        "rtl_file_count": len(validated_files),

        "top_module": top_module,

        "testbench": testbench,

        "testbench_top_module": testbench_top,

        "testbench_available": testbench is not None,

        "upload_size": upload_size

    }


def validate_basic_settings(basic):

    require(

        isinstance(basic, dict),

        "Basic FPGA configuration is missing."

    )

    registry = DeviceRegistry()

    family = basic.get("family")

    device = basic.get("device")

    require(

        family in registry.get_families(),

        "Invalid FPGA family."

    )

    require(

        device in registry.get_devices(family),

        "Invalid FPGA device."

    )

    frequency = validate_number(

        basic.get("target_frequency_mhz"),

        "Target frequency",

        minimum=0.001

    )

    objective = basic.get(
        "optimisation_objective"
    )

    require(

        objective in (
            "performance",
            "area",
            "balanced"
        ),

        "Invalid optimization goal."

    )

    profile = registry.get_device_profile(
        family,
        device
    )

    return {

        "family": family,

        "device": device,

        "target_frequency_mhz": frequency,

        "optimisation_objective": objective,

        "capabilities": profile["capabilities"],

        "toolchain": profile["toolchain"]

    }


def validate_parameter_assignments(
    assignments,
    range_mode=False
):

    require(

        isinstance(assignments, dict),

        "Invalid RTL parameter configuration."

    )

    result = {}

    for name, value in assignments.items():

        validate_module_name(
            name,
            "RTL parameter name"
        )

        if range_mode:

            require(

                isinstance(value, list)
                and len(value) >= 2,

                f"{name} requires at least "
                "two candidate values."

            )

            values = [

                validate_integer(

                    item,

                    name,

                    -MAX_SAFE_INTEGER,

                    MAX_SAFE_INTEGER

                )

                for item in value

            ]

            require(

                len(values) == len(set(values)),

                f"Duplicate exploration values for {name}."

            )

            result[name] = values

        else:

            result[name] = validate_integer(

                value,

                name,

                -MAX_SAFE_INTEGER,

                MAX_SAFE_INTEGER

            )

    return result


def validate_optional_settings(
    optional,
    basic
):

    require(

        isinstance(optional, dict),

        "Optional configuration is invalid."

    )

    parameters = optional.get(
        "rtl_parameters",
        {}
    )

    require(

        isinstance(parameters, dict),

        "Invalid RTL parameter settings."

    )

    overrides = validate_parameter_assignments(

        parameters.get("overrides", {})

    )

    ranges = validate_parameter_assignments(

        parameters.get("exploration_ranges", {}),

        range_mode=True

    )

    capabilities = basic["capabilities"]

    allowed_resources = {"LUT", "FF"}

    if capabilities["dsp_supported"]:

        allowed_resources.add("DSP")

    if capabilities["bram_supported"]:

        allowed_resources.add("BRAM")

    limits = optional.get(
        "resource_limits_percent"
    )

    require(

        isinstance(limits, dict)
        and set(limits) == allowed_resources,

        "Resource limits do not match "
        "the selected device capabilities."

    )

    validated_limits = {

        resource: validate_number(

            value,

            f"{resource} utilization limit",

            0,

            100

        )

        for resource, value in limits.items()

    }

    constraint = optional.get(
        "constraint_file"
    )

    if constraint is not None:

        extension = basic["toolchain"][
            "constraint_extension"
        ]

        constraint = validate_file_metadata(

            constraint,

            {extension.lower()},

            "constraint"

        )

    return {

        "rtl_parameters": {

            "overrides": overrides,

            "exploration_ranges": ranges

        },

        "resource_limits_percent":
            validated_limits,

        "constraint_file": constraint,

        "analysis_only": constraint is None

    }


def validate_advanced_settings(
    advanced,
    basic
):

    require(

        isinstance(advanced, dict),

        "Advanced configuration is invalid."

    )

    package = advanced.get("package")

    require(

        package is None
        or (

            isinstance(package, str)
            and PACKAGE_PATTERN.fullmatch(package)

        ),

        "Invalid FPGA package format."

    )

    speed_grade = advanced.get("speed_grade")

    if basic["family"] == "ECP5":

        require(

            speed_grade in (None, "6", "7", "8"),

            "Invalid ECP5 speed grade."

        )

    else:

        require(

            speed_grade is None,

            "Speed grade is not supported "
            "for this FPGA family."

        )

    capabilities = basic["capabilities"]

    mappings = {}

    for resource in ("dsp", "bram"):

        key = f"{resource}_mapping"

        value = advanced.get(key)

        allowed = (

            ("Auto", "Disabled")

            if capabilities[f"{resource}_supported"]

            else ("Unsupported",)

        )

        require(

            value in allowed,

            f"Invalid {resource.upper()} mapping."

        )

        mappings[key] = value

    strategy = advanced.get(
        "exploration_strategy"
    )

    require(

        strategy in ("Quick", "Exhaustive"),

        "Invalid exploration strategy."

    )

    iterations = validate_integer(

        advanced.get("max_iterations"),

        "Maximum iterations",

        1,

        1000

    )

    seed = validate_integer(

        advanced.get("placement_seed"),

        "Placement seed",

        1,

        2147483647

    )

    require(

        advanced.get("synthesis_strategy")
        == "Default",

        "Invalid synthesis strategy."

    )

    require(

        advanced.get("pnr_effort")
        == "Standard",

        "Invalid placement and routing effort."

    )

    return {

        "package": package,

        "speed_grade": speed_grade,

        "synthesis_strategy": "Default",

        **mappings,

        "pnr_effort": "Standard",

        "max_iterations": iterations,

        "exploration_strategy": strategy,

        "placement_seed": seed

    }


def validate_execution_settings(
    execution,
    design,
    optional
):

    require(

        isinstance(execution, dict),

        "Execution configuration is missing."

    )

    verification = execution.get(
        "run_functional_verification"
    )

    exploration = execution.get(
        "run_design_exploration"
    )

    automatic_selection_authorized = execution.get(
        "automatic_selection_authorized"
    )

    dut_instance = execution.get("dut_instance")

    require(

        type(verification) is bool
        and type(exploration) is bool
        and type(automatic_selection_authorized) is bool,

        "Invalid execution settings."

    )

    if verification:
        require(
            isinstance(dut_instance, str)
            and re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_$]*(?:\.[A-Za-z_][A-Za-z0-9_$]*)*",
                dut_instance.strip()
            ) is not None,
            "A valid testbench DUT instance path is required."
        )
        dut_instance = dut_instance.strip()
    else:
        require(
            dut_instance is None,
            "DUT instance path is only valid when functional verification is enabled."
        )

    require(

        not exploration or automatic_selection_authorized,

        "Authorize automatic selection before enabling "
        "design exploration in the GUI."

    )

    require(

        exploration or not automatic_selection_authorized,

        "Automatic selection authorization requires "
        "design exploration."

    )

    require(

        not verification
        or design["testbench_available"],

        "Functional verification requires "
        "a testbench."

    )

    require(

        exploration
        or not optional["rtl_parameters"][
            "exploration_ranges"
        ],

        "Enable exploration or remove "
        "the parameter exploration ranges."

    )

    return {

        "run_functional_verification":
            verification,

        "dut_instance": dut_instance,

        "run_design_exploration":
            exploration,

        "automatic_selection_authorized":
            automatic_selection_authorized

    }


def validate_workspace_configuration(payload):

    require(

        isinstance(payload, dict),

        "Invalid workspace configuration."

    )

    design = validate_design(
        payload.get("design")
    )

    basic = validate_basic_settings(
        payload.get("basic")
    )

    optional = validate_optional_settings(

        payload.get("optional"),

        basic

    )

    advanced = validate_advanced_settings(

        payload.get("advanced"),

        basic

    )

    execution = validate_execution_settings(

        payload.get("execution"),

        design,

        optional

    )

    total_upload_size = design["upload_size"]

    if optional["constraint_file"]:

        total_upload_size += optional[
            "constraint_file"
        ]["size"]

    require(

        total_upload_size < MAX_UPLOAD_SIZE,

        "Combined file size must be below 50 MB."

    )

    warnings = []

    if not execution["run_functional_verification"]:

        warnings.append(
            "Functional verification is disabled."
        )

    if optional["analysis_only"]:

        warnings.append(
            "Analysis-only mode: bitstream generation "
            "will not be authorized."
        )

    else:

        warnings.append(
            "Physical constraints require content "
            "and implementation validation."
        )

    if optional["rtl_parameters"]["overrides"]:

        warnings.append(
            "RTL parameter overrides may change "
            "design behavior."
        )

    if optional["rtl_parameters"][
        "exploration_ranges"
    ]:

        warnings.append(
            "Explored parameter values may require "
            "compatible testbenches."
        )

    return {

        "validation_status": "PASSED",

        "validation_scope":
            "CONFIGURATION_AND_FILE_METADATA_ONLY",

        "design": design,

        "basic": basic,

        "optional": optional,

        "advanced": advanced,

        "execution": execution,

        "warnings": warnings,

        "file_contents_validated": False,

        "pipeline_started": False,

        "deployment_ready": False,

        "automatic_deployment_allowed": False

    }
