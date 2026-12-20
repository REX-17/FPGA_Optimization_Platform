# Intelligent FPGA Design Analysis and Optimisation Platform — Project Handover

> Historical validation results in this document are user-reported development history. They have not been independently rerun or verified during creation of this handover.

# 1. Project Identity

**Title:** Intelligent FPGA Design Analysis and Optimisation Platform

**Domain:** Electronics and Communication Engineering, FPGA, RTL design, VLSI, EDA, digital hardware architecture and functional verification.

**Project type:** Software-based engineering platform developed as a final-year B.Tech project.

# 2. Project Objective

Develop an integrated software platform that accepts Verilog/SystemVerilog RTL designs and performs:

- RTL parsing and structural analysis.
- Generic synthesis.
- Functional simulation.
- Hardware architecture analysis.
- FPGA-specific synthesis and technology mapping.
- Placement and routing.
- Timing and resource analysis.
- Configuration exploration.
- Performance and resource trade-off evaluation.
- Configuration recommendation.
- Post-implementation functional verification.
- Deployment eligibility assessment.
- Conditional bitstream generation.
- Consolidated reporting.
- Architecture, performance and waveform visualization.
- Downloadable engineering artifacts.

The platform should help engineers understand and evaluate their designs rather than merely provide a wrapper around FPGA synthesis tools.

The platform does not automatically rewrite arbitrary RTL or generate application-specific FPGA programming logic.

# 3. Overall Development Architecture

The project is divided into three major stages.

## Stage 1 — RTL Intake and Structural Analysis

Accept RTL files, identify the design hierarchy, perform generic synthesis, analyse the hardware architecture and optionally perform functional simulation.

## Stage 2 — FPGA Implementation and Optimisation

Map the design to a selected FPGA device, evaluate implementation metrics, explore supported configurations, compare alternatives and recommend an appropriate configuration.

## Stage 3 — Finalization and User Interface

Validate the selected configuration, assess bitstream eligibility, generate final engineering artifacts, provide visualizations and integrate the entire workflow through a browser-based GUI.

# 4. Development Environment

Operating system: Windows 11.

Development environment: VS Code.

Programming languages:

- Python 3.13.
- Verilog and SystemVerilog.
- HTML.
- CSS.
- JavaScript.

Framework: Flask.

External tools:

- Yosys.
- Icarus Verilog.
- VVP.
- nextpnr-ice40.
- nextpnr-ecp5.
- icepack.
- ecppack.
- Graphviz.
- Plotly.

OSS CAD Suite activation:

```bat
call "%OSS_CAD_SUITE_HOME%\environment.bat"
```

Python executable (use explicitly for all project commands):

```text
%LOCALAPPDATA%\Programs\Python\Python313\python.exe
```

Use this interpreter explicitly for all application and validation commands.
Do not rely on the shell's default `python` command, which may select another
installation. The validated Flask version in this environment is 3.1.2.

Node.js and npm were subsequently installed to enable Codex CLI. They are not required application runtime dependencies unless explicitly introduced later.

GitHub repository:

https://github.com/REX-17/FPGA_Optimization_Platform.git

Local checkpoint before Codex development:

`b5958b19a09fc28c95abe9e6ac9dfe65699fea75`

Checkpoint message:

`Checkpoint: Stage 3 GUI execution infrastructure before Codex transition`

The checkpoint remains local and has not been pushed.

# 5. Supported FPGA Devices

The platform currently supports two Lattice FPGA families and 13 device models.

## iCE40

- LP384
- LP1K
- LP4K
- LP8K
- HX1K
- HX4K
- HX8K
- UP3K
- UP5K

Toolchain:

- Yosys synth_ice40.
- nextpnr-ice40.
- icepack.
- PCF physical constraints.
- ASC implementation configuration.
- BIN bitstream.

## ECP5

- LFE5U-12F
- LFE5U-25F
- LFE5U-45F
- LFE5U-85F

Toolchain:

- Yosys synth_ecp5.
- nextpnr-ecp5.
- ecppack.
- LPF physical constraints.
- CONFIG implementation configuration.
- BIT bitstream.

Device-specific capabilities must be retrieved from the existing device registry.

Important capability field names:

- `dsp_supported`
- `bram_supported`
- `device_flag`
- `validated`

Do not substitute assumed names such as `supports_dsp` or `supports_bram`.

AMD Xilinx and Intel Altera support may be considered in future extensions but is outside the current implementation scope.

