import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from uemw.api import create_app
from uemw.engine import Engine
from uemw.examples import example
from uemw.sdk import Simulation


def wait(engine, rid):
    for _ in range(1000):
        status=engine.status(rid)
        if status['state'] in ('COMPLETED','FAILED','CANCELLED'):
            return status
        time.sleep(.01)
    pytest.fail('run did not terminate')


@pytest.mark.parametrize('physics',['thermal','electrostatics','structural','fluids','coupled'])
def test_api_full_workflow(tmp_path, physics):
    with TestClient(create_app(tmp_path)) as c:
        m=example(physics)
        assert c.get('/api/health').status_code==200
        assert c.post('/api/models',json=m).status_code==200
        assert c.post('/api/mesh',json=m).json()['cells']>0
        start=c.post('/api/runs',json=m)
        assert start.status_code==200, start.text
        rid=start.json()['id']
        for _ in range(1000):
            s=c.get('/api/runs/'+rid).json()
            if s['state'] in ('COMPLETED','FAILED','CANCELLED'):
                break
            time.sleep(.01)
        assert s['state']=='COMPLETED',s
        result=c.get(f'/api/runs/{rid}/results')
        assert result.status_code==200, result.text
        assert result.json()['fields']
        assert c.get(f'/api/runs/{rid}/diagnostics').status_code==200
        assert c.get(f'/api/runs/{rid}/export').content[:2]==b'PK'


def test_coupled_actual_temperature():
    r=Simulation(example('coupled')).solve()
    assert r['fields']['displacement'][-1]==pytest.approx(.0012,rel=1e-9)
    assert np.max(np.abs(r['fields']['stress']))<1e-3


def test_persistence_corruption_and_path(tmp_path):
    with Engine(tmp_path) as e:
        rid=e.submit(example('thermal'))['id']
        assert wait(e,rid)['state']=='COMPLETED'
    with Engine(tmp_path) as e:
        assert e.result(rid)['fields']['temperature'].shape==(24,24)
        with pytest.raises(ValueError):
            e.status('../../private')
        (tmp_path/'arrays'/f'{rid}.npz').write_bytes(b'bad')
        with pytest.raises(ValueError,match='corrupt'):
            e.result(rid)


def test_cancel_race_and_no_result(tmp_path):
    with Engine(tmp_path) as e:
        m=example('thermal')
        m['solver'].update(method='implicit',dt=.0001,final_time=1,output_interval=200)
        rid=e.submit(m)['id']
        e.cancel(rid)
        assert wait(e,rid)['state']=='CANCELLED'
        with pytest.raises(ValueError):
            e.result(rid)


def test_malformed_payload_limits_and_unsupported(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        assert c.post('/api/runs',content='{',headers={'content-type':'application/json'}).status_code==422
        assert c.post('/api/runs',content=' '*2_100_000).status_code==413
        m=example('thermal')
        m['mesh']['nx']=10000000
        assert c.post('/api/runs',json=m).status_code==422
        assert c.get('/api/runs/not-a-uuid').status_code==422


def test_executor_ownership_and_live_cli_store(tmp_path):
    from uemw.persistence import Store
    with Engine(tmp_path) as e:
        with pytest.raises(ValueError,match='another UEMW executor'):
            Engine(tmp_path)
        m=example('thermal')
        m['solver'].update(method='implicit',dt=.0001,final_time=.1,output_interval=20)
        rid=e.submit(m)['id']
        reader=Store(tmp_path)
        assert reader.status(rid)['state']!='FAILED'
        (tmp_path/f'{rid}.cancel').write_text('cancel')
        assert wait(e,rid)['state']=='CANCELLED'


def test_origin_pagination_and_closed_database(tmp_path):
    with TestClient(create_app(tmp_path),base_url='http://127.0.0.1:9000') as c:
        assert c.get('/api/health',headers={'origin':'http://127.0.0.1:9000'}).status_code==200
        assert c.post('/api/models',json=example('thermal'),headers={'origin':'https://hostile.invalid'}).status_code==403
        assert c.get('/api/models?limit=101').status_code==422
    (tmp_path/'metadata.sqlite3').unlink()


def test_face_probes_and_portable_export(tmp_path):
    from uemw.postprocessing import probe
    r=Simulation(example('fluids')).solve()
    p=probe(r,'velocity_x_faces',.5,.5)
    assert np.isfinite(p['value'])
    out=tmp_path/'fields.npz'
    Simulation.export(r,out)
    with np.load(out,allow_pickle=False) as archive:
        assert 'velocity_x' in archive.files
        assert 'metadata_json' in archive.files


def test_cancel_during_array_save_wins(tmp_path):
    with Engine(tmp_path) as e:
        original=e.store.save
        def save_and_cancel(rid,result):
            (tmp_path/f'{rid}.cancel').write_text('cancel')
            original(rid,result)
        e.store.save=save_and_cancel
        rid=e.submit(example('thermal'))['id']
        assert wait(e,rid)['state']=='CANCELLED'
        with pytest.raises(ValueError):
            e.result(rid)


def test_cross_process_cancel_and_compare_exchange(tmp_path):
    from uemw.persistence import Store
    with Engine(tmp_path) as e:
        original=e.store.save
        def save_and_cancel(rid,result):
            Store(tmp_path).request_cancel(rid)
            original(rid,result)
        e.store.save=save_and_cancel
        rid=e.submit(example('thermal'))['id']
        assert wait(e,rid)['state']=='CANCELLED'
        with pytest.raises(ValueError,match='changed concurrently'):
            e.store.update(rid,'COMPLETED',expected='RUNNING')
