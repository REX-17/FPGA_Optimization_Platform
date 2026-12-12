# Intelligent FPGA Design Analysis and Optimisation Platform

## 1. Project Overview

The Intelligent FPGA Design Analysis and Optimisation Platform is a software-based Electronic Design Automation (EDA) platform developed to automate RTL analysis, FPGA implementation, design space exploration, configuration optimisation and verification.

The platform accepts hardware designs written in Verilog or SystemVerilog and evaluates their structural characteristics, resource requirements, timing performance and alternative implementation configurations.

It integrates open-source EDA tools with a custom Python-based framework for automated execution, metric extraction, configuration comparison, multi-objective optimisation, recommendation generation and verification.

The platform is intended to assist FPGA developers in identifying suitable implementation configurations based on design requirements and performance-resource trade-offs.

## 2. Project Objectives

- Automate RTL analysis and generic logic synthesis.
- Identify structural characteristics and potential hardware design bottlenecks.
- Support multiple FPGA families and device configurations.
- Evaluate device-specific timing and resource utilisation.
- Automate design space exploration.
- Compare alternative implementation configurations.
- Generate explainable optimisation recommendations.
- Verify selected configurations through simulation and reimplementation.
- Generate consolidated engineering reports.
- Provide a foundation for bitstream generation and interactive design visualisation.

## 3. Development Status

| Stage | Description | Status |
|---|---|---|
| Stage 1 | RTL analysis and generic synthesis | Completed |
| Stage 2 | FPGA implementation, optimisation and verification | Completed |
| Stage 3 | Final outputs, bitstream generation, visualisation and GUI | Planned |

The current version provides a command-line interface for the completed Stage 1 and Stage 2 workflows.

## 4. System Architecture

The platform follows a three-stage architecture.

```text
Verilog / SystemVerilog RTL Input
                 |
                 v
         STAGE 1
  RTL Analysis and Generic Synthesis
                 |
                 v
         STAGE 2
  FPGA Implementation and Optimisation
                 |
                 v
  Selected Configuration Verification
                 |
                 v
     Consolidated Stage 2 Report
                 |
                 v
         STAGE 3 (Planned)
  Final Outputs and Visualisation
```

## 5. Stage 1 – RTL Analysis and Generic Synthesis

Stage 1 performs device-independent analysis of the supplied hardware design.

### Implemented Features

- Single-file and multi-file RTL input.
- Verilog and SystemVerilog support within the supported Yosys language subset.
- Explicit or automatic top-module identification.
- RTL parsing and elaboration using Yosys.
- Intermediate netlist generation.
- Module and hardware cell analysis.
- Hardware path extraction.
- Logic depth analysis.
- Fanout analysis.
- Clock domain identification.
- Optional functional simulation using Icarus Verilog.
- VCD waveform generation.
- Generic logic synthesis.
- Synthesised netlist analysis.
- Consolidated RTL analysis reporting.
- Input validation and error reporting.

### Stage 1 Outputs

- Intermediate RTL netlist.
- Synthesised netlist.
- Synthesised Verilog design.
- Structural analysis results.
- Functional simulation results.
- VCD waveform file, when simulation is performed.
- Synthesis and simulation logs.
- Consolidated analysis report.

## 6. Stage 2 – FPGA Implementation and Optimisation

Stage 2 performs device-specific implementation, performance evaluation, configuration exploration and selected-design verification.

### 6.1 FPGA Device and Toolchain Management

- FPGA family and device selection.
- Centralised FPGA device registry.
- Device capability identification.
- Toolchain compatibility management.
- Device-specific implementation configuration.

### 6.2 FPGA Configuration

The platform supports configuration of:

- Target FPGA family and device.
- Target clock frequency.
- Resource utilisation limits.
- Optimisation objective.
- Supported RTL parameter overrides.
- RTL parameter exploration ranges.
- Physical constraint files.
- Supported DSP and BRAM mapping options.
- Device-specific advanced settings.
- Placement seed.
- Exploration strategy.
- Maximum exploration iterations.

### 6.3 FPGA-Specific Synthesis

- Device-specific technology mapping.
- Mapping of generic logic into FPGA-supported primitives.
- DSP and BRAM mapping control.
- RTL parameter override application.
- Mapped netlist generation.
- Synthesis log preservation.

### 6.4 Packing, Placement and Routing