# 6. Major Project Directories

- `rtl/` — RTL processing and synthesis.
- `analysis/` — Structural and hardware analysis.
- `config/` — FPGA device registry and configuration handling.
- `implementation/` — FPGA implementation and bitstream-related functionality.
- `optimization/` — Configuration exploration, comparison and recommendations.
- `verification/` — Functional and post-implementation verification.
- `finalization/` — Handover, deployment assessment, reporting and exports.
- `visualization/` — Architecture, performance and waveform visualization.
- `gui/` — Flask routes, configuration validation, session management and execution control.
- `templates/` — HTML templates.
- `static/` — CSS and JavaScript.
- `samples/` — Integrated sample design library.
- `tests/` — Automated validation scripts and RTL test fixtures.
- `outputs/` — Generated artifacts and execution results.

Root entry points:

- `main.py` — Existing backend and terminal-based pipeline.
- `app.py` — Flask application.

Other existing files include `input_handler.py`, `error_handler.py`, `report_generator.py`, `pin_probe.py` and `requirements.txt`.

The `fpga_sample_rtl/` directory contains overlapping sample assets. Its long-term necessity remains uncertain. Do not delete it without approval.

The actual repository is authoritative for exact filenames, function signatures and module dependencies.

# 7. Stage 1 — Completed

Stage 1 established the RTL intake and structural analysis pipeline.

Implemented capabilities include:

- Multiple RTL file intake.
- Top module selection.
- RTL parsing and elaboration.
- Generic Yosys synthesis.
- Synthesized netlist generation.
- Structural analysis.
- Logic depth analysis.
- Path extraction.
- Fanout analysis.
- Clock domain analysis.
- Optional Icarus Verilog functional simulation.
- VCD waveform generation.
- Consolidated RTL and synthesized netlist reporting.
- Error handling.

Yosys and Icarus Verilog connectivity were successfully tested.

Functional simulation and VCD generation were confirmed.

Stage 1 was completed and previously pushed to GitHub.

Do not rebuild Stage 1 unnecessarily.

# 8. Stage 2 — Completed

Stage 2 established FPGA-specific implementation and configuration optimisation.

Implemented capabilities include:

- FPGA family and device selection.
- Device registry integration.
- Device-specific synthesis.
- Technology mapping.
- Placement and routing.
- Timing analysis.
- Resource utilization analysis.
- Target frequency configuration.
- Resource utilization limits.
- Optional RTL parameter overrides.
- Authorized parameter exploration ranges.
- Configuration exploration.
- Baseline configuration evaluation.
- Candidate configuration comparison.
- Performance, area and balanced optimisation objectives.
- Configuration recommendation.
- Functional verification of selected configurations.
- Post-implementation verification.
- Consolidated Stage 2 reporting.

The optimisation approach is configuration-driven and rule-based. Do not claim arbitrary RTL rewriting or AI-generated hardware optimisation.

Stage 2 was completed and previously pushed to GitHub.

Historical Stage 2 verification included baseline and final verification checks for representative iCE40 and ECP5 configurations.

# 9. Stage 3.1 — Configuration Handover

**Status: Completed (historical status).**

Purpose: Transfer the accepted Stage 2 configuration and associated verification results into Stage 3.

Major module: `finalization/handover_manager.py`

Responsibilities include:

- Retrieve Stage 2 reports.
- Extract configuration handover data.
- Classify handover eligibility.
- Preserve design and configuration identity.
- Generate and save handover reports.
- Validate consistency.

Historical validation: 10/10 tests passed (user-reported).

# 10. Stage 3.2 — Deployment Eligibility Assessment

**Status: Completed (historical status).**

Major module: `finalization/deployment_assessor.py`

Assessment categories include:

- Configuration acceptance.
- Device compatibility.
- Physical constraints.
- Functional verification.
- Timing.
- Resource utilization.
- Implementation artifacts.
- Toolchain availability.

The deployment assessor determines whether experimental bitstream generation is authorized.

Bitstream eligibility is not equivalent to physical deployment readiness.

Formal equivalence, board-level validation, electrical compatibility and actual hardware validation remain outside the established verification scope.

Historical validation included a final integration regression of 4/4 passed (user-reported).

# 11. Stage 3.3 — Conditional Bitstream Generation

**Status: Completed (historical status).**

Major module: `implementation/bitstream_generator.py`

