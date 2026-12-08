"""Replacing and removing files when something else may be holding them for a moment.

Adapted from NegPy (https://github.com/marcinz606/NegPy, GPL-3.0-or-later, version 0.68.0, negpy/kernel/system/paths.py: replace_file and safe_unlink). EFAS writes a picture to a `.part` file and then
renames it over the real name, so a half-written file is never seen. On Windows that rename fails (a sharing violation, or "access denied") if an antivirus scanner, the search indexer, OneDrive or
a viewer such as Adobe Bridge has the new file open at that moment, and it fails for good on a read-only file that is being overwritten. These try again for a moment, and let go of the read-only
mark, before they give up."""
import errno
import os
import stat
import sys
import time

IS_WINDOWS = sys.platform == "win32"
_SHARING_VIOLATION, _ACCESS_DENIED = 32, 5


def replace_file(src: str, dst: str, *, timeout: float = 2.0, interval: float = 0.02) -> None:
    """Rename `src` over `dst`. On Windows a failure that is only another program holding a file is tried again for up to `timeout` seconds, waiting a little longer each time, and a read-only
    `dst` has its mark taken off first; anything else, or the time running out, raises as os.replace does."""
    if not IS_WINDOWS:
        os.replace(src, dst)
        return
    deadline = time.monotonic() + max(0.0, timeout)
    delay = max(0.005, interval)
    while True:
        try:
            os.replace(src, dst)
            return
        except OSError as err:
            if os.path.exists(dst):
                try:
                    mode = os.stat(dst).st_mode
                    if not mode & stat.S_IWRITE:           # an old copy marked read-only: that is what is in the way
                        os.chmod(dst, mode | stat.S_IWRITE)
                        os.replace(src, dst)
                        return
                except OSError:
                    pass
            winerror = getattr(err, "winerror", None)
            if winerror not in (_ACCESS_DENIED, _SHARING_VIOLATION) and err.errno not in (errno.EACCES, errno.EBUSY):
                raise
            if time.monotonic() >= deadline:
                raise
            time.sleep(delay)
            delay = min(delay * 1.5, 0.2)


def safe_unlink(path: str | None, *, timeout: float = 0.5) -> None:
    """Remove a file if it is there, and say nothing if it is not or cannot be removed. On Windows a locked file is tried again for up to `timeout` seconds and a read-only one is made writable."""
    if not path:
        return
    try:
        if not os.path.exists(path):
            return
    except OSError:
        return
    if not IS_WINDOWS:
        try:
            os.unlink(path)
        except OSError:
            pass
        return
    deadline = time.monotonic() + max(0.0, timeout)
    delay = 0.02
    while True:
        try:
            mode = os.stat(path).st_mode
            if not mode & stat.S_IWRITE:
                os.chmod(path, mode | stat.S_IWRITE)
        except OSError:
            pass
        try:
            os.unlink(path)
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.monotonic() >= deadline:
                return
            time.sleep(delay)
            delay = min(delay * 1.5, 0.1)
