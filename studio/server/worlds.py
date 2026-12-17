"""Discovery and transport of YAML, ZIP and .megumi worlds.

A .megumi file is a small ZIP containing manifest.json, scenario.yaml and
ui.yaml. Imported packages are validated before they are hot-loaded into the
user's local worlds/ directory; templates/ stays read-only.
"""
import base64
import io
import json
import re
import shutil
import tempfile
import yaml
import zipfile
from pathlib import Path

from desktop import paths
from schemas.simulate import parse
from runtime.files import read_folder, single_document, YAML_SUFFIXES
from engine.sandbox import SandboxLimitError
from contextvars import ContextVar

# The sandbox middleware supplies a bounded, browser-specific in-memory library.
temporary_library = ContextVar('temporary_library',default=None)

TEMPLATES = paths.templates_dir()
WORLDS = paths.worlds_dir()
KEY = re.compile(r'^[a-zA-Z][a-zA-Z0-9_]{0,31}$')
REQUIRED = ('scenario.yaml', 'ui.yaml')
MAX_PACKAGE = 2_000_000
MAX_ENTRY = 200_000


def init():
    WORLDS.mkdir(parents=True, exist_ok=True)
    return WORLDS


def find(name):
    if not isinstance(name, str) or not KEY.fullmatch(name):
        return None
    for origin, root in (('template', TEMPLATES), ('mod', WORLDS)):
        folder = root / name
        if folder.is_dir() and folder.resolve().parent == root.resolve() and any((folder / f).is_file() for f in ('scenario.yaml','world.yaml')):
            return folder, origin
        for suffix in YAML_SUFFIXES:
            file=folder.with_suffix(suffix)
            if file.is_file() and not file.is_symlink() and file.resolve().parent==root.resolve():
                return file,origin
    return None



def read(name):
    library=temporary_library.get()
    if library and name in library:
        return library[name]
    found = find(name)
    return read_folder(*found, name=name) if found else None


# --- optional custom game UI -------------------------------------------------
UI_MAX_ENTRY = 120_000
UI_THEME_KEYS = ('accent', 'font', 'background')
UI_PANEL_KEYS = ('inbox', 'moves', 'resources', 'turn', 'feedback', 'roster')
UI_FIELDS = ('custom', 'theme', 'labels', 'hidden', 'hud', 'entry')


