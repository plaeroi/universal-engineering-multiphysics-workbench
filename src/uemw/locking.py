"""Cross-platform single executor ownership of a local data directory."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def acquire(root: Path) -> Any:
    root.mkdir(parents=True,exist_ok=True)
    handle=(root/'executor.lock').open('a+b')
    handle.seek(0,2)
    if handle.tell()==0:
        handle.write(b'0')
        handle.flush()
    handle.seek(0)
    try:
        if os.name=='nt':
            from importlib import import_module
            msvcrt=import_module('msvcrt')
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            from importlib import import_module
            fcntl=import_module('fcntl')
            fcntl.flock(handle.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        raise ValueError('another UEMW executor owns this data directory') from exc
    return handle


def release(handle: Any) -> None:
    handle.close()
