"""Bounded local run lifecycle with cancellation-safe publication."""
from __future__ import annotations

import platform
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import __version__
from .contracts import validated
from .limits import MAX_PENDING, MAX_RUN_SECONDS, MAX_WORKERS
from .locking import acquire, release
from .mesh import generate_mesh
from .persistence import Store
from .sdk import Simulation

TERMINAL={'COMPLETED','FAILED','CANCELLED'}
LEGAL={'CREATED':{'VALIDATED','FAILED'},'VALIDATED':{'MESHED','FAILED'},'MESHED':{'QUEUED','FAILED'},
       'QUEUED':{'RUNNING','CANCELLED','FAILED'},'RUNNING':TERMINAL}


class Engine:
    def __init__(self, root: str | Path = '.uemw'):
        self.ownership=acquire(Path(root))
        self.store=Store(Path(root),recover=True)
        self.lock=threading.RLock()
        self.pool=ThreadPoolExecutor(max_workers=MAX_WORKERS,thread_name_prefix='uemw')
        self.events: dict[str,threading.Event]={}
        self.closed=False

    def __enter__(self) -> Engine:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def transition(self, rid: str, state: str, **info: Any) -> None:
        current=self.store.status(rid)['state']
        if state not in LEGAL.get(current,set()):
            raise ValueError(f'illegal lifecycle transition {current} -> {state}')
        self.store.update(rid,state,expected=current,**info)

    def submit(self, model: dict[str,Any]) -> dict[str,Any]:
        m=validated(model)
        with self.lock:
            if self.closed or len(self.events)>=MAX_PENDING:
                raise ValueError(f'executor closed or queue capacity ({MAX_PENDING}) exceeded')
            rid=self.store.create(m)
            self.transition(rid,'VALIDATED')
            mesh=generate_mesh(m)
            self.transition(rid,'MESHED',mesh=mesh)
            self.transition(rid,'QUEUED',progress=.05)
            event=threading.Event()
            self.events[rid]=event
            self.pool.submit(self._run,rid,m,event)
            return self.store.status(rid)

    def _run(self, rid: str, model: dict[str,Any], event: threading.Event) -> None:
        start=time.time()
        monotonic_start=time.monotonic()
        try:
            with self.lock:
                if event.is_set():
                    return
                self.transition(rid,'RUNNING',progress=.1,started_at=start)
            marker=self.store.root/f'{rid}.cancel'
            def cancelled() -> bool:
                if time.monotonic()-monotonic_start>MAX_RUN_SECONDS:
                    raise RuntimeError(f'run wall-time budget {MAX_RUN_SECONDS}s exceeded')
                return event.is_set() or marker.exists()
            result=Simulation(model).solve(cancelled)
            result['metadata']['provenance']={'uemw_version':__version__,'python':platform.python_version(),
                'platform':platform.platform(),'started_at_unix':start,'elapsed_seconds':time.time()-start}
            with self.lock:
                if cancelled():
                    if self.store.status(rid)['state'] not in TERMINAL:
                        self.transition(rid,'CANCELLED',progress=0)
                    return
                self.store.save(rid,result)
                if cancelled() or self.store.status(rid)['state']=='CANCELLED':
                    if self.store.status(rid)['state'] not in TERMINAL:
                        self.transition(rid,'CANCELLED',progress=0)
                    (self.store.arrays/f'{rid}.npz').unlink(missing_ok=True)
                    return
                self.transition(rid,'COMPLETED',progress=1,elapsed_seconds=time.time()-start)
        except Exception as exc:
            with self.lock:
                if self.store.status(rid)['state'] not in TERMINAL:
                    requested=event.is_set() or (self.store.root/f'{rid}.cancel').exists()
                    self.transition(rid,'CANCELLED' if requested else 'FAILED',error=str(exc),progress=0)
        finally:
            with self.lock:
                self.events.pop(rid,None)
                (self.store.root/f'{rid}.cancel').unlink(missing_ok=True)

    def status(self, rid: str) -> dict[str,Any]:
        with self.lock:
            return self.store.status(rid)

    def cancel(self, rid: str) -> dict[str,Any]:
        with self.lock:
            s=self.store.status(rid)
            if s['state'] in TERMINAL:
                return s
            if rid in self.events:
                self.events[rid].set()
            self.transition(rid,'CANCELLED',progress=0)
            return self.store.status(rid)

    def result(self, rid: str) -> dict[str,Any]:
        with self.lock:
            return self.store.load(rid)

    def close(self) -> None:
        with self.lock:
            self.closed=True
            for rid in list(self.events):
                self.cancel(rid)
        self.pool.shutdown(wait=True,cancel_futures=True)
        release(self.ownership)
