"""Test the public author tool against independently executed steps."""
import runpy
from copy import deepcopy
from megumi.worldkit import compile_institutions,EvidenceHost
from megumi import history_fingerprint

preflight=runpy.run_path("examples/institutions/preflight.py")["preflight"]

async def check(documents):
    originals={k:preflight(v) for k,v in documents.items()}
    assert len(originals)==23 and all(v["ok"] for v in originals.values())
    cases={}
    for name in ("main","permanent","successor","temporary","delegate","wrong_scope","collision"):
        doc=deepcopy(documents["main"])
        actions={a["id"]:a for a in doc["actions"]}
        rules=doc["institutions"]["rules"]
        if name=="permanent":
            actions[6]["owners"]=[2]
        if name in ("successor","temporary"):
            actions[6]["owners"]=[3]
        if name=="delegate":
            actions[11]["owners"]=[2,4]
        if name=="wrong_scope":
            actions[6]["owners"]=[2]
            rules["hold"]["requires"][0]["delegable"]=True
        if name=="collision":
            rules["sign"]["requires"]=[{"org":"team","post":"lead"},{"person":"r1"}]
            actions[11]["owners"]=[1,2]
            del rules["give"],rules["take"]
        report=preflight(doc)
        assert report["compiled"],(name,report)
        assert report["ok"]==(name not in ("permanent","wrong_scope","collision")), (name,report)
        if not report["ok"]:
            assert report["diagnostics"][0]["rule"]==("sign" if name=="collision" else "hold")
        w,n,menu,_=compile_institutions(doc)
        h=EvidenceHost(w,17)
        frames=[]
        def key(actor,i):
            return next(k for k,v in menu[actor].items()
                        if v["kind"]=="task" and doc["actions"][v["index"]]["id"]==i)
        if name=="main":
            schedule=[{1:6,6:1},{1:7},{1:8,2:11},{0:9,2:11,4:11},{1:11,4:11},
                      {3:11,4:11},{0:10},{5:12},{5:12}]
        elif name=="delegate":
            schedule=[{1:6},{1:7},{2:11,4:11}]
        elif name in ("temporary","successor"):
            schedule=[{0:9,3:6} if name=="temporary" else {0:9},{3:6}]
        elif name=="collision":
            schedule=[{1:6},{1:11,2:11}]
        else:
            schedule=[{2:6} for _ in range(9)]
        for t in range(9):
            plans={r:["idle"] for r in n}
            if t<len(schedule):
                for actor,i in schedule[t].items():
                    role=f"r{actor}"
                    plans[role]=[key(role,i)]
            if t==3:
                plans["r1"]=["@auto"]
            await h.advance_async(step=t,plans=plans)
            frames.append(dict(step=h.step,plans=plans,fp=h.fingerprint,visible=h.observe("r1")["info"]["visible"]))
        audit=h.audit(authorized=True)
        assert await EvidenceHost.verify_async(w,audit,trusted_digest=audit["digest"],authorized=True)
        assert history_fingerprint(w.replay(h.export()))==h.fingerprint
        journal=audit["payload"]["journal"]
        states=lambda k:[r[3] for row in journal for r in row["entries"] if r[1]==k]
        if name in ("permanent","wrong_scope"):
            assert states("hold")==["unauthorized"]*9
            assert all(x["visible"]["s0r1"]==1 and x["visible"]["escrow_job"]==0 for x in frames)
        if name=="temporary":
            assert states("hold")==["unauthorized","settled"]
        if name=="successor":
            assert states("hold")==["settled"]
        if name=="delegate":
            assert states("sign")==["settled"] and states("job")==["settled"]
        if name=="collision":
            assert states("sign")==["unauthorized"]
        if name=="main":
            assert h.fingerprint=="560cd4e13e4819e05950b03db3b9f15b"
        cases[name]=dict(report=report,frames=frames,journal=journal,digest=audit["digest"])
    return dict(originals=originals,cases=cases)
