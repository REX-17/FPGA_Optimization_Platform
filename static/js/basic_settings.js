"use strict";


const fpgaSettingsState = {

    families: [],

    registryLoaded: false,

    family: "",

    device: "",

    targetFrequency: 50,

    objective: "balanced",

    selectedDeviceProfile: null

};


const fpgaElements = {};


const objectiveDescriptions = {

    balanced:
        "Balance timing performance and hardware " +
        "resource utilization.",

    performance:
        "Prioritize higher operating frequency " +
        "and improved timing performance.",

    area:
        "Prioritize reduced hardware resource utilization " +
        "while respecting design requirements."

};


function showSettingsError(message) {

    fpgaElements.error.textContent = message;

    fpgaElements.error.hidden = false;

}


function clearSettingsError() {

    fpgaElements.error.textContent = "";

    fpgaElements.error.hidden = true;

}


function createSelectOption(value, label) {

    const option = document.createElement("option");

    option.value = value;

    option.textContent = label;

    return option;

}


async function loadFPGARegistry() {

    clearSettingsError();

    fpgaElements.family.disabled = true;

    fpgaElements.device.disabled = true;

    try {

        const response = await fetch("/api/devices");

        const data = await response.json();

        if (!response.ok || data.status !== "SUCCESS") {

            throw new Error(
                data.message ||
                "Unable to retrieve FPGA devices."
            );

        }

        fpgaSettingsState.families = data.families;

        fpgaSettingsState.registryLoaded = true;

        fpgaElements.family.replaceChildren();

        fpgaElements.family.appendChild(

            createSelectOption(
                "",
                "Select FPGA family"
            )

        );

        data.families.forEach(family => {

            fpgaElements.family.appendChild(

                createSelectOption(
                    family.name,
                    `Lattice ${family.name}`
                )

            );

        });

        fpgaElements.family.disabled = false;

        if (workspaceState.recommendedSettings) {

            applyRecommendedSettings();

        } else {

            updateFPGASettings();

        }

    } catch (error) {

        fpgaSettingsState.registryLoaded = false;

        showSettingsError(error.message);

    }

}


function populateDeviceOptions(
    familyName,
    preferredDevice = ""
) {

    fpgaElements.device.replaceChildren();

    fpgaElements.device.appendChild(

        createSelectOption(
            "",
            familyName
                ? "Select FPGA device"
                : "Select family first"
        )

    );

    const family = fpgaSettingsState.families.find(

        item => item.name === familyName

    );

    if (!family) {

        fpgaElements.device.disabled = true;

        return;

    }

    family.devices.forEach(device => {

        fpgaElements.device.appendChild(

            createSelectOption(
                device.name,
                device.name
            )

        );

    });

    fpgaElements.device.disabled = false;

    if (
        family.devices.some(
            device => device.name === preferredDevice
        )
    ) {

        fpgaElements.device.value = preferredDevice;

    }

}


function getSelectedDeviceProfile() {

    const family = fpgaSettingsState.families.find(

        item => item.name === fpgaSettingsState.family

    );

    if (!family) {

        return null;

    }

    return family.devices.find(

        device => device.name === fpgaSettingsState.device

    ) || null;

}


function renderDeviceCapabilities() {

    const profile =
        fpgaSettingsState.selectedDeviceProfile;

    fpgaElements.capabilities.hidden = !profile;

    if (!profile) {

        return;

    }

    const capabilities = profile.capabilities || {};

    const toolchain = profile.toolchain || {};

    setText(
        "capability-dsp",
        capabilities.dsp_supported
            ? "Supported"
            : "Not supported"
    );

    setText(
        "capability-bram",
        capabilities.bram_supported
            ? "Supported"
            : "Not supported"
    );

    setText(
        "capability-constraints",
        toolchain.constraint_extension || "Not specified"
    );

    setText(
        "capability-bitstream",
        toolchain.bitstream_extension || "Not specified"
    );

    setText(

        "device-validation-note",

        profile.validated

            ? "This device is marked as implementation-tested " +
              "in the platform registry."

            : "This device is supported but is not marked " +
              "as implementation-tested in the platform registry."

    );

}


function updateFPGASettings() {

    fpgaSettingsState.family =
        fpgaElements.family.value;

    fpgaSettingsState.device =
        fpgaElements.device.value;

    fpgaSettingsState.targetFrequency =
        fpgaElements.frequency.valueAsNumber;

    fpgaSettingsState.objective =
        fpgaElements.objective.value;

    fpgaSettingsState.selectedDeviceProfile =
        getSelectedDeviceProfile();

    setText(
        "objective-description",
        objectiveDescriptions[
            fpgaSettingsState.objective
        ] || ""
    );

    renderDeviceCapabilities();

    updateFPGASettingsSummary();

}


