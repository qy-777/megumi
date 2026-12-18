"""Bilateral register reconstructed exclusively from committed step records."""
from dataclasses import dataclass, replace
from fractions import Fraction


@dataclass(frozen=True)
class Entry:
    sent: int
    delivered: bool
    status: str = 'waiting'
    accepted: int | None = None
    paid: int = 0


def read_register(sys,history,names,receipts=None,actor=None):
    from .settlement import JournalPatch
    book = {}
    for rec in history:
        for patch in rec.effects:
            if not isinstance(patch, JournalPatch):
                continue
            for row in patch.entries:
                if row[0]!='commitment':
                    continue
                _,key,outcome,value,index = row
                r = sys.commitments[key]
                a,b = sys.accounts[r.target].owner,sys.accounts[r.source].owner
                if actor is not None and actor not in (a,b):
                    continue
                if outcome=='requested':
                    # Settlement precedes delivery. Consult the completed event only.
                    sender,receiver = names.index(a),names.index(b)
                    ref = (sender,receiver,index)
                    symbol = rec.event_observations.get(ref)
                    trace = rec.channel_trace.get(ref)
                    delivered = type(symbol) is int and bool(trace) and all(x==symbol for x in trace)
                    book[key] = Entry(rec.t,delivered)
                    continue
                prev = book[key]
                if outcome=='accepted':
                    book[key] = replace(prev,status=outcome,accepted=rec.t)
                elif outcome in ('withdrawn','declined','revoked'):
                    book[key] = replace(prev,status=outcome)
                else:
                    total = prev.paid+value
                    if value:
                        book[key] = replace(prev,paid=total,status='fulfilled' if total==r.amount else 'partial')
                    if receipts is not None:
                        receipts.append(dict(id=key,sent=prev.sent,accepted=prev.accepted,
                                             step=rec.t,status=outcome,amount=value,remaining=r.amount-total))
    return book


def status(r,item,t):
    if item.status=='waiting':
        if t>item.sent+r.reply:
            return 'expired'
        if t>item.sent+(r.wait or r.reply):
            return 'waiting_elapsed'
    elif item.status in ('accepted','partial') and t>item.accepted+r.term:
        return 'expired'
    return item.status


def eligible(r,item,t):
    if not item:
        return {r.request}
    phase = status(r,item,t)
    if phase in ('waiting','waiting_elapsed'):
        return {r.withdraw,r.accept,r.decline} if item.delivered else {r.withdraw}
    if phase in ('accepted','partial'):
        left = r.amount-item.paid
        return {r.revoke} | {a for d in (r.pay,r.claim) for a,x in d.items() if x<=left}
    return set()


def restrict(mask,ctx,i,sys):
    names = ctx.bindings.meta['compiler'].names
    book = read_register(sys,ctx.history,names,actor=names[i])
    for key,r in sys.commitments.items():
        allowed = eligible(r,book.get(key),ctx.t)
        for aid in r.actions():
            if aid in mask and aid not in allowed:
                mask[aid] = False


def project(info,ctx,sys,names,i):
    receipts = []
    book = read_register(sys,ctx.history,names,receipts,names[i])
    view = {}
    for key,item in book.items():
        r = sys.commitments[key]
        a,b = sys.accounts[r.target].owner,sys.accounts[r.source].owner
        if names[i]==b and not item.delivered:
            continue
        view[key] = dict(requester=a,provider=b,asset=sys.accounts[r.source].asset,
                         amount=r.amount,paid=item.paid,remaining=r.amount-item.paid,
                         sent=item.sent,wait_until=item.sent+(r.wait or r.reply),
                         reply_until=item.sent+r.reply,accepted=item.accepted,
                         expires=None if item.accepted is None else item.accepted+r.term,
                         status=status(r,item,ctx.t))
    if view:
        info['commitments'] = view
    if receipts:
        info['commitment_receipts'] = receipts


def settle(sys,ctx,events,names,available,balances,rows,apply):
    book = read_register(sys,ctx.history,names)
    submitted = {e.action_id:e for e in events}
    for key,r in sorted(sys.commitments.items(),key=lambda pair:(-pair[1].priority,pair[0])):
        actions = submitted.keys() & r.actions()
        if not actions:
            continue
        item = book.get(key)
        requester = sys.accounts[r.target].owner
        provider = sys.accounts[r.source].owner
        for aid in actions:
            owner = requester if r.requester_action(aid) else provider
            if names[submitted[aid].actor]!=owner:
                raise ValueError('unauthorized commitment actor')
        if not actions<=eligible(r,item,ctx.t):
            raise ValueError('invalid commitment action')
        amount = 0
        index = None
        if r.request in actions:
            outcome = 'requested'
            index = submitted[r.request].event_idx
        elif r.withdraw in actions:
            outcome = 'withdrawn'
        elif r.decline in actions:
            outcome = 'declined'
        elif r.accept in actions:
            outcome = 'accepted'
        elif r.revoke in actions:
            outcome = 'revoked'
        else:
            # Both parties can initiate the same installment. Never pay twice.
            aid = next(a for a in (*r.pay,*r.claim) if a in actions)
            value = r.pay.get(aid) or r.claim[aid]
            result = apply(sys,available,balances,[(r.source,r.target,Fraction(value))])
            outcome = 'failed' if result else 'paid' if aid in r.pay else 'claimed'
            if not result:
                amount = value
        rows.append(('commitment',key,outcome,amount,index))
