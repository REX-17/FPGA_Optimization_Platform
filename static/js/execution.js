"use strict";


// ==========================================
// EXECUTION CONFIGURATION
// ==========================================

const EXECUTION_POLL_INTERVAL = 2000;

const EXECUTION_LOG_LIMIT = 150;

const EXECUTION_REQUEST_TIMEOUT = 10000;


const executionState = {

    page: null,

    elements: {},

    statusUrl: null,

    logsUrl: null,

    latestStatus: null,

    latestLogs: "",

    pollingTimer: null,

    elapsedTimer: null,

    pollingActive: false,

    pollingInProgress: false

};


// ==========================================
// PIPELINE STAGE DEFINITIONS
// ==========================================

const executionStages = [

    {
        id: "preparation",
        start: 0,
        end: 10
    },

    {
        id: "analysis",
        start: 10,
        end: 80
    },

    {
        id: "handover",
        start: 80,
        end: 83
    },

    {
        id: "deployment",
        start: 83,
        end: 86
    },

    {
        id: "bitstream",
        start: 86,
        end: 89
    },

    {
        id: "report",
        start: 89,
        end: 92
    },

    {
        id: "exports",
        start: 92,
        end: 95
    },

    {
        id: "visualization",
        start: 95,
        end: 98
    }

];


// ==========================================
// ELEMENT INITIALIZATION
// ==========================================

function initializeExecutionElements() {

    executionState.page =
        document.getElementById("execution-page");

    if (!executionState.page) {

        return false;

    }

    executionState.statusUrl =
        executionState.page.dataset.statusUrl;

    executionState.logsUrl =
        executionState.page.dataset.logsUrl;

    const ids = {

        status: "execution-status",

        progressPercent: "execution-progress-percent",

        progressBar: "execution-progress-bar",

        currentStage: "execution-current-stage",

        message: "execution-message",

        createdAt: "execution-created-at",

        startedAt: "execution-started-at",

        updatedAt: "execution-updated-at",

        finishedAt: "execution-finished-at",

        elapsedTime: "execution-elapsed-time",

        connectionWarning: "execution-connection-warning",

        logOutput: "execution-log-output",

        logStatus: "execution-log-status",

        logNote: "execution-log-note",

        autoScroll: "execution-auto-scroll",

        copyLogs: "execution-copy-logs",

        errorPanel: "execution-error-panel",

        errorMessage: "execution-error-message",

        completionPanel: "execution-completion-panel"

    };

    Object.entries(ids).forEach(([key, id]) => {

        executionState.elements[key] =
            document.getElementById(id);

    });

    return true;

}


// ==========================================
// API REQUEST HANDLING
// ==========================================

async function fetchExecutionData(url) {

    const controller = new AbortController();

    const timeout = setTimeout(() => {

        controller.abort();

    }, EXECUTION_REQUEST_TIMEOUT);

    try {

        const response = await fetch(url, {

            method: "GET",

            cache: "no-store",

            headers: {
                "Accept": "application/json"
            },

            signal: controller.signal

        });

        const data = await response.json();

        if (!response.ok || data.status !== "SUCCESS") {

            throw new Error(

                data.message ||
                "Execution data request failed."

            );

        }

        return data;

    } finally {

        clearTimeout(timeout);

    }

}


// ==========================================
// TEXT AND TIME FORMATTING
// ==========================================

function formatExecutionStage(stage) {

    if (!stage) {

        return "Waiting";

    }

    return String(stage)

        .replace(/_/g, " ")

        .toLowerCase()

        .replace(/\b\w/g, character => {

            return character.toUpperCase();

        });

}