Responsibilities include:

- Validate generation authorization.
- Retrieve accepted implementation configuration.
- Resolve the appropriate bitstream generation tool.
- Generate experimental bitstreams.
- Validate generated artifact integrity.
- Generate bitstream reports.

Historical genuine bitstream generation was reported for:

- ECP5 LFE5U-45F using `ecppack`.
- iCE40 HX8K using `icepack`.

Historical validation: 10/10 tests passed (user-reported).

Generated bitstreams were classified as experimental only.

Automatic deployment remains prohibited.

# 12. Stage 3.4 — Final Reporting and Exports

**Status: Completed (historical status).**

Major modules:

- `finalization/final_report.py`
- `finalization/export_manager.py`

The final reporting system consolidates available reports from the earlier stages.

Report scopes include:

- `RTL_ANALYSIS_ONLY`
- `FPGA_IMPLEMENTATION_REPORT`
- `BITSTREAM_GENERATED`

The system supports:

- Consolidated JSON reports.
- HTML reports.
- CSV metrics.
- ZIP artifact packages.
- Artifact manifests.
- Hash-based integrity validation.
- Source report consistency checks.

Reports are stored in uniquely identified directories with latest-report pointers.

Historical validation: 10/10 tests passed (user-reported).

# 13. Stage 3.5 — Visualization

**Status: Completed (historical status).**

Major directory: `visualization/`

Implemented capabilities include:

- Hardware architecture visualization.
- Graphviz-based netlist diagrams.
- Performance and resource comparison plots.
- Functional waveform visualization.
- Plotly-based interactive HTML visualizations.
- Visualization dashboards.
- Artifact manifests.
- Visualization ZIP packages.
- Integrity and consistency verification.

Large hardware designs use summarized representations rather than unrestricted graph generation.

Waveforms represent functional simulation, not physical timing measurements.

Historical validation: 12/12 tests passed (user-reported).

# 14. Stage 3.6 — Graphical User Interface

The GUI is implemented using Flask, HTML, CSS and JavaScript.

The design philosophy is:

> Simple by default, advanced when needed.

Planned interface pages:

- Workspace.
- Run Progress.
- Results Dashboard.
- Downloads.
- Configuration Guide.

The GUI must reuse the existing backend rather than introduce an independent FPGA processing implementation.

# 15. Stage 3.6.1 — GUI Architecture

**Status: Completed (historical status).**

Established the Flask-based local application architecture, frontend/backend separation and GUI development roadmap.

The application is intended to run locally.

Do not expose it publicly without a separate security review.

# 16. Stage 3.6.2 — Built-in Sample Library

**Status: Completed (historical status).**

Eight integrated sample designs:

- Binary Counter.
- ALU.
- FSM Controller.
- Pipelined Adder.
- Parameterized Multiplier.
- Synchronous FIFO.
- FIR Filter.
- Hierarchical Design.

The library contains ten RTL files and eight testbenches.

Sample metadata includes:

- Design identity.
- Description.
- Difficulty.
- Learning objectives.
- RTL file locations.
- Testbench location.
- Top module.
- Testbench top module.
- Recommended FPGA settings.
- Parameter defaults.

Sample selection automatically populates relevant design and configuration fields.

Built-in samples and uploaded designs must use the same execution pipeline.

Historical validation: 12/12 tests passed (user-reported).

# 17. Stage 3.6.3 — Workspace Interface

**Status: Completed (historical status).**

Implemented:

## Design Input

- Multiple RTL file upload.
- Built-in sample selection.
- Top module configuration.
- Optional testbench.
- Testbench top module configuration.

## Basic FPGA Settings

- FPGA family selection.
- Dependent device selection.
- Target frequency.
- Performance, Area or Balanced objective.

## Optional Settings

- RTL parameter overrides.
- Authorized parameter exploration ranges.
- Resource utilization limits.
- Optional physical constraint file.

## Advanced Settings

- Package selection.
- Speed grade where supported.
- DSP mapping.
- BRAM mapping.
- Synthesis strategy.
- Placement and routing effort.
- Exploration strategy.
- Maximum iterations.
- Placement seed.

## Execution Settings

- Functional verification.
- Design exploration.
- Configuration validation.
- Run Analysis activation.

Additional functionality:

- Configuration Guide.
- Light and dark themes.
- Dynamic configuration summary.
- Device capability-dependent inputs.
- Configuration validation and warning messages.

