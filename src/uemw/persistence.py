"""SQLite metadata plus checksummed non-pickle numerical NPZ artifacts."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

from .limits import MAX_ARRAY_BYTES, MAX_RUNS, MAX_STORAGE_BYTES


def identifier(value: str) -> str:
    try:
        if str(uuid.UUID(value))!=value:
            raise ValueError
    except (ValueError,AttributeError) as exc:
        raise ValueError('invalid run identifier') from exc
    return value


def jsonable(value: Any) -> Any:
    if isinstance(value,np.ndarray):
        return value.tolist()
    if isinstance(value,np.generic):
        return value.item()
    if isinstance(value,dict):
        return {k:jsonable(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [jsonable(v) for v in value]
    return value


class Store:
    def __init__(self, root: Path, recover: bool = False):
        self.root=root.resolve()
        self.root.mkdir(parents=True,exist_ok=True)
        self.arrays=self.root/'arrays'
        self.arrays.mkdir(exist_ok=True)
        self.db=self.root/'metadata.sqlite3'
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,state TEXT,model TEXT,info TEXT,manifest TEXT,checksum TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY,model TEXT)')
            if recover:
                db.execute("UPDATE runs SET state='FAILED',info=? WHERE state NOT IN ('COMPLETED','CANCELLED','FAILED')",
                           (json.dumps({'error':'process interrupted; no checkpoint resume implemented','progress':0}),))

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection=sqlite3.connect(self.db,timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def create(self, model: dict[str,Any]) -> str:
        rid=str(uuid.uuid4())
        with self.connect() as db:
            if db.execute('SELECT count(*) FROM runs').fetchone()[0]>=MAX_RUNS:
                raise ValueError(f'local run retention limit reached ({MAX_RUNS}); archive data directory')
            db.execute('INSERT INTO runs VALUES(?,?,?,?,?,?)',(rid,'CREATED',json.dumps(model),
                       json.dumps({'progress':0,'transitions':['CREATED']}),None,None))
        return rid

    def status(self, rid: str) -> dict[str,Any]:
        identifier(rid)
        with self.connect() as db:
            row=db.execute('SELECT state,info FROM runs WHERE id=?',(rid,)).fetchone()
        if row is None:
            raise KeyError('run not found')
        return {'id':rid,'state':row[0],**json.loads(row[1])}

    def update(self, rid: str, state: str, expected: str | None = None, **info: Any) -> None:
        current=self.status(rid)
        transitions=current.get('transitions',[])
        if state!=current['state']:
            transitions.append(state)
        current.update(info,transitions=transitions)
        current.pop('id')
        current.pop('state')
        with self.connect() as db:
            if expected is None:
                db.execute('UPDATE runs SET state=?,info=? WHERE id=?',(state,json.dumps(current),rid))
            else:
                changed=db.execute('UPDATE runs SET state=?,info=? WHERE id=? AND state=?',
                                   (state,json.dumps(current),rid,expected))
                if changed.rowcount!=1:
                    raise ValueError('run state changed concurrently; transition rejected')

    def request_cancel(self, rid: str) -> dict[str,Any]:
        identifier(rid)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT state,info FROM runs WHERE id=?',(rid,)).fetchone()
            if row is None:
                raise KeyError('run not found')
            if row[0] in ('QUEUED','RUNNING'):
                info=json.loads(row[1])
                info.update(progress=0)
                info.setdefault('transitions',[]).append('CANCELLED')
                (self.root/f'{rid}.cancel').write_text('cancel',encoding='ascii')
                db.execute("UPDATE runs SET state='CANCELLED',info=? WHERE id=?",(json.dumps(info),rid))
        return self.status(rid)

    def save(self, rid: str, result: dict[str,Any]) -> None:
        identifier(rid)
        arrays: dict[str,Any] = {}
        def pack(v: Any) -> Any:
            if isinstance(v,np.ndarray):
                key='array_'+str(len(arrays))
                arrays[key]=v
                return {'__uemw_array__':key,'__uemw_marker__':True}
            if isinstance(v,dict):
                return {k:pack(value) for k,value in v.items()}
            if isinstance(v,(list,tuple)):
                return [pack(value) for value in v]
            return jsonable(v)
        manifest=json.dumps(pack(result),allow_nan=False)
        if sum(a.nbytes for a in arrays.values())>MAX_ARRAY_BYTES:
            raise ValueError('result exceeds 128 MiB array memory limit')
        if sum(p.stat().st_size for p in self.arrays.glob('*.npz'))>MAX_STORAGE_BYTES:
            raise ValueError('result store exceeds 512 MiB retention budget')
        path=self.arrays/f'{rid}.npz'
        temp=self.arrays/f'{rid}.tmp'
        try:
            with temp.open('wb') as f:
                np.savez_compressed(f,**arrays)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        checksum=hashlib.sha256(path.read_bytes()).hexdigest()
        with self.connect() as db:
            db.execute('UPDATE runs SET manifest=?,checksum=? WHERE id=?',(manifest,checksum,rid))

    def load(self, rid: str) -> dict[str,Any]:
        if self.status(rid)['state']!='COMPLETED':
            raise ValueError('results available only for completed runs')
        with self.connect() as db:
            manifest,checksum=db.execute('SELECT manifest,checksum FROM runs WHERE id=?',(rid,)).fetchone()
        path=self.arrays/f'{rid}.npz'
        try:
            if path.stat().st_size>MAX_ARRAY_BYTES or hashlib.sha256(path.read_bytes()).hexdigest()!=checksum:
                raise ValueError('checksum mismatch')
            with np.load(path,allow_pickle=False) as archive:
                def unpack(v: Any) -> Any:
                    if isinstance(v,dict):
                        if set(v)=={'__uemw_array__','__uemw_marker__'} and v['__uemw_marker__'] is True:
                            a=archive[v['__uemw_array__']]
                            if not np.isfinite(a).all():
                                raise ValueError('non-finite artifact')
                            return a
                        if set(v)=={'__array__'} and v['__array__'] in archive.files:
                            return archive[v['__array__']]  # development-format compatibility
                        return {k:unpack(value) for k,value in v.items()}
                    if isinstance(v,list):
                        return [unpack(value) for value in v]
                    return v
                return unpack(json.loads(manifest))
        except (OSError,ValueError,KeyError,TypeError) as exc:
            raise ValueError(f'corrupt result artifact: {exc}') from exc
