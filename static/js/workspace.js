"use strict";


const workspaceState = {

    designSource: "upload",

    rtlFiles: [],

    testbenchFile: null,

    topModule: "",

    testbenchTopModule: "",

    selectedSample: null,

    recommendedSettings: null,

    parameterDefaults: {}

};


const elements = {};

let sampleLibraryLoaded = false;

let sampleRequestVersion = 0;


function getElement(id) {

    return document.getElementById(id);

}


function setText(id, value) {

    const element = getElement(id);

    if (element) {

        element.textContent = value;

    }

}


function showError(message) {

    elements.error.textContent = message;

    elements.error.hidden = false;

}


function clearError() {

    elements.error.textContent = "";

    elements.error.hidden = true;

}


function isRTLFile(file) {

    return /\.(v|sv)$/i.test(file.name);

}


function formatFileSize(bytes) {

    if (bytes < 1024) {

        return `${bytes} B`;

    }

    if (bytes < 1024 * 1024) {

        return `${(bytes / 1024).toFixed(1)} KB`;

    }

    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;

}


function createFileItem(name, detail = "") {

    const item = document.createElement("div");

    item.className = "file-item";

    const fileName = document.createElement("span");

    fileName.className = "file-name";

    fileName.textContent = name;

    item.appendChild(fileName);

    if (detail) {

        const fileDetail = document.createElement("span");

        fileDetail.className = "file-detail";

        fileDetail.textContent = detail;

        item.appendChild(fileDetail);

    }

    return item;

}


function renderUploadedFiles() {

    elements.rtlFileList.replaceChildren();

    workspaceState.rtlFiles.forEach(file => {

        elements.rtlFileList.appendChild(

            createFileItem(
                file.name,
                formatFileSize(file.size)
            )

        );

    });

    elements.testbenchFileList.replaceChildren();

    if (workspaceState.testbenchFile) {

        const file = workspaceState.testbenchFile;

        elements.testbenchFileList.appendChild(

            createFileItem(
                file.name,
                formatFileSize(file.size)
            )

        );

    }

}


function handleRTLSelection() {

    clearError();

    const files = Array.from(
        elements.rtlFiles.files
    );

    const invalidFile = files.find(file => {

        return !isRTLFile(file) || file.size === 0;

    });

    if (invalidFile) {

        elements.rtlFiles.value = "";

        workspaceState.rtlFiles = [];

        showError(
            `Invalid or empty RTL file: ${invalidFile.name}`
        );

    } else {

        const names = files.map(file => {

            return file.name.toLowerCase();

        });

        if (new Set(names).size !== names.length) {

            elements.rtlFiles.value = "";

            workspaceState.rtlFiles = [];

            showError(
                "Duplicate RTL filenames are not allowed."
            );

        } else {

            workspaceState.rtlFiles = files;

        }

    }

    renderUploadedFiles();

    updateSummary();

}


function handleTestbenchSelection() {

    clearError();

    const file = elements.testbenchFile.files[0];

    workspaceState.testbenchFile = null;

    if (file) {

        if (!isRTLFile(file) || file.size === 0) {

            elements.testbenchFile.value = "";

            showError(
                "Select a valid, non-empty Verilog testbench."
            );

        } else {

            workspaceState.testbenchFile = file;

        }

    }

    elements.testbenchModuleGroup.hidden =
        !workspaceState.testbenchFile;

    if (!workspaceState.testbenchFile) {

        elements.uploadTestbenchTop.value = "";

        workspaceState.testbenchTopModule = "";

    }

    renderUploadedFiles();

    updateSummary();

}


function updateSummary() {

    if (workspaceState.designSource === "upload") {

        setText(
            "summary-design",
            workspaceState.rtlFiles.length
                ? "Uploaded RTL"
                : "Not selected"
        );

        setText(
            "summary-rtl-count",
            workspaceState.rtlFiles.length
        );

        setText(
            "summary-top-module",
            workspaceState.topModule || "Not selected"
        );

        setText(
            "summary-testbench",
            workspaceState.testbenchFile
                ? workspaceState.testbenchFile.name
                : "Not selected"
        );

    } else {

        const sample = workspaceState.selectedSample;

        setText(
            "summary-design",
            sample ? sample.name : "Not selected"
        );

        setText(
            "summary-rtl-count",
            sample ? sample.rtl_files.length : 0
        );

        setText(
            "summary-top-module",
            sample ? sample.top_module : "Not selected"
        );

        setText(
            "summary-testbench",
            sample ? "Included" : "Not selected"
        );

    }

    const settings =
        workspaceState.recommendedSettings;

    setText(
        "summary-family",
        settings ? settings.family : "Not selected"
    );

    setText(
        "summary-device",
        settings ? settings.device : "Not selected"
    );

    setText(
        "summary-frequency",
        settings
            ? `${settings.target_frequency_mhz} MHz`
            : "Not configured"
    );

    setText(
        "summary-objective",
        settings
            ? capitalize(settings.optimisation_objective)
            : "Not configured"
    );

}


