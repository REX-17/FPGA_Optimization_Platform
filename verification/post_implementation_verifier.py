import tempfile
import json
from verification.primitive_compatibility import adapt_routed_netlist
import os
import re
import shutil
import subprocess

from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from collections import Counter

from error_handler import (
    run_tool,
    raise_tool_error
)

from implementation.configuration_recovery import (
    load_json,
    save_json,
    require_match,
    validate_file,
    create_file_record,
    get_run_directory
)

from implementation.reimplementation_engine import (
    load_latest_rtl_verification_report,
    validate_verification_handover,
    validate_implementation_report
)

from verification.rtl_verifier import (
    load_latest_recovery_report,
    validate_file_integrity
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

EXPLORATION_DIR = OUTPUT_DIR / "exploration"


FAMILY_LIBRARY_NAMES = {
    "ECP5": "ecp5",
    "iCE40": "ice40"
}


REQUIRED_ARTIFACTS = [
    "mapped_netlist",
    "synthesis_log",
    "routed_netlist",
    "routed_configuration",
    "pnr_report",
    "pnr_log",
    "timing_report",
    "resource_report",
    "primitive_report",
    "resource_constraint_report"
]


# ==================================================
# LOAD FINAL REIMPLEMENTATION REPORT
# ==================================================


def load_latest_reimplementation_report():

    pointer = load_json(
        EXPLORATION_DIR
        / "latest_reimplementation.json"
    )

    report_path = validate_file(
        pointer["report_path"],
        EXPLORATION_DIR / "runs"
    )

    report = load_json(report_path)

    run_directory = get_run_directory(report)

    require_match(
        Path(report_path).resolve(),
        run_directory
        / "final_reimplementation_report.json",
        "Reimplementation report path"
    )

    for key in [
        "exploration_run_id",
        "baseline_snapshot_id",
        "selected_candidate_id",
        "reimplementation_id",
        "reimplementation_status"
    ]:

        require_match(
            pointer.get(key),
            report.get(key),
            key
        )

    return report


# ==================================================
# VALIDATE VERIFICATION HANDOVER
# ==================================================


def validate_reimplementation_handover(
    reimplementation_report,
    recovery_report,
    rtl_report
):

    for source in [
        recovery_report,
        rtl_report
    ]:

        for key in [
            "exploration_run_id",
            "baseline_snapshot_id",
            "selected_candidate_id",
            "target",
            "analysis_only"
        ]:

            require_match(
                reimplementation_report[key],
                source[key],
                key
            )

    require_match(
        reimplementation_report[
            "source_recovery_generated_at"
        ],
        recovery_report["generated_at"],
        "Recovery report timestamp"
    )

    require_match(
        reimplementation_report[
            "source_verification_generated_at"
        ],
        rtl_report["generated_at"],
        "RTL verification timestamp"
    )

    if reimplementation_report[
        "reimplementation_status"
    ] != "COMPLETED":

        return False

    if not validate_verification_handover(
        recovery_report,
        rtl_report
    ):

        return False

    for key, expected in [
        ("handover_validation_status", "PASSED"),
        ("input_integrity_status", "PASSED"),
        ("synthesis_status", "SUCCESS"),
        ("implementation_status", "SUCCESS"),
        ("artifact_preservation_status", "PASSED"),
        ("workspace_restoration_status", "SUCCESS"),
        ("rtl_verification_status", "PASS")
    ]:

        require_match(
            reimplementation_report[key],
            expected,
            key
        )

    return True


# ==================================================
# VALIDATE PRESERVED ARTIFACTS
# ==================================================


def validate_final_artifacts(report):

    directory = Path(
        report["reimplementation_directory"]
    ).resolve()

    expected_directory = (
        get_run_directory(report)
        / "reimplementation"
        / report["selected_candidate_id"]
        / report["reimplementation_id"]
    ).resolve()

    require_match(
        directory,
        expected_directory,
        "Reimplementation directory"
    )

    records = report["preserved_artifacts"]

    require_match(
        set(records),
        set(REQUIRED_ARTIFACTS),
        "Required implementation artifacts"
    )

    require_match(
        report["total_preserved_artifacts"],
        len(REQUIRED_ARTIFACTS),
        "Preserved artifact count"
    )

    validated = {}

    for name in REQUIRED_ARTIFACTS:

        path = validate_file_integrity(
            records[name]
        )

        validated[name] = validate_file(
            path,
            directory / "artifacts"
        )

    require_match(
        len(set(validated.values())),
        len(REQUIRED_ARTIFACTS),
        "Unique artifact paths"
    )

    return validated


# ==================================================
# DISCOVER FPGA SIMULATION LIBRARIES
# ==================================================


def discover_yosys_data_directory():

    candidates = []

    environment_path = os.environ.get(
        "YOSYS_DATDIR"
    )

    if environment_path:

        candidates.append(
            Path(environment_path)
        )

    suite_root = os.environ.get(
        "FPGA_OSS_CAD_SUITE_HOME"
    )

    if suite_root:

        candidates.append(
            Path(suite_root).expanduser()
            / "share"
            / "yosys"
        )

    yosys_config = shutil.which(
        "yosys-config"
    )

    if yosys_config:

        try:

            result = subprocess.run(
                [yosys_config, "--datdir"],
                capture_output=True,
                text=True,
                timeout=15
            )

            if (
                result.returncode == 0
                and result.stdout.strip()
            ):

                candidates.append(
                    Path(result.stdout.strip())
                )

        except (
            OSError,
            subprocess.SubprocessError
        ):

            pass

    yosys_executable = shutil.which("yosys")

    if yosys_executable:

        executable = Path(
            yosys_executable
        ).resolve()

        for parent in executable.parents:

            candidates.append(
                parent / "share" / "yosys"
            )

    for candidate in candidates:

        if (
            candidate.is_dir()
            and (
                candidate
                / "ecp5"
                / "cells_sim.v"
            ).is_file()
            and (
                candidate
                / "ice40"
                / "cells_sim.v"
            ).is_file()
        ):

            return candidate.resolve()

    raise FileNotFoundError(
        "Yosys simulation library directory "
        "could not be located."
    )


def discover_simulation_library(family):

    if family not in FAMILY_LIBRARY_NAMES:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    data_directory = (
        discover_yosys_data_directory()
    )

    library_directory = (
        data_directory
        / FAMILY_LIBRARY_NAMES[family]
    )

    simulation_library = (
        library_directory / "cells_sim.v"
    )

    blackbox_library = (
        library_directory / "cells_bb.v"
    )

    if not simulation_library.is_file():

        raise FileNotFoundError(
            f"Simulation library missing: "
            f"{simulation_library}"
        )

    return {
        "family": family,

        "library_directory": str(
            library_directory
        ),

        "simulation_library": str(
            simulation_library
        ),

        "blackbox_library": (
            str(blackbox_library)
            if blackbox_library.is_file()
            else None
        )
    }


# ==================================================
# ANALYZE SIMULATION LIBRARY CONTENTS
# ==================================================


def remove_verilog_comments(text):

    text = re.sub(
        r"/\*.*?\*/",
        "",
        text,
        flags=re.DOTALL
    )

    text = re.sub(
        r"//[^\n]*",
        "",
        text
    )

    return text


def read_library_with_includes(
    file_path,
    library_directory,
    visited=None
):

    if visited is None:

        visited = set()

    file_path = Path(file_path).resolve()

    if file_path in visited:

        return ""

    visited.add(file_path)

    if not file_path.is_file():

        raise FileNotFoundError(
            f"Required library file missing: "
            f"{file_path}"
        )

    text = file_path.read_text(
        encoding="utf-8",
        errors="replace"
    )

    text = remove_verilog_comments(text)

    include_pattern = (
        r'`include\s+"([^"]+)"'
    )

    def expand_include(match):

        include_name = match.group(1)

        include_path = (
            file_path.parent / include_name
        )

        if not include_path.is_file():

            include_path = (
                Path(library_directory)
                / include_name
            )

        return read_library_with_includes(
            include_path,
            library_directory,
            visited
        )

    return re.sub(
        include_pattern,
        expand_include,
        text
    )


def extract_library_modules(text):

    modules = {}

    pattern = (
        r"\bmodule\s+"
        r"([a-zA-Z_][a-zA-Z0-9_$]*)"
        r"\b(.*?)\bendmodule\b"
    )

    for match in re.finditer(
        pattern,
        text,
        flags=re.DOTALL
    ):

        name = match.group(1)

        body = match.group(2)

        modules[name] = body

    return modules


def has_functional_behavior(body):

    # Conservative heuristic for identifying
    # behavioral simulation models.

    behavior_patterns = [
        r"\bassign\b",
        r"\balways\b",
        r"\balways_comb\b",
        r"\balways_ff\b",
        r"\balways_latch\b",
        r"\binitial\b",
        r"\bprimitive\b",
        r"\b(?:and|or|xor|nand|nor|xnor|not|buf)"
        r"\s+(?:[a-zA-Z_]\w*\s*)?\("
    ]

    return any(
        re.search(pattern, body)
        for pattern in behavior_patterns
    )


def analyze_simulation_library(library):

    simulation_text = (
        read_library_with_includes(
            library["simulation_library"],
            library["library_directory"]
        )
    )

    simulation_modules = (
        extract_library_modules(
            simulation_text
        )
    )

    functional_models = set()

    unconfirmed_models = set()

    for name, body in simulation_modules.items():

        if has_functional_behavior(body):

            functional_models.add(name)

        else:

            unconfirmed_models.add(name)

    blackbox_models = set()

    if library["blackbox_library"]:

        blackbox_text = (
            read_library_with_includes(
                library["blackbox_library"],
                library["library_directory"]
            )
        )

        blackbox_models = set(
            extract_library_modules(
                blackbox_text
            )
        )
    supplementary_models = {}

    if library["family"] == "ECP5":

        if (
            "GND" not in simulation_modules
            and "GND" not in blackbox_models
        ):

            supplementary_models["GND"] = (
                "module GND(output wire F);\n"
                "    assign F = 1'b0;\n"
                "endmodule\n"
            )

            functional_models.add("GND")

    library["supplementary_models"] = (
        supplementary_models
    )

    return {
        "functional_models": sorted(
            functional_models
        ),

        "unconfirmed_models": sorted(
            unconfirmed_models
        ),

        "blackbox_models": sorted(
            blackbox_models
        ),

        "total_simulation_modules": len(
            simulation_modules
        ) + len(supplementary_models),

        "total_functional_models": len(
            functional_models
        )
    }


# ==================================================
# ANALYZE FPGA NETLIST
# ==================================================


def identify_netlist_top(
    modules,
    expected_top
):

    if expected_top in modules:

        return expected_top

    marked_top_modules = []

    for name, module in modules.items():

        top_attribute = module.get(
            "attributes", {}
        ).get("top")

        if isinstance(top_attribute, str):

            try:

                is_top = int(
                    top_attribute, 2
                ) == 1

            except ValueError:

                is_top = False

        else:

            is_top = top_attribute == 1

        if is_top:

            marked_top_modules.append(name)

    if len(marked_top_modules) == 1:

        return marked_top_modules[0]

    if "top" in modules:

        return "top"

    nonempty_modules = [
        name
        for name, module in modules.items()
        if module.get("cells")
    ]

    if len(nonempty_modules) == 1:

        return nonempty_modules[0]

    raise ValueError(
        "Unable to identify netlist top module."
    )


def is_blackbox_module(module):

    attributes = module.get(
        "attributes", {}
    )

    for key in [
        "blackbox",
        "whitebox"
    ]:

        value = attributes.get(key)

        if isinstance(value, str):

            try:

                if int(value, 2) != 0:

                    return True

            except ValueError:

                if value.lower() == "true":

                    return True

        elif value:

            return True

    return False


def analyze_netlist(
    netlist_path,
    expected_top
):

    netlist = load_json(netlist_path)

    modules = netlist.get(
        "modules", {}
    )

    if not modules:

        raise ValueError(
            "Netlist contains no modules."
        )

    top_module = identify_netlist_top(
        modules,
        expected_top
    )

    primitive_counts = Counter()

    def visit_module(
        module_name,
        active_modules
    ):

        if module_name in active_modules:

            raise ValueError(
                "Recursive module hierarchy detected."
            )

        active_modules = (
            active_modules | {module_name}
        )

        module = modules[module_name]

        for cell in module.get(
            "cells", {}
        ).values():

            cell_type = cell["type"]

            if (
                cell_type in modules
                and not is_blackbox_module(
                    modules[cell_type]
                )
                and modules[cell_type].get(
                    "cells"
                )
            ):

                visit_module(
                    cell_type,
                    active_modules
                )

            else:

                primitive_counts[
                    cell_type
                ] += 1

    visit_module(
        top_module,
        set()
    )

    ports = {}

    for name, port in modules[
        top_module
    ].get("ports", {}).items():

        ports[name] = {
            "direction": port["direction"],

            "width": len(port["bits"]),

            "offset": port.get("offset", 0),

            "upto": port.get("upto", 0),

            "signed": port.get("signed", 0)
        }

    return {
        "netlist_path": str(netlist_path),

        "top_module": top_module,

        "expected_top_module": expected_top,

        "top_module_renamed": (
            top_module != expected_top
        ),

        "primitive_counts": dict(
            primitive_counts
        ),

        "total_primitives": sum(
            primitive_counts.values()
        ),

        "ports": ports
    }


# ==================================================
# PRIMITIVE COMPATIBILITY ANALYSIS
# ==================================================


def evaluate_primitive_compatibility(
    netlist_analysis,
    library_analysis
):

    functional_models = set(
        library_analysis["functional_models"]
    )

    blackbox_models = set(
        library_analysis["blackbox_models"]
    )

    unconfirmed_models = set(
        library_analysis["unconfirmed_models"]
    )

    supported = []

    unsupported = []

    unconfirmed = []

    details = {}

    for primitive in sorted(
        netlist_analysis["primitive_counts"]
    ):

        if primitive in functional_models:

            supported.append(primitive)

            details[primitive] = (
                "FUNCTIONAL_MODEL_DETECTED"
            )

        elif primitive in blackbox_models:

            unsupported.append(primitive)

            details[primitive] = (
                "BLACKBOX_ONLY"
            )

        elif primitive in unconfirmed_models:

            unconfirmed.append(primitive)

            details[primitive] = (
                "FUNCTIONAL_BEHAVIOR_NOT_CONFIRMED"
            )

        else:

            unsupported.append(primitive)

            details[primitive] = (
                "SIMULATION_MODEL_NOT_FOUND"
            )

    if unsupported:

        status = "UNSUPPORTED"

    elif unconfirmed:

        status = "UNCONFIRMED"

    else:

        status = "COMPATIBLE"

    return {
        "compatibility_status": status,

        "supported_primitives": supported,

        "unsupported_primitives": unsupported,

        "unconfirmed_primitives": unconfirmed,

        "primitive_model_details": details
    }


# ==================================================
# NETLIST PORT COMPATIBILITY
# ==================================================


def compare_netlist_ports(
    mapped_analysis,
    routed_analysis
):

    mapped_ports = mapped_analysis["ports"]

    routed_ports = routed_analysis["ports"]

    differences = []

    for name in sorted(
        set(mapped_ports) | set(routed_ports)
    ):

        if name not in mapped_ports:

            differences.append(
                f"Additional routed port: {name}"
            )

        elif name not in routed_ports:

            differences.append(
                f"Missing routed port: {name}"
            )

        elif mapped_ports[name] != routed_ports[name]:

            differences.append(
                f"Port definition mismatch: {name}"
            )

    return {
        "status": (
            "PASSED"
            if not differences
            else "FAILED"
        ),

        "differences": differences
    }


# ==================================================
# JSON-TO-VERILOG CONVERSION
# ==================================================




def convert_netlist_to_verilog(netlist_analysis, directory, family=None):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    netlist_path = Path(netlist_analysis["netlist_path"]).resolve()
    verilog_path = directory / "simulation_netlist.v"
    log_path = directory / "conversion_log.txt"
    top_module = netlist_analysis["top_module"]
    expected_top = netlist_analysis["expected_top_module"]
    for name in (top_module, expected_top):
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_$]*", name):
            raise ValueError(f"Unsupported module name: {name}")
    with tempfile.TemporaryDirectory(prefix="fpga_conv_") as temporary:
        workspace = Path(temporary)
        models = {}
        changes = []
        if family is not None:
            adapted, models, changes = adapt_routed_netlist(load_json(netlist_path), family)
            (workspace / "input.json").write_text(json.dumps(adapted), encoding="utf-8")
            shutil.copy2(workspace / "input.json", directory / "simulation_input.json")
            save_json({"family": family, "changes": changes}, directory / "primitive_compatibility_report.json")
        else:
            shutil.copy2(netlist_path, workspace / "input.json")
        commands = ['read_json "input.json"']
        if top_module != expected_top:
            commands.append(f"rename {top_module} {expected_top}")
        commands.append('write_verilog -noattr "simulation_netlist.v"')
        temporary_log = workspace / "conversion_log.txt"
        try:
            result = run_tool(
                command=["yosys", "-p", "; ".join(commands)],
                log_path=temporary_log,
                tool_name="Netlist Verilog conversion",
                timeout=120,
                cwd=workspace
            )
            raise_tool_error(result, "Netlist Verilog conversion", temporary_log)
            generated = workspace / "simulation_netlist.v"
            if not generated.is_file() or generated.stat().st_size == 0:
                raise RuntimeError("Simulation Verilog netlist was not generated.")
            shutil.copy2(generated, verilog_path)
        finally:
            if temporary_log.is_file():
                shutil.copy2(temporary_log, log_path)
    return {
        "conversion_status": "SUCCESS",
        "verilog_netlist": str(verilog_path),
        "conversion_log": str(log_path),
        "simulation_adapter_models": models,
        "simulation_adapter_changes": changes
    }


