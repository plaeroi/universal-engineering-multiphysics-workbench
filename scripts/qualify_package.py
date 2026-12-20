"""Build-wheel install qualification outside the checkout, with fresh dependencies."""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

repo=Path(__file__).resolve().parents[1]
target=Path(tempfile.mkdtemp(prefix='uemw-wheel-check-'))
python=target/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
wheel=next((repo/'dist').glob('*.whl'))
check="""
import json, pathlib, uemw
from uemw.examples import example
from uemw.sdk import Simulation
assert pathlib.Path(uemw.__file__).is_relative_to(pathlib.Path.cwd())
r=Simulation(example('thermal')).solve()
assert abs(float(r['fields']['temperature'].mean())-350)<1e-8
Simulation.export(r,'standalone.npz')
print(json.dumps({'version':uemw.__version__,'module':uemw.__file__,'mean_temperature':float(r['fields']['temperature'].mean())}))
"""
steps=[
    [sys.executable,'-m','venv',str(target)],
    [str(python),'-m','pip','install',str(wheel)],
    [str(python),'-c',check],
    [str(python),'-m','uemw.cli','--version'],
    [str(python),'-m','uemw.cli','doctor'],
]
results=[]
env=os.environ.copy()
env.pop('PYTHONPATH',None)
for command in steps:
    result=subprocess.run(command,cwd=target,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    results.append({'step':len(results)+1,'exit_code':result.returncode})
    print(results[-1],flush=True)
    if result.returncode:
        break
report={'python':platform.python_version(),'platform':platform.platform(),'isolated_directory':'<venv>',
        'wheel':wheel.name,'steps':results,
        'status':'PASS' if len(results)==len(steps) and all(r['exit_code']==0 for r in results) else 'FAIL'}
(repo/'docs/verification/package-qualification.json').write_text(json.dumps(report,indent=2)+'\n')
raise SystemExit(0 if report['status']=='PASS' else 1)
