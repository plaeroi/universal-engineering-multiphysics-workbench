"""Localhost API, validated payloads and managed simulation lifespan."""
from __future__ import annotations

import io
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .contracts import MAX_CELLS, Model
from .engine import Engine
from .examples import example
from .limits import MAX_PAYLOAD
from .mesh import generate_mesh, geometry_info
from .persistence import jsonable
from .postprocessing import probe, statistics
from .sdk import Simulation

PHYSICS=['thermal','fluids','structural','electrostatics','coupled']


def create_app(root: str | Path = '.uemw', static: str | Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine=Engine(root)
        try:
            yield
        finally:
            app.state.engine.close()
    app=FastAPI(title='UEMW',version=__version__,lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver','[::1]'])

    @app.middleware('http')
    async def bounded_request(request: Request, call_next: Any):
        origin=request.headers.get('origin')
        if origin and origin not in ('http://localhost:5173','http://127.0.0.1:5173',
                                      f'{request.url.scheme}://{request.url.netloc}'):
            return JSONResponse({'detail':'origin rejected'},status_code=403)
        if request.method in ('POST','PUT','PATCH'):
            size=0
            chunks=[]
            async for chunk in request.stream():
                size+=len(chunk)
                if size>MAX_PAYLOAD:
                    return JSONResponse({'detail':f'payload limit {MAX_PAYLOAD} bytes'},status_code=413)
                chunks.append(chunk)
            request._body=b''.join(chunks)
        return await call_next(request)

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return JSONResponse({'detail':str(exc)},status_code=422)

    @app.exception_handler(KeyError)
    async def missing(request: Request, exc: KeyError):
        return JSONResponse({'detail':str(exc)},status_code=404)

    @app.get('/api/health')
    def health():
        return {'status':'ok','version':__version__,'max_cells':MAX_CELLS}

    @app.get('/api/physics')
    def physics():
        return PHYSICS

    @app.get('/api/examples')
    def examples():
        return [example(p) for p in PHYSICS]

    @app.get('/api/schema')
    def schema():
        return Model.model_json_schema()

    @app.post('/api/models')
    def models(model: Model, request: Request):
        m=model.model_dump()
        with request.app.state.engine.store.connect() as db:
            exists=db.execute('SELECT 1 FROM models WHERE id=?',(m['id'],)).fetchone()
            count=db.execute('SELECT count(*) FROM models').fetchone()[0]
            size=db.execute('SELECT coalesce(sum(length(model)),0) FROM models').fetchone()[0]
            if (not exists and count>=1000) or size+len(json.dumps(m))>16*1024*1024:
                raise ValueError('saved-model retention budget exceeded (1000 models / 16 MiB)')
            db.execute('INSERT OR REPLACE INTO models VALUES(?,?)',(m['id'],json.dumps(m)))
        return m

    @app.get('/api/models')
    def list_models(request: Request, limit: int = Query(default=100,ge=1,le=100),
                    offset: int = Query(default=0,ge=0,le=1000)):
        with request.app.state.engine.store.connect() as db:
            return [json.loads(row[0]) for row in db.execute('SELECT model FROM models ORDER BY id LIMIT ? OFFSET ?',(limit,offset))]

    @app.get('/api/models/{mid}')
    def get_model(mid: str, request: Request):
        with request.app.state.engine.store.connect() as db:
            row=db.execute('SELECT model FROM models WHERE id=?',(mid,)).fetchone()
        if row is None:
            raise KeyError('model not found')
        return json.loads(row[0])

    @app.post('/api/models/validate')
    def validate_model(model: Model):
        return {'valid':True,'model':model.model_dump()}

    @app.post('/api/geometry')
    def geometry(body: dict[str,Any]):
        return geometry_info(body)

    @app.post('/api/mesh')
    def mesh(model: Model):
        return generate_mesh(model.model_dump())

    @app.post('/api/mesh/inspect')
    def inspect(model: Model):
        return generate_mesh(model.model_dump())

    @app.post('/api/materials/validate')
    @app.post('/api/boundaries/validate')
    @app.post('/api/solver/validate')
    def validate_config(model: Model):
        return {'valid':True,'material':model.material,'boundaries':model.boundaries,
                'solver':model.solver.model_dump()}

    @app.post('/api/runs')
    def start(model: Model, request: Request):
        return request.app.state.engine.submit(model.model_dump())

    @app.get('/api/runs/{rid}')
    def status(rid: str, request: Request):
        return request.app.state.engine.status(rid)

    @app.post('/api/runs/{rid}/cancel')
    def cancel(rid: str, request: Request):
        return request.app.state.engine.cancel(rid)

    @app.get('/api/runs/{rid}/results')
    def results(rid: str, request: Request):
        return jsonable(request.app.state.engine.result(rid))

    @app.get('/api/runs/{rid}/diagnostics')
    def diagnostics(rid: str, request: Request):
        return jsonable(request.app.state.engine.result(rid)['diagnostics'])

    @app.get('/api/runs/{rid}/history')
    def history(rid: str, request: Request):
        return jsonable(request.app.state.engine.result(rid)['history'])

    @app.get('/api/runs/{rid}/fields')
    def fields(rid: str, request: Request):
        r=request.app.state.engine.result(rid)
        return {k:{'shape':list(a.shape),'unit':r['units'].get(k,'')} for k,a in r['fields'].items()}

    @app.get('/api/runs/{rid}/fields/{field}')
    def field_data(rid: str, field: str, request: Request):
        return jsonable(request.app.state.engine.result(rid)['fields'][field])

    @app.get('/api/runs/{rid}/statistics')
    def stats(rid: str, request: Request):
        return statistics(request.app.state.engine.result(rid))

    @app.get('/api/runs/{rid}/probe')
    def point(rid: str, field: str, x: float, request: Request, y: float=0):
        return probe(request.app.state.engine.result(rid),field,x,y)

    @app.get('/api/runs/{rid}/export')
    def export(rid: str, request: Request):
        engine=request.app.state.engine
        buffer=io.BytesIO()
        Simulation.export(engine.result(rid),buffer)
        return Response(buffer.getvalue(),media_type='application/octet-stream',
                        headers={'Content-Disposition':f'attachment; filename="uemw-{rid}.npz"'})

    if static and Path(static).is_dir():
        from fastapi.staticfiles import StaticFiles
        app.mount('/',StaticFiles(directory=static,html=True),name='workbench')
    return app


app=create_app(static=Path(__file__).parents[2]/'frontend'/'dist')
