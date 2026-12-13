"""Read-only system queries shared by the CLI, the TUI and the GTK app.

These used to live in ``pacmangr_gui/operations.py``. They only need the
standard library, so they belong in the core where the headless CLI (and its
``--json`` output) can use them without GTK.
"""

from __future__ import annotations

import shutil
import subprocess


def _lines(command: list[str], timeout: float) -> list[str]:
    if not command:
        return []
    try:
        output = subprocess.check_output(
            command,
            text=True,
            timeout=timeout,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in output.splitlines() if line.strip()]


def available_update_lines(timeout: float = 25) -> list[str]:
    """Read pending Arch updates without synchronising or changing package state."""
    binary = shutil.which("checkupdates")
    pacman = shutil.which("pacman")
    command = [binary] if binary else ([pacman, "-Qu"] if pacman else [])
    return _lines(command, timeout)


def parse_update_line(line: str, source: str) -> dict | None:
    """``name old -> new`` (checkupdates, pacman -Qu, yay/paru -Qua) to a dict."""
    parts = line.split()
    if len(parts) >= 4 and parts[2] == "->":
        return {"source": source, "name": parts[0], "current": parts[1], "new": parts[3]}
    return None


def available_updates(tools, timeout: float = 25) -> list[dict]:
    """Pending updates from the repos, the AUR helper and Flatpak (read-only)."""
    updates = [
        update
        for update in (
            parse_update_line(line, "pacman") for line in available_update_lines(timeout)
        )
        if update
    ]
    helper = tools.aur_helper if tools else None
    if helper:
        updates.extend(
            update
            for update in (
                parse_update_line(line, "aur")
                for line in _lines([helper[1], "-Qua"], timeout)
            )
            if update
        )
    flatpak = getattr(tools, "flatpak", None) if tools else None
    if flatpak:
        for line in _lines(
            [flatpak, "remote-ls", "--updates", "--columns=application,version"],
            timeout,
        ):
            fields = line.split("\t")
            updates.append(
                {
                    "source": "flatpak",
                    "name": fields[0],
                    "current": "",
                    "new": fields[1] if len(fields) > 1 else "",
                }
            )
    return updates


def collect_installed_metadata(
    pacman: str | None = None,
) -> tuple[set[str], set[str], set[str]]:
    """Return (explicit, dependencies, orphans) name sets from pacman."""
    explicit: set[str] = set()
    deps: set[str] = set()
    orphans: set[str] = set()
    pacman = pacman or shutil.which("pacman")
    if not pacman:
        return explicit, deps, orphans
    for args, target in ((["-Qeq"], explicit), (["-Qdq"], deps), (["-Qtdq"], orphans)):
        target.update(_lines([pacman, *args], 25))
    return explicit, deps, orphans


def orphan_remove_command(orphans, tools) -> list[str]:
    """One pacman command, so orphan cleanup needs only one authentication."""
    names = sorted(set(orphans))
    pacman = (
        getattr(tools, "pacman", None) or shutil.which("pacman") or "/usr/bin/pacman"
    )
    privilege = getattr(tools, "sudo", None) or "/usr/bin/sudo"
    return [privilege, pacman, "-Rns", *names]
