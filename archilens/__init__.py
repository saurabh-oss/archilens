"""
ArchiLens - AI-powered layered architecture & process flow visualization
for Git repositories.

Provides hierarchical drill-down from system context to process flows,
with AI-augmented analysis, architecture drift detection, and
business capability mapping.
"""

import os

__version__ = "0.19.1"

# Windows looks for a program in the current directory before PATH. ArchiLens runs `git`, and
# its current directory is usually the repository being analysed, so a `git.exe` committed to
# that repository would be run. This variable (read by Windows itself) turns that lookup off,
# for this process and the programs it starts. It must be set before the first subprocess.
if os.name == "nt":
    os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