- Automated nextpnr execution.
- Device-specific packing.
- FPGA resource placement.
- Routing of hardware connections.
- Physical constraint application when supplied.
- Routed netlist generation.
- Routed configuration generation.
- Implementation report generation.

### 6.5 Timing Analysis

- Target clock frequency evaluation.
- Achieved maximum clock frequency estimation.
- Clock period evaluation.
- Timing margin calculation.
- Frequency margin calculation.
- Clock-domain-specific timing analysis.
- Critical synchronous path identification when available.
- Timing requirement classification.
- Explicit handling of designs without applicable synchronous timing results.

### 6.6 Resource and Primitive Analysis

- Logical resource utilisation.
- Physical resource utilisation.
- FPGA primitive identification.
- Logic and register utilisation.
- DSP utilisation.
- BRAM utilisation.
- Device-specific resource capacity evaluation.
- User-defined resource constraint evaluation.

### 6.7 Baseline Implementation

The initial FPGA implementation is preserved as a reference for subsequent optimisation.

Baseline preservation includes:

- FPGA configuration.
- Original RTL files.
- Physical constraint file, when supplied.
- Implementation metrics.
- Mapped and routed netlists.
- Implementation reports and logs.
- Functional verification scope.
- Detected RTL parameters.
- Unique baseline snapshot identification.

### 6.8 Design Space Exploration

The exploration framework generates and evaluates alternative implementation configurations.

Implemented features include:

- RTL parameter combination generation.
- Supported DSP and BRAM mapping exploration.
- Duplicate configuration elimination.
- Baseline configuration exclusion.
- Search-space size protection.
- Quick and Exhaustive exploration strategies.
- Iteration budget enforcement.
- Automated candidate implementation.
- Candidate artifact preservation.
- Candidate failure handling.
- Baseline workspace restoration.
- Candidate-to-baseline comparison.
- Consolidated exploration reporting.

### 6.9 Intelligent Optimisation

The optimisation framework evaluates implementation candidates using explainable, rule-based multi-objective analysis.

Implemented components include:

1. Eligibility evaluation.
2. Metric normalisation.
3. Objective-based scoring.
4. Pareto dominance analysis.
5. Candidate ranking.
6. Recommendation generation.
7. Consolidated optimisation reporting.

The platform supports three optimisation objectives:

| Objective | Performance Weight | Resource Efficiency Weight |
|---|---:|---:|
| Performance | 80% | 20% |
| Area | 20% | 80% |
| Balanced | 50% | 50% |

Configurations are evaluated within appropriate comparison groups to account for differences in effective RTL parameters and verification scope.

The recommendation framework can retain the baseline configuration when no justified improvement is identified.

The optimisation framework does not autonomously rewrite arbitrary RTL designs. It evaluates supported implementation settings and user-authorised RTL parameter variations.

### 6.10 Selected Configuration Verification

Recommended configurations are subjected to additional verification before final acceptance.

Implemented components include:

- User-confirmed configuration selection.
- Configuration recovery.
- Preserved artifact integrity validation.
- Selected RTL parameter validation.
- RTL functional verification.
- Selected configuration reimplementation.
- Post-synthesis functional verification where supported.
- Post-route functional verification where supported.
- Implementation metric validation.
- Reproducibility evaluation.
- Improvement retention evaluation.
- Final acceptance classification.
- Consolidated verification reporting.

Final acceptance classifications include:

| Classification | Description |
|---|---|
| ACCEPTED | Mandatory verification and acceptance criteria satisfied. |
| CONDITIONALLY_ACCEPTED | Mandatory criteria satisfied, but certain verification operations are unsupported. |
| INCOMPLETE | Required verification or acceptance evidence remains incomplete. |
| REJECTED | One or more mandatory acceptance criteria have failed. |
| SKIPPED | Final configuration verification was not performed. |

Final acceptance does not independently establish physical deployment readiness.

### 6.11 Consolidated Stage 2 Reporting

The consolidated reporting framework integrates:

- Baseline implementation results.
- Design space exploration results.
- Optimisation results.
- Final configuration verification results.
- Source report references.
- Report identity and consistency checks.
- Artifact integrity information.
- Final acceptance status.
- Deployment limitations.
- Stage 3 handover information.

The reporting framework preserves traceability between the original design, baseline implementation, explored candidates, selected configuration and final verification results.