# ==================================================
# NETLIST FUNCTIONAL SIMULATION
# ==================================================


def execute_netlist_simulation(
    verilog_netlist,
    testbench,
    testbench_top,
    library,
    directory
):

    directory = Path(directory).resolve()

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    executable = (
        directory / "netlist_simulation.vvp"
    )

    compile_log = directory / "compile_log.txt"

    simulation_log = directory / "simulation_log.txt"

    waveform_files = []

    with tempfile.TemporaryDirectory(
        prefix="fpga_sim_"
    ) as temporary:

        workspace = Path(temporary)

        shutil.copy2(
            verilog_netlist,
            workspace / "simulation_netlist.v"
        )

        shutil.copy2(
            testbench,
            workspace / "testbench.v"
        )

        supplementary = library.get(
            "supplementary_models", {}
        )

        command = [
            "iverilog",
            "-g2012",
            "-s",
            testbench_top,
            "-I",
            library["library_directory"],
            "-o",
            "netlist_simulation.vvp",
            library["simulation_library"]
        ]

        if supplementary:

            model_path = (
                workspace / "supplementary_models.v"
            )

            model_path.write_text(
                "\n".join(supplementary.values()),
                encoding="utf-8"
            )

            command.append(
                "supplementary_models.v"
            )

            shutil.copy2(
                model_path,
                directory / "supplementary_models.v"
            )

        command.extend([
            "simulation_netlist.v",
            "testbench.v"
        ])

        try:

            compile_result = run_tool(
                command=command,
                log_path=workspace / "compile_log.txt",
                tool_name="Netlist simulation compilation",
                timeout=120,
                cwd=workspace
            )

            compile_output = (
                (compile_result.stdout or "")
                + "\n"
                + (compile_result.stderr or "")
            )

            if compile_result.returncode != 0:

                return {
                    "compilation_status": "FAILED",
                    "simulation_status": "NOT_PERFORMED",
                    "verification_status": "UNVERIFIED",
                    "failure_reason": (
                        "Netlist or testbench compilation "
                        "was unsuccessful."
                    ),
                    "compile_log": str(compile_log),
                    "simulation_log": None,
                    "output": compile_output,
                    "waveform_files": []
                }

            simulation_result = run_tool(
                command=[
                    "vvp",
                    "netlist_simulation.vvp"
                ],
                log_path=workspace / "simulation_log.txt",
                tool_name="Netlist functional simulation",
                timeout=120,
                cwd=workspace
            )

            output = simulation_result.stdout or ""

            errors = simulation_result.stderr or ""

            output_lines = [
                line.strip()
                for line in output.splitlines()
            ]

            failure_reason = None

            if "VERIFICATION_STATUS: FAIL" in output_lines:

                verification_status = "FAIL"

                failure_reason = (
                    "Testbench reported incorrect "
                    "netlist behavior."
                )

            elif simulation_result.returncode != 0:

                verification_status = "UNVERIFIED"

                failure_reason = (
                    "Simulation terminated unsuccessfully."
                )

            elif "VERIFICATION_STATUS: PASS" in output_lines:

                verification_status = "PASS"

            else:

                verification_status = "UNVERIFIED"

                failure_reason = (
                    "No explicit functional verification "
                    "marker was produced."
                )

            for path in sorted(workspace.glob("*.vcd")):

                if path.stat().st_size > 0:

                    destination = directory / path.name

                    shutil.copy2(
                        path,
                        destination
                    )

                    waveform_files.append(
                        str(destination)
                    )

            return {
                "compilation_status": "SUCCESS",

                "simulation_status": (
                    "SUCCESS"
                    if simulation_result.returncode == 0
                    else "FAILED"
                ),

                "verification_status": verification_status,

                "failure_reason": failure_reason,

                "returncode": simulation_result.returncode,

                "compile_log": str(compile_log),

                "simulation_log": str(simulation_log),

                "simulation_executable": str(executable),

                "output": output,

                "errors": errors,

                "waveform_files": waveform_files
            }

        finally:

            for filename in (
                "compile_log.txt",
                "simulation_log.txt",
                "netlist_simulation.vvp"
            ):

                source = workspace / filename

                if source.is_file():

                    shutil.copy2(
                        source,
                        directory / filename
                    )


