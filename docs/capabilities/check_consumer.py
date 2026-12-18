"""Validate synthetic fixture results only. Uses no SDK or application imports."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parent
index = json.loads((root/'index.json').read_text(encoding='utf8'))
expected = json.loads((root/index['expected']).read_text(encoding='utf8'))
cases = json.loads((root/index['cases']).read_text(encoding='utf8'))


def require(condition,where):
    if not condition:
        raise ValueError(where)


def equal(a,b):
    # Browser JSON collapses 2.0 to 2. Never accept false for numeric content 0.
    if type(b) in (int,float):
        return type(a) in (int,float) and a==b
    if isinstance(b,dict):
        return isinstance(a,dict) and a.keys()==b.keys() and all(equal(a[k],b[k]) for k in b)
    if isinstance(b,list):
        return isinstance(a,list) and len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
    return type(a) is type(b) and a==b


def check(data):
    for k,v in dict(protocol=index['protocol'],revision=index['revision'],sdk=index['sdk']['version'],
                    role=expected['role'],invalid_gate='rejected').items():
        require(equal(data.get(k),v),k)
    require(set(data['runs'])=={'ok','fail'},'runs')
    for case in cases['runs']:
        name=case['name']
        run=data['runs'][name]
        require(run['fingerprint']==case['fingerprint'],name+'.fingerprint')
        require(len(run['steps'])==4,name+'.steps')
        for i,(row,want) in enumerate(zip(run['steps'],expected['common']+[expected['feedback'][name]])):
            for k in ('view','hint'):
                require(equal(row[k],want[k]),f'{name}.{i}.{k}')
            for k in ('presentation_sha256','input_sha256'):
                require(re.fullmatch('[0-9a-f]{64}',row[k]),f'{name}.{i}.{k}')
    for i in cases['equal_before_steps']:
        for k in ('presentation_sha256','input_sha256'):
            require(data['runs']['ok']['steps'][i][k]==data['runs']['fail']['steps'][i][k],
                    f'noninterference.{i}.{k}')


def cycle_expected():
    c=json.loads((root/index['cycle_cases']).read_text(encoding='utf8'))
    vectors=json.loads((root/index['plan_vectors']).read_text(encoding='utf8'))
    return dict(protocol=index['protocol'],revision=index['revision'],sdk=index['sdk']['version'],
                steps=list(range(1,c['expected']['steps']+1)),
                waits=[r['step'] for r in c['choices']],
                energy=c['expected']['energy'],slots=[c['expected']['slot']]*c['expected']['steps'],
                result_due=c['expected']['result_due'],
                slow=c['expected']['fingerprint'],fast=c['expected']['fingerprint'],
                dispatch_targets=['a','b'],menu=vectors)


def check_cycle(data):
    for k,v in cycle_expected().items():
        require(equal(data[k],v),'cycle.'+k)
    for k in ('pending_a','pending_hub'):
        pair=data[k]
        require(isinstance(pair,list) and len(pair)==2 and pair[0]==pair[1]
                and re.fullmatch('[0-9a-f]{64}',pair[0]),k)


def self_test():
    cycle=dict(cycle_expected(),pending_a=['a'*64]*2,pending_hub=['b'*64]*2)
    check_cycle(cycle)
    for key,value in [('pending_a',['a'*64,'b'*64]),('fast','wrong'),('steps',[1,5,6,10]),
                      ('dispatch_targets',['a','b','c']),('result_due',5)]:
        try:
            check_cycle(dict(cycle,**{key:value}))
        except ValueError:
            continue
        raise AssertionError(key)
    data=dict(protocol=index['protocol'],revision=index['revision'],sdk=index['sdk']['version'],
              role='tx',invalid_gate='rejected',runs={})
    for c in cases['runs']:
        frames=expected['common']+[expected['feedback'][c['name']]]
        data['runs'][c['name']]=dict(fingerprint=c['fingerprint'],steps=[
            dict(deepcopy(frame),presentation_sha256='1'*64,input_sha256='2'*64) for frame in frames])
    check(data)
    require(not equal([False],[0]),"typed zero")
    for field,value in [('presentation_sha256','0'*64),('input_sha256','f'*64),
                        ('hint','sender_can_predict_outcome'),('view',{})]:
        bad=deepcopy(data)
        bad['runs']['fail']['steps'][1][field]=value
        try:
            check(bad)
        except ValueError:
            continue
        raise AssertionError(field)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--cycle':
        check_cycle(json.loads(Path(sys.argv[2]).read_text(encoding='utf8')))
        print('PASS cycle consumer fixture')
        raise SystemExit(0)
    if len(sys.argv)!=2:
        raise SystemExit('supply --self-test or a synthetic results JSON file')
    if sys.argv[1]=='--self-test':
        self_test()
        print('PASS consumer checker self-test only')
    else:
        check(json.loads(Path(sys.argv[1]).read_text(encoding='utf8')))
        print('PASS consumer fixture')
