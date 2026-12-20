# Intelligent FPGA Design Analysis and Optimisation Platform

A local engineering platform for analysing Verilog and SystemVerilog designs, implementing them on supported Lattice FPGAs, exploring configuration trade-offs, verifying configurations and producing traceable reports and artifacts.

This is a final-year Electronics and Communication Engineering project. It wraps established EDA tools with RTL intake, analysis, configuration management, execution, report validation and a Flask GUI. It is not a general-purpose AI RTL generator.

## Project status

Stages 1, 2 and 3 (including system integration and GUI) are implemented. Stage 3.7 validation and Stage 3.8 release preparation completed on 20 December 2026, and the initial release was published to GitHub. Stage 3.9 adds embedded artifact visualizations and a verified nextpnr placement view; this focused enhancement remains local and unpublished. See [PROJECT_HANDOVER.md](PROJECT_HANDOVER.md) for detailed history. The local Stage 3.7 evidence is recorded in `outputs/stage37_validation_report.json` (the `outputs/` directory is intentionally excluded from source releases).

## Capabilities

- Read one or more Verilog/SystemVerilog source files and identify or accept an explicit top module.
- Run generic synthesis, inspect hierarchy and netlists, and report structural metrics such as logic depth, paths, fanout and clock domains.
- Optionally simulate a supplied testbench with Icarus Verilog and preserve waveforms.
- Map RTL for a supported FPGA, run placement and routing, and report tool-derived timing, resource and primitive data.
- Explore supported device and parameter configurations, compare candidates, and generate explainable recommendations. Exploration does not rewrite arbitrary RTL.
- Verify selected configurations with functional simulation and available post-synthesis or post-route checks.
- Assess bitstream eligibility and, when the existing authorization checks pass, generate experimental device bitstreams.
- Produce JSON, HTML, CSV and ZIP reports, architecture diagrams, performance views, waveforms and indexed downloads.
- Run through the existing interactive command-line workflow or a local Flask browser interface.

The built-in GUI sample library contains Binary Counter, ALU, FSM Controller, Pipelined Adder, Parameterized Multiplier, Synchronous FIFO, FIR Filter and Hierarchical Design examples.

## Architecture

```text
RTL and optional testbench / constraints
                    |
                    v
        Intake and RTL analysis
                    |
                    v
       Generic synthesis / simulation
                    |
                    v
 FPGA mapping, placement and routing
                    |
                    v
 Configuration exploration and verification
                    |
                    v
 Eligibility assessment and final reports
                    |
                    v
 Visualization, downloads and eligible bitstream
```

Core packages are `rtl/`, `analysis/`, `config/`, `implementation/`, `optimization/`, `verification/`, `finalization/`, `visualization/` and `gui/`. `main.py` is the CLI entry point; `app.py` starts the web interface. The GUI reuses the same backend pipeline as the CLI.

## Supported FPGA devices

The registry contains 13 Lattice models:

| Family | Models | Physical constraints | Implementation / bitstream formats |
|---|---|---|---|
| iCE40 | LP384, LP1K, LP4K, LP8K, HX1K, HX4K, HX8K, UP3K, UP5K | PCF | ASC / BIN (`icepack`) |
| ECP5 | LFE5U-12F, LFE5U-25F, LFE5U-45F, LFE5U-85F | LPF | CONFIG / BIT (`ecppack`) |

Yosys and nextpnr family-specific flows use device capabilities from `config/fpga_devices.json`. Device support does not guarantee support for every package, speed grade, primitive or board. AMD/Xilinx and Intel/Altera are outside scope.

## Technology stack and dependencies

| Component | Role |
|---|---|
| Python 3.13 | CLI, Flask server and orchestration |
| Flask | Local web application and API |
| Yosys | RTL processing, synthesis and FPGA mapping |
| Icarus Verilog / VVP | Functional simulation |
| nextpnr-ice40 / nextpnr-ecp5 | Placement, routing and implementation reports |
| icepack / ecppack | Conditional experimental bitstream generation |
| Graphviz `dot` and Python `graphviz` | Architecture diagrams |
| Plotly | Interactive report visualizations |
| HTML, CSS, JavaScript | Browser interface |

Python requirements are pinned in [`requirements.txt`](requirements.txt). EDA executables and Graphviz `dot` are system tools and are not installed by pip.

## Windows 11 installation

### 1. Get the source and Python

Install Python 3.13 (including the Python launcher) and Git, then clone or unpack the project. From PowerShell:

```powershell
git clone https://github.com/REX-17/FPGA_Optimization_Platform.git
Set-Location FPGA_Optimization_Platform
py -3.13 --version
```

If Python is installed in a nonstandard location, set `FPGA_PYTHON_EXE` to that interpreter's full path. The setup and launch scripts also prefer the project's `.venv` when present.

