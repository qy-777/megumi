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
    labels=normalize_ui(s,name,ui,manifest)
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


def source_of(sources,path,label):
    while path:
        if path in sources:
            return sources[path]
        path=path[:-1]
    return label


def assemble(raw, label, reader, used, sources=None):
    """One level of local YAML fragments. No includes from a standalone upload."""
    root=decode(raw,label)
    if 'modules' not in root and 'definitions' not in root and '$ref' not in raw:
        return raw
    paths=root.pop('modules',[])
    if not isinstance(paths,list) or len(paths)>64:
        raise ValueError(f'{label}: modules must be a list of at most 64 paths')
    merged,owners={},{}
    def merge(dst,src,path,source):
        for key,value in src.items():
            field=path+(str(key),)
            if key not in dst:
                owners[field]=source
                dst[key]={} if isinstance(value,dict) else value
            elif not (isinstance(value,dict) and isinstance(dst[key],dict)):
                raise ValueError(f"{source}: {'.'.join(field)} also defined in {owners[field]}")
            if isinstance(value,dict):
                merge(dst[key],value,field,source)
    total=len(raw)
    for name in paths:
        if not isinstance(name,str) or not re.fullmatch(r'parts/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.ya?ml',name):
            raise ValueError(f'{label}: expected parts/<name>.yaml')
        if name.casefold() in used:
            raise ValueError(f'{label}: duplicate module {name}')
        used.add(name.casefold())
        try:
            text=reader(name)
        except (KeyError,OSError) as e:
            raise ValueError(f'{label}: cannot read {name}') from e
        total+=len(text)
        if total>DOCUMENT_LIMIT:
            raise ValueError(f'{label}: excessive module size')
        part=decode(text,name,limit=PART_LIMIT)
        if 'modules' in part:
            raise ValueError(f'{name}: nested modules are not allowed')
        merge(merged,part,(),name)
    merge(merged,root,(),label)
    definitions=merged.pop('definitions',{})
    if not isinstance(definitions,dict) or any(not isinstance(k,str) for k in definitions):
        raise ValueError(f'{label}: definitions must be a mapping')
    def contains_ref(value):
        if isinstance(value,list):
            return any(map(contains_ref,value))
        return isinstance(value,dict) and ('$ref' in value or any(map(contains_ref,value.values())))
    if contains_ref(definitions):
        raise ValueError(f'{label}: definitions cannot contain nested $ref')
    # Nonrecursive data references only. No filesystem or URL resolution.
    sizes={key:len(yaml.safe_dump(value,allow_unicode=True)) for key,value in definitions.items()}
    def expand(value,path):
        nonlocal total
        if isinstance(value,dict) and '$ref' in value:
            key=value['$ref']
            if len(value)!=1 or not isinstance(key,str) or key not in definitions:
                raise ValueError(f"{source_of(owners,path,label)}: {'.'.join(path)} invalid $ref {key!r}")
            total+=sizes[key]
            if total>128000:
                raise ValueError(f'{label}: reference expansion too large')
            from copy import deepcopy
            owners[path]=source_of(owners,('definitions',key),label)+'#'+key
            return deepcopy(definitions[key])
        if isinstance(value,dict):
            return {k:expand(v,path+(str(k),)) for k,v in value.items()}
        if isinstance(value,list):
            return [expand(v,path+(str(i),)) for i,v in enumerate(value)]
        return value
    merged=expand(merged,())
    if sources is not None:
        sources.update(owners)
    result=yaml.safe_dump(merged,allow_unicode=True,sort_keys=False)
    decode(result,label)
    return result