function updateFPGASettingsSummary() {

    const frequency =
        fpgaSettingsState.targetFrequency;

    setText(
        "summary-family",
        fpgaSettingsState.family || "Not selected"
    );

    setText(
        "summary-device",
        fpgaSettingsState.device || "Not selected"
    );

    setText(
        "summary-frequency",

        Number.isFinite(frequency) && frequency > 0

            ? `${frequency} MHz`

            : "Not configured"
    );

    setText(
        "summary-objective",
        capitalize(fpgaSettingsState.objective)
    );

}


function applyRecommendedSettings() {

    const settings =
        workspaceState.recommendedSettings;

    if (
        !settings ||
        !fpgaSettingsState.registryLoaded
    ) {

        return;

    }

    clearSettingsError();

    fpgaElements.family.value = settings.family;

    populateDeviceOptions(
        settings.family,
        settings.device
    );

    fpgaElements.frequency.value =
        settings.target_frequency_mhz;

    fpgaElements.objective.value =
        settings.optimisation_objective;

    updateFPGASettings();

}


function resetBasicSettings() {

    fpgaElements.family.value = "";

    populateDeviceOptions("");

    fpgaElements.frequency.value = 50;

    fpgaElements.objective.value = "balanced";

    updateFPGASettings();

}


function getBasicFPGAConfiguration() {

    const frequency =
        fpgaSettingsState.targetFrequency;

    if (
        !fpgaSettingsState.registryLoaded ||
        !fpgaSettingsState.selectedDeviceProfile
    ) {

        throw new Error(
            "Select a valid FPGA family and device."
        );

    }

    if (
        !Number.isFinite(frequency) ||
        frequency < 0.001
    ) {

        throw new Error(
            "Enter a target frequency of at least 0.001 MHz."
        );

    }

    if (
        !Object.hasOwn(
            objectiveDescriptions,
            fpgaSettingsState.objective
        )
    ) {

        throw new Error(
            "Select a valid optimization goal."
        );

    }

    return {

        family: fpgaSettingsState.family,

        device: fpgaSettingsState.device,

        target_frequency_mhz: frequency,

        optimisation_objective:
            fpgaSettingsState.objective

    };

}


/*
 * Connect the existing workspace summary to
 * the editable FPGA configuration.
 */

function connectWorkspaceSettings() {

    const originalUpdateSummary = updateSummary;

    let previousSource = workspaceState.designSource;

    let previousSample = workspaceState.selectedSample;

    updateSummary = function () {

        originalUpdateSummary();

        const currentSource =
            workspaceState.designSource;

        const currentSample =
            workspaceState.selectedSample;

        const sourceChanged =
            currentSource !== previousSource;

        const sampleChanged =
            currentSample !== previousSample;

        previousSource = currentSource;

        previousSample = currentSample;

        const sampleMode =
            currentSource === "sample";

        fpgaElements.sampleActions.hidden =
            !sampleMode || !currentSample;

        if (sourceChanged || sampleChanged) {

            if (
                sampleMode &&
                currentSample &&
                workspaceState.recommendedSettings
            ) {

                applyRecommendedSettings();

            } else {

                resetBasicSettings();

            }

        }

        updateFPGASettingsSummary();

    };

}


function initializeBasicSettings() {

    fpgaElements.family =
        getElement("fpga-family");

    fpgaElements.device =
        getElement("fpga-device");

    fpgaElements.frequency =
        getElement("target-frequency");

    fpgaElements.objective =
        getElement("optimization-goal");

    fpgaElements.capabilities =
        getElement("device-capabilities");

    fpgaElements.sampleActions =
        getElement("sample-settings-actions");

    fpgaElements.restoreButton =
        getElement("restore-recommended-settings");

    fpgaElements.error =
        getElement("basic-settings-error");


    fpgaElements.family.addEventListener(

        "change",

        () => {

            clearSettingsError();

            populateDeviceOptions(
                fpgaElements.family.value
            );

            updateFPGASettings();

        }

    );


    fpgaElements.device.addEventListener(

        "change",

        () => {

            clearSettingsError();

            updateFPGASettings();

        }

    );


    fpgaElements.frequency.addEventListener(

        "input",

        updateFPGASettings

    );


    fpgaElements.objective.addEventListener(

        "change",

        updateFPGASettings

    );


    fpgaElements.restoreButton.addEventListener(

        "click",

        applyRecommendedSettings

    );


    connectWorkspaceSettings();

    updateFPGASettings();

    loadFPGARegistry();

}


document.addEventListener(

    "DOMContentLoaded",

    initializeBasicSettings

);