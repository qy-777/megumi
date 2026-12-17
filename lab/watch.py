"""Build the small public challenge from replay-verified branches.

Scoring belongs to this challenge only. The solver takes public rules and
received symbols, never an episode, seat secrets or a realized seed.
"""
from pathlib import Path

import numpy as np
from runtime.files import single_document
from runtime.loader import compile_docs

RAW = Path(__file__).with_suffix('.yaml').read_text('utf8')
PAY = {'release': (10, -12), 'cancel': (-4, 10)}
FEES = [1, 3, 6]


def strategy(raw=RAW):
    scenario, bindings, _, _ = compile_docs(single_document(raw,'watch'), sandbox=True)
    # Ordered binary states, with the last column reserved for contact only.
    kernels = bindings.meta['compiler'].matrices
    def signal(pair):
        out, base, dec = map(np.asarray, kernels[pair])
        return (out @ base @ dec)[:2, [0, 1, 3]]
    report, reply = signal((0,1)), signal((2,1))
    law = scenario.actors['beacon'].reactions[0].choose
    prior = np.array([law['clear'], law['fog']])
    def sign(mass):
        return {key: float(mass @ payoff) for key, payoff in PAY.items()}
    rows = []
    for obs in (0,1):
        joint = prior * report[:,obs]
        posterior = joint / joint.sum()
        answers = {}
        value = 0.
        for j,key in enumerate(['0','1','⊥']):
            branch = posterior * reply[:,j]
            prob = branch.sum()
            if prob:
                answers[key] = dict(prob=float(prob),clear=float(branch[0]/prob),
                                    scores=sign(branch/prob))
                value += max(sign(branch).values())
        rows.append(dict(clear=float(posterior[0]), scores=sign(posterior),
                         after=answers, query=value))
    return rows


async def deck(run,count=96):
    cases=[]
    for seed in range(count):
        variants={}
        for check in (False, True):
            for act in PAY:
                plan = [[1,1,['query']],[3,1,[act]]] if check else [[1,1,[act]]]
                game = await run(RAW,'watch',seed,{},[],plan)
                frames = game['frames']
                first = frames[1]['menus'][1]['info']['events'][0]['symbol']
                truth = frames[-1]['state']['reading']
                if check:
                    response = frames[3]['menus'][1]['info']['events'][-1]['symbol']
                key = ('query-' if check else '') + act
                variants[key]=game['bundle']['fingerprint']
                if len(variants)==1:
                    case=dict(seed=seed,first=first,truth=int(truth),hashes=variants)
                if case['first']!=first or case['truth']!=truth:
                    raise ValueError('intervention changed the pre-decision signal')
                if check and case.setdefault('reply',response)!=response:
                    raise ValueError('final order changed the earlier reply')
                if frames[-1]['state']['sailing']!=int(act=='release'):
                    raise ValueError('order did not settle')
        cases.append(case)
    return dict(cases=cases,fees=FEES,pay=PAY,strategy=strategy())
