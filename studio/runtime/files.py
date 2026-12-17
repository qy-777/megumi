"""Shared file decoding for desktop and headless sessions."""
import json
import yaml
import hashlib
import re
from pathlib import Path

YAML_SUFFIXES = ('.yaml', '.yml')


def world_name(path):
    return path.stem if path.is_file() else path.name


def default_ui(s,name):
    from schemas import METRICS
    return dict(title=name,intro=name,roles={k:k for k in s.actors},
                actions={a.id:a.id for a in s.action_pool()},metrics={k:k for k in METRICS},
                sliders=dict(visibility='可见度',verification='核实',audit='抽查'),values=['0','1'])


class _SingleLoader(yaml.SafeLoader):
    def construct_mapping(self,node,deep=False):
        value=super().construct_mapping(node,deep)
        if len(value)!=len(node.value):
            raise ValueError('duplicate YAML key')
        return value


def single_document(raw,name,origin='mod',*,local=None):
    """Decode one data document. Only installed, trusted files have a local path."""
    from engine import adapter, sandbox
    from engine.ui_schema import REQUIRED_FIELDS, validate_ui_protocol
    from schemas import ScenarioTemplate
    from schemas.simulate import parse
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}',name):
        raise ValueError('YAML 文件名请用英文字母开头，最多 32 位字母、数字或下划线')
    if len(raw)>32000 or any(isinstance(e,yaml.AliasEvent) for e in yaml.parse(raw)):
        raise ValueError('YAML exceeds 32000 characters or uses aliases')
    world=yaml.load(raw,Loader=_SingleLoader)
    if not isinstance(world,dict):
        raise ValueError('expected a world mapping')
    ui=world.pop('ui',{})
    if not isinstance(ui,dict):
        raise ValueError('ui must be a mapping')
    hook=world.pop('hooks',None)
    engine=world.pop('engine',{})
    if not isinstance(engine,dict):
        raise ValueError('engine must be a mapping')
    s=ScenarioTemplate.model_validate(world)
    manifest={}
    fields={k:ui.pop(k) for k in REQUIRED_FIELDS if k in ui}
    if fields:
        proto,errors=validate_ui_protocol(fields)
        if errors:
            raise ValueError('ui.'+errors[0]['field_path']+' '+errors[0]['message'])
        manifest['ui_protocol']=proto.to_dict()
    labels=default_ui(s,name)
    labels.update(ui)
    scenario=yaml.safe_dump(world,allow_unicode=True,sort_keys=False)
    ui_text=yaml.safe_dump(labels,allow_unicode=True,sort_keys=False)
    parse(scenario,ui_text)

    public=adapter._sb()
    opts=s.runtime
    sandbox.enforce_limits(sandbox_mode=public,turns=s.rounds*(len(opts.phases) or 1) if opts else s.rounds)
    needs=bool(opts and opts.parser=='hook')
    companion=local.with_suffix('.py') if local else None
    if companion and not (companion.exists() or companion.is_symlink()):
        companion=None
    path=None
    if public and opts and opts.parser=='model':
        raise sandbox.SandboxLimitError('network_disabled','sandbox forbids model parser',status=403)
    if hook is not None or engine or needs or companion:
        if public:
            raise sandbox.SandboxLimitError('sandbox_external_code_forbidden','sandbox forbids Python hooks',status=403)
        if not local:
            raise ValueError('Python 扩展仅限可信本地文件，不能上传')
        if not isinstance(engine,dict) or any(
            k not in adapter.SLOTS or not isinstance(v,str) or
            not re.fullmatch(r'hooks:[A-Za-z][A-Za-z0-9_]*',v) for k,v in engine.items()
        ):
            raise ValueError('engine expects a known slot and hooks:function')
        if hook is None:
            hook=companion.name if companion else 'hooks.py'
        if not isinstance(hook,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*\.py',hook):
            raise ValueError('hooks must name a sibling .py file')
        path=local.with_name(hook)
        if path.is_symlink() or not path.is_file() or path.resolve().parent!=local.resolve().parent:
            raise ValueError('invalid local Python hook')
        if not engine and not needs and not (opts and 'objective' in opts.observation):
            engine={'resolver':'hooks:resolve'}
        manifest.update(engine=engine,hook_file=hook,hook_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return dict(name=name,origin=origin,path=str(path) if path else None,
                manifest=manifest,scenario=scenario,ui=ui_text,single=True)


def read_folder(folder, origin, name=None):
    folder=Path(folder)
    if folder.is_file():
        if folder.is_symlink() or folder.suffix.lower() not in YAML_SUFFIXES or folder.stat().st_size>128000:
            raise ValueError('invalid single YAML file')
        return single_document(folder.read_text('utf-8-sig'),name or folder.stem,origin,local=folder)
    name = name or folder.name
    from schemas import ScenarioTemplate
    source = folder / 'scenario.yaml'
    if not source.exists():
        source = folder / 'world.yaml'
    if source.is_symlink() or (folder/'ui.yaml').is_symlink():
        raise ValueError("linked YAML")
    raw=source.read_text('utf8')
    if (folder/'ui.yaml').is_file():
        from engine.ui_schema import REQUIRED_FIELDS
        ui=(folder/'ui.yaml').read_text('utf8')
        try:
            doc=yaml.safe_load(ui)
        except yaml.YAMLError as exc:
            raise ValueError(f"ui.yaml: {exc}") from exc
        if isinstance(doc,dict) and 'layout_preset' in doc:
            labels={k:v for k,v in doc.items() if k not in REQUIRED_FIELDS}
            doc=labels
            ui=yaml.safe_dump(labels, allow_unicode=True) if labels else None
    else:
        ui=None
    extra={}
    if ui and isinstance(doc,dict) and 'roles' not in doc and set(doc)<=dict.fromkeys(
            ('narrative','relationships','tuning','endings')).keys():
        extra=doc
        ui=None
    if ui is None:
        s=ScenarioTemplate.model_validate(yaml.safe_load(raw))
        ui=yaml.safe_dump({**default_ui(s,name),**extra})
    docs=dict(scenario=raw,ui=ui)
    manifest = {}
    file = folder / 'manifest.json'
    if file.is_file():
        try:
            manifest = json.loads(file.read_text(encoding='utf8'))
        except (ValueError, OSError):
            manifest = {}
    return dict(name=name, origin=origin, path=str(folder), manifest=manifest, **docs)
