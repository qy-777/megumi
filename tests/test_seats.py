import json
import httpx
import pytest
from pathlib import Path
from megumi import World
from megumi.kernel.sandbox import SandboxLimitError
from megumi.policies import HumanSeat, SolverSeat, LLMSeat, ScriptSeat
from megumi.runtime.session import Session
from megumi.replay.bundle import replay_bundle, import_bundle, history_fingerprint
from megumi.kernel.telemetry import extract_misreading_chains

WORLD = "communication"


def context():
    world = World.load(Path(__file__).resolve().parents[1] / "examples/communication.yaml")
    return {"bindings": world.bindings, "config_hash": world.config_hash}



KEY='sk-secret-test-999'


def test_mixed_private_retry(caplog):
    ctx=context()
    b=ctx['bindings']
    requests=[]
    def reply(request):
        assert request.headers['authorization']=='Bearer '+KEY
        prompt=json.loads(json.loads(request.content)['messages'][0]['content'])
        requests.append(prompt)
        assert 'history' not in prompt['private']
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(
            dict(actions=['send','check']*20,rationale=KEY))}}]})
    seats={i:ScriptSeat() for i in b.actors}
    seats.update({0:HumanSeat(),1:SolverSeat('cfr',2),2:LLMSeat(httpx.MockTransport(reply))})
    game=Session(b,seats,42)
    for t in range(b.rounds):
        wait=list(game.events())[-1]
        assert game.state=='WAITING_HUMAN'
        rows=list(game.events({0:wait['legal'][0]},{2:dict(api_key=KEY)}))
        assert rows[-1]['event']=='step_settled'
        m=game.line.history[t].decision_meta[2]
        assert m['retry_count']==2 and m['fallback'] and m['rationale']
        with pytest.raises(TypeError):
            m['fallback']=False
        assert KEY not in str(rows)
    assert game.state=='FINISHED' and len(requests)==3*b.rounds
    assert requests[1]['repair']['field_path']=='actions'
    report=game.report(WORLD,ctx['config_hash'])
    assert KEY not in str(report)+str(game.line.history)+caplog.text
    restored=replay_bundle(import_bundle(report['bundle']),b,config_hash=ctx['config_hash'])
    assert history_fingerprint(restored)==history_fingerprint(game.line.history)
    assert extract_misreading_chains(restored)==report['telemetry']['chains']
    other=Session(b,seats,5)
    other.control('pause')
    assert other.state=='PAUSED'
    other.control('abort')
    assert other.state=='ABORTED'


def test_kernel_deadline():
    from megumi.kernel.sandbox import deadline
    from megumi.kernel.kernel import run
    ctx=context()
    token=deadline.set(0)
    try:
        with pytest.raises(SandboxLimitError,match='deadline'):
            run(ctx['bindings'],seed=5)
    finally:
        deadline.reset(token)

def test_llm_valid_and_secret_echo(caplog):
    from megumi.policies.llm_bridge import decide
    def response(request):
        assert request.headers['Authorization']=='Bearer '+KEY
        assert KEY not in request.content.decode()
        reason=KEY if request.url.host=='echo' else '等待'
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(
            dict(actions=['wait'],rationale=reason))}}]})
    for host in ['valid','echo']:
        action,meta=decide({},[('wait',)],dict(api_key=KEY,base_url='https://'+host),
                           httpx.MockTransport(response))
        assert action==('wait',) and meta['fallback']==(host=='echo')
        assert meta['retry_count']==(2 if host=='echo' else 0)
        assert KEY not in str(meta)+caplog.text
