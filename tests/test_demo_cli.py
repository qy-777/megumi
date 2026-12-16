from fastapi.testclient import TestClient
from server.app import app
from schemas import SimulationBundle
from scripts import megumi_cli as cli
import pytest
import shutil


def test_cli(tmp_path,monkeypatch):
    root=tmp_path/'templates'
    shutil.copytree(cli.ROOT/'megumi_prototype',root/'megumi_prototype')
    monkeypatch.setattr(cli,'ROOT',root)
    cli.main(['new-template','sample'])
    with pytest.raises(SystemExit):
        cli.main(['new-template','sample'])
    cli.main(['validate',str(root/'sample')])
    file=tmp_path/'bundle.json'
    cli.main(['simulate',str(root/'sample'),'--out',str(file),'--device','cpu'])
    assert SimulationBundle.model_validate_json(file.read_bytes()).paths==1024


def test_secondary():
    client=TestClient(app)
    d={'template':'hierarchy_report'}
    assert client.post('/api/validate',json=d).status_code==200
    b=SimulationBundle.model_validate(client.post('/api/simulate',json=d).json())
    assert b.ui.roles['staff']=='一线'
    assert len(b.sample_traces[0])==10
