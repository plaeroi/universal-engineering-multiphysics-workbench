import json
import subprocess
import sys

from uemw.examples import example


def cli(*args):
    result=subprocess.run([sys.executable,'-m','uemw.cli',*map(str,args)],capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    return result.stdout


def test_cli_workflow(tmp_path):
    assert cli('--version').strip()=='0.1.0'
    assert json.loads(cli('doctor'))['uemw']=='0.1.0'
    assert 'thermal' in json.loads(cli('physics','list'))
    path=tmp_path/'model.json'
    path.write_text(json.dumps(example('thermal')))
    assert json.loads(cli('models','validate',path))['valid']
    assert json.loads(cli('mesh','generate',path))['cells']==576
    data=tmp_path/'data'
    result=json.loads(cli('--data',data,'runs','start',path))
    rid=result['id']
    assert result['state']=='COMPLETED'
    assert json.loads(cli('--data',data,'runs','status',rid))['state']=='COMPLETED'
    assert json.loads(cli('--data',data,'runs','results',rid))['units']['temperature']=='K'
    out=tmp_path/'out.npz'
    cli('--data',data,'runs','export',rid,out)
    assert out.read_bytes()[:2]==b'PK'
    assert json.loads(cli('--data',data,'runs','cancel',rid))['state']=='COMPLETED'