function capitalize(value) {

    const text = String(value || "");

    return text.charAt(0).toUpperCase() + text.slice(1);

}


function selectDesignSource(source) {

    if (!["upload", "sample"].includes(source)) {

        return;

    }

    sampleRequestVersion++;

    clearError();

    workspaceState.designSource = source;

    const uploadMode = source === "upload";

    elements.uploadPanel.hidden = !uploadMode;

    elements.samplePanel.hidden = uploadMode;

    elements.uploadButton.classList.toggle(
        "selected",
        uploadMode
    );

    elements.sampleButton.classList.toggle(
        "selected",
        !uploadMode
    );

    elements.uploadButton.setAttribute(
        "aria-pressed",
        String(uploadMode)
    );

    elements.sampleButton.setAttribute(
        "aria-pressed",
        String(!uploadMode)
    );

    if (uploadMode) {

        workspaceState.recommendedSettings = null;

        workspaceState.parameterDefaults = {};

    } else {

        const sample = workspaceState.selectedSample;

        workspaceState.recommendedSettings =
            sample ? {...sample.recommended_settings} : null;

        workspaceState.parameterDefaults =
            sample ? {...sample.parameters} : {};

        if (!sampleLibraryLoaded) {

            loadSampleLibrary();

        } else if (
            elements.sampleSelect.value &&
            (
                !sample ||
                sample.id !== elements.sampleSelect.value
            )
        ) {

            loadSelectedSample();

        }

    }

    updateSummary();

}


async function loadSampleLibrary() {

    elements.sampleSelect.disabled = true;

    elements.sampleLoading.textContent =
        "Loading sample library...";

    try {

        const response = await fetch("/api/samples");

        const data = await response.json();

        if (!response.ok || data.status !== "SUCCESS") {

            throw new Error(
                data.message || "Unable to load samples."
            );

        }

        elements.sampleSelect.replaceChildren();

        const placeholder =
            document.createElement("option");

        placeholder.value = "";

        placeholder.textContent =
            "Select a sample design";

        elements.sampleSelect.appendChild(placeholder);

        const difficulties = [
            "Beginner",
            "Intermediate",
            "Advanced"
        ];

        difficulties.forEach(difficulty => {

            const group =
                document.createElement("optgroup");

            group.label = difficulty;

            data.samples
                .filter(sample => {

                    return sample.difficulty === difficulty;

                })
                .forEach(sample => {

                    const option =
                        document.createElement("option");

                    option.value = sample.id;

                    option.textContent = sample.name;

                    group.appendChild(option);

                });

            if (group.children.length) {

                elements.sampleSelect.appendChild(group);

            }

        });

        sampleLibraryLoaded = true;

        elements.sampleLoading.textContent =
            `${data.samples.length} sample designs available.`;

    } catch (error) {

        elements.sampleLoading.textContent =
            "Sample library unavailable. Switch to upload " +
            "and back to retry.";

        if (workspaceState.designSource === "sample") {

            showError(error.message);

        }

    } finally {

        elements.sampleSelect.disabled = false;

    }

}


function addRecommendation(label, value) {

    const item = document.createElement("div");

    item.className = "recommendation-item";

    const title = document.createElement("span");

    title.textContent = label;

    const content = document.createElement("strong");

    content.textContent = value;

    item.append(title, content);

    elements.sampleRecommendations.appendChild(item);

}


function renderSample(sample) {

    setText("sample-name", sample.name);

    setText("sample-difficulty", sample.difficulty);

    setText("sample-description", sample.description);

    elements.sampleDifficulty.dataset.difficulty =
        sample.difficulty.toLowerCase();

    elements.sampleObjectives.replaceChildren();

    sample.learning_objectives.forEach(objective => {

        const item = document.createElement("li");

        item.textContent = objective;

        elements.sampleObjectives.appendChild(item);

    });

    elements.sampleRTLFiles.replaceChildren();

    sample.rtl_files.forEach(file => {

        elements.sampleRTLFiles.appendChild(

            createFileItem(
                file.split("/").pop(),
                "RTL"
            )

        );

    });

    elements.sampleTestbench.replaceChildren();

    elements.sampleTestbench.appendChild(

        createFileItem(
            sample.testbench.split("/").pop(),
            "Testbench"
        )

    );

    elements.sampleTopModule.value =
        sample.top_module;

    elements.sampleTestbenchTop.value =
        sample.testbench_top_module;

    elements.sampleRecommendations.replaceChildren();

    const settings = sample.recommended_settings;

    addRecommendation("FPGA Family", settings.family);

    addRecommendation("Device", settings.device);

    addRecommendation(
        "Target Frequency",
        `${settings.target_frequency_mhz} MHz`
    );

    addRecommendation(
        "Optimization Goal",
        capitalize(settings.optimisation_objective)
    );

    const parameters = Object.entries(
        sample.parameters || {}
    );

    setText(

        "sample-parameters",

        parameters.length

            ? parameters.map(([name, value]) => {

                return `${name} = ${value}`;

            }).join(", ")

            : "No parameter defaults listed in the registry."

    );

    elements.sampleDetails.hidden = false;

}


