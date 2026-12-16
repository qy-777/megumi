"""Local HTTP API for MEGUMI Studio. No PyWebView bridge is required or used."""
import base64
import secrets

import yaml
from fastapi import FastAPI, HTTPException, Request as HTTPRequest, Response
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from desktop import paths
from . import storage, worlds
from .play import AIConfig, Step, SessionRef, Session, register, access
from schemas import Model, Key, SimulationBundle, Controls
from schemas.linter import lint
from schemas.policies import BestResponsePolicy, EquilibriumReference
from schemas.simulate import parse, simulate

app = FastAPI()


class Request(Model):
    template: Key = 'saekano_shuraba'
    scenario: str | None = Field(default=None, max_length=32000)
    ui: str | None = Field(default=None, max_length=32000)
    overrides: dict[str, float] = Field(default_factory=dict)
    paths: int = Field(default=1024, ge=10, le=8192)
    seed: int = Field(default=20261215, ge=0, le=2**32-1)


@app.get('/api/health')
def health():
    return dict(status='ok', static=dist.is_dir(), worlds=len(worlds.listing()))


@app.get('/api/templates')
def templates():
    return worlds.listing()


def checked(req):
    docs = []
    for key in ('scenario', 'ui'):
        raw = getattr(req, key)
        if raw is None:
            entry = worlds.read(req.template)
            if entry is None:
                raise HTTPException(422, 'Unknown template')
            raw = entry[key]
        try:
            list(yaml.parse(raw))
        except (yaml.YAMLError, RecursionError) as exc:
            raise HTTPException(422, f'{key}.yaml: {exc}') from exc
        docs.append(raw)
    try:
        s, u = parse(*docs)
        Controls.model_validate({**s.controls.model_dump(), **req.overrides})
        return s, u
    except (ValueError, yaml.YAMLError, RecursionError, TypeError, OverflowError) as exc:
        raise HTTPException(422, str(exc)) from exc


def effective(req):
    s, u = checked(req)
    s.controls = Controls.model_validate({**s.controls.model_dump(), **req.overrides})
    return s, u


@app.post('/api/validate')
def validate(req: Request):
    checked(req)
    return {'valid': True}


@app.post('/api/simulate', response_model=SimulationBundle)
def simulation(req: Request):
    return simulate(*checked(req), req.paths, req.seed, req.overrides)


class Start(Request, AIConfig):
    human_role: Key
    ai_roles: list[Key] | dict[Key, AIConfig] = Field(default_factory=list)


class Solve(Request):
    target_role: Key


class EquilibriumRequest(Request):
    iterations: int = Field(default=200, ge=2, le=2000)


class Branch(SessionRef):
    round: int = Field(ge=0, le=24)


class LintRequest(Request):
    paths: int = Field(default=256, ge=32, le=1024)
    contract_check: bool = False


class ExportRequest(Request):
    name: Key = 'my_world'


class SaveRequest(Model):
    name: Key = 'my_world'
    scenario: str | None = Field(default=None, max_length=32000)
    ui: str | None = Field(default=None, max_length=32000)
    assets: list[dict] | dict = Field(default_factory=list)


class PresetUpdate(Model):
    id: Key
    label: str | None = None
    base_url: str | None = None
    model: str | None = None
    api_key: str | None = None


def configured(req, role):
    s, u = effective(req)
    if role not in s.actors:
        raise HTTPException(422, '未知角色')
    return s, u


@app.post('/api/play/start')
def start(req: Start):
    s, u = configured(req, req.human_role)
    if set(req.ai_roles) - s.actors.keys() or req.human_role in req.ai_roles:
        raise HTTPException(422, '只能指定其他角色为 NPC')
    seed = req.seed if 'seed' in req.model_fields_set else secrets.randbits(32)
    entry = worlds.read(req.template)
    session = Session(s, u, req.human_role, seed, req.ai_roles, req)
    session.scenario_yaml = req.scenario or (entry or {}).get('scenario', '')
    session.ui_yaml = req.ui or (entry or {}).get('ui', '')
    return register(session)


@app.post('/api/play/step')
def step(req: Step):
    return access(req)


@app.post('/api/play/reveal')
def reveal(req: SessionRef):
    return access(req)


@app.post('/api/play/branch')
def branch(req: Branch):
    from .play import sessions, registry, BranchSession
    if req.round < 1:
        raise HTTPException(422, '回合需为正整数')
    with registry:
        origin = sessions.get(req.session_id)
        if origin is None:
            raise HTTPException(404, '对局不存在或已过期')
        if not storage.session(req.session_id):
            raise HTTPException(404, '该对局没有可读取的快照')
    saved = storage.branch(req.session_id, req.round)
    if saved is None:
        raise HTTPException(404, '该回合没有快照')
    s, u = parse(saved['scenario'], saved['ui'])
    session = BranchSession(s, u, saved)
    return register(session)


@app.post('/api/solve/best_response')
def solve(req: Solve):
    s, _ = configured(req, req.target_role)
    return BestResponsePolicy.solve(s, req.target_role, req.seed, req.paths)


@app.post('/api/solve/equilibrium')
def solve_equilibrium(req: EquilibriumRequest):
    s, _ = effective(req)
    return EquilibriumReference.solve(s, req.seed, min(req.paths, 1024), req.iterations)


