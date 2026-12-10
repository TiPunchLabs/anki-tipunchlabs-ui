/* Anki TiPunchLabs UI capability probe: reports missing expected selectors once per page load.
 *
 * Anki defines pycmd in a QWebChannel callback injected at DocumentReady
 * (qt/aqt/webview.py @26.09.5), so it is usually still undefined when this script runs.
 * The DOM check runs at DOMContentLoaded; a report waits for the bridge, polling with a bound.
 */
(function () {
    var RETRY_MS = 100;
    var MAX_TRIES = 100;

    function missingReports() {
        var expected = window.amuProbe || {};
        var reports = [];
        Object.keys(expected).forEach(function (feature) {
            var missing = expected[feature].filter(function (sel) {
                return !document.querySelector(sel);
            });
            if (missing.length) {
                reports.push({ feature: feature, missing: missing });
            }
        });
        return reports;
    }

    function send(reports, tries) {
        if (typeof pycmd === "function") {
            reports.forEach(function (r) {
                pycmd("amu:probe:" + JSON.stringify(r));
            });
            window.amuProbeResult = { sent: reports.length, tries: tries };
        } else if (tries < MAX_TRIES) {
            setTimeout(function () {
                send(reports, tries + 1);
            }, RETRY_MS);
        } else {
            window.amuProbeResult = { sent: 0, tries: tries, bridge: false };
        }
    }

    function run() {
        var reports = missingReports();
        if (reports.length) {
            send(reports, 0);
        } else {
            window.amuProbeResult = { sent: 0, tries: 0 };
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", run);
    } else {
        run();
    }
})();