### 6.12 Testing and Validation

Stage 2 has undergone structured software validation covering:

- FPGA device and toolchain compatibility.
- Diverse RTL design architectures.
- Configuration and constraint validation.
- Exploration and optimisation algorithms.
- Error handling and edge cases.
- Implementation reproducibility.
- Generated artifact consistency.
- End-to-end pipeline execution.
- Consolidated report consistency.
- Final configuration acceptance.
- Stage 3 handover restrictions.

## 7. Supported FPGA Devices

The current platform supports 13 FPGA device configurations across two Lattice FPGA families.

### Lattice ECP5

| Device |
|---|
| LFE5U-12F |
| LFE5U-25F |
| LFE5U-45F |
| LFE5U-85F |

### Lattice iCE40

| Series | Devices |
|---|---|
| LP | LP384, LP1K, LP4K, LP8K |
| HX | HX1K, HX4K, HX8K |
| UltraPlus | UP3K, UP5K |

All 13 device configurations have undergone software-based implementation validation using a representative RTL design.

Device support does not imply exhaustive validation of every FPGA primitive, package, speed grade, board or hardware application.

## 8. Software and Tools

| Tool | Purpose |
|---|---|
| Python | Platform orchestration, analysis and optimisation |
| Yosys | RTL processing, generic synthesis and FPGA-specific synthesis |
| Icarus Verilog | Functional simulation |
| VVP | Simulation execution |
| nextpnr-ecp5 | ECP5 packing, placement and routing |
| nextpnr-ice40 | iCE40 packing, placement and routing |
| ecppack | ECP5 bitstream packing tool for planned Stage 3 integration |
| icepack | iCE40 bitstream packing tool for planned Stage 3 integration |
| OSS CAD Suite | Integrated open-source EDA toolchain |
| Git and GitHub | Version control and repository management |
| Visual Studio Code | Development environment |

The current implementation has been developed and tested using Python 3.13 and OSS CAD Suite on Windows.

The current Python framework uses standard-library modules. External EDA executables are installed separately and are not managed through pip.

## 9. Installation and Setup

### 9.1 Clone the Repository

```bash
git clone https://github.com/REX-17/FPGA_Optimization_Platform.git
cd FPGA_Optimization_Platform
```

Repository access is required if the repository is private.

### 9.2 Install Python

Install Python 3.13 or a compatible Python version.

Verify the installation:

```bash
python --version
```

### 9.3 Install OSS CAD Suite

Download and extract OSS CAD Suite for the appropriate operating system.

Official distribution:

https://github.com/YosysHQ/oss-cad-suite-build

Activate the OSS CAD Suite environment before executing the platform.

Example for Windows Command Prompt:

```cmd
C:\oss-cad-suite\oss-cad-suite\environment.bat
```

Modify the installation path according to the local system.

### 9.4 Verify Toolchain Availability

```cmd
yosys -V
iverilog -V
nextpnr-ecp5 --version
nextpnr-ice40 --version
```

The corresponding tools must be accessible through the activated environment.

## 10. Project Directory Structure

