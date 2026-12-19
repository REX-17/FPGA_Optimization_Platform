"use strict";


const extendedElements = {};

let selectedConstraintFile = null;

let previousDeviceKey = "";

let previousDesignSource = "";

let previousSelectedSample = null;


function showExtendedError(section, message) {

    const element = getElement(
        `${section}-settings-error`
    );

    element.textContent = message;

    element.hidden = !message;

}


function clearConstraintFile() {

    selectedConstraintFile = null;

    extendedElements.constraintFile.value = "";

    renderConstraintFile();

}


function renderConstraintFile() {

    extendedElements.constraintList.replaceChildren();

    if (selectedConstraintFile) {

        extendedElements.constraintList.appendChild(

            createFileItem(
                selectedConstraintFile.name,
                formatFileSize(
                    selectedConstraintFile.size
                )
            )

        );

    }

    setText(

        "implementation-mode",

        selectedConstraintFile

            ? "Physical Constraints Provided"

            : "Analysis Only"

    );

}


function handleConstraintSelection() {

    showExtendedError("optional", "");

    const file =
        extendedElements.constraintFile.files[0];

    selectedConstraintFile = null;

    if (!file) {

        renderConstraintFile();

        return;

    }

    const profile =
        fpgaSettingsState.selectedDeviceProfile;

    const extension =
        profile?.toolchain?.constraint_extension;

    if (
        !extension ||
        !file.name.toLowerCase().endsWith(
            extension.toLowerCase()
        ) ||
        file.size === 0
    ) {

        clearConstraintFile();

        showExtendedError(

            "optional",

            `Select a valid, non-empty ${extension || ""} constraint file.`

        );

        return;

    }

    selectedConstraintFile = file;

    renderConstraintFile();

}


function updateResourceControl(
    resource,
    supported,
    resetValue
) {

    const group = getElement(
        `resource-${resource}-group`
    );

    const input = getElement(
        `resource-${resource}`
    );

    group.hidden = !supported;

    input.disabled = !supported;

    if (!supported || resetValue) {

        input.value = 100;

    }

}


function updateMappingControl(
    element,
    supported,
    resetValue
) {

    element.disabled = !supported;

    if (!supported) {

        element.value = "Unsupported";

    } else if (
        resetValue ||
        element.value === "Unsupported"
    ) {

        element.value = "Auto";

    }

}


function updateDeviceDependentSettings() {

    const profile =
        fpgaSettingsState.selectedDeviceProfile;

    const family =
        fpgaSettingsState.family;

    const device =
        fpgaSettingsState.device;

    const deviceKey =
        `${family}:${device}`;

    const deviceChanged =
        deviceKey !== previousDeviceKey;

    previousDeviceKey = deviceKey;

    const capabilities =
        profile?.capabilities || {};

    const dspSupported =
        Boolean(capabilities.dsp_supported);

    const bramSupported =
        Boolean(capabilities.bram_supported);


    updateResourceControl(
        "dsp",
        dspSupported,
        deviceChanged
    );

    updateResourceControl(
        "bram",
        bramSupported,
        deviceChanged
    );


    updateMappingControl(
        extendedElements.dspMapping,
        dspSupported,
        deviceChanged
    );

    updateMappingControl(
        extendedElements.bramMapping,
        bramSupported,
        deviceChanged
    );


    const ecp5Selected =
        Boolean(profile) && family === "ECP5";

    extendedElements.speedGradeGroup.hidden =
        !ecp5Selected;

    extendedElements.speedGrade.disabled =
        !ecp5Selected;

    if (!ecp5Selected || deviceChanged) {

        extendedElements.speedGrade.value = "";

    }

    if (deviceChanged) {

        extendedElements.package.value = "";

        clearConstraintFile();

    }


    const extension =
        profile?.toolchain?.constraint_extension;

    extendedElements.constraintFile.disabled =
        !extension;

    extendedElements.constraintFile.accept =
        extension || ".lpf,.pcf";

    setText(

        "constraint-format-description",

        extension

            ? `Supported constraint format: ${extension}`

            : "Select an FPGA device first."

    );

}