@app.post('/api/lint')
def world_lint(req: LintRequest):
    s, u = effective(req)
    result = lint(s, u, req.seed, req.paths)
    if req.contract_check:
        # Engine-level contract audit: validate every injectable protocol slot,
        # including any custom implementation declared by a Mod manifest.
        try:
            from engine.adapter import build_bindings
            from engine.guards import audit_bindings
            entry = worlds.read(req.template) if not (req.scenario and req.ui) else None
            manifest = (entry or {}).get('manifest', {})
            audit = audit_bindings(build_bindings(s, manifest))
            result['contract'] = audit
            if audit['status'] == 'error':
                result['status'] = 'error'
        except (ValueError, ImportError, TypeError, AttributeError) as exc:
            result['contract'] = dict(status='error', checks=[],
                                      violations=[dict(code='resolution_error', message=str(exc))])
            result['status'] = 'error'
    return result


@app.get('/api/endings')
def endings(template: Key = 'saekano_shuraba'):
    entry = worlds.read(template)
    if entry is None:
        raise HTTPException(404, 'Unknown template')
    u = parse(entry['scenario'], entry['ui'])[1]
    keys = [e.title for e in (u.theatre.endings if u.theatre else [])]
    if u.theatre:
        keys.append(u.theatre.fallback)
    return dict(template=template, **storage.ending_progress(template, keys))


@app.get('/api/ai-presets')
def presets():
    return storage.ai_presets()


@app.post('/api/ai-presets')
def update_preset(req: PresetUpdate):
    row = storage.put_ai_preset(req.id, label=req.label, base_url=req.base_url,
                                model=req.model, api_key=req.api_key)
    if row is None:
        raise HTTPException(404, '未知预设')
    return next(x for x in storage.ai_presets() if x['id'] == req.id)


class CloneRequest(Model):
    source_id: Key
    new_id: Key
    new_title: str = Field(min_length=1, max_length=120)


@app.get('/api/worlds/info')
def worlds_info():
    return dict(path=str(worlds.init().resolve()))


@app.post('/api/worlds/reload')
def worlds_reload():
    result = worlds.scan()
    # Re-resolve and re-audit any custom engine declarations after a hot reload.
    try:
        from engine.adapter import scan_contracts
        result['engine'] = scan_contracts(worlds)
    except (ValueError, ImportError, TypeError, AttributeError) as exc:
        result['engine'] = dict(worlds=[], errors=[dict(error=str(exc))])
    return result


@app.post('/api/worlds/clone')
def worlds_clone(req: CloneRequest):
    try:
        return worlds.clone(req.source_id, req.new_id, req.new_title)
    except FileExistsError as e:
        raise HTTPException(409, str(e)) from e
    except (OSError, ValueError, TypeError, yaml.YAMLError) as e:
        raise HTTPException(422, str(e)) from e


@app.post('/api/worlds/open_dir')
def worlds_open(request: HTTPRequest):
    import os
    import subprocess
    import sys
    info = dict(**worlds_info(), opened=False)
    if (not getattr(app.state, 'desktop', False) or os.getenv('CI')
            or not request.client or request.client.host not in ('127.0.0.1', '::1')
            or request.headers.get('origin', str(request.base_url).rstrip('/')) != str(request.base_url).rstrip('/')):
        return info
    try:
        if sys.platform == 'win32':
            os.startfile(info['path'])
        elif sys.platform == 'darwin' or os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'):
            subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', info['path']])
        else:
            return info
        info['opened'] = True
    except OSError:
        pass
    return info


@app.get('/api/worlds')
def world_list():
    items = worlds.listing()
    return [{k: v for k, v in x.items() if k not in ('scenario', 'ui')} for x in items]


@app.post('/api/worlds/export')
def export(req: ExportRequest):
    scenario = req.scenario
    ui = req.ui
    if scenario is None or ui is None:
        entry = worlds.read(req.template)
        if entry is None:
            raise HTTPException(422, 'Unknown template')
        scenario = scenario or entry['scenario']
        ui = ui or entry['ui']
    try:
        data = worlds.package(req.name, scenario, ui)
    except (ValueError, yaml.YAMLError, RecursionError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(data, media_type='application/octet-stream',
                    headers={'Content-Disposition': f'attachment; filename="{req.name}.megumi"'})


@app.post('/api/worlds/save')
def save_world(req: SaveRequest):
    """Persist a Pro draft as a user Mod; official templates stay read-only."""
    scenario, ui = req.scenario, req.ui
    if scenario is None or ui is None:
        entry = worlds.read(req.name)
        if entry is None:
            raise HTTPException(422, '缺少 scenario.yaml / ui.yaml')
        scenario = scenario or entry['scenario']
        ui = ui or entry['ui']
    try:
        return worlds.save_world(req.name, scenario, ui, req.assets)
    except (ValueError, TypeError, UnicodeDecodeError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post('/api/worlds/import')
async def import_world(request: HTTPRequest):
    content_type = request.headers.get('content-type', '')
    if 'application/json' in content_type:
        body = await request.json()
        try:
            data = base64.b64decode(body.get('content', ''), validate=True)
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, 'content 需为 base64') from exc
        filename = body.get('filename', 'world.megumi')
    else:
        data = await request.body()
        filename = request.headers.get('x-filename', 'world.megumi')
    try:
        entry = worlds.import_package(filename, data)
    except (ValueError, OSError, UnicodeDecodeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return dict(**entry, worlds=worlds.listing())


# Static mapping for images shipped inside user Mods: /mods/<id>/assets/<file>.
world_assets = worlds.WORLDS
if world_assets.is_dir():
    app.mount('/mods', StaticFiles(directory=world_assets, html=False), name='mods')

dist = paths.static_dir()
if dist.is_dir():
    app.mount('/', StaticFiles(directory=dist, html=True))
