/* Anki TiPunchLabs UI, R8: report the card page's ground to the add-on so the reviewer bars can match it.
 *
 * Read-only: no DOM node, attribute, style or variable of the card page is written. Observers watch the
 * html/body classes (night mode, card ordinal) and #qa (each card fades in by its style.opacity), then the
 * computed body background (html background when the body is transparent) is sent with the night-mode
 * state whenever either changes (a template may fix the card colour across a live theme switch).
 */
(function () {
    var last = null;
    var timer = null;

    function transparent(c) {
        return c === "transparent" || /^rgba\(.*, 0\)$/.test(c);
    }

    function report() {
        var qa = document.getElementById("qa");
        if (typeof pycmd !== "function" || !qa || qa.style.opacity === "0") {
            schedule(100);
            return;
        }
        var bg = getComputedStyle(document.body).backgroundColor;
        if (transparent(bg)) {
            bg = getComputedStyle(document.documentElement).backgroundColor;
        }
        var night = document.documentElement.classList.contains("night-mode");
        var key = bg + "|" + night;
        if (key === last) {
            return;
        }
        last = key;
        pycmd("amu:ground:" + JSON.stringify({ bg: bg, night: night }));
    }

    function schedule(ms) {
        clearTimeout(timer);
        timer = setTimeout(report, ms);
    }

    function start() {
        var obs = new MutationObserver(function () {
            schedule(50);
        });
        obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
        obs.observe(document.body, { attributes: true, attributeFilter: ["class", "style"] });
        var qa = document.getElementById("qa");
        if (qa) {
            obs.observe(qa, { attributes: true, attributeFilter: ["style"], childList: true });
        }
        schedule(50);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
