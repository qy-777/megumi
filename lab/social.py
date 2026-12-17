"""Authoring for short social encounters. Emit normal, portable Lab worlds."""
import json
from pathlib import Path

import yaml

STORIES=Path(__file__).with_name('stories')
NAMES=['me','peer','friend','other']
TIMES=(0,3,5)
CHOICES=(('direct','ask','post'),('frank','soft','open'),('yes','no','idle'))


def choices(story):
    if 'reservation' in story:
        reservation=story['reservation']
        return (*CHOICES[:2], (*CHOICES[2], reservation['action'],reservation['twin']))
    return CHOICES


def settings(story, mode):
    controls = MODES[mode].copy()
    # Direct text is always legible. Presets affect only relayed speech.
    if 'reservation' in story:
        controls.pop('visibility', None)
    return controls


def world(story):
    """Each seat reacts to its own received symbols and its previous decisions."""
    lead,peer,friend,other=NAMES
    booking=story.get('reservation')
    actors={key:dict(actions=[],reactions=[],budget=dict(slot=1,energy=(5 if booking else 4) if key==lead else 6))
            for key in NAMES}
    options=dict(phases=[],renewable=['slot'],groups={},channels={},contact_traces={},
                 initial_state=dict(tick=0,stance=2,promise=2,offer=2,reply=2),
                 visible_fields={k:['tick'] for k in actors},
                 availability={},effects=[dict(add=dict(tick=1))])
    options['visible_fields'][peer]+=['stance','promise']
    for step,row in enumerate([[lead],[peer,friend,other],[peer],[lead],
                               [peer,friend,other],[lead],[peer]]):
        options['phases'].append(dict(id=f'p{step}',active=row))
    if story.get('joint'):
        options['phases'][5]['active'].append(peer)
        options['phases'].pop()
    actions=[]
    labels={'idle':story['lines']['idle']}
    def act(k,owner,step,symbol,targets=(),witness=(),energy=1,patch=None):
        actions.append(dict(id=k,signal=symbol,cost=dict(slot=1,energy=energy)))
        actors[owner]['actions'].append(k)
        options['availability'][k]=dict(at_least={'tick':step},below={'tick':step+1})
        if targets:
            options['groups'][k]=[owner,*targets]
            options['channels'][k]=[k]
            if witness:
                options['contact_traces'][k]=list(witness)
        if patch:
            options['effects'].append(dict(actions=[k],set_state=patch))
        labels[k]=story['lines'].get(k,k)
    def choose(who,t,weights,sender=None,cues=None,**seen):
        actors[who]['reactions'].append(dict(when=dict(tick=t,**seen),choose=weights,
            **(dict(sender=sender,signals=cues) if sender else {})))

    for group,t in zip(CHOICES,TIMES):
        if booking and t==5:
            continue
        choose(lead,t,{group[0]:.5,group[1]:.3,group[2]:.2})
    act('direct',lead,0,1,[peer],[other],2)
    act('ask',lead,0,2,[friend],[peer])
    act('post',lead,0,0,[peer,friend,other])
    act('frank',lead,3,1,[peer],[friend],2)
    act('soft',lead,3,2,[peer])
    act('open',lead,3,0 if booking else 1,[peer,friend,other])
    if booking:
        act(booking['action'],lead,5,2,[peer],patch={'offer':1})
        act(booking['twin'],lead,5,2,[peer],patch={'offer':0})
        choose(lead,5,{'yes':.3,'no':.2,'idle':.1,booking['action']:.2,booking['twin']:.2})
    for bit,key in enumerate(['no','yes']):
        act(key,lead,5,None if story.get('joint') else bit,
            [] if story.get('joint') else [peer],energy=bit,patch={'offer':bit})
    if story.get('evidence'):
        options['initial_state']['proof']=0
        options['effects'].append(dict(actions=['open'],delay=2,set_state={'proof':1}))
        options['visible_fields'][peer].append('proof')
    if story.get('deadline'):
        options['availability']['frank']['received']=dict(sender=peer,symbols=['1','2'],within=1)
    # Signals mean step back / engage / unsure. No recipient sees the action ID.
    for person,prefix in [(friend,'f'),(other,'o')]:
        for t in (1,4):
            keys=[f'{prefix}{t}_{j}' for j in range(3)]
            for j,k in enumerate(keys):
                act(k,person,t,j,[lead,peer])
                labels[k]=story['voices'][prefix][j]
            for cue,weights in zip(['0','1','2','⊥'],story['policy'][prefix]):
                choose(person,t,dict(zip(keys,weights)),lead,[cue])
            choose(person,t,{'idle':1})
    for j in range(3):
        k=f'mind{j}'
        act(k,peer,1,None,patch={'stance':j})
        labels[k]=['先不参与','愿意参与','再看看'][j]
        choose(peer,1,{k:1},lead,[str(j)])
    choose(peer,1,{'mind2':1})
    for t in (2,4):
        keys=[f'p{t}_{j}' for j in range(3)]
        for j,k in enumerate(keys):
            act(k,peer,t,j,[lead],patch={'promise':j})
            labels[k]=story['voices'][f'p{t}'][j]
        if t==2:
            # Direct signals can outweigh hearsay. Otherwise trust the named source first.
            for j in (0,1):
                choose(peer,t,{keys[j]:.8,keys[2]:.2},stance=j)
            for src in story['trust']:
                for j in (0,1):
                    choose(peer,t,{keys[j]:.72,keys[2]:.28},src,[str(j)])
        else:
            # An evasive reply tends to preserve an earlier commitment.
            for j in (0,1):
                choose(peer,t,{keys[j]:.8,keys[2]:.2},lead,['2','⊥'],promise=j)
            choose(peer,t,{keys[1]:.42,keys[2]:.35,keys[0]:.23},lead,['1'],promise=0)
            for cue,weights in zip(['0','1','2','⊥'],story['policy']['p']):
                choose(peer,t,dict(zip(keys,weights)),lead,[cue])
        for j in range(3):
            choose(peer,t,{keys[j]:1},**{'stance' if t==2 else 'promise':j})
    for j,key in enumerate(['out','in']):
        if story.get('joint'):
            act(key,peer,5,None,patch={'reply':j})
        else:
            act(key,peer,6,None if booking else j,[] if booking else [lead],patch={'reply':j})
    if booking:
        # A clear yes reserves the seat. For ambiguity, remember the prior plan.
        choose(peer,6,{'in':1},lead,['1'])
        for j,chance in enumerate(story['accept']):
            choose(peer,6,{'in':chance,'out':1-chance},lead,['2'],promise=j)
    if story.get('evidence'):
        choose(peer,6,{'in':.87,'out':.13},lead,['1'],proof=1)
    if story.get('joint'):
        choose(peer,5,{'in':.85,'out':.15},friend,['1'],promise=2)
        choose(peer,5,{'in':.15,'out':.85},other,['0'],promise=2)
    for j,chance in enumerate(story['accept']):
        if story.get('joint'):
            choose(peer,5,{'in':chance,'out':1-chance},promise=j)
        elif not booking:
            choose(peer,6,{'in':chance,'out':1-chance},lead,['1'],promise=j)
    if not story.get('joint'):
        choose(peer,6,{'out':1},lead,['0'])
        choose(peer,6,{'in':.55,'out':.45},promise=1)
        choose(peer,6,{'out':1})
    edges=[dict(source=a,target=b,detection=p,disclosure=q) for a,b,p,q in [
        (lead,peer,1,.96),(lead,friend,.97,.92),(lead,other,.80,.91),
        (friend,peer,.93,.89),(other,peer,.85,.88),(peer,lead,1,.94),
        (friend,lead,.97,.94),(other,lead,.91,.89)]]
    if booking:
        for edge in edges:
            edge.update(detection=1,disclosure=1)
            if edge['target']!=peer or edge['source']==lead:
                edge['noise']=[1,1,1]
    return dict(actors=actors,edges=edges,rounds=1,actions=actions,runtime=options,
                signal_count=3,noise=story['noise'],
                ui=dict(title=story['title'],intro=story['intro'],roles=dict(zip(NAMES,story['names'])),
                        values=story['values'],actions=labels))


