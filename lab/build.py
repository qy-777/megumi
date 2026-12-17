"""Build a static Pages site. Precompute only the first examples for instant loading."""
import asyncio
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
SRC = BASE/'studio'
OUT = BASE/'dist'/'lab'
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(SRC))
os.environ['MEGUMI_SANDBOX_MODE']='1'
from experiment import run, prepare, play
from social import build_cases, stories, source
from watch import deck, RAW


def catalog():
    for name,title,seed in [
        ('dispatch','停航警报，怎么听成了可以开船？',14),
        ('megumi_prototype','同一次联络，大家听到了什么？',20261215),
        ('hierarchy_report','上报的消息，到了谁手里？',20261215),
        ('watch','谁听错了这通电报？',0)]:
        if name=='watch':
            raw=RAW
        elif name=='dispatch':
            raw=(HERE/'dispatch.yaml').read_text('utf8')
        else:
            path=SRC/'templates'/name
            world=yaml.safe_load((path/'scenario.yaml').read_text('utf8'))
            ui=yaml.safe_load((path/'ui.yaml').read_text('utf8'))
            world['ui']={k:v for k,v in ui.items() if k!='onboarding'}
            raw=yaml.safe_dump(world,allow_unicode=True,sort_keys=False)
        state=asyncio.run(run(raw,name,seed,{},[],[]))
        labels = dict(fields={'sent':'警报广播','boarding':'安排登船','suspensions':'停航指令'},
                      networks={'command':'指挥链'}, families={'tell':'定向传话'}) if name=='dispatch' else {}
        if name=='watch':
            labels=dict(fields=dict(reading='实况（1 为浓雾）',signed='已签发',asked='已复测',sailing='放行'))
        yield dict(id=name,title=title,raw=raw,seed=seed,initial=state,**labels)


    for story in stories():
        key,seed=story['id'],story['seeds'][0]
        raw=source(story)
        state=asyncio.run(run(raw,key,seed,{},[],[]))
        yield dict(id=key,title=story['hook'],raw=raw,seed=seed,initial=state,
                   fields=dict(tick='已过步骤',stance='初次印象',promise='回复倾向',offer='你的决定',reply='对方决定',proof='版本已归档'))


def build():
    OUT.mkdir(exist_ok=True,parents=True)
    for f in ('index.html','lab.css','app.js','worker.js','night.css','night.js','harbor.svg','night-preview.png'):
        shutil.copyfile(HERE/f,OUT/f)
    shutil.copytree(HERE/'life',OUT/'life',dirs_exist_ok=True)
    shutil.copyfile(SRC/'web/menu.js',OUT/'menu.js')
    with zipfile.ZipFile(OUT/'runtime.zip','w',zipfile.ZIP_DEFLATED) as z:
        for name in ('engine','schemas','runtime'):
            for f in sorted((SRC/name).glob('*.py')):
                z.write(f,f.relative_to(SRC))
        z.write(HERE/'experiment.py','experiment.py')
    asyncio.run(build_cases(OUT,prepare,play))
    data=list(catalog())
    (OUT/'watch.json').write_text(json.dumps(asyncio.run(deck(run)),ensure_ascii=False,allow_nan=False,separators=(',',':')),'utf8')
    (OUT/'examples.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')),'utf8')
    for item in data:
        print(item['id'], item['initial']['bundle']['fingerprint'])


if __name__=='__main__':
    build()
