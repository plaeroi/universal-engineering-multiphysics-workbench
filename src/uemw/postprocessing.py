"""Field samples and statistics from actual arrays with explicit locations."""
from __future__ import annotations

from typing import Any

import numpy as np


def coordinates(result: dict[str,Any], field: str) -> tuple[Any,Any]:
    info=result.get('metadata',{}).get('field_coordinates',{}).get(field,{})
    a=np.asarray(result['fields'][field])
    x=np.asarray(info.get('x',result['x']))
    y=np.asarray(info.get('y',result['y']))
    if a.ndim==1 and a.size==x.size-1:
        x=(x[:-1]+x[1:])/2
    return x,y


def probe(result: dict[str,Any], field: str, x: float, y: float = 0) -> dict[str,Any]:
    if field not in result['fields'] or not np.isfinite([x,y]).all():
        raise ValueError('invalid probe field or coordinates')
    a=np.asarray(result['fields'][field])
    xs,ys=coordinates(result,field)
    if not xs[0]<=x<=xs[-1] or (len(ys)>1 and not ys[0]<=y<=ys[-1]):
        raise ValueError('probe outside stored field support (cell centers or nodes)')
    if a.ndim==1:
        value=float(np.interp(x,xs,a))
    else:
        vals=np.array([np.interp(x,xs,row) for row in a])
        value=float(np.interp(y,ys,vals)) if len(ys)>1 else float(vals[0])
    return {'field':field,'x':x,'y':y,'value':value,'unit':result['units'].get(field,''),
            'method':'linear interpolation within stored sample support'}


def statistics(result: dict[str,Any]) -> dict[str,Any]:
    return {k:{'min':float(np.min(v)),'max':float(np.max(v)),
               'mean':float(np.mean(v)),'unit':result['units'].get(k,'')}
            for k,v in result['fields'].items()}
