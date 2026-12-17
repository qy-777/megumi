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
    matrices=list(s.theory.matrices) if s.theory.matrices else [symmetric(p,s.signal_count) for p in rates]
    if e.noise is not None:
        matrices=[symmetric(q,s.signal_count) if q is not None else m for m,q in zip(matrices,e.noise)]
    if e.matrices is not None:
        matrices=[q if q is not None else m for m,q in zip(matrices,e.matrices)]
    return Kernels(*matrices)


def channel(s,e,c):
    """Fold the three matrices and apply single-edge content visibility."""
    receiver=s.actors[e.target]
    return with_contact(raw_matrices(s,e,c),
                        0 if receiver.contact_only else e.disclosure*c.visibility)



def audit_outcome(active, verified, distortion, audit, draw, inspect):
    violation = active & (verified == False) & (draw < distortion * (1 - .65*audit))
    return violation, violation & (inspect < audit)
