"""Typed local SDK with the same validated models as the HTTP API."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

import numpy as np

from .contracts import Model, validated
from .mesh import generate_mesh


class Simulation:
    def __init__(self, model: dict[str,Any] | Model):
        self.model=validated(model)

    def mesh(self) -> dict[str,Any]:
        return generate_mesh(self.model)

    def solve(self, cancel: Callable[[],bool] | None = None) -> dict[str,Any]:
        from .coupling import solve as coupled
        from .diffusion import solve as diffusion
        from .fluids import solve as fluids
        from .structural import solve as structural
        solver={'thermal':diffusion,'electrostatics':diffusion,'fluids':fluids,
                'structural':structural,'coupled':coupled}[self.model['physics']]
        result=solver(self.model,cancel)
        if result['diagnostics'].get('time_completed') is False:
            raise RuntimeError('fluid final time not reached before max_steps; inspect settings')
        if 'stress' in result['fields']:
            result['fields']['von_mises_stress']=np.abs(result['fields']['stress'])
            result['units']['von_mises_stress']='Pa'
            result['metadata']['equivalent_stress_assumption']='uniaxial stress at the reported element/fiber location'
            locations=result['metadata'].get('field_locations',{})
            if 'stress' in locations:
                locations['von_mises_stress']=locations['stress']
        if self.model['physics']=='fluids':
            pressure=result['fields']['pressure']
            result['fields']['pressure_gradient_x']=np.gradient(pressure,result['x'],axis=1)
            result['fields']['pressure_gradient_y']=np.gradient(pressure,result['y'],axis=0)
            result['units'].update(pressure_gradient_x='Pa/m',pressure_gradient_y='Pa/m')
            result['metadata']['pressure_gradient_definition']='derivative of reported dynamic pressure; channel forcing gradient is separate'
        for field in result['fields'].values():
            if not np.isfinite(field).all():
                raise RuntimeError('solver returned non-finite field')
        result['metadata']['model']=self.model
        coords=result['metadata'].setdefault('field_coordinates',{})
        if 'velocity_x_faces' in result['fields']:
            coords['velocity_x_faces']={'x':np.linspace(0,self.model['geometry']['length'],self.model['mesh']['nx']+1),
                                         'y':result['y']}
            coords['velocity_y_faces']={'x':result['x'],
                'y':np.linspace(0,self.model['geometry']['height'],self.model['mesh']['ny']+1)}
        return result

    @staticmethod
    def export(result: dict[str,Any], path: str | Path | BinaryIO) -> None:
        import json

        from .persistence import jsonable
        arrays: dict[str,Any] = dict(result['fields'],x=result['x'],y=result['y'])
        frames=result.get('frames',[])
        arrays['frame_times']=np.asarray([frame['time'] for frame in frames])
        for i,frame in enumerate(frames):
            for name,a in frame['fields'].items():
                arrays[f'frame_{i:03d}_{name}']=a
        metadata={key:result.get(key,{}) for key in ('units','diagnostics','metadata','history')}
        arrays['metadata_json']=np.asarray(json.dumps(jsonable(metadata),allow_nan=False))
        np.savez_compressed(path,**arrays)
