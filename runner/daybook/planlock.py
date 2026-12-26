"""One planning run at a time, across processes.

The app plans as soon as setup finishes and whenever it is asked; the launchd tick plans
before the brief. They are separate processes, so the app's own "one at a time" could not
stop them colliding — and when they did (setup finished after the brief time, so both
started in the same second), the second was refused ("your day state changed") after
paying for a model call, and the person was told their plan wasn't written when it had
been. This lock file, in app data and never in the folder, makes the second one wait.

A lock whose process has gone, or that is older than any planning run could be, is stale
and taken over — a crash costs a lock file, never a day without a plan.
"""

from __future__ import annotations

import fcntl
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

NAME = "plan.lock"
STALE_AFTER = 15 * 60  # seconds — longer than two attempts at three minutes and the checks


class Busy(Exception):
    """Another process is planning, and this one would not wait (longer)."""


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def holder(state_dir: str | Path) -> dict | None:
    """Who holds the lock, or None. A stale lock is removed on the way."""
    path = Path(state_dir) / NAME
    return _check_or_claim(path) if path.exists() else None


def _check_or_claim(path: Path, by: str | None = None) -> dict | None:
    # Serialize just the metadata check and write. Otherwise a competing poll can
    # mistake the empty file between O_EXCL and json.dump for a stale lock.
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        try:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"by": "another run"}
        other = _read_holder(path)
        if other is None and by is not None:
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:  # an older runner without the directory lock
                return {"by": "another run"}
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "by": by, "at": time.time()}, handle)
        return other
    finally:
        os.close(directory)


def _read_holder(path: Path) -> dict | None:
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError:
        return {"by": "another run"}
    except ValueError:
        info = {}
    pid, at = info.get("pid"), info.get("at", 0)
    if not isinstance(pid, int) or not _alive(pid) or time.time() - float(at or 0) > STALE_AFTER:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        return None
    return info


@contextmanager
def holding(state_dir: str | Path, by: str, wait: float = 0, poll: float = 0.25) -> Iterator[bool]:
    """Hold the planning lock for the body. Waits up to ``wait`` seconds for another holder,
    then raises Busy. Yields whether it had to wait — the other run may have just done the
    work this one came to do. Back off to at most ``poll`` seconds between attempts."""
    if poll <= 0:
        raise ValueError("poll must be positive")
    path = Path(state_dir) / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + wait
    waited = False
    delay = min(0.01, poll)
    while (other := _check_or_claim(path, by)) is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Busy(f"{other.get('by', 'another run')} is planning today right now")
        waited = True
        time.sleep(min(delay, remaining))
        delay = min(delay * 2, poll)
    try:
        yield waited
    finally:
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("pid") == os.getpid():
                path.unlink()
        except (FileNotFoundError, ValueError):
            pass
