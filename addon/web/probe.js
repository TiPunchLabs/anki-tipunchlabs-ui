/* Anki Modern UI capability probe: reports missing expected selectors once per page load. */
(function () {
    function run() {
        var expected = window.amuProbe || {};
        Object.keys(expected).forEach(function (feature) {
            var missing = expected[feature].filter(function (sel) {
                return !document.querySelector(sel);
            });
            if (missing.length && typeof pycmd === "function") {
                pycmd("amu:probe:" + JSON.stringify({ feature: feature, missing: missing }));
            }
        });
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", run);
    } else {
        run();
    }
})();
