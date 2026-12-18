"""Explicit A→B and A→B→A' transactions. Ordinary runs never chain."""
from dataclasses import dataclass
from megumi.runtime.session import Session
from megumi.schemas.continuation import child_seed,digest,state_hash,transfer
from .loader import load,folder_for,world_name


def link_for(parent,link_id):
    opts=parent.line.bindings.meta.get('options')
    for link in opts.links if opts else ():
        if link.id==link_id:
            return link
    raise ValueError('unknown continuation link')


@dataclass
class Chain:
    parent: Session
    child: Session
    link: object
    checkpoint: object
    child_config: str
    identity: str
    status: str = 'OPEN'

    @classmethod
    def start(cls,parent,world_id,config_hash,link_id,seats,*,target=None,compiled=None):
        link=link_for(parent,link_id)
        if link.at_step is not None and (parent.line.t!=link.at_step or any(
                ev.link_id==link.id and ev.direction=='return' for ev in parent.transfers)):
            raise ValueError('not an available continuation')
        if compiled is None:
            if target is None:
                raise ValueError("supply a trusted child world path or compiled world")
            if world_name(folder_for(target))!=link.target:
                raise ValueError('child world mismatch')
            _,bindings,ops,child_config=load(target)
        else:
            bindings,ops,child_config=compiled
        checkpoint=parent.checkpoint(world_id,config_hash)
        with parent.lock:
            if parent.line.t!=checkpoint.next_step or state_hash(parent.line)!=checkpoint.state_hash:
                raise ValueError('stale parent')
            returning=link.back is not None
            if (returning and (parent.state!='PAUSED' or not parent.line.t)
                    or not returning and parent.state!='FINISHED'):
                raise ValueError('invalid continuation boundary')
            if returning and len(parent.transfers)>=128:
                raise ValueError('transfer log full')
            occurrence=sum(e.next_step==parent.line.t and e.link_id==link.id
                           for e in parent.transfers)
            identity=digest((checkpoint.checksum,link.id,occurrence,child_config))
            child=Session(bindings,seats,child_seed(parent,link.id,occurrence),ops)
            child.budget.calls=min(child.budget.calls,parent.budget.calls)
            child.budget.tokens=min(child.budget.tokens,parent.budget.tokens)
            child.budget.limiter=parent.budget.limiter
            child.budget.parent=parent.budget
            transfer(parent,child,link,'enter',identity,checkpoint.checksum)
            if returning:
                parent.state='SUSPENDED'
            return cls(parent,child,link,checkpoint,child_config,identity)

    @classmethod
    def reopen(cls,origin,progress,parent_seats,child_seats,*,parent_args=None,child_args=None):
        """Restore a suspended pair from the original parent and latest child checkpoints."""
        from megumi.runtime.session import SessionCheckpoint
        origin=SessionCheckpoint.model_validate(origin)
        progress=SessionCheckpoint.model_validate(progress)
        parent=Session.from_checkpoint(origin,parent_seats,**(parent_args or {}))
        child=Session.from_checkpoint(progress,child_seats,**(child_args or {}))
        if len(child.transfers)!=1 or child.transfers[0].direction!='enter':
            raise ValueError('missing child entry')
        entry=child.transfers[0]
        link=link_for(parent,entry.link_id)
        if link.back is None or progress.bundle['world_id']!=link.target:
            raise ValueError('not a return link')
        chain=cls.start(parent,origin.bundle['world_id'],origin.bundle['config_hash'],
                        link.id,child_seats,compiled=(child.line.bindings,child.ops,progress.bundle['config_hash']))
        if chain.child.transfers!=child.transfers or chain.child.seed!=child.seed:
            raise ValueError('mismatched checkpoints')
        for key in ('calls','tokens'):
            remaining=getattr(child.budget,key)
            used=getattr(chain.child.budget,key)-remaining
            if used<0:
                raise ValueError('invalid child ledger')
            setattr(parent.budget,key,getattr(parent.budget,key)-used)
        child.budget.parent=parent.budget
        child.budget.limiter=parent.budget.limiter
        chain.child=child
        return chain

    def finish(self):
        with self.parent.lock:
            if self.status=='COMMITTED':
                return self.parent if self.link.back is not None else self.child
            if self.status!='OPEN' or self.child.state!='FINISHED' or self.child.lock.locked():
                raise ValueError('child not settled')
            if self.link.back is None:
                self.status='COMMITTED'
                return self.child
            if self.parent.state!='SUSPENDED' or state_hash(self.parent.line)!=self.checkpoint.state_hash:
                raise ValueError('stale or released parent')
            bundle=self.child.report(self.link.target,self.child_config)['bundle']
            transfer(self.child,self.parent,self.link,'return',self.identity,bundle['chain_hash'])
            self.status='COMMITTED'
            self.parent.state='PAUSED'
            return self.parent

    def cancel(self):
        with self.parent.lock:
            if self.status!='OPEN' or self.child.lock.locked():
                raise ValueError('cannot cancel this transfer')
            self.child.control('abort')
            if self.link.back is not None:
                self.parent.state='PAUSED'
            self.status='CANCELLED'
