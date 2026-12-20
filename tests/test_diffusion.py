import numpy as np
import pytest

from uemw.contracts import Model
from uemw.diffusion import solve
from uemw.examples import example
from uemw.mesh import generate_mesh
from uemw.units import convert


def test_units_and_contracts():
    assert convert(25, 'degC', 'K', 'temperature') == 298.15
    assert convert(10, 'delta_degC', 'K', 'temperature_difference') == 10
    assert convert(1, 'mm', 'm', 'length') == .001
    with pytest.raises(ValueError):
        convert(1, 'Pa', 'm', 'length')
    m = example('thermal')
    for bad in [dict(schema_version='2'), dict(material={'conductivity': 0}), dict(mesh={'nx': 1000000})]:
        with pytest.raises(ValueError):
            Model.model_validate(m | bad)


def test_linear_slab_and_balance():
    m = example('thermal')
    m['geometry']['kind'] = 'line'
    m['mesh'] = {'nx': 20, 'ny': 1}
    m['boundaries'] = {'left': {'kind': 'dirichlet', 'value': 300}, 'right': {'kind': 'dirichlet', 'value': 400}}
    r = solve(m)
    assert np.max(np.abs(r['fields']['temperature'][0] - (300 + 100*r['x']))) < 1e-10
    assert abs(r['diagnostics']['balance_error']) < 1e-8


@pytest.mark.parametrize('physics, coefficient, source, field', [
    ('thermal', 'conductivity', 'source', 'temperature'),
    ('electrostatics', 'permittivity', 'charge_density', 'potential'),
])
def test_manufactured_second_order(physics, coefficient, source, field):
    errors = []
    for n in [8, 16, 32]:
        m = example(physics)
        m['mesh'] = {'nx': n, 'ny': n}
        m['geometry'].update(length=1, height=1)
        x = (np.arange(n)+.5)/n
        X,Y = np.meshgrid(x,x)
        exact = np.sin(np.pi*X)*np.sin(np.pi*Y)
        m['material'][coefficient] = 1
        m['equation'][source] = (2*np.pi**2*exact).tolist()
        m['boundaries'] = {s: {'kind': 'dirichlet', 'value': 0} for s in ['left','right','bottom','top']}
        r = solve(m)
        errors.append(np.sqrt(np.mean((r['fields'][field]-exact)**2)))
        assert abs(r['diagnostics']['balance_error']) < 1e-9
    assert np.log2(errors[-2]/errors[-1]) > 1.9


def test_transient_mode_and_explicit_stability():
    m = example('thermal')
    m['geometry']['kind'] = 'line'
    m['mesh'] = {'nx': 40, 'ny': 1}
    m['material'] = {'conductivity':1,'density':1,'specific_heat':1}
    x = (np.arange(40)+.5)/40
    m['initial'] = {'value': np.sin(np.pi*x).reshape(1,-1).tolist()}
    m['boundaries'] = {s:{'kind':'dirichlet','value':0} for s in ['left','right']}
    m['solver'].update(method='crank_nicolson',dt=.0005,final_time=.02,output_interval=10)
    r = solve(m)
    assert np.max(np.abs(r['fields']['temperature'][0]-np.exp(-np.pi**2*.02)*np.sin(np.pi*x))) < .0002
    assert r['frames'][-1]['time'] == pytest.approx(.02)
    m['solver'].update(method='explicit',dt=.1)
    with pytest.raises(ValueError, match='stability'):
        solve(m)


def test_flux_robin_and_variable_material():
    m = example('thermal')
    m['geometry']['kind']='line'
    m['mesh']={'nx':20,'ny':1}
    m['material']['conductivity']=[[1]*10+[2]*10]
    m['boundaries']={'left':{'kind':'dirichlet','value':300}, 'right':{'kind':'robin','h':10,'ambient':400}}
    r=solve(m)
    q=100/(.5/1+.5/2+1/10)
    assert np.mean(r['fields']['heat_flux_x']) == pytest.approx(-q,rel=1e-10)
    assert abs(r['diagnostics']['balance_error'])<1e-8
    m['boundaries']['right']={'kind':'flux','value':-100}
    r=solve(m)
    assert np.mean(r['fields']['heat_flux_x'])==pytest.approx(-100)


def test_invalid_boundary_mesh_source_and_cancel():
    m=example('thermal')
    m['boundaries']={s:{'kind':'insulated'} for s in ['left','right','bottom','top']}
    with pytest.raises(ValueError, match='anchor'):
        solve(m)
    m=example('thermal')
    m['mesh']['nx']=0
    with pytest.raises(ValueError):
        generate_mesh(m)
    with pytest.raises(RuntimeError, match='cancelled'):
        solve(example('thermal'),lambda:True)
