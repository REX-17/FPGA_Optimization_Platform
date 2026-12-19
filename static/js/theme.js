"use strict";

(function () {

    const STORAGE_KEY = "fpga-platform-theme";

    const root = document.documentElement;

    function getSavedTheme() {

        try {

            return localStorage.getItem(STORAGE_KEY) === "dark"

                ? "dark"

                : "light";

        } catch (error) {

            return "light";

        }

    }

    function updateThemeButton(theme) {

        const button =
            document.getElementById("theme-toggle");

        if (!button) {

            return;

        }

        const darkMode = theme === "dark";

        button.setAttribute(
            "aria-pressed",
            String(darkMode)
        );

        button.setAttribute(

            "aria-label",

            darkMode

                ? "Switch to light mode"

                : "Switch to dark mode"

        );

        button.title = darkMode

            ? "Switch to light mode"

            : "Switch to dark mode";

    }

    function applyTheme(theme, persist = true) {

        const selectedTheme = theme === "dark"

            ? "dark"

            : "light";

        root.setAttribute(
            "data-theme",
            selectedTheme
        );

        if (persist) {

            try {

                localStorage.setItem(
                    STORAGE_KEY,
                    selectedTheme
                );

            } catch (error) {

                // Theme remains active for this page.

            }

        }

        updateThemeButton(selectedTheme);

    }

    function toggleTheme() {

        const currentTheme =
            root.getAttribute("data-theme");

        applyTheme(

            currentTheme === "dark"

                ? "light"

                : "dark"

        );

    }

    // Apply the saved theme before rendering.

    applyTheme(
        getSavedTheme(),
        false
    );

    document.addEventListener(

        "DOMContentLoaded",

        function () {

            const button =
                document.getElementById("theme-toggle");

            if (button) {

                button.addEventListener(
                    "click",
                    toggleTheme
                );

            }

            updateThemeButton(
                root.getAttribute("data-theme")
            );

        }

    );

    // Synchronize the theme across browser tabs.

    window.addEventListener(

        "storage",

        function (event) {

            if (
                event.key === STORAGE_KEY ||
                event.key === null
            ) {

                applyTheme(
                    getSavedTheme(),
                    false
                );

            }

        }

    );

})();