```text
FPGA_Optimization_Platform/
|
|-- analysis/
|   |-- path_extractor.py
|   |-- depth_analyzer.py
|   |-- fanout_analyzer.py
|   |-- clock_domain.py
|   |-- critical_path.py
|   `-- risk_assessment.py
|
|-- config/
|   |-- fpga_devices.json
|   |-- device_registry.py
|   `-- configuration_handler.py
|
|-- rtl/
|   |-- yosys_runner.py
|   |-- netlist_analyzer.py
|   `-- parameter_handler.py
|
|-- implementation/
|   |-- implementation_engine.py
|   |-- ecp5_runner.py
|   |-- ice40_runner.py
|   |-- timing_analyzer.py
|   |-- resource_analyzer.py
|   |-- primitive_analyzer.py
|   |-- resource_constraint_evaluator.py
|   |-- baseline_manager.py
|   |-- comparison_engine.py
|   |-- configuration_recovery.py
|   |-- reimplementation_engine.py
|   `-- stage2_report.py
|
|-- optimization/
|   |-- candidate_generator.py
|   |-- exploration_strategy.py
|   |-- exploration_engine.py
|   |-- candidate_manager.py
|   |-- exploration_report.py
|   |-- eligibility_evaluator.py
|   |-- metric_normalizer.py
|   |-- objective_scorer.py
|   |-- pareto_analyzer.py
|   |-- candidate_ranker.py
|   |-- recommendation_engine.py
|   |-- optimization_report.py
|   `-- configuration_selector.py
|
|-- verification/
|   |-- simulator.py
|   |-- rtl_verifier.py
|   |-- post_implementation_verifier.py
|   |-- implementation_validator.py
|   |-- final_acceptance.py
|   `-- verification_report.py
|
|-- tests/
|   |-- RTL test designs
|   |-- Functional testbenches
|   `-- Automated validation scripts
|
|-- outputs/
|   |-- implementation/
|   |-- baseline/
|   |-- exploration/
|   `-- stage2/
|
|-- main.py
|-- input_handler.py
|-- error_handler.py
|-- report_generator.py
|-- requirements.txt
|-- README.md
`-- .gitignore
```

The directory structure lists the principal implemented modules. Generated outputs, Python cache files and local virtual environments are excluded from Git tracking.

## 11. Running the Platform

Activate OSS CAD Suite and execute:

```cmd
python main.py
```

The platform guides the user through:

1. RTL file selection.
2. Top-module identification.
3. Optional functional simulation.
4. RTL structural analysis and generic synthesis.
5. FPGA family and device selection.
6. Performance and resource requirement configuration.
7. RTL parameter and advanced configuration settings.
8. Baseline FPGA implementation.
9. Optional design space exploration.
10. Candidate optimisation and recommendation.
11. Selected configuration confirmation.
12. Final verification and reimplementation.
13. Consolidated report generation.

Multiple RTL files can be supplied using comma-separated file paths.

Example:

```text
tests/sv_alu.sv,tests/sv_top.sv
```

## 12. Testing and Validation Results

### 12.1 RTL Design Coverage

The validation suite includes:

- Combinational logic.
- Sequential logic.
- Counter designs.
- Hierarchical designs.
- Parameterised designs.
- Multiple clock domains.
- Pipelined arithmetic.
- Multiplier and DSP-oriented designs.
- BRAM-oriented memory designs.
- Finite state machines.
- Multi-file SystemVerilog designs.
- Invalid RTL and intentionally failing testbenches.

### 12.2 Automated Validation Scripts

| Script | Validation Scope |
|---|---|
| device_validation.py | FPGA device implementation |
| device_metrics_validation.py | Cross-device metric consistency |
| yosys_regression.py | Verilog and SystemVerilog processing |
| configuration_validation.py | Configuration and constraint validation |
| exploration_error_validation.py | Exploration, optimisation and error handling |
| pipeline_validation.py | Syntax, reproducibility and artifact validation |
| integrated_pipeline_validation.py | End-to-end execution, reporting and acceptance |

### 12.3 Validation Summary

| Validation Category | Reported Result |
|---|---|
| FPGA device configurations | 13/13 passed |
| Device and toolchain validation groups | 9/9 passed |
| Diverse RTL validation groups | 12/12 passed |
| Yosys regression tests | 4/4 passed |
| Configuration validation | 8/8 passed |
| Exploration and optimisation validation | 7/7 passed |
| Error handling and edge-case validation | 3/3 passed |
| Automated pipeline validation | 5/5 passed |
| Integrated pipeline validation | 5/5 passed |

These results represent the development-time software validation of the current implementation.

The categories contain overlapping validation coverage and should not be interpreted as independent hardware certification tests.

### 12.4 Validation Reports

Generated validation reports include:

```text
outputs/device_validation/cross_device_metrics_report.json
outputs/yosys_regression_report.json
outputs/configuration_validation_report.json
outputs/exploration_error_validation_report.json
outputs/pipeline_validation_report.json
outputs/integrated_pipeline_validation_report.json
```

Validation scripts can be executed individually using Python. Scripts performing actual synthesis and implementation require an activated OSS CAD Suite environment.

Some regression scripts depend on reports generated by preceding validation scripts.

Generated reports are preserved locally and are not included in the Git repository.

## 13. Current Capabilities

The completed Stage 1 and Stage 2 framework provides:

- Automated RTL-to-FPGA implementation.
- Structural hardware design analysis.
- Device-independent and device-specific synthesis.
- Multi-family FPGA implementation.
- Timing and resource estimation.
- Parameter-driven design space exploration.
- Configurable performance-resource optimisation.
- Explainable candidate recommendations.
- Baseline retention when appropriate.
- Selected configuration verification.
- Implementation reproducibility evaluation.
- Structured error handling.
- Historical implementation preservation.
- Traceable consolidated engineering reports.

The custom contribution of the platform is its orchestration, analysis, exploration, optimisation, verification and reporting framework built around existing open-source EDA engines.

## 14. Technical Limitations

### 14.1 FPGA Device Support

Current device support is restricted to the implemented Lattice ECP5 and iCE40 configurations.

AMD Xilinx and Intel Altera FPGA families are not currently integrated.

### 14.2 RTL Language Support

Verilog and SystemVerilog support depends on the language constructs supported by the underlying synthesis and simulation tools.

Complete support for every SystemVerilog language feature is not guaranteed.

### 14.3 Optimisation Scope

The platform evaluates supported implementation configurations and explicitly authorised RTL parameter variations.

It does not currently perform unrestricted automatic RTL rewriting, architectural restructuring, pipeline insertion or formal equivalence checking.

### 14.4 Functional Verification

Functional verification depends on the supplied testbench and available simulation models.

A passing simulation establishes correctness for the exercised test cases, not exhaustive functional correctness.

Certain device-specific primitives may lack suitable simulation models, limiting post-synthesis and post-route verification.

### 14.5 Timing Analysis

Timing results are implementation-based estimates obtained from the FPGA toolchain.

Full timing signoff and post-route timing simulation have not been established.

Estimated performance should not be interpreted as measured physical hardware performance.

### 14.6 Physical Constraints

Designs implemented without physical constraint files are classified as analysis-only configurations.

Such configurations are not automatically considered suitable for physical FPGA deployment.

### 14.7 Physical Hardware Validation

The current platform has been validated through software-based synthesis, implementation and simulation.

Physical FPGA board testing, hardware measurements and hardware-level validation have not been performed.

### 14.8 Bitstream Generation

The required packing tools are available within the selected toolchain.

Integrated bitstream generation and deployment-readiness evaluation are reserved for Stage 3.

### 14.9 User Interface

The current platform operates through a command-line interface.

A graphical user interface and interactive visualisation framework are planned for Stage 3.

## 15. Stage 3 Handover

The consolidated Stage 2 report provides structured information for subsequent final-output generation.

Handover information includes:

- Selected configuration identity.
- Final acceptance status.
- Accepted configuration, when available.
- Effective RTL parameter values.
- Final implementation metrics.
- Preserved implementation artifact references.
- Baseline artifact references.
- Functional verification status.
- Analysis-only classification.
- Timing signoff limitations.
- Deployment readiness status.
- Deployment blockers.

The Stage 2 handover distinguishes between available, conditionally available and unavailable accepted-configuration handovers.

Reporting information may remain available even when an accepted configuration is unavailable.

Stage 2 does not automatically authorise bitstream generation or physical deployment.

Stage 3 must reassess the configuration, physical constraints, verification evidence and deployment requirements before authorising final device-specific outputs.

## 16. Stage 3 – Planned Development

The final development stage is intended to include:

- Stage 2 handover ingestion and validation.
- Deployment-readiness reassessment.
- Device-specific bitstream generation.
- Bitstream generation eligibility checks.
- Final artifact integrity validation.
- Consolidated performance and resource visualisation.
- Baseline-to-optimised configuration comparisons.
- Hardware structure visualisation.
- Simulation waveform visualisation.
- Interactive graphical user interface.
- Downloadable engineering reports.
- Exportable implementation artifacts.
- Final platform integration.
- Automated regression and end-to-end validation.

Physical FPGA programming will remain dependent on the selected board, application and user-specific deployment requirements.

## 17. Development Approach

The platform follows a modular and incremental development methodology.

Each major component is developed and validated individually before integration into the complete workflow.

The validation approach includes:

- Component-level testing.
- Regression testing.
- Cross-device testing.
- Error and edge-case testing.
- Artifact integrity validation.
- Reproducibility testing.
- Integrated pipeline testing.

Automated batch testing is preferred wherever practical to improve repeatability and reduce manual validation effort.

## 18. Project Status

Stage 1: Completed.

Stage 2: Completed, including structured software validation.

Stage 3: Planned.

The project remains under active development.