Historical automated workspace validation: 14/14 tests passed (user-reported).

Browser workspace checks were also confirmed by the user.

# 18. Stage 3.6.4 — Execution and Progress System

**Implementation status: Completed (historical status). Final validation status: In progress.**

## 3.6.4.1 — Session Management

Major module: `gui/session_manager.py`

Each execution receives a unique run ID.

Session lifecycle:

`CREATED → READY → QUEUED → RUNNING → COMPLETED or FAILED`

Sessions preserve:

- Run identity.
- Status.
- Progress.
- Current stage.
- Timestamps.
- Error information.
- Execution history.
- Design and target summaries.
- Safety restrictions.

Session JSON is written atomically.

Run IDs and paths are validated.

## 3.6.4.2 — Input Management

Major module: `gui/input_manager.py`

Responsibilities:

- Validate uploaded filenames.
- Store actual uploaded RTL files.
- Copy built-in sample files.
- Store optional testbenches and constraints.
- Verify file metadata.
- Calculate SHA-256 hashes.
- Generate input manifests.
- Create run configuration files.
- Prepare sessions for execution.

Maximum configured upload size is 50 MB. Multipart request overhead reduces the usable file payload slightly.

## 3.6.4.3 — Backend Pipeline Integration

Major modules:

- `gui/configuration_adapter.py`
- `gui/workspace_manager.py`
- `gui/pipeline_controller.py`
- `gui/pipeline_worker.py`
- `gui/finalization_controller.py`

The configuration adapter converts GUI configuration into existing backend-compatible execution inputs.

The workspace manager creates an isolated backend copy for each run.

The pipeline controller validates inputs, prepares the workspace, launches the worker subprocess, captures logs and updates execution progress.

The pipeline worker invokes `main.py` non-interactively and then invokes finalization.

`main.py` supports optional `execution_inputs` and `progress_callback` arguments while retaining the existing CLI workflow.

Interactive input during GUI execution is prohibited.

The finalization controller invokes existing handover, deployment, bitstream, report, export and visualization modules.

The authoritative generated artifact directory for a GUI run is:

```text
outputs/gui_runs/<run_id>/backend/outputs/
```

Do not incorrectly use the separate session-level outputs directory as the authoritative backend artifact location.

## 3.6.4.4 — Background Execution

Major module: `gui/execution_manager.py`

Implemented:

- Background execution using `ThreadPoolExecutor`.
- Maximum one concurrent executing run.
- Queued run handling.
- Duplicate active-run prevention.
- Execution status retrieval.
- Recent execution log retrieval.
- Background exception handling.
- Queue status reporting.

The execution queue is process-local.

Restart recovery and persistent job scheduling are not established.

## 3.6.4.5 — Run Progress Page

Implemented:

- Live execution status.
- Progress percentage.
- Current processing stage.
- Pipeline milestones.
- Elapsed time.
- Run timestamps.
- Recent logs.
- Automatic log scrolling.
- Copy Logs.
- Completion and failure panels.
- Periodic status polling.
- Connection failure handling.
- Light and dark mode compatibility.

Major frontend files:

- `templates/execution.html`
- `static/js/execution.js`

Results and download navigation remain to be connected in later substages.

## 3.6.4.6 — Run Analysis Submission

Implemented:

- Backend multipart submission endpoint.
- Actual RTL, testbench and constraint file submission.
- Configuration revalidation.
- Run session preparation.
- Background execution submission.
- Configuration revision tracking.
- Duplicate-click prevention.
- Workspace locking during submission.
- Automatic redirection to Run Progress.

Major frontend files:

- `static/js/execution_settings.js`
- `static/js/run_submission.js`

Major API endpoints (verify exact route definitions from the repository):

- `POST /api/validate-configuration`
- `POST /api/runs`
- `GET /api/runs/<run_id>/status`
- `GET /api/runs/<run_id>/logs`
- `GET /api/execution/queue`
- `GET /runs/<run_id>/progress`

Server-side idempotency for uncertain network submission outcomes has not been established.

# 19. GUI Run Directory Structure

Typical run structure:

```text
outputs/gui_runs/<run_id>/
├── inputs/
│   ├── rtl/
│   ├── verification/
│   └── constraints/
├── configuration/
│   ├── run_configuration.json
│   ├── input_manifest.json
│   ├── backend_manifest.json
│   ├── execution_inputs.json
│   └── execution_summary.json
├── backend/
│   ├── copied backend source modules
│   └── outputs/
├── logs/
│   ├── pipeline.log
│   └── execution_error.log (when applicable)
├── outputs/
└── session.json
```