def source(story, *, hide_contact=False):
    data=world(story)
    if hide_contact:
        data['runtime']['contact_traces'].pop('ask')
    def fill(text):
        return text.format(*story['names'])
    ui=data['ui']
    ui['intro']=fill(ui['intro'])
    ui['actions']={k:fill(v) for k,v in ui['actions'].items()}
    return yaml.safe_dump(data,sort_keys=False,allow_unicode=True)


def stories():
    for file in sorted(STORIES.glob('*.yaml')):
        yield yaml.safe_load(file.read_text('utf8'))

# Materialize short, replay-checked branches; no simulation logic in the browser.
MODES={'normal':{},'clear':{'noise_out':1,'noise_in':1,'noise_base':1,'visibility':1},
       'haze':{'noise_out':.76,'noise_base':.8,'noise_in':.74,'visibility':.72}}


def compact(game):
    frames=game['frames']
    state=frames[-1]['state']
    messages=[[t,e['actor'],e['receiver'],e['action'],game['signals'][e['action']],
               e['out'],e['base'],e['observed']]
              for t,f in enumerate(frames) for e in f['last']['observed']
              if game['signals'][e['action']] is not None]
    return dict(messages=messages,reply=state['reply'],offer=state['offer'],
                proof=state.get('proof'),hash=game['bundle']['fingerprint'])


