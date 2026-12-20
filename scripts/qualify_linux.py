"""Host-invoked isolated Ubuntu qualification without system package changes."""
from __future__ import annotations

import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

repo=Path(__file__).resolve().parents[1]
target=Path(tempfile.mkdtemp(prefix='uemw-qualification-'))
steps=[
    [sys.executable,'-m','venv','--without-pip',str(target)],
    [str(target/'bin/python'),str(repo/'.venv/Lib/site-packages/pip'),'install','--ignore-installed',
     str(next((repo/'dist').glob('*.whl'))),'pytest','httpx','ruff','mypy'],
    [str(target/'bin/python'),'-m','pytest',str(repo/'tests'),'-q'],
    [str(target/'bin/python'),'-m','ruff','check',str(repo/'src'),str(repo/'tests'),str(repo/'scripts')],
    [str(target/'bin/python'),'-m','mypy','--config-file',str(repo/'pyproject.toml'),str(repo/'src')],
]
results=[]
for command in steps:
    result=subprocess.run(command,cwd=target,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    results.append({'step':len(results)+1,'exit_code':result.returncode})
    print(results[-1],flush=True)
    if result.returncode:
        break
report={'python':platform.python_version(),'platform':platform.platform(),'isolated_directory':'<venv>',
        'steps':results,'status':'PASS' if len(results)==len(steps) and all(r['exit_code']==0 for r in results) else 'FAIL'}
(repo/'docs/verification/linux-qualification.json').write_text(json.dumps(report,indent=2)+'\n')
raise SystemExit(0 if report['status']=='PASS' else 1)
