"""
Code embedded in another file format.

Vue and Svelte single-file components keep their JavaScript or TypeScript in
``<script>`` blocks beside a template and styles. ``script_source`` returns just
that code, with every other line blanked rather than removed, so line numbers in
the result still point at the right line of the original file.
"""

from __future__ import annotations

import re

#: Languages whose files hold their code in <script> blocks.
SCRIPT_HOSTS = frozenset({"vue", "svelte"})

_SCRIPT_OPEN = re.compile(r"<script\b([^>]*)>", re.IGNORECASE)
_SCRIPT_CLOSE = re.compile(r"</script\s*>", re.IGNORECASE)
_TYPESCRIPT = re.compile(r"""\blang\s*=\s*["']?(?:ts|tsx|typescript)\b""", re.IGNORECASE)


def script_source(content: str, language: str) -> tuple[str, str]:
    """
    The code to parse in a file, and the language to parse it as.

    For a Vue or Svelte file: its ``<script>`` blocks (a component may have two, a
    module-level one and a ``setup`` or instance one), as TypeScript if any block
    says ``lang="ts"`` and JavaScript otherwise. For any other language, the
    content and language unchanged.
    """
    if language not in SCRIPT_HOSTS:
        return content, language

    parts: list[str] = []
    position = 0
    typescript = False
    # Open tag, then the next close tag: one pass. A single pattern for the whole block took
    # quadratic time on a file of unclosed <script> tags.
    while True:
        opened = _SCRIPT_OPEN.search(content, position)
        closed = _SCRIPT_CLOSE.search(content, opened.end()) if opened else None
        if opened is None or closed is None:
            break
        typescript = typescript or bool(_TYPESCRIPT.search(opened.group(1)))
        parts.append("\n" * content.count("\n", position, opened.end()))  # keep the line numbers
        parts.append(content[opened.end() : closed.start()])
        position = closed.start()
    parts.append("\n" * content.count("\n", position))
    return "".join(parts), "typescript" if typescript else "javascript"
