"""Orthogonal mesh generation and explicit inspection-only geometry primitives."""
from __future__ import annotations

from typing import Any

import numpy as np

from .contracts import validated


def geometry_info(g: dict[str, Any]) -> dict[str, Any]:
    from .contracts import Geometry
    d=Geometry.model_validate(g)
    volumes={'line':d.length,'rectangle':d.length*d.height,'circle':np.pi*d.radius**2,
             'box':d.length*d.height*d.depth,'cylinder':np.pi*d.radius**2*d.height}
    return d.model_dump() | {'measure':volumes[d.kind], 'numerical_mesh_supported':d.kind in ('line','rectangle')}


def generate_mesh(model: dict[str, Any]) -> dict[str, Any]:
    m=validated(model)
    nx=m['mesh']['nx']
    line=m['geometry']['kind']=='line'
    ny=1 if line else m['mesh']['ny']
    L=m['geometry']['length']
    H=1 if m['geometry']['kind']=='line' else m['geometry']['height']
    dx,dy=L/nx,H/ny
    x=(np.arange(nx)+.5)*dx
    y=np.array([0.]) if m['geometry']['kind']=='line' else (np.arange(ny)+.5)*dy
    return {'x':x.tolist(),'y':y.tolist(),'nodes':(nx+1) if line else (nx+1)*(ny+1),
            'cells':nx*ny,'spacing':{'dx':dx,'dy':dy},'shape':[ny,nx],
            'boundaries':list(m['boundaries']), 'quality':{'min_cell_measure':dx if line else dx*dy,
             'aspect_ratio':1 if line else max(dx/dy,dy/dx),'degenerate_cells':0,
             'connected':True,'boundary_consistent':True}, 'location':'cell centers'}
