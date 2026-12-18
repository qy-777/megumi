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