# ==================================================
# VERIFY INDIVIDUAL NETLIST
# ==================================================


def verify_individual_netlist(
    verification_level,
    netlist_analysis,
    library,
    library_analysis,
    testbench,
    testbench_top,
    directory,
    interface_compatible=True,
    rtl_files=None,
    dut_module=None,
    dut_instance=None
):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=False
    )

    if (
        verification_level == "POST_ROUTE_FUNCTIONAL"
        and rtl_files
        and dut_module
        and dut_instance
    ):
        testbench = generate_post_route_testbench(
            testbench,
            testbench_top,
            dut_instance,
            rtl_files,
            dut_module,
            directory
        )

    compatibility = (
        evaluate_primitive_compatibility(
            netlist_analysis,
            library_analysis
        )
    )

    report = {
        "verification_level": verification_level,

        "simulation_type": (
            "ZERO_DELAY_FUNCTIONAL"
        ),

        "netlist_analysis": netlist_analysis,

        "primitive_compatibility": compatibility,

        "conversion_status": "NOT_PERFORMED",

        "compilation_status": "NOT_PERFORMED",

        "simulation_status": "NOT_PERFORMED",

        "verification_status": "UNVERIFIED",

        "failure_reason": None,

        "waveform_files": [],

        "verification_directory": str(directory)
    }


    print("\n" + "-" * 60)

    print(verification_level)

    print("-" * 60)

    print(
        f"Netlist top module: "
        f"{netlist_analysis['top_module']}"
    )

    print("\nHardware primitives:")

    for name, count in netlist_analysis[
        "primitive_counts"
    ].items():

        print(f"  {name}: {count}")

    print(
        "\nPrimitive compatibility: "
        + compatibility["compatibility_status"]
    )

    if compatibility["unsupported_primitives"]:

        report["verification_status"] = (
            "UNSUPPORTED"
        )

        report["failure_reason"] = (
            "Required functional primitive "
            "simulation models are unavailable."
        )

        print("\nUnsupported primitives:")

        for name in compatibility[
            "unsupported_primitives"
        ]:

            print(
                f"  {name}: "
                f"{compatibility['primitive_model_details'][name]}"
            )

    elif compatibility["unconfirmed_primitives"]:

        report["verification_status"] = (
            "UNVERIFIED"
        )

        report["failure_reason"] = (
            "Functional behavior of one or more "
            "primitive models could not be confirmed."
        )

    elif not interface_compatible:

        report["verification_status"] = (
            "UNVERIFIED"
        )

        report["failure_reason"] = (
            "Routed netlist interface differs "
            "from the mapped netlist interface."
        )

    else:

        try:

            conversion = (
                convert_netlist_to_verilog(
                    netlist_analysis,
                    directory,
                    family=library["family"] if verification_level == "POST_ROUTE_FUNCTIONAL" else None
                )
            )

            report.update(conversion)

            simulation_library = deepcopy(library)
            adapter_models = conversion["simulation_adapter_models"]
            existing_models = simulation_library.setdefault("supplementary_models", {})
            known_models = set(library_analysis["functional_models"]) | set(library_analysis["unconfirmed_models"]) | set(library_analysis["blackbox_models"])
            if set(adapter_models) & (known_models | set(existing_models)):
                raise ValueError("Simulation adapter model name collision")
            existing_models.update(adapter_models)

            simulation = (
                execute_netlist_simulation(
                    conversion["verilog_netlist"],
                    testbench,
                    testbench_top,
                    simulation_library,
                    directory
                )
            )

            report.update(simulation)

        except Exception as error:

            report["verification_status"] = (
                "UNVERIFIED"
            )

            report["failure_reason"] = str(error)

            report["error_type"] = (
                type(error).__name__
            )

    if report.get("failure_reason"):

        print(
            "\nReason: "
            + report["failure_reason"]
        )

    if report.get("output"):

        print("\nSimulation output:")

        print(report["output"])

    print(
        "\nVerification status: "
        + report["verification_status"]
    )

    save_json(
        report,
        directory / "netlist_verification_report.json"
    )

    return report