async function loadSelectedSample() {

    clearError();

    const requestVersion = ++sampleRequestVersion;

    const sampleId = elements.sampleSelect.value;

    workspaceState.selectedSample = null;

    workspaceState.recommendedSettings = null;

    workspaceState.parameterDefaults = {};

    elements.sampleDetails.hidden = true;

    elements.sampleLoading.textContent = "";

    updateSummary();

    if (!sampleId) {

        return;

    }

    elements.sampleLoading.textContent =
        "Loading selected design...";

    try {

        const response = await fetch(
            `/api/samples/${encodeURIComponent(sampleId)}`
        );

        const data = await response.json();

        if (
            requestVersion !== sampleRequestVersion ||
            workspaceState.designSource !== "sample"
        ) {

            return;

        }

        if (!response.ok || data.status !== "SUCCESS") {

            throw new Error(
                data.message || "Unable to load sample."
            );

        }

        const sample = data.sample;

        workspaceState.selectedSample = sample;

        workspaceState.recommendedSettings = {
            ...sample.recommended_settings
        };

        workspaceState.parameterDefaults = {
            ...sample.parameters
        };

        renderSample(sample);

        elements.sampleLoading.textContent = "";

        updateSummary();

    } catch (error) {

        if (
            requestVersion !== sampleRequestVersion ||
            workspaceState.designSource !== "sample"
        ) {

            return;

        }

        elements.sampleLoading.textContent = "";

        showError(error.message);

    }

}


function getDesignConfiguration() {

    if (workspaceState.designSource === "sample") {

        const sample = workspaceState.selectedSample;

        if (!sample) {

            return null;

        }

        return {

            source: "BUILT_IN_SAMPLE",

            sample_id: sample.id,

            top_module: sample.top_module,

            testbench_top_module:
                sample.testbench_top_module,

            recommended_settings: {
                ...workspaceState.recommendedSettings
            },

            parameter_defaults: {
                ...workspaceState.parameterDefaults
            }

        };

    }

    return {

        source: "UPLOADED_RTL",

        rtl_files: [...workspaceState.rtlFiles],

        testbench: workspaceState.testbenchFile,

        top_module: workspaceState.topModule,

        testbench_top_module:
            workspaceState.testbenchTopModule

    };

}


function initializeWorkspace() {

    elements.uploadButton =
        getElement("upload-source-button");

    elements.sampleButton =
        getElement("sample-source-button");

    elements.uploadPanel =
        getElement("upload-design-panel");

    elements.samplePanel =
        getElement("sample-design-panel");

    elements.rtlFiles =
        getElement("rtl-files");

    elements.rtlFileList =
        getElement("rtl-file-list");

    elements.testbenchFile =
        getElement("testbench-file");

    elements.testbenchFileList =
        getElement("testbench-file-list");

    elements.uploadTopModule =
        getElement("upload-top-module");

    elements.uploadTestbenchTop =
        getElement("upload-testbench-top");

    elements.testbenchModuleGroup =
        getElement("testbench-module-group");

    elements.sampleSelect =
        getElement("sample-select");

    elements.sampleLoading =
        getElement("sample-loading-message");

    elements.sampleDetails =
        getElement("sample-details");

    elements.sampleDifficulty =
        getElement("sample-difficulty");

    elements.sampleObjectives =
        getElement("sample-learning-objectives");

    elements.sampleRTLFiles =
        getElement("sample-rtl-files");

    elements.sampleTestbench =
        getElement("sample-testbench");

    elements.sampleTopModule =
        getElement("sample-top-module");

    elements.sampleTestbenchTop =
        getElement("sample-testbench-top");

    elements.sampleRecommendations =
        getElement("sample-recommendations");

    elements.error =
        getElement("design-input-error");


    elements.uploadButton.addEventListener(
        "click",
        () => selectDesignSource("upload")
    );

    elements.sampleButton.addEventListener(
        "click",
        () => selectDesignSource("sample")
    );

    elements.rtlFiles.addEventListener(
        "change",
        handleRTLSelection
    );

    elements.testbenchFile.addEventListener(
        "change",
        handleTestbenchSelection
    );

    elements.uploadTopModule.addEventListener(
        "input",
        event => {

            workspaceState.topModule =
                event.target.value.trim();

            updateSummary();

        }
    );

    elements.uploadTestbenchTop.addEventListener(
        "input",
        event => {

            workspaceState.testbenchTopModule =
                event.target.value.trim();

        }
    );

    elements.sampleSelect.addEventListener(
        "change",
        loadSelectedSample
    );

    updateSummary();

}


document.addEventListener(
    "DOMContentLoaded",
    initializeWorkspace
);