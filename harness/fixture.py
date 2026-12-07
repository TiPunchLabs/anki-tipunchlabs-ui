"""Build fixture F: a seeded synthetic collection with the `anki` wheel 26.9.5.

5 top-level decks with sub-decks, about 500 cards over six note types (Basic, Basic and reversed,
Cloze, Type-in, Image Occlusion, a heavy custom template), and a generated 60-day revlog.
Learning steps are interday (1440 min) so no card re-enters the queue by wall clock during a run.
Usage: uv run python -m harness.fixture <out-dir> [seed]
"""

from __future__ import annotations

import json
import random
import struct
import sys
import time
import zlib
from pathlib import Path

from anki.collection import Collection

SEED = 20261207
HEAVY_NAME = "AMU Heavy (AnKing-style)"

DECKS = [
    "Langues",
    "Langues::Espagnol",
    "Langues::Créole",
    "DevOps",
    "DevOps::Kubernetes",
    "DevOps::Linux",
    "Python",
    "Python::Pydantic",
    "Anatomie",
    "Archive",
]

HEAVY_CSS = """
/* Deliberately heavy card CSS, in the spirit of large shared medical decks. */
html { overflow: scroll; overflow-x: hidden; }
#kard { padding: 0px 0px; max-width: 700px; margin: 0 auto; word-wrap: break-word; }
.card { font-family: Arial, Georgia; font-size: 26px; text-align: center; color: #000000;
  background-color: #D1CFCE; line-height: 1.4; }
.nightMode.card, .night_mode .card { color: #FFFAFA !important; background-color: #272828 !important; }
.cloze, .highlight { font-weight: bold; color: #0048FF; }
.nightMode .cloze { color: #4297F9 !important; }
#extra { font-style: italic; font-size: 0.9em; color: #444; margin-top: 12px; }
.nightMode #extra { color: #cfcfcf; }
.hints { font-size: 0.85em; }
.hint-btn { display: inline-block; margin: 6px; padding: 6px 14px; border-radius: 12px;
  border: 2px solid #4f4f4f; background: linear-gradient(#f8f8f8, #dcdcdc); box-shadow: 0 2px 4px rgba(0,0,0,.3);
  font-size: 18px; cursor: pointer; }
.hint-body { display: none; margin: 8px auto; padding: 10px; max-width: 600px; text-align: left;
  border-left: 6px solid #ff7f50; background: #fff3e0; }
.nightMode .hint-body { background: #3b2f2a; }
table.facts { margin: 14px auto; border-collapse: collapse; font-size: 18px; }
table.facts td, table.facts th { border: 1px solid #888; padding: 4px 10px; }
#tags-container { position: fixed; bottom: 6px; width: 100%; font-size: 14px; opacity: .7; }
.tag-chip { display: inline-block; margin: 2px; padding: 1px 8px; border-radius: 8px; background: #a1b3c9; color: #000; }
img { max-width: 90%; height: auto; }
pre { text-align: left; background: #1e1e1e; color: #dcdcdc; padding: 10px; border-radius: 6px; font-size: 16px; }
"""

HEAVY_FRONT = """<div id="kard">
<div class="front">{{Front}}</div>
<div class="hints">
{{#Mnemonic}}<button class="hint-btn" onclick="toggleHint('h-mn')">Mnemonic</button>
<div id="h-mn" class="hint-body">{{Mnemonic}}</div>{{/Mnemonic}}
</div>
<div id="tags-container">{{clickable::Tags}}</div>
</div>
<script>
function toggleHint(id) { var e = document.getElementById(id); if (!e) return;
  e.style.display = (e.style.display === 'block') ? 'none' : 'block'; }
</script>"""

HEAVY_BACK = """<div id="kard">
<div class="front">{{Front}}</div>
<hr id=answer>
<div class="back">{{Back}}</div>
{{#Extra}}<div id="extra">{{Extra}}</div>{{/Extra}}
{{#Table}}<table class="facts">{{Table}}</table>{{/Table}}
<div class="hints">
{{#Mnemonic}}<button class="hint-btn" onclick="toggleHint('h-mn')">Mnemonic</button>
<div id="h-mn" class="hint-body">{{Mnemonic}}</div>{{/Mnemonic}}
{{#Source}}<button class="hint-btn" onclick="toggleHint('h-src')">Source</button>
<div id="h-src" class="hint-body">{{Source}}</div>{{/Source}}
</div>
<div id="tags-container">{{clickable::Tags}}</div>
</div>
<script>
function toggleHint(id) { var e = document.getElementById(id); if (!e) return;
  e.style.display = (e.style.display === 'block') ? 'none' : 'block'; }
</script>"""

WORDS = (
    "kubelet pod service ingress namespace volume cgroup systemd journal socket process signal "
    "pydantic model validator field schema serializer décorateur fonction générateur itérateur "
    "corazón ventana mañana camino ciudad lèvres zorèy lakou kaz ti-punch fèy coeur foie rein "
    "humérus fémur tibia clavicule sternum vertèbre"
).split()


