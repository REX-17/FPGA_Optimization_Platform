"use strict";

let executionElements = {};

let previousTestbenchIdentity = null;

let validationInProgress = false;

let validatedWorkspaceConfiguration = null;

let validatedConfigurationRevision = null;

let workspaceConfigurationRevision = 0;

let submissionInProgress = false;


// ==========================================
// TESTBENCH AVAILABILITY
// ==========================================

function getTestbenchIdentity() {

    if (workspaceState.designSource === "sample") {

        return workspaceState.selectedSample;

    }

    return workspaceState.testbenchFile;

}


function updateVerificationAvailability() {

    const identity = getTestbenchIdentity();

    const available = Boolean(identity);

    const checkbox =
        executionElements.functionalVerification;

    checkbox.disabled = !available;

    if (!available) {

        checkbox.checked = false;

    } else if (
        identity !== previousTestbenchIdentity
    ) {

        checkbox.checked = true;

    }

    previousTestbenchIdentity = identity;

    executionElements.dutInstanceSetting.hidden =
        !available || !checkbox.checked;

    executionElements.verificationAvailability
        .textContent = available

        ? "Testbench available for functional verification."

        : "Provide a testbench to enable functional verification.";

}


// ==========================================
// FILE METADATA
// ==========================================

function fileMetadata(file) {

    if (!file) {

        return null;

    }

    return {

        name: file.name,

        size: file.size

    };

}


// ==========================================
// COLLECT WORKSPACE CONFIGURATION
// ==========================================

function collectWorkspaceConfiguration() {

    const design = getDesignConfiguration();

    if (!design) {

        throw new Error(
            "Select a valid design first."
        );

    }

    let designConfiguration;

    if (design.source === "BUILT_IN_SAMPLE") {

        designConfiguration = {

            source: "BUILT_IN_SAMPLE",

            sample_id: design.sample_id

        };

    } else {

        designConfiguration = {

            source: "UPLOADED_RTL",

            rtl_files: design.rtl_files.map(
                fileMetadata
            ),

            testbench: fileMetadata(
                design.testbench
            ),

            top_module: design.top_module,

            testbench_top_module:
                design.testbench_top_module

        };

    }

    const basic = getBasicFPGAConfiguration();

    const optional = getOptionalConfiguration();

    const advanced = getAdvancedConfiguration();

    return {

        design: designConfiguration,

        basic: basic,

        optional: {

            ...optional,

            constraint_file: fileMetadata(
                optional.constraint_file
            )

        },

        advanced: advanced,

        execution: {

            run_functional_verification:

                executionElements
                    .functionalVerification.checked,

            dut_instance:

                executionElements.functionalVerification.checked
                    ? executionElements.dutInstance.value.trim()
                    : null,

            run_design_exploration:

                executionElements
                    .designExploration.checked,

            automatic_selection_authorized:

                executionElements.designExploration.checked &&
                executionElements.automaticSelectionAuthorization.checked

        }

    };

}


// ==========================================
// VALIDATION MESSAGE
// ==========================================

function showValidationMessage(
    message,
    success,
    warnings = []
) {

    const element =
        executionElements.validationMessage;

    element.replaceChildren();

    element.hidden = false;

    element.classList.remove(
        "success",
        "error"
    );

    element.classList.add(
        success ? "success" : "error"
    );

    const paragraph =
        document.createElement("p");

    paragraph.textContent = message;

    element.appendChild(paragraph);

    if (warnings.length > 0) {

        const list =
            document.createElement("ul");

        warnings.forEach(warning => {

            const item =
                document.createElement("li");

            item.textContent = String(warning);

            list.appendChild(item);

        });

        element.appendChild(list);

    }

}


// ==========================================
// EXECUTION BUTTON STATE
// ==========================================

function updateExecutionButtons() {

    executionElements.validateButton.disabled =

        validationInProgress ||

        submissionInProgress;

    executionElements.runButton.disabled =

        validationInProgress ||

        submissionInProgress ||

        validatedWorkspaceConfiguration === null ||

        validatedConfigurationRevision !==
            workspaceConfigurationRevision;

}


// ==========================================
// INVALIDATE PREVIOUS VALIDATION
// ==========================================

function invalidateWorkspaceValidation() {

    workspaceConfigurationRevision += 1;

    validatedWorkspaceConfiguration = null;

    validatedConfigurationRevision = null;

    executionElements.validationMessage.hidden =
        true;

    updateExecutionButtons();

}


// ==========================================
// VALIDATE CONFIGURATION
// ==========================================