The backend workspace provides artifact and execution isolation, not a security sandbox.

# 20. Stage 3.6.4.7 — Consolidated Execution Validation

This is the current development stage according to the supplied historical handover.

## Batch 1 — Execution Infrastructure

**Status: Completed (user-reported).**

Test script: `tests/execution_infrastructure_validation.py`

Historical result: 15/15 passed (user-reported).

Coverage:

1. Session creation.
2. Session lifecycle.
3. Invalid session operations.
4. Built-in sample preparation.
5. Actual RTL file storage.
6. File integrity protection.
7. Configuration adapter.
8. Isolated backend workspace.
9. Progress event processing.
10. Background execution queue.
11. Background failure handling.
12. Status and log APIs.
13. Progress page rendering.
14. Multipart submission API.
15. Invalid submissions.

The initial test run passed 10/15 tests.

Five failures were traced to incorrect device capability field names in the test script.

The test script was corrected to use `dsp_supported` and `bram_supported`.

The subsequent result of 15/15 passed was confirmed by the user.

Background FPGA processing was simulated in this batch.

Do not represent these tests as genuine synthesis or placement-and-routing validation.

## Batch 2 — Browser Interaction

**Status: Completed according to user confirmation.**

Ten browser checks:

- Initial Run Analysis button state.
- Sample selection.
- Configuration validation.
- Validation invalidation.
- Revalidation.
- Run submission.
- Live progress.
- Execution logs.
- Theme compatibility.
- Terminal execution state.

The Binary Counter sample targeting iCE40 HX8K was used for the initial browser execution workflow.

The exact terminal execution summary was not supplied in the conversation. Inspect existing artifacts before treating this run as a verified successful end-to-end execution.

## Batch 3 — Complete Pipeline Validation

**Status: Completed (2026-12-20; genuine FPGA toolchain execution).**

This is the immediate next development task, after read-only readiness audit and approval.

Planned tests:

- **T01** — Binary Counter, iCE40 HX8K, verification enabled, exploration enabled.
- **T02** — ALU, ECP5 LFE5U-45F, verification enabled, exploration enabled.
- **T03** — Parameterized Multiplier, iCE40 UP5K, verification enabled, exploration enabled.
- **T04** — Hierarchical Design, ECP5 LFE5U-45F, verification enabled, exploration enabled.
- **T05** — Binary Counter, iCE40 HX8K, verification disabled, exploration disabled.
- **T06** — Invalid uploaded RTL, controlled execution failure.

Initial common settings:

- Target frequency: 50 MHz.
- Optimisation objective: Balanced.
- Physical constraints: None.
- Advanced settings: Defaults.

These are analysis-only runs.

Expected successful execution includes appropriate analysis, implementation, finalization, reporting, export and visualization artifacts.

Bitstream generation should be skipped because physical constraints are absent.

The invalid RTL case must produce a controlled failure with useful logs.

T01 may be reused from Batch 2 only if existing artifacts independently demonstrate successful execution.

All six cases passed across the initial batch and targeted reruns. T01–T05
completed as analysis-only runs with bitstream generation skipped; T06 produced
the expected controlled failure. Runs used Python 3.13 and the activated OSS
CAD Suite. T01 verified post-route functional simulation against the generated
routed netlist.

Prefer a consolidated automated test procedure rather than requiring the user to manually execute each GUI run.

The Batch 3 integration failures found during execution were corrected before
the affected cases were rerun.

# 21. Known Issues and Pending Technical Checks

These are potential concerns identified during development, not confirmed defects unless demonstrated by inspection or testing.

## Finalization authorization

The finalization controller may catch overly broad exceptions during bitstream eligibility checking.

Inspect whether unexpected authorization errors could be incorrectly classified as ordinary skipped bitstream generation.

Distinguish expected ineligibility from actual execution errors.

## Optional execution paths

Verify that disabling functional verification or design exploration does not incorrectly prevent analysis-only final reporting.

Inspect downstream modules for assumptions that verification or exploration always occurs.

## Interactive input

Inspect the existing backend for remaining interactive input calls that could cause non-interactive GUI execution to fail.

## Output path consistency

Ensure the Results Dashboard and Downloads functionality use the authoritative per-run `backend/outputs` directory.