def png_bytes(width: int, height: int, seed: int) -> bytes:
    """Return a small deterministic RGB PNG with a few coloured blocks (no external library)."""
    rng = random.Random(seed)
    blocks = [
        (
            rng.randrange(width - 60),
            rng.randrange(height - 40),
            rng.randrange(40, 120),
            rng.randrange(30, 80),
            (rng.randrange(256), rng.randrange(256), rng.randrange(256)),
        )
        for _ in range(5)
    ]
    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            px = (235, 235, 230)
            for bx, by, bw, bh, col in blocks:
                if bx <= x < bx + bw and by <= y < by + bh:
                    px = col
            row.extend(px)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def phrase(rng: random.Random, n: int) -> str:
    """Return n random words joined by spaces."""
    return " ".join(rng.choice(WORDS) for _ in range(n))


def add_heavy_notetype(col: Collection) -> dict:
    """Create the heavy custom note type (heavy CSS, hint buttons with JS, clickable tags)."""
    mm = col.models
    m = mm.new(HEAVY_NAME)
    for name in ("Front", "Back", "Extra", "Table", "Mnemonic", "Source"):
        mm.add_field(m, mm.new_field(name))
    t = mm.new_template("Card 1")
    t["qfmt"] = HEAVY_FRONT
    t["afmt"] = HEAVY_BACK
    mm.add_template(m, t)
    m["css"] = HEAVY_CSS
    mm.add(m)
    return mm.by_name(HEAVY_NAME)


def configure_decks(col: Collection) -> dict[str, int]:
    """Create decks and one shared deck config with interday learning steps."""
    ids = {name: col.decks.id(name) for name in DECKS}
    conf = col.decks.add_config_returning_id("AMU fixture")
    c = col.decks.get_config(conf)
    c["new"]["delays"] = [1440.0]
    c["lapse"]["delays"] = [1440.0]
    c["new"]["perDay"] = 20
    c["rev"]["perDay"] = 200
    col.decks.update_config(c)
    for did in ids.values():
        d = col.decks.get(did)
        d["conf"] = conf
        col.decks.save(d)
    col.set_config("collapseTime", 0)
    return ids


