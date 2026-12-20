"""Environment-configurable admission budgets with finite safety ceilings."""
from __future__ import annotations

import os


def budget(name: str, default: int, ceiling: int) -> int:
    value=int(os.environ.get('UEMW_'+name,str(default)))
    if not 1<=value<=ceiling:
        raise ValueError(f'UEMW_{name} must be in 1..{ceiling}')
    return value


MAX_CELLS=budget('MAX_CELLS',16384,16384)
MAX_STEPS=budget('MAX_STEPS',50000,50000)
MAX_ITERATIONS=budget('MAX_ITERATIONS',20000,20000)
MAX_FRAMES=budget('MAX_FRAMES',100,100)
MAX_PAYLOAD=budget('MAX_PAYLOAD',2000000,2000000)
MAX_RUNS=budget('MAX_RUNS',1000,1000)
MAX_ARRAY_BYTES=budget('MAX_ARRAY_BYTES',128*1024*1024,128*1024*1024)
MAX_STORAGE_BYTES=budget('MAX_STORAGE_BYTES',512*1024*1024,512*1024*1024)
MAX_WORKERS=budget('MAX_WORKERS',1,2)
MAX_PENDING=budget('MAX_PENDING',4,8)
MAX_RUN_SECONDS=budget('MAX_RUN_SECONDS',120,3600)