def generate_post_route_testbench(
    testbench, testbench_top, dut_instance, rtl_files, dut_module, workspace
):
    """Adapt positional DUT connections to named connections for routed netlists."""
    if not isinstance(dut_instance, str) or "." in dut_instance:
        return Path(testbench)
    sources = "\n".join(
        Path(path).read_text(encoding="utf-8", errors="replace")
        for path in rtl_files
    )
    sources = re.sub(r"/\*.*?\*/|//[^\n]*", " ", sources, flags=re.S)
    header = re.search(
        rf"\bmodule\s+{re.escape(dut_module)}\b\s*(?:#\s*\(.*?\)\s*)?\((.*?)\)\s*;",
        sources,
        flags=re.S
    )
    if not header:
        return Path(testbench)
    ports = []
    direction = None
    for item in header.group(1).split(","):
        item = re.sub(r"\[[^\]]*\]", " ", item).strip()
        if not item:
            continue
        direction_match = re.search(r"\b(input|output|inout)\b", item)
        if direction_match:
            direction = direction_match.group(1)
            item = item[direction_match.end():]
        if direction is None:
            continue
        identifiers = re.findall(r"[A-Za-z_$][A-Za-z0-9_$]*", item)
        if identifiers:
            ports.append(identifiers[-1])
    if not ports:
        return Path(testbench)
    text = Path(testbench).read_text(encoding="utf-8", errors="replace")
    instance = re.compile(
        rf"(?P<module>\b{re.escape(dut_module)}\b\s*(?:#\s*\(.*?\)\s*)?)"
        rf"(?P<instance>\b{re.escape(dut_instance)}\b\s*)\((?P<connections>[^()]*)\)\s*;",
        flags=re.S
    )
    match = instance.search(text)
    if not match or "." in match.group("connections"):
        return Path(testbench)
    connections = [part.strip() for part in match.group("connections").split(",")]
    if len(connections) != len(ports) or any(part.startswith(".") for part in connections):
        return Path(testbench)
    named = ", ".join(
        f".{name}({signal})" for name, signal in zip(ports, connections)
    )
    text = (
        text[:match.start()] + match.group("module")
        + match.group("instance") + "(" + named + ");"
        + text[match.end():]
    )
    destination = Path(workspace) / "post_route_testbench.v"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8")
    return destination


