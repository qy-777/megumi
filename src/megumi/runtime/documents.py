import yaml
from megumi.schemas import ScenarioTemplate, UITemplate
def default_ui(s,name):
    from megumi.schemas import METRICS
    return dict(title=name,intro=name,roles={k:k for k in s.actors},
                actions={a.id:a.id for a in s.action_pool()},metrics={k:k for k in METRICS},
                sliders={},values=[str(i) for i in range(s.signal_count)])


class _SingleLoader(yaml.SafeLoader):
    def construct_mapping(self,node,deep=False):
        value=super().construct_mapping(node,deep)
        if len(value)!=len(node.value):
            raise ValueError('duplicate YAML key')
        return value


# An assembled world (and its standalone YAML export) can use the full
# module budget. Keep the tighter ceiling on individual source fragments.
DOCUMENT_LIMIT = 64000
PART_LIMIT = 32000


def decode(raw,label='YAML',*,limit=DOCUMENT_LIMIT):
    try:
        return _decode(raw, limit)
    except (yaml.YAMLError,ValueError,TypeError,RecursionError) as exc:
        raise ValueError(f'{label}: {exc}') from exc


def _decode(raw, limit=DOCUMENT_LIMIT):
    if len(raw)>limit or any(isinstance(e,yaml.AliasEvent) for e in yaml.parse(raw)):
        raise ValueError(f'YAML exceeds {limit} characters or uses aliases')
    obj=yaml.load(raw,Loader=_SingleLoader)
    if not isinstance(obj,dict):
        raise ValueError('expected YAML mapping')
    return obj


def merge_protocol(manifest,doc):
    from megumi.schemas.ui_schema import split_protocol
    _,manifest['ui_protocol']=split_protocol({'protocol':doc},manifest.get('ui_protocol'))


def normalize_ui(s,name,ui,manifest):
    """Canonical input contract shared by inline, directory and archive Mods."""
    from megumi.schemas.ui_schema import split_protocol
    ui,compiled=split_protocol(ui,manifest.get('ui_protocol'))
    if compiled:
        manifest['ui_protocol']=compiled
    defaults=default_ui(s,name)
    if s.runtime and s.runtime.systems and isinstance(ui.get('actions'),dict):
        ui={**ui,'actions':{**defaults['actions'],**ui['actions']}}
    return {**defaults,**ui}


def parse(scenario, ui):
    s = ScenarioTemplate.model_validate(decode(scenario,'world.yaml'))
    u = UITemplate.model_validate(normalize_ui(s,'world',decode(ui,'ui.yaml'),{}))
    u.match(s)
    return s,u


