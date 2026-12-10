/* Anki TiPunchLabs UI, S4a shortcuts help: a button in the reviewer bottom bar's left cell, next to Edit, that opens
 * the overlay listing the native shortcuts (the `?` key does the same). It sends pycmd("amu:review:help");
 * mousedown is cancelled so the bar never keeps the keyboard focus. No native element is moved or changed.
 */
(function () {
    function add() {
        var cell = document.querySelector("#innertable td.stat");
        if (!cell || document.getElementById("amu-help")) return;
        var b = document.createElement("button");
        b.id = "amu-help";
        b.type = "button";
        b.tabIndex = -1;
        b.textContent = window.amuHelpLabel || "?";
        b.title = window.amuHelpLabel || "?";
        b.addEventListener("mousedown", function (e) {
            e.preventDefault();
        });
        b.addEventListener("click", function () {
            pycmd("amu:review:help");
        });
        cell.appendChild(b);
    }

    window.amuHelpButton = add; // the switch turned back on during this review entry

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", add);
    } else {
        add();
    }
})();