function formatExecutionDate(value) {

    if (!value) {

        return "—";

    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {

        return "—";

    }

    return date.toLocaleString();

}


function formatElapsedTime(milliseconds) {

    const totalSeconds = Math.max(

        0,

        Math.floor(milliseconds / 1000)

    );

    const hours = Math.floor(
        totalSeconds / 3600
    );

    const minutes = Math.floor(
        (totalSeconds % 3600) / 60
    );

    const seconds = totalSeconds % 60;

    return [

        hours,

        minutes,

        seconds

    ].map(value => {

        return String(value).padStart(2, "0");

    }).join(":");

}


// ==========================================
// ELAPSED TIME UPDATE
// ==========================================

function updateElapsedTime() {

    const status = executionState.latestStatus;

    const element =
        executionState.elements.elapsedTime;

    if (!status || !status.started_at) {

        element.textContent = "00:00:00";

        return;

    }

    const startedAt = new Date(
        status.started_at
    ).getTime();

    const finishedAt = status.finished_at

        ? new Date(status.finished_at).getTime()

        : Date.now();

    if (

        !Number.isFinite(startedAt) ||

        !Number.isFinite(finishedAt)

    ) {

        element.textContent = "—";

        return;

    }

    element.textContent = formatElapsedTime(

        finishedAt - startedAt

    );

}


// ==========================================
// PIPELINE STAGE STATE UPDATE
// ==========================================

function updatePipelineStages(status) {

    const progress = Number(
        status.progress_percent
    );

    executionStages.forEach(stage => {

        const item = document.querySelector(

            `[data-stage-id="${stage.id}"]`

        );

        if (!item) {

            return;

        }

        const stateElement = item.querySelector(

            ".execution-stage-state"

        );

        let state = "pending";

        let label = "Pending";

        if (status.status === "COMPLETED") {

            state = "completed";

            label = "Completed";

        } else if (progress >= stage.end) {

            state = "completed";

            label = "Completed";

        } else if (

            progress >= stage.start &&

            progress < stage.end

        ) {

            if (status.status === "FAILED") {

                state = "failed";

                label = "Interrupted";

            } else if (

                status.status === "RUNNING"

            ) {

                state = "active";

                label = "In Progress";

            } else if (

                status.status === "QUEUED" &&

                stage.id === "preparation"

            ) {

                state = "pending";

                label = "Queued";

            }

        }

        item.dataset.state = state;

        stateElement.textContent = label;

    });

}


// ==========================================
// EXECUTION STATUS DISPLAY
// ==========================================

function updateExecutionStatus(status) {

    executionState.latestStatus = status;

    const elements = executionState.elements;

    const progress = Math.max(

        0,

        Math.min(

            100,

            Number(status.progress_percent) || 0

        )

    );

    elements.status.textContent =
        status.status;

    elements.status.dataset.status =
        status.status;

    elements.progressPercent.textContent =
        `${progress}%`;

    elements.progressBar.value =
        progress;

    elements.progressBar.dataset.status =
        status.status;

    elements.currentStage.textContent =

        formatExecutionStage(
            status.current_stage
        );

    elements.message.textContent =

        status.message || "";

    elements.createdAt.textContent =

        formatExecutionDate(
            status.created_at
        );

    elements.startedAt.textContent =

        status.started_at

            ? formatExecutionDate(
                status.started_at
            )

            : "Not started";

    elements.updatedAt.textContent =

        formatExecutionDate(
            status.updated_at
        );

    elements.finishedAt.textContent =

        formatExecutionDate(
            status.finished_at
        );

    elements.errorPanel.hidden =

        status.status !== "FAILED";

    elements.completionPanel.hidden =

        status.status !== "COMPLETED";

    if (status.status === "FAILED") {

        elements.errorMessage.textContent =

            status.error ||

            "An execution error occurred.";

    }

    updatePipelineStages(status);

    updateElapsedTime();

}


// ==========================================
// EXECUTION LOG DISPLAY
// ==========================================

function updateExecutionLogs(logs) {

    const elements = executionState.elements;

    if (!logs.log_available) {

        elements.logStatus.textContent =
            "Waiting for logs";

        elements.logOutput.textContent =
            "Waiting for execution output...";

        elements.copyLogs.disabled = true;

        return;

    }

    const lines = Array.isArray(logs.lines)

        ? logs.lines

        : [];

    const content = lines.join("\n");

    if (content !== executionState.latestLogs) {

        const previousScroll =
            elements.logOutput.scrollTop;

        executionState.latestLogs = content;

        elements.logOutput.textContent =

            content || "No log lines available.";

        if (elements.autoScroll.checked) {

            elements.logOutput.scrollTop =

                elements.logOutput.scrollHeight;

        } else {

            elements.logOutput.scrollTop =
                previousScroll;

        }

    }

    elements.logStatus.textContent =

        `${lines.length} log lines`;

    elements.copyLogs.disabled =
        lines.length === 0;

    if (logs.truncated) {

        elements.logNote.textContent =

            "Showing the latest available log lines. " +

            "The complete log remains stored " +

            "in the run directory.";

    } else {

        elements.logNote.textContent =

            "Displaying available backend execution logs.";

    }

}


// ==========================================
// CONNECTION WARNING
// ==========================================

function showExecutionConnectionWarning(message) {

    const element =

        executionState.elements.connectionWarning;

    element.textContent =

        `${message} Reconnecting automatically...`;

    element.hidden = false;

}


function hideExecutionConnectionWarning() {

    executionState.elements
        .connectionWarning.hidden = true;

}


// ==========================================
// LIVE STATUS AND LOG POLLING
// ==========================================

async function pollExecution() {

    if (

        !executionState.pollingActive ||

        executionState.pollingInProgress

    ) {

        return;

    }

    executionState.pollingInProgress = true;

    try {

        const statusData = await fetchExecutionData(

            executionState.statusUrl

        );

        updateExecutionStatus(

            statusData.execution

        );

        const logsUrl = new URL(

            executionState.logsUrl,

            window.location.origin

        );

        logsUrl.searchParams.set(

            "limit",

            String(EXECUTION_LOG_LIMIT)

        );

        const logsData = await fetchExecutionData(

            logsUrl.toString()

        );

        updateExecutionLogs(

            logsData.logs

        );

        hideExecutionConnectionWarning();

        const status = statusData.execution.status;

        if (

            status === "COMPLETED" ||

            status === "FAILED"

        ) {

            stopExecutionPolling();

            executionState.elements
                .logStatus.textContent += " · Finished";

        }

    } catch (error) {

        showExecutionConnectionWarning(

            "Unable to retrieve live execution updates."

        );

        console.error(

            "Execution polling error:",

            error

        );

    } finally {

        executionState.pollingInProgress = false;

        if (executionState.pollingActive) {

            executionState.pollingTimer = setTimeout(

                pollExecution,

                EXECUTION_POLL_INTERVAL

            );

        }

    }

}


// ==========================================
// START AND STOP POLLING
// ==========================================

function startExecutionPolling() {

    if (executionState.pollingActive) {

        return;

    }

    executionState.pollingActive = true;

    executionState.elapsedTimer = setInterval(

        updateElapsedTime,

        1000

    );

    pollExecution();

}


function stopExecutionPolling() {

    executionState.pollingActive = false;

    if (executionState.pollingTimer !== null) {

        clearTimeout(

            executionState.pollingTimer

        );

        executionState.pollingTimer = null;

    }

    if (executionState.elapsedTimer !== null) {

        clearInterval(

            executionState.elapsedTimer

        );

        executionState.elapsedTimer = null;

    }

    updateElapsedTime();

}


// ==========================================
// COPY EXECUTION LOGS
// ==========================================

async function copyExecutionLogs() {

    const button =
        executionState.elements.copyLogs;

    if (!executionState.latestLogs) {

        return;

    }

    try {

        await navigator.clipboard.writeText(

            executionState.latestLogs

        );

        button.textContent = "Copied";

    } catch (error) {

        button.textContent = "Copy Failed";

        console.error(

            "Unable to copy execution logs:",

            error

        );

    }

    setTimeout(() => {

        button.textContent = "Copy Logs";

    }, 2000);

}


// ==========================================
// EVENT LISTENERS
// ==========================================

function initializeExecutionEvents() {

    const elements = executionState.elements;

    elements.copyLogs.addEventListener(

        "click",

        copyExecutionLogs

    );

    elements.autoScroll.addEventListener(

        "change",

        () => {

            if (elements.autoScroll.checked) {

                elements.logOutput.scrollTop =

                    elements.logOutput.scrollHeight;

            }

        }

    );

    window.addEventListener(

        "pagehide",

        stopExecutionPolling

    );

    window.addEventListener(

        "pageshow",

        event => {

            if (event.persisted) {

                startExecutionPolling();

            }

        }

    );

}


// ==========================================
// PAGE INITIALIZATION
// ==========================================

function initializeExecutionPage() {

    if (!initializeExecutionElements()) {

        return;

    }

    initializeExecutionEvents();

    startExecutionPolling();

}


document.addEventListener(

    "DOMContentLoaded",

    initializeExecutionPage

);