async function validateWorkspace() {

    if (
        validationInProgress ||
        submissionInProgress
    ) {

        return;

    }

    validatedWorkspaceConfiguration = null;

    validatedConfigurationRevision = null;

    validationInProgress = true;

    updateExecutionButtons();

    executionElements.validateButton.textContent =
        "Validating...";

    try {

        const payload =
            collectWorkspaceConfiguration();

        const submittedRevision =
            workspaceConfigurationRevision;

        const response = await fetch(

            "/api/validate-configuration",

            {

                method: "POST",

                headers: {

                    "Content-Type":
                        "application/json"

                },

                body: JSON.stringify(payload)

            }

        );

        const result = await response.json();

        if (
            !response.ok ||
            result.status !== "SUCCESS"
        ) {

            throw new Error(

                result.message ||
                "Configuration validation failed."

            );

        }

        if (
            submittedRevision !==
            workspaceConfigurationRevision
        ) {

            throw new Error(

                "Configuration changed during validation. " +

                "Please validate again."

            );

        }

        const currentPayload =
            collectWorkspaceConfiguration();

        if (

            JSON.stringify(currentPayload) !==

            JSON.stringify(payload)

        ) {

            throw new Error(

                "Configuration changed. " +

                "Please validate again."

            );

        }

        validatedWorkspaceConfiguration = payload;

        validatedConfigurationRevision =
            submittedRevision;

        const warnings = Array.isArray(
            result.validation?.warnings
        )

            ? result.validation.warnings

            : [];

        showValidationMessage(

            "Configuration validation passed. " +

            "You can now run the analysis.",

            true,

            warnings

        );

    } catch (error) {

        validatedWorkspaceConfiguration = null;

        validatedConfigurationRevision = null;

        showValidationMessage(

            error.message,

            false

        );

    } finally {

        validationInProgress = false;

        executionElements.validateButton.textContent =
            "Validate Configuration";

        updateExecutionButtons();

    }

}


// ==========================================
// INITIALIZATION
// ==========================================

function initializeExecutionSettings() {

    executionElements = {

        functionalVerification:

            document.getElementById(
                "run-functional-verification"
            ),

        verificationAvailability:

            document.getElementById(
                "verification-availability"
            ),

        designExploration:

            document.getElementById(
                "run-design-exploration"
            ),

        automaticSelectionOption:

            document.getElementById(
                "automatic-selection-option"
            ),

        automaticSelectionAuthorization:

            document.getElementById(
                "automatic-selection-authorized"
            ),

        dutInstanceSetting:

            document.getElementById(
                "dut-instance-setting"
            ),

        dutInstance:

            document.getElementById(
                "dut-instance-path"
            ),

        validationMessage:

            document.getElementById(
                "execution-validation-message"
            ),

        validateButton:

            document.getElementById(
                "validate-configuration"
            ),

        runButton:

            document.getElementById(
                "run-analysis"
            )

    };

    executionElements.validateButton
        .addEventListener(

            "click",

            validateWorkspace

        );

    executionElements.functionalVerification.addEventListener(
        "change",
        () => {
            updateVerificationAvailability();
            invalidateWorkspaceValidation();
        }
    );

    executionElements.designExploration.addEventListener(
        "change",
        () => {
            const enabled = executionElements.designExploration.checked;
            executionElements.automaticSelectionOption.hidden = !enabled;
            if (!enabled) {
                executionElements.automaticSelectionAuthorization.checked = false;
            }
            invalidateWorkspaceValidation();
        }
    );

    executionElements.automaticSelectionOption.hidden =
        !executionElements.designExploration.checked;

    const originalUpdateSummary = updateSummary;

    updateSummary = function (...args) {

        const result =
            originalUpdateSummary.apply(
                this,
                args
            );

        updateVerificationAvailability();

        invalidateWorkspaceValidation();

        return result;

    };

    document.querySelectorAll(

        ".workspace-primary input, " +

        ".workspace-primary select, " +

        ".workspace-primary textarea"

    ).forEach(element => {

        element.addEventListener(

            "input",

            invalidateWorkspaceValidation

        );

        element.addEventListener(

            "change",

            invalidateWorkspaceValidation

        );

    });

    document.querySelectorAll(

        ".workspace-primary button"

    ).forEach(button => {

        if (

            button ===
                executionElements.validateButton ||

            button ===
                executionElements.runButton

        ) {

            return;

        }

        button.addEventListener(

            "click",

            invalidateWorkspaceValidation

        );

    });

    updateVerificationAvailability();

    updateExecutionButtons();

}


document.addEventListener(

    "DOMContentLoaded",

    initializeExecutionSettings

);