## Execution progress

Current progress percentages represent milestones rather than measured computational completion.

Do not present them as precise estimates of remaining processing time.

## Log handling

Inspect empty log handling, log availability transitions and terminal-stage failure representation if encountered during validation.

## Submission recovery

Duplicate-click prevention exists, but server-side idempotency and recovery from uncertain submission outcomes remain pending.

## Process restart

Background execution state is process-local.

Do not claim persistent queue recovery after Flask or system restart.

## Debug file dependency

`pin_probe.py` may contain a standalone debugging snippet but is referenced by the workspace manager.

Do not remove it until the dependency has been investigated.

## Sample duplication

`fpga_sample_rtl/` and `samples/` contain overlapping sample designs.

Retain both until their intended roles are reviewed.

## Git path length

Git inspection reported path-length or access issues in generated outputs.

Do not stage generated run directories.

# 22. Remaining Development Roadmap

## Stage 3.6.4.7 — Batch 3

**Status: Completed (2026-12-20).** Genuine pipeline cases T01–T06 all passed
their expected outcomes across the original run and focused reruns. T01–T05
completed the real FPGA toolchain and finalization path; T06 failed safely on
invalid uploaded RTL. Analysis-only runs generated no bitstreams.

Resolved the routed testbench port-order/reset conflict, the post-implementation
verifier return-flow regression, and the preserved RTL handover reference
fallback.

Consolidated Stage 3.6 evidence: `outputs/stage36_validation_summary.json`.
The latest `outputs/batch3_pipeline_validation.json` is the final focused rerun
(T02–T04, 3/3); T01 passed in the preceding focused rerun and T05/T06 passed in
the initial consolidated run.

## Stage 3.6.5 — Results Dashboard

**Status: Completed (2026-12-20).** Per-run results render existing Stage 2,
final, deployment, and visualization report data without manufacturing metrics.
Reports are read from the run's authoritative backend output directory.

Develop a per-run results interface displaying:

- Design information.
- Selected FPGA target.
- RTL structural analysis.
- Baseline implementation metrics.
- Optimisation results.
- Candidate configuration comparisons.
- Recommended configuration.
- Timing results.
- Resource utilization.
- Functional verification status.
- Deployment eligibility.
- Bitstream generation status.
- Warnings and limitations.
- Architecture visualizations.
- Performance plots.
- Functional waveforms.

Use existing reports and visualization artifacts.

Do not fabricate missing metrics.

Support analysis-only, implementation and bitstream-generated report scopes.

## Stage 3.6.6 — Artifact Downloads

**Status: Completed (2026-12-20).** Downloads use the per-run export and
visualization report indexes, resolve files beneath that run's backend output
directory, and reject unindexed or out-of-run paths.

Provide controlled access to generated engineering artifacts, including available:

- Final JSON reports.
- HTML reports.
- CSV metrics.
- ZIP report packages.
- Architecture diagrams.
- Performance visualizations.
- Functional waveforms.
- Visualization packages.
- Implementation artifacts.
- Authorized experimental bitstreams.

Validate run identity, artifact paths and artifact availability.

Prevent arbitrary filesystem access.

## Stage 3.6.7 — Final GUI Validation

**Status: Automated and browser visual validation completed (2026-12-20).**
Workspace validation passed 14/14, execution infrastructure passed 15/15,
Batch 3 passed all six expected outcomes, and Results/Downloads route checks
passed against genuine completed runs. Stage 3.7 completed native Chrome visual
inspection of Workspace, Results Dashboard and Downloads using a new local tab.
The browser automation host remained unavailable; native Chrome was usable.

Validate the complete browser workflow.

Cover:

- Workspace.
- Built-in samples.
- Actual RTL uploads.
- Configuration validation.
- Execution.
- Progress.
- Results.
- Downloads.
- Error handling.
- Theme compatibility.
- Artifact integrity.
- Run isolation.

## Stage 3.7 — Complete System Integration and Testing

**Status: Completed (2026-12-20).** Consolidated evidence is recorded in
`outputs/stage37_validation_report.json`.

Current validation completed with the specified Python 3.13 interpreter and
OSS CAD Suite. It reused Batch 3 and workspace/infrastructure evidence from
Stage 3.6, and added:

- CLI implementation regression: 5/5 passed, including reproducibility on
  ECP5 LFE5U-45F and iCE40 HX8K and 40 validated artifacts.