# ==================================================
# CREATE VERIFICATION DIRECTORY
# ==================================================


def create_verification_directory(report):

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    verification_id = (
        f"POST_IMPLEMENTATION_{timestamp}"
    )

    directory = (
        Path(
            report["reimplementation_directory"]
        )
        / "post_implementation_verification"
        / verification_id
    )

    directory.mkdir(
        parents=True,
        exist_ok=False
    )

    return directory, verification_id


# ==================================================
# OVERALL VERIFICATION STATUS
# ==================================================


def determine_overall_status(
    synthesis_status,
    route_status
):

    if "FAIL" in [
        synthesis_status,
        route_status
    ]:

        return "FAIL"

    if (
        synthesis_status == "PASS"
        and route_status == "PASS"
    ):

        return "PASS"

    if "PASS" in [
        synthesis_status,
        route_status
    ]:

        return "PARTIALLY_VERIFIED"

    if (
        synthesis_status == "UNSUPPORTED"
        and route_status == "UNSUPPORTED"
    ):

        return "UNSUPPORTED"

    return "UNVERIFIED"


# ==================================================
# MAIN POST-IMPLEMENTATION VERIFICATION
# ==================================================


def verify_post_implementation(
    reimplementation_report=None,
    recovery_report=None,
    rtl_report=None
):

    if reimplementation_report is None:

        reimplementation_report = (
            load_latest_reimplementation_report()
        )

    if recovery_report is None:

        recovery_report = (
            load_latest_recovery_report()
        )

    if rtl_report is None:

        rtl_report = (
            load_latest_rtl_verification_report()
        )

    source = reimplementation_report

    handover_valid = (
        validate_reimplementation_handover(
            source,
            recovery_report,
            rtl_report
        )
    )

    report = {
        "project": "FPGA Optimization Platform",

        "stage": "2.10.5",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "exploration_run_id": source[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": source[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": source[
            "selected_candidate_id"
        ],

        "reimplementation_id": source.get(
            "reimplementation_id"
        ),

        "source_reimplementation_generated_at": source[
            "generated_at"
        ],

        "source_verification_generated_at": rtl_report[
            "generated_at"
        ],

        "target": deepcopy(source["target"]),

        "analysis_only": source["analysis_only"],

        "optimisation_objective": source[
            "optimisation_objective"
        ],

        "rtl_verification_status": rtl_report[
            "rtl_verification_status"
        ],

        "reimplementation_status": source[
            "reimplementation_status"
        ],

        "handover_validation_status": (
            "NOT_PERFORMED"
        ),

        "artifact_integrity_status": (
            "NOT_PERFORMED"
        ),

        "library_discovery_status": (
            "NOT_PERFORMED"
        ),

        "post_synthesis_verification_status": (
            "NOT_PERFORMED"
        ),

        "post_route_verification_status": (
            "NOT_PERFORMED"
        ),

        "post_implementation_verification_status": (
            "NOT_STARTED"
        ),

        "post_synthesis_results": None,

        "post_route_results": None,

        "functional_equivalence_established": False,

        "post_route_timing_simulation_performed": False,

        "full_timing_signoff": False,

        "performance_validation_status": (
            "NOT_PERFORMED"
        ),

        "final_acceptance_status": (
            "NOT_PERFORMED"
        ),

        "deployment_ready": False,

        "run_directory": source["run_directory"],

        "limitations": [
            "Primitive model detection is heuristic.",
            "Model detection does not guarantee model correctness.",
            "Black-box declarations are not functional models.",
            "Verification is limited to supplied test cases.",
            "Netlist simulation does not establish formal equivalence.",
            "Parameterized or hierarchical testbenches may require adaptation.",
            "SDF timing simulation is not performed.",
            "Physical hardware validation is not performed."
        ]
    }

    if not handover_valid:

        report["handover_validation_status"] = (
            "BLOCKED"
        )

        report[
            "post_implementation_verification_status"
        ] = "SKIPPED_REIMPLEMENTATION_NOT_VERIFIED"

        return report

    report["handover_validation_status"] = (
        "PASSED"
    )

    artifacts = validate_final_artifacts(source)

    configuration_path = validate_file(
        source["configuration_report"],
        source["reimplementation_directory"]
    )

    configuration = load_json(
        configuration_path
    )

    require_match(
        configuration,
        recovery_report[
            "reimplementation_configuration"
        ],
        "Final configuration"
    )

    implementation_path = validate_file(
        source["implementation_report"],
        source["reimplementation_directory"]
    )

    implementation_report = load_json(
        implementation_path
    )

    validate_implementation_report(
        configuration,
        implementation_report
    )

    require_match(
        Path(
            implementation_report[
                "synthesis_results"
            ]["mapped_netlist"]
        ).resolve(),

        Path(
            artifacts["mapped_netlist"]
        ).resolve(),

        "Final mapped netlist path"
    )

    require_match(
        Path(
            implementation_report[
                "implementation_results"
            ]["routed_netlist"]
        ).resolve(),

        Path(
            artifacts["routed_netlist"]
        ).resolve(),

        "Final routed netlist path"
    )

    report["artifact_integrity_status"] = (
        "PASSED"
    )

    directory, verification_id = (
        create_verification_directory(source)
    )

    report["post_implementation_verification_id"] = (
        verification_id
    )

    report["verification_directory"] = str(
        directory
    )

    family = source["target"]["family"]

    top_module = configuration[
        "design"
    ]["top_module"]

    original_testbench = (
        validate_file_integrity(
            rtl_report["testbench"]
        )
    )

    testbench = (
        directory
        / Path(original_testbench).name
    )

    shutil.copy2(
        original_testbench,
        testbench
    )

    report["testbench"] = create_file_record(
        testbench
    )

    report["testbench_top"] = rtl_report[
        "testbench_top"
    ]

    report["effective_parameters"] = deepcopy(
        rtl_report["effective_parameters"]
    )

    try:

        library = discover_simulation_library(
            family
        )

        library_analysis = (
            analyze_simulation_library(
                library
            )
        )

        report["simulation_library"] = library

        report["library_analysis"] = (
            library_analysis
        )

        report["library_discovery_status"] = (
            "SUCCESS"
        )

        save_json(
            library_analysis,
            directory / "simulation_library_report.json"
        )

    except Exception as error:

        report["library_discovery_status"] = (
            "FAILED"
        )

        report[
            "post_implementation_verification_status"
        ] = "UNVERIFIED"

        report["failure_reason"] = str(error)

        save_json(
            report,
            directory
            / "post_implementation_verification_report.json"
        )

        return report

    mapped_analysis = analyze_netlist(
        artifacts["mapped_netlist"],
        top_module
    )

    routed_analysis = analyze_netlist(
        artifacts["routed_netlist"],
        top_module
    )

    interface_comparison = (
        compare_netlist_ports(
            mapped_analysis,
            routed_analysis
        )
    )

    report["netlist_interface_comparison"] = (
        interface_comparison
    )

    synthesis_results = (
        verify_individual_netlist(
            "POST_SYNTHESIS_FUNCTIONAL",

            mapped_analysis,

            library,

            library_analysis,

            testbench,

            rtl_report["testbench_top"],

            directory / "post_synthesis"
        )
    )

    route_results = (
        verify_individual_netlist(
            "POST_ROUTE_FUNCTIONAL",

            routed_analysis,

            library,

            library_analysis,

            testbench,

            rtl_report["testbench_top"],

            directory / "post_route",

            interface_compatible=(
                interface_comparison["status"]
                == "PASSED"
            ),
            rtl_files=recovery_report.get("reimplementation_configuration", {}).get("design", {}).get("rtl_files", []),
            dut_module=recovery_report.get("reimplementation_configuration", {}).get("design", {}).get("top_module"),
            dut_instance=rtl_report.get("dut_instance")
        )
    )

    report["post_synthesis_results"] = (
        synthesis_results
    )

    report["post_route_results"] = (
        route_results
    )

    synthesis_status = synthesis_results[
        "verification_status"
    ]

    route_status = route_results[
        "verification_status"
    ]

    report["post_synthesis_verification_status"] = (
        synthesis_status
    )

    report["post_route_verification_status"] = (
        route_status
    )

    report[
        "post_implementation_verification_status"
    ] = determine_overall_status(
        synthesis_status,
        route_status
    )

    report["unsupported_primitives"] = sorted(
        set(
            synthesis_results[
                "primitive_compatibility"
            ]["unsupported_primitives"]
        )
        |
        set(
            route_results[
                "primitive_compatibility"
            ]["unsupported_primitives"]
        )
    )

    # Recheck preserved artifacts after verification.

    validate_final_artifacts(source)

    report["completed_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    save_json(
        report,
        directory
        / "post_implementation_verification_report.json"
    )

    return report


# ==================================================
# PRINT VERIFICATION SUMMARY
# ==================================================


def print_post_implementation_report(report):

    print("\n" + "=" * 60)

    print(
        "STAGE 2.10.5: "
        "POST-IMPLEMENTATION VERIFICATION"
    )

    print("=" * 60)

    fields = {
        "Selected configuration": (
            "selected_candidate_id"
        ),

        "RTL functional verification": (
            "rtl_verification_status"
        ),

        "Final reimplementation": (
            "reimplementation_status"
        ),

        "Handover validation": (
            "handover_validation_status"
        ),

        "Artifact integrity": (
            "artifact_integrity_status"
        ),

        "Library discovery": (
            "library_discovery_status"
        ),

        "Post-synthesis verification": (
            "post_synthesis_verification_status"
        ),

        "Post-route verification": (
            "post_route_verification_status"
        ),

        "Post-implementation verification": (
            "post_implementation_verification_status"
        ),

        "Functional equivalence established": (
            "functional_equivalence_established"
        ),

        "Post-route timing simulation": (
            "post_route_timing_simulation_performed"
        ),

        "Final acceptance": (
            "final_acceptance_status"
        ),

        "Deployment ready": (
            "deployment_ready"
        )
    }

    for label, key in fields.items():

        print(
            f"{label}: {report[key]}"
        )

    unsupported = report.get(
        "unsupported_primitives", []
    )

    if unsupported:

        print("\nUnsupported primitives:")

        for primitive in unsupported:

            print(f"  {primitive}")

    if report.get("failure_reason"):

        print(
            "\nReason: "
            + report["failure_reason"]
        )

    if report.get("verification_directory"):

        print(
            "\nVerification directory: "
            + report["verification_directory"]
        )


# ==================================================
# SAVE VERIFICATION REPORT
# ==================================================


def save_post_implementation_report(report):

    run_directory = get_run_directory(report)

    report_path = save_json(
        report,
        run_directory
        / "post_implementation_verification_report.json"
    )

    pointer = {
        "exploration_run_id": report[
            "exploration_run_id"
        ],

        "baseline_snapshot_id": report[
            "baseline_snapshot_id"
        ],

        "selected_candidate_id": report[
            "selected_candidate_id"
        ],

        "reimplementation_id": report.get(
            "reimplementation_id"
        ),

        "post_implementation_verification_id": (
            report.get(
                "post_implementation_verification_id"
            )
        ),

        "report_path": report_path,

        "post_synthesis_verification_status": report[
            "post_synthesis_verification_status"
        ],

        "post_route_verification_status": report[
            "post_route_verification_status"
        ],

        "post_implementation_verification_status": report[
            "post_implementation_verification_status"
        ]
    }

    save_json(
        pointer,
        EXPLORATION_DIR
        / "latest_post_implementation_verification.json"
    )

    print(
        f"\nVerification report saved: {report_path}"
    )

    return report_path


# ==================================================
# STANDALONE EXECUTION
# ==================================================


if __name__ == "__main__":

    pointer_path = (
        EXPLORATION_DIR
        / "latest_post_implementation_verification.json"
    )

    try:

        pointer_path.unlink(missing_ok=True)

        report = verify_post_implementation()

        print_post_implementation_report(
            report
        )

        save_post_implementation_report(
            report
        )

    except KeyboardInterrupt:

        print(
            "\nPost-implementation "
            "verification cancelled."
        )

        raise SystemExit(130)

    except Exception as error:

        print(
            "\nPost-implementation "
            f"verification failed: {error}"
        )

        raise SystemExit(1)
