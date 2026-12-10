/* Anki TiPunchLabs UI, S4a review extras on the toolbar page: deck name, native counters, session progress, star.
 *
 * The slots are the add-on's own tray items (documented tray hooks); main.py hands the state over with
 * amuReview.update(state) on every question, answer and collection operation, and null outside review.
 * S4c: the note's tags as chips after the deck (opt-in).
 * Text is set through textContent only. The star calls pycmd("amu:review:mark"), which runs the reviewer's own
 * Mark note action; mousedown is cancelled so the toolbar never keeps the keyboard focus.
 */
(function () {
    function slot(name) {
        return document.querySelector('[data-amu-rv="' + name + '"]');
    }

    function clear(el) {
        while (el && el.firstChild) {
            el.removeChild(el.firstChild);
        }
    }

    function span(cls, text) {
        var s = document.createElement("span");
        s.className = cls;
        s.textContent = text;
        return s;
    }

    function deck(state) {
        var el = slot("deck");
        if (!el) return;
        el.textContent = state && state.deck ? state.deck.split("::").join(" / ") : "";
        el.title = el.textContent;
    }

    function counts(state) {
        var el = slot("counts");
        if (!el) return;
        clear(el);
        if (!state || !state.counts) return;
        ["new-count", "learn-count", "review-count"].forEach(function (cls, i) {
            if (i) el.appendChild(span("amu-rv-plus", "+"));
            el.appendChild(span("amu-rv-n " + cls, String(state.counts[i])));
        });
    }

    function progress(state) {
        var el = slot("progress");
        if (!el) return;
        clear(el);
        var p = state && state.progress;
        if (!p) return;
        el.appendChild(span("amu-rv-progress-text", p.label));
        var bar = document.createElement("span");
        bar.className = "amu-rv-bar";
        var fill = document.createElement("span");
        fill.className = "amu-rv-fill";
        fill.style.width = Math.round(p.ratio * 1000) / 10 + "%";
        bar.appendChild(fill);
        el.appendChild(bar);
        el.title = p.detail;
        el.dataset.done = p.done;
        el.dataset.remaining = p.remaining;
    }

    function mark(state) {
        var el = slot("mark");
        if (!el) return;
        var m = state && state.mark;
        var b = el.querySelector("button");
        if (!m) {
            clear(el);
            return;
        }
        if (!b) {
            b = document.createElement("button");
            b.type = "button";
            b.className = "amu-rv-star";
            b.tabIndex = -1;
            b.addEventListener("mousedown", function (e) {
                e.preventDefault();
            });
            b.addEventListener("click", function () {
                pycmd("amu:review:mark");
            });
            el.appendChild(b);
        }
        b.textContent = m.on ? "★" : "☆";
        b.title = m.title;
        b.setAttribute("aria-label", m.title);
        b.setAttribute("aria-pressed", m.on ? "true" : "false");
    }

    function tags(state) {
        var el = slot("tags");
        if (!el) return;
        clear(el);
        var t = state && state.tags;
        el.removeAttribute("title");
        el.removeAttribute("aria-label");
        if (!t) return;
        t.chips.forEach(function (name) {
            el.appendChild(span("amu-rv-chip", name));
        });
        if (t.more) el.appendChild(span("amu-rv-chip amu-rv-chip-more", "+" + t.more));
        el.title = t.title;
        el.setAttribute("aria-label", t.title);
    }

    window.amuReview = {
        last: null,
        update: function (state) {
            this.last = state;
            document.documentElement.dataset.amuReview = state ? "on" : "off";
            deck(state);
            counts(state);
            progress(state);
            mark(state);
            tags(state);
        },
    };
})();