def build(out: Path, seed: int = SEED) -> dict:
    """Create the fixture collection in `out` and return a summary."""
    out.mkdir(parents=True, exist_ok=False)
    rng = random.Random(seed)
    path = str(out / "collection.anki2")
    col = Collection(path)
    col.db.execute("update col set crt = crt - ?", 120 * 86400)
    col.close()
    col = Collection(path)
    decks = configure_decks(col)
    mm = col.models
    heavy = add_heavy_notetype(col)
    leaves = [
        "DevOps::Kubernetes",
        "DevOps::Linux",
        "Langues::Espagnol",
        "Langues::Créole",
        "Python::Pydantic",
        "Anatomie",
        "Python",
        "DevOps",
    ]
    plan = [
        ("Basic", 120, leaves),
        ("Basic (and reversed card)", 60, leaves),
        ("Cloze", 40, leaves),
        ("Basic (type in the answer)", 50, leaves),
        ("Image Occlusion", 10, ["DevOps::Kubernetes", "DevOps::Linux", "DevOps", "Anatomie", "Python"]),
        (HEAVY_NAME, 90, leaves),
    ]
    for i in range(4):
        col.media.write_data(f"amu-fixture-{i}.png", png_bytes(320, 200, seed + i))
    for i in range(10):
        col.media.write_data(f"amu-io-{i}.png", png_bytes(480, 320, seed + 100 + i))
    note_count = 0
    for nt_name, count, deck_names in plan:
        nt = heavy if nt_name == HEAVY_NAME else mm.by_name(nt_name)
        for i in range(count):
            note = col.new_note(nt)
            if nt_name == "Image Occlusion":
                note["Image"] = f'<img src="amu-io-{i}.png">'
                note["Occlusion"] = " ".join(
                    f"{{{{c{k}::image-occlusion:rect:left=.{1 + 2 * k}:top=.{2 + k}:width=.15:height=.12:oi=1}}}}"
                    for k in range(1, 5)
                )
                note["Header"] = f"Planche {i + 1}"
                note["Back Extra"] = phrase(rng, 6)
            elif nt_name == "Cloze":
                note["Text"] = (
                    f"La fonction {{{{c1::{rng.choice(WORDS)}}}}} renvoie un {{{{c2::{rng.choice(WORDS)}}}}} "
                    f"({phrase(rng, 4)})."
                )
                note["Back Extra"] = f"<pre><code>def f(x):\n    return x * {i}</code></pre>"
            elif nt_name == HEAVY_NAME:
                note["Front"] = f"Quel rôle joue le <b>{rng.choice(WORDS)}</b> dans {phrase(rng, 3)} ?"
                note["Back"] = phrase(rng, 12)
                note["Extra"] = phrase(rng, 8)
                if i % 3 == 0:
                    note["Table"] = "<tr><th>Clé</th><th>Valeur</th></tr>" + "".join(
                        f"<tr><td>{rng.choice(WORDS)}</td><td>{rng.randrange(100)}</td></tr>"
                        for _ in range(3)
                    )
                note["Mnemonic"] = phrase(rng, 5)
                if i % 2 == 0:
                    note["Source"] = f"Chapitre {rng.randrange(1, 20)}, p. {rng.randrange(1, 300)}"
                if i % 10 == 0:
                    note["Back"] += f'<br><img src="amu-fixture-{i % 4}.png">'
            else:
                note["Front"] = f"{phrase(rng, rng.randrange(2, 7))} ({i})"
                note["Back"] = phrase(rng, rng.randrange(3, 14))
                if nt_name == "Basic" and i % 15 == 0:
                    note["Back"] += f'<br><img src="amu-fixture-{i % 4}.png">'
                if nt_name == "Basic" and i % 7 == 0:
                    note["Back"] += "<pre><code>kubectl get pods -A\nsystemctl status anki</code></pre>"
            if i % 4 == 0:
                note.tags = [rng.choice(["chap1", "chap2", "examen", "difficile", "devops::k8s"])]
            col.add_note(note, decks[deck_names[i % len(deck_names)]])
            note_count += 1
    # Archive: a few Basic notes that end up review cards due in the future (congrats screen).
    for i in range(10):
        note = col.new_note(mm.by_name("Basic"))
        note["Front"] = f"archive {i}"
        note["Back"] = phrase(rng, 4)
        col.add_note(note, decks["Archive"])
        note_count += 1
    summary = shape_history(col, rng, decks["Archive"])
    summary.update(
        {
            "seed": seed,
            "notes": note_count,
            "cards": col.card_count(),
            "notetypes": [m["name"] for m in mm.all()],
            "decks": DECKS,
            "built_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "sched_today": col.sched.today,
            "day_cutoff": col.sched.day_cutoff,
        }
    )
    col.close()
    (out / "fixture.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


def shape_history(col: Collection, rng: random.Random, archive_did: int) -> dict:
    """Turn most cards into review/learning cards and write a 60-day revlog (synthetic fixture only)."""
    today = col.sched.today
    cutoff = col.sched.day_cutoff
    day_start = cutoff - 86400
    now = int(time.time())
    cids = sorted(col.find_cards(""))
    counts = {
        "review_due": 0,
        "review_future": 0,
        "learn_intraday": 0,
        "learn_interday": 0,
        "new": 0,
        "today": 0,
    }
    revlog_rows = []
    for cid in cids:
        card = col.get_card(cid)
        if card.did == archive_did:
            kind = "review_future"
        else:
            r = rng.random()
            kind = (
                "new"
                if r < 0.30
                else "review_due"
                if r < 0.48
                else "learn_intraday"
                if r < 0.50
                else "learn_interday"
                if r < 0.53
                else "review_future"
            )
        counts[kind] += 1
        if kind == "new":
            continue
        n_reviews = rng.randrange(1, 7)
        start_day = rng.randrange(10, 60)
        ivl = 1
        last_ivl = 0
        for k in range(n_reviews):
            day = start_day - int(start_day * k / n_reviews)
            ts = (day_start - day * 86400 + rng.randrange(8 * 3600, 20 * 3600)) * 1000 + rng.randrange(1000)
            ease = rng.choice([3, 3, 3, 4, 2, 1])
            rtype = 0 if k == 0 else 1
            last_ivl, ivl = ivl, max(1, int(ivl * (2.5 if ease >= 3 else 1.2)))
            revlog_rows.append((ts, cid, -1, ease, ivl, last_ivl, 2500, rng.randrange(2000, 20000), rtype))
        if kind in ("review_due", "review_future") and rng.random() < 0.08:
            ts = (day_start + rng.randrange(60, max(120, now - day_start - 900))) * 1000 + rng.randrange(1000)
            revlog_rows.append((ts, cid, -1, 3, ivl, last_ivl, 2500, rng.randrange(2000, 15000), 1))
            counts["today"] += 1
            kind = "review_future"
        card.type = 2
        card.queue = 2
        card.ivl = ivl
        card.factor = 2500
        card.reps = n_reviews
        card.lapses = rng.choice([0, 0, 0, 1, 2])
        card.left = 0
        if kind == "review_due":
            card.due = today - rng.randrange(0, 5)
        elif kind == "review_future":
            card.due = today + rng.randrange(1, 40)
        elif kind == "learn_intraday":
            card.type = 1
            card.queue = 1
            card.ivl = 0
            card.left = 1
            card.due = now - rng.randrange(3600, 7200)
        else:
            card.type = 3
            card.queue = 3
            card.left = 1
            card.due = today - rng.randrange(0, 2)
        col.update_card(card)
    col.db.executemany(
        "insert into revlog (id, cid, usn, ease, ivl, lastIvl, factor, time, type) values (?,?,?,?,?,?,?,?,?)",
        revlog_rows,
    )
    counts["revlog_rows"] = len(revlog_rows)
    return counts


if __name__ == "__main__":
    target = Path(sys.argv[1])
    print(
        json.dumps(
            build(target, int(sys.argv[2]) if len(sys.argv) > 2 else SEED), indent=2, ensure_ascii=False
        )
    )
