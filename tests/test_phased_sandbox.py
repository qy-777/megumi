import asyncio
import json
import runpy

import pytest
from megumi import World
from megumi.kernel.sandbox import SandboxLimitError
from megumi.runtime.adapter import build_runtime
from megumi.schemas import ScenarioTemplate

probe = runpy.run_path('tests/phased_probe.py')
document = probe['document']


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')


def test_multiphase_replay():
    assert asyncio.run(probe['verify_phases']()) == "7342bbe3306722fa04d2b106e51ded04"


def test_legacy_and_limits():
    old = document(count=63, signals=32, steps=1)
    old['actors']['p0']['budget']['unit'] = 2
    World.from_yaml(json.dumps(old))
    for d in (document(count=127,signals=96,steps=11,edges=5),
              document(count=120,signals=32,steps=10),
              document(count=65,signals=87,steps=11)):
        World.from_yaml(json.dumps(d))


@pytest.mark.parametrize('change', [
    dict(count=128), dict(signals=97,edges=1), dict(steps=12),
    dict(signals=96,seats=4,edges=7,steps=9), dict(steps=1),
    dict(seats=10,signals=32), dict(seats=13), dict(count=121,steps=10,signals=2)])
def test_limits(change):
    with pytest.raises(SandboxLimitError):
        World.from_yaml(json.dumps(document(**change)))


@pytest.mark.parametrize('case', ['fraction','repeat','split','missing','overlap','custom','axes'])
def test_cannot_underestimate(case):
    d = document(count=120,signals=2,steps=10)
    if case=='fraction':
        d['actions'][0]['cost']['unit']=0.25
    elif case=='repeat':
        d['actions'][0].update(cost={'unit':0},max_per_step=99999)
    elif case=='split':
        d['actions'][0]['cost']={'other':1}
        d['actors']['p0']['budget']['other']=1
    elif case=='missing':
        del d['runtime']['availability']['a0']
    elif case=='overlap':
        d['runtime']['availability']['a0']['below']['position']=1.1
    elif case=='axes':
        d['actors']['p0']['budget'].update({f'x{i}':1 for i in range(8)})
    with pytest.raises(SandboxLimitError):
        build_runtime(ScenarioTemplate.model_validate(d),
                      {'engine':{'initial_budget':5}} if case=='custom' else {}, sandbox=False)


def test_external_code_stays_forbidden():
    with pytest.raises(SandboxLimitError) as err:
        World.from_yaml(json.dumps(dict(document(), hooks='hooks.py')))
    assert err.value.status == 403


def test_single_symbol_per_sender():
    assert asyncio.run(probe['verify_separate']()) == 'b95a3ad706a86acecda59d4671286b2c'


@pytest.mark.parametrize('case',['shared','overlapping','repeat','history','quadratic','matrix'])
def test_separate_repertoire_limits(case):
    d = probe['separate_menus']()
    if case == 'shared':
        d['actors']['p1']['actions'].append('a0')
    elif case == 'repeat':
        d['actors']['p0']['budget']['unit'] = 2
    elif case in ('history','overlapping'):
        for gate in d['runtime']['availability'].values():
            cue = gate['received']
            if case == 'history':
                cue['within'] = 2
            else:
                cue['symbols'].append('1')
    else:
        n, signals, steps = (22,2,6) if case == 'quadratic' else (18,87,8)
        d = document(count=4*n,signals=signals,steps=steps,seats=4,edges=6)
        d['runtime']['availability'] = {}
        for i,actor in enumerate(d['actors'].values()):
            actor['actions'] = [f'a{i*n+j}' for j in range(n)]
    with pytest.raises(SandboxLimitError):
        World.from_yaml(json.dumps(d))