function updateParameterDefaults() {

    const sampleMode =
        workspaceState.designSource === "sample";

    const sample =
        workspaceState.selectedSample;

    const sourceChanged =
        workspaceState.designSource !==
        previousDesignSource;

    const sampleChanged =
        sample !== previousSelectedSample;

    previousDesignSource =
        workspaceState.designSource;

    previousSelectedSample = sample;

    if (sourceChanged || sampleChanged) {

        extendedElements.overrides.value = "";

        extendedElements.ranges.value = "";

        clearConstraintFile();

    }

    const defaults = sampleMode

        ? workspaceState.parameterDefaults

        : {};

    const entries = Object.entries(
        defaults || {}
    );

    setText(

        "parameter-defaults-display",

        entries.length

            ? "Registered RTL defaults: " +
              entries.map(([name, value]) => {

                  return `${name} = ${value}`;

              }).join(", ")

            : "No parameter defaults currently listed."

    );

}


function parseParameterValue(value) {

    const text = value.trim();

    if (!/^[+-]?\d+$/.test(text)) {

        throw new Error(
            `Invalid integer parameter value: ${text}`
        );

    }

    const number = Number(text);

    if (!Number.isSafeInteger(number)) {

        throw new Error(
            `Parameter value outside supported range: ${text}`
        );

    }

    return number;

}


function parseParameterAssignments(
    text,
    rangeMode = false
) {

    const result = Object.create(null);

    const lines = text.split(/\r?\n/);

    lines.forEach((rawLine, index) => {

        const line = rawLine.trim();

        if (!line) {

            return;

        }

        const match = line.match(
            /^([A-Za-z_][A-Za-z0-9_$]*)\s*=\s*(.+)$/
        );

        if (!match) {

            throw new Error(
                `Invalid parameter assignment on line ${index + 1}.`
            );

        }

        const name = match[1];

        const value = match[2];

        if (Object.hasOwn(result, name)) {

            throw new Error(
                `Duplicate parameter assignment: ${name}`
            );

        }

        if (rangeMode) {

            const values = value.split(",").map(
                parseParameterValue
            );

            const uniqueValues = [...new Set(values)];

            if (uniqueValues.length < 2) {

                throw new Error(
                    `Provide at least two distinct values for ${name}.`
                );

            }

            result[name] = uniqueValues;

        } else {

            result[name] =
                parseParameterValue(value);

        }

    });

    return result;

}


function readResourceLimit(id) {

    const element = getElement(id);

    const value = element.valueAsNumber;

    if (
        !Number.isFinite(value) ||
        value < 0 ||
        value > 100
    ) {

        throw new Error(
            `Resource limit must be between 0 and 100: ${id}`
        );

    }

    return value;

}


function getOptionalConfiguration() {

    const overrides =
        parseParameterAssignments(

            extendedElements.overrides.value

        );

    const ranges =
        parseParameterAssignments(

            extendedElements.ranges.value,

            true

        );

    const profile =
        fpgaSettingsState.selectedDeviceProfile;

    const capabilities =
        profile?.capabilities || {};

    const limits = {

        LUT: readResourceLimit("resource-lut"),

        FF: readResourceLimit("resource-ff")

    };

    if (capabilities.dsp_supported) {

        limits.DSP =
            readResourceLimit("resource-dsp");

    }

    if (capabilities.bram_supported) {

        limits.BRAM =
            readResourceLimit("resource-bram");

    }

    return {

        rtl_parameters: {

            overrides: overrides,

            exploration_ranges: ranges

        },

        resource_limits_percent: limits,

        constraint_file: selectedConstraintFile,

        analysis_only: !selectedConstraintFile

    };

}


function readInteger(
    element,
    minimum,
    maximum,
    name
) {

    const value = element.valueAsNumber;

    if (
        !Number.isSafeInteger(value) ||
        value < minimum ||
        value > maximum
    ) {

        throw new Error(

            `${name} must be an integer between ` +
            `${minimum} and ${maximum}.`

        );

    }

    return value;

}


