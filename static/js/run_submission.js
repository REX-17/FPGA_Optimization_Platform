"use strict";


// ==========================================
// BUILD MULTIPART SUBMISSION
// ==========================================

function buildRunSubmissionData(configuration) {

    const formData = new FormData();

    formData.append(

        "configuration",

        JSON.stringify(configuration)

    );

    const design = getDesignConfiguration();

    if (!design) {

        throw new Error(
            "Design configuration is unavailable."
        );

    }

    if (design.source === "UPLOADED_RTL") {

        if (
            !Array.isArray(design.rtl_files) ||
            design.rtl_files.length === 0
        ) {

            throw new Error(
                "No RTL files selected."
            );

        }

        design.rtl_files.forEach(file => {

            formData.append(

                "rtl_files",

                file,

                file.name

            );

        });

        if (design.testbench) {

            formData.append(

                "testbench",

                design.testbench,

                design.testbench.name

            );

        }

    }

    const optional =
        getOptionalConfiguration();

    if (optional.constraint_file) {

        formData.append(

            "constraint_file",

            optional.constraint_file,

            optional.constraint_file.name

        );

    }

    return formData;

}


// ==========================================
// LOCK WORKSPACE DURING SUBMISSION
// ==========================================

let submissionLockedElements = [];


function lockWorkspaceForSubmission() {

    submissionLockedElements = [];

    document.querySelectorAll(

        ".workspace-primary input, " +

        ".workspace-primary select, " +

        ".workspace-primary textarea, " +

        ".workspace-primary button"

    ).forEach(element => {

        submissionLockedElements.push({

            element: element,

            previouslyDisabled: element.disabled

        });

        element.disabled = true;

    });

}


function unlockWorkspaceAfterSubmission() {

    submissionLockedElements.forEach(record => {

        record.element.disabled =
            record.previouslyDisabled;

    });

    submissionLockedElements = [];

    updateVerificationAvailability();

    updateExecutionButtons();

}


// ==========================================
// SUBMIT FPGA ANALYSIS RUN
// ==========================================

async function submitAnalysisRun() {

    if (
        submissionInProgress ||
        validationInProgress
    ) {

        return;

    }

    if (

        validatedWorkspaceConfiguration === null ||

        validatedConfigurationRevision !==
            workspaceConfigurationRevision

    ) {

        showValidationMessage(

            "Validate the configuration before running analysis.",

            false

        );

        return;

    }

    let formData;

    try {

        const configuration =
            collectWorkspaceConfiguration();

        if (

            JSON.stringify(configuration) !==

            JSON.stringify(
                validatedWorkspaceConfiguration
            )

        ) {

            invalidateWorkspaceValidation();

            throw new Error(

                "Configuration has changed. " +

                "Please validate again."

            );

        }

        formData =
            buildRunSubmissionData(configuration);

    } catch (error) {

        showValidationMessage(

            error.message,

            false

        );

        return;

    }

    submissionInProgress = true;

    lockWorkspaceForSubmission();

    updateExecutionButtons();

    executionElements.runButton.textContent =
        "Submitting Run...";

    showValidationMessage(

        "Preparing files and submitting the analysis run...",

        true

    );

    let redirecting = false;

    try {

        const response = await fetch(

            "/api/runs",

            {

                method: "POST",

                body: formData,

                headers: {

                    "Accept": "application/json"

                }

            }

        );

        let result;

        try {

            result = await response.json();

        } catch (error) {

            throw new Error(

                `Invalid server response (HTTP ${response.status}). ` +

                "The submission outcome could not be confirmed."

            );

        }

        if (

            !response.ok ||

            result.status !== "SUCCESS"

        ) {

            throw new Error(

                result.message ||

                "Analysis submission failed."

            );

        }

        if (

            typeof result.run_id !== "string" ||

            typeof result.progress_url !== "string"

        ) {

            throw new Error(

                "The server did not return valid run information."

            );

        }

        const progressUrl = new URL(

            result.progress_url,

            window.location.origin

        );

        if (

            progressUrl.origin !==
                window.location.origin

        ) {

            throw new Error(

                "Invalid run progress URL."

            );

        }

        executionElements.runButton.textContent =
            "Opening Run Progress...";

        showValidationMessage(

            "Analysis run submitted successfully.",

            true

        );

        window.location.assign(
            progressUrl.href
        );

        redirecting = true;

    } catch (error) {

        invalidateWorkspaceValidation();

        showValidationMessage(

            error.message +

            " Check whether a run was created before submitting again.",

            false

        );

    } finally {

        if (!redirecting) {

            submissionInProgress = false;

            unlockWorkspaceAfterSubmission();

            executionElements.runButton.textContent =
                "Run Analysis";

            updateExecutionButtons();

        }

    }

}


// ==========================================
// INITIALIZATION
// ==========================================

function initializeRunSubmission() {

    const button =
        document.getElementById(
            "run-analysis"
        );

    if (!button) {

        return;

    }

    button.addEventListener(

        "click",

        submitAnalysisRun

    );

}


document.addEventListener(

    "DOMContentLoaded",

    initializeRunSubmission

);