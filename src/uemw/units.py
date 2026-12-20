"""Explicit dimension-aware engineering conversions; no implicit Celsius mixing."""
from __future__ import annotations

UNITS: dict[str, tuple[str, float, float]] = {}
DEFINITIONS: dict[str, dict[str, float]] = {
    'length': {'m':1, 'mm':1e-3, 'cm':1e-2, 'in':.0254},
    'area': {'m2':1, 'mm2':1e-6}, 'volume': {'m3':1, 'L':.001},
    'time': {'s':1, 'min':60, 'h':3600}, 'mass': {'kg':1,'g':.001},
    'density': {'kg/m3':1,'g/cm3':1000}, 'velocity': {'m/s':1,'km/h':1/3.6},
    'acceleration': {'m/s2':1,'g0':9.80665},
    'pressure': {'Pa':1,'kPa':1000,'MPa':1e6,'bar':1e5},
    'force': {'N':1,'kN':1000}, 'energy': {'J':1,'kJ':1000}, 'power': {'W':1,'kW':1000},
    'thermal_conductivity': {'W/(m K)':1}, 'dynamic_viscosity': {'Pa s':1,'cP':.001},
    'kinematic_viscosity': {'m2/s':1,'cSt':1e-6},
    'elastic_modulus': {'Pa_E':1,'MPa_E':1e6,'GPa':1e9},
    'electrical_potential': {'V':1,'kV':1000}, 'electric_field': {'V/m':1,'kV/m':1000},
    'permittivity': {'F/m':1,'pF/m':1e-12},
    'temperature_difference': {'delta_K':1,'delta_degC':1,'delta_degF':5/9},
}
for dimension, definitions in DEFINITIONS.items():
    for unit, factor in definitions.items():
        UNITS[unit] = (dimension, factor, 0)
UNITS.update({'K':('temperature',1,0),'degC':('temperature',1,273.15),
              'degF':('temperature',5/9,273.15-32*5/9)})


def convert(value: float, source: str, target: str, dimension: str) -> float:
    import math
    if not math.isfinite(value):
        raise ValueError('non-finite quantity')
    def unit(name: str) -> tuple[str,float,float]:
        if name == 'K' and dimension == 'temperature_difference':
            return dimension,1,0
        if name in ('Pa','MPa') and dimension == 'elastic_modulus':
            return dimension, 1 if name=='Pa' else 1e6,0
        if name not in UNITS:
            raise ValueError(f'unsupported unit {name}')
        return UNITS[name]
    ds,fs,os=unit(source)
    dt,ft,ot=unit(target)
    if ds != dimension or dt != dimension:
        raise ValueError('incompatible dimensions')
    si = value*fs+os
    if dimension == 'temperature' and si < 0:
        raise ValueError('absolute temperature below zero Kelvin')
    return (si-ot)/ft