def ui_config(name):
    """Return a validated declarative UI config and the custom JS entry.

    Never executes UI code on the server. Syntax / runtime isolation happens in
    the browser; here we only validate shape, size and path safety so a broken
    Mod can never take down /api/worlds/reload.
    """
    found = find(name)
    from engine.ui_schema import DEFAULT_PROTOCOL, validate_ui_protocol
    result = dict(name=name, available=False, custom=False, theme={}, labels={},
                  hidden=[], hud=[], entry=None, script=None, diagnostics=[],
                  protocol=dict(DEFAULT_PROTOCOL), protocol_file=None,
                  protocol_diagnostics=[])
    cached=(temporary_library.get() or {}).get(name)
    if cached or (found and found[0].is_file()):
        item=cached or read(name)
        proto=item.get('protocol') or (item['manifest'].get('ui_protocol') if item.get('single') else None)
        if proto:
            result.update(protocol=proto,protocol_file='ui',theme={'accent':proto['theme']['accent']})
        return result
    if found is None:
        result['diagnostics'].append('unknown world')
        return result
    folder, _ = found
    ui_dir = folder / 'ui'
    config = {}
    manifest = ui_dir / 'manifest.json'
    if manifest.is_file():
        try:
            raw = manifest.read_text(encoding='utf8')
            if len(raw) > UI_MAX_ENTRY:
                raise ValueError('ui/manifest.json 过大')
            data = json.loads(raw)
            config = data if isinstance(data, dict) else {}
        except (ValueError, OSError, UnicodeDecodeError) as exc:
            result['diagnostics'].append(f'ui/manifest.json: {exc}')
            config = {}
    # Declarative fields (safe, no code).
    theme = config.get('theme', {})
    if isinstance(theme, dict):
        result['theme'] = {k: str(theme[k])[:120] for k in UI_THEME_KEYS
                           if k in theme and isinstance(theme[k], (str, int, float))}
    labels = config.get('labels', {})
    if isinstance(labels, dict):
        result['labels'] = {str(k): str(v)[:80] for k, v in labels.items()
                            if k in UI_PANEL_KEYS}
    hidden = config.get('hidden', [])
    if isinstance(hidden, list):
        result['hidden'] = [k for k in hidden if k in UI_PANEL_KEYS]
    hud = config.get('hud', [])
    if isinstance(hud, list):
        result['hud'] = [str(k)[:40] for k in hud][:6]
    from engine.adapter import _sb
    result['custom'] = bool(config.get('custom', False)) and not _sb()
    # --- declarative UI protocol (plain data, never evaluated) -------------
    protocol_raw, protocol_file = None, None
    for candidate in ('protocol.yaml', 'ui.yaml'):
        path = ui_dir / candidate
        if not path.is_file():
            continue
        protocol_file = f'ui/{candidate}'
        try:
            text = path.read_text(encoding='utf8')
            if len(text) > UI_MAX_ENTRY:
                raise ValueError('UI 协议文件过大')
            protocol_raw = yaml.safe_load(text)
        except (ValueError, OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            result['protocol_diagnostics'].append(
                dict(file=protocol_file, field_path='ui_protocol',
                     error_code='invalid_document',
                     violated_invariant='ui_protocol must be a YAML mapping',
                     expected_example=DEFAULT_PROTOCOL, message=str(exc)))
            protocol_raw = {}
        break
    root=folder/'ui.yaml'
    if protocol_raw is None and root.is_file() and not root.is_symlink():
        from engine.ui_schema import REQUIRED_FIELDS
        try:
            doc=yaml.safe_load(root.read_text('utf8'))
            if isinstance(doc,dict) and 'layout_preset' in doc:
                protocol_raw={k:doc[k] for k in REQUIRED_FIELDS if k in doc}
                protocol_file='ui.yaml'
        except (OSError, ValueError, yaml.YAMLError) as exc:
            result['diagnostics'].append(str(exc))
    if protocol_raw is None and isinstance(config.get('ui_protocol'), dict):
        protocol_raw, protocol_file = config['ui_protocol'], 'ui/manifest.json'
    if protocol_raw is not None:
        proto, violations = validate_ui_protocol(protocol_raw, strict=True,
                                                 file=protocol_file)
        result['protocol'] = proto.to_dict()
        result['protocol_file'] = protocol_file
        result['protocol_diagnostics'].extend(violations)
        # Smooth fallback: legacy declarative theme wins; the protocol theme
        # only fills in when the Mod has no legacy appearance block.
        if not result['theme']:
            result['theme'] = dict(accent=proto.theme['accent'])
    if _sb():
        return result
    entry = str(config.get('entry', 'index.js'))
    # Path safety: only a single file name directly under ui/.
    if entry in ('', '.', '..') or '/' in entry or '\\' in entry or '..' in entry:
        result['diagnostics'].append('ui.entry 需为 ui/ 下的单个文件名')
        return result
    script = ui_dir / entry
    if not script.is_file():
        if result['custom']:
            result['diagnostics'].append(f'ui/{entry} 不存在')
        return result
    if script.is_symlink() or script.stat().st_size > UI_MAX_ENTRY:
        result['diagnostics'].append(f'ui/{entry} 过大或为链接')
        return result
    try:
        result['script'] = script.read_text(encoding='utf8')
        result['entry'] = entry
        result['available'] = True
    except (OSError, UnicodeDecodeError) as exc:
        result['diagnostics'].append(f'ui/{entry}: {exc}')
    return result


def scan():
    items, errors, names = [], [], set()
    for origin, root in (('template', TEMPLATES), ('mod', WORLDS)):
        if not root.is_dir():
            continue
        for folder in sorted(root.iterdir()):
            single=folder.is_file() and folder.suffix.lower() in YAML_SUFFIXES
            if not (single or folder.is_dir()) or folder.name.startswith(('.', '__')):
                continue
            name = folder.stem if single else folder.name
            try:
                if not KEY.fullmatch(name) or name.casefold() in names:
                    raise ValueError('无效或重复的 Mod ID')
                if folder.is_symlink() or folder.resolve().parent != root.resolve():
                    raise ValueError('Mod 必须在本地目录内')
                entry = read_folder(folder, origin)
                for key in ('scenario', 'ui'):
                    try:
                        list(yaml.parse(entry[key]))
                    except yaml.YAMLError as e:
                        raise ValueError(f'{key}.yaml: {e}') from e
                _, ui = check_docs(entry['scenario'], entry['ui'])
                entry.pop('path')
                items.append(dict(**entry, title=ui.title, summary=ui.intro[:200]))
                names.add(name.casefold())
            except (OSError, ValueError, TypeError, RecursionError, OverflowError, yaml.YAMLError, SandboxLimitError) as e:
                errors.append(dict(name=name, error=str(e)))
    for entry in (temporary_library.get() or {}).values():
        items.append({k:v for k,v in entry.items() if k!='path'})
    items.sort(key=lambda x: (x['origin'] != 'template', x['name'] != 'saekano_shuraba', x['name']))
    return dict(worlds=items, errors=errors)


def listing():
    return scan()['worlds']


def clone(source_id, new_id, title):
    source = find(source_id)
    if not source or not KEY.fullmatch(new_id) or not title.strip():
        raise ValueError('请检查源模板、目标 ID 和标题')
    dest = init() / new_id
    if find(new_id) or any(p.name.casefold() == new_id.casefold() for root in (WORLDS, TEMPLATES)
           for p in root.iterdir()):
        raise FileExistsError('该 ID 已存在')
    folder, origin = source
    if folder.is_file():
        item=read(source_id)
        if item['manifest'].get('hook_file'):
            raise ValueError('请在本地连同 Python 文件一起复制')
        doc=yaml.safe_load(folder.read_text('utf-8-sig'))
        doc.setdefault('ui',{})['title']=title.strip()
        raw=yaml.safe_dump(doc,allow_unicode=True,sort_keys=False)
        install_single(new_id,raw)
        return dict(name=new_id,path=str(dest.with_suffix('.yaml').resolve()),**scan())
    if any(p.is_symlink() or getattr(p, 'is_junction', lambda: False)()
           for group in ((folder,), folder.rglob('*')) for p in group):
        raise ValueError('不支持链接目录或文件')
    with tempfile.TemporaryDirectory(dir=WORLDS, prefix='.clone-') as temp:
        stage = Path(temp) / new_id
        shutil.copytree(folder, stage)
        item = read_folder(stage, origin)
        ui = yaml.safe_load(item['ui'])
        ui['title'] = title.strip()
        raw = yaml.safe_dump(ui, allow_unicode=True, sort_keys=False)
        check_docs(item['scenario'], raw)
        (stage / 'ui.yaml').write_text(raw, encoding='utf8')
        manifest = dict(item['manifest'], name=new_id, title=ui['title'])
        (stage / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf8')
        # Annotated, disabled-by-default extension scaffold for new Mods.
        try:
            from engine.scaffold import ensure_scaffold
            ensure_scaffold(stage)
        except (ImportError, OSError, ValueError):
            raise ValueError("invalid scaffolding")
        stage.rename(dest)
    return dict(name=new_id, path=str(dest.resolve()), **scan())


def check_docs(scenario, ui):
    if len(scenario) > 32000 or len(ui) > 32000:
        raise ValueError('YAML exceeds 32000 characters')
    return parse(scenario, ui)


def asset_path(raw):
    """Validate a user-supplied asset path; only assets/<file> is legal."""
    rel = Path(str(raw))
    parts = rel.parts
    if rel.is_absolute() or '..' in parts or not parts or parts[0] != 'assets' or len(parts) < 2:
        raise ValueError('assets 路径需位于 assets/ 下')
    if rel.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg'):
        raise ValueError('仅支持图片资源')
    return rel.as_posix()


def asset_urls(name, folder):
    root = folder / 'assets'
    if not root.is_dir():
        return []
    return [f'/mods/{name}/assets/{p.relative_to(root).as_posix()}'
            for p in sorted(root.rglob('*')) if p.is_file()]


def save_world(name, scenario, ui, assets=None):
    """Write the current draft into the user's worlds/ directory (Mod save)."""
    if not isinstance(name, str) or not KEY.fullmatch(name):
        raise ValueError('name 需为英文标识符')
    found=find(name)
    if found and found[0].is_file():
        raise ValueError('已有同名单文件')
    s, u = check_docs(scenario, ui)
    init()
    folder = WORLDS / name
    folder.mkdir(parents=True, exist_ok=True)
    manifest = dict(format='megumi-mod', version=1, name=name,
                    title=u.title, summary=u.intro[:200], actors=list(s.actors))
    (folder / 'manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf8')
    (folder / 'scenario.yaml').write_text(scenario, encoding='utf8')
    (folder / 'ui.yaml').write_text(ui, encoding='utf8')
    try:
        from engine.scaffold import ensure_scaffold
        ensure_scaffold(folder)
    except (ImportError, OSError, ValueError):
        raise ValueError("invalid scaffolding")
    if isinstance(assets, dict):
        assets = [{'path': k, 'content': v} for k, v in assets.items()]
    for item in assets or []:
        rel = asset_path(item.get('path', ''))
        try:
            blob = base64.b64decode(item.get('content', ''), validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError('资源 content 需为 base64') from exc
        if len(blob) > MAX_ENTRY:
            raise ValueError('资源过大')
        dest = folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
    urls = asset_urls(name, folder)
    return dict(name=name, origin='mod', title=u.title, summary=u.intro[:200],
                actors=list(s.actors), manifest=manifest, path=str(folder),
                assets=urls, assets_path=f'/mods/{name}/assets',
                worlds=listing())


def package(name, scenario=None, ui=None, *, protocol=None):
    """Build .megumi bytes for an installed world or a pair of YAML strings."""
    if scenario is None or ui is None:
        entry = read(name)
        if entry is None:
            raise ValueError('未知世界')
        scenario, ui = entry['scenario'], entry['ui']
    else:
        check_docs(scenario, ui)
    s, u = check_docs(scenario, ui)
    manifest = dict(format='megumi-mod', version=1, name=name,
                    title=u.title, summary=u.intro[:200], actors=list(s.actors))
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        z.writestr('scenario.yaml', scenario)
        z.writestr('ui.yaml', ui)
        if protocol:
            z.writestr('ui/protocol.yaml',yaml.safe_dump(protocol,allow_unicode=True))
        found = find(name)
        from engine.adapter import _sb
        if found and found[1] == 'mod' and found[0].is_dir() and not _sb():
            folder = found[0] / 'assets'
            if folder.is_dir():
                for file in sorted(folder.rglob('*')):
                    if file.is_file() and file.stat().st_size <= MAX_ENTRY:
                        z.write(file, 'assets/' + file.relative_to(folder).as_posix())
            # Optional custom game UI (declarative config + component script).
            ui_dir = found[0] / 'ui'
            if ui_dir.is_dir():
                for file in sorted(ui_dir.rglob('*')):
                    if file.is_file() and not file.is_symlink() \
                            and file.stat().st_size <= UI_MAX_ENTRY \
                            and file.suffix.lower() in ('.js', '.json', '.css', '.md', '.yaml'):
                        z.write(file, 'ui/' + file.relative_to(ui_dir).as_posix())
    return out.getvalue()


def _executable(message):
    from engine.adapter import _sb
    if _sb():
        raise SandboxLimitError('sandbox_external_code_forbidden',message,status=403)
    raise ValueError(message)


def _available(name):
    if not isinstance(name,str) or not KEY.fullmatch(name) or re.fullmatch(r'(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])',name):
        raise ValueError('无效的 Mod ID')
    if name in (temporary_library.get() or {}) or find(name) or any((WORLDS/(name+suffix)).is_symlink() for suffix in ('',*YAML_SUFFIXES)):
        raise ValueError('同名世界已存在，请改名后导入')


def _temporary(item):
    library=temporary_library.get()
    if library is None:
        raise ValueError('sandbox needs a browser session')
    if len(library)>=8 and item['name'] not in library:
        raise ValueError('临时世界数量已达上限')
    library[item['name']]=item


def install_single(name,raw):
    from engine.adapter import _sb
    item=single_document(raw,name)
    s,u=check_docs(item['scenario'],item['ui'])
    item.update(title=u.title,summary=u.intro[:200])
    existing=read(name)
    if (existing and existing.get('single') and existing.get('origin')=='mod'
            and all(item[k]==existing[k] for k in ('scenario','ui','manifest'))):
        return dict(name=name,origin='mod',title=u.title,summary=u.intro[:200],
                    actors=list(s.actors),manifest=item['manifest'],assets=[],ui=ui_config(name))
    _available(name)
    if _sb():
        _temporary(item)
    else:
        dest=init()/(name+'.yaml')
        if dest.with_suffix('.py').exists() or dest.with_suffix('.py').is_symlink():
            raise ValueError('存在同名 Python 文件，请改名后导入')
        with tempfile.TemporaryDirectory(dir=WORLDS,prefix='.yaml-') as temp:
            stage=Path(temp)/dest.name
            stage.write_text(raw,encoding='utf8')
            # Exclusive publication, including under concurrent uploads.
            dest.hardlink_to(stage)
    return dict(name=name,origin='mod',title=u.title,summary=u.intro[:200],
                actors=list(s.actors),manifest=item['manifest'],assets=[],ui=ui_config(name))


def portable(name,source,scenario,ui,fmt):
    """A data-only document, optionally wrapped in a one-entry ZIP."""
    entry=read(source)
    if entry and (entry['manifest'].get('engine') or entry['manifest'].get('hook_file')):
        raise ValueError('本地 Python 扩展不能作为纯数据包导出')
    found=find(source)
    if found and found[0].is_dir() and any((found[0]/p).exists() for p in ('assets','ui')):
        raise ValueError('附带资源或自定义界面，请使用 .megumi')
    check_docs(scenario,ui)
    doc=yaml.safe_load(scenario)
    doc['ui']=yaml.safe_load(ui)
    if entry:
        doc['ui'].update(entry['manifest'].get('ui_protocol',{}))
    raw=yaml.safe_dump(doc,allow_unicode=True,sort_keys=False)
    single_document(raw,name)
    if fmt=='yaml':
        return raw.encode('utf8')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr(name+'.yaml',raw)
    return out.getvalue()


def _archive(z,filename):
    """Validate paths and expansion before reading any member. Never extract code."""
    from engine.adapter import _sb
    names=[n for n in z.namelist() if not n.endswith('/')]
    if len(z.infolist())>128 or sum(i.file_size for i in z.infolist())>MAX_PACKAGE:
        raise ValueError('包解压后超出限制')
    if len({n.casefold() for n in names})!=len(names):
        raise ValueError('压缩包内文件重名')
    for i in z.infolist():
        n=i.filename
        if ('\\' in n or ':' in n or any(p in ('','.','..') or p.endswith((' ','.'))
                for p in n.rstrip('/').split('/')) or (i.external_attr>>16)&0o170000==0o120000
                or i.flag_bits&1 or i.file_size>MAX_ENTRY):
            raise ValueError('压缩包成员路径、类型或大小不合法')
        if n.lower().endswith(('.py','.pyc','.pyd','.so','.dll')):
            _executable('Python 钩子仅限可信本地文件')
    if len(names)==1 and '/' not in names[0] and names[0].lower().endswith(YAML_SUFFIXES):
        member=names[0]
        return install_single(Path(member).stem,z.read(member).decode('utf-8-sig'))
    if set(names) in ({'world.yaml','ui.yaml'},{'scenario.yaml','ui.yaml'}):
        src=next(n for n in names if n!='ui.yaml')
        raw,ui=(z.read(n).decode('utf-8-sig') for n in (src,'ui.yaml'))
        for text in (raw,ui):
            if len(text)>32000 or any(isinstance(e,yaml.AliasEvent) for e in yaml.parse(text)):
                raise ValueError('invalid YAML or aliases')
        from runtime.files import _SingleLoader
        doc=yaml.load(raw,Loader=_SingleLoader)
        if not isinstance(doc,dict) or 'ui' in doc:
            raise ValueError('expected a world and one UI')
        doc['ui']=yaml.load(ui,Loader=_SingleLoader)
        return install_single(Path(filename).stem,yaml.safe_dump(doc,allow_unicode=True,sort_keys=False))
    scenario_file='scenario.yaml' if 'scenario.yaml' in names else 'world.yaml'
    if not {'manifest.json',scenario_file,'ui.yaml'}.issubset(names):
        raise ValueError('请放入单个 YAML 或标准 Mod 包')
    manifest=json.loads(z.read('manifest.json').decode('utf-8-sig'))
    if not isinstance(manifest,dict):
        raise ValueError('invalid manifest')
    if any(k in manifest for k in ('engine','events','hook_file','hooks','hook_sha256')):
        _executable('上传包不允许挂接外部引擎或钩子')
    scenario,ui=(z.read(n).decode('utf-8-sig') for n in (scenario_file,'ui.yaml'))
    s,u=check_docs(scenario,ui)
    if s.runtime and s.runtime.parser=='hook':
        _executable('上传包不允许 Python 解析器')
    name=manifest.get('name') or Path(filename).stem
    _available(name)
    manifest.update(format='megumi-mod',version=1,name=name,title=u.title,summary=u.intro[:200])
    if _sb():
        if set(names)-{'manifest.json',scenario_file,'ui.yaml','ui/protocol.yaml'} or s.runtime and s.runtime.parser=='model':
            _executable('沙箱只允许纯数据包')
        from engine import sandbox
        sandbox.enforce_limits(sandbox_mode=True,turns=s.rounds*(len(s.runtime.phases) or 1) if s.runtime else s.rounds)
        item=dict(name=name,origin='mod',title=u.title,summary=u.intro[:200],
                  manifest=manifest,scenario=scenario,ui=ui,path=None)
        if 'ui/protocol.yaml' in names:
            from engine.ui_schema import validate_ui_protocol
            text=z.read('ui/protocol.yaml').decode('utf-8-sig')
            if len(text)>32000 or any(isinstance(e,yaml.AliasEvent) for e in yaml.parse(text)):
                raise ValueError('invalid UI protocol')
            proto,errors=validate_ui_protocol(yaml.safe_load(text),strict=True)
            if errors:
                raise ValueError('invalid UI protocol')
            item['protocol']=proto.to_dict()
        _temporary(item)
        urls=[]
    else:
        folder=init()/name
        with tempfile.TemporaryDirectory(dir=WORLDS,prefix='.import-') as temp:
            stage=Path(temp)/name
            stage.mkdir()
            (stage/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
            for rel in names:
                if rel.startswith('assets/'):
                    asset_path(rel)
                elif rel.startswith('ui/'):
                    if Path(rel).suffix.lower() not in ('.js','.json','.css','.md','.yaml') or z.getinfo(rel).file_size>UI_MAX_ENTRY:
                        raise ValueError('无效的界面文件')
                elif rel not in (scenario_file,'ui.yaml'):
                    continue
                target=stage/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(z.read(rel))
            stage.rename(folder)
        urls=asset_urls(name,folder)
    return dict(name=name,origin='mod',title=u.title,summary=u.intro[:200],
                actors=list(s.actors),manifest=manifest,assets=urls,ui=ui_config(name))


def import_package(filename,data):
    if not isinstance(data,(bytes,bytearray)) or len(data)>MAX_PACKAGE:
        raise ValueError('包大小超出限制')
    if not isinstance(filename,str) or Path(filename).name!=filename or any(c in filename for c in '/\\:'):
        raise ValueError('文件名不合法')
    if filename.lower().endswith(YAML_SUFFIXES):
        return install_single(Path(filename).stem,data.decode('utf-8-sig'))
    if not filename.lower().endswith(('.megumi','.zip')):
        raise ValueError('仅支持 .yaml / .yml / .megumi / .zip')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return _archive(z,filename)
    except (zipfile.BadZipFile,NotImplementedError) as exc:
        raise ValueError('不是有效的 Mod 压缩包') from exc


init()
