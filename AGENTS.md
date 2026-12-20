# Project Identity

Project title: Intelligent FPGA Design Analysis and Optimisation Platform.

This is a final-year B.Tech Electronics and Communication Engineering project focused on FPGA architecture, RTL analysis, electronic design automation, digital design, functional verification and hardware optimisation.

# Core Objective

Develop a software platform that accepts Verilog/SystemVerilog designs, analyses their hardware architecture, performs synthesis and FPGA implementation, explores configurations, evaluates performance and resource trade-offs, and generates consolidated reports, visualizations and conditionally authorized bitstreams.

The platform is not a general-purpose AI RTL generator.

# Development Environment

- Windows 11
- VS Code
- Python 3.13
- Flask, HTML, CSS and JavaScript
- OSS CAD Suite
- Yosys
- Icarus Verilog
- nextpnr-ice40
- nextpnr-ecp5
- icepack
- ecppack
- Graphviz
- Plotly
- Git and GitHub

OSS CAD Suite activation command:

```bat
call "%OSS_CAD_SUITE_HOME%\environment.bat"
```

Python executable:

```text
%LOCALAPPDATA%\Programs\Python\Python313\python.exe
```

# Development Rules

1. Inspect existing implementations and dependencies before modifying any code.
2. Reuse existing modules instead of unnecessarily duplicating functionality.
3. Preserve backward compatibility with the existing terminal-based workflow.
4. Preserve the established project architecture unless a change is explicitly approved.
5. Work only on the currently authorized stage or substage.
6. Do not independently proceed to subsequent stages.
7. Do not introduce unnecessary frameworks or dependencies.
8. Keep the GUI simple by default, with optional and advanced settings available when required.
9. Built-in sample designs and uploaded RTL designs must use the same backend pipeline.
10. Support multiple RTL files and hierarchical designs.
11. Verify actual device capabilities from the device registry rather than assuming field names.
12. Preserve per-run input, configuration, log and output isolation.
13. Never silently overwrite existing run artifacts.
14. Do not delete existing project files without explicit approval.
15. Do not commit or push changes without explicit approval.

# Engineering and Safety Constraints

- Currently support Lattice iCE40 and Lattice ECP5 FPGA families.
- Preserve all 13 existing device models.
- Do not introduce AMD Xilinx or Intel Altera support without approval.
- Do not arbitrarily rewrite uploaded RTL.
- Optimisation must operate within explicitly supported and user-authorized configuration choices.
- Do not claim formal equivalence from functional simulation alone.
- Do not claim physical hardware validation from software-generated implementation results.
- Do not fabricate synthesis, timing, resource, verification or implementation metrics.
- Designs without physical constraints remain analysis-only and must not receive unauthorized bitstreams.
- Bitstream generation must follow existing deployment eligibility checks.
- Experimental bitstream generation does not establish board-level deployment readiness.
- Automatic FPGA programming and deployment are outside the current project scope.
- Preserve deployment_ready and automatic_deployment_allowed safety restrictions.
- Run directory isolation must not be represented as a security sandbox.

# Testing Methodology

- Prefer consolidated automated validation batches over repetitive individual tests.
- Inspect existing test scripts before creating new ones.
- Distinguish simulated execution from genuine FPGA toolchain execution.
- Test both supported FPGA families where applicable.
- Include positive, negative and boundary-condition tests.
- Validate generated artifacts and their integrity where applicable.
- Never report a test as passed unless it was actually executed successfully.
- Report blocked, skipped and failed tests explicitly.
- Preserve existing successful regression tests.
- Do not conceal unexpected exceptions as ordinary successful or skipped operations.

# Reporting Requirements

After completing an authorized task, report:

- Files inspected.
- Files created or modified.
- Implementation decisions.
- Commands executed.
- Tests passed, failed, skipped or blocked.
- Remaining issues and limitations.
- Recommended next action.

Stop after completing the authorized task and wait for user approval.

# Project Context

Read PROJECT_HANDOVER.md when available for the detailed development history, current stage, architecture and remaining roadmap.

Treat the actual repository as the authoritative source for implementation details. If documentation conflicts with the code, report the discrepancy instead of silently changing the implementation.
