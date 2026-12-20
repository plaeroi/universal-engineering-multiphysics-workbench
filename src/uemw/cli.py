"""Command line for durable local simulations and diagnostics."""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

from . import __version__
from .contracts import validated
from .engine import Engine
from .examples import example
from .mesh import generate_mesh
from .persistence import Store, jsonable


def main(argv: list[str] | None = None) -> None:
    parser=argparse.ArgumentParser(prog='uemw')
    parser.add_argument('--version',action='version',version=__version__)
    parser.add_argument('--data',default='.uemw',help='trusted local data directory')
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('doctor')
    serve=sub.add_parser('serve')
    serve.add_argument('--port',type=int,default=8766)
    serve.add_argument('--frontend',default='frontend/dist')
    physics=sub.add_parser('physics').add_subparsers(dest='action',required=True)
    physics.add_parser('list')
    ex=sub.add_parser('example')
    ex.add_argument('physics')
    models=sub.add_parser('models').add_subparsers(dest='action',required=True)
    models.add_parser('validate').add_argument('model')
    mesh=sub.add_parser('mesh').add_subparsers(dest='action',required=True)
    for name in ['generate','inspect']:
        mesh.add_parser(name).add_argument('model')
    runs=sub.add_parser('runs').add_subparsers(dest='action',required=True)
    runs.add_parser('start').add_argument('model')
    for name in ['status','cancel','results','export']:
        p=runs.add_parser(name)
        p.add_argument('id')
        if name=='export':
            p.add_argument('output')
    args=parser.parse_args(argv)
    def output(v: Any) -> None:
        print(json.dumps(jsonable(v),indent=2,allow_nan=False))
    try:
        if args.command=='doctor':
            import numpy
            import scipy
            output({'python':platform.python_version(),'platform':platform.platform(),
                    'uemw':__version__,'numpy':numpy.__version__,'scipy':scipy.__version__,
                    'data_directory':str(Path(args.data).resolve())})
        elif args.command=='serve':
            import uvicorn

            from .api import create_app
            uvicorn.run(create_app(args.data,args.frontend),host='127.0.0.1',port=args.port)
        elif args.command=='physics':
            output(['thermal','fluids','structural','electrostatics','coupled'])
        elif args.command=='example':
            output(example(args.physics))
        elif args.command in ('models','mesh'):
            m=validated(json.loads(Path(args.model).read_text(encoding='utf-8-sig')))
            output({'valid':True,'model':m} if args.command=='models' else generate_mesh(m))
        elif args.command=='runs':
            if args.action!='start':
                store=Store(Path(args.data))
                status=store.status(args.id)
                if args.action=='status':
                    output(status)
                elif args.action=='cancel':
                    output(store.request_cancel(args.id))
                elif args.action=='results':
                    output(store.load(args.id))
                else:
                    from .sdk import Simulation
                    Simulation.export(store.load(args.id),args.output)
                    output({'path':str(Path(args.output).resolve())})
                return
            with Engine(args.data) as engine:
                if args.action=='start':
                    rid=engine.submit(json.loads(Path(args.model).read_text(encoding='utf-8-sig')))['id']
                    while engine.status(rid)['state'] not in ('COMPLETED','FAILED','CANCELLED'):
                        time.sleep(.05)
                    output(engine.status(rid))
                    if engine.status(rid)['state']!='COMPLETED':
                        raise SystemExit(1)
    except (ValueError,KeyError,OSError) as exc:
        print(json.dumps({'error':str(exc)}),file=sys.stderr)
        raise SystemExit(1) from exc


if __name__=='__main__':
    main()
