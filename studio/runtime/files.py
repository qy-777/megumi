"""Shared file decoding for desktop and headless sessions."""
import json
import yaml
import hashlib
import re
from pathlib import Path

YAML_SUFFIXES = ('.yaml', '.yml')
ARCHIVES = ('.zip','.megumi')


def world_name(path):
    return path.stem if path.is_file() else path.name


def default_ui(s,name):
    from schemas import METRICS
    return dict(title=name,intro=name,roles={k:k for k in s.actors},
                actions={a.id:a.id for a in s.action_pool()},metrics={k:k for k in METRICS},
                sliders={},values=[str(i) for i in range(s.signal_count)])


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
    from runtime.loader import parse
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}',name):
        raise ValueError('YAML 文件名请用英文字母开头，最多 32 位字母、数字或下划线')
    world=decode(raw,name+'.yaml')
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
        if folder.is_symlink():
            raise ValueError('linked mod')
        if folder.suffix.lower() in ARCHIVES:
            import zipfile
            if folder.stat().st_size>2000000:
                raise ValueError('oversized ZIP')
            try:
                with zipfile.ZipFile(folder) as z:
                    return archive_docs(z, name or folder.stem,origin)
            except zipfile.BadZipFile as exc:
                raise ValueError('invalid ZIP') from exc
        if folder.suffix.lower() not in YAML_SUFFIXES or folder.stat().st_size>128000:
            raise ValueError('invalid single YAML file')
        return single_document(folder.read_text('utf-8-sig'),name or folder.stem,origin,local=folder)
    name = name or folder.name
    from schemas import ScenarioTemplate
    source = folder / 'scenario.yaml'
    if not source.exists():
        source = folder / 'world.yaml'
    if source.is_symlink() or (folder/'ui.yaml').is_symlink():
        raise ValueError("linked YAML")
    if source.name=='scenario.yaml' and (folder/'world.yaml').exists():
        raise ValueError('ambiguous world definitions')
    raw=source.read_text('utf-8-sig')
    world=decode(raw,source.name)
    file=folder/'manifest.json'
    if file.is_symlink():
        raise ValueError('linked manifest')
    manifest=json.loads(file.read_text('utf-8-sig')) if file.is_file() else {}
    if not isinstance(manifest,dict):
        raise ValueError('invalid manifest')
    path=folder/'ui.yaml'
    if 'ui' in world or 'hooks' in world or 'engine' in world:
        if path.exists() or manifest:
            raise ValueError('ambiguous inline and directory Mod')
        return single_document(raw,name,origin,local=source)
    ui=decode(path.read_text('utf-8-sig'),path.name) if path.is_file() else {}
    proto=folder/'ui'/'protocol.yaml'
    if proto.is_file():
        if proto.is_symlink() or proto.parent.is_symlink():
            raise ValueError('linked UI protocol')
        manifest['ui_protocol']=protocol(decode(proto.read_text('utf-8-sig')))
    return directory_docs(raw,ui,manifest,name,origin,str(folder))


def decode(raw,label='YAML'):
    try:
        return _decode(raw)
    except (yaml.YAMLError,ValueError,TypeError,RecursionError) as exc:
        raise ValueError(f'{label}: {exc}') from exc


def _decode(raw):
    if len(raw)>32000 or any(isinstance(e,yaml.AliasEvent) for e in yaml.parse(raw)):
        raise ValueError('YAML exceeds 32000 characters or uses aliases')
    obj=yaml.load(raw,Loader=_SingleLoader)
    if not isinstance(obj,dict):
        raise ValueError('expected YAML mapping')
    return obj


def protocol(doc):
    from engine.ui_schema import validate_ui_protocol
    proto, errors=validate_ui_protocol(doc)
    if errors:
        raise ValueError('invalid UI protocol: '+errors[0]['field_path'])
    return proto.to_dict()


def directory_docs(raw,ui,manifest,name,origin,path=None):
    from engine.ui_schema import REQUIRED_FIELDS
    from schemas import ScenarioTemplate
    s=ScenarioTemplate.model_validate(decode(raw))
    fields={k:ui.pop(k) for k in REQUIRED_FIELDS if k in ui}
    if fields:
        manifest.setdefault('ui_protocol',protocol(fields))
    labels={**default_ui(s,name),**ui}
    return dict(name=name,origin=origin,path=path,manifest=manifest,scenario=raw,
                ui=yaml.safe_dump(labels,allow_unicode=True,sort_keys=False))


def archive_members(z):
    from engine.adapter import _sb
    from engine.sandbox import SandboxLimitError

    names=[n for n in z.namelist() if not n.endswith('/')]
    if len(z.infolist())>128 or sum(i.file_size for i in z.infolist())>2000000:
        raise ValueError('包解压后超出限制')
    if len({n.casefold() for n in names})!=len(names):
        raise ValueError('压缩包内文件重名')
    for i in z.infolist():
        n=i.filename
        if ('\\' in n or ':' in n or any(p in ('','.','..') or p.endswith((' ','.'))
                for p in n.rstrip('/').split('/')) or (i.external_attr>>16)&0o170000==0o120000
                or i.flag_bits&1 or i.file_size>200000):
            raise ValueError('压缩包成员路径、类型或大小不合法')
        if n.lower().endswith(('.py','.pyc','.pyd','.so','.dll')):
            if _sb():
                raise SandboxLimitError('sandbox_external_code_forbidden','sandbox forbids Python',status=403)
            raise ValueError('Python hooks require trusted local files')
    if {'world.yaml','scenario.yaml'}<=set(names):
        raise ValueError('ambiguous world definitions')
    return names


def archive_docs(z,name,origin):
    """Pure data only. Decode in memory, never extract or import siblings."""
    from engine.adapter import _sb
    from engine.sandbox import SandboxLimitError
    names=archive_members(z)
    def text(key):
        return z.read(key).decode('utf-8-sig')
    if len(names)==1 and '/' not in names[0] and names[0].lower().endswith(YAML_SUFFIXES):
        return single_document(text(names[0]),name,origin)
    src='scenario.yaml' if 'scenario.yaml' in names else 'world.yaml'
    if not {src,'ui.yaml'}<=set(names):
        raise ValueError('expected a YAML, or world and UI files')
    for k in names:
        if k not in {src,'ui.yaml','manifest.json','ui/protocol.yaml'} and not (
                k.startswith('assets/') and k.lower().endswith(('.png','.gif','.jpeg','.jpg','.webp'))):
            raise ValueError('unexpected ZIP member')
    manifest=json.loads(text('manifest.json')) if 'manifest.json' in names else {}
    if not isinstance(manifest,dict) or set(manifest)&{'engine','events','hooks','hook_file','hook_sha256'}:
        raise ValueError('expected a data-only manifest')
    if 'ui/protocol.yaml' in names:
        manifest['ui_protocol']=protocol(decode(text('ui/protocol.yaml')))
    opts=decode(text(src)).get('runtime') or {}
    if not isinstance(opts,dict):
        raise ValueError('runtime must be a mapping')
    if opts.get('parser')=='hook' or (_sb() and opts.get('parser')=='model'):
        raise SandboxLimitError('sandbox_external_code_forbidden','unsafe archive parser',status=403)
    return directory_docs(text(src),decode(text('ui.yaml')),manifest,name,origin)
