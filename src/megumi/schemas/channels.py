"""Compiled stochastic layers with an absorbing contact symbol."""
from typing import NamedTuple


class Kernels(NamedTuple):
    out: tuple
    base: tuple
    decode: tuple


def with_contact(kernels, q):
    def extend(matrix, rate):
        return tuple(tuple(rate * p for p in row) + (1-rate,) for row in matrix) + (
            (0.,)*len(matrix)+(1.,),)
    return Kernels(*(extend(m, q if k == 2 else 1.) for k,m in enumerate(kernels)))


def symmetric(p,n=2):
    return tuple(tuple(p if i==j else (1-p)/(n-1) for j in range(n)) for i in range(n))


def raw_matrices(s,e,c):
    """M_out / M_base / M_in before the absorbing contact symbol is appended."""
    sender,receiver=s.actors[e.source],s.actors[e.target]
    out,base,decode=s.noise
    if sender.expression is not None:
        out=sender.expression
    if sender.variable_noise:
        out=1-c.friction
    if receiver.decoding is not None:
        decode=receiver.decoding
    rates=(out,base,decode)
    def layer(p):
        # A shared noise distribution gives p I + (1-p) 1 prior^T.
        prior=s.theory.noise_prior
        if prior is None:
            return symmetric(p,s.signal_count)
        return tuple(tuple(p*(i==j)+(1-p)*w for j,w in enumerate(prior)) for i in range(len(prior)))
    matrices=list(s.theory.matrices) if s.theory.matrices else [layer(p) for p in rates]
    if e.noise is not None:
        matrices=[layer(q) if q is not None else m for m,q in zip(matrices,e.noise)]
    if e.matrices is not None:
        matrices=[q if q is not None else m for m,q in zip(matrices,e.matrices)]
    if e.shifts:
        for i in range(3):
            shifts=tuple((a,b,p) for k,a,b,p in e.shifts if k==i)
            if shifts:
                layer_rows=SparseLayer(s.signal_count,shifts)
                matrices[i]=tuple(layer_rows[k][:-1] for k in range(s.signal_count))
    # Receiver policy is the last content override. Contact/erasure is
    # applied afterwards by channel(), independently of that policy.
    if receiver.reception!='standard' or sender.emission=='identity':
        unit = symmetric(1.,s.signal_count)
        if sender.emission=='identity':
            matrices[0] = unit
        matrices = [unit if receiver.bypasses(name) else m
                    for name,m in zip(('out','base','in'),matrices)]
    return Kernels(*matrices)


def channel(s,e,c):
    """Fold the three matrices and apply single-edge content visibility."""
    receiver=s.actors[e.target]
    return with_contact(raw_matrices(s,e,c),
                        0 if receiver.contact_only else e.disclosure*c.visibility)



def attenuate(row, symbol, scale, weights=None):
    """Move a fraction of the diagonal mass to other content columns only."""
    n = len(row)-1
    if symbol == n or scale == 1 or not row[symbol]:
        return row
    lost = row[symbol]*(1-scale)
    weights = weights or (1.,)*n
    total = sum(w for i,w in enumerate(weights) if i!=symbol)
    return tuple(p*scale if i==symbol else p+lost*(weights[i]/total)
                 for i,p in enumerate(row[:-1])) + (row[-1],)


def audit_outcome(active, verified, distortion, audit, draw, inspect):
    violation = active & (verified == False) & (draw < distortion * (1 - .65*audit))
    return violation, violation & (inspect < audit)


from dataclasses import dataclass, field
from types import MappingProxyType


@dataclass(frozen=True)
class SparseLayer:
    """Identity by default. Preserve symbol order for inverse-CDF sampling."""
    size: int
    shifts: tuple = ()
    disclosure: float = 1.
    _lookup: object = field(init=False, compare=False, repr=False)

    def __post_init__(self):
        object.__setattr__(self, '_lookup', MappingProxyType(
            {src:(dst,p) for src,dst,p in self.shifts}))

    def __len__(self):
        return self.size+1

    def entries(self, k):
        if not 0<=k<=self.size:
            raise IndexError(k)
        if k==self.size or not self.disclosure:
            return ((self.size,1.),)
        q=self.disclosure
        if k in self._lookup:
            dst,p=self._lookup[k]
            row=tuple(sorted(((k,q*((100-p)/100)),(dst,q*(p/100)))))
        else:
            row=((k,q),)
        return row if q==1 else (*row,(self.size,1-q))

    def __getitem__(self, k):
        row=[0.]*len(self)
        for j,p in self.entries(k if k>=0 else len(self)+k):
            row[j]=p
        return tuple(row)


def sparse_eligible(s, controls=None):
    c=controls or s.controls
    return bool(s.runtime and s.runtime.bounded and not s.runtime.channel_modifiers
                and 'channel' not in s.runtime.observation and s.noise==(1,1,1)
                and not s.theory.matrices and not s.theory.noise_prior
                and all(not e.matrices and not e.noise for e in s.edges)
                and all(a.expression in (None,1) and a.decoding in (None,1)
                        and not (a.variable_noise and c.friction) for a in s.actors.values()))


def sparse_channel(s,e,c,cache):
    receiver=s.actors[e.target]
    layers=[]
    for i,name in enumerate(('out','base','in')):
        bypass=receiver.bypasses(name) or (i==0 and s.actors[e.source].emission=='identity')
        changes=() if bypass else tuple(sorted((src,dst,p) for k,src,dst,p in e.shifts if k==i))
        q=(0 if receiver.contact_only else e.disclosure*c.visibility) if i==2 else 1.
        key=changes,q
        if key not in cache:
            cache[key]=SparseLayer(s.signal_count,changes,q)
        layers.append(cache[key])
    return Kernels(*layers)


def interferes(layers, cues):
    for matrix in layers:
        if isinstance(matrix,SparseLayer):
            if matrix.disclosure and any(a in cues or b in cues for a,b,_ in matrix.shifts):
                return True
        elif any(p for k,row in enumerate(matrix) for col,p in enumerate(row[:-1])
                 if k!=col and (k in cues or col in cues)):
            return True
    return False
