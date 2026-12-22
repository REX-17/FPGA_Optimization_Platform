# Intelligent FPGA Design Analysis and Optimisation Platform

An end-to-end FPGA design automation platform for RTL analysis, hardware implementation, configuration exploration and optimization. The platform evaluates digital designs based on timing performance, hardware resource utilization and functional correctness to recommend suitable FPGA implementation configurations.

**Live Demo:** https://fpga-optimization-platform.onrender.com

## Key Features

- Verilog/SystemVerilog RTL parsing, elaboration and structural analysis.
- Functional simulation and verification using testbenches.
- Automated synthesis, technology mapping, placement and routing.
- Critical path, logic depth, fanout and clock domain analysis.
- Configuration exploration and performance–resource trade-off evaluation.
- Optimization recommendations based on user-defined design objectives.
- Interactive hardware schematics and FPGA device placement visualization.
- Conditional bitstream generation and downloadable engineering reports.

## Project Workflow

### Stage 1 — RTL Analysis and Verification

- RTL parsing, elaboration and generic synthesis.
- Netlist generation and structural analysis.
- Identification of logic paths, logic depth, fanout and clock domains.
- Functional simulation and waveform generation.

### Stage 2 — FPGA Implementation and Optimization

- Device-specific synthesis and technology mapping.
- Placement, routing and timing analysis.
- Evaluation of alternative implementation configurations.
- Comparison of timing performance and resource utilization.
- Configuration recommendations based on performance, area or balanced objectives.
- Post-synthesis and post-implementation functional verification.

### Stage 3 — Finalization and Visualization

- Configuration acceptance and deployment eligibility assessment.
- Conditional FPGA bitstream generation.
- Consolidated performance and resource utilization reports.
- RTL, mapped and routed hardware schematics.
- Interactive FPGA device placement view using actual nextpnr placement coordinates.
- Performance graphs, simulation waveforms and downloadable artifacts.

## Supported FPGA Devices

The platform supports 13 FPGA device models across two Lattice FPGA families.

| FPGA Family | Supported Devices |
|---|---|
| Lattice iCE40 | LP384, LP1K, LP4K, LP8K, HX1K, HX4K, HX8K, UP3K, UP5K |
| Lattice ECP5 | LFE5U-12F, LFE5U-25F, LFE5U-45F, LFE5U-85F |

## Design Configuration

Users can configure implementation requirements through the interface:

- FPGA family and device model.
- Target clock frequency.
- Optimization objective: Performance, Area or Balanced.
- RTL parameter overrides and exploration ranges.
- Hardware resource limits.
- Physical constraints.
- DSP and BRAM mapping preferences.
- Functional verification and configuration exploration settings.

## Evaluation Metrics

| Metric | Purpose |
|---|---|
| Maximum achievable frequency (Fmax) | Estimated operating frequency |
| Timing slack | Timing constraint satisfaction |
| Critical path delay | Limiting signal propagation delay |
| LUT utilization | Combinational logic resource usage |
| Flip-flop utilization | Sequential logic resource usage |
| DSP utilization | Dedicated arithmetic resource usage |
| BRAM utilization | Embedded memory resource usage |
| Functional verification | Functional correctness against supplied testbenches |

Alternative configurations are evaluated against the specified design requirements to identify suitable performance–resource trade-offs.

## Graphical User Interface

The platform provides a browser-based interface consisting of:

- **Design Workspace:** RTL selection, FPGA configuration and optimization settings.
- **Execution Progress:** Pipeline progress and execution logs.
- **Results Dashboard:** Implementation metrics, configuration comparisons, verification results, hardware schematics, FPGA placement visualization and waveforms.
- **Downloads:** Engineering reports, netlists, visualization files and eligible bitstreams.
- **Configuration Guide:** Explanation of available design and implementation settings.

## Built-in Sample Designs

- Binary Counter
- Arithmetic Logic Unit (ALU)
- Finite State Machine (FSM)
- Pipelined Adder
- Parameterized Multiplier
- Synchronous FIFO
- FIR Filter
- Hierarchical Digital Design

## Technology Stack

| Technology | Application |
|---|---|
| Python | Backend, analysis and optimization |
| Flask | Web interface and backend integration |
| Yosys | RTL synthesis and technology mapping |
| nextpnr | FPGA placement, routing and timing analysis |
| Icarus Verilog | Functional simulation and verification |
| Icepack / Ecppack | FPGA bitstream generation |
| Graphviz | Hardware architecture visualization |
| Plotly | Interactive performance graphs and waveforms |
| HTML, CSS, JavaScript | Graphical user interface |

## Validation and Scope

The platform has undergone functional, integration and regression testing, including genuine FPGA implementation and bitstream generation for both supported FPGA families.

The hosted demonstration supports built-in sample designs. The local version additionally supports custom RTL and testbench uploads.

Bitstream generation is subject to configuration acceptance, verification and deployment eligibility. Device visualization represents reported physical placement rather than complete physical routing. Formal equivalence and physical FPGA board validation are outside the current project scope.

## Project Links

**Live Demonstration:** https://fpga-optimization-platform.onrender.com

**GitHub Repository:** https://github.com/REX-17/FPGA_Optimization_Platform
