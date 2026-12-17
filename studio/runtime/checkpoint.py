"""A portable, data-only checkpoint of a settled seat session."""
from dataclasses import replace
from pydantic import Field
from .continuation import Contract, Digest, Transfer, digest, state_hash


class SessionCheckpoint(Contract):
    bundle: dict
    next_step: int = Field(ge=0,strict=True)
    state_hash: Digest
    counters: dict[str,int]
    checksum: Digest

    @classmethod
    def capture(cls,session,world_id,config_hash):
        if not session.lock.acquire(False):
            raise ValueError('decision in flight')
        try:
            if session.state not in ('IDLE','PAUSED','SUSPENDED','FINISHED') or session.pending or session.work:
                raise ValueError('checkpoint requires a settled step')
            data=dict(bundle=session.report(world_id,config_hash)['bundle'],next_step=session.line.t,
                      state_hash=state_hash(session.line),counters={
                          k:getattr(session.budget,k) for k in ('calls','tokens','requests','usage','reported')})
            return cls(**data,checksum=digest(data))
        finally:
            session.lock.release()

    def restore(self,seats,*,bindings=None,config_hash=None,ops=(),**kwargs):
        from engine.replay_bundle import import_bundle,replay_line
        from engine.session import Session
        from .dialogue import deliver
        if digest(self.model_dump(exclude={'checksum'}))!=self.checksum:
            raise ValueError('checkpoint checksum mismatch')
        bundle=import_bundle(self.bundle)
        ext=bundle.extension or {}
        if bindings is None:
            from runtime.loader import load
            _,bindings,ops,config_hash=load(bundle.world_id,settings=ext.get('settings'),
                                           overrides=ext.get('overrides'))
        if not config_hash or not bundle.verify(config_hash):
            raise ValueError('checkpoint world mismatch')
        game=Session(bindings,seats,bundle.master_seed,ops,episode=bundle.episode_id,**kwargs)
        line=replay_line(bundle,game.line.bindings,config_hash=config_hash,interventions=ops,
                         prefix_steps=self.next_step)
        if line.t!=self.next_step or state_hash(line)!=self.state_hash:
            raise ValueError('checkpoint state mismatch')
        game.line=replace(line,bindings=game.line.bindings)
        game.initial=dict(ext.get('initial',{}))
        game.delegated={tuple(x) for x in ext.get('delegated',[]) if x[0]<line.t}
        game.transfers=[Transfer.model_validate(e) for e in ext.get('transfers',[])]
        opts=bindings.meta.get('options')
        if opts and opts.dialogue:
            for rec in line.history:
                game.rows.extend(deliver(rec,{}))
        if set(self.counters)!={'calls','tokens','requests','usage','reported'} or min(self.counters.values())<0:
            raise ValueError('invalid call ledger')
        for key,value in self.counters.items():
            if key in ('calls','tokens') and value>getattr(game.budget,key):
                raise ValueError('checkpoint exceeds model budget')
            setattr(game.budget,key,value)
        game.state='FINISHED' if line.world_state.terminated or line.t==bindings.rounds else 'PAUSED'
        return game
