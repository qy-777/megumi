"""Public, deterministic WorldKit integration case. No product fixtures."""
from megumi.worldkit import compile_institutions, EvidenceHost


def scenario():
    office = dict(org="team",post="lead")
    rules = {}
    actions = []
    def task(i,owners,target=None):
        actions.append(dict(id=i,kind="task",owners=owners,targets=[] if target is None else [target],
                            directed=target is not None,place=0,cost=0,gain=0,public=False,
                            near=True,follow=False,once=False))
    def rule(name,owners,op,**spec):
        i = len(actions)+1
        task(i,owners)
        rules[name]=dict(op=op,action=i,**spec)
    task(1,[6,5],1)
    task(2,[6],1)
    task(3,[1],5)
    task(4,[1],5)
    task(5,[3],5)
    rule("hold",[1],"reserve",obligation="job",requires=[office])
    rule("give",[1],"delegate",**office,target="r2",permission="sign")
    rule("take",[1],"revoke",**office,target="r2",permission="sign")
    rule("replace",[0],"appoint",**office,target="r3")
    rule("restore",[0],"appoint",**office,target="r1")
    rule("sign",[1,2,3,4],"approve",obligation="job",
         requires=[dict(**office,delegable=True),dict(person="r4")])
    rule("spend",[5],"consume",asset="s0",source="r5",amount=1,requires=[dict(person="r5")])
    rule("cancel",[0],"cancel",obligation="job",requires=[dict(person="r0")])
    rule("vacate",[0],"dismiss",**office)
    rule("leave",[0],"leave",org="team",target="r2")
    rule("join",[0],"join",org="team",target="r2")
    rule("make",[6],"produce",asset="s0",target="r5",amount=1,requires=[dict(person="r6")])
    for name,actor,target in [("first",2,2),("second",3,3)]:
        rule(name,[actor],"transfer",legs=[dict(asset="s0",source="r1",target=f"r{target}",amount=1)],
             requires=[dict(person=f"r{actor}")])
    return dict(format="megumi-institutions/1",rounds=9,travel=1,places=[dict(id=0)],
        people=[dict(id=i,start=0,energy=8,goal=0,chance=0,mode="wait") for i in range(7)],
        actions=actions,resources=[dict(id=0,usage="asset",start={"r1":1},target={})],
        institutions=dict(organizations=dict(team=dict(admin="r0",members=["r1","r2","r3"],
                          posts=dict(lead="r1"))),obligations=dict(job=dict(asset="s0",
                          source="r1",target="r5",amount=1,due=7)),rules=rules),
        relayActions=[3,4,5],controls=[dict(step=3,actor="r1",sender="r6",
                       mapping={"0":3,"*":4})],claims=["reported","unconfirmed"])


def plans(doc,menu,changes=None):
    rules=doc["institutions"]["rules"]
    schedule=[{1:"hold",6:1},{1:"give"},{1:"take",2:"sign"},
              {0:"replace",1:"@auto",2:"sign",4:"sign"},{1:"sign",4:"sign"},
              {3:"sign",4:"sign"},{0:"restore"},{5:"spend"},{5:"spend"}]
    for t,edits in (changes or {}).items():
        schedule[t].update(edits)
    def key(r,value):
        if value in ("idle","@auto"):
            return value
        i=rules[value]["action"] if isinstance(value,str) else value
        return next(k for k,v in menu[r].items() if v["kind"]=="task" and doc["actions"][v["index"]]["id"]==i)
    return [{r:[key(r,row.get(int(r[1:]),"idle"))] for r in menu} for row in schedule]



