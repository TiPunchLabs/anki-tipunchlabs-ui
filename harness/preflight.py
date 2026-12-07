"""Mandatory launch preflight for disposable Anki instances (S1 report section 12, rules 1-5).

Pure functions: no Anki import, no process start. The launcher calls `run_preflight` before
every start and refuses to exec Anki unless every check passes.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

KEY_PREFIX = "amu-s2-"
DEFAULT_KEY_PREFIX = "anki"


@dataclass(frozen=True)
class Check:
    """One preflight rule outcome."""

    name: str
    ok: bool
    detail: str


def _is_strictly_inside(child: Path, parent: Path) -> bool:
    """Return True when `child` is a proper descendant of `parent` (both already resolved)."""
    return child != parent and parent in child.parents


def check_key(key: str | None) -> Check:
    """Rule 1: the single-instance key must be set, non-empty, `amu-s2-` prefixed, never `anki…`."""
    if key is None:
        return Check("single_instance_key", False, "ANKI_SINGLE_INSTANCE_KEY is not set")
    if key == "":
        return Check("single_instance_key", False, "ANKI_SINGLE_INSTANCE_KEY is empty")
    if key.lower().startswith(DEFAULT_KEY_PREFIX):
        return Check("single_instance_key", False, "key starts with 'anki' (default-key family)")
    if not key.startswith(KEY_PREFIX) or len(key) <= len(KEY_PREFIX):
        return Check("single_instance_key", False, f"key does not start with '{KEY_PREFIX}' + suffix")
    return Check("single_instance_key", True, f"key={key}")


def check_base(base: str | None, bases_root: Path, home: Path) -> tuple[Check, Path | None]:
    """Rule 2: the base must resolve strictly inside `bases_root` and never into the owner's Anki2."""
    if not base:
        return Check("anki_base", False, "ANKI_BASE is not set or empty"), None
    resolved = Path(os.path.realpath(base))
    root = Path(os.path.realpath(bases_root))
    owner = Path(os.path.realpath(home / ".local" / "share" / "Anki2"))
    if resolved == owner or owner in resolved.parents:
        return Check("anki_base", False, f"resolved base {resolved} is or is inside {owner}"), None
    if not _is_strictly_inside(resolved, root):
        return (
            Check("anki_base", False, f"resolved base {resolved} is not strictly inside {root}"),
            None,
        )
    return Check("anki_base", True, f"resolved={resolved}"), resolved


def check_binary(binary: Path, allowed: dict[str, Path]) -> Check:
    """Only the two known Anki builds may be executed (installed 26.09.5, scratch 26.11b1)."""
    real = Path(os.path.realpath(binary))
    allowed_real = {Path(os.path.realpath(p)) for p in allowed.values()}
    if real not in allowed_real:
        return Check("binary", False, f"{real} is not an allowed Anki binary")
    if not real.is_file() or not os.access(real, os.X_OK):
        return Check("binary", False, f"{real} is not an executable file")
    return Check("binary", True, f"binary={real}")


def build_command(binary: Path, resolved_base: Path) -> list[str]:
    """Rule 3: the command line is built here, `-b <resolved base>` only, no user arguments."""
    return [str(binary), "-b", str(resolved_base)]


def run_preflight(
    env: dict[str, str],
    bases_root: Path,
    home: Path,
    binary: Path,
    allowed_binaries: dict[str, Path],
) -> tuple[list[Check], list[str] | None]:
    """Run every rule; return the check list and the command, or None when any check fails."""
    key_check = check_key(env.get("ANKI_SINGLE_INSTANCE_KEY"))
    base_check, resolved = check_base(env.get("ANKI_BASE"), bases_root, home)
    bin_check = check_binary(binary, allowed_binaries)
    checks = [key_check, base_check, bin_check]
    if all(c.ok for c in checks) and resolved is not None:
        return checks, build_command(Path(os.path.realpath(binary)), resolved)
    return checks, None
