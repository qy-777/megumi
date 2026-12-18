import asyncio
import runpy
import subprocess
import sys
from zipfile import ZipFile

import pytest

from megumi import HumanSeat, World, history_fingerprint
from megumi.kernel.sandbox import SandboxLimitError
from megumi.runtime.files import single_document
from megumi.runtime.loader import compile_docs

SOURCE = runpy.run_path('tests/pure_world_probe.py')['SOURCE']


def test_cold_installed_import():
    subprocess.run([sys.executable, '-I', '-c', """
import asyncio, importlib.util, runpy
probe = runpy.run_path('tests/pure_world_probe.py')
assert asyncio.run(probe['pure_world']()) == (
    '6c6c1ddfb93062214917ff76b58d0989', 'd7974df75e803f8ec2aaf63e72577dd3')
assert importlib.util.find_spec('megumi.schemas.ui_schema') is None
"""], check=True)


def test_pure_targets_and_overrides(tmp_path):
    docs = single_document(SOURCE, 'test')
    assert 'ui' not in docs and docs['manifest'] == {} and docs['scenario'] == SOURCE
    directory = tmp_path/'test'
    directory.mkdir()
    (directory/'parts').mkdir()
    (directory/'world.yaml').write_text('modules: [parts/scene.yaml]')
    (directory/'parts/scene.yaml').write_text(SOURCE)
    archive = tmp_path/'test.megumi'
    with ZipFile(archive, 'w') as z:
        for member in ['world.yaml','parts/scene.yaml']:
            z.write(directory/member,member)
    reference = World.from_yaml(SOURCE + 'noise: [1, 0.8, 1]\n',world_id='test')
    for path in (archive, directory):
        w = World.load(path, overrides={'noise_base':0.8})
        assert w.config_hash == reference.config_hash != World.from_yaml(SOURCE).config_hash
        assert reference.capabilities()['physics_hash'] == w.capabilities()['physics_hash']
        session = w.session(5)
        list(session.events(auto=True))
        data = w.export(session).to_dict()
        assert data['overrides'] == {'noise_base':0.8}
        assert history_fingerprint(reference.replay(data)) == data['fingerprint']
        with pytest.raises(ValueError,match='overrides'):
            w.replay(dict(data,overrides={'noise_base':0.2}))
        with pytest.raises(ValueError,match='settings'):
            w.replay(dict(data,settings={'tuning':1}))
    (directory/'parts/scene.yaml').write_text(SOURCE.replace('budget: 3','budget: -1'))
    with pytest.raises(ValueError, match=r'parts/scene.yaml: actors.a.budget'):
        World.load(directory)


@pytest.mark.parametrize('opts', [
    {'settings':{'dial':1}}, {'settings':[]}, {'overrides':[]},
    {'overrides':{'channel':1}}, {'overrides':{'noise_in':True}},
    {'overrides':{'noise_out':float('nan')}}, {'overrides':{'reach':-1}},
    {'overrides':{'reach':'0.8'}}, {'overrides':{'friction':0.8}}])
def test_reject_unapplied_parameters(opts):
    with pytest.raises(ValueError):
        World.from_yaml(SOURCE, **opts)


def test_masked_or_conflicting_inputs(tmp_path):
    with pytest.raises(ValueError, match='MASKED'):
        World.from_yaml(SOURCE.replace('detection: 1','detection: 1, noise: [1,1,1]'),
                        overrides={'noise_out':0.3})
    for fields in ({'ui':{}}, {'manifest':{'ui_protocol':{}}}, {'settings':{'x':1}}):
        with pytest.raises(ValueError):
            compile_docs(dict(scenario=SOURCE, **fields))
    with pytest.raises(ValueError):
        World.from_yaml(SOURCE.replace('runtime:', 'runtime:\n  allow_saves: true'))
    (tmp_path/'world.yaml').write_text(SOURCE)
    (tmp_path/'ui.yaml').write_bytes(bytes([255]))
    with pytest.raises(ValueError, match='separate presentation'):
        World.load(tmp_path,world_id='w')
    with ZipFile(tmp_path/'w.zip','w') as z:
        z.writestr('world.yaml',SOURCE)
        z.writestr('ui.yaml','{}')
    with pytest.raises(ValueError,match='unexpected ZIP'):
        World.load(tmp_path/'w.zip')


def test_audit_authority():
    w = World.from_yaml(SOURCE)
    with pytest.raises(ValueError,match='audit tags'):
        w.session(1,tags={'not_an_action':'x'})

    async def run():
        s = w.session(1,seats={'a':HumanSeat()})
        async for _ in s.stream(actions={0:['send']},delegated={0:0}):
            pass
        async for _ in s.stream(actions={0:['idle']}):
            pass
        data = w.export(s).to_dict()
        assert data['delegated'] == [[0,0]]
        assert history_fingerprint(w.replay(data)) == data['fingerprint']
        for bad in ({1:0},{0:1}):
            s = w.session(1,seats={'a':HumanSeat()})
            with pytest.raises(ValueError,match='invalid delegation'):
                async for _ in s.stream(actions={0:['send']},delegated=bad):
                    pass
            assert not s.line.history
    asyncio.run(run())


def test_host_tags_and_frozen_costs():
    from megumi.kernel.telemetry import telemetry_report
    w = World.from_yaml(SOURCE)
    tags = {'send':'verify'}
    plain, tagged = w.session(12), w.session(12,tags=tags)
    tags.clear()
    for s in (plain,tagged):
        list(s.events(auto=True))
    assert w.export(plain).to_json() == w.export(tagged).to_json()
    effort = tagged.report(w.id,w.config_hash)['telemetry']['effort']
    assert effort['by_tag']['verify'] > 0 and effort['internal_fraction'] == 0
    host = telemetry_report(tagged.line.history,action_tags=tagged.tags,internal_tags=['verify'])
    assert host['effort']['internal_fraction'] == 1


def test_folder_and_archive_sandbox(tmp_path,monkeypatch):
    monkeypatch.setenv('MEGUMI_SANDBOX_MODE','1')
    raw = SOURCE.replace('runtime:', 'runtime:\n  dialogue: true\n  parser: model')
    (tmp_path/'world.yaml').write_text(raw)
    with ZipFile(tmp_path/'w.zip','w') as z:
        z.writestr('world.yaml',raw)
        z.writestr('manifest.json','{}')
    for path in (tmp_path,tmp_path/'w.zip'):
        with pytest.raises(SandboxLimitError) as err:
            World.load(path,world_id='w')
        assert err.value.status == 403
    with ZipFile(tmp_path/'code.zip','w') as z:
        z.writestr('world.yaml',SOURCE)
        z.writestr('hooks.py','raise AssertionError()')
    with pytest.raises(SandboxLimitError):
        World.load(tmp_path/'code.zip')
