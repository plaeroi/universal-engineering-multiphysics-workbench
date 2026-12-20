"""Sparse solves with measured residuals and explicit failure semantics."""
from __future__ import annotations

import time
import warnings
from typing import Any

import numpy as np
from scipy.sparse.linalg import MatrixRankWarning, cg, spsolve


def linear_solve(A: Any, b: Any, settings: dict[str, Any]) -> tuple[Any, dict[str, Any], list[dict]]:
    if not np.isfinite(A.data).all() or not np.isfinite(b).all():
        raise ValueError('non-finite linear system')
    start=time.perf_counter()
    history: list[dict] = []
    norm=max(float(np.linalg.norm(b)),np.finfo(float).tiny)
    if settings.get('linear_method','direct')=='cg':
        def record(x: Any) -> None:
            history.append({'iteration':len(history)+1,'residual':float(np.linalg.norm(A@x-b)/norm)})
        x,info=cg(A,b,rtol=settings['tolerance'],atol=0,maxiter=settings['max_iterations'],callback=record)
        if info!=0:
            raise RuntimeError(f'linear solver nonconvergence: cg info={info}')
        iterations=len(history)
    else:
        with warnings.catch_warnings():
            warnings.simplefilter('error',MatrixRankWarning)
            try:
                x=spsolve(A,b)
            except MatrixRankWarning as exc:
                raise ValueError('singular linear system') from exc
        iterations=1
    residual=float(np.linalg.norm(A@x-b))
    relative=residual/norm
    if not np.isfinite(x).all() or relative>max(1e-7,settings['tolerance']*100):
        raise RuntimeError(f'invalid solver output: relative residual {relative}')
    if not history:
        history=[{'iteration':1,'residual':relative}]
    return x, {'matrix_dimensions':list(A.shape),'nonzeros':int(A.nnz),'residual_norm':residual,
               'relative_residual':relative,'iterations':iterations,'termination':'linear tolerance satisfied',
               'linear_solve_seconds':time.perf_counter()-start}, history
