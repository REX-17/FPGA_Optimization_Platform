import json
import re
from pathlib import Path

from rtl.parameter_handler import (
    build_parameter_override_command
)

from error_handler import (
    run_tool,
    raise_tool_error
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs" / "implementation" / "ice40"


def synthesize_ice40(configuration):

    target = configuration["target"]
    design = configuration["design"]
    advanced = configuration["advanced"]
    capabilities = configuration["capabilities"]

    if target["family"] != "iCE40":
        raise ValueError("Invalid FPGA family for iCE40 synthesis.")

    rtl_files = design["rtl_files"]
    top_module = design["top_module"]

    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_$]*", top_module):
        raise ValueError("Invalid RTL top module name.")

    # RTL parameter overrides

    parameter_overrides = configuration[
        "rtl_parameters"
    ]["overrides"]

    parameter_command = build_parameter_override_command(
        top_module,
        parameter_overrides
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    netlist_path = OUTPUT_DIR / "ice40_mapped_netlist.json"
    log_path = OUTPUT_DIR / "ice40_synthesis_log.txt"

    netlist_path.unlink(missing_ok=True)

    commands = []

    # Read original RTL files

    for file in rtl_files:

        path = Path(file).resolve()

        if not path.is_file():
            raise FileNotFoundError(f"RTL file not found: {path}")

        if path.suffix.lower() == ".sv":

            commands.append(
                f'read_verilog -sv "{path.as_posix()}"'
            )

        else:

            commands.append(
                f'read_verilog "{path.as_posix()}"'
            )

    # Apply RTL parameter overrides before hierarchy elaboration

    if parameter_command:

        commands.append(parameter_command)

    # Validate design hierarchy

    commands.append(
        f"hierarchy -check -top {top_module}"
    )

    # Construct iCE40 synthesis command

    synthesis_command = [
        "synth_ice40",
        "-top",
        top_module
    ]

    # DSP mapping for supported devices

    if (
        capabilities["dsp_supported"]
        and advanced["dsp_mapping"] == "Auto"
    ):

        synthesis_command.append("-dsp")

    # BRAM mapping configuration

    if (
        not capabilities["bram_supported"]
        or advanced["bram_mapping"] == "Disabled"
    ):

        synthesis_command.append("-nobram")

    # Output mapped netlist

    synthesis_command.extend([
        "-json",
        f'"{netlist_path.as_posix()}"'
    ])

    commands.append(
        " ".join(synthesis_command)
    )

    commands.append("check -assert")
    commands.append("stat")

    yosys_script = "; ".join(commands)

    print("\n" + "=" * 60)
    print("iCE40 FPGA-SPECIFIC SYNTHESIS")
    print("=" * 60)

    print(f"\nTarget device: {target['device']}")
    print(f"Top module: {top_module}")
    print(f"DSP mapping: {advanced['dsp_mapping']}")
    print(f"BRAM mapping: {advanced['bram_mapping']}")

    # Display selected parameter overrides

    if parameter_overrides:

        print("\nRTL parameter overrides:")

        for name, value in parameter_overrides.items():

            print(f"  {name} = {value}")

        print(f"Yosys parameter command: {parameter_command}")

    else:

        print("\nRTL parameters: Original default values")

    print("\nExecuting iCE40 technology mapping...")

    result = run_tool(
        command=["yosys", "-p", yosys_script],
        log_path=log_path,
        tool_name="iCE40 FPGA synthesis",
        timeout=300
    )

    raise_tool_error(
        result,
        "iCE40 FPGA synthesis",
        log_path
    )

    if not netlist_path.is_file():

        raise RuntimeError(
            "iCE40 mapped netlist was not generated."
        )

    print("\niCE40 synthesis completed successfully.")

    print(f"Mapped netlist: {netlist_path}")
    print(f"Synthesis log: {log_path}")

    return {
        "family": "iCE40",
        "device": target["device"],
        "top_module": top_module,
        "status": "SUCCESS",
        "parameter_overrides": dict(parameter_overrides),
        "parameter_command": parameter_command,
        "mapped_netlist": str(netlist_path),
        "synthesis_log": str(log_path)
    }


def implement_ice40(configuration, synthesis_results):

    target = configuration["target"]
    advanced = configuration["advanced"]
    requirements = configuration["requirements"]
    constraints = configuration["constraints"]

    if target["family"] != "iCE40":
        raise ValueError("Invalid FPGA family for iCE40 implementation.")

    netlist_path = Path(
        synthesis_results["mapped_netlist"]
    ).resolve()

    if not netlist_path.is_file():

        raise FileNotFoundError(
            "iCE40 mapped netlist not found."
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    config_path = OUTPUT_DIR / "ice40_routed.asc"
    report_path = OUTPUT_DIR / "ice40_pnr_report.json"
    log_path = OUTPUT_DIR / "ice40_pnr_log.txt"
    routed_path = OUTPUT_DIR / "ice40_routed_netlist.json"

    # Remove stale implementation outputs

    for path in [
        config_path,
        report_path,
        routed_path,
        log_path
    ]:

        path.unlink(missing_ok=True)

    # Construct nextpnr command

    command = [
        "nextpnr-ice40",
        target["device_flag"],
        "--json",
        str(netlist_path),
        "--asc",
        str(config_path),
        "--write",
        str(routed_path),
        "--report",
        str(report_path),
        "--freq",
        str(requirements["target_frequency_mhz"]),
        "--seed",
        str(advanced["placement_seed"]),
        "--timing-allow-fail"
    ]

    # FPGA package

    if advanced["package"] is not None:

        command.extend([
            "--package",
            advanced["package"]
        ])

    # Physical pin constraints

    if constraints["file"] is not None:

        constraint_path = Path(
            constraints["file"]
        ).resolve()

        if not constraint_path.is_file():

            raise FileNotFoundError(
                "iCE40 constraint file not found."
            )

        command.extend([
            "--pcf",
            str(constraint_path)
        ])

    else:

        command.append("--pcf-allow-unconstrained")

    print("\n" + "=" * 60)
    print("iCE40 PACKING, PLACEMENT AND ROUTING")
    print("=" * 60)

    print(f"\nTarget device: {target['device']}")

    print(
        f"Target frequency: "
        f"{requirements['target_frequency_mhz']} MHz"
    )

    print(f"Placement seed: {advanced['placement_seed']}")

    if constraints["analysis_only"]:

        print(
            "\nAnalysis-only mode: "
            "No physical pin constraints supplied."
        )

    print("\nExecuting nextpnr-ice40...")

    result = run_tool(
        command=command,
        log_path=log_path,
        tool_name="iCE40 placement and routing",
        timeout=600
    )

    raise_tool_error(
        result,
        "iCE40 placement and routing",
        log_path
    )

    for path in [
        config_path,
        report_path,
        routed_path
    ]:

        if not path.is_file():

            raise RuntimeError(
                f"Expected implementation output missing: {path}"
            )

    print("\niCE40 placement and routing completed.")

    print(f"Routed configuration: {config_path}")
    print(f"Routed netlist: {routed_path}")
    print(f"Implementation report: {report_path}")
    print(f"Implementation log: {log_path}")

    return {
        "family": "iCE40",
        "device": target["device"],
        "status": "SUCCESS",
        "target_frequency_mhz": (
            requirements["target_frequency_mhz"]
        ),
        "analysis_only": constraints["analysis_only"],
        "routed_configuration": str(config_path),
        "routed_netlist": str(routed_path),
        "pnr_report": str(report_path),
        "pnr_log": str(log_path)
    }


if __name__ == "__main__":

    configuration_path = (
        PROJECT_ROOT / "outputs" / "fpga_configuration.json"
    )

    if not configuration_path.is_file():

        raise FileNotFoundError(
            "FPGA configuration not found. Run main.py first."
        )

    with open(configuration_path, "r", encoding="utf-8") as file:

        configuration = json.load(file)

    # FPGA-specific synthesis

    synthesis_results = synthesize_ice40(configuration)

    print("\n--- iCE40 SYNTHESIS RESULTS ---")

    print(json.dumps(synthesis_results, indent=4))

    # Packing, placement and routing

    implementation_results = implement_ice40(
        configuration,
        synthesis_results
    )

    print("\n--- iCE40 IMPLEMENTATION RESULTS ---")

    print(json.dumps(implementation_results, indent=4))