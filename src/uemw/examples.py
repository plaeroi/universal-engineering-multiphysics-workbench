"""Reproducible SI input examples, never precomputed output fields."""
from __future__ import annotations

from typing import Any


def example(physics: str) -> dict[str, Any]:
    m: dict[str, Any] = {'id': physics+'-example','schema_version':'1.0','physics':physics,
        'geometry':{'kind':'rectangle','length':1.,'height':1.}, 'mesh':{'nx':24,'ny':24},
        'material':{},'equation':{},'boundaries':{
            'left':{'kind':'dirichlet','value':400.},'right':{'kind':'dirichlet','value':300.},
            'bottom':{'kind':'insulated'},'top':{'kind':'insulated'}},
        'initial':{'value':300.},'solver':{'method':'steady','dt':.001,'final_time':.1,
            'max_steps':10000,'tolerance':1e-8,'max_iterations':2000,'output_interval':10},
        'outputs':[],'unit_system':'SI','provenance':{'description':'UEMW reproducible input example'}}
    if physics=='thermal':
        m['material']={'conductivity':10.,'density':1000.,'specific_heat':1000.}
        m['equation']={'source':0.}
    elif physics=='electrostatics':
        m['material']={'permittivity':8.8541878128e-12}
        m['equation']={'charge_density':0.}
        m['boundaries']['left']['value']=100.
        m['boundaries']['right']['value']=0.
    elif physics=='fluids':
        m['material']={'density':1.,'dynamic_viscosity':.1}
        m['equation']={'case':'cavity','lid_velocity':1.}
        m['boundaries']={}
        m['initial']={'value':0.}
        m['solver'].update(method='explicit',dt=.001,final_time=.1,output_interval=10)
    elif physics=='structural':
        m['geometry']['kind']='line'
        m['mesh']['ny']=1
        m['material']={'young_modulus':200e9,'area':.001,'poisson_ratio':.3}
        m['equation']={'kind':'bar','distributed_load':0.}
        m['boundaries']={'left':{'kind':'fixed'},'right':{'kind':'force','value':1000.}}
    elif physics=='coupled':
        m['geometry']['kind']='line'
        m['mesh']['ny']=1
        m['material']={'conductivity':10.,'young_modulus':200e9,'area':.001,
                       'thermal_expansion':12e-6,'reference_temperature':300.}
        m['boundaries']={'left':{'kind':'dirichlet','value':400.},'right':{'kind':'dirichlet','value':400.}}
        m['equation']={'source':0.,'structural_boundaries':{'left':{'kind':'fixed'},'right':{'kind':'force','value':0.}}}
    else:
        raise ValueError('unsupported physics')
    return m