def cases():
    yield "main",{},{}
    yield "missing",{5:{4:"idle"},6:{4:"sign"},7:{1:"sign",4:"sign",2:"first"},8:{2:"first"}},{}
    yield "current",{2:{4:"sign"}},{}
    yield "vacant",{3:{0:"vacate"}},{}
    yield "person",{},{"person":True}
    yield "cancel",{5:{0:"cancel",2:"first"},6:{2:"first"}},{}
    yield "approval",{5:{0:"cancel"}},{"priority":"sign"}
    yield "exit",{2:{1:"idle",2:"idle",0:"leave"},3:{0:"join"},4:{1:"idle",2:"sign"}},{}
    yield "transfer",{0:{1:"idle",2:"first",3:"second"}},{}
    yield "reverse",{0:{1:"idle",2:"first",3:"second"}},{"reverse":True}
    yield "priority",{0:{1:"idle",2:"first",3:"second"}},{"priority":"second"}
    yield "atomic",{0:{1:"idle",2:"first",3:"second"}},{"extra":True}
    yield "production",{0:{5:"spend",6:"make"},1:{5:"spend"}},{}
    yield "different",{0:{6:2}},{}
    yield "absent",{0:{6:"idle"}},{}
    yield "drop",{},{"drop":True}
    yield "contact",{},{"trace":True}
    yield "same", {0:{5:1}},{}
    yield "other", {0:{5:1}},{"other":True}
    yield "claim",{},{"claim":True}
    yield "manual",{3:{1:4}},{"manual":True}
    yield "withhold",{},{"withhold":True}
    yield "retry",{},{"retry":True}


def fixture(changes,opts):
    d=scenario()
    rules=d["institutions"]["rules"]
    if opts.get("person"):
        rules["sign"]["requires"][0]={"person":"r1"}
        for k in ("give","take"):
            del rules[k]
        changes={1:{1:"idle"},2:{1:"idle"}}
    if opts.get("priority"):
        rules[opts["priority"]]["priority"]=1
    if opts.get("extra"):
        rules["first"]["legs"].append(dict(asset="s0",source="r5",target="r2",amount=1))
    if opts.get("reverse"):
        d["institutions"]["rules"]=dict(reversed(list(rules.items())))
    if opts.get("drop"):
        d["channels"]=[dict(source=1,target=5,detection=0)]
    if opts.get("trace"):
        d["actions"][0]["trace"]=True
    if opts.get("other"):
        d["controls"][0]["sender"]="r5"
    if opts.get("manual"):
        d["controls"]=[]
    if opts.get("withhold"):
        d["controls"][0]["mapping"]["0"]="idle"
    return d,changes


async def run(case,changes,opts):
    from copy import deepcopy
    from megumi import history_fingerprint
    d,changes=fixture(changes,opts)
    w,n,m,s=compile_institutions(d)
    h=EvidenceHost(w,17)
    def snap():
        return dict(step=h.step,fp=h.fingerprint,views={r:h.observe(r) for r in n})
    frames=[snap()]
    errors=[]
    rows=plans(d,m,changes)
    for i,p in enumerate(rows):
        async def reject(step,invalid,**kwargs):
            before=snap()
            try:
                await h.advance_async(step=step,plans=invalid,**kwargs)
            except ValueError as ex:
                errors.append(dict(step=step,error=str(ex),plans=invalid,kwargs=kwargs,fp=before["fp"]))
            else:
                raise AssertionError("unexpected acceptance")
            assert snap()==before
        if i==3 and opts.get("retry"):
            await reject(i,dict(p,r1=["a10"]))
            await reject(i-1,p)
            await reject(i,dict(p,r3=p["r4"]))
        if i==4 and (opts.get("retry") or opts.get("trace")):
            message=next(k for k,v in m["r3"].items() if v["kind"]=="task" and v["index"]==4)
            for token in ("0/r6/0","0/r9/0"):
                await reject(i,dict(p,r3=[message]),references={"r3":token})
                assert errors[-1]["error"]=="invalid reference"
        extra={}
        if i==3 and opts.get("claim"):
            extra["claims"]={"r1":"unconfirmed"}
        if i==3 and opts.get("manual"):
            extra["references"]={"r1":"0/r6/0"}
        await h.advance_async(step=i,plans=p,**extra)
        frames.append(snap())
    audit=h.audit(authorized=True)
    assert history_fingerprint(w.replay(h.export()))==h.fingerprint
    assert await EvidenceHost.verify_async(w,audit,trusted_digest=audit["digest"],authorized=True)
    if case=="main":
        forged=deepcopy(audit)
        forged["payload"]["batches"][3]["reads"]["r1"]["read_id"]="0/r5/0"
        try:
            await EvidenceHost.verify_async(w,forged,trusted_digest=audit["digest"],authorized=True)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted forged read")
    return dict(document=d,plans=rows,menu=m,signals=s,frames=frames,errors=errors,audit=audit)