- Genuine constrained deployment integration: 4/4 passed. ECP5 and iCE40
  constraints, accepted configuration reports and both-family eligibility
  were verified.
- Experimental bitstream validation: 10/10 passed. `ecppack` generated ECP5
  `.bit` and `icepack` generated iCE40 `.bin`; format, integrity, authorization,
  stale pointer and deployment restrictions passed.
- Uploaded hierarchical multi-file GUI pipeline: 2/2 passed, one family each.
  Each run used two RTL files, a functional testbench and an actual family
  constraint file, completed the implementation/report/visualization path, and
  rendered Results and Downloads. The runs remained ineligible for bitstreams
  and correctly skipped generation because acceptance was conditional.
- Handover regression: 10/10 passed after correcting a stale synthetic fixture.
- Native Chrome visual checks of Workspace, Results Dashboard and Downloads
  completed. Twenty-three indexed files appeared on the tested Downloads page.

The GUI cases confirmed that a no-exploration implementation can reach
report-only finalization without an exploration run ID. Handover artifact
validation now requires that identifier only when accepted or exploration
artifacts depend on it. Ineligible runs still do not generate bitstreams.

Stage 3.6 Batch 3 remains the source for built-in sample, parameterized design,
verification enabled/disabled, exploration enabled/disabled, invalid RTL,
analysis-only and post-route verification coverage. Both-family constrained
CLI integration and bitstream evidence are separate and genuine. No physical
board programming, hardware measurement or formal equivalence claim is made.

## Stage 3.8 — Documentation, Packaging and GitHub

**Status: Release preparation completed (2026-12-20); publication awaits explicit approval.**

Prepared the user documentation, pinned Python dependencies and portable Windows
setup/launch scripts. The GUI launcher check passed with Python 3.13, Flask,
Plotly, Graphviz and the OSS CAD Suite tools. The launched GUI returned
`AVAILABLE` from `/api/health`. The setup scripts accept a machine-specific OSS
CAD Suite root or environment variable; runtime tool discovery no longer
depends on the previous developer's absolute OSS CAD Suite directory.
The full `setup_windows.bat` dependency installation was not run in a clean
environment, so a first-time pip installation is not claimed as tested here.

The canonical built-in sample library remains `samples/`. The duplicate legacy
sample tree, its archive and the generated `project_structure.txt` inventory
are retained in the working repository and excluded from lean release
packaging. No existing project assets were deleted. Generated outputs, caches,
local environments and sensitive credential files are excluded through
`.gitignore`; `.gitattributes` marks generated and duplicate assets
`export-ignore` for source archives.

### Release summary

- Stage 3.7 validation passed; detailed evidence remains in the local
  `outputs/stage37_validation_report.json`.
- Added the final project README, pinned direct Python dependencies, Windows
  dependency setup and GUI launch/check scripts.
- Preserved the CLI entry point and deployment eligibility gates.
- Known limits remain: one intermittent ECP5 `ecppack` crash (retry passed),
  conditional bitstream eligibility, no formal equivalence and no physical
  hardware validation.
- GitHub commit and push have not been performed and require explicit approval.

Completed release-preparation items:

- README documentation.
- Installation instructions.
- Dependency documentation.
- Toolchain setup instructions.
- User guide.
- Architecture documentation.
- Configuration guide.
- Sample design descriptions.
- Validation summary.
- Known limitations.
- Project packaging.
- Final GitHub update only after user approval.

# 23. Development Status Summary

- Stage 1: Completed (historical status).
- Stage 2: Completed (historical status).
- Stage 3.1: Completed (historical status).
- Stage 3.2: Completed (historical status).
- Stage 3.3: Completed (historical status).
- Stage 3.4: Completed (historical status).
- Stage 3.5: Completed (historical status).
- Stage 3.6.1: Completed (historical status).
- Stage 3.6.2: Completed (historical status).
- Stage 3.6.3: Completed (historical status).
- Stage 3.6.4 implementation: Completed (historical status).
- Stage 3.6.4.7 Batch 1: Completed, 15/15 reported by user.
- Stage 3.6.4.7 Batch 2: Completed by user confirmation.
- Stage 3.6.4.7 Batch 3: Completed, all 6 expected outcomes passed across focused genuine runs.
- Stage 3.6.5 Results Dashboard: Completed and route-rendered against genuine reports.
- Stage 3.6.6 Artifact Downloads: Completed; indexed download and path rejection passed.
- Stage 3.6.7 Final GUI Validation: Automated validation and Stage 3.7 native Chrome visual checks completed.
- Stage 3.7 Complete System Integration and Testing: Completed; see `outputs/stage37_validation_report.json`.
- Stage 3.8 Documentation and Release Preparation: Completed; initial release published to GitHub before Stage 3.9.