function getAdvancedConfiguration() {

    const profile =
        fpgaSettingsState.selectedDeviceProfile;

    if (!profile) {

        throw new Error(
            "Select a valid FPGA device first."
        );

    }

    const capabilities =
        profile.capabilities || {};

    const packageName =
        extendedElements.package.value.trim();

    if (
        packageName &&
        !/^[A-Za-z0-9_-]+$/.test(packageName)
    ) {

        throw new Error(
            "Invalid FPGA package format."
        );

    }

    const strategy =
        extendedElements.explorationStrategy.value;

    if (!["Quick", "Exhaustive"].includes(strategy)) {

        throw new Error(
            "Invalid exploration strategy."
        );

    }

    return {

        package: packageName || null,

        speed_grade:

            fpgaSettingsState.family === "ECP5"

                ? extendedElements.speedGrade.value || null

                : null,

        synthesis_strategy: "Default",

        dsp_mapping:

            capabilities.dsp_supported

                ? extendedElements.dspMapping.value

                : "Unsupported",

        bram_mapping:

            capabilities.bram_supported

                ? extendedElements.bramMapping.value

                : "Unsupported",

        pnr_effort: "Standard",

        max_iterations: readInteger(

            extendedElements.maximumIterations,

            1,

            1000,

            "Maximum iterations"

        ),

        exploration_strategy: strategy,

        placement_seed: readInteger(

            extendedElements.placementSeed,

            1,

            2147483647,

            "Placement seed"

        )

    };

}


function updateExplorationDescription() {

    const strategy =
        extendedElements.explorationStrategy.value;

    setText(

        "exploration-description",

        strategy === "Exhaustive"

            ? "Evaluate a broader candidate space within " +
              "the configured iteration limit."

            : "Evaluate a focused set of candidate configurations."

    );

}


function restoreAdvancedDefaults() {

    extendedElements.package.value = "";

    extendedElements.speedGrade.value = "";

    extendedElements.placementSeed.value = 1;

    extendedElements.maximumIterations.value = 20;

    extendedElements.explorationStrategy.value =
        "Quick";

    const capabilities =

        fpgaSettingsState
            .selectedDeviceProfile
            ?.capabilities || {};

    updateMappingControl(

        extendedElements.dspMapping,

        Boolean(capabilities.dsp_supported),

        true

    );

    updateMappingControl(

        extendedElements.bramMapping,

        Boolean(capabilities.bram_supported),

        true

    );

    updateExplorationDescription();

    showExtendedError("advanced", "");

}


function connectExtendedSettings() {

    const originalFPGAUpdate =
        updateFPGASettings;

    updateFPGASettings = function () {

        originalFPGAUpdate();

        updateDeviceDependentSettings();

    };


    const originalSummaryUpdate =
        updateSummary;

    updateSummary = function () {

        originalSummaryUpdate();

        updateParameterDefaults();

    };

}


function initializeExtendedSettings() {

    extendedElements.overrides =
        getElement("parameter-overrides");

    extendedElements.ranges =
        getElement("parameter-ranges");

    extendedElements.constraintFile =
        getElement("constraint-file");

    extendedElements.constraintList =
        getElement("constraint-file-list");

    extendedElements.package =
        getElement("fpga-package");

    extendedElements.speedGrade =
        getElement("speed-grade");

    extendedElements.speedGradeGroup =
        getElement("speed-grade-group");

    extendedElements.dspMapping =
        getElement("dsp-mapping");

    extendedElements.bramMapping =
        getElement("bram-mapping");

    extendedElements.placementSeed =
        getElement("placement-seed");

    extendedElements.explorationStrategy =
        getElement("exploration-strategy");

    extendedElements.maximumIterations =
        getElement("maximum-iterations");


    extendedElements.constraintFile.addEventListener(

        "change",

        handleConstraintSelection

    );


    extendedElements.explorationStrategy.addEventListener(

        "change",

        updateExplorationDescription

    );


    getElement(
        "restore-advanced-defaults"
    ).addEventListener(

        "click",

        restoreAdvancedDefaults

    );


    [
        extendedElements.overrides,

        extendedElements.ranges

    ].forEach(element => {

        element.addEventListener("blur", () => {

            try {

                parseParameterAssignments(

                    extendedElements.overrides.value

                );

                parseParameterAssignments(

                    extendedElements.ranges.value,

                    true

                );

                showExtendedError("optional", "");

            } catch (error) {

                showExtendedError(

                    "optional",

                    error.message

                );

            }

        });

    });


    connectExtendedSettings();

    updateDeviceDependentSettings();

    updateParameterDefaults();

    updateExplorationDescription();

}


document.addEventListener(

    "DOMContentLoaded",

    initializeExtendedSettings

);