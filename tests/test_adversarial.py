import copy

import numpy as np
import pytest

from uemw.contracts import Model
from uemw.examples import example
from uemw.sdk import Simulation


@pytest.mark.parametrize('key,value',[('density',-1),('conductivity',0),('specific_heat',-2),
                                     ('conductivity',float('nan')),('poisson_ratio',.5)])
def test_invalid_material(key,value):
    m=example('thermal')
    m['material'][key]=value
    with pytest.raises(ValueError):
        Model.model_validate(m)


@pytest.mark.parametrize('change',[{'schema_version':'0'}, {'mesh':{'nx':0}},
    {'solver':{'dt':0}}, {'solver':{'method':'magic'}}, {'unit_system':'imperial'},
    {'boundaries':{}}, {'geometry':{'kind':'circle'}}, {'execute':'os.system'}])
def test_invalid_contract(change):
    with pytest.raises(ValueError):
        Model.model_validate(example('thermal')|change)


def test_array_shape_failure_and_nonconvergence():
    m=example('thermal')
    m['equation']['source']=[1,2,3]
    with pytest.raises(ValueError,match='shape'):
        Simulation(m).solve()
    m=example('thermal')
    m['solver'].update(linear_method='cg',max_iterations=1,tolerance=1e-12)
    with pytest.raises(RuntimeError,match='nonconvergence'):
        Simulation(m).solve()


def test_thermal_coupling_failure_and_restrained():
    m=example('coupled')
    m['boundaries']={s:{'kind':'insulated'} for s in ('left','right')}
    with pytest.raises(ValueError,match='anchor'):
        Simulation(m).solve()
    m=example('coupled')
    m['equation']['structural_boundaries']['right']={'kind':'fixed'}
    r=Simulation(m).solve()
    assert np.max(np.abs(r['fields']['displacement']))<1e-10
    assert np.mean(r['fields']['stress'])==pytest.approx(-240e6,rel=1e-10)


def test_reproducibility():
    m=example('electrostatics')
    a=Simulation(copy.deepcopy(m)).solve()
    b=Simulation(copy.deepcopy(m)).solve()
    assert np.array_equal(a['fields']['potential'],b['fields']['potential'])


def test_probes():
    from uemw.postprocessing import probe
    r=Simulation(example('thermal')).solve()
    p=probe(r,'temperature',.5,.5)
    assert p['value']==pytest.approx(350)
    with pytest.raises(ValueError):
        probe(r,'temperature',-1,.5)
    r=Simulation(example('structural')).solve()
    assert probe(r,'stress',.5)['value']==pytest.approx(1e6)


def test_unsupported_structural_time_and_missing_expansion_parameters():
    m=example('structural')
    m['solver']['method']='explicit'
    with pytest.raises(ValueError,match='steady'):
        Simulation(m).solve()
    m=example('structural')
    m['equation']['temperature']=400
    with pytest.raises(ValueError,match='thermal_expansion'):
        Simulation(m).solve()


def test_tiny_final_time_and_single_row_rectangle():
    from uemw.mesh import generate_mesh
    m=example('thermal')
    m['mesh']={'nx':4,'ny':1}
    m['geometry']['height']=7
    mesh=generate_mesh(m)
    assert mesh['nodes']==10
    assert mesh['quality']['min_cell_measure']==pytest.approx(1.75)
    assert mesh['quality']['aspect_ratio']==28
    m['solver'].update(method='implicit',final_time=1e-12,dt=1e6)
    r=Simulation(m).solve()
    assert r['frames'][-1]['time']==pytest.approx(1e-12,abs=1e-20)


def test_fluid_frames_bounded_and_supported_method():
    m=example('fluids')
    m['mesh']={'nx':6,'ny':6}
    m['solver'].update(dt=.0001,final_time=.03,output_interval=1)
    r=Simulation(m).solve()
    assert len(r['frames'])<=100
    assert r['frames'][-1]['time']==pytest.approx(.03)
    m['solver']['method']='implicit'
    with pytest.raises(ValueError,match='explicit'):
        Simulation(m).solve()


def test_malformed_nested_numeric_values_are_validation_errors():
    m=example('thermal')
    m['material']['conductivity']={'malformed':1}
    with pytest.raises(ValueError):
        Model.model_validate(m)
    m=example('thermal')
    m['boundaries']['left']['value']='not a temperature'
    with pytest.raises(ValueError):
        Model.model_validate(m)
    m=example('fluids')
    m['solver'].update(method='explicit',max_steps=1,final_time=1)
    with pytest.raises(RuntimeError,match='final time not reached'):
        Simulation(m).solve()


def test_derived_equivalent_stress_and_hydrostatic_pressure_gradient():
    m=example('coupled')
    m['equation']['structural_boundaries']['right']={'kind':'fixed'}
    r=Simulation(m).solve()
    assert np.mean(r['fields']['von_mises_stress'])==pytest.approx(240e6,rel=1e-10)
    m=example('fluids')
    m['mesh']={'nx':6,'ny':6}
    m['material']={'density':2,'dynamic_viscosity':1}
    m['equation']={'case':'couette','lid_velocity':0,'body_force':[0,-9.81]}
    m['solver'].update(final_time=.01,dt=.001)
    r=Simulation(m).solve()
    assert np.max(np.abs(r['fields']['pressure_gradient_x']))<1e-6
    assert np.max(np.abs(r['fields']['pressure_gradient_y']+19.62))<1e-6
