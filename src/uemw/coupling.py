"""One-way compatible-mesh thermal-to-axial-bar field dependency."""
from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from .contracts import validated
from .diffusion import solve as diffusion
from .structural import solve as mechanics


def solve(model: dict[str,Any], cancel: Callable[[],bool] | None = None) -> dict[str,Any]:
    m=validated(model)
    if m['physics']!='coupled' or m['geometry']['kind']!='line' or m['solver']['method']!='steady':
        raise ValueError('coupling supports steady line thermal to axial bar only')
    eq=m['equation']
    if set(eq)-{'source','structural_boundaries','distributed_load'}:
        raise ValueError('unsupported coupling options')
    thermal=copy.deepcopy(m)
    thermal['physics']='thermal'
    thermal['equation']={'source':eq.get('source',0.)}
    tr=diffusion(thermal,cancel)
    if not tr['diagnostics']['converged'] or tr['units']['temperature']!='K':
        raise ValueError('upstream temperature unavailable or incompatible')
    structural=copy.deepcopy(m)
    structural['physics']='structural'
    structural['equation']={'kind':'bar','temperature':tr['fields']['temperature'].ravel().tolist(),
                            'distributed_load':eq.get('distributed_load',0.)}
    structural['boundaries']=eq.get('structural_boundaries',{})
    if not structural['boundaries']:
        raise ValueError('coupling requires explicit structural_boundaries')
    sr=mechanics(structural,cancel)
    sr['fields'].update(tr['fields'])
    sr['units'].update(tr['units'])
    sr['diagnostics']['thermal']=tr['diagnostics']
    sr['metadata'].update(coupling_order=['thermal','structural'],transfer='identical 1D cells to bar elements',
        field_coordinates={k:{'x':tr['x'],'y':tr['y']} for k in tr['fields']},
        coupling_convergence='one-way acyclic; no fixed point iteration required')
    return sr
