"""Shared file decoding for desktop and headless sessions."""
import json
import yaml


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