def local_part(folder,name):
    path=folder
    for segment in name.split('/'):
        path=path/segment
        if path.is_symlink() or getattr(path,'is_junction',lambda:False)():
            raise ValueError(f'{name}: linked component')
    if (not path.resolve().is_relative_to(folder.resolve()) or not path.is_file()
            or path.stat().st_size>128000):
        raise ValueError(f'{name}: invalid module')
    return path.read_text('utf-8-sig')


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
    used=set()
    origins=({}, {})
    def part(name):
        return local_part(folder,name)
    raw=assemble(source.read_text('utf-8-sig'),source.name,part,used,origins[0])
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
    ui=decode(assemble(path.read_text('utf-8-sig'),path.name,part,used,origins[1]),path.name) if path.is_file() else {}
    ui_dir=folder/'ui'
    if ui_dir.is_symlink():
        raise ValueError('linked UI protocol')
    for filename in ('protocol.yaml','ui.yaml','manifest.json'):
        proto=ui_dir/filename
        if proto.is_file():
            if proto.is_symlink():
                raise ValueError('linked UI protocol')
            if filename=='manifest.json':
                try:
                    config=json.loads(proto.read_text('utf-8-sig'))
                except (ValueError,UnicodeError):
                    config={}
                if isinstance(config,dict) and 'ui_protocol' in config:
                    merge_protocol(manifest,config['ui_protocol'])
            else:
                merge_protocol(manifest,decode(proto.read_text('utf-8-sig'),f'ui/{filename}'))
    return directory_docs(raw,ui,manifest,name,origin,str(folder),origins)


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
    from engine.ui_schema import split_protocol
    _,manifest['ui_protocol']=split_protocol({'protocol':doc},manifest.get('ui_protocol'))


def normalize_ui(s,name,ui,manifest):
    """Canonical input contract shared by inline, directory and archive Mods."""
    from engine.ui_schema import split_protocol
    ui,compiled=split_protocol(ui,manifest.get('ui_protocol'))
    if compiled:
        manifest['ui_protocol']=compiled
    defaults=default_ui(s,name)
    if s.runtime and s.runtime.systems and isinstance(ui.get('actions'),dict):
        ui={**ui,'actions':{**defaults['actions'],**ui['actions']}}
    return {**defaults,**ui}


def directory_docs(raw,ui,manifest,name,origin,path=None,origins=None):
    origins=origins or ({},{})
    from schemas import ScenarioTemplate,UITemplate
    from pydantic import ValidationError
    def validate(cls,data,sources,label):
        try:
            return cls.model_validate(data)
        except ValidationError as exc:
            if not sources:
                raise
            error=exc.errors()[0]
            key=tuple(map(str,error['loc']))
            where=source_of(sources,key,label)
            if not key:
                where+=f" ({', '.join(sorted(set(sources.values())))})"
            raise ValueError(f"{where}: {'.'.join(key)} {error['msg']}") from exc
    s=validate(ScenarioTemplate,decode(raw),origins[0],'world.yaml')
    labels=normalize_ui(s,name,ui,manifest)
    if origins[1]:
        display=validate(UITemplate,labels,origins[1],'ui.yaml')
        try:
            display.match(s)
        except ValueError as exc:
            raise ValueError(f"ui.yaml ({', '.join(sorted(set(origins[1].values())))}): {exc}") from exc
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
    used=set()
    origins=({}, {})
    scenario=assemble(text(src),src,text,used,origins[0])
    ui=assemble(text('ui.yaml'),'ui.yaml',text,used,origins[1])
    for k in names:
        if k.casefold() in used:
            continue
        if k not in {src,'ui.yaml','manifest.json','ui/protocol.yaml'} and not (
                k.startswith('assets/') and k.lower().endswith(('.png','.gif','.jpeg','.jpg','.webp'))):
            raise ValueError('unexpected ZIP member')
    manifest=json.loads(text('manifest.json')) if 'manifest.json' in names else {}
    if not isinstance(manifest,dict) or set(manifest)&{'engine','events','hooks','hook_file','hook_sha256'}:
        raise ValueError('expected a data-only manifest')
    if 'ui/protocol.yaml' in names:
        merge_protocol(manifest,decode(text('ui/protocol.yaml')))
    opts=decode(scenario).get('runtime') or {}
    if not isinstance(opts,dict):
        raise ValueError('runtime must be a mapping')
    if opts.get('parser')=='hook' or (_sb() and opts.get('parser')=='model'):
        raise SandboxLimitError('sandbox_external_code_forbidden','unsafe archive parser',status=403)
    return directory_docs(scenario,decode(ui),manifest,name,origin,origins=origins)