## Stage 3.9 — Final Visualization and GUI Enhancement

Completed as a focused GUI enhancement on 20 December 2026. The Results Dashboard now embeds report-indexed RTL, mapped and routed architecture SVGs, and available generated performance plots and simulation waveforms. SVG content is rendered through image elements; interactive HTML visualizations are hosted in sandboxed iframes. Artifact endpoints accept an exact key from the run visualization report, resolve within that run's output root, and verify artifact integrity when hashes are present. Dashboard templates no longer display raw artifact filesystem paths or full reports containing those paths.

The FPGA Device View reads the actual routed netlist referenced by the per-run Stage 2 report and verifies its integrity. It presents only occupied nextpnr BELs with parsed X/Y placement coordinates, resource utilization from the genuine PNR report, and derived counts of placed primitive cells. Zoom, pan, reset, fullscreen and placement JSON download are provided. The view does not synthesize a full device floorplan from sparse placement records. Empty sites and physical routing paths remain unavailable unless reliable coordinate data exists. Runs with missing reports, invalid artifact records, or no recognized placement coordinates show an explicit unavailable state. Support uses the same `NEXTPNR_BEL` coordinate pattern for iCE40 and ECP5; device-specific capacity is shown only when the run report supplies it. The application does not claim verified placement coverage across every registered device model without a genuine implementation run for that target.

Focused Stage 3.9 validation completed with Python 3.13 and the OSS CAD Suite environment. `gui/routes.py` compiled successfully. Flask test-client checks rendered the Results Dashboard for an existing genuine ECP5 run, served its architecture SVG and performance plot, confirmed the HTML plot CSP includes a sandbox, verified placement JSON download headers, and rejected unindexed visualization keys and traversal-shaped URLs. The genuine iCE40 HX8K run returned 24 BEL placements; the genuine ECP5 LFE5U-45F run returned 53. Device resource counts came from the actual routed netlists and utilization summaries. The registry still contains 9 iCE40 and 4 ECP5 models (13 total). No pipeline suite was repeated. The placement parser accepts both observed family formats; all-model capacity and placement behavior remains conditional on a genuine run report for each model. `git diff --check` passed. Known platform limitations remain: intermittent `ecppack` failures, conditional bitstream eligibility, no formal equivalence proof, no physical hardware validation, and no automatic programming/deployment.

Stage 3.9 was committed as `e632c51` (`Add interactive FPGA device view and integrated visualizations`) and pushed to `origin/main`. Cloud deployment has not started.

## Render deployment preparation

Added a minimal Docker and Render Blueprint configuration using Python 3.13, Graphviz and the official Linux OSS CAD Suite release pinned by SHA-256. Gunicorn binds to `0.0.0.0:$PORT`; `/api/health` is configured as the health check. Public mode server-side accepts only registered built-in samples, rejects all uploads, sets a one-waiting-run queue, caps each backend execution at 300 seconds, and applies process and per-file limits. Local mode remains unrestricted by the public-mode upload gate and keeps its prior content size limit. No Render service has been provisioned and no public deployment has been started.

Deployment configuration validation is limited to Python compilation and Flask test-client checks for mode, upload rejection, queue policy and health route; the FPGA pipeline suites are not repeated. The container includes the pinned upstream archive and has not been deployed to Render. Render’s temporary disk is not persistent; generated run artifacts can be lost on restart or redeploy. Public service remains restricted to trusted sample inputs until stronger execution isolation and storage controls are added.

# 24. Development Transition Notes

The project is transitioning from manual AI-assisted development to agentic development using Codex CLI.

The user will continue making architectural and engineering decisions.

Codex will assist with repository inspection, implementation, testing, debugging and reporting.

Do not restart completed development stages.

Do not independently redesign the project.

Do not assume historical test results establish current correctness. Confirm relevant behavior against the current repository and available execution artifacts before relying on it.

Follow `AGENTS.md` for the permanent development, testing, safety and reporting rules. Do not independently redesign the project or proceed to later roadmap stages without user authorization.
