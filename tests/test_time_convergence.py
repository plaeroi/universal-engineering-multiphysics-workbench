import numpy as np
import pytest

from uemw.examples import example
from uemw.sdk import Simulation


@pytest.mark.parametrize('method,lower',[('implicit',.9),('crank_nicolson',1.99)])
def test_temporal_order_against_independent_discrete_eigenmode(method,lower):
    n=16
    x=(np.arange(n)+.5)/n
    eigenvalue=4*n*n*np.sin(np.pi/(2*n))**2
    exact=np.sin(np.pi*x)*np.exp(-eigenvalue*.1)
    errors=[]
    for dt in [.01,.005,.0025]:
        m=example('thermal')
        m['geometry']['kind']='line'
        m['mesh']={'nx':n,'ny':1}
        m['material']={'conductivity':1,'density':1,'specific_heat':1}
        m['boundaries']={s:{'kind':'dirichlet','value':0} for s in ['left','right']}
        m['initial']['value']=[np.sin(np.pi*x).tolist()]
        m['solver'].update(method=method,dt=dt,final_time=.1,output_interval=10)
        r=Simulation(m).solve()
        errors.append(float(np.linalg.norm(r['fields']['temperature'][0]-exact)))
        assert abs(r['diagnostics']['balance_error'])<1e-10
    assert np.log2(errors[-2]/errors[-1])>lower
