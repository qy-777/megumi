"""Lower directed action families to canonical IDs, private channels and cues."""


def _fields(values, owner, target):
    # Length then lexical order also orders canonical r0, r1, ... numerically.
    if any('{pair}' in key for key in values) and ('_' in owner or '_' in target):
        raise ValueError('unordered pair endpoints must not contain underscores')
    pair = '_'.join(sorted((owner, target), key=lambda x: (len(x), x)))
    out = {key.replace('{pair}', pair).replace('{owner}', owner).replace('{target}', target): value
           for key, value in values.items()}
    if len(out) != len(values):
        raise ValueError('pair field collision after binding')
    return out


def lower_pairs(doc, pairs, action, put, protected):
    rt, actors = doc['runtime'], doc['actors']
    edges = {(e.get('source'), e.get('target')) for e in doc.get('edges', []) if isinstance(e, dict)}
    families = rt['systems'].get('families', {})
    if not isinstance(families, dict) or pairs.keys() & families.keys():
        raise ValueError('duplicate pair family')
    # Reject ambiguous receipts even when another action is defined inline.
    reserved = set()
    signals = set()
    for item in [*doc['actions'], *(a for seat in actors.values() for a in seat['actions'])]:
        if isinstance(item, dict):
            reserved.add(item.get('id'))
            signals.add(item.get('signal'))
        else:
            reserved.add(item)
    for key in ('availability','channels','contact_traces'):
        reserved.update(rt.get(key, {}))
    if rt.get('social') is None:
        rt.pop('social', None)
    for key in ('meetings','requests'):
        reserved.update(rt.get('social', {}).get(key, {}))
    size = expanded_bytes = 0
    for name, f in pairs.items():
        owners, targets = set(f.owners), set(f.targets)
        count = len(owners)*len(targets)-len(owners & targets)
        size += count
        if f.condition:
            expanded_bytes += count*len(f.condition.model_dump_json(exclude_none=True).encode())
            if expanded_bytes>262144 or sum(1 for _ in f.condition.nodes())>128:
                raise ValueError('pair condition expansion exceeds workspace')
        if size > 64*12:
            raise ValueError('pair expansion exceeds workspace')
        if (len(owners)!=len(f.owners) or len(targets)!=len(f.targets)
                or (owners | targets)-actors.keys() or any(not targets-{a} for a in owners)):
            raise ValueError(f'{name}: invalid pair endpoints')
        if f.public != isinstance(f.signal, dict) or (f.public and f.signal.keys()!=targets):
            raise ValueError(f'{name}: public signals need a target map, private signals one integer')
        codes = list(f.signal.values()) if f.public else [f.signal]
        if len(set(codes))!=len(codes) or signals.intersection(codes):
            raise ValueError(f'{name}: ambiguous pair signal')
        signals.update(codes)
        if bool(f.answers)!=(f.within is not None) or len(set(f.answers))!=len(f.answers):
            raise ValueError(f'{name}: answers require distinct families and within')
        for reply in f.answers:
            if reply not in pairs or pairs[reply].received!=name:
                raise ValueError(f'{name}: answer must require this request')
    for name, f in pairs.items():
        for a in f.owners:
            siblings = []
            for b in f.targets:
                if a==b:
                    continue
                aid = f'{name}_{a}_{b}'
                if (a,b) not in edges or aid in reserved:
                    raise ValueError(f'{aid}: missing directed edge or pair ID collision')
                reserved.add(aid)
                siblings.append(aid)
                action(name, aid, [a], f.cost, f.code(b))
                if f.max_per_step is not None:
                    doc['actions'][-1]['max_per_step'] = f.max_per_step
                if not f.public:
                    put(rt.setdefault('groups',{}), aid, [a,b])
                    put(rt.setdefault('channels',{}), aid, [aid])

                def reverse(key):
                    peer = pairs.get(key)
                    if not peer or b not in peer.owners or a not in peer.targets:
                        raise ValueError(f'{aid}: missing reverse pair in {key}')
                    if protected is not None:
                        protected.add((b,a))
                    return peer.code(a)

                if f.colocated:
                    put(rt.setdefault('social',{}).setdefault('meetings',{}), aid, dict(require=[b]))
                if f.answers:
                    put(rt.setdefault('social',{}).setdefault('requests',{}), aid,
                        dict(sender=b, within=f.within, answers=[reverse(x) for x in f.answers]))
                if f.condition or f.received or f.at_least or f.below or f.remaining!=1:
                    gate = dict(at_least=_fields(f.at_least,a,b), below=_fields(f.below,a,b),
                                remaining=f.remaining)
                    if f.condition:
                        gate['condition']=f.condition.model_dump(by_alias=True,exclude_none=True)
                    if f.received:
                        gate['received'] = dict(sender=b, symbols=[str(reverse(f.received))], within=1)
                    put(rt.setdefault('availability',{}), aid, gate)
                if f.add or f.set_state:
                    rt.setdefault('effects',[]).append(dict(actions=[aid], add=_fields(f.add,a,b),
                                                            set_state=_fields(f.set_state,a,b)))
            if f.mutex and len(siblings)>1:
                rt.setdefault('mutex',[]).append(siblings)
