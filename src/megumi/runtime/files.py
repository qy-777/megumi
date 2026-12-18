"""Data-only world documents and trusted local extensions."""
import json
from .documents import DOCUMENT_LIMIT, PART_LIMIT, decode
import yaml
import hashlib
import re
from pathlib import Path

YAML_SUFFIXES = ('.yaml', '.yml')
ARCHIVES = ('.zip','.megumi')


def world_name(path):
    return path.stem if path.is_file() else path.name


def single_document(raw,name,origin='mod',*,local=None):
    """Decode one data document. Only installed, trusted files have a local path."""
    from megumi.kernel import sandbox
    from megumi.runtime import adapter
    from megumi.schemas import ScenarioTemplate

    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}',name):
        raise ValueError('YAML 文件名请用英文字母开头，最多 32 位字母、数字或下划线')
    world=decode(raw,name+'.yaml')
    inline = 'hooks' in world or 'engine' in world
    hook=world.pop('hooks',None)
    engine=world.pop('engine',{})
    if not isinstance(engine,dict):
        raise ValueError('engine must be a mapping')
    s=ScenarioTemplate.model_validate(world)
    manifest={}
    scenario = yaml.safe_dump(world, allow_unicode=True, sort_keys=False) if inline else raw
    public=sandbox.effective(None)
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
        manifest.update(engine=engine,hook_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return dict(name=name,origin=origin,path=str(path) if path else None,
                manifest=manifest,scenario=scenario,single=True)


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
    source = folder / 'scenario.yaml'
    if not source.exists():
        source = folder / 'world.yaml'
    if source.is_symlink():
        raise ValueError("linked YAML")
    if source.name=='scenario.yaml' and (folder/'world.yaml').exists():
        raise ValueError('ambiguous world definitions')
    used=set()
    origins={}
    def part(name):
        return local_part(folder,name)
    raw=assemble(source.read_text('utf-8-sig'),source.name,part,used,origins)
    world=decode(raw,source.name)
    file=folder/'manifest.json'
    if file.is_symlink():
        raise ValueError('linked manifest')
    manifest=json.loads(file.read_text('utf-8-sig')) if file.is_file() else {}
    if not isinstance(manifest,dict):
        raise ValueError('invalid manifest')
    # Never open sidecars that might encode product-only defaults.
    for legacy in ('ui.yaml', 'ui'):
        if (folder/legacy).exists() or (folder/legacy).is_symlink():
            raise ValueError('separate presentation from the world before loading')
    if 'hooks' in world or 'engine' in world:
        if manifest:
            raise ValueError('ambiguous inline and directory declarations')
        return single_document(raw,name,origin,local=source)
    return dict(name=name, origin=origin, path=str(folder), manifest=manifest,
                scenario=raw, origins=origins)


def parse_world(raw, origins=None):
    from megumi.schemas import ScenarioTemplate
    from pydantic import ValidationError
    try:
        return ScenarioTemplate.model_validate(decode(raw, 'world.yaml'))
    except ValidationError as exc:
        if not origins:
            raise
        error = exc.errors()[0]
        key = tuple(map(str, error['loc']))
        where = source_of(origins, key, 'world.yaml')
        if not key:
            where += f" ({', '.join(sorted(set(origins.values())))})"
        raise ValueError(f"{where}: {'.'.join(key)} {error['msg']}") from exc


def archive_members(z):
    from megumi.kernel.sandbox import effective
    from megumi.kernel.sandbox import SandboxLimitError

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
            if effective(None):
                raise SandboxLimitError('sandbox_external_code_forbidden','sandbox forbids Python',status=403)
            raise ValueError('Python hooks require trusted local files')
    if {'world.yaml','scenario.yaml'}<=set(names):
        raise ValueError('ambiguous world definitions')
    return names


def archive_docs(z,name,origin):
    """Pure data only. Decode in memory, never extract or import siblings."""
    from megumi.kernel.sandbox import effective
    from megumi.kernel.sandbox import SandboxLimitError
    names=archive_members(z)
    def text(key):
        return z.read(key).decode('utf-8-sig')
    if len(names)==1 and '/' not in names[0] and names[0].lower().endswith(YAML_SUFFIXES):
        return single_document(text(names[0]),name,origin)
    src='scenario.yaml' if 'scenario.yaml' in names else 'world.yaml'
    if src not in names:
        raise ValueError('expected world.yaml or scenario.yaml')
    used, origins = set(), {}
    scenario=assemble(text(src),src,text,used,origins)
    if any(k not in {src,'manifest.json'} and k.casefold() not in used for k in names):
        raise ValueError('unexpected ZIP member')
    manifest=json.loads(text('manifest.json')) if 'manifest.json' in names else {}
    if not isinstance(manifest,dict) or set(manifest)-{'name'}:
        raise ValueError('expected a data-only manifest')
    opts=decode(scenario).get('runtime') or {}
    if not isinstance(opts,dict):
        raise ValueError('runtime must be a mapping')
    if opts.get('parser')=='hook' or (effective(None) and opts.get('parser')=='model'):
        raise SandboxLimitError('sandbox_external_code_forbidden','unsafe archive parser',status=403)
    return dict(name=name, origin=origin, manifest=manifest, scenario=scenario, origins=origins)
