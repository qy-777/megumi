"""Co-presence is public only inside a declared room. Replies are evidence,
never the sender's action id, intent or an unobserved delivery receipt."""


def project_social(b,ctx,i):
    opts=b.meta['options']
    names=b.meta['compiler'].names
    actor=names[i]
    rules=opts.social
    meetings, requests_by_actor = b.meta.get('social_ids',{}).get(i,(rules.meetings,rules.requests))
    fields=rules.positions
    view={}
    if actor in fields:
        state=ctx.world_state.state
        here=state[fields[actor]]
        transit=opts.systems.transit if opts.systems else {}
        view['present']=[k for k in names if k!=actor and k in fields and state[fields[k]]==here
                         and here not in (transit.get(actor),transit.get(k))]
        own=b.meta.get('actor_spaces',{}).get(i)
        if own is None:
            own=b.meta['compiler'].scenario.actor_actions(actor)
        for action in meetings:
            meeting = rules.meetings[action]
            if action not in own:
                continue
            gate=opts.availability.get(action)
            if gate and (ctx.t+gate.remaining>b.rounds or
                    any(state[k]<x for k,x in gate.at_least.items()) or
                    any(state[k]>=x for k,x in gate.below.items())):
                continue
            missing=[k for k in meeting.require if k not in view['present']]
            if missing or (meeting.private and set(view['present'])-set(meeting.require)):
                view.setdefault('blocked_meetings',[]).append(dict(action=action,missing=missing))
    if rules.requests:
        width=len(opts.phases) or 1
        start=0 if opts.memory_window is None else max(0,(ctx.t//width-opts.memory_window)*width)
        requests=[]
        for action in requests_by_actor:
            q = rules.requests[action]
            sent=next((r.t for r in reversed(ctx.history[start:])
                       if any(e.action_id==action for e in r.events.get(i,()))),None)
            if sent is None:
                continue
            due=sent+q.within
            item=dict(action=action,sender=q.sender,sent=sent,due=due,status='waiting')
            for t,sender,value in ctx.info_sets[i].observations:
                if t<=sent or names[sender]!=q.sender:
                    continue
                if value in q.answers:
                    item.update(status='answered',received=t)
                    break
                if value in q.partial:
                    item.update(status='partial',received=t)
            if ctx.t>due and item['status']!='answered':
                item['status']='expired'
            if item.get('received',0)>due:
                item['late']=True
            requests.append(item)
        if requests:
            view['requests']=requests
    return view