async def verify():
    results={}
    for k,c,o in cases():
        results[k]=await run(k,c,o)
    def entries(k,t):
        return results[k]["audit"]["payload"]["journal"][t]["entries"]
    def state(k,t,r="r1"):
        return results[k]["frames"][t+1]["views"][r]["info"]["visible"]
    def read(k):
        return results[k]["audit"]["payload"]["batches"][3]["reads"]["r1"]
    assert [state("main",t)["phase_job"] for t in range(9)]==[1,1,1,1,1,2,2,3,3]
    assert entries("main",3)[-1][3]==entries("main",4)[0][3]=="unauthorized"
    assert entries("main",7)[-1][3]=="insufficient" and entries("main",8)[0][3]=="settled"
    assert state("current",2)["phase_job"]==2 and state("person",4)["phase_job"]==2
    assert state("missing",7)["phase_job"]==state("vacant",7)["phase_job"]==4
    assert state("missing",7)["s0r1"]==1 and state("missing",8)["s0r1"]==0
    assert state("cancel",5)["phase_job"]==5 and state("cancel",5)["s0r1"]==1
    assert state("approval",5)["phase_job"]==2 and state("cancel",6)["s0r1"]==0
    assert state("exit",4)["grant_sign_0_r2"]==0 and state("exit",4)["phase_job"]==1
    for k,winner in (("transfer","r2"),("reverse","r2"),("priority","r3"),("atomic","r3")):
        assert state(k,0,winner)["s0"+winner]==1
    assert state("production",0,"r5")["s0r5"]==1 and state("production",1,"r5")["s0r5"]==0
    assert read("main")["action"]!=read("different")["action"]
    assert read("same")["symbol"]==read("other")["symbol"] and read("same")["read_id"]!=read("other")["read_id"]
    assert read("withhold")["action"]==read("absent")["action"]=="idle"
    assert read("withhold")["read_id"] and read("absent")["read_id"] is None
    assert read("drop")==read("main")
    for k,received in (("main",True),("drop",False)):
        assert bool(results[k]["frames"][4]["views"]["r5"]["info"]["events"])==received
    assert results["manual"]["audit"]["payload"]["declarations"][0]["native_parent"] is None
    assert results["main"]["frames"]==results["claim"]["frames"]
    assert results["main"]["audit"]==results["retry"]["audit"]
    for a,b in zip(results["main"]["frames"],results["different"]["frames"]):
        assert a["views"]["r3"]==b["views"]["r3"]
        assert "escrow_job" not in a["views"]["r3"]["info"]["visible"]
    return results


def test_continuous():
    import asyncio
    asyncio.run(verify())


def test_isolation_and_diagnostics():
    from megumi.worldkit import compile_world, compile_resources
    import pytest
    for compiler in (compile_world,compile_resources):
        for fmt in ("megumi-institutions/1","megumi-resources/1"):
            d=scenario()
            d["format"]=fmt
            with pytest.raises(ValueError):
                compiler(d)
    for bad in ("amount","post","id","effect","missing","slots"):
        d=scenario()
        if bad=="amount":
            d["institutions"]["obligations"]["job"]["amount"]=-1
        if bad=="post":
            d["institutions"]["rules"]["sign"]["requires"][0]["post"]="absent"
        if bad=="id":
            d["actions"][1]["id"]=1
        if bad=="effect":
            d["actions"][5]["assetFee"]={"asset":0,"amount":1,"to":2}
        if bad=="missing":
            del d["institutions"]["rules"]["hold"]
        if bad=="slots":
            d["slots"]=2
        with pytest.raises(ValueError):
            compile_institutions(d)
    d=scenario()
    d["institutions"]["obligations"]["job"]["due"]=8
    w,_,m,_=compile_institutions(d)
    h=EvidenceHost(w,17)
    for i,p in enumerate(plans(d,m)):
        h.advance(step=i,plans=p)
    assert h.observe("r5")["info"]["visible"]["s0r5"]==1
    assert h.audit(authorized=True)["payload"]["journal"][8]["entries"][0][2]=="pay"