### 2. Install OSS CAD Suite and Graphviz

Install the Windows OSS CAD Suite from the [official YosysHQ distribution](https://github.com/YosysHQ/oss-cad-suite-build) and install Graphviz for Windows from [graphviz.org](https://graphviz.org/download/). Both installations may be in user-selected directories.

Set `OSS_CAD_SUITE_HOME` to the extracted directory that contains `environment.bat`, for example in PowerShell:

```powershell
$env:OSS_CAD_SUITE_HOME = 'D:\Tools\oss-cad-suite'
```

The exact path is machine-specific. You can instead pass the suite directory to `setup_windows.bat` or `run_gui.bat`. Graphviz `dot.exe` must be on `PATH`; verify with `dot -V`.

### 3. Install Python dependencies

From Command Prompt, run:

```bat
setup_windows.bat "D:\Tools\oss-cad-suite"
```

Replace the example with the directory containing `environment.bat`. The setup creates `.venv`, installs the pinned Python dependencies, activates the suite for tool checks, and checks for Graphviz and the required EDA executables. To use environment variables instead, set `OSS_CAD_SUITE_HOME` and run `setup_windows.bat` without an argument.

For a manual setup:

```bat
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 4. Verify the toolchain

```bat
run_gui.bat --check "D:\Tools\oss-cad-suite"
```

The check reports Python packages, Graphviz and required EDA executables. For an individual tool check, activate OSS CAD Suite in Command Prompt:

```bat
call "D:\Tools\oss-cad-suite\environment.bat"
yosys -V
iverilog -V
vvp -V
nextpnr-ice40 --version
nextpnr-ecp5 --version
icepack -h
ecppack -h
dot -V
```

Tool help commands can return a nonzero status while still printing usage; the setup script checks executable discovery rather than relying on help exit codes.

## Running the platform

### GUI

```bat
run_gui.bat "D:\Tools\oss-cad-suite"
```

Alternatively set `OSS_CAD_SUITE_HOME` and run `run_gui.bat`. The server binds to `127.0.0.1:5000`; open <http://127.0.0.1:5000/>. Stop the server with Ctrl+C in the console. The launcher uses the project `.venv`, then `FPGA_PYTHON_EXE`, then `py -3.13`.

### CLI

Keep the terminal-based workflow available by activating the suite and invoking the existing entry point:

```bat
call "D:\Tools\oss-cad-suite\environment.bat"
.venv\Scripts\python.exe main.py
```

If no virtual environment was created, use `py -3.13 main.py` after installing requirements into the selected interpreter. The CLI guides the user through input selection, analysis, configuration, implementation, optional exploration and verification, then reports results. Multiple RTL files can be supplied using comma-separated paths when prompted, for example `tests/sv_alu.sv,tests/sv_top.sv`.

## Input configuration

### CLI

Provide Verilog/SystemVerilog RTL paths, choose the top module (or use supported detection), and configure the target family/device and implementation options when prompted. A testbench enables functional simulation. Physical constraints are optional; without them, the run is analysis-only for deployment purposes.

### GUI

The Workspace supports built-in samples and uploaded RTL. Upload all source files for a hierarchical design and specify the top module. A testbench is optional. Select an FPGA family/device, target frequency and optimisation objective. Optional settings include parameter overrides/ranges, resource limits and a family-appropriate constraint file. Advanced settings include supported mapping, placement and exploration options. The GUI validates configuration before submission and keeps input, logs and outputs isolated by run ID.

Use PCF constraints for iCE40 and LPF constraints for ECP5. Constraint presence alone does not authorize a bitstream: successful implementation, verification and deployment eligibility criteria must also be satisfied. Automatic FPGA programming is not provided.

## Outputs and run organization

The CLI writes reports and implementation artifacts under `outputs/`. GUI runs are isolated under `outputs/gui_runs/<run_id>/`, with submitted inputs, configuration, logs, backend reports, visualizations and exports kept under that run. These directories are for traceability and isolation; they are not a security sandbox.

Depending on enabled stages, outputs include:

- RTL and synthesized netlists, structural analysis, logs and simulation results/waveforms.
- FPGA-specific mapped/routed netlists, configuration, timing/resource reports and candidate comparisons.
- Verification, handover, deployment eligibility and consolidated final reports.
- HTML/JSON reports, CSV metrics, ZIP packages, architecture SVGs, interactive Plotly visualizations and functional waveforms.
- `.bit` or `.bin` files only when the existing authorization checks permit experimental generation.

The GUI Results page displays available report data without inventing missing metrics. Downloads are limited to artifacts indexed for that run. Generated outputs are excluded from source control by `.gitignore` and are not part of a source release.

## Validation evidence

The current consolidated Stage 3.7 report records:

| Validation | Result |
|---|---:|
| Stage 3.6 Batch 3 expected outcomes | 6/6 |
| Workspace GUI regression | 14/14 |
| GUI execution infrastructure | 15/15 |
| CLI pipeline regression, both FPGA families | 5/5 |
| Genuine constrained deployment integration | 4/4 |
| Genuine eligible bitstream and safety regression | 10/10 |
| Uploaded two-file constrained GUI integration | 2/2 |
| Handover regression | 10/10 |
| Native Chrome visual review | Workspace, Results, Downloads passed |

See [`outputs/stage37_validation_report.json`](outputs/stage37_validation_report.json) and `outputs/stage36_validation_summary.json`. The recorded evidence combines genuine toolchain execution with software regression tests; it is not a hardware certification. A first ECP5 `ecppack` attempt returned Windows code `3221226356`; the same-workspace retry and full bitstream suite passed. This intermittent failure remains a known toolchain risk.

## Release contents and repository organization

The active built-in sample library is `samples/` and is used by the GUI. The older `fpga_sample_rtl/` tree and top-level `fpga_sample_rtl.zip` overlap with those sample files; they are retained in the working repository pending an approved cleanup and marked `export-ignore` in `.gitattributes` so release archives can omit them. `project_structure.txt` is a generated inventory, not an application dependency, and is also omitted from source archives. Do not remove these assets without approval.

Keep the release source to application packages, `samples/`, `tests/`, templates/static files, entry points, `README.md`, `PROJECT_HANDOVER.md`, `requirements.txt`, `.gitignore` and setup/launch scripts. Exclude `.git/`, `outputs/`, Python caches, local virtual environments, logs, temporary files, local environment files and credentials. The existing `.gitignore` enforces these exclusions for Git; do not bundle user-generated outputs when preparing a manual archive.

## Limitations and safety

### Stage 3.9 visualizations

The Results Dashboard embeds report-indexed RTL and implementation architecture SVGs and generated performance/waveform views where the run produced them. The FPGA Device View displays occupied BEL coordinates parsed from an integrity-checked nextpnr routed netlist, alongside resource capacity and occupancy reported by the implementation pipeline. It does not invent unused device sites or route traces. Physical routing overlays are unavailable unless validated routing coordinates are provided by the tool output. Interactive plots are isolated in sandboxed frames; SVG files are rendered as images. A device view is explicitly marked unavailable when verified placement coordinates or report data are missing.

- Only the 13 listed Lattice ECP5/iCE40 models are registered. Other vendors, boards and device variants are unsupported.
- RTL support is bounded by Yosys and Icarus Verilog language and primitive support. Arbitrary RTL rewriting and architecture generation are not performed.
- Functional simulation covers the supplied testbench and exercised cases; it does not establish formal equivalence or exhaustive correctness.
- Software implementation timing/resource reports are estimates from tool output. They do not establish full timing signoff or physical device measurements.
- No physical FPGA board programming, electrical compatibility assessment or hardware validation has been performed.
- Runs without physical constraints are analysis-only and do not receive bitstreams. Constraint-based runs remain subject to deployment eligibility and authorization checks.
- Generated bitstreams are experimental artifacts, not evidence of board readiness. `deployment_ready` and `automatic_deployment_allowed` remain false under the validated software-only scope. Automatic programming/deployment is outside this project.
- `ecppack` showed one intermittent process crash during validation; retry passed. Investigate a repeated failure against its preserved tool log and input configuration.
- Flask's built-in server is intended for local development. Do not expose it publicly without a separate security review.
- Run directories provide output isolation and traceability, not a security sandbox. Execution state is process-local and does not promise recovery after a server restart.

## Render deployment (public sample-only mode)

The repository includes `Dockerfile` and `render.yaml` for a free Render Web Service. In Render, create a **Blueprint Instance** from this repository and review the generated service before creation. The blueprint builds Linux Python 3.13, Graphviz and the SHA-256-pinned Linux OSS CAD Suite. It sets the health check to `/api/health`; Render supplies `PORT` automatically.

The public service enables `FPGA_PUBLIC_MODE=true`: only registered built-in samples are accepted, and all RTL, testbench and constraint uploads are rejected by the server. The queue allows one waiting run, active worker capacity is one, and each backend run has a 300-second limit. The container also applies process and per-file size limits. Run data is temporary and may be lost when Render restarts or redeploys the service. Do not turn off public mode or expose uploaded-design execution without adding a real OS/container sandbox, network isolation and stronger storage quotas. Local Windows mode leaves this restriction disabled and retains the existing upload workflow.

## License and release

No project license has been declared in this repository. Do not assume permission to redistribute the project or bundled assets until licensing is reviewed. GitHub commit/push and publication of a final release require explicit approval.
