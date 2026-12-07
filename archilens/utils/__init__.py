"""Utility functions for ArchiLens."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path, PurePosixPath


def inside(path: Path, root: Path) -> bool:
    """
    Whether *path*, with every symbolic link followed, is *root* or lies under it.

    A repository being analysed is untrusted input: a link in it may point at any file the
    user can read, and nothing outside the repository should be read on its say-so.
    """
    try:
        return path.resolve().is_relative_to(root.resolve())
    except (OSError, RuntimeError, ValueError):  # unreadable, or a link loop
        return False


def contained_path(root: Path, relative: str) -> Path | None:
    """
    *root* / *relative*, or None when that would land outside *root*.

    Git stores paths as given: a crafted tree may hold an entry named ``..``, an absolute
    path or a drive letter, and writing its blob would then escape the directory it was
    meant for.
    """
    parts = PurePosixPath(relative.replace("\\", "/")).parts
    if not parts or relative.startswith(("/", "\\")) or any(p in ("..", "") or ":" in p for p in parts):
        return None
    candidate = root.joinpath(*parts)
    return candidate if inside(candidate.parent, root) else None


_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def has_control_chars(text: str) -> bool:
    """Whether *text* holds a newline, tab or other control character (legal in a file name on Linux)."""
    return bool(_CONTROL.search(text))


def md_inline(text: str) -> str:
    """
    Text from a repository or its config, for a Markdown heading, sentence or table cell.

    One line, so it cannot start a new block (a forged heading, list item or code fence);
    ``<`` and ``|`` escaped, so it cannot open an HTML tag or a table cell (``<root>``, the
    root module, used to vanish as an unknown tag); and ``@name`` broken with a zero-width
    space, so a directory called ``@scope`` notifies nobody.
    """
    flat = " ".join(text.split()).replace("<", "\\<").replace("|", "\\|")
    return re.sub(r"@(?=\w)", "@\u200b", flat)


def module_matches(module_path: str, pattern: str) -> bool:
    """
    Check a module path (e.g. ``src/orders``) against a config glob.

    Module paths are directories, so a pattern ending in ``/**`` also matches
    the directory itself: ``src/orders/**`` matches ``src/orders`` as well as
    anything below it. ``*`` and ``**`` both match across ``/``.

    Matching is case-sensitive and separator-normalised, so the same config
    behaves identically on Windows and Linux.
    """
    path = module_path.replace("\\", "/").strip("/")
    pat = pattern.replace("\\", "/").rstrip("/")

    candidates = [pat]
    if pat.endswith("/**"):
        candidates.append(pat[: -len("/**")])

    return any(fnmatch.fnmatchcase(path, c.replace("**", "*")) for c in candidates)
