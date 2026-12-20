from copy import deepcopy

from config.device_registry import DeviceRegistry


class ConfigurationAdapterError(Exception):

    pass


def build_backend_configuration(run_configuration):

    if not isinstance(run_configuration, dict):

        raise ConfigurationAdapterError(
            "Invalid run configuration."
        )

    design = run_configuration["design"]

    basic = run_configuration["basic"]

    optional = run_configuration["optional"]

    advanced = run_configuration["advanced"]

    execution = run_configuration["execution"]


    # ==========================================
    # DEVICE REGISTRY
    # ==========================================

    registry = DeviceRegistry()

    family = basic["family"]

    device = basic["device"]

    if family not in registry.get_families():

        raise ConfigurationAdapterError(
            f"Unsupported FPGA family: {family}"
        )

    if device not in registry.get_devices(family):

        raise ConfigurationAdapterError(
            f"Unsupported FPGA device: {device}"
        )

    profile = registry.get_device_profile(
        family,
        device
    )

    capabilities = deepcopy(
        profile["capabilities"]
    )

    toolchain = deepcopy(
        profile["toolchain"]
    )


    # ==========================================
    # PERFORMANCE REQUIREMENTS
    # ==========================================

    target_frequency = basic[
        "target_frequency_mhz"
    ]

    objectives = {

        "performance": "Performance",

        "area": "Area",

        "balanced": "Balanced"

    }

    objective = objectives.get(

        basic["optimisation_objective"]

    )

    if objective is None:

        raise ConfigurationAdapterError(
            "Invalid optimisation objective."
        )


    # ==========================================
    # RTL DESIGN INPUTS
    # ==========================================

    rtl_files = [

        record["path"]

        for record in design["rtl_files"]

    ]

    if not rtl_files:

        raise ConfigurationAdapterError(
            "No RTL files available."
        )

    top_module = design["top_module"]


    # ==========================================
    # PHYSICAL CONSTRAINTS
    # ==========================================

    constraint_record = design.get(
        "constraint_file"
    )

    constraint_file = (

        constraint_record["path"]

        if constraint_record is not None

        else None

    )


    # ==========================================
    # RTL PARAMETER CONFIGURATION
    # ==========================================

    parameters = deepcopy(
        optional["rtl_parameters"]
    )

    if (

        parameters["exploration_ranges"]

        and not execution["run_design_exploration"]

    ):

        raise ConfigurationAdapterError(

            "Parameter exploration ranges require "
            "design space exploration."

        )


    # ==========================================
    # BACKEND CONFIGURATION
    # ==========================================

    configuration = {

        "target": {

            "family": family,

            "device": device,

            "device_flag":
                capabilities["device_flag"],

            "validated":
                capabilities["validated"]

        },

        "toolchain": toolchain,

        "capabilities": capabilities,

        "requirements": {

            "target_frequency_mhz":
                target_frequency,

            "target_period_ns":
                1000 / target_frequency,

            "optimisation_objective":
                objective,

            "resource_limits_percent":
                deepcopy(
                    optional["resource_limits_percent"]
                )

        },

        "rtl_parameters": {

            "overrides":
                parameters["overrides"],

            "exploration_ranges":
                parameters["exploration_ranges"]

        },

        "constraints": {

            "file": constraint_file,

            "analysis_only":
                constraint_file is None

        },

        "advanced": deepcopy(advanced),

        "design": {

            "rtl_files": rtl_files,

            "top_module": top_module

        }

    }

    return configuration


# ==========================================
# NON-INTERACTIVE EXECUTION INPUTS
# ==========================================

def build_execution_inputs(run_configuration):

    design = run_configuration["design"]

    execution = run_configuration["execution"]

    backend_configuration = (
        build_backend_configuration(
            run_configuration
        )
    )

    run_verification = execution[
        "run_functional_verification"
    ]

    run_exploration = execution[
        "run_design_exploration"
    ]

    testbench_record = design.get(
        "testbench"
    )

    testbench = None

    testbench_top_module = None

    if run_verification:

        if testbench_record is None:

            raise ConfigurationAdapterError(
                "Functional verification requires "
                "a testbench."
            )

        testbench = testbench_record["path"]

        testbench_top_module = design.get(
            "testbench_top_module"
        )

        if not testbench_top_module:

            raise ConfigurationAdapterError(
                "Testbench top module is required."
            )

    return {

        "run_id":
            run_configuration["run_id"],

        "rtl_files":
            backend_configuration["design"]["rtl_files"],

        "top_module":
            backend_configuration["design"]["top_module"],

        "testbench":
            testbench,

        "testbench_top_module":
            testbench_top_module,

        "dut_instance": (
            execution["dut_instance"]
            if run_verification else None
        ),

        "run_functional_verification":
            run_verification,

        "run_design_exploration":
            run_exploration,

        "automatic_selection_authorized":
            execution["automatic_selection_authorized"],

        "fpga_configuration":
            backend_configuration,

        "deployment_ready": False,

        "automatic_deployment_allowed": False

    }
