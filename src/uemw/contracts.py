"""Versioned SI input contracts and conservative laptop resource limits."""
from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .limits import MAX_CELLS, MAX_ITERATIONS, MAX_STEPS


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class Geometry(Strict):
    kind: Literal['line', 'rectangle', 'circle', 'box', 'cylinder'] = 'rectangle'
    length: float = Field(default=1, gt=0, le=1e6)
    height: float = Field(default=1, gt=0, le=1e6)
    depth: float = Field(default=1, gt=0, le=1e6)
    radius: float = Field(default=.5, gt=0, le=1e6)
    coordinate_system: Literal['cartesian'] = 'cartesian'


class Mesh(Strict):
    nx: int = Field(default=24, ge=2, le=512)
    ny: int = Field(default=24, ge=1, le=512)


class Solver(Strict):
    method: Literal['steady', 'explicit', 'implicit', 'crank_nicolson'] = 'steady'
    dt: float = Field(default=.001, gt=0, le=1e6)
    final_time: float = Field(default=.1, gt=0, le=1e6)
    max_steps: int = Field(default=min(10000,MAX_STEPS), ge=1, le=MAX_STEPS)
    tolerance: float = Field(default=1e-8, ge=1e-13, le=.1)
    max_iterations: int = Field(default=min(2000,MAX_ITERATIONS), ge=1, le=MAX_ITERATIONS)
    output_interval: int = Field(default=10, ge=1, le=50000)
    linear_method: Literal['direct', 'cg'] = 'direct'


class Model(Strict):
    id: str = Field(default='model', min_length=1, max_length=100, pattern=r'^[A-Za-z0-9_\-]+$')
    schema_version: Literal['1.0'] = '1.0'
    physics: Literal['thermal', 'electrostatics', 'fluids', 'structural', 'coupled']
    geometry: Geometry = Field(default_factory=Geometry)
    mesh: Mesh = Field(default_factory=Mesh)
    material: dict[str, Any]
    equation: dict[str, Any] = Field(default_factory=dict)
    boundaries: dict[str, dict[str, Any]]
    initial: dict[str, Any] = Field(default_factory=lambda: {'value': 300.0})
    solver: Solver = Field(default_factory=Solver)
    outputs: list[str] = Field(default_factory=list, max_length=32)
    unit_system: Literal['SI'] = 'SI'
    provenance: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode='after')
    def physics_checks(self) -> Model:
        def finite(v: Any) -> None:
            if isinstance(v, dict):
                for item in v.values():
                    finite(item)
            elif isinstance(v, list):
                for item in v:
                    finite(item)
            elif isinstance(v, (float, int)) and not math.isfinite(v):
                raise ValueError('non-finite input')
        finite(self.model_dump())
        if self.mesh.nx * self.mesh.ny > MAX_CELLS:
            raise ValueError(f'mesh exceeds {MAX_CELLS} cells')
        if len(str(self.model_dump())) > 2_000_000:
            raise ValueError('model payload too large')
        if self.geometry.kind not in ('line', 'rectangle'):
            raise ValueError('this geometry is inspection-only; solvers require line or rectangle')
        required = {'thermal': ['conductivity'], 'electrostatics': ['permittivity'],
                    'fluids': ['density', 'dynamic_viscosity'], 'structural': ['young_modulus'],
                    'coupled': ['conductivity', 'young_modulus', 'thermal_expansion', 'reference_temperature']}
        for key in required[self.physics]:
            if key not in self.material:
                raise ValueError(f'missing material.{key}')
        positive = {'conductivity','density','specific_heat','dynamic_viscosity','young_modulus',
                    'permittivity','area','second_moment'}
        for key, value in self.material.items():
            try:
                a = np.asarray(value, dtype=float)
            except (ValueError,TypeError,OverflowError) as exc:
                raise ValueError(f'material.{key} requires numeric values') from exc
            if not np.isfinite(a).all() or (key in positive and np.any(a <= 0)):
                raise ValueError(f'invalid material.{key}')
            if key not in ('conductivity','permittivity') and a.ndim != 0:
                raise ValueError(f'material.{key} requires a scalar')
        if 'poisson_ratio' in self.material and not -1 < self.material['poisson_ratio'] < .5:
            raise ValueError('Poisson ratio must be between -1 and 0.5')
        if self.physics in ('thermal','electrostatics','coupled'):
            sides = {'left','right'} if self.geometry.kind == 'line' else {'left','right','bottom','top'}
            if set(self.boundaries) != sides:
                raise ValueError('boundary completeness: exactly one condition per domain side required')
            for bc in self.boundaries.values():
                if bc.get('kind') not in ('dirichlet','flux','insulated','robin'):
                    raise ValueError('unsupported diffusion boundary')
                if set(bc) - {'kind','value','h','ambient'}:
                    raise ValueError('unknown boundary keys')
                for numeric_key in ('value','h','ambient'):
                    if numeric_key in bc:
                        try:
                            number=float(bc[numeric_key])
                        except (ValueError,TypeError,OverflowError) as exc:
                            raise ValueError(f'boundary {numeric_key} requires a scalar number') from exc
                        if not math.isfinite(number):
                            raise ValueError('non-finite boundary data')
                        bc[numeric_key]=number
                if bc['kind'] in ('dirichlet','flux') and 'value' not in bc:
                    raise ValueError('boundary value required')
                if bc['kind']=='robin' and (bc.get('h',0)<=0 or 'ambient' not in bc):
                    raise ValueError('Robin requires positive h and ambient')
                if self.physics=='electrostatics' and bc['kind']=='robin':
                    raise ValueError('electrostatic Robin boundary unsupported')
        if self.physics == 'thermal' and self.solver.method != 'steady':
            if not {'density','specific_heat'} <= self.material.keys():
                raise ValueError('transient thermal requires density and specific_heat')
        if self.physics == 'structural':
            if self.solver.method != 'steady':
                raise ValueError('structural mechanics supports steady static solutions only')
            if 'temperature' in self.equation and not {'thermal_expansion','reference_temperature'} <= self.material.keys():
                raise ValueError('temperature load requires thermal_expansion and reference_temperature')
            if set(self.equation)-{'kind','temperature','distributed_load','nodal_forces'}:
                raise ValueError('unsupported structural equation option')
        if self.physics=='fluids' and self.solver.method!='explicit':
            raise ValueError('fluid time integration supports explicit method only')
        if self.physics in ('electrostatics','coupled') and self.solver.method!='steady':
            raise ValueError('this physics supports steady method only')
        if self.physics in ('thermal','coupled'):
            for bc in self.boundaries.values():
                temp_key='value' if bc['kind']=='dirichlet' else 'ambient' if bc['kind']=='robin' else None
                if temp_key and np.any(np.asarray(bc[temp_key])<0):
                    raise ValueError('absolute temperature must be Kelvin >=0')
        return self


def validated(model: dict[str, Any] | Model) -> dict[str, Any]:
    return Model.model_validate(model).model_dump()
