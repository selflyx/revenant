"""The crash under test: end this process at once, with no cleanup of any kind.

POSIX uses ``SIGKILL``. Windows has no signals to send, but ``os.kill`` with any
other value calls ``TerminateProcess``, which likewise runs no ``finally`` block,
no ``atexit`` hook and no buffer flush. The value becomes the exit code.
"""

from __future__ import annotations

import os
import signal
import sys

KILL_ENV = "REVENANT_KILL_AT"
KILL_MODE_ENV = "REVENANT_KILL_MODE"

#: Exit code of a child terminated on Windows (128 + 9, the shell's code for SIGKILL).
WINDOWS_KILL_CODE = 137


def can_hard_kill() -> bool:
    """True where this platform can end a process without letting it clean up."""
    return hasattr(signal, "SIGKILL") or sys.platform == "win32"


def killed_returncode() -> int:
    """What ``subprocess`` reports for a child that called :func:`die`."""
    if sys.platform == "win32":
        return WINDOWS_KILL_CODE
    return -signal.SIGKILL


def die() -> None:
    """Kill the current process. Does not return."""
    if sys.platform == "win32":
        os.kill(os.getpid(), WINDOWS_KILL_CODE)
    else:
        os.kill(os.getpid(), signal.SIGKILL)
