"""Run unchanged with an installed wheel or with the Pyodide overlay."""
import json
import sys


class RejectPresentationImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('megumi.schemas.ui', 'megumi_studio')):
            raise AssertionError(f'presentation import: {fullname}')


SOURCE = """
rounds: 2
actors:
  a: {budget: 3, send: 1, hidden_objectives: [{id: x, prompt: private_goal_text}]}
  b: {budget: 2}
edges: [{source: a, target: b, detection: 1}]
runtime:
  initial_state: {secret: 7}
  visible_fields: {a: [secret]}
"""


async def pure_world():
    guard = RejectPresentationImports()
    sys.meta_path.insert(0, guard)
    try:
        from megumi import World, history_fingerprint
        import megumi.schemas as schemas
        assert 'megumi.schemas.ui_schema' not in sys.modules
        for name in ('UITemplate', 'Stage', 'Tuning', 'SimulationBundle', 'AdvisorOptions'):
            assert not hasattr(schemas, name)
        world = World.from_yaml(SOURCE, overrides={'noise_base':0.8})
        assert not {'controls_map','stage_advisor','action_tags'} & world.bindings.meta.keys()
        session = world.session(23, tags={'send':'private_audit_tag'})
        assert world.observe(session,'a').info.visible == {'secret':7}
        assert world.observe(session,'a').info.private_goal == 'private_goal_text'
        assert world.observe(session,'b').info.visible == {}
        assert world.observe(session,'b').info.private_goal is None
        other = World.from_yaml(SOURCE.replace('secret: 7','secret: 9').replace(
            'private_goal_text','other'), overrides={'noise_base':0.8})
        assert world.observe(session,'b') == other.observe(other.session(23),'b')
        async for _ in session.stream(auto=True):
            pass
        report = session.report(world.id,world.config_hash)
        assert report['telemetry']['effort']['by_tag']['private_audit_tag'] > 0
        text = world.export(session).to_json()
        assert 'private_audit_tag' not in text and 'private_goal_text' not in text
        data = json.loads(text)
        assert history_fingerprint(world.replay(text)) == data['fingerprint']
        r = world.resume(data,1)
        r = world.restore(json.loads(r.checkpoint(world.id,world.config_hash).model_dump_json()))
        async for _ in r.stream(auto=True):
            pass
        assert world.export(r).to_json() == text
        for extra in ('ui: {title: demo}', 'focus: [a,b]'):
            try:
                World.from_yaml(SOURCE + extra)
            except ValueError:
                continue
            raise AssertionError('accepted product input')
        return world.config_hash, data['fingerprint']
    finally:
        sys.meta_path.remove(guard)
