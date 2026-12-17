"""World discovery and the .megumi package protocol.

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
    return None


def read_folder(folder, origin, name=None):
    name = name or folder.name
    from schemas import ScenarioTemplate, METRICS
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
        ui=yaml.safe_dump(dict(title=name,intro=name,roles={k:k for k in s.actors},
             actions={a.id:a.id for a in s.action_pool()},metrics={k:k for k in METRICS},
             sliders=dict(visibility='可见度',verification='核实',audit='抽查'),values=['0','1'],**extra))
    docs=dict(scenario=raw,ui=ui)
    manifest = {}
    file = folder / 'manifest.json'
    if file.is_file():
        try:
            manifest = json.loads(file.read_text(encoding='utf8'))
        except (ValueError, OSError):
            manifest = {}
    return dict(name=name, origin=origin, path=str(folder), manifest=manifest, **docs)


def read(name):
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
    init()
    items, errors, names = [], [], set()
    for origin, root in (('template', TEMPLATES), ('mod', WORLDS)):
        if not root.is_dir():
            continue
        for folder in sorted(root.iterdir()):
            if not folder.is_dir() or folder.name.startswith(('.', '__')):
                continue
            name = folder.name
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
            except (OSError, ValueError, TypeError, RecursionError, OverflowError, yaml.YAMLError) as e:
                errors.append(dict(name=name, error=str(e)))
    items.sort(key=lambda x: (x['origin'] != 'template', x['name'] != 'saekano_shuraba', x['name']))
    return dict(worlds=items, errors=errors)


def listing():
    return scan()['worlds']


def clone(source_id, new_id, title):
    source = find(source_id)
    if not source or not KEY.fullmatch(new_id) or not title.strip():
        raise ValueError('请检查源模板、目标 ID 和标题')
    dest = init() / new_id
    if any(p.name.casefold() == new_id.casefold() for root in (WORLDS, TEMPLATES)
           for p in root.iterdir()):
        raise FileExistsError('该 ID 已存在')
    folder, origin = source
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


def package(name, scenario=None, ui=None):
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
        found = find(name)
        if found and found[1] == 'mod':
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


def import_package(filename, data):
    """Validate and hot-load a .megumi/.zip uploaded by the local UI."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_PACKAGE:
        raise ValueError('包大小超出限制')
    if filename and not str(filename).lower().endswith(('.megumi', '.zip')):
        raise ValueError('仅支持 .megumi / .zip')
    init()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            if any(n.startswith('/') or '..' in Path(n).parts for n in names):
                raise ValueError('包内路径不合法')
            if not {'manifest.json', *REQUIRED}.issubset(names):
                raise ValueError('缺少 manifest.json / scenario.yaml / ui.yaml')
            if any(i.file_size > MAX_ENTRY for i in z.infolist()):
                raise ValueError('包内文件过大')
            blobs = {n: z.read(n) for n in ('manifest.json', *REQUIRED)}
            extra = {n: z.read(n) for n in names
                     if n.startswith('assets/') and not n.endswith('/')}
            ui_files = {n: z.read(n) for n in names
                        if n.startswith('ui/') and not n.endswith('/')
                        and not any(p in ('..', '') for p in Path(n).parts)
                        and Path(n).suffix.lower() in ('.js', '.json', '.css', '.md', '.yaml')
                        and len(z.read(n)) <= UI_MAX_ENTRY}
    except zipfile.BadZipFile as exc:
        raise ValueError('不是有效的 .megumi 包') from exc
    try:
        manifest = json.loads(blobs['manifest.json'].decode('utf8'))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError('manifest.json 无法解析') from exc
    scenario = blobs['scenario.yaml'].decode('utf8')
    ui = blobs['ui.yaml'].decode('utf8')
    s, u = check_docs(scenario, ui)
    name = str(manifest.get('name') or Path(filename or 'world').stem)
    name = re.sub(r'[^a-zA-Z0-9_]', '_', name)[:32]
    if not KEY.fullmatch(name):
        raise ValueError('manifest.name 需为英文标识符')
    folder = WORLDS / name
    folder.mkdir(parents=True, exist_ok=True)
    manifest.update(format='megumi-mod', version=1, name=name,
                    title=u.title, summary=u.intro[:200])
    (folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf8')
    (folder / 'scenario.yaml').write_text(scenario, encoding='utf8')
    (folder / 'ui.yaml').write_text(ui, encoding='utf8')
    for rel, blob in extra.items():
        safe = asset_path(rel)
        dest = folder / safe
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
    for rel, blob in ui_files.items():
        dest = folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
    return dict(name=name, origin='mod', title=u.title, summary=u.intro[:200],
                actors=list(s.actors), manifest=manifest,
                assets=asset_urls(name, folder), ui=ui_config(name))


init()