async def paths(story,seed,controls,prepare,play):
    key=story['id']
    prepared=prepare(source(story),key,controls)
    table={}
    async def visit(path):
        changes=[[t,0,[act]] for t,act in zip(TIMES,path)]
        game=await play(prepared,key,seed,[],changes,seat=0)
        prefix='/'.join(path)
        n=len(path)
        if n==len(TIMES):
            table[prefix]=compact(game)
            if 'reservation' in story:
                from lab.booking import booking_view
                table[prefix]['desk']=booking_view(story,game['frames'][5]['private'][1])
                # Payment is the final step. Verify both alternatives against the kernel.
                opposite='out' if table[prefix]['reply']==1 else 'in'
                other=await play(prepared,key,seed,[],changes+[[6,1,[opposite]]])
                if other['frames'][:-1]!=game['frames'][:-1] or other['frames'][-1]['state']['reply']==table[prefix]['reply']:
                    raise ValueError('invalid payment fork')
                table[prefix]['otherHash']=other['bundle']['fingerprint']
            return
        menu=game['decision']
        if menu['step']!=TIMES[n]:
            raise ValueError('unexpected decision boundary')
        info=menu['info']
        legal=[k for k in choices(story)[n] if (k,) in menu['plans']]
        if not legal:
            raise ValueError('unreachable decision')
        table[prefix]=dict(legal=legal,energy=info['budget'][info['resource_names'].index('energy')],
                           events=[[e['turn'],e['sender'],e['symbol']] for e in info['events']])
        for choice in legal:
            await visit([*path,choice])
    await visit([])
    return table


async def build_cases(out,prepare,play):
    items=[]
    for story in stories():
        key=story['id']
        cases={}
        for mode,overrides in MODES.items():
            for seed in (story['seeds'] if mode=='normal' else story['seeds'][:2]):
                cases[f'{mode}-{seed}']=await paths(story,seed,settings(story,mode),prepare,play)
        print(key,len(cases),'sets of branches',flush=True)
        (out/f'{key}.json').write_text(json.dumps(cases,ensure_ascii=False,separators=(',',':')),'utf8')
        if 'reservation' in story:
            story=dict(story,choices=choices(story),settings={m:settings(story,m) for m in MODES})
        items.append(story)
    (out/'stories.json').write_text(json.dumps(dict(items=items,modes=MODES,choices=CHOICES,times=TIMES),
                                           ensure_ascii=False,separators=(',',':')),'utf